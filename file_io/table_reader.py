"""
Read the columns of a CSV file or an Excel sheet, with or without a line of names and a line of units below it.

Acceleration in m/s^2 is returned in g. A cell that is no number stays a gap (NaN). Errors, because the samples would
move or vanish without a word: a column whose numbers cannot be told apart from their thousands separators, an empty
line between the rows of a CSV file, a text after the last number of a column. `sheet` is None for a CSV file.
"""
import csv
import functools
import itertools
import os
import re
import warnings

import numpy as np
import pandas as pd
from numpy.typing import NDArray

from file_io.units import acceleration_in_g, unit_note

__all__ = ["column_names", "column_units", "read_column", "sheet_names", "table_note"]

NO_VALUE = ("", "-", "na", "n/a", "#n/a", "null", "none")
_UNIT_IN_NAME = re.compile(r"(?<=[\[(])[^\[\]()]*(?=[\])]\s*$)")  # "Acc [m/s2]"


def _is_number(text: str) -> bool:
    try:
        float(text.replace(",", "."))
    except ValueError:
        return False
    return True


def _is_units_row(rows: list[list[str]]) -> bool:
    """True if the second of the first rows holds units: text without any number, and numbers below it."""
    if len(rows) < 3 or any(_is_number(field) for field in rows[1]):
        return False
    return (any(field.strip().lower() not in NO_VALUE for field in rows[1])
            and any(_is_number(field) for field in rows[2]))


def _has_names(first: list[str]) -> bool:
    return not (_is_number(first[0]) and all(field == "" or _is_number(field) for field in first))


def _csv_separator(lines: list[str]) -> str:
    """Separator of the rows below the first line; a blank pattern for spaces, ";" when there is one column."""
    body = lines[1:] or lines
    # "a,b" above "1,2" are names below a title, not units above a decimal comma.
    if "," not in body[0] and _is_units_row([re.split(r"[\s;|,]+", line) for line in lines[:3]]):
        body = lines[2:]
    rows = [line.split() for line in body]
    has_blanks = any(len(row) > 1 for row in rows)
    # "1,5 2,5", or "1,5" under a name without a comma: the comma is the decimal mark.
    # shortcut: "1,5" without a name counts as two columns, add a decimal setting when such files turn up.
    decimal_comma = (all(_is_number(value) and value[-1] != "," for row in rows for value in row)
                     and (has_blanks or "," not in lines[0]))
    for sep in (";", "\t", "|", ","):
        if any(sep in line for line in body) and not (sep == "," and decimal_comma):
            return sep
    return r"\s+" if has_blanks else ";"


def _read_csv(path: str, nrows: int | None, encoding: str = "utf-8-sig") -> tuple[pd.DataFrame, list[str]]:
    """Table and units row ([] if none); raises instead of dropping or shifting values."""
    with open(path, encoding=encoding) as handle:
        numbered = list(itertools.islice(((i, line.rstrip("\r\n")) for i, line in enumerate(handle) if line.strip()),
                                         100))
    if not numbered:
        raise RuntimeError("The CSV file is empty.")

    lines = [line for _, line in numbered]
    sep = _csv_separator(lines)
    fields = [line.split() for line in lines] if sep == r"\s+" else list(csv.reader(lines, delimiter=sep))
    first, units = [field.strip() for field in fields[0]], []
    if not _has_names(first):
        # An empty last field on every row is only a separator at the line end.
        width = len(first) - all(row[-1] == "" for row in fields)
        layout = {"header": None, "names": [f"Column {i}" for i in range(1, width + 1)]}
    elif sep == r"\s+" and len(first) > max(map(len, fields[1:]), default=len(first)):
        raise RuntimeError("The CSV file has more names than columns: names with spaces need another separator.")
    else:
        layout = {"header": 0}
        if _is_units_row(fields):
            units = fields[1]
            layout["skiprows"] = [numbered[1][0]]
    above = ("header" in layout and layout["header"] == 0) + bool(units)  # lines with text above the values
    if nrows is None and len(numbered) > above:
        _refuse_empty_line(path, encoding, numbered[above][0])

    with warnings.catch_warnings():
        # With index_col=False pandas drops surplus values and only warns.
        warnings.simplefilter("error", pd.errors.ParserWarning)
        try:
            # low_memory=False: a text far down must not change how the numbers above it are read.
            return pd.read_csv(path, sep=sep, engine="c", low_memory=False, encoding=encoding, index_col=False,
                               nrows=nrows, **layout), units
        except (pd.errors.ParserWarning, pd.errors.ParserError) as exc:
            raise RuntimeError("The CSV file has rows with more values than its first line has columns "
                               "(lines above the table, or a decimal comma between commas?).") from exc


def _read_csv_of_any_encoding(path: str, nrows: int | None) -> tuple[pd.DataFrame, list[str]]:
    try:
        return _read_csv(path, nrows)
    except UnicodeDecodeError:
        try:
            return _read_csv(path, nrows, "cp1254")  # Turkish Windows, as in unv_reader
        except UnicodeDecodeError as exc:
            raise RuntimeError("The CSV file is neither UTF-8 nor Turkish Windows text (code page 1254): "
                               "save it as UTF-8.") from exc


def _refuse_empty_line(path: str, encoding: str, first_row: int) -> None:
    """Raise if an empty line follows line `first_row` (counted from 0) and values follow it: pandas would leave it out."""
    empty = None
    with open(path, encoding=encoding) as handle:
        for i, line in enumerate(handle):
            if not line.strip():
                empty = i if empty is None and i > first_row else empty
            elif empty is not None:
                raise RuntimeError(f"Line {empty + 1} of the CSV file is empty: every value below it would move up by one "
                                   "sample. Remove the line if no sample is missing there.")


def sheet_names(path: str) -> list[str]:
    """Names of the sheets of an Excel file, .xlsx or .xls."""
    with pd.ExcelFile(path, engine=_quick_engine(path)) as book:
        return list(book.sheet_names)


def _quick_engine(path: str) -> str | None:
    """Engine for a look into the file: the default one stops early, but cannot open .xls."""
    return "calamine" if path.lower().endswith(".xls") else None


def _read_excel(path: str, sheet: str, nrows: int | None) -> tuple[pd.DataFrame, list[str]]:
    """Table and units row ([] if none) of one sheet."""
    # Calamine is the fast engine for the whole sheet.
    top = pd.read_excel(path, sheet_name=sheet, header=None, nrows=3, dtype=object, engine=_quick_engine(path))
    rows = [["" if pd.isna(cell) else str(cell) for cell in row] for row in top.itertuples(index=False)]
    layout, units = {"header": 0}, []
    if rows and not _has_names(rows[0]):
        layout = {"header": None, "names": [f"Column {i}" for i in range(1, len(rows[0]) + 1)]}
    elif _is_units_row(rows):
        units = rows[1]
        layout["skiprows"] = [1]
    return pd.read_excel(path, sheet_name=sheet, nrows=nrows, engine="calamine", **layout), units


def _read_table(path: str, sheet: str | None, nrows: int | None = None) -> tuple[pd.DataFrame, list[str]]:
    """Table with the names that the program shows, and the unit in the file of each column ("" if none)."""
    df, row = _read_csv_of_any_encoding(path, nrows) if sheet is None else _read_excel(path, sheet, nrows)
    names, units = [], []
    for name, below in itertools.zip_longest(map(str, df.columns), row[:len(df.columns)], fillvalue=""):
        in_name = _UNIT_IN_NAME.search(name)
        unit = below.strip() or (in_name.group().strip() if in_name else "")
        shown = _UNIT_IN_NAME.sub("g", name) if in_name and acceleration_in_g(unit)[1] != 1.0 else name
        # "Acc [g]" beside "Acc [m/s2]": two columns of one name could not be told apart.
        names.append(f"{shown} (from {in_name.group().strip()})" if shown != name and shown in map(str, df.columns) else shown)
        units.append(unit)
    df.columns = names
    return df, units


@functools.lru_cache(maxsize=2)  # vibration and speed can come from two files or sheets
def _kept_table(path: str, sheet: str | None, modified_ns: int, size: int) -> tuple[pd.DataFrame, list[str]]:
    """The whole table; time and size of the file only tell a changed file apart."""
    return _read_table(path, sheet)


def column_names(path: str, sheet: str | None) -> list[str]:
    """Names of the columns, or "Column 1" ... if the first line holds numbers."""
    return list(_read_table(path, sheet, nrows=0)[0].columns)


def column_units(path: str, sheet: str | None) -> dict[str, str]:
    """Unit of the numbers that `read_column` returns for each column, "" if the file gives none."""
    df, units = _read_table(path, sheet, nrows=0)
    return {name: acceleration_in_g(unit)[0] for name, unit in zip(df.columns, units)}


def table_note(path: str, sheet: str | None) -> str:
    """What the user should know about the units and the rate of a table."""
    df, units = _read_table(path, sheet, nrows=0)
    return f"The sampling rate is not read from tables: check the fs field. {unit_note(dict(zip(df.columns, units)))}"


def read_column(path: str, sheet: str | None, name: str) -> NDArray[np.float64]:
    """Numbers of one column, acceleration in g; NaN where a cell is empty or no number."""
    stat = os.stat(path)
    df, units = _kept_table(path, sheet, stat.st_mtime_ns, stat.st_size)
    if name not in df.columns:
        raise KeyError(f"Column not found: {name}")
    # The division makes a copy: the caller may change it, the kept table must not.
    return _to_numbers(df[name], name) / acceleration_in_g(units[df.columns.get_loc(name)])[1]


def _to_numbers(column: pd.Series, name: str) -> NDArray[np.float64]:
    if pd.api.types.is_numeric_dtype(column):
        return column.to_numpy(dtype=np.float64)
    text = column.dropna().astype(str).str.strip().str.replace("\u00a0", "", regex=False)
    with_comma = text[text.str.contains(",", regex=False)]
    if not with_comma.empty and text.str.contains(".", regex=False).any():
        raise RuntimeError(f"Column '{name}' has numbers with a comma and numbers with a point, such as "
                           f"'{max(with_comma, key=len)}': save the file without thousands separators.")
    numbers = pd.to_numeric(text.str.replace(",", ".", regex=False), errors="coerce")
    if len(numbers) and numbers.isna().all():
        raise RuntimeError(f"Column '{name}' holds no numbers. Its first cell is '{text.iloc[0]}'.")
    if len(numbers) and np.isnan(numbers.iloc[-1]):
        # Inside the column a text is a gap that the plots report; at the end it would be cut off as padding.
        raise RuntimeError(f"Column '{name}' ends with '{text.iloc[-1]}', which is no number: remove it from the file.")
    return numbers.reindex(column.index).to_numpy(dtype=np.float64)
