"""
diagnosis_real_data_validation.py
─────────────────────────────────────────────────────────────────────────────
Regression check of ``dsp_core.diagnostic_rules`` on the published recordings of
the first exam.  The first rules missed criteria on them, and the later ones
were chosen with their help, so nothing here is evidence for the rules.
``diagnosis_second_exam.py`` repeats the recordings of the second exam and is a
regression check too; ``diagnosis_validation.py`` (made signals) is the general
sanity check.

The number in the name of a check is the number of the criterion in
docs/specs/diagnosis.md, "Geçme ölçütleri".  The pass marks are the ones written
before the first exam and were not changed.

Units: Hz, s, rpm, g or m/s^2 as in the source; amplitudes are only compared
within one sensor, and the bearing score is a ratio.

DATA (keys of docs/references.bib; raw files are never committed)
----
- torino: [Daga2019], the loads besides 500 N.  Their healthy records were seen
  when ``BEARING_LIMIT`` was set, so criterion 1 holds unless the rule changes.
- zenodo: doi:10.5281/zenodo.14388093, the files 003-012 and 041-050.
- pump: [Bruinsma2024], CC0, one archive of 20.8 GB, so it is put into
  <cache-dir>/pump/ by hand.  5 accelerometers, 20 kHz, 12 s parts.
- brito: [Brito2023], CC BY 4.0.  Mendeley refuses automated downloads, so the
  twenty archives are put into <cache-dir>/brito/ as 01.zip ... 20.zip by hand.
- mafaulda: [MaFaulDa], the healthy records with 30 Hz or more.

HOW THE RESULTS ARE COUNTED
---------------------------
- A race "Found" is one that ``names_race`` in diagnosis_validation.py accepts: above the
  limit, higher than the other race, speed confirmed.  The rules wrote "Found" there
  until the third exam and write Check now; the counts are the same.
- Pump: every 12 s part is judged like a record of its own.  A case has the
  result that more than half of the parts of one sensor give.  A part with NaN,
  or constant over the 10 s that ``diagnose`` looks at, is dropped; a part that
  ``diagnose`` refuses has no result, which counts as a part of its case but not
  as a decision.  Both are printed.  The healthy halves of the criteria fail if a
  case (3) or a sensor (7) has no judged part.
- Brito: the files of 1 s do not join without gaps, so each test is judged from
  amplitudes at the entered speed, without 1/2x: 420 files, 14 parts of 30, each
  part the median of its files.  A healthy test gives one reference, the geometric
  mean of its 14 parts; a healthy test is judged without its own reference.  One
  of the four sensors with Check is enough.  The counts are compared with the table
  in the specification exactly: they are no criterion.

FAILS SINCE THE THIRD RULE
--------------------------
- 2, inner race: 10 of 24 Found, at least 12 needed; the second rule found 12.
  Not decided yet, so it is no KNOWN MISS and the exit code is 1.

KNOWN MISSES
------------
Printed as KNOWN MISS with count and limit, and said if one is met after all.
They do not change the exit code.
- 3, damaged race: many cases have no clear 1x line, and an entered speed is then
  not confirmed, so the race gives Check instead of Found.
- 5: at 20 Hz the added mass mostly lowers 1x; only a rise is looked for.
- 11: in four records a higher line of another source beside 1x is taken for it.
- 12: healthy machines show a 1/2x line too.  No row uses it any more.
Not computed any more, the count of the first rules is printed as text:
- 4, second half, and 10, Looseness: that row always gives No verdict now, since
  the spectrum of one sensor does not tell looseness from unbalance or rub.

USAGE
-----
    python tests/diagnosis_real_data_validation.py [--cache-dir DIR] [--only torino,zenodo,pump,brito,mafaulda]
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import io
import os
import re
import sys
import tempfile
import traceback
import zipfile
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from functools import lru_cache, partial
from typing import NamedTuple
from unittest import mock

import numpy as np
import pandas as pd
from scipy import stats

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from dsp_core.bearing_score import (BEARING_LIMIT, SCORE_SECONDS, line_score,  # noqa: E402
                                    whitened_envelope_spectrum)
from dsp_core.diagnostic_rules import (_ORDER_ROWS, MAX_LIMIT_RATIO, Diagnosis, _order_finding,  # noqa: E402
                                       _overall_finding, diagnose, healthy_limit)
from dsp_core.order_lines import ORDERS, amplitude_spectrum, order_amplitudes  # noqa: E402
from tests.diagnosis_validation import BASE, machine, names_race, raised  # noqa: E402
from tests.envelope_validation import TestRunner  # noqa: E402
from tests.real_data_validation import (TORINO_BEARING, TORINO_CHANNELS, TORINO_RECORDS, FloatArray,  # noqa: E402
                                        cwru_recordings, fetch_zip_member, torino_recordings)
from tests.vmd_real_data_validation import CHANNELS, SPEEDS_HZ, rotor_recordings  # noqa: E402
from tests.vmd_real_data_validation import FS_HZ as ROTOR_FS_HZ  # noqa: E402

OUTER, INNER = "Bearing, outer race", "Bearing, inner race"
ORDER_ROWS = tuple(row.fault for row in _ORDER_ROWS)
OVERALL = "Overall level"

TORINO_LOADS = ((100, 3), (200, 3), (300, 3), (400, 2), (500, 1))  # nominal Hz, number of loads besides 500 N
TORINO_HEALTHY = [f"C0A_{hz}_{load}_1" for hz, n in TORINO_LOADS for load in ("000", "706", "899")[:n]]
TORINO_INNER = [f"C1A_{hz}_{load}_2" for hz, n in TORINO_LOADS for load in ("000", "702", "898")[:n]]

ROTOR_REFERENCES = [("healthy", number) for number in range(3, 13)]
ROTOR_TESTED = range(41, 51)

PUMP_FS_HZ = 20000.0
PUMP_URL = "https://doi.org/10.4121/2b61183e-c14f-4131-829b-cc4822c369d0.v4"
PUMP_RPM = {"Motor-2_100": 1480.0, "Motor-2_75": 1110.0, "Motor-2_50": 740.0, "Motor-4_70": 2070.0}  # its test sheet
PUMP_BEARING = {"n_balls": 8, "d_ball": 17.462, "d_pitch": 72.5, "contact_angle": 0.0}  # 6309, mm: 3.037x and 4.963x
PUMP_SENSORS = (1, 2, 3, 4, 5)
PUMP_BEARING_SENSOR = 1  # free end of the motor, where the damaged bearings sit
PUMP_FAULTS = [(motor, f"bearing {race} {level}") for motor in ("Motor-2_100", "Motor-2_75", "Motor-2_50")
               for race in ("bpfo", "bpfi") for level in (1, 2, 3)
               if (motor, race, level) != ("Motor-2_50", "bpfi", 3)]  # not in the archive
PUMP_BEARING_HEALTHY = [(motor, f"healthy {time}") for motor in ("Motor-2_100", "Motor-2_75", "Motor-2_50")
                        for time in (1, 2, 3)]
PUMP_HEALTHY = ("healthy 1", "healthy 2", "healthy 3")
PUMP_ORDER_MOTOR = "Motor-4_70"
PUMP_UNBALANCE = ("unbalance motor 5", "unbalance motor 6")  # 80 g and 120 g
PUMP_LEVELS = {"unbalance motor": 4, "unbalance pump": 3, "align angular": 5, "align parallel": 4,
               "align combination": 4}
PUMP_REPORTED = [*(("Motor-4_70", f"{case} {level}") for case, n in PUMP_LEVELS.items() for level in range(1, n + 1)),
                 ("Motor-2_100", "loose foot motor"), ("Motor-2_75", "loose foot motor")]

BRITO_FS_HZ, BRITO_RPM = 25000.0, 1238.0
BRITO_FILES, BRITO_PARTS = 420, 14  # files of 1 s, parts of 30 files
BRITO_SHAPE = (4, 25000)  # sensors, samples of one file
BRITO_URL = "https://doi.org/10.17632/zx8pfhdtnb.3"
BRITO = {  # test number: (condition, sha256 published by Mendeley)
    1: ("Healthy", "6ea390ef16ffdb8e4c254d6b390cd4163143540d201393f93211c06dc2e9a26f"),
    2: ("Misalignment", "56ee67438d1f6596b7d9f9ee8406eaf0f061da03ab1c872d712f9add6fe60cdc"),
    3: ("Healthy", "7cc6b824d6aead6082fc9d0e13a8be4cf2ee9c486343c14e3d138e55892561d7"),
    4: ("Unbalance", "de7df6b236fa150106474e734ce99e3c83b7e7c6038d1ecb1539b425511435e5"),
    5: ("Looseness", "bdab9adf894316133cc0f28d627d027c45b991b70e96b3a89990028d66b460a3"),
    6: ("Healthy", "21bd613afddd141814cf8d99200a6fea55d69e4b78ff8ed0f4e38f7146ad552c"),
    7: ("Unbalance", "344cc755c8b4aa0e9b3e92bf9bf84c8e728ed3eb2376f23e0bc0517a24a9d323"),
    8: ("Looseness", "8b857b703fa8f5ac25f9cda5291513d6ad133892d3c0218f47974312d3d2b35c"),
    9: ("Healthy", "eeaa5d747aaa1eebe9ea06da769cdfe025f8b3b20a68d9aee590a011818bb8ce"),
    10: ("Misalignment", "3fe42f1ddbc4822a207967ec93160ad616384c5209c27b2f7348b123ccc06458"),
    11: ("Misalignment", "0fe7bccbd7dcfb1bd729f4fb990a6154ffd4f64ab75180168178f9798a05b868"),
    12: ("Looseness", "364e83a091c24641f9d71f988852e47c9cd527ddf8bb690ce8874dd7ef4ce089"),
    13: ("Misalignment", "d760265eb0a68f8ad4c24e970f1dc01eb268d886f13f5c01d136e5f721418569"),
    14: ("Looseness", "0993bd8e4beac37cc176c06297c0d5327a12920e9c5e932c795cf3141cc7c741"),
    15: ("Unbalance", "b6beda3cdf9633d606a915347b1df101ca9f384371a80622ea40fbb1d3add84a"),
    16: ("Misalignment", "1db52dfee117be12c84fefefc46a5fa78de3d6ec001bc398a35eb0486b075807"),
    17: ("Healthy", "6a27b9bd183fe95a72fc7752e240e60de5fe481b68e83694fc49a12df95b3dec"),
    18: ("Unbalance", "b6b995428aef9f9739fd8fe3264e1b2b1c84081857216e5e99d6d101c211ed77"),
    19: ("Looseness", "95b8864c4e2b42a4d626a4a1bd0c23e37f6623ee58cf5886ac84961be4ba9ff2"),
    20: ("Unbalance", "da72526033a3e939fe4ff020134561c58ae9943aa0bf1ecc77028465353fe466"),
}
# Parts of 70 with Check in at least one sensor, 1x row and 2x-6x row: measured on 2026-12-28, before the new rows were
# coded.  A regression value, not a pass mark.
BRITO_CHECKED = {"Healthy": (8, 5), "Unbalance": (70, 0), "Looseness": (70, 48), "Misalignment": (0, 43)}

# The database page names two rates: "NI 9234 4 channel analog acquisition modules, with sample rate of 51.2 kHz"
# (section 1.3) and "50 kHz ... 250.000 samples" (section 1.4).  51.2 kHz is right: in all nine records below 30 Hz a
# line that does not move with the speed lies at 58.6 and 117.2 Hz if read at 50 kHz, at the 60 and 120 Hz of the
# mains if read at 51.2 kHz.
MAFAULDA_FS_HZ = 51200.0
MAFAULDA_URL = "https://www02.smt.ufrj.br/~offshore/mfs/database/mafaulda/normal.zip"
MAFAULDA_BEARING = {"n_balls": 8, "d_ball": 0.7145, "d_pitch": 2.8519, "contact_angle": 0.0}  # cm: 2.998x and 5.002x
MAFAULDA_HZ = ("30.72", "31.744", "32.9728", "33.5872", "34.2016", "35.4304", "36.4544", "37.6832", "38.2976",
               "39.3216", "40.3456", "41.7792", "42.3936", "43.6224", "44.6464", "45.4656", "46.2848", "47.7184",
               "48.9472", "49.5616", "51.8144", "52.4288", "53.8624", "54.6816", "55.7056", "56.7296", "57.9584",
               "58.7776", "59.5968", "60.416", "61.44")  # file names: the speed


class NotRun(Exception):
    """The recordings of a part are not on this machine; the text says where to get them."""


# ── Judging and counting ────────────────────────────────────────────────────


def judge(name: str, x: FloatArray, fs: float, rpm: float, bearing: Mapping[str, float] | None = None,
          healthy: Mapping[str, FloatArray] | None = None, rpm_measured: bool = False) -> Diagnosis | None:
    """Return ``diagnose`` of one signal (Hz, rpm); ``None`` and a printed reason if it refuses the signal."""
    try:
        return diagnose(x, fs, rpm, bearing, healthy, rpm_measured=rpm_measured)
    except ValueError as error:
        print(f"    {name}: no result, {error}")
        return None


def finding(diagnosis: Diagnosis, fault: str) -> tuple[str, str]:
    """Return result and evidence of the row ``fault``."""
    return next((f.result, f.evidence) for f in diagnosis.findings if f.fault == fault)


def gives(diagnosis: Diagnosis | None, fault: str, result: str) -> bool:
    """Tell whether the row ``fault`` has ``result``; a signal without a diagnosis has none."""
    return diagnosis is not None and finding(diagnosis, fault)[0] == result


def level_ratio(diagnosis: Diagnosis) -> float:
    """Return the r.m.s. value of the record as a multiple of the healthy mean, as its row shows it."""
    evidence = {f.fault: f.evidence for f in diagnosis.findings}[OVERALL]
    return float(re.match(r"RMS (\d+\.\d\d) times the healthy mean", evidence)[1])


def first_order_raised(diagnosis: Diagnosis | None) -> bool:
    """Tell whether 1x counts as raised."""
    return diagnosis is not None and diagnosis.raised[0] is True


def majority(answers: Iterable[bool]) -> bool:
    """Tell whether more than half of the parts of one sensor say yes; a part without a result says no."""
    answers = list(answers)
    return 2 * sum(answers) > len(answers)


def none_reason(diagnosis: Diagnosis, order: int) -> str:
    """Return why ``order`` has no decision, from the texts of the order rows."""
    texts = "; ".join(finding(diagnosis, fault)[1] for fault in ORDER_ROWS)
    text = next(part for part in re.split("[;.] ", texts) if part.startswith(f"{order}× "))
    known = ("above half the sampling rate", "highest line at", "no line at", "healthy records differ too much")
    return next((reason for reason in known if reason in text), "no clear 1× line")


def report_raised(title: str, diagnoses: Iterable[Diagnosis | None]) -> tuple[int, int, int]:
    """Print the 1x-6x decisions; return the raised ones, those left open (``None``) and all."""
    judged = [diagnosis for diagnosis in diagnoses if diagnosis]
    by_order = [Counter(diagnosis.raised[k - 1] for diagnosis in judged) for k in ORDERS]
    n_raised, n_open = sum(c[True] for c in by_order), sum(c[None] for c in by_order)
    total = len(ORDERS) * len(judged)
    print(f"  {title}: {n_raised} of {total} raised, {100 * n_raised / max(total - n_open, 1):.1f} % of those decided")
    print("    raised / open, of " + f"{len(judged)}: "
          + "  ".join(f"{k}× {c[True]}/{c[None]}" for k, c in zip(ORDERS, by_order)))
    reasons = Counter(none_reason(d, k) for d in judged for k in ORDERS if d.raised[k - 1] is None)
    print(f"    open: {n_open} " + ", ".join(f"{reason} {n}" for reason, n in reasons.most_common()))
    return n_raised, n_open, total


def known_miss(name: str, met: bool, count: str, limit: str, reason: str) -> None:
    """Print a criterion that the first exam missed (module docstring); it does not decide the exit code."""
    print(f"  KNOWN MISS{', MET IN THIS RUN' * met}: {count}, limit {limit} - {name}; {reason}")


def check_complete(runner: TestRunner, title: str, diagnoses: Iterable[Diagnosis | None]) -> None:
    """A signal without a result must not pass as one without a fault."""
    refused = sum(diagnosis is None for diagnosis in diagnoses)
    runner.check(f"{title}: every signal gives a result", refused == 0, f"{refused} without")


# ── Torino: criteria 1 and 2, and the bearing limit ─────────────────────────


def test_bearing_limit(runner: TestRunner, cache_dir: str) -> None:
    """CWRU and Torino at every load give the limit too; the highest healthy score of all is one of Paderborn."""
    print("\nBearing limit on the tuning records")
    healthy = {name: truth for name, truth in TORINO_RECORDS.items() if truth == "healthy"}
    healthy |= dict.fromkeys(TORINO_HEALTHY, "healthy")
    signals = [recording for recordings in (cwru_recordings(cache_dir),
                                            *(torino_recordings(cache_dir, c, healthy) for c in TORINO_CHANNELS))
               for recording in recordings if recording[1] == "healthy"]
    scores = []
    for _, _, x, fs, fault_hz, shaft_hz in signals:
        spectrum = whitened_envelope_spectrum(x, fs)
        scores += [line_score(*spectrum, fault_hz[race], shaft_hz) for race in ("outer", "inner")]
    highest = max(score for score, reason in scores if not reason)
    # Rounded up to 0.05; 1e-9 only absorbs the rounding of the division.
    limit = 0.05 * np.ceil(highest / 0.05)
    runner.check("highest healthy score, rounded up to 0.05, is BEARING_LIMIT", abs(limit - BEARING_LIMIT) < 1e-9,
                 f"{highest:.3f} of {len(signals)} signals, limit {BEARING_LIMIT:.2f}")


def test_torino(runner: TestRunner, cache_dir: str) -> None:
    print("\nTorino, the loads besides 500 N; the healthy ones were seen when BEARING_LIMIT was set")
    found: dict[str, list[Diagnosis | None]] = {}
    for truth, records in (("healthy", TORINO_HEALTHY), ("inner", TORINO_INNER)):
        # The rig runs 5.5-15.4 % below its nominal speed, so the measured speed is entered.
        named = dict.fromkeys(records, truth)
        signals = [(f"{name} channel {channel}", x, fs, 60 * shaft_hz) for channel in TORINO_CHANNELS
                   for name, _, x, fs, _, shaft_hz in torino_recordings(cache_dir, channel, named)]
        with ThreadPoolExecutor(4) as pool:
            found[truth] = list(pool.map(lambda signal: judge(*signal, bearing=TORINO_BEARING), signals))
        for (name, *_), diagnosis in zip(signals, found[truth]):
            if diagnosis:
                races = [finding(diagnosis, race) for race in (OUTER, INNER)]
                print(f"    {name:30s} {truth:7s} | "
                      + " | ".join(f"{result:10s} {text.split('. ')[0]}" for result, text in races))
    check_complete(runner, "Torino", found["healthy"] + found["inner"])
    false = sum(names_race(d, OUTER) or names_race(d, INNER) for d in found["healthy"])
    runner.check("1: healthy signals with a race Found, at most 1", false <= 1, f"{false} of {len(found['healthy'])}")
    inner, outer = (sum(names_race(d, race) for d in found["inner"]) for race in (INNER, OUTER))
    runner.check("2: inner-race dent, inner race Found, at least 12", inner >= 12, f"{inner} of {len(found['inner'])}")
    runner.check("2: inner-race dent, outer race Found, at most 1", outer <= 1, f"{outer} of {len(found['inner'])}")


# ── Zenodo 14388093: criteria 4, 5 and 6 ────────────────────────────────────


def level_by_hand(x: np.ndarray, healthy: Iterable[np.ndarray]) -> float:
    """Return the r.m.s. value of ``x`` about its mean over the geometric mean of those of ``healthy``.

    All over the length of the shortest record, as docs/specs/diagnosis.md compares amplitudes.
    """
    records = [x, *healthy]
    common = min(y.size for y in records)
    rms = [np.sqrt(np.mean((y[:common] - y[:common].mean()) ** 2)) for y in records]
    return float(rms[0] / np.exp(np.mean(np.log(rms[1:]))))


def judge_rotor(cache_dir: str) -> dict[tuple[str, int, int, str], tuple[Diagnosis | None, float]]:
    """
    Return the diagnosis of every tested (condition, speed [Hz], file, sensor) against the healthy files, and its
    level against theirs computed here.
    """
    tested = [(condition, number) for condition in ("healthy", "misaligned", "unbalanced", "unbalanced NDE", "bearing")
              for number in ROTOR_TESTED]
    cases = [(c, speed, n) for speed in SPEEDS_HZ for c, n in dict.fromkeys(ROTOR_REFERENCES + tested)]
    keys = [(*case, channel) for case in cases for channel in CHANNELS]
    signals = {key: r.signal for key, r in zip(keys, rotor_recordings(cache_dir, cases), strict=True)}

    def one(key: tuple[str, int, int, str]) -> tuple[Diagnosis | None, float]:
        _, speed, _, channel = key
        healthy = {f"{c} {n}": signals[c, speed, n, channel] for c, n in ROTOR_REFERENCES}
        return (judge(str(key), signals[key], ROTOR_FS_HZ, 60 * speed, healthy=healthy),
                level_by_hand(signals[key], healthy.values()))

    judged = [(c, speed, n, channel) for speed in SPEEDS_HZ for c, n in tested for channel in CHANNELS]
    with ThreadPoolExecutor(4) as pool:
        return dict(zip(judged, pool.map(one, judged)))


def test_rotor(runner: TestRunner, cache_dir: str) -> None:
    print("\nZenodo 14388093: two-disc rotor, four sensors")
    judged = judge_rotor(cache_dir)
    found = {key: d for key, (d, _) in judged.items()}
    check_complete(runner, "Zenodo", found.values())
    healthy = {key: d for key, d in found.items() if key[0] == "healthy"}
    n_raised, n_open, total = report_raised("healthy", healthy.values())
    runner.check("4: healthy orders called raised, at most 48", n_raised <= 48, f"{n_raised} of {total}")
    runner.check("4, completeness: healthy orders without a decision, at most 48", n_open <= 48, f"{n_open} of {total}")
    print("  4: healthy signals at 30 and 40 Hz with Looseness Check: 0 of 80 (first rules, 2026-12-28; row closed)")
    alarms = sum(gives(d, OVERALL, "Check") for d in healthy.values())
    runner.check("21: healthy signals with Overall level Check, at most 8", alarms <= 8, f"{alarms} of {len(healthy)}")
    # The level is computed here, not read from the row: a wrong r.m.s. value in the rules must not choose the signals.
    loud = [d for key, (d, level) in judged.items() if key[0] != "healthy" and level >= 2.0]
    silent = sum(d is None or not any(f.result == "Check" for f in d.findings) for d in loud)
    runner.check("22: faulty signals at twice the healthy level or more without any Check, at most 10 %",
                 bool(loud) and silent <= 0.1 * len(loud), f"{silent} of {len(loud)} (before the row: 187 of 285)")
    # Two decimals are shown; half a unit of the last one, and the rounding of the division.
    apart = max(abs(level_ratio(d) - level) for d, level in judged.values() if d is not None)
    runner.check("22: the level in the row is the level computed here", apart <= 0.00501, f"largest difference {apart:.4f}")

    hits = {(disk, speed): sum(any(first_order_raised(found[disk, speed, n, channel]) for channel in CHANNELS)
                               for n in ROTOR_TESTED)
            for disk in ("unbalanced", "unbalanced NDE") for speed in SPEEDS_HZ}
    for (disk, speed), n in hits.items():
        print(f"    {disk:15s} {speed} Hz: 1× raised in {n} of {len(ROTOR_TESTED)} files"
              + (" (reported only)" if speed == 10 else ""))
    judged = [n for (_, speed), n in hits.items() if speed > 10]
    known_miss("5: unbalanced files at 20-40 Hz with 1× raised in a sensor", sum(judged) >= 54,
               f"{sum(judged)} of {len(judged) * len(ROTOR_TESTED)}", "at least 54",
               "at 20 Hz the added mass mostly lowers 1×")

    print("  6 (reported only): signals with Check, and files with Check in at least one sensor")
    for condition in ("misaligned", "bearing"):
        for speed in SPEEDS_HZ:
            files = [[found[condition, speed, n, channel] for channel in CHANNELS] for n in ROTOR_TESTED]
            counts = [[sum(gives(d, row, "Check") for d in file) for file in files] for row in ORDER_ROWS]
            print(f"    {condition:10s} {speed} Hz, {len(files) * len(CHANNELS)} signals, {len(files)} files: "
                  + ", ".join(f"{row} {sum(n)} ({sum(map(bool, n))} files)" for row, n in zip(ORDER_ROWS, counts)))


# ── Pump set: criteria 3, 7 and 8 ───────────────────────────────────────────


class PumpJob(NamedTuple):
    """One case at one sensor: every ``step``-th 12 s part, at most ``count``, against all parts of ``references``."""

    motor: str
    references: tuple[str, ...]
    channel: int
    case: str
    step: int = 1
    count: int | None = None
    bearing: bool = False
    rpm_measured: bool = False


def _pump_stem(cache_dir: str, motor: str, case: str, channel: int) -> str:
    """Return the path of a recording without its extension."""
    return os.path.join(cache_dir, "pump", f"Vibration_{motor}_time-{case}-ch{channel}")


def _csv_to_npy(stem: str) -> None:
    """Store ``stem``.csv (time [s], then one column [g] per 12 s part) as ``stem``.npy: float32, (part, sample)."""
    parts = pd.read_csv(stem + ".csv").to_numpy(np.float32)[:, 1:].T
    with open(stem + ".part", "wb") as handle:
        np.save(handle, parts)
    os.replace(stem + ".part", stem + ".npy")


def pump_parts(stem: str, step: int = 1, count: int | None = None) -> tuple[dict[str, FloatArray], int]:
    """Return the first ``count`` of every ``step``-th part [g] and how many were dropped: NaN or constant."""
    parts: dict[str, FloatArray] = {}
    dropped = 0
    data = np.load(stem + ".npy", mmap_mode="r", allow_pickle=False)
    looked_at = round(SCORE_SECONDS * PUMP_FS_HZ)  # samples; ``diagnose`` refuses a signal that is constant over them
    for i in range(0, len(data), step):
        if len(parts) == count:
            break
        if np.isnan(data[i]).any() or np.ptp(data[i][:looked_at]) == 0:
            dropped += 1
        else:
            parts[f"{os.path.basename(stem)} part {i + 1}"] = np.array(data[i], dtype=np.float64)
    return parts, dropped


@lru_cache(maxsize=1)  # the references of one sensor (about 250 MB) serve all cases judged against them
def _pump_references(cache_dir: str, motor: str, channel: int,
                     cases: tuple[str, ...]) -> tuple[dict[str, FloatArray], dict[str, int]]:
    """Return all parts of the healthy ``cases`` and the dropped parts per recording."""
    parts: dict[str, FloatArray] = {}
    dropped = {}
    for case in cases:
        stem = _pump_stem(cache_dir, motor, case, channel)
        own, dropped[stem] = pump_parts(stem)
        parts |= own
    return parts, dropped


def _judge_pump(cache_dir: str, job: PumpJob) -> tuple[list[Diagnosis | None], dict[str, int]]:
    """Judge the parts of one case; also return the dropped parts per recording."""
    healthy, dropped = _pump_references(cache_dir, job.motor, job.channel, job.references)
    stem = _pump_stem(cache_dir, job.motor, job.case, job.channel)
    parts, own = pump_parts(stem, job.step, job.count)
    bearing = PUMP_BEARING if job.bearing else None
    return ([judge(name, x, PUMP_FS_HZ, PUMP_RPM[job.motor], bearing, healthy, job.rpm_measured)
             for name, x in parts.items()], dropped | {stem: own})


def judge_pump(cache_dir: str, jobs: Sequence[PumpJob]) -> dict[PumpJob, list[Diagnosis | None]]:
    """Return the diagnoses of every job, computed in four processes; ``NotRun`` if a recording is missing."""
    stems = dict.fromkeys(_pump_stem(cache_dir, job.motor, case, job.channel)
                          for job in jobs for case in (job.case, *job.references))
    new = [stem for stem in stems if not os.path.exists(stem + ".npy")]
    if missing := [stem for stem in new if not os.path.exists(stem + ".csv")]:
        raise NotRun(f"{len(missing)} recordings missing, first {missing[0]}.npy or .csv; {PUMP_URL}")
    jobs = sorted(jobs, key=lambda job: job[:3])  # one motor, references and sensor after the other
    with ProcessPoolExecutor(4) as pool:
        list(pool.map(_csv_to_npy, new))
        results = list(pool.map(partial(_judge_pump, cache_dir), jobs))
    dropped: Counter[str] = Counter()
    for _, counts in results:
        dropped |= Counter(counts)  # the largest count: a job may read only some of the parts
    print(f"  {sum(dropped.values())} parts dropped, NaN or constant "
          + ", ".join(f"{os.path.basename(stem)}: {n}" for stem, n in dropped.items()))
    found = {job: parts for job, (parts, _) in zip(jobs, results)}
    refused, total = sum(parts.count(None) for parts in found.values()), sum(map(len, found.values()))
    print(f"  {refused} of {total} judged parts without a result")
    return found


def count_races(found: Mapping[PumpJob, list[Diagnosis | None]], jobs: Iterable[PumpJob]) -> tuple[int, int]:
    """Print each case; return in how many the damaged race and the other one are Found in most of the parts."""
    own = other = 0
    for job in jobs:
        parts = found[job]
        outer, inner = ([names_race(d, race) for d in parts] for race in (OUTER, INNER))
        print(f"    {job.motor:12s} {job.case:15s} Found in outer {sum(outer)}, inner {sum(inner)} of "
              f"{len(parts)} parts, {parts.count(None)} without a result")
        own += majority(outer if "bpfo" in job.case else inner)
        other += majority(inner if "bpfo" in job.case else outer)
    return own, other


def test_pump_bearing(runner: TestRunner, cache_dir: str) -> None:
    print("\nPump set, damaged motor bearings, sensor at the free end")
    entered, healthy = ([PumpJob(motor, (), PUMP_BEARING_SENSOR, case, bearing=True) for motor, case in cases]
                        for cases in (PUMP_FAULTS, PUMP_BEARING_HEALTHY))
    measured = [job._replace(rpm_measured=True) for job in entered]
    found = judge_pump(cache_dir, entered + measured + healthy)
    hits, others = count_races(found, entered)
    print(f"  the other race Found in {others} of {len(entered)} cases")
    known_miss("3: damaged race Found", hits >= 9, f"{hits} of {len(entered)}", "at least 9",
               "without a clear 1× line an entered speed gives Check, not Found")
    print("  3 (reported only): the same speeds as if a sensor had measured them")
    hits, others = count_races(found, measured)
    print(f"  damaged race Found in {hits}, the other race in {others} of {len(measured)} cases")
    print("  healthy")
    count_races(found, healthy)
    empty = [(job.motor, job.case) for job in healthy if not any(found[job])]
    judged = [d for job in healthy for d in found[job] if d]
    false = sum(names_race(d, OUTER) or names_race(d, INNER) for d in judged)
    runner.check("3: healthy parts with a race Found, at most 5 %", not empty and false <= 0.05 * len(judged),
                 f"{false} of {len(judged)}" + (f", no judged part in {empty}" if empty else ""))


def test_pump_orders(runner: TestRunner, cache_dir: str) -> None:
    print("\nPump set, change against healthy records of other times")
    first, second, third = PUMP_HEALTHY
    motor, before = PUMP_ORDER_MOTOR, (first, second)
    forward, backward = ([PumpJob(motor, references, c, case, step) for c in PUMP_SENSORS]
                         for references, case, step in ((before, third, 1), ((second, third), first, 4)))
    unbalance = {case: [PumpJob(motor, before, c, case) for c in PUMP_SENSORS] for case in PUMP_UNBALANCE}
    reported = {case: [PumpJob(case[0], before, c, case[1], count=3) for c in PUMP_SENSORS] for case in PUMP_REPORTED}
    groups = (forward, backward, *unbalance.values(), *reported.values())
    found = judge_pump(cache_dir, [job for jobs in groups for job in jobs])

    n_raised, _, total = report_raised(f"{third} against {first} and {second}",
                                       (d for job in forward for d in found[job]))
    empty = [job.channel for job in forward if not any(found[job])]
    runner.check("7: healthy orders called raised, at most 5 %", not empty and n_raised <= 0.05 * total,
                 f"{n_raised} of {total}" + (f", no judged part at sensors {empty}" if empty else ""))
    print("  7, reversed (reported only): a rebuild lies between the tested parts and the references")
    for job in backward:
        report_raised(f"sensor {job.channel}, {first} against {second} and {third}", found[job])
    levels = [[gives(d, OVERALL, "Check") for job in jobs for d in found[job] if d is not None]
              for jobs in (forward, backward)]
    runner.check("23: healthy parts with Overall level Check, at most 5 %", bool(levels[0])
                 and sum(levels[0]) <= 0.05 * len(levels[0]), f"{sum(levels[0])} of {len(levels[0])}")
    print(f"  23, reversed (reported only): {sum(levels[1])} of {len(levels[1])} parts with Overall level Check")

    for case, jobs in unbalance.items():
        answers = {job.channel: [first_order_raised(d) for d in found[job]] for job in jobs}
        runner.check(f"8: {case}, 1× raised in at least one sensor", any(map(majority, answers.values())),
                     "parts " + ", ".join(f"ch{c} {sum(a)}/{len(a)}" for c, a in answers.items()))
    print("  8 (reported only): rows with Check, and the sensors that give it")
    for (motor, case), jobs in reported.items():
        rows = {row: [job.channel for job in jobs if majority(gives(d, row, "Check") for d in found[job])]
                for row in ORDER_ROWS}
        print(f"    {motor:12s} {case:20s} " + (", ".join(f"{row} {c}" for row, c in rows.items() if c) or "none"))


# ── Brito: the two order rows ────────────────────────────────────────────────


def load_brito(path: str, sha256: str) -> FloatArray:
    """Return the ``BRITO_FILES`` files of one test as (file, sensor, sample); ValueError for other contents."""
    with open(path, "rb") as handle:
        digest = hashlib.file_digest(handle, "sha256").hexdigest()
    if digest != sha256:
        raise OSError(f"{path}: sha256 {digest} is not the published {sha256}")
    with zipfile.ZipFile(path) as archive:
        names = sorted(name for name in archive.namelist() if name.endswith(".npy"))
        files = [np.load(io.BytesIO(archive.read(name)), allow_pickle=False) for name in names]
    shapes = Counter(file.shape for file in files)
    if shapes != {BRITO_SHAPE: BRITO_FILES}:
        raise ValueError(f"{path}: {BRITO_FILES} files of shape {BRITO_SHAPE} are needed, got {dict(shapes)}")
    return np.stack(files).astype(np.float64)


def piece_amplitudes(pieces: FloatArray, fs: float, rpm: float) -> list[float]:
    """Return the median over ``pieces`` (piece, sample) of the 1x-6x amplitudes at the entered speed [rpm]."""
    return np.median([order_amplitudes(*amplitude_spectrum(piece, fs), rpm / 60) for piece in pieces], axis=0).tolist()


def judge_amplitudes(amplitudes: Sequence[float], healthy: Sequence[Sequence[float]]) -> Diagnosis:
    """
    Judge the 1x-6x amplitudes of one part against those of healthy tests: orders only, no 1x search.

    As in ``diagnose``, an order that is not raised stays open (``None``) if its limit exceeds ``MAX_LIMIT_RATIO``
    times the geometric mean of the healthy tests.
    """
    raised, texts = [], []
    for k, amplitude, values in zip(ORDERS, amplitudes, zip(*healthy)):
        limit = healthy_limit(values)
        scattered = amplitude <= limit and limit > MAX_LIMIT_RATIO * stats.gmean(values)
        raised.append(None if scattered else amplitude > limit)
        texts.append(f"{k}× {amplitude:.3g}, limit {limit:.3g}"
                     + (" (healthy records differ too much)" if scattered else ""))
    findings = tuple(_order_finding(row, raised, texts, ()) for row in _ORDER_ROWS)
    return Diagnosis(findings, BRITO_RPM, False, tuple(amplitudes), tuple(raised), None, ())


def brito_measures(path: str, sha256: str) -> tuple[FloatArray, FloatArray]:
    """
    Return the median 1x-6x amplitudes of one test as (part, sensor, order) and the r.m.s. value of every sensor.

    The r.m.s. value is taken about the mean of each file of 1 s and over all files of the test.
    """
    files = load_brito(path, sha256)
    amplitudes = np.array([[piece_amplitudes(part[:, sensor], BRITO_FS_HZ, BRITO_RPM) for sensor in range(part.shape[1])]
                           for part in np.split(files, BRITO_PARTS)])
    return amplitudes, np.sqrt(np.var(files, axis=2).mean(axis=0))


def judge_brito(amplitudes: Mapping[int, FloatArray]) -> dict[int, list[list[Diagnosis]]]:
    """
    Judge every part of every test at every sensor; ``amplitudes`` as from ``brito_measures``.

    Each healthy test other than the judged one gives one reference value, the geometric mean of its parts.
    """
    references = {n: stats.gmean(amplitudes[n], axis=0)
                  for n, (condition, _) in BRITO.items() if condition == "Healthy"}
    return {n: [[judge_amplitudes(own, [values[sensor] for h, values in references.items() if h != n])
                 for sensor, own in enumerate(part)] for part in parts] for n, parts in amplitudes.items()}


def test_brito(runner: TestRunner, cache_dir: str) -> None:
    print("\nBrito: test rig rebuilt before every test, four sensors, parts of 30 files of 1 s")
    paths = {n: os.path.join(cache_dir, "brito", f"{n:02d}.zip") for n in BRITO}
    if missing := [path for path in paths.values() if not os.path.exists(path)]:
        raise NotRun(f"{len(missing)} archives missing, first {missing[0]}; {BRITO_URL}")
    with ProcessPoolExecutor(3) as pool:  # one test takes 340 MB
        amplitudes, levels = zip(*pool.map(brito_measures, paths.values(), (sha for _, sha in BRITO.values())))
    found, levels = judge_brito(dict(zip(paths, amplitudes))), dict(zip(paths, levels))

    checked = {n: [sum(any(gives(d, row, "Check") for d in part) for part in parts) for row in ORDER_ROWS]
               for n, parts in found.items()}
    print(f"  parts of {BRITO_PARTS} with Check in at least one sensor: " + ", ".join(ORDER_ROWS))
    for n, counts in checked.items():
        print(f"    test {n:2d} {BRITO[n][0]:12s} " + "  ".join(f"{count:2d}" for count in counts))
    report_raised("healthy", (d for n, parts in found.items() if BRITO[n][0] == "Healthy"
                              for part in parts for d in part))
    for condition, expected in BRITO_CHECKED.items():
        counts = tuple(sum(checked[n][i] for n in checked if BRITO[n][0] == condition) for i in range(len(ORDER_ROWS)))
        runner.check(f"Brito, {condition}: parts of 70 with Check in the two rows, exactly {expected}",
                     counts == expected, f"{counts}")
    print("  10: Looseness Check in 1 of 5 looseness and 0 of 5 healthy tests (first rules, 2026-12-28; row closed)")
    healthy = [n for n, (condition, _) in BRITO.items() if condition == "Healthy"]
    overall = {n: [_overall_finding(level, [levels[h][sensor] for h in healthy if h != n]).result
                   for sensor, level in enumerate(own)] for n, own in levels.items()}
    alarms = sum(overall[n].count("Check") for n in healthy)
    runner.check("24: healthy tests and sensors with Overall level Check, at most 1 of 20", alarms <= 1,
                 f"{alarms}; results {dict(Counter(r for n in healthy for r in overall[n]))}")
    print("  24 (reported only): sensors of 4 with Overall level Check per test")
    for condition in BRITO_CHECKED:
        print(f"    {condition:12s} " + " ".join(str(overall[n].count("Check")) for n in BRITO if BRITO[n][0] == condition))


# ── MaFaulDa: criteria 11, 12 and 13 ────────────────────────────────────────


def tachometer_hz(pulses: FloatArray, fs: float) -> float:
    """Return the mean speed [Hz] between the first and the last rising edge of ``pulses``, sampled at ``fs`` [Hz]."""
    high = pulses > 0.5 * (pulses.min() + pulses.max())
    edges = np.flatnonzero(high[1:] & ~high[:-1])
    return fs * (edges.size - 1) / float(edges[-1] - edges[0])


def _judge_mafaulda(path: str, entered_hz: float) -> tuple[float, list[Diagnosis | None]]:
    """Return the tachometer speed [Hz] and the diagnoses of the six acceleration channels."""
    data = pd.read_csv(path, header=None).to_numpy(np.float64)  # tachometer, six accelerations, microphone
    return tachometer_hz(data[:, 0], MAFAULDA_FS_HZ), [
        judge(f"{entered_hz} Hz column {column}", data[:, column], MAFAULDA_FS_HZ, 60 * entered_hz, MAFAULDA_BEARING)
        for column in range(1, 7)]


def test_mafaulda(runner: TestRunner, cache_dir: str) -> None:
    print("\nMaFaulDa: healthy records with a tachometer, six acceleration channels")
    with ThreadPoolExecutor(4) as pool:
        paths = list(pool.map(lambda name: fetch_zip_member(
            MAFAULDA_URL, f"normal/{name}.csv", os.path.join(cache_dir, f"mafaulda_{name}.csv")), MAFAULDA_HZ))
    with ProcessPoolExecutor(4) as pool:
        records = list(pool.map(_judge_mafaulda, paths, map(float, MAFAULDA_HZ)))
    exact = 0
    for name, (tach_hz, diagnoses) in zip(MAFAULDA_HZ, records):
        speeds = [d.rpm / 60 for d in diagnoses if d and d.speed_found]
        # 0.1 Hz is the limit of the criterion: half of the frequency step 1 / 5 s.
        good = bool(speeds) and all(abs(speed - tach_hz) <= 0.1 for speed in speeds)
        exact += good
        print(f"    entered {name} Hz, tachometer {tach_hz:.3f} Hz, 1× in {len(speeds)} channels: "
              + " ".join(f"{speed:.3f}" for speed in speeds) + ("" if good else "  <-- not within 0.1 Hz"))
    signals = [d for _, diagnoses in records for d in diagnoses]
    check_complete(runner, "MaFaulDa", signals)
    known_miss("11: records whose found speed is within 0.1 Hz of the tachometer", exact >= 28,
               f"{exact} of {len(records)}", "at least 28", "a higher line of another source beside 1× is taken for it")
    half = Counter(d.half_order_line for d in signals if d)
    known_miss("12: healthy signals with a ½× line", half[True] <= 9,
               f"{half[True]} of {len(signals)}", "at most 9",
               f"searched and judged in {half[True] + half[False]}; the rows it decided are closed")
    hidden = sum(all(gives(d, race, "No verdict") and "shaft harmonic" in finding(d, race)[1] for race in (OUTER, INNER))
                 for d in signals)
    runner.check("13: both races No verdict because of a shaft harmonic, all signals", hidden == len(signals),
                 f"{hidden} of {len(signals)}")


# ── The helpers above on made data ──────────────────────────────────────────


def test_helpers(runner: TestRunner) -> None:
    """Known answers for the counting, reading and joining above."""
    print("\nHelpers on made data")
    for answers, expected in (([True, True, False], True), ([True, True, False, False], False), ([], False)):
        runner.check(f"more than half of {answers}", majority(answers) == expected)

    pulses = np.sin(2 * np.pi * 27.5 * np.arange(50000) / 10000.0 + 1.0) > 0.9  # 5 s; starts high, ends between pulses
    # 137 whole turns of 363.6 samples: one sample at either end is 4e-5 of them, 0.001 Hz.
    speed = tachometer_hz(np.where(pulses, 4.5, -0.6), 10000.0)
    runner.check("tachometer with 27.5 pulses per second", abs(speed - 27.5) < 0.002, f"{speed:.4f} Hz")
    test_none_reasons(runner)
    test_piece_route(runner)
    test_piece_scatter(runner)
    test_brito_references(runner)
    test_brito_files(runner)
    test_known_miss(runner)
    test_pump_files(runner)
    test_constant_parts(runner)
    test_nothing_judged(runner)
    test_exit_code(runner)


def test_none_reasons(runner: TestRunner) -> None:
    """Each way in which ``diagnose`` leaves an order open is counted under its own reason."""
    beside = machine({**BASE, 2.018: 5.0})
    without_5 = {k: a for k, a in BASE.items() if k != 5}
    slow = [machine(BASE, fs=350.0, seed=s) for s in range(4)]
    cases = [  # name, tested, healthy, fs [Hz], order, expected
        ("6× = 180 Hz at 350 Hz", slow[0], slow[1:], 350.0, 6, "above half the sampling rate"),
        ("stronger line at 2.018×", beside, [machine(BASE, seed=s) for s in (1, 2, 3)], 3000.0, 2, "highest line at"),
        ("only the noise rose", machine(without_5, noise=0.1), [machine(without_5, seed=s) for s in (1, 2, 3)],
         3000.0, 5, "no line at"),
        ("healthy 3× of 1, 1 and 9 times", machine(BASE), [machine(raised(f, 3), seed=1) for f in (1.0, 1.0, 9.0)],
         3000.0, 3, "healthy records differ too much"),
        ("one healthy record without 1×", machine(BASE), [machine(o, seed=1) for o in (BASE, BASE, {2: 0.5, 3: 0.3})],
         3000.0, 2, "no clear 1× line")]
    for name, tested, healthy, fs, order, expected in cases:
        diagnosis = diagnose(tested, fs, 1800.0, healthy={f"h{i}": x for i, x in enumerate(healthy)})
        reason = none_reason(diagnosis, order)
        runner.check(f"open order, {name}", diagnosis.raised[order - 1] is None and reason == expected, reason)
    runner.check("an open 1× does not count as raised",
                 diagnosis.raised[0] is None and not first_order_raised(diagnosis))


def test_piece_route(runner: TestRunner) -> None:
    """Five healthy tests of made 1 s files and one with 3 times the 2x; two of its files are 100 times as strong."""
    def files(orders: Mapping[float, float], seed: int) -> FloatArray:
        shaft_hz = BRITO_RPM / 60
        return np.stack([machine(dict(orders), revs=shaft_hz, fr=shaft_hz, seed=seed + i) for i in range(7)])

    amplitudes = [piece_amplitudes(files(BASE, 10 * n), 3000.0, BRITO_RPM) for n in range(5)]
    tested = files(raised(3.0, 2), 90)
    tested[:2] *= 100.0
    own = piece_amplitudes(tested, 3000.0, BRITO_RPM)
    # 1.5 %: the grid of the 4 times padded spectrum misses the top of a Hann line by up to 1.0 %; the rest is noise.
    runner.check("median amplitudes of 1 s files", np.allclose(own, list(raised(3.0, 2).values()), rtol=0.015),
                 f"{np.round(own, 3)}")
    diagnosis = judge_amplitudes(own, amplitudes)
    rows = [finding(diagnosis, row)[0] for row in ORDER_ROWS]
    runner.check("only 2× raised, only the 2×-6× row Check",
                 diagnosis.raised == (False, True, False, False, False, False) and rows == ["No sign", "Check"],
                 f"{diagnosis.raised}, {rows}")


def test_piece_scatter(runner: TestRunner) -> None:
    """Healthy amplitudes 1, 1, 5, 5: the limit is 112 times their mean, so only an order above it is decided."""
    diagnosis = judge_amplitudes([1.0] * 5 + [1000.0], [[value] * 6 for value in (1.0, 1.0, 5.0, 5.0)])
    runner.check("1 s files, healthy tests differ too much: open unless raised",
                 diagnosis.raised == (None,) * 5 + (True,), f"{diagnosis.raised}")
    rows = [finding(diagnosis, row)[0] for row in ORDER_ROWS]
    runner.check("1 s files, no row says No sign then", rows == ["No verdict"] * 2, f"{rows}")
    reasons = {none_reason(diagnosis, k) for k in (1, 2, 3, 4, 5)}
    runner.check("1 s files, reason of the open orders", reasons == {"healthy records differ too much"}, f"{reasons}")


def test_brito_references(runner: TestRunner) -> None:
    """Five healthy tests and a faulty one, two parts each: a healthy test is not judged against itself."""
    conditions = dict.fromkeys((1, 2, 3, 4, 5), ("Healthy", "")) | {6: ("Unbalance", "")}
    # Parts of 0.5 and 2: geometric mean 1, so the limit is RAISED_RATIO = 2; the arithmetic mean would give 2.5.
    amplitudes = {n: np.array([0.5, 2.0])[:, None, None] * np.ones((2, 4, 6)) for n in conditions}
    amplitudes[6][:, 3] = 2.2  # one sensor
    with mock.patch.dict(globals(), BRITO=conditions):
        found = judge_brito(amplitudes)
        amplitudes[1][:] = 30.0  # outvoted only if it is not among its own references
        alone = judge_brito(amplitudes)
    runner.check("limit from the geometric mean of the parts",
                 [[d.raised[0] for d in part] for part in found[6]] == [[False, False, False, True]] * 2)
    runner.check("a healthy test is left out of its own references",
                 all(d.raised == (True,) * 6 for part in alone[1] for d in part))
    runner.check("but serves the other healthy tests, which then differ too much",
                 all(d.raised == (None,) * 6 for part in alone[2] for d in part))


def test_known_miss(runner: TestRunner) -> None:
    """The line shows count and limit and says if the criterion is met after all."""
    for met, start in ((False, "KNOWN MISS: 40 of 60, limit at least 54"),
                       (True, "KNOWN MISS, MET IN THIS RUN: 40 of 60")):
        with contextlib.redirect_stdout(io.StringIO()) as printed:
            known_miss("made", met, "40 of 60", "at least 54", "made reason")
        runner.check(f"known miss, met {met}", printed.getvalue().strip().startswith(start), printed.getvalue().strip())


def test_brito_files(runner: TestRunner) -> None:
    """Made archives with the right files, one file too few, and files with a sensor or a sample too few."""
    good = (4, 25000)
    with tempfile.TemporaryDirectory() as folder:
        for name, shapes, expected in (("420 files", [good] * 420, True), ("419 files", [good] * 419, False),
                                       ("421 files", [good] * 421, False),
                                       ("3 sensors", [(3, 25000)] * 420, False),
                                       ("one short file", [good] * 419 + [(4, 24999)], False)):
            path = os.path.join(folder, f"{name}.zip")
            with zipfile.ZipFile(path, "w") as archive:
                for i, shape in enumerate(shapes):
                    data = io.BytesIO()
                    np.save(data, np.zeros(shape, dtype=np.int8))
                    archive.writestr(f"made/{i:03d}.npy", data.getvalue())
            with open(path, "rb") as handle:
                digest = hashlib.file_digest(handle, "sha256").hexdigest()
            try:
                text = f"read as {load_brito(path, digest).shape}"
            except ValueError as error:
                text = str(error)
            runner.check(f"archive with {name}", text == "read as (420, 4, 25000)" if expected
                         else path in text and "420 files of shape (4, 25000)" in text, text.replace(folder, ""))
        try:
            text = f"read as {load_brito(path, '0' * 64).shape}"
        except OSError as error:
            text = str(error)
        runner.check("archive with another sha256", "is not the published" in text, text.replace(folder, ""))


def test_pump_files(runner: TestRunner) -> None:
    """A CSV of five parts, the second with a NaN."""
    parts = np.arange(20.0, dtype=np.float32).reshape(5, 4)
    parts[1, 2] = np.nan
    with tempfile.TemporaryDirectory() as folder:
        stem = os.path.join(folder, "made")
        pd.DataFrame(np.column_stack([np.arange(4) / PUMP_FS_HZ, parts.T])).to_csv(stem + ".csv", index=False)
        _csv_to_npy(stem)
        stored = np.load(stem + ".npy")
        runner.check("CSV stored as (part, sample)",
                     stored.dtype == np.float32 and np.array_equal(stored, parts, equal_nan=True))
        for step, count, expected, lost in ((1, None, [0, 2, 3, 4], 1), (1, 3, [0, 2, 3], 1), (2, None, [0, 2, 4], 0)):
            read, dropped = pump_parts(stem, step, count)
            runner.check(f"parts, step {step}, count {count}", list(read) == [f"made part {i + 1}" for i in expected]
                         and np.array_equal(list(read.values()), parts[expected]) and dropped == lost,
                         f"{list(read)}, {dropped} dropped")


def test_constant_parts(runner: TestRunner) -> None:
    """A part that is constant over the 10 s that ``diagnose`` looks at is dropped like one with a NaN."""
    with tempfile.TemporaryDirectory() as folder:
        stem = os.path.join(folder, "made")
        np.save(stem + ".npy", np.array([[1, 1, 1, 5], [1, 1, 2, 2], [1, 2, 3, np.nan], [0, 0, 0, 0]], np.float32))
        with mock.patch.dict(globals(), PUMP_FS_HZ=0.3):  # 10 s are 3 samples
            read, dropped = pump_parts(stem)
        runner.check("constant parts are dropped and counted", list(read) == ["made part 2"] and dropped == 3,
                     f"{list(read)}, {dropped} dropped")

        os.makedirs(os.path.join(folder, "pump"))
        healthy = [machine(BASE, seed=seed) for seed in (1, 2, 3)]
        flat = np.zeros_like(healthy[0])
        for case, parts in (("healthy", [*healthy, flat]), ("tested", [machine(BASE), flat])):
            np.save(_pump_stem(folder, "made", case, 1) + ".npy", np.array(parts, dtype=np.float32))
        with mock.patch.dict(globals(), PUMP_FS_HZ=3000.0, PUMP_RPM={"made": 1800.0}):
            found, counts = _judge_pump(folder, PumpJob("made", ("healthy",), 1, "tested"))
        runner.check("one constant reference part does not stop the sensor",
                     [d and d.raised for d in found] == [(False,) * 6] and list(counts.values()) == [1, 1],
                     f"{[d and d.raised for d in found]}, dropped {list(counts.values())}")


def test_nothing_judged(runner: TestRunner) -> None:
    """The healthy halves of the pump criteria fail if a healthy case (3) or a sensor (7) has no judged part."""
    good = diagnose(machine(BASE), 3000.0, 1800.0, healthy={f"h{s}": machine(BASE, seed=s) for s in (1, 2, 3)})
    for test, name, last in (
            (test_pump_bearing, "3: healthy", lambda job: (job.motor, job.case) == PUMP_BEARING_HEALTHY[-1]),
            (test_pump_orders, "7: healthy", lambda job: job.channel == PUMP_SENSORS[-1])):
        for state, parts, chosen, expected in (("all parts judged", [good], last, True),
                                               ("only refused parts", [None], lambda job: True, False),
                                               ("only dropped parts", [], lambda job: True, False),
                                               ("the last one refused", [None], last, False),
                                               ("the last one dropped", [], last, False)):
            made, own = {}, TestRunner()

            def judged(_: str, jobs: Sequence[PumpJob]) -> dict[PumpJob, list[Diagnosis | None]]:
                made.update({job: parts if chosen(job) else [good] for job in jobs})
                return made
            with mock.patch.dict(globals(), judge_pump=judged), contextlib.redirect_stdout(io.StringIO()):
                test(own, "")
            result = [(ok, detail) for check, ok, detail in own.results if check.startswith(name)]
            runner.check(f"{name} criterion, {state}", [ok for ok, _ in result] == [expected], f"{result}")


def test_exit_code(runner: TestRunner) -> None:
    """Missing recordings must not look like a pass, and a failed self-check keeps the recordings closed."""
    def missing(*_: object) -> None:
        raise NotRun("made")

    for name, helper_ok, side_effect, expected, calls in (("everything ran", True, None, 0, 1),
                                                          ("recordings missing", True, missing, 1, 1),
                                                          ("self-check failed", False, None, 1, 0)):
        test = mock.Mock(__name__="made", side_effect=side_effect)
        with contextlib.redirect_stdout(io.StringIO()):
            code = run_suite("made", {"made": (test,)}, lambda made, ok=helper_ok: made.check("made", ok),
                             ["--cache-dir", tempfile.gettempdir()])
        runner.check(f"exit code, {name}", (code, test.call_count) == (expected, calls),
                     f"{code}, {test.call_count} data sets opened")


Tests = Mapping[str, tuple[Callable[[TestRunner, str], None], ...]]
TESTS: Tests = {
    "torino": (test_bearing_limit, test_torino), "zenodo": (test_rotor,), "pump": (test_pump_bearing, test_pump_orders),
    "brito": (test_brito,), "mafaulda": (test_mafaulda,)}


def run_suite(description: str, tests: Tests, helpers: Callable[[TestRunner], None],
              argv: list[str] | None = None) -> int:
    """Run ``helpers`` and the chosen data sets of ``tests``; return 0 only if all ran and every check passed."""
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--no-show", action="store_true", help="Accepted like in the other suites; no figures are made")
    parser.add_argument("--cache-dir", default=os.path.join(REPO_ROOT, "real_data_cache"), help="Folder with the data")
    parser.add_argument("--only", default=",".join(tests), help="Data sets, separated by commas (default: all)")
    args = parser.parse_args(argv)
    chosen = args.only.split(",")
    if unknown := set(chosen) - set(tests):
        parser.error(f"unknown data set {', '.join(sorted(unknown))}; known: {', '.join(tests)}")
    os.makedirs(args.cache_dir, exist_ok=True)

    runner, not_run = TestRunner(), []
    helpers(runner)
    if not all(ok for _, ok, _ in runner.results):
        chosen = []
        print("\n  STOPPED: a self-check failed, no recording is opened")
    for name in chosen:
        for test in tests[name]:
            try:
                test(runner, args.cache_dir)
            except NotRun as reason:
                not_run.append(f"  NOT RUN: {name}, {test.__name__}: {reason}")
                print(not_run[-1])
            except Exception as error:  # the other data sets still have to run
                traceback.print_exc()
                runner.check(f"{name}, {test.__name__}: runs to its end", False, f"{type(error).__name__}: {error}")
    passed = runner.summary()
    print("\n".join(not_run))
    return 0 if passed and not not_run else 1


if __name__ == "__main__":
    raise SystemExit(run_suite("Validate the diagnosis rules on published recordings", TESTS, test_helpers))
