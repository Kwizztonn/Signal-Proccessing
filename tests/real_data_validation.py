"""
real_data_validation.py
─────────────────────────────────────────────────────────────────────────────
Check ``dsp_core.envelope_kurtogram`` on published bearing-fault recordings.
This is the main evidence for the envelope route; ``envelope_validation.py``
(synthetic signals) is only the general sanity check.

Units: Hz, s, rev/min; acceleration in the unit of the source (CWRU g,
Torino m/s^2).  The score is a ratio, so it does not depend on that unit.

SOURCES (both CC BY 4.0; raw files are downloaded, never committed)
-------
- CWRU: Case Western Reserve University Bearing Data Center, 12 kHz drive-end
  set, copy at doi:10.5281/zenodo.10986655.  Seeded defects of 0.007 in.
  The healthy files 97-100 are sampled at 48 kHz (Smith and Randall 2015,
  doi:10.1016/j.ymssp.2015.04.021) and are reduced to 12 kHz here.
  The bearing geometry (6205-2RS) is UNVERIFIED: the CWRU page could not be
  opened.  The inner- and outer-race lines measured here agree with it.
- Torino: Daga, Fasana, Marchesiello, Garibaldi (2019), "The Politecnico di
  Torino rolling bearing test rig", MSSP 120, 252-273,
  doi:10.1016/j.ymssp.2018.10.010; data doi:10.5281/zenodo.3559553.  Table 1
  gives the geometry.  Aeronautical bearing, 6000-30000 rpm nominal, ~1000 N.

CRITERION
---------
Score of a fault type = ``dsp_core.bearing_score.line_score``: mean over its
first three harmonics, at one common slip, of log10(envelope line / local
median), on the first 10 s at most.  A score that cannot be judged counts as 0.
A recording counts as detected when the true type has the highest score AND
beats every score on healthy recordings.

WIDER RESULT (not repeated by this script)
------------
Detected recordings, kurtogram band / full band / recordings with a defect:
- CWRU, all 0.007-0.021 in defects (2026-12-28, present score): 34 / 35 / 52 (ball 0 / 0 / 12)
- Torino at ~1000 N, 450-150 um, 28 of the 35 files: radial y 8 / 4 / 23,
  radial z 6 / 4 / 23 (score of 2026-12-22: own slip per harmonic, 4 s)
Missing ball and small defects are therefore a known limit of this route.
On the recordings of this script the kurtogram before commit d5fad25 detected
CWRU inner + outer 0/8, Torino radial y 0/5 and radial z 1/5.

USAGE
-----
    python tests/real_data_validation.py                  # first run downloads ~210 MB
    python tests/real_data_validation.py --cache-dir DIR

If the connection drops, run it again: finished files are kept.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import os
import shutil
import sys
import time
import urllib.error
import urllib.request
import zipfile
from collections.abc import Callable, Iterable, Iterator
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from numpy.typing import NDArray
from scipy.io import loadmat
from scipy.signal import resample_poly

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from dsp_core.bearing_score import SCORE_SECONDS, line_score
from dsp_core.envelope_kurtogram import (compute_envelope_spectrum, compute_fast_kurtogram,
                                         extract_bearing_fault_frequencies)
from tests.envelope_validation import TestRunner

N_LEVELS = 5  # kurtogram depth: the default of the application
ZENODO_FILE = "https://zenodo.org/api/records/{record}/files/{name}/content"
TIMEOUT_S = 60
CWRU_FS_HZ = 12000.0  # rate at which every record is scored
CWRU_HEALTHY_DECIMATION = 4  # 97-100 are recorded at 48 kHz (Smith and Randall 2015)
CWRU_BEARING = {"n_balls": 9, "d_ball": 0.3126, "d_pitch": 1.537, "contact_angle": 0.0}  # inches
CWRU_RECORDS = {  # file number -> (true type, md5 published by Zenodo); four motor loads each
    97: ("healthy", "ee410e7243aefcd8b7120876556464e7"),
    98: ("healthy", "3983dcddead0d4b910ee1e8d3da164b9"),
    99: ("healthy", "edc080a0b4fbc0c2ec8b7f1403372b73"),
    100: ("healthy", "cc57a511b95785c805055d99281ea2bb"),
    105: ("inner", "f14821b40412f33018279198da7f9cdc"),
    106: ("inner", "4abe03d02739813eebc879b20b591968"),
    107: ("inner", "2bf7a32b6b59aa379d5a4a3c345418f5"),
    108: ("inner", "ccec995fde6f8865632972804dadfc55"),
    118: ("ball", "ff0f20588edc64140ae33888fcf1114a"),
    119: ("ball", "ba784233ebbe424e31bb35c5523413cd"),
    120: ("ball", "89fbf0d771512d848972fd574d3923e8"),
    121: ("ball", "7715250229a6d47910d12be7e1970e70"),
    130: ("outer", "e45f73f65cc3de4482d28d758503f2c1"),
    131: ("outer", "8053f13c15bb8891dd7586466e72fb34"),
    132: ("outer", "cf1a7ab3e14564be490c7c27bfafed78"),
    133: ("outer", "796a8db507869acf5e0b880d0925f693"),
}
CWRU_MISSING_RPM = {98: 1772.0, 99: 1750.0}  # these files hold no speed: nominal value for that load

TORINO_FS_HZ = 51200.0
TORINO_BEARING = {"n_balls": 10, "d_ball": 9.0, "d_pitch": 40.5, "contact_angle": 0.0}  # mm
TORINO_CHANNELS = {1: "radial y", 2: "radial z"}  # accelerometer A1, on the bearing under test
TORINO_FLOOR = {1: 4, 2: 3}  # detected inner-race records out of 5 per channel
TORINO_RECORDS = {  # 0A healthy, 1A 450 um inner-race dent; the three digits are the nominal Hz
    **{f"C0A_{hz}_505_1": "healthy" for hz in (100, 200, 300, 400, 500)},
    **{f"C1A_{hz}_502_2": "inner" for hz in (100, 200, 300, 400, 500)},
}

FloatArray = NDArray[np.float64]
Recording = tuple[str, str, FloatArray, float, dict[str, float], float]  # last: shaft speed [Hz]
SpectrumMethod = Callable[[FloatArray, float], tuple[FloatArray, FloatArray]]  # (x, fs) -> (freqs, spectrum)


def _open(request: str | urllib.request.Request):
    """Open a URL; when the server answers "too many requests", wait as long as it asks and try again."""
    for _ in range(10):
        try:
            return urllib.request.urlopen(request, timeout=TIMEOUT_S)
        except urllib.error.HTTPError as error:
            if error.code != 429:
                raise
            time.sleep(float(error.headers.get("Retry-After", 60)) + 1)
    raise OSError(f"{getattr(request, 'full_url', request)}: still too many requests after 10 waits")


class _RemoteFile(io.RawIOBase):
    """Seekable HTTP file, so single members of the 1.6 GB Torino zip can be read."""

    def __init__(self, url: str) -> None:
        self._url, self._pos = url, 0
        with self._get(0, 0) as reply:
            self._size = int(reply.headers["Content-Range"].split("/")[1])

    def _get(self, first: int, last: int):
        return _open(urllib.request.Request(self._url, headers={"Range": f"bytes={first}-{last}"}))

    def readable(self) -> bool:
        return True

    def seekable(self) -> bool:
        return True

    def tell(self) -> int:
        return self._pos

    def seek(self, offset: int, whence: int = io.SEEK_SET) -> int:
        self._pos = (0, self._pos, self._size)[whence] + offset
        return self._pos

    def readinto(self, buffer) -> int:
        if self._pos >= self._size:
            return 0
        with self._get(self._pos, min(self._pos + len(buffer), self._size) - 1) as reply:
            data = reply.read()
        buffer[: len(data)] = data
        self._pos += len(data)
        return len(data)


def fetch_file(url: str, path: str, md5: str) -> str:
    """Download ``url`` to ``path`` unless it is there; the content must have the given md5."""
    if not os.path.exists(path):
        with _open(url) as reply, open(path + ".part", "wb") as out:
            shutil.copyfileobj(reply, out)
        os.replace(path + ".part", path)
    with open(path, "rb") as handle:
        digest = hashlib.md5(handle.read()).hexdigest()
    if digest != md5:
        raise OSError(f"{path}: md5 {digest} is not the expected {md5}; delete the file and run again")
    return path


def _fetch_cwru(number: int, cache_dir: str) -> str:
    """Return the path of one CWRU file."""
    url = ZENODO_FILE.format(record=10986655, name=f"{number}.mat")
    return fetch_file(url, os.path.join(cache_dir, f"{number}.mat"), CWRU_RECORDS[number][1])


def fetch_zip_member(url: str, suffix: str, path: str) -> str:
    """Download the member of a remote zip that ends in ``suffix`` to ``path``; zipfile checks the CRC."""
    if not os.path.exists(path):
        with zipfile.ZipFile(io.BufferedReader(_RemoteFile(url), 1 << 22)) as archive:
            member = next(m for m in archive.namelist() if m.endswith(suffix))
            with archive.open(member) as source, open(path + ".part", "wb") as out:
                shutil.copyfileobj(source, out)
        os.replace(path + ".part", path)
    return path


def _fetch_torino(name: str, cache_dir: str) -> str:
    """Return the path of one Torino file."""
    url = ZENODO_FILE.format(record=3559553, name="VariableSpeedAndLoad.zip")
    return fetch_zip_member(url, f"/{name}.mat", os.path.join(cache_dir, f"{name}.mat"))


def _fault_frequencies(shaft_hz: float, bearing: dict[str, float]) -> dict[str, float]:
    """Kinematic fault frequencies [Hz]; a damaged ball strikes a race twice per spin."""
    f = extract_bearing_fault_frequencies(60.0 * shaft_hz, **bearing)
    return {"outer": f["BPFO"], "inner": f["BPFI"], "ball": 2.0 * f["BSF"]}


def _torino_shaft_hz(data: FloatArray, nominal_hz: float) -> float:
    """
    Shaft speed [Hz] from the strongest line in 0.8..1.06 of the nominal speed.

    The rig has no tachometer and the real speed is always below the nominal
    one (Daga et al. 2019, section 2.1), by up to 15 % at 100 Hz.
    """
    window = np.hanning(len(data))[:, None]
    spectrum = np.abs(np.fft.rfft((data - data.mean(axis=0)) * window, axis=0)).sum(axis=1)
    freqs = np.fft.rfftfreq(len(data), 1.0 / TORINO_FS_HZ)
    near = (freqs > 0.8 * nominal_hz) & (freqs < 1.06 * nominal_hz)
    return float(freqs[near][np.argmax(spectrum[near])])


def cwru_recordings(cache_dir: str) -> Iterator[Recording]:
    """Yield (name, true type, first 10 s of the drive-end sensor, fs, fault frequencies, shaft speed)."""
    with ThreadPoolExecutor(4) as pool:
        paths = list(pool.map(lambda n: _fetch_cwru(n, cache_dir), CWRU_RECORDS))
    for (number, (truth, _)), path in zip(CWRU_RECORDS.items(), paths):
        mat = loadmat(path)
        # 99.mat also holds a copy of recording 98, so the key must carry the file number.
        x = mat[f"X{number:03d}_DE_time"].ravel().astype(np.float64)
        if truth == "healthy":
            x = resample_poly(x, 1, CWRU_HEALTHY_DECIMATION)
        x = x[: int(SCORE_SECONDS * CWRU_FS_HZ)]
        rpm = CWRU_MISSING_RPM.get(number) or float(mat[f"X{number:03d}RPM"].item())
        yield f"CWRU {number}", truth, x, CWRU_FS_HZ, _fault_frequencies(rpm / 60.0, CWRU_BEARING), rpm / 60.0


def torino_recordings(cache_dir: str, channel: int,
                      records: dict[str, str] = TORINO_RECORDS) -> Iterator[Recording]:
    """Yield (name, true type, first 10 s of one channel, fs, fault frequencies, shaft speed)."""
    with ThreadPoolExecutor(4) as pool:
        paths = list(pool.map(lambda n: _fetch_torino(n, cache_dir), records))
    for (name, truth), path in zip(records.items(), paths):
        data = loadmat(path)[name].astype(np.float64)
        shaft_hz = _torino_shaft_hz(data, float(name.split("_")[1]))
        x = data[: int(SCORE_SECONDS * TORINO_FS_HZ), channel]
        yield f"Torino {name}", truth, x, TORINO_FS_HZ, _fault_frequencies(shaft_hz, TORINO_BEARING), shaft_hz


def kurtogram_band_spectrum(x: NDArray[np.float64], fs: float) -> tuple[NDArray[np.float64], NDArray[np.float64]]:
    """
    Return the envelope spectrum of the band with the highest kurtosis [SmithRandall2015].

    Parameters
    ----------
    x : signal, in the unit of its source.
    fs : sampling rate [Hz].

    Returns
    -------
    Frequencies [Hz] and envelope amplitudes [unit of ``x``].
    """
    best = compute_fast_kurtogram(x, fs, n_levels=N_LEVELS)["best_band"]
    envelope = compute_envelope_spectrum(x, fs, band=(best["f_low"], best["f_high"]))
    return envelope["freqs"], envelope["spectrum"]


def full_band_spectrum(x: FloatArray, fs: float) -> tuple[FloatArray, FloatArray]:
    """Return the envelope spectrum of the unfiltered signal."""
    envelope = compute_envelope_spectrum(x, fs)
    return envelope["freqs"], envelope["spectrum"]


ENVELOPE_METHODS: dict[str, SpectrumMethod] = {"kurtogram": kurtogram_band_spectrum, "full band": full_band_spectrum}


def evaluate(recordings: Iterable[Recording], methods: dict[str, SpectrumMethod]) -> dict[str, dict[str, list[bool]]]:
    """Return detections per method and true fault type."""
    rows = []
    for name, truth, x, fs, fault_hz, shaft_hz in recordings:
        spectra = {m: method(x, fs) for m, method in methods.items()}
        scores: dict[str, dict[str, float]] = {}
        for m, spectrum in spectra.items():
            scores[m] = {}
            for t, f in fault_hz.items():
                score, reason = line_score(*spectrum, f, shaft_hz)
                if reason:
                    print(f"    {name} {m} {t}: not judged, {reason}")
                scores[m][t] = 0.0 if reason else score
        rows.append((name, truth, scores))
        shown = " | ".join(f"{m}: " + " ".join(f"{t} {v:.2f}" for t, v in s.items()) for m, s in scores.items())
        print(f"    {name:20s} {truth:7s} | {shown}")

    found: dict[str, dict[str, list[bool]]] = {}
    for method in methods:
        limit = max(max(s[method].values()) for _, truth, s in rows if truth == "healthy")
        found[method] = {}
        for _, truth, s in rows:
            if truth != "healthy":
                hit = max(s[method], key=s[method].__getitem__) == truth and s[method][truth] > limit
                found[method].setdefault(truth, []).append(hit)
        print(f"  {method:14s} detected: " + ", ".join(f"{t} {sum(h)}/{len(h)}" for t, h in found[method].items()))
    return found


def _amplitude_spectrum(x: FloatArray, fs: float) -> tuple[FloatArray, FloatArray]:
    """Return frequencies [Hz] and the Hann-windowed, 4x zero-padded amplitude spectrum of ``x`` without its mean."""
    spectrum = np.abs(np.fft.rfft((x - x.mean()) * np.hanning(x.size), 4 * x.size))
    return np.fft.rfftfreq(4 * x.size, 1.0 / fs), spectrum


def half_speed_ratio(x: FloatArray, fs: float, shaft_hz: float) -> float:
    """
    Return the highest amplitude within 2 % of half the shaft speed over the median within 20 % around it.

    ``fs`` and ``shaft_hz`` in Hz; the inner 2 % is left out of the median.
    """
    freqs, spectrum = _amplitude_spectrum(x, fs)
    offset = np.abs(freqs - 0.5 * shaft_hz)
    line = offset <= 0.02 * 0.5 * shaft_hz
    return float(spectrum[line].max() / np.median(spectrum[(offset <= 0.2 * 0.5 * shaft_hz) & ~line]))


def comb_speed(x: FloatArray, fs: float, nominal_hz: float) -> float:
    """
    Return the shaft speed [Hz] within 3 % of ``nominal_hz`` whose first ten harmonics fit the spectrum best.

    Amplitude spectrum of ``x`` with sampling rate ``fs`` [Hz]; grid step 0.002 Hz.
    """
    freqs, spectrum = _amplitude_spectrum(x, fs)
    speeds = np.arange(0.97 * nominal_hz, 1.03 * nominal_hz, 0.002)
    lines = np.interp(np.outer(speeds, np.arange(1, 11)), freqs, spectrum)
    return float(speeds[np.argmax(np.log(lines).sum(axis=1))])


def test_cwru_sampling_rate(runner: TestRunner, recordings: Iterable[Recording]) -> None:
    print("\nCWRU healthy records: sampling rate")
    for name, truth, x, fs, _, shaft_hz in recordings:
        if truth == "healthy":
            speed = comb_speed(x, fs, shaft_hz)
            ratio = half_speed_ratio(x, fs, shaft_hz)
            # 0.05 Hz is half of 1/(10 s); record 97 is only 5.08 s long.  At a quarter of the true rate the comb can
            # still fit (harmonics 4, 8, ...), but the 2x line then lands at 0.5x; 5 is the line limit of the diagnosis.
            runner.check(f"{name}: running-speed harmonics match the nominal speed, no line at half of it",
                         abs(speed - shaft_hz) < 0.05 and ratio < 5.0,
                         f"{speed:.3f} Hz, nominal {shaft_hz:.3f} Hz, half-speed ratio {ratio:.1f}")


def test_cwru(runner: TestRunner, cache_dir: str) -> None:
    print("\nCWRU 12 kHz drive end, 0.007 in defects")
    found = evaluate(cwru_recordings(cache_dir), ENVELOPE_METHODS)["kurtogram"]
    for fault in ("inner", "outer"):
        runner.check(f"CWRU {fault}-race defect found at every load", all(found[fault]), f"{sum(found[fault])}/4")
    # Ball defects are printed, not required: known limit, neither the kurtogram band nor the full band finds them.


def test_torino(runner: TestRunner, cache_dir: str) -> None:
    for channel, label in TORINO_CHANNELS.items():
        print(f"\nTorino A1 {label}, 450 um inner-race dent")
        found = evaluate(torino_recordings(cache_dir, channel), ENVELOPE_METHODS)
        hits, reference = sum(found["kurtogram"]["inner"]), sum(found["full band"]["inner"])
        # Regression floor = result measured on 2026-12-28, not a target; it may only go up.
        runner.check(f"Torino inner-race dent, {label}", hits >= TORINO_FLOOR[channel], f"{hits}/5")
        runner.check(f"Torino {label}: kurtogram band not worse than the full band", hits >= reference, f"{hits} vs {reference}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate the envelope backend on published recordings")
    parser.add_argument("--no-show", action="store_true", help="Accepted like in the other suites; no figures are made")
    parser.add_argument("--cache-dir", default=os.path.join(REPO_ROOT, "real_data_cache"), help="Folder for the downloads")
    args = parser.parse_args(argv)
    os.makedirs(args.cache_dir, exist_ok=True)

    runner = TestRunner()
    test_cwru_sampling_rate(runner, cwru_recordings(args.cache_dir))
    test_cwru(runner, args.cache_dir)
    test_torino(runner, args.cache_dir)
    return 0 if runner.summary() else 1


if __name__ == "__main__":
    raise SystemExit(main())
