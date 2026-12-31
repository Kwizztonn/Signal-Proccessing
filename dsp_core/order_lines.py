"""
Lines at multiples of the shaft speed in the amplitude spectrum of one record or a part of it.

Backend only: no Qt, no file reading and no application state.  Units: frequencies in Hz, orders as
multiples of the shaft speed; amplitudes are peak values in the unit of the signal.

The limits and the measurements behind them: docs/specs/diagnosis.md.

References (keys of docs/references.bib)
----------------------------------------
- [Yu2009]: the exact 1/2x line of looseness and rub.
- [Yu2019]: oil whirl lies below 1/2x.
- [Gasior2004]: line frequency from a parabola through the logarithms of three points of a windowed spectrum.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray
from scipy.fft import next_fast_len
from scipy.signal import find_peaks

from rotating_machinery_core import get_window_and_corrections, single_sided_spectrum

__all__ = [
    "HALF_ORDER_REVOLUTIONS",
    "LINE_RATIO",
    "NEIGHBOUR",
    "ORDERS",
    "ORDER_WIDTH",
    "SAME_LINE",
    "Line",
    "amplitude_spectrum",
    "half_order",
    "is_order",
    "order_amplitudes",
    "order_line",
    "second_line",
    "shaft_line",
]

ORDERS = (1, 2, 3, 4, 5, 6)  # multiples of the shaft speed that the rows use
LINE_RATIO = 5.0  # line / median around it: random noise reaches it at one frequency with probability 2^-25
NEIGHBOUR = 0.05  # line / strongest line around it: the highest side lobe of a Hann line is 0.027 of the line
HALF_ORDER_REVOLUTIONS = 150  # a Hann line is then +-0.013 orders wide: oil whirl at 0.48x stays apart from 1/2x
# Half width of the search range of k x, fraction of k x: covers small speed changes and the error of the found speed.
ORDER_WIDTH = 0.01
# Distance of a line from k x, fraction of k x, up to which it counts as k x: a speed that drifts by 0.3 % within a
# record moves the highest peak by more than 3 frequency steps, but not by more than this.
SAME_LINE = 0.002

_Array = NDArray[np.float64]


@dataclass(frozen=True)
class Line:
    """
    A spectral line: frequency [Hz], amplitude and median amplitude around it [unit of the signal].

    ``hz`` is interpolated between the frequencies of the spectrum, ``height`` is the value at the nearest one.
    """

    hz: float
    height: float
    floor: float


def amplitude_spectrum(x: _Array, fs: float) -> tuple[_Array, _Array]:
    """Return frequencies [Hz] and peak amplitudes [unit of ``x``]: mean removed, Hann, padded to 4 times."""
    window = get_window_and_corrections("hann", x.size, fs)["w"]
    nfft = next_fast_len(4 * x.size, real=True)
    freqs, spectrum, _ = single_sided_spectrum(x - x.mean(), fs, window, nfft, amplitude_mode="peak")
    return freqs, spectrum


def _find_line(freqs: _Array, spectrum: _Array, centre_hz: float, half_hz: float, reach_hz: float) -> Line | None:
    """Return the highest peak within ``half_hz``, ``None`` if it does not stand out of the ``reach_hz`` around it."""
    near = np.abs(freqs - centre_hz) <= reach_hz
    hz, height = freqs[near], spectrum[near]
    inside = np.abs(hz - centre_hz) <= half_hz
    peaks = find_peaks(height)[0]
    peaks = peaks[inside[peaks]]
    if not peaks.size:
        return None
    best = peaks[np.argmax(height[peaks])]
    floor = np.median(height[~inside])
    if height[best] < max(LINE_RATIO * floor, NEIGHBOUR * height.max()):
        return None
    # [Gasior2004]; a noise-free spectrum has neighbours that are exactly 0, or as high as the line.
    left, top, right = np.log(np.maximum(height[best - 1:best + 2], np.finfo(np.float64).tiny))
    bend = left - 2 * top + right
    shift = 0.5 * (left - right) / bend if bend else 0.0  # in steps of ``freqs``, -0.5 to 0.5
    return Line(float(hz[best] + shift * (hz[1] - hz[0])), float(height[best]), float(floor))


def shaft_line(freqs: _Array, spectrum: _Array, entered_hz: float) -> Line | None:
    """Return the 1x line within 2 % of the entered speed [Hz], compared with 0.1 orders on both sides."""
    return _find_line(freqs, spectrum, entered_hz, 0.02 * entered_hz, 0.1 * entered_hz)


def second_line(freqs: _Array, spectrum: _Array, line: Line, step_hz: float) -> float | None:
    """
    Return the frequency [Hz] of the strongest line within 4 % of the 1x ``line`` that could be 1x itself.

    ``step_hz`` = 1 / record length.  Closer than two steps a Hann window separates two lines only at some phases.
    """
    peaks = find_peaks(spectrum, height=max(NEIGHBOUR * line.height, LINE_RATIO * line.floor))[0]
    distance = np.abs(freqs[peaks] - line.hz)
    peaks = peaks[(distance > 2 * step_hz) & (distance <= 0.04 * line.hz)]
    return float(freqs[peaks[np.argmax(spectrum[peaks])]]) if peaks.size else None


def half_order(freqs: _Array, spectrum: _Array, shaft_hz: float, revolutions: float,
               speed_found: bool) -> tuple[bool | None, str]:
    """Search a line at 0.49-0.51 orders [Yu2009], [Yu2019], compared with 0.25-0.75; ``None`` = cannot be judged."""
    if revolutions < HALF_ORDER_REVOLUTIONS:
        return None, f"½× not searched ({int(revolutions)} of {HALF_ORDER_REVOLUTIONS} revolutions)"
    line = _find_line(freqs, spectrum, 0.5 * shaft_hz, 0.01 * shaft_hz, 0.25 * shaft_hz)
    if line:
        return True, f"line at {line.hz / shaft_hz:.3f}×, {line.height / line.floor:.0f} times its surroundings"
    return (False, "no ½× line (1/3× and 1/4× not searched)") if speed_found else (None, "½× cannot be judged")


def order_amplitudes(freqs: _Array, spectrum: _Array, shaft_hz: float) -> list[float | None]:
    """
    Return the highest peak within 1 % of each of 1x-6x, ``None`` if that range passes half the sampling rate.

    The highest value of a range counts only if it holds no peak: it may be the flank of a line outside the range.
    """
    peaks = find_peaks(spectrum)[0]
    amplitudes: list[float | None] = []
    for hz in (k * shaft_hz for k in ORDERS):
        inside = np.abs(freqs - hz) <= ORDER_WIDTH * hz
        own = peaks[inside[peaks]]
        below = hz * (1 + ORDER_WIDTH) <= freqs[-1]
        amplitudes.append(float(spectrum[own if own.size else inside].max()) if below else None)
    return amplitudes


def order_line(freqs: _Array, spectrum: _Array, order: int, shaft_hz: float) -> Line | None:
    """Return the line within 1 % of ``order`` x, compared with 0.1 orders on both sides."""
    hz = order * shaft_hz
    return _find_line(freqs, spectrum, hz, ORDER_WIDTH * hz, 0.1 * shaft_hz)


def is_order(line: Line, order: int, shaft_hz: float, step_hz: float) -> bool:
    """Tell whether ``line`` is ``order`` x and not another line beside it; ``step_hz`` = 1 / record length."""
    hz = order * shaft_hz
    # A Hann line is +-2 steps wide, so a closer line may share its peak; the 3rd step is for the error of k x.
    return abs(line.hz - hz) <= max(3 * step_hz, SAME_LINE * hz)
