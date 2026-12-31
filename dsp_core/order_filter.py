"""Isolate one shaft order of a signal while the speed changes.

Backend only: no Qt, no file access. Units: rates in Hz, speeds in rev/min, the signal keeps its unit.
"""
from __future__ import annotations

import numpy as np
from numpy.typing import ArrayLike, NDArray
from scipy.signal import hilbert

from dsp_core.envelope_kurtogram import _as_clean_1d, _validate_fs

__all__ = ["isolate_order"]


def isolate_order(signal: ArrayLike, rpm: ArrayLike, fs: float, order: float, half_width: float, *,
                  in_hz: bool = False, filter_order: int = 4) -> NDArray[np.float64]:
    """Band-pass ``signal`` at ``order`` times the shaft speed ``rpm`` (one value per sample), without delay.

    The analytic signal is turned back by ``order`` times the shaft angle, which moves the wanted order to zero, then
    low-passed and turned forward again. The low-pass runs over shaft angle (over time if ``in_hz``), so the band stays
    ``half_width`` orders (Hz) wide on either side however the speed changes; orders are steady lines in angle, not in
    time [Fyfe1997]. Its response is that of a Butterworth filter of ``filter_order`` applied forwards and backwards:
    1 at the order, 1/2 at ``half_width`` from it.
    """
    x, speed, fs = _as_clean_1d(signal, name="signal"), _as_clean_1d(rpm, name="rpm"), _validate_fs(fs)
    if x.size != speed.size:
        raise ValueError(f"signal and rpm must have the same length, got {x.size} and {speed.size}")
    if speed.min() <= 0.0:
        raise ValueError(f"rpm must be above zero everywhere, lowest value {speed.min():g}")
    if not (np.isfinite([order, half_width]).all() and order > 0.0 and half_width > 0.0 and filter_order >= 1):
        raise ValueError(f"order, half-bandwidth and filter order must be positive, got {order}, {half_width}, {filter_order}")
    if order * speed.max() / 60.0 >= fs / 2.0:
        raise ValueError(f"order {order:g} reaches {order * speed.max() / 60.0:g} Hz at {speed.max():g} rpm, above half the sampling "
                         f"frequency ({fs / 2.0:g} Hz): it can be followed up to {30.0 * fs / order:.5g} rpm")
    turns = np.concatenate([[0.0], np.cumsum(0.5 * (speed[1:] + speed[:-1]))]) / 60.0 / fs
    axis = np.arange(x.size) / fs if in_hz else turns
    if axis[-1] * half_width < 1.0:
        raise ValueError(f"the record is too short for a half-bandwidth of {half_width:g} {'Hz' if in_hz else 'order'}: it needs "
                         f"{1.0 / half_width:.4g} {'s' if in_hz else 'revolutions'} and has {axis[-1]:.4g}")
    turn = np.exp(2j * np.pi * order * turns)
    return np.real(_low_pass(hilbert(x) * turn.conj(), axis, half_width, filter_order) * turn)


def _low_pass(values: NDArray[np.complex128], axis: NDArray[np.float64], cutoff: float, n: int) -> NDArray[np.complex128]:
    """Low-pass samples at the uneven, increasing positions ``axis`` with the response 1 / (1 + (f / cutoff)^(2n)).

    By residues, the impulse response is a sum of n decaying exponentials on either side of zero,
    -i pi cutoff / n * sum(p * exp(2 pi i cutoff p |s|)) with p = exp(i pi (2k + 1) / (2n)). Each one is a running sum
    over the samples, so the spacing may vary freely and no resampling is needed.
    """
    poles = np.exp(1j * np.pi * (2 * np.arange(n) + 1) / (2 * n))
    spacing = np.empty(axis.size)
    spacing[1:-1], spacing[0], spacing[-1] = 0.5 * (axis[2:] - axis[:-2]), 0.5 * (axis[1] - axis[0]), 0.5 * (axis[-1] - axis[-2])
    # The second row, a constant 1, gives the share of the impulse response that lies inside the record near its ends.
    weighted = np.stack([values, np.ones(axis.size)]) * spacing
    total = np.zeros_like(weighted)
    for p in poles:
        rate = 2j * np.pi * cutoff * p
        ahead = _running_sum(weighted, axis, rate)
        behind = _running_sum(weighted[:, ::-1], axis[-1] - axis[::-1], rate)[:, ::-1]
        total += p * (ahead + behind - weighted)
    total *= -1j * np.pi * cutoff / n
    return total[0] / total[1].real


def _running_sum(values: NDArray[np.complex128], axis: NDArray[np.float64], rate: complex) -> NDArray[np.complex128]:
    """Sum over j <= m of values[:, j] * exp(rate * (axis[m] - axis[j])) for every m."""
    out = np.empty_like(values)
    # In parts, because 1 / decay grows with the distance: 300 stays far below the largest double, exp(709).
    starts = np.unique(np.searchsorted(axis, np.arange(axis[0], axis[-1], 300.0 / abs(rate))))
    carry, at = np.zeros((values.shape[0], 1)), axis[0]
    for start, stop in zip(starts, [*starts[1:], axis.size]):
        decay = np.exp(rate * (axis[start:stop] - at))
        out[:, start:stop] = decay * (carry + np.cumsum(values[:, start:stop] / decay, axis=1))
        carry, at = out[:, stop - 1:stop], axis[stop - 1]
    return out
