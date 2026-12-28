"""
diagnosis_validation.py
─────────────────────────────────────────────────────────────────────────────
General check of ``dsp_core.bearing_score`` on artificial spectra and one
synthetic signal.  The evidence on measured recordings is in
``real_data_validation.py``.

Units: Hz, s; the score is a ratio (log10), so it has no unit.

USAGE
-----
    python tests/diagnosis_validation.py
"""

from __future__ import annotations

import argparse
import os
import sys

import numpy as np

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from dsp_core.bearing_score import BEARING_LIMIT, kurtogram_band_spectrum, line_score  # noqa: E402
from tests.envelope_validation import TestRunner  # noqa: E402

FREQS = np.linspace(0.0, 1000.0, 10001)  # 0.1 Hz step
SHAFT_HZ = 30.0
HIDDEN = "its lines cannot be told from shaft harmonics"
NO_DATA = "its spectrum is zero or missing around a multiple"


def spectrum_with(lines_hz: list[float], height: float) -> np.ndarray:
    """Return a floor of 1 on ``FREQS`` with ``height`` at each of ``lines_hz`` [Hz]."""
    spectrum = np.ones_like(FREQS)
    spectrum[np.rint(np.array(lines_hz) / FREQS[1]).astype(int)] = height
    return spectrum


def test_line_score(runner: TestRunner) -> None:
    print("\nBearing score on artificial spectra")
    cases = [  # name, fault [Hz], lines [Hz], height, expected score, expected reason
        ("three lines with one slip", 107.0, [k * 107.0 * 1.01 for k in (1, 2, 3)], 10.0, 1.0, ""),
        ("lines with different slips do not add up", 107.0, [107.0 * 1.01, 214.0 * 0.99, 321.0 * 1.01], 10.0,
         2.0 / 3.0, ""),
        ("fault on a shaft harmonic", 90.0, [], 1.0, None, "a multiple lies on a shaft harmonic"),
        ("third harmonic beyond the spectrum", 313.0, [], 1.0, None,
         "its first three multiples and their surroundings do not fit below half the sampling rate"),
        ("shaft lines beside the fault are not counted", 90.6, [90.0, 180.0, 270.0], 100.0, 2.0, HIDDEN),
        ("fault lines hidden by shaft harmonics", 90.6, [k * 90.6 * 0.995 for k in (1, 2, 3)], 10.0, 1.0, HIDDEN),
        ("no line beside a shaft harmonic", 90.6, [], 1.0, 0.0, ""),
    ]
    spectra = [(name, fault_hz, spectrum_with(lines, height), expected, why)
               for name, fault_hz, lines, height, expected, why in cases]
    zero_block = np.where((FREQS >= 100.0) & (FREQS <= 120.0), 0.0, 1.0)
    spectra += [("all-zero spectrum", 107.0, np.zeros_like(FREQS), None, NO_DATA),
                ("zero from 100 to 120 Hz", 107.0, zero_block, None, NO_DATA)]
    for name, fault_hz, spectrum, expected, why in spectra:
        score, reason = line_score(FREQS, spectrum, fault_hz, SHAFT_HZ)
        # The result is a mean of the logarithms of 1, 10 or 100, exact but for rounding.
        same = score is expected if expected is None or score is None else abs(score - expected) < 1e-12
        # The score that goes with HIDDEN is the one of the hidden lines.
        runner.check(name, same and reason == why, f"score {score}, reason {reason!r}")


def test_kurtogram_band_spectrum(runner: TestRunner) -> None:
    print("\nSynthetic impacts at 107 Hz ringing at 3 kHz")
    fs, fault_hz = 12000.0, 107.0
    t = np.arange(int(4 * fs)) / fs
    since = (t * fault_hz % 1.0) / fault_hz  # time since the last impact [s]
    impacts = np.exp(-since * 800.0) * np.sin(2 * np.pi * 3000.0 * since)
    x = impacts + 0.15 * np.random.default_rng(1).standard_normal(t.size)
    score, reason = line_score(*kurtogram_band_spectrum(x, fs), fault_hz, SHAFT_HZ)
    runner.check("the impact rate scores above the limit", not reason and score > BEARING_LIMIT, f"score {score:.2f}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check the diagnosis backend")
    parser.add_argument("--no-show", action="store_true", help="Accepted like in the other suites; no figures are made")
    parser.parse_args(argv)

    runner = TestRunner()
    test_line_score(runner)
    test_kurtogram_band_spectrum(runner)
    return 0 if runner.summary() else 1


if __name__ == "__main__":
    raise SystemExit(main())
