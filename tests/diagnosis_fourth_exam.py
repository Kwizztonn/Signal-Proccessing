"""
diagnosis_fourth_exam.py
──────────────────────────────────────────────────────────────────────────────
Fourth exam of ``dsp_core.diagnostic_rules``: the given shaft speed against the 1x line that the rules find, on two
recordings with a speed measured by an encoder.

The criteria 25 and 26 and their pass marks (docs/specs/diagnosis.md, "Dördüncü kural") were written and pushed before
any vibration signal of the two recordings was opened.  Only the encoder speeds had been read, to choose the windows.

Units: Hz, s, rpm; the vibration keeps the unit of its source.

DATA
----
Four files put into <cache-dir>/speed/ by hand and never committed.  They come from the data published with C. Peeters
et al., "Review and comparison of tacholess instantaneous speed estimation methods on experimental vibration data",
Mech. Syst. Signal Process. (its READ_ME names the two sources below):

- data_SURV8.csv: one accelerometer of a Safran aircraft engine on the ground, downsampled from the recording of the
  Surveillance 8 contest (Antoni et al. 2017, doi:10.1016/j.ymssp.2017.01.037); columns signal, time_vector.
- data_CMMNO2014.csv: a wind turbine gearbox, CMMNO 2014 contest (Leclère, André and Antoni 2016, Mech. Syst. Signal
  Process. 81, 375-386); columns sample_rate, signal, time_vector.
- encoder_SURV8.npz, encoder_CMMNO2014.npz: the column ``encoder`` of the two result files of the review, stored as
  ``encoder_hz`` with the first time ``t0`` and the time step ``dt`` of their column ``time_vector``.

HOW THE RESULTS ARE COUNTED
---------------------------
- The encoder speed is cut into consecutive windows; a window counts if the speed between its 1 % and 99 % values
  spreads by no more than the limit of its recording.  78 and 28 windows do.
- Each of them is judged with the mean encoder speed given as measured.  A window that ``diagnose`` refuses counts
  as one whose line disagrees.
- 25: of the windows with a 1x line, at least 90 % carry no note that the line lies away from the given speed.
- 26: the same windows with 1.015 times the encoder speed given: at least 90 % of the windows of 25 with a line say
  so, by that note or by the note that no clear 1x line was found.
- A recording with fewer than 10 windows with a line is reported only.

USAGE
-----
    python tests/diagnosis_fourth_exam.py [--cache-dir DIR] [--only surv8,cmmno]
"""

from __future__ import annotations

import os
import sys
from typing import NamedTuple

import numpy as np
import pandas as pd

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from tests.diagnosis_real_data_validation import NotRun, judge, run_suite  # noqa: E402
from tests.envelope_validation import TestRunner  # noqa: E402
from tests.real_data_validation import FloatArray  # noqa: E402


class Recording(NamedTuple):
    """Files of one recording and how its windows are chosen."""

    signal: str
    encoder: str
    seconds: float  # length of a window [s]
    spread: float  # largest spread of the encoder speed in a window [% of its mean]
    windows: int  # windows that meet it, counted on the encoder speed before the exam


RECORDINGS = {"surv8": Recording("data_SURV8.csv", "encoder_SURV8.npz", 2.0, 0.5, 78),
              "cmmno": Recording("data_CMMNO2014.csv", "encoder_CMMNO2014.npz", 5.0, 1.0, 28)}
WRONG = 1.015  # given speed / encoder speed: inside the 2 % in which the 1x line is searched
MIN_LINES = 10  # windows with a line below which a recording is reported only
AWAY, NO_LINE = "1× line at", "no clear 1× line"  # starts of the two notes


def steady_windows(speed_hz: FloatArray, samples: int, spread: float) -> list[tuple[int, float]]:
    """Return first sample and mean speed [Hz] of the consecutive windows whose 1-99 % spread is within ``spread`` %."""
    parts = speed_hz[:speed_hz.size // samples * samples].reshape(-1, samples)
    low, high = np.percentile(parts, [1, 99], axis=1)
    means = parts.mean(axis=1)
    return [(i * samples, float(mean)) for i, mean in enumerate(means) if 100 * (high[i] - low[i]) <= spread * mean]


def load(cache_dir: str, name: str) -> tuple[FloatArray, float, float, FloatArray, float, float]:
    """Return signal, its sampling rate [Hz] and first time [s], encoder speed [Hz], its first time [s] and step [s]."""
    recording = RECORDINGS[name]
    paths = [os.path.join(cache_dir, "speed", file) for file in (recording.signal, recording.encoder)]
    if missing := [path for path in paths if not os.path.exists(path)]:
        raise NotRun(f"{missing[0]} is missing; see DATA at the top of {os.path.basename(__file__)}")
    table = pd.read_csv(paths[0], usecols=["signal", "time_vector"])
    time = table["time_vector"].to_numpy(np.float64)
    with np.load(paths[1]) as encoder:
        return (table["signal"].to_numpy(np.float64), float((time.size - 1) / (time[-1] - time[0])), float(time[0]),
                encoder["encoder_hz"], float(encoder["t0"]), float(encoder["dt"]))


def notes(diagnosis, *starts: str) -> bool:
    """Tell whether a warning of ``diagnosis`` begins with one of ``starts``; a refused window has none."""
    return diagnosis is not None and any(warning.startswith(starts) for warning in diagnosis.warnings)


def examine(runner: TestRunner, cache_dir: str, name: str) -> None:
    """Judge the steady windows of one recording at the encoder speed and at ``WRONG`` times it."""
    recording = RECORDINGS[name]
    signal, fs, start, speed_hz, t0, dt = load(cache_dir, name)
    chosen = steady_windows(speed_hz, round(recording.seconds / dt), recording.spread)
    runner.check(f"{name}: windows chosen as before the exam", len(chosen) == recording.windows, f"{len(chosen)}")
    length = round(recording.seconds * fs)
    right, wrong, away = [], [], []
    for first, mean_hz in chosen:
        begin = round((t0 + first * dt - start) * fs)
        if not 0 <= begin <= signal.size - length:
            raise ValueError(f"{name}: the window at {t0 + first * dt:.0f} s lies outside the signal")
        x = signal[begin:begin + length]
        label = f"{name} {t0 + first * dt:.0f} s"
        right.append(judge(label, x, fs, 60 * mean_hz, rpm_measured=True))
        wrong.append(judge(label + ", wrong speed", x, fs, 60 * mean_hz * WRONG, rpm_measured=True))
        if right[-1] is not None and right[-1].speed_found:
            away.append(100 * (right[-1].rpm / (60 * mean_hz) - 1))
    lined = [i for i, d in enumerate(right) if d is None or d.speed_found]
    agree = sum(right[i] is not None and not notes(right[i], AWAY) for i in lined)  # a refused window counts against both
    told = sum(notes(wrong[i], AWAY, NO_LINE) for i in lined)
    print(f"  {name}: {len(chosen)} windows of {recording.seconds:g} s at {fs:.0f} Hz, {right.count(None)} refused, "
          f"{len(lined)} with a 1× line; line against encoder [%]: median {np.median(away) if away else np.nan:+.3f}, "
          f"largest {max(map(abs, away), default=np.nan):.3f}")
    if len(lined) < MIN_LINES:
        print(f"  {name}: reported only, fewer than {MIN_LINES} windows with a line "
              f"({agree} of {len(lined)} agree, {told} of {len(lined)} tell the wrong speed)")
        return
    runner.check(f"25, {name}: windows whose 1× line agrees with the encoder, at least 90 %",
                 agree >= 0.9 * len(lined), f"{agree} of {len(lined)}")
    runner.check(f"26, {name}: windows that tell a speed given 1.5 % too high, at least 90 %",
                 told >= 0.9 * len(lined), f"{told} of {len(lined)}")


def test_surv8(runner: TestRunner, cache_dir: str) -> None:
    print("\nSurveillance 8: aircraft engine, encoder 181-244 Hz")
    examine(runner, cache_dir, "surv8")


def test_cmmno(runner: TestRunner, cache_dir: str) -> None:
    print("\nCMMNO 2014: wind turbine gearbox, encoder 20-29 Hz")
    examine(runner, cache_dir, "cmmno")


def test_helpers(runner: TestRunner) -> None:
    print("\nSelf-checks")
    speed = np.r_[np.full(300, 10.0), np.linspace(10.0, 10.2, 100), np.full(100, 12.0), np.full(50, 12.0)]
    found = steady_windows(speed, 100, 0.5)  # the ramp spreads by 1.96 %, the last 50 samples fill no window
    runner.check("steady windows", found == [(0, 10.0), (100, 10.0), (200, 10.0), (400, 12.0)], f"{found}")
    runner.check("a ramp within the limit counts", len(steady_windows(speed, 100, 2.0)) == 5, "5 windows")

    class Made(NamedTuple):
        warnings: tuple[str, ...]

    runner.check("notes", notes(Made(("1× line at 1827 rpm, 1.5 % above",)), AWAY) and not notes(Made(("two lines",)), AWAY)
                 and not notes(None, AWAY) and notes(Made(("no clear 1× line within 2 %",)), AWAY, NO_LINE), "as expected")


def main(argv: list[str] | None = None) -> int:
    return run_suite("Fourth exam of the diagnosis rules: given speed against the 1x line",
                     {"surv8": [test_surv8], "cmmno": [test_cmmno]}, test_helpers, argv)


if __name__ == "__main__":
    raise SystemExit(main())
