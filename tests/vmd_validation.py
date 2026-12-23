"""
vmd_validation.py
─────────────────────────────────────────────────────────────────────────────
General sanity check of ``dsp_core.vmd_decomposition``: known amplitudes, a
run-up through a resonance, input checks, and agreement with the published
package ``vmdpy`` 0.2 (test dependency only).  The evidence on measured signals
is ``vmd_real_data_validation.py``.

Units: Hz, s, rev/min, shaft orders; amplitudes in the unit of the input.

USAGE
-----
    python tests/vmd_validation.py --no-show
"""

from __future__ import annotations

import argparse
import os
import sys

import numpy as np

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from vmdpy import VMD  # noqa: E402

from dsp_core.vmd_decomposition import (  # noqa: E402
    SAMPLES_PER_REV,
    compute_order_vmd,
    compute_vmd,
    resample_to_orders,
    speed_at,
)
from tests.envelope_validation import TestRunner  # noqa: E402
from tests.wavelet_validation import raises_value_error  # noqa: E402

FS_HZ = 2048.0
TONES = ((40.0, 1.0), (150.0, 0.4), (420.0, 0.1))  # (Hz, peak)


def tones(n: int = 8192) -> np.ndarray:
    t = np.arange(n) / FS_HZ
    return sum(peak * np.cos(2.0 * np.pi * hz * t + hz) for hz, peak in TONES)


def middle(values: np.ndarray, share: float = 0.1) -> np.ndarray:
    """Leave out both ends, where the mirrored record has a kink."""
    cut = int(share * values.shape[-1])
    return values[..., cut:-cut]


def difference_to_vmdpy(x: np.ndarray, fs: float, n_modes: int, alpha: float) -> float:
    """Largest difference to vmdpy 0.2 in units of the rms, without the line at fs/2.

    ``x`` needs an even length (vmdpy drops the last sample otherwise) and no
    offset.  vmdpy never updates the line at fs/2 but fills it with its neighbour.
    """
    start = 0.5 / n_modes * np.arange(n_modes) * fs  # vmdpy's init=1
    expected, _, omega = VMD(x, alpha, 0.0, n_modes, 0, 1, 0.0)
    expected = expected[np.argsort(omega[-1])]  # vmdpy does not sort
    # vmdpy hands back its second to last iterate: 498 of the 499 it makes with tol=0.
    result = compute_vmd(x, fs, n_modes, alpha, initial=start, tol=0.0, max_iterations=498)
    alternating = (-1.0) ** np.arange(x.size)
    difference = result.modes - expected
    difference -= (difference @ alternating / x.size)[:, None] * alternating
    return float(max(np.abs(difference).max() / x.std(), np.abs(result.centers / fs - np.sort(omega[-1])).max()))


def test_known_tones(runner: TestRunner) -> None:
    noise = 0.01 * np.random.default_rng(1).standard_normal(8191)
    result = compute_vmd(5.0 + tones(8191) + noise, FS_HZ, n_modes=3)
    hz, peaks = np.array(TONES).T
    runner.check("Centres are the tone frequencies, sorted", np.allclose(result.centers, hz, rtol=0.01),
                 np.array2string(result.centers, precision=2))
    amplitude = np.median(np.abs(middle(result.analytic)), axis=1)
    # 1/(1 + alpha d^2) of each filter is 1 only at its centre and lets the neighbours leak by a few 0.1 %.
    runner.check("Amplitudes are the tone peaks", np.allclose(amplitude, peaks, rtol=0.03),
                 np.array2string(amplitude, precision=4))
    runner.check("An odd record keeps its length", result.modes.shape == (3, 8191), str(result.modes.shape))
    runner.check("The offset is not part of a mode", abs(result.modes.mean()) < 1e-3, f"{result.modes.mean():.1e}")
    runner.check("Convergence is reported", result.converged and result.iterations < 500, str(result.iterations))
    runner.check("Too few iterations are reported", not compute_vmd(tones(), FS_HZ, 3, max_iterations=2).converged, "")


def test_properties(runner: TestRunner) -> None:
    for seed in range(5):
        rng = np.random.default_rng(seed)
        x = np.cumsum(rng.standard_normal(1000 + seed)) * 10.0 ** rng.integers(-6, 6)
        gain = -(10.0 ** rng.uniform(-3, 3))
        result, scaled = compute_vmd(x, 1.0, 3), compute_vmd(gain * x, 1.0, 3)
        close = np.allclose(scaled.modes, gain * result.modes, rtol=1e-6, atol=1e-6 * np.abs(gain * x).max())
        runner.check(f"Random record {seed}: scaling the input scales the modes",
                     close and np.allclose(scaled.centers, result.centers, rtol=1e-6), f"gain {gain:.3g}")
        faster = compute_vmd(x, 100.0, 3)
        runner.check(f"Random record {seed}: fs only scales the frequency axis",
                     np.allclose(faster.centers, 100.0 * result.centers) and np.allclose(faster.modes, result.modes), "")


def test_against_vmdpy(runner: TestRunner) -> None:
    x = tones() + 0.05 * np.random.default_rng(2).standard_normal(8192)
    difference = difference_to_vmdpy(x - x.mean(), FS_HZ, 4, 1000.0)
    # Same arithmetic in another order: rounding only.
    runner.check("Modes and centres equal vmdpy 0.2", difference < 1e-9, f"largest difference {difference:.1e}")


def runup(seconds: float = 20.0) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """1X, 2X and 3X of a run-up from 600 to 3600 rpm; 2X passes a resonance at half its 80 Hz speed."""
    t = np.arange(int(FS_HZ * seconds)) / FS_HZ
    shaft_hz = 10.0 + 50.0 * t / seconds
    turns = 10.0 * t + 25.0 * t**2 / seconds
    gain = [1.0 / np.hypot(1.0 - (k * shaft_hz / 80.0) ** 2, 0.06 * k * shaft_hz / 80.0) for k in (1, 2, 3)]
    amplitudes = np.array([0.2, 0.02, 0.01])[:, None] * np.array(gain)
    signal = sum(a * np.cos(2.0 * np.pi * k * turns) for k, a in enumerate(amplitudes, start=1))
    return signal, 60.0 * shaft_hz, amplitudes


def test_runup(runner: TestRunner) -> None:
    signal, rpm, amplitudes = runup()
    noise = 0.02 * np.random.default_rng(1).standard_normal(signal.size)
    result, times, speed = compute_order_vmd(signal + noise, rpm, FS_HZ)
    runner.check("Run-up: modes sit at 1X, 2X, 3X", np.allclose(result.centers, [1, 2, 3], atol=0.05),
                 np.array2string(result.centers, precision=3))
    second = np.abs(result.analytic[1])
    peak = int(np.argmax(np.where((speed > 720) & (speed < 3480), second, 0.0)))
    true_peak = int(np.argmax(amplitudes[1]))
    # A 20 s run-up at 50 rpm per 1/3 s; the filter is about one revolution long.
    runner.check("Run-up: 2X peaks at half the resonance speed", abs(speed[peak] - rpm[true_peak]) < 25.0,
                 f"{speed[peak]:.0f} rpm, true {rpm[true_peak]:.0f}")
    runner.check("Run-up: height of the 2X peak", abs(second[peak] / amplitudes[1].max() - 1.0) < 0.05,
                 f"{second[peak]:.4f}, true {amplitudes[1].max():.4f}")
    runner.check("Times and speeds belong to the angle samples",
                 np.allclose(np.interp(times, np.arange(rpm.size) / FS_HZ, rpm), speed, rtol=1e-6)
                 and result.modes.shape == (3, times.size), f"{times.size} samples")

    turns = np.concatenate([[0.0], np.cumsum(0.5 * (rpm[1:] + rpm[:-1]))]) / 60.0 / FS_HZ
    for order, expected in ((7, 1.0), (14, 0.0)):  # 14X would fold onto 2X at 16 samples per revolution
        in_angle, _, _ = resample_to_orders(np.cos(2.0 * np.pi * order * turns), rpm, FS_HZ, max_order=7.5)
        angle = 2.0 * np.pi * np.arange(in_angle.size) / SAMPLES_PER_REV
        shown = min(order, SAMPLES_PER_REV - order)
        read = abs(2.0 * np.mean(middle(in_angle * np.exp(-1j * shown * angle))))
        # Cubic interpolation costs under 1 % at 7X, 420 Hz of 2048 Hz.
        runner.check(f"Resampling: {order}X reads {expected:g} at {shown}X", abs(read - expected) < 0.01, f"{read:.4f}")


def test_speed_channel(runner: TestRunner) -> None:
    """A speed channel with its own sampling frequency is read at the times of the vibration samples."""
    rpm = 1200.0 + 100.0 * np.arange(101) / 10.0  # 10 Hz, 0 to 10 s
    times = 2.0 + np.arange(4096) / 1024.0
    read = speed_at(times, rpm, 10.0)
    runner.check("Speed is read at the sample times", np.allclose(read, 1200.0 + 100.0 * times), f"{read[[0, -1]]}")
    with_gap = rpm.copy()
    with_gap[80] = np.nan
    runner.check("A gap outside the window does not matter", np.array_equal(speed_at(times, with_gap, 10.0), read), "")
    # Two channels of one recording can end a fraction of a sample apart.
    end = speed_at(np.array([9.9, 10.05]), rpm, 10.0)
    runner.check("Less than one sample past the end holds the last speed", np.allclose(end, [2190.0, 2200.0]), str(end))
    with_gap[40] = np.nan
    cases = (("gap inside the window", with_gap, 10.0, "NaN"), ("speed record too short", rpm, 20.0, "ends at"),
             ("empty speed record", rpm[:0], 10.0, "empty"), ("speed fs of zero", rpm, 0.0, "fs"))
    for name, values, fs, text in cases:
        runner.check(f"Rejected: {name}", *raises_value_error(lambda v=values, f=fs: speed_at(times, v, f), text))


def test_noise_and_zero_modes(runner: TestRunner) -> None:
    result = compute_vmd(np.cos(0.3 * np.arange(400)), 1.0, 3)
    finite = np.all(np.isfinite(result.analytic)) and np.all(np.isfinite(result.centers))
    runner.check("More modes than components stays finite", finite, str(result.centers))
    impulse = np.zeros(300)
    impulse[150] = 1.0
    result = compute_vmd(impulse, 1.0, 5)
    runner.check("A single impulse stays finite", bool(np.all(np.isfinite(result.modes))), str(result.centers))


def test_bad_input(runner: TestRunner) -> None:
    x = tones()
    gap = np.where(np.arange(x.size) == 100, np.nan, x)
    rpm = np.full(x.size, 1800.0)
    stop = np.where(np.arange(x.size) == 100, 0.0, rpm)
    cases = {
        "NaN sample": (lambda: compute_vmd(gap, FS_HZ), "NaN"),
        "empty record": (lambda: compute_vmd([], FS_HZ), "at least one sample"),
        "15 samples": (lambda: compute_vmd(x[:15], FS_HZ), "at least 16 samples"),
        "constant record": (lambda: compute_vmd(np.full(100, 3.3), FS_HZ), "constant"),
        "fs = 0": (lambda: compute_vmd(x, 0.0), "sampling frequency"),
        "no mode": (lambda: compute_vmd(x, FS_HZ, 0), "n_modes"),
        "more modes than bins": (lambda: compute_vmd(x[:16], FS_HZ, 9), "n_modes"),
        "alpha = 0": (lambda: compute_vmd(x, FS_HZ, alpha=0.0), "alpha"),
        "alpha = NaN": (lambda: compute_vmd(x, FS_HZ, alpha=float("nan")), "alpha"),
        "no iteration": (lambda: compute_vmd(x, FS_HZ, max_iterations=0), "max_iterations"),
        "wrong number of start values": (lambda: compute_vmd(x, FS_HZ, 3, initial=[1.0, 2.0]), "initial"),
        "start value above Nyquist": (lambda: compute_vmd(x, FS_HZ, 1, initial=[2000.0]), "initial"),
        "reversed band": (lambda: compute_vmd(x, FS_HZ, 1, band=(300.0, 200.0)), "band"),
        "band without a spectrum line": (lambda: compute_vmd(x[:64], 1.0, 1, band=(0.1001, 0.1002)), "band"),
        "speed is zero once": (lambda: resample_to_orders(x, stop, FS_HZ, 3.5), "above zero"),
        "speed is NaN": (lambda: resample_to_orders(x, rpm * np.nan, FS_HZ, 3.5), "NaN"),
        "speed of another length": (lambda: resample_to_orders(x, rpm[:-1], FS_HZ, 3.5), "same length"),
        "under 4 revolutions": (lambda: resample_to_orders(x[:200], rpm[:200], FS_HZ, 3.5), "revolutions"),
        "fs too low for the orders": (lambda: resample_to_orders(x, 40.0 * rpm, FS_HZ, 3.5), "order"),
        "no order mode": (lambda: compute_order_vmd(x, rpm, FS_HZ, 0), "n_modes"),
        "eight order modes": (lambda: compute_order_vmd(x, rpm, FS_HZ, 8), "order"),
        "orders above the angle grid": (lambda: resample_to_orders(x, rpm, FS_HZ, 9.0), "order"),
        "speed from near standstill": (
            lambda: resample_to_orders(x, np.linspace(1e-3, 9000.0, x.size), FS_HZ, 3.5), "lowest speed"),
    }
    for name, (call, text) in cases.items():
        runner.check(f"Rejected: {name}", *raises_value_error(call, text))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    parser.add_argument("--no-show", action="store_true", help="accepted for suite consistency; no figures are made")
    parser.parse_args()
    runner = TestRunner()
    for test in (test_known_tones, test_properties, test_against_vmdpy, test_runup, test_speed_channel, test_noise_and_zero_modes,
                 test_bad_input):
        print(f"\n{test.__name__}")
        test(runner)
    return 0 if runner.summary() else 1


if __name__ == "__main__":
    raise SystemExit(main())
