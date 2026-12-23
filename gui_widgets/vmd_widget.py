"""VMD result of TRDSP on screen (PyQtGraph) and as an export figure (Matplotlib).

Both views show the same state dictionary of kind "vmd_modes": the modes under
each other (each at its own scale, its peak beside it), their spectra and their
amplitudes over time or shaft speed.  Units: s, Hz or shaft orders, rev/min;
amplitudes as labelled in the state.
"""

from __future__ import annotations

import numpy as np
from matplotlib.figure import Figure

from dsp_core.vmd_decomposition import VmdResult
from gui_widgets.plot_stack import PlotStackWidget
from rotating_machinery_core import get_window_and_corrections, single_sided_spectrum

__all__ = ["VmdWidget", "build_vmd_figure", "vmd_panels"]

# Okabe-Ito palette without its yellow, which is too light on white: one colour for each of up to 7 modes.
MODE_COLORS = ("#0072B2", "#D55E00", "#009E73", "#CC79A7", "#E69F00", "#56B4E9", "#000000")
SPEED_POINTS = 2000  # more than the pixels of the plot
STEADY_SPEED_SHARE = 0.05
HEADROOM = 1.25  # keeps the legend above the curves


def vmd_panels(result: VmdResult, times: np.ndarray, rate: float, factor: float, speed: np.ndarray | None = None) -> dict:
    """Return the arrays and labels of the three panels; runs in the worker thread.

    ``rate`` is the sampling rate of the modes: Hz, or samples per revolution when
    ``speed`` (rev/min at every sample) is given.  ``factor`` turns a peak
    amplitude into the convention chosen in the program.
    """
    modes, in_orders = result.modes, speed is not None
    window = get_window_and_corrections("hann", modes.shape[1], rate)["w"]
    spectra = [single_sided_spectrum(mode, rate, window, mode.size, amplitude_mode="peak")[:2] for mode in modes]
    envelopes, x, x_label = factor * np.abs(result.analytic), times, "Time [s]"
    if in_orders and np.ptp(speed) > STEADY_SPEED_SHARE * speed.mean():
        # Averaged over blocks: a mode changes slowly, and a scattering speed would draw a band instead of a line.
        starts = np.unique(np.linspace(0, speed.size, SPEED_POINTS, endpoint=False).astype(int))
        lengths = np.diff(np.append(starts, speed.size))
        envelopes = np.add.reduceat(envelopes, starts, axis=1) / lengths
        x, x_label = np.add.reduceat(speed, starts) / lengths, "Speed [rpm]"
    return {
        "times": times,
        "modes": modes,
        "centers": result.centers,
        "labels": [f"{center:.2f}×" if in_orders else f"{center:.4g} Hz" for center in result.centers],
        "spectrum": {
            "x": spectra[0][0],
            "modes": factor * np.array([values for _, values in spectra]),
            "xlabel": "Order [×]" if in_orders else "Frequency [Hz]",
            "x_max": len(modes) + 0.5 if in_orders else rate / 2.0,
        },
        "amplitude": {"x": x, "modes": envelopes, "xlabel": x_label},
    }


def _stacked(state: dict) -> tuple[list[np.ndarray], list[str]]:
    """Return the modes scaled to +-0.45 around 0, -1, -2 ... and their axis labels."""
    peaks = np.abs(state["modes"]).max(axis=1)
    rows = [0.45 * mode / (peak or 1.0) - k for k, (mode, peak) in enumerate(zip(state["modes"], peaks))]
    return rows, [f"{label}\n±{peak:.3g} {state['unit']}" for label, peak in zip(state["labels"], peaks)]


class VmdWidget(PlotStackWidget):
    """Modes, their spectra and their amplitudes; the mini card shows the modes only."""

    def __init__(self, mini: bool = False, parent=None):
        super().__init__({"modes": 3, "amplitude": 2}, mini=mini, parent=parent)
        self._row.addWidget(self._new_plot("spectrum"), 2)
        for name in ("modes", "spectrum"):
            self.plots[name].setDownsampling(auto=True, mode="peak")
            self.plots[name].setClipToView(True)
        for name in ("modes", "amplitude"):
            self.plots[name].getAxis("left").setWidth(90)  # equal widths line the time axes up
        for name in ("amplitude", "spectrum"):
            self.plots[name].getAxis("left").enableAutoSIPrefix(False)
            self.plots[name].setVisible(not self.mini)
        self.title.setVisible(self.mini)  # the detail panel around the large view shows the same title

    def _draw(self, state: dict, color_cfg: dict) -> None:
        plot = self.plots["modes"]
        rows, labels = _stacked(state)
        for row, color in zip(rows, MODE_COLORS):
            plot.plot(state["times"], row, pen=color)
        plot.getAxis("left").setTicks([[(-k, label) for k, label in enumerate(labels)]])
        plot.setLabel("bottom", state["xlabel"])
        plot.setLabel("left", state["ylabel"])
        self._home_ranges["modes"] = (*self._finite_range(state["times"]), 0.5 - len(rows), 0.5)
        if not self.mini:
            self._draw_amplitudes("amplitude", state, self._finite_range(state["amplitude"]["x"]))
            self._draw_amplitudes("spectrum", state, (0.0, state["spectrum"]["x_max"]))

    def _draw_amplitudes(self, name: str, state: dict, x_range: tuple[float, float]) -> None:
        plot, panel = self.plots[name], state[name]
        over_time = panel["x"] is state["times"]
        if name == "amplitude":
            plot.setXLink(self.plots["modes"] if over_time else None)
            # Both options need a rising x axis; a speed can fall.
            plot.setDownsampling(ds=None if over_time else 1, auto=over_time, mode="peak")
            plot.setClipToView(over_time)
        else:  # the low amplitude panel beside it uses the same colours
            plot.addLegend(offset=(-10, 1), brush="#ffffffd0", labelTextColor="k")
        for label, values, color in zip(state["labels"], panel["modes"], MODE_COLORS):
            plot.plot(panel["x"], values, pen=color, name=label)
        plot.setLabel("bottom", panel["xlabel"])
        plot.setLabel("left", state["amplitude_label"])
        self._home_ranges[name] = (*x_range, 0.0, HEADROOM * float(panel["modes"].max()))


def build_vmd_figure(state: dict, view_range=None) -> Figure:
    """Return the export figure of a VMD state; ``view_range`` ((t0, t1), (y0, y1)) is the visible part of the modes."""
    fig = Figure(figsize=(14, 8), constrained_layout=True)
    grid = fig.add_gridspec(2, 2, height_ratios=[3, 2], width_ratios=[3, 2])
    ax_modes, ax_amplitude = fig.add_subplot(grid[0, 0]), fig.add_subplot(grid[1, 0])
    ax_spectrum = fig.add_subplot(grid[:, 1])
    fig.suptitle(state["title"], wrap=True)

    rows, labels = _stacked(state)
    for row, color in zip(rows, MODE_COLORS):
        # Rasterized: the samples of long records would make a PDF of tens of megabytes.
        ax_modes.plot(state["times"], row, color=color, lw=0.6, rasterized=True)
    ax_modes.set_yticks([-k for k in range(len(rows))], labels)
    ax_modes.set(xlabel=state["xlabel"], ylabel=state["ylabel"], xlim=state["times"][[0, -1]], ylim=(0.5 - len(rows), 0.5))
    if view_range is not None:
        ax_modes.set(xlim=view_range[0], ylim=view_range[1])

    for ax, panel in ((ax_amplitude, state["amplitude"]), (ax_spectrum, state["spectrum"])):
        for label, values, color in zip(state["labels"], panel["modes"], MODE_COLORS):
            ax.plot(panel["x"], values, color=color, lw=1.0, label=label)
        ax.set(xlabel=panel["xlabel"], ylabel=state["amplitude_label"])
        ax.set_ylim(0.0, HEADROOM * float(panel["modes"].max()))
        ax.margins(x=0.0)
        ax.legend(loc="upper right", ncols=1 if ax is ax_spectrum else 4)
    ax_spectrum.set_xlim(0.0, state["spectrum"]["x_max"])
    for ax in fig.axes:
        ax.grid(True, alpha=0.3)
    return fig
