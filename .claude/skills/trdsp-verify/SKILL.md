---
name: trdsp-verify
description: Use after any change to the TRDSP program (Son_wth_logo_alphav1.py, gui_widgets/, dsp_core/, file_io/, rotating_machinery_core.py) and before committing it. Runs every test suite with branch coverage in parallel and proves with screenshots that a refactoring left the interface and the results unchanged.
---

# Verify a TRDSP change

Run everything from the repository root. Linux without a display also needs
`apt-get install -y libegl1 libxkbcommon0 libdbus-1-3 libopengl0`, and once `pip install ".[test]"`.

## 1. Suites with coverage (about 2 minutes)

The real-data suites download the published recordings into `real_data_cache/` on their first run.

```bash
export QT_QPA_PLATFORM=offscreen MPLBACKEND=Agg
suite() { python -m coverage run "$@" > "$(mktemp)" 2>&1 && echo "ok   $1" || echo "FAIL $1"; }
python -m coverage erase
{ suite tests/gui_validation.py --no-show; suite tests/envelope_validation.py --no-show
  suite tests/waterfall_validation.py --no-show; } &
{ suite tests/vmd_real_data_validation.py --no-show; suite tests/diagnosis_validation.py --no-show; } &
{ suite tests/real_data_validation.py; suite tests/wavelet_real_data_validation.py
  suite tests/plot_resolution_validation.py --no-show; } &
{ suite tests/wavelet_validation.py --no-show; suite wavelet_validation_v2.py
  suite tests/vmd_validation.py --no-show; suite tests/csv_import_validation.py --no-show
  suite tests/unv_import_validation.py --no-show; suite tests/tdms_import_validation.py --no-show
  suite tests/basic_calculations_validation.py --no-show
  suite tests/matlab_comparison.py --no-show
  suite rotating_machinery_validation.py; suite Son_wth_logo_alphav1.py --self-test; } &
wait
python -m coverage combine -q && python -m coverage report
ruff check --select F Son_wth_logo_alphav1.py gui_widgets dsp_core file_io tests
```

`tests/matlab_comparison.py` needs MATLAB (Signal Processing Toolbox) or GNU Octave (`apt-get install -y octave
octave-signal`); without them it prints NOT RUN and counts as failed.

Rerun a failing suite alone to read its output. The coverage floor is in `pyproject.toml`: raise it when the
measured value rises, never lower it.

## 2. Interface unchanged (about 30 seconds)

Needed for every change that is not meant to alter the interface or a result.

```bash
git worktree add --detach /tmp/trdsp_ref HEAD      # or the commit before the change
python tests/ui_snapshot.py save /tmp/ui_before --repo /tmp/trdsp_ref &
python tests/ui_snapshot.py save /tmp/ui_after &
wait
python tests/ui_snapshot.py compare /tmp/ui_before /tmp/ui_after
git worktree remove /tmp/trdsp_ref
```

- 0 different: unchanged.
- An image differs: look at both files. Show the user the pair and ask, unless they requested that change.
- `states.json` differs: a result changed. Find which field and explain it before committing.

## 3. Changed tests

```bash
git diff HEAD -- tests '*validation*.py'
```

- Bug fix: run the new test in `/tmp/trdsp_ref` (section 2) too. It must fail there, or it does not test the bug.
- An expected value must not come from a run of the code under test: use a formula, a paper or a measured record.
- Name every changed tolerance, expected value, skipped or deleted test in the report, with the reason.

## 4. Report

State the passed counts, the coverage, the snapshot result, the changed tests, and what this cannot show: the look on real Windows
(style `windowsvista`, Tahoma 8 pt) and the PyInstaller build.
