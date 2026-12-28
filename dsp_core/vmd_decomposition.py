"""
Variational mode decomposition (VMD) in time or in shaft angle.

Backend only: no Qt, no plotting and no application state.

Units: frequencies in the unit of ``fs`` (Hz, or shaft orders when ``fs`` is in
samples per revolution), times in s, speeds in rev/min; modes keep the unit of
the input and ``abs(analytic)`` is a peak amplitude.

References (keys of docs/references.bib)
----------------------------------------
- [Dragomiretskiy2014] K. Dragomiretskiy and D. Zosso, "Variational mode
  decomposition", IEEE Trans. Signal Process. 62(3), 2014, 531-544,
  doi:10.1109/TSP.2013.2288675 (Algorithm 2 with tau = 0, so that noise is
  left out of the modes instead of being forced into them).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike, NDArray
from scipy import signal as sp_signal

from dsp_core.envelope_kurtogram import _as_clean_1d, _validate_fs
from rotating_machinery_core import resample_to_angle_domain

__all__ = ["SAMPLES_PER_REV", "VmdResult", "compute_order_vmd", "compute_vmd", "resample_to_orders", "speed_at"]

SAMPLES_PER_REV = 16
MIN_SAMPLES = 16
MIN_REVOLUTIONS = 4.0
MAX_ANGLE_SAMPLES = 20_000_000  # about 0.5 GB of work arrays


@dataclass(frozen=True)
class VmdResult:
    """Modes sorted by centre frequency."""

    analytic: NDArray[np.complex128]  # (n_modes, n_samples)
    centers: NDArray[np.float64]  # (n_modes,), unit of fs
    iterations: int
    converged: bool

    @property
    def modes(self) -> NDArray[np.float64]:
        return self.analytic.real


def compute_vmd(signal: ArrayLike, fs: float, n_modes: int = 5, alpha: float = 1000.0, *,
                initial: Sequence[float] | None = None, band: tuple[float, float] | None = None,
                tol: float = 1e-7, max_iterations: int = 500) -> VmdResult:
    """Split ``signal`` into ``n_modes`` narrow-band modes (mean removed first).

    ``alpha`` is the bandwidth penalty: a mode passes half the amplitude at
    fs/sqrt(alpha) from its centre.  ``initial`` gives the start values of the
    centres (default: the largest spectral peaks) and ``band`` the range that is
    decomposed (default 0..fs/2); both in the unit of ``fs``.  Iteration stops when
    the relative change of the mode energies, summed over the modes, is below ``tol``.
    """
    x, fs = _as_clean_1d(signal, name="signal"), _validate_fs(fs)
    if x.size < MIN_SAMPLES:
        raise ValueError(f"VMD needs at least {MIN_SAMPLES} samples, got {x.size}")
    if np.ptp(x) == 0.0:
        raise ValueError("signal is constant, there is nothing to decompose")
    if not np.isfinite(alpha) or alpha <= 0.0:
        raise ValueError(f"alpha must be a positive number, got {alpha}")
    if max_iterations < 1:
        raise ValueError(f"max_iterations must be at least 1, got {max_iterations}")
    low, high = (0.0, 0.5) if band is None else (band[0] / fs, band[1] / fs)
    if not 0.0 <= low < high <= 0.5:
        raise ValueError(f"band must satisfy 0 <= low < high <= fs/2, got {band}")

    half = x.size // 2
    x = x - x.mean()
    mirrored = np.concatenate([x[:half][::-1], x, x[-half:][::-1]])
    spectrum = np.fft.rfft(mirrored)
    freqs = np.arange(spectrum.size) / mirrored.size
    inside = slice(*np.searchsorted(freqs, [low, np.nextafter(high, 1.0)]))
    lines = freqs[inside].size
    if not 1 <= n_modes <= lines // 2:  # mirroring doubles the number of lines
        raise ValueError(f"n_modes must be 1 to {lines // 2} for the {lines} spectrum lines in the band, got {n_modes}")
    if initial is None:
        start = _spectral_peaks(np.abs(spectrum[inside]), freqs[inside], n_modes, 1.0 / np.sqrt(alpha))
    else:
        start = np.asarray(initial, dtype=np.float64) / fs
        if start.shape != (n_modes,) or not np.all((start >= low) & (start <= high)):
            raise ValueError(f"initial needs {n_modes} centres inside the band, got {initial}")

    parts, centers, iterations, converged = _iterate(
        spectrum[inside], freqs[inside], start, float(alpha), tol, max_iterations)

    analytic = np.empty((n_modes, x.size), dtype=np.complex128)
    one_sided = np.zeros(mirrored.size, dtype=np.complex128)
    weight = np.where((freqs == 0.0) | (freqs == 0.5), 1.0, 2.0)[inside]
    order = np.argsort(centers)
    for row, k in enumerate(order):
        one_sided[inside] = weight * parts[k]
        analytic[row] = np.fft.ifft(one_sided)[half:half + x.size]
    return VmdResult(analytic, centers[order] * fs, iterations, converged)


def compute_order_vmd(signal: ArrayLike, rpm: ArrayLike, fs: float, n_modes: int = 3, alpha: float = 10000.0
                      ) -> tuple[VmdResult, NDArray[np.float64], NDArray[np.float64]]:
    """VMD in shaft angle with modes that start at 1X, 2X ... ``n_modes``X.

    Returns the modes (centres in shaft orders) with the time (s) and speed
    (rev/min) of their samples.  A mode passes half the amplitude 16/sqrt(alpha)
    orders from its centre: 0.16 by default.  With the 0.5 of alpha = 1000 a weak
    2X moved onto a strong 3X on measured signals (docs/specs/vmd-tab.md).  Only
    0.5 to ``n_modes`` + 0.5 orders are decomposed, or the last mode would move to
    stronger lines above.
    """
    if n_modes < 1:
        raise ValueError(f"n_modes must be at least 1, got {n_modes}")
    top = n_modes + 0.5
    in_angle, times, speed = resample_to_orders(signal, rpm, fs, top)
    result = compute_vmd(in_angle, SAMPLES_PER_REV, n_modes, alpha, initial=range(1, n_modes + 1), band=(0.5, top))
    return result, times, speed


def speed_at(times: ArrayLike, rpm: ArrayLike, fs_rpm: float) -> NDArray[np.float64]:
    """Read a speed channel (sampling frequency ``fs_rpm``, first sample at 0 s) at ``times`` in s."""
    times, rpm, fs_rpm = np.asarray(times, dtype=np.float64), np.asarray(rpm, dtype=np.float64), _validate_fs(fs_rpm)
    if rpm.size == 0:
        raise ValueError("the RPM record is empty")
    end = (rpm.size - 1) / fs_rpm
    if times[-1] >= end + 1.0 / fs_rpm:
        raise ValueError(f"the RPM record ends at {end:.4g} s but the signal at {times[-1]:.4g} s; "
                         "check the RPM sampling frequency or crop the signal")
    used = slice(int(times[0] * fs_rpm), int(np.ceil(times[-1] * fs_rpm)) + 1)
    if not np.all(np.isfinite(rpm[used])):
        raise ValueError("the RPM record contains NaN or infinite samples in this window; crop to a window without them")
    return np.interp(times, np.arange(rpm.size) / fs_rpm, rpm)


def _spectral_peaks(magnitude: NDArray[np.float64], freqs: NDArray[np.float64], count: int,
                    spacing: float) -> NDArray[np.float64]:
    """Frequencies of the ``count`` largest peaks at least ``spacing`` apart; spread evenly if there are fewer."""
    distance = max(1.0, spacing / (freqs[1] - freqs[0]))
    peaks, _ = sp_signal.find_peaks(magnitude, distance=distance)
    largest = peaks[np.argsort(magnitude[peaks])[::-1][:count]]
    missing = count - largest.size
    spread = freqs[0] + (np.arange(missing) + 0.5) / max(missing, 1) * (freqs[-1] - freqs[0])
    return np.sort(np.concatenate([freqs[largest], spread]))


def _iterate(spectrum: NDArray[np.complex128], freqs: NDArray[np.float64], start: NDArray[np.float64],
             alpha: float, tol: float, max_iterations: int
             ) -> tuple[NDArray[np.complex128], NDArray[np.float64], int, bool]:
    """[Dragomiretskiy2014], Algorithm 2: Wiener filter each mode, then move its centre to its mean frequency."""
    parts = np.zeros((start.size, spectrum.size), dtype=np.complex128)
    powers = np.zeros(start.size)
    centers = start.copy()
    rest = spectrum.copy()  # what no mode explains yet
    for iteration in range(1, max_iterations + 1):
        change = 0.0
        for k in range(start.size):
            rest += parts[k]
            updated = rest / (1.0 + alpha * (freqs - centers[k]) ** 2)
            rest -= updated
            difference = _power(updated - parts[k])
            if difference > 0.0:
                change += difference / powers[k] if powers[k] > 0.0 else np.inf
            power = np.abs(updated) ** 2
            parts[k], powers[k] = updated, power.sum()
            if powers[k] > 0.0:
                centers[k] = freqs @ power / powers[k]
        if change < tol:
            return parts, centers, iteration, True
    return parts, centers, max_iterations, False


def _power(values: NDArray[np.complex128]) -> float:
    return float(np.vdot(values, values).real)


def resample_to_orders(signal: ArrayLike, rpm: ArrayLike, fs: float, max_order: float,
                       samples_per_rev: int = SAMPLES_PER_REV) -> tuple[NDArray[np.float64], NDArray[np.float64], NDArray[np.float64]]:
    """Sample ``signal`` at ``samples_per_rev`` equal shaft angles per revolution.

    ``rpm`` holds the shaft speed at every sample.  Orders up to ``max_order``
    keep their amplitude; higher ones are filtered out before they can fold onto
    them.  Returns the signal, the time (s) and the speed (rev/min) of each
    angle sample.
    """
    x, speed, fs = _as_clean_1d(signal, name="signal"), _as_clean_1d(rpm, name="rpm"), _validate_fs(fs)
    if x.size != speed.size:
        raise ValueError(f"signal and rpm must have the same length, got {x.size} and {speed.size}")
    if speed.min() <= 0.0:
        raise ValueError(f"rpm must be above zero everywhere, lowest value {speed.min():g}")
    if not 0.0 < max_order < samples_per_rev / 2:
        raise ValueError(f"max_order must be between 0 and {samples_per_rev / 2:g}, got {max_order}")
    if max_order * speed.max() / 60.0 > fs / 2.0:
        raise ValueError(f"order {max_order:g} at {speed.max():.0f} rpm lies above half the sampling frequency {fs:g} Hz")
    revolutions = speed.mean() / 60.0 * x.size / fs
    if revolutions < MIN_REVOLUTIONS:
        raise ValueError(f"the record needs at least {MIN_REVOLUTIONS:g} revolutions, got {revolutions:.2f}")
    # A grid as fine as the record at its lowest speed, so that nothing folds before the filter.
    step = int(np.ceil(60.0 * fs / (samples_per_rev * speed.min())))
    if revolutions * samples_per_rev * step > MAX_ANGLE_SAMPLES:
        raise ValueError(f"the lowest speed, {speed.min():g} rpm, is too low for an angle grid; crop the slow part")

    times = np.arange(x.size) / fs
    fine = resample_to_angle_domain(times, x, speed, samples_per_rev=samples_per_rev * step)
    width = (samples_per_rev - 2.0 * max_order) / (samples_per_rev / 2 * step)
    taps, beta = sp_signal.kaiserord(60.0, min(width, 1.0))  # 60 dB: folded orders read below 0.1 %
    lowpass = sp_signal.firwin(taps | 1, 1.0 / step, window=("kaiser", beta)) if step > 1 else [1.0]
    in_angle = sp_signal.resample_poly(fine["x_angle"], 1, step, window=lowpass)
    angle_times = fine["time_at_angle"][::step]
    return in_angle, angle_times, np.interp(angle_times, times, speed)
