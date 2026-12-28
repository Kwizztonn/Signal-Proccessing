#!/usr/bin/env python3
"""Checks of the numbers behind the Waterfall: resampling of the acceleration, order traces in dB, speed direction.

The signals pass through the real main window and its worker thread. The resampling is also checked on a measured
record, a car with a tacho channel (sample file of pyuff, see tests/unv_import_validation.py).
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
from dsp_core.waterfall_signals import resample_band_limited, speed_turning_index  # noqa: E402
from file_io.unv_reader import read_channels, read_data  # noqa: E402
from nptdms import ChannelObject, TdmsWriter  # noqa: E402
from tests.envelope_validation import TestRunner  # noqa: E402

ACC_TO_RPM = "Resample Acc -> RPM timebase"
RPM_TO_ACC = "Resample RPM -> Acc timebase"


def waterfall(gui: gui_tests.GuiSession, acc, rpm, fs_acc: float, fs_rpm: float, nfft: int = 1024, spectra: int = 100,
              scale: str = "Linear", mode: str = RPM_TO_ACC, crop: tuple[float, float] | None = None,
              overlap: float = 50.0) -> dict:
    """Plot the Waterfall of two signals in the main window (peak amplitude) and return its state."""
    w = gui.window
    gui.source = os.path.join(gui.work_dir, "waterfall.tdms")
    with TdmsWriter(gui.source) as writer:
        writer.write_segment([ChannelObject("A", "Acc", np.asarray(acc, float))])
        writer.write_segment([ChannelObject("R", "Speed", np.asarray(rpm, float))])
    w._open_waterfall_source("acc")
    w._open_waterfall_source("rpm")
    w.cmb_wf_acc_group.setCurrentText("A")
    w.cmb_wf_rpm_group.setCurrentText("R")
    w.wf_fs_spin.setValue(fs_acc)
    w.wf_rpm_fs_spin.setValue(fs_rpm)
    w.wf_nfft.setCurrentText(str(nfft))
    w.wf_ovl_spin.setValue(overlap)
    w.wf_num_spectra_spin.setValue(spectra)
    w.wf_num_buffers_spin.setValue(1)
    w.wf_scale.setCurrentText(scale)
    w.wf_amp_conv.setCurrentText("Peak")
    w.cmb_wf_resample_mode.setCurrentText(mode)
    w.chk_wf_crop.setChecked(crop is not None)
    if crop is not None:
        w.wf_t0_spin.setValue(crop[0])
        w.wf_t1_spin.setValue(crop[1])
    w._plot_states.clear()
    w.plot_waterfall()
    gui.wait()
    errors = gui.take_errors()
    if errors:
        raise RuntimeError(str(errors))
    return gui.state("waterfall")


def test_resample_band_limited(runner: TestRunner, gui: gui_tests.GuiSession):
    rng = np.random.default_rng(3)
    y = rng.standard_normal(5000)
    nearly = resample_band_limited(y, 8192.0, 8191.9999)
    runner.check("Rates that differ by rounding only change nothing", np.array_equal(nearly, y) and nearly is not y)
    for fs_src, fs_dst in ((8192.0, 0.0), (8192.0, -1.0), (8192.0, np.nan), (np.inf, 1.0), (1000.0, 1000.0), (1e3, 2e3)):
        try:
            message = f"accepted, {resample_band_limited(y, fs_src, fs_dst).size} samples"
        except ValueError as exc:
            message = str(exc)
        runner.check(f"{fs_src:g} to {fs_dst:g} Hz is refused", f"{fs_src} Hz to {fs_dst} Hz" in message, message)
    ramp = resample_band_limited(np.linspace(2.0, 3.0, 8193), 8192.0, 1024.0)
    # 1e-9: a straight line passes the filter unchanged, only rounding is left. Zeros around the record would show here.
    runner.check("The ends of the record do not drop to zero", np.max(np.abs(ramp - np.linspace(2.0, 3.0, 1025))) < 1e-9,
                 f"ends {ramp[0]:.6f} and {ramp[-1]:.6f}")
    for fs_src, fs_dst in ((8192.0, 1024.0), (8192.0, 3000.0), (25600.0, 333.3), (51200.0, 51199.0), (51200.0, 2.0)):
        t_src, tone_hz = np.arange(int(max(2 * fs_src, 100 * fs_src / fs_dst))) / fs_src, 0.42 * fs_dst
        got = resample_band_limited(2.0 + np.sin(2 * np.pi * tone_hz * t_src), fs_src, fs_dst)
        t_dst = np.arange(got.size) / fs_dst
        inner = slice(25, -25)  # the filter reaches 23 new samples to each side, there the ends of the record show
        error = np.max(np.abs(got - 2.0 - np.sin(2 * np.pi * tone_hz * t_dst))[inner])
        # 0.3 %: three times the ripple of a filter designed for 60 dB (0.1 %).
        runner.check(f"{fs_src:g} to {fs_dst:g} Hz keeps a tone at 84 % of the band, its phase and the offset",
                     error < 3e-3 and got.size == int(np.ceil(t_src.size * fs_dst / fs_src - 1e-9)),
                     f"error {error:.2e}, {got.size} samples")


def test_no_false_lines(runner: TestRunner, gui: gui_tests.GuiSession):
    fs = 8192.0
    t = np.arange(int(8 * fs)) / fs
    for fs_rpm in (1024.0, 3000.0, 6000.0):
        bin_hz = fs_rpm / 1024
        inside = round(0.6 * 512) * bin_hz
        acc = np.sin(2 * np.pi * inside * t)
        # Times fs_rpm: everything above 0.5 would fold back. The acceleration itself reaches 4096 Hz.
        for outside in (f for f in (0.51, 0.55, 0.68, 1.1) if f * fs_rpm < fs / 2):
            acc += np.sin(2 * np.pi * outside * fs_rpm * t)
        rpm = np.linspace(1000.0, 3000.0, int(8 * fs_rpm))
        st = waterfall(gui, acc, rpm, fs, fs_rpm, mode=ACC_TO_RPM)
        freqs, amp = np.asarray(st["freqs_analysis"]), np.asarray(st["frame_spectra_linear"])[1:-1]
        at = int(round(inside / bin_hz))
        rest = np.delete(amp, range(at - 2, at + 3), axis=1)
        runner.check(f"Acceleration at {fs_rpm:g} Hz: a line inside the band keeps its amplitude",
                     freqs[-1] == fs_rpm / 2 and np.all(np.abs(amp[:, at] - 1.0) < 0.01),  # 1 %: filter ripple
                     f"{amp[:, at].min():.4f} to {amp[:, at].max():.4f}")
        runner.check(f"Acceleration at {fs_rpm:g} Hz: lines above the band show up nowhere",
                     float(rest.max()) < 0.003, f"largest other line {rest.max():.4f}")  # 60 dB = 0.1 %, times 3


def test_measured_record(runner: TestRunner, gui: gui_tests.GuiSession):
    """The spectrum of a car wheel must not depend on whose time base is used."""
    path = gui_tests.fetch_sample("dataset58b_with_wrong_CRLF_before-1.uff")
    channels = {ch.name: ch for ch in read_channels(path)[0]}
    acc = read_data(path, channels["Time for 右后轮心:+Z [g]"])[:256000]
    rpm = read_data(path, channels["Time for Tacho1 [rpm]"])[:256000]
    # 0.32 s and 50 % overlap in both cases, so the frames and the frequency bins are the same ones.
    full = waterfall(gui, acc, rpm, 25600.0, 25600.0, nfft=8192)
    slow = waterfall(gui, acc, rpm[::8], 25600.0, 3200.0, nfft=1024, mode=ACC_TO_RPM)
    freqs = np.asarray(slow["freqs_analysis"])
    m = (freqs > 0) & (freqs < 0.84 * 1600.0)
    want, got = (np.sqrt(np.mean(np.asarray(st["frame_spectra_linear"])[:, :freqs.size] ** 2, axis=0))[m]
                 for st in (full, slow))
    worst = float(np.max(np.abs(got / want - 1.0)))
    runner.check("Measured car wheel: same spectrum on both time bases up to 84 % of the band", worst < 0.02,
                 f"largest difference {100 * worst:.2f} % on {m.sum()} lines, {freqs[m][np.argmax(np.abs(got / want - 1))]:.0f} Hz")


def test_order_trace_in_db(runner: TestRunner, gui: gui_tests.GuiSession):
    """dB is a way to draw the trace, so the trace in dB must be the linear one converted."""
    fs = 2048.0
    rpm = np.linspace(600.0, 6000.0, int(20 * fs))
    acc = np.sin(2 * np.pi * np.cumsum(rpm / 60.0) / fs) * np.linspace(0.05, 2.0, rpm.size)
    for spectra in (10, 100):
        states = {scale: waterfall(gui, acc, rpm, fs, fs, spectra=spectra, scale=scale) for scale in ("Linear", "dB")}
        for label, change in (("rows of the plot", {}), ("one row per frame", {"rpms": "frame_rpms"})):
            traces = {}
            for scale, st in states.items():
                view = trdsp.WaterfallPlotWidget()
                view.set_state(st)
                if change:
                    view.rpms_trace = np.asarray(st["frame_rpms"], float)
                traces[scale] = view._extract_order_trace(1.0)
                view.close()
            want = 20.0 * np.log10(traces["Linear"])
            m = np.isfinite(want)
            off = float(np.max(np.abs(traces["dB"] - want)[m]))
            # 1e-9 dB: the same numbers, only rounding differs.
            runner.check(f"Order trace in dB, {spectra} spectra, {label}", m.sum() >= 9 and off < 1e-9, f"off by {off:.3g} dB")


def test_speed_turning_index(runner: TestRunner, gui: gui_tests.GuiSession):
    up, down = np.linspace(1000.0, 3000.0, 50), np.linspace(3000.0, 1000.0, 50)
    noise = 5.0 * np.random.default_rng(5).standard_normal(100)
    cases = {
        "run-up": (up, None),
        "coast-down": (down, None),
        "run-up and hold": (np.r_[up, np.full(50, 3000.0)] + noise, None),
        "constant speed": (np.full(100, 1500.0) + noise, None),
        "constant speed that drifts by 5 %": (1500.0 + 75.0 * np.sin(np.arange(100) / 8.0), None),
        "run-up with a dip of 5 % of the top speed": (np.r_[up[:30], up[27:]], None),
        "one frame": (up[:1], None),
        "no frame": (up[:0], None),
        "standstill": (np.zeros(10), None),
        "run-up, then coast-down": (np.r_[up, down[1:]], 49),
        "coast-down, then run-up": (np.r_[down, up[1:]], 49),
        "run-up with a coast-down to 80 %": (np.r_[up, down[1:16]], 49),
        "two run-ups and coast-downs": (np.r_[up, down[1:], up[1:], down[1:]], 49),
        "noisy run-up, hold, coast-down": (np.r_[up, 3001.0 - np.abs(np.arange(-10, 10)), down], 60),
    }
    for label, (rpms, want) in cases.items():
        got = speed_turning_index(rpms)
        runner.check(f"Turning point: {label}", got == want, f"{got}, wanted {want}")


def test_mixed_directions(runner: TestRunner, gui: gui_tests.GuiSession):
    """1 g on the way up and 0.2 g on the way down must not be shown as one machine state without a word."""
    fs = 2048.0
    rpm = np.r_[np.linspace(600.0, 6000.0, int(20 * fs)), np.linspace(6000.0, 600.0, int(20 * fs))]
    gain = np.r_[np.full(int(20 * fs), 1.0), np.full(int(20 * fs), 0.2)]
    acc = gain * np.sin(2 * np.pi * np.cumsum(rpm / 60.0) / fs)
    w = gui.window
    text = waterfall(gui, acc, rpm, fs, fs)["stats_text"]
    shown = text in w.lbl_wf_status.text() and text in w.lbl_waterfall_view_meta.text()
    first = text.split("\n")[0]
    turn = float(first.split(" at ")[1].split(" s")[0]) if " at " in first else np.nan
    runner.check("A run-up and coast-down is named, with its turning point",
                 shown and first.startswith("WARNING") and abs(turn - 20.0) <= 0.3, first)  # a frame lasts 0.5 s
    # Both passes equally long: clean_rpm_signal() drops the shorter one of a speed signal without noise.
    text = waterfall(gui, acc, rpm, fs, fs, crop=(5.0, 35.0))["stats_text"]
    runner.check("The turning point is counted from the start of the record, also with a time window",
                 any(f"at {s} s" in text for s in ("19.9", "20.0", "20.1")), text.split("\n")[0])
    for label, crop, amplitude in (("run-up", (0.0, 19.9), 1.0), ("coast-down", (20.1, 40.0), 0.2)):
        st = waterfall(gui, acc, rpm, fs, fs, crop=crop)
        peak = np.asarray(st["frame_spectra_linear"]).max(axis=1)
        # 0.75: Hann loses up to 15 % between two bins, the sweep within a frame of 0.5 s some more.
        runner.check(f"The time window separates the {label}, without a warning",
                     "WARNING" not in st["stats_text"] and np.all((peak > 0.75 * amplitude) & (peak < 1.02 * amplitude)),
                     f"{peak.min():.3f} to {peak.max():.3f} g")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--no-show", action="store_true", help="accepted for suite consistency; always headless")
    parser.parse_args()
    if gui_tests.threading.gettrace():
        gui_tests.measure_worker_threads()
    runner = TestRunner()
    with tempfile.TemporaryDirectory() as work_dir:
        gui = gui_tests.GuiSession(work_dir)
        for test in (test_resample_band_limited, test_no_false_lines, test_measured_record, test_order_trace_in_db,
                     test_speed_turning_index, test_mixed_directions):
            print(f"\n{test.__name__}")
            try:
                test(runner, gui)
            except Exception as exc:
                runner.check(test.__name__, False, repr(exc))
        gui.window.close()
    return 0 if runner.summary() else 1


if __name__ == "__main__":
    sys.exit(main())
