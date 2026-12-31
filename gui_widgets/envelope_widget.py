"""Envelope and kurtogram result of TRDSP on screen (PyQtGraph) and as an export figure (Matplotlib).

This module is intentionally GUI-only.  It renders state dictionaries produced
by the main PlotWorker and does not call the envelope/kurtogram backend.
"""

from __future__ import annotations

import numpy as np
import pyqtgraph as pg
from matplotlib.figure import Figure
from PyQt6.QtCore import QRectF, Qt

from gui_widgets.error_log import LOG
from gui_widgets.plot_stack import PlotStackWidget

__all__ = ["EnvelopeKurtogramWidget", "bearing_marks", "build_envelope_figure"]


def bearing_marks(bearing_freqs: dict[str, float] | None) -> list[tuple[str, float, float]]:
    """Return name, frequency (Hz) and label height (0 to 1) of the bearing lines, with a step between neighbours."""
    lines = sorted((freq, name) for name, freq in (bearing_freqs or {}).items() if name != "shaft_hz")
    return [(name, freq, 0.9 - 0.2 * i) for i, (freq, name) in enumerate(lines)]


def _draw_kurtogram_panel(ax, state: dict, style: dict) -> None:
    grid = np.asarray(state["kurtosis_grid"], dtype=np.float64)
    image = ax.imshow(grid, aspect="auto", origin="lower", interpolation="nearest",
                      extent=[0.0, 0.5 * float(state["fs"]), -0.5, grid.shape[0] - 0.5],
                      cmap=style["cmap"], vmin=style["vmin"], vmax=style["vmax"])
    ax.figure.colorbar(image, ax=ax).set_label(state.get("colorbar_label", "Excess kurtosis"))
    best = state.get("best_band") or {}
    if best:
        ax.axvspan(float(best["f_low"]), float(best["f_high"]), color="red", alpha=0.15)
        ax.axvline(float(best["center_freq"]), color="red", lw=1.0)
    ax.set_yticks(range(grid.shape[0]), [f"{v:.1f}" for v in state["levels"]])
    ax.set(xlabel="Frequency [Hz]", ylabel="Kurtogram level")


def build_envelope_figure(state: dict, style: dict | None, view_ranges: dict | None = None) -> Figure:
    """Return the export figure of an envelope-spectrum or kurtogram state.

    Parameters
    ----------
    state : dict
        State of kind "envelope_spectrum" or "kurtogram".
    style : dict or None
        "cmap", "vmin" and "vmax" of the kurtogram; not used for an envelope spectrum.
    view_ranges : dict or None
        Visible part ((x0, x1), (y0, y1)) of the panels "kurt" and "env" in Hz and axis units.
        A panel that is not named shows everything, with Matplotlib's margin.
    """
    is_kurtogram = state["kind"] == "kurtogram"
    if is_kurtogram:
        fig = Figure(figsize=(12, 8), dpi=150, constrained_layout=True)
        axes = dict(zip(("kurt", "env"), fig.add_gridspec(2, 1, height_ratios=[3.0, 2.0]).subplots()))
        _draw_kurtogram_panel(axes["kurt"], state, style)
    else:
        fig = Figure(figsize=(12, 6), dpi=150, constrained_layout=True)
        axes = {"env": fig.add_subplot(111)}
    prefix = "envelope_" if is_kurtogram else ""
    ax = axes["env"]
    ax.plot(np.asarray(state.get(prefix + "freqs", []), dtype=np.float64),
            np.asarray(state.get(prefix + "spectrum", []), dtype=np.float64), linewidth=0.9)
    ax.set(xlabel=state.get("xlabel", "Frequency [Hz]"), ylabel=state.get("ylabel", "Envelope amplitude [peak]"))
    ax.grid(True, alpha=0.3)
    fig.suptitle(state["title"], wrap=True)
    for name, (x_range, y_range) in (view_ranges or {}).items():
        if name in axes:
            axes[name].set(xlim=x_range, ylim=y_range)
    for label, freq, height in bearing_marks(state.get("bearing_freqs")):
        ax.axvline(freq, color="red", ls="--", lw=0.8)
        ax.annotate(label, (freq, height), xycoords=("data", "axes fraction"), xytext=(3, 0),
                    textcoords="offset points", va="center", color="red", fontsize=8,
                    bbox={"facecolor": "white", "edgecolor": "none", "alpha": 0.7, "pad": 0.5})
    return fig


class EnvelopeKurtogramWidget(PlotStackWidget):
    """Render precomputed envelope-spectrum and kurtogram state dictionaries."""

    def __init__(self, mini: bool = False, parent=None):
        super().__init__({"kurt": 3, "env": 2}, mini=mini, parent=parent)
        self.kurt_item = self.plots["kurt"].getPlotItem()
        self.env_item = self.plots["env"].getPlotItem()
        self.env_item.setDownsampling(auto=True, mode="peak")

    def _draw(self, state: dict, color_cfg: dict) -> None:
        is_kurtogram = str(state.get("kind", "")).lower() == "kurtogram"
        self.plots["kurt"].setVisible(is_kurtogram)
        if is_kurtogram:
            self._draw_kurtogram(state, color_cfg)
        self._draw_envelope(state, envelope_prefix=is_kurtogram)

    def _draw_kurtogram(self, state: dict, color_cfg: dict):
        K = np.asarray(state.get("kurtosis_grid", []), dtype=np.float64)
        if K.size == 0:
            self._home_ranges["kurt"] = (0.0, 1.0, 0.0, 1.0)
            return

        levels = np.asarray(state["levels"], dtype=np.float64)
        x0, x1 = 0.0, float(state["fs"]) * 0.5
        y0, y1 = -0.5, float(K.shape[0]) - 0.5
        self._add_image("kurt", K, QRectF(x0, y0, x1 - x0, y1 - y0), color_cfg,
                        state.get("colorbar_label", "Excess kurtosis"))

        best = state.get("best_band") or {}
        try:
            f_low = float(best["f_low"])
            f_high = float(best["f_high"])
            row = float(np.searchsorted(levels, best["level"]))
            center = 0.5 * (f_low + f_high)
            self.kurt_item.addItem(pg.InfiniteLine(center, angle=90, pen=pg.mkPen("r", width=1.5)))
            self.kurt_item.addItem(pg.InfiniteLine(row, angle=0, pen=pg.mkPen("r", width=1.0, style=Qt.PenStyle.DashLine)))
            band = pg.LinearRegionItem(values=(f_low, f_high), orientation=pg.LinearRegionItem.Vertical, movable=False,
                                       brush=pg.mkBrush(255, 0, 0, 40), pen=pg.mkPen(255, 0, 0, 90))
            self.kurt_item.addItem(band)
            label = pg.TextItem(f"Best: {f_low:.0f}-{f_high:.0f} Hz\nK={float(best.get('kurtosis', 0.0)):.2f}", color="r", anchor=(0, 1))
            label.setPos(center, min(y1, row + 0.4))
            self.kurt_item.addItem(label)
        except Exception:
            LOG.warning("Ignored error", exc_info=True)

        self.kurt_item.setLabel("bottom", "Frequency [Hz]")
        self.kurt_item.setLabel("left", "Kurtogram level")
        self.kurt_item.getAxis("left").setTicks([[(i, f"{v:.1f}") for i, v in enumerate(levels)]])
        self._home_ranges["kurt"] = (x0, x1, y0, y1)

    def _draw_envelope(self, state: dict, envelope_prefix: bool):
        if envelope_prefix:
            freqs = np.asarray(state.get("envelope_freqs", []), dtype=np.float64)
            spec = np.asarray(state.get("envelope_spectrum", []), dtype=np.float64)
        else:
            freqs = np.asarray(state.get("freqs", state.get("envelope_freqs", [])), dtype=np.float64)
            spec = np.asarray(state.get("spectrum", state.get("envelope_spectrum", [])), dtype=np.float64)

        self.env_item.setLabel("bottom", state.get("xlabel", "Frequency [Hz]"))
        self.env_item.setLabel("left", state.get("ylabel", "Envelope amplitude [peak]"))

        if freqs.size and spec.size:
            self.env_item.plot(freqs, spec, pen=pg.mkPen("#1f77b4", width=1.1), connect="finite")
            x0, x1 = self._finite_range(freqs)
            y0, y1 = self._finite_range(spec, default=(0.0, 1.0))
            y0 = min(0.0, y0)
        else:
            x0, x1, y0, y1 = 0.0, 1.0, 0.0, 1.0

        for label, freq, height in bearing_marks(state.get("bearing_freqs")):
            # A label of the line itself stays in view while the user zooms.
            self.env_item.addItem(pg.InfiniteLine(
                freq, angle=90, pen=pg.mkPen("#d71920", width=1.0, style=Qt.PenStyle.DashLine), label=label,
                labelOpts={"position": height, "color": "#d71920", "anchors": [(0, 0.5), (0, 0.5)]}))

        self._home_ranges["env"] = (x0, x1, y0, y1)
