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
   Do instead: follow `.claude/skills/trdsp-verify/SKILL.md` after any change to the program.
3. **[2026-12-22] Unpushed commits are lost when the cloud container is replaced**
   Do instead: push right after each commit.
4. **[2026-12-29] `7z` crashes on the Paderborn .rar archives and leaves truncated files**
   Do instead: extract with `bsdtar -xf <archive>`.
5. **[2026-12-31] A test that counts values strictly inside a range passes a wrong value that lies on its edge (frame at exactly 35000 rpm)**
   Do instead: state the expected set and compare with it; after a fix, rerun the probe of whoever reported the fault, not only the own test.
6. **[2026-12-31] A fix that hands screen limits to an export changes the figure also when nothing is zoomed**
   Do instead: run `tests/ui_snapshot.py` after every export change; apply screen state only where the user changed it.
7. **[2027-01-01] `ruff check --fix` without `--select F` rewrites the imports of every file it is given**
   Do instead: always pass `--select F`, as `tests/run_all.sh` does; after any `--fix` read `git diff --stat` before going on.
8. **[2027-01-01] A pass mark whose population is read from the text of the row it judges cannot fail**
   Do instead: compute the deciding quantity in the test from the raw signal, and check that the row agrees with it.

## Domain Behavior Guardrails
1. **[2027-01-01] A speed sensor need not sit on the shaft the accelerometer shows**
   Do instead: before writing a pass mark with a reference speed, read the kinematics of the machine (which shaft carries the tacho,
   gear ratios) and state the expected order of the line; a line at a fixed ratio beside the reference is another shaft, not an error.

2. **[2026-12-22] On a nearly noise-free signal the kurtogram band misses the resonance, even with ideal filters**
   Do instead: test kurtogram band location with realistic noise (0.15 of the impact peak) and check the fault line in every case.
3. **[2026-12-22] `pywt.cwt` amplitudes are wrong: scale-dependent gain, and high-frequency content reappears in the low rows**
   Do instead: use `dsp_core.wavelet_core.compute_cwt_scalogram` (closed-form Morlet response, reads peak amplitude).
4. **[2026-12-22] The Torino rig runs up to 15 % below its nominal speed (no tachometer)**
   Do instead: take the shaft speed from the 1X line before computing BPFO/BPFI, never from the file name.
5. **[2026-12-22] DWT band energies only add up to the signal energy with `mode="periodization"`; the default puts about 5 % too much into the lowest band**
   Do instead: pass `mode="periodization"` to `compute_dwt_multilevel` whenever energies are reported.

6. **[2026-12-31] A speed stored in a data set need not be measured: UORED holds one number per file, up to 23 % off the 1X line**
   Do instead: compare a stored speed with the 1X line before calling it measured; with a wrong speed BPFI (4.95x) cannot be told from 5x.
7. **[2026-12-31] Healthy bearings show race lines too (8 of 20 in UORED, score up to 1.11)**
   Do instead: never name a race from one recording; compare the score with a healthy recording of the same machine.

## GUI (pyqtgraph)
1. **[2026-12-22] `ColorMap.reverse()` works in place and returns None; `pg.colormap.get("jet")` without a source is not found**
   Do instead: `pg.colormap.get(name + "_r", source="matplotlib")`.
2. **[2026-12-22] `PlotItem.clear()` leaves a `ColorBarItem` in the layout, and its default rounding snaps levels to integers**
   Do instead: draw images through `PlotStackWidget._add_image`.
3. **[2026-12-22] Offscreen screenshots of PyQt5 and PyQt6 differ in size (100 vs 96 DPI) although the layout is equal**
   Do instead: set `QT_FONT_DPI=96` and a font size in pixels before comparing Qt versions.
4. **[2026-12-22] coverage.py does not see code that runs in a QThread (`PlotWorker` showed 0.3 %)**
   Do instead: keep `measure_worker_threads()` in `tests/gui_validation.py` and add every new worker class to it.

## User Directives
1. **[2026-12-27] "Grafikleri okumak çok önemli, bu konuda taviz istemiyorum"**
   Do instead: render every figure page of a source at 288 dpi and look at it before using the source; text alone missed the ISO 13373-3 severity chart and that looseness shows no 0.5X line. Never write chart values read by a model as data.
2. **[2026-12-22] The interface is liked as it is: "arayüz güzel, bunu bozmak istemem"**
   Do instead: change no look unless asked, and prove it with `tests/ui_snapshot.py` (0 different).
3. **[2026-12-22] Validate with real signals from papers and published datasets; synthetic signals are a general sanity check and the last resort**
   Do instead: find an open dataset with a documented fault first (Zenodo works from the cloud), assert on it in `tests/real_data_validation.py`, and fix the pass criterion before looking at the results.
4. **[2026-12-22] Correctness decides which version to build on, not recency; uploads on `main` are unrelated to TRDSP**
   Do instead: build on `claude/trdsp-diagnostic-suite-YYwxr` with `Son_wth_logo_alphav1.py`. Never propose writing to `main` (2026-12-28): code needed from there comes into this branch and is fixed here. UNV files are opened by TRDSP itself, not by a separate converter: "Benim istediğim daha çok unv okuma kısmının da trdsp içine gelmesi".
5. **[2026-12-28] A design question in technical A/B terms could not be answered: "A mı B mi sorusu ... bunu bilemedim"**
   Do instead: ask in everyday words, show what the screen would say in each case, and name one recommendation.
