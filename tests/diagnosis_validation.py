"""
diagnosis_validation.py
─────────────────────────────────────────────────────────────────────────────
General check of ``dsp_core.bearing_score``, ``dsp_core.order_lines`` and
``dsp_core.diagnostic_rules`` on artificial spectra and synthetic signals with
known amplitudes.  The evidence on measured recordings for the bearing limit
and the rules is in ``diagnosis_real_data_validation.py``.

Units: Hz, s, rpm; amplitudes are peak values in the unit of the signal; the
score is a ratio (log10), so it has no unit.

USAGE
-----
    python tests/diagnosis_validation.py
"""

from __future__ import annotations

import argparse
import itertools
import os
import re
import sys
import warnings
from collections.abc import Callable
from unittest import mock

import numpy as np

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from dsp_core import bearing_score  # noqa: E402
from dsp_core.bearing_score import BEARING_LIMIT, line_score, whitened_envelope_spectrum  # noqa: E402
from dsp_core.diagnostic_records import MAX_SAMPLES  # noqa: E402
from dsp_core.diagnostic_rules import (_ORDER_ROWS, Diagnosis, _healthy_scores, _order_finding,  # noqa: E402
                                       _shared_lines, diagnose, healthy_limit)
from dsp_core.envelope_kurtogram import compute_envelope_spectrum  # noqa: E402
from dsp_core.order_lines import order_line, shaft_line  # noqa: E402
from tests.envelope_validation import TestRunner  # noqa: E402

FREQS = np.linspace(0.0, 1000.0, 10001)  # 0.1 Hz step
SHAFT_HZ = 30.0
HIDDEN = "its lines cannot be told from shaft harmonics"
NO_DATA = "its spectrum is zero or missing around a multiple"

BASE = {1: 1.0, 2: 0.5, 3: 0.3, 4: 0.2, 5: 0.2, 6: 0.2}  # peak amplitude of each order
NAMES = ("1: a", "2: b", "3: c", "4: d", "5: e")
ORDER_ROWS = FIRST, HIGHER = ("1× vibration", "2×-6× vibration")
OVERALL = "Overall level"
OPEN_TEXTS = {
    "Looseness": "Check: bolts and foot; amplitude and phase on both sides of each joint",
    "Rub": "Check: 1× phase over time at constant speed, run-up against run-down, orbit",
    "Crack": "Check: 1× and 2× amplitude and phase over weeks at the same speed and load, "
             "run-down against an earlier run-down"}
HALF_TEXT = r"Line at 0\.500×, \d+ times its surroundings; healthy machines show it too\. "
BEARING_CHECK = "Check: noise, bearing temperature, the trend against earlier recordings"
UNSEEN = f"No defect line seen; this does not clear the bearing. {BEARING_CHECK}"
RACES = ("Bearing, outer race", "Bearing, inner race")
BALLS_9 = {"n_balls": 9, "d_ball": 7.94, "d_pitch": 39.04, "contact_angle": 0.0}  # mm, degrees
ON_HARMONICS = {"n_balls": 8, "d_ball": 10.0, "d_pitch": 40.0, "contact_angle": 0.0}  # BPFO 3.00x, BPFI 5.00x
B6309 = {"n_balls": 8, "d_ball": 17.462, "d_pitch": 72.5, "contact_angle": 0.0}  # BPFO 3.04x, BPFI 4.96x
UNCONFIRMED = "No clear 1× line: speed not confirmed"  # bearing rows
NO_LINE = "No clear 1× line in the tested signal"  # order rows
ANALYSED = ", counted from the start of the analysed part"  # the place of a constant stretch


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


def test_line_search(runner: TestRunner) -> None:
    print("\nLine search on artificial spectra")
    for height, expected in ((4.9, False), (5.1, True)):  # times the floor
        found = shaft_line(FREQS, spectrum_with([SHAFT_HZ], height), SHAFT_HZ)
        runner.check(f"1× of {height} on a floor of 1", (found is not None) == expected, f"{found}")
    for beside, expected in ((182.4, False), (183.6, True)):  # 6x is compared with 5.9x-6.1x = 177-183 Hz
        found = order_line(FREQS, spectrum_with([180.0], 10.0) + spectrum_with([beside], 300.0), 6, SHAFT_HZ)
        runner.check(f"6× of 10 beside a line of 300 at {beside} Hz", (found is not None) == expected, f"{found}")
    bell = 7.0 * np.exp(-0.5 * ((FREQS - 30.03) / 0.1) ** 2)  # its logarithm is a parabola: 30.03 Hz comes out exactly
    found = shaft_line(FREQS, bell, SHAFT_HZ)
    # 1e-9 Hz: rounding of the logarithms.  The height stays the highest value of the spectrum, at 30.0 Hz.
    runner.check("frequency between two values, height at the nearest one", found is not None
                 and abs(found.hz - 30.03) < 1e-9 and found.height == bell.max(), f"{found}, {bell.max():.4f}")


def test_line_between_zeros(runner: TestRunner) -> None:
    """Noise-free spectra have lines whose neighbours are exactly 0, or equal: the frequency must stay a number."""
    freqs = np.arange(200) * 0.5
    for label, around in (("both neighbours 0", (0.0, 1.0, 0.0)), ("one neighbour 0", (0.0, 1.0, 0.5)), ("three equal lines", (1.0, 1.0, 1.0))):
        spectrum = np.full(freqs.size, 1e-3)
        spectrum[59:62] = around
        found = shaft_line(freqs, spectrum, 30.0)
        # 0.25 Hz: half a step of the frequency axis, the most an interpolation between three lines can move.
        runner.check(f"Line with {label}", found is not None and abs(found.hz - 30.0) <= 0.25, str(found))


def test_whitened_envelope_spectrum(runner: TestRunner) -> None:
    print("\nEnvelope spectrum of the whitened signal")
    for n in (1000, 1001):
        x = np.random.default_rng(n).standard_normal(n) + 3.0
        freqs, spectrum = whitened_envelope_spectrum(x, 500.0)
        runner.check(f"{n} samples: frequencies", freqs.size == spectrum.size == n // 2 + 1
                     and np.allclose(freqs, np.arange(n // 2 + 1) * 500.0 / n, rtol=1e-12), f"up to {freqs[-1]} Hz")
        # The definition, summed term by term: lines between 0 Hz and half the rate, each with magnitude 1.
        ks, turns_ = np.arange(1, (n + 1) // 2), np.outer(np.arange(n), np.arange(n)) % n / n
        dft = np.exp(-2j * np.pi * turns_)
        phases = np.angle(dft[ks] @ x)
        squared = np.abs(dft[:, ks].conj() @ np.exp(1j * phases) / n) ** 2
        expected = np.abs(dft[:n // 2 + 1] @ np.log(squared + 1e-6 * squared.mean()))
        expected[0] = 0.0  # the mean is removed
        tolerance = 1e-9 * expected.max()  # rounding of the sums; the smallest lines have no digits of their own
        for name, signal in (("definition", x), ("1000 times the signal", 1000.0 * x), ("shifted mean", x + 50.0)):
            error = np.abs(whitened_envelope_spectrum(signal, 500.0)[1] - expected).max()
            runner.check(f"{n} samples: {name}", error <= tolerance, f"largest error {error:.1e}")
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        sine = whitened_envelope_spectrum(np.tile([1.0, 0.0, -1.0, 0.0], 250), 1000.0)[1]
        # Equal pairs of samples: the line at half the rate is exactly 0, the others are not.
        pairs = whitened_envelope_spectrum(np.repeat(np.random.default_rng(0).standard_normal(500), 2), 1000.0)[1]
        two = whitened_envelope_spectrum(np.array([0.0, 1.0]), 1000.0)[1]  # only the line at half the rate, no phase
        three = whitened_envelope_spectrum(np.array([0.0, 1.0, 3.0]), 1000.0)[1]
    runner.check("2 samples: a zero spectrum", two.tolist() == [0.0, 0.0], f"{two}")
    runner.check("3 samples: finite", three.size == 2 and bool(np.all(np.isfinite(three))), f"{three}")
    runner.check("one sine: a zero spectrum", sine.size == 501 and not sine.any(), f"{sine[:3]}")
    runner.check("one line of exactly 0", bool(np.all(np.isfinite(pairs))) and pairs.any(), f"{pairs[:3]}")

    fs, fault_hz = 12000.0, 107.0
    t, rng = np.arange(int(4 * fs)) / fs, np.random.default_rng(1)
    # Real rolling elements slip, here by 1 % of an interval; exactly periodic impacts vanish among the whitened lines.
    impacts = np.r_[0.0, np.cumsum((1 + 0.01 * rng.standard_normal(500)) / fault_hz)]
    since = t - impacts[np.searchsorted(impacts, t, side="right") - 1]  # time since the last impact [s]
    ringing = np.exp(-since * 800.0) * np.sin(2 * np.pi * 3000.0 * since)
    x = ringing + 0.15 * rng.standard_normal(t.size)
    x += 100.0 * np.abs(ringing).max() * np.cos(2 * np.pi * SHAFT_HZ * t)
    score, reason = line_score(*whitened_envelope_spectrum(x, fs), fault_hz, SHAFT_HZ)
    full = compute_envelope_spectrum(x, fs)
    plain, _ = line_score(full["freqs"], full["spectrum"], fault_hz, SHAFT_HZ)
    runner.check("impacts under a shaft line 100 times as high", not reason and score > BEARING_LIMIT >= plain,
                 f"score {score:.2f}, without whitening {plain:.2f}")
    # Five one-sample impacts at random places, each 100 times as high as those of the bearing.
    x = ringing + 0.15 * rng.standard_normal(t.size)
    x[rng.integers(0, x.size, 5)] += 100.0 * np.abs(ringing).max()
    score, reason = line_score(*whitened_envelope_spectrum(x, fs), fault_hz, SHAFT_HZ)
    spectrum = np.fft.rfft(x - x.mean())
    spectrum[[0, -1]] = 0.0
    spectrum[1:-1] /= np.abs(spectrum[1:-1])
    squared = np.abs(np.fft.ifft(spectrum, x.size)) ** 2  # the same envelope, no logarithm
    plain, _ = line_score(np.fft.rfftfreq(x.size, 1 / fs), np.abs(np.fft.rfft(squared - squared.mean())), fault_hz,
                          SHAFT_HZ)
    runner.check("impacts of a bearing among a few hard ones", not reason and score > BEARING_LIMIT >= plain,
                 f"score {score:.2f}, without the logarithm {plain:.2f}")
    # 100 records of 50 turns at 25 Hz; both races fit below 500 Hz.
    scores = [line_score(*whitened_envelope_spectrum(np.random.default_rng(seed).standard_normal(2000), 1000.0),
                         order * 25.0, 25.0) for seed in range(100) for order in race_rates(BALLS_9)]
    highest = max(score for score, _ in scores)
    runner.check("only noise, 50 turns", highest <= BEARING_LIMIT and not any(reason for _, reason in scores),
                 f"highest of {len(scores)} scores {highest:.2f}")


def machine(orders: dict[float, float], revs: float = 200, fr: float = 30.0, fs: float = 3000.0,
            noise: float = 1e-3, seed: int = 0) -> np.ndarray:
    """Return cosines of the given peak amplitudes at ``orders`` times ``fr`` [Hz], random phases, plus noise."""
    rng = np.random.default_rng(seed)
    t = np.arange(round(revs / fr * fs)) / fs
    x = noise * rng.standard_normal(t.size)
    for (order, peak), phase in zip(orders.items(), rng.uniform(0.0, 2 * np.pi, len(orders))):
        x += peak * np.cos(2 * np.pi * order * fr * t + phase)
    return x


def raised(factor: float, *orders: int) -> dict[float, float]:
    """Return ``BASE`` with ``orders`` multiplied by ``factor``."""
    return {k: a * (factor if k in orders else 1.0) for k, a in BASE.items()}


def family(orders: dict[float, float] = BASE, scatter: float = 0.12, seed: int = 100, **kwargs) -> dict[str, np.ndarray]:
    """
    Return five healthy records whose log amplitudes are ``scatter`` apart.

    With 0.12 their limit is exp(t(0.99; 4) * 0.189737 * sqrt(1.2)) = 2.1788 times their geometric mean.
    """
    return {name: machine({k: a * np.exp(scatter * (i - 2)) for k, a in orders.items()}, seed=seed + i, **kwargs)
            for i, name in enumerate(NAMES)}


def race_rates(bearing: dict[str, float]) -> tuple[float, float]:
    """Return BPFO and BPFI as multiples of the shaft speed (contact angle 0)."""
    half, ratio = bearing["n_balls"] / 2, bearing["d_ball"] / bearing["d_pitch"]
    return half * (1 - ratio), half * (1 + ratio)


def modulated(outer: float, inner: float, bearing: dict[str, float] = BALLS_9, shaft: float = 1.0) -> np.ndarray:
    """Return 10 s at 12 kHz, 30 Hz shaft: noise of r.m.s. 1 modulated at BPFO + 0.5 % and BPFI - 0.5 %."""
    t = np.arange(120000) / 12000.0
    bpfo, bpfi = race_rates(bearing)
    envelope = 1.0 + sum(outer * np.cos(2 * np.pi * k * 1.005 * bpfo * 30.0 * t)
                         + inner * np.cos(2 * np.pi * k * 0.995 * bpfi * 30.0 * t) for k in (1, 2, 3))
    return shaft * np.cos(2 * np.pi * 30.0 * t) + envelope * np.random.default_rng(0).standard_normal(t.size)


def turns(late_hz: float, seconds: float, fs: float) -> np.ndarray:
    """Return the shaft turns made up to each sample: 30 Hz for the first 10 s, then ``late_hz``."""
    return np.cumsum(np.where(np.arange(round(seconds * fs)) < 10 * fs, 30.0, late_hz)) / fs


def results(diagnosis: Diagnosis, faults: tuple[str, ...] = ORDER_ROWS) -> list[str]:
    """Return the results of ``faults`` in that order."""
    found = {f.fault: f.result for f in diagnosis.findings}
    return [found[fault] for fault in faults]


def evidence(diagnosis: Diagnosis, fault: str) -> str:
    """Return the evidence text of ``fault``."""
    return {f.fault: f.evidence for f in diagnosis.findings}[fault]


def names_race(diagnosis: Diagnosis | None, race: str) -> bool:
    """
    Tell whether ``race`` is above the limit and the higher of the two, both judged, at a confirmed speed.

    The rules called this "Found" until the third exam; the exams still count it.
    """
    if diagnosis is None or results(diagnosis, (race,)) != ["Check"]:
        return False
    return not any(text in evidence(diagnosis, race) for text in ("(higher score)", "cannot be judged", UNCONFIRMED))


def check_error(runner: TestRunner, name: str, words: str, call: Callable[[], object]) -> None:
    """Check that ``call`` raises a ValueError whose message contains ``words``."""
    try:
        call()
    except ValueError as exc:
        runner.check(name, words in str(exc), str(exc))
    else:
        runner.check(name, False, "no error")


def test_healthy_limit(runner: TestRunner) -> None:
    print("\nHealthy limit")
    limit = healthy_limit(np.exp([0.0, 0.12, 0.24, 0.36, 0.48]))
    # The reference is computed from the tabulated t(0.99; 4) = 3.746947, which has seven digits.
    runner.check("prediction limit", abs(limit / 2.769837 - 1) < 1e-6, f"{limit:.6f}")
    limit = healthy_limit([2.0] * 5)
    runner.check("ratio limit without scatter", abs(limit - 4.0) < 1e-12, f"{limit}")  # exact but for rounding
    limit = healthy_limit([2.0] * 3)
    runner.check("three records are enough", abs(limit - 4.0) < 1e-12, f"{limit}")  # exact but for rounding
    for bad in ([1, 1], [1, 1, 0], [1, 1, np.nan], [1, 1, np.inf]):
        check_error(runner, f"refused: {bad}", str(float(bad[-1])), lambda bad=bad: healthy_limit(bad))


def test_speed(runner: TestRunner) -> None:
    print("\nAmplitudes and shaft speed")
    for revs in (60, 200):
        x = machine({1: 2.0, 2: 0.5, 3: 0.25}, revs=revs, fr=29.7)
        d = diagnose(x, 3000.0, 1800.0)
        error = max(abs(a / known - 1) for a, known in zip(d.amplitudes, (2.0, 0.5, 0.25)))
        # Zero-padding to 4 times the length leaves a Hann loss of at most 1.0 %.
        runner.check(f"amplitudes, {revs} revolutions", error < 0.011, f"largest error {100 * error:.2f} %")
        # 0.01 fs/N: the interpolation errs by 0.0002 fs/N and 0.004 with a hundred times this noise, the grid by 0.125.
        runner.check(f"speed, {revs} revolutions",
                     d.speed_found and abs(d.rpm - 1782.0) <= 0.01 * 60.0 * 3000.0 / x.size, f"{d.rpm:.3f} rpm")
    x = machine(BASE)
    plain, offset = (np.array(diagnose(signal, 3000.0, 1800.0).amplitudes) for signal in (x, x + 1e6))
    # Adding 1e6 rounds every sample to 1e-10.
    runner.check("a constant offset is removed", np.allclose(plain, offset, rtol=1e-8), f"{offset}")
    found = [diagnose(machine({1: 1.0, order: 0.5}), 3000.0, 1800.0).amplitudes[3] for order in (4.03, 4.06)]
    # 1.1 %: the Hann loss.  0.01: side lobes and noise of a line outside the range of 3.96x to 4.04x.
    runner.check("4× is searched within 1 %", abs(found[0] / 0.5 - 1) < 0.011 and found[1] < 0.01, f"{found}")
    for entered in (1766.0, 1834.0):  # 1.9 % off; 0.5 rpm is 0.06 fs/N, far above the error of the interpolation
        d = diagnose(x, 3000.0, entered)
        runner.check(f"1× found from {entered:g} rpm", d.speed_found and round(d.rpm) == 1800, f"{d.rpm:.2f} rpm")
    wrong = []
    for order in np.r_[np.linspace(0.90, 0.975, 16), np.linspace(1.025, 1.10, 16)]:
        for revs in (50, 100, 400):
            d = diagnose(machine({order: 1.0}, revs=revs), 3000.0, 1800.0)
            if d.speed_found or d.warnings[0] != "no clear 1× line within 2 % of 1800 rpm; the entered speed is used":
                wrong.append((round(order, 3), revs))
    runner.check("a line outside 2 % is not the shaft", not wrong, f"wrong at {wrong}")

    d = diagnose(machine({1: 0.4, 1.027: 1.0}, fr=2920 / 60, noise=0.05), 3000.0, 2920.0)
    # 4 rpm: about one frequency step of the padded spectrum, fs/(4N) = 3.65 rpm.
    runner.check("1× beside a stronger line", abs(d.rpm - 2920.0) <= 4.0 and "two lines near 1×" in d.warnings[0],
                 f"{d.rpm:.1f} rpm, {d.warnings}")
    d = diagnose(machine({1: 0.15, 50 / 49.25: 1.0}, fr=49.25, revs=492.5, fs=5000.0), 5000.0, 2955.0)
    runner.check("1× beside a much stronger mains line",
                 d.warnings == ("two lines near 1×: 50.00 Hz (used) and 49.25 Hz", "1× line at 3000 rpm, 1.5 % above the "
                                "entered 2955 rpm: the orders are read from the line"), f"{d.rpm:.1f} rpm, {d.warnings}")
    speeds = [diagnose(machine({1: 0.0101}, noise=0.1, seed=seed), 3000.0, 1800.0) for seed in range(20)]
    # 20 seeds: only 2 to 6 noise peaks per record lie beside the line, one record alone would prove little.
    runner.check("noise beside a weak 1× is no second line",
                 all(d.speed_found and not any("two lines" in w for w in d.warnings) for d in speeds),
                 f"1× found in {sum(d.speed_found for d in speeds)} of 20")
    for steps, expected in ((1.6, 0), (2.6, 20)):  # distance of the second line in steps of 1 / record length
        records = [machine({1: 1.0, 1 + steps / 200: 0.9}, seed=seed) for seed in range(20)]
        # 20 seeds: whether two lines closer than two steps give two peaks depends on their random phases.
        warned = sum(any("two lines" in w for w in diagnose(x, 3000.0, 1800.0).warnings) for x in records)
        runner.check(f"second line {steps} steps away", warned == expected, f"warned in {warned} of 20")


def test_raised(runner: TestRunner) -> None:
    print("\nRaised orders against healthy records")
    for name, scatter, factors in (("scatter", 0.12, (2.1, 2.26)), ("ratio", 0.0, (1.95, 2.05))):
        for factor, expected in zip(factors, ("No sign", "Check")):
            d = diagnose(machine(raised(factor, 1)), 3000.0, 1800.0, healthy=family(scatter=scatter))
            runner.check(f"raised by the {name}: {factor} times", results(d)[0] == expected, evidence(d, FIRST))
    healthy = family(fr=1775 / 60, revs=100)
    for factor, expected in ((2.1, "No sign"), (2.26, "Check")):
        d = diagnose(machine({**raised(factor, 1), 0.5: 0.2}), 3000.0, 1788.0, healthy=healthy)
        runner.check(f"own speed and full length: {factor} times",
                     results(d)[0] == expected and d.half_order_line is True, evidence(d, FIRST))
    longer = np.r_[machine(BASE, revs=100), machine({**raised(3.0, 1), 0.5: 0.2}, revs=100)]
    d = diagnose(longer, 3000.0, 1800.0, healthy=family(revs=100))
    runner.check("orders from the common length, ½× from the whole record",
                 results(d)[0] == "No sign" and d.half_order_line is True, evidence(d, FIRST))
    longer = {name: np.r_[signal, machine(raised(3.0, *BASE))] for name, signal in family().items()}
    d = diagnose(machine(raised(3.0, *BASE)), 3000.0, 1800.0, healthy=longer)
    runner.check("healthy orders from the start of the records", results(d) == ["Check"] * 2, evidence(d, HIGHER))
    hits = 0
    three = {k: BASE[k] for k in (1, 2, 3)}
    for seed in range(20):  # 20 seeds x 3 orders: the nominal 1 % of false decisions needs a count
        d = diagnose(machine(three, revs=180, noise=0.3, seed=seed), 3000.0, 1800.0,
                     healthy=family(three, revs=1800, noise=0.3, seed=1000 + 10 * seed))
        hits += d.raised[3:].count(True)
    # At the nominal 1 % more than 3 of 60 has a probability of 0.3 %.
    runner.check("longer healthy records do not raise the noise", hits <= 3, f"{hits} of 60")


def test_rows(runner: TestRunner) -> None:
    print("\nOrder rows")
    healthy = family()
    cases = [((1,), {FIRST}), ((2,), {HIGHER}), ((1, 2), {*ORDER_ROWS}), ((3, 5), {HIGHER}), ((4,), set()), ((), set())]
    for orders, checked in cases:
        d = diagnose(machine(raised(3.0, *orders)), 3000.0, 1800.0, healthy=healthy)
        expected = ["Check" if fault in checked else "No sign" for fault in ORDER_ROWS]
        if orders == (4,):
            expected[1] = "No verdict"  # one raised order of 3x-6x is shown, it is not a sign
            runner.check("4× alone is named", evidence(d, HIGHER).endswith(
                ". 4× alone is above its limit: one order of 3×-6× is not counted as a sign. "
                "Check: the spectrum at 4× against a healthy recording"), evidence(d, HIGHER))
        runner.check(f"raised {orders}", results(d) == expected and d.raised == tuple(k in orders for k in BASE),
                     f"{results(d)}, raised {d.raised}")
        runner.check(f"raised {orders}: other faults", results(d, tuple(OPEN_TEXTS)) == ["No verdict"] * 3
                     and {fault: evidence(d, fault) for fault in OPEN_TEXTS} == OPEN_TEXTS, evidence(d, "Rub"))
    note = ". Misalignment may raise only 1×, or show in the axial direction"
    runner.check("note of 2×-6×", evidence(d, HIGHER).endswith(note), evidence(d, HIGHER))
    runner.check("no note of 1×", evidence(d, FIRST) == "1× 1, healthy 1, limit 2.18", evidence(d, FIRST))
    faults = [f.fault for f in d.findings]
    runner.check("nine rows in order", faults == [*RACES, "Bearing, ball", *ORDER_ROWS, OVERALL, *OPEN_TEXTS], f"{faults}")

    for count, needs, warned in ((0, "Needs healthy recordings", False),
                                 (1, "Needs 3 or more healthy recordings", "1 healthy recording: "),
                                 (2, "Needs 3 or more healthy recordings", "2 healthy recordings: ")):
        d = diagnose(machine(raised(10.0, *BASE)), 3000.0, 1800.0, healthy=dict(list(healthy.items())[:count]))
        texts = [evidence(d, fault) for fault in ORDER_ROWS]
        warnings = (f"{warned}5 or more give a tighter limit",) if warned else ()
        runner.check(f"{count} healthy records", results(d) == ["No verdict"] * 2 and d.raised == (None,) * 6
                     and all(text.endswith(". " + needs) for text in texts)
                     and ("times healthy" in texts[0]) == bool(count) and d.warnings == warnings, texts[0])
    healthy_1, healthy_2 = np.exp(-0.24), np.exp(-0.18)  # geometric mean of the first one and the first two records
    for count, mean in ((1, healthy_1), (2, healthy_2)):
        d = diagnose(machine(raised(10.0, *BASE)), 3000.0, 1800.0, healthy=dict(list(healthy.items())[:count]))
        text = f"1× 10, {10 / mean:.2f} times healthy. Needs 3 or more healthy recordings"
        runner.check(f"ratio to {count} healthy", evidence(d, FIRST) == text, evidence(d, FIRST))


def test_row_rule(runner: TestRunner) -> None:
    print("\nOrder rows from given signs")
    texts, needs = [f"{k}×" for k in BASE], ["Needs more"]
    yes, no, unknown = True, False, None
    cases = [((no, unknown, yes, no, no), "No verdict"), ((no, unknown, unknown, no, no), "No verdict"),
             ((no, unknown, no, no, no), "No sign"), ((unknown, no, no, no, no), "No verdict"),
             ((unknown, yes, yes, no, no), "Check"), ((no, no, no, yes, no), "No verdict")]  # signs of 2x-6x
    for signs, expected in cases:
        row = _order_finding(_ORDER_ROWS[1], (no, *signs), texts, needs)
        runner.check(f"2×-6× {signs}", row.result == expected, row.result)
    for sign, expected in ((yes, "Check"), (unknown, "No verdict"), (no, "No sign")):
        row = _order_finding(_ORDER_ROWS[0], (sign, *[not sign] * 5), texts, needs)
        runner.check(f"1× {sign}, the others opposite", row.result == expected, row.result)

    def met(signs: tuple[bool, ...]) -> bool:
        return signs[0] or sum(signs[1:]) >= 2  # 2x, or two of 3x-6x

    wrong = []
    for signs in itertools.product((yes, no, unknown), repeat=5):
        # An open order may turn out either way: a verdict is due only if every outcome gives the same.
        outcomes = {met(way) for way in itertools.product(*[(yes, no) if s is None else (s,) for s in signs])}
        alone = outcomes == {False} and yes in signs  # one of 3x-6x is raised and no other can be
        expected = "No verdict" if len(outcomes) == 2 or alone else "Check" if outcomes == {True} else "No sign"
        row = _order_finding(_ORDER_ROWS[1], (no, *signs), texts, needs)
        order = signs.index(yes) + 2 if alone else 0
        if (row.result != expected or row.evidence.endswith(". Needs more") != (len(outcomes) == 2)
                or (f". {order}× alone is above its limit" in row.evidence) != alone):
            wrong.append(signs)
    runner.check("2×-6×: all 243 combinations", not wrong, f"wrong at {wrong[:3]}")


def test_texts(runner: TestRunner) -> None:
    print("\nEvidence texts")
    healthy = family()
    causes = {
        FIRST: "unbalance, looseness, misalignment, bow, rub, crack, coupling fault, loose rotating part, "
               "weak foundation, load, resonance, electrical (motor or mains), nearby machine",
        HIGHER: "misalignment, looseness, unbalance, rub, bearing defect, crack, bow, coupling fault, "
                "pipe strain or soft foot, blade pass, gear error, load, resonance, electrical (motor or mains), "
                "another shaft"}
    d = diagnose(machine({**raised(3.0, *BASE), 0.5: 0.2}), 3000.0, 1800.0, healthy=healthy)
    for fault, names in causes.items():
        runner.check(f"causes of {fault}", evidence(d, fault).split(". ")[-1] == f"Possible causes: {names}",
                     evidence(d, fault))
    runner.check("2×-6× names every order in turn", re.sub(r"[^×;]*, healthy [^;]*?, limit \d\.\d+", "",
                 evidence(d, HIGHER)).startswith("2×; 3×; 4×; 5×; 6×. "), evidence(d, HIGHER))

    x = machine(raised(3.0, 1))
    d = diagnose(x, 3000.0, 1800.0, healthy=healthy, factor=1 / np.sqrt(2), unit="g RMS")
    text = f"1× 2.12 g RMS, healthy 0.707, limit 1.54. Possible causes: {causes[FIRST]}"
    plain = diagnose(x, 3000.0, 1800.0, healthy=healthy)
    runner.check("unit and factor change only the text",
                 evidence(d, FIRST) == text and d.amplitudes == plain.amplitudes and d.raised == plain.raised,
                 evidence(d, FIRST))
    d = diagnose(x, 3000.0, 1800.0, healthy=healthy, factor=0.1)
    runner.check("a factor of 0.1 does not change the decision", d.raised == plain.raised, evidence(d, FIRST))


def test_unconfirmed_speed(runner: TestRunner) -> None:
    print("\nSpeed not confirmed")
    healthy = family()
    d = diagnose(machine({**raised(3.0, *BASE), 0.5: 0.2}), 3000.0, 1860.0, healthy=healthy)
    runner.check("speed 3 % off", "No sign" not in results(d) and False not in (*d.raised, d.half_order_line)
                 and all(NO_LINE in evidence(d, fault) for fault in ORDER_ROWS), f"{results(d)}, raised {d.raised}")
    quiet = diagnose(machine(BASE), 3000.0, 1860.0, healthy=healthy)
    runner.check("speed 3 % off, nothing raised: no row says No sign", "No sign" not in [f.result for f in quiet.findings]
                 and results(quiet, (OVERALL,)) == ["No verdict"]
                 and evidence(quiet, OVERALL) == ("RMS 1.00 times the healthy mean, limit 2.18 times. "
                                                  f"{NO_LINE}. No clear 1× line in {', '.join(NAMES)}"),
                 f"{[f.result for f in quiet.findings]}, {evidence(quiet, OVERALL)}")
    loud = diagnose(machine(raised(3.0, *BASE)), 3000.0, 1860.0, healthy=healthy)
    runner.check("speed 3 % off, three times the level: still Check", results(loud, (OVERALL,)) == ["Check"],
                 evidence(loud, OVERALL))
    d = diagnose(modulated(0.2, 0.0), 12000.0, 1860.0, bearing=BALLS_9)
    runner.check("speed 3 % off: races", set(results(d, RACES)) <= {"Check", "No verdict"}, f"{results(d, RACES)}")
    d = diagnose(modulated(0.2, 0.0, shaft=0.0), 12000.0, 1800.0, bearing=BALLS_9)
    runner.check("race lines without 1×", results(d, RACES)[0] == "Check"
                 and evidence(d, RACES[0]).endswith(". " + UNCONFIRMED), evidence(d, RACES[0]))
    d = diagnose(modulated(0.0, 0.0, shaft=0.0), 12000.0, 1800.0, bearing=BALLS_9)
    runner.check("no race lines and no 1×", results(d, RACES) == ["No verdict"] * 2
                 and evidence(d, RACES[1]).endswith(f"limit 0.70. {UNSEEN}. {UNCONFIRMED}"), evidence(d, RACES[1]))

    without = {k: a for k, a in BASE.items() if k != 1}
    d = diagnose(machine(without), 3000.0, 1800.0, healthy=healthy)
    runner.check("tested record without 1×", results(d) == ["No verdict"] * 2 and d.raised == (None,) * 6
                 and d.half_order_line is None and all(NO_LINE in evidence(d, f) for f in ORDER_ROWS),
                 f"{results(d)}, raised {d.raised}")
    d = diagnose(machine({**without, 0.5: 0.2}), 3000.0, 1800.0)
    runner.check("a ½× line is shown without 1×", d.half_order_line is True
                 and re.fullmatch(HALF_TEXT + re.escape(OPEN_TEXTS["Rub"]), evidence(d, "Rub")) is not None,
                 evidence(d, "Rub"))
    d = diagnose(machine(raised(3.0, 1)), 3000.0, 1800.0,
                 healthy={**healthy, "2: b": machine(BASE, fr=29.1, seed=101)})
    runner.check("healthy record without 1×", results(d)[0] == "No verdict" and False not in d.raised
                 and evidence(d, FIRST).endswith(". No clear 1× line in 2: b")
                 and d.half_order_line is False, evidence(d, FIRST))
    healthy_1 = family({**BASE, 1: 0.0004}, noise=0.05)
    d = diagnose(machine(BASE, noise=0.05), 3000.0, 1773.0, healthy=healthy_1)
    runner.check("healthy without 1×, speed entered wrong", results(d) == ["Check", "No verdict"]
                 and sum("has no clear 1× line" in w for w in d.warnings) == 5, evidence(d, HIGHER))
    d = diagnose(machine({k: 3 * a for k, a in without.items()}), 3000.0, 1806.0, healthy=healthy)
    runner.check("raised orders count without 1×", d.raised == (None,) + (True,) * 5
                 and results(d) == ["No verdict", "Check"] and evidence(d, "Rub") == OPEN_TEXTS["Rub"]
                 and d.half_order_line is None, f"raised {d.raised}; {evidence(d, HIGHER)}")
    d = diagnose(machine(without), 3000.0, 1800.0, healthy={"1: a": machine(without, seed=1), "2: b": machine(without)})
    reasons = f". {NO_LINE}. No clear 1× line in 1: a, 2: b. Needs 3 or more healthy recordings"
    runner.check("reasons in order", evidence(d, FIRST).endswith(reasons), evidence(d, FIRST))


def test_measured_speed(runner: TestRunner) -> None:
    print("\nSpeed measured by a sensor")
    entered = "no clear 1× line within 2 % of 1800 rpm; the entered speed is used"
    others = "Also: race waviness, wear, bad mounting, ball defect. Healthy bearings can show it too"
    for depth, measured, expected, ending in ((0.2, False, "Check", f"{others}. {UNCONFIRMED}"),
                                              (0.2, True, "Check", others),
                                              (0.0, False, "No verdict", f"{UNSEEN}. {UNCONFIRMED}"),
                                              (0.0, True, "No verdict", UNSEEN)):
        d = diagnose(modulated(depth, 0.0, shaft=0.0), 12000.0, 1800.0, bearing=BALLS_9, rpm_measured=measured)
        runner.check(f"no 1×, defect {depth}, measured {measured}", results(d, RACES)[0] == expected
                     and evidence(d, RACES[0]).endswith(f", limit 0.70. {ending}") and not d.speed_found
                     and d.warnings == (entered.replace("entered", "measured") if measured else entered,),
                     f"{evidence(d, RACES[0])}; {d.warnings}")
        runner.check(f"no 1×, defect {depth}, measured {measured}: order rows", results(d) == ["No verdict"] * 2
                     and all(NO_LINE in evidence(d, fault) for fault in ORDER_ROWS), evidence(d, FIRST))
    x = modulated(0.2, 0.0) + 3.0 * np.cos(2 * np.pi * 30.3 * np.arange(120000) / 12000.0)
    d = diagnose(x, 12000.0, 1800.0, bearing=BALLS_9, rpm_measured=True)
    # 0.5 rpm is 0.08 fs/N, far above the error of the interpolation; 1 %: the Hann loss and the noise.
    runner.check("stronger line 1 % beside the measured speed", names_race(d, RACES[0])
                 and evidence(d, RACES[0]).startswith("BPFO 107.5 Hz") and abs(d.rpm - 1818.0) < 0.5
                 and abs(d.amplitudes[0] / 3.0 - 1) < 0.011, f"{evidence(d, RACES[0])}; {d.rpm:.1f} rpm")
    # Seen from 30.3 Hz a BPFO of 4.12 x 30 Hz would reach into the range of 4x; at the same speed it does not.
    bearing = {"n_balls": 10, "d_ball": 40.0 * (1 - 4.12 / 5), "d_pitch": 40.0, "contact_angle": 0.0}
    d = diagnose(machine(raised(3.0, 4), fr=30.3), 3000.0, 1800.0, bearing=bearing, healthy=family(fr=30.3),
                 rpm_measured=True)
    runner.check("lines shared with orders at the measured speed", d.raised[3] is True, evidence(d, HIGHER))


def test_speed_of_each_part(runner: TestRunner) -> None:
    print("\nEvery part is measured at its own shaft speed")
    healthy = family()
    slower = turns(29.5, 60.0, 3000.0)
    x = sum(3 * a * np.cos(2 * np.pi * k * slower + k) for k, a in BASE.items())  # k: any fixed phase
    x += 1e-3 * np.random.default_rng(0).standard_normal(x.size)
    d = diagnose(x, 3000.0, 1785.0, healthy=family(fr=29.5, revs=295))
    # 0.5 rpm is 0.08 fs/N of the common 10 s, far above the error of the interpolation.
    runner.check("speed change after the common part", results(d) == ["Check"] * 2 and round(d.rpm) == 1770
                 and all(f"{name} runs at 1770 rpm, the tested signal at 1800 rpm" in d.warnings for name in NAMES),
                 f"{evidence(d, FIRST)}; {d.warnings}")
    without = machine({k: a for k, a in BASE.items() if k != 1})
    d = diagnose(np.r_[without, machine(BASE, revs=1000)], 3000.0, 1800.0, healthy=healthy)
    runner.check("no 1× in the common part", d.speed_found and d.raised == (None,) * 6 and d.half_order_line is False
                 and results(d) == ["No verdict"] * 2 and evidence(d, HIGHER).endswith(". " + NO_LINE),
                 f"raised {d.raised}; {evidence(d, HIGHER)}")
    x = np.r_[machine(BASE), machine({0.95: 100.0}, revs=1000)]
    d = diagnose(x, 3000.0, 1800.0, healthy=healthy)
    runner.check("1× only in the common part", not d.speed_found and d.raised == (False,) * 6
                 and results(d) == ["No sign"] * 2, f"raised {d.raised}; {evidence(d, HIGHER)}")
    d = diagnose(x, 3000.0, 1800.0, healthy=dict(list(healthy.items())[:2]))
    runner.check("1× only in the common part is no reason", not d.speed_found
                 and evidence(d, FIRST).endswith(" times healthy. Needs 3 or more healthy recordings"),
                 evidence(d, FIRST))
    d = diagnose(np.r_[modulated(0.2, 0.1, shaft=0.0), modulated(0.2, 0.1)], 12000.0, 1800.0, bearing=BALLS_9)
    runner.check("no 1× in the scored part", d.speed_found and results(d, RACES) == ["Check"] * 2
                 and all(evidence(d, race).endswith(". " + UNCONFIRMED) for race in RACES), evidence(d, RACES[0]))
    fs, noise = 12000.0, np.random.default_rng(0).standard_normal(720000)
    phase = turns(29.85, 60.0, fs)
    since = (phase % 1.0) / 30.0  # time since the last turn [s]; 0.5 % short after the speed change
    x = np.cos(2 * np.pi * phase) + (0.1 + np.exp(-600.0 * since)) * noise  # a burst of noise in every turn
    d = diagnose(x, fs, 1800.0, bearing=B6309)
    runner.check("healthy 6309, speed change after 10 s", results(d, RACES) == ["No verdict"] * 2
                 and all("shaft harmonic" in evidence(d, race) for race in RACES), evidence(d, RACES[0]))
    phase = turns(30.3, 40.0, fs)
    lines = sum(0.2 * np.cos(2 * np.pi * k * 0.988 * race_rates(BALLS_9)[0] * phase) for k in (1, 2, 3))
    x = np.cos(2 * np.pi * phase) + (1 + lines) * noise[:phase.size]
    d = diagnose(x, fs, 1800.0, bearing=BALLS_9)
    runner.check("outer race defect, speed change after 10 s", names_race(d, RACES[0])
                 and evidence(d, RACES[0]).startswith("BPFO 107.5 Hz"), evidence(d, RACES[0]))


def test_half_order(runner: TestRunner) -> None:
    print("\n½× line")
    d = diagnose(machine({**BASE, 0.5: 0.2}), 3000.0, 1800.0)
    runner.check("line at ½×, no healthy record", d.half_order_line is True
                 and results(d, tuple(OPEN_TEXTS)) == ["No verdict"] * 3 and evidence(d, "Crack") == OPEN_TEXTS["Crack"]
                 and all(re.fullmatch(HALF_TEXT + re.escape(OPEN_TEXTS[fault]), evidence(d, fault))
                         for fault in ("Looseness", "Rub")), evidence(d, "Rub"))
    d = diagnose(machine(BASE), 3000.0, 1800.0)
    runner.check("no line at ½×", d.half_order_line is False
                 and {fault: evidence(d, fault) for fault in OPEN_TEXTS} == OPEN_TEXTS, evidence(d, "Rub"))
    for peak, expected in ((0.002, False), (0.013, True)):  # 1.4 and 9 times the median of the noise
        found = [diagnose(machine({**BASE, 0.5: peak}, noise=0.1, seed=seed), 3000.0, 1800.0).half_order_line
                 for seed in range(20)]  # 20 seeds: the noise under the line changes its height
        runner.check(f"line of {peak} in noise", found == [expected] * 20, f"found in {found.count(True)} of 20")
    d = diagnose(machine({**BASE, 0.5: 0.013}, noise=0.1), 3000.0, 1800.0)
    runner.check("height of the ½× line", evidence(d, "Rub").startswith("Line at 0.499×, 8 times its surroundings; "),
                 evidence(d, "Rub"))
    wrong = [(order, revs) for order in (0.45, 0.47, 0.48, 0.485, 0.488, 0.52) for revs in (150, 155, 160, 300)
             if diagnose(machine({**BASE, order: 1.0}, revs=revs), 3000.0, 1800.0).half_order_line is not False]
    runner.check("oil whirl is not ½×", not wrong, f"wrong at {wrong}")
    d = diagnose(machine({**BASE, 0.485: 0.5}), 3000.0, 1766.0)  # 0.485x is 0.494 times the entered speed
    runner.check("½× of the found speed", d.half_order_line is False, evidence(d, "Rub"))

    orders = {**BASE, 0.5: 0.2}
    d = diagnose(machine(orders, revs=149), 3000.0, 1800.0, healthy=family(revs=149))
    runner.check("149 revolutions", d.half_order_line is None and results(d) == ["No sign"] * 2
                 and evidence(d, "Rub") == OPEN_TEXTS["Rub"]
                 and d.warnings == ("½× line not searched: 149 of 150 revolutions",), f"{d.warnings}")
    d = diagnose(machine(orders, revs=150), 3000.0, 1800.0, healthy=family(revs=150))
    runner.check("150 revolutions", d.half_order_line is True and d.warnings == (), f"{d.warnings}")


def test_above_half_rate(runner: TestRunner) -> None:
    print("\nOrders above half the sampling rate")
    lower = {k: a for k, a in BASE.items() if k != 6}
    healthy = family(lower, fs=320.0)
    for orders, expected in (((), "No sign"), ((4,), "No verdict"), ((4, 5), "Check")):
        d = diagnose(machine({k: a for k, a in raised(3.0, *orders).items() if k != 6}, fs=320.0), 320.0, 1800.0,
                     healthy=healthy)
        runner.check(f"no 6× and raised {orders}", results(d)[1] == expected and d.amplitudes[5] is None
                     and d.raised[5] is None and "6× is above half the sampling rate" in evidence(d, HIGHER),
                     evidence(d, HIGHER))
    healthy = {**family(fs=366.0), "2: b": machine(BASE, fr=1820 / 60, fs=366.0, seed=101)}
    d = diagnose(machine(BASE, fs=366.0), 366.0, 1800.0, healthy=healthy)
    runner.check("6× missing in one healthy record", d.raised == (False,) * 5 + (None,) and d.amplitudes[5] is not None,
                 f"raised {d.raised}")
    d = diagnose(machine({0.1: 1.0}, fs=50.0), 50.0, 1800.0, healthy=family({0.1: 1.0}, fs=50.0))
    runner.check("1× above half the sampling rate", d.amplitudes == d.raised == (None,) * 6
                 and results(d) == ["No verdict"] * 2, f"{results(d)}")


def test_collisions(runner: TestRunner) -> None:
    print("\nBearing lines on shaft orders")
    healthy = family()
    x = machine(raised(3.0, 3, 4, 5, 6))
    plain, d = (diagnose(x, 3000.0, 1770.0, bearing=b, healthy=healthy) for b in (None, B6309))
    runner.check("6309, bearing not entered", results(plain)[1] == "Check", evidence(plain, HIGHER))
    shared = "3× 0.9, healthy 0.3, limit 0.654 (shared with BPFO); 4× "
    runner.check("6309, raised 3×-6×", results(d)[1] == "No verdict" and shared in evidence(d, HIGHER)
                 and d.raised == (False, False, None, None, None, None), f"{evidence(d, HIGHER)}, raised {d.raised}")
    d = diagnose(machine(BASE), 3000.0, 1800.0, bearing=B6309, healthy=healthy)
    runner.check("6309, nothing raised", results(d)[1] == "No sign" and d.raised == (False,) * 6, f"{d.raised}")
    d = diagnose(machine(raised(3.0, 4)), 3000.0, 1800.0, bearing=ON_HARMONICS, healthy=healthy)
    runner.check("BPFI − 1× on 4×", d.raised == (False, False, False, None, False, False)
                 and "(shared with BPFI − 1×)" in evidence(d, HIGHER), f"{evidence(d, HIGHER)}, raised {d.raised}")
    slip = {"n_balls": 9, "d_ball": 5.424, "d_pitch": 40.0, "contact_angle": 0.0}  # BPFI 5.11x, less 1.5 %: 5.03x
    d = diagnose(machine(raised(3.0, 4)), 3000.0, 1800.0, bearing=slip, healthy=healthy)
    runner.check("BPFI − 1× slips as far as BPFI", d.raised[3] is None
                 and "(shared with BPFI − 1×)" in evidence(d, HIGHER), f"{evidence(d, HIGHER)}, raised {d.raised}")
    # 4x is searched from 3.96x to 4.04x and a line at 4.08x from 4.019x to 4.141x; at 4.12x from 4.058x.
    for bpfo, expected in ((4.08, None), (4.12, True)):
        bearing = {"n_balls": 10, "d_ball": 40.0 * (1 - bpfo / 5), "d_pitch": 40.0, "contact_angle": 0.0}
        d = diagnose(machine(raised(3.0, 4)), 3000.0, 1800.0, bearing=bearing, healthy=healthy)
        runner.check(f"BPFO at {bpfo}×", d.raised == (False, False, False, expected, False, False), f"{d.raised}")
    far = 1000.0  # shaft orders, far above 6x
    for name, order, expected in (("BPFO", 5, {5: "BPFO"}), ("BPFO", 5 / 2, {5: "2×BPFO"}),
                                  ("BPFO", 5 / 3, {5: "3×BPFO"}),
                                  ("BPFI", 3, {2: "BPFI − 1×", 3: "BPFI", 4: "BPFI + 1×", 6: "2×BPFI"}),
                                  ("BPFI", 3.09, {}),  # BPFI + 1x reaches from 4.044x
                                  ("BPFI", 5 / 3, {5: "3×BPFI"}), ("BSF", 5 / 2, {5: "2×BSF"}),
                                  ("BSF", 5 / 4, {5: "4×BSF"}), ("BSF", 5 / 6, {5: "6×BSF"})):
        rates = {rate: 30.0 * (order if rate == name else far) for rate in ("BPFO", "BPFI", "BSF")}
        found = {k: ", ".join(names) for k, names in enumerate(_shared_lines(rates, 30.0), 1) if names}
        runner.check(f"lines of {name} at {order:.3g}×", found == expected, f"{found}")


def test_own_line(runner: TestRunner) -> None:
    print("\nAn order needs its own line")
    three = {k: BASE[k] for k in (1, 2, 3)}
    for rpm in (1800.0, 1845.0):  # 2.5 % off: every range misses its line
        rows = [diagnose(machine(three, noise=0.3, seed=seed), 3000.0, rpm,
                         healthy=family(three, noise=0.1, seed=1000 + 10 * seed)) for seed in range(20)]
        # 20 seeds: whether noise passes a limit is chance.
        runner.check(f"only the noise rises, {rpm:g} rpm", not any(True in d.raised for d in rows)
                     and all("no line at " in evidence(d, HIGHER) for d in rows),
                     f"{sum(True in d.raised for d in rows)} of 20 raised; {evidence(rows[0], HIGHER)}")
    d = diagnose(machine({1: 3.0}, noise=0.0), 3000.0, 1800.0, healthy=family({1: 1.0}, noise=0.0))
    runner.check("only 1× in a signal without noise", results(d) == ["Check", "No verdict"]
                 and " (no line at 2×); 3× " in evidence(d, HIGHER),
                 f"{results(d)}, {evidence(d, HIGHER)}")

    two = {k: BASE[k] for k in (1, 2)}
    # 1000 turns: the highest noise peak of 200 turns scatters so much that the limit of 4x passes 3 times the mean.
    d = diagnose(machine(two, revs=1000), 3000.0, 1800.0, healthy=family(two, revs=1000))
    runner.check("no line and not raised", results(d) == ["No sign"] * 2 and d.raised == (False,) * 6, f"{d.raised}")

    # 200 turns: the flank of a line at 2.024x reaches into the range of 2x, which ends at 2.02x.
    for change, healthy, peaks, expected in (("2× rises", (0.1, 1.0), (0.3, 1.0), "Check"),
                                             ("the line at 2.024× rises", (0.3, 0.5), (0.3, 1.5), "No sign")):
        d = diagnose(machine({**BASE, 2: peaks[0], 2.024: peaks[1]}), 3000.0, 1800.0,
                     healthy=family({**BASE, 2: healthy[0], 2.024: healthy[1]}, scatter=0.0))
        runner.check(f"line just outside the range: {change}", results(d)[1] == expected, evidence(d, HIGHER))

    mains = 6000.0 / 2980.0  # 100 Hz in orders of 2980 rpm
    motor = {"fr": 2980.0 / 60, "revs": 2980.0 / 6, "fs": 5000.0}  # 10 s
    healthy = family({**BASE, 2: 0.1, mains: 1.0}, scatter=0.0, **motor)
    text = " (highest line at 100.0 Hz, not at 2×)"
    for peak, records, expected in ((0.5, healthy, "No verdict"), (0.1, healthy, "No verdict"),
                                    (0.5, None, "No verdict"), (2.2, healthy, "Check")):
        d = diagnose(machine({**BASE, 2: peak, mains: 1.0}, **motor), 5000.0, 2980.0, healthy=records)
        runner.check(f"100 Hz beside 2× of {peak}, {len(records or ())} healthy", results(d)[1] == expected and
                     (text in evidence(d, HIGHER)) == (expected == "No verdict"), evidence(d, HIGHER))
    d = diagnose(machine({1: 1.0, 2: 0.1, 2.018: 1.0}, fr=1.0, fs=50.0), 50.0, 60.0)
    runner.check("another line at 2.018× of a slow shaft", " (highest line at 2.018 Hz, not at 2×)"
                 in evidence(d, HIGHER), evidence(d, HIGHER))
    # Allowed distance from 4x: 3 steps = 0.0025 orders and 0.2 % = 0.008 orders at 1200 turns, 0.05 orders at 60.
    for order, revs, expected in ((4.005, 1200, True), (4.012, 1200, None), (4.02, 60, True)):
        orders = {(order if k == 4 else k): a for k, a in raised(3.0, 4).items()}
        d = diagnose(machine(orders, revs=revs), 3000.0, 1800.0, healthy=family(revs=revs))
        runner.check(f"line at {order}× in {revs} revolutions", d.raised == (False,) * 3 + (expected,) + (False,) * 2,
                     f"raised {d.raised}; {evidence(d, HIGHER)}")
    # The comparison uses 200 turns, so its 3 steps are 0.015 orders; those of the 1200 turns would be 0.0025.
    orders = {(4.012 if k == 4 else k): a for k, a in raised(3.0, 4).items()}
    d = diagnose(machine(orders, revs=1200), 3000.0, 1800.0, healthy=family())
    runner.check("line at 4.012× in 200 of 1200 revolutions", d.raised[3] is True, evidence(d, HIGHER))


def test_healthy_records_differ(runner: TestRunner) -> None:
    print("\nHealthy records that differ too much")
    six = {1: 1.0, 2: 0.3, 3: 0.2, 4: 0.1, 5: 0.1, 6: 0.1}
    for name, fr, seconds, line_hz, scatter, orders, risen in (
            ("100 Hz two steps beside 2×", 49.0, 1.05, 100.0, 0.05, {1: 1.0, 2: 0.2}, (2,)),
            ("50 Hz one step beside 1×", 2950 / 60, 1.5, 50.0, 0.1, six, tuple(six))):
        setup, constant = {"fr": fr, "revs": seconds * fr, "fs": 5000.0}, {line_hz / fr: 1.0}
        missed = []
        for seed in range(20):  # 20 seeds: whether two such near lines give two peaks depends on their phases
            rng = np.random.default_rng(seed)
            healthy = {record: machine({k: a * np.exp(rng.normal(0.0, scatter)) for k, a in orders.items()} | constant,
                                       seed=100 * (seed + 1) + i, **setup) for i, record in enumerate(NAMES)}
            x = machine({k: a * (5.0 if k in risen else 1.0) for k, a in orders.items()} | constant, seed=seed, **setup)
            d = diagnose(x, 5000.0, 60 * fr, healthy=healthy)
            missed += [k for k in risen if d.raised[k - 1] is False]
        # 1: with four of five healthy records doubled the limit is 2.99 times their mean (1 of 400 such machines).
        runner.check(f"fivefold rise, {name}", len(missed) <= 1, f"orders called not raised in 20 machines: {missed}")

    text = " (healthy records differ too much)"
    # The limit is exp(6.490 scatter) times the healthy mean: 2.97 and 3.03 times it.
    for scatter, expected in ((0.1675, "No sign"), (0.1710, "No verdict")):
        d = diagnose(machine(BASE), 3000.0, 1800.0, healthy=family(scatter=scatter))
        open_order = expected == "No verdict"
        runner.check(f"nothing raised, scatter {scatter}", results(d) == [expected] * 2
                     and d.raised == (None if open_order else False,) * 6
                     and (text in evidence(d, HIGHER)) == open_order, evidence(d, HIGHER))
    d = diagnose(machine(raised(3.2, 2)), 3000.0, 1800.0, bearing=B6309, healthy=family(scatter=0.171))
    runner.check("above such a limit", results(d)[1] == "Check" and d.raised[1] is True
                 and evidence(d, HIGHER).startswith("2× 1.6, healthy 0.5, limit 1.52; 3× "), evidence(d, HIGHER))
    runner.check("such a limit and a bearing line", d.raised[2] is None
                 and f"3× 0.3, healthy 0.3, limit 0.91{text} (shared with BPFO); 4× " in evidence(d, HIGHER),
                 evidence(d, HIGHER))
    d = diagnose(machine({**BASE, 2: 0.1, 2.018: 0.5}), 3000.0, 1800.0, healthy=family(scatter=0.171))
    runner.check("such a limit and another line", d.raised[1] is None
                 and " limit 1.52 (highest line at 60.5 Hz, not at 2×); 3× " in evidence(d, HIGHER),
                 evidence(d, HIGHER))


def test_races(runner: TestRunner) -> None:
    print("\nBearing rows on synthetic signals")
    check, none = {"Check"}, {"No verdict"}
    cases = [((0.2, 0.1), [check, check], [True, False]), ((0.1, 0.2), [check, check], [False, True]),
             ((0.2, 0.0), [check, check | none], [True, False]), ((0.0, 0.0), [none, none], [False, False])]
    for depths, expected, higher in cases:
        d = diagnose(modulated(*depths), 12000.0, 1800.0, bearing=BALLS_9)
        rows = results(d, (*RACES, "Bearing, ball"))
        runner.check(f"depths {depths}", all(r in e for r, e in zip(rows, [*expected, none]))
                     and [names_race(d, race) for race in RACES] == higher,
                     f"{rows}; {evidence(d, RACES[0])}")
    ball = {"n_balls": 8, "d_ball": 9.448, "d_pitch": 40.0, "contact_angle": 0.0}  # 2xBSF 4.00x
    for name, bearing, faults in (("races", ON_HARMONICS, RACES), ("ball", ball, ("Bearing, ball",))):
        d = diagnose(modulated(0.0, 0.0), 12000.0, 1815.0, bearing=bearing)
        runner.check(f"{name} on a shaft harmonic", set(results(d, faults)) == {"No verdict"}
                     and all("shaft harmonic" in evidence(d, f) for f in faults), evidence(d, faults[0]))

    t = np.arange(10000) / 1000.0
    lines = sum(np.cos(2 * np.pi * k * 1.005 * race_rates(BALLS_9)[0] * 30.0 * t) for k in (1, 2, 3))
    x = np.random.default_rng(0).standard_normal(t.size) * (1 + 0.6 * lines) + np.cos(2 * np.pi * 30.0 * t)
    d = diagnose(x, 1000.0, 1800.0, bearing=BALLS_9)
    runner.check("inner race beyond half the sampling rate", results(d, RACES) == ["Check", "No verdict"]
                 and "half the sampling rate" in evidence(d, RACES[1])
                 and "inner race cannot be judged" in evidence(d, RACES[0]), evidence(d, RACES[0]))
    d = diagnose(np.r_[modulated(0.0, 0.0), modulated(0.2, 0.0)], 12000.0, 1800.0, bearing=BALLS_9)
    runner.check("only the first 10 s are scored", results(d, RACES)[0] == "No verdict"
                 and evidence(d, RACES[0]).endswith(UNSEEN), evidence(d, RACES[0]))
    single, burst = [], []
    phase = 1001.41 / 60 * np.arange(180000) / 6000.0  # 30 s; the nearest grid frequency is 0.01 Hz off
    since = (phase % 1.0) / (1001.41 / 60)  # time since the last turn [s]
    for seed in range(5):  # 5 seeds: whether such a record passes the limit depends on its noise
        noise, impact = np.random.default_rng(seed).standard_normal(phase.size), np.exp(-600.0 * since)
        for rows, x in ((single, impact * np.sin(2 * np.pi * 2000.0 * since) + 0.05 * noise),
                        (burst, (0.1 + impact) * noise)):
            d = diagnose(x + np.cos(2 * np.pi * phase), 6000.0, 1001.41, bearing=B6309)
            rows += [names_race(d, race) for race in RACES]
    runner.check("healthy 6309 with one impact per turn, 30 s", not any(single), f"{single}")
    runner.check("healthy 6309 with a burst of noise in every turn, 30 s", not any(burst), f"{burst}")

    # BPFI - 0.5 % is exactly ``order`` x: the lines of the inner race cannot be told from shaft harmonics.
    for depths, balls, order, lower in (((0.1, 0.2), 7, 5, True), ((0.2, 0.1), 11, 7, False)):
        hidden = {"n_balls": balls, "d_ball": 40.0 * (order / (balls / 2 * 0.995) - 1), "d_pitch": 40.0,
                  "contact_angle": 0.0}
        d = diagnose(modulated(*depths, bearing=hidden), 12000.0, 1800.0, bearing=hidden)
        runner.check(f"hidden inner race, depths {depths}", results(d, RACES) == ["Check", "No verdict"]
                     and evidence(d, RACES[1]).endswith(f"{HIDDEN}. {BEARING_CHECK}")
                     and ("inner race defect (higher score)" in evidence(d, RACES[0])) == lower,
                     f"{evidence(d, RACES[0])}; {evidence(d, RACES[1])}")


def test_noise_free(runner: TestRunner) -> None:
    print("\nPeriodic signals without noise, no bearing defect")
    t = np.arange(240000) / 12000.0

    def cosines(hz: float, *orders: int) -> np.ndarray:
        return sum(np.cos(2 * np.pi * k * hz * t) / k for k in orders)

    # Not 32767: 32767 cos 60 deg is a tie, the rounding of ``t`` then decides and makes a little noise.
    cases = [("30 Hz, 16 bits", 30.0, np.round(32768 * cosines(30.0, 1)) / 32768),
             ("25 Hz, 16 bits", 25.0, np.round(32768 * cosines(25.0, 1)) / 32768),
             ("29.5 Hz, 16 bits", 29.5, np.round(32768 * cosines(29.5, 1)) / 32768),
             ("30 Hz with 1×-6×, 16 bits", 30.0, np.round(8192 * cosines(30.0, *BASE)) / 8192),
             ("30 Hz repeated exactly", 30.0, np.tile(cosines(30.0, 1)[:400], 600))]
    missing = f"{NO_DATA}. {BEARING_CHECK}"
    for name, hz, x in cases:
        d = diagnose(x, 12000.0, 60 * hz, bearing=BALLS_9)
        runner.check(name, d.speed_found and results(d, RACES) == ["No verdict"] * 2
                     and all(evidence(d, race).endswith(missing) for race in RACES), evidence(d, RACES[0]))
    # The median line is 0.005 of the noise here: 5e-11 and 5e-13 of the highest line, on both sides of ``ROUNDING``.
    for level, ending in ((1e-8, UNSEEN), (1e-10, missing)):
        x = cosines(30.0, 1) + level * np.random.default_rng(0).standard_normal(t.size)
        d = diagnose(x, 12000.0, 1800.0, bearing=BALLS_9)
        runner.check(f"a cosine with noise of {level:g}", results(d, RACES) == ["No verdict"] * 2
                     and all(evidence(d, race).endswith(ending) for race in RACES), evidence(d, RACES[0]))


def test_race_rules(runner: TestRunner) -> None:
    print("\nBearing rows from given scores")
    others = "race waviness, wear, bad mounting, ball defect. Healthy bearings can show it too"
    unreliable = f"Not reliable enough to judge. {BEARING_CHECK}"
    ball = f"2×BSF 141.4 Hz: score 0.35. {unreliable}"
    off, hidden = "a multiple lies on a shaft harmonic", f"{HIDDEN}. {BEARING_CHECK}"
    cases = [  # scores of outer race, inner race and ball; expected results and texts
        ((2.28, ""), (0.31, ""), (0.35, ""), "Check", f"score 2.28, limit 0.70. Also: {others}",
         "No verdict", f"score 0.31, limit 0.70. {UNSEEN}", ball),
        ((0.90, ""), (1.20, ""), (0.35, ""), "Check",
         f"score 0.90, limit 0.70. Also: inner race defect (higher score), {others}",
         "Check", f"score 1.20, limit 0.70. Also: {others}", ball),
        ((1.20, ""), (0.90, ""), (None, off), "Check", f"score 1.20, limit 0.70. Also: {others}", "Check",
         f"score 0.90, limit 0.70. Also: outer race defect (higher score), {others}",
         f"2×BSF 141.4 Hz: {off}. {unreliable}"),
        ((None, NO_DATA), (1.20, ""), (0.35, ""), "No verdict", f"{NO_DATA}. {BEARING_CHECK}", "Check",
         f"score 1.20, limit 0.70. Also: {others}. The outer race cannot be judged", ball),
        ((1.00, ""), (1.20, HIDDEN), (0.35, ""), "Check",
         f"score 1.00, limit 0.70. Also: inner race defect (higher score), {others}", "No verdict", hidden, ball),
        ((1.20, HIDDEN), (1.00, ""), (0.35, ""), "No verdict", hidden, "Check",
         f"score 1.00, limit 0.70. Also: outer race defect (higher score), {others}", ball),
        ((1.00, ""), (0.90, HIDDEN), (1.10, HIDDEN), "Check", f"score 1.00, limit 0.70. Also: {others}",
         "No verdict", hidden, f"2×BSF 141.4 Hz: {HIDDEN}. {unreliable}"),
        ((0.70, ""), (0.10, ""), (0.35, ""), "No verdict", f"score 0.70, limit 0.70. {UNSEEN}",
         "No verdict", f"score 0.10, limit 0.70. {UNSEEN}", ball),
    ]
    x = machine(BASE)
    for outer, inner, ball_score, outer_result, outer_text, inner_result, inner_text, ball_text in cases:
        def given(freqs, spectrum, fault_hz, shaft_hz, scores=(outer, ball_score, inner)):
            return scores[int(np.searchsorted((130.0, 150.0), fault_hz))]  # BPFO 107.5, 2xBSF 141.4, BPFI 162.5 Hz
        with mock.patch.object(bearing_score, "line_score", given):
            rows = diagnose(x, 3000.0, 1800.0, bearing=BALLS_9).findings[:3]
        expected = [(outer_result, f"BPFO 107.5 Hz: {outer_text}"), (inner_result, f"BPFI 162.5 Hz: {inner_text}"),
                    ("No verdict", ball_text)]
        runner.check(f"scores {outer}, {inner}", [(f.result, f.evidence) for f in rows] == expected,
                     "; ".join(f"{f.result}: {f.evidence}" for f in rows))


def test_no_score(runner: TestRunner) -> None:
    print("\nBearing rows without a score")
    d = diagnose(machine(raised(3.0, 1), revs=60, fs=2000.0), 2000.0, 1800.0, bearing=BALLS_9,
                 healthy=family(revs=60, fs=2000.0))
    runner.check("60 revolutions are enough for a score", results(d, RACES) == ["No verdict"] * 2
                 and all(": score 0." in evidence(d, race) for race in RACES) and results(d)[0] == "Check",
                 evidence(d, RACES[0]))
    d = diagnose(machine({1: 1.0}, revs=360, fs=500.0), 500.0, 1800.0, bearing=BALLS_9)  # 12 s
    runner.check("all bearing lines above half the sampling rate", d.warnings == () and
                 all("half the sampling rate" in f.evidence for f in d.findings[:3]), f"{d.warnings}")
    d = diagnose(machine({1: 1.0}, revs=360, fs=900.0), 900.0, 1800.0, bearing=BALLS_9)  # 3.25 BPFI = 528 Hz
    runner.check("only the inner race above half the sampling rate", "half the sampling rate" in evidence(d, RACES[1])
                 and "score" in evidence(d, RACES[0]) and d.warnings == ("bearing score from the first 10 s",),
                 f"{evidence(d, RACES[0])}; {d.warnings}")
    d = diagnose(machine(BASE), 3000.0, 1800.0)
    runner.check("no bearing entered", {(f.result, f.evidence) for f in d.findings[:3]}
                 == {("No verdict", "No bearing data entered")}, evidence(d, RACES[0]))


def test_warnings(runner: TestRunner) -> None:
    print("\nWarnings")
    healthy = family()
    slow = machine(BASE, fr=1746 / 60, seed=101)
    loud = machine(BASE)
    clipped = "3 or more equal samples in a row at its extreme value; sensor or input probably saturated"
    x12 = machine(BASE, revs=360)  # 12 s
    speed_differs = "2: b runs at 1746 rpm, the tested signal at 1800 rpm"
    line_at = "1× line at 1800 rpm, {} the entered {} rpm: the orders are read from the line"
    cases = [  # name, signal, rpm, bearing, healthy, expected warnings
        ("healthy speed differs", loud, 1773.0, None, {**healthy, "2: b": slow[:loud.size]},
         [line_at.format("1.5 % above", 1773), speed_differs]),
        ("healthy record faster", loud, 1815.0, None,
         {**healthy, "2: b": machine(BASE, fr=1827 / 60, revs=210, seed=101)[:loud.size]},
         [line_at.format("0.8 % below", 1815), "2: b runs at 1827 rpm, the tested signal at 1800 rpm"]),
        ("healthy record without 1×", loud, 1800.0, None, {**healthy, "2: b": machine({2: 0.5}, seed=101)},
         ["2: b has no clear 1× line"]),
        ("clipped signals", np.clip(loud, -1.0, 1.0), 1800.0, None,
         {**healthy, "2: b": np.maximum(healthy["2: b"], -1.0)}, [f"tested signal: {clipped}", f"2: b: {clipped}"]),
        ("second line", machine({**BASE, 1.008: 0.5}, revs=400), 1800.0, None, None,
         ["two lines near 1×: 30.00 Hz (used) and 30.24 Hz"]),
        ("second line below 1×", machine({**BASE, 0.98: 0.5}, revs=400), 1800.0, None, None,
         ["two lines near 1×: 30.00 Hz (used) and 29.40 Hz"]),
        ("second line of 0.08", machine({**BASE, 1.02: 0.08}, revs=400), 1800.0, None, None,
         ["two lines near 1×: 30.00 Hz (used) and 30.60 Hz"]),
        ("second line of 0.03", machine({**BASE, 1.02: 0.03}, revs=400), 1800.0, None, None, []),
        ("line at 1.06×", machine({**BASE, 1.06: 0.5}, revs=400), 1800.0, None, None, []),
        ("12 s with a bearing", x12, 1800.0, BALLS_9, None, ["bearing score from the first 10 s"]),
        ("different lengths", x12, 1800.0, None, healthy, ["amplitudes compared on the first 6.67 s"]),
        ("three healthy records", loud, 1800.0, None, dict(list(healthy.items())[:3]),
         ["3 healthy recordings: 5 or more give a tighter limit"]),
        ("four healthy records", loud, 1800.0, None, dict(list(healthy.items())[:4]),
         ["4 healthy recordings: 5 or more give a tighter limit"]),
        ("95 revolutions", machine(BASE, revs=95), 1800.0, None, None, ["½× line not searched: 95 of 150 revolutions"]),
        ("clean record", loud, 1800.0, None, None, []),
        ("10 s with a bearing", x12[:30000], 1800.0, BALLS_9, None, []),
        ("five healthy records of equal length", loud, 1800.0, None, healthy, []),
    ]
    alone = loud.copy()
    alone[[100, 101, 500]] = loud.max()  # two in a row and one apart
    cases.append(("separate samples at the extreme value", alone, 1800.0, None, None, []))
    for name, x, rpm, bearing, records, expected in cases:
        found = diagnose(x, 3000.0, rpm, bearing=bearing, healthy=records).warnings
        runner.check(name, found == tuple(expected), f"{found}")
    d = diagnose(loud, 3000.0, 1800.0, healthy=dict(list(healthy.items())[:3]))
    runner.check("three healthy records give a verdict", results(d) == ["No sign"] * 2, f"{results(d)}")


def test_speed_warnings(runner: TestRunner) -> None:
    print("\nWarnings about shaft speeds")
    # 60 revolutions are 2 s: speeds closer than 0.5 Hz (30 rpm) cannot be told apart.
    near = {**family(revs=60), "2: b": machine(BASE, fr=29.64, revs=60, seed=101)[:6000]}
    d = diagnose(machine(BASE, revs=60), 3000.0, 1800.0, healthy=near)
    runner.check("speeds within one frequency step", not any("runs at" in w for w in d.warnings), f"{d.warnings}")
    # 11.998 rpm: the line at 1.03x stands 3 steps away and moves the highest peak by 0.002 rpm.
    slow = {name: machine({1: 1.0}, fr=fr, fs=50.0)[:25000] for name, fr in (("1: a", 0.203), ("2: b", 0.2))}  # 500 s
    found = diagnose(machine({1: 1.0, 1.03: 0.5}, revs=100, fr=0.2, fs=50.0), 50.0, 12.0, healthy=slow).warnings
    runner.check("slow shaft", found[0] == "two lines near 1×: 0.200 Hz (used) and 0.206 Hz"
                 and found[3:] == ("1: a runs at 12.18 rpm, the tested signal at 11.998 rpm",), f"{found}")
    everything = {"1: a": np.clip(machine(BASE, fr=1746 / 60, revs=60, seed=1), -1.0, 1.0),
                  "2: b": machine({2: 0.5}, revs=70)}
    x = np.clip(machine({**BASE, 1.036: 0.9}, revs=95), -1.0, 1.0)
    found = diagnose(x, 3000.0, 1773.0, healthy=everything).warnings
    order = ["two lines", "1× line at", "½× line", "2 healthy", "2: b has", "1: a runs", "tested signal: 3", "1: a: 3",
             "amplitudes"]
    runner.check("order of the warnings", [w.startswith(o) for w, o in zip(found, order, strict=True)] == [True] * 9,
                 f"{found}")


def test_errors(runner: TestRunner) -> None:
    print("\nRefused inputs")
    x = machine(BASE)
    healthy = family()
    with_nan = np.r_[x[:-1], np.nan]
    flat = np.full(30000, 0.13)  # 10 s
    late = machine(BASE, revs=400)
    late[:x.size] = 0.13

    cases = [  # name, words of the message, signal, fs, rpm, other arguments
        ("NaN", "tested signal: contains NaN", with_nan, 3000.0, 1800.0, {}),
        ("constant record", f"tested signal: constant from 0 s to 6.67 s{ANALYSED}; crop the record", flat[:20000],
         3000.0, 1800.0, {}),
        ("constant for 10 of 20 s", "tested signal: constant from 0 s to 10 s", np.r_[flat, machine(BASE, revs=300)],
         3000.0, 1800.0, {}),
        ("silent after 10 s", "tested signal: constant from 10 s to 20 s", np.r_[machine(BASE, revs=300), flat], 3000.0,
         1800.0, {}),
        ("healthy record constant where it is compared", "2: b: constant from 0 s to 6.67 s", x, 3000.0, 1800.0,
         {"healthy": {**healthy, "2: b": late}}),
        ("healthy record constant after what is compared", "2: b: constant from 10 s to 20 s", x, 3000.0, 1800.0,
         {"healthy": {**healthy, "2: b": np.r_[machine(BASE, revs=300), flat]}}),
        ("two dimensions", "tested signal: must be one-dimensional", x.reshape(2, -1), 3000.0, 1800.0, {}),
        ("rpm 0", "rpm must be a positive finite number, got 0", x, 3000.0, 0.0, {}),
        ("rpm -1", "rpm must be a positive finite number, got -1", x, 3000.0, -1.0, {}),
        ("rpm NaN", "rpm must be a positive finite number, got nan", x, 3000.0, np.nan, {}),
        ("rpm infinite", "rpm must be a positive finite number, got inf", x, 3000.0, np.inf, {}),
        ("fs 0", "fs must be a positive finite number, got 0", x, 0.0, 1800.0, {}),
        ("empty signal", "tested signal: 0 revolutions", x[:0], 3000.0, 1800.0, {}),
        ("49 revolutions", "tested signal: 49 revolutions", machine(BASE, revs=49), 3000.0, 1800.0, {}),
        ("49 revolutions of a healthy record", "2: b: 49 revolutions", x, 3000.0, 1800.0,
         {"healthy": {**healthy, "2: b": machine(BASE, revs=49)}}),
        ("too many samples", "tested signal: 8388609 samples", np.zeros(MAX_SAMPLES + 1), 50000.0, 1800.0, {}),
        ("most samples allowed", "tested signal: constant", np.zeros(MAX_SAMPLES), 50000.0, 1800.0, {}),
        ("ball larger than the pitch diameter", "d_ball must be smaller than d_pitch", x, 3000.0, 1800.0,
         {"bearing": {**BALLS_9, "d_ball": 50.0}}),
        ("NaN in a healthy record", "2: b: contains NaN", x, 3000.0, 1800.0,
         {"healthy": {**healthy, "2: b": with_nan}}),
    ]
    for name, words, signal, fs, rpm, others in cases:
        check_error(runner, name, words, lambda s=signal, f=fs, r=rpm, o=others: diagnose(s, f, r, **o))


def test_constant_stretch(runner: TestRunner) -> None:
    print("\nConstant stretch: longer than one revolution, and longer than chance")

    def held(samples: int, at: int = 15000, **kwargs) -> np.ndarray:
        """Return a record whose value stays as it is for ``samples`` samples from sample ``at`` on."""
        record = machine(BASE, **{"revs": 300, **kwargs})
        record[at:at + samples] = record[at]
        return record

    # 100 samples per revolution: 101 equal samples span exactly one revolution, 102 are longer.
    runner.check("one revolution constant is accepted", diagnose(held(101), 3000.0, 1800.0).rpm > 0, "no error")
    check_error(runner, "a sample more than one revolution", f"tested signal: constant from 5 s to 5.03 s{ANALYSED}",
                lambda: diagnose(held(102), 3000.0, 1800.0))
    # 100.56 samples per revolution: 101 equal samples are shorter than one revolution.
    runner.check("101 samples at 100.56 per revolution are accepted", diagnose(held(101), 3000.0, 1790.0).rpm > 0,
                 "no error")
    check_error(runner, "102 samples at 100.56 per revolution", "tested signal: constant from 5 s to 5.03 s",
                lambda: diagnose(held(102), 3000.0, 1790.0))
    fast = np.random.default_rng(3).standard_normal(6000)  # a revolution is 1.5 samples
    fast[100:104] = fast[100]
    runner.check("four equal samples of a fast shaft are accepted", diagnose(fast, 3000.0, 120000.0).rpm > 0, "no error")
    fast[100:105] = fast[100]
    check_error(runner, "five equal samples of a fast shaft", "tested signal: constant from 0.03 s to 0.04 s",
                lambda: diagnose(fast, 3000.0, 120000.0))
    # 20 min at 100 Hz, 10 samples per revolution: the place is written in plain seconds.
    long = held(12, at=110050, revs=12000, fr=10.0, fs=100.0)
    check_error(runner, "a stretch after 1000 s", f"tested signal: constant from 1100.5 s to 1100.62 s{ANALYSED}",
                lambda: diagnose(long, 100.0, 600.0))


def test_scaling(runner: TestRunner) -> None:
    print("\nUnit of the signal")
    rng = np.random.default_rng(5)
    wrong = []
    for seed in range(20):  # 20: "Check" and "No sign" of every order row occur more than once
        orders = {k: a * np.exp(rng.normal(0.0, 0.6)) for k, a in BASE.items()} | {0.5: rng.choice([1e-4, 0.1])}
        x, healthy = machine(orders, noise=0.05, seed=seed), family(noise=0.05, seed=100 * (seed + 1))
        reference, *scaled = [diagnose(x * c, 3000.0, 1800.0, bearing=BALLS_9,
                                       healthy={name: y * c for name, y in healthy.items()}) for c in (1.0, 1e-3, 1e3)]
        for d in scaled:
            if d.raised != reference.raised or [f.result for f in d.findings] != [f.result for f in reference.findings]:
                wrong.append(seed)
    runner.check("results do not depend on the unit", not wrong, f"different for seeds {wrong}")
    races = [[names_race(diagnose(modulated(0.2, 0.1) * c, 12000.0, 1800.0, bearing=BALLS_9), race) for race in RACES]
             for c in (1e-3, 1e3)]
    runner.check("the race with the higher score does not depend on the unit", races == [[True, False]] * 2, f"{races}")


def test_overall_level(runner: TestRunner) -> None:
    print("\nOverall level")
    healthy = family()  # every order of record i is exp(0.12 (i - 2)) times BASE: the limit of the RMS is 2.18 too
    rose = "No fault is named: compare the spectrum with a healthy recording to see where it rose"
    quiet = "A fault can be present without a higher overall level"
    for name, x, result, text in (
            ("as the healthy records", machine(BASE), "No sign", f"RMS 1.00 times the healthy mean, limit 2.18 times. {quiet}"),
            ("every order three times", machine(raised(3.0, *BASE)), "Check",
             f"RMS 3.00 times the healthy mean, limit 2.18 times. {rose}"),
            ("a constant added", machine(BASE) + 100.0, "No sign",
             f"RMS 1.00 times the healthy mean, limit 2.18 times. {quiet}")):
        d = diagnose(x, 3000.0, 1800.0, healthy=healthy)
        runner.check(name, results(d, (OVERALL,)) == [result] and evidence(d, OVERALL) == text, evidence(d, OVERALL))
    # Noise of r.m.s. 3 beside orders of r.m.s. 0.85: the level is 3.6 times, no order line rises by its 0.04 per line.
    d = diagnose(machine(BASE, noise=3.0), 3000.0, 1800.0, healthy=healthy)
    runner.check("a rise between the orders is not missed", results(d, (*ORDER_ROWS, OVERALL)) == ["No sign", "No sign", "Check"],
                 f"{results(d, (*ORDER_ROWS, OVERALL))}: {evidence(d, OVERALL)}")
    wide = family(scatter=0.5)  # limit exp(t(0.99; 4) s sqrt(1.2)) = exp(3.74695 * 0.790569 * 1.095445) = 25.66 times
    d = diagnose(machine(raised(2.5, *BASE)), 3000.0, 1800.0, healthy=wide)
    runner.check("healthy records too far apart", results(d, (OVERALL,)) == ["No verdict"] and evidence(d, OVERALL)
                 == "RMS 2.50 times the healthy mean, limit 25.66 times (healthy records differ too much)", evidence(d, OVERALL))
    d = diagnose(machine(raised(30.0, *BASE)), 3000.0, 1800.0, healthy=wide)
    runner.check("above a wide limit", results(d, (OVERALL,)) == ["Check"], evidence(d, OVERALL))
    for count, text in ((0, "Needs healthy recordings"),
                        (1, f"RMS {10 / np.exp(-0.24):.2f} times healthy. Needs 3 or more healthy recordings"),
                        (2, f"RMS {10 / np.exp(-0.18):.2f} times healthy. Needs 3 or more healthy recordings")):
        d = diagnose(machine(raised(10.0, *BASE)), 3000.0, 1800.0, healthy=dict(list(healthy.items())[:count]))
        runner.check(f"{count} healthy records", results(d, (OVERALL,)) == ["No verdict"] and evidence(d, OVERALL) == text,
                     evidence(d, OVERALL))
    longer = {name: np.r_[y, 50.0 * y] for name, y in healthy.items()}  # loud only after what is compared
    d = diagnose(machine(BASE), 3000.0, 1800.0, healthy=longer)
    runner.check("level of the compared part only", evidence(d, OVERALL).startswith("RMS 1.00 times"), evidence(d, OVERALL))
    texts = {evidence(diagnose(machine(BASE), 3000.0, 1800.0, healthy=healthy, factor=factor, unit=unit), OVERALL)
             for factor, unit in ((1.0, "g (peak)"), (2.0, "g p-p"))}
    runner.check("not changed by the amplitude convention", len(texts) == 1, f"{texts}")


def test_healthy_bearing_scores(runner: TestRunner) -> None:
    print("\nBearing score of the healthy records")
    records = {name: modulated(outer, inner) * scale for name, outer, inner, scale in
               (("1: a", 0.0, 0.0, 1.0), ("2: b", 0.05, 0.0, 2.0), ("3: c", 0.0, 0.05, 0.5))}
    tested = modulated(0.3, 0.0)
    d = diagnose(tested, 12000.0, 1800.0, bearing=BALLS_9, healthy=records)
    for race in RACES:
        # What the table says of a healthy record when that record is the tested one.
        alone = [re.search(r"score (-?\d+\.\d\d)", evidence(diagnose(y, 12000.0, 1800.0, bearing=BALLS_9), race))[1]
                 for y in records.values()]
        expected = f", healthy recordings {min(alone, key=float)} to {max(alone, key=float)}. "
        runner.check(f"{race}: range of the healthy scores", expected in evidence(d, race)
                     and float(max(alone, key=float)) > float(min(alone, key=float)), evidence(d, race))
    one = diagnose(tested, 12000.0, 1800.0, bearing=BALLS_9, healthy={"1: a": records["1: a"]})
    runner.check("one healthy record: its score", re.search(r"limit 0\.70, healthy recording -?\d\.\d\d\. ", evidence(one, RACES[0]))
                 is not None, evidence(one, RACES[0]))
    without = diagnose(tested, 12000.0, 1800.0, bearing=BALLS_9)
    runner.check("same results without healthy records", [f.result for f in without.findings[:3]]
                 == [f.result for f in d.findings[:3]] and "healthy recordings" not in evidence(without, RACES[0]),
                 evidence(without, RACES[0]))
    runner.check("the ball row stays as it is", evidence(d, "Bearing, ball") == evidence(without, "Bearing, ball"),
                 evidence(d, "Bearing, ball"))
    hidden = diagnose(tested, 12000.0, 1800.0, bearing=ON_HARMONICS, healthy=records)
    runner.check("no range where no score exists", "healthy recordings" not in evidence(hidden, RACES[0]),
                 evidence(hidden, RACES[0]))
    runner.check("a score given with a reason is not in the range",
                 _healthy_scores([("BPFO", 0.9, "its lines cannot be told from shaft harmonics"), ("BPFO", 0.3, ""),
                                  ("BPFO", None, "a multiple lies on a shaft harmonic")]) == ", healthy recording 0.30",
                 _healthy_scores([("BPFO", 0.9, "its lines cannot be told from shaft harmonics"), ("BPFO", 0.3, "")]))

    def shown(d: Diagnosis) -> list[str]:
        """Return the text on the healthy scores of both races."""
        found = [re.search(r", healthy recordings? -?\d\.\d\d( to -?\d\.\d\d)?", evidence(d, race)) for race in RACES]
        return [match[0] if match else "" for match in found]

    # The score grows with the length of the record: every record is scored on the length of the tested part.
    twice = {name: np.r_[y, y] for name, y in records.items()}
    longer = diagnose(tested, 12000.0, 1800.0, bearing=BALLS_9, healthy=twice)
    runner.check("healthy records of 20 s are scored on the 10 s of the tested one", shown(longer) == shown(d)
                 and "" not in shown(d), f"{shown(longer)} against {shown(d)}")
    half = {name: y[:60000] for name, y in records.items()}
    cut = diagnose(tested[:60000], 12000.0, 1800.0, bearing=BALLS_9, healthy=records)
    by_hand = diagnose(tested[:60000], 12000.0, 1800.0, bearing=BALLS_9, healthy=half)
    runner.check("a tested record of 5 s: healthy records are scored on their first 5 s", shown(cut) == shown(by_hand)
                 and shown(cut) != shown(d) and "" not in shown(cut), f"{shown(cut)} against {shown(by_hand)}")
    short = diagnose(tested, 12000.0, 1800.0, bearing=BALLS_9, healthy={**records, "2: b": records["2: b"][:60000]})
    others = diagnose(tested, 12000.0, 1800.0, bearing=BALLS_9,
                      healthy={name: y for name, y in records.items() if name != "2: b"})
    note = "2: b: shorter than the scored 10 s, its bearing score is not shown"
    runner.check("a healthy record shorter than the scored part is left out, with a note", shown(short) == shown(others)
                 and note in short.warnings and note not in longer.warnings, f"{shown(short)}, {short.warnings}")
    none = diagnose(tested, 12000.0, 1800.0, bearing=BALLS_9, healthy=half)
    runner.check("only shorter healthy records: no range", shown(none) == ["", ""]
                 and sum("its bearing score is not shown" in w for w in none.warnings) == 3, f"{shown(none)}")
    runner.check("no note without bearing data", not any("bearing score" in w for w in diagnose(
        tested, 12000.0, 1800.0, healthy=half).warnings), "warnings")


def test_given_speed_and_line(runner: TestRunner) -> None:
    print("\nGiven speed against the 1× line")
    turbine = machine(BASE, revs=2000, fr=2030.0, fs=51200.0)  # 121 800 rpm
    d = diagnose(turbine, 51200.0, 120000.0, healthy={"1: a": machine(BASE, revs=2000, fr=2000.0, fs=51200.0, seed=1)})
    runner.check("speeds above 100 000 rpm are written in full",
                 any(w.startswith("1× line at 121800 rpm, 1.5 % above the entered 120000 rpm") for w in d.warnings)
                 and "1: a runs at 120000 rpm, the tested signal at 121800 rpm" in d.warnings, f"{d.warnings}")
    away = "1× line at 1827 rpm, 1.5 % above the {} 1800 rpm: the orders are read from the line"
    x = machine(BASE, fr=30.45, revs=400)  # 13 s: one frequency step is 0.25 % of the speed
    for measured, text in ((False, away.format("entered")),
                           (True, away.format("measured") + ", the bearing lines from the measured speed")):
        d = diagnose(x, 3000.0, 1800.0, rpm_measured=measured)
        runner.check(f"line 1.5 % above, measured {measured}", text in d.warnings and abs(d.rpm - 1827.0) < 0.5,
                     f"{d.rpm:.1f} rpm, {d.warnings}")
    d = diagnose(machine(BASE, fr=29.55, revs=400), 3000.0, 1800.0)
    runner.check("line 1.5 % below", "1× line at 1773 rpm, 1.5 % below the entered 1800 rpm: the orders are read from the line"
                 in d.warnings, f"{d.warnings}")
    for name, fr, revs in (("0.4 % away", 30.12, 400), ("1.5 % away, less than a frequency step", 30.45, 60)):
        d = diagnose(machine(BASE, fr=fr, revs=revs), 3000.0, 1800.0)
        runner.check(f"no note: {name}", not any("1× line at" in w for w in d.warnings), f"{d.warnings}")
    d = diagnose(machine({2: 1.0}, revs=400), 3000.0, 1800.0, rpm_measured=True)
    runner.check("no note without a line", [w for w in d.warnings if "1×" in w]
                 == ["no clear 1× line within 2 % of 1800 rpm; the measured speed is used"], f"{d.warnings}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check the diagnosis backend")
    parser.add_argument("--no-show", action="store_true", help="Accepted like in the other suites; no figures are made")
    parser.parse_args(argv)

    runner = TestRunner()
    test_line_score(runner)
    test_line_search(runner)
    test_line_between_zeros(runner)
    test_whitened_envelope_spectrum(runner)
    for test in (test_healthy_limit, test_speed, test_raised, test_rows, test_row_rule, test_texts,
                 test_unconfirmed_speed, test_measured_speed, test_speed_of_each_part, test_half_order,
                 test_above_half_rate, test_collisions, test_own_line, test_healthy_records_differ, test_races,
                 test_noise_free, test_race_rules, test_no_score, test_warnings, test_speed_warnings, test_errors, test_constant_stretch,
                 test_scaling, test_overall_level, test_healthy_bearing_scores, test_given_speed_and_line):
        test(runner)
    return 0 if runner.summary() else 1


if __name__ == "__main__":
    raise SystemExit(main())
