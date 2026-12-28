"""
Continuous and discrete wavelet analysis for TRDSP.

Backend only: no Qt, no plotting and no application state, so it can be called
from PlotWorker threads and from ``wavelet_validation_v2.py`` alike.

Units: frequencies in Hz, times in s; magnitudes keep the unit of the input
(CWT magnitudes are peak amplitudes: a sine of peak A reads A).

References
----------
- I. Daubechies, "Ten Lectures on Wavelets", SIAM, 1992.
- C. Torrence and G. P. Compo, "A practical guide to wavelet analysis", Bull.
  Am. Meteorol. Soc. 79(1), 1998, 61-78,
  doi:10.1175/1520-0477(1998)079<0061:APGTWA>2.0.CO;2 (CWT as a product in the
  frequency domain).
- Y. Liu, X. San Liang and R. H. Weisberg, "Rectification of the bias in the
  wavelet power spectrum", J. Atmos. Ocean. Technol. 24(12), 2007, 2093-2102,
  doi:10.1175/2007JTECHO511.1 (division by scale, so that equal sines read equal).
- S. Mallat, "A theory for multiresolution signal decomposition: the wavelet
  representation", IEEE Trans. PAMI 11(7), 1989.
- D. L. Donoho and I. M. Johnstone, "Ideal spatial adaptation by wavelet
  shrinkage", Biometrika 81(3), 1994 (universal threshold).
- D. L. Donoho and I. M. Johnstone, "Adapting to unknown smoothness via wavelet
  shrinkage", J. Am. Stat. Assoc. 90(432), 1995 (SURE).
- S. G. Chang, B. Yu and M. Vetterli, "Adaptive wavelet thresholding for image
  denoising and compression", IEEE Trans. Image Process. 9(9), 2000 (BayesShrink).
"""

import os
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pywt
from scipy.fft import ifft, next_fast_len, rfft, rfftfreq

from dsp_core.envelope_kurtogram import _as_clean_1d, _validate_fs


# ═════════════════════════════════════════════════════════════════════════════
# SECTION 1 — CWT IMPLEMENTATION (with MATLAB-style auto scale selection)
# ═════════════════════════════════════════════════════════════════════════════

def auto_cwt_frequencies(fs, signal_length, wavelet='cmor1.5-1.0',
                         voices_per_octave=10,
                         f_min=None, f_max=None,
                         nyquist_fraction=0.8,
                         min_cycles_in_signal=4.0):
    """
    Compute a logarithmic CWT frequency grid, MATLAB-style.

    MATLAB's cwt() function (R2016+) automatically selects scales using
    cwtfilterbank, with these key principles:
        - Logarithmic spacing in scale (equivalent to log spacing in freq).
        - "Voices per octave" parameter controls density (default 10).
        - Upper frequency bound = some fraction of Nyquist (avoid aliasing).
        - Lower frequency bound determined by signal length (the wavelet at
          the largest scale must fit several cycles in the signal duration).

    This function replicates that logic using PyWavelets primitives.

    Parameters
    ----------
    fs : float
        Sampling frequency in Hz.
    signal_length : int
        Number of samples in the signal.
    wavelet : str
        Mother wavelet identifier (passed to pywt.central_frequency).
    voices_per_octave : int
        Frequency grid density. MATLAB default is 10. Higher = denser grid,
        slower computation, smoother scalogram. Lower = sparser, faster.
        For run-up / coast-down vibration analysis, 8–16 is typical.
    f_min, f_max : float or None
        Optional manual bounds (Hz). If None, computed automatically.
    nyquist_fraction : float
        Upper frequency safety margin. 0.8 means f_max = 0.8 * fs / 2.
        Stays below Nyquist to avoid wavelet aliasing artifacts.
    min_cycles_in_signal : float
        How many cycles of the lowest frequency must fit in the signal.
        MATLAB-style choice is 4–8. Larger = more conservative lower bound.

    Returns
    -------
    freqs : 1-D array
        Frequencies in Hz, sorted ascending, log-spaced.
    """
    fs = _validate_fs(fs)
    if voices_per_octave < 1:
        raise ValueError(f"voices_per_octave must be >= 1, got {voices_per_octave}")
    if signal_length < 1:
        raise ValueError("signal must contain at least one sample")
    duration = signal_length / fs

    if f_max is None:
        f_max = nyquist_fraction * fs / 2.0

    if f_min is None:
        # The wavelet at the lowest frequency must fit at least
        # `min_cycles_in_signal` cycles in the signal duration.
        f_min = min_cycles_in_signal / duration

    if f_min >= f_max:
        raise ValueError(
            f"Computed f_min ({f_min:.4f} Hz) >= f_max ({f_max:.4f} Hz). "
            f"Signal is too short or sampling rate is too low for the "
            f"requested frequency range."
        )

    # Logarithmic grid with `voices_per_octave` points per doubling
    n_octaves = np.log2(f_max / f_min)
    n_freqs = int(np.ceil(n_octaves * voices_per_octave)) + 1

    freqs = f_min * 2.0 ** (np.arange(n_freqs) / voices_per_octave)
    freqs = freqs[freqs <= f_max]

    return freqs


def compute_cwt_scalogram(signal, fs, freqs_of_interest=None,
                          wavelet='cmor1.5-1.0',
                          voices_per_octave=10,
                          max_columns=None):
    """
    Compute the calibrated magnitude of the complex Morlet wavelet transform.

    Each row is the inverse FFT of the signal spectrum times the wavelet's
    closed-form response (Torrence & Compo 1998, eq. 4).  For 'cmorB-C',
    psi(t) = exp(2 pi i C t - t^2/B) / sqrt(pi B), the row at frequency f is

        gain(nu) = 2 exp(-B (pi C (nu/f - 1))^2),   nu >= 0

    The factor 2 over the positive frequencies and the division by scale
    (Liu et al. 2007) make a sine of peak A read A at every frequency.
    ``pywt.cwt`` is not used: it reads sqrt(scale)/2 times the amplitude, and its
    tabulated wavelet responds again at multiples of the row frequency, so
    high-frequency content shows up in the low-frequency rows.

    Parameters
    ----------
    signal : 1-D array
        Input time-domain signal.
    fs : float
        Sampling frequency in Hz.
    freqs_of_interest : 1-D array or None
        Row frequencies (Hz).  None = log-spaced grid of auto_cwt_frequencies().
    wavelet : str
        Complex Morlet name; other families have no calibrated amplitude:
            'cmor1.0-1.0' : Sharper in time, for impacts.
            'cmor1.5-1.0' : Balanced.
            'cmor1.5-3.0' : Sharper in frequency, for tones and orders.
        The row at f has a relative bandwidth (standard deviation) of
        1 / (pi C sqrt(2 B)) = 0.23, 0.18 and 0.06.
    voices_per_octave : int
        Used only when freqs_of_interest is None. MATLAB default = 10.
    max_columns : int or None
        Limit on the number of time columns.  Longer records are reduced by peak
        hold, so a short impact keeps its height.  None keeps every sample.

    Returns
    -------
    frequencies : 1-D array
        Row frequencies (Hz), ascending.
    times : 1-D array
        Column times (s); with peak hold, the centre of each column.
    magnitude : 2-D array, shape (n_freqs, n_columns)
        Peak amplitude in the unit of ``signal``.  Within about one wavelet
        length of the record ends the reading is too low (nothing beyond them),
        and a signal cut off there leaves a trace in the low-frequency rows.
        The mean is removed first; it would be a step at both ends.
    """
    x = _as_clean_1d(signal, name="signal")
    fs = _validate_fs(fs)
    mother = pywt.ContinuousWavelet(wavelet)
    if mother.short_family_name != "cmor":
        raise ValueError(f"wavelet must be a complex Morlet 'cmorB-C', got {wavelet!r}")
    bandwidth, center = mother.bandwidth_frequency, mother.center_frequency
    if max_columns is not None and max_columns < 1:
        raise ValueError(f"max_columns must be >= 1, got {max_columns}")

    if freqs_of_interest is None:
        freqs = auto_cwt_frequencies(fs, x.size, wavelet=wavelet, voices_per_octave=voices_per_octave)
    else:
        freqs = np.sort(np.atleast_1d(np.asarray(freqs_of_interest, dtype=np.float64)))
    if not (freqs[0] > 0.0 and freqs[-1] <= 0.5 * fs):  # written so that NaN fails too
        raise ValueError(f"CWT frequencies must lie above 0 and up to Nyquist ({0.5 * fs:g} Hz)")

    # Zero padding of 4 sqrt(B) scales: |psi| has fallen to exp(-16), so the record ends cannot wrap around.
    tail = int(np.ceil(4.0 * np.sqrt(bandwidth) * center / freqs[0] * fs))
    hold = 1 if max_columns is None else 2 ** max(0, int(np.ceil(np.log2(x.size / max_columns))))
    nfft = hold * next_fast_len(-(-(x.size + tail) // hold))
    spectrum = rfft(x - x.mean(), nfft)
    nu = rfftfreq(nfft, 1.0 / fs)
    starts = np.arange(0, x.size, hold)

    magnitude = np.empty((freqs.size, starts.size))

    def fill(row, f):
        # A row holds nothing above ~2 f, so 8 f samples per second lose under 0.5 % of a peak (speed only).
        step = min(hold, 2 ** int(np.log2(max(1.0, fs / (8.0 * f)))))
        n_row = nfft // step
        gain = 2.0 * np.exp(-bandwidth * (np.pi * center * (nu[:n_row] / f - 1.0)) ** 2)
        envelope = np.abs(ifft(spectrum[:n_row] * gain, n_row))[:-(-x.size // step)] / step
        row[:] = np.maximum.reduceat(envelope, starts // step)

    # shortcut: four threads, each holds arrays as long as the record; raise it if memory allows.
    with ThreadPoolExecutor(min(4, os.cpu_count() or 1)) as pool:
        list(pool.map(fill, magnitude, freqs))
    times = (starts + 0.5 * (np.minimum(hold, x.size - starts) - 1)) / fs
    return freqs, times, magnitude


def extract_cwt_ridge(freqs, times, magnitude):
    """
    Extract the dominant frequency ridge from a CWT scalogram.

    For each time sample, find the frequency with maximum magnitude.
    Used to validate that CWT tracks a chirp's instantaneous frequency.
    """
    idx = np.argmax(magnitude, axis=0)
    return freqs[idx]


# ═════════════════════════════════════════════════════════════════════════════
# SECTION 2 — DWT IMPLEMENTATION (with three threshold methods)
# ═════════════════════════════════════════════════════════════════════════════

def compute_dwt_multilevel(signal, wavelet='db4', level=None, mode='symmetric'):
    """
    Multi-level Discrete Wavelet Transform decomposition.

    PARAMETER GUIDANCE (from MATLAB Wavelet Toolbox documentation):

    Wavelet family by application:
        Mechanical vibration (rotating machinery)  : 'db4', 'db6', 'db8'
        Bearing fault detection                    : 'db4', 'sym4', level 4-6
        AE / composite damage                      : 'db8', 'sym8', level 5-7
        Smooth signals, clean baseline             : 'sym4', 'coif2'
        Edge-sensitive (image / strain field)      : 'bior4.4', 'bior6.8'

    Mode (boundary extension):
        'symmetric' (default) ↔ MATLAB 'sym' = half-point symmetric.
        Identical results between PyWavelets and MATLAB with this default.

    Level:
        None = pywt.dwt_max_level(N, filter_len), same as MATLAB wmaxlev.

    Returns
    -------
    coeffs : list
        [cA_N, cD_N, cD_{N-1}, ..., cD_1] where cA_N is the deepest
        approximation and cD_k is the detail at level k.
    """
    signal = _as_clean_1d(signal, name="signal")
    max_level = pywt.dwt_max_level(signal.size, pywt.Wavelet(wavelet).dec_len)
    if level is None:
        level = max_level
    elif not 1 <= level <= max_level:
        raise ValueError(f"DWT level must be 1 to {max_level} for {signal.size} samples with {wavelet}, got {level}")
    return pywt.wavedec(signal, wavelet, level=level, mode=mode)


def dwt_band_frequencies(fs, level, max_level):
    """
    Frequency bands (Hz) covered by each DWT level.

    DWT splits frequency dyadically:
        D_k band: [fs/2^(k+1), fs/2^k]
        A_N band: [0, fs/2^(N+1)]   (deepest approximation)
    """
    bands = []
    f_hi = fs / (2 ** (max_level + 1))
    bands.append((f'A{max_level}', 0.0, f_hi))
    for k in range(max_level, 0, -1):
        f_lo = fs / (2 ** (k + 1))
        f_hi = fs / (2 ** k)
        bands.append((f'D{k}', f_lo, f_hi))
    return bands


def compute_dwt_band_energies(coeffs):
    """
    Energy (sum of squared coefficients) in each DWT band.

    The bands add up to the signal energy only for an orthogonal wavelet and
    coefficients made with mode='periodization'.  The other modes extend the
    record, which adds energy, most of it to the lowest band (about 5 % for a
    tone of 16384 samples, 'sym8', 6 levels).
    """
    return np.array([np.sum(c ** 2) for c in coeffs])


# ─────────────────────────────────────────────────────────────────────────────
# DENOISING — three threshold methods (matches MATLAB wdenoise modes)
# ─────────────────────────────────────────────────────────────────────────────

def _estimate_noise_sigma_mad(coeffs):
    """
    Robust noise standard deviation estimate via Median Absolute Deviation
    on the FINEST-SCALE detail coefficients.

    This is the same approach used by MATLAB's wnoisest. The finest detail
    band is dominated by noise for most physical signals, so its MAD is a
    reliable noise estimator that is insensitive to coherent signal content.

    The factor 0.6745 normalizes MAD to standard deviation for Gaussian noise:
        sigma = median(|c|) / Phi^{-1}(0.75) = median(|c|) / 0.6745
    """
    return np.median(np.abs(coeffs[-1])) / 0.6745


def _threshold_universal(coeffs, sigma):
    """
    Donoho-Johnstone universal threshold: T = sigma * sqrt(2 * ln(N)).

    Applied uniformly to all detail levels. Aggressive denoising,
    optimal for white Gaussian noise on length-N signals but can
    over-shrink narrow-band coherent content.

    MATLAB wdenoise equivalent: ThresholdRule='Soft', NoiseEstimate='LevelDependent'
    is similar but uses per-level sigma; this is the global-N variant.
    """
    N = sum(c.size for c in coeffs[1:])  # total detail coefficients
    T = sigma * np.sqrt(2.0 * np.log(max(N, 2)))
    return [T] * (len(coeffs) - 1)


def _threshold_level_adaptive(coeffs, sigma):
    """
    Level-dependent universal threshold:
        T_k = sigma * sqrt(2 * ln(N_k))   for level k
    where N_k is the number of coefficients at that level.

    Less aggressive than universal at coarser scales because those levels
    have fewer coefficients, so threshold is smaller. Preserves coherent
    narrow-band signal energy better than pure universal.

    MATLAB equivalent: ThresholdRule='Soft' with default level-dependent mode.
    """
    thresholds = []
    for c in coeffs[1:]:
        N_k = max(c.size, 2)
        T_k = sigma * np.sqrt(2.0 * np.log(N_k))
        thresholds.append(T_k)
    return thresholds


def _threshold_sure(coeffs, sigma):
    """
    SURE (Stein's Unbiased Risk Estimator) threshold, per level.

    For each detail level k, find the threshold T that minimizes
    Stein's unbiased risk estimate:
        SURE(T, x) = N - 2 * |{i : |x_i| <= T}| + sum_i min(x_i^2, T^2)
    where x = c_k / sigma is the standardized detail vector.

    SURE adapts to the data: when signal-to-noise is high, it picks a
    small threshold (preserve signal); when SNR is low, it picks a large
    threshold (suppress noise). Less aggressive than universal — often
    preserves weak transients better.

    MATLAB equivalent: ThresholdRule='Soft', DenoisingMethod='SURE'.
    """
    thresholds = []
    for c in coeffs[1:]:
        c_norm = np.asarray(c, dtype=np.float64).ravel() / max(sigma, 1e-12)
        N_k = c_norm.size
        if N_k < 2:
            thresholds.append(0.0)
            continue

        # Sort squared coefficients ascending
        c_sq_sorted = np.sort(c_norm ** 2)
        cumsum = np.cumsum(c_sq_sorted)

        # Candidate thresholds are sqrt of sorted squared coefficients
        # For each candidate t = sqrt(c_sq_sorted[i]):
        #   SURE = N_k - 2 * (i + 1) + cumsum[i] + (N_k - i - 1) * t^2
        i = np.arange(N_k)
        risks = (N_k - 2.0 * (i + 1) + cumsum
                  + (N_k - i - 1) * c_sq_sorted)

        # Numerical safeguard: SURE not reliable when signal is very sparse
        # In that case fall back to universal threshold (Donoho's hybrid SURE)
        sparsity = np.sum(c_norm ** 2 - 1.0) / N_k
        threshold_universal = np.sqrt(2.0 * np.log(N_k))

        if sparsity < (np.log2(N_k)) ** 1.5 / np.sqrt(N_k):
            T_k = threshold_universal
        else:
            best_idx = int(np.argmin(risks))
            T_k = np.sqrt(c_sq_sorted[best_idx])
            T_k = min(T_k, threshold_universal)

        thresholds.append(T_k * sigma)
    return thresholds


def _threshold_bayesshrink(coeffs, sigma):
    """
    BayesShrink threshold, per level.

    Assumes detail coefficients are zero-mean Gaussian with sub-band
    variance sigma_x^2. The Bayesian-optimal soft threshold is:
        T_k = sigma_noise^2 / sigma_x
    where:
        sigma_x = sqrt( max(0, sigma_obs^2 - sigma_noise^2) )
        sigma_obs = std(c_k)

    Originally proposed for image denoising (Chang, Yu & Vetterli, 2000),
    but works very well for multi-band vibration signals because each
    band gets its own threshold based on its observed energy.

    MATLAB equivalent: ThresholdRule='Soft', DenoisingMethod='BlockJS'
    is conceptually similar; true BayesShrink available in Image Processing
    Toolbox wdenoise2 for images.
    """
    thresholds = []
    sigma_n_sq = sigma ** 2

    for c in coeffs[1:]:
        c = np.asarray(c, dtype=np.float64).ravel()
        if c.size == 0:
            thresholds.append(0.0)
            continue

        sigma_obs_sq = np.mean(c ** 2)
        sigma_x = np.sqrt(max(0.0, sigma_obs_sq - sigma_n_sq))

        if sigma_x < 1e-12:
            # Sub-band is pure noise — use maximum (universal) threshold
            T_k = sigma * np.sqrt(2.0 * np.log(max(c.size, 2)))
        else:
            T_k = sigma_n_sq / sigma_x

        thresholds.append(T_k)
    return thresholds


def dwt_denoise(signal, wavelet='sym8', level=None, mode='soft',
                method='bayesshrink', sigma=None,
                extension_mode='symmetric'):
    """
    Wavelet denoising with selectable threshold method.

    Parameters
    ----------
    signal : 1-D array
    wavelet : str
        Recommended for vibration: 'sym8', 'db8', 'coif2'.
    level : int or None
        DWT depth. None → maximum useful level via pywt.dwt_max_level().
    mode : {'soft', 'hard'}
        Soft: smoother output, biased estimator.
        Hard: preserves sharp transients better, can leave noise spikes.
    method : {'universal', 'level_adaptive', 'sure', 'bayesshrink'}
        Threshold selection rule. See individual functions for details.
        Recommended starting points:
            'universal'      : Aggressive, good for very noisy data
            'level_adaptive' : General purpose default
            'sure'           : Best for weak signals near noise floor
            'bayesshrink'    : Best for multi-band signals (RECOMMENDED for vibration)
    sigma : float or None
        Noise std. None → MAD-estimated from finest detail level.
    extension_mode : str
        Boundary handling. Default 'symmetric' matches MATLAB 'sym'.

    Returns
    -------
    denoised : 1-D array, same length as input
    """
    coeffs = compute_dwt_multilevel(signal, wavelet, level, mode=extension_mode)

    if sigma is None:
        sigma = _estimate_noise_sigma_mad(coeffs)

    method = str(method).strip().lower()
    if method == 'universal':
        thresholds = _threshold_universal(coeffs, sigma)
    elif method == 'level_adaptive':
        thresholds = _threshold_level_adaptive(coeffs, sigma)
    elif method == 'sure':
        thresholds = _threshold_sure(coeffs, sigma)
    elif method == 'bayesshrink':
        thresholds = _threshold_bayesshrink(coeffs, sigma)
    else:
        raise ValueError(f"Unknown threshold method: {method!r}. "
                         f"Choose from: universal, level_adaptive, sure, bayesshrink")

    # Apply per-level thresholds to detail coefficients (NOT approximation)
    new_coeffs = [coeffs[0]]
    for c, T_k in zip(coeffs[1:], thresholds):
        # pywt.threshold turns a zero coefficient into NaN at threshold 0 (0/0).
        new_coeffs.append(pywt.threshold(c, T_k, mode=mode) if T_k > 0.0 else c)

    denoised = pywt.waverec(new_coeffs, wavelet, mode=extension_mode)

    # waverec may return one extra sample due to filter padding
    return denoised[:np.size(signal)]


__all__ = [
    "auto_cwt_frequencies",
    "compute_cwt_scalogram",
    "extract_cwt_ridge",
    "compute_dwt_multilevel",
    "dwt_band_frequencies",
    "compute_dwt_band_energies",
    "dwt_denoise",
]
