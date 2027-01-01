"""
Diagnosis rules: which signs of a fault one vibration record of a rotating machine shows.

Backend only: no Qt, no file reading and no application state.  Units: frequencies in Hz, given and reported shaft
speed in rpm, orders as multiples of the shaft speed; amplitudes are peak values in the unit of the signal.

No row says that a fault was found: 8 of 20 healthy bearings of [Sehri2023] passed the limit of the races.  "No sign" is
given only for shaft orders and the overall level; the order rows name the sign and list its possible causes, one
sensor cannot tell them apart.  An order that cannot be judged counts as possibly raised.  The rules and their
measurements: docs/specs/diagnosis.md.

References (keys of docs/references.bib)
----------------------------------------
- [ISO13373-2] 4.2.5: limits from the mean and standard deviation of healthy spectra.
- [ISO13373-3] Table B.1, [Matsushita2019], [BentlyHatch2002], [Muszynska1995]: the causes of raised orders.
- [ISO13373-3] Table A.1 steps 4-5, [BentlyHatch2002] pp. 464-469, 524-530: what to check.
- [Muszynska1995] pp. 243-250: looseness and rub give alike spectra; the orbit and the shaft position differ.
- [BentlyHatch2002] pp. 388, 471-474, 524-533: the signs of the faults overlap; one speed is a narrow view.
- [SmithRandall2015]: a ball defect may also give the lines of a race.
- [Matsushita2019] p. 173: the overall vibration alarms at 2-3 times its healthy value.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike, NDArray
from scipy import stats

from dsp_core.bearing_score import BEARING_LIMIT, SCORE_SECONDS, SLIP, Scored, race_scores
from dsp_core.diagnostic_records import checked_records, record_warnings
from dsp_core.order_lines import (HALF_ORDER_REVOLUTIONS, ORDER_WIDTH, ORDERS, Line, amplitude_spectrum, half_order,
                                  is_order, order_amplitudes, order_line, second_line, shaft_line)

__all__ = ["Diagnosis", "Finding", "diagnose", "healthy_limit"]

RAISED_RATIO = 2.0  # ratio to the healthy mean: at 1.3 the 1x of an unchanged pump passed too often after a rebuild
MAX_LIMIT_RATIO = 3.0  # limit / healthy mean: above it "not raised" does not count, it would hide a threefold rise
CONFIDENCE = 0.99  # probability that one more healthy record stays below the limit
MIN_HEALTHY = 3  # records: with 2 the limit lies 39 standard deviations up and can hide a tenfold increase

_UNCONFIRMED = "No clear 1× line: speed not confirmed"
_CHECK_BEARING = "Check: noise, bearing temperature, the trend against earlier recordings"
# [Matsushita2019] pp. 103, 113, [SmithRandall2015]; healthy: [Sehri2023]
_RACE_ALSO = "race waviness, wear, bad mounting, ball defect. Healthy bearings can show it too"
_Array = NDArray[np.float64]


@dataclass(frozen=True)
class Finding:
    """One row of the table; ``result`` is "Check", "No sign" (shaft orders only) or "No verdict"."""

    fault: str
    result: str
    evidence: str


@dataclass(frozen=True)
class Diagnosis:
    """The nine rows and the measured values of one record."""

    findings: tuple[Finding, ...]
    rpm: float  # shaft speed used for the orders [rpm]
    speed_found: bool  # False: no clear 1x line in the whole record, ``rpm`` is the given speed
    amplitudes: tuple[float | None, ...]  # 1x-6x, peak, unit of the signal; None above half the sampling rate
    raised: tuple[bool | None, ...]  # 1x-6x compared with the healthy records; None = cannot be judged
    half_order_line: bool | None  # 1/2x line; None = not searched or speed not confirmed
    warnings: tuple[str, ...]


@dataclass(frozen=True)
class _OrderRow:
    """A row for one sign: the orders it looks at, what may cause it and the note of a "No sign"."""

    fault: str
    orders: tuple[int, ...]
    causes: str
    note: str = ""


@dataclass(frozen=True)
class _Comparison:
    """1x-6x of the tested record against the healthy ones, all measured on the first common samples."""

    line: Line | None  # 1x line of the tested record in these samples
    healthy_lines: dict[str, Line | None]  # 1x line of each healthy record
    amplitudes: tuple[float | None, ...]
    raised: tuple[bool | None, ...]
    texts: tuple[str, ...]


# Causes of the signs: [ISO13373-3] Table B.1, [Matsushita2019], [BentlyHatch2002], [Muszynska1995].
_ORDER_ROWS = (
    _OrderRow("1× vibration", (1,), "unbalance, looseness, misalignment, bow, rub, crack, coupling fault, "
              "loose rotating part, weak foundation, load, resonance, electrical (motor or mains), nearby machine"),
    _OrderRow("2×-6× vibration", (2, 3, 4, 5, 6), "misalignment, looseness, unbalance, rub, bearing defect, crack, "
              "bow, coupling fault, pipe strain or soft foot, blade pass, gear error, load, resonance, "
              "electrical (motor or mains), another shaft",
              note="Misalignment may raise only 1×, or show in the axial direction"),
)


def healthy_limit(amplitudes: ArrayLike) -> float:
    """
    Return the amplitude above which one more record counts as raised, in the unit of ``amplitudes``.

    ``amplitudes`` holds one value > 0 per healthy record, at least ``MIN_HEALTHY``.  The limit is the
    larger of ``RAISED_RATIO`` times the geometric mean and the one-sided prediction limit
    exp(mean + t(CONFIDENCE; N-1) s sqrt(1 + 1/N)) of the N log amplitudes.  With 5 records that is 4.1
    standard deviations s above the mean; [ISO13373-2] 4.2.5 uses 2.5-2.8 with at least 4-5 spectra.
    """
    values = np.asarray(amplitudes, dtype=np.float64)
    if values.size < MIN_HEALTHY or not np.all((values > 0) & (values < np.inf)):
        raise ValueError(f"at least {MIN_HEALTHY} positive finite amplitudes are needed, got {values.tolist()}")
    logs = np.log(values)
    margin = stats.t.ppf(CONFIDENCE, logs.size - 1) * logs.std(ddof=1) * np.sqrt(1 + 1 / logs.size)
    return float(np.exp(logs.mean() + max(margin, np.log(RAISED_RATIO))))


def _measure_healthy(x: _Array, fs: float, entered_hz: float,
                     tested_hz: float) -> tuple[Line | None, list[float | None]]:
    """Return the 1x line of a healthy record and 1x-6x at that speed, or at ``tested_hz`` without a clear line."""
    freqs, spectrum = amplitude_spectrum(x, fs)
    line = shaft_line(freqs, spectrum, entered_hz)
    return line, order_amplitudes(freqs, spectrum, line.hz if line else tested_hz)


def _shared_lines(rates: Mapping[str, float], shaft_hz: float) -> list[list[str]]:
    """Name, for each of 1x-6x, the bearing lines that may fall into its range; ``rates`` in Hz."""
    lines = {f"{m}×{name}" if m > 1 else name: (m * rates[name], SLIP * m * rates[name])
             for name, multiples in (("BPFO", (1, 2, 3)), ("BPFI", (1, 2, 3)), ("BSF", (2, 4, 6))) for m in multiples}
    # The shaft does not slip: the lines beside BPFI move as far as BPFI.
    lines |= {f"BPFI {sign} 1×": (rates["BPFI"] + side * shaft_hz, SLIP * rates["BPFI"])
              for sign, side in (("−", -1), ("+", 1))}
    return [[name for name, (hz, slip_hz) in lines.items()
             if abs(hz - k * shaft_hz) <= slip_hz + ORDER_WIDTH * k * shaft_hz] for k in ORDERS]


def _hz_text(hz: float, step_hz: float) -> str:
    """Return ``hz`` with at least 2 decimals, enough to tell lines one step ``step_hz`` [Hz] apart."""
    return f"{hz:.{max(2, int(np.ceil(-np.log10(step_hz))))}f} Hz"


def _judge_order(order: int, amplitude: float | None, healthy: Sequence[float | None], has_line: bool,
                 other_line: str | None, shared: Sequence[str], factor: float, unit: str) -> tuple[bool | None, str]:
    """
    Return whether an order is raised (``None``: cannot be judged) and its text, scaled by ``factor``.

    ``has_line``: a line stands in the range of the order; ``other_line``: its frequency if another source gives it.
    """
    values = [value for value in healthy if value is not None]
    if amplitude is None or len(values) < len(healthy):
        return None, f"{order}× is above half the sampling rate"
    raised = None
    text = f"{order}× {amplitude * factor:.3g} {unit}".rstrip()
    if len(values) >= MIN_HEALTHY:
        limit, mean = healthy_limit(values), stats.gmean(values)
        raised = amplitude > limit
        text += f", healthy {mean * factor:.3g}, limit {limit * factor:.3g}"
    elif values:
        text += f", {amplitude / stats.gmean(values):.2f} times healthy"
    if other_line:
        raised = None
        text += f" (highest line at {other_line}, not at {order}×)"
    elif raised and not has_line:
        raised = None
        text += f" (no line at {order}×)"
    elif raised is False and limit > MAX_LIMIT_RATIO * mean:
        raised = None
        text += " (healthy records differ too much)"
    if shared:
        raised = False if raised is False else None  # the bearing line may be what raised it
        text += f" (shared with {', '.join(shared)})"
    return raised, text


def _judge_orders(freqs: _Array, spectrum: _Array, line: Line | None, shaft_hz: float,
                  healthy: Mapping[str, tuple[Line | None, list[float | None]]], step_hz: float,
                  shared_lines: Sequence[Sequence[str]], factor: float, unit: str) -> _Comparison:
    """
    Judge 1x-6x of the tested ``spectrum`` at ``shaft_hz`` against what ``_measure_healthy`` gave for each record.

    ``line``: 1x line of the tested record, ``None`` if there is none; ``step_hz`` = 1 / compared length [Hz].
    """
    amplitudes = order_amplitudes(freqs, spectrum, shaft_hz)
    judged = []
    for k, amplitude, shared in zip(ORDERS, amplitudes, shared_lines):
        own = order_line(freqs, spectrum, k, shaft_hz)
        other_line = None
        if line and own and not is_order(own, k, shaft_hz, step_hz):
            other_line = _hz_text(own.hz, step_hz) if own.hz < 10.0 else f"{own.hz:.1f} Hz"
        judged.append(_judge_order(k, amplitude, [values[k - 1] for _, values in healthy.values()], own is not None,
                                   other_line, shared, factor, unit))
    raised, texts = zip(*judged)
    healthy_lines = {name: found for name, (found, _) in healthy.items()}
    # Beside a wrong speed an order may be missed: without every 1x line a "not raised" proves nothing.
    if line is None or None in healthy_lines.values():
        raised = tuple(r or None for r in raised)
    return _Comparison(line, healthy_lines, tuple(amplitudes), raised, texts)


def _compare_orders(records: Sequence[tuple[str, _Array]], fs: float, common: int, entered_hz: float,
                    shared_lines: Sequence[Sequence[str]], factor: float, unit: str) -> _Comparison:
    """Judge 1x-6x on the first ``common`` samples of every record, each at the shaft speed found in them."""
    freqs, spectrum = amplitude_spectrum(records[0][1][:common], fs)
    line = shaft_line(freqs, spectrum, entered_hz)
    shaft_hz = line.hz if line else entered_hz
    healthy = {name: _measure_healthy(signal[:common], fs, entered_hz, shaft_hz) for name, signal in records[1:]}
    return _judge_orders(freqs, spectrum, line, shaft_hz, healthy, fs / common, shared_lines, factor, unit)


def _open_points(line: Line | None, healthy: Mapping[str, Line | None]) -> list[str]:
    """Return why an order row may stay open; ``line`` is the 1x line of the tested record."""
    reasons = [] if line else ["No clear 1× line in the tested signal"]
    if unclear := ", ".join(name for name, own in healthy.items() if own is None):
        reasons.append(f"No clear 1× line in {unclear}")
    if len(healthy) < MIN_HEALTHY:
        reasons.append(_needs_healthy(len(healthy)))
    return reasons


def _needs_healthy(count: int) -> str:
    """Return the sentence that asks for healthy records when ``count`` of them are too few for a limit."""
    return f"Needs {MIN_HEALTHY} or more healthy recordings" if count else "Needs healthy recordings"


def _order_finding(row: _OrderRow, raised: Sequence[bool | None], texts: Sequence[str],
                   reasons: Sequence[str]) -> Finding:
    """
    Combine the orders of a row; ``raised`` and ``texts`` hold 1x-6x, ``reasons`` end a row without a verdict.

    1x or 2x alone makes the sign, of 3x-6x it takes two: one of them alone is shown and left without a verdict.
    An order that cannot be judged may be raised or not.
    """
    weights = [(2 if k <= 2 else 1, raised[k - 1]) for k in row.orders]
    if sum(weight for weight, sign in weights if sign) >= 2:
        result, ending = "Check", [f"Possible causes: {row.causes}"]
    elif sum(weight for weight, sign in weights if sign is not False) >= 2:
        result, ending = "No verdict", reasons
    elif alone := [k for k in row.orders if raised[k - 1]]:
        result = "No verdict"
        ending = [f"{alone[0]}× alone is above its limit: one order of 3×-6× is not counted as a sign. "
                  f"Check: the spectrum at {alone[0]}× against a healthy recording"]
    else:
        result, ending = "No sign", [row.note]
    return Finding(row.fault, result, ". ".join(filter(None, ["; ".join(texts[k - 1] for k in row.orders), *ending])))


def _overall_finding(level: float, healthy: Sequence[float]) -> Finding:
    """
    Judge the r.m.s. value ``level`` of the tested record against those of the ``healthy`` records, all > 0.

    The limit is ``healthy_limit``, as for the orders; [Matsushita2019] p. 173 takes 2-3 times the healthy value
    as the alarm of the overall vibration.  Only ratios are shown: the row does not depend on unit or convention.
    """
    if len(healthy) < MIN_HEALTHY:
        ratio = f"RMS {level / stats.gmean(healthy):.2f} times healthy. " if healthy else ""
        return Finding("Overall level", "No verdict", ratio + _needs_healthy(len(healthy)))
    limit, mean = healthy_limit(healthy), stats.gmean(healthy)
    text = f"RMS {level / mean:.2f} times the healthy mean, limit {limit / mean:.2f} times"
    if level > limit:
        return Finding("Overall level", "Check", f"{text}. No fault is named: compare the spectrum with a healthy "
                                                 "recording to see where it rose")
    if limit > MAX_LIMIT_RATIO * mean:
        return Finding("Overall level", "No verdict", f"{text} (healthy records differ too much)")
    return Finding("Overall level", "No sign", f"{text}. A fault can be present without a higher overall level")


def _unjudged_faults(half: bool | None, half_text: str) -> list[Finding]:
    """Return the rows of the faults that one spectrum cannot name; a 1/2x line is shown, it decides nothing."""
    line = f"{half_text.capitalize()}; healthy machines show it too. " if half else ""
    return [Finding(fault, "No verdict", text) for fault, text in (
        ("Looseness", f"{line}Check: bolts and foot; amplitude and phase on both sides of each joint"),
        ("Rub", f"{line}Check: 1× phase over time at constant speed, run-up against run-down, orbit"),
        ("Crack", ("Check: 1× and 2× amplitude and phase over weeks at the same speed and load, "
                   "run-down against an earlier run-down")))]


def _race_finding(race: str, own: tuple[str, float | None, str], other_race: str, other_score: float | None,
                  speed_confirmed: bool, healthy: str = "") -> Finding:
    """
    Judge a race from its line, score and reason; ``other_score`` counts also if shaft harmonics hide its lines.

    ``healthy`` is shown after the score and decides nothing: 8 of 20 healthy bearings of [Sehri2023] passed the limit.
    """
    line, score, reason = own
    if score is None or reason:
        result, ending = "No verdict", [_CHECK_BEARING]
    elif score <= BEARING_LIMIT:
        result, ending = "No verdict", ["No defect line seen; this does not clear the bearing", _CHECK_BEARING]
    elif other_score is None or score > other_score:
        unknown = [f"The {other_race} cannot be judged"] if other_score is None else []
        result, ending = "Check", [f"Also: {_RACE_ALSO}", *unknown]
    else:
        result, ending = "Check", [f"Also: {other_race} defect (higher score), {_RACE_ALSO}"]
    if not speed_confirmed:
        ending.append(_UNCONFIRMED)
    text = f"{line}: {reason or f'score {score:.2f}, limit {BEARING_LIMIT:.2f}{healthy}'}"
    return Finding(f"Bearing, {race}", result, ". ".join([text, *ending]))


def _healthy_scores(scored: Sequence[Scored]) -> str:
    """Return the text on the scores that the healthy records reach at one race; empty if none was scored."""
    values = sorted(score for _, score, reason in scored if score is not None and not reason)
    if len(values) < 2:
        return f", healthy recording {values[0]:.2f}" if values else ""
    return f", healthy recordings {values[0]:.2f} to {values[-1]:.2f}"


def _bearing_part(records: Sequence[tuple[str, _Array]], fs: float, entered_hz: float,
                  bearing: Mapping[str, float] | None,
                  rpm_measured: bool) -> tuple[list[Finding], list[list[str]], list[str]]:
    """Return the bearing rows, the bearing lines shared with each of 1x-6x and the note on the scored part."""
    if bearing is None:
        rows = [Finding(f"Bearing, {part}", "No verdict", "No bearing data entered")
                for part in ("outer race", "inner race", "ball")]
        return rows, [[] for _ in ORDERS], []
    x = records[0][1]
    (outer, inner, ball), rates, shaft_hz, confirmed = race_scores(x, fs, entered_hz, bearing, rpm_measured)
    others = [race_scores(signal, fs, entered_hz, bearing, rpm_measured)[0] for _, signal in records[1:]]
    in_healthy = [_healthy_scores([scored[race] for scored in others]) for race in (0, 1)]
    ball_text = f"{ball[0]}: {ball[2] or f'score {ball[1]:.2f}'}"
    rows = [_race_finding("outer race", outer, "inner race", inner[1], confirmed, in_healthy[0]),
            _race_finding("inner race", inner, "outer race", outer[1], confirmed, in_healthy[1]),
            Finding("Bearing, ball", "No verdict", f"{ball_text}. Not reliable enough to judge. {_CHECK_BEARING}")]
    scored = any(score is not None for _, score, _ in (outer, inner, ball)) and x.size > round(SCORE_SECONDS * fs)
    return rows, _shared_lines(rates, shaft_hz), [f"bearing score from the first {SCORE_SECONDS:g} s"] * scored


def _speed_warnings(freqs: _Array, spectrum: _Array, line: Line | None, rpm: float, revolutions: float,
                    step_hz: float, source: str) -> list[str]:
    """Return what to know about the speed of the tested record; ``rpm`` as given, ``step_hz`` = 1 / record length."""
    warnings = [] if line else [f"no clear 1× line within 2 % of {rpm:g} rpm; the {source} speed is used"]
    if line and (second_hz := second_line(freqs, spectrum, line, step_hz)):
        warnings.append(f"two lines near 1×: {_hz_text(line.hz, step_hz)} (used) and {_hz_text(second_hz, step_hz)}")
    if line and abs(away := 60 * line.hz / rpm - 1) > max(0.005, 60 * step_hz / rpm):
        side = "above" if away > 0 else "below"
        warnings.append(f"1× line at {60 * line.hz:.5g} rpm, {abs(100 * away):.1f} % {side} the {source} {rpm:g} rpm: "
                        "the orders are read from the line"
                        + ", the bearing lines from the measured speed" * (source == "measured"))
    if revolutions < HALF_ORDER_REVOLUTIONS:
        warnings.append(f"½× line not searched: {int(revolutions)} of {HALF_ORDER_REVOLUTIONS} revolutions")
    return warnings


def _healthy_warnings(healthy: Mapping[str, Line | None], line: Line | None, step_hz: float) -> list[str]:
    """
    Return what limits the comparison of the 1x ``line`` with those of the ``healthy`` records.

    Speeds differ if they are more than 0.5 % and one step ``step_hz`` = 1 / compared length [Hz] apart.
    """
    warnings = []
    if 0 < len(healthy) < 5:
        warnings.append(f"{len(healthy)} healthy recording{'s' * (len(healthy) > 1)}: 5 or more give a tighter limit")
    warnings += [f"{name} has no clear 1× line" for name, own in healthy.items() if own is None]
    warnings += [f"{name} runs at {60 * own.hz:.5g} rpm, the tested signal at {60 * line.hz:.5g} rpm"
                 for name, own in healthy.items()
                 if line and own and abs(own.hz - line.hz) > max(0.005 * line.hz, step_hz)]
    return warnings


def diagnose(x: ArrayLike, fs: float, rpm: float, bearing: Mapping[str, float] | None = None,
             healthy: Mapping[str, ArrayLike] | None = None, factor: float = 1.0, unit: str = "",
             rpm_measured: bool = False) -> Diagnosis:
    """
    Judge one record by the rules of docs/specs/diagnosis.md; ValueError names an input that cannot be used.

    Parameters
    ----------
    x : tested signal, any unit; at least ``MIN_REVOLUTIONS`` revolutions, at most ``MAX_SAMPLES`` samples.
    fs : sampling rate of all signals [Hz].
    rpm : given shaft speed [rpm]; the 1x line is searched within 2 % of it.
    bearing : arguments of ``extract_bearing_fault_frequencies`` except ``rpm`` (lengths in one unit, degrees).
    healthy : displayed name and signal of healthy records of the same machine and sensor, unit of ``x``.
    factor, unit : used only for the amplitudes in the texts, which are peak values for ``factor`` 1.
    rpm_measured : ``rpm`` comes from a speed sensor, not typed in: the bearing rows use it as it is and count it as
        confirmed; the order rows still search the 1x line.
    """
    records = checked_records(x, healthy or {}, fs, rpm)
    tested, common = records[0][1], min(signal.size for _, signal in records)
    entered_hz, revolutions = rpm / 60, tested.size * rpm / (60 * fs)
    freqs, spectrum = amplitude_spectrum(tested, fs)
    line = shaft_line(freqs, spectrum, entered_hz)
    shaft_hz = line.hz if line else entered_hz
    half, half_text = half_order(freqs, spectrum, shaft_hz, revolutions, line is not None)
    bearing_rows, shared_lines, bearing_notes = _bearing_part(records, fs, entered_hz, bearing, rpm_measured)
    orders = _compare_orders(records, fs, common, entered_hz, shared_lines, factor, unit)
    reasons = _open_points(orders.line, orders.healthy_lines)
    levels = [float(np.std(signal[:common])) for _, signal in records]  # r.m.s. about the mean
    findings = (*bearing_rows,
                *(_order_finding(row, orders.raised, orders.texts, reasons) for row in _ORDER_ROWS),
                _overall_finding(levels[0], levels[1:]),
                *_unjudged_faults(half, half_text))
    warnings = (*_speed_warnings(freqs, spectrum, line, rpm, revolutions, fs / tested.size,
                                 "measured" if rpm_measured else "entered"),
                *_healthy_warnings(orders.healthy_lines, orders.line, fs / common),
                *record_warnings(records, fs, common), *bearing_notes)
    return Diagnosis(findings, 60 * shaft_hz, line is not None, orders.amplitudes, orders.raised, half, warnings)
