"""
Records given to the diagnosis rules: which of them can be judged and what to know about them.

Backend only: no Qt, no file reading and no application state.  Units: sampling rate in Hz, shaft speed in rpm,
times in the messages in seconds; the signals keep their own unit.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

import numpy as np
from numpy.typing import ArrayLike, NDArray

from dsp_core.order_lines import HALF_ORDER_REVOLUTIONS, Line, second_line
from dsp_core.waterfall_signals import runs_longer_than

__all__ = ["MAX_SAMPLES", "MIN_REVOLUTIONS", "checked_records", "healthy_warnings", "hz_text", "record_warnings",
           "speed_warnings"]

_Array = NDArray[np.float64]

MIN_REVOLUTIONS = 50  # a Hann line is then +-0.04 orders wide, well inside the +-0.1 orders compared around 1x
MAX_SAMPLES = 2**23  # samples, 168 s at 50 kHz: the spectrum of the padded signal has to fit in memory
SPEED_TOLERANCE = 0.005  # relative; speeds further apart than this and one frequency step are named as different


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
        # Equal steps that span more than one revolution; up to 3 of them may be chance at a coarse resolution.
        if runs := runs_longer_than(np.diff(x) == 0, max(int(60 * fs / rpm), 3)):
            first, end = (round(sample / fs, 2) for sample in (runs[0][0], runs[0][1] + 1))
            raise ValueError(f"{name}: constant from {first:g} s to {end:g} s, counted from the start of the analysed "
                             "part; crop the record")
    return records


def record_warnings(records: Sequence[tuple[str, _Array]], fs: float, common: int) -> list[str]:
    """Return what to know about the signals; ``common`` is the number of samples whose amplitudes are compared."""
    warnings = [f"{name}: 3 or more equal samples in a row at its extreme value; sensor or input probably saturated"
                for name, x in records
                if any(np.any(at[:-2] & at[1:-1] & at[2:]) for at in (x == x.max(), x == x.min()))]
    if any(x.size != common for _, x in records):
        warnings.append(f"amplitudes compared on the first {round(common / fs, 2):g} s")
    return warnings


def hz_text(hz: float, step_hz: float) -> str:
    """Return ``hz`` with at least 2 decimals, enough to tell lines one step ``step_hz`` [Hz] apart."""
    return f"{hz:.{max(2, int(np.ceil(-np.log10(step_hz))))}f} Hz"


def _rpm_text(rpm: float) -> str:
    """Return ``rpm`` with five digits, written in full up to a million."""
    return f"{float(f'{rpm:.5g}'):g}"


def speed_warnings(freqs: _Array, spectrum: _Array, line: Line | None, rpm: float, revolutions: float,
                    step_hz: float, source: str) -> list[str]:
    """Return what to know about the speed of the tested record; ``rpm`` as given, ``step_hz`` = 1 / record length."""
    warnings = [] if line else [f"no clear 1× line within 2 % of {rpm:g} rpm; the {source} speed is used"]
    if line and (second_hz := second_line(freqs, spectrum, line, step_hz)):
        warnings.append(f"two lines near 1×: {hz_text(line.hz, step_hz)} (used) and {hz_text(second_hz, step_hz)}")
    if line and abs(away := 60 * line.hz / rpm - 1) > max(SPEED_TOLERANCE, 60 * step_hz / rpm):
        side = "above" if away > 0 else "below"
        warnings.append(f"1× line at {_rpm_text(60 * line.hz)} rpm, {abs(100 * away):.1f} % {side} the {source} {rpm:g} rpm: "
                        "the orders are read from the line"
                        + ", the bearing lines from the measured speed" * (source == "measured"))
    if revolutions < HALF_ORDER_REVOLUTIONS:
        warnings.append(f"½× line not searched: {int(revolutions)} of {HALF_ORDER_REVOLUTIONS} revolutions")
    return warnings


def healthy_warnings(healthy: Mapping[str, Line | None], line: Line | None, step_hz: float) -> list[str]:
    """
    Return what limits the comparison of the 1x ``line`` with those of the ``healthy`` records.

    Speeds differ if they are more than ``SPEED_TOLERANCE`` and one step ``step_hz`` = 1 / compared length [Hz] apart.
    """
    warnings = []
    if 0 < len(healthy) < 5:
        warnings.append(f"{len(healthy)} healthy recording{'s' * (len(healthy) > 1)}: 5 or more give a tighter limit")
    warnings += [f"{name} has no clear 1× line" for name, own in healthy.items() if own is None]
    warnings += [f"{name} runs at {_rpm_text(60 * own.hz)} rpm, the tested signal at {_rpm_text(60 * line.hz)} rpm"
                 for name, own in healthy.items()
                 if line and own and abs(own.hz - line.hz) > max(SPEED_TOLERANCE * line.hz, step_hz)]
    return warnings
