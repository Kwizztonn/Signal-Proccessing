"""Signals of the waterfall: acceleration on a slower time base, and the direction of the speed.

Units: rates in Hz, speeds in rpm, the acceleration in the unit it comes in.
"""
from __future__ import annotations

from fractions import Fraction

import numpy as np
from numpy.typing import NDArray
from scipy.signal import firwin, kaiserord, resample_poly

__all__ = ["SPEED_REVERSAL", "USABLE_BAND", "resample_band_limited", "runs_longer_than", "speed_turning_index"]

USABLE_BAND = 0.84
"""Share of the new band (half of the new rate) that keeps its amplitude; above it the lines fade out."""
STOPBAND_DB = 60.0

SPEED_REVERSAL = 0.10
"""Share of the top speed by which the speed must first change and then come back to count as two passes.

Own choice: far above the ripple of a tacho signal, below the coast-downs that are recorded on purpose.
"""


def resample_band_limited(y: NDArray[np.float64], fs_src: float, fs_dst: float) -> NDArray[np.float64]:
    """Bring a finite signal from ``fs_src`` to the lower rate ``fs_dst``; both start at the same instant.

    Everything above ``fs_dst / 2`` is removed first: a slower series cannot hold it and would show it at a wrong,
    lower frequency (aliasing). The filter is a linear-phase FIR low-pass, applied without delay, that is 60 dB down at
    ``fs_dst / 2``. Decimation by a ratio of whole numbers: [Crochiere1981].
    """
    if not (np.isfinite(fs_src) and np.isfinite(fs_dst) and 0.0 < fs_dst < fs_src):
        raise ValueError(f"The new rate must be positive and below the old one, got {fs_src} Hz to {fs_dst} Hz.")
    # shortcut: `down` is held near 1e5 so that the filter stays below 5 million taps. A ratio that needs more is wrong
    # by less than 1e-5 of its value, 1 ms in 100 s; upgrade to a fractional-delay filter if that ever matters.
    ratio = Fraction(fs_src / fs_dst).limit_denominator(max(1, int(1e5 * fs_dst / fs_src)))
    down, up = ratio.numerator, ratio.denominator
    if down == up:
        return np.array(y, dtype=np.float64)
    taps, beta = kaiserord(STOPBAND_DB, (1.0 - USABLE_BAND) / down)
    low_pass = firwin(taps | 1, 0.5 * (1.0 + USABLE_BAND) / down, window=("kaiser", beta))
    return resample_poly(np.asarray(y, dtype=np.float64), up, down, window=low_pass, padtype="line")


def speed_turning_index(rpms: NDArray[np.float64]) -> int | None:
    """Index of the first turning point between a run-up and a coast-down, None if the speed goes one way only.

    ``rpms`` are finite speeds in time order. Changes smaller than ``SPEED_REVERSAL`` times the top speed are ignored.
    """
    y = np.asarray(rpms, dtype=np.float64)
    if y.size == 0:
        return None
    limit = SPEED_REVERSAL * float(np.max(np.abs(y)))
    rises, falls = (s * y - np.minimum.accumulate(s * y) > limit for s in (1.0, -1.0))
    if not (rises.any() and falls.any()):
        return None
    if np.argmax(falls) < np.argmax(rises):
        y = -y
    back = int(np.argmax(np.maximum.accumulate(y) - y > limit))
    return int(np.argmax(y[:back]))


def runs_longer_than(mask: NDArray[np.bool_], length: int) -> list[tuple[int, int]]:
    """Return (first index, index after the last) of every run of True in ``mask`` that is longer than ``length`` samples."""
    edges = np.flatnonzero(np.diff(np.r_[False, mask, False]))
    return [(int(first), int(end)) for first, end in zip(edges[::2], edges[1::2]) if end - first > length]
