"""Wavelet result of TRDSP on screen (PyQtGraph) and as an export figure (Matplotlib).

Both views show the same state dictionary of kind "wavelet_scalogram": the CWT
scalogram, the share of each DWT band in the signal energy and the record
before and after DWT denoising.  Units: s, Hz, %; amplitudes as labelled in the
state.
"""

from __future__ import annotations

import numpy as np
import pyqtgraph as pg
from matplotlib.figure import Figure
from matplotlib.ticker import MaxNLocator
from PyQt5.QtCore import QRectF

from gui_widgets.plot_stack import PlotStackWidget

__all__ = ["WaveletWidget", "build_wavelet_figure"]

RAW_COLOR, DENOISED_COLOR, BAR_COLOR = "#a0a0a0", "#1f77b4", "#1f77b4"


def _band_labels(state: dict) -> list[str]:
    return [f"{name}  {low:.4g}-{high:.4g}" for name, low, high in state["dwt"]["bands"]]


def _cell_edges(state: dict) -> tuple[np.ndarray, np.ndarray]:
    """Return the time (s) and frequency (Hz) edges of the scalogram cells."""
    times, freqs = state["times"], state["freqs"]
    half_voice = 2.0 ** (0.5 / state["voices_per_octave"])
    return (np.linspace(state["t_start"], state["t_end"], times.size + 1),
            np.append(freqs / half_voice, freqs[-1] * half_voice))


class _FrequencyAxis(pg.AxisItem):
    """Axis of log10(Hz) values labelled in Hz; pyqtgraph's own log labels overlap in a low plot."""

    def tickValues(self, minVal, maxVal, size):
        low, high = 10.0**minVal, 10.0**maxVal
        decade_px = size / (maxVal - minVal)
        if decade_px > 1.5 * size:  # less than 2/3 of a decade is visible
            hertz = MaxNLocator(max(2, int(size // 50))).tick_values(low, high)
        else:
            steps = (1, 2, 5) if decade_px > 100 else (1,)
            hertz = np.outer(10.0 ** np.arange(np.floor(minVal), np.ceil(maxVal)), steps).ravel()
        return [(None, list(np.log10(hertz[(hertz >= low) & (hertz <= high)])))]

    def tickStrings(self, values, scale, spacing):
        return [f"{10.0**value:.5g}" for value in values]


class WaveletWidget(PlotStackWidget):
    """Scalogram, DWT band energies and denoised record; the mini card shows the scalogram only."""

    def __init__(self, mini: bool = False, parent=None):
        super().__init__({"scalogram": 3, "denoise": 2}, mini=mini, parent=parent)
        self.plots["scalogram"].setAxisItems({"left": _FrequencyAxis("left")})
        self._row.addWidget(self._new_plot("bands"), 1)
        self.plots["denoise"].setDownsampling(auto=True, mode="peak")
        self.plots["denoise"].setClipToView(True)
        self.plots["denoise"].setXLink(self.plots["scalogram"])
        self.plots["bands"].setMouseEnabled(x=False, y=False)
        for name in ("bands", "denoise"):
            self.plots[name].setVisible(not self.mini)
        self.title.setVisible(self.mini)  # the detail panel around the large view shows the same title

    def _draw(self, state: dict, color_cfg: dict) -> None:
        self._draw_scalogram(state, color_cfg)
        if not self.mini:
            self._draw_bands(state)
            self._draw_denoise(state)

    def _draw_scalogram(self, state: dict, color_cfg: dict) -> None:
        plot = self.plots["scalogram"]
        _, freq_edges = _cell_edges(state)
        x0, x1 = state["t_start"], state["t_end"]
        y0, y1 = np.log10(freq_edges[[0, -1]])
        self._add_image("scalogram", state["S"], QRectF(x0, y0, x1 - x0, y1 - y0), color_cfg, state["colorbar_label"])
        plot.setLabel("bottom", state["xlabel"])
        plot.setLabel("left", state["ylabel"])
        self._home_ranges["scalogram"] = (x0, x1, y0, y1)

    def _draw_bands(self, state: dict) -> None:
        plot = self.plots["bands"]
        share = state["dwt"]["share_pct"]
        rows = np.arange(share.size)
        plot.addItem(pg.BarGraphItem(x0=0, y=rows, width=share, height=0.7, brush=BAR_COLOR, pen=None))
        plot.getAxis("left").setTicks([list(zip(rows, _band_labels(state)))])
        plot.setLabel("left", "DWT band [Hz]")
        plot.setLabel("bottom", "Energy share [%]")
        self._home_ranges["bands"] = (0.0, 1.05 * float(share.max()) or 1.0, -0.5, share.size - 0.5)

    def _draw_denoise(self, state: dict) -> None:
        plot = self.plots["denoise"]
        signal = state["signal"]
        plot.addLegend(offset=(-10, 1), colCount=2, brush="#ffffffd0", labelTextColor="k")
        plot.plot(signal["times"], signal["raw"], pen=RAW_COLOR, name="Raw")
        plot.plot(signal["times"], signal["denoised"], pen=DENOISED_COLOR, name=f"Denoised ({signal['rule']})")
        plot.setLabel("bottom", "Time [s]")
        plot.setLabel("left", signal["ylabel"])
        self._home_ranges["denoise"] = (state["t_start"], state["t_end"], *self._finite_range(signal["raw"]))


def build_wavelet_figure(state: dict, style: dict, view_range=None) -> Figure:
    """Return the export figure of a wavelet state.

    Parameters
    ----------
    state : dict
        State of kind "wavelet_scalogram".
    style : dict
        "cmap", "vmin" and "vmax" of the scalogram.
    view_range : ((t0, t1), (y0, y1)) or None
        Visible part of the scalogram: time in s, frequency as log10(Hz).
        None shows everything.
    """
    fig = Figure(figsize=(14, 8), constrained_layout=True)
    grid = fig.add_gridspec(2, 2, height_ratios=[3, 2], width_ratios=[3, 1])
    ax = fig.add_subplot(grid[0, 0])
    ax_signal = fig.add_subplot(grid[1, 0], sharex=ax)
    ax_bands = fig.add_subplot(grid[:, 1])

    # Rasterized: one vector cell per pixel would make a PDF of tens of megabytes.
    mesh = ax.pcolormesh(*_cell_edges(state), state["S"], cmap=style["cmap"], vmin=style["vmin"], vmax=style["vmax"],
                         rasterized=True)
    ax.set_yscale("log")
    fig.colorbar(mesh, ax=ax, label=state["colorbar_label"])
    fig.suptitle(state["title"])
    ax.set(xlabel=state["xlabel"], ylabel=state["ylabel"])
    if view_range is not None:
        ax.set_xlim(view_range[0])
        ax.set_ylim(10.0 ** np.asarray(view_range[1]))

    share = state["dwt"]["share_pct"]
    ax_bands.barh(range(share.size), share, height=0.7, color=BAR_COLOR)
    ax_bands.set_yticks(range(share.size), _band_labels(state))
    ax_bands.set(xlabel="Energy share [%]", ylabel="DWT band [Hz]")

    signal = state["signal"]
    ax_signal.plot(signal["times"], signal["raw"], color=RAW_COLOR, lw=0.6, label="Raw")
    ax_signal.plot(signal["times"], signal["denoised"], color=DENOISED_COLOR, lw=0.6,
                   label=f"Denoised ({signal['rule']})")
    ax_signal.set(xlabel="Time [s]", ylabel=signal["ylabel"])
    ax_signal.legend(loc="upper right", ncols=2)
    ax_signal.grid(True, alpha=0.3)
    return fig
