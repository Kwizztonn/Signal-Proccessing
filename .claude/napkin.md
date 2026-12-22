# Napkin Runbook

## Curation Rules
- Re-prioritize on every read.
- Keep recurring, high-value notes only.
- Max 10 items per category.
- Each item includes date + "Do instead".

## Execution & Validation (Highest Priority)
1. **[2026-12-22] The newest branch is not the most correct one**
   Do instead: survey all remote branches and PRs first, then run each candidate on `tests/real_data_validation.py` before choosing a base.
2. **[2026-12-22] Green backend suites do not cover the GUI**
   Do instead: run `python tests/gui_validation.py --no-show` after any change to `Son_wth_logo_alphav1.py`.
3. **[2026-12-22] Unpushed commits are lost when the cloud container is replaced**
   Do instead: push right after each commit.

## Domain Behavior Guardrails
1. **[2026-12-22] On a nearly noise-free signal the kurtogram band misses the resonance, even with ideal filters**
   Do instead: test kurtogram band location with realistic noise (0.15 of the impact peak) and check the fault line in every case.
2. **[2026-12-22] `pywt.cwt` amplitudes are wrong: scale-dependent gain, and high-frequency content reappears in the low rows**
   Do instead: use `dsp_core.wavelet_core.compute_cwt_scalogram` (closed-form Morlet response, reads peak amplitude).
3. **[2026-12-22] The Torino rig runs up to 15 % below its nominal speed (no tachometer)**
   Do instead: take the shaft speed from the 1X line before computing BPFO/BPFI, never from the file name.
4. **[2026-12-22] DWT band energies only add up to the signal energy with `mode="periodization"`; the default puts about 5 % too much into the lowest band**
   Do instead: pass `mode="periodization"` to `compute_dwt_multilevel` whenever energies are reported.

## GUI (pyqtgraph)
1. **[2026-12-22] `ColorMap.reverse()` works in place and returns None; `pg.colormap.get("jet")` without a source is not found**
   Do instead: `pg.colormap.get(name + "_r", source="matplotlib")`.
2. **[2026-12-22] `PlotItem.clear()` leaves a `ColorBarItem` in the layout, and its default rounding snaps levels to integers**
   Do instead: draw images through `PlotStackWidget._add_image`.

## User Directives
1. **[2026-12-22] Validate with real signals from papers and published datasets; synthetic signals are a general sanity check and the last resort**
   Do instead: find an open dataset with a documented fault first (Zenodo works from the cloud), assert on it in `tests/real_data_validation.py`, and fix the pass criterion before looking at the results.
2. **[2026-12-22] Correctness decides which version to build on, not recency; uploads on `main` are unrelated to TRDSP**
   Do instead: build on `claude/trdsp-diagnostic-suite-YYwxr` with `Son_wth_logo_alphav1.py`.
