"""Images of maps with more cells than pixels: every pixel shows the peak of the cells under it.

Qt and Matplotlib pick or average cells when they shrink an image, so a spectral line one bin wide disappears or
turns pale.  Both classes below hand over an image that already has one value per device pixel.
"""

from __future__ import annotations

import numpy as np
import pyqtgraph as pg
from matplotlib.axes import Axes
from matplotlib.image import AxesImage
from matplotlib.transforms import IdentityTransform
from numpy.typing import NDArray
from PyQt6.QtCore import QRectF

__all__ = ["PeakImageItem", "draw_peak_image", "peak_per_pixel"]


def peak_per_pixel(values: NDArray, edges: NDArray[np.float64], axis: int) -> NDArray:
    """Return the largest value of the cells whose centre lies in each pixel, along one axis.

    A pixel without a cell centre (cells wider than pixels) takes the cell under its own centre.  NaN is ignored
    unless the pixel holds nothing else.

    Parameters
    ----------
    values : 2-D array
        Cell ``i`` along ``axis`` covers the interval ``i`` to ``i + 1``.
    edges : 1-D array
        Rising pixel edges in cells, within 0 and ``values.shape[axis]``; one more than there are pixels.
    axis : int
        0 or 1.
    """
    n = values.shape[axis]
    starts = np.ceil(edges - 0.5).astype(int)
    first = np.minimum(starts[:-1], n - 1)
    head = values[:max(starts[-1], first[-1] + 1)] if axis == 0 else values[:, :max(starts[-1], first[-1] + 1)]
    out = np.fmax.reduceat(head, first, axis=axis)
    empty = np.flatnonzero(starts[1:] <= starts[:-1])
    under = np.clip((0.5 * (edges[:-1] + edges[1:])[empty]).astype(int), 0, n - 1)
    if axis == 0:
        out[empty] = values[under]
    else:
        out[:, empty] = values[:, under]
    return out


class PeakImageItem(pg.ImageItem):
    """``ImageItem`` (row-major, 2-D) that keeps peaks; ``image`` and the colour levels stay those of the full map."""

    _drawn: tuple | None = None

    def paint(self, painter, *args) -> None:
        if self.image is None or self.image.size == 0:
            return
        to_device = painter.deviceTransform()
        # viewRect() would answer from a cache that setImage and setRect do not clear.
        view = self.mapRectFromView(self.getViewBox().viewRect()).intersected(self.boundingRect())
        rows, cols = self.image.shape
        x = self._pixels(to_device.m11(), to_device.dx(), view.left(), view.right())
        y = self._pixels(to_device.m22(), to_device.dy(), view.top(), view.bottom())
        if x.size < 2 or y.size < 2:
            return
        # Repaints without a new view (mouse, cursors) reuse the finished image.
        drawn = (x[0], x[-1], x.size, y[0], y[-1], y.size)
        if self._renderRequired or drawn != self._drawn:
            full = self.image
            self.image = peak_per_pixel(peak_per_pixel(full, np.clip(y, 0, rows), 0), np.clip(x, 0, cols), 1)
            self._imageHasNans = None
            try:
                self.render()
            finally:
                self.image = full
            self._drawn = drawn
        if self.paintMode is not None:
            painter.setCompositionMode(self.paintMode)
        painter.drawImage(QRectF(x[0], y[0], x[-1] - x[0], y[-1] - y[0]), self.qimage)

    @staticmethod
    def _pixels(scale: float, offset: float, low: float, high: float) -> NDArray[np.float64]:
        """Return the rising edges, in cells, of the device pixels whose centre lies between two cell positions."""
        if scale == 0.0:
            return np.empty(0)
        start, stop = np.ceil(np.sort([offset + scale * low, offset + scale * high]) - 0.5)
        return np.sort((np.arange(start, stop + 1) - offset) / scale)


class _PeakAxesImage(AxesImage):
    """Matplotlib image with free cell edges, drawn with one value per output pixel on linear or logarithmic axes."""

    def __init__(self, ax: Axes, values: NDArray, x_edges: NDArray, y_edges: NDArray, **style):
        super().__init__(ax, origin="lower", extent=(x_edges[0], x_edges[-1], y_edges[0], y_edges[-1]), **style)
        self._edges = (x_edges, y_edges)
        self.set_data(values)

    def make_image(self, renderer, magnification=1.0, unsampled=False):
        """Return the RGBA image of the axes area, its lower left corner and its transform, as Matplotlib asks."""
        box = np.round(self.axes.bbox.extents * magnification).astype(int)
        to_data = self.axes.transData.inverted()
        cells = []
        for axis, edges in enumerate(self._edges):
            points = np.tile(self.axes.bbox.p0, (box[axis + 2] - box[axis] + 1, 1))
            points[:, axis] = np.arange(box[axis], box[axis + 2] + 1) / magnification
            cells.append(np.interp(to_data.transform(points)[:, axis], edges, np.arange(edges.size)))
        x, y = cells
        rgba = self.to_rgba(peak_per_pixel(peak_per_pixel(self.get_array(), y, 0), x, 1), bytes=True)
        rgba[np.diff(y) <= 0.0] = 0  # pixels beside the map stay transparent
        rgba[:, np.diff(x) <= 0.0] = 0
        return rgba, box[0] / magnification, box[1] / magnification, IdentityTransform()


def draw_peak_image(ax: Axes, values: NDArray, x_edges: NDArray, y_edges: NDArray, **style) -> AxesImage:
    """Draw ``values`` (rows upwards) between rising cell edges in data units and fit the axes to them.

    ``style`` takes ``cmap`` and either ``norm`` or ``vmin`` and ``vmax``, like ``Axes.imshow``.
    """
    limits = {key: style.pop(key, None) for key in ("vmin", "vmax")}
    image = _PeakAxesImage(ax, np.asarray(values), np.asarray(x_edges), np.asarray(y_edges), **style)
    if style.get("norm") is None:
        image.set_clim(**limits)
        image.autoscale_None()
    image.set_clip_path(ax.patch)
    ax.add_image(image)
    ax.set(xlim=(x_edges[0], x_edges[-1]), ylim=(y_edges[0], y_edges[-1]))
    return image
