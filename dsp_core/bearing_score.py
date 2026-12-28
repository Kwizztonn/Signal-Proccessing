"""
Bearing fault score on an envelope spectrum.

Backend only: no Qt, no file reading and no application state.

Units: frequencies in Hz, record length in s; the signal keeps the unit of its
source and the score is a ratio (log10), so it has no unit.

References (keys of docs/references.bib)
----------------------------------------
- [SmithRandall2015] W. A. Smith and R. B. Randall, "Rolling element bearing
  diagnostics using the Case Western Reserve University data", Mech. Syst.
  Signal Process. 64-65, 2015, 100-131, doi:10.1016/j.ymssp.2015.04.021
  (envelope lines at the fault frequencies, shifted by slip).
- One slip common to the three harmonics, the limit and the record length were
  measured in this repository: docs/specs/diagnosis.md.
"""

from __future__ import annotations

import numpy as np
from numpy.typing import NDArray

from dsp_core.envelope_kurtogram import compute_envelope_spectrum, compute_fast_kurtogram

__all__ = [
    "BEARING_LIMIT",
    "HALF_WIDTH",
    "N_LEVELS",
    "SCORE_SECONDS",
    "SLIP",
    "kurtogram_band_spectrum",
    "line_score",
]

SLIP = 0.015  # fraction of the fault frequency: rolling elements slip, real lines sit up to ~1-2 % off
BEARING_LIMIT = 0.80  # log10 ratio: highest healthy score of the tuning records, 0.764, rounded up to 0.05
SCORE_SECONDS = 10.0  # s: the score grows with the record length, so the limit holds only up to this
N_LEVELS = 5  # kurtogram depth: the default of the application
HALF_WIDTH = 0.01  # fraction of the shaft speed: half width of the zone skipped around each shaft harmonic


def kurtogram_band_spectrum(x: NDArray[np.float64], fs: float) -> tuple[NDArray[np.float64], NDArray[np.float64]]:
    """
    Return the envelope spectrum of the band with the highest kurtosis [SmithRandall2015].

    Parameters
    ----------
    x : signal, in the unit of its source.
    fs : sampling rate [Hz].

    Returns
    -------
    Frequencies [Hz] and envelope amplitudes [unit of ``x``].
    """
    best = compute_fast_kurtogram(x, fs, n_levels=N_LEVELS)["best_band"]
    envelope = compute_envelope_spectrum(x, fs, band=(best["f_low"], best["f_high"]))
    return envelope["freqs"], envelope["spectrum"]


def line_score(freqs: NDArray[np.float64], spectrum: NDArray[np.float64], fault_hz: float,
               shaft_hz: float) -> tuple[float | None, str]:
    """
    Score the first three harmonics of a fault frequency at one common slip [SmithRandall2015].

    The score is the mean log10(line / local median); of all slips within
    ``SLIP`` whose lines stay clear of the shaft harmonics, the highest counts.

    Parameters
    ----------
    freqs : evenly spaced frequencies from 0 [Hz].
    spectrum : amplitudes at ``freqs``.
    fault_hz : kinematic fault frequency [Hz].
    shaft_hz : shaft speed [Hz].

    Returns
    -------
    The score (``None`` if it cannot be computed) and why it cannot be judged, or "".
    """
    df = freqs[1]
    ks = np.array([1, 2, 3])
    zone = max(HALF_WIDTH * shaft_hz, 2 * df)

    def on_shaft(f: NDArray[np.float64]) -> NDArray[np.bool_]:
        return np.abs(f - shaft_hz * np.rint(f / shaft_hz)) <= zone

    if 3.25 * fault_hz > freqs[-1]:
        return None, "its first three multiples and their surroundings do not fit below half the sampling rate"
    if on_shaft(ks * fault_hz).any():
        return None, "a multiple lies on a shaft harmonic"
    # Half a step of the third harmonic; the middle candidate is slip 0, so at least one stays free of shaft lines.
    slips = np.linspace(-SLIP, SLIP, 2 * int(np.ceil(3 * SLIP * fault_hz / df)) + 1)
    lines = np.outer(ks * fault_hz, 1 + slips)
    bins = np.rint(lines / df).astype(int)
    peaks = np.max([spectrum[bins + j] for j in (-1, 0, 1)], axis=0)
    offsets = [np.abs(freqs - k * fault_hz) for k in ks]
    background = np.array([np.median(spectrum[(offset <= 0.25 * fault_hz) & (offset > SLIP * k * fault_hz)])
                           for k, offset in zip(ks, offsets)])
    scores = np.log10(peaks / background[:, None]).mean(axis=0)
    score, hidden = float(scores[~on_shaft(lines).any(axis=0)].max()), float(scores.max())
    if score <= BEARING_LIMIT < hidden:
        return hidden, "its lines cannot be told from shaft harmonics"
    return score, ""
