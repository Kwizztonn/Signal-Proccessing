"""
gui_validation.py
─────────────────────────────────────────────────────────────────────────────
End-to-end check of the main window: load a synthetic TDMS file, run every
analysis route through the real PlotWorker thread, and confirm that each result
is drawn and exported.  Runs headless (Qt "offscreen" platform).

Units: Hz, s, rev/min; vibration amplitude in g.

USAGE
-----
    python tests/gui_validation.py --no-show
"""

from __future__ import annotations

import argparse
import ast
import gc
import itertools
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Callable
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import matplotlib  # noqa: E402
import numpy as np  # noqa: E402

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

import pyqtgraph as pg  # noqa: E402
from nptdms import ChannelObject, TdmsWriter  # noqa: E402
from matplotlib.backends.backend_agg import FigureCanvasAgg  # noqa: E402
from PyQt6.QtCore import QPointF, Qt, QTimer  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import QApplication, QDialog, QFileDialog, QMessageBox  # noqa: E402

import Son_wth_logo_alphav1 as trdsp  # noqa: E402
from gui_widgets.diagnosis_widget import build_diagnosis_figure  # noqa: E402
from gui_widgets.error_log import default_log_path, start_log
from tests.diagnosis_validation import BALLS_9, family, machine, modulated, raised  # noqa: E402
from tests.envelope_validation import TestRunner  # noqa: E402
from tests.unv_import_validation import fetch_sample, function_58  # noqa: E402

FS_HZ = 4096.0
DURATION_S = 8.0
TONE_HZ = 250.0
TONE_PEAK_G = 2.0
FAULT_HZ = 64.0  # divides FS_HZ, so the impulse spacing is exactly 64 samples
RESONANCE_HZ = 1300.0


def write_synthetic_tdms(path: str) -> None:
    """Run-up with a unit 1X line, a steady tone and a bearing-like impulse train."""
    t = np.arange(int(FS_HZ * DURATION_S)) / FS_HZ
    noise = 0.01 * np.random.default_rng(1).standard_normal((3, t.size))
    rpm = 1200.0 + 3600.0 * t / DURATION_S
    phase = 2.0 * np.pi * np.cumsum(rpm / 60.0) / FS_HZ

    impulses = np.zeros_like(t)
    impulses[:: int(FS_HZ / FAULT_HZ)] = 1.0
    tau = np.arange(64) / FS_HZ
    ring = np.exp(-300.0 * tau) * np.sin(2.0 * np.pi * RESONANCE_HZ * tau)

    channels = {
        "Acc_runup": np.sin(phase) + noise[0],
        "Acc_tone": TONE_PEAK_G * np.sin(2.0 * np.pi * TONE_HZ * t) + noise[1],
        "Acc_bearing": np.convolve(impulses, ring)[: t.size] + noise[2],
        "Acc_gap": np.where(np.abs(t - 4.0) < 0.001, np.nan, 1.0),
        "RPM": rpm,
    }
    with TdmsWriter(path) as writer:
        writer.write_segment([ChannelObject("G", name, data) for name, data in channels.items()])


def measure_worker_threads() -> None:
    """Let coverage.py follow the QThread workers; it only hooks threads started through `threading`."""
    for worker in (trdsp.FileOpenWorker, trdsp.SheetLoadWorker, trdsp.PlotWorker):
        def traced(self, _run=worker.run):
            sys.settrace(threading.gettrace())
            _run(self)
        worker.run = traced


class GuiSession:
    """Main window with file dialogs answered and every reported error recorded."""

    def __init__(self, work_dir: str):
        self.work_dir = work_dir
        self.source = os.path.join(work_dir, "synthetic.tdms")
        self.errors: list[str] = []
        self.healthy_sources: list[str] = []  # answer of the dialog of 'Add healthy recordings...'
        write_synthetic_tdms(self.source)
        self.app = QApplication.instance() or QApplication([])
        QFileDialog.getOpenFileName = staticmethod(lambda *a, **k: (self.source, ""))
        QFileDialog.getOpenFileNames = staticmethod(lambda *a, **k: (list(self.healthy_sources), ""))
        QMessageBox.critical = staticmethod(lambda *a, **k: self.errors.append(str(a[2])))
        QMessageBox.information = staticmethod(lambda *a, **k: None)
        # PyQt6 routes exceptions raised inside slots here instead of to the caller.
        sys.excepthook = lambda _type, exc, _tb: self.errors.append(repr(exc))
        self.window = trdsp.MainWindow()
        self.window.show()

    def wait(self, timeout_s: float = 60.0) -> None:
        w = self.window
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            self.app.processEvents()
            if not any(w._thread_running(th) for th in (w._file_thread, w._sheet_thread, w._plot_thread)):
                break
            time.sleep(0.005)
        else:
            self.errors.append(f"worker still running after {timeout_s} s")
        self.app.processEvents()

    def take_errors(self) -> list[str]:
        errors, self.errors = self.errors, []
        return errors

    def state(self, kind: str) -> dict | None:
        found = [st for st in self.window._plot_states.values() if st.get("kind") == kind]
        return found[-1] if found else None

    def run_dialog(self, open_dialog, accept: bool = True) -> str:
        """Call open_dialog(), answer the modal dialog it shows, and return the dialog's class name."""
        seen: list[str] = []

        def answer():
            dialog = QApplication.activeModalWidget()
            if dialog is None:
                return
            timer.stop()
            seen.append(type(dialog).__name__)
            dialog.grab()  # paints every child, so paint-time errors surface too
            dialog.done(QDialog.DialogCode.Accepted if accept else QDialog.DialogCode.Rejected)

        timer = QTimer()
        timer.timeout.connect(answer)
        timer.start(20)
        open_dialog()
        timer.stop()
        return seen[0] if seen else "none"

    def export(self, suffix: str) -> str:
        path = os.path.join(self.work_dir, f"export{suffix}")
        QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: (path, ""))
        self.window._export_current_plot()
        return path


def test_load_and_spectrum(runner: TestRunner, gui: GuiSession):
    w = gui.window
    w.open_file()
    gui.wait()
    names = [w.list_channels.item(i).text() for i in range(w.list_channels.count())]
    runner.check("TDMS channels listed", names == ["Acc_runup", "Acc_tone", "Acc_bearing", "Acc_gap", "RPM"], str(names))

    w.fs_spin.setValue(FS_HZ)
    w.list_channels.clearSelection()
    w.list_channels.item(names.index("Acc_tone")).setSelected(True)
    w.plot()
    gui.wait()
    errors = gui.take_errors()
    series = gui.state("avg")["series"][0]
    freqs, amp = np.asarray(series["x"], float), np.asarray(series["y"], float)
    peak = int(np.argmax(np.where(freqs > 5.0, amp, 0.0)))
    # A steady tone centred on a bin must read its own RMS; 1 % covers the added noise.
    ok = abs(freqs[peak] - TONE_HZ) < 1.0 and abs(amp[peak] - TONE_PEAK_G / np.sqrt(2.0)) < 0.01 * TONE_PEAK_G
    runner.check("Averaged spectrum reads tone frequency and RMS", ok and not errors,
                 f"{freqs[peak]:.2f} Hz, {amp[peak]:.4f} g RMS, errors={errors}")


def test_rate_and_unit_from_tdms(runner: TestRunner, gui: GuiSession):
    """Nothing is typed: the rate and the unit come from the file, and what the file does not say is told."""
    w = gui.window
    synthetic, gui.source = gui.source, os.path.join(gui.work_dir, "with_properties.tdms")
    rate_hz, tone_hz = 6000.0, 416.75
    t = np.arange(int(12 * rate_hz)) / rate_hz
    properties = {"wf_increment": 1.0 / rate_hz, "unit_string": "m/s^2"}
    with TdmsWriter(gui.source) as writer:
        writer.write_segment([ChannelObject("G", "Acc", 9.80665 * np.sin(2.0 * np.pi * tone_hz * t), properties)])
    typed = w.fs_spin.value()
    w.chk_crop.setChecked(False)
    w.open_file()
    gui.wait()
    note = w.lbl_stats.text()
    w.plot()
    gui.wait()
    errors = gui.take_errors()
    series = gui.state("avg")["series"][0]
    freqs, amp = np.asarray(series["x"], float), np.asarray(series["y"], float)
    peak = int(np.argmax(amp))
    # Mark of the roadmap: one frequency bin, and 0.5 % of 0.7071 g RMS.
    runner.check("TDMS: the line is at the right frequency without a typed rate",
                 abs(freqs[peak] - tone_hz) <= freqs[1] and not errors, f"{freqs[peak]:.2f} Hz, errors={errors}")
    rms = float(np.sqrt(np.sum(amp ** 2) / 1.5))  # a Hann window spreads the power over 1.5 bins
    runner.check("TDMS: 1 g recorded in m/s^2 reads 0.7071 g RMS", abs(rms * np.sqrt(2.0) - 1.0) < 0.005, f"{rms:.5f}")
    runner.check("TDMS: the change of the unit is told", "to g: Acc" in note, note)
    gui.source = synthetic
    w.open_file()
    gui.wait()
    runner.check("TDMS: the typed rate comes back for a file without one", w.fs_spin.value() == typed
                 and "no sampling rate" in w.lbl_stats.text(), f"{w.fs_spin.value()} Hz, {w.lbl_stats.text()}")


def test_missing_samples(runner: TestRunner, gui: GuiSession):
    """A gap must not be drawn as zeros; the end of a shorter table column is no gap."""
    w = gui.window
    for channel, part in (("Acc_gap", "first at 3.999 s"), ("Acc_tone", None)):
        w.list_channels.clearSelection()
        w.list_channels.findItems(channel, Qt.MatchFlag.MatchExactly)[0].setSelected(True)
        w.plot()
        gui.wait()
        errors = gui.take_errors()
        runner.check(f"Spectrum of {channel}", (len(errors) == 1 and part in errors[0] and channel in errors[0])
                     if part else not errors, str(errors))
    w.cmb_wf_acc_channel.setCurrentText("Acc_gap")
    w.plot_waterfall()
    gui.wait()
    errors = gui.take_errors()
    runner.check("Waterfall of a vibration with a gap", len(errors) == 1 and "Acc_gap" in errors[0], str(errors))
    w.cmb_wf_acc_channel.setCurrentText("Acc_runup")
    w.cmb_env_channel.setCurrentText("Acc_gap")
    w.btn_env_compute.click()
    gui.wait()
    errors = gui.take_errors()
    runner.check("Envelope of a vibration with a gap", len(errors) == 1 and "Acc_gap" in errors[0], str(errors))

    synthetic, gui.source = gui.source, os.path.join(gui.work_dir, "short_column.csv")
    with open(gui.source, "w", encoding="utf-8") as handle:
        handle.write("Long,Short\n" + "".join(f"{np.sin(0.3 * i)},{np.cos(0.3 * i) if i < 9000 else ''}\n"
                                              for i in range(10000)))
    w.open_file()
    gui.wait()
    w.list_channels.clearSelection()
    w.list_channels.item(1).setSelected(True)
    w.plot()
    gui.wait()
    errors = gui.take_errors()
    runner.check("A shorter column ends where its numbers end", not errors, str(errors))
    gui.source = synthetic
    w.open_file()
    gui.wait()


def test_settings_without_effect(runner: TestRunner, gui: GuiSession):
    """A setting that cannot do what it says is named in the title of the plot, so also in the exported figure."""
    w = gui.window

    def titles(run: Callable[[], None]) -> list[str]:
        w._plot_states.clear()
        run()
        gui.wait()
        errors = gui.take_errors()
        return [str(errors)] if errors else [st["title"] for st in w._plot_states.values()]

    def check(name: str, run: Callable[[], None], expected: str | None) -> None:
        shown = titles(run)
        runner.check(name, bool(shown) and all((expected in t) if expected else "WARNING" not in t for t in shown),
                     shown[0][-160:] if shown else "no plot")

    w.list_channels.clearSelection()
    w.list_channels.findItems("Acc_tone", Qt.MatchFlag.MatchExactly)[0].setSelected(True)
    check("Spectrum, no filter, whole record", w.plot, None)
    w.chk_filter.setChecked(True)
    check("Spectrum, filter on, data 'Unfiltered'", w.plot, "WARNING: the Butterworth filter is on, but the data source is Unfiltered")
    w.cmb_data_source.setCurrentText("Filtered")
    check("Spectrum, filter on, data 'Filtered'", w.plot, None)
    w.cmb_data_source.setCurrentText("Unfiltered")
    w.chk_filter.setChecked(False)
    w.chk_crop.setChecked(True)
    w.t0_spin.setValue(5.0)
    w.t1_spin.setValue(500.0)
    check("Spectrum, time window longer than the record", w.plot, "WARNING: the time window goes to 500 s, 'Acc_tone' ends at 8 s")
    w.t1_spin.setValue(8.0)
    check("Spectrum, time window up to the end of the record", w.plot, None)
    w.t1_spin.setValue(6.0)
    nfft = w.cmb_nfft.currentText()
    w.cmb_nfft.setCurrentText("8192")
    check("Spectrum, record shorter than NFFT", w.plot,
          "'Acc_tone' has 4096 samples, fewer than NFFT 8192: the rest is zeros, and lines closer than 1 Hz are not separated")
    w.cmb_nfft.setCurrentText(nfft)
    w.chk_crop.setChecked(False)
    w.chk_env_crop.setChecked(True)
    w.env_t1_spin.setValue(500.0)
    w.cmb_env_channel.setCurrentText("Acc_tone")
    check("Envelope, time window longer than the record", w.btn_env_compute.click, "goes to 500 s, 'Acc_tone' ends at 8 s")
    w.chk_env_crop.setChecked(False)

    check("Waterfall, no filter", w.plot_waterfall, None)
    w.chk_wf_filter.setChecked(True)
    w.cmb_wf_filter_target.setCurrentText("None")
    check("Waterfall, filter on, target 'None'", w.plot_waterfall, "WARNING: the Butterworth filter is on, but its target is None")
    w.cmb_wf_filter_target.setCurrentText("Acceleration")
    check("Waterfall, filter on, target 'Acceleration'", w.plot_waterfall, None)
    w.cmb_wf_filter_target.setCurrentText("None")
    w.chk_wf_filter.setChecked(False)
    rate = w.wf_rpm_fs_spin.value()
    w.wf_rpm_fs_spin.setValue(1.5 * rate)
    check("Waterfall, records of different length", w.plot_waterfall, "WARNING: RPM record lasts 5.333 s, vibration 8 s")
    w.wf_rpm_fs_spin.setValue(rate)

    original = trdsp.apply_order_tracking_filter
    trdsp.apply_order_tracking_filter = lambda *a, **k: 1 / 0
    mode = w.cmb_wf_otf_mode.currentText()
    w.chk_wf_otf.setChecked(True)
    w.cmb_wf_otf_mode.setCurrentText("Frequency-domain order mask")
    check("Waterfall, order filter fails: an error, not an unfiltered plot", w.plot_waterfall, "division by zero")
    trdsp.apply_order_tracking_filter = original
    w.cmb_wf_otf_mode.setCurrentText(mode)
    w.chk_wf_otf.setChecked(False)


def test_no_channel_selected(runner: TestRunner, gui: GuiSession):
    w = gui.window
    w.list_channels.setCurrentRow(0)
    w.list_channels.clearSelection()
    before = dict(w._plot_states)
    w.plot()
    gui.wait()
    errors = gui.take_errors()
    runner.check("Nothing selected: a message, not the plot of the first channel",
                 len(errors) == 1 and "No channel" in errors[0] and w._plot_states == before, str(errors))


def test_waterfall_choices_stay(runner: TestRunner, gui: GuiSession):
    """Orders and colours chosen in the Waterfall View stay for the next plot, and the exported figure has them."""
    w = gui.window
    w.plot_waterfall()
    gui.wait()
    canvas = w._waterfall_view_widget.canvas
    canvas.clear_cursors()
    canvas.add_cursor(0.5)
    canvas.add_cursor(3.25)
    canvas._open_waterfall_advanced_settings()
    dialog = canvas._waterfall_advanced_dialog
    before = {name: w._plot_color_cfg()[name] for name in ("cmap", "reverse")}
    for cmap in ("magma", "gray"):
        dialog.cmb_colormap.setCurrentText(cmap)
        dialog.chk_reverse_colors.setChecked(True)
        dialog.apply_to_plot()
        kept, original = [], trdsp.Figure.savefig
        trdsp.Figure.savefig = lambda figure, *a, **k: kept.append(figure)
        try:
            gui.export("_colours.png")
        finally:
            trdsp.Figure.savefig = original
        maps = {image.get_cmap().name for figure in kept for ax in figure.axes for image in (*ax.images, *ax.collections)}
        runner.check(f"Exported waterfall has the colours of the screen ({cmap})", f"{cmap}_r" in maps, str(maps))
    dialog.close()
    w.plot_waterfall()
    gui.wait()
    new = w._waterfall_view_widget.canvas
    orders = [c.order for c in new._cursors]
    lowest = new._upper_image_item.getColorMap().map(0.0, mode="float")
    runner.check("The next waterfall keeps the typed orders", new is not canvas and orders == [0.5, 3.25], str(orders))
    runner.check("The next waterfall keeps the colours", np.allclose(lowest, matplotlib.colormaps["gray_r"](0.0), atol=0.01), str(lowest))
    errors = gui.take_errors()
    runner.check("No error on the way", not errors, str(errors))
    w.cmb_spec_cmap.setCurrentText(before["cmap"])
    w.chk_spec_cmap_reverse.setChecked(before["reverse"])


def test_envelope_inputs(runner: TestRunner, gui: GuiSession):
    w = gui.window
    w.env_rpm_spin.setValue(0.0)
    w.btn_env_bearing.click()
    errors = gui.take_errors()
    runner.check("Bearing frequencies at 0 rpm: a message, not 0 Hz",
                 len(errors) == 1 and "rpm" in errors[0].lower() and "=0 Hz" not in w.lbl_env_bearing.text(),
                 f"{errors} {w.lbl_env_bearing.text()}")
    w.cmb_env_channel.setCurrentText("Acc_bearing")
    w.env_fs_spin.setValue(FS_HZ)
    for low, high, want in ((1000.0, 0.0, (1000.0, FS_HZ / 2)), (0.0, 1000.0, (0.0, 1000.0)), (0.0, 0.0, None)):
        w.env_band_low_spin.setValue(low)
        w.env_band_high_spin.setValue(high)
        w.btn_env_compute.click()
        gui.wait()
        errors = gui.take_errors()
        band = gui.state("envelope_spectrum")["band"]
        runner.check(f"Envelope band {low:g} to {high:g} Hz, where 0 reads 'None'", not errors and band == want, f"{band} {errors}")
    w.env_band_low_spin.setValue(FS_HZ)
    w.btn_env_compute.click()
    gui.wait()
    errors = gui.take_errors()
    runner.check("Envelope band that starts above fs/2 is refused", len(errors) == 1, str(errors))
    w.env_band_low_spin.setValue(0.0)


def test_envelope_labels(runner: TestRunner, gui: GuiSession):
    """The four bearing lines lie within 200 Hz of a 2 kHz axis: their names must be readable all the same."""
    w = gui.window
    w.env_rpm_spin.setValue(1797.0)
    w.btn_env_bearing.click()
    w.env_band_low_spin.setValue(1000.0)
    w.env_band_high_spin.setValue(1500.0)
    for kind, button in (("envelope_spectrum", w.btn_env_compute), ("kurtogram", w.btn_env_kurtogram)):
        button.click()
        gui.wait()
        kept, original = [], trdsp.Figure.savefig
        trdsp.Figure.savefig = lambda figure, *a, **k: kept.append(figure)
        try:
            gui.export("_labels.png")
        finally:
            trdsp.Figure.savefig = original
        renderer = FigureCanvasAgg(kept[0])
        renderer.draw()
        boxes = [text.get_window_extent(renderer.get_renderer()) for text in kept[0].axes[-1 if kind == "envelope_spectrum" else 1].texts]
        clash = [(a, b) for a, b in itertools.combinations(boxes, 2) if a.overlaps(b)]
        runner.check(f"{kind}: the exported bearing names do not overlap", len(boxes) == 4 and not clash, f"{len(boxes)} names, {len(clash)} overlaps")
        canvas = w._active_canvas
        labels = [item.label for item in canvas.env_item.items if isinstance(item, pg.InfiniteLine)]
        boxes = [label.sceneBoundingRect().adjusted(4, 4, -4, -4) for label in labels]  # without Qt's empty margin of 4 px
        clash = [(a, b) for a, b in itertools.combinations(boxes, 2) if a.intersects(b)]
        runner.check(f"{kind}: the bearing names on the screen do not overlap", len(boxes) == 4 and not clash, f"{len(boxes)} names, {len(clash)} overlaps")
        shown = [canvas.title.isVisible(), canvas.env_item.titleLabel.isVisible()]
        runner.check(f"{kind}: one title", not any(shown), str(shown))
        stats = gui.state(kind)["stats_text"]
        runner.check(f"{kind}: the band is written without a power of ten", "e+" not in stats, stats)
    errors = gui.take_errors()
    runner.check("No error with bearing lines", not errors, str(errors))
    w.env_rpm_spin.setValue(0.0)
    w.env_band_low_spin.setValue(0.0)
    w.env_band_high_spin.setValue(0.0)


def test_help_statements(runner, gui):
    """Statements that a run of the program had shown to be wrong are gone, and the headings read as typed."""
    w = gui.window
    boxes = [box for box, _ in w._help_sections]
    headings = [box.title().replace("&&", "&") for box in boxes]
    runner.check("help headings: '&' as typed", len(headings) == 5 and not any("amp;" in h or "&" in b.title().replace("&&", "")
                                                                               for h, b in zip(headings, boxes)), str(headings))
    keys = re.findall(r'_help_html\("(\w+)"\)', Path(trdsp.__file__).read_text(encoding="utf-8"))
    text = " ".join([t for _, t in w._help_sections] + [w._help_html(key).lower() for key in keys])
    wrong = ["horizontal lines", "slope 1/60", "hidden by default", "computed order tracking", "spike-rejection option",
             "excluded from the waterfall", "num spectra", "/ spectra /", "png/pdf/tdms", "saves selected channels",
             "shifts the entire", "wrong values shift", "depends on the hop size", "phase characteristics",
             "for fixed-frequency resonances", "ncode-like", "true filter", "can still be added", "filter before plotting",
             "a unv file fills it in", "read out by interpolation"]
    left = [phrase for phrase in wrong if phrase in text]
    runner.check("help: no statement known to be wrong", not left, str(left))
    runner.check("help: says where the error log is", str(default_log_path()).lower() in text)
    runner.check("help: the order filter has its own text on the filter order", "wf_otf_order" in keys)


def test_axes_show_plain_numbers(runner: TestRunner, gui: GuiSession):
    """0.0006 g must not be drawn as 0.6 with a small "(x0.001)" in the axis title."""
    axes = [axis for plot in gui.window.findChildren(pg.PlotWidget) for axis in (plot.getAxis("left"), plot.getAxis("bottom"))]
    scaled = [axis.labelText for axis in axes if axis.autoSIPrefix]
    runner.check("No axis divides its numbers by itself", len(axes) > 10 and not scaled, f"{len(axes)} axes, {scaled}")


def test_envelope_export_follows_the_screen(runner: TestRunner, gui: GuiSession):
    """The exported envelope and kurtogram show the part of the axes and the colours that are on the screen."""
    w = gui.window
    before = (w.cmb_spec_cmap.currentText(), w.chk_spec_cmap_reverse.isChecked(), w.chk_manual_clim.isChecked())
    for kind, button in (("envelope_spectrum", w.btn_env_compute), ("kurtogram", w.btn_env_kurtogram)):
        button.click()
        gui.wait()
        if kind == "kurtogram":
            w.cmb_spec_cmap.setCurrentText("hot")
            w.chk_spec_cmap_reverse.setChecked(True)
            bar = w._active_canvas._color_bar
            low, high = bar.levels()
            limits = (low + 0.25 * (high - low), low + 0.5 * (high - low))
            bar.setLevels(limits)
            bar.sigLevelsChangeFinished.emit(bar)  # what a drag of the bar ends with
        canvas = w._active_canvas
        full = np.array(canvas.plots["env"].viewRange())
        kept, original = [], trdsp.Figure.savefig
        trdsp.Figure.savefig = lambda figure, *a, **k: kept.append(figure)
        try:
            gui.export("_whole.png")
            canvas.zoom_axes(0.5)
            gui.export("_zoom.png")
        finally:
            trdsp.Figure.savefig = original
        whole = kept.pop(0).axes[1 if kind == "kurtogram" else 0]
        runner.check(f"{kind}: without a zoom the exported spectrum keeps its margin around the whole result",
                     whole.get_xlim()[0] < full[0][0] and whole.get_ylim()[1] > full[1][1], f"{whole.get_xlim()} {whole.get_ylim()}, screen {full.tolist()}")
        panels = {"kurt": kept[0].axes[0], "env": kept[0].axes[1]} if kind == "kurtogram" else {"env": kept[0].axes[0]}
        for name, ax in panels.items():
            shown = np.array(canvas.plots[name].viewRange())
            # 1e-9 of the range: the limits are handed over, not computed.
            same = np.allclose([ax.get_xlim(), ax.get_ylim()], shown, rtol=1e-9, atol=1e-9 * np.ptp(shown))
            runner.check(f"{kind}: the exported '{name}' panel shows the zoomed part", same and (name != "env" or not np.allclose(shown, full)),
                         f"{ax.get_xlim()} {ax.get_ylim()}, screen {shown.tolist()}")
        if kind == "kurtogram":
            image = panels["kurt"].images[0]
            # 1e-6: the limits pass through spin boxes with 6 decimals.
            runner.check("kurtogram: the exported colours are those of the screen",
                         image.get_cmap().name == "hot_r" and np.allclose(image.get_clim(), limits, atol=1e-6),
                         f"{image.get_cmap().name} {image.get_clim()}, screen hot_r {limits}")
    errors = gui.take_errors()
    runner.check("Zoomed exports raise no error", not errors, str(errors))
    w.cmb_spec_cmap.setCurrentText(before[0])
    w.chk_spec_cmap_reverse.setChecked(before[1])
    w.chk_manual_clim.setChecked(before[2])


def exported_figures(gui: GuiSession, run: Callable[[], None]) -> list[tuple[str, bool]]:
    """Title of every figure that ``run`` saves, and whether the title fits into the figure."""
    saved, original = [], trdsp.Figure.savefig

    def savefig(figure, *args, **kwargs):
        original(figure, *args, **kwargs)
        FigureCanvasAgg(figure).draw()  # the text was last measured for the resolution of the file
        box = figure._suptitle.get_window_extent()
        top = max(ax.get_window_extent().y1 for ax in figure.axes)
        saved.append((figure.get_suptitle(), box.x0 >= 0 and box.x1 <= figure.bbox.x1 and top <= box.y0
                      and box.y1 <= figure.bbox.y1))

    trdsp.Figure.savefig = savefig
    QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: (os.path.join(gui.work_dir, "figure.png"), ""))
    try:
        run()
    finally:
        trdsp.Figure.savefig = original
    return saved


def test_export_button_of_a_tab(runner: TestRunner, gui: GuiSession):
    """'Export Figure' of a tab saves the figure of that tab, whatever is selected elsewhere."""
    w = gui.window
    w._clear_envelope_result()
    w._clear_wavelet_result()
    w.cmb_wav_channel.setCurrentText("Acc_tone")
    w.btn_wav_compute.click()
    gui.wait()
    w.plot_waterfall()
    gui.wait()
    saved = exported_figures(gui, w.btn_env_export.click)
    errors = gui.take_errors()
    runner.check("Envelope tab without a result saves nothing", not saved, f"{saved} {errors}")
    w.cmb_env_channel.setCurrentText("Acc_bearing")
    w.btn_env_compute.click()
    gui.wait()
    w.plot_waterfall()
    gui.wait()
    saved = exported_figures(gui, w.btn_env_export.click)
    runner.check("Envelope tab saves the envelope while a waterfall is selected",
                 len(saved) == 1 and "Envelope" in saved[0][0] and saved[0][1] and not gui.take_errors(), str(saved))
    w._set_active_canvas(w._waterfall_view_widget.canvas, w._waterfall_view_widget.plot_key)
    saved = exported_figures(gui, w._export_current_plot)
    runner.check("The long title of a waterfall fits into the exported figure",
                 len(saved) == 1 and "Waterfall" in saved[0][0] and saved[0][1], str(saved))


def test_bearing_lines_follow_the_speed(runner: TestRunner, gui: GuiSession):
    """Bearing lines of an earlier speed or geometry must not be drawn as if they belonged to the typed one."""
    w = gui.window
    w.cmb_env_channel.setCurrentText("Acc_bearing")

    def lines() -> dict:
        w.btn_env_compute.click()
        gui.wait()
        return gui.state("envelope_spectrum").get("bearing_freqs") or {}

    w.env_rpm_spin.setValue(1797.0)
    w.btn_env_bearing.click()
    first = lines()
    w.env_rpm_spin.setValue(1200.0)
    text, second = w.lbl_env_bearing.text(), lines()
    runner.check("Speed changed: the old lines and numbers are gone", bool(first) and not second and "BPFO=" not in text,
                 f"{text} {second}")
    w.btn_env_bearing.click()
    third = lines()
    # The fault frequencies are proportional to the speed.
    runner.check("Calculated again: the lines of the new speed",
                 bool(third) and all(abs(third[k] / first[k] - 1200.0 / 1797.0) < 1e-9 for k in first), str(third))
    w.env_ball_d_spin.setValue(60.0)
    w.btn_env_bearing.click()
    told = gui.take_errors()
    runner.check("Impossible bearing: an error and no lines", len(told) == 1 and not lines(), str(told))
    w.env_ball_d_spin.setValue(10.0)
    w.env_rpm_spin.setValue(0.0)
    gui.take_errors()


def test_names_of_saved_files(runner: TestRunner, gui: GuiSession):
    """A name typed without its extension must not replace a file silently: the system dialog looks for the typed name."""
    w = gui.window
    kept = {ext: os.path.join(gui.work_dir, f"kept{ext}") for ext in (".png", ".pdf", ".tdms")}
    typed = os.path.join(gui.work_dir, "kept")
    w.list_channels.clearSelection()
    w.list_channels.findItems("Acc_tone", Qt.MatchFlag.MatchExactly)[0].setSelected(True)
    for run in (w.plot_waterfall, w.plot):
        run()
        gui.wait()
    dialog = trdsp.ExportCroppedTdmsDialog(["Acc"], w)
    standalone = trdsp.Waterfall2DStandaloneWindow(gui.state("waterfall"))
    w._active_plot_key = gui.state("avg")["key"]

    routes = ((w._export_current_plot, ".png"), (w._export_current_plot, ".pdf"), (standalone._save_image, ".png"),
              (dialog._browse_output, ".tdms"))
    chosen = {".png": "PNG (*.png)", ".pdf": "PDF (*.pdf)", ".tdms": "TDMS Files (*.tdms)"}
    question, asked = QMessageBox.question, []
    for run, ext in routes:
        QFileDialog.getSaveFileName = staticmethod(lambda *a, _ext=ext, **k: (typed, chosen[_ext]))
        for answer in (QMessageBox.StandardButton.No, QMessageBox.StandardButton.Yes):
            with open(kept[ext], "wb") as handle:
                handle.write(b"old")
            asked.clear()
            dialog.edit_output.setText("")
            QMessageBox.question = staticmethod(lambda *a, _answer=answer, **k: (asked.append(a[2]), _answer)[1])
            run()
            # The crop dialog only hands the name over.
            replaced = dialog.edit_output.text() == kept[ext] if ext == ".tdms" else os.path.getsize(kept[ext]) > 3
            errors = gui.take_errors()
            agreed = answer == QMessageBox.StandardButton.Yes
            runner.check(f"{run.__name__}: '{ext}' is added and an old file asked about once, answer {answer.name}",
                         len(asked) == 1 and kept[ext] in asked[0] and replaced == agreed and not errors,
                         f"asked {asked}, replaced: {replaced}, errors={errors}")
    QMessageBox.question = question
    standalone.close()
    dialog.close()


def test_waterfall_is_drawn(runner: TestRunner, gui: GuiSession):
    w = gui.window
    w._open_waterfall_source("acc")
    w._open_waterfall_source("rpm")
    w.cmb_wf_acc_channel.setCurrentText("Acc_runup")
    w.cmb_wf_rpm_channel.setCurrentText("RPM")
    w.wf_fs_spin.setValue(FS_HZ)
    w.wf_rpm_fs_spin.setValue(FS_HZ)
    w.wf_nfft.setCurrentText("4096")
    w.plot_waterfall()
    gui.wait()
    errors = gui.take_errors()

    state = gui.state("waterfall")
    freqs, rpms, amp = (np.asarray(state[k], float) for k in ("freqs", "rpms", "S"))
    offset_hz = np.abs(freqs[np.argmax(amp, axis=1)] - rpms / 60.0)
    df = freqs[1] - freqs[0]
    runner.check("Waterfall ridge follows 1X", float(offset_hz.max()) <= df,
                 f"max |f - RPM/60| = {offset_hz.max():.2f} Hz, df = {df:.2f} Hz")

    view = w._waterfall_view_widget
    drawn = view is not None and view.canvas.state is state
    runner.check("Waterfall is drawn on its canvas", drawn and not errors, f"errors={errors}")

    active = w._active_plot_key == state["key"]
    path = gui.export("_waterfall.png")
    errors = gui.take_errors()
    runner.check("Waterfall export writes a file", active and os.path.isfile(path) and not errors, f"errors={errors}")


def test_dialogs(runner: TestRunner, gui: GuiSession):
    w = gui.window
    waterfall = w._waterfall_view_widget.canvas
    dialogs = [
        ("BandEditorDialog", w._edit_custom_bands),
        ("QDialog", w._open_plot_view_advanced_dialog),
        ("ExportCroppedTdmsDialog", w._export_cropped_tdms),
        ("Waterfall2DStandaloneWindow", waterfall.open_2d_standalone_window),
        ("Waterfall3DWindow", waterfall.open_3d_window),
    ]
    for expected, open_dialog in dialogs:
        shown = gui.run_dialog(open_dialog, accept=expected == "BandEditorDialog")
        errors = gui.take_errors()
        runner.check(f"{expected} opens and closes ({open_dialog.__name__})", shown == expected and not errors,
                     f"shown: {shown}, errors={errors}")

    waterfall._open_waterfall_advanced_settings()
    advanced = waterfall._waterfall_advanced_dialog
    bands_dialog = gui.run_dialog(advanced._edit_bands)
    waterfall.waterfall_display_settings["color_mode"] = "Continuous"
    advanced.close()
    errors = gui.take_errors()
    runner.check("Waterfall advanced settings open the band editor", bands_dialog == "BandEditorDialog" and not errors,
                 f"shown: {bands_dialog}, errors={errors}")


def test_mouse(runner: TestRunner, gui: GuiSession):
    """A real left click marks a point; moving the pointer shows its coordinates."""
    w = gui.window
    waterfall = w._waterfall_view_widget.canvas
    w.tabs.setCurrentWidget(w.tab_waterfall_view)
    gui.app.processEvents()
    view, box = waterfall.upper, waterfall.upper_item.getViewBox()
    pos = view.mapFromScene(box.mapViewToScene(QPointF(box.viewRect().center())))
    QTest.mouseMove(view.viewport(), pos)
    QTest.qWait(60)  # the hover label is rate limited to 35 updates per second
    hover = waterfall.upper_hover_label
    runner.check("Waterfall shows coordinates under the pointer", hover.isVisible() and hover.text() != "", hover.text())
    QTest.mouseClick(view.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, pos)
    gui.app.processEvents()
    count = len(waterfall._upper_click_annotations)
    errors = gui.take_errors()
    runner.check("A click marks one point on the waterfall", count == 1 and not errors, f"{count} marks, errors={errors}")

    w.tabs.setCurrentWidget(w.tab_plot)
    w._show_inline_detail(gui.state("avg")["key"])
    plain = w._active_canvas
    QTest.qWait(60)  # the new plot reaches its place in the page only after some event rounds
    view, box = plain._plot_widget, plain._view_box
    pos = view.mapFromScene(box.mapViewToScene(QPointF(box.viewRect().center())))
    QTest.mouseMove(view.viewport(), pos)
    QTest.qWait(60)
    hover = plain.hover_label
    runner.check("Spectrum shows coordinates under the pointer", hover.isVisible() and hover.text() != "", hover.text())
    QTest.mouseClick(view.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, pos)

    for name, item, marks in (("waterfall", waterfall.upper_item, waterfall._upper_click_annotations),
                              ("spectrum", plain._plot_item, plain._click_annotations)):
        drawn = len(item.items)
        QTest.mouseClick(marks[0]["close_btn"], Qt.MouseButton.LeftButton)
        errors = gui.take_errors()
        runner.check(f"The x button removes the mark and its label from the {name}",
                     not marks and drawn - len(item.items) == 2 and not errors,
                     f"{len(marks)} marks left, {drawn - len(item.items)} items removed, errors={errors}")


def test_envelope_tab(runner: TestRunner, gui: GuiSession):
    w = gui.window
    w.cmb_env_channel.setCurrentText("Acc_bearing")
    w.env_fs_spin.setValue(FS_HZ)
    w.env_band_low_spin.setValue(RESONANCE_HZ - 300.0)
    w.env_band_high_spin.setValue(RESONANCE_HZ + 300.0)
    for kind, button in (("envelope_spectrum", w.btn_env_compute), ("kurtogram", w.btn_env_kurtogram)):
        button.click()
        gui.wait()
        errors = gui.take_errors()
        state = gui.state(kind)
        drawn = w._active_canvas is not None and w._active_canvas.plot_state is state
        runner.check(f"{kind} is drawn on its canvas", state is not None and drawn and not errors, f"errors={errors}")
        path = gui.export(f"_{kind}.png")
        errors = gui.take_errors()
        runner.check(f"{kind} export writes a file", os.path.isfile(path) and not errors, f"errors={errors}")
        prefix = "envelope_" if kind == "kurtogram" else ""
        freqs, spec = state[prefix + "freqs"], state[prefix + "spectrum"]
        peak = float(freqs[np.argmax(np.where(freqs > 5.0, spec, 0.0))])
        runner.check(f"{kind} result peaks at the fault frequency", abs(peak - FAULT_HZ) <= 1.0 / DURATION_S,
                     f"{peak:.3f} Hz, expected {FAULT_HZ:.1f} Hz")

    canvas = w._active_canvas
    image_hz = canvas._image_item.mapRectToParent(canvas._image_item.boundingRect())
    runner.check("Kurtogram image spans 0 to fs/2", np.allclose([image_hz.left(), image_hz.right()], [0.0, FS_HZ / 2]),
                 f"{image_hz.left():.1f} to {image_hz.right():.1f} Hz")
    check_recolour(runner, gui, "Kurtogram")


def check_recolour(runner: TestRunner, gui: GuiSession, label: str):
    """Colour changes keep the zoom, replace the colour bar and leave "reset view" on the full range."""
    w = gui.window
    canvas = w._active_canvas
    full = np.array(canvas._image_item.getViewBox().viewRange())
    canvas.zoom_axes(0.5)
    zoomed = np.array(canvas._image_item.getViewBox().viewRange())
    w.cmb_spec_cmap.setCurrentText("hot")
    w.chk_spec_cmap_reverse.setChecked(True)
    kept = np.allclose(canvas._image_item.getViewBox().viewRange(), zoomed)
    bars = sum(isinstance(item, pg.ColorBarItem) for item in canvas._image_item.scene().items())
    lowest = canvas._image_item.getColorMap().map(0.0, mode="float")
    expected = matplotlib.colormaps["hot_r"](0.0)
    canvas.reset_view()
    restored = np.allclose(canvas._image_item.getViewBox().viewRange(), full)
    errors = gui.take_errors()
    runner.check(f"{label}: new colormap keeps the zoom", kept and not errors, f"errors={errors}")
    runner.check(f"{label}: one colour bar after a redraw", bars == 1, str(bars))
    runner.check(f"{label}: the chosen colormap is shown", np.allclose(lowest, expected, atol=0.01), str(lowest))
    runner.check(f"{label}: reset view restores the full range", restored, "")

    low, high = canvas._color_bar.levels()
    target = (low + 0.25 * (high - low), low + 0.5 * (high - low))
    canvas._color_bar.setLevels(target)
    canvas._color_bar.sigLevelsChangeFinished.emit(canvas._color_bar)  # what a drag of the bar ends with
    shown = canvas._image_item.levels
    # The limits pass through spin boxes with 6 decimals.
    ok = np.allclose(shown, target, atol=1e-6) and w.chk_manual_clim.isChecked()
    errors = gui.take_errors()
    runner.check(f"{label}: dragged colour limits are kept", ok and not errors, f"{shown}, expected {target}, {errors}")
    w.chk_manual_clim.setChecked(False)
    w.chk_spec_cmap_reverse.setChecked(False)
    w.cmb_spec_cmap.setCurrentText("viridis")


def test_wavelet_tab(runner: TestRunner, gui: GuiSession):
    w = gui.window
    w.wav_fs_spin.setValue(FS_HZ)
    w.cmb_wav_channel.setCurrentText("Acc_tone")
    w.chk_wav_crop.setChecked(True)
    w.wav_t0_spin.setValue(2.0)
    w.wav_t1_spin.setValue(6.0)
    w.btn_wav_compute.click()
    gui.wait()
    errors = gui.take_errors()
    state = gui.state("wavelet_scalogram")
    drawn = state is not None and w._active_canvas.plot_state is state
    runner.check("Wavelet result is drawn on its canvas", drawn and not errors, f"errors={errors}")

    middle = state["S"][:, state["times"].size // 2]
    row = int(np.argmax(middle))
    # RMS convention like the spectrum; 1 voice = 7 % in frequency, and half a voice off costs 2 % of the amplitude.
    runner.check("Scalogram reads tone frequency and RMS",
                 abs(state["freqs"][row] / TONE_HZ - 1) < 0.07 and abs(middle[row] * np.sqrt(2) / TONE_PEAK_G - 1) < 0.03,
                 f"{state['freqs'][row]:.1f} Hz, {middle[row]:.4f}, {state['colorbar_label']}")
    span = float(state["times"][0]), float(state["times"][-1])
    runner.check("Crop window sets the time axis", np.allclose(span, (2.0, 6.0), atol=0.02), str(span))
    rect = w._active_canvas._image_item.mapRectToParent(w._active_canvas._image_item.boundingRect())
    half_voice = 2.0 ** (0.5 / 10)
    runner.check("Scalogram image spans the computed frequencies",
                 np.allclose([10**rect.top(), 10**rect.bottom()],
                             [state["freqs"][0] / half_voice, state["freqs"][-1] * half_voice]),
                 f"{10**rect.top():.3g} to {10**rect.bottom():.4g} Hz")
    share = dict(zip((b[0] for b in state["dwt"]["bands"]), state["dwt"]["share_pct"]))
    runner.check("DWT energy share adds to 100 % and peaks in the tone's band (128-256 Hz)",
                 abs(sum(share.values()) - 100) < 1e-6 and max(share, key=share.__getitem__) == "D4",
                 ", ".join(f"{band} {value:.2f}" for band, value in share.items()))
    # The noise alone puts 0.0001 % there; a mirrored record end put 4 %.
    runner.check("A tone puts no energy into the lowest DWT band", share["A6"] < 0.01, f"{share['A6']:.4f} %")
    check_recolour(runner, gui, "Scalogram")
    for suffix in (".png", ".pdf"):
        path = gui.export("_wavelet" + suffix)
        errors = gui.take_errors()
        runner.check(f"Wavelet export writes a {suffix} file", os.path.isfile(path) and not errors, f"errors={errors}")

    linear = gui.state("wavelet_scalogram")["S"]
    w.cmb_scale.setCurrentText("dB")
    w.btn_wav_compute.click()
    gui.wait()
    state = gui.state("wavelet_scalogram")
    low, high = w._active_canvas._image_item.levels
    runner.check("Scalogram follows the dB scale and its 80 dB colour range",
                 np.allclose(state["S"], 20 * np.log10(linear)) and "dB" in state["colorbar_label"]
                 and abs(high - state["S"].max()) < 1e-9 and abs(high - low - 80) < 1e-9,
                 f"{low:.1f} to {high:.1f}, {state['colorbar_label']}, {gui.take_errors()}")
    w.cmb_scale.setCurrentText("Linear")

    axis = w._active_canvas.plots["scalogram"].getAxis("left")
    for hertz, height in (((1.0, 1600.0), 100), ((1.0, 1600.0), 600), ((240.0, 270.0), 300)):
        values = [v for _, level in axis.tickValues(*np.log10(hertz), height) for v in level]
        gaps = np.diff(np.sort(values)) / np.diff(np.log10(hertz)) * height
        # 14 px is the height of one label line.
        runner.check(f"Frequency labels fit in {height} px for {hertz[0]:g}-{hertz[1]:g} Hz",
                     len(values) >= 2 and gaps.min() > 14, str(axis.tickStrings(values, 1.0, None)))

    w.wav_levels_spin.setValue(12)
    w.btn_wav_compute.click()
    gui.wait()
    errors = gui.take_errors()
    runner.check("Too many DWT levels are reported", len(errors) == 1 and "DWT level must be" in errors[0], str(errors))
    w.wav_levels_spin.setValue(6)
    w.cmb_wav_channel.setCurrentText("Acc_gap")
    w.btn_wav_compute.click()
    gui.wait()
    errors = gui.take_errors()
    runner.check("Missing samples are reported, not read as an impact", len(errors) == 1 and "NaN" in errors[0], str(errors))
    w.btn_wav_clear.click()
    runner.check("Clear removes the wavelet result", gui.state("wavelet_scalogram") is None, "")


def compute_vmd_state(gui: GuiSession, channel: str, speed: str, n_modes: int, rpm: float = 0.0) -> dict | None:
    """Run the VMD tab with its default alpha; speed is "none", "constant" or "channel"."""
    w = gui.window
    w.cmb_vmd_channel.setCurrentText(channel)
    w.cmb_vmd_speed.setCurrentIndex(w.cmb_vmd_speed.findData(speed))
    w.vmd_rpm_spin.setValue(rpm)
    w.vmd_modes_spin.setValue(n_modes)
    w.btn_vmd_compute.click()
    gui.wait()
    return gui.state("vmd_modes")


def test_vmd_tab(runner: TestRunner, gui: GuiSession):
    w = gui.window
    w.vmd_fs_spin.setValue(FS_HZ)
    for speed, defaults in (("constant", (3, 10000.0)), ("none", (5, 1000.0))):
        w.cmb_vmd_speed.setCurrentIndex(w.cmb_vmd_speed.findData(speed))
        shown = (w.vmd_modes_spin.value(), w.vmd_alpha_spin.value())
        runner.check(f"Defaults for speed source '{speed}'", shown == defaults, str(shown))

    state = compute_vmd_state(gui, "Acc_tone", "none", 1)
    errors = gui.take_errors()
    canvas = w._active_canvas
    runner.check("VMD result is drawn on its canvas", state is not None and canvas.plot_state is state and not errors,
                 f"errors={errors}")
    rms = float(np.median(state["amplitude"]["modes"][0]))
    # RMS convention like the spectrum; the added noise moves both by well under 1 %.
    runner.check("Without a speed: tone frequency and RMS",
                 abs(state["centers"][0] - TONE_HZ) < 1.0 and abs(rms * np.sqrt(2) / TONE_PEAK_G - 1) < 0.01,
                 f"{state['labels']}, {rms:.4f}, {state['amplitude_label']}")
    line = state["spectrum"]
    peak = int(np.argmax(line["modes"][0]))
    runner.check("Mode spectrum reads the same line in Hz",
                 abs(line["x"][peak] - TONE_HZ) < 0.2 and abs(line["modes"][0][peak] / rms - 1) < 0.01
                 and "Hz" in line["xlabel"], f"{line['x'][peak]:.2f}, {line['modes'][0][peak]:.4f}")

    w.chk_vmd_crop.setChecked(True)
    w.vmd_t0_spin.setValue(2.0)
    w.vmd_t1_spin.setValue(6.0)
    state = compute_vmd_state(gui, "Acc_tone", "constant", 2, rpm=30.0 * TONE_HZ)  # the tone is 2X
    rms = float(np.median(state["amplitude"]["modes"][1]))
    span = float(state["times"][0]), float(state["times"][-1])
    runner.check("Constant speed: the tone is the 2X mode",
                 abs(state["centers"][1] - 2.0) < 0.01 and state["labels"][1].startswith("2.00×")
                 and abs(rms * np.sqrt(2) / TONE_PEAK_G - 1) < 0.01 and "Order" in state["spectrum"]["xlabel"],
                 f"{state['labels']}, {rms:.4f}")
    runner.check("Constant speed: amplitude over time, inside the crop window",
                 np.allclose(span, (2.0, 6.0), atol=0.01) and "Time" in state["amplitude"]["xlabel"], str(span))
    w.chk_vmd_crop.setChecked(False)

    state = compute_vmd_state(gui, "Acc_runup", "channel", 1)
    errors = gui.take_errors()
    amplitude = state["amplitude"]
    # Without 10 of the 400 revolutions at each end: the mirrored record has a kink there, felt for about 5 revolutions.
    level = amplitude["modes"][0][50:-50]
    runner.check("Speed channel: 1X keeps its RMS over the whole run-up",
                 "rpm" in amplitude["xlabel"] and np.allclose(level * np.sqrt(2), 1.0, atol=0.03) and not errors,
                 f"{level.min():.4f} to {level.max():.4f}, errors={errors}")
    runner.check("Speed channel: the axis is the measured speed",
                 np.allclose(amplitude["x"][[0, -1]], (1200.0, 4800.0), atol=20.0), str(amplitude["x"][[0, -1]]))

    canvas = w._active_canvas
    full = {name: plot.viewRange() for name, plot in canvas.plots.items()}
    canvas.zoom_axes(0.5)
    zoomed = canvas.plots["amplitude"].viewRange()
    canvas.reset_view()
    ok = all(np.allclose(plot.viewRange(), full[name]) for name, plot in canvas.plots.items())
    runner.check("VMD: reset view restores the full range", ok and not np.allclose(zoomed, full["amplitude"]), "")
    for suffix in (".png", ".pdf"):
        path = gui.export("_vmd" + suffix)
        errors = gui.take_errors()
        runner.check(f"VMD export writes a {suffix} file", os.path.isfile(path) and not errors, f"errors={errors}")


def test_vmd_reports(runner: TestRunner, gui: GuiSession):
    """What the user must be told: unusable input, a wrong speed record, a result that cannot be trusted."""
    w = gui.window
    # The speed is given 1/1.4 times too low, so the tone lies at 1.4X.
    state = compute_vmd_state(gui, "Acc_tone", "constant", 1, rpm=60.0 * TONE_HZ / 1.4)
    runner.check("A mode that left its order is reported in the title", "1× mode moved to 1.40×" in state["title"],
                 state["title"])
    run = trdsp.compute_vmd
    trdsp.compute_vmd = lambda *args, **kwargs: run(*args, **kwargs, max_iterations=2)
    state = compute_vmd_state(gui, "Acc_tone", "none", 3)
    trdsp.compute_vmd = run
    runner.check("A result that did not converge is reported in the title", "not converged" in state["title"],
                 state["title"])
    gui.take_errors()

    compute_vmd_state(gui, "Acc_gap", "none", 1)
    errors = gui.take_errors()
    runner.check("VMD: missing samples are reported", len(errors) == 1 and "NaN" in errors[0], str(errors))
    compute_vmd_state(gui, "Acc_tone", "constant", 1, rpm=0.0)
    errors = gui.take_errors()
    runner.check("VMD: zero speed is reported", len(errors) == 1 and "above zero" in errors[0], str(errors))
    w.wf_rpm_fs_spin.setValue(2 * FS_HZ)
    compute_vmd_state(gui, "Acc_runup", "channel", 1)
    errors = gui.take_errors()
    runner.check("VMD: a speed record that ends early is reported", len(errors) == 1 and "ends at" in errors[0],
                 str(errors))
    w.wf_rpm_fs_spin.setValue(FS_HZ / 2)
    state = compute_vmd_state(gui, "Acc_runup", "channel", 1)
    runner.check("VMD: speed and vibration records of different length are reported",
                 "RPM record lasts 16 s, vibration 8 s" in state["title"], state["title"])
    w.wf_rpm_fs_spin.setValue(FS_HZ)
    path, w.wf_rpm_path = w.wf_rpm_path, None
    compute_vmd_state(gui, "Acc_runup", "channel", 1)
    w.wf_rpm_path = path
    errors = gui.take_errors()
    runner.check("VMD: a missing speed source is reported", len(errors) == 1 and "Waterfall tab" in errors[0], str(errors))
    w.btn_vmd_clear.click()
    runner.check("Clear removes the VMD result", gui.state("vmd_modes") is None, "")


def test_canvas_guard(runner: TestRunner, gui: GuiSession):
    """States of one family must still be refused by the canvas of another."""
    w = gui.window
    waterfall_canvas = trdsp.WaterfallPlotWidget()
    plain_canvas = trdsp.InteractivePlotWidget()
    for kind, canvas in (("stft", waterfall_canvas), ("kurtogram", waterfall_canvas),
                         ("waterfall", plain_canvas), ("envelope_spectrum", plain_canvas),
                         ("wavelet_scalogram", plain_canvas), ("vmd_modes", plain_canvas),
                         ("diagnosis", plain_canvas)):
        try:
            w._draw_state_on_canvas(canvas, {"kind": kind})
        except RuntimeError as exc:
            runner.check(f"{type(canvas).__name__} refuses {kind}", "Refusing to draw" in str(exc), str(exc))
        else:
            runner.check(f"{type(canvas).__name__} refuses {kind}", False, "expected RuntimeError")


DIAGNOSIS_S = 8.0  # 240 revolutions at 30 Hz: more than the 150 that the search for a 1/2x line takes
# As long as the warnings of the rules get: it has to wrap in the exported table.
LONG_NOTE = ("3: a_recording_with_a_long_file_name_of_the_pump_2026-12-30_run_17.tdms runs at 1795.3 rpm, "
             "the tested signal at 1800 rpm")


def write_diagnosis_tdms(path: str, channels: dict[str, np.ndarray], fs: float = FS_HZ) -> str:
    """Write ``channels`` into group G with the sampling interval 1 / ``fs`` [s] and return ``path``."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with TdmsWriter(path) as writer:
        writer.write_segment([ChannelObject("G", name, data, {"wf_increment": 1.0 / fs})
                              for name, data in channels.items()])
    return path


def diagnosis_files(gui: GuiSession) -> tuple[str, str, list[str]]:
    """Write a record whose 1x is 3 times that of five healthy ones (30 Hz shaft, g); folder, tested, healthy."""
    folder = os.path.join(gui.work_dir, "diagnosis")
    revolutions = 30.0 * DIAGNOSIS_S
    healthy = [write_diagnosis_tdms(os.path.join(folder, f"healthy_{i}.tdms"), {"Acc": x})
               for i, x in enumerate(family(revs=revolutions, fs=FS_HZ).values(), 1)]
    tested = write_diagnosis_tdms(os.path.join(folder, "tested.tdms"),
                                  {"Acc": machine(raised(3.0, 1), revs=revolutions, fs=FS_HZ)})
    return folder, tested, healthy


def open_main_file(gui: GuiSession, path: str) -> None:
    """Open ``path`` as the file of the Controls tab."""
    gui.source = path
    gui.window.open_file()
    gui.wait()


def run_diagnosis(gui: GuiSession, rpm: float = 1800.0, healthy: list[str] | None = None) -> dict | None:
    """Run the Diagnosis tab on channel Acc; ``healthy`` replaces the list of healthy recordings."""
    w = gui.window
    if healthy is not None:
        w.btn_diag_healthy_clear.click()
        gui.healthy_sources = healthy
        w.btn_diag_healthy.click()
    w.cmb_diag_channel.setCurrentText("Acc")
    w.diag_rpm_spin.setValue(rpm)
    w.btn_diag_compute.click()
    gui.wait()
    return gui.state("diagnosis")


def diagnosis_row(state: dict, fault: str) -> tuple[str, str]:
    """Return result and evidence of the row ``fault``."""
    return next((result, evidence) for name, result, evidence in state["rows"] if name == fault)


def first_order(state: dict, unit: str) -> float:
    """Return the 1x amplitude that the table prints in ``unit``; NaN if it prints another unit."""
    found = re.match(rf"1× ([\d.]+) {re.escape(unit)},", diagnosis_row(state, "1× vibration")[1])
    return float(found.group(1)) if found else float("nan")


def row_gap(table) -> int:
    """Largest difference in px between the height of a row and the height its wrapped text asks for."""
    QTest.qWait(50)  # the heights follow the column widths in a timer of 0 ms
    return max((abs(table.rowHeight(i) - table.sizeHintForRow(i)) for i in range(table.rowCount())), default=999)


def texts_outside_their_cells(figure) -> list[str]:
    """Start of every text of an exported table that reaches over the border of its cell."""
    canvas = FigureCanvasAgg(figure)
    canvas.draw()
    renderer = canvas.get_renderer()
    outside = []
    for cell in figure.axes[0].tables[0].get_celld().values():
        text, box = cell.get_text().get_window_extent(renderer), cell.get_window_extent(renderer)
        if not (box.x0 <= text.x0 and text.x1 <= box.x1 and box.y0 <= text.y0 and text.y1 <= box.y1):
            outside.append(cell.get_text().get_text()[:40])
    return outside


def check_diagnosis_table(runner: TestRunner, gui: GuiSession, state: dict) -> None:
    """The table of the detail view and of the gallery card: its cells, its width and the heights of its rows."""
    w = gui.window
    canvas, mini = w._active_canvas, w._mini_widgets[state["key"]]
    table, header = canvas.table, canvas.table.horizontalHeader()
    shown = [tuple(table.item(row, column).text() for column in range(3)) for row in range(table.rowCount())]
    titles = [table.horizontalHeaderItem(column).text() for column in range(table.columnCount())]
    runner.check("Table: the 9 findings in 3 columns, as in the state",
                 len(shown) == 9 and shown == state["rows"] and titles == ["Fault", "Result", "Evidence"],
                 f"{len(shown)} rows, {titles}")
    editable = [bool(table.item(row, column).flags() & Qt.ItemFlag.ItemIsEditable)
                for row in range(table.rowCount()) for column in range(3)]
    runner.check("Table: no cell can be edited",
                 not any(editable) and table.editTriggers() == table.EditTrigger.NoEditTriggers, str(editable))
    gui.app.processEvents()
    runner.check("Table: as wide as its canvas, the columns fill it",
                 table.width() == canvas.width() > 300 and header.length() == table.viewport().width(),
                 f"table {table.width()}, canvas {canvas.width()}, columns {header.length()}")
    # 4 px: a row of one line is 3 px higher than its text; a row that did not follow a wrapped line is off by 12 px.
    gaps = {"detail": row_gap(table), "gallery": row_gap(mini.canvas.table)}
    size = w.size()
    w.resize(size.width() + 800, size.height())  # the window opens at its smallest width: widen it first
    gaps["wide window"] = row_gap(table)
    wide = [table.rowHeight(row) for row in range(table.rowCount())]
    w.resize(size)
    gaps["narrowed window"] = row_gap(table)
    narrow = [table.rowHeight(row) for row in range(table.rowCount())]
    canvas.clear_plot()
    emptied = table.rowCount() == 0
    w._refresh_plot_views_for_key(state["key"])
    gaps["redrawn"] = max(row_gap(table), row_gap(mini.canvas.table))
    runner.check("Table: every row is as high as its wrapped text, also after narrowing and redrawing",
                 max(gaps.values()) <= 4 and sum(narrow) > sum(wide), f"{gaps}; {wide} -> {narrow}")
    runner.check("Table: clearing the canvas empties it, redrawing fills it again",
                 emptied and table.rowCount() == 9, f"{table.rowCount()} rows")


def check_diagnosis_gallery(runner: TestRunner, gui: GuiSession, key: str) -> None:
    """The card of the gallery opens the detail view like a plot does; the zoom buttons find nothing to zoom."""
    w = gui.window
    mini = w._mini_widgets[key]
    mini.btn_open.click()
    large = key in w._large_tab_widgets and w._inline_detail_widget is None
    cells = mini.canvas.table
    QTest.mouseClick(cells.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                     cells.visualItemRect(cells.item(0, 0)).center())
    gui.app.processEvents()
    detail = w._inline_detail_widget
    errors = gui.take_errors()
    runner.check("Gallery: a click on a cell opens the detail again after 'Open Large'",
                 large and detail is not None and detail.plot_key == key and not w._large_tab_widgets and not errors,
                 f"large={large}, detail={detail}, errors={errors}")
    w._zoom_active(0.5)
    w._reset_active_view()
    w.btn_rect_zoom.setChecked(True)
    w.btn_rect_zoom.setChecked(False)
    errors = gui.take_errors()
    runner.check("Diagnosis: zoom, reset and rectangle zoom raise no error", not errors, str(errors))


def check_diagnosis_export(runner: TestRunner, gui: GuiSession, state: dict) -> None:
    """The exported files exist, and the texts of the figure stay inside their cells."""
    w = gui.window
    for suffix in (".png", ".pdf"):
        path = gui.export("_diagnosis" + suffix)
        errors = gui.take_errors()
        runner.check(f"Diagnosis export writes a {suffix} file", os.path.isfile(path) and not errors, f"errors={errors}")
    w.plot_waterfall()
    gui.wait()
    saved = exported_figures(gui, w.btn_diag_export.click)
    runner.check("'Export Figure' saves the table under its title while a waterfall is selected",
                 len(saved) == 1 and "Diagnosis" in saved[0][0] and saved[0][1] and not gui.take_errors(), str(saved))
    for name, rows in (("the 9 findings", state["rows"]), ("40 notes", state["rows"] + [("Note", "", LONG_NOTE)] * 40)):
        outside = texts_outside_their_cells(build_diagnosis_figure({**state, "rows": rows}))
        runner.check(f"Exported table with {name}: every text lies inside its cell", not outside,
                     f"{len(outside)} outside: {outside[:3]}")


def test_diagnosis_tab(runner: TestRunner, gui: GuiSession):
    """The table of a record with a raised 1x: on screen, in the gallery and in the exported file."""
    w = gui.window
    synthetic, convention = gui.source, w.cmb_amp_conv.currentText()
    _, tested, healthy = diagnosis_files(gui)
    open_main_file(gui, tested)
    runner.check("Diagnosis: the sampling rate of the file reaches the tab", w.diag_fs_spin.value() == FS_HZ,
                 f"{w.diag_fs_spin.value()} Hz")
    w.cmb_amp_conv.setCurrentText("Peak")
    state = run_diagnosis(gui, rpm=1790.0, healthy=healthy)
    errors = gui.take_errors()
    runner.check("Diagnosis result is drawn on its canvas",
                 state is not None and w._active_canvas.plot_state is state and not errors, f"errors={errors}")
    results = [diagnosis_row(state, fault)[0] for fault in ("1× vibration", "2×-6× vibration")]
    runner.check("1× three times the healthy records: 'Check', the other orders 'No sign'",
                 results == ["Check", "No sign"], f"{results}; {diagnosis_row(state, '2×-6× vibration')[1]}")
    runner.check("The title names the speed that was found and the one that was typed",
                 state["title"] == "tested | G | Diagnosis | Acc | 1800 rpm (found, entered 1790)", state["title"])
    peak = first_order(state, "g (peak)")
    w.cmb_amp_conv.setCurrentText("RMS")
    state = run_diagnosis(gui)
    rms = first_order(state, "g RMS")
    # The line is 3 g peak and on a bin; the table prints three digits (0.2 %) and the noise is 0.001 g.
    runner.check("The amplitudes follow 'Amplitude convention'",
                 abs(peak / 3.0 - 1) < 0.005 and abs(rms * np.sqrt(2) / 3.0 - 1) < 0.005 and not gui.take_errors(),
                 f"{peak} g peak, {rms} g RMS")
    check_diagnosis_table(runner, gui, state)
    check_diagnosis_gallery(runner, gui, state["key"])
    check_diagnosis_export(runner, gui, state)
    ready = w.btn_diag_export.isEnabled()
    w.btn_diag_clear.click()
    runner.check("Clear closes the result and the export button",
                 gui.state("diagnosis") is None and w.lbl_diag_status.text() == "Diagnosis result cleared."
                 and ready and not w.btn_diag_export.isEnabled(), w.lbl_diag_status.text())
    w.cmb_amp_conv.setCurrentText(convention)
    open_main_file(gui, synthetic)


def check_speed_reports(runner: TestRunner, gui: GuiSession, folder: str) -> None:
    """A faulty outer race without a 1x line (10 s at 12 kHz), judged at a measured and at a typed speed."""
    w = gui.window
    samples = 120000  # of modulated()
    open_main_file(gui, write_diagnosis_tdms(os.path.join(folder, "bearing.tdms"), fs=12000.0, channels={
        "Acc": modulated(0.2, 0.0, shaft=0.0),
        # 1 % between its 1st and 99th percentile, which counts as steady; its mean is 1800 rpm.
        "RPM": np.linspace(1791.0, 1809.0, samples),
        # 90 rpm between the percentiles: 5.0 % of its mean.
        "RPM_ramp": np.linspace(1800.0 - 45.0 / 0.98, 1800.0 + 45.0 / 0.98, samples)}))
    w._open_waterfall_source("rpm")
    w.cmb_wf_rpm_channel.setCurrentText("RPM")
    for spin, value in ((w.diag_balls_spin, BALLS_9["n_balls"]), (w.diag_ball_d_spin, BALLS_9["d_ball"]),
                        (w.diag_pitch_d_spin, BALLS_9["d_pitch"]), (w.diag_angle_spin, BALLS_9["contact_angle"])):
        spin.setValue(value)

    w.cmb_diag_speed.setCurrentIndex(w.cmb_diag_speed.findText("RPM channel of the Waterfall tab"))
    state = run_diagnosis(gui, healthy=[])
    errors = gui.take_errors()
    result, evidence = diagnosis_row(state, "Bearing, outer race")
    runner.check("Speed from the RPM channel, no 1× line: the faulty race reads 'Check' at a confirmed speed",
                 result == "Check" and "speed not confirmed" not in evidence and not errors
                 and state["title"] == "bearing | G | Diagnosis | Acc | 1800 rpm (measured)",
                 f"{result}: {evidence}; {state['title']}; errors={errors}")
    notes = [text for fault, _, text in state["rows"] if fault == "Note"]
    shown = w._active_canvas.table.rowCount()
    runner.check("Warnings of the rules are rows 'Note' below the findings",
                 shown == 9 + len(notes) and any("the measured speed is used" in note for note in notes),
                 f"{shown} rows; {notes}")
    w.chk_diag_crop.setChecked(True)
    w.diag_t0_spin.setValue(0.0)
    w.diag_t1_spin.setValue(5.0)
    title = run_diagnosis(gui)["title"]
    w.chk_diag_crop.setChecked(False)
    # The speed rises evenly, so its mean over the first half of the record is 1791 + 18 / 4 rpm.
    runner.check("The measured speed is its mean over the crop window",
                 title == "bearing | G | Diagnosis | Acc | 1795.5 rpm (measured)" and not gui.take_errors(), title)
    w.cmb_diag_speed.setCurrentIndex(w.cmb_diag_speed.findText("Constant speed"))
    state = run_diagnosis(gui)
    result, evidence = diagnosis_row(state, "Bearing, outer race")
    runner.check("The same record with a typed speed: 'speed not confirmed'",
                 result == "Check" and "speed not confirmed" in evidence and not gui.take_errors()
                 and state["title"] == "bearing | G | Diagnosis | Acc | 1800 rpm (entered)",
                 f"{result}: {evidence}; {state['title']}")


def check_unusable_speed(runner: TestRunner, gui: GuiSession) -> None:
    """A speed that cannot be used is reported once and leaves the last result in place."""
    w = gui.window
    state = gui.state("diagnosis")
    w.cmb_diag_speed.setCurrentIndex(w.cmb_diag_speed.findText("RPM channel of the Waterfall tab"))
    w.cmb_wf_rpm_channel.setCurrentText("RPM_ramp")
    run_diagnosis(gui)
    errors = gui.take_errors()
    runner.check("A speed that changes in the window is reported", len(errors) == 1 and gui.state("diagnosis") is state
                 and "The speed varies by 5.0 % in the window, at most 2 % is possible; crop it" in errors[0], str(errors))
    for what, record in (("around zero", np.array([-1.0, 1.0, -1.0, 1.0])), ("below zero", np.full(4, -1800.0))):
        try:
            message = f"no error, {trdsp.steady_speed(record)}"
        except ValueError as exc:
            message = str(exc)
        runner.check(f"A speed record {what} is refused as not positive", "a positive speed is needed" in message
                     and "varies" not in message, message)
    path, w.wf_rpm_path = w.wf_rpm_path, None
    run_diagnosis(gui)
    w.wf_rpm_path = path
    errors = gui.take_errors()
    runner.check("Diagnosis: a missing speed source is reported as in the VMD tab, and nothing is calculated",
                 len(errors) == 1 and "Select the RPM file and channel in the Waterfall tab first." in errors[0]
                 and gui.state("diagnosis") is state, str(errors))
    w.cmb_diag_speed.setCurrentIndex(w.cmb_diag_speed.findText("Constant speed"))
    run_diagnosis(gui, rpm=0.0)
    errors = gui.take_errors()
    runner.check("Zero speed is reported and the last result stays",
                 len(errors) == 1 and "rpm" in errors[0] and gui.state("diagnosis") is state, str(errors))
    w.diag_balls_spin.setValue(0)


def check_unusable_healthy_recordings(runner: TestRunner, gui: GuiSession, folder: str, tested: str, first: str) -> None:
    """Each healthy recording that cannot be used is named by its number in the list; ``tested`` is the open file."""
    w = gui.window
    started = []
    w._start_plot_worker = started.append
    run_diagnosis(gui, healthy=[first, tested])
    del w._start_plot_worker
    errors = gui.take_errors()
    runner.check("The tested file among the healthy recordings is refused before the calculation starts",
                 len(errors) == 1 and "2: tested.tdms" in errors[0] and not started, str(errors))

    good = family(revs=30.0 * DIAGNOSIS_S, fs=FS_HZ)["1: a"]
    broken = good.copy()
    broken[1000:1003] = np.nan
    for what, name, channels, fs in (("without the channel", "other.tdms", {"Other": good}, FS_HZ),
                                     ("with missing samples", "gap.tdms", {"Acc": broken}, FS_HZ),
                                     ("with another sampling interval", "fast.tdms", {"Acc": good}, 2 * FS_HZ),
                                     ("deleted after it was listed", "deleted.tdms", {"Acc": good}, FS_HZ)):
        path = write_diagnosis_tdms(os.path.join(folder, name), channels, fs)
        w.btn_diag_healthy_clear.click()
        gui.healthy_sources = [first, path]
        w.btn_diag_healthy.click()
        if name == "deleted.tdms":
            os.remove(path)
        run_diagnosis(gui)
        errors = gui.take_errors()
        runner.check(f"A healthy recording {what} is reported once by its number and name",
                     len(errors) == 1 and errors[0].count(f"2: {name}") == 1 and '"' not in errors[0]
                     and "''" not in errors[0], str(errors))
        if name == "fast.tdms":
            runner.check("The message gives both sampling intervals",
                         "2: fast.tdms: sampling interval 0.000122 s, the tested file has 0.000244 s" in errors[0],
                         str(errors))


def check_healthy_list(runner: TestRunner, gui: GuiSession, folder: str, first: str) -> None:
    """The crop window reaches the healthy recordings; files of one name both count; no file is listed twice."""
    w = gui.window
    short = write_diagnosis_tdms(os.path.join(folder, "short.tdms"),
                                 {"Acc": family(revs=30.0 * DIAGNOSIS_S / 2, fs=FS_HZ)["2: b"]})
    w.chk_diag_crop.setChecked(True)
    w.diag_t1_spin.setValue(DIAGNOSIS_S)
    w.diag_t0_spin.setValue(5.0)
    run_diagnosis(gui, healthy=[first, short])
    errors = gui.take_errors()
    runner.check("A healthy recording that ends before the crop window starts is reported",
                 len(errors) == 1 and "2: short.tdms: Start time exceeds signal length." in errors[0], str(errors))
    w.diag_t0_spin.setValue(DIAGNOSIS_S + 1.0)
    run_diagnosis(gui)
    errors = gui.take_errors()
    runner.check("A crop window that ends before it starts is reported",
                 len(errors) == 1 and "Diagnosis crop end time must be greater than start time." in errors[0], str(errors))
    w.diag_t0_spin.setValue(0.0)
    state = run_diagnosis(gui)
    errors = gui.take_errors()
    runner.check("A healthy recording that ends inside the crop window is used as far as it goes, and this is told",
                 not errors and state is not None and "'2: short.tdms' ends at 4 s" in state["title"]
                 and ("Note", "", "amplitudes compared on the first 4 s") in state["rows"],
                 f"errors={errors}; {state and (state['title'], state['rows'][9:])}")
    w.chk_diag_crop.setChecked(False)

    table = os.path.join(folder, "table.csv")
    np.savetxt(table, family(revs=30.0 * DIAGNOSIS_S, fs=FS_HZ)["3: c"], fmt="%.6f", header="Acc", comments="")
    state = run_diagnosis(gui, healthy=[first, table])
    errors = gui.take_errors()
    found = re.search(r", ([\d.]+) times healthy", diagnosis_row(state, "1× vibration")[1])
    # family(): the 1× lines of "1: a" and "3: c" are exp(-0.24) g and 1 g, the tested one is 3 g. Two decimals are
    # printed (0.15 %) and the CSV file keeps six (0.0001 %).
    runner.check("A healthy recording in a CSV file is read by the name of the channel",
                 not errors and found is not None and abs(float(found.group(1)) / (3.0 * np.exp(0.12)) - 1) < 0.003,
                 f"{diagnosis_row(state, '1× vibration')[1][:60]}; errors={errors}")

    twins = [write_diagnosis_tdms(os.path.join(folder, side, "same.tdms"), {"Acc": x})
             for side, x in zip(("day 1", "day 2"), family(revs=30.0 * DIAGNOSIS_S, fs=FS_HZ).values())]
    state = run_diagnosis(gui, healthy=twins)
    errors = gui.take_errors()
    listed = [w.list_diag_healthy.item(i).text() for i in range(w.list_diag_healthy.count())]
    runner.check("Two files of the same name in two folders both count",
                 listed == ["1: same.tdms", "2: same.tdms"] and not errors
                 and ("Note", "", "2 healthy recordings: 5 or more give a tighter limit") in state["rows"],
                 f"{listed}; {state['rows'][9:]}; errors={errors}")
    gui.healthy_sources = [twins[1], twins[0], twins[0]]
    w.btn_diag_healthy.click()
    paths = [w.list_diag_healthy.item(i).toolTip() for i in range(w.list_diag_healthy.count())]
    runner.check("A file chosen again is listed once; the tooltip gives its path", paths == twins, str(paths))


def test_diagnosis_reports(runner: TestRunner, gui: GuiSession):
    """What the user must be told: the speed that was used, an unusable speed record or healthy recording."""
    w = gui.window
    synthetic = gui.source
    folder, tested, healthy = diagnosis_files(gui)
    check_speed_reports(runner, gui, folder)
    check_unusable_speed(runner, gui)
    open_main_file(gui, tested)
    check_unusable_healthy_recordings(runner, gui, folder, tested, healthy[0])
    check_healthy_list(runner, gui, folder, healthy[0])
    w.btn_diag_clear.click()
    gui.source = synthetic
    w._open_waterfall_source("rpm")
    w.cmb_wf_rpm_channel.setCurrentText("RPM")
    open_main_file(gui, synthetic)
    runner.check("The list of healthy recordings stays when another file is opened",
                 w.list_diag_healthy.count() == 2 and not gui.take_errors(), f"{w.list_diag_healthy.count()} files")
    w.btn_diag_healthy_clear.click()


def test_csv_file(runner: TestRunner, gui: GuiSession):
    """tests/csv_import_validation.py covers the reader; this is the way from the file to the screen."""
    w = gui.window
    gui.source = os.path.join(gui.work_dir, "record.csv")
    tone = TONE_PEAK_G * np.sin(2.0 * np.pi * TONE_HZ * np.arange(int(FS_HZ * DURATION_S)) / FS_HZ + 0.3)
    np.savetxt(gui.source, tone, fmt="%.6f")
    w.open_file()
    gui.wait()
    names = [w.list_channels.item(i).text() for i in range(w.list_channels.count())]
    runner.check("CSV without a header: the channel is listed by its position", names == ["Column 1"], str(names))
    w.list_channels.item(0).setSelected(True)
    w.plot()
    gui.wait()
    errors = gui.take_errors()
    series = gui.state("avg")["series"][0]
    freqs, amp = np.asarray(series["x"], float), np.asarray(series["y"], float)
    peak = int(np.argmax(amp))
    # A noise-free tone on a bin reads its RMS; 0.1 % covers the six decimals in the file.
    ok = abs(freqs[peak] - TONE_HZ) < 1.0 and abs(amp[peak] - TONE_PEAK_G / np.sqrt(2.0)) < 0.001 * TONE_PEAK_G
    runner.check("CSV without a header: tone frequency and RMS", ok and not errors,
                 f"{freqs[peak]:.2f} Hz, {amp[peak]:.4f} g RMS, errors={errors}")

    with open(gui.source, "w", encoding="utf-8") as handle:
        handle.write("a,b\n" + "1,2,3\n" * 100)
    w.plot()
    gui.wait()
    errors = gui.take_errors()
    runner.check("CSV with values outside the named columns is reported", len(errors) == 1 and "more values" in errors[0],
                 str(errors))


def test_unv_file(runner: TestRunner, gui: GuiSession):
    """tests/unv_import_validation.py covers the reader; this is the way from the file to the screen."""
    w = gui.window
    w.fs_spin.setValue(FS_HZ)
    gui.source = fetch_sample("binary8byte.uff")  # "sine 5 Hz", 1 g peak, 100 Hz, written by pyuff
    w.open_file()
    gui.wait()
    names = [w.list_channels.item(i).text() for i in range(w.list_channels.count())]
    runner.check("UNV: channel and sampling rate come from the file",
                 names == ["sine 5 Hz 1 [g]"] and w.fs_spin.value() == 100.0, f"{names} {w.fs_spin.value()} Hz")
    w.list_channels.item(0).setSelected(True)
    w.plot()
    gui.wait()
    errors = gui.take_errors()
    series = gui.state("avg")["series"][0]
    freqs, amp = np.asarray(series["x"], float), np.asarray(series["y"], float)
    peak = int(np.argmax(amp))
    df = freqs[1] - freqs[0]
    # Zero padding makes the grid 0.012 Hz fine, so the nearest line reads the tone; 1 % is for the leakage of the
    # negative frequency.
    ok = abs(freqs[peak] - 5.0) <= df and abs(amp[peak] * np.sqrt(2.0) - 1.0) < 0.01
    runner.check("UNV: tone frequency and RMS", ok and not errors,
                 f"{freqs[peak]:.2f} Hz (df {df:.2f}), {amp[peak]:.4f} g RMS, errors={errors}")

    gui.source = fetch_sample("dataset58b_with_wrong_CRLF_before-1.uff")  # a car: tacho, 12 accelerations, 5 microphones
    w.open_file()
    gui.wait()
    runner.check("UNV: functions that are not listed are counted on the screen",
                 w.fs_spin.value() == 25600.0 and w.lbl_stats.text().startswith("1 of 19 "), w.lbl_stats.text())
    w.cmb_sheet.setCurrentText("51200 Hz")
    gui.wait()
    runner.check("UNV: another group brings its own rate",
                 w.fs_spin.value() == 51200.0 and w.list_channels.count() == 5, f"{w.fs_spin.value()} Hz")

    gui.source = os.path.join(gui.work_dir, "rate.unv")
    for case, dx, reported in (("ten times above the limit of", "1.00000E-07", True),
                               ("with more decimals than", "2.40000E-01", True),
                               ("rounded a little by", "4.99942E-04", False)):
        with open(gui.source, "wb") as handle:
            handle.write(function_58(np.zeros(8), dx=dx))
        w.open_file()
        gui.wait()
        errors = gui.take_errors()
        runner.check(f"UNV: a rate {case} the fs field is {'reported' if reported else 'taken'}",
                     len(errors) == reported and all("sampling rate" in text for text in errors), str(errors))


def test_unv_rate_and_the_other_fields(runner: TestRunner, gui: GuiSession):
    w = gui.window
    tdms, unv = os.path.join(gui.work_dir, "synthetic.tdms"), fetch_sample("binary8byte.uff")  # 100 Hz

    def open_file(source: str) -> float:
        gui.source = source
        w.open_file()
        gui.wait()
        return w.fs_spin.value()

    open_file(unv)
    tabs = (w.env_fs_spin, w.wav_fs_spin, w.vmd_fs_spin, w.diag_fs_spin)
    for spin in tabs:
        spin.setValue(1000.0)
    open_file(unv)
    rates = [spin.value() for spin in tabs]
    runner.check("UNV: its rate reaches the diagnostic tabs although the fs field already showed it",
                 rates == [100.0] * 4, str(rates))

    open_file(tdms)
    w.fs_spin.setValue(FS_HZ)
    rates = [open_file(source) for source in (tdms, unv, unv, tdms, tdms)]
    runner.check("A TDMS behind a UNV gets the rate the user had typed",
                 rates == [FS_HZ, 100.0, 100.0, FS_HZ, FS_HZ], str(rates))
    open_file(unv)
    w.fs_spin.setValue(500.0)
    runner.check("A rate typed over the one of the UNV stays", open_file(tdms) == 500.0, f"{w.fs_spin.value()} Hz")

    for main_rate in (100.0, FS_HZ):  # with 100 Hz the fs field does not change at all
        w.fs_spin.setValue(main_rate)
        for spin in tabs:
            spin.setValue(1000.0)
        open_file(unv)
        w.wav_fs_spin.setValue(2000.0)
        open_file(tdms)
        rates = [spin.value() for spin in tabs]
        runner.check(f"Rates typed on the diagnostic tabs come back behind a UNV, fs field at {main_rate:g} Hz",
                     rates == [1000.0, 2000.0, 1000.0, 1000.0], str(rates))

    for which, spin in (("acc", w.wf_fs_spin), ("rpm", w.wf_rpm_fs_spin)):
        spin.setValue(FS_HZ)
        rates = []
        for gui.source in (unv, tdms):
            w._open_waterfall_source(which)
            rates.append(spin.value())
        runner.check(f"Waterfall, {which} source: the same", rates == [100.0, FS_HZ], str(rates))
    runner.check("UNV and TDMS files are opened without an error", not gui.errors, str(gui.take_errors()))


def test_unv_waterfall(runner: TestRunner, gui: GuiSession):
    w = gui.window
    car = gui.source = fetch_sample("dataset58b_with_wrong_CRLF_before-1.uff")
    w.wf_fs_spin.setValue(FS_HZ)
    w.wf_rpm_fs_spin.setValue(FS_HZ)
    w._open_waterfall_source("acc")
    w._open_waterfall_source("rpm")
    w.cmb_wf_acc_channel.setCurrentText("Time for 右后轮心:+Z [g]")
    picked, rates = w.cmb_wf_rpm_channel.currentText(), (w.wf_fs_spin.value(), w.wf_rpm_fs_spin.value())
    runner.check("UNV: waterfall finds the tacho channel and both rates",
                 picked == "Time for Tacho1 [rpm]" and rates == (25600.0, 25600.0), f"{picked} {rates}")
    w.cmb_wf_acc_group.setCurrentText("51200 Hz")
    rates = (w.wf_fs_spin.value(), w.wf_rpm_fs_spin.value())
    runner.check("UNV: another group changes the rate of its own source only", rates == (51200.0, 25600.0), str(rates))
    w.cmb_wf_acc_group.setCurrentText("25600 Hz")
    w.cmb_wf_acc_channel.setCurrentText("Time for 右后轮心:+Z [g]")
    w.plot_waterfall()
    gui.wait()
    errors = gui.take_errors()
    rpms = np.asarray(gui.state("waterfall")["rpms"], float)
    # pyuff reads 60.42 to 60.83 rpm at the ends of this tacho channel, RMS 60.47.
    runner.check("UNV: waterfall is drawn at the speed of the tacho", not errors and np.all(np.abs(rpms - 60.5) < 1.0),
                 f"{rpms.min():.2f} to {rpms.max():.2f} rpm, errors={errors}")

    proposed = []
    QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: (proposed.append(a[2]), ("", ""))[1])
    state = {**gui.state("waterfall"), "name": 'Pump 1/2: "DE" [mm/s]'}
    w._plot_states[w._active_plot_key] = state
    w._export_current_plot()
    window = trdsp.Waterfall2DStandaloneWindow(state)
    window._save_image()
    window.close()
    runner.check("A unit such as mm/s in the channel name does not split the proposed file name",
                 proposed == ["Pump 1_2_ _DE_ [mm_s].png", "Pump 1_2_ _DE_ [mm_s]_standalone.png"], str(proposed))

    def open_as(which: str, source: str) -> str:
        gui.source = source
        w._open_waterfall_source(which)
        return w.lbl_wf_status.text()

    other = os.path.join(gui.work_dir, "spectrum.unv")
    with open(other, "wb") as handle:
        handle.write(function_58(np.ones(8)) + function_58(np.ones(8), x_type=18, x_unit="Hz"))
    tdms = os.path.join(gui.work_dir, "says_all.tdms")
    with TdmsWriter(tdms) as writer:
        writer.write_segment([ChannelObject("G", name, np.ones(8), {"wf_increment": 1e-3, "unit_string": unit})
                              for name, unit in (("Acc", "g"), ("RPM", "rpm"))])
    notes = [open_as(*step).split("\n") for step in (("acc", car), ("rpm", car), ("rpm", other), ("acc", tdms),
                                                     ("rpm", tdms))]
    counts = [[line[:8] for line in lines] for lines in notes]
    runner.check("UNV: the Waterfall tab shows what each of the two open files leaves out",
                 counts == [["1 of 19 "], ["1 of 19 "], ["1 of 19 ", "1 of 2 f"], ["1 of 2 f"], [""]]
                 and "spectrum.unv" in notes[2][1], str(notes))
    w.lbl_wf_status.setText("Result of the last waterfall")
    runner.check("Opening files without a note leaves the status line alone",
                 open_as("acc", tdms) == "Result of the last waterfall", w.lbl_wf_status.text())


def test_unv_start_times(runner: TestRunner, gui: GuiSession):
    """A waterfall and an order-tracked VMD line up both records at their first sample."""
    w = gui.window
    path = os.path.join(gui.work_dir, "starts.unv")
    n = 8192
    speed = {"name": "Speed", "unit": "rpm", "dx": "1.00000E-02"}  # 100 Hz, so one of its samples lasts 0.01 s
    with open(path, "wb") as handle:
        handle.write(function_58(np.sin(np.arange(n) / 3.0), binary=True, name="Acc", x0="2.00000E+00")
                     + b"".join(function_58(np.full(900, 600.0), x0=x0, **speed)
                                for x0 in ("2.00000E+00", "2.00900E+00", "2.02000E+00", "0.00000E+00")))

    def errors_of(run, group: str) -> list[str]:
        w.cmb_wf_rpm_group.setCurrentText(group)
        run()
        gui.wait()
        return gui.take_errors()

    gui.source = path
    w.open_file()
    gui.wait()
    w._open_waterfall_source("acc")
    w._open_waterfall_source("rpm")
    w.wf_nfft.setCurrentText("1024")
    w.cmb_vmd_channel.setCurrentText("Acc [g]")
    w.cmb_vmd_speed.setCurrentIndex(w.cmb_vmd_speed.findData("channel"))
    w.vmd_modes_spin.setValue(1)
    for label, run in (("Waterfall", w.plot_waterfall), ("VMD", w.btn_vmd_compute.click)):
        for start, apart in ((", starts at 2 s", False), (", starts at 2.009 s", False),
                             (", starts at 2.02 s", True), ("", True)):
            errors = errors_of(run, f"100 Hz{start}")
            runner.check(f"{label}: signal from 2 s, speed '100 Hz{start}' {'is refused' if apart else 'is taken'}",
                         len(errors) == apart and all("start" in text for text in errors), str(errors))

    gui.source = os.path.join(gui.work_dir, "synthetic.tdms")
    w._open_waterfall_source("rpm")
    w.cmb_wf_rpm_channel.setCurrentText("RPM")
    w.wf_rpm_fs_spin.setValue(FS_HZ)
    errors = errors_of(w.plot_waterfall, "G")
    runner.check("Waterfall: a speed file that tells no start time is taken", not errors, str(errors))


def test_unv_start_times_of_different_files(runner: TestRunner, gui: GuiSession):
    """The Waterfall tab asks its own acceleration file, the VMD the file of the main window."""
    w = gui.window
    n, dx = 8192, "1.95313E-05"  # 51200 Hz; the six digits make this start 1.0000026 samples
    signal, speed = np.sin(np.arange(n) / 3.0), np.full(n, 3000.0)

    def write(name: str, *functions: bytes) -> str:
        path = os.path.join(gui.work_dir, name)
        with open(path, "wb") as handle:
            handle.write(b"".join(functions))
        return path

    gui.source = write("main.unv", function_58(signal, binary=True, name="Acc", dx=dx))
    w.open_file()
    gui.wait()
    gui.source = write("waterfall.unv", function_58(signal, binary=True, name="Acc", dx=dx, x0="5.00000E+00"))
    w._open_waterfall_source("acc")
    w.wf_nfft.setCurrentText("1024")
    w.cmb_vmd_channel.setCurrentText("Acc [g]")
    w.cmb_vmd_speed.setCurrentIndex(w.cmb_vmd_speed.findData("channel"))
    w.vmd_modes_spin.setValue(1)
    for x0, waterfall, vmd in (("5.00000E+00", 0, 1), ("0.00000E+00", 1, 0), (dx, 1, 0)):
        gui.source = write("speed.unv", function_58(speed, binary=True, name="Speed", unit="rpm", dx=dx, x0=x0))
        w._open_waterfall_source("rpm")
        errors = []
        for run in (w.plot_waterfall, w.btn_vmd_compute.click):
            run()
            gui.wait()
            errors.append(gui.take_errors())
        runner.check(f"Signals from 0 s (VMD) and 5 s (Waterfall), speed from {float(x0):g} s",
                     [len(e) for e in errors] == [waterfall, vmd], str(errors))

    gui.source = write("again.unv", function_58(signal, name="A"), function_58(signal, name="B", dx="2.00000E-03"))
    w.open_file()
    gui.wait()
    w._open_waterfall_source("acc")
    write("again.unv", function_58(signal, name="A"))  # a repeated export
    w.cmb_sheet.setCurrentText("500 Hz")
    gui.wait()
    w.cmb_wf_acc_group.setCurrentText("500 Hz")
    errors = gui.take_errors()
    runner.check("A group that the file no longer has is named in the error",
                 len(errors) == 2 and all("'500 Hz'" in text for text in errors), str(errors))


def test_busy_bar_until_the_sheet_is_read(runner: TestRunner, gui: GuiSession):
    """Opening a file is two jobs, the file and then its sheet: the progress bar stays until the second has ended."""
    w = gui.window
    seen, read, cleanup = [], trdsp.read_source_signal_names, w._cleanup_file_thread

    def slow_read(*args):
        time.sleep(0.3)  # longer than the clean-up of the first job takes
        return read(*args)

    def cleanup_and_look():
        cleanup()
        seen.append((w._sheet_thread is not None, not w.progress.isHidden(), w.lbl_status.text()))

    trdsp.read_source_signal_names, w._cleanup_file_thread = slow_read, cleanup_and_look
    try:
        w.open_file()
        gui.wait()
    finally:
        trdsp.read_source_signal_names = read
        del w._cleanup_file_thread
    errors = gui.take_errors()
    runner.check("While the sheet is still read, the bar is shown and says what is read",
                 len(seen) == 1 and seen[0][:2] == (True, True) and seen[0][2].startswith("Loading") and not errors, f"{seen} {errors}")
    runner.check("After the sheet is read the bar is gone", w.progress.isHidden() and w.lbl_status.text() == "" and w.list_channels.count() > 0,
                 f"{w.lbl_status.text()!r}, {w.list_channels.count()} channels")


def test_close_during_a_calculation(runner: TestRunner, gui: GuiSession):
    """In a process of its own, because the fault ended it with SIGABRT (QThread destroyed while running)."""
    for thread, start in (("_plot_thread", "w._start_plot_worker({})"), ("_file_thread", "w._start_file_open_worker('x.csv')")):
        code = f"""
import sys, time
sys.path.insert(0, {REPO_ROOT!r})
import tests.gui_validation as g
g.QMessageBox.critical = staticmethod(lambda *a, **k: print("message box behind the closed window"))
app = g.QApplication([])
def slow(self):
    time.sleep(1.0)
    raise RuntimeError("late")
g.trdsp.PlotWorker._build_plot_states = slow
g.trdsp.detect_file_type = slow
w = g.trdsp.MainWindow()
w.show()
{start}
def close():
    thread = w.{thread}
    wait = thread.wait
    thread.wait = lambda: (print("hidden", w.isHidden()), wait())
    print("running", w._thread_running(thread))
    w.close()
g.QTimer.singleShot(200, close)
g.QTimer.singleShot(20000, lambda: (print("still open"), app.quit()))
app.exec()
del w
print("end")
"""
        run = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60)
        runner.check(f"Closing the window while {thread} works ends the program cleanly",
                     run.returncode == 0 and run.stdout.split("\n") == ["running True", "hidden True", "end", ""],
                     f"exit {run.returncode} {run.stdout!r} {run.stderr[-160:]}")


def test_repeated_waterfalls_free_their_memory(runner: TestRunner, gui: GuiSession):
    """A replaced canvas holds up to 1 GB."""
    w = gui.window
    for _ in range(4):
        w.plot_waterfall()
        gui.wait()
    QTest.qWait(300)  # the collection starts 100 ms after the job
    alive = sum(isinstance(o, trdsp.WaterfallPlotWidget) for o in gc.get_objects())
    errors = gui.take_errors()
    runner.check("Only the waterfall on the screen stays in memory", alive == 1 and not errors, f"{alive} alive, {errors}")


def test_plot_before_the_last_one_is_cleaned_up(runner: TestRunner, gui: GuiSession):
    """In a process of its own: the late clean-up deleted the thread of the next plot and ended the program (SIGABRT)."""
    code = f"""
import gc, sys, threading, time
sys.path.insert(0, {REPO_ROOT!r})
import tests.gui_validation as g
messages = []
collecting = set()
gc.callbacks.append(lambda phase, info: collecting.add(threading.get_ident()))
g.QMessageBox.critical = staticmethod(lambda *a, **k: messages.append(a[2]))
app = g.QApplication([])
def slow(self):
    keep = [[] for _ in range(100000)]  # enough new objects to start an automatic collection
    time.sleep(0.5)
    return []
g.trdsp.PlotWorker._build_plot_states = slow
w = g.trdsp.MainWindow()
w._start_plot_worker({{}})
w._plot_thread.quit()
w._plot_thread.wait()  # finished, but the window has not seen it yet
w._start_plot_worker({{}})
print(messages)
g.QTimer.singleShot(2000, app.quit)
app.exec()
print("clean", w._plot_thread is None)
print("collected here only", collecting == {{threading.get_ident()}})
"""
    run = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60)
    runner.check("A plot asked for too early is refused and the program goes on",
                 run.returncode == 0 and "already running" in run.stdout and "clean True" in run.stdout,
                 f"exit {run.returncode} {run.stdout!r} {run.stderr[-160:]}")
    runner.check("Python frees objects only in the thread of the window", "collected here only True" in run.stdout, run.stdout)


def test_internal_errors_are_seen_and_logged(runner: TestRunner, gui: GuiSession):
    """The program itself, in a process of its own: an uncaught error used to end it without a word."""
    data_dir = os.path.join(gui.work_dir, "user data")
    code = f"""
import os, sys, threading
sys.path.insert(0, {REPO_ROOT!r})
os.environ["QT_QPA_PLATFORM"] = "offscreen"
import {trdsp.__name__} as trdsp
boxes, fired = [], []
def box(parent, title, text):
    boxes.append((threading.current_thread() is threading.main_thread(), title, text))
trdsp.QMessageBox.critical = staticmethod(box)
class Broken(trdsp.QThread):
    def run(self):
        raise RuntimeError("from another thread")
def in_the_program():
    window = next(w for w in trdsp.QApplication.topLevelWidgets() if isinstance(w, trdsp.MainWindow))
    for _ in range(3):
        trdsp.QTimer.singleShot(0, lambda: (fired.append(1), {{}}["no such key"]))  # the same fault three times
    def from_threads():
        window.broken = Broken()
        window.broken.start()
        window.current_path = "no such file.tdms"
        window._start_file_open_worker("no such file.tdms")
    def report(polls=[0]):
        # One fault after the other: PyQt 6.12 gives an error of a slot to no one while the hook still runs for
        # another thread.  Started together, the faults of the window were lost on a busy machine.
        polls[0] += 1
        if len(fired) == 3 and boxes and not hasattr(window, "broken"):
            from_threads()
        if len(boxes) >= 3 or polls[0] > 400:
            trdsp.QTimer.singleShot(500, lambda: (print(boxes), trdsp.QApplication.quit()))  # time for a repeated box
        else:
            trdsp.QTimer.singleShot(100, report)
    report()
trdsp._close_pyinstaller_splash = in_the_program  # main() calls it when the window is up
trdsp.main()
"""
    env = {**os.environ, "XDG_DATA_HOME": data_dir}
    run = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=90, env=env)
    path = os.path.join(data_dir, "TRDSP", "trdsp.log")
    log = Path(path).read_text(encoding="utf-8") if os.path.exists(path) else ""
    boxes = ast.literal_eval(run.stdout) if run.stdout.startswith("[") else []
    texts = [text for _main, title, text in boxes if title == "Internal error"]
    runner.check("The program goes on after an uncaught error", run.returncode == 0, f"exit {run.returncode} {run.stderr[-200:]}")
    runner.check("Each uncaught error is shown once, in the thread of the window, with the place of the log",
                 len(texts) == 2 and all(main for main, _title, _text in boxes) and all(path in text for text in texts)
                 and "KeyError: 'no such key'" in str(texts) and "from another thread" in str(texts), str(boxes))
    runner.check("The log holds every error with its lines of code, and the versions",
                 log.count("KeyError: 'no such key'") == 3 and log.count("Traceback") >= 5 and "PyQt6" in log
                 and f"TRDSP {trdsp.__version__} started" in log
                 and "no such file.tdms" in log, log[-300:])
    blocked = os.path.join(gui.work_dir, "a file")
    Path(blocked).write_text("")
    runner.check("A folder that cannot be written does not stop the program", not start_log(Path(blocked) / "TRDSP" / "trdsp.log"))


def test_version_is_shown(runner: TestRunner, gui: GuiSession):
    version = getattr(trdsp, "__version__", "")
    runner.check("The title bar shows the version", version != "" and version in gui.window.windowTitle(), gui.window.windowTitle())


def test_self_test_flag(runner: TestRunner, gui: GuiSession):
    program = os.path.join(REPO_ROOT, trdsp.__name__ + ".py")
    run = subprocess.run([sys.executable, program, "--self-test"], capture_output=True, text=True, timeout=60)
    runner.check("--self-test runs the embedded checks and exits with 0",
                 run.returncode == 0 and "tests passed" in run.stdout, f"exit {run.returncode} {run.stderr[-200:]}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    parser.add_argument("--no-show", action="store_true", help="accepted for suite consistency; always headless")
    parser.parse_args()

    if threading.gettrace():
        measure_worker_threads()
    runner = TestRunner()
    with tempfile.TemporaryDirectory() as work_dir:
        gui = GuiSession(work_dir)
        for test in (test_load_and_spectrum, test_waterfall_is_drawn,
                     test_repeated_waterfalls_free_their_memory, test_dialogs, test_mouse, test_envelope_tab,
                     test_wavelet_tab, test_vmd_tab, test_vmd_reports, test_rate_and_unit_from_tdms, test_missing_samples,
                     test_names_of_saved_files, test_settings_without_effect, test_no_channel_selected, test_waterfall_choices_stay,
                     test_envelope_inputs, test_envelope_labels, test_envelope_export_follows_the_screen, test_help_statements,
                     test_axes_show_plain_numbers, test_export_button_of_a_tab,
                     test_bearing_lines_follow_the_speed, test_canvas_guard, test_diagnosis_tab,
                     test_diagnosis_reports, test_csv_file,
                     test_unv_file, test_unv_rate_and_the_other_fields, test_unv_waterfall, test_unv_start_times,
                     test_unv_start_times_of_different_files, test_busy_bar_until_the_sheet_is_read, test_close_during_a_calculation,
                     test_plot_before_the_last_one_is_cleaned_up,
                     test_internal_errors_are_seen_and_logged, test_version_is_shown, test_self_test_flag):
            print(f"\n{test.__name__}")
            try:
                test(runner, gui)
            except Exception as exc:
                runner.check(test.__name__, False, repr(exc))
        gui.window.close()
    return 0 if runner.summary() else 1


if __name__ == "__main__":
    sys.exit(main())
