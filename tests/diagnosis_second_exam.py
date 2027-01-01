"""
diagnosis_second_exam.py
─────────────────────────────────────────────────────────────────────────────
Regression check of ``dsp_core.diagnostic_rules`` on the published recordings of the second exam.

The exam was run once, on 2026-12-29 with the second rule; its result stands in docs/specs/diagnosis.md, "Yeni sınavın
sonuçları", and criterion 15 missed there.  Today's numbers of this file are no evidence, because the third rule was
chosen by looking at these records.

The criteria 14-19 and their pass marks ("Yeni sınavın ölçütleri") and this script were written before any of the judged
signals was analysed; only the mains line and the tachometer of nine healthy MaFaulDa records had been looked at.  The
pass marks have not been changed.
A rehearsal used a bearing with damage on both races, which is not judged here, and healthy MaFaulDa records of the
first exam.

Units: Hz, s, rpm, vibration in the unit of the source; amplitudes are only compared within one sensor.

DATA (keys of docs/references.bib; raw files are never committed)
----
- paderborn: [Lessmeier2016], one 6203 bearing per archive, 64 kHz, one accelerometer, measured speed, about 4 s.  The
  28 archives (4.7 GB) of doi:10.5281/zenodo.15845309 are put into <cache-dir>/paderborn/ by hand.  That page states
  CC BY 4.0, the original set of Paderborn University CC BY-NC 4.0.
- mafaulda: [MaFaulDa], the whole database (13 GB) as <cache-dir>/mafaulda_full.zip.

HOW THE RESULTS ARE COUNTED
---------------------------
- A race "Found" is one that ``names_race`` in diagnosis_validation.py accepts; the rules write Check there since the third
  exam.
- A record that cannot be read or is refused by the rules has no result.  It is printed and counts against every
  criterion: as a false alarm (14, 19), as not found (15, 17, 18) and as the wrong race Found (16).
- An archive that is missing or that tar cannot unpack says nothing about the rules: the data set is NOT RUN.  All
  Paderborn archives are unpacked once without keeping anything before the first record is judged.
- MaFaulDa: the healthy speeds are 1 % to 9 % apart, so ``diagnose(healthy=...)`` hardly reaches them.  Every record
  is measured at its own tachometer speed and judged by the same functions as in ``diagnose``, against the 6 healthy
  records of the nearest speeds.  No bearing is entered: BPFO and BPFI of this rig lie on 3x and 5x and would keep them
  open.  One channel with Check is enough; undecided means no Check and at least one channel with No verdict.

USAGE
-----
    python tests/diagnosis_second_exam.py [--cache-dir DIR] [--only paderborn,mafaulda]
"""

from __future__ import annotations

import contextlib
import hashlib
import io
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import zipfile
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from functools import partial
from typing import NamedTuple
from unittest import mock

import numpy as np
import pandas as pd
from scipy.io import loadmat, savemat

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from dsp_core.diagnostic_records import checked_records  # noqa: E402
from dsp_core.diagnostic_rules import (_ORDER_ROWS, Diagnosis, Finding, _judge_orders,  # noqa: E402
                                       _measure_healthy, _order_finding, diagnose)
from dsp_core.order_lines import ORDERS, Line, amplitude_spectrum, shaft_line  # noqa: E402
from tests.diagnosis_real_data_validation import (INNER, MAFAULDA_FS_HZ, MAFAULDA_HZ, ORDER_ROWS, OUTER,  # noqa: E402
                                                  NotRun, majority, run_suite, tachometer_hz, test_exit_code)
from tests.diagnosis_validation import BASE, machine, names_race, race_rates, raised  # noqa: E402
from tests.envelope_validation import TestRunner  # noqa: E402
from tests.real_data_validation import FloatArray, fetch_file  # noqa: E402

PADERBORN_URL = "https://zenodo.org/records/15845309"
PADERBORN_FS_HZ = 64000.0
PADERBORN_BEARING = {"n_balls": 8, "d_ball": 6.75, "d_pitch": 28.55, "contact_angle": 0.0}  # mm: 3.054x and 4.946x
PADERBORN_CONDITIONS = ("N15_M07_F10", "N09_M07_F10", "N15_M01_F10", "N15_M07_F04")  # speed, torque, radial force
PADERBORN_REPEATS = 20  # records of 4 s per condition
PADERBORN = {  # bearing: (damaged race, md5 published by Zenodo); KA08 of the paper is not there
    "K001": ("healthy", "af6dc58283d356cd438e7738a2d525b8"),
    "K002": ("healthy", "88631bc0081a6470846d18189d46381d"),
    "K003": ("healthy", "08b61792e1058dc47dd21071666bca2c"),
    "K004": ("healthy", "5b9fde1c6d754806539f9a890ee6bbdd"),
    "K005": ("healthy", "28d91412ad14583fbdfda958b64a8267"),
    "K006": ("healthy", "b36389294fc5a21539d9fcfacfa3604a"),
    "KA01": ("outer", "5627ec9320199078205db5325c1c2f84"),
    "KA03": ("outer", "0bba6927ac1732d23934a909af4c1fc6"),
    "KA04": ("outer", "f87503ed69a624ba6e1d9e573e6c09fb"),
    "KA05": ("outer", "22b6ffd9ff083f084918c34f6ddcc538"),
    "KA06": ("outer", "be58a820fee4851b2c16a97a88c282cb"),
    "KA07": ("outer", "185e3de688149ebabf20c51d80fd7dd8"),
    "KA09": ("outer", "de9392fdbf878171a429c2451d2696fd"),
    "KA15": ("outer", "db518f97ba5bcaedb09c648a317431e0"),
    "KA16": ("outer", "ef848f5621f9c10523c313131d1a4c21"),
    "KA22": ("outer", "7a16a5bc88d5fe1d83d169f88f0709e8"),
    "KA30": ("outer", "715c0cf7862a7ba83e7c6a6fb5c91a61"),
    "KI01": ("inner", "03429a4ab5e3768b7395d1654e55bead"),
    "KI03": ("inner", "26f0452f00ab698a4e657e27b7a249b3"),
    "KI04": ("inner", "a5a634fcdcb33a8501e7411d30441c6d"),
    "KI05": ("inner", "c777459ddc7a1d38df7155f09e0ce782"),
    "KI07": ("inner", "c26144f53ebcc34562bdc2e3a0ef1087"),
    "KI08": ("inner", "f546b3481ffdcd80f0d14a797db48deb"),
    "KI14": ("inner", "13603834975435ca10eb08de6d1840dc"),
    "KI16": ("inner", "db14eae04a213afd0d1ca99d3d850342"),
    "KI17": ("inner", "d1055fe5cc44948e5d3a39f2e0db9dbe"),
    "KI18": ("inner", "db5da511e9240dbc56ec1e850fd91699"),
    "KI21": ("inner", "911ce3e37a86d258818e3e93274752a2"),
}
TAR = shutil.which("bsdtar") or "tar"  # reads .rar; the tar of Windows is bsdtar too, 7z crashes on these archives

MAFAULDA_URL = "https://www02.smt.ufrj.br/~offshore/mfs/database/mafaulda/full.zip"
MAFAULDA_SAMPLES = 250000  # 4.9 s
MAFAULDA_REFERENCES = 6
MAX_TACH_ERROR = 0.02  # ``shaft_line`` searches 2 % around a speed: the one in the name would miss the 1x line
UNBALANCE = ("imbalance/20g", "imbalance/25g", "imbalance/30g", "imbalance/35g")
MISALIGNMENT = ("horizontal-misalignment/2.0mm", "vertical-misalignment/1.90mm")
REPORTED = ("imbalance/6g", "imbalance/10g", "imbalance/15g", "horizontal-misalignment/0.5mm",
            "horizontal-misalignment/1.0mm", "horizontal-misalignment/1.5mm", "vertical-misalignment/0.51mm",
            "vertical-misalignment/0.63mm", "vertical-misalignment/1.27mm", "vertical-misalignment/1.40mm",
            "vertical-misalignment/1.78mm")


def attempt(function: Callable[..., object], *args: object) -> object | None:
    """Return ``function(*args)``; ``None`` and a printed reason if it fails.  The last argument names the record."""
    try:
        return function(*args)
    except Exception as error:  # whatever is wrong with a record, it has no result and counts against the criteria
        print(f"    {args[-1]}: no result, {type(error).__name__}: {error}")
        return None


# ── Paderborn: criteria 14, 15 and 16 ───────────────────────────────────────


def judge_file(folder: str, member: str) -> Diagnosis:
    """Judge one extracted .mat file: channel ``vibration_1`` at the mean of the measured speed [rpm]."""
    name = os.path.splitext(os.path.basename(member))[0]
    record = loadmat(os.path.join(folder, member), squeeze_me=True, struct_as_record=False)[name]
    channels = {channel.Name: channel.Data for channel in record.Y}
    return diagnose(channels["vibration_1"], PADERBORN_FS_HZ, float(channels["speed"].mean()), PADERBORN_BEARING,
                    rpm_measured=True)


def archive_members(code: str) -> list[str]:
    """Return the names of the 80 records of a bearing: 20 of each condition."""
    return [f"{code}/{condition}_{code}_{i}.mat" for condition in PADERBORN_CONDITIONS
            for i in range(1, PADERBORN_REPEATS + 1)]


def unpack(options: Sequence[str], path: str) -> list[str]:
    """Unpack the 80 records of an archive and return their names; NotRun with the message of tar if one fails."""
    members = archive_members(os.path.splitext(os.path.basename(path))[0])
    # Only the expected names are unpacked, so nothing can land outside the folder.
    done = subprocess.run([TAR, "-xf", path, *options, *members], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                          text=True, check=False)
    if done.returncode:  # the md5 is right, so this is a fault of tar or the disk and says nothing about the rules
        raise NotRun(f"{path}: {TAR} ended with {done.returncode}: {done.stderr.strip()}")
    return members


def judge_archive(path: str) -> list[Diagnosis | None]:
    """Return the diagnoses of the 80 records of one bearing, in the order of ``archive_members``."""
    with tempfile.TemporaryDirectory() as folder:
        return [attempt(judge_file, folder, member) for member in unpack(["-C", folder], path)]


def bearing_line(code: str, records: Sequence[Diagnosis | None]) -> str:
    """Return the counts of one bearing: records judged and with each race Found, also by operating condition."""
    outer, inner = ([names_race(d, race) for d in records] for race in (OUTER, INNER))
    conditions = ", ".join(f"{condition} {sum(outer[i:i + PADERBORN_REPEATS])}/{sum(inner[i:i + PADERBORN_REPEATS])}"
                           for condition, i in zip(PADERBORN_CONDITIONS, range(0, len(records), PADERBORN_REPEATS)))
    with_line = [sum(found and d.speed_found for found, d in zip(race, records)) for race in (outer, inner)]
    return (f"{code} {PADERBORN[code][0]:7s} | {len(records) - records.count(None)} of {len(records)} judged | "
            f"Found outer {sum(outer)}, inner {sum(inner)} | outer/inner {conditions} | "
            f"with a 1× line outer {with_line[0]}, inner {with_line[1]}")


def count_paderborn(runner: TestRunner, found: Mapping[str, Sequence[Diagnosis | None]]) -> None:
    """Apply criteria 14-16 to the diagnoses of every bearing."""
    false: list[bool] = []
    right, wrong, damaged = [], [], []
    for code, records in found.items():
        truth = PADERBORN[code][0]
        outer, inner = ([names_race(d, race) for d in records] for race in (OUTER, INNER))
        if truth == "healthy":
            false += [d is None or o or i for d, o, i in zip(records, outer, inner)]
        else:
            damaged += records
            own, other = (outer, inner) if truth == "outer" else (inner, outer)
            right.append(majority(own))
            wrong.append(majority(d is None or o for d, o in zip(records, other)))
    lost = sum(records.count(None) for code, records in found.items() if PADERBORN[code][0] == "healthy")
    runner.check("14: healthy records with a race Found, at most 24", sum(false) <= 24,
                 f"{sum(false)} of {len(false)}, {lost} without a result")
    runner.check("15: damaged race Found in more than half of the records, at least 11 bearings", sum(right) >= 11,
                 f"{sum(right)} of {len(right)}, {damaged.count(None)} without a result")
    runner.check("16: other race Found in more than half of the records, at most 2 bearings", sum(wrong) <= 2,
                 f"{sum(wrong)} of {len(wrong)}, {damaged.count(None)} without a result")


def test_paderborn(runner: TestRunner, cache_dir: str) -> None:
    print("\nPaderborn: 28 bearings 6203, 80 records each")
    paths = {code: os.path.join(cache_dir, "paderborn", f"{code}.rar") for code in PADERBORN}
    if missing := [path for path in paths.values() if not os.path.exists(path)]:
        raise NotRun(f"{len(missing)} archives missing, first {missing[0]}; {PADERBORN_URL}")
    if "bsdtar" not in subprocess.run([TAR, "--version"], capture_output=True, text=True, check=False).stdout:
        raise NotRun(f"bsdtar is needed to read the .rar archives, {TAR} is another program")
    with ThreadPoolExecutor(2) as pool:  # nothing is downloaded: the files are there, only their md5 is compared
        list(pool.map(fetch_file, [PADERBORN_URL] * len(paths), paths.values(), [md5 for _, md5 in PADERBORN.values()]))
        list(pool.map(partial(unpack, ["-O"]), paths.values()))  # keeps nothing: all must be readable first
    found = {}
    with ProcessPoolExecutor(2) as pool:  # an extracted archive takes 700 MB on the disk
        for code, records in zip(paths, pool.map(judge_archive, paths.values())):
            found[code] = records
            print(f"    {bearing_line(code, records)}", flush=True)
    count_paderborn(runner, found)


# ── MaFaulDa: criteria 17, 18 and 19 ────────────────────────────────────────


class HealthyRecord(NamedTuple):
    """Tachometer speed [Hz] and, for each acceleration, the 1x line and the 1x-6x amplitudes of a healthy record."""

    hz: float
    channels: list[tuple[Line | None, list[float | None]]]


class Judged(NamedTuple):
    """Tachometer speed / file name - 1 and, for each acceleration, the results of the two order rows."""

    tach_error: float
    channels: list[tuple[str, ...]]


def exam_members(names: Sequence[str]) -> tuple[list[str], dict[str, list[str]]]:
    """Return the healthy records and the judged ones by folder; ValueError if the archive holds other numbers."""
    folders = {folder: [name for name in names if re.fullmatch(re.escape(folder) + r"/[\d.]+\.csv", name)]
               for folder in ("normal", *UNBALANCE, *MISALIGNMENT, *REPORTED)}
    healthy = folders["normal"]
    seen = {f"normal/{hz}.csv" for hz in MAFAULDA_HZ}
    folders["normal"] = [name for name in healthy if name not in seen]
    counts = [len(healthy), *(sum(len(folders[folder]) for folder in group)
                              for group in (UNBALANCE, MISALIGNMENT, ("normal",)))]
    if counts != [49, 188, 99, 18]:
        raise ValueError(f"49 healthy, 188 unbalanced, 99 misaligned and 18 unseen healthy records expected, "
                         f"got {counts}")
    return healthy, folders


def read_record(path: str, member: str) -> tuple[float, list[FloatArray]]:
    """Return tachometer speed [Hz] and the six accelerations; ValueError for signals that ``diagnose`` refuses."""
    with zipfile.ZipFile(path) as archive, archive.open(member) as handle:
        data = pd.read_csv(handle, header=None, usecols=range(7), dtype=np.float64, nrows=MAFAULDA_SAMPLES).to_numpy()
    if len(data) < MAFAULDA_SAMPLES:
        raise ValueError(f"{len(data)} of {MAFAULDA_SAMPLES} samples")
    hz = tachometer_hz(data[:, 0], MAFAULDA_FS_HZ)
    signals = {f"column {column}": data[:, column] for column in range(1, 7)}
    records = checked_records(signals.pop("column 1"), signals, MAFAULDA_FS_HZ, 60 * hz)
    return hz, [np.ascontiguousarray(x) for _, x in records]


def measure_healthy(path: str, member: str) -> HealthyRecord:
    """Measure the 1x line and 1x-6x of a healthy record at its own speed."""
    hz, channels = read_record(path, member)
    return HealthyRecord(hz, [_measure_healthy(x, MAFAULDA_FS_HZ, hz, hz) for x in channels])


def nearest(healthy: Mapping[str, HealthyRecord], hz: float, left_out: str) -> list[str]:
    """Return the ``MAFAULDA_REFERENCES`` records with the speeds nearest to ``hz``, without ``left_out``."""
    others = [name for name in healthy if name != left_out]
    return sorted(others, key=lambda name: abs(healthy[name].hz - hz))[:MAFAULDA_REFERENCES]


def judge_channel(x: FloatArray, hz: float,
                  healthy: Mapping[str, tuple[Line | None, list[float | None]]]) -> tuple[str, ...]:
    """Return the results of the order rows as ``_compare_orders`` and ``diagnose`` find them, 1x searched at ``hz``."""
    freqs, spectrum = amplitude_spectrum(x, MAFAULDA_FS_HZ)
    line = shaft_line(freqs, spectrum, hz)
    orders = _judge_orders(freqs, spectrum, line, line.hz if line else hz, healthy, MAFAULDA_FS_HZ / x.size,
                           [[] for _ in ORDERS], 1.0, "")
    return tuple(_order_finding(row, orders.raised, orders.texts, ()).result for row in _ORDER_ROWS)


def judge_record(path: str, healthy: Mapping[str, HealthyRecord], member: str) -> Judged:
    """Judge the six accelerations of one record against the healthy records of the nearest speeds."""
    hz, channels = read_record(path, member)
    references = nearest(healthy, hz, member)
    named_hz = float(os.path.splitext(os.path.basename(member))[0])
    if abs(hz / named_hz - 1) > MAX_TACH_ERROR:
        print(f"    {member}: tachometer {hz:.2f} Hz, file name {named_hz:g} Hz")
    return Judged(hz / named_hz - 1, [judge_channel(x, hz, {name: healthy[name].channels[i] for name in references})
                                      for i, x in enumerate(channels)])


def count_row(records: Sequence[Judged | None], row: int) -> tuple[int, int]:
    """Return how many records have Check in a channel, and how many of the others No verdict in one."""
    results = [{channel[row] for channel in record.channels} for record in records if record]
    return sum("Check" in r for r in results), sum("No verdict" in r and "Check" not in r for r in results)


def folder_line(folder: str, records: Sequence[Judged | None]) -> str:
    """Return the counts of one folder and the largest distance between tachometer and file name."""
    rows = " | ".join("{}: Check {}, undecided {}".format(row, *count_row(records, i))
                      for i, row in enumerate(ORDER_ROWS))
    error = max((abs(record.tach_error) for record in records if record), default=0.0)
    return (f"{folder:30s} {len(records)} records, {len(records) - records.count(None)} judged | {rows} | "
            f"tachometer up to {100 * error:.1f} % off the file name")


def judge_folders(path: str, healthy: Sequence[str],
                  folders: Mapping[str, Sequence[str]]) -> dict[str, list[Judged | None]]:
    """Judge the members of ``folders`` against the ``healthy`` members; prints a line for each folder."""
    found = {}
    with ProcessPoolExecutor(3) as pool:
        measured = pool.map(partial(attempt, measure_healthy, path), healthy)
        references = {name: record for name, record in zip(healthy, measured) if record}
        print(f"  {len(references)} of {len(healthy)} healthy records serve as references")
        judged = pool.map(partial(attempt, judge_record, path, references), [m for ms in folders.values() for m in ms])
        for folder, members in folders.items():
            found[folder] = [next(judged) for _ in members]
            print(f"    {folder_line(folder, found[folder])}", flush=True)
    return found


def count_mafaulda(runner: TestRunner, found: Mapping[str, Sequence[Judged | None]]) -> None:
    """Apply criteria 17-19 to the records of every folder."""
    for name, folders, row, mark in (("17: 20-35 g", UNBALANCE, 0, 151),
                                     ("18: 2.0 mm and 1.90 mm", MISALIGNMENT, 1, 50)):
        records = [record for folder in folders for record in found[folder]]
        hits, open_ = count_row(records, row)
        runner.check(f"{name}, records with {ORDER_ROWS[row]} Check, at least {mark}", hits >= mark,
                     f"{hits} of {len(records)}, {open_} undecided, {records.count(None)} without a result")
    healthy = found["normal"]
    for row, fault in enumerate(ORDER_ROWS):
        false, open_ = count_row(healthy, row)
        lost = healthy.count(None)
        runner.check(f"19: healthy records with {fault} Check or without a result, at most 2", false + lost <= 2,
                     f"{false} of {len(healthy)}, {open_} undecided, {lost} without a result")


def test_mafaulda(runner: TestRunner, cache_dir: str) -> None:
    print("\nMaFaulDa: unbalance, misalignment and 18 healthy records, one of six accelerations is enough")
    path = os.path.join(cache_dir, "mafaulda_full.zip")
    if not os.path.exists(path):
        raise NotRun(f"{path} missing; {MAFAULDA_URL}")
    with zipfile.ZipFile(path) as archive:
        healthy, folders = exam_members(archive.namelist())
    count_mafaulda(runner, judge_folders(path, healthy, folders))


# ── The script itself on made data ──────────────────────────────────────────


def test_helpers(runner: TestRunner) -> None:
    """Counting, reading and judging with known answers; needs none of the recordings."""
    print("\nThe exam itself on made data")
    for test in (test_paderborn_counts, test_made_archive, test_archive_checks, test_members, test_nearest,
                 test_mafaulda_counts, test_same_as_diagnose, test_made_zip, test_exit_code):
        test(runner)


def quiet(function: Callable[..., object], *args: object) -> tuple[object, str]:
    """Return the result of ``function`` or the error it raises, and what it printed."""
    with contextlib.redirect_stdout(io.StringIO()) as printed:
        try:
            result = function(*args)
        except Exception as error:
            result = error
    return result, printed.getvalue()


def made_race(outer: str = "No verdict", inner: str = "No verdict", speed_found: bool = True) -> Diagnosis:
    """Return a diagnosis that holds only the two races; "Found" is the one with the higher score (``names_race``)."""
    rows = {"Found": ("Check", ""), "Check": ("Check", "Also: the other defect (higher score)"), "No verdict": ("No verdict", "")}
    return Diagnosis((Finding(OUTER, *rows[outer]), Finding(INNER, *rows[inner])), 1500.0, speed_found, (), (), None, ())


def test_paderborn_counts(runner: TestRunner) -> None:
    """Both sides of each pass mark of 14, 15 and 16, and records without a result."""
    none, outer, inner = made_race(), made_race(outer="Found"), made_race(inner="Found", outer="Check")
    both = made_race("Found", "Found")
    healthy, damaged = ([code for code, (truth, _) in PADERBORN.items() if (truth == "healthy") == want]
                        for want in (True, False))
    own = {code: outer if truth == "outer" else inner for code, (truth, _) in PADERBORN.items()}
    other = {code: inner if truth == "outer" else outer for code, (truth, _) in PADERBORN.items()}
    # [Lessmeier2016] gives 123.3 Hz for BPFI at 25 Hz.  0.5 %: well below the 1.5 % slip that the score allows.
    runner.check("BPFI of the bearing", abs(race_rates(PADERBORN_BEARING)[1] / (123.3 / 25) - 1) < 0.005)
    runner.check("6 healthy, 11 outer and 11 inner bearings", [sum(t == truth for t, _ in PADERBORN.values())
                 for truth in ("healthy", "outer", "inner")] == [6, 11, 11])

    def spread(n: int, sign: Diagnosis | None) -> dict[str, list[Diagnosis | None]]:
        """Give ``n`` of the 480 healthy records ``sign``."""
        records = [sign] * n + [none] * (480 - n)
        return {code: records[80 * i:80 * (i + 1)] for i, code in enumerate(healthy)}

    def bearings(n: int, signs: Mapping[str, Diagnosis | None], hits: int) -> dict[str, list[Diagnosis | None]]:
        """Give ``hits`` of the 80 records of the first ``n`` damaged bearings their sign."""
        return {code: [signs[code]] * hits + [none] * (80 - hits) for code in damaged[:n]}

    refused = dict.fromkeys(damaged)
    cases = [  # name, records that differ from "nothing found", criterion, passes, count
        ("24 healthy records with Found", spread(24, outer), "14", True, "24 of 480, 0 without a result"),
        ("25 healthy records with Found", spread(25, inner), "14", False, "25 of 480, 0 without a result"),
        ("both races of one record count once", spread(24, both), "14", True, "24 of 480, 0 without a result"),
        ("25 healthy records without a result", spread(25, None), "14", False, "25 of 480, 25 without a result"),
        ("only healthy records are counted", bearings(22, refused, 80), "14", True, "0 of 480, 0 without a result"),
        ("11 bearings with 41 records", bearings(11, own, 41), "15", True, "11 of 22, 0 without a result"),
        ("11 bearings with 40 records", bearings(11, own, 40), "15", False, "0 of 22, 0 without a result"),
        ("10 bearings with 41 records", bearings(10, own, 41), "15", False, "10 of 22, 0 without a result"),
        ("the wrong race is not a hit", bearings(22, other, 80), "15", False, "0 of 22, 0 without a result"),
        ("no result is not a hit", bearings(22, refused, 80), "15", False, "0 of 22, 1760 without a result"),
        ("wrong race in 2 bearings", bearings(2, other, 41), "16", True, "2 of 22, 0 without a result"),
        ("wrong race in 3 bearings", bearings(3, other, 41), "16", False, "3 of 22, 0 without a result"),
        ("wrong race in 40 records", bearings(3, other, 40), "16", True, "0 of 22, 0 without a result"),
        ("the right race is no false alarm", bearings(22, own, 80), "16", True, "0 of 22, 0 without a result"),
        ("no result is the wrong race", bearings(3, refused, 41), "16", False, "3 of 22, 123 without a result")]
    for name, records, criterion, expected, count in cases:
        made = TestRunner()
        quiet(count_paderborn, made, dict.fromkeys(PADERBORN, [none] * 80) | records)
        result = [(ok, detail) for check, ok, detail in made.results if check.startswith(f"{criterion}:")]
        runner.check(f"{criterion}, {name}", len(made.results) == 3 and result == [(expected, count)], f"{result}")
    records = [outer] * 21 + [None] * 2 + [none] * 57
    records[20] = made_race("Found", speed_found=False)
    line = bearing_line("KA01", records)
    runner.check("line of a bearing", line == "KA01 outer   | 78 of 80 judged | Found outer 21, inner 0 | "
                 "outer/inner N15_M07_F10 20/0, N09_M07_F10 1/0, N15_M01_F10 0/0, N15_M07_F04 0/0 | "
                 "with a 1× line outer 20, inner 0", line)


def save_record(folder: str, name: str, x: FloatArray, rpm: float, key: str | None = None) -> str:
    """Write a .mat file of the published layout with the speed beside other channels; return its path."""
    channels = np.zeros(3, dtype=[("Name", object), ("Data", object)])
    # The mean of the speed counts, not its first value.
    for i, channel in enumerate((("force", x[:5] + 1e3), ("vibration_1", x), ("speed", rpm + np.array([-3.0, 0, 3])))):
        channels[i] = channel
    path = os.path.join(folder, f"{name}.mat")
    savemat(path, {key or name: {"Y": channels}})
    return path


def fill_archive(folder: str, code: str) -> None:
    """Write the 80 records of a bearing as empty files, which cannot be loaded."""
    os.mkdir(os.path.join(folder, code))
    for name in archive_members(code):
        open(os.path.join(folder, name), "wb").close()


def pack(folder: str, code: str) -> str:
    """Pack the records of a bearing and a file that tar refuses to extract; return the path of the archive."""
    path = os.path.join(folder, f"{code}.rar")
    with tarfile.open(path, "w") as archive:
        archive.add(os.path.join(folder, code), code)
        archive.addfile(tarfile.TarInfo("../outside.mat"))
    return path


def test_made_archive(runner: TestRunner) -> None:
    """80 records, three of them good: noise that swells at BPFO or BPFI, 1 % slip, without a 1x line."""
    t, rng = np.arange(round(4 * PADERBORN_FS_HZ)) / PADERBORN_FS_HZ, np.random.default_rng(0)
    signals = {f"{race} at {rpm}": rng.standard_normal(t.size)
               * (1 + sum(0.6 * np.cos(2 * np.pi * k * 0.99 * order * rpm / 60 * t) for k in (1, 2, 3)))
               for rpm in (1500.0, 900.0)
               for race, order in zip(("outer", "inner"), race_rates(PADERBORN_BEARING))}
    with tempfile.TemporaryDirectory() as folder:
        fill_archive(folder, "KX01")
        save_record(folder, "KX01/N15_M07_F10_KX01_1", signals["outer at 1500.0"], 1500.0, "N15_M07_F10_KX01_1")
        save_record(folder, "KX01/N15_M07_F10_KX01_2", signals["inner at 1500.0"], 1500.0, "N15_M07_F10_KX01_2")
        save_record(folder, "KX01/N09_M07_F10_KX01_20", signals["outer at 900.0"], 900.0, "N09_M07_F10_KX01_20")
        save_record(folder, "KX01/N15_M07_F04_KX01_1", signals["outer at 1500.0"], 1500.0, "N15_M07_F04_KX01_2")
        with open(os.path.join(folder, "KX01", "N15_M07_F04_KX01_3.mat"), "wb") as handle:
            handle.write(b"no MATLAB file")
        save_record(folder, "KX01/N15_M07_F04_KX01_4", signals["outer at 1500.0"][:1000], 1500.0, "N15_M07_F04_KX01_4")
        path = pack(folder, "KX01")
        records, printed = quiet(judge_archive, path)
        os.truncate(path, os.path.getsize(path) // 2)
        damaged, _ = quiet(judge_archive, path)
        os.remove(os.path.join(folder, "KX01", "N15_M07_F04_KX01_20.mat"))
        missing, _ = quiet(judge_archive, pack(folder, "KX01"))
    for name, result in (("damaged", damaged), ("without a record", missing)):
        runner.check(f"archive {name}: raises the message of tar, no record is judged", type(result) is NotRun
                     and re.search(r"KX01\.rar: .*tar: ", str(result)) is not None, f"{result}".replace(folder, ""))
    if isinstance(records, NotRun):
        return
    found = {i: (names_race(d, OUTER), names_race(d, INNER)) for i, d in enumerate(records) if d}
    runner.check("archive: the good records, each at its place", len(records) == 80
                 and found == {0: (True, False), 1: (False, True), 39: (True, False)}, f"{found}")
    runner.check("archive: speed from the file, not from a 1× line", not any(d.speed_found for d in records if d)
                 and [round(d.rpm, 6) for d in records if d] == [1500.0, 1500.0, 900.0])
    lines = {number: next((line for line in printed.splitlines()
                           if f"N15_M07_F04_KX01_{number}.mat: no result" in line), "") for number in (1, 3, 4, 5)}
    runner.check("archive: each lost record is printed with its reason", printed.count("no result") == 77
                 and all(word in lines[n] for n, word in ((1, "KeyError"), (4, "revolutions"), (5, "MatReadError")))
                 and bool(lines[3]), f"{list(lines.values())}")


def test_archive_checks(runner: TestRunner) -> None:
    """Whatever is wrong with an archive or with tar stops the exam before a record is judged."""
    judged: list[str] = []

    def judge(path: str) -> list[Diagnosis]:
        judged.append(path)
        return [made_race()] * 80

    with tempfile.TemporaryDirectory() as folder:
        contents = {}
        for code in ("KX01", "KX02"):
            fill_archive(folder, code)
            with open(pack(folder, code), "rb") as handle:
                contents[code] = handle.read()
        paths = [os.path.join(folder, "paderborn", f"{code}.rar") for code in contents]
        os.mkdir(os.path.dirname(paths[0]))
        good, cut = contents["KX02"], contents["KX02"][:5000]
        for name, second, md5_of, tar, expected, words in (
                ("second missing", None, good, TAR, NotRun, ("KX02.rar", PADERBORN_URL)),
                ("second with another md5", cut, good, TAR, OSError, ("KX02.rar", "md5")),
                ("second damaged", cut, cut, TAR, NotRun, ("KX02.rar: ", "tar: ")),
                ("no bsdtar", good, good, sys.executable, NotRun, ("bsdtar",)),
                ("both good", good, good, TAR, type(None), ())):
            for path, content in zip(paths, (contents["KX01"], second)):
                if content:
                    with open(path, "wb") as handle:
                        handle.write(content)
            bearings = {"KX01": ("outer", hashlib.md5(contents["KX01"]).hexdigest()),
                        "KX02": ("inner", hashlib.md5(md5_of).hexdigest())}
            judged.clear()
            with mock.patch.dict(globals(), PADERBORN=bearings, TAR=tar, judge_archive=judge,
                                 ProcessPoolExecutor=ThreadPoolExecutor):
                result, _ = quiet(test_paderborn, TestRunner(), folder)
            runner.check(f"archives, {name}: {expected.__name__}", type(result) is expected
                         and all(word in str(result) for word in words)
                         and sorted(judged) == (paths if result is None else []), f"{result}".replace(folder, ""))
    result, _ = quiet(test_mafaulda, TestRunner(), tempfile.gettempdir())
    runner.check("no MaFaulDa archive", type(result) is NotRun and MAFAULDA_URL in str(result), f"{result}")


def made_names() -> list[str]:
    """Return member names with the numbers of records of the published archive, and some that are not judged."""
    unseen = [f"{10 + i / 2}" for i in range(18)]
    counts = {"imbalance/20g": 49, "imbalance/25g": 47, "imbalance/30g": 47, "imbalance/35g": 45, "imbalance/6g": 49,
              "horizontal-misalignment/2.0mm": 49, "vertical-misalignment/1.90mm": 50, "overhang/ball_fault/20g": 25}
    return (["normal/", "imbalance/20g/", "imbalance/20g/notes.txt"]
            + [f"normal/{hz}.csv" for hz in (*MAFAULDA_HZ, *unseen)]
            + [f"{folder}/{10 + i / 4}.csv" for folder, n in counts.items() for i in range(n)])


def test_members(runner: TestRunner) -> None:
    """The folders of the exam hold 188, 99 and 18 records of 49 healthy ones; any other number stops it."""
    names = made_names()
    healthy, folders = exam_members(names)
    runner.check("49 healthy records are references", len(healthy) == 49, f"{len(healthy)}")
    seen = {f"normal/{hz}.csv" for hz in MAFAULDA_HZ}
    runner.check("only the 18 unseen ones are judged",
                 len(folders["normal"]) == 18 and not seen & set(folders["normal"]))
    runner.check("folders in the order of the criteria", len(folders["imbalance/6g"]) == 49
                 and list(folders) == ["normal", *UNBALANCE, *MISALIGNMENT, *REPORTED])
    for lost in ("normal/10.5.csv", f"normal/{MAFAULDA_HZ[0]}.csv", "imbalance/35g/10.0.csv",
                 "vertical-misalignment/1.90mm/10.0.csv"):
        result, _ = quiet(exam_members, [name for name in names if name != lost])
        runner.check(f"{lost} missing stops the exam", isinstance(result, ValueError), f"{result}")


def test_nearest(runner: TestRunner) -> None:
    speeds = {f"{hz}": HealthyRecord(hz, []) for hz in (20.0, 21.0, 22.5, 23.0, 24.0, 25.0, 26.0, 27.0, 40.0)}
    for hz, left_out, expected in ((24.1, "", ["24.0", "25.0", "23.0", "22.5", "26.0", "27.0"]),
                                   (24.0, "24.0", ["23.0", "25.0", "22.5", "26.0", "21.0", "27.0"]),
                                   (60.0, "40.0", ["27.0", "26.0", "25.0", "24.0", "23.0", "22.5"])):
        found = nearest(speeds, hz, left_out)
        runner.check(f"6 nearest speeds to {hz} Hz, without {left_out or 'none'}", found == expected, f"{found}")


def test_mafaulda_counts(runner: TestRunner) -> None:
    """Both sides of each pass mark of 17, 18 and 19, and records without a result."""
    quiet_channel, open_channel = ("No sign", "No sign"), ("No verdict", "No verdict")
    first, higher = ("Check", "No sign"), ("No sign", "Check")

    def record(*channels: tuple[str, str]) -> Judged:
        return Judged(0.0, [*channels, *[quiet_channel] * (6 - len(channels))])

    silent = record()
    sizes = dict(zip((*UNBALANCE, *MISALIGNMENT, "normal"), (49, 47, 47, 45, 49, 50, 18)))

    def spread(folders: Sequence[str], n: int, sign: Judged | None) -> dict[str, list[Judged | None]]:
        """Give the first ``n`` records of ``folders`` the result ``sign``."""
        found = {}
        for folder in folders:
            hits = min(n, sizes[folder])
            found[folder], n = [sign] * hits + [silent] * (sizes[folder] - hits), n - hits
        return found

    two = {"normal": [record(first), record(higher)] * 2 + [silent] * 14}
    cases = [  # name, records that differ from "No sign", criterion, passes, start of the count
        ("151 of 188", spread(UNBALANCE, 151, record(quiet_channel, first)), "17", [True], "151 of 188"),
        ("150 of 188", spread(UNBALANCE, 150, record(first, first)), "17", [False], "150 of 188"),
        ("only the other row", spread(UNBALANCE, 188, record(higher)), "17", [False], "0 of 188"),
        ("no result is not a hit", spread(UNBALANCE, 188, None), "17", [False],
         "0 of 188, 0 undecided, 188 without a result"),
        ("50 of 99", spread(MISALIGNMENT, 50, record(higher)), "18", [True], "50 of 99"),
        ("49 of 99", spread(MISALIGNMENT, 49, record(higher)), "18", [False], "49 of 99"),
        ("only the other row", spread(MISALIGNMENT, 99, record(first)), "18", [False], "0 of 99"),
        ("undecided", spread(MISALIGNMENT, 99, record(open_channel)), "18", [False], "0 of 99, 99 undecided"),
        ("a Check beside an open channel is decided", spread(MISALIGNMENT, 99, record(open_channel, higher)), "18",
         [True], "99 of 99, 0 undecided"),
        ("2 of 18 in each row", two, "19", [True, True], "2 of 18"),
        ("3 of 18 in the first row", spread(["normal"], 3, record(first)), "19", [False, True], ""),
        ("3 of 18 in the second row", spread(["normal"], 3, record(higher)), "19", [True, False], ""),
        ("3 of 18 without a result", spread(["normal"], 3, None), "19", [False, False],
         "0 of 18, 0 undecided, 3 without")]
    for name, records, criterion, expected, count in cases:
        made = TestRunner()
        silence = {folder: [silent] * n for folder, n in sizes.items()}
        quiet(count_mafaulda, made, silence | records)
        result = [(ok, detail) for check, ok, detail in made.results if check.startswith(f"{criterion}:")]
        runner.check(f"{criterion}, {name}", len(made.results) == 4 and [ok for ok, _ in result] == expected
                     and all(detail.startswith(count) for _, detail in result), f"{result}")

    slow = record(open_channel, higher)._replace(tach_error=-0.02)
    line = folder_line("imbalance/20g", [record(first), record(open_channel), None, slow])
    runner.check("line of a folder", line == "imbalance/20g                  4 records, 3 judged | "
                 "1× vibration: Check 1, undecided 2 | 2×-6× vibration: Check 1, undecided 1 | "
                 "tachometer up to 2.0 % off the file name", line)


def test_same_as_diagnose(runner: TestRunner) -> None:
    """At one speed, entered 1 % too high, the order rows are the ones of ``diagnose``."""
    fs, hz = 3000.0, 30.3
    alike = [machine(BASE, seed=s) for s in (1, 2, 3)]
    cases = {"3 times the 1×": (machine(raised(3.0, 1)), alike), "3 times the 2×": (machine(raised(3.0, 2)), alike),
             "no rise": (machine(BASE), alike), "a stronger line at 2.018×": (machine({**BASE, 2.018: 5.0}), alike),
             "no 1×": (machine({2: 0.5, 3: 0.3}), alike),
             "a healthy record without 1×": (machine(BASE), [*alike[1:], machine({2: 0.5, 3: 0.3}, seed=1)])}
    with mock.patch.dict(globals(), MAFAULDA_FS_HZ=fs):
        for name, (x, records) in cases.items():
            healthy = {f"h{i}": record for i, record in enumerate(records)}
            whole = diagnose(x, fs, 60 * hz, healthy=healthy)
            expected = tuple(next(f.result for f in whole.findings if f.fault == row) for row in ORDER_ROWS)
            rows = judge_channel(x, hz, {k: _measure_healthy(h, fs, hz, hz) for k, h in healthy.items()})
            runner.check(f"same rows as diagnose, {name}", rows == expected, f"{rows}")


def made_csv(hz: float, seed: int, faulty: Sequence[int] = (), order: int = 1, dead: int | None = None) -> str:
    """
    Return a record in the published layout: tachometer, six accelerations of different size, microphone.

    The columns ``faulty`` have 3 times the usual amplitude at ``order``; the column ``dead`` is constant.
    """
    t = np.arange(MAFAULDA_SAMPLES) / MAFAULDA_FS_HZ
    pulses = np.where(np.cos(2 * np.pi * hz * t + 1.0) > 0.9, 4.5, -0.6)
    revolutions = hz * MAFAULDA_SAMPLES / MAFAULDA_FS_HZ
    columns = [pulses, *(10 ** column * machine(raised(3.0, order) if column in faulty else BASE, revolutions, hz,
                                                MAFAULDA_FS_HZ, seed=10 * seed + column) for column in range(1, 7)),
               pulses]
    if dead is not None:
        columns[dead] = np.ones(t.size)
    return pd.DataFrame(np.column_stack(columns)).to_csv(header=False, index=False)


def test_made_zip(runner: TestRunner) -> None:
    """Records at 3 kHz: healthy ones 1 Hz apart, the last with 3 times the 1x; two with a fault in one channel."""
    all_channels = range(1, 7)
    with (tempfile.TemporaryDirectory() as folder,
          mock.patch.dict(globals(), MAFAULDA_FS_HZ=3000.0, MAFAULDA_SAMPLES=15000,
                          ProcessPoolExecutor=ThreadPoolExecutor)):
        healthy = {f"normal/{hz}.csv": made_csv(hz, i, all_channels if hz == 34 else ())
                   for i, hz in enumerate(range(27, 35))}
        good = made_csv(28.4, 21)
        tested = {"imbalance/20g": {"28.4": made_csv(28.4, 20, [4]), "34": good},  # its name leads to the raised one
                  "vertical-misalignment/1.90mm": {"28.4": made_csv(28.4, 22, [6], order=2), "28.9": good,
                                                   "29.1": good},
                  "imbalance/35g": {"1": good[:good.index("\n", len(good) // 2)], "2": "a,b,c\n" * MAFAULDA_SAMPLES,
                                    "3": made_csv(28.4, 23, all_channels, dead=3), "4": made_csv(28.4, 24, dead=0)},
                  "normal": {"34": healthy["normal/34.csv"]}}
        members = healthy | {f"{name}/{hz}.csv": text for name, records in tested.items()
                             for hz, text in records.items()}
        path = os.path.join(folder, "made.zip")
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
            for name, text in members.items():
                archive.writestr(name, text)
        folders = {name: [f"{name}/{hz}.csv" for hz in (*records, "missing")] for name, records in tested.items()}
        found, printed = quiet(judge_folders, path, [*healthy, "normal/99.csv"], folders)
    if not isinstance(found, dict):
        runner.check("made zip is judged", False, f"{found!r}")
        return
    none, first, higher = ("No sign", "No sign"), ("Check", "No sign"), ("No sign", "Check")
    unbalance, equal, missing = found["imbalance/20g"]
    runner.check("zip: 3 times the 1× in one channel", unbalance.channels == [none] * 3 + [first] + [none] * 2,
                 f"{unbalance.channels}")
    runner.check("zip: no rise, no sign", equal.channels == [none] * 6, f"{equal.channels}")
    # 0.0005: one sample at either end of 141 turns of 106 samples is 1.3e-4.
    runner.check("zip: speed from the tachometer, not the file name", abs(equal.tach_error - (28.4 / 34 - 1)) < 5e-4,
                 f"{equal.tach_error:.4f}")
    runner.check("zip: 3 times the 2× in the last channel", found["vertical-misalignment/1.90mm"][0].channels
                 == [none] * 5 + [higher])
    runner.check("zip: a healthy record is not its own reference", found["normal"][0].channels == [first] * 6,
                 f"{found['normal'][0].channels}")
    runner.check("zip: a missing, cut, garbled, partly dead or speedless record has no result",
                 missing is None and found["imbalance/35g"] == [None] * 5)
    # Only these two are more than 2 % off: 28.4 / 34 and 28.4 / 29.1; 28.4 / 28.9 is not.
    far = sorted(re.findall(r"(\S+): tachometer (\S+) Hz, file name (\S+) Hz", printed))
    runner.check("zip: a tachometer far from the file name is printed", far == [
                 ("imbalance/20g/34.csv", "28.40", "34"), ("vertical-misalignment/1.90mm/29.1.csv", "28.40", "29.1")],
                 f"{far}")
    runner.check("zip: each of them is printed", all(f"imbalance/35g/{name}.csv: no result" in printed
                 for name in ("1", "2", "3", "4", "missing")) and "8 of 9 healthy records" in printed)


TESTS = {"paderborn": (test_paderborn,), "mafaulda": (test_mafaulda,)}

if __name__ == "__main__":
    raise SystemExit(run_suite("Diagnosis rules on the recordings of the second exam", TESTS, test_helpers))
