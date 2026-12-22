# Changelog

## 2026-12-22

- **Breaking:** the program (`Son_wth_logo_alphav1.py`, `gui_widgets/`) runs on PyQt6 instead of PyQt5.
  Install the dependencies with `python -m pip install .`. The other `*.py` versions in the root still use PyQt5.
  The look is kept: on Windows the program selects the same style and font as PyQt5 did and does not let Qt 6
  scale the layout. Set `QT_ENABLE_HIGHDPI_SCALING=1` before starting to turn that scaling on.
- `pyproject.toml` lists the dependencies.
- `tests/gui_validation.py` also opens every dialog, the 2D and 3D waterfall windows, and uses the mouse.
