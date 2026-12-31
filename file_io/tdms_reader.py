"""
Read the channels of a TDMS file with the sampling rate and the unit that the file gives.

Waveform properties: `wf_increment` is the time between two samples in s, `wf_start_offset` the time of the first one,
as in `TdmsChannel.time_track` of npTDMS. Acceleration in m/s^2 is returned in g. The date `wf_start_time` does not
move a channel: files converted from UNV date channels of one measurement a second apart. A difference is only said.
"""
from collections import Counter
from dataclasses import dataclass, replace

import numpy as np
from nptdms import TdmsFile
from numpy.typing import NDArray

from file_io.units import acceleration_in_g, unit_note

__all__ = ["TdmsChannel", "group_info", "read_tdms_channels", "read_tdms_data"]

SECONDS = ("", "s", "sec", "second", "seconds")


@dataclass(frozen=True)
class TdmsChannel:
    """One channel; `group` is the entry of the program, `source_group` the group in the file."""

    name: str
    group: str
    source_group: str
    fs: float | None  # Hz, None if the file gives none
    start_s: float  # time of the first sample
    unit: str  # in the file, "" if it gives none
    properties: dict  # all others of the channel; the unit is the one of the samples `read_tdms_data` returns


def _rate(properties: dict) -> float | None:
    increment = properties.get("wf_increment")
    in_time = str(properties.get("wf_xunit_string", "")).strip().lower() in SECONDS
    if in_time and isinstance(increment, (int, float, np.number)) and 0.0 < increment < np.inf:
        return 1.0 / float(increment)
    return None


def _entry(channel: TdmsChannel) -> str:
    rate = "no sampling rate" if channel.fs is None else f"{round(channel.fs, 2):.10g} Hz"
    late = channel.fs is not None and abs(channel.start_s) * channel.fs > 1.0
    return f"{channel.source_group}, {rate}" + (f", starts at {channel.start_s:g} s" if late else "")


def read_tdms_channels(path: str) -> list[TdmsChannel]:
    """
    List the channels without their samples.

    The program has one time axis for a group: a group with several rates or start times becomes one entry for each.
    """
    # An open file and not its path: npTDMS then leaves the .tdms_index beside it alone, which may be out of date.
    with open(path, "rb") as handle:
        file = TdmsFile.read_metadata(handle)
    channels = []
    for group in file.groups():
        for channel in group.channels():
            properties = dict(channel.properties)
            unit = str(properties.get("unit_string", "")).strip()
            if unit:
                properties["unit_string"] = acceleration_in_g(unit)[0]
            channels.append(TdmsChannel(channel.name, group.name, group.name, _rate(properties),
                                        float(properties.get("wf_start_offset", 0.0)), unit, properties))
    entries = Counter(source_group for source_group, _ in {(ch.source_group, _entry(ch)) for ch in channels})
    return [replace(ch, group=_entry(ch)) if entries[ch.source_group] > 1 else ch for ch in channels]


def read_tdms_data(path: str, channel: TdmsChannel) -> NDArray[np.float64]:
    """Read the samples of one channel; acceleration in g."""
    with open(path, "rb") as handle, TdmsFile.open(handle) as file:
        samples = np.asarray(file[channel.source_group][channel.name][:], dtype=np.float64)
    return samples / acceleration_in_g(channel.unit)[1]


def group_info(channels: list[TdmsChannel]) -> dict:
    """Rate "fs" in Hz and "start" in s if the file gives them, and a "note" for the user, of one entry."""
    note = unit_note({ch.name: ch.unit for ch in channels})
    first = channels[0]
    if first.fs is None:
        return {"note": f"The file gives no sampling rate: check the fs field. {note}".strip()}
    dates = [ch.properties["wf_start_time"] for ch in channels if isinstance(ch.properties.get("wf_start_time"), np.datetime64)]
    apart_s = float((max(dates) - min(dates)) / np.timedelta64(1, "s")) if dates else 0.0
    if apart_s * first.fs > 1.0:
        note = (f"{note} The file dates the start times of these channels up to {apart_s:g} s apart: "
                "they are lined up at their first sample.").strip()
    return {"fs": first.fs, "start": first.start_s, "note": note}
