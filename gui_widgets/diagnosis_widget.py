"""Diagnosis result of TRDSP on screen (a Qt table) and as an export figure (Matplotlib).

Both views show the same state dictionary of kind "diagnosis": one row for each finding of
``dsp_core.diagnostic_rules.diagnose`` and one row "Note" for each of its warnings.  The rules and
their sources: docs/specs/diagnosis.md.  Units: shaft speed in rpm, sampling rate in Hz; the
amplitudes in the texts are written by the rules, in the unit and convention chosen in the program.
"""

from __future__ import annotations

import os
import textwrap
from collections.abc import Iterable

import numpy as np
from matplotlib.figure import Figure
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import (QAbstractItemView, QHeaderView, QListWidget, QListWidgetItem, QTableWidget,
                             QTableWidgetItem)

from dsp_core.diagnostic_rules import Diagnosis
from gui_widgets.plot_stack import PlotStackWidget

__all__ = ["DiagnosisWidget", "HealthyRecordings", "build_diagnosis_figure", "diagnosis_state", "same_file",
           "steady_speed"]

HEADERS = ("Fault", "Result", "Evidence")
MAX_SPEED_CHANGE = 0.02  # share of the mean speed: the rules search the 1x line within 2 % of the given speed
# Export figure, 14 inches wide, text of 9 pt:
COLUMN_SHARES = (0.15, 0.09, 0.76)  # of the table width
WRAP_CHARACTERS = (20, 10, 115)  # longest line of each column that still fits into its share
CELL_MARGIN = 0.008  # share of the table width left of every text
LINE_INCHES = 0.17  # one line of text with its spacing
ROW_PADDING_LINES = 0.6  # free height of every row


def same_file(path: str, other: str) -> bool:
    """Tell whether two paths name one file; the files need not exist."""
    return os.path.normcase(os.path.abspath(path)) == os.path.normcase(os.path.abspath(other))


def steady_speed(rpm: np.ndarray) -> float:
    """Return the mean of a speed record [rpm]; ValueError if the speed changes too much for one spectrum.

    The rules search the 1x line within 2 % of the given speed (docs/specs/diagnosis.md, "Girdiler"): a
    speed that moves further leaves no single line to find.  The change is the distance of the 1st and
    the 99th percentile, so single outliers of the sensor do not count (docs/specs/diagnosis-plan.md,
    Task 4).  Runs in the worker thread.
    """
    low, high = np.percentile(rpm, [1, 99])
    mean = float(np.mean(rpm))
    if not mean > 0:
        raise ValueError(f"The RPM channel gives {mean:.4g} rpm in the window: a positive speed is needed")
    if high - low > MAX_SPEED_CHANGE * mean:
        raise ValueError(f"The speed varies by {100 * (high - low) / mean:.1f} % in the window, at most "
                         f"{100 * MAX_SPEED_CHANGE:g} % is possible; crop it")
    return mean


def diagnosis_state(result: Diagnosis, source: tuple[str, str, str], fs: float, samples: int, rpm: float,
                    measured: bool) -> dict:
    """Return the state of kind "diagnosis" that the widget and the export figure show; runs in the worker thread.

    ``source`` is (file, group, channel) of the tested signal with ``samples`` samples at ``fs`` [Hz].
    ``rpm`` is the shaft speed given to the rules [rpm], ``measured`` tells that it comes from a speed
    channel and was not typed.  The title names the speed that the orders were measured at.
    """
    file_base, group, name = source
    given = "measured" if measured else "entered"
    speed = f"{result.rpm:.6g} rpm (found, {given} {rpm:.6g})" if result.speed_found else f"{rpm:.6g} rpm ({given})"
    rows = [(finding.fault, finding.result, finding.evidence) for finding in result.findings]
    return {
        "key": f"diagnosis|{group}|{name}",
        "kind": "diagnosis",
        "name": name,
        "short_title": f"Diagnosis: {name}",
        "title": " | ".join([file_base, group, "Diagnosis", name, speed]),
        "xlabel": "",
        "ylabel": "",
        "fs": fs,
        "scale": "Linear",
        "rows": rows + [("Note", "", text) for text in result.warnings],
        "stats_text": f"Diagnosis | {name} | fs={fs:g} Hz | samples={samples} | {speed}",
    }


class HealthyRecordings(QListWidget):
    """Healthy recordings of the Diagnosis tab: "2: record.tdms" on screen, the path as tooltip.

    Messages name a recording by its number, since two folders may hold files of one name.
    """

    def records(self) -> list[tuple[str, str]]:
        """Return the numbered name and the path of every recording."""
        return [(item.text(), item.toolTip()) for item in map(self.item, range(self.count()))]

    def add_paths(self, paths: Iterable[str]) -> None:
        """Append the files that are not listed yet."""
        for path in paths:
            if not any(same_file(path, listed) for _, listed in self.records()):
                item = QListWidgetItem(f"{self.count() + 1}: {os.path.basename(path)}")
                item.setToolTip(path)
                self.addItem(item)


class DiagnosisWidget(PlotStackWidget):
    """Read-only table of the findings and notes; it has no plots, so zooming changes nothing."""

    def __init__(self, mini: bool = False, parent=None):
        super().__init__({}, mini=mini, parent=parent)
        self.table = QTableWidget(0, len(HEADERS))
        self.table.setHorizontalHeaderLabels(HEADERS)
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.table.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.table.setWordWrap(True)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(len(HEADERS) - 1, QHeaderView.ResizeMode.Stretch)
        self._row.addWidget(self.table, 1)
        self._row.setStretch(0, 0)  # the empty column of plots takes no width

        # Qt does not follow the wrapped text by itself; one timer serves all the columns that change at once.
        self._fit_rows = QTimer(self)
        self._fit_rows.setSingleShot(True)
        self._fit_rows.setInterval(0)
        self._fit_rows.timeout.connect(self.table.resizeRowsToContents)
        header.sectionResized.connect(lambda *_: self._fit_rows.start())
        self.table.cellClicked.connect(lambda *_: self.clicked.emit())

    def _draw(self, state: dict, color_cfg: dict) -> None:
        """Fill the table with ``state["rows"]``: (fault, result, evidence) of each finding and note."""
        self.table.setRowCount(len(state["rows"]))
        for row, texts in enumerate(state["rows"]):
            for column, text in enumerate(texts):
                item = QTableWidgetItem(text)
                item.setFlags(Qt.ItemFlag.ItemIsEnabled)
                item.setTextAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
                self.table.setItem(row, column, item)
        self._fit_rows.start()

    def clear_plot(self) -> None:
        """Forget the state and empty the table."""
        super().clear_plot()
        self.table.setRowCount(0)


def build_diagnosis_figure(state: dict) -> Figure:
    """Return the export figure of a diagnosis state: its title above the table of the screen.

    The figure grows with the number of text lines, so that 9 pt stay readable with many notes.
    """
    cells = [[textwrap.fill(text, width) for text, width in zip(row, WRAP_CHARACTERS)]
             for row in (HEADERS, *state["rows"])]
    heights = [max(text.count("\n") for text in row) + 1 + ROW_PADDING_LINES for row in cells]
    total = sum(heights)
    fig = Figure(figsize=(14, max(8, LINE_INCHES * total)), constrained_layout=True)
    fig.suptitle(state["title"], wrap=True)
    ax = fig.add_subplot()
    ax.axis("off")
    table = ax.table(cellText=cells[1:], colLabels=cells[0], colWidths=COLUMN_SHARES, cellLoc="left", bbox=(0, 0, 1, 1))
    table.auto_set_font_size(False)
    table.set_fontsize(9)
    for (row, column), cell in table.get_celld().items():
        cell.set_height(heights[row] / total)
        cell.PAD = CELL_MARGIN / COLUMN_SHARES[column]
    return fig
