"""
envelope_validation.py
─────────────────────────────────────────────────────────────────────────────
Synthetic-signal regression tests for ``dsp_core.envelope_kurtogram``.

USAGE
-----
    python tests/envelope_validation.py             # all tests + figures
    python tests/envelope_validation.py --no-show   # CI / headless
"""

from __future__ import annotations

import argparse
import os
import sys

import numpy as np
import matplotlib

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from dsp_core.envelope_kurtogram import (  # noqa: E402
    compute_envelope_spectrum,
    compute_fast_kurtogram,
    compute_spectral_kurtosis,
    extract_bearing_fault_frequencies,
)


class TestRunner:
    def __init__(self):
        self.results: list[tuple[str, bool, str]] = []

    def check(self, name: str, condition: bool, detail: str = ""):
        tag = "PASS" if bool(condition) else "FAIL"
        msg = f"  [{tag}] {name}"
        if detail:
            msg += f"  ({detail})"
        print(msg)
        self.results.append((name, bool(condition), detail))

    def summary(self) -> bool:
        n_pass = sum(1 for _, ok, _ in self.results if ok)
        n_total = len(self.results)
        print(f"\n{'=' * 70}")
        print(f"  RESULT: {n_pass}/{n_total} tests passed")
        if n_pass == n_total:
            print("  ALL TESTS PASSED.")
        else:
            print("  SOME TESTS FAILED:")
            for name, ok, detail in self.results:
                if not ok:
                    print(f"    - {name}  ({detail})")
        print('=' * 70)
        return n_pass == n_total


def _nearest_peak(freqs: np.ndarray, spec: np.ndarray, fmin: float = 1.0, fmax: float | None = None) -> float:
    mask = freqs >= fmin
    if fmax is not None:
        mask &= freqs <= fmax
    idx = np.flatnonzero(mask)
    if idx.size == 0:
        return float("nan")
    return float(freqs[idx[np.argmax(spec[idx])]])


def test_am_envelope_peak(runner: TestRunner):
    fs = 2000.0
    t = np.arange(0.0, 4.0, 1.0 / fs)
    x = (1.0 + 0.45 * np.cos(2.0 * np.pi * 10.0 * t)) * np.cos(2.0 * np.pi * 100.0 * t)
    out = compute_envelope_spectrum(x, fs)
    peak = _nearest_peak(out["freqs"], out["spectrum"], fmin=2.0, fmax=80.0)
    runner.check(
        "AM signal envelope spectrum peak at modulation frequency",
        abs(peak - 10.0) <= 0.5,
        f"peak={peak:.3f} Hz, expected=10 Hz",
    )
    return out


def test_bearing_outer_race_simulation(runner: TestRunner):
    fs = 12000.0
    t = np.arange(0.0, 3.0, 1.0 / fs)
    fault_hz = 100.0
    carrier_hz = 3000.0
    impulses = np.zeros_like(t)
    impulses[:: int(round(fs / fault_hz))] = 1.0
    resonance = np.exp(-900.0 * t) * np.sin(2.0 * np.pi * carrier_hz * t)
    resonance = resonance[: int(0.04 * fs)]
    x = np.convolve(impulses, resonance, mode="same")
    x += 0.04 * np.random.default_rng(42).standard_normal(t.size)
    out = compute_envelope_spectrum(x, fs, band=(2200.0, 3800.0))
    peak = _nearest_peak(out["freqs"], out["spectrum"], fmin=60.0, fmax=160.0)
    runner.check(
        "Outer-race simulation envelope peak at BPFO-like repetition",
        abs(peak - fault_hz) <= 1.0,
        f"peak={peak:.3f} Hz, expected={fault_hz:.1f} Hz",
    )
    return out, x, fs


def test_kurtogram_selects_impulsive_resonance(runner: TestRunner):
    fs = 12000.0
    t = np.arange(0.0, 2.0, 1.0 / fs)
    fault_hz = 80.0
    resonance_hz = 2600.0
    impulses = np.zeros_like(t)
    impulses[:: int(round(fs / fault_hz))] = 1.0
    n_decay = int(0.035 * fs)
    tau = np.arange(n_decay) / fs
    ring = np.exp(-700.0 * tau) * np.sin(2.0 * np.pi * resonance_hz * tau)
    clean = np.convolve(impulses, ring, mode="same")
    noise = np.random.default_rng(7).standard_normal(t.size)
    # Below about 0.1 noise the broadband onset of each impact is more impulsive away from the
    # resonance, even with ideal FFT bands, so containment is a valid expectation only above that.
    out = compute_fast_kurtogram(clean + 0.15 * noise, fs, n_levels=5)
    best = out["best_band"]
    contains = best["f_low"] <= resonance_hz <= best["f_high"]
    runner.check(
        "Kurtogram optimum band contains impulsive resonance",
        contains,
        f"best=[{best['f_low']:.1f}, {best['f_high']:.1f}] Hz, resonance={resonance_hz:.1f} Hz",
    )
    x = clean + 0.03 * noise
    quiet = compute_fast_kurtogram(x, fs, n_levels=5)["best_band"]
    env = compute_envelope_spectrum(x, fs, band=(quiet["f_low"], quiet["f_high"]))
    peak = _nearest_peak(env["freqs"], env["spectrum"], fmin=5.0, fmax=360.0)
    # The impacts are strictly periodic, so the line must fall within one 0.5 Hz bin.
    runner.check("Kurtogram band of a nearly clean signal still exposes the fault rate", abs(peak - fault_hz) <= 0.5,
                 f"best=[{quiet['f_low']:.0f}, {quiet['f_high']:.0f}] Hz, envelope peak={peak:.1f} Hz")
    return out


def _bearing_signal(fault_hz: float, resonance_hz: float, seed: int, fs: float = 12000.0) -> np.ndarray:
    """2 s of ringing impacts with 0.5 % slip between impacts, in white noise."""
    rng = np.random.default_rng(seed)
    n = int(2.0 * fs)
    tau = np.arange(int(0.05 * fs)) / fs
    ring = np.exp(-700.0 * tau) * np.sin(2.0 * np.pi * resonance_hz * tau)
    x = np.zeros(n)
    t_impact = 0.013
    while t_impact < 2.0 - 0.06:
        i = int(t_impact * fs)
        x[i:i + tau.size] += ring
        t_impact += (1.0 + 0.005 * rng.standard_normal()) / fault_hz
    return x + 0.15 * rng.standard_normal(n)


def test_kurtogram_band_reveals_fault_rate(runner: TestRunner):
    """The point of the kurtogram: demodulating its band must expose the fault line."""
    fs = 12000.0
    for fault_hz, resonance_hz in ((80.0, 2600.0), (100.0, 3000.0), (107.0, 2000.0), (162.0, 3400.0), (60.0, 4500.0)):
        for seed in range(3):
            x = _bearing_signal(fault_hz, resonance_hz, seed, fs)
            best = compute_fast_kurtogram(x, fs, n_levels=5)["best_band"]
            env = compute_envelope_spectrum(x, fs, band=(best["f_low"], best["f_high"]))
            peak = _nearest_peak(env["freqs"], env["spectrum"], fmin=5.0, fmax=4.5 * fault_hz)
            harmonic_error = min(abs(peak - k * fault_hz) for k in (1, 2, 3, 4))
            # 1 Hz = two bins of the 2 s record; the slip smears the line by about one.
            runner.check(
                f"Kurtogram band exposes {fault_hz:.0f} Hz fault at {resonance_hz:.0f} Hz resonance, seed {seed}",
                harmonic_error <= 1.0 and best["f_low"] <= resonance_hz <= best["f_high"],
                f"band=[{best['f_low']:.0f}, {best['f_high']:.0f}] Hz, envelope peak={peak:.1f} Hz",
            )


def test_kurtogram_grid_and_statistics(runner: TestRunner):
    fs = 12000.0
    noise = np.random.default_rng(0).standard_normal(24000)
    out = compute_fast_kurtogram(noise, fs, n_levels=5)
    grid, centers, widths = out["kurtosis_grid"], out["center_freq_grid"], out["bandwidth_grid"]

    expected_levels = [0, 1, np.log2(3), 2, 1 + np.log2(3), 3, 2 + np.log2(3), 4, 3 + np.log2(3), 5]
    runner.check("Kurtogram levels follow the 1/3-binary tree", np.allclose(out["levels"], expected_levels),
                 str(np.round(out["levels"], 2)))
    columns_hz = (np.arange(grid.shape[1]) + 0.5) * 0.5 * fs / grid.shape[1]
    runner.check("Every grid column lies inside the band it shows",
                 bool(np.all(np.abs(columns_hz - centers) < 0.5 * widths)), f"grid={grid.shape}")
    # SK of Gaussian noise is 0; the narrowest band keeps ~740 samples, so sigma = 2/sqrt(740) = 0.07.
    runner.check("White noise has zero median spectral kurtosis", abs(np.median(grid)) < 0.07,
                 f"median={np.median(grid):+.3f}, max={grid.max():.2f}")

    x = _bearing_signal(80.0, 2600.0, 0, fs)
    reference = compute_fast_kurtogram(x, fs, n_levels=4)["kurtosis_grid"]
    scaled = compute_fast_kurtogram(1e-9 * x + 5.0, fs, n_levels=4)["kurtosis_grid"]
    # The 5.0 offset leaves about 1e-6 relative precision in the 1e-9 signal.
    runner.check("Kurtogram ignores signal unit and offset", np.allclose(scaled, reference, atol=1e-4),
                 f"max difference={np.max(np.abs(scaled - reference)):.1e}")

    # One gated burst per level row: the tree must report it at its true frequency.
    t = np.arange(24000) / fs
    worst_hz = 0.0
    for burst_hz in np.arange(200.0, 5900.0, 137.0):
        y = 0.02 * noise
        y[9000:9400] += np.hanning(400) * np.sin(2.0 * np.pi * burst_hz * t[:400])
        kg = compute_fast_kurtogram(y, fs, n_levels=5)
        col = np.argmax(kg["kurtosis_grid"], axis=1)
        row = np.arange(col.size)
        gap = np.abs(kg["center_freq_grid"][row, col] - burst_hz) - 0.5 * kg["bandwidth_grid"][row, col]
        worst_hz = max(worst_hz, float(gap.max()))
    # The 400-sample Hann burst is 4 * fs / 400 = 120 Hz wide, so half of it may sit across a band edge.
    runner.check("Burst is found in its own band at every level", worst_hz <= 60.0, f"worst miss={worst_hz:.1f} Hz")

    flat = compute_fast_kurtogram(np.full(24000, 3.0), fs, n_levels=5)
    runner.check("Constant signal gives an all-zero kurtogram", not np.any(flat["kurtosis_grid"]))
    runner.check("Shortest record allowed for 5 levels is analysed",
                 np.all(np.isfinite(compute_fast_kurtogram(noise[:4096], fs, n_levels=5)["kurtosis_grid"])))


def test_spectral_kurtosis_transient_band(runner: TestRunner):
    fs = 8000.0
    t = np.arange(0.0, 2.0, 1.0 / fs)
    x = 0.05 * np.random.default_rng(13).standard_normal(t.size)
    idx = int(0.9 * fs)
    burst_t = np.arange(int(0.08 * fs)) / fs
    x[idx:idx + burst_t.size] += 2.5 * np.hanning(burst_t.size) * np.sin(2.0 * np.pi * 1200.0 * burst_t)
    out = compute_spectral_kurtosis(x, fs, nperseg=512, noverlap=384)
    peak = float(out["freqs"][np.argmax(out["spectral_kurtosis"])])
    runner.check(
        "Spectral kurtosis localizes transient burst band",
        abs(peak - 1200.0) <= 100.0,
        f"peak={peak:.1f} Hz, expected≈1200 Hz",
    )
    return out


def test_bearing_fault_frequency_formulas(runner: TestRunner):
    freqs = extract_bearing_fault_frequencies(
        rpm=1800.0,
        n_balls=8,
        d_ball=10.0,
        d_pitch=50.0,
        contact_angle=0.0,
    )
    runner.check("BPFO formula", abs(freqs["BPFO"] - 96.0) < 1e-9, f"BPFO={freqs['BPFO']:.6f}")
    runner.check("BPFI formula", abs(freqs["BPFI"] - 144.0) < 1e-9, f"BPFI={freqs['BPFI']:.6f}")
    runner.check("BSF formula", abs(freqs["BSF"] - 72.0) < 1e-9, f"BSF={freqs['BSF']:.6f}")
    runner.check("FTF formula", abs(freqs["FTF"] - 12.0) < 1e-9, f"FTF={freqs['FTF']:.6f}")


def test_band_is_reported_as_used(runner: TestRunner):
    fs = 51200.0
    x = np.sin(200.0 * np.arange(8192) / fs)
    got = compute_envelope_spectrum(x, fs, (200.0, 30000.0))["band"]
    runner.check("A band that ends above fs / 2 is reported up to fs / 2", got == (200.0, 25600.0), str(got))
    got = compute_envelope_spectrum(x, fs, (200.0, 20000.0))["band"]
    runner.check("A band below fs / 2 is reported as given", got == (200.0, 20000.0), str(got))


def test_edge_cases(runner: TestRunner):
    for name, func in [
        ("Envelope rejects NaN", lambda: compute_envelope_spectrum([1.0, np.nan, 2.0], 1000.0)),
        ("Envelope rejects empty input", lambda: compute_envelope_spectrum([], 1000.0)),
        ("Kurtogram rejects too-short input", lambda: compute_fast_kurtogram(np.ones(8), 1000.0)),
        ("Kurtogram rejects NaN", lambda: compute_fast_kurtogram(np.r_[np.ones(4096), np.nan], 1000.0, 1)),
        ("Kurtogram rejects zero levels", lambda: compute_fast_kurtogram(np.ones(4096), 1000.0, 0)),
        ("Kurtogram rejects more levels than the record supports",
         lambda: compute_fast_kurtogram(np.ones(4095), 1000.0, 5)),
        ("Spectral kurtosis rejects bad overlap", lambda: compute_spectral_kurtosis(np.ones(128), 1000.0, 64, 64)),
        ("Bearing formula rejects impossible geometry", lambda: extract_bearing_fault_frequencies(1800, 8, 50.0, 10.0, 0.0)),
    ]:
        try:
            func()
        except ValueError as exc:
            runner.check(name, True, str(exc))
        else:
            runner.check(name, False, "expected ValueError")


def save_figures(outputs: dict[str, object], out_dir: str):
    import matplotlib.pyplot as plt

    os.makedirs(out_dir, exist_ok=True)

    am = outputs["am"]
    fig, ax = plt.subplots(figsize=(8, 4), constrained_layout=True)
    ax.plot(am["freqs"], am["spectrum"], lw=1.2)
    ax.set_xlim(0, 80)
    ax.set_xlabel("Frequency [Hz]")
    ax.set_ylabel("Envelope amplitude [peak]")
    ax.set_title("AM validation: envelope spectrum")
    ax.grid(True, alpha=0.3)
    fig.savefig(os.path.join(out_dir, "envelope_am_spectrum.png"), dpi=140)
    plt.close(fig)

    kg = outputs["kurtogram"]
    fig, ax = plt.subplots(figsize=(9, 4.5), constrained_layout=True)
    im = ax.imshow(kg["kurtosis_grid"], aspect="auto", origin="lower", interpolation="nearest",
                   extent=[0.0, 0.5 * kg["fs"], -0.5, len(kg["levels"]) - 0.5])
    ax.set_yticks(range(len(kg["levels"])), [f"{v:.1f}" for v in kg["levels"]])
    best = kg["best_band"]
    ax.set_xlabel("Frequency [Hz]")
    ax.set_ylabel("Level")
    ax.set_title(
        "Kurtogram validation: best band "
        f"{best['f_low']:.0f}-{best['f_high']:.0f} Hz, K={best['kurtosis']:.2f}"
    )
    fig.colorbar(im, ax=ax, label="Excess kurtosis")
    fig.savefig(os.path.join(out_dir, "kurtogram_impulsive_resonance.png"), dpi=140)
    plt.close(fig)

    sk = outputs["spectral_kurtosis"]
    fig, ax = plt.subplots(figsize=(8, 4), constrained_layout=True)
    ax.plot(sk["freqs"], sk["spectral_kurtosis"], lw=1.2)
    ax.set_xlabel("Frequency [Hz]")
    ax.set_ylabel("Spectral kurtosis [excess]")
    ax.set_title("Transient burst validation: spectral kurtosis")
    ax.grid(True, alpha=0.3)
    fig.savefig(os.path.join(out_dir, "spectral_kurtosis_burst.png"), dpi=140)
    plt.close(fig)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate envelope/kurtogram backend")
    parser.add_argument("--no-show", action="store_true", help="Use Agg backend and do not display figures")
    parser.add_argument("--out-dir", default="envelope_validation_outputs", help="Directory for PNG outputs")
    args = parser.parse_args(argv)

    if args.no_show:
        matplotlib.use("Agg")

    runner = TestRunner()
    outputs: dict[str, object] = {}
    outputs["am"] = test_am_envelope_peak(runner)
    outputs["bearing"] = test_bearing_outer_race_simulation(runner)
    outputs["kurtogram"] = test_kurtogram_selects_impulsive_resonance(runner)
    test_kurtogram_band_reveals_fault_rate(runner)
    test_kurtogram_grid_and_statistics(runner)
    outputs["spectral_kurtosis"] = test_spectral_kurtosis_transient_band(runner)
    test_bearing_fault_frequency_formulas(runner)
    test_band_is_reported_as_used(runner)
    test_edge_cases(runner)
    save_figures(outputs, args.out_dir)

    ok = runner.summary()
    if not args.no_show:
        import matplotlib.pyplot as plt
        plt.show()
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
