"""
diagnosis_third_exam.py
─────────────────────────────────────────────────────────────────────────────
Third exam of ``dsp_core.diagnostic_rules``: the bearing rows on the UORED-VAFCLS recordings [Sehri2023].

It was run once, on 2026-12-30.  Criterion 20 missed (8 of 20 healthy bearings, at most 1), so the bearing rows write
Check instead of "Found" since then.  Today's numbers of this file are a regression check: the exit code stays 1.

The criteria 20-24 and their pass marks (docs/specs/diagnosis.md, "Üçüncü sınavın ölçütleri") were written before the
recordings were here, and this script before any vibration signal of them was opened, and pushed as commit 69cb0fa.  Only the names, the sizes and the
speed column had been read.

Units: Hz, s, rpm, vibration in the unit of the source; the bearing score does not depend on it.

DATA
----
60 files of doi:10.17632/y2px5tg92h (CC BY 4.0), put into <cache-dir>/uored/ by hand and never committed: 20 bearings,
10 s at 42 kHz.  <letter>_<bearing>_<state>: H healthy, I inner race, O outer race, B ball, C cage; 0 healthy,
1 developing, 2 faulty.  Column 1 is the accelerometer, column 3 the speed.  The speed column holds one number in its
first row and zeros below it, and several recordings of a bearing carry the same number.

HOW THE RESULTS ARE COUNTED
---------------------------
- One recording per bearing and state, so bearings are counted.  A recording without a result counts against every
  criterion: as a false alarm (20, 23), as not found (21) and as the wrong race Found (22).
- A race "Found" is one that ``names_race`` in diagnosis_validation.py accepts: what the rules called "Found" at the exam.
- The criteria take the number of the speed column as measured.  Reported beside them, without a pass mark: the same
  number taken as entered, so that the 1x line is searched near it, and the score of the second rule.

USAGE
-----
    python tests/diagnosis_third_exam.py [--cache-dir DIR]
"""

from __future__ import annotations

import hashlib
import os
import sys
import tempfile
from collections.abc import Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor
from typing import NamedTuple
from unittest import mock

import numpy as np
from scipy import fft
from scipy.io import loadmat, savemat

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from dsp_core.diagnostic_rules import Diagnosis, diagnose  # noqa: E402
from tests.diagnosis_real_data_validation import INNER, OUTER, NotRun, finding, run_suite  # noqa: E402
from tests.diagnosis_second_exam import attempt, made_race, quiet  # noqa: E402
from tests.diagnosis_validation import names_race, race_rates  # noqa: E402
from tests.envelope_validation import TestRunner  # noqa: E402
from tests.real_data_validation import FloatArray  # noqa: E402

UORED_URL = "https://data.mendeley.com/datasets/y2px5tg92h"
UORED_FS_HZ = 42000.0
UORED_SHAPE = (420000, 5)
UORED_BEARING = {"n_balls": 8, "d_ball": 6.77, "d_pitch": 28.5, "contact_angle": 0.0}  # mm, table 2: 3.050x and 4.950x
# Of the lines "<file> <sha256>" in the order of the names; each sha256 was the one that Mendeley Data publishes.
UORED_SHA256 = "be09484f250e14cc746d75ff34bf97d474f0513320e7369cb2e8ef851803e1df"
FAULTS = {"I": range(1, 6), "O": range(6, 11), "B": range(11, 16), "C": range(16, 21)}
HEALTHY = [f"H_{n}_0" for n in range(1, 21)]
DEVELOPING, FAULTY = ([f"{letter}_{n}_{state}" for letter, numbers in FAULTS.items() for n in numbers]
                      for state in (1, 2))
NAMES = [*HEALTHY, *DEVELOPING, *FAULTY]
SECOND_RULE_LIMIT = 0.75


class Judged(NamedTuple):
    """The three answers for one recording; ``rule`` decides the criteria, the others are only reported."""

    rule: Diagnosis
    speed_entered: Diagnosis
    second_rule: Diagnosis


def second_rule_spectrum(x: FloatArray, fs: float) -> tuple[FloatArray, FloatArray]:
    """Return the spectrum that the second rule scored: of the squared envelope itself, not of its logarithm."""
    spectrum = fft.rfft(x - x.mean())
    white = spectrum / np.abs(spectrum)
    white[0] = 0
    if x.size % 2 == 0:
        white[-1] = 0
    squared = np.abs(fft.ifft(white, x.size)) ** 2
    return np.arange(x.size // 2 + 1) * fs / x.size, np.abs(fft.rfft(squared - squared.mean()))


def judge_file(folder: str, name: str) -> Judged:
    """Judge one recording at the speed stored in it [rpm]."""
    record = loadmat(os.path.join(folder, f"{name}.mat"))[name]
    if record.shape != UORED_SHAPE:
        raise ValueError(f"shape {record.shape}, {UORED_SHAPE} is needed")
    x, rpm = record[:, 0], float(record[0, 2])
    if record[1:, 2].any():
        raise ValueError("the speed column holds more than one number")
    rule = diagnose(x, UORED_FS_HZ, rpm, UORED_BEARING, rpm_measured=True)
    entered = diagnose(x, UORED_FS_HZ, rpm, UORED_BEARING)
    with (mock.patch("dsp_core.diagnostic_rules.BEARING_LIMIT", SECOND_RULE_LIMIT),
          mock.patch.multiple("dsp_core.bearing_score", BEARING_LIMIT=SECOND_RULE_LIMIT,
                              whitened_envelope_spectrum=second_rule_spectrum)):
        return Judged(rule, entered, diagnose(x, UORED_FS_HZ, rpm, UORED_BEARING, rpm_measured=True))


def race_text(diagnosis: Diagnosis) -> str:
    """Return result and score of both races."""
    return ", ".join(f"{race} {result} ({evidence.split('. ')[0]})" for race, (result, evidence) in
                     (("outer", finding(diagnosis, OUTER)), ("inner", finding(diagnosis, INNER))))


def count_right(found: Mapping[str, Diagnosis | None], names: Sequence[str]) -> int:
    """Count the race-damaged bearings whose own race is Found."""
    return sum(names_race(found[name], {"I": INNER, "O": OUTER}[name[0]]) for name in names if name[0] in "IO")


def count_wrong(found: Mapping[str, Diagnosis | None], names: Sequence[str]) -> int:
    """Count the bearings with a race Found that is not damaged, and those without a result."""
    undamaged = {"I": (OUTER,), "O": (INNER,)}
    return sum(found[name] is None or any(names_race(found[name], race)
                                          for race in undamaged.get(name[0], (OUTER, INNER))) for name in names)


def count_uored(runner: TestRunner, found: Mapping[str, Judged | None]) -> None:
    """Apply criteria 20-23 and print what criterion 24 reports."""
    rule, entered, second = ({name: judged and judged[i] for name, judged in found.items()} for i in range(3))
    races, others = ([name for name in FAULTY if name[0] in letters] for letters in ("IO", "BC"))
    false, other = count_wrong(rule, HEALTHY), count_wrong(rule, others)
    right, wrong = count_right(rule, races), count_wrong(rule, races)
    runner.check("20: healthy bearings with a race Found, at most 1", false <= 1, f"{false} of 20")
    runner.check("21: damaged race Found, at least 5 bearings", right >= 5, f"{right} of 10")
    runner.check("22: other race Found, at most 1 bearing", wrong <= 1, f"{wrong} of 10")
    runner.check("23: ball or cage damage with a race Found, at most 2 bearings", other <= 2, f"{other} of 10")
    runner.check("21: at least as many bearings as the second rule", right >= count_right(second, races),
                 f"{right}, second rule {count_right(second, races)}")
    print("  24, report only: healthy with a race Found | faulty: right, wrong race, ball or cage | developing: same")
    for title, answers in (("rule", rule), ("speed taken as entered", entered), ("second rule", second)):
        states = [f"{count_right(answers, names)} / {count_wrong(answers, [n for n in names if n[0] in 'IO'])} / "
                  f"{count_wrong(answers, [n for n in names if n[0] in 'BC'])}" for names in (FAULTY, DEVELOPING)]
        print(f"    {title:22s} {count_wrong(answers, HEALTHY)} | {states[0]} | {states[1]}")


def test_uored(runner: TestRunner, cache_dir: str) -> None:
    print("\nUORED-VAFCLS: 20 bearings 6203, three recordings each")
    folder = os.path.join(cache_dir, "uored")
    if missing := [name for name in NAMES if not os.path.exists(os.path.join(folder, f"{name}.mat"))]:
        raise NotRun(f"{len(missing)} of 60 files missing in {folder}, first {missing[0]}.mat; {UORED_URL}")
    lines = []
    for name in sorted(f"{name}.mat" for name in NAMES):
        with open(os.path.join(folder, name), "rb") as file:
            lines.append(f"{name} {hashlib.file_digest(file, 'sha256').hexdigest()}\n")
    if hashlib.sha256("".join(lines).encode()).hexdigest() != UORED_SHA256:
        raise NotRun(f"the files in {folder} are not the published ones; {UORED_URL}")
    with ProcessPoolExecutor(3) as pool:
        found = dict(zip(NAMES, pool.map(attempt, [judge_file] * 60, [folder] * 60, NAMES)))
    for name, judged in found.items():
        if judged:
            print(f"    {name:7s} {judged.rule.rpm:6.1f} rpm | {race_text(judged.rule)} | entered: "
                  f"{judged.speed_entered.rpm:.1f} rpm, {race_text(judged.speed_entered)}")
    count_uored(runner, found)


# ── The exam itself on made data ────────────────────────────────────────────


def test_counts(runner: TestRunner) -> None:
    """Both sides of each pass mark, and recordings without a result."""
    none, outer, inner = made_race(), made_race("Found", "Check"), made_race("Check", "Found")
    races, others = FAULTY[:10], FAULTY[10:]
    own = {name: inner if name[0] == "I" else outer for name in races}
    swapped = {name: outer if name[0] == "I" else inner for name in races}
    runner.check("names", len(set(NAMES)) == 60 and races[0] == "I_1_2" and others[-1] == "C_20_2")
    runner.check("bearing", np.allclose(race_rates(UORED_BEARING), (3.0498, 4.9502), atol=1e-4))  # 4 (1 -+ 6.77 / 28.5)

    def some(names: Sequence[str], n: int, sign: Mapping[str, Diagnosis] | Diagnosis | None) -> dict[str, object]:
        """Give the first ``n`` names their sign."""
        return {name: sign[name] if isinstance(sign, dict) else sign for name in names[:n]}

    cases = [  # name, recordings that differ from "nothing found", check, passes, count
        ("1 healthy", some(HEALTHY, 1, outer), 0, True, "1 of 20"),
        ("2 healthy", some(HEALTHY, 2, inner), 0, False, "2 of 20"),
        ("2 healthy without a result", some(HEALTHY, 2, None), 0, False, "2 of 20"),
        ("developing faults do not count", some(DEVELOPING, 20, outer), 0, True, "0 of 20"),
        ("5 right", some(races, 5, own), 1, True, "5 of 10"),
        ("4 right", some(races, 4, own), 1, False, "4 of 10"),
        ("outer races are right too", some(races, 10, own), 1, True, "10 of 10"),
        ("the wrong race is not a hit", some(races, 10, swapped), 1, False, "0 of 10"),
        ("no result is not a hit", some(races, 10, None), 1, False, "0 of 10"),
        ("1 wrong", some(races, 1, swapped), 2, True, "1 of 10"),
        ("2 wrong", some(races, 2, swapped), 2, False, "2 of 10"),
        ("the right race is not wrong", some(races, 10, own), 2, True, "0 of 10"),
        ("2 without a result are wrong", some(races, 2, None), 2, False, "2 of 10"),
        ("2 ball", some(others, 2, inner), 3, True, "2 of 10"),
        ("3 ball", some(others, 3, outer), 3, False, "3 of 10"),
        ("3 ball without a result", some(others, 3, None), 3, False, "3 of 10")]
    for name, records, check, expected, count in cases:
        made = TestRunner()
        found = {k: v and Judged(v, none, none) for k, v in (dict.fromkeys(NAMES, none) | records).items()}
        quiet(count_uored, made, found)
        runner.check(f"count, {name}", len(made.results) == 5 and made.results[check][1:] == (expected, count),
                     f"{made.results}")
    for right, expected in ((5, True), (6, False)):
        made = TestRunner()
        quiet(count_uored, made, {k: Judged(own[k] if k in races[:5] else none, none,
                                            own[k] if k in races[:right] else none) for k in NAMES})
        runner.check(f"second rule finds {right}, this one 5", made.results[4][1] is expected)


def test_files(runner: TestRunner) -> None:
    """Made recordings: noise that swells at BPFI with 1 % slip, and files that must not be judged."""
    t, rng = np.arange(UORED_SHAPE[0]) / UORED_FS_HZ, np.random.default_rng(0)
    swell = sum(0.6 * np.cos(2 * np.pi * k * 0.99 * race_rates(UORED_BEARING)[1] * 30 * t) for k in (1, 2, 3))
    good = np.zeros(UORED_SHAPE)
    good[:, 0], good[:, 1], good[0, 2] = rng.standard_normal(t.size) * (1 + swell), rng.standard_normal(t.size), 1800
    speeds, dead = good.copy(), good.copy()
    speeds[5, 2], dead[:, 0] = 1800, 1
    with tempfile.TemporaryDirectory() as folder:
        for name, record in (("good", good), ("speeds", speeds), ("dead", dead), ("short", good[:-1])):
            savemat(os.path.join(folder, f"{name}.mat"), {name: record})
        judged, _ = quiet(judge_file, folder, "good")
        runner.check("inner race found by all three", isinstance(judged, Judged) and judged.rule.rpm == 1800
                     and all(names_race(d, INNER) for d in (judged.rule, judged.second_rule))
                     and not names_race(judged.speed_entered, INNER), f"{judged!r:.200}")  # it has no 1x line
        runner.check("limits of both rules", isinstance(judged, Judged) and "limit 0.70" in race_text(judged.rule)
                     and "limit 0.75" in race_text(judged.second_rule))
        for name, reason in (("speeds", "more than one number"), ("dead", "constant"), ("short", "shape"),
                             ("absent", "FileNotFoundError")):
            result, printed = quiet(attempt, judge_file, folder, name)
            runner.check(f"no result: {name}", result is None and reason in printed, printed)
        os.mkdir(os.path.join(folder, "uored"))
        for name in NAMES:
            open(os.path.join(folder, "uored", f"{name}.mat"), "wb").close()
        for reason in ("not the published ones", "1 of 60 files missing"):
            result, _ = quiet(test_uored, TestRunner(), folder)
            runner.check(f"not run: {reason}", isinstance(result, NotRun) and reason in str(result), f"{result}")
            if reason.startswith("not"):
                os.remove(os.path.join(folder, "uored", "C_20_2.mat"))


def test_helpers(runner: TestRunner) -> None:
    print("\nThe exam itself on made data")
    test_counts(runner)
    test_files(runner)


if __name__ == "__main__":
    raise SystemExit(run_suite("Third exam of the diagnosis rules, UORED-VAFCLS", {"uored": (test_uored,)}, test_helpers))
