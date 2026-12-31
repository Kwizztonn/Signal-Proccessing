"""
TDMS files: sampling rate, unit, stale index files and the cropped export.

Files with known content; standard gravity 9.80665 m/s2 is that of the BIPM SI brochure.
Run: python tests/tdms_import_validation.py [--no-show]
"""
import argparse
import os
import shutil
import sys
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
from nptdms import ChannelObject, TdmsFile, TdmsWriter

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

import Son_wth_logo_alphav1 as trdsp  # noqa: E402
from tests.envelope_validation import TestRunner  # noqa: E402

FS_HZ = 51200.0


def write(path: str, channels: dict[str, tuple[np.ndarray, dict]], group: str = "G") -> None:
    with TdmsWriter(path) as writer:
        writer.write_segment([ChannelObject(group, name, data, properties=props)
                              for name, (data, props) in channels.items()])


def sine(seconds: float, fs: float = FS_HZ, hertz: float = 100.0) -> np.ndarray:
    return np.sin(2.0 * np.pi * hertz * np.arange(int(seconds * fs)) / fs)


def read(path: str, name: str, group: str = "G") -> np.ndarray:
    return trdsp.read_signal_from_source(path, "tdms", group, name)


def info(path: str, group: str = "G") -> dict:
    return trdsp.read_source_info(path, "tdms", group)


def test_rate_comes_from_the_file(runner: TestRunner, folder: str):
    path = os.path.join(folder, "rate.tdms")
    for fs in (6000.0, 12000.0, 51200.0):  # 1/12000 s has no exact binary form
        write(path, {"Acc": (sine(0.1, fs), {"wf_increment": 1.0 / fs, "unit_string": "g"})})
        got = info(path)
        # One rounding of the division, nothing else.
        runner.check(f"Rate {fs:g} Hz is read", abs(got["fs"] / fs - 1.0) < 1e-12, str(got))
        runner.check(f"Rate {fs:g} Hz and unit g need no note", got["note"] == "", got["note"])
    for label, props in (("none", {}), ("zero", {"wf_increment": 0.0}), ("not a number", {"wf_increment": float("nan")}),
                         ("text", {"wf_increment": "fast"}),
                         ("frequency axis", {"wf_increment": 0.5, "wf_xunit_string": "Hz"})):
        write(path, {"Acc": (sine(0.1), {"unit_string": "g", **props})})
        got = info(path)
        runner.check(f"No usable rate is said ({label})", "fs" not in got and "sampling rate" in got["note"], str(got))
    write(path, {"Acc": (sine(0.1), {"wf_increment": 1 / FS_HZ, "wf_start_offset": 2.5, "unit_string": "g"})})
    runner.check("The start time is read", info(path)["start"] == 2.5, str(info(path)))


def test_unit_comes_from_the_file(runner: TestRunner, folder: str):
    path = os.path.join(folder, "unit.tdms")
    signal = sine(1.0)
    for unit in ("m/s^2", "m/s²", "m/s2", "M/S**2", " m / s^2 ", "m/s/s", "ms^-2"):
        write(path, {"Acc": (signal * 9.80665, {"wf_increment": 1 / FS_HZ, "unit_string": unit})})
        got = read(path, "Acc")
        # 1e-12: one multiplication and one division.
        runner.check(f"A 1 g sine in '{unit}' is read in g", np.allclose(got, signal, rtol=0, atol=1e-12),
                     f"rms {np.sqrt(np.mean(got ** 2)):.6g}, expected 0.707107")
        note = info(path)["note"]
        runner.check(f"The change from '{unit}' is said", "Acc" in note and " g" in note, note)
    for unit in ("g", "G", "mm/s", "rpm", "", None):
        write(path, {"Acc": (signal, {"wf_increment": 1 / FS_HZ} | ({} if unit is None else {"unit_string": unit}))})
        runner.check(f"Samples in {unit!r} stay as they are", np.array_equal(read(path, "Acc"), signal), "")
        note = info(path)["note"]
        expected = {"mm/s": "mm/s", "": "no unit", None: "no unit"}.get(unit, "")
        runner.check(f"Note for the unit {unit!r}", expected in note and bool(note) == bool(expected), repr(note))


def test_rates_in_one_group(runner: TestRunner, folder: str):
    path = os.path.join(folder, "rates.tdms")
    write(path, {"Acc": (sine(1.0), {"wf_increment": 1 / FS_HZ, "unit_string": "g"}),
                 "Speed": (np.full(1000, 1500.0), {"wf_increment": 1e-3, "unit_string": "rpm"}),
                 "Old": (sine(0.1), {"unit_string": "g"})})
    groups = trdsp.read_source_container_names(path, "tdms")
    runner.check("One entry for each rate", groups == ["G, 51200 Hz", "G, 1000 Hz", "G, no sampling rate"], str(groups))
    rows = {g: (trdsp.read_source_signal_names(path, "tdms", g), info(path, g).get("fs")) for g in groups}
    runner.check("Each entry has its own channel and rate", [r[0] for r in rows.values()] == [["Acc"], ["Speed"], ["Old"]]
                 and rows[groups[2]][1] is None and round(rows[groups[1]][1], 6) == 1000, str(rows))
    runner.check("The samples are found under the new entry", read(path, "Speed", groups[1]).size == 1000, "")
    try:
        message = str(read(path, "Speed", groups[0]).size)
    except KeyError as exc:
        message = repr(exc)
    runner.check("A channel of the other rate is not", "not found" in message, message)
    write(path, {"A": (sine(0.1), {"wf_increment": 1 / FS_HZ}), "B": (sine(0.1), {"wf_increment": 1 / FS_HZ * (1 + 1e-9)})})
    runner.check("A rounding difference is no second rate", trdsp.read_source_container_names(path, "tdms") == ["G"], "")


def test_stale_index(runner: TestRunner, folder: str):
    path, other = os.path.join(folder, "new.tdms"), os.path.join(folder, "old.tdms")
    for target, n in ((other, 1000), (path, 2000)):
        with TdmsWriter(target, index_file=True) as writer:
            writer.write_segment([ChannelObject("G", "Acc", np.arange(float(n)))])
    runner.check("The test has an index file", os.path.exists(other + "_index"), str(os.listdir(folder)))
    shutil.copy(other + "_index", path + "_index")
    got = read(path, "Acc")
    runner.check("An index file of an older recording is not used", np.array_equal(got, np.arange(2000.0)),
                 f"{got.size} samples, 2000 in the file")


def test_absolute_start_times(runner: TestRunner, folder: str):
    """Channels that the file dates apart are still lined up at their first sample, but not without a word."""
    path = os.path.join(folder, "dated.tdms")
    day = np.datetime64("2026-12-31T10:00:00.000000")
    for label, steps_us, part in (("250 us", (0, 250), "0.00025 s"), ("1 s for each channel, as UNV2TDMS writes them", (0, 1_000_000, 2_000_000), "2 s"),
                                  ("less than a sample", (0, 10), ""), ("the same", (0, 0), "")):
        write(path, {f"Ch {i}": (sine(0.1), {"wf_increment": 1 / FS_HZ, "wf_start_offset": 0.0, "unit_string": "g",
                                              "wf_start_time": day + np.timedelta64(step, "us")})
                     for i, step in enumerate(steps_us)})
        groups, got = trdsp.read_source_container_names(path, "tdms"), info(path)
        said = "start times" in got["note"]
        runner.check(f"Start times {label} apart: one group, start 0 s, {'said' if part else 'no note'}",
                     groups == ["G"] and got["start"] == 0.0 and said == bool(part) and part in got["note"], f"{groups} {got}")
    write(path, {"Acc": (sine(0.1), {"wf_increment": 1 / FS_HZ, "unit_string": "g"}),
                 "Dated": (sine(0.1), {"wf_increment": 1 / FS_HZ, "unit_string": "g", "wf_start_time": day})})
    runner.check("One channel without a date: nothing to compare", info(path)["note"] == "", info(path)["note"])


def test_units_for_the_export(runner: TestRunner, folder: str):
    """A record cropped out of a table or a UNV file keeps its units in the TDMS file."""
    path = os.path.join(folder, "units.csv")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("Time;Acc [m/s2];Speed;Plain\ns;;rpm;\n0;9,80665;600;1\n")
    got = trdsp.read_source_properties(path, "csv", "CSV Data")
    runner.check("CSV: the units as the program shows them, none where the file has none",
                 got == {"Time": {"unit_string": "s"}, "Acc [g]": {"unit_string": "g"}, "Speed": {"unit_string": "rpm"}}, str(got))
    from tests.unv_import_validation import function_58
    path = os.path.join(folder, "units.unv")
    with open(path, "wb") as handle:
        handle.write(function_58(np.arange(8.0), name="A", unit="m/s^2") + function_58(np.arange(8.0), name="V", unit="mm/s"))
    channels = trdsp.read_channels(path)[0]
    got = trdsp.read_source_properties(path, "unv", channels[0].group)
    runner.check("UNV: the units of the samples the program reads",
                 got == {channels[0].name: {"unit_string": "g"}, channels[1].name: {"unit_string": "mm/s"}}, str(got))
    path = os.path.join(folder, "units.tdms")
    write(path, {"Acc": (sine(0.1), {"wf_increment": 1 / FS_HZ, "unit_string": "m/s^2", "Sensor": "PCB 352"})})
    got = trdsp.read_source_properties(path, "tdms", "G")["Acc"]
    runner.check("TDMS: every property, the unit as read", (got["unit_string"], got["Sensor"]) == ("g", "PCB 352"), str(got))


def test_export(runner: TestRunner, folder: str):
    """Crop 12-14 s of a 30 s record: 0.7071 g rms whatever the storage of the source."""
    source, target = os.path.join(folder, "source.tdms"), os.path.join(folder, "target.tdms")
    signal = np.where(np.arange(int(30 * FS_HZ)) < 10 * FS_HZ, 0.0, sine(30.0))
    scaled = {"NI_Number_Of_Scales": 1, "NI_Scaling_Status": "unscaled", "NI_Scale[0]_Scale_Type": "Linear",
              "NI_Scale[0]_Linear_Slope": 5e-4, "NI_Scale[0]_Linear_Y_Intercept": 0.0,
              "NI_Scale[0]_Linear_Input_Source": 0xFFFFFFFF}
    props = {"wf_increment": 1 / FS_HZ, "unit_string": "g", "Sensor": "PCB 352"}
    write(source, {"Float": (signal, props), "Scaled": (np.round(signal / 5e-4).astype(np.int16), props | scaled),
                   "SI": (signal * 9.80665, props | {"unit_string": "m/s^2"})})
    channels = {c.name: c for c in trdsp.read_tdms_channels(source)}
    trdsp.export_cropped_tdms(target, "Out", {name: read(source, name) for name in channels}, FS_HZ, 12.0, 14.0,
                              source_properties={name: c.properties for name, c in channels.items()})
    with TdmsFile.open(target) as written:
        for name in channels:
            channel = written["Out"][name]
            rms = float(np.sqrt(np.mean(channel[:] ** 2)))
            runner.check(f"Export of {name}: 0.7071 g rms", abs(rms / np.sqrt(0.5) - 1) < 5e-3, f"{rms:.6f}")
            runner.check(f"Export of {name}: unit, rate and other properties",
                         (channel.properties["unit_string"], channel.properties["Sensor"]) == ("g", "PCB 352")
                         and channel.properties["wf_increment"] == 1 / FS_HZ and len(channel) == int(2 * FS_HZ),
                         str(dict(channel.properties)))
    # A file that was cropped before: its length and window must not be taken for those of the new one.
    trdsp.export_cropped_tdms(target, "Out", {"Again": np.arange(1000.0)}, 1000.0, 0.2, 0.3, source_properties={
        "Again": {"unit_string": "g", "wf_samples": 1000, "original_crop_start_s": 8.0, "original_crop_end_s": 9.0}})
    with TdmsFile.open(target) as written:
        channel = written["Out"]["Again"]
        got = {key: channel.properties.get(key) for key in ("wf_samples", "original_crop_start_s", "original_crop_end_s", "unit_string")}
        runner.check("Export of a cropped file: length and window are those of the new file",
                     got == {"wf_samples": len(channel), "original_crop_start_s": 0.2, "original_crop_end_s": 0.3, "unit_string": "g"},
                     f"{len(channel)} samples, {got}")
    trdsp.export_cropped_tdms(target, "Out", {"Gap": np.array([1.0, np.nan, 3.0])}, 1.0, 0.0, 3.0)
    got = read(target, "Gap", "Out")
    runner.check("A gap is exported as a gap", np.array_equal(got, [1, np.nan, 3], equal_nan=True), str(got))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    parser.add_argument("--no-show", action="store_true", help="accepted for suite consistency; always headless")
    parser.parse_args()
    runner = TestRunner()
    for test in (test_rate_comes_from_the_file, test_unit_comes_from_the_file, test_rates_in_one_group,
                 test_stale_index, test_absolute_start_times, test_units_for_the_export, test_export):
        print(f"\n{test.__name__}")
        with tempfile.TemporaryDirectory() as folder:
            try:
                test(runner, folder)
            except Exception as exc:
                runner.check(test.__name__, False, repr(exc))
    return 0 if runner.summary() else 1


if __name__ == "__main__":
    sys.exit(main())
