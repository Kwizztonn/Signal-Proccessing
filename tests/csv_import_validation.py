"""
csv_import_validation.py
─────────────────────────────────────────────────────────────────────────────
CSV and Excel files must arrive sample for sample, or with an error: never
shortened or shifted without a word.  The expected values are the ones written to the file.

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
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
import pandas as pd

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


def test_no_row_is_dropped_without_a_word(runner: TestRunner, files: Files):
    """Findings of an outside review: an empty line and a text after the last number vanished, and the samples moved up."""
    message = files.error("Acc [g]\n1\n2\n\n4\n5\n")
    runner.check("An empty line between the values is reported with its number", "Line 4" in message and "empty" in message, message)
    message = files.error("Acc [g]\n" + "1\n" * 500 + "\n1\n")
    runner.check("... also far below the first lines", "Line 502" in message, message)
    for label, text in (("after the names", "Acc [g]\n\n1\n2\n"), ("at the end", "Acc [g]\n1\n2\n\n\n"),
                        ("before a line of units", "Acc\n\ng\n\n1\n2\n"), ("no names", "\n1\n2\n\n")):
        got = files.load(text)
        runner.check(f"Empty lines around the values are no rows ({label})", list(got.values()) == [[1, 2]], str(got))
    message = files.error("Acc [g]\n1\n2\nBAD\n")
    runner.check("A text after the last number is reported", "ends with 'BAD'" in message, message)
    message = files.error("Time;Acc\n0;1\n1;2\n2;end of test\n")
    runner.check("... in one column of several", "'Acc' ends with 'end of test'" in message, message)
    got = files.load("a;b\n1;1\n2;\n3;\n")
    runner.check("Empty cells after the last number are only a shorter column", np.array_equal(got["b"], [1, np.nan, np.nan], equal_nan=True),
                 str(got))
    files.load("Acc [g]\nBAD\n2\n3\n")
    note = trdsp.read_source_info(files.path, "csv", "CSV Data")["note"]
    runner.check("A text under the name is read as the unit, and the note names it", "Acc [g] (BAD)" in note, note)
    for label, text in (("g first", "Acc [g];Acc [m/s2]\n1;9,80665\n2;19,6133\n"), ("m/s2 first", "Acc [m/s2];Acc [g]\n9,80665;1\n19,6133;2\n")):
        got = files.load(text)
        # 1e-12: one division by 9.80665.
        runner.check(f"The same channel in g and in m/s2 keeps two names ({label})",
                     sorted(got) == ["Acc [g]", "Acc [g] (from m/s2)"] and all(np.allclose(v, [1, 2], rtol=1e-12) for v in got.values()), str(got))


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


def test_units(runner: TestRunner, files: Files):
    """A line of units is no sample, and acceleration in m/s2 is read in g (9.80665 m/s2, BIPM)."""
    g0 = 9.80665
    cases = {
        "comma": ("Time,Acc\ns,m/s^2\n0,9.80665\n1,-19.6133\n", {"Time": [0, 1], "Acc": [1, -2]}),
        "decimal comma": ("Time;Acc\ns;m/s²\n0;9,80665\n1;-19,6133\n", {"Time": [0, 1], "Acc": [1, -2]}),
        "blanks": ("Time  Acc\ns  g\n0  1.5\n1  2.5\n", {"Time": [0, 1], "Acc": [1.5, 2.5]}),
        "one column, decimal comma": ("Acc\ng\n1,5\n2,5\n", {"Acc": [1.5, 2.5]}),
        "one unit only": ("Count,Acc\n,g\n0,1.5\n1,2.5\n", {"Count": [0, 1], "Acc": [1.5, 2.5]}),
        "blank lines before": ("\n\nTime,Acc\n\ns,g\n0,1.5\n1,2.5\n", {"Time": [0, 1], "Acc": [1.5, 2.5]}),
        "in the name": ("Time (s),Acc [m/s2]\n0,9.80665\n", {"Time (s)": [0], "Acc [g]": [1]}),
        "missing values are no units": ("a,b\nn/a,NA\n1,2\n", {"a": [np.nan, 1], "b": [np.nan, 2]}),
    }
    for label, (text, expected) in cases.items():
        got = files.load(text)
        same = got.keys() == expected.keys() and all(
            # 1e-12: one division by g0.
            np.shape(got[k]) == np.shape(v) and np.allclose(got[k], v, rtol=1e-12, atol=0, equal_nan=True)
            for k, v in expected.items())
        runner.check(f"Units: {label}", same, str(got))
    files.load("Time;Acc;V;b\ns;m/s²;mm/s;\n0;9,80665;1;2\n")
    note = trdsp.read_source_info(files.path, "csv", "CSV Data")["note"]
    runner.check("The note names the rate, the changed, the foreign and the missing unit",
                 all(part in note for part in ("sampling rate", "to g: Acc", "V (mm/s)", "no unit for b")), note)

    path = files.path.replace(".csv", "_units.xlsx")
    rows = {"units": [["Time", "Acc"], ["s", "m/s^2"], [0.0, g0], [0.1, 2 * g0]], "numbers": [[0.5, 1], [0.7, 2]],
            "numbered": [["Time", 1, 2], [0.0, 5, 6], [0.1, 7, 8]]}
    with pd.ExcelWriter(path) as book:
        for sheet, cells in rows.items():
            pd.DataFrame(cells).to_excel(book, sheet_name=sheet, index=False, header=False)
    expected = {"units": {"Time": [0, 0.1], "Acc": [1, 2]}, "numbers": {"Column 1": [0.5, 0.7], "Column 2": [1, 2]},
                "numbered": {"Time": [0, 0.1], "1": [5, 7], "2": [6, 8]}}
    for sheet, channels in expected.items():
        names = trdsp.read_source_signal_names(path, "excel", sheet)
        got = {name: trdsp.read_signal_from_source(path, "excel", sheet, name).tolist() for name in names}
        runner.check(f"Excel, first rows with {sheet}", got.keys() == channels.keys() and all(
            np.allclose(got[k], v, rtol=1e-12, atol=0) for k, v in channels.items()), str(got))


def test_unreadable_numbers(runner: TestRunner, files: Files):
    """What cannot be read as a number is named; it must not reach a plot as a zero."""
    for label, text, part in (("1.234,50", "a;b\n999,10;1\n1.234,50;2\n1.234;3\n", "1.234,50"),
                              ("1,234.50", 'a;b\n1,234.50;1\n2.5;2\n', "1,234.50"),
                              ("comma and point in two rows", "a;b\n950,25;1\n1.234;2\n", "950,25"),
                              ("only text", "a;b\nrunning;1\nstopped;2\n", "running")):
        message = files.error(text)
        runner.check(f"Unreadable numbers are named ({label})", message.startswith("RuntimeError") and part in message
                     and "'a'" in message, message)


def test_text_late_in_a_long_file(runner: TestRunner, files: Files):
    """pandas reads long files in pieces: a text far down must not change the numbers of the pieces above it."""
    values = np.random.default_rng(2).normal(0.0, 1.0, 300_000)
    rows = [repr(float(v)) for v in values]
    rows[290_000] = "no signal"
    got = np.array(files.load("Acc\n" + "\n".join(rows) + "\n")["Acc"])
    values[290_000] = np.nan
    # Beside a text pandas turns digits into numbers with an error up to 6.4e-13 (measured), not to the last bit.
    runner.check("A text late in a long file is a gap, the numbers around it stay",
                 np.allclose(got, values, rtol=1e-12, atol=0.0, equal_nan=True),
                 f"largest relative difference {np.nanmax(np.abs(got / values - 1)):.1e}")


def test_excel(runner: TestRunner, files: Files):
    """The expected values are the ones written into the cells."""
    path = files.path.replace(".csv", ".xlsx")
    table = pd.DataFrame({"Time": [0.0, 0.1, 0.2], "Acc, vertical": [1.25e-7, -3.0, np.nan], "Comma": ["1,5", "-2,25", "3"],
                          "Text": ["0.5", "n/a?", "7"], "Count": [1, 2, 3]})
    other = pd.DataFrame({"Time": [5.0], "RPM": [1480.5]})
    with pd.ExcelWriter(path) as book:
        table.to_excel(book, sheet_name="Vibration", index=False)
        other.to_excel(book, sheet_name="Speed", index=False)
    sheets = trdsp.read_source_container_names(path, "excel")
    runner.check("Excel: both sheets are listed", sheets == ["Vibration", "Speed"], str(sheets))
    expected = {"Vibration": {"Time": [0.0, 0.1, 0.2], "Acc, vertical": [1.25e-7, -3.0, np.nan], "Comma": [1.5, -2.25, 3.0],
                              "Text": [0.5, np.nan, 7.0], "Count": [1.0, 2.0, 3.0]},
                "Speed": {"Time": [5.0], "RPM": [1480.5]}}
    for sheet, channels in expected.items():
        names = trdsp.read_source_signal_names(path, "excel", sheet)
        runner.check(f"Excel: names of {sheet}", names == list(channels), str(names))
        for name, values in channels.items():
            got = trdsp.read_signal_from_source(path, "excel", sheet, name)
            runner.check(f"Excel: {sheet} / {name} is read exactly", np.array_equal(got, values, equal_nan=True), str(got))
    try:
        message = str(trdsp.read_signal_from_source(path, "excel", "Speed", "Acc"))
    except KeyError as exc:
        message = repr(exc)
    runner.check("Excel: a missing column is an error", "Column not found" in message, message)


def test_old_excel_file(runner: TestRunner, files: Files):
    """A file in the format of Excel 97, written by LibreOffice; the values are the ones that were typed in."""
    path = os.path.join(REPO_ROOT, "tests", "data", "old_format.xls")
    sheets = trdsp.read_source_container_names(path, trdsp.detect_file_type(path))
    runner.check(".xls: the sheets are listed", sheets == ["Titreşim", "Speed"], str(sheets))
    names = trdsp.read_source_signal_names(path, "excel", "Titreşim")
    acc = trdsp.read_signal_from_source(path, "excel", "Titreşim", names[-1])
    # 1e-12: only the division by standard gravity rounds.
    runner.check(".xls: the numbers are read, m/s2 in g", names == ["Time", "Acc [g]"] and np.allclose(acc, [1, -2, 0], atol=1e-12),
                 f"{names} {acc}")


def test_turkish_windows_encoding(runner: TestRunner, files: Files):
    """Turkish Windows programs save text in the code page 1254, not in UTF-8."""
    for label, text in (("in the names", "Süre;İvme ğış\n0;1,5\n1;2,5\n"),
                        ("far below", "Süre;İvme ğış\n" + "0;1,5\n" * 200 + "1;2,5\n")):
        for encoding in ("cp1254", "utf-8", "utf-8-sig"):
            with open(files.path, "w", encoding=encoding, newline="") as handle:
                handle.write(text)
            got = load(files.path)
            runner.check(f"Turkish letters {label}, {encoding}", list(got) == ["Süre", "İvme ğış"] and got["İvme ğış"][-2:] == [1.5, 2.5],
                         str(list(got)))
    with open(files.path, "wb") as handle:
        handle.write(b"Time;Acc\n" + b"0;1.5\n" * 200 + "ölçüm sonu;2.5\n".encode("cp1254"))
    got = trdsp.read_signal_from_source(files.path, "csv", "CSV Data", "Acc").tolist()
    runner.check("A Turkish letter only far below the first lines", len(got) == 201 and got[-1] == 2.5, f"{len(got)} {got[-1]}")
    try:
        message = str(trdsp.read_signal_from_source(files.path, "csv", "CSV Data", "Time")[-1])
    except RuntimeError as exc:
        message = str(exc)
    runner.check("... and the column that ends with it says so in readable letters", "ends with 'ölçüm sonu'" in message, message)


def test_table_is_read_once(runner: TestRunner, files: Files):
    book = files.path.replace(".csv", "_once.xlsx")
    pd.DataFrame({"a": [1.0, 2.0], "b": [3.0, 4.0]}).to_excel(book, sheet_name="S", index=False)
    with open(files.path, "w", encoding="utf-8") as handle:
        handle.write("a,b\n1,3\n2,4\n")
    for path, kind, sheet, reader in ((book, "excel", "S", "read_excel"), (files.path, "csv", "CSV Data", "read_csv")):
        def read(name):
            return trdsp.read_signal_from_source(path, kind, sheet, name)
        with mock.patch.object(pd, reader, wraps=getattr(pd, reader)) as spy:
            first, second = read("a"), read("b")
            whole = sum(call.kwargs.get("nrows") is None for call in spy.call_args_list)  # not the look at the first rows
            runner.check(f"{kind}: two channels, the file is read once", whole == 1, f"{whole} times")
        runner.check(f"{kind}: both channels are right", first.tolist() == [1, 2] and second.tolist() == [3, 4], f"{first} {second}")
        first[:] = 99.0
        runner.check(f"{kind}: changing a returned signal does not change the next one", read("a").tolist() == [1, 2], str(read("a")))
    # Same length and same number of bytes: only the time of the change tells the files apart.
    stamp = os.stat(files.path).st_mtime_ns + 1_000_000_000
    with open(files.path, "w", encoding="utf-8") as handle:
        handle.write("a,b\n7,3\n8,4\n")
    os.utime(files.path, ns=(stamp, stamp))
    got = trdsp.read_signal_from_source(files.path, "csv", "CSV Data", "a").tolist()
    runner.check("A file changed on the disk is read again", got == [7, 8], str(got))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    parser.add_argument("--no-show", action="store_true", help="accepted for suite consistency; always headless")
    parser.parse_args()
    runner = TestRunner()
    with tempfile.TemporaryDirectory() as folder:
        for test in (test_one_column_without_header, test_every_layout, test_headers, test_missing_values,
                     test_no_row_is_dropped_without_a_word, test_lost_values_are_an_error, test_units, test_unreadable_numbers, test_text_late_in_a_long_file, test_excel,
                     test_old_excel_file, test_turkish_windows_encoding, test_table_is_read_once):
            print(f"\n{test.__name__}")
            try:
                test(runner, Files(folder))
            except Exception as exc:
                runner.check(test.__name__, False, repr(exc))
    return 0 if runner.summary() else 1


if __name__ == "__main__":
    sys.exit(main())
