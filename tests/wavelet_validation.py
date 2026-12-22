"""
wavelet_validation.py
─────────────────────────────────────────────────────────────────────────────
General sanity check of ``dsp_core.wavelet_core`` on analytic signals: amplitude
calibration, false low-frequency readings, input checks, energy balance.
The main evidence is ``wavelet_real_data_validation.py`` (published recordings);
``wavelet_validation_v2.py`` keeps the ridge, transient and denoising checks.

Units: Hz, s; amplitudes in the unit of the input.

USAGE
-----
    python tests/wavelet_validation.py --no-show
"""

from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Callable

import numpy as np

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from dsp_core.wavelet_core import (  # noqa: E402
    auto_cwt_frequencies,
    compute_cwt_scalogram,
    compute_dwt_band_energies,
    compute_dwt_multilevel,
    dwt_band_frequencies,
    dwt_denoise,
)
from tests.envelope_validation import TestRunner  # noqa: E402

FS_HZ = 12000.0
N_SAMPLES = 48000  # 4 s, so that every wavelet of the tab fits at 10 Hz
MORLETS = ("cmor1.0-1.0", "cmor1.5-1.0", "cmor1.5-3.0")  # the choices of the Wavelet tab


def tone(freq_hz: float, peak: float = 1.0) -> np.ndarray:
    return peak * np.sin(2.0 * np.pi * freq_hz * np.arange(N_SAMPLES) / FS_HZ)


def raises_value_error(call: Callable[[], object], text: str) -> tuple[bool, str]:
    """Tell whether ``call`` raises a ValueError whose message contains ``text``."""
    try:
        call()
    except ValueError as exc:
        return text in str(exc), str(exc)
    return False, "no error"


def test_cwt_amplitude(runner: TestRunner) -> None:
    for wavelet in MORLETS:
        reads = []
        for freq_hz in (10.0, 50.0, 200.0, 1000.0, 3000.0, 4800.0):
            _, _, mag = compute_cwt_scalogram(tone(freq_hz, 2.5), FS_HZ, [freq_hz], wavelet)
            reads.append(float(mag[0, N_SAMPLES // 2]))
        # Mid-record the wavelet lies fully inside the signal, so only the 1e-7 tail cut remains.
        runner.check(f"{wavelet}: tone reads its peak amplitude from 10 Hz to 0.8 Nyquist",
                     np.allclose(reads, 2.5, rtol=1e-4), ", ".join(f"{r:.5f}" for r in reads) + " (expected 2.5)")


def test_cwt_has_no_false_low_frequency_rows(runner: TestRunner) -> None:
    """A tabulated wavelet repeats its response at high multiples of the row frequency."""
    freqs = np.linspace(5.0, 60.0, 1101)
    _, _, mag = compute_cwt_scalogram(tone(3000.0), FS_HZ, freqs)
    worst = float(mag[:, N_SAMPLES // 2].max())
    # The Morlet response 50 octave-widths away is zero; 1e-6 leaves room for round-off and the record ends.
    runner.check("3 kHz tone leaves the 5-60 Hz rows empty", worst < 1e-6, f"largest false reading {worst:.2e}")


def test_cwt_ignores_offset(runner: TestRunner) -> None:
    """The zero padding would turn a sensor offset into a step at both record ends."""
    x = tone(100.0)
    difference = np.abs(compute_cwt_scalogram(x + 5.0, FS_HZ)[2] - compute_cwt_scalogram(x, FS_HZ)[2]).max()
    # Round-off of an offset of 5 in double precision.
    runner.check("A constant offset does not change the scalogram", difference < 1e-9, f"{difference:.1e}")


def test_cwt_peak_hold(runner: TestRunner) -> None:
    x = 0.01 * np.random.default_rng(0).standard_normal(N_SAMPLES)
    x[7003] += 5.0
    full_f, full_t, full = compute_cwt_scalogram(x, FS_HZ)
    freqs, times, held = compute_cwt_scalogram(x, FS_HZ, max_columns=500)
    runner.check("Peak hold keeps the frequency grid and limits the columns",
                 np.array_equal(freqs, full_f) and held.shape == (freqs.size, times.size) and times.size <= 500,
                 f"{full.shape} -> {held.shape}")
    # Rows are computed at a reduced rate when they are band-limited, hence 0.5 % instead of equality.
    runner.check("Peak hold keeps the maximum of every row", np.allclose(held.max(axis=1), full.max(axis=1), rtol=0.005),
                 f"largest deviation {np.max(np.abs(held.max(axis=1) / full.max(axis=1) - 1)):.2%}")
    top = full_t[np.argmax(full[-1])], times[np.argmax(held[-1])]
    runner.check("Peak hold keeps the time of an impact", abs(top[0] - top[1]) <= times[1] - times[0],
                 f"{top[0]:.4f} s and {top[1]:.4f} s")
    short = compute_cwt_scalogram(x[:300], FS_HZ, max_columns=500)[2]
    runner.check("A record shorter than max_columns is returned sample by sample", short.shape[1] == 300, str(short.shape))


def test_cwt_input_checks(runner: TestRunner) -> None:
    good = tone(100.0)
    bad = good.copy()
    bad[5] = np.nan
    cases: list[tuple[str, Callable[[], object], str]] = [
        ("NaN sample", lambda: compute_cwt_scalogram(bad, FS_HZ), "NaN"),
        ("empty signal", lambda: compute_cwt_scalogram([], FS_HZ), "at least one sample"),
        ("2-D signal", lambda: compute_cwt_scalogram(np.ones((4, 4)), FS_HZ), "one-dimensional"),
        ("4-sample signal", lambda: compute_cwt_scalogram(good[:4], FS_HZ), "too short"),
        ("zero fs", lambda: compute_cwt_scalogram(good, 0.0), "fs"),
        ("row above Nyquist", lambda: compute_cwt_scalogram(good, FS_HZ, [100.0, 7000.0]), "Nyquist"),
        ("row at 0 Hz", lambda: compute_cwt_scalogram(good, FS_HZ, [0.0, 100.0]), "Nyquist"),
        ("uncalibrated wavelet", lambda: compute_cwt_scalogram(good, FS_HZ, [100.0], "mexh"), "cmor"),
        ("zero columns", lambda: compute_cwt_scalogram(good, FS_HZ, max_columns=0), "max_columns"),
        ("zero voices", lambda: auto_cwt_frequencies(FS_HZ, N_SAMPLES, voices_per_octave=0), "voices_per_octave"),
    ]
    for name, call, text in cases:
        runner.check(f"CWT rejects: {name}", *raises_value_error(call, text))


def test_dwt(runner: TestRunner) -> None:
    good = tone(100.0)
    bad = good.copy()
    bad[5] = np.inf
    for name, call, text in (
        ("DWT rejects an infinite sample", lambda: compute_dwt_multilevel(bad), "infinite"),
        ("DWT rejects too many levels", lambda: compute_dwt_multilevel(good[:200], "db4", 9), "level"),
        ("DWT rejects level 0", lambda: compute_dwt_multilevel(good, "db4", 0), "level"),
        ("Denoising rejects a NaN sample", lambda: dwt_denoise(bad), "infinite"),
        ("Denoising rejects too many levels", lambda: dwt_denoise(good[:200], "sym8", 9), "level"),
        ("Denoising rejects an unknown rule", lambda: dwt_denoise(good, method="magic"), "magic"),
    ):
        runner.check(name, *raises_value_error(call, text))

    x = np.random.default_rng(1).standard_normal(N_SAMPLES)
    energies = compute_dwt_band_energies(compute_dwt_multilevel(x, "db4", 6))
    # Orthogonal wavelet: only the mirrored samples at the record ends add energy (a few of 48000).
    runner.check("DWT band energies add up to the signal energy", abs(energies.sum() / np.sum(x**2) - 1) < 0.005,
                 f"ratio {energies.sum() / np.sum(x**2):.5f}")
    bands = dwt_band_frequencies(FS_HZ, 6, 6)
    runner.check("DWT bands tile 0 to fs/2", bands[0][1] == 0.0 and bands[-1][2] == FS_HZ / 2
                 and all(a[2] == b[1] for a, b in zip(bands, bands[1:])), str([b[0] for b in bands]))
    runner.check("Denoising an all-zero record returns zeros", not np.any(dwt_denoise(np.zeros(4096))), "")


def main() -> int:
    parser = argparse.ArgumentParser(description="Sanity check of the wavelet backend on analytic signals")
    parser.add_argument("--no-show", action="store_true", help="accepted for suite consistency; no figures are made")
    parser.parse_args()
    runner = TestRunner()
    for test in (test_cwt_amplitude, test_cwt_has_no_false_low_frequency_rows, test_cwt_peak_hold,
                 test_cwt_ignores_offset, test_cwt_input_checks, test_dwt):
        print(f"\n{test.__name__}")
        try:
            test(runner)
        except Exception as exc:
            runner.check(test.__name__, False, repr(exc))
    return 0 if runner.summary() else 1


if __name__ == "__main__":
    raise SystemExit(main())
