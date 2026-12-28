"""
unv_import_validation.py
─────────────────────────────────────────────────────────────────────────────
UNV / UFF files must arrive channel for channel and sample for sample, or with
an error: never with a missing channel, a wrong unit or a shortened record.

Units: Hz, s; acceleration in g after reading, everything else as in the file.

SOURCES
-------
- Real files: test data of pyuff (https://github.com/ladisk/pyuff, MIT,
  commit 91c2869), written by Bruel & Kjaer LAN-XI, HBM catman, DT9837A and
  others.  They are downloaded, never committed.  The expected values were read
  with pyuff 2.8.2, not with the code under test.
- Format: "Universal File Dataset 58, Function at Nodal DOF" (SDRC, 30 June
  1999), https://www.ceas3.uc.edu/sdrluff/files/58.asc, and for the binary form
  58b, which that document does not have, the description copied into pyuff
  (pyuff/datasets/dataset_58.py; its original page cannot be opened).  The files
  built here follow them and cover what no real file shows: big-endian data, damage.

USAGE
-----
    python tests/unv_import_validation.py --no-show        # first run downloads ~42 MB
    python tests/unv_import_validation.py --cache-dir DIR
"""

from __future__ import annotations

import argparse
import hashlib
import os
import struct
import sys
import tempfile
import urllib.parse

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

import Son_wth_logo_alphav1 as trdsp  # noqa: E402
from tests.envelope_validation import TestRunner  # noqa: E402
from tests.real_data_validation import fetch_file  # noqa: E402

CACHE_DIR = os.path.join(REPO_ROOT, "real_data_cache")
SAMPLE_URL = "https://raw.githubusercontent.com/ladisk/pyuff/91c2869186913a564f5c79847735121fc4547985/data/"
SAMPLE_MD5 = {
    "BK_4_channels.uff": "368c2e847a91ce75b683ef1db347bdb4",
    "dataset58b_with_wrong_CRLF_before-1.uff": "fb094a9b4c792fb0727d6ed265df5090",
    "MPSTD#Set001_2024_10_08_10_27_07.uff": "f940aac965715b49cc2d96c94f160d9a",
    "Sample_UFF58_ascii.uff": "fa54b5117c4eec5040b130e05126cee1",
    "Sample_UFF58b_bin.uff": "d541ab0beedd708ef2e958d0dc477d19",
    "binary8byte.uff": "aafd05decf104322275305162fcaca9c",
    "time-history-not-all-columns-filled.uff": "84a075296d4ec376d845d3a947d3146b",
    "no_spacing2_UFF58_ascii.uff": "098daaf212103c02f09468650fb17b2f",
    "dataset_milestone_in_header.uff": "064234a06d27f2cc3248d44cd41c193f",
    "sample_dataset58_psd.uff": "064dd5a84e4601953f72f042a67a50e8",
}
G0 = 9.80665  # m/s^2, standard gravity (BIPM SI brochure)

LAN_XI = "3053-B-120 12-ch Input Module LAN-XI 25.6kHz (CCLD, V) (slot 1) / Input "
CAR = "dataset58b_with_wrong_CRLF_before-1.uff"
# file -> group -> (channel, number of samples, md5 of the samples as float64), read with pyuff 2.8.2 and divided by G0
# where the file has m/s^2
EXPECTED = {
    "BK_4_channels.uff": {"65536 Hz": [
        (LAN_XI + "1 [V]", 288768, "4dcdd80eaa74c919d3bef0ed2cc7e74e"),
        (LAN_XI + "2 [V]", 288768, "a8f70c1c87899fafc3b70e02ba2e9056"),
        (LAN_XI + "3 [V]", 288768, "0af5eb10b693b7e2d2245575a6e625e6"),
        (LAN_XI + "4 [V]", 288768, "7dc90c948ae2bb87147fbda994ce25b8"),
    ]},
    CAR: {
        "25600 Hz": [
            ("Time for Tacho1 [rpm]", 281600, "d011c2b2ad89f172873384d67df48c27"),
            ("Time for 方向盘:+X [g]", 281600, "bacaa88f841dd5f477c2f5e89163acf5"),
            ("Time for 方向盘:+Y [g]", 281600, "8ab3277761a7629801cc913c9093e746"),
            ("Time for 方向盘:+Z [g]", 281600, "4cf55a4115dace19a50de263f6ea41e3"),
            ("Time for 座椅导轨:+X [g]", 281600, "8750e58993b96e5854e4886d39bcf803"),
            ("Time for 座椅导轨:+Y [g]", 281600, "e9556cd4b5ed7c738d8154a7818695ac"),
            ("Time for 座椅导轨:+Z [g]", 281600, "ff8837ac3268329aabc0a4a005c0f91e"),
            ("Time for 右前轮心:+X [g]", 281600, "cc34a85298930bee8315d1bdedf9e186"),
            ("Time for 右前轮心:+Y [g]", 281600, "022a5db7cf14b4815d0074fa93203049"),
            ("Time for 右前轮心:+Z [g]", 281600, "5f3e710cd0e6b49912a3619336df816f"),
            ("Time for 右后轮心:+X [g]", 281600, "4a7c9d1f2b39648406bf838d737e2237"),
            ("Time for 右后轮心:+Y [g]", 281600, "2673f97f4ca8d4351f79b1db42894837"),
            ("Time for 右后轮心:+Z [g]", 281600, "5b87c19cb8ddda6cc29b44dc541953e1"),
        ],
        "51200 Hz": [
            ("Time for 主驾内耳 [Pa]", 563200, "e9ed07ddb550033999ae1ee7dc859036"),
            ("Time for 主驾外耳 [Pa]", 563200, "b502490b99975a528d933a33a381c43c"),
            ("Time for 后排内耳 [Pa]", 563200, "681f6aa2cf9bea1130c5a1b9964b42aa"),
            ("Time for 后排外耳 [Pa]", 563200, "92c25b99e54b7c757247716e72192910"),
            ("Time for 机舱近场 [Pa]", 563200, "07460df4061431800ce69644a15187cf"),
        ],
    },
    "MPSTD#Set001_2024_10_08_10_27_07.uff": {"3200 Hz": [  # m/s2 in the file
        ("MPS set1 Dof1 [g]", 222400, "6c61e6ff0035c518960baf0e80313619"),
        ("MPS set1 Dof2 [g]", 222400, "03704e2236ee239802eecb683f42caa5"),
        ("MPS set1 Dof3 [g]", 222400, "71c0c61240624e1da14541a426901cf3"),
        ("MPS set1 Dof4 [g]", 222400, "16ee8ca83b8dcf0520f46ebc3af61337"),
    ]},
    "Sample_UFF58_ascii.uff": {"65536 Hz": [("Mic 01.0Scalar [Pa]", 79292, "25f81bf5744b9cf4f1071c1b1d6435bb")]},
    "Sample_UFF58b_bin.uff": {"65536 Hz": [("Mic 01.0Scalar [Pa]", 79292, "03eacb99ad73629bc3995384b6695edf")]},
    "binary8byte.uff": {"100 Hz": [("sine 5 Hz 1 [g]", 250, "9f7d9d89856a814936cf27821bf64a3d")]},
    "time-history-not-all-columns-filled.uff": {"20000 Hz": [  # m/s² in the file
        ("1x : m/s² [g]", 13, "d4fb994de7fa90a46cd44078cc4ac40c")]},
    "no_spacing2_UFF58_ascii.uff": {"2000.23 Hz": [  # (V^2) and (A^2) in the file
        ("Time Waveform [V^2]", 256000, "24fc209069855e07ad909404ef58b2f5"),
        ("Time Waveform [A^2]", 256000, "9ec879a72d4b941c00cd45b78a2a630e"),
    ]},
}


def fetch_sample(name: str, cache_dir: str = CACHE_DIR) -> str:
    os.makedirs(cache_dir, exist_ok=True)
    return fetch_file(SAMPLE_URL + urllib.parse.quote(name), os.path.join(cache_dir, name), SAMPLE_MD5[name])


def load(path: str) -> dict[str, dict[str, np.ndarray]]:
    """Read every channel the way the program does: groups, then names, then one channel at a time."""
    kind = trdsp.detect_file_type(path)
    return {group: {name: trdsp.read_signal_from_source(path, kind, group, name)
                    for name in trdsp.read_source_signal_names(path, kind, group)}
            for group in trdsp.read_source_container_names(path, kind)}


def info(path: str, group: str) -> dict:
    return trdsp.read_source_info(path, trdsp.detect_file_type(path), group)


def function_58(values=(), *, name="Bearing 1", binary=False, order="<", double=False, number=None, dx="1.00000E-03",
                x0="0.00000E+00", spacing=1, function=1, ordinate=None, unit="g", x_type=17, x_unit="s",
                per="NONE", entity="NONE", node=1, direction=1, eol="\n", body=None, float_format=2) -> bytes:
    """One dataset 58 / 58b written by the published format, including its closing line."""
    values = np.asarray(values, dtype=float)
    ordinate = ordinate or (4 if double else 2)
    number = len(values) if number is None else number
    data = values.astype(f"{order}f{8 if double else 4}").tobytes()
    tag = "    58"
    if binary:
        tag += f"b{1 if order == '<' else 2:6d}{float_format:6d}{11:12d}{len(data):12d}{0:6d}{0:6d}{0:12d}{0:12d}"
    axis = "{:10d}{:5d}{:5d}{:5d} {:<20s} {:<20s}".format
    lines = ["    -1", tag, name, "NONE", "28-Dec-26 10:00:00", "NONE", "NONE",
             f"{function:5d}{1:10d}{1:5d}{0:10d} {entity:<10s}{node:10d}{direction:4d} {'NONE':<10s}{0:10d}{0:4d}",
             f"{ordinate:10d}{number:10d}{spacing:10d}{x0:>13s}{dx:>13s}{'0.00000E+00':>13s}",
             axis(x_type, 0, 0, 0, "Time", x_unit), axis(12, 0, 0, 0, "Acceleration", unit),
             axis(0 if per == "NONE" else 13, 0, 0, 0, "NONE", per), axis(0, 0, 0, 0, "NONE", "NONE")]
    head = eol.join(lines + [""]).encode("utf-8")
    if binary:  # "the closing '    -1' immediately follows the binary data" (58b description in pyuff)
        return head + data + f"    -1{eol}".encode()
    if body is None:
        per_line, width = (4, 20) if double else (6, 13)
        cells = [f"{v:{width}.{width - 8}E}" for v in values]
        body = eol.join("".join(cells[i:i + per_line]) for i in range(0, len(cells), per_line))
    return head + body.encode("utf-8") + f"{eol}    -1{eol}".encode()


def damaged_inside(values: np.ndarray, double: bool, line_break: bytes, lost: int, order: str = "<") -> bytes:
    """Binary dataset with a line break before its closing line and `lost` bytes missing in the third sample."""
    whole = function_58(values, binary=True, double=double, order=order)
    end = len(whole) - len(b"    -1\n")
    gap = end - (len(values) - 2) * (8 if double else 4)
    return whole[:gap] + whole[gap + lost:end] + line_break + whole[end:]


OTHER_DATASET = b"    -1\n   151\nmodel\nNONE\n    -1\n"
RAMP = np.arange(1.0, 9.0) / 4.0  # exact in single precision and in six digits
# The last byte of these data is a line feed: usual for big-endian numbers, only below 1e-32 for little-endian ones.
ENDS_LIKE_A_LINE = {"<": RAMP, ">": np.append(RAMP, struct.unpack(">f", b"\x40\x00\x00\x0a")[0])}


class Files:
    def __init__(self, folder: str, cache_dir: str):
        self.path = os.path.join(folder, "record.unv")
        self.cache_dir = cache_dir

    def write(self, *parts: bytes) -> str:
        with open(self.path, "wb") as handle:
            handle.write(b"".join(parts))
        return self.path

    def load(self, *parts: bytes) -> dict[str, dict[str, list[float]]]:
        return {group: {name: x.tolist() for name, x in channels.items()}
                for group, channels in load(self.write(*parts)).items()}

    def error(self, *parts: bytes) -> str:
        try:
            return f"no error, read {self.load(*parts)}"
        except RuntimeError as exc:
            return f"RuntimeError: {exc}"


def test_real_files(runner: TestRunner, files: Files):
    for sample, groups in EXPECTED.items():
        got = load(fetch_sample(sample, files.cache_dir))
        listed = {group: list(channels) for group, channels in got.items()}
        wanted = {group: [row[0] for row in rows] for group, rows in groups.items()}
        runner.check(f"{sample}: groups and channels", listed == wanted, str(listed)[:300])
        differ = []
        for group, rows in groups.items():
            for name, n, digest in rows:
                x = got.get(group, {}).get(name, np.zeros(0))
                if (x.size, hashlib.md5(x.astype("<f8").tobytes()).hexdigest()) != (n, digest):
                    differ.append(f"{name}: {x.size} samples")
        runner.check(f"{sample}: every sample as pyuff reads it", not differ, str(differ)[:200])


def test_same_signal_as_text_and_binary(runner: TestRunner, files: Files):
    text, binary = (load(fetch_sample(name, files.cache_dir))["65536 Hz"]["Mic 01.0Scalar [Pa]"]
                    for name in ("Sample_UFF58_ascii.uff", "Sample_UFF58b_bin.uff"))
    # Six digits in the text: half a unit of the last one is at most 5e-6 of the value.
    worst = np.max(np.abs(text - binary) / np.maximum(np.abs(binary), 1e-30))
    runner.check("Text and binary copy of one signal agree", worst <= 5.1e-6, f"worst relative difference {worst:.1e}")


def test_real_files_without_a_complete_signal(runner: TestRunner, files: Files):
    for sample, word in (("dataset_milestone_in_header.uff", "2508876"), ("sample_dataset58_psd.uff", "time signal")):
        try:
            message = f"no error, read {load(fetch_sample(sample, files.cache_dir))}"
        except RuntimeError as exc:
            message = f"RuntimeError: {exc}"
        runner.check(f"{sample} is an error", message.startswith("RuntimeError") and word in message, message[:200])


def test_every_layout(runner: TestRunner, files: Files):
    for eol in ("\n", "\r\n"):
        for double in (False, True):
            layouts = {"text": {}, "little endian": {"binary": True}, "big endian": {"binary": True, "order": ">"}}
            for label, options in layouts.items():
                one, two = (function_58(sign * RAMP, name=name, eol=eol, double=double, **options)
                            for sign, name in ((1, "A"), (-1, "B")))
                got = files.load(OTHER_DATASET, one, OTHER_DATASET, two)
                wanted = {"1000 Hz": {"A [g]": RAMP.tolist(), "B [g]": (-RAMP).tolist()}}
                runner.check(f"{label}, {'double' if double else 'single'}, {'CRLF' if eol != chr(10) else 'LF'}",
                             got == wanted, str(got)[:200])


def test_binary_data_that_looks_like_a_dataset(runner: TestRunner, files: Files):
    text = b"\n    -1\n    58\nfake\n    -1\n    -1\n".ljust(40)
    values = np.array(struct.unpack("<5d", text))
    got = files.load(function_58(values, name="A", binary=True, double=True), function_58(RAMP, name="B"))
    runner.check("Bytes inside the data are not taken for a dataset",
                 got == {"1000 Hz": {"A [g]": values.tolist(), "B [g]": RAMP.tolist()}}, str(got)[:200])


def test_number_forms(runner: TestRunner, files: Files):
    cases = {
        "fields without a space between them": " 1.50000E+000-2.50000E-001-3.00000E+000",
        "Fortran exponent": "  1.50000D+00 -2.50000D-01 -3.00000d+00",
        "plain decimals": "1.5 -0.25 -3",
    }
    for label, body in cases.items():
        got = files.load(function_58([0, 0, 0], body=body))
        runner.check(f"Numbers: {label}", got == {"1000 Hz": {"Bearing 1 [g]": [1.5, -0.25, -3.0]}}, str(got))
    got = files.load(function_58([0, 0, 0], body=" 1.0 2.0 nan"))["1000 Hz"]["Bearing 1 [g]"]
    runner.check("Numbers: a signal that ends in NaN", got[:2] == [1.0, 2.0] and np.isnan(got[2]), str(got))
    bad = {"field too narrow for the value": " 1.0 ******** 3.0", "not a number": " 1.0 1.#QNAN 3.0",
           "one value missing": " 1.0 2.0", "one value too many": " 1.0 2.0 3.0 4.0",
           "exponent without its letter": " 1.0 1.23456-100 3.0", "no values": " ", "text": " a b c",
           "last one not a number": " 1.0 2.0 1.#QNAN", "text behind the last one": " 1.0 2.0 3.0 x"}
    for label, body in bad.items():
        message = files.error(function_58([0, 0, 0], body=body))
        runner.check(f"Numbers: {label} is an error", "RuntimeError" in message and "Bearing 1" in message, message)


def test_units(runner: TestRunner, files: Files):
    for unit in ("m/s2", "m/s^2", "m/s²", "(m/s^2)", "m/s**2", "M/S2", "m/sec2", "m/s/s", "m / s^2"):
        got = files.load(function_58(RAMP * 8, unit=unit))
        wanted = {"1000 Hz": {"Bearing 1 [g]": (RAMP * 8 / G0).tolist()}}
        runner.check(f"Unit {unit!r} is converted to g", got == wanted, str(got)[:120])
    for unit, shown in (("g", "g"), ("G", "g"), ("(g)", "g"), ("mm/s", "mm/s"), ("mm/s2", "mm/s2"), ("um", "um"),
                        ("rpm", "rpm"), ("NONE", "unit ?"), ("", "unit ?"), ("(1/N)*(m/s2)", "(1/N)*(m/s2)")):
        got = files.load(function_58(RAMP, unit=unit))
        wanted = {"1000 Hz": {f"Bearing 1 [{shown}]": RAMP.tolist()}}
        runner.check(f"Unit {unit!r} is shown and not converted", got == wanted, str(got)[:120])
    head = function_58(RAMP, unit="m/s@")
    got = files.load(head.replace(b"m/s@", b"m/s\xb2"))
    runner.check("Unit in the Windows code page", list(got["1000 Hz"]) == ["Bearing 1 [g]"], str(got)[:120])
    # The label before the unit has 20 characters (pyuff does so) or 20 bytes; a cut may fall inside a character.
    for label in ("Sürücü yatağı", "İvme ölçümü", "Sürücü yatağı ölçümü", "Sürücü yatakları ölç", "右后轮心加速度方向"):
        for unit, shown in (("m/s2", "g"), ("m/s²", "g"), ("mm/s", "mm/s"), ("°C", "°C"), ("mm/s rms", "mm/s rms"),
                            ("", "unit ?")):
            for way, padded in (("characters", label.ljust(20).encode()), ("bytes", label.encode()[:20].ljust(20))):
                if not unit and len(label) == 20:  # nothing tells the end of the label from a unit (known limit)
                    continue
                got = files.load(function_58(RAMP, unit=unit).replace(b"Acceleration".ljust(20), padded))
                runner.check(f"Unit {unit!r} behind {label!r} filled up by {way}",
                             list(got["1000 Hz"]) == [f"Bearing 1 [{shown}]"], str(got)[:120])
    for unit, per, shown in (("m/s2", "N", "m/s2/N"), ("g", "V", "g/V")):
        got = files.load(function_58(RAMP, unit=unit, per=per))
        runner.check(f"A ratio of {unit} and {per} keeps both units",
                     got == {"1000 Hz": {f"Bearing 1 [{shown}]": RAMP.tolist()}}, str(got)[:120])


def test_names(runner: TestRunner, files: Files):
    def names(*functions: bytes) -> list[str]:
        return [name for group in files.load(*functions).values() for name in group]

    shaft = function_58(RAMP, name="", entity="Şaft", node=3, direction=2)
    drive = function_58(RAMP, name="", entity="Sürücü", node=3, direction=-3)
    cases = {
        "one name, two points": (names(function_58(RAMP, node=1), function_58(RAMP, node=2, direction=-3)),
                                 ["Bearing 1 1+X [g]", "Bearing 1 2-Z [g]"]),
        "one name, one point": (names(function_58(RAMP), function_58(RAMP)),
                                ["Bearing 1 1+X #1 [g]", "Bearing 1 1+X #2 [g]"]),
        "one name, one point, binary": (names(function_58(RAMP, binary=True), function_58(RAMP, binary=True)),
                                        ["Bearing 1 1+X #1 [g]", "Bearing 1 1+X #2 [g]"]),
        "a number that another name has": (names(function_58(RAMP), function_58(RAMP),
                                                 function_58(RAMP, name="Bearing 1 1+X #2")),
                                           ["Bearing 1 1+X #1 [g]", "Bearing 1 1+X #2 #2 [g]",
                                            "Bearing 1 1+X #2 #3 [g]"]),
        "point behind a name with Turkish letters": (names(shaft), ["Şaft 3+Y [g]"]),
        "the same, filled up by bytes": (names(shaft.replace("Şaft      ".encode(), "Şaft     ".encode())),
                                         ["Şaft 3+Y [g]"]),
        "three Turkish letters, filled up by bytes": (names(drive.replace("Sürücü    ".encode(), "Sürücü ".encode())),
                                                  ["Sürücü 3-Z [g]"]),
        "rotations": (names(*(function_58(RAMP, name="", direction=k) for k in (4, 5, -6))),
                      ["1+RX [g]", "1+RY [g]", "1-RZ [g]"]),
        "Turkish Windows code page": (
            names(function_58(RAMP, name="@").replace(b"@", "Çıkış yatağı düşey".encode("cp1254"))),
            ["Çıkış yatağı düşey [g]"]),
        "one name, two units": (names(function_58(RAMP), function_58(RAMP, unit="V")),
                                ["Bearing 1 [g]", "Bearing 1 [V]"]),
        "no name": (names(function_58(RAMP, name="NONE", entity="Shaft", node=3, direction=2)), ["Shaft 3+Y [g]"]),
        "blank name": (names(function_58(RAMP, name="")), ["1+X [g]"]),
        "neither name nor point": (names(function_58(RAMP, name="", node=0, direction=0)), ["Channel 1 [g]"]),
    }
    for label, (got, wanted) in cases.items():
        runner.check(f"Names: {label}", got == wanted, str(got))


def test_sampling_rate(runner: TestRunner, files: Files):
    # The interval has six digits, so the reciprocal alone misses the rate the recorder used.
    for dx, group, fs in (("1.95313E-05", "51200 Hz", 51200.0), ("1.95312E-05", "51200 Hz", 51200.0),
                          ("1.52588E-05", "65536 Hz", 65536.0), ("8.33333E-05", "12000 Hz", 12000.0),
                          ("4.99942E-04", "2000.23 Hz", 1 / 4.99942e-4), ("2.00000E+00", "0.5 Hz", 0.5)):
        path = files.write(function_58(RAMP, dx=dx))
        got = info(path, group) if group in load(path) else {}
        # The rate is either whole or the plain reciprocal: only rounding of the division is left.
        ok = abs(got.get("fs", 0.0) - fs) <= 1e-12 * fs
        runner.check(f"Interval {dx} s", ok, f"{list(load(path))} {got}")

    got = files.load(function_58(RAMP, name="A"), function_58(RAMP, name="B", dx="5.00000E-04"),
                     function_58(RAMP, name="C", x0="1.25000E+01"), function_58(RAMP, name="D", x0="9.00000E-04"),
                     function_58(RAMP, name="E", x0="-2.00000E+000"),  # touches the field before it
                     function_58(RAMP, name="F", x0="1.00000E-03"))
    groups = {group: list(channels) for group, channels in got.items()}
    wanted = {"1000 Hz": ["A [g]", "D [g]"], "2000 Hz": ["B [g]"], "1000 Hz, starts at 12.5 s": ["C [g]"],
              "1000 Hz, starts at -2 s": ["E [g]"], "1000 Hz, starts at 0.001 s": ["F [g]"]}
    runner.check("Rates and start times are separate groups", groups == wanted, str(groups))
    got = list(files.load(function_58(RAMP, x0="1.23400E+02"), function_58(RAMP, x0="1.23100E+02")))
    runner.check("Start times that differ in the fourth digit too",
                 got == ["1000 Hz, starts at 123.4 s", "1000 Hz, starts at 123.1 s"], str(got))


def test_functions_that_are_not_listed(runner: TestRunner, files: Files):
    signal = function_58(RAMP, name="A")
    others = {
        "frequency response": function_58(RAMP, function=4, x_type=18, x_unit="Hz"),
        "autocorrelation over seconds": function_58(RAMP, function=7),
        "axis without a unit that is not time": function_58(RAMP, x_type=19, x_unit="NONE"),
        "complex values": function_58(RAMP, ordinate=5, number=4),
        "complex values, binary": function_58(RAMP, binary=True, ordinate=5, number=4),
        "complex double values, binary": function_58(RAMP, binary=True, double=True, ordinate=6, number=4),
        "uneven spacing": function_58(RAMP, spacing=0, number=4),
        "uneven spacing, binary": function_58(RAMP, binary=True, spacing=0, number=4),
        "pulse times": function_58(RAMP, x_type=1, x_unit="/", unit="s"),
        "milliseconds": function_58(RAMP, x_unit="ms"),
        "interval of zero": function_58(RAMP, dx="0.00000E+00"),
        "one sample": function_58([1.0]),
    }
    for label, other in others.items():
        path = files.write(other, signal)
        got = {group: list(channels) for group, channels in load(path).items()}
        note = info(path, "1000 Hz").get("note", "")
        runner.check(f"Not listed, but counted: {label}", got == {"1000 Hz": ["A [g]"]} and note.startswith("1 of 2 "),
                     f"{got} {note!r}")
        message = files.error(other)
        runner.check(f"Alone it is an error: {label}", "RuntimeError" in message and "time signal" in message, message)
    note = info(files.write(OTHER_DATASET, signal), "1000 Hz").get("note", "")
    runner.check("Nothing is reported when every function is listed", note == "", repr(note))
    for x_unit in ("NONE", "sec", "second", "Seconds"):
        got = files.load(function_58(RAMP, x_unit=x_unit))
        runner.check(f"Time axis in {x_unit!r} is in seconds", list(got) == ["1000 Hz"], str(got)[:120])
    general = files.load(function_58(RAMP, function=0))
    runner.check("A function of the type 'general or unknown' over seconds is listed", list(general) == ["1000 Hz"],
                 str(general)[:120])


def test_files_that_only_look_damaged(runner: TestRunner, files: Files):
    signal = function_58(RAMP)
    # The record "        -1" (one field of ten columns) is the case of pyuff's test_record_with_a_single_field_of_minus_one.
    cases = {
        "a dataset with a record that holds only -1": OTHER_DATASET.replace(b"NONE", b"        -1") + signal,
        "a dataset without content": b"    -1\n   151\n    -1\n" + signal,
        "the end-of-file character of DOS": signal + b"\x1a",
        "zeros behind the last dataset": signal + bytes(512),
    }
    for label, content in cases.items():
        got = files.error(content)
        runner.check(f"Read in full: {label}", got == f"no error, read { {'1000 Hz': {'Bearing 1 [g]': RAMP.tolist()}} }",
                     got[:160])


def test_damaged_files(runner: TestRunner, files: Files):
    binary = function_58(RAMP, binary=True)
    cases = {
        "empty file": b"",
        "text that is no universal file": b"time,acc\n0,1\n",
        "geometry only": OTHER_DATASET,
        "header line 7 with letters": function_58(RAMP).replace(b"1.00000E-03", b"1.00000E-0x"),
        "header line 6 blank": b"\n".join(function_58(RAMP).split(b"\n")[:7] + [b""] + function_58(RAMP).split(b"\n")[8:]),
        "DEC VMS floating point": function_58(RAMP, binary=True, float_format=1),
        "IBM floating point": function_58(RAMP, binary=True, float_format=3),
        "unknown byte order": binary.replace(b"58b     1", b"58b     0"),
        "closing line missing": function_58(RAMP).replace(b"\n    -1\n", b"\n"),
    }
    for label, content in cases.items():
        message = files.error(content)
        runner.check(f"Damaged: {label}", message.startswith("RuntimeError"), message[:160])
    # A missing sample takes bytes of the closing line, which may leave something that looks like one.
    silent = [(double, eol, function, extra, after) for double in (False, True) for eol in ("\n", "\r\n")
              for function in (1, 4) for extra in (-2, -1, 1, 2, 3, 100) for after in (b"", function_58(RAMP, eol=eol))
              if not files.error(function_58(RAMP, binary=True, double=double, eol=eol, function=function,
                                             number=8 + extra), after).startswith("RuntimeError")]
    runner.check("Damaged: another number of binary samples than announced", not silent, str(silent[:3]))

    # Real exporters write a line break before the closing line or none; with one, the search may stop too early.
    silent = [(double, line_break, lost, bool(after))
              for double in (False, True) for line_break in (b"", b"\n", b"\r\n")
              for lost in range(1, 8) for after in (b"", function_58(RAMP))
              if not files.error(damaged_inside(RAMP, double, line_break, lost), after).startswith("RuntimeError")]
    runner.check("Damaged: one to seven bytes lost inside binary data", not silent, str(silent[:4]))
    silent = [line_break for line_break in (b"", b"\n", b"\r\n") for order in "<>"
              if files.load(damaged_inside(ENDS_LIKE_A_LINE[order], False, line_break, 0, order))
              != {"1000 Hz": {"Bearing 1 [g]": ENDS_LIKE_A_LINE[order].tolist()}}]
    runner.check("Binary data are read whatever stands before the closing line", not silent, str(silent))


def test_cut_files(runner: TestRunner, files: Files):
    values = RAMP * 10.0  # "2.00000E+01" without its last digit is still a number
    whole = {"1000 Hz": {"A [g]": values.tolist(), "B [g]": (-values).tolist()}}
    for label, options in (("text", {}), ("binary", {"binary": True})):
        first, second = (function_58(s * values, name=n, eol="\r\n", **options) for s, n in ((1, "A"), (-1, "B")))
        content = first + second
        blanks_end = len(first) + len(b"    ")
        silent = []
        for cut in range(1, len(content)):
            got = files.error(content[:cut])
            # Up to the -1 of the second dataset nothing in the file tells that it was there.
            alone = cut <= blanks_end and got == f"no error, read { {'1000 Hz': {'A [g]': values.tolist()}} }"
            if not (got.startswith("RuntimeError") or got == f"no error, read {whole}" or alone):
                silent.append((cut, got[:80]))
        runner.check(f"A {label} file cut at any byte is an error or complete", not silent, str(silent[:2]))
        silent = []
        for at in range(len(first), len(first) + len(b"    -1\r\n    58")):
            for other in (OTHER_DATASET.replace(b"\n", b"\r\n"), b""):
                got = files.error(first, other, second[:at - len(first)], b"x", second[at - len(first) + 1:])
                if not got.startswith("RuntimeError"):
                    silent.append((at, got[:80]))
        runner.check(f"A {label} function with a damaged opening line does not vanish", not silent, str(silent[:2]))

        for lead, start in (("byte order mark", b"\xef\xbb\xbf"), ("blank line", b" \r\n"), ("nothing", b"")):
            got = files.error(start, content)
            runner.check(f"A {label} file with {lead} in front is complete", got == f"no error, read {whole}",
                         got[:120])
        for lead, start in (("text in front", b"Exported 2026\r\n" + content), ("its first line lost", content[8:]),
                            ("its start zeroed", bytes(100) + content[100:])):
            got = files.error(start)
            runner.check(f"A {label} file with {lead} is an error", got.startswith("RuntimeError"), got[:120])


def test_missing_channel(runner: TestRunner, files: Files):
    path = files.write(function_58(RAMP))
    for group, name in (("1000 Hz", "Bearing 2 [g]"), ("2000 Hz", "Bearing 1 [g]")):
        try:
            message = f"no error: {trdsp.read_signal_from_source(path, 'unv', group, name)}"
        except KeyError as exc:
            message = f"KeyError: {exc}"
        runner.check(f"Unknown channel {group} / {name}", message.startswith("KeyError"), message)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    parser.add_argument("--no-show", action="store_true", help="accepted for suite consistency; always headless")
    parser.add_argument("--cache-dir", default=CACHE_DIR, help="Folder for the downloads")
    args = parser.parse_args()
    runner = TestRunner()
    with tempfile.TemporaryDirectory() as folder:
        for test in (test_real_files, test_same_signal_as_text_and_binary, test_real_files_without_a_complete_signal,
                     test_every_layout, test_binary_data_that_looks_like_a_dataset, test_number_forms, test_units,
                     test_names, test_sampling_rate, test_functions_that_are_not_listed,
                     test_files_that_only_look_damaged, test_damaged_files, test_cut_files, test_missing_channel):
            print(f"\n{test.__name__}")
            try:
                test(runner, Files(folder, args.cache_dir))
            except Exception as exc:
                runner.check(test.__name__, False, repr(exc))
    return 0 if runner.summary() else 1


if __name__ == "__main__":
    sys.exit(main())
