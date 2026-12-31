"""Base of the PyQtGraph widgets that show one precomputed TRDSP state.

GUI only: the states come from the PlotWorker and no backend is called here.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pyqtgraph as pg
from PyQt6.QtCore import QRectF, Qt, pyqtSignal
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget

from gui_widgets.peak_image import PeakImageItem

__all__ = ["PlotStackWidget", "show_plain_numbers"]


def show_plain_numbers(plot: pg.PlotWidget) -> None:
    """Keep pyqtgraph from dividing the numbers of an axis: its "(x0.001)" is easily missed, and 0.6 g read as 600."""
    for side in ("left", "bottom"):
        plot.getAxis(side).enableAutoSIPrefix(False)


class PlotStackWidget(QWidget):
    """A title above a column of plots, with the canvas API of the main window.

    Subclasses implement ``_draw`` and store the full range of every plot in
    ``_home_ranges``.  ``panels`` maps a plot name to its stretch factor; the
    first plot is the one whose view range is exported.  A subclass can put more
    plots beside the column through ``_row`` and ``_new_plot``.
    """

    clicked = pyqtSignal()
    color_levels_changed = pyqtSignal(float, float)
    color_levels_change_finished = pyqtSignal(float, float)

    def __init__(self, panels: dict[str, int], mini: bool = False, parent: QWidget | None = None):
        super().__init__(parent)
        self.mini = bool(mini)
        self.plot_state: dict[str, Any] | None = None
        self.plot_key: str | None = None
        self._home_ranges: dict[str, tuple[float, float, float, float]] = {}
        self._color_bar: pg.ColorBarItem | None = None
        self._image_item: pg.ImageItem | None = None

        self.title = QLabel("")
        self.title.setWordWrap(True)
        self.title.setStyleSheet("font-weight: bold;" if not self.mini else "font-weight: bold; font-size: 9pt;")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)
        self.title.setVisible(self.mini)  # the detail panel around the large view shows the same title
        lay.addWidget(self.title)

        self.plots: dict[str, pg.PlotWidget] = {}
        self._row = QHBoxLayout()
        lay.addLayout(self._row, 1)
        column = QVBoxLayout()
        self._row.addLayout(column, 3)
        for name, stretch in panels.items():
            column.addWidget(self._new_plot(name), stretch)

    def _new_plot(self, name: str, **axes) -> pg.PlotWidget:
        plot = pg.PlotWidget(background="w", **axes)
        plot.setMenuEnabled(False)
        show_plain_numbers(plot)
        plot.showGrid(x=True, y=True, alpha=0.2)
        plot.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        plot.scene().sigMouseClicked.connect(self._on_mouse_clicked)
        self.plots[name] = plot
        return plot

    def _draw(self, state: dict, color_cfg: dict) -> None:
        raise NotImplementedError

    def _on_mouse_clicked(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()

    def set_state(self, state: dict, color_cfg=None, preserve_view=False, preserve_annotations=False) -> None:
        keep_view = preserve_view and self.plot_state is not None
        old_ranges = {name: plot.viewRange() for name, plot in self.plots.items()} if keep_view else {}
        self.clear_plot()
        self.plot_state = state
        self.plot_key = state.get("key")
        self.title.setText(str(state.get("title") or state.get("short_title") or self.plot_key or ""))
        self._draw(state, color_cfg or {})
        self.reset_view()
        self._set_ranges(old_ranges)

    def clear_plot(self) -> None:
        self.plot_state = None
        self.plot_key = None
        self._home_ranges.clear()
        self.title.setText("")
        if self._color_bar is not None:
            # PlotItem.clear() leaves the bar in the plot's layout.
            self._color_bar.parentItem().layout.removeItem(self._color_bar)
            self._color_bar.scene().removeItem(self._color_bar)
            self._color_bar = None
        self._image_item = None
        for plot in self.plots.values():
            plot.clear()

    def reset_view(self) -> None:
        self._set_ranges({name: ((x0, x1), (y0, y1)) for name, (x0, x1, y0, y1) in self._home_ranges.items()})

    def _set_ranges(self, ranges: dict) -> None:
        # The first plot comes last: plots linked to it follow, and must not push it back.
        for name in reversed(ranges):
            x_range, y_range = ranges[name]
            self.plots[name].setRange(xRange=x_range, yRange=y_range, padding=0.0)

    def set_rect_zoom_active(self, active: bool) -> None:
        for plot in self.plots.values():
            plot.getViewBox().setMouseMode(pg.ViewBox.RectMode if active else pg.ViewBox.PanMode)

    def zoom_axes(self, factor: float) -> None:
        for plot in self.plots.values():
            plot.getViewBox().scaleBy((float(factor), float(factor)))

    def get_view_range(self) -> tuple[tuple[float, float], tuple[float, float]]:
        x_range, y_range = next(iter(self.plots.values())).viewRange()
        return tuple(x_range), tuple(y_range)

    def zoomed_ranges(self) -> dict[str, tuple]:
        """Visible ((x0, x1), (y0, y1)) of each plot that shows another part than "reset view" does."""
        shown = {name: plot.viewRange() for name, plot in self.plots.items() if name in self._home_ranges}
        return {name: (tuple(view[0]), tuple(view[1])) for name, view in shown.items()
                if not np.allclose(np.ravel(view), self._home_ranges[name])}

    def get_export_annotations(self) -> list:
        return []

    @staticmethod
    def _finite_range(values: np.ndarray, default=(0.0, 1.0)) -> tuple[float, float]:
        finite = np.asarray(values, dtype=float)
        finite = finite[np.isfinite(finite)]
        if finite.size == 0:
            return default
        lo, hi = float(np.min(finite)), float(np.max(finite))
        if hi <= lo:
            span = max(abs(lo), 1.0) * 0.05
            return lo - span, hi + span
        return lo, hi

    def _add_image(self, plot_name: str, values: np.ndarray, rect: QRectF, color_cfg: dict, label: str) -> None:
        """Draw ``values`` (rows upwards) over ``rect`` with a colour bar that the user can drag."""
        lo, hi = self._finite_range(values)
        if self.plot_state.get("scale") == "dB":
            lo = hi - float(color_cfg.get("dyn_range_db", 80.0))
        if color_cfg.get("manual_clim", False):
            lo, hi = float(color_cfg.get("vmin", lo)), float(color_cfg.get("vmax", hi))
            if hi <= lo:
                hi = lo + 1.0
        name = str(color_cfg.get("cmap") or "viridis") + ("_r" if color_cfg.get("reverse", False) else "")
        colormap = pg.colormap.get(name, source="matplotlib")

        image = PeakImageItem(axisOrder="row-major")
        image.setImage(np.nan_to_num(values, nan=lo), autoLevels=False)
        image.setRect(rect)
        item = self.plots[plot_name].getPlotItem()
        item.addItem(image)
        # The default rounding of 1 would snap a dragged bar to whole units.
        bar = pg.ColorBarItem(values=(lo, hi), colorMap=colormap, label=label,
                              width=12 if self.mini else 18, rounding=(hi - lo) * 1e-3)
        bar.setImageItem(image, insert_in=item)
        bar.sigLevelsChanged.connect(lambda source: self.color_levels_changed.emit(*source.levels()))
        bar.sigLevelsChangeFinished.connect(lambda source: self.color_levels_change_finished.emit(*source.levels()))
        self._image_item = image
        self._color_bar = bar
