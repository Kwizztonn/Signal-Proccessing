"""
Diagnosis rules: which signs of a fault one vibration record of a rotating machine shows.

Backend only: no Qt, no file reading and no application state.  Units: frequencies in Hz, entered and
reported shaft speed in rpm, orders as multiples of the shaft speed; amplitudes are peak values in the
unit of the signal.

"Found" is given only for bearing races.  A sign that could not be searched never becomes "No sign".
The rules and the measurements behind their limits: docs/specs/diagnosis.md.

References (keys of docs/references.bib)
----------------------------------------
- [ISO13373-2] 4.2.5: limits from the mean and standard deviation of healthy spectra.
- [ISO13373-3] Table B.1, Figure B.3: 1x has many causes; looseness gives a falling 1x, 2x, 3x series.
- [Yu2009], [Grissom1985], [Matsushita2019] pp. 349-350: the 1/2x line of looseness and rub.
- [Yu2019], [BentlyHatch2002] pp. 446, 476: oil whirl lies below 1/2x.
- [Yu2022]: a rub may show 3x-6x on the casing, a light one may not.
- [BentlyHatch2002] pp. 388, 471-474, 524-533: the signs of the faults overlap; one speed is a narrow view.
- [SmithRandall2015]: a ball defect may also give the lines of a race.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike, NDArray
from scipy import stats
from scipy.fft import next_fast_len
from scipy.signal import find_peaks

from dsp_core.bearing_score import BEARING_LIMIT, N_LEVELS, SCORE_SECONDS, SLIP, kurtogram_band_spectrum, line_score
from dsp_core.envelope_kurtogram import extract_bearing_fault_frequencies
from rotating_machinery_core import get_window_and_corrections, single_sided_spectrum

__all__ = ["Diagnosis", "Finding", "diagnose", "healthy_limit"]

ORDERS = (1, 2, 3, 4, 5, 6)  # multiples of the shaft speed that the rows use
RAISED_RATIO = 1.3  # ratio to the healthy mean: 1x of an unchanged machine differed up to 1.27 times between two days
CONFIDENCE = 0.99  # probability that one more healthy record stays below the limit
MIN_HEALTHY = 3  # records: with 2 the limit lies 39 standard deviations up and hides a tenfold increase
LINE_RATIO = 5.0  # line / median around it: random noise reaches it at one frequency with probability 2^-25
NEIGHBOUR = 0.05  # line / strongest line around it: the highest side lobe of a Hann line is 0.027 of the line
SECOND_LINE = 0.2  # line / 1x line: a weaker one changes the 1x amplitude by less than RAISED_RATIO
MIN_REVOLUTIONS = 50  # a Hann line is then +-0.04 orders wide, well inside the +-0.1 orders compared around 1x
HALF_ORDER_REVOLUTIONS = 150  # a Hann line is then +-0.013 orders wide: oil whirl at 0.48x stays apart from 1/2x
MIN_SCORE_SAMPLES = 128 * 2**N_LEVELS  # samples: the fewest that compute_fast_kurtogram accepts
MAX_SAMPLES = 2**23  # samples, 168 s at 50 kHz: the spectrum of the padded signal has to fit in memory

_ORDER_WIDTH = 0.01  # half width of the search range of k x, fraction of k x
_UNCONFIRMED = "No clear 1× line: speed not confirmed"
_ELECTRICAL = "electrical (motor or mains)"
_RACE_ALSO = "race waviness, wear, bad mounting, ball defect"  # [Matsushita2019] pp. 103, 113, [SmithRandall2015]
_Array = NDArray[np.float64]


@dataclass(frozen=True)
class Finding:
    """One row of the table; ``result`` is "Found", "Check", "No sign" or "No verdict"."""

    fault: str
    result: str
    evidence: str


@dataclass(frozen=True)
class Diagnosis:
    """The eight rows and the measured values of one record."""

    findings: tuple[Finding, ...]
    rpm: float  # shaft speed used for the orders [rpm]
    speed_found: bool  # False: no clear 1x line, ``rpm`` is the entered speed
    amplitudes: tuple[float | None, ...]  # 1x-6x, peak, unit of the signal; None above half the sampling rate
    raised: tuple[bool | None, ...]  # 1x-6x compared with the healthy records; None = cannot be judged
    half_order_line: bool | None  # 1/2x line; None = not searched or speed not confirmed
    warnings: tuple[str, ...]


@dataclass(frozen=True)
class _Line:
    """A spectral line: frequency [Hz], amplitude and median amplitude around it [unit of the signal]."""

    hz: float
    height: float
    floor: float


@dataclass(frozen=True)
class _OrderRow:
    """The rule of a row: ``needed`` of ``orders`` raised or, with ``half_also``, a 1/2x line; the rest is text."""

    fault: str
    orders: tuple[int, ...]
    needed: int
    also: str
    half_also: str = ""
    note: str = ""
    prefix: str = ""


# Other causes of the same signs: [ISO13373-3] Table B.1, [Matsushita2019], [BentlyHatch2002]; 1/2x also [Yu2009].
_ORDER_ROWS = (
    _OrderRow("Unbalance", (1,), 1, "misalignment, bow, rub, looseness, crack, coupling fault, loose rotating part, "
              f"weak foundation, load, resonance, {_ELECTRICAL}, nearby machine"),
    _OrderRow("Misalignment", (2,), 1, "looseness, crack, rub, bow, coupling fault, pipe strain or soft foot, load, "
              f"resonance, {_ELECTRICAL}, another shaft",
              note="Misalignment may raise only 1×, or show in the axial direction"),
    _OrderRow("Looseness", (1, 2, 3), 3, f"rub, bearing wear, gear error, load, {_ELECTRICAL}",
              half_also="rub, fluid whirl or whip, internal friction, another shaft",
              note="Looseness may change only 1×, or show only at some speeds"),
    _OrderRow("Rub", (3, 4, 5, 6), 2, f"looseness, blade pass, gear error, load, {_ELECTRICAL}",
              half_also="looseness, fluid whirl or whip, another shaft",
              note="Rub may change only 1× or 2×, and may come and go", prefix="Untested"),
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


def _amplitude_spectrum(x: _Array, fs: float) -> tuple[_Array, _Array]:
    """Return frequencies [Hz] and peak amplitudes [unit of ``x``]: mean removed, Hann, padded to 4 times."""
    window = get_window_and_corrections("hann", x.size, fs)["w"]
    nfft = next_fast_len(4 * x.size, real=True)
    freqs, spectrum, _ = single_sided_spectrum(x - x.mean(), fs, window, nfft, amplitude_mode="peak")
    return freqs, spectrum


def _find_line(freqs: _Array, spectrum: _Array, centre_hz: float, half_hz: float, reach_hz: float) -> _Line | None:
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
    return _Line(float(hz[best]), float(height[best]), float(floor))


def _shaft_line(freqs: _Array, spectrum: _Array, entered_hz: float) -> _Line | None:
    """Return the 1x line within 2 % of the entered speed [Hz], compared with 0.1 orders on both sides."""
    return _find_line(freqs, spectrum, entered_hz, 0.02 * entered_hz, 0.1 * entered_hz)


def _half_order(freqs: _Array, spectrum: _Array, shaft_hz: float, revolutions: float) -> tuple[bool | None, str]:
    """Search a line at 0.49-0.51 orders, compared with 0.25-0.75 [Yu2009], [Yu2019]; ``None`` = not searched."""
    if revolutions < HALF_ORDER_REVOLUTIONS:
        return None, f"½× not searched ({int(revolutions)} of {HALF_ORDER_REVOLUTIONS} revolutions)"
    line = _find_line(freqs, spectrum, 0.5 * shaft_hz, 0.01 * shaft_hz, 0.25 * shaft_hz)
    if line is None:
        return False, "no ½× line (1/3× and 1/4× not searched)"
    return True, f"line at {line.hz / shaft_hz:.3f}×, {line.height / line.floor:.0f} times its surroundings"


def _order_amplitudes(freqs: _Array, spectrum: _Array, shaft_hz: float) -> list[float | None]:
    """Return the highest value within 1 % of each of 1x-6x, ``None`` if that range passes half the sampling rate."""
    return [float(spectrum[np.abs(freqs - hz) <= _ORDER_WIDTH * hz].max()) if hz * (1 + _ORDER_WIDTH) <= freqs[-1]
            else None for hz in (k * shaft_hz for k in ORDERS)]


def _measure_healthy(x: _Array, fs: float, entered_hz: float) -> tuple[_Line | None, list[float | None]]:
    """Return the 1x line of a healthy record and 1x-6x at that speed, or at the entered one without a clear line."""
    freqs, spectrum = _amplitude_spectrum(x, fs)
    line = _shaft_line(freqs, spectrum, entered_hz)
    return line, _order_amplitudes(freqs, spectrum, line.hz if line else entered_hz)


def _shared_lines(rates: Mapping[str, float], shaft_hz: float) -> list[list[str]]:
    """Name, for each of 1x-6x, the bearing lines that may fall into its range; ``rates`` in Hz."""
    lines = {f"{m}×{name}" if m > 1 else name: m * rates[name]
             for name, multiples in (("BPFO", (1, 2, 3)), ("BPFI", (1, 2, 3)), ("BSF", (2, 4, 6))) for m in multiples}
    lines |= {"BPFI − 1×": rates["BPFI"] - shaft_hz, "BPFI + 1×": rates["BPFI"] + shaft_hz}
    return [[name for name, hz in lines.items() if abs(hz - k * shaft_hz) <= SLIP * hz + _ORDER_WIDTH * k * shaft_hz]
            for k in ORDERS]


def _judge_order(order: int, amplitude: float | None, healthy: Sequence[float | None], shared: Sequence[str],
                 factor: float, unit: str) -> tuple[bool | None, str]:
    """Return whether an order is raised (``None``: cannot be judged) and its text, scaled by ``factor``."""
    values = [value for value in healthy if value is not None]
    if amplitude is None or len(values) < len(healthy):
        return None, f"{order}× is above half the sampling rate"
    raised = None
    text = f"{order}× {amplitude * factor:.3g} {unit}".rstrip()
    if len(values) >= MIN_HEALTHY:
        limit = healthy_limit(values)
        raised = amplitude > limit
        text += f", healthy {stats.gmean(values) * factor:.3g}, limit {limit * factor:.3g}"
    elif values:
        text += f", {amplitude / stats.gmean(values):.2f} times healthy"
    if shared:
        raised = False if raised is False else None  # a bearing line can raise an order, not lower it
        text += f" (shared with {', '.join(shared)})"
    return raised, text


def _open_points(line: _Line | None, healthy: Mapping[str, _Line | None]) -> list[str]:
    """Return why an order row may stay without a verdict, from the 1x lines of the tested and healthy records."""
    reasons = [] if line else [_UNCONFIRMED]
    if unclear := ", ".join(name for name, own in healthy.items() if own is None):
        reasons.append(f"No clear 1× line in {unclear}")
    if len(healthy) < MIN_HEALTHY:
        reasons.append(f"Needs {MIN_HEALTHY} or more healthy recordings" if healthy else "Needs healthy recordings")
    return reasons


def _order_finding(row: _OrderRow, raised: Sequence[bool | None], texts: Sequence[str], half: bool | None,
                   half_text: str, reasons: Sequence[str]) -> Finding:
    """Combine the signs of a row; ``reasons`` end the text of a row without a verdict."""
    judged = [raised[k - 1] for k in row.orders]
    parts = [texts[k - 1] for k in row.orders]
    possible = len(judged) - judged.count(False)
    signs = [(True if judged.count(True) >= row.needed else None if possible >= row.needed else False, row.also)]
    if row.half_also:
        signs.append((half, row.half_also))
        parts.append(half_text)
    also = ", ".join(names for sign, names in signs if sign)
    result, ending = "No verdict", reasons
    if also:
        result, ending = "Check", ["Also: " + ", ".join(dict.fromkeys(also.split(", ")))]
    elif all(sign is False for sign, _ in signs):
        result, ending = "No sign", [row.note]
    return Finding(row.fault, result, ". ".join(filter(None, [row.prefix, "; ".join(parts), *ending])))


def _race_finding(race: str, own: tuple[str, float | None, str], other_race: str, other_score: float | None,
                  speed_found: bool) -> Finding:
    """Judge a race from its line, score and reason; ``other_score`` counts also if shaft harmonics hide its lines."""
    line, score, reason = own
    sentences = [f"{line}: {reason or f'score {score:.2f}, limit {BEARING_LIMIT:.2f}'}"]
    if score is None or reason:
        result = "No verdict"
    elif score <= BEARING_LIMIT:
        result = "No sign" if speed_found else "No verdict"
    elif other_score is None:
        result = "Check"
        sentences += [f"Also: {_RACE_ALSO}", f"The {other_race} cannot be judged"]
    elif score > other_score:
        result = "Found" if speed_found else "Check"
        sentences.append(f"Also: {_RACE_ALSO}")
    else:
        result = "Check"
        sentences.append(f"Also: {other_race} defect (higher score), {_RACE_ALSO}")
    if not speed_found:
        sentences.append(_UNCONFIRMED)
    return Finding(f"Bearing, {race}", result, ". ".join(sentences))


def _bearing_findings(x: _Array, fs: float, shaft_hz: float, rates: Mapping[str, float] | None,
                      speed_found: bool) -> list[Finding]:
    """Return the rows of outer race, inner race and ball from the first ``SCORE_SECONDS`` of ``x``; ``rates`` in Hz."""
    first = x[:round(SCORE_SECONDS * fs)]
    if rates is None or first.size < MIN_SCORE_SAMPLES:
        holder = "the record has" if first.size == x.size else f"its first {SCORE_SECONDS:g} s have"
        reason = ("No bearing data entered" if rates is None else
                  f"The bearing score needs {MIN_SCORE_SAMPLES} samples, {holder} {first.size}")
        return [Finding(f"Bearing, {part}", "No verdict", reason) for part in ("outer race", "inner race", "ball")]
    freqs, spectrum = kurtogram_band_spectrum(first, fs)
    outer, inner, ball = [(f"{name} {hz:.1f} Hz", *line_score(freqs, spectrum, hz, shaft_hz))
                          for name, hz in (("BPFO", rates["BPFO"]), ("BPFI", rates["BPFI"]),
                                           ("2×BSF", 2 * rates["BSF"]))]
    ball_text = f"{ball[0]}: {ball[2] or f'score {ball[1]:.2f}'}"
    return [_race_finding("outer race", outer, "inner race", inner[1], speed_found),
            _race_finding("inner race", inner, "outer race", outer[1], speed_found),
            Finding("Bearing, ball", "No verdict", f"{ball_text}. Not reliable enough to judge")]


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


def _checked_records(tested: ArrayLike, healthy: Mapping[str, ArrayLike], fs: float,
                     rpm: float) -> list[tuple[str, _Array]]:
    """Return names and signals, the tested one first; ValueError says which input is wrong.  Hz, rpm."""
    for quantity, value in (("fs", fs), ("rpm", rpm)):
        if not 0 < value < np.inf:
            raise ValueError(f"{quantity} must be a positive finite number, got {value}")
    records = [(name, _checked(name, signal)) for name, signal in [("tested signal", tested), *healthy.items()]]
    shortest, x = min(records, key=lambda record: record[1].size)
    revolutions = x.size * rpm / (60 * fs)
    if revolutions < MIN_REVOLUTIONS:
        raise ValueError(f"{shortest}: {int(revolutions)} revolutions, at least {MIN_REVOLUTIONS} are needed")
    compared = min(x.size, round(SCORE_SECONDS * fs))
    for name, x in records:
        if np.ptp(x[:compared]) == 0:  # a constant start gives a bearing score out of rounding noise
            raise ValueError(f"{name}: constant over the first {round(compared / fs, 2):g} s")
    return records


def _speed_warnings(freqs: _Array, spectrum: _Array, line: _Line | None, rpm: float, revolutions: float,
                    step_hz: float) -> list[str]:
    """Return what to know about the speed of the tested record; entered ``rpm``, ``step_hz`` = 1 / record length."""
    warnings = [] if line else [f"no clear 1× line within 2 % of {rpm:g} rpm; the entered speed is used"]
    if line:
        others = find_peaks(spectrum, height=max(SECOND_LINE * line.height, LINE_RATIO * line.floor))[0]
        distance = np.abs(freqs[others] - line.hz)
        # Closer than two steps a Hann window separates two lines only at some phases.
        others = others[(distance > 2 * step_hz) & (distance <= 0.04 * line.hz)]
        if others.size:
            second_hz = freqs[others[np.argmax(spectrum[others])]]
            warnings.append(f"two lines near 1×: {line.hz:.2f} Hz (used) and {second_hz:.2f} Hz")
    if revolutions < HALF_ORDER_REVOLUTIONS:
        warnings.append(f"½× line not searched: {int(revolutions)} of {HALF_ORDER_REVOLUTIONS} revolutions")
    return warnings


def _healthy_warnings(healthy: Mapping[str, _Line | None], line: _Line | None, step_hz: float) -> list[str]:
    """Return what limits the comparison with the 1x lines ``healthy``; ``step_hz`` = 1 / compared length [Hz]."""
    warnings = []
    if 0 < len(healthy) < 5:
        warnings.append(f"{len(healthy)} healthy recording{'s' * (len(healthy) > 1)}: 5 or more give a tighter limit")
    warnings += [f"{name} has no clear 1× line" for name, own in healthy.items() if own is None]
    warnings += [f"{name} runs at {60 * own.hz:.0f} rpm, the tested signal at {60 * line.hz:.0f} rpm"
                 for name, own in healthy.items()
                 if line and own and abs(own.hz - line.hz) > max(0.005 * line.hz, step_hz)]
    return warnings


def _record_warnings(records: Sequence[tuple[str, _Array]], fs: float, common: int, with_bearing: bool) -> list[str]:
    """Return what to know about the signals; ``common`` is the number of samples whose amplitudes are compared."""
    warnings = [f"{name}: 3 or more equal samples in a row at its extreme value; sensor or input probably saturated"
                for name, x in records
                if any(np.any(at[:-2] & at[1:-1] & at[2:]) for at in (x == x.max(), x == x.min()))]
    if any(x.size != common for _, x in records):
        warnings.append(f"amplitudes compared on the first {round(common / fs, 2):g} s")
    if with_bearing and records[0][1].size > SCORE_SECONDS * fs:
        warnings.append(f"bearing score from the first {SCORE_SECONDS:g} s")
    return warnings


def diagnose(x: ArrayLike, fs: float, rpm: float, bearing: Mapping[str, float] | None = None,
             healthy: Mapping[str, ArrayLike] | None = None, factor: float = 1.0, unit: str = "") -> Diagnosis:
    """
    Judge one record by the rules of docs/specs/diagnosis.md; ValueError names an input that cannot be used.

    Parameters
    ----------
    x : tested signal, any unit; at least ``MIN_REVOLUTIONS`` revolutions, at most ``MAX_SAMPLES`` samples.
    fs : sampling rate of all signals [Hz].
    rpm : entered shaft speed [rpm]; the 1x line is searched within 2 % of it.
    bearing : arguments of ``extract_bearing_fault_frequencies`` except ``rpm`` (lengths in one unit, degrees).
    healthy : displayed name and signal of healthy records of the same machine and sensor, unit of ``x``.
    factor, unit : used only for the amplitudes in the texts, which are peak values for ``factor`` 1.
    """
    records = _checked_records(x, healthy or {}, fs, rpm)
    tested, common = records[0][1], min(signal.size for _, signal in records)
    revolutions = tested.size * rpm / (60 * fs)
    freqs, spectrum = _amplitude_spectrum(tested, fs)
    line = _shaft_line(freqs, spectrum, rpm / 60)
    shaft_hz = line.hz if line else rpm / 60
    half, half_text = _half_order(freqs, spectrum, shaft_hz, revolutions)
    amplitudes = _order_amplitudes(*_amplitude_spectrum(tested[:common], fs), shaft_hz)
    references = {name: _measure_healthy(signal[:common], fs, rpm / 60) for name, signal in records[1:]}
    healthy_lines = {name: own for name, (own, _) in references.items()}
    rates = None if bearing is None else extract_bearing_fault_frequencies(60 * shaft_hz, **bearing)
    shared_lines = [[] for _ in ORDERS] if rates is None else _shared_lines(rates, shaft_hz)
    raised, texts = zip(*(_judge_order(k, amplitudes[k - 1], [own[k - 1] for _, own in references.values()], shared,
                                       factor, unit) for k, shared in zip(ORDERS, shared_lines)))
    # A line that is missing or not raised where the speed is not confirmed proves nothing: False becomes None.
    if line is None or None in healthy_lines.values():
        raised = tuple(r or None for r in raised)
    if line is None:
        half = half or None
    reasons = _open_points(line, healthy_lines)
    findings = (*_bearing_findings(tested, fs, shaft_hz, rates, line is not None),
                *(_order_finding(row, raised, texts, half, half_text, reasons) for row in _ORDER_ROWS),
                Finding("Crack", "No verdict", "; ".join(texts[:3]) + ". No tested rule; a crack may change only 1×"))
    warnings = (*_speed_warnings(freqs, spectrum, line, rpm, revolutions, fs / tested.size),
                *_healthy_warnings(healthy_lines, line, fs / common),
                *_record_warnings(records, fs, common, bearing is not None))
    return Diagnosis(findings, 60 * shaft_hz, line is not None, tuple(amplitudes), raised, half, warnings)
