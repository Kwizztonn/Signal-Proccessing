#!/usr/bin/env python3
"""Checks that no plot loses a peak: with more spectral lines than pixels every line must still show its peak value.

The maps hold lines one bin wide on a zero background, so the expected colour of every line is known exactly.
"""
from __future__ import annotations

import argparse
import os
import sys
import tempfile

import numpy as np
from scipy.ndimage import minimum_filter1d

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import tests.gui_validation as gui_tests  # noqa: E402,I001  first: it selects the headless Qt platform
import Son_wth_logo_alphav1 as trdsp  # noqa: E402
from gui_widgets.envelope_widget import EnvelopeKurtogramWidget  # noqa: E402
from gui_widgets.peak_image import PeakImageItem, draw_peak_image, peak_per_pixel  # noqa: E402
from gui_widgets.wavelet_widget import build_wavelet_figure  # noqa: E402
from matplotlib.figure import Figure  # noqa: E402
from matplotlib.image import imread  # noqa: E402
from PyQt6.QtCore import QPointF  # noqa: E402
from PyQt6.QtGui import QImage  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import QWidget  # noqa: E402
from tests.envelope_validation import TestRunner  # noqa: E402

N_BINS = 16385  # NFFT 32768
LINES = np.arange(150, N_BINS - 150, 397)  # 41 bins that fall on different fractions of a pixel
GREY = {"cmap": "gray"}


def line_map(rows: int) -> np.ndarray:
    """Return ``rows`` equal spectra with a line of 1 in the bins LINES."""
    S = np.zeros((rows, N_BINS))
    S[:, LINES] = 1.0
    return S


def waterfall_state(scale: str = "Linear") -> dict:
    """Return a waterfall state of 60 equal spectra over 0 to 16384 Hz, one bin per Hz."""
    freqs, rpms, S = np.arange(N_BINS, dtype=float), np.linspace(1000.0, 7000.0, 60), line_map(60)
    return {"kind": "waterfall", "key": "w", "name": "w", "short_title": "w", "title": "w", "xlabel": "Hz",
            "ylabel": "RPM", "freqs": freqs, "rpms": rpms, "S": S, "S_display": S, "rpms_display": rpms,
            "frame_rpms": rpms, "frame_spectra_linear": S, "scale": scale, "out_type": "Amplitude",
            "colorbar_label": "g", "viewport_max_points": 10000, "viewport_max_cols": 12288}


def picture(widget, ratio: float) -> np.ndarray:
    """Return the red channel of the widget painted with ``ratio`` device pixels per logical pixel."""
    image = QImage(int(widget.width() * ratio), int(widget.height() * ratio), QImage.Format.Format_RGB32)
    image.setDevicePixelRatio(ratio)
    QWidget.render(widget, image)  # QGraphicsView.render draws the scene only
    data = np.frombuffer(image.constBits().asarray(image.sizeInBytes()), np.uint8)
    return data.reshape(image.height(), image.bytesPerLine() // 4, 4)[:, :, 2].copy()


def line_brightness(plot_widget, plot_item, at, ratio: float = 1.0) -> np.ndarray:
    """Return the brightest pixel within one pixel of each data point ``at`` (x, y) of a pyqtgraph plot."""
    red = picture(plot_widget, ratio)
    found = []
    for x, y in at:
        p = plot_widget.viewportTransform().map(plot_item.getViewBox().mapViewToScene(QPointF(x, y)))
        col, row = int(p.x() * ratio), int(p.y() * ratio)
        found.append(red[row - 1:row + 2, max(col - 1, 0):col + 2].max())
    return np.array(found)


def test_peak_per_pixel(runner: TestRunner, gui: gui_tests.GuiSession):
    rng = np.random.default_rng(1)
    worst = 0.0
    for n in (1, 2, 3, 7, 50, 1000):
        for pixels in (1, 2, 5, 40, 999, 3000):
            for start, stop in ((0.0, n), (0.3 * n, 0.31 * n), (0.1 * n, 0.93 * n)):
                values, edges = rng.standard_normal(n), np.linspace(start, stop, pixels + 1)
                got = peak_per_pixel(values[None, :], edges, 1)[0]
                centres = np.arange(n) + 0.5
                expected = []
                for a, b in zip(edges[:-1], edges[1:]):
                    inside = values[(centres >= a) & (centres < b)]
                    expected.append(inside.max() if inside.size else values[min(int((a + b) / 2), n - 1)])
                worst = max(worst, float(np.abs(got - expected).max()))
                same = peak_per_pixel(values[:, None], edges, 0)[:, 0]
                worst = max(worst, float(np.abs(got - same).max()))
    runner.check("A pixel shows the peak of the cells centred in it, else the cell under it (108 sizes, both axes)",
                 worst == 0.0, f"largest difference {worst:g}")
    holes = peak_per_pixel(np.array([[1.0, np.nan, 3.0, np.nan, np.nan, np.nan]]), np.array([0.0, 2.0, 4.0, 6.0]), 1)
    runner.check("An invalid cell hides no valid neighbour", np.array_equal(holes, [[1.0, 3.0, np.nan]], equal_nan=True))


def test_waterfall_view(runner: TestRunner, gui: gui_tests.GuiSession):
    w = trdsp.WaterfallPlotWidget()
    w.resize(1200, 800)
    w.show()
    for scale in ("Linear", "dB"):
        state = waterfall_state(scale)
        w.set_state(state, color_cfg=GREY)
        w.clear_cursors()
        QTest.qWait(600)
        for ratio in (1.0, 1.5, 2.0):
            seen = line_brightness(w.upper, w.upper_item, [(f, 4000.0) for f in LINES], ratio)
            runner.check(f"Waterfall, {scale}, {ratio:g} pixels per point: all 41 lines of one bin have full colour",
                         seen.min() >= 254, f"darkest {seen.min()} of 255")
    state = waterfall_state()
    w.set_state(state, color_cfg=GREY)
    w.upper_item.showGrid(x=False, y=False)  # its lines would tint the lines below them
    image = next(item for item in w.upper_item.items if isinstance(item, PeakImageItem))
    low, high = image.levels
    line_brightness(w.upper, w.upper_item, [(LINES[0], 4000.0)])
    image.setLevels((low, low + 2.0 * (high - low)))
    seen = line_brightness(w.upper, w.upper_item, [(f, 4000.0) for f in LINES])
    runner.check("New colour limits in the same view are drawn at once", 100 < seen.max() < 160, f"brightest {seen.max()}")
    image.setLevels((low, high))
    rows = []
    for ratio in (1.0, 2.0):
        w.upper.devicePixelRatioF = lambda ratio=ratio: ratio
        rows.append(w._render_waterfall_view_from_frames(0.0, 16384.0, 1000.0, 7000.0)[1].size)
    del w.upper.devicePixelRatioF
    runner.check("A display scaled to 200 % gets twice the rows", 1.9 < rows[1] / rows[0] < 2.1, f"{rows}")
    shown = np.interp(state["freqs"], w.freqs_full_display, w.S_full_display[7])
    exact = np.isin(state["freqs"], w.freqs_full_display).all()
    runner.check("The values under the mouse hold every spectral line exactly", exact and np.array_equal(shown, state["S"][0]))
    for width in (4000.0, 300.0, 3.0):
        lo = LINES[20] - 0.4 * width
        w.upper_item.getViewBox().setXRange(lo, lo + width, padding=0.0)
        QTest.qWait(600)
        inside = [(f, 4000.0) for f in LINES if lo < f < lo + width]
        seen = line_brightness(w.upper, w.upper_item, inside)
        runner.check(f"Waterfall zoomed to {width:g} Hz: every line keeps full colour", seen.min() >= 254,
                     f"{len(inside)} lines, darkest {seen.min()}")
    w.close()


def test_waterfall_without_gaps(runner: TestRunner, gui: gui_tests.GuiSession):
    """A zoom rebuilds the map with another number of cells; the whole view must still be covered."""
    freqs, rpms = np.arange(1025) * 5000.0 / 2048, np.linspace(1000.0, 3000.0, 1000)
    S = np.zeros((rpms.size, freqs.size))
    w = trdsp.WaterfallPlotWidget()
    w.resize(1600, 560)  # here the zoomed maps hold more columns than the full one, which is what left a gap
    w.show()
    w.set_state({**waterfall_state(), "freqs": freqs, "rpms": rpms, "S": S, "S_display": S, "rpms_display": rpms,
                 "frame_rpms": rpms, "frame_spectra_linear": S}, color_cfg=GREY)
    w.clear_cursors()
    w.upper_item.showGrid(x=False, y=False)
    QTest.qWait(600)
    image = next(item for item in w.upper_item.items if isinstance(item, PeakImageItem))
    columns = [image.image.shape[1]]
    for factor in (0.8, 0.8, 0.8):
        w.zoom_axes(factor)
        QTest.qWait(600)
        columns.append(image.image.shape[1])
        (x0, x1), (y0, y1) = w.upper_item.getViewBox().viewRange()
        at = [(x0 + (x1 - x0) * i, y0 + (y1 - y0) * j) for i in np.linspace(0.02, 0.98, 25) for j in (0.1, 0.5, 0.9)]
        inside = [(x, y) for x, y in at if 0.0 < x < freqs[-1] and rpms[0] < y < rpms[-1]]
        white = int((line_brightness(w.upper, w.upper_item, inside) > 250).sum())
        runner.check(f"Waterfall after zoom by {factor:g}: the map (all black here) has no white part", white == 0,
                     f"{white} of {len(inside)} points white")
    runner.check("The zoomed maps held more columns than the full one", max(columns[1:]) > columns[0], f"{columns}")
    w.close()


def test_stft_and_curves(runner: TestRunner, gui: gui_tests.GuiSession):
    freqs, times = np.arange(N_BINS, dtype=float), np.arange(5000) * 0.01
    S = np.zeros((N_BINS, times.size), dtype=np.float32)
    S[LINES, :] = 1.0
    burst = np.arange(70, 4950, 211)
    S[:, burst] = 1.0
    state = {"kind": "stft", "key": "s", "name": "s", "short_title": "s", "title": "s", "xlabel": "s", "ylabel": "Hz",
             "times": times, "freqs": freqs, "S": S, "scale": "Linear", "colorbar_label": "g"}
    for mini in (False, True):
        w = trdsp.InteractivePlotWidget(mini=mini)
        w.resize(1000, 600)
        w.show()
        w.set_state(state, color_cfg=GREY)
        w._plot_item.showGrid(x=False, y=False)  # its lines would tint the lines below them
        QTest.qWait(50)
        seen = line_brightness(w._plot_widget, w._plot_item, [(20.005, f) for f in LINES] + [(times[c], 8200.0) for c in burst])
        runner.check(f"STFT{' preview' * mini}: no spectral line and no burst of one frame is lost", seen.min() >= 254,
                     f"{seen.size} lines, darkest {seen.min()}")
        w.close()
    y = np.zeros(1_000_000)
    y[123_457] = 1.0
    w = trdsp.InteractivePlotWidget(mini=True)
    w.resize(400, 200)
    w.show()
    w.set_state({**state, "kind": "time", "series": [{"x": np.arange(y.size) / 1e4, "y": y, "label": "y"}]})
    QTest.qWait(50)
    curve = w._plot_item.listDataItems()[0]
    runner.check("The preview of a time signal keeps a spike of one sample and stays light",
                 curve.curve.getData()[1].max() == 1.0 and curve.curve.getData()[1].size < 20_000,
                 f"{curve.curve.getData()[1].size} points")
    w.close()
    w = EnvelopeKurtogramWidget(mini=True)
    w.resize(400, 200)
    w.show()
    w.set_state({"kind": "envelope", "key": "e", "name": "e", "short_title": "e", "title": "e", "xlabel": "Hz",
                 "ylabel": "g", "freqs": np.arange(y.size) / 100.0, "spectrum": y, "scale": "Linear"})
    QTest.qWait(50)
    peak = max(item.curve.getData()[1].max() for item in w.env_item.listDataItems())
    runner.check("The preview of an envelope spectrum keeps a line of one bin", peak == 1.0, f"{peak:g}")
    w.close()


def curve_top(widget: EnvelopeKurtogramWidget, ratio: float) -> np.ndarray:
    """Return the first row with ink of the curve in every pixel column inside the axes of the envelope spectrum."""
    plot = widget.plots["env"]
    box = plot.getPlotItem().getViewBox().sceneBoundingRect()
    x0, x1, y0, y1 = (int(v * ratio) for v in (box.left() + 2, box.right() - 2, box.top() + 2, box.bottom() - 2))
    return np.argmax(picture(plot, ratio)[y0:y1, x0:x1] < 128, axis=0)  # red of the curve is 31, of the paper 255


def test_long_envelope_spectrum(runner: TestRunner, gui: gui_tests.GuiSession):
    """The reduced curve must look like the full one: at most one device pixel apart, and equal when zoomed in.

    A line may move sideways by a fifth of a pixel, so its column is compared with the neighbouring columns too.
    """
    noise = np.abs(np.random.default_rng(3).normal(0.0, 0.05, 600_001))
    noise[np.arange(5_000, 600_000, 9_973)] = np.linspace(0.3, 1.0, 60)
    w = EnvelopeKurtogramWidget()
    w.resize(1000, 600)
    w.show()
    w.set_state({"kind": "envelope", "key": "e", "name": "e", "short_title": "e", "title": "e", "xlabel": "Hz",
                 "ylabel": "g", "freqs": np.arange(noise.size) / 100.0, "spectrum": noise, "scale": "Linear"})
    w.env_item.showGrid(x=False, y=False)
    curve = w.env_item.listDataItems()[0]
    QTest.qWait(50)
    picture(w.plots["env"], 1.0)  # settles the width of the axis
    n_drawn = curve.curve.getData()[1].size
    runner.check("A long envelope spectrum is drawn with a few points per pixel", n_drawn < 20_000, f"{n_drawn} of {noise.size}")
    for label, span in (("whole", (0.0, 6000.0)), ("zoom", (2000.0, 2300.0)), ("one line", (2044.0, 2046.0))):
        w.env_item.setXRange(*span, padding=0)
        near = 1 if label == "one line" else 3
        for ratio in (1.0, 2.0):
            tops = []
            for reduced in (True, False):
                w.env_item.setDownsampling(ds=None if reduced else 1, auto=reduced, mode="peak")
                QTest.qWait(20)
                tops.append(curve_top(w, ratio))
            apart = max((minimum_filter1d(a, near) - b).max() for a, b in (tops, tops[::-1]))
            runner.check(f"Long envelope spectrum, {label}, {ratio:g} device pixels per pixel: same curve",
                         apart <= (0 if label == "one line" else 1), f"largest difference {apart} pixels")
    w.close()


def figure_brightness(fig: Figure, ax, at, path: str) -> np.ndarray:
    """Save ``fig`` with 300 dpi and return the brightest pixel within one pixel of each data point ``at``."""
    fig.savefig(path, dpi=300)
    red = imread(path)[:, :, 0]
    xy = ax.transData.transform(np.asarray(at)) * 300.0 / fig.dpi
    return np.array([red[red.shape[0] - 1 - int(y) - 1:red.shape[0] - int(y) + 1, int(x) - 1:int(x) + 2].max()
                     for x, y in xy])


def test_figures(runner: TestRunner, gui: gui_tests.GuiSession):
    path = os.path.join(gui.work_dir, "figure.png")
    points = [(f, 4000.0) for f in LINES]
    fig = Figure(figsize=(6, 4), dpi=100)
    ax = fig.add_subplot(111)
    draw_peak_image(ax, line_map(60), np.linspace(-0.5, N_BINS - 0.5, N_BINS + 1), np.linspace(1000, 7000, 61), cmap="gray")
    runner.check("Figure: every line of one bin has full colour", figure_brightness(fig, ax, points, path).min() > 0.99)
    runner.check("Figure: the axes end at the edges of the map",
                 ax.get_xlim() == (-0.5, N_BINS - 0.5) and ax.get_ylim() == (1000, 7000))
    ax.set_xlim(LINES[20] - 3, LINES[20] + 4)
    red = figure_brightness(fig, ax, [(LINES[20] + d, 4000.0) for d in (-1, -0.45, 0, 0.45, 1)], path)
    runner.check("Figure zoomed to 7 bins: the bright cell lies at its own frequency",
                 np.array_equal(red > 0.5, [False, True, True, True, False]), str(red))
    ax.set_xlim(20.0, N_BINS)
    ax.set_xscale("log")
    runner.check("Figure with a logarithmic axis: every line has full colour",
                 figure_brightness(fig, ax, points, path).min() > 0.99)

    window = trdsp.Waterfall2DStandaloneWindow(waterfall_state(), cmap_name="gray")
    for log in (True, False):
        window.chk_log.setChecked(log)
        ax = window.fig.axes[0]
        runner.check(f"2D window, {'logarithmic' if log else 'linear'} colours: every line has full colour",
                     figure_brightness(window.fig, ax, points, path).min() > 0.99)
    window.close()

    window = trdsp.Waterfall3DWindow({**waterfall_state(), "S": np.eye(60, N_BINS, 5000)})
    tops = [np.max(line.get_data_3d()[2]) for line in window.fig.axes[0].lines]
    at = np.concatenate([line.get_data_3d()[0][line.get_data_3d()[2] > 0.5] for line in window.fig.axes[0].lines])
    runner.check("3D window: the peak of every spectrum is drawn, near its frequency",
                 min(tops) == 1.0 and at.min() >= 4990 and at.max() <= 5070, f"{at.min():g} to {at.max():g} Hz")
    window.close()

    lines = np.arange(100, 5900, 61)
    S = np.zeros((90, 6000))
    S[:, lines] = 1.0
    signal = {"times": np.arange(9.0), "raw": np.zeros(9), "denoised": np.zeros(9), "rule": "r", "ylabel": "g"}
    state = {"times": np.arange(6000) + 0.5, "freqs": np.geomspace(10.0, 5000.0, 90), "S": S, "t_start": 0.0,
             "t_end": 6000.0, "voices_per_octave": 10, "colorbar_label": "g", "title": "t", "xlabel": "s", "ylabel": "Hz",
             "dwt": {"share_pct": np.ones(3), "bands": [("D", 1.0, 2.0)] * 3}, "signal": signal}
    fig = build_wavelet_figure(state, {"cmap": "gray", "vmin": 0.0, "vmax": 1.0})
    fig.draw_without_rendering()  # places the axes
    runner.check("Wavelet export: a burst of one column has full colour",
                 figure_brightness(fig, fig.axes[0], [(t + 0.5, 200.0) for t in lines], path).min() > 0.99)


def test_exports(runner: TestRunner, gui: gui_tests.GuiSession):
    """The exported file has 300 dpi and shows every line; the figure is caught on its way to the file."""
    w = gui.window
    w.cmb_spec_cmap.setCurrentText("gray")
    waterfall = waterfall_state()
    stft = {**waterfall, "kind": "stft", "times": waterfall["rpms"], "S": waterfall["S"].T}
    line = {**waterfall, "kind": "avg", "series": [{"x": np.arange(9.0), "y": np.arange(9.0), "label": "y"}]}
    envelope = {**waterfall, "kind": "envelope_spectrum", "spectrum": np.zeros(N_BINS)}
    save, figures = Figure.savefig, []
    for state, inches in ((waterfall, (12, 9)), (stft, (12, 6)), (line, (12, 6)), (envelope, None)):
        w._plot_states, w._active_plot_key, w._active_canvas = {"w": state}, "w", None
        Figure.savefig = lambda fig, *a, **k: (figures.append(fig), save(fig, *a, **k))[1]
        try:
            path = gui.export(f"_{state['kind']}.png")
        finally:
            Figure.savefig = save
        errors, fig = gui.take_errors(), figures[-1]
        size = imread(path).shape[1::-1]
        inches = inches or tuple(fig.get_size_inches())
        runner.check(f"Export of {state['kind']}: 300 dpi", not errors and size == tuple(int(300 * i) for i in inches),
                     f"{size[0]} x {size[1]} pixels, errors={errors}")
        if state is waterfall or state is stft:
            points = [(f, 4000.0)[::1 if state is waterfall else -1] for f in LINES]
            runner.check(f"Export of {state['kind']}: every line has full colour",
                         figure_brightness(fig, fig.axes[0], points, path).min() > 0.99)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--no-show", action="store_true", help="accepted for suite consistency; always headless")
    parser.parse_args()
    runner = TestRunner()
    with tempfile.TemporaryDirectory() as work_dir:
        gui = gui_tests.GuiSession(work_dir)
        for test in (test_peak_per_pixel, test_waterfall_view, test_waterfall_without_gaps, test_stft_and_curves,
                     test_long_envelope_spectrum, test_figures, test_exports):
            print(f"\n{test.__name__}")
            try:
                test(runner, gui)
            except Exception as exc:
                runner.check(test.__name__, False, repr(exc))
        gui.window.close()
    return 0 if runner.summary() else 1


if __name__ == "__main__":
    sys.exit(main())
