# Changelog

## 2026-12-22

- **Breaking:** the program (`Son_wth_logo_alphav1.py`, `gui_widgets/`) runs on PyQt6 instead of PyQt5.
  Install the dependencies with `python -m pip install .`. The other `*.py` versions in the root still use PyQt5.
  The look is kept: on Windows the program selects the same style and font as PyQt5 did and does not let Qt 6
  scale the layout. Set `QT_ENABLE_HIGHDPI_SCALING=1` before starting to turn that scaling on.
- `pyproject.toml` lists the dependencies.
- `tests/gui_validation.py` also opens every dialog, the 2D and 3D waterfall windows, and uses the mouse.
- `Son_wth_logo_alphav1.py` is 1,134 lines shorter (10,911 -> 9,777); the interface and all results are unchanged
  (checked with `tests/ui_snapshot.py`: every screenshot and exported figure is identical to the pixel).
  Removed: code nothing could reach (`WaterfallSetupDialog`, `TimeDomainZoomFFTWidget`, `WaterfallMiniWidget`, the
  hidden mode selectors, unused helpers such as `window_enbw_hz`) and repeated copies of the point-annotation,
  hover-label, export-annotation and equal-RPM averaging code.
- Fixed: `--self-test` stopped with "No module named 'trdsp_regression_tests'"; it now runs the embedded checks.
- `tests/ui_snapshot.py` compares the interface and the results of two versions.
- Rules: the "This repo" section of `AGENTS.md` describes this branch (current program, PyQt6, layout, interface
  must not change unless asked, checks, known gaps), because it still described the state before the diagnostic suite.
- New skill `.claude/skills/trdsp-verify`: runs all suites with branch coverage and the interface comparison.
- `pyproject.toml` holds the coverage settings and the measured floor (65 %).
