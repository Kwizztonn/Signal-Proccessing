"""
Records given to the diagnosis rules: which of them can be judged and what to know about them.

Backend only: no Qt, no file reading and no application state.  Units: sampling rate in Hz, shaft speed in rpm,
times in the messages in seconds; the signals keep their own unit.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

import numpy as np
from numpy.typing import ArrayLike, NDArray

from dsp_core.waterfall_signals import runs_longer_than

__all__ = ["MAX_SAMPLES", "MIN_REVOLUTIONS", "checked_records", "record_warnings"]

_Array = NDArray[np.float64]

MIN_REVOLUTIONS = 50  # a Hann line is then +-0.04 orders wide, well inside the +-0.1 orders compared around 1x
MAX_SAMPLES = 2**23  # samples, 168 s at 50 kHz: the spectrum of the padded signal has to fit in memory


def _checked(name: str, signal: ArrayLike) -> _Array:
    """Return ``signal`` as an array; ValueError with ``name`` if it is not a finite series of allowed length."""
    x = np.asarray(signal, dtype=np.float64)
    if x.ndim != 1:
        raise ValueError(f"{name}: must be one-dimensional, got shape {x.shape}")
    if x.size > MAX_SAMPLES:
        raise ValueError(f"{name}: {x.size} samples, at most {MAX_SAMPLES} are possible; crop the record")
    if not np.all(np.isfinite(x)):
        raise ValueError(f"{name}: contains NaN or infinite values")
    return x


def checked_records(tested: ArrayLike, healthy: Mapping[str, ArrayLike], fs: float,
                    rpm: float) -> list[tuple[str, _Array]]:
    """
    Return names and signals, the tested one first; ValueError says which input is wrong.  Hz, rpm.

    A record whose samples stay equal for longer than one revolution of the shaft is refused: the vibration of a
    running machine cannot, and a silent stretch thins out every amplitude of the record.
    """
    for quantity, value in (("fs", fs), ("rpm", rpm)):
        if not 0 < value < np.inf:
            raise ValueError(f"{quantity} must be a positive finite number, got {value}")
    records = [(name, _checked(name, signal)) for name, signal in [("tested signal", tested), *healthy.items()]]
    shortest, x = min(records, key=lambda record: record[1].size)
    revolutions = x.size * rpm / (60 * fs)
    if revolutions < MIN_REVOLUTIONS:
        raise ValueError(f"{shortest}: {int(revolutions)} revolutions, at least {MIN_REVOLUTIONS} are needed")
    for name, x in records:
        # n equal samples are n - 1 equal steps; up to 3 may be equal by chance, as in ``record_warnings``
        if runs := runs_longer_than(np.diff(x) == 0, max(int(60 * fs / rpm), 3) - 1):
            first, end = runs[0]
            raise ValueError(f"{name}: constant from {first / fs:.3g} s to {(end + 1) / fs:.3g} s; crop the record")
    return records


def record_warnings(records: Sequence[tuple[str, _Array]], fs: float, common: int) -> list[str]:
    """Return what to know about the signals; ``common`` is the number of samples whose amplitudes are compared."""
    warnings = [f"{name}: 3 or more equal samples in a row at its extreme value; sensor or input probably saturated"
                for name, x in records
                if any(np.any(at[:-2] & at[1:-1] & at[2:]) for at in (x == x.max(), x == x.min()))]
    if any(x.size != common for _, x in records):
        warnings.append(f"amplitudes compared on the first {round(common / fs, 2):g} s")
    return warnings
