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
from dsp_core.waterfall_signals import resample_band_limited, runs_longer_than, speed_turning_index  # noqa: E402
from file_io.unv_reader import read_channels, read_data  # noqa: E402
from nptdms import ChannelObject, TdmsWriter  # noqa: E402
from scipy.signal import spectrogram, welch  # noqa: E402
from tests.envelope_validation import TestRunner  # noqa: E402

ACC_TO_RPM = "Resample Acc -> RPM timebase"
RPM_TO_ACC = "Resample RPM -> Acc timebase"
TRIM = "Trim only (same fs)"


def waterfall(gui: gui_tests.GuiSession, acc, rpm, fs_acc: float, fs_rpm: float, nfft: int = 1024,
              scale: str = "Linear", mode: str = RPM_TO_ACC, crop: tuple[float, float] | None = None,
              overlap: float = 50.0, buffers: int = 1) -> dict:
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
    w.wf_num_buffers_spin.setValue(buffers)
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
    states = {scale: waterfall(gui, acc, rpm, fs, fs, scale=scale) for scale in ("Linear", "dB")}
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
        runner.check(f"Order trace in dB, {label}", m.sum() >= 9 and off < 1e-9, f"off by {off:.3g} dB")


def test_band_power(runner: TestRunner, gui: gui_tests.GuiSession):
    """'RMS band power' must give the power in the band, in every spectrum type, on a line and on measured vibration."""
    path = gui_tests.fetch_sample("dataset58b_with_wrong_CRLF_before-1.uff")
    channels = {ch.name: ch for ch in read_channels(path)[0]}
    car = read_data(path, channels["Time for 右后轮心:+Z [g]"])[:256000]
    fs, order, bw = 25600.0, 5.0, 40.0
    rpm = np.linspace(1200.0, 1800.0, car.size)
    phase = 2 * np.pi * np.cumsum(rpm / 60.0) / fs
    combo = gui.window.wf_out
    before = combo.currentText()
    for name, acc in (("measured car wheel", car), ("line of 10 g on it", car + 10.0 * np.sin(order * phase))):
        traces = {}
        for out in ("Amplitude", "Power", "PSD", "ASD"):
            combo.setCurrentText(out)
            st = waterfall(gui, acc, rpm, fs, fs, nfft=4096)
            view = trdsp.WaterfallPlotWidget()
            view.set_state({**st, "order_extract_mode": "RMS band power", "order_bw": bw, "order_bw_unit": "Hz"})
            view.rpms_trace = speeds = np.asarray(st["frame_rpms"], float)
            traces[out] = view._extract_order_trace(order)
            view.close()
        # Independent: SciPy's density spectrum, summed over the same lines.
        freqs, _, density = spectrogram(acc, fs, "hann", 4096, 2048, detrend=False, scaling="density")
        power = np.array([row[np.abs(freqs - order * r / 60.0) <= bw].sum() for row, r in zip(density.T, speeds)]) * freqs[1]
        for out, want in (("Amplitude", np.sqrt(2.0 * power)), ("Power", power), ("PSD", power), ("ASD", np.sqrt(power))):
            off = float(np.max(np.abs(traces[out] / want - 1.0)))
            # 1e-9: the same sums, only rounding differs.
            runner.check(f"RMS band power, {name}, {out}", off < 1e-9, f"largest difference {100 * off:.2f} %")
    view = trdsp.WaterfallPlotWidget()
    band = {"order_extract_mode": "RMS band power", "order_bw": bw, "order_bw_unit": "Hz"}
    for out, unit in (("Amplitude", "Amplitude (g (peak))"), ("Power", "Power ((g)²)"), ("PSD", "Power ((g)²)"), ("ASD", "Amplitude (g RMS)")):
        for scale, ending in (("Linear", ""), ("dB", f" [dB re 1, {'10' if unit.startswith('Power') else '20'}log10]")):
            of_map = trdsp.build_spectrum_ylabel(out, scale, "g (peak)")
            view.set_state({**st, "out_type": out, "scale": scale, "colorbar_label": of_map, **band})
            runner.check(f"RMS band power, {out}, {scale}: the axis names the unit of the sum, not of the density",
                         view.order_trace_labels()[1] == unit + ending, view.order_trace_labels()[1])
            view.set_state({**st, "out_type": out, "scale": scale, "colorbar_label": of_map, **band, "order_extract_mode": "Interpolated"})
            runner.check(f"Interpolated trace, {out}, {scale}: the axis keeps the unit of the map",
                         view.order_trace_labels()[1] == of_map, view.order_trace_labels()[1])
    view.close()
    combo.setCurrentText(before)
    # 1 %: leakage outside the band and the measured vibration inside it.
    off = float(np.max(np.abs(traces["ASD"] * np.sqrt(2.0) / 10.0 - 1.0)))
    runner.check("RMS band power: the line of 10 g reads 10 g", off < 0.01, f"off by {100 * off:.2f} %")


def test_order_trace_of_a_run_up(runner: TestRunner, gui: gui_tests.GuiSession):
    """With the settings of a new window, 1x and 2x of 1 g peak read 1 g at any speed rate."""
    fs = 10000.0
    # 293 rpm is 4 frequency lines (10000 / 8192 Hz each) between 1x and 2x; a steady line is 4 wide, so below it they overlap.
    # From 300 to 366 rpm, 0.4 orders are less than the 2 lines on each side that hold all of a steady line.
    for low, high, rate in ((1500.0, 1900.0, 20.0), (1500.0, 6040.0, 227.0), (1500.0, 9500.0, 500.0), (300.0, 500.0, 10.0),
                            (60.0, 400.0, 10.0)):
        t = np.arange(int((high - low) / rate * fs)) / fs
        rpm = low + rate * t
        phase = 2 * np.pi * (low * t + rate * t * t / 2.0) / 60.0
        st = waterfall(gui, np.sin(phase) + np.sin(2 * phase), rpm, fs, fs, nfft=8192)
        view = trdsp.WaterfallPlotWidget()
        view.set_state(st)
        label = view.lower_item.getAxis("bottom").labelText
        runner.check(f"Order trace from {low:g} rpm: overlapping orders are named only where they are",
                     ("below 293 rpm" in label) == (low < 293.0), label)
        runner.check(f"Order trace from {low:g} rpm: the amplitude axis is not scaled by a power of ten",
                     not view.lower_item.getAxis("left").autoSIPrefix)
        for order in (1.0, 2.0) if low > 293.0 else ():
            trace = view._extract_order_trace(order)
            trace = trace[np.isfinite(trace)]
            off = float(np.max(np.abs(trace - 1.0))) if trace.size else np.inf
            # Up to 500 rpm/s 2 %: limit of docs/specs/roadmap.md, written before the change.
            runner.check(f"Order trace, {low:g} to {high:g} rpm at {rate:g} rpm/s, {order:g}x", trace.size > 20 and off <= 0.02,
                         f"{trace.size} speeds, off by up to {100 * off:.1f} %")
        view.close()


def test_order_trace_after_a_speed_zoom(runner: TestRunner, gui: gui_tests.GuiSession):
    """The read-out of the order traces works while the map above shows only part of the speeds."""
    fs = 5000.0
    t = np.arange(int(80 * fs)) / fs  # long enough for a trace with more speeds than the 1200 rows of the zoomed map
    st = waterfall(gui, np.sin(2 * np.pi * (10.0 * t + t * t / 4.0)), 600.0 + 30.0 * t, fs, fs, nfft=4096, overlap=75.0)
    view = trdsp.WaterfallPlotWidget()
    view.resize(900, 700)
    view.set_state(st)
    view.add_cursor(1.0)
    before = view._nearest_order_trace_info(1800.0)
    view.upper_item.getViewBox().setYRange(1500.0, 2100.0, padding=0.0)
    view._rebuild_visible_waterfall()
    after = view._nearest_order_trace_info(1800.0)
    runner.check("Order read-out is the same after a speed zoom", before is not None and after == before
                 and view.rpms.size != view.rpms_trace.size, f"{before} {after} {view.rpms.size} {view.rpms_trace.size}")
    view.close()


def test_averaging(runner: TestRunner, gui: gui_tests.GuiSession):
    """'Num Buffers' averages exactly that many frames, as power, in every spectrum type; so does a constant speed."""
    path = gui_tests.fetch_sample("dataset58b_with_wrong_CRLF_before-1.uff")
    channels = {ch.name: ch for ch in read_channels(path)[0]}
    car = read_data(path, channels["Time for 右后轮心:+Z [g]"])[:256000]
    fs, nfft = 25600.0, 4096
    rpm = np.linspace(1200.0, 1800.0, car.size)
    # Independent: SciPy's density spectra of the frames, averaged as power (mean square values add, amplitudes do not).
    freqs, times, density = spectrogram(car, fs, "hann", nfft, nfft // 2, detrend=False, scaling="density")
    speeds = np.interp(times, np.arange(car.size) / fs, rpm)
    inner = slice(1, -1)  # 0 Hz and fs/2 have their own amplitude factor
    to_density = {"Amplitude": lambda s: s ** 2 / 2.0 / (1.5 * freqs[1]), "Power": lambda s: s / (1.5 * freqs[1]),
                  "PSD": lambda s: s, "ASD": lambda s: s ** 2}  # 1.5 lines: noise bandwidth of the Hann window
    combo = gui.window.wf_out
    before = combo.currentText()
    for out, convert in to_density.items():
        combo.setCurrentText(out)
        for n in (1, 2, 3, 4, 8, times.size, 500):
            st = waterfall(gui, car, rpm, fs, fs, nfft=nfft, buffers=n)
            n = min(n, times.size)
            want = np.array([density[:, i:i + n].mean(axis=1) for i in range(times.size - n + 1)])
            want_rpm = np.array([speeds[i:i + n].mean() for i in range(times.size - n + 1)])
            got, got_rpm = np.asarray(st["frame_spectra_linear"]), np.asarray(st["frame_rpms"])
            same = got.shape == want.shape
            off = float(np.max(np.abs(convert(got) / want - 1.0)[:, inner])) if same else np.inf
            off_rpm = float(np.max(np.abs(got_rpm - want_rpm))) if same else np.inf
            # 1e-9: the same sums. 0.01 rpm: the window centre lies half a sample beside the middle of the frame.
            runner.check(f"{out}, {n} buffers: the mean power of {n} frames at their mean speed",
                         off < 1e-9 and off_rpm < 0.01, f"{got.shape[0]} rows, off by {100 * off:.2f} %, {off_rpm:.3f} rpm")
        st = waterfall(gui, car, np.full(car.size, 1500.0), fs, fs, nfft=nfft)
        want = welch(car, fs, "hann", nfft, nfft // 2, detrend=False, scaling="density")[1]
        for label, key in (("picture", "S"), ("frames", "frame_spectra_linear")):
            got = np.atleast_2d(np.asarray(st[key]))
            off = float(np.max(np.abs(convert(got) / want - 1.0)[:, inner]))
            runner.check(f"{out}, constant speed, {label}: Welch's average of all frames", off < 1e-9,
                         f"off by {100 * off:.2f} %")
    combo.setCurrentText(before)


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


def passes(fs: float, up: float, hold: float, down: float) -> np.ndarray:
    """Return a run-up from 600 to 6000 rpm, a hold and a coast-down that decays towards 600 rpm; durations in s."""
    t_down = np.arange(int(down * fs)) / fs
    return np.r_[np.linspace(600.0, 6000.0, int(up * fs)), np.full(int(hold * fs), 6000.0),
                 600.0 + 5400.0 * np.exp(-4.0 * t_down / max(down, 1.0))]


def test_speed_cleaning(runner: TestRunner, gui: gui_tests.GuiSession):
    """Outliers go, every pass of the machine stays."""
    clean = trdsp.clean_rpm_signal
    rng = np.random.default_rng(7)
    shapes = {"run-up 60 s, coast-down 30 s": (60, 0, 30), "hold 60 s, coast-down 30 s": (0, 60, 30),
              "run-up 10 s, hold 70 s, coast-down 10 s": (10, 70, 10), "coast-down only": (0, 0, 40)}
    for fs in (10.0, 100.0, 2048.0):
        for label, shape in shapes.items():
            true = passes(fs, *shape)
            for kind, rpm in (("no noise", true), ("1 rpm steps", np.round(true)),
                              ("0.5 rpm noise", true + 0.5 * rng.standard_normal(true.size))):
                got = clean(rpm)
                lost, off = np.count_nonzero(~np.isfinite(got)), np.nanmax(np.abs(got - rpm))
                # 0.1 s of the fastest change: the corner between two passes may be cut by one tacho sample at 10 Hz.
                limit = max(1.0, 0.1 * np.max(np.abs(np.diff(true))) * fs)
                runner.check(f"Speed kept, {label}, {fs:g} Hz, {kind}", lost == 0 and off <= limit,
                             f"{lost} of {rpm.size} samples lost, changed by up to {off:.2f} rpm")
        true = passes(fs, 60, 0, 30)
        at = np.array([0, true.size // 3, true.size // 3 + 1, 5 * true.size // 6, true.size - 1])
        bad = true.copy()
        bad[at] = (9999.0, 99999.0, 99999.0, 100.0, 9999.0)
        gone = np.flatnonzero(np.isnan(clean(bad, mode="mask")))
        # The sharp corner at 60 s, where the slope jumps, may lose 1 % of the record (0.9 s). Beside the corner an outlier
        # takes at most four good samples with it, those whose surroundings it is part of. All are bridged below.
        beside = [i for i in gone if np.min(np.abs(at - i)) > 1 and not 0.0 <= i / fs - 60.0 <= 0.9]
        runner.check(f"Outliers in both passes and at both ends are removed, {fs:g} Hz",
                     np.all(np.isin(at, gone)) and len(beside) <= 4 * at.size,
                     f"{gone.size} samples removed, {len(beside)} good ones away from the corner")
        off = np.nanmax(np.abs(clean(bad) - true))
        # 1 % of the top speed: a straight line over one or two missing samples.
        runner.check(f"The gaps are bridged on the speed curve, {fs:g} Hz", off <= 60.0, f"off by up to {off:.2f} rpm")

    # An outlier of a 10 Hz tacho that was interpolated to a higher rate is a wide triangle; a coarse tacho has few samples.
    for label, fs_rpm, seconds, method in (("10 Hz tacho", 10.0, 90, "Linear"), ("1 Hz tacho", 1.0, 60, "Linear"),
                                           ("10 Hz tacho, nearest sample", 10.0, 90, "Nearest")):
        rpm = 3000.0 + rng.standard_normal(int(seconds * fs_rpm))
        rpm[rpm.size // 2] = 9000.0
        worker = trdsp.PlotWorker({"waterfall_resample_mode": RPM_TO_ACC, "waterfall_resample_interp": method, "nfft": 1024})
        _, got, _ = worker._align_waterfall_signals(np.zeros(int(seconds * 1024)), rpm, 1024.0, fs_rpm)
        # 5 rpm: five standard deviations of the noise.
        runner.check(f"Outlier of a {label} at 1024 Hz", np.nanmax(np.abs(got - 3000.0)) < 5.0,
                     f"largest speed {np.nanmax(got):.1f} rpm")

    # Standstill before the run-up stays without a speed: it must not be labelled with the first valid one.
    rpm = np.r_[np.zeros(50), np.linspace(100.0, 3000.0, 300)]
    worker = trdsp.PlotWorker({"waterfall_resample_mode": RPM_TO_ACC, "waterfall_resample_interp": "Linear", "nfft": 1024})
    _, got, _ = worker._align_waterfall_signals(np.zeros(35 * 1024), rpm, 1024.0, 10.0)
    runner.check("Standstill carries no speed", np.all(np.isnan(got[: int(4.8 * 1024)])) and np.isfinite(got[6 * 1024]))
    for label, rpm in (("empty", []), ("one sample", [1000.0]), ("two samples", [1000.0, 1010.0]),
                       ("constant", [1000.0] * 50), ("all invalid", [np.nan, 0.0, -5.0, np.inf])):
        got = clean(np.array(rpm, dtype=float))
        want = np.where(np.isfinite(rpm) & (np.array(rpm) > 0), rpm, np.nan) if rpm else np.array([])
        runner.check(f"Speed cleaning: {label}", np.array_equal(got, want, equal_nan=True), str(got[:4]))


def test_speed_gaps(runner: TestRunner, gui: gui_tests.GuiSession):
    """A speed that nobody measured is not made up: the frames in a long gap are left out, and the plot says where."""
    runner.check("Runs of missing samples", runs_longer_than(np.array([1, 1, 0, 1, 1, 1, 0, 1], bool), 1) == [(0, 2), (3, 6)]
                 and runs_longer_than(np.zeros(0, bool), 0) == [] and runs_longer_than(np.ones(3, bool), 0) == [(0, 3)]
                 and runs_longer_than(np.ones(3, bool), 3) == [])
    fs = 8192.0
    t = np.arange(int(3 * fs)) / fs
    acc = np.sin(2 * np.pi * 1000.0 * t)
    true = 30000.0 + 10000.0 * t  # 35000 rpm at 0.5 s, 55000 rpm at 2.5 s
    whole = np.sort(waterfall(gui, acc, true, fs, fs, nfft=4096)["frame_rpms"])
    # Frames of 4096 samples begin every 2048 samples; the speed rises, so the sorted frames are in the order of time.
    known = ~((t > 0.5) & (t < 2.5))
    measured = whole[[known[start:start + 4096].all() for start in range(0, t.size - 4095, 2048)]]
    for mode in (RPM_TO_ACC, ACC_TO_RPM, TRIM):
        for label, hole in (("NaN", np.nan), ("0 rpm", 0.0), ("-1000 rpm", -1000.0)):
            st = waterfall(gui, acc, np.where((t > 0.5) & (t < 2.5), hole, true), fs, fs, nfft=4096, mode=mode)
            rpms = np.sort(st["frame_rpms"])
            # 1 rpm: as for the short gap below.
            runner.check(f"2 s without speed ({label}), {mode}: only frames whose speed was measured from end to end are shown",
                         rpms.size == measured.size and np.max(np.abs(rpms - measured)) < 1.0, f"{rpms} rpm, expected {measured}")
            runner.check(f"2 s without speed ({label}), {mode}: the title says where",
                         "the RPM record has no valid speed between 0.50 and 2.50 s: the frames that reach into it are left out" in st["title"],
                         st["title"][-140:])
        st = waterfall(gui, acc, np.where((t > 1.0) & (t < 1.1), np.nan, true), fs, fs, nfft=4096, mode=mode)
        rpms = np.sort(st["frame_rpms"])
        # 1 rpm: the frame lasts 0.5 s, the gap 0.1 s, and a straight line over it is exact for this run-up.
        runner.check(f"A gap shorter than a frame is bridged without a word, {mode}",
                     "WARNING" not in st["title"] and rpms.size == whole.size and np.max(np.abs(rpms - whole)) < 1.0,
                     f"{rpms.size} of {whole.size} frames, {st['title'][-60:]}")
    st = waterfall(gui, acc, np.where((t > 0.75) & (t < 2.0), np.nan, true), fs, fs, nfft=4096, crop=(0.25, 3.0))
    runner.check("With a time window the gap is named in the time of the record", "between 0.75 and 2.00 s" in st["title"], st["title"][-140:])
    st = waterfall(gui, acc, np.where((t > 0.3) & (t < 0.9), np.nan, np.where(t > 2.0, np.nan, true)), fs, fs, nfft=4096)
    runner.check("A gap up to the end of the record is not a gap inside it", "between 0.30 and 0.90 s:" in st["title"], st["title"][-140:])
    st = waterfall(gui, acc, np.where(((t > 0.3) & (t < 0.9)) | ((t > 1.5) & (t < 2.2)), np.nan, true), fs, fs, nfft=4096)
    runner.check("Two gaps are counted", "between 0.30 and 0.90 s and in 1 more:" in st["title"], st["title"][-140:])

    st = waterfall(gui, acc, np.repeat([-1000.0, 0.0, 60000.0], int(fs)), fs, fs, nfft=4096, mode=TRIM)
    rpms = np.asarray(st["frame_rpms"])
    # 1e-6 rpm: rounding of the weighted mean over a frame.
    runner.check("Trim only: standstill and a negative speed carry no frame",
                 np.max(np.abs(rpms - 60000.0)) < 1e-6 and "WARNING" not in st["title"],
                 f"{rpms.min():g} to {rpms.max():g} rpm, {st['title'][-60:]}")

    # A 10 Hz tacho that is silent for 3 s of a run-up from 600 rpm, 180 rpm/s: 2400 rpm at 10 s, 2940 rpm at 13 s.
    t_rpm = np.arange(300) / 10.0
    slow = np.where((t_rpm > 10.0) & (t_rpm < 13.0), np.nan, 600.0 + 180.0 * t_rpm)
    st = waterfall(gui, np.zeros(30 * 1024) + 1e-3, slow, 1024.0, 10.0, nfft=1024)
    rpms = np.asarray(st["frame_rpms"])
    # 20 rpm: up to half a tacho sample (0.05 s, 9 rpm) beside the gap lies on the straight line between its two ends.
    made_up = np.count_nonzero((rpms > 2420.0) & (rpms < 2920.0))
    runner.check("10 Hz tacho, 3 s silent: no frame in between, the gap named", made_up == 0 and "between 10.00 and 13.00 s" in st["title"],
                 f"{made_up} frames, {st['title'][-140:]}")
    slow = np.where(t_rpm == 10.0, np.nan, 600.0 + 180.0 * t_rpm)
    st = waterfall(gui, np.zeros(30 * 1024) + 1e-3, slow, 1024.0, 10.0, nfft=64)
    runner.check("One missing sample of a slow tacho is bridged like a removed outlier", "WARNING" not in st["title"], st["title"][-140:])

    gui.window.chk_wf_cot.setChecked(True)
    try:
        st = waterfall(gui, acc, np.where((t > 0.5) & (t < 2.5), np.nan, true), fs, fs, nfft=4096)
        runner.check("Order tracking over shaft angle is not computed across a gap", "gap" in st["cot_results"].get("warning", ""),
                     str({k: v for k, v in st["cot_results"].items() if k in ("warning", "note")}))
        st = waterfall(gui, acc, true, fs, fs, nfft=4096)
        runner.check("... and is computed without one", "orders" in st["cot_results"], str(list(st["cot_results"])))
    finally:
        gui.window.chk_wf_cot.setChecked(False)


def test_mixed_directions(runner: TestRunner, gui: gui_tests.GuiSession):
    """1 g on the way up and 0.2 g on the way down must not be shown as one machine state without a word."""
    fs = 2048.0
    rpm = np.r_[np.linspace(600.0, 6000.0, int(20 * fs)), np.linspace(6000.0, 600.0, int(20 * fs))]
    gain = np.r_[np.full(int(20 * fs), 1.0), np.full(int(20 * fs), 0.2)]
    acc = gain * np.sin(2 * np.pi * np.cumsum(rpm / 60.0) / fs)
    w = gui.window
    st = waterfall(gui, acc, rpm, fs, fs)
    text = st["stats_text"]
    runner.check("The title says it too, so an exported figure does", "WARNING: the speed turns at" in st["title"], st["title"][-120:])
    shown = text in w.lbl_wf_status.text() and text in w.lbl_waterfall_view_meta.text()
    first = text.split("\n")[0]
    turn = float(first.split(" at ")[1].split(" s")[0]) if " at " in first else np.nan
    runner.check("A run-up and coast-down is named, with its turning point",
                 shown and first.startswith("WARNING") and abs(turn - 20.0) <= 0.3, first)  # a frame lasts 0.5 s
    # Unequal passes: the shorter one must not be dropped as an outlier.
    text = waterfall(gui, acc, rpm, fs, fs, crop=(12.0, 35.0))["stats_text"]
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
        for test in (test_resample_band_limited, test_no_false_lines, test_measured_record, test_order_trace_in_db, test_order_trace_of_a_run_up, test_order_trace_after_a_speed_zoom,
                     test_band_power, test_averaging, test_speed_turning_index, test_speed_cleaning, test_speed_gaps, test_mixed_directions):
            print(f"\n{test.__name__}")
            try:
                test(runner, gui)
            except Exception as exc:
                runner.check(test.__name__, False, repr(exc))
        gui.window.close()
    return 0 if runner.summary() else 1


if __name__ == "__main__":
    sys.exit(main())
