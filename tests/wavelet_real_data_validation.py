"""
wavelet_real_data_validation.py
─────────────────────────────────────────────────────────────────────────────
Check ``dsp_core.wavelet_core`` on the published bearing recordings of
``real_data_validation.py`` (CWRU and Torino; sources and licences there).
This is the main evidence for the Wavelet tab.

Units: Hz, s; acceleration in the unit of the source (CWRU g, Torino m/s^2).

CRITERIA (written before the first run)
---------------------------------------
1. Amplitude: scalogram rows equal the wavelet integral summed directly in the
   time domain, on every kind of recording.
2. CWT: the mean of the rows above 1 kHz, as a function of time, repeats at the
   true fault frequency.  Same decision rule as the envelope test; required for
   the CWRU inner- and outer-race defects at every load.
3. DWT: every CWRU inner- and outer-race recording has more energy per sample in
   D1 (3-6 kHz, where impacts excite the housing) than every healthy recording,
   and the band energies of every recording add up to its own energy within 1 %.
4. Denoising with the defaults of the Wavelet tab loses none of the CWRU inner-
   and outer-race detections of the full-band envelope spectrum.
Ball defects and Torino are printed, not required: known limits of the envelope
route on the same recordings.

USAGE
-----
    python tests/wavelet_real_data_validation.py [--cache-dir DIR]
"""

from __future__ import annotations

import argparse
import os
import sys

import numpy as np

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from dsp_core.wavelet_core import (  # noqa: E402
    auto_cwt_frequencies,
    compute_cwt_scalogram,
    compute_dwt_band_energies,
    compute_dwt_multilevel,
    dwt_denoise,
)
from tests.envelope_validation import TestRunner  # noqa: E402
from tests.real_data_validation import (  # noqa: E402
    TORINO_CHANNELS,
    FloatArray,
    Recording,
    SpectrumMethod,
    cwru_recordings,
    evaluate,
    full_band_spectrum,
    torino_recordings,
)

DWT_WAVELET, DWT_LEVEL = "sym8", 6  # defaults of the Wavelet tab
REQUIRED_FAULTS = ("inner", "outer")
RULES = ("bayesshrink", "sure", "level_adaptive", "universal")


def cwt_band_spectrum(x: FloatArray, fs: float) -> tuple[FloatArray, FloatArray]:
    """Return the spectrum of the mean scalogram magnitude above 1 kHz."""
    rows = auto_cwt_frequencies(fs, x.size, f_min=1000.0)
    _, _, magnitude = compute_cwt_scalogram(x, fs, rows)
    trace = magnitude.mean(axis=0)
    return np.fft.rfftfreq(x.size, 1.0 / fs), np.abs(np.fft.rfft((trace - trace.mean()) * np.hanning(x.size)))


def denoised_spectrum(rule: str) -> SpectrumMethod:
    return lambda x, fs: full_band_spectrum(dwt_denoise(x, DWT_WAVELET, DWT_LEVEL, method=rule), fs)


def direct_morlet_magnitude(x: FloatArray, fs: float, freq_hz: float, times: FloatArray) -> FloatArray:
    """Return the peak amplitude from the time-domain integral of x with psi of 'cmor1.5-1.0'."""
    u = (np.arange(x.size) / fs - times[:, None]) * freq_hz
    psi = np.exp(-(u**2) / 1.5 - 2j * np.pi * u) / np.sqrt(1.5 * np.pi)
    return np.abs(2.0 * freq_hz / fs * (psi @ x))


def test_amplitude(runner: TestRunner, recordings: list[Recording]) -> None:
    print("\nScalogram rows against the time-domain integral")
    rows = np.array([20.0, 80.0, 320.0, 1280.0])  # below fs/5, where sampling psi adds no error
    for name, _, x, fs, _, _ in recordings:
        x = x[: int(fs)]
        x = x - x.mean()  # as the scalogram does
        _, times, magnitude = compute_cwt_scalogram(x, fs, rows)
        columns = np.arange(0, x.size, x.size // 40)
        direct = np.array([direct_morlet_magnitude(x, fs, f, times[columns]) for f in rows])
        error = float(np.max(np.abs(magnitude[:, columns] - direct) / magnitude.max(axis=1, keepdims=True)))
        # The sampled psi also passes negative frequencies, by exp(-B (pi C)^2) = 4e-7 of the whole signal;
        # rows are down to about a tenth of the signal, hence 1e-5 of the row maximum.
        runner.check(f"{name}: rows equal the direct integral", error < 1e-5, f"largest difference {error:.1e}")


def test_cwru(runner: TestRunner, recordings: list[Recording]) -> None:
    print("\nCWRU, repetition of the impacts")
    methods = {"cwt > 1 kHz": cwt_band_spectrum, "raw full band": full_band_spectrum}
    methods |= {rule: denoised_spectrum(rule) for rule in RULES}
    found = evaluate(recordings, methods)
    for fault in REQUIRED_FAULTS:
        hits = found["cwt > 1 kHz"][fault]
        runner.check(f"CWT shows the {fault}-race impacts at every load", all(hits), f"{sum(hits)}/{len(hits)}")
        raw, clean = found["raw full band"][fault], found["bayesshrink"][fault]
        runner.check(f"Denoising keeps the {fault}-race detections", all(c or not r for r, c in zip(raw, clean)),
                     f"raw {sum(raw)}/{len(raw)}, denoised {sum(clean)}/{len(clean)}")


def test_dwt_energy(runner: TestRunner, recordings: list[Recording]) -> None:
    print("\nCWRU, DWT D1 energy per sample [g^2]")
    d1: dict[str, list[float]] = {}
    excess = []
    for _, truth, x, _, _, _ in recordings:
        x = x - x.mean()
        energy = compute_dwt_band_energies(compute_dwt_multilevel(x, DWT_WAVELET, DWT_LEVEL, mode="periodization"))
        d1.setdefault(truth, []).append(float(energy[-1] / x.size))
        excess.append(float(energy.sum() / np.sum(x**2) - 1.0))
    runner.check("Band energies add up to the signal energy", max(map(abs, excess)) < 0.01,
                 f"largest difference {max(map(abs, excess)):.1e}")
    for truth, values in d1.items():
        print(f"    {truth:7s} " + " ".join(f"{v:.2e}" for v in values))
    for fault in REQUIRED_FAULTS:
        runner.check(f"D1 energy separates {fault}-race defects from healthy", min(d1[fault]) > max(d1["healthy"]),
                     f"{min(d1[fault]):.2e} > {max(d1['healthy']):.2e}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate the wavelet backend on published recordings")
    parser.add_argument("--no-show", action="store_true", help="Accepted like in the other suites; no figures are made")
    parser.add_argument("--cache-dir", default=os.path.join(REPO_ROOT, "real_data_cache"), help="Folder for the downloads")
    args = parser.parse_args(argv)
    os.makedirs(args.cache_dir, exist_ok=True)

    runner = TestRunner()
    cwru = list(cwru_recordings(args.cache_dir))
    torino = {label: list(torino_recordings(args.cache_dir, ch)) for ch, label in TORINO_CHANNELS.items()}
    first_of_each_type = {r[1]: r for r in reversed(cwru)}
    test_amplitude(runner, [*first_of_each_type.values(), next(iter(torino.values()))[-1]])
    test_cwru(runner, cwru)
    test_dwt_energy(runner, cwru)
    for label, recordings in torino.items():
        print(f"\nTorino {label} (printed only)")
        evaluate(recordings, {"cwt > 1 kHz": cwt_band_spectrum, "raw full band": full_band_spectrum,
                              "bayesshrink": denoised_spectrum("bayesshrink")})
    return 0 if runner.summary() else 1


if __name__ == "__main__":
    raise SystemExit(main())
