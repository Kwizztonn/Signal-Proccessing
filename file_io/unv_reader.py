"""
unv_reader.py
─────────────────────────────────────────────────────────────────────────────
Read the time signals of Universal File Format files (.unv, .uff).

Dataset 58 (text) and 58b (binary) hold one measured function each.  Listed
are real, evenly spaced functions over time in seconds; spectra, frequency
responses, pulse times and all other datasets are left out.

Units: Hz, s; m/s^2 is converted to g on reading, other units stay as in the
file and are part of the channel name.

SOURCE
------
"Universal File Dataset 58, Function at Nodal DOF" (SDRC, 30 June 1999),
https://www.ceas3.uc.edu/sdrluff/files/58.asc [SDRC1999].  Record numbers below
are those of that document.  It has no binary form; 58b follows the description
that pyuff carries (pyuff/datasets/dataset_58.py, commit 91c2869, MIT), whose
original page cannot be opened.  Reworked from unv_reader.py of UNV2TDMS (branch main).
"""

from __future__ import annotations

import contextlib
import mmap
import os
import re
from codecs import BOM_UTF8
from collections import Counter
from collections.abc import Callable, Iterator
from dataclasses import dataclass, replace

import numpy as np
from numpy.typing import NDArray

__all__ = ["UnvChannel", "UnvError", "read_channels", "read_data"]

G0_M_S2 = 9.80665  # standard gravity, BIPM SI brochure
N_HEADER_LINES = 11
ITEM_BYTES = {2: 4, 4: 8, 5: 8, 6: 16}  # record 7, field 1: real single / double, complex single / double
REAL_TYPES = (2, 4)
TIME_FUNCTIONS = (0, 1)  # record 6, field 1: general, time response
TIME_AXIS = 17  # records 8-11, field 1
SECONDS = ("s", "sec", "second", "seconds")
ACCELERATION_SI = ("m/s2", "m/sec2", "m/s/s")

# A line with -1 opens and closes a dataset; the next line of an opening one starts with the dataset number.
_DATASET = re.compile(rb"\s*-1[ \t]*\r?\n[ \t]*(\d+b?)\b([^\r\n]*)\r?(?:\n|\Z)")
_END_OF_FILE = re.compile(rb"[\s\x00\x1a]*\Z")  # 1A: end-of-file character of DOS
# Four blanks and no more: "        -1" is a record with one field of ten columns.
_CLOSING_LINE = re.compile(rb"\n {4}-1[ \t]*(?=[\r\n]|\Z)")
# Strict, because one missing sample takes the four spaces and two take the whole line "    -1\r\n": the closing
# line of the dataset is then gone, and the one found instead opens the next dataset.
_AFTER_BINARY = re.compile(rb"(?:\r?\n)? {4}-1[ \t]*(?:\r?\n(?![ \t]*\d)|\Z)")
_GLUED_FIELD = re.compile(rb"(?<=[\d.])(?=[-+])")


class UnvError(RuntimeError):
    """The file is damaged, not a universal file, or holds no time signal."""


@dataclass(frozen=True)
class UnvChannel:
    """One time signal and where its samples are in the file."""

    title: str
    unit: str  # of the samples `read_data` returns
    fs: float  # Hz
    start_s: float  # time of the first sample on the axis of the file; 0 if within one sample of zero
    point: str  # measured node and direction, "" if the file names none
    number: int  # position among the functions of the file, from 1
    n_samples: int
    start: int  # byte offsets of the samples
    stop: int
    dtype: str | None  # None: written as text
    divisor: float  # sample in the file / divisor = sample in `unit`

    @property
    def group(self) -> str:
        """Sampling rate, and the start time if there is one: the time axis of the program starts at zero."""
        return f"{round(self.fs, 2):.10g} Hz" + (f", starts at {self.start_s:g} s" if self.start_s else "")

    @property
    def name(self) -> str:
        return f"{self.title} [{self.unit}]"


def read_channels(path: str) -> tuple[list[UnvChannel], int]:
    """
    List the time signals of a file without reading their samples.

    Returns the channels in file order, with names that are unique within
    their group, and the number of functions (dataset 58) that are not listed.
    """
    with _mapped(path) as data:
        functions = list(_functions(data))
    channels = [channel for channel in functions if channel is not None]
    if not channels:
        raise UnvError("The UNV file holds no evenly sampled time signal in seconds.")
    return _with_unique_names(channels), len(functions) - len(channels)


def read_data(path: str, channel: UnvChannel) -> NDArray[np.float64]:
    """Read the samples of one channel, in ``channel.unit``."""
    with _mapped(path) as data:
        raw = data[channel.start:channel.stop]
    if channel.dtype is not None:
        values = np.frombuffer(raw, dtype=channel.dtype)
    else:
        values = _parse_text(raw, channel)
    return values.astype(np.float64) / channel.divisor


@contextlib.contextmanager
def _mapped(path: str) -> Iterator[mmap.mmap]:
    if os.path.getsize(path) == 0:  # cannot be mapped
        raise UnvError("The UNV file is empty.")
    with open(path, "rb") as handle, mmap.mmap(handle.fileno(), 0, access=mmap.ACCESS_READ) as data:
        yield data


def _functions(data: mmap.mmap) -> Iterator[UnvChannel | None]:
    """Yield every dataset 58 in file order; None for one that is not a time signal."""
    number, position = 0, len(BOM_UTF8) if data[:len(BOM_UTF8)] == BOM_UTF8 else 0
    if not _DATASET.match(data, position):
        raise UnvError("Not a UNV/UFF file: it does not start with a dataset.")
    while dataset := _DATASET.match(data, position):
        tag, rest, position = dataset[1], dataset[2], dataset.end()
        if tag in (b"58", b"58b"):
            number += 1
            channel, position = _read_function(data, position, number, rest if tag == b"58b" else None)
            yield channel
        else:
            _, position = _end_of_text(data, position, f"Dataset {tag.decode()} of the UNV file")
    # Searching on for the next dataset would lose a function whose first lines are damaged without a word.
    if not _END_OF_FILE.match(data, position):
        raise UnvError(f"The UNV file is damaged: no dataset starts at byte {position}, behind function {number}.")


def _read_function(data: mmap.mmap, position: int, number: int, binary: bytes | None) -> tuple[UnvChannel | None, int]:
    """Read one header; returns the channel (None if not listed) and the offset behind its closing line."""
    data.seek(position)
    lines = [data.readline() for _ in range(N_HEADER_LINES)]
    start = data.tell()
    label = f"Function {number} of the UNV file ({_text(lines[0])})"
    if not lines[-1].endswith(b"\n"):
        raise UnvError(f"{label}: the file ends inside its header.")
    try:
        function, x_type = int(lines[5].split()[0]), int(lines[7].split()[0])
        fields = _separate_numbers(lines[6]).split()
        ordinate, n_samples, spacing = (int(field) for field in fields[:3])
        x0, dx = (float(field) for field in fields[3:5])
    except (IndexError, ValueError) as exc:
        raise UnvError(f"{label}: header not readable ({exc}).") from exc

    if binary is None:
        stop, position = _end_of_text(data, start, label)
    else:
        # Uneven spacing adds the time of every sample, so there the header gives only the least size.
        exact = spacing == 1 and ordinate in ITEM_BYTES
        stop, position = _end_of_binary(data, start, n_samples * ITEM_BYTES.get(ordinate, 0), exact, binary, label)

    x_unit = _axis_unit(lines[7]).lower()
    in_seconds = x_unit in SECONDS or (not x_unit and x_type == TIME_AXIS)
    if not (function in TIME_FUNCTIONS and ordinate in REAL_TYPES and spacing == 1 and in_seconds
            and dx > 0 and n_samples > 1):
        return None, position

    whole = round(1.0 / dx)
    # The interval has six digits (1.95313E-05 for 51200 Hz), so a rate this close to a whole number is that number.
    fs = float(whole) if abs(whole * dx - 1.0) < 5e-6 else 1.0 / dx
    start_s = x0 if abs(x0) * fs >= 1.0 else 0.0
    unit, divisor = _unit_and_divisor(_axis_unit(lines[8]), _axis_unit(lines[9]))
    point = _point(lines[5])
    title = _text(lines[0]) or point or f"Channel {number}"
    dtype = _binary_dtype(binary, ordinate, label) if binary is not None else None
    return UnvChannel(title, unit, fs, start_s, point, number, n_samples, start, stop, dtype, divisor), position


def _end_of_text(data: mmap.mmap, start: int, label: str) -> tuple[int, int]:
    """Offsets behind the content of a dataset written as text and behind its closing line."""
    # One byte back: the line break of the last header line may belong to the closing line.
    closing = _CLOSING_LINE.search(data, start - 1)
    if closing is None:
        raise UnvError(f"{label}: its closing line (-1) is missing, the file is not complete.")
    return closing.start(), closing.end()


def _end_of_binary(data: mmap.mmap, start: int, size: int, exact: bool, tag_fields: bytes,
                   label: str) -> tuple[int, int]:
    """Offsets behind the samples of a dataset 58b and behind its closing line."""
    # The size comes from the header, not from the byte count beside "58b": pyuff up to 2.5.8 wrote a wrong count.
    stop = start + size
    closing = _AFTER_BINARY.match(data, stop) if exact else _AFTER_BINARY.search(data, stop)
    # One or two missing bytes take the line break some programs write behind the samples.  In little-endian IEEE
    # numbers the last byte is the exponent, and a line break there means a sample below 1e-28.
    # shortcut: big-endian data lack this check (their last byte can have any value), add one if such a file turns up.
    short = (exact and tag_fields.split()[:2] == [b"1", b"2"]
             and data[max(start, stop - 1):stop] in (b"\r", b"\n"))
    if closing is None or short:
        raise UnvError(f"{label}: its data do not end after the {size} bytes that its header announces.")
    return stop, closing.end()


def _unit_and_divisor(unit: str, per: str) -> tuple[str, float]:
    """Unit to show and the number that brings the samples to it; `per` is the unit of the ordinate denominator."""
    if per:  # an impulse response in m/s^2 per N is no acceleration
        return f"{unit or 'unit ?'}/{per}", 1.0
    plain = re.sub(r"\s|\^|\*\*", "", unit).replace("²", "2").lower()
    if plain in ACCELERATION_SI:
        return "g", G0_M_S2
    return "g" if plain == "g" else unit or "unit ?", 1.0


def _binary_dtype(tag_fields: bytes, ordinate: int, label: str) -> str:
    """NumPy type of dataset 58b samples from the fields behind the tag: byte order, floating point format."""
    order, number_format = (tag_fields.split() + [b"", b""])[:2]
    if order not in (b"1", b"2") or number_format != b"2":
        raise UnvError(f"{label}: binary format not supported ({_text(tag_fields)}); only IEEE 754 numbers are read.")
    return f"{'<' if order == b'1' else '>'}f{ITEM_BYTES[ordinate]}"


def _parse_text(raw: bytes, channel: UnvChannel) -> NDArray[np.float64]:
    for separate in (bytes, _separate_numbers):  # the second one is slower and seldom needed
        with contextlib.suppress(ValueError):
            text = separate(raw)
            values = np.fromstring(text, sep=" ")
            # NumPy up to 2.2 reads "1.#QNAN" as 1.0 and stops there with no more than a warning.
            if values.size == channel.n_samples and np.array_equal(
                    values[-1:], [float(text.rsplit(None, 1)[-1])], equal_nan=True):
                return values
    raise UnvError(f"Function {channel.number} of the UNV file ({channel.title}): its data are not the "
                   f"{channel.n_samples} numbers of the header.")


def _separate_numbers(raw: bytes) -> bytes:
    """Fields of fixed width may touch ("-3.09944E-004-2.74181E-004") or have a Fortran "D" exponent."""
    return _GLUED_FIELD.sub(b" ", raw.translate(bytes.maketrans(b"Dd", b"EE")))


def _decoded(raw: bytes) -> str:
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("cp1254", errors="replace")  # Turkish Windows; same as cp1252 for the superscript two


def _text(raw: bytes | str) -> str:
    """Header text; "NONE" is the format's word for an empty field."""
    text = (raw if isinstance(raw, str) else _decoded(raw)).strip()
    return "" if text.upper() == "NONE" else text


def _by_columns(line: bytes) -> str | bytes:
    """The line as text, or as it is if it is no UTF-8: a cut inside a character must not garble the fields behind it."""
    try:
        return line.decode("utf-8")
    except UnicodeDecodeError:
        return line


def _axis_unit(line: bytes) -> str:
    """Units label of records 8-11 (columns 48-67), without parentheses around the whole of it."""
    text = _by_columns(line)
    # Programs fill the axis label before it up to 20 characters or to 20 bytes: not the same for "Sürücü yatağı".
    # Two blanks and then the unit show a filled label, which the blank inside "mm/s rms" does not.
    by_characters = text[46:47].isspace() and not text[47:48].isspace()
    by_bytes = line[45:47].isspace() and not line[47:48].isspace()
    unit = _text(line[47:67] if by_bytes or not by_characters and line[46:47].isspace() else text[47:67])
    inner = re.fullmatch(r"\(([^()]*)\)", unit)
    return inner[1].strip() if inner else unit


def _point(line: bytes) -> str:
    """Response entity, node and direction of record 6, e.g. "Shaft 3+Y"; "" if the file names none."""
    text = _by_columns(line)
    # As in _axis_unit; node and direction end in columns 51 and 55.
    columns = text if text[50:51].isdigit() and text[54:55].isdigit() else line
    entity, node, direction = _text(columns[31:41]), _text(columns[41:51]), _text(columns[51:55])
    directions = {str(sign * k): f"{'+' if sign > 0 else '-'}{axis}"
                  for k, axis in enumerate(("X", "Y", "Z", "RX", "RY", "RZ"), start=1) for sign in (1, -1)}
    place = "" if node in ("", "0") and direction in ("", "0") else node + directions.get(direction, "")
    return f"{entity} {place}".strip()


def _with_unique_names(channels: list[UnvChannel]) -> list[UnvChannel]:
    """Add the measured point to names that repeat within a group, then the position in the file."""
    channels = _told_apart(channels, lambda c: c.point if c.point != c.title else "")
    while len({(c.group, c.name) for c in channels}) < len(channels):  # "A #2" may be the name of another one
        channels = _told_apart(channels, lambda c: f"#{c.number}")
    return channels


def _told_apart(channels: list[UnvChannel], addition: Callable[[UnvChannel], str]) -> list[UnvChannel]:
    count = Counter((c.group, c.name) for c in channels)
    return [replace(c, title=f"{c.title} {addition(c)}".strip()) if count[c.group, c.name] > 1 else c for c in channels]
