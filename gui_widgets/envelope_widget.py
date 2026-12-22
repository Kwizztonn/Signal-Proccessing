"""PyQtGraph display widget for TRDSP envelope/kurtogram states.

This module is intentionally GUI-only.  It renders state dictionaries produced
by the main PlotWorker and does not call the envelope/kurtogram backend.
"""

from __future__ import annotations

import numpy as np
import pyqtgraph as pg
from PyQt6.QtCore import QRectF, Qt

from gui_widgets.plot_stack import PlotStackWidget

__all__ = ["EnvelopeKurtogramWidget"]


class EnvelopeKurtogramWidget(PlotStackWidget):
    """Render precomputed envelope-spectrum and kurtogram state dictionaries."""

    def __init__(self, mini: bool = False, parent=None):
        super().__init__({"kurt": 3, "env": 2}, mini=mini, parent=parent)
        self.kurt_item = self.plots["kurt"].getPlotItem()
        self.env_item = self.plots["env"].getPlotItem()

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
            pass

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
            if self.mini and freqs.size > 3500:
                step = max(1, freqs.size // 3500)
                freqs_plot = freqs[::step]
                spec_plot = spec[::step]
            else:
                freqs_plot = freqs
                spec_plot = spec
            self.env_item.plot(freqs_plot, spec_plot, pen=pg.mkPen("#1f77b4", width=1.1), connect="finite")
            x0, x1 = self._finite_range(freqs)
            y0, y1 = self._finite_range(spec, default=(0.0, 1.0))
            y0 = min(0.0, y0)
        else:
            x0, x1, y0, y1 = 0.0, 1.0, 0.0, 1.0

        band = state.get("band")
        if band is None and isinstance(state.get("best_band"), dict):
            best = state["best_band"]
            band = (best.get("f_low"), best.get("f_high"))
        if band is not None:
            try:
                f_low, f_high = float(band[0]), float(band[1])
                self.env_item.setTitle(f"Envelope spectrum | demodulation band {f_low:.3g}-{f_high:.3g} Hz")
            except Exception:
                self.env_item.setTitle("Envelope spectrum")
        else:
            self.env_item.setTitle("Envelope spectrum")

        bearing = state.get("bearing_freqs") or {}
        ymax = y1
        for label, freq in bearing.items():
            if label == "shaft_hz":
                continue
            try:
                f = float(freq)
                if f <= 0.0 or not np.isfinite(f):
                    continue
                line = pg.InfiniteLine(f, angle=90, pen=pg.mkPen("#d71920", width=1.0, style=Qt.PenStyle.DashLine))
                self.env_item.addItem(line)
                txt = pg.TextItem(str(label), color="#d71920", anchor=(0, 1))
                txt.setPos(f, ymax)
                self.env_item.addItem(txt)
            except Exception:
                pass

        self._home_ranges["env"] = (x0, x1, y0, y1)
