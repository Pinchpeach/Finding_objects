"""A spectrum plot drawn with QPainter (2.65.0).  matplotlib is not bundled (APP_DESIGN.md, packaging).

* x: wavelength in Angstrom, observed or rest frame (the spectrum's own redshift); wheel zooms about the cursor, drag pans, double click or Home resets.
* y: flux in 1e-17 erg s^-1 cm^-2 Angstrom^-1; autoscaled to what is in view (1st-99th percentile).  Masked pixels are not drawn; the
  ivar error band and an ivar-weighted box smoothing are options (both off by default).
* a rainbow strip at the bottom shows the colour of light of the OBSERVED wavelengths 380-780 nm (CIE 1931, desaturated), also when the axis
  is in the rest frame (the strip then moves with 1 + z); outside the range it is grey ("UV" / "IR").
* spectral lines: ``LineMark`` rows.  A solid line with its S/N is drawn only for a line the survey's catalogue measured (S/N >= 3); every other line is a dotted
  "expected position" (honesty rule of the display: this app does not detect lines).
"""

from __future__ import annotations

import math

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from spectral_lines import LineMark  # noqa: F401  (defined without Qt; re-exported here)

ELEMENT_COLOURS = {
    "H": "#d62728",
    "He": "#9467bd",
    "C": "#4d4d4d",
    "N": "#1f77b4",
    "O": "#2ca02c",
    "Ne": "#e377c2",
    "Mg": "#17becf",
    "Na": "#c9a100",
    "Si": "#7f7f7f",
    "S": "#bcbd22",
    "Ca": "#8c564b",
    "Ti": "#ff9896",
    "Fe": "#ff7f0e",
    "TiO": "#b04020",
    "CH": "#6b6b6b",
    "Al": "#aec7e8",
}
STRIP_H = 14
MARGIN_L, MARGIN_R, MARGIN_T, MARGIN_B = 58, 12, 10, 40



class SpectrumView(QWidget):
    """The plot.  ``set_spectrum`` / ``set_message`` / ``set_lines``; the options are plain attributes followed by ``refresh()``."""

    viewChanged = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(220)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.spec = None  # spectra.Spectrum
        self.lines: list[LineMark] = []
        self.message = "No spectrum"
        self.rest_frame = False
        self.smooth = False
        self.show_error = False
        self.show_lines = True
        self._xlim: tuple[float, float] | None = None  # in the displayed frame
        self._press = None
        self._hover = None
        self._cache = None  # (xlim, width, arrays) of the drawn polyline

    # ----------------------------------------------------------------------------------------------------------- data
    def set_message(self, text: str) -> None:
        self.spec, self.lines, self.message, self._xlim, self._cache = None, [], text, None, None
        self.update()

    def set_spectrum(self, spec, lines: list[LineMark] | None = None) -> None:
        self.spec, self.lines, self.message, self._xlim, self._cache = spec, list(lines or []), "", None, None
        self.update()

    def set_lines(self, lines: list[LineMark]) -> None:
        self.lines = list(lines)
        self.update()

    def refresh(self) -> None:
        self._cache = None
        self.update()

    def set_rest_frame(self, on: bool) -> None:
        """Switch between the observed and the rest frame.  A zoomed view is converted by the factor 1 + z so that the same spectral region stays in view
        (``_xlim`` is in the displayed frame; merge review of 2.65.0)."""
        on = bool(on)
        if on != self.rest_frame and self._xlim is not None and self.spec is not None and self.spec.z is not None:
            f = 1.0 + self.spec.z
            self._xlim = (self._xlim[0] / f, self._xlim[1] / f) if on else (self._xlim[0] * f, self._xlim[1] * f)
        self.rest_frame = on
        self.refresh()

    # ---------------------------------------------------------------------------------------------------- geometry
    def _scale(self) -> float:
        """Displayed wavelength = observed / scale (scale 1 + z in the rest frame, else 1)."""
        z = self.spec.z if self.spec is not None else None
        return 1.0 + z if (self.rest_frame and z is not None) else 1.0

    def _data_x(self) -> np.ndarray:
        return self.spec.wave / self._scale()

    def _full_range(self) -> tuple[float, float]:
        x = self._data_x()[self.spec.good]
        if not len(x):
            x = self._data_x()
        return float(np.nanmin(x)), float(np.nanmax(x))

    def xlim(self) -> tuple[float, float] | None:
        if self.spec is None:
            return None
        return self._xlim if self._xlim is not None else self._full_range()

    def _plot_rect(self) -> QRectF:
        return QRectF(MARGIN_L, MARGIN_T, max(self.width() - MARGIN_L - MARGIN_R, 10), max(self.height() - MARGIN_T - MARGIN_B, 10))

    def _to_x(self, lam: float, rect: QRectF, lim) -> float:
        return rect.left() + (lam - lim[0]) / (lim[1] - lim[0]) * rect.width()

    def _from_x(self, sx: float, rect: QRectF, lim) -> float:
        return lim[0] + (sx - rect.left()) / rect.width() * (lim[1] - lim[0])

    # ------------------------------------------------------------------------------------------------------- curves
    def _curves(self, lim, width):
        """(x, y, lo, hi) of the good pixels in view, smoothed / binned to about one point per screen pixel."""
        sp = self.spec
        x = self._data_x()
        sel = sp.good & (x >= lim[0]) & (x <= lim[1]) & np.isfinite(sp.flux)
        x, y = x[sel], sp.flux[sel]
        iv = sp.ivar[sel]
        err = np.where(np.isfinite(iv) & (iv > 0), 1.0 / np.sqrt(np.where(iv > 0, iv, 1.0)), np.nan)
        if self.smooth and len(x) > 5:
            w = np.where(np.isfinite(iv) & (iv > 0), iv, 0.0)
            if w.sum() == 0:
                w = np.ones_like(y)
            k = 5
            ker = np.ones(k)
            num = np.convolve(y * w, ker, mode="same")
            den = np.convolve(w, ker, mode="same")
            ok = den > 0
            ys = np.where(ok, num / np.where(ok, den, 1.0), y)
            y = ys
            err = np.where(ok, 1.0 / np.sqrt(np.where(ok, den, 1.0)), err)
        n = len(x)
        if n > 2 * width:  # several samples per pixel: keep the min and the max of every bin so that narrow lines survive
            nb = int(width)
            edges = np.linspace(0, n, nb + 1).astype(int)
            xs, ys, es = [], [], []
            for a, b in zip(edges[:-1], edges[1:]):
                if b <= a:
                    continue
                seg = y[a:b]
                i0, i1 = int(np.argmin(seg)) + a, int(np.argmax(seg)) + a
                for i in sorted({i0, i1}):
                    xs.append(x[i]), ys.append(y[i]), es.append(err[i])
            x, y, err = np.array(xs), np.array(ys), np.array(es)
        return x, y, y - err, y + err

    # ------------------------------------------------------------------------------------------------------ painting
    def paintEvent(self, event):
        p = QPainter(self)
        try:
            self._paint(p)
        finally:
            p.end()

    def _paint(self, p: QPainter) -> None:
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), self.palette().base())
        text = self.palette().text().color()
        rect = self._plot_rect()
        if self.spec is None:
            p.setPen(text)
            p.drawText(self.rect().adjusted(8, 8, -8, -8), Qt.AlignCenter | Qt.TextWordWrap, self.message)
            return
        lim = self.xlim()
        if lim is None or not lim[1] > lim[0]:
            return
        x, y, lo, hi = self._curves(lim, rect.width())
        if not len(x):
            p.setPen(text)
            p.drawText(rect, Qt.AlignCenter, "No unmasked pixels in view")
            return
        ymin, ymax = (float(v) for v in np.nanpercentile(y, [0.5, 99.8]))  # narrow emission peaks stay in view; single-pixel spikes at the 0.2 % level do not set the scale
        if self.show_error and np.isfinite(lo).any():
            ymin, ymax = min(ymin, float(np.nanpercentile(lo, 5))), max(ymax, float(np.nanpercentile(hi, 95)))
        pad = 0.08 * (ymax - ymin if ymax > ymin else max(abs(ymax), 1.0))
        ymin, ymax = ymin - pad, ymax + pad

        def sy(v):
            return rect.bottom() - (v - ymin) / (ymax - ymin) * rect.height()

        # axes and grid
        p.setPen(QPen(QColor(150, 150, 150), 1))
        p.drawRect(rect)
        f = QFont(self.font())
        f.setPointSizeF(max(f.pointSizeF() - 1.5, 7))
        p.setFont(f)
        for t in _ticks(lim[0], lim[1], 7):
            sx = self._to_x(t, rect, lim)
            p.setPen(QPen(QColor(150, 150, 150, 60), 1))
            p.drawLine(QPointF(sx, rect.top()), QPointF(sx, rect.bottom()))
            p.setPen(text)
            p.drawText(QRectF(sx - 30, rect.bottom() + STRIP_H + 4, 60, 14), Qt.AlignCenter, f"{t:g}")
        for t in _ticks(ymin, ymax, 5):
            sv = sy(t)
            p.setPen(QPen(QColor(150, 150, 150, 60), 1))
            p.drawLine(QPointF(rect.left(), sv), QPointF(rect.right(), sv))
            p.setPen(text)
            p.drawText(QRectF(0, sv - 7, MARGIN_L - 4, 14), Qt.AlignRight | Qt.AlignVCenter, f"{t:g}")
        frame = "rest" if (self.rest_frame and self.spec.z is not None) else "observed"
        p.setPen(text)
        p.drawText(QRectF(rect.left(), self.height() - 16, rect.width(), 14), Qt.AlignCenter, f"{frame} wavelength (Å, vacuum)")
        p.save()
        p.translate(12, rect.center().y())
        p.rotate(-90)
        p.drawText(QRectF(-rect.height() / 2, -8, rect.height(), 14), Qt.AlignCenter, getattr(self.spec, "flux_unit", "flux"))
        p.restore()
        p.setClipRect(rect.adjusted(-1, -1, 1, 1))
        # error band
        if self.show_error and np.isfinite(lo).any() and len(x) > 1:
            ok = np.isfinite(lo) & np.isfinite(hi)
            if ok.sum() > 1:
                path = QPainterPath()
                xs, ls, hs = x[ok], lo[ok], hi[ok]
                path.moveTo(self._to_x(xs[0], rect, lim), sy(hs[0]))
                for a, b in zip(xs[1:], hs[1:]):
                    path.lineTo(self._to_x(a, rect, lim), sy(b))
                for a, b in zip(xs[::-1], ls[::-1]):
                    path.lineTo(self._to_x(a, rect, lim), sy(b))
                path.closeSubpath()
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(120, 120, 200, 70))
                p.drawPath(path)
        # lines (behind the curve)
        if self.show_lines:
            self._paint_lines(p, rect, lim, text)
        # the spectrum; a gap wider than 5 median steps breaks the line (masked pixels, arm gaps)
        p.setPen(QPen(QColor("#1b1b1b") if self.palette().base().color().lightness() > 128 else QColor("#eaeaea"), 1.1))
        p.setBrush(Qt.NoBrush)
        dx = np.diff(x)
        gap = 5.0 * float(np.median(dx)) if len(dx) else 0.0
        path = QPainterPath()
        start = True
        for i in range(len(x)):
            pt = QPointF(self._to_x(x[i], rect, lim), sy(y[i]))
            if start or (gap > 0 and x[i] - x[i - 1] > gap):
                path.moveTo(pt)
                start = False
            else:
                path.lineTo(pt)
        p.drawPath(path)
        p.setClipping(False)
        self._paint_strip(p, rect, lim, text)
        if self._hover is not None:
            hx = self._hover
            lam = self._from_x(hx, rect, lim)
            p.setPen(QPen(QColor(100, 100, 100, 160), 1, Qt.DashLine))
            p.drawLine(QPointF(hx, rect.top()), QPointF(hx, rect.bottom()))
            i = int(np.argmin(np.abs(x - lam)))
            p.setPen(text)
            p.drawText(QRectF(rect.left() + 4, rect.top() + 2, 260, 14), Qt.AlignLeft, f"λ {x[i]:.1f} Å   flux {y[i]:.3g}")

    def _paint_lines(self, p, rect, lim, text) -> None:
        """The lines at rest * (1 + z) of the spectrum (in the displayed frame: rest, or observed = rest * (1 + z)); measured lines first, then the strong ones, then the rest.
        A label is drawn only where it does not overlap an earlier one (five rows); the line itself is always drawn."""
        from PySide6.QtGui import QFontMetricsF

        z = self.spec.z
        if z is None:
            z = 0.0  # a star's Gaia XP spectrum (the only spectrum without a redshift that gets lines): rest wavelengths = observed ones
        shown = 1.0 if self.rest_frame else (1.0 + z)
        f = QFont(self.font())
        f.setPointSizeF(max(f.pointSizeF() - 2, 6.5))
        fb = QFont(f)
        fb.setBold(True)
        in_view = [m for m in self.lines if lim[0] <= m.wave_rest * shown <= lim[1]]
        order = sorted(in_view, key=lambda m: (m.status != "measured", m.wave_rest))
        placed: list[list[tuple[float, float]]] = [[] for _ in range(5)]
        # the lines, faint when only expected
        for m in sorted(in_view, key=lambda m: m.status == "measured"):
            sx = self._to_x(m.wave_rest * shown, rect, lim)
            col = QColor(ELEMENT_COLOURS.get(m.element, "#888888"))
            if m.status == "measured":
                p.setPen(QPen(col, 1.8, Qt.SolidLine))
            else:
                col.setAlpha(110)
                p.setPen(QPen(col, 1.0, Qt.DotLine))
            p.drawLine(QPointF(sx, rect.top()), QPointF(sx, rect.bottom()))
        for m in order:
            measured = m.status == "measured"
            label = m.label + (f" ({m.snr:.0f})" if measured and m.snr is not None else "")
            fm = QFontMetricsF(fb if measured else f)
            w = fm.horizontalAdvance(label)
            sx = self._to_x(m.wave_rest * shown, rect, lim)
            x0, x1 = sx + 2, sx + 2 + w
            for row, spans in enumerate(placed):
                if x1 <= rect.right() and all(x1 + 3 < a or x0 - 3 > b for a, b in spans):
                    spans.append((x0, x1))
                    p.setFont(fb if measured else f)
                    p.setPen(QColor(ELEMENT_COLOURS.get(m.element, "#888888")).darker(125))
                    p.drawText(QPointF(x0, rect.top() + 11 + row * 11), label)
                    break

    def _paint_strip(self, p, rect, lim, text) -> None:
        """380-780 nm of OBSERVED wavelength in its colour; grey outside (UV / IR)."""
        from object_colour import monochromatic_rgb

        top = rect.bottom() + 2
        scale = self._scale()  # displayed = observed / scale
        w = int(rect.width())
        lam_disp = lim[0] + (np.arange(w) + 0.5) / w * (lim[1] - lim[0])
        lam_obs_nm = lam_disp * scale / 10.0
        inside = (lam_obs_nm >= 380.0) & (lam_obs_nm <= 780.0)
        rgb = np.full((w, 3), 128, np.uint8)
        if inside.any():
            rgb[inside] = monochromatic_rgb(lam_obs_nm[inside])
        for i in range(w):
            p.setPen(QColor(int(rgb[i, 0]), int(rgb[i, 1]), int(rgb[i, 2])))
            p.drawLine(QPointF(rect.left() + i, top), QPointF(rect.left() + i, top + STRIP_H))
        f = QFont(self.font())
        f.setPointSizeF(max(f.pointSizeF() - 3, 6))
        p.setFont(f)
        p.setPen(QColor("white"))
        if (lam_obs_nm < 380.0).any():
            p.drawText(QRectF(rect.left() + 2, top, 40, STRIP_H), Qt.AlignLeft | Qt.AlignVCenter, "UV")
        if (lam_obs_nm > 780.0).any():
            p.drawText(QRectF(rect.right() - 42, top, 40, STRIP_H), Qt.AlignRight | Qt.AlignVCenter, "IR")

    # ---------------------------------------------------------------------------------------------------------- input
    def wheelEvent(self, event):
        lim = self.xlim()
        if lim is None:
            return
        rect = self._plot_rect()
        steps = event.angleDelta().y() / 120.0
        if not steps:
            return
        a = self._from_x(event.position().x(), rect, lim)
        f = 0.8**steps
        full = self._full_range()
        new = (a - (a - lim[0]) * f, a + (lim[1] - a) * f)
        new = (max(new[0], full[0] - 0.05 * (full[1] - full[0])), min(new[1], full[1] + 0.05 * (full[1] - full[0])))
        if new[1] - new[0] < 5.0:
            return
        self._xlim = new
        self._cache = None
        self.update()
        self.viewChanged.emit()
        event.accept()

    def mousePressEvent(self, event):
        self._press = event.position()

    def mouseMoveEvent(self, event):
        lim = self.xlim()
        if lim is None:
            return
        if self._press is not None and event.buttons() & Qt.LeftButton:
            rect = self._plot_rect()
            dx = (event.position().x() - self._press.x()) / rect.width() * (lim[1] - lim[0])
            self._xlim = (lim[0] - dx, lim[1] - dx)
            self._press = event.position()
            self._cache = None
            self.viewChanged.emit()
        self._hover = event.position().x() if self._plot_rect().contains(event.position()) else None
        self.update()

    def mouseReleaseEvent(self, event):
        self._press = None

    def leaveEvent(self, event):
        self._hover = None
        self.update()

    def mouseDoubleClickEvent(self, event):
        self.reset_view()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Home, Qt.Key_R, Qt.Key_0):
            self.reset_view()
        else:
            super().keyPressEvent(event)

    def reset_view(self) -> None:
        self._xlim = None
        self._cache = None
        self.update()
        self.viewChanged.emit()


def _ticks(lo: float, hi: float, n: int) -> list[float]:
    """About ``n`` round tick values in [lo, hi]."""
    span = hi - lo
    if not span > 0:
        return [lo]
    raw = span / n
    mag = 10 ** math.floor(math.log10(raw))
    step = min((m * mag for m in (1, 2, 2.5, 5, 10)), key=lambda s: abs(s - raw))
    first = math.ceil(lo / step) * step
    out, t = [], first
    while t <= hi + 1e-9 * span:
        out.append(round(t, 10))
        t += step
    return out


# ================================================================================================================ the panel
from PySide6.QtCore import QObject, QRunnable, QThreadPool, QTimer  # noqa: E402
from PySide6.QtWidgets import QCheckBox, QComboBox, QHBoxLayout, QLabel, QPushButton, QVBoxLayout  # noqa: E402


class _Signals(QObject):
    done = Signal(int, object)  # request id, Spectrum
    failed = Signal(int, str)  # request id, reason


class _FetchTask(QRunnable):
    """One request, in the thread pool.  ``fetch`` is ``spectra.fetch`` (injected in the tests)."""

    def __init__(self, rid: int, fetch, ref, gate=None):
        super().__init__()
        self.rid, self.fetch, self.ref = rid, fetch, ref
        self.gate = gate  # callable(rid) -> None = send; "" = drop silently (the selection changed); text = do not send, show the reason
        self.signals = _Signals()

    def run(self):
        # checked when the task STARTS, not when it was queued (merge review of 2.65.0): a task of an object the user has left is not sent, and nothing is sent
        # while a search runs, even if it was queued before the search started
        why = self.gate(self.rid) if self.gate is not None else None
        if why is not None:
            if why:
                self.signals.failed.emit(self.rid, why)
            return
        try:
            sp = self.fetch(self.ref)
        except Exception as exc:  # the reason is shown in the panel; nothing may kill the pool thread
            self.signals.failed.emit(self.rid, str(exc) or type(exc).__name__)
            return
        self.signals.done.emit(self.rid, sp)


class SpectrumPanel(QWidget):
    """The "Spectrum" tab: the real spectrum of the selected object, fetched when the tab is shown and the selection has settled.

    One selection = at most one request (the cache first); nothing is requested while ``blocked`` (a search is running), while the tab is not shown,
    or for an object without a spectrum identifier.  A result that arrives after the selection changed is dropped."""

    DEBOUNCE_MS = 600

    def __init__(self, parent=None, fetch=None, lines_for=None):
        super().__init__(parent)
        import spectra as _spectra

        self._spectra = _spectra
        self._fetch = fetch or _spectra.fetch
        self._lines_for = lines_for  # callable(row, spectrum) -> list[LineMark]
        self._row = None
        self._refs: list = []
        self._rid = 0
        self.blocked = False
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(1)  # one request at a time (the pacing is per service, the queue is one)
        lay = QVBoxLayout(self)
        top = QHBoxLayout()
        self.cmb_source = QComboBox()
        self.cmb_source.setToolTip("The spectra this object has (the one tried first is listed first).")
        self.btn_load = QPushButton("Load")
        self.btn_load.setToolTip("Fetch the selected spectrum again (one request).")
        top.addWidget(QLabel("Spectrum"))
        top.addWidget(self.cmb_source, 1)
        top.addWidget(self.btn_load)
        lay.addLayout(top)
        opts = QHBoxLayout()
        self.chk_rest = QCheckBox("Rest frame")
        self.chk_rest.setToolTip("Wavelength divided by (1 + z) of this spectrum (the survey's own redshift).")
        self.chk_smooth = QCheckBox("Smooth")
        self.chk_smooth.setToolTip("Box smoothing weighted by the inverse variance (5 pixels).")
        self.chk_err = QCheckBox("Error band")
        self.chk_lines = QCheckBox("Lines")
        self.chk_lines.setChecked(True)
        self.chk_lines.setToolTip(
            "Solid, labelled with S/N: lines the survey's catalogue measured (S/N >= 3).\nDotted: expected positions only (this app does not detect lines)."
        )
        for w in (self.chk_rest, self.chk_smooth, self.chk_err, self.chk_lines):
            opts.addWidget(w)
        opts.addStretch(1)
        lay.addLayout(opts)
        self.view = SpectrumView()
        lay.addWidget(self.view, 1)
        self.lbl_info = QLabel("")
        self.lbl_info.setWordWrap(True)
        self.lbl_info.setStyleSheet("color: gray; font-size: 10px;")
        lay.addWidget(self.lbl_info)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(self.DEBOUNCE_MS)
        self._timer.timeout.connect(self._start)
        self.btn_load.clicked.connect(self._start)
        self.cmb_source.activated.connect(lambda _i: self._start())
        self.chk_rest.toggled.connect(self.view.set_rest_frame)  # converts a zoomed view to the new frame
        for chk, attr in ((self.chk_smooth, "smooth"), (self.chk_err, "show_error"), (self.chk_lines, "show_lines")):
            chk.toggled.connect(lambda on, a=attr: (setattr(self.view, a, on), self.view.refresh()))
        self.view.show_lines = True
        self.set_object(None)

    # ------------------------------------------------------------------------------------------------------- selection
    def set_object(self, row) -> None:
        """A new selection (or none).  Cancels what is pending and, if the tab is shown, requests the spectrum after the debounce."""
        self._row = row
        self._rid += 1  # whatever is still coming belongs to the previous object
        self._timer.stop()
        self.cmb_source.clear()
        self._refs = self._spectra.refs_for_row(row) if row is not None else []
        for r in self._refs:
            self.cmb_source.addItem(f"{self._spectra.SERVICE_LABEL.get(r.service, r.service)}: {r.label}", r)
        self.btn_load.setEnabled(bool(self._refs))
        self.cmb_source.setEnabled(len(self._refs) > 1)
        self.lbl_info.setText("")
        if row is None:
            self.view.set_message("Select an object")
        elif not self._refs:
            self.view.set_message("This object has no spectrum identifier (no SDSS, DESI or LAMOST spectrum in the results, and no Gaia XP spectrum for G < 15).")
        else:
            self.view.set_message("Open this tab to load the spectrum." if not self.isVisible() else "Loading the spectrum…")
            if self.isVisible():
                self._timer.start()

    def showEvent(self, event):
        super().showEvent(event)
        if self._refs and self.view.spec is None and not self.blocked:
            self._timer.start()

    def hideEvent(self, event):
        """The tab was left: nothing is requested for a hidden panel (merge review of 2.65.0).  The pending debounce stops and queued work is invalidated;
        a spectrum still on its way is dropped here (it lands in the cache) and ``showEvent`` asks again when the tab is shown."""
        super().hideEvent(event)
        if self._timer.isActive() or self.view.spec is None:
            self._timer.stop()
            self._rid += 1
            if self._refs and self.view.spec is None:
                self.view.set_message("Open this tab to load the spectrum.")

    # ------------------------------------------------------------------------------------------------------------ fetch
    def _start(self) -> None:
        if not self._refs:
            return
        if self.blocked:
            self.view.set_message("A search is running: spectra are not requested meanwhile.")
            return
        ref = self.cmb_source.currentData() or self._refs[0]
        self._rid += 1
        rid = self._rid
        self.view.set_message(f"Loading {self._spectra.SERVICE_LABEL.get(ref.service, ref.service)} spectrum…")
        task = _FetchTask(rid, self._fetch, ref, gate=self._gate)
        task.signals.done.connect(self._on_done)
        task.signals.failed.connect(self._on_failed)
        self._tasks = getattr(self, "_tasks", [])
        self._tasks = [t for t in self._tasks if t.signals is not None][-8:] + [task]  # keep the signal objects alive until they fire
        self._pool.start(task)

    def _gate(self, rid: int):
        """Run in the pool thread just before a request: None = send it."""
        if rid != self._rid:
            return ""
        if self.blocked:
            return "a search is running: spectra are not requested meanwhile (press Load when it has finished)"
        return None

    def _on_done(self, rid: int, sp) -> None:
        if rid != self._rid:
            return  # the selection changed meanwhile
        try:
            marks = self._lines_for(self._row, sp) if self._lines_for is not None else []
        except Exception as exc:  # the lines are decoration: the spectrum is shown without them
            marks = []
            sp.note = (sp.note + f" · lines unavailable ({type(exc).__name__})").strip(" ·")
        self.view.rest_frame = self.chk_rest.isChecked()
        self.view.set_spectrum(sp, marks)
        z = "" if sp.z is None else f"z = {sp.z:.5f} ({sp.z_source or 'survey'})"
        if sp.z is None:  # what the user sees must say what the marks are
            z = "low resolution (2 nm sampling): expected positions only, not detections" if marks else "no redshift: no lines are marked"
        self.lbl_info.setText("  ·  ".join(t for t in (self._spectra.SERVICE_LABEL.get(sp.service, sp.service), z, sp.note) if t))

    def _on_failed(self, rid: int, reason: str) -> None:
        if rid != self._rid:
            return
        self.view.set_message(f"No spectrum: {reason}")
