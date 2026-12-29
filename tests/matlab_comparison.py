#!/usr/bin/env python3
"""Compare the basic calculations of TRDSP with the MATLAB functions of the same name, on measured records.

matlab_reference.m computes the references with pwelch, spectrogram, butter, filtfilt, hilbert, resample and fft.
It runs in MATLAB (Signal Processing Toolbox) or, without a licence, in GNU Octave (packages signal and control),
which implements the same functions independently. The limits were set before the first run.

    python tests/matlab_comparison.py             # MATLAB if it is installed, otherwise GNU Octave
    python tests/matlab_comparison.py --octave    # GNU Octave even if MATLAB is installed
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import Son_wth_logo_alphav1 as trdsp  # noqa: E402
from dsp_core.envelope_kurtogram import compute_envelope_spectrum  # noqa: E402
from dsp_core.order_filter import isolate_order  # noqa: E402
from dsp_core.waterfall_signals import resample_band_limited  # noqa: E402
from dsp_core.wavelet_core import compute_cwt_scalogram  # noqa: E402
from scipy.io import loadmat, savemat  # noqa: E402
from tests.basic_calculations_validation import car_record  # noqa: E402
from tests.envelope_validation import TestRunner  # noqa: E402
from tests.real_data_validation import CWRU_FS_HZ, REPO_ROOT, TORINO_FS_HZ, _fetch_cwru, _fetch_torino  # noqa: E402

TESTS = os.path.dirname(os.path.abspath(__file__))
OVERLAP_PCT = 75.0
ORDER, HALF_WIDTH, PER_REV, WAVELET = 5.0, 0.25, 512, "cmor1.5-1.0"


def records() -> dict[str, tuple[np.ndarray, float, float, tuple[float, float], int]]:
    """Name -> 5 s of acceleration in g, sampling rate, shaft speed in rpm, filter band in Hz, NFFT (one of them odd)."""
    cache = os.path.join(REPO_ROOT, "real_data_cache")
    cwru = loadmat(_fetch_cwru(105, cache))["X105_DE_time"].ravel()
    torino = loadmat(_fetch_torino("C0A_300_505_1", cache))["C0A_300_505_1"][:, 1] / 9.80665
    found = {"CWRU 105": (cwru, CWRU_FS_HZ, 1797.0, (1000.0, 3000.0), 4096),
             "Torino C0A 300 Hz": (torino, TORINO_FS_HZ, 17000.0, (2000.0, 8000.0), 4095),
             "Car": (car_record(), 25600.0, 3000.0, (50.0, 2000.0), 4096)}
    return {k: (np.asarray(x, dtype=np.float64)[: int(5 * fs)], fs, *rest) for k, (x, fs, *rest) in found.items()}


def reference(program: str, inputs: dict) -> dict[str, np.ndarray]:
    with tempfile.TemporaryDirectory() as folder:
        paths = [os.path.join(folder, name) for name in ("in.mat", "out.mat")]
        savemat(paths[0], inputs)
        call = "cd('{}'); matlab_reference('{}', '{}')".format(*(p.replace("'", "''") for p in (TESTS, *paths)))
        flag = "-batch" if os.path.basename(program).startswith("matlab") else "--eval"
        subprocess.run([program, flag, call], check=True, capture_output=True, text=True)
        return {k: np.squeeze(v) for k, v in loadmat(paths[1]).items() if not k.startswith("__")}


def compare(runner: TestRunner, name: str, x: np.ndarray, fs: float, rpm: float, band: tuple[float, float], nfft: int, program: str) -> None:
    hop = int(round(nfft * (1.0 - OVERLAP_PCT / 100.0)))
    speed = np.linspace(rpm, 2.0 * rpm if rpm < 10000 else 1.2 * rpm, x.size)
    rows = np.array([20.0, 100.0, 500.0, 0.2 * fs])
    fade = np.minimum(1.0, np.minimum(np.arange(x.size), np.arange(x.size)[::-1]) / (0.5 * fs))
    fade = np.sin(0.5 * np.pi * fade) ** 2
    faded = fade * (x - np.average(x, weights=fade))  # mean 0, so that removing the mean leaves the ends at 0
    top = min(20.0, 0.35 * fs * 60.0 / speed[-1])
    orders, amplitude, _ = trdsp.compute_order_tracking_spectrum(x, speed, fs, PER_REV, top)
    ref = reference(program, {"x": x, "fs": fs, "nfft": float(nfft), "hop": float(hop), "band": band, "order": ORDER,
                              "half_width": HALF_WIDTH, "rpm": rpm, "speed": speed, "per_rev": float(PER_REV), "rows": rows,
                              "B": 1.5, "C": 1.0, "frames": np.arange(1.0, 41.0),
                              "faded": faded, "points": float(round(PER_REV / orders[1]))})
    print(f"\n{name}, reference: {ref['program']}")

    def check(what: str, got: np.ndarray, want: np.ndarray, limit: float, cut: int = 0) -> None:
        """Largest difference relative to the largest value; ``cut`` samples at each end are left out."""
        part = slice(cut, -cut or None)
        off = np.inf if np.shape(got) != np.shape(want) else np.max(np.abs(got - want)[..., part]) / np.max(np.abs(want))
        runner.check(f"{name}: {what}", off <= limit, f"{off:.1e}, limit {limit:.0e}")

    exact = 1e-10  # the same formula: only rounding may differ
    worker = trdsp.PlotWorker({"amp_conv": "Peak", "window_kind": "periodic", "fs": fs, "signal_kind": "vel", "use_filtered": False, "crop": False, "t0": 0.0, "t1": 0.0, "skip_first": False,
                               "velocity_highpass_hz": 10.0})
    spectrum = {out: trdsp.compute_avg_spectrum_from_signal(x, fs, nfft, OVERLAP_PCT, out, "Linear", "Peak", "acc")[1]
                for out in ("PSD", "ASD", "Power", "Amplitude")}
    check("averaged spectrum, PSD (pwelch)", spectrum["PSD"], ref["psd"], exact)
    check("averaged spectrum, ASD (pwelch)", spectrum["ASD"], np.sqrt(ref["psd"]), exact)
    check("averaged spectrum, Power (pwelch)", spectrum["Power"], ref["power"], exact)
    inner = slice(1, -1 if nfft % 2 == 0 else None)  # 0 Hz and fs / 2 have no peak-to-RMS factor
    check("averaged spectrum, Amplitude (pwelch)", spectrum["Amplitude"][inner], np.sqrt(2.0 * ref["power"][inner]), exact)
    _, _, frames = worker._compute_stft(x, fs, nfft, OVERLAP_PCT, "Amplitude", "Linear", "acc")
    # Octave leaves out the line at fs / 2 and may pad one more frame at the end; the first 40 frames are whole.
    lines = min(ref["frames"].shape[0], frames.shape[0] - 1 + nfft % 2)
    check("STFT frames (spectrogram)", frames[1:lines, :40], ref["frames"][1:lines], exact)
    stats = np.array([np.sqrt(np.mean(x**2)), np.max(np.abs(x)), np.ptp(x)])
    shown = [float(p.split("=")[1].split()[0]) for p in worker._time_stats_text("", x, "acc").split(",")]
    check("RMS, peak, peak to peak", np.array(shown), stats, 1e-4)  # the text has five digits
    check("RMS, peak, peak to peak in the reference", stats, ref["stats"], exact)

    edge = int(0.5 * fs)  # filtfilt pads the ends of a record in its own way
    for kind, key, cuts in (("lowpass", "low", (band[1], None)), ("highpass", "high", (band[0], None)), ("bandpass", "band", band),
                            ("bandstop", "stop", band)):
        got = worker._apply_custom_butterworth_zero_phase(x, fs, kind, 4, *cuts)
        check(f"Butterworth {kind} (butter, filtfilt)", got, ref[key], 1e-6, edge)
    # The band is taken from a record faded in and out: filtfilt pads a cut end in its own way, and hilbert() would spread that
    # difference over the whole record. What is left at the ends stays in the spectrum of the envelope, hence 1e-5 there.
    for what, key, signal, used, limits in (("envelope", "envelope", x, None, (exact, exact)),
                                            ("envelope of the band", "band_envelope", faded, band, (1e-6, 1e-5))):
        found = compute_envelope_spectrum(signal, fs, used)
        check(f"{what} (hilbert)", found["envelope"], ref[key], limits[0], edge if used else 0)
        lines = ref[key + "_spectrum"]
        check(f"spectrum of the {what} (hilbert, fft)", found["spectrum"][1:lines.size + 1], lines, limits[1])
    check("velocity (fft, butter, filtfilt)", worker._get_processed_signal(x, name), ref["velocity"], 1e-6, 2 * edge)
    order_band = isolate_order(x, np.full(x.size, rpm), fs, ORDER, HALF_WIDTH)
    check("order band at constant speed (hilbert, butter, filtfilt)", order_band, ref["order_band"], 1e-3, 2 * edge)

    lines = slice(np.searchsorted(orders, 0.5), None)
    check(f"order spectrum up to order {top:.3g} (resample, interp1, fft)", amplitude[lines], ref["order_spectrum"][: orders.size][lines], 0.01)
    magnitude = compute_cwt_scalogram(x, fs, rows, WAVELET)[2]
    # 1e-5: the closed form leaves out the response at negative frequencies, exp(-1.5 pi^2) = 4e-7 of the peak.
    for f, got, want in zip(rows, magnitude, ref["cwt"]):
        check(f"wavelet transform at {f:g} Hz (convolution with the Morlet wavelet)", got, want, 1e-5)
    # The two anti-alias filters differ near fs / 4, so the comparison ends at 80 % of it.
    half = resample_band_limited(x, fs, fs / 2.0)
    cut = slice(0, int(0.8 * half.size / 2))
    a, b = (np.fft.rfft(v * np.hanning(v.size))[cut] for v in (half, ref["half"][: half.size]))
    runner.check(f"{name}: half the sampling rate (resample)", np.max(np.abs(a - b)) < 0.01 * np.max(np.abs(b)),
                 f"{np.max(np.abs(a - b)) / np.max(np.abs(b)):.1e}, limit 1e-02")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--octave", action="store_true", help="use GNU Octave even if MATLAB is installed")
    parser.add_argument("--no-show", action="store_true", help="accepted for suite consistency; no figures are made")
    args = parser.parse_args()
    program = (None if args.octave else shutil.which("matlab")) or shutil.which("octave-cli")
    if program is None:
        print("NOT RUN: neither MATLAB nor GNU Octave (octave-cli) was found.")
        return 2
    runner = TestRunner()
    for name, record in records().items():
        compare(runner, name, *record, program)
    return 0 if runner.summary() else 1


if __name__ == "__main__":
    sys.exit(main())
