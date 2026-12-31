#!/usr/bin/env python3
"""Checks of the velocity, the time-domain order filter and the angle-domain spectrum against known lines.

Lines of known size are added to a measured record, a car with a tacho channel (sample file of pyuff, see
tests/unv_import_validation.py). Velocity and order filter run through the real main window as well.
"""
from __future__ import annotations

import argparse
import os
import sys
import tempfile

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import tests.gui_validation as gui_tests  # noqa: E402,I001  first: it selects the headless Qt platform
import Son_wth_logo_alphav1 as trdsp  # noqa: E402
from dsp_core.order_filter import isolate_order  # noqa: E402
from dsp_core.vmd_decomposition import resample_to_orders  # noqa: E402
from file_io.unv_reader import read_channels, read_data  # noqa: E402
from nptdms import ChannelObject, TdmsWriter  # noqa: E402
from scipy.signal import butter, hilbert, sosfiltfilt  # noqa: E402
from tests.envelope_validation import TestRunner  # noqa: E402
from tests.waterfall_validation import waterfall  # noqa: E402

FS = 25600.0
N = 281600  # 11 s, the length of the measured record
SPEEDS = {"600 rpm": np.full(N, 600.0), "6000 rpm": np.full(N, 6000.0), "run-up 600 to 6000 rpm": np.linspace(600.0, 6000.0, N)}


def car_record() -> np.ndarray:
    path = gui_tests.fetch_sample("dataset58b_with_wrong_CRLF_before-1.uff")
    channels = {ch.name: ch for ch in read_channels(path)[0]}
    return read_data(path, channels["Time for 右后轮心:+Z [g]"])


def line(rpm: np.ndarray, order: float) -> np.ndarray:
    """A line of 1 at ``order`` times the speed (trapezoidal phase, exact for a linear run-up)."""
    turns = np.concatenate([[0.0], np.cumsum(0.5 * (rpm[1:] + rpm[:-1]))]) / 60.0 / FS
    return np.sin(2.0 * np.pi * order * turns)


def envelope(x: np.ndarray, part: slice) -> float:
    return float(np.median(np.abs(hilbert(x))[part]))


def exact_integral(acc_g: np.ndarray) -> np.ndarray:
    """Velocity in mm/s by summing the Fourier lines of a record that is mirrored so that it has no jump at its ends."""
    both = np.concatenate([acc_g, acc_g[::-1]]) - acc_g.mean()
    spectrum, freqs = np.fft.fft(both), np.fft.fftfreq(both.size, 1.0 / FS)
    freqs[0] = 1.0
    return 9806.65 * np.real(np.fft.ifft(spectrum / (2j * np.pi * freqs)))[: acc_g.size]


def test_velocity(runner: TestRunner, gui: gui_tests.GuiSession, car: np.ndarray) -> None:
    """Integration divides a line by 2 pi f at every frequency, also near half the sampling rate."""
    w = gui.window
    freqs = np.array([25.0, 162.5, 1000.0, 2562.5, 6400.0, 10237.5])  # up to 0.4 fs, on lines of NFFT 4096
    t = np.arange(N) / FS
    acc = car + 10.0 * sum(np.sin(2.0 * np.pi * f * t + k) for k, f in enumerate(freqs))
    gui.source = os.path.join(gui.work_dir, "velocity.tdms")
    with TdmsWriter(gui.source) as writer:
        writer.write_segment([ChannelObject("A", "Acc", acc)])
    w.open_file()
    gui.wait()
    w.fs_spin.setValue(FS)
    w.list_channels.item(0).setSelected(True)
    w.cmb_signal_type.setCurrentText("Velocity")
    w.cmb_amp_conv.setCurrentText("Peak")
    w.cmb_nfft.setCurrentText("4096")
    w._plot_states.clear()
    w.plot()
    gui.wait()
    runner.check("Velocity is plotted without an error", not (errors := gui.take_errors()), str(errors))
    runner.check("The line under the settings says what the 10 Hz high-pass costs", "1× of a shaft below 600 rpm" in w.lbl_fft_info.text(),
                 w.lbl_fft_info.text())
    series = gui.state("avg")["series"][0]
    x, y = np.asarray(series["x"], float), np.asarray(series["y"], float)
    # The program's 10 Hz high-pass: Butterworth of order 4, forwards and backwards.
    want = 10.0 * 9806.65 / (2.0 * np.pi * freqs) / (1.0 + (10.0 / freqs) ** 8)
    for f, v in zip(freqs, want):
        got = y[np.argmin(np.abs(x - f))]
        # 1 %: the measured vibration on the same line.
        runner.check(f"Velocity of 10 g at {f:g} Hz ({f / FS:.3f} fs)", abs(got / v - 1.0) < 0.01, f"{got:.4g} mm/s, exact {v:.4g} mm/s")
    shown = np.asarray(gui.state("time")["series"][0]["y"], float)
    measured_only = sosfiltfilt(butter(4, 10.0, "highpass", fs=FS, output="sos"), exact_integral(car))
    exact = measured_only + sum(-v * np.cos(2.0 * np.pi * f * t + k) for k, (f, v) in enumerate(zip(freqs, want)))
    part = slice(N // 10, -N // 10)
    # 1e-3: the high-pass needs some tenths of a second to settle at the ends; the first and last tenth are left out.
    off = float(np.max(np.abs(shown - exact)[part]) / np.std(exact))
    runner.check("Velocity over time: no drift or ramp is added", off < 1e-3, f"largest difference {off:.1e} of the RMS")
    w.cmb_signal_type.setCurrentText("Acceleration")


def test_order_filter_in_program(runner: TestRunner, gui: gui_tests.GuiSession, car: np.ndarray) -> None:
    """The time-domain order filter of the Waterfall must keep a line in its band, also at low speed and in a run-up."""
    w = gui.window
    w.chk_wf_otf.setChecked(True)
    w.cmb_wf_otf_mode.setCurrentText("Time-domain adaptive order filter")
    w.wf_otf_order_spin.setValue(5.0)
    w.wf_otf_bw_spin.setValue(0.1)
    for name, rpm in SPEEDS.items():
        acc = car + 10.0 * line(rpm, 5.0) + 10.0 * line(rpm, 6.0)
        at = {}
        for kind in ("off", "Band-pass", "Band-stop"):
            w.chk_wf_otf.setChecked(kind != "off")
            if kind != "off":
                w.cmb_wf_otf_type.setCurrentText(kind)
            st = waterfall(gui, acc, rpm, FS, FS, nfft=16384)
            spectra, freqs, speeds = (np.asarray(st[k], float) for k in ("frame_spectra_linear", "freqs_analysis", "frame_rpms"))
            at[kind] = [np.array([row[np.argmin(np.abs(freqs - k * r / 60.0))] for row, r in zip(spectra, speeds)]) for k in (5, 6)]
        kept, other = (np.median(at["Band-pass"][i] / at["off"][i]) for i in (0, 1))
        # 2 %: the measured vibration outside the band is gone and the neighbour's leakage in a run-up too.
        runner.check(f"Program, {name}: order 5 stays, order 6 goes", abs(kept - 1.0) < 0.02 and other < 0.02, f"{kept:.3f}, {other:.4f}")
        cut, rest = (np.median(at["Band-stop"][i] / at["off"][i]) for i in (0, 1))
        runner.check(f"Program, {name}, band-stop: order 5 goes, order 6 stays", cut < 0.02 and abs(rest - 1.0) < 0.02, f"{cut:.4f}, {rest:.3f}")
    w.chk_wf_otf.setChecked(False)


def test_isolate_order(runner: TestRunner, gui: gui_tests.GuiSession, car: np.ndarray) -> None:
    middle, start = slice(N // 10, -N // 10), slice(0, N // 10)
    for name, rpm in SPEEDS.items():
        for half in (0.1, 0.25):
            inside, edge, outside = (isolate_order(line(rpm, k), rpm, FS, 5.0, half) for k in (5.0, 5.0 + half, 5.0 + 3.0 * half))
            got = [envelope(inside, middle), envelope(inside, start), envelope(edge, middle), envelope(outside, middle)]
            # Butterworth of order 4, twice: 1 in the middle, 1/2 at the edge, 1/(1 + 3^8) = 0.00015 at three half-widths.
            runner.check(f"Line at order 5, {name}, +-{half}: 1 inside, 0.5 at the edge, 0 outside",
                         abs(got[0] - 1) < 0.01 and abs(got[1] - 1) < 0.05 and abs(got[2] - 0.5) < 0.01 and got[3] < 1e-3,
                         " ".join(f"{g:.4f}" for g in got))
    rpm = SPEEDS["run-up 600 to 6000 rpm"]
    found = isolate_order(car + 10.0 * line(rpm, 5.0), rpm, FS, 5.0, 0.1) - isolate_order(car, rpm, FS, 5.0, 0.1)
    # 1e-9: the filter is linear, only rounding is left.
    runner.check("On the measured record the line comes out with its size and phase",
                 np.max(np.abs(found - 10.0 * isolate_order(line(rpm, 5.0), rpm, FS, 5.0, 0.1))) < 1e-9
                 and np.max(np.abs(found - 10.0 * line(rpm, 5.0))[middle]) < 0.1)


def test_against_filtfilt(runner: TestRunner, gui: gui_tests.GuiSession, car: np.ndarray) -> None:
    """At constant speed the filter is a Butterworth low-pass, forwards and backwards, of the signal moved to 0 Hz."""
    rpm, inner = np.full(N, 3000.0), slice(N // 4, -N // 4)
    shift = np.exp(-2j * np.pi * 250.0 * np.arange(N) / FS)
    moved = hilbert(car) * shift
    f = np.fft.fftfreq(N, 1.0 / FS)
    for half_hz, in_hz, order in ((5.0, False, 4), (12.5, False, 1), (40.0, True, 6), (1000.0, True, 2)):
        got = isolate_order(car, rpm, FS, 5.0, half_hz if in_hz else half_hz / 50.0, in_hz=in_hz, filter_order=order)
        response = 1.0 / (1.0 + (f / half_hz) ** (2 * order))
        if order == 1:  # falls so slowly that the sampled impulse response matters: its response in closed form
            q = np.exp(-2.0 * np.pi * half_hz / FS)
            response = (1.0 - q) ** 2 / (1.0 - 2.0 * q * np.cos(2.0 * np.pi * f / FS) + q * q)
        ideal = np.real(np.fft.ifft(np.fft.fft(moved) * response) * shift.conj())
        sos = butter(order, half_hz, fs=FS, output="sos")
        scipy_way = np.real((sosfiltfilt(sos, moved.real) + 1j * sosfiltfilt(sos, moved.imag)) * shift.conj())
        off, to_scipy = (np.max(np.abs(got - want)[inner]) / np.std(want) for want in (ideal, scipy_way))
        # 0.1 % for SciPy: its digital filter bends the frequency axis and reaches zero at fs / 2, the exact response does not.
        # 1e-5 for the exact response: at +-1000 Hz the samples of the impulse response lie 1/25 of its length apart.
        runner.check(f"Constant speed, +-{half_hz:g} Hz, order {order}: the exact response, and SciPy's within 0.1 %",
                     off < 1e-5 and to_scipy < 1e-3, f"{off:.1e}, SciPy {to_scipy:.1e} of the RMS")


def test_rms_of_the_end_lines(runner: TestRunner, gui: gui_tests.GuiSession, car: np.ndarray) -> None:
    """A constant and the alternating line at half the sampling frequency are their own RMS value: no division by sqrt(2)."""
    fs, n = 1024, 1024
    t = np.arange(4 * n) / fs
    signals = {"constant 2": (np.full(t.size, 2.0), 0), "2, -2, 2, ... (fs / 2)": (2.0 * (-1.0) ** np.arange(t.size), -1),
               "sine of amplitude 2 at 100 Hz": (2.0 * np.sin(2 * np.pi * 100.0 * t), 100)}
    kernels = {
        "averaged": lambda x, conv: trdsp.compute_avg_spectrum_from_signal(x, fs, n, 50.0, "Amplitude", "Linear", conv, "acc")[1],
        "one frame": lambda x, conv: trdsp.compute_spectrum_frame(x[:n], fs, n, conv)[1],
        "frames of the maps": lambda x, conv: trdsp.compute_spectrum_frames_vectorized(x, np.array([0, n]), n, fs, n, amp_conv=conv)[1],
    }
    for label, (x, line) in signals.items():
        rms = float(np.sqrt(np.mean(x * x)))
        for kernel, spectrum in kernels.items():
            got = {conv: float(spectrum(x, conv)[line]) for conv in ("RMS", "Peak")}
            # 1e-9: sums of 1024 products.
            runner.check(f"RMS of {label}, {kernel}: {rms:.4f}, peak 2", abs(got["RMS"] - rms) < 1e-9 and abs(got["Peak"] - 2.0) < 1e-9, str(got))
    odd = trdsp.compute_spectrum_frame(np.sin(2 * np.pi * 100.0 * np.arange(1023) / 1023), 1023, 1023, "RMS")[1]
    # An odd NFFT has no line at fs / 2: its last line is an ordinary one. 1e-9 as above.
    runner.check("Odd NFFT: the last line stays an ordinary line", abs(odd[100] - np.sqrt(0.5)) < 1e-9 and odd.size == 512, f"{odd[100]:.6f}")


def test_refused_input(runner: TestRunner, gui: gui_tests.GuiSession, car: np.ndarray) -> None:
    x, rpm = car[:4096], np.full(4096, 3000.0)
    cases = {
        "NaN in the speed": (x, np.where(np.arange(4096) == 9, np.nan, rpm), FS, 1.0, 0.25, 4),
        "speed 0": (x, rpm * 0.0, FS, 1.0, 0.25, 4), "lengths differ": (x, rpm[:-1], FS, 1.0, 0.25, 4), "empty": (x[:0], rpm[:0], FS, 1.0, 0.25, 4),
        "fs 0": (x, rpm, 0.0, 1.0, 0.25, 4), "order 0": (x, rpm, FS, 0.0, 0.25, 4), "width 0": (x, rpm, FS, 1.0, 0.0, 4),
        "filter order 0": (x, rpm, FS, 1.0, 0.25, 0), "8 revolutions for +-0.1 order": (x, rpm, FS, 1.0, 0.1, 4),
        "order above fs / 2": (x, rpm, FS, 300.0, 0.25, 4),
        # 200 times 50 to 100 rev/s: 10 kHz at the start, 20 kHz at the end, half the sampling frequency is 12.8 kHz.
        "order above fs / 2 at the top speed only, up to 3840 rpm": (x, np.linspace(3000.0, 6000.0, 4096), FS, 200.0, 0.25, 4),
    }
    for name, (*args, filter_order) in cases.items():
        try:
            message = f"accepted, {isolate_order(*args, filter_order=filter_order).size} samples"
        except ValueError as exc:
            message = ""
            text = str(exc)
        runner.check(f"Refused: {name}", not message, message or text)
    runner.check("The last message names the speed up to which the order can be followed", "3840 rpm" in text, text)


def test_angle_spectrum(runner: TestRunner, gui: gui_tests.GuiSession, car: np.ndarray) -> None:
    """Orders keep their size; an order above half the samples per revolution must not appear at a wrong, lower one."""
    rpm = np.linspace(600.0, 3000.0, N)  # 330 whole revolutions
    for order in (1.0, 5.0, 20.0):
        orders, amp, _ = trdsp.compute_order_tracking_spectrum(line(rpm, order), rpm, FS, 512, 25.0)
        got = float(amp[np.argmin(np.abs(orders - order))])
        runner.check(f"Angle-domain spectrum: line at order {order:g}", abs(got - 1.0) < 0.01, f"{got:.4f}")
    for size in (N, N - 137, 12001):  # records that end on a whole revolution, between two samples, and early
        _, times, _ = resample_to_orders(line(rpm[:size], 1.0), rpm[:size], FS, 25.0, 512)
        turns = np.interp(times, np.arange(size) / FS, np.concatenate([[0.0], np.cumsum((rpm[1:size] + rpm[: size - 1]) / 2.0)]) / 60.0 / FS)
        drift = float(np.max(np.abs(turns - np.arange(times.size) / 512.0)))
        # 1e-9 revolutions: rounding only; one sample is 2e-3 revolutions.
        runner.check(f"Angle domain: exactly 512 samples in every revolution, {size} samples", drift < 1e-9, f"{drift:.1e} revolutions off")
    orders, amp, _ = trdsp.compute_order_tracking_spectrum(line(rpm, 52.0), rpm, FS, 64, 20.0)
    ghost = float(np.max(amp[np.abs(orders - 12.0) < 0.5]))
    runner.check("Angle-domain spectrum: order 52 does not appear at order 12 (64 samples per revolution)", ghost < 1e-3, f"{ghost:.5f}")
    orders, amp, _ = trdsp.compute_order_tracking_spectrum(line(rpm, 10.0), rpm, FS, 64, 100.0)
    got = float(amp[np.argmin(np.abs(orders - 10.0))])
    runner.check("Angle-domain spectrum: asking for order 100 with 64 samples per revolution still reads order 10",
                 abs(got - 1.0) < 0.01, f"{got:.4f}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--no-show", action="store_true", help="accepted for suite consistency; always headless")
    parser.parse_args()
    if gui_tests.threading.gettrace():
        gui_tests.measure_worker_threads()
    runner, car = TestRunner(), car_record()
    with tempfile.TemporaryDirectory() as work_dir:
        gui = gui_tests.GuiSession(work_dir)
        for test in (test_velocity, test_order_filter_in_program, test_isolate_order, test_rms_of_the_end_lines, test_against_filtfilt, test_refused_input,
                     test_angle_spectrum):
            print(f"\n{test.__name__}")
            try:
                test(runner, gui, car)
            except Exception as exc:
                runner.check(test.__name__, False, repr(exc))
        gui.window.close()
    return 0 if runner.summary() else 1


if __name__ == "__main__":
    sys.exit(main())
