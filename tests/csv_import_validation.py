"""
csv_import_validation.py
─────────────────────────────────────────────────────────────────────────────
CSV files must arrive sample for sample, or with an error: never shortened or
shifted without a word.  The expected values are the ones written to the file.

USAGE
-----
    python tests/csv_import_validation.py --no-show
"""

from __future__ import annotations

import argparse
import itertools
import os
import sys
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

import Son_wth_logo_alphav1 as trdsp  # noqa: E402
from tests.envelope_validation import TestRunner  # noqa: E402


def load(path: str) -> dict[str, list[float]]:
    """Read every channel the way the program does: names first, then one channel at a time."""
    names = trdsp.read_source_signal_names(path, "csv", "CSV Data")
    return {name: trdsp.read_signal_from_source(path, "csv", "CSV Data", name).tolist() for name in names}


class Files:
    def __init__(self, folder: str):
        self.path = os.path.join(folder, "record.csv")

    def load(self, text: str) -> dict[str, list[float]]:
        with open(self.path, "w", encoding="utf-8", newline="") as handle:
            handle.write(text)
        return load(self.path)

    def error(self, text: str) -> str:
        try:
            return f"no error, read {self.load(text)}"
        except RuntimeError as exc:
            return f"RuntimeError: {exc}"


def test_one_column_without_header(runner: TestRunner, files: Files):
    """Form of the cracked-shaft records (doi:10.1038/s41597-026-07767-2): one value per line, no header."""
    rng = np.random.default_rng(1)
    # First lines of measured records; each made the old separator guess pick a digit of the number.
    for first in (0.065934, 0.344322, -0.271062, 0.026862, 0.10989, -0.515263, 0.168498, -0.13431, 0.119658):
        values = [first, *np.round(rng.normal(0.0, 0.1, 500), 6).tolist()]
        got = files.load("".join(f"{v}\n" for v in values))
        runner.check(f"One column starting with {first}", got == {"Column 1": values},
                     f"{ {k: len(v) for k, v in got.items()} } of {len(values)} samples")


def test_every_layout(runner: TestRunner, files: Files):
    """Separator, header, line-end separator, decimal comma and line ending in every combination."""
    table = np.round(np.random.default_rng(2).normal(0.0, 5.0, (20, 3)), 4)
    bad, count = [], 0
    for sep, header, trailing, comma, eol in itertools.product(
            (";", "\t", ",", "|", "  "), (True, False), (True, False), (False, True), ("\n", "\r\n")):
        if comma and sep == ",":
            continue  # such a file cannot be told apart from one with twice the columns
        rows = [sep.join(map(str, row)) + sep * trailing for row in table]
        if comma:
            rows = [row.replace(".", ",") for row in rows]
        names = ["Time", "Ch1", "Ch2"] if header else ["Column 1", "Column 2", "Column 3"]
        text = eol.join(([sep.join(names)] if header else []) + rows) + eol
        count += 1
        if files.load(text) != dict(zip(names, table.T.tolist())):
            bad.append((sep, header, trailing, comma, eol))
    runner.check(f"{count} layouts are read exactly", not bad, str(bad))


def test_headers(runner: TestRunner, files: Files):
    cases = {
        "separator inside a single name": ("Acc, vertical\n0.5\n0.7\n", {"Acc, vertical": [0.5, 0.7]}),
        "quoted separator inside a name": ('"Acc, vertical";b\n0.5;1\n', {"Acc, vertical": [0.5], "b": [1]}),
        "space inside names": ("Ch 1,Ch 2\n0.5,1\n", {"Ch 1": [0.5], "Ch 2": [1]}),
        "one name with a space": ("Shaft speed\n0.5\n", {"Shaft speed": [0.5]}),
        "one name, decimal comma": ("Acc\n0,065934\n-1,5\n", {"Acc": [0.065934, -1.5]}),
        "numbered channels": ("Time,1,2\n0,5,6\n", {"Time": [0], "1": [5], "2": [6]}),
        "unnamed first column": (",0,1\n0,5.5,6.5\n", {"Unnamed: 0": [0], "0": [5.5], "1": [6.5]}),
        "byte order mark": ("\ufeffa;b\n1;2\n", {"a": [1], "b": [2]}),
        "byte order mark, no header": ("\ufeff1.5;2\n3;4\n", {"Column 1": [1.5, 3], "Column 2": [2, 4]}),
        "blank lines first": ("\n\n1.5;2\n3;4\n", {"Column 1": [1.5, 3], "Column 2": [2, 4]}),
        "header only": ("a,b\n", {"a": [], "b": []}),
        "header only, one name with a space": ("Shaft speed\n", {"Shaft": [], "speed": []}),
        "one number": ("0.5", {"Column 1": [0.5]}),
        "scientific notation": ("1e-3,-2.5E+2\n4,5\n", {"Column 1": [1e-3, 4], "Column 2": [-250, 5]}),
    }
    for label, (text, expected) in cases.items():
        got = files.load(text)
        runner.check(f"Header: {label}", got == expected, str(got))


def test_missing_values(runner: TestRunner, files: Files):
    for label, text, column in (("first line", "0.5,,2\n1,3,4\n", "Column 2"), ("later line", "a,b\n1,\n2,3\n", "b"),
                                ("end of the first line", "1,\n2,3\n", "Column 2"),
                                ("short row", "a,b\n1\n2,3\n", "b")):
        got = files.load(text)[column]
        runner.check(f"Missing value stays a gap ({label})", len(got) == 2 and np.isnan(got[0]) and got[1] == 3, str(got))


def test_lost_values_are_an_error(runner: TestRunner, files: Files):
    cases = {
        "every row": "a,b\n1,2,9\n3,4,9\n",
        "one late row": "a,b\n1,2\n3,4\n5,6,7\n",
        "no header, row 151": "1,2\n" * 150 + "5,6,7\n",
        # The twin-spool records start this way: speeds and settings above the channels.
        "settings above a table without names": "12000,36000,5\n8.0,8.0,5.05,4.9\n30.3,11.2,28.3,3.6\n",
        "title line above the table": "Rig 4\na,b\n1,2\n3,4\n",
        "decimal comma between commas": "a,b\n0,5,1,5\n",
    }
    for label, text in cases.items():
        message = files.error(text)
        runner.check(f"More values than columns is reported ({label})", "more values" in message, message)
    message = files.error("Ch 1  Ch 2\n1  2\n3  4\n")
    runner.check("Names split at their spaces are reported", "more names" in message, message)
    message = files.error("\n\n")
    runner.check("An empty file is reported", "empty" in message, message)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    parser.add_argument("--no-show", action="store_true", help="accepted for suite consistency; always headless")
    parser.parse_args()
    runner = TestRunner()
    with tempfile.TemporaryDirectory() as folder:
        for test in (test_one_column_without_header, test_every_layout, test_headers, test_missing_values,
                     test_lost_values_are_an_error):
            print(f"\n{test.__name__}")
            try:
                test(runner, Files(folder))
            except Exception as exc:
                runner.check(test.__name__, False, repr(exc))
    return 0 if runner.summary() else 1


if __name__ == "__main__":
    sys.exit(main())
