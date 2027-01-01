"""
Bearing fault score on the spectrum of the logarithm of the squared envelope.

Backend only: no Qt, no file reading and no application state.

Units: frequencies in Hz, record length in s; the signal keeps the unit of its
source and the score is a ratio (log10), so it has no unit.

References (keys of docs/references.bib)
----------------------------------------
- [SmithRandall2015] W. A. Smith and R. B. Randall, "Rolling element bearing
  diagnostics using the Case Western Reserve University data", Mech. Syst.
  Signal Process. 64-65, 2015, 100-131, doi:10.1016/j.ymssp.2015.04.021
  (envelope lines at the fault frequencies, shifted by slip; method 2 is the prewhitening).
- [Borghesani2013a] doi:10.1016/j.ymssp.2012.11.001 proposed the prewhitening for bearings.  The paper was not
  read; the method is taken from [SmithRandall2015].
- [Borghesani2016] doi:10.1016/j.ymssp.2015.08.014 and [Borghesani2017] doi:10.1016/j.ymssp.2016.12.033 proposed the
  logarithm of the envelope.  Neither paper was read.
- [Antoni2019] J. Antoni and P. Borghesani, "A statistical methodology for the design of condition indicators",
  Mech. Syst. Signal Process. 114, 2019, 290-327, doi:10.1016/j.ymssp.2018.05.012 (Eq. 42-43: the logarithm of the
  envelope is the limit of the best indicator for very impulsive signals).
- One slip common to the three harmonics, the limit and the record length were
  measured in this repository: docs/specs/diagnosis.md.
"""

from __future__ import annotations

from collections.abc import Mapping

import numpy as np
from numpy.typing import NDArray
from scipy import fft

from dsp_core.envelope_kurtogram import extract_bearing_fault_frequencies
from dsp_core.order_lines import amplitude_spectrum, shaft_line

__all__ = [
    "BEARING_LIMIT",
    "HALF_WIDTH",
    "LOG_FLOOR",
    "SCORE_SECONDS",
    "SLIP",
    "Scored",
    "line_score",
    "race_scores",
    "whitened_envelope_spectrum",
]

SLIP = 0.015  # fraction of the fault frequency: rolling elements slip, real lines sit up to ~1-2 % off
# log10 ratio: highest healthy score of the seen records, rounded up to 0.05.  0.690: [Lessmeier2016] N15_M07_F04_K006_6
BEARING_LIMIT = 0.70
LOG_FLOOR = 1e-6  # fraction of the mean squared envelope: keeps the logarithm finite where the envelope is 0
SCORE_SECONDS = 10.0  # s: the score grows with the record length, so the limit holds only up to this
ROUNDING = 1e-12  # median line / highest line: below 1e-16 without noise, above 1e-4 in recordings
HALF_WIDTH = 0.01  # fraction of the shaft speed: half width skipped beside shaft harmonics, at least 2 frequency steps


def whitened_envelope_spectrum(x: NDArray[np.float64], fs: float) -> tuple[NDArray[np.float64], NDArray[np.float64]]:
    """
    Return the spectrum of the log squared envelope of the cepstrum-prewhitened signal, full band.

    Every line of the spectrum is divided by its own magnitude, which leaves only the phases: a strong shaft or gear
    line then weighs no more than any other ([SmithRandall2015] method 2, first proposed by [Borghesani2013a]).
    The logarithm keeps a few hard impacts of another source from outweighing the many of a bearing [Borghesani2016],
    [Borghesani2017], [Antoni2019].

    Parameters
    ----------
    x : signal, any unit.
    fs : sampling rate [Hz].

    Returns
    -------
    Frequencies [Hz] and amplitudes (no unit, they do not depend on the scale of ``x``); all 0 if ``x`` is periodic
    without noise or has fewer than 3 samples.
    """
    spectrum = fft.rfft(x - x.mean())
    magnitude = np.abs(spectrum)
    freqs = np.arange(x.size // 2 + 1) * fs / x.size
    # Whitening would lift lines of pure rounding error to full height, and they score like a bearing defect.
    # Two samples have only the line at half the rate, which has no phase.
    if x.size < 3 or np.median(magnitude) <= ROUNDING * magnitude.max():
        return freqs, np.zeros(freqs.size)
    white = np.divide(spectrum, magnitude, out=np.zeros_like(spectrum), where=magnitude > 0)
    white[0] = 0  # rounding noise of the removed mean
    if x.size % 2 == 0:
        white[-1] = 0  # the line at half the rate has no phase
    squared = np.abs(fft.ifft(white, x.size)) ** 2  # without negative frequencies the signal is analytic
    log_envelope = np.log(squared + LOG_FLOOR * squared.mean())
    return freqs, np.abs(fft.rfft(log_envelope - log_envelope.mean()))


def line_score(freqs: NDArray[np.float64], spectrum: NDArray[np.float64], fault_hz: float,
               shaft_hz: float) -> tuple[float | None, str]:
    """
    Score the lines at the first three harmonics of a fault frequency [SmithRandall2015].

    One slip common to the three harmonics was measured in this repository
    (docs/specs/diagnosis.md).  The score is the mean log10(line / local median); of all slips within
    ``SLIP`` whose lines stay clear of the shaft harmonics, the highest counts.

    Parameters
    ----------
    freqs : evenly spaced frequencies from 0 [Hz].
    spectrum : amplitudes at ``freqs``.
    fault_hz : kinematic fault frequency [Hz], > 0.
    shaft_hz : shaft speed [Hz], > 0.

    Returns
    -------
    The score (``None`` if it cannot be computed) and why it cannot be judged, or "".
    A number returned together with a reason is the score of the excluded lines;
    do not compare it with ``BEARING_LIMIT``.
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
    # At most one frequency step of the third harmonic apart; the middle candidate is slip 0, so one is always clear.
    slips = np.linspace(-SLIP, SLIP, 2 * int(np.ceil(3 * SLIP * fault_hz / df)) + 1)
    lines = np.outer(ks * fault_hz, 1 + slips)
    bins = np.rint(lines / df).astype(int)
    peaks = np.max([spectrum[bins + j] for j in (-1, 0, 1)], axis=0)
    offsets = [np.abs(freqs - k * fault_hz) for k in ks]
    background = np.array([np.median(spectrum[(offset <= 0.25 * fault_hz) & (offset > SLIP * k * fault_hz)])
                           for k, offset in zip(ks, offsets)])
    if not (np.all(peaks > 0) and np.all(background > 0)):  # false for NaN too
        return None, "its spectrum is zero or missing around a multiple"
    scores = np.log10(peaks / background[:, None]).mean(axis=0)
    score, hidden = float(scores[~on_shaft(lines).any(axis=0)].max()), float(scores.max())
    if score <= BEARING_LIMIT < hidden:
        return hidden, "its lines cannot be told from shaft harmonics"
    return score, ""


Scored = tuple[str, float | None, str]  # line and its frequency, score, reason why it is not judged


def race_scores(x: NDArray[np.float64], fs: float, entered_hz: float, bearing: Mapping[str, float],
                 rpm_measured: bool) -> tuple[list[Scored], dict[str, float], float, bool]:
    """
    Score outer race, inner race and ball of a record; also return the bearing rates [Hz], the shaft speed
    [Hz] and whether that speed is sure.

    Everything comes from the first ``SCORE_SECONDS`` of ``x`` and the shaft speed found in them, or
    ``entered_hz`` itself if it was measured: the highest line near it may be of another source.
    """
    first = x[:round(SCORE_SECONDS * fs)]
    line = None if rpm_measured else shaft_line(*amplitude_spectrum(first, fs), entered_hz)
    shaft_hz = line.hz if line else entered_hz
    rates = extract_bearing_fault_frequencies(60 * shaft_hz, **bearing)
    freqs, spectrum = whitened_envelope_spectrum(first, fs)
    scored = [(f"{name} {hz:.1f} Hz", *line_score(freqs, spectrum, hz, shaft_hz))
              for name, hz in (("BPFO", rates["BPFO"]), ("BPFI", rates["BPFI"]), ("2×BSF", 2 * rates["BSF"]))]
    return scored, rates, shaft_hz, rpm_measured or line is not None
