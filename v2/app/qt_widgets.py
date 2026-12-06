"""Custom widgets: a sky map of the classified objects and an object detail panel."""

from __future__ import annotations
import html, json, math
from urllib.parse import quote
import pandas as pd
from PySide6.QtCore import QPointF, QRectF, Qt, QUrl, Signal
from PySide6.QtGui import QBrush, QColor, QDesktopServices, QGuiApplication, QPainter, QPen
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from qt_models import CLASS_COLORS, class_color

RELATION_TEXT = {
    "foreground_star": "Foreground star seen against a large galaxy (significant Gaia parallax/proper motion)",
    "background_source": "Background source behind a large galaxy (higher redshift)",
    "foreground_source": "Foreground source in front of a large galaxy (lower redshift)",
    "transient": "Transient event inside a large galaxy (kept separate from the host)",
}
AXES = ("physical", "variability", "compact", "extragalactic", "phenomenon")
# DetailPanel's info rows, in display order: (attribute, label).
INFO_ROWS = (
    ("lbl_sub", "Sub-class"),
    ("lbl_tags", "Attributes"),
    ("lbl_paper", "Literature"),
    ("lbl_pos", "Position"),
    ("lbl_colour", "Apparent colour"),
    ("lbl_status", "Status"),
    ("lbl_parts", "Structure"),
    ("lbl_names", "Catalog IDs"),
    ("lbl_cats", "Catalogs"),
)


class _Count:
    """Only the length of a list of objects in view (the label code asks ``len`` and iterates only when there are few)."""

    def __init__(self, n: int):
        self.n = n

    def __len__(self) -> int:
        return self.n


class SkyMap(QWidget):
    """Tangent-plane map of the field (north up, east to the left).

    Each object is drawn with the glyph of its class/sub-class (qt_icons);
    large galaxies also show their true SGA D26 ellipse. Mouse wheel zooms
    about the cursor, dragging pans, right-click (or Home) resets the view,
    a click selects the nearest object and a double-click sets the search
    centre there."""

    objectClicked = Signal(int)  # row in the results DataFrame
    centerPicked = Signal(float, float)  # double-click: (ra, dec) for a new search centre
    viewChanged = Signal()

    MARGIN = 24
    ICON = 7.5
    LABEL_LIMIT = 40  # draw names when at most this many objects are in view
    GLYPH_CACHE = True  # compiled glyphs (qt_icons.compile_glyph): the same pixels as drawing each glyph, with the Python-side preparation done once per kind. ON since the pre-registered measurement passed (PREREG_PAINT_CACHE R1-R6: 81 of 81 RGBA hashes equal, redraw time x0.53 at 10,000 objects); set False to draw every glyph directly

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(260, 260)
        self.setMouseTracking(True)  # hover tooltips
        self.setFocusPolicy(Qt.StrongFocus)
        self._x = self._y = None
        self._ra = self._dec = None
        self._kinds: list[dict] = []
        self._names: list[str] = []
        self._subs: list[str] = []
        self._hosts: list[tuple[int, float, float, float]] = []  # (row, d26 arcmin, pa, b/a)
        self._visible = None
        self._selected: int | None = None
        self._high = None  # high-confidence mask (2.36.0)
        self._rgb = None  # (N, 3) uint8 apparent colours, or None = the class colours (colour mode, 2.65.0)
        self._has_colour = None  # (N,) bool: False = no usable colour (drawn hollow)
        self._qcolours = None  # one QColor per object (None = no usable colour), made ONCE when the mode is set, not at every redraw
        self._gid: list[int] = []  # per object: the index of its glyph kind in ``_gkinds`` (compiled glyphs)
        self._gkinds: list[dict] = []  # one representative kind per distinct qt_icons.glyph_key
        self._compiled: list[list] = [[], [], []]  # per mode (class colours / own fill / hollow): the compiled glyph of each kind, made when first drawn
        self._unknown = None  # (N,) bool: the object is UNKNOWN (drawn first)
        self.highlight = True
        self._extent = 1.0
        self._area: tuple[float, float, float] | None = None
        self._c0: tuple[float, float] | None = None
        self._zoom = 1.0
        self._pan = [0.0, 0.0]
        self._press = None
        self._dragging = False
        # Help text lives in SkyView's bar: a widget tooltip would hide the per-object hover tips.

    # ---------------------------------------------------------------- data
    def set_frame(self, df: pd.DataFrame, kinds: list[dict] | None = None) -> None:
        from qt_icons import kind_of

        ra = pd.to_numeric(df["ra"], errors="coerce").to_numpy(float) if "ra" in df else None
        dec = pd.to_numeric(df["dec"], errors="coerce").to_numpy(float) if "dec" in df else None
        self._ra, self._dec = (ra, dec) if ra is not None and dec is not None and len(ra) else (None, None)
        self._kinds = (
            kinds if kinds is not None and len(kinds) == len(df) else [kind_of(r) for r in df.to_dict("records")]
        )
        name_col = "designation" if "designation" in df else "object_id" if "object_id" in df else None
        self._names = df[name_col].astype(str).tolist() if name_col else [""] * len(df)
        subs = df["subclass"].fillna("").astype(str) if "subclass" in df else pd.Series([""] * len(df))
        tags = df["subclass_tags"].fillna("").astype(str) if "subclass_tags" in df else pd.Series([""] * len(df))
        self._subs = [a + (f"\n{b}" if b else "") for a, b in zip(subs.tolist(), tags.tolist())]
        self._high = (
            df["high_confidence"].fillna(False).astype(bool).to_numpy()
            if "high_confidence" in df
            else None
        )
        self._hosts = []
        sga = [c for c in df.columns if c.startswith("sga_")]  # also the sga_2020__ namespace
        for i, r in enumerate(df[sga].to_dict("records") if sga else ()):
            d26 = _num(r.get("sga_d26_arcmin", r.get("sga_2020__sga_d26_arcmin")))
            if d26 and _num(r.get("sga_2020__catalog_object_id")) is not None:
                self._hosts.append(
                    (
                        i,
                        d26,
                        _num(r.get("sga_pa_deg", r.get("sga_2020__sga_pa_deg"))) or 0.0,
                        _num(r.get("sga_ba", r.get("sga_2020__sga_ba"))) or 1.0,
                    )
                )
        self._visible = None
        self._selected = None
        self._rgb = self._has_colour = self._qcolours = None  # the owner sets the colours of the new frame
        self._index_glyph_kinds()
        self._project(reset=True)

    def _index_glyph_kinds(self) -> None:
        """Give every distinct glyph kind of the frame an index (``qt_icons.glyph_key``) and forget the compiled glyphs: the distinct kinds are few, the objects many."""
        import numpy as np
        from qt_icons import glyph_key

        index: dict = {}
        self._gkinds, self._gid = [], []
        for k in self._kinds:
            g = index.setdefault(glyph_key(k), len(index))
            if g == len(self._gkinds):
                self._gkinds.append(k)
            self._gid.append(g)
        self._compiled = [[None] * len(self._gkinds) for _ in range(3)]
        self._unknown = np.fromiter((k.get("cls") == "UNKNOWN" for k in self._kinds), bool, len(self._kinds))

    def compiled_glyph_count(self) -> int:
        """How many compiled glyphs the cache holds (a measurement reads it)."""
        return sum(g is not None for mode in self._compiled for g in mode)

    def clear_glyph_cache(self) -> None:
        self._compiled = [[None] * len(self._gkinds) for _ in range(3)]

    def set_colours(self, rgb, has_colour=None) -> None:
        """Fill the glyphs with the objects' apparent colours (``rgb`` (N, 3) uint8, ``has_colour`` (N,) bool), or with the class
        colours again (``None``).  Display only: nothing in the results frame changes (2.65.0)."""
        import numpy as np

        if rgb is None:
            self._rgb = self._has_colour = self._qcolours = None
        else:
            rgb = np.asarray(rgb, np.uint8)
            n = len(self._kinds)
            if rgb.shape != (n, 3):
                raise ValueError(f"colours for {rgb.shape[0]} objects, the map holds {n}")
            self._rgb = rgb
            self._has_colour = np.ones(n, bool) if has_colour is None else np.asarray(has_colour, bool)
            self._qcolours = [QColor(r, g, b) if h else None for (r, g, b), h in zip(rgb.tolist(), self._has_colour.tolist())]
        self.update()

    @property
    def colour_mode_on(self) -> bool:
        return self._rgb is not None

    def set_area(self, area: tuple[float, float, float] | None) -> None:
        """Search cone drawn on the map; the map is centred on it."""
        self._area = area
        self._project(reset=True)

    def set_visible_rows(self, rows) -> None:
        self._visible = None if rows is None else set(rows)
        self.update()

    def set_selected(self, row: int | None) -> None:
        self._selected = row
        self.update()

    def reset_view(self) -> None:
        self._zoom, self._pan = 1.0, [0.0, 0.0]
        self.update()
        self.viewChanged.emit()

    def zoom_by(self, factor: float, anchor: QPointF | None = None) -> None:
        if self._c0 is None:
            return
        anchor = anchor or QPointF(self.width() / 2, self.height() / 2)
        x, y = self._to_offsets(anchor.x(), anchor.y())
        self._zoom = min(max(self._zoom * factor, 0.5), 5000.0)
        cx, cy, s = self._scale()
        self._pan = [x - (cx - anchor.x()) / s, y - (cy - anchor.y()) / s]
        self.update()
        self.viewChanged.emit()

    @property
    def zoom(self) -> float:
        return self._zoom

    def _project(self, reset=False) -> None:
        import numpy as np

        if self._area is not None:
            self._c0 = (self._area[0], self._area[1])
        elif self._ra is not None and np.isfinite(self._ra).any():
            self._c0 = (float(np.nanmedian(self._ra)), float(np.nanmedian(self._dec)))
        else:
            self._c0 = None
        self._x = self._y = None
        extent = self._area[2] if self._area is not None else 0.0
        if self._c0 is not None and self._ra is not None:
            ok = np.isfinite(self._ra) & np.isfinite(self._dec)
            x, y = self._offsets(self._ra, self._dec)
            self._x, self._y = np.where(ok, x, np.nan), np.where(ok, y, np.nan)
            if ok.any() and self._area is None:
                extent = max(extent, float(np.nanmax(np.abs(np.r_[self._x, self._y]))))
        self._extent = max(extent, 1e-3)
        if reset:
            self._zoom, self._pan = 1.0, [0.0, 0.0]
        self.update()

    def _offsets(self, ra, dec):
        """Offsets from the centre in arcmin (RA wrap via the signed difference)."""
        import numpy as np

        ra0, dec0 = self._c0
        dra = ((np.asarray(ra, float) - ra0 + 180.0) % 360.0) - 180.0
        return dra * math.cos(math.radians(dec0)) * 60.0, (np.asarray(dec, float) - dec0) * 60.0

    # ---------------------------------------------------------- transforms
    def _scale(self):
        side = min(self.width(), self.height()) - 2 * self.MARGIN
        return self.width() / 2, self.height() / 2, max(side, 10) / (2 * self._extent * 1.05) * self._zoom

    def _to_screen(self, x, y):
        cx, cy, s = self._scale()
        return cx - (x - self._pan[0]) * s, cy - (y - self._pan[1]) * s  # east (+RA) to the left, north up

    def _to_offsets(self, sx, sy):
        cx, cy, s = self._scale()
        return self._pan[0] + (cx - sx) / s, self._pan[1] + (cy - sy) / s

    def _to_sky(self, sx, sy):
        x, y = self._to_offsets(sx, sy)
        dec = max(-90.0, min(90.0, self._c0[1] + y / 60.0))
        ra = (self._c0[0] + x / 60.0 / max(math.cos(math.radians(self._c0[1])), 1e-6)) % 360.0
        return ra, dec

    def _screen_all(self):
        """Screen x, y of every object and the shown mask, as numpy arrays
        (2.19.0: hover and paint looped over all objects in Python)."""
        import numpy as np

        if self._x is None:  # no positions yet (empty result, filter before results)
            e = np.zeros(0)
            return e, e, np.zeros(0, bool)
        x, y = np.asarray(self._x, float), np.asarray(self._y, float)
        cx, cy, s = self._scale()
        sx, sy = cx - (x - self._pan[0]) * s, cy - (y - self._pan[1]) * s
        shown = np.isfinite(x)
        if self._visible is not None:
            vis = np.zeros(len(x), bool)
            idx = np.fromiter((i for i in self._visible if 0 <= i < len(x)), int)
            vis[idx] = True
            shown &= vis
        return sx, sy, shown

    # ------------------------------------------------------------- painting
    def paintEvent(self, event):
        # The painter is always ended: an exception between begin and end in
        # paintEvent took the whole process down (segfault; 2.23.0).
        p = QPainter(self)
        try:
            self._paint(p)
        finally:
            p.end()

    def _paint(self, p):
        import numpy as np
        from qt_icons import draw, draw_highlight

        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), self.palette().base())
        if self._c0 is None:
            p.setPen(self.palette().text().color())
            p.drawText(self.rect(), Qt.AlignCenter, "No results yet")
            return
        cx, cy, s = self._scale()
        text = self.palette().text().color()
        if self._area is not None:  # search cone + centre cross
            ox, oy = self._to_screen(0.0, 0.0)
            pen = QPen(QColor("#2f9e44"), 1.5, Qt.DashLine)
            p.setPen(pen)
            p.setBrush(Qt.NoBrush)
            r = self._area[2] * s
            p.drawEllipse(QPointF(ox, oy), r, r)
            p.setPen(QPen(QColor("#2f9e44"), 1.5))
            p.drawLine(QPointF(ox - 7, oy), QPointF(ox + 7, oy))
            p.drawLine(QPointF(ox, oy - 7), QPointF(ox, oy + 7))
        ax, ay, shown = self._screen_all()
        # true extent of large galaxies (SGA D26 ellipse; PA from north through east)
        for i, d26, pa, ba in self._hosts:
            if i >= len(shown) or not shown[i]:
                continue
            sx, sy = ax[i], ay[i]
            a = d26 / 2 * s
            if a < 4:
                continue
            p.save()
            p.translate(sx, sy)
            p.rotate(-pa)  # screen y is down, east is left
            p.setPen(QPen(QColor("#4f8fdc"), 1.2, Qt.DashDotLine))
            p.setBrush(QColor(79, 143, 220, 25))
            p.drawEllipse(QPointF(0, 0), a * ba, a)
            p.restore()
        keep = shown & (ax >= -20) & (ax <= self.width() + 20) & (ay >= -20) & (ay <= self.height() + 20)
        high = self._high if self.highlight and self._high is not None and len(self._high) == len(shown) else None
        if self.GLYPH_CACHE and self._unknown is not None and len(self._unknown) == len(shown):
            in_view = self._paint_glyphs_compiled(p, np.flatnonzero(keep), ax, ay, high)
        else:
            in_view = [(int(i), float(ax[i]), float(ay[i])) for i in np.flatnonzero(keep)]
            # draw unclassified first so classified glyphs stay on top
            for i, sx, sy in sorted(in_view, key=lambda t: self._kinds[t[0]].get("cls") != "UNKNOWN"):
                if high is not None and high[i]:
                    draw_highlight(p, QPointF(sx, sy), self.ICON)
                if self._rgb is None:
                    draw(p, self._kinds[i], QPointF(sx, sy), self.ICON, selected=(i == self._selected))
                elif self._qcolours[i] is not None:
                    draw(p, self._kinds[i], QPointF(sx, sy), self.ICON, selected=(i == self._selected), fill=self._qcolours[i])
                else:
                    draw(p, self._kinds[i], QPointF(sx, sy), self.ICON, selected=(i == self._selected), no_colour=True)
        if len(in_view) <= self.LABEL_LIMIT:
            p.setPen(text)
            f = p.font()
            f.setPointSizeF(max(f.pointSizeF() - 1, 7))
            p.setFont(f)
            for i, sx, sy in in_view:
                if self._kinds[i].get("cls") != "UNKNOWN" or i == self._selected:
                    p.drawText(QPointF(sx + self.ICON * 1.6, sy - self.ICON * 0.6), self._names[i])
        # orientation, scale bar, zoom
        p.setPen(text)
        p.drawText(QRectF(6, 4, 200, 16), Qt.AlignLeft | Qt.AlignTop, "N↑  E←")
        self._scale_bar(p, s)
        p.drawText(QRectF(self.width() - 126, 4, 120, 16), Qt.AlignRight | Qt.AlignTop, f"zoom ×{self._zoom:.3g}")

    def _paint_glyphs_compiled(self, p, idx, ax, ay, high):
        """The glyph loop of ``_paint`` with compiled glyphs: the same objects in the same order (UNKNOWN first, otherwise the order of the rows), the same pixels.  Returns the
        ``(row, x, y)`` list of the objects in view (in row order) when there are few enough to carry labels, else a stand-in that only has the right length."""
        import numpy as np
        from qt_icons import MODE_CLASS, MODE_FILL, MODE_HOLLOW, compile_glyph, draw_compiled, draw_highlight_compiled, draw_ring

        unk = self._unknown[idx]
        order = np.concatenate([idx[unk], idx[~unk]])  # a stable partition: what sorted(key = cls != "UNKNOWN") gave
        rows, xs, ys = order.tolist(), ax[order].tolist(), ay[order].tolist()
        gid, kinds, compiled, size = self._gid, self._gkinds, self._compiled, self.ICON
        qcol = self._qcolours if self._rgb is not None else None
        hi = high.tolist() if high is not None else None
        sel = self._selected
        for i, sx, sy in zip(rows, xs, ys):
            c = QPointF(sx, sy)
            if hi is not None and hi[i]:
                draw_highlight_compiled(p, c, size)
            fill = None
            mode = MODE_CLASS
            if qcol is not None:
                fill = qcol[i]
                mode = MODE_FILL if fill is not None else MODE_HOLLOW
            g = gid[i]
            ops = compiled[mode][g]
            if ops is None:
                ops = compiled[mode][g] = compile_glyph(kinds[g], size, mode)
            draw_compiled(p, ops, c, fill)
            if i == sel:
                draw_ring(p, c, size)
        if len(idx) <= self.LABEL_LIMIT:  # the labels are drawn in the order of the rows (not in the order of the glyphs), as before
            return [(int(i), float(ax[i]), float(ay[i])) for i in idx]
        return _Count(len(idx))

    def _scale_bar(self, p, s):
        target = 80 / s  # arcmin per ~80 px
        steps = [x / 60 for x in (0.1, 0.2, 0.5, 1, 2, 5, 10, 20, 30)] + [1, 2, 5, 10, 20, 30, 60, 120, 300, 600]
        length = min(steps, key=lambda v: abs(math.log(v / target)))
        px = length * s
        x0, y0 = 12, self.height() - 14
        p.setPen(QPen(self.palette().text().color(), 2))
        p.drawLine(QPointF(x0, y0), QPointF(x0 + px, y0))
        p.drawText(QPointF(x0, y0 - 5), _angle(length).lstrip("±"))

    # ---------------------------------------------------------------- input
    def wheelEvent(self, event):
        steps = event.angleDelta().y() / 120.0
        if steps:
            self.zoom_by(1.25**steps, event.position())
        event.accept()

    def mousePressEvent(self, event):
        if event.button() == Qt.RightButton:
            self.reset_view()
            return
        self._press = event.position()
        self._dragging = False

    def _nearest(self, pos, radius=12.0):
        import numpy as np

        if self._x is None or not len(self._kinds):
            return None
        sx, sy, shown = self._screen_all()
        d = np.where(shown, (sx - pos.x()) ** 2 + (sy - pos.y()) ** 2, np.inf)
        i = int(np.argmin(d))
        return i if d[i] < radius**2 else None

    def mouseMoveEvent(self, event):
        if self._press is None:
            if self._x is not None:
                from PySide6.QtWidgets import QToolTip

                i = self._nearest(event.position(), 10.0)
                if i is None:
                    QToolTip.hideText()
                else:
                    k = self._kinds[i]
                    sub = self._subs[i] if i < len(self._subs) else ""
                    QToolTip.showText(
                        event.globalPosition().toPoint(),
                        f"{self._names[i]}\n{k.get('cls')}" + (f" — {sub}" if sub else ""),
                        self,
                    )
            return
        if self._c0 is None:
            return
        d = event.position() - self._press
        if not self._dragging and abs(d.x()) + abs(d.y()) < 4:
            return
        self._dragging = True
        _, _, s = self._scale()
        self._pan[0] += d.x() / s
        self._pan[1] += d.y() / s
        self._press = event.position()
        self.setCursor(Qt.ClosedHandCursor)
        self.update()
        self.viewChanged.emit()

    def mouseReleaseEvent(self, event):
        was_drag, self._press, self._dragging = self._dragging, None, False
        self.unsetCursor()
        if was_drag or event.button() != Qt.LeftButton or self._x is None:
            return
        best = self._nearest(event.position(), 14.0)
        if best is not None:
            self.objectClicked.emit(best)

    def mouseDoubleClickEvent(self, event):
        if self._c0 is not None and event.button() == Qt.LeftButton:
            pos = event.position()
            self.centerPicked.emit(*self._to_sky(pos.x(), pos.y()))

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Home, Qt.Key_R, Qt.Key_0):
            self.reset_view()
        elif event.key() in (Qt.Key_Plus, Qt.Key_Equal):
            self.zoom_by(1.5)
        elif event.key() == Qt.Key_Minus:
            self.zoom_by(1 / 1.5)
        else:
            super().keyPressEvent(event)


class SkyLegend(QWidget):
    """Icon legend for the sky map (wraps into rows)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        from qt_icons import LEGEND, icon
        from PySide6.QtWidgets import QGridLayout

        grid = QGridLayout(self)
        grid.setContentsMargins(6, 2, 6, 2)
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(1)
        for n, (label, kind) in enumerate(LEGEND + [("High confidence", {"cls": "GALAXY", "high": True})]):
            w = QLabel()
            w.setPixmap(icon(kind, 18).pixmap(18, 18))
            t = QLabel(label)
            t.setStyleSheet("font-size: 11px;")
            grid.addWidget(w, n // 3, (n % 3) * 2)
            grid.addWidget(t, n // 3, (n % 3) * 2 + 1)


# "Colour by" modes of the sky map (2.65.0): (key, label).  "class" is the glyph colouring that existed before.
COLOUR_MODES = (
    ("class", "Class"),
    ("eye", "Apparent colour (eye)"),
    ("enhanced", "Apparent colour (enhanced)"),
)


class SkyView(QWidget):
    """SkyMap with zoom buttons, the colour mode and the icon legend."""

    colourChanged = Signal()  # the colour mode or the extinction option changed

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(2)
        bar = QHBoxLayout()
        bar.setContentsMargins(4, 2, 4, 0)
        self.map = SkyMap()
        for text, tip, fn in (
            ("+", "Zoom in", lambda: self.map.zoom_by(1.5)),
            ("−", "Zoom out", lambda: self.map.zoom_by(1 / 1.5)),
            ("Fit", "Reset view (right-click / Home)", self.map.reset_view),
        ):
            b = QPushButton(text)
            b.setToolTip(tip)
            b.setFixedWidth(44 if text == "Fit" else 30)
            b.clicked.connect(fn)
            bar.addWidget(b)
        self.chk_labels = QCheckBox("Names")
        self.chk_labels.setChecked(True)
        self.chk_labels.toggled.connect(
            lambda on: (setattr(self.map, "LABEL_LIMIT", 40 if on else -1), self.map.update())
        )
        bar.addWidget(self.chk_labels)
        self.chk_high = QCheckBox("Highlight")
        self.chk_high.setChecked(True)
        self.chk_high.setToolTip(
            "Gold ring: high-confidence objects (class confirmed by a spectrum, or a confidence\n"
            "above the threshold where the estimated real-sky purity is >= 98 %)."
        )
        self.chk_high.toggled.connect(lambda on: (setattr(self.map, "highlight", on), self.map.update()))
        bar.addWidget(self.chk_high)
        bar.addWidget(QLabel("Colour by"))
        self.cmb_colour = QComboBox()
        for key, label in COLOUR_MODES:
            self.cmb_colour.addItem(label, key)
        self.cmb_colour.setToolTip(
            "Class: the glyph colours of the classes (default).\n"
            "Apparent colour (eye): the colour a person would see, from the object's broad-band photometry (CIE 1931 -> sRGB;\n"
            "brightness is ignored, only the colour is shown). An approximation built from four filter magnitudes:\n"
            "typical error for stars Delta E ~ 3 (barely visible), larger for M-type stars (~ 8) and galaxies (~ 10);\n"
            "measured in a cloud container against SDSS spectra. Photometry: Legacy Surveys, Pan-STARRS1, SDSS; Gaia is NOT used for a colour:\n"
            "an object that none of these three covers, or a star saturated in Legacy Surveys, gets NO colour (hollow glyph). The Gaia colour that could\n"
            "replace it was measured at Delta E ~ 8 (median) / ~ 12 (p90) on 100 saturated stars and ~ 15 (median) / ~ 43 (p90) on 56 stars that\n"
            "only Gaia could colour, too inaccurate to show.\n"
            "Source: benchmark/display_colour/results_container/gaia_arms/README.md and gaia_nonsat/README.md.\n"
            "Apparent colour (enhanced): g, r, z composite like the Legacy Surveys viewer; colours are exaggerated.\n"
            "Only the fill of the glyphs changes: the shapes still show the class."
        )
        self.cmb_colour.currentIndexChanged.connect(self._colour_ui_changed)
        bar.addWidget(self.cmb_colour)
        self.chk_dered = QCheckBox("Extinction-corrected")
        self.chk_dered.setToolTip(
            "Correct the photometry for Milky Way dust (Legacy Surveys MW_TRANSMISSION; only objects that have it).\n"
            "Off by default: the default colour is the observed one, as the eye would see it."
        )
        self.chk_dered.setEnabled(False)
        self.chk_dered.toggled.connect(lambda _on: self.colourChanged.emit())
        bar.addWidget(self.chk_dered)
        bar.addStretch(1)
        hint = QLabel("wheel: zoom · drag: pan · right-click: reset · double-click: set centre")
        hint.setStyleSheet("color: gray; font-size: 10px;")
        bar.addWidget(hint)
        lay.addLayout(bar)
        lay.addWidget(self.map, 1)
        self.lbl_colour_note = QLabel("")
        self.lbl_colour_note.setWordWrap(True)
        self.lbl_colour_note.setStyleSheet("color: gray; font-size: 10px; padding: 0 6px;")
        self.lbl_colour_note.setVisible(False)
        lay.addWidget(self.lbl_colour_note)
        lay.addWidget(SkyLegend())

    @property
    def colour_mode(self) -> str:
        return str(self.cmb_colour.currentData() or "class")

    @property
    def colour_corrected(self) -> bool:
        return self.chk_dered.isChecked() and self.chk_dered.isEnabled()

    def set_colour_mode(self, key: str) -> None:
        i = self.cmb_colour.findData(key)
        if i >= 0:
            self.cmb_colour.setCurrentIndex(i)

    def set_colour_note(self, text: str) -> None:
        self.lbl_colour_note.setText(text)
        self.lbl_colour_note.setVisible(bool(text))

    def _colour_ui_changed(self, _i=None) -> None:
        self.chk_dered.setEnabled(self.colour_mode != "class")
        self.colourChanged.emit()


class DetailPanel(QWidget):
    """Everything known about one object: coarse probabilities, the evidence
    that produced them, the detailed classifier axes, and external links."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._row: pd.Series | None = None
        lay = QVBoxLayout(self)
        self.title = QLabel("Select an object")
        self.title.setStyleSheet("font-weight: 600; font-size: 14px;")
        lay.addWidget(self.title)
        info = QFormLayout()
        for attr, label in INFO_ROWS:
            w = QLabel("–")
            setattr(self, attr, w)
            w.setWordWrap(attr != "lbl_pos")  # the position stays on one line
            if attr == "lbl_paper":  # ADS links open in the browser
                w.setOpenExternalLinks(True)
            w.setTextInteractionFlags(Qt.TextBrowserInteraction if attr == "lbl_paper" else Qt.TextSelectableByMouse)
            info.addRow(label, w)
        lay.addLayout(info)

        probs = QGroupBox("Coarse class probability")
        pl = QFormLayout(probs)
        self.bars = {}
        for cls in ("STAR", "GALAXY", "QSO"):
            bar = QProgressBar()
            bar.setRange(0, 1000)
            bar.setFormat("%p%")
            bar.setStyleSheet(f"QProgressBar::chunk {{ background: {CLASS_COLORS[cls]}; }}")
            self.bars[cls] = bar
            pl.addRow(cls, bar)
        lay.addWidget(probs)

        self.evidence = QTreeWidget()
        self.evidence.setHeaderLabels(["Rule", "Class", "Score", "Value", "Note"])
        self.evidence.setRootIsDecorated(False)
        self.evidence.setAlternatingRowColors(True)
        ev = QGroupBox("Evidence")
        QVBoxLayout(ev).addWidget(self.evidence)
        lay.addWidget(ev, 1)

        self.axes = QTreeWidget()
        self.axes.setHeaderLabels(["Axis", "Class", "Subtype", "Confidence", "Status"])
        self.axes.setRootIsDecorated(False)
        ax = QGroupBox("Detailed classification")
        QVBoxLayout(ax).addWidget(self.axes)
        lay.addWidget(ax)

        links = QHBoxLayout()
        self.btn_ls = QPushButton("Legacy Surveys viewer")
        self.btn_simbad = QPushButton("SIMBAD")
        self.btn_copy = QPushButton("Copy coordinates")
        # Bookmark toggle (2.23.0); the main window owns the bookmark store.
        self.btn_bookmark = QPushButton("☆ Bookmark")
        self.btn_bookmark.setToolTip("Add this object to the Bookmarks page (Ctrl+D)")
        for b in (self.btn_bookmark, self.btn_ls, self.btn_simbad, self.btn_copy):
            b.setEnabled(False)
            links.addWidget(b)
        self.btn_ls.clicked.connect(lambda: self._open("ls"))
        self.btn_simbad.clicked.connect(lambda: self._open("simbad"))
        self.btn_copy.clicked.connect(self._copy)
        lay.addLayout(links)

    def set_bookmarked(self, on: bool) -> None:
        self.btn_bookmark.setText("★ Bookmarked" if on else "☆ Bookmark")
        self.btn_bookmark.setToolTip(
            "Remove from the Bookmarks page (Ctrl+D)" if on else "Add this object to the Bookmarks page (Ctrl+D)"
        )

    def set_colour(self, colour: tuple | None) -> None:
        """Refresh only the apparent-colour line of the shown object (the colour mode or the extinction switch changed; merge review of 2.65.0)."""
        if self._row is not None:
            self.lbl_colour.setText(_colour_html(colour))

    def show_object(self, row: pd.Series | None, colour: tuple | None = None) -> None:
        """``colour`` = (rgb tuple or None, text) of the apparent colour (display only), computed by the owner."""
        self._row = row
        self.evidence.clear()
        self.axes.clear()
        enabled = row is not None
        for b in (self.btn_bookmark, self.btn_ls, self.btn_simbad, self.btn_copy):
            b.setEnabled(enabled)
        self.set_bookmarked(False)
        if row is None:
            self.title.setText("Select an object")
            self.title.setStyleSheet("font-weight: 600; font-size: 14px;")
            for attr, _ in INFO_ROWS:
                getattr(self, attr).setText("–")
            for bar in self.bars.values():
                bar.setValue(0)
            return
        cls = str(row.get("primary_class", "UNKNOWN"))
        name = row.get("designation")
        name = row.get("object_id", "") if _missing(name) else name
        self.title.setText(f"{name} — {cls}")
        self.title.setStyleSheet(f"font-weight: 600; font-size: 14px; color: {class_color(cls).name()};")
        sep = _num(row.get("separation_arcmin"))
        self.lbl_pos.setText(
            f"{_f(row.get('ra'), 6)}, {_f(row.get('dec'), 6)}"
            + ("" if sep is None else f"   ({sep * 60:.1f}″ from centre)")
        )
        self.lbl_colour.setText(_colour_html(colour))
        sub = row.get("subclass")
        if isinstance(sub, str) and sub:
            conf = _num(row.get("subclass_confidence"))
            basis = row.get("subclass_basis")
            # Escaped: basis strings contain "<" ("|b| < 5", "< 100 pc"),
            # which the rich-text label read as a tag and cut off (2.19.0).
            self.lbl_sub.setText(
                f"<b>{html.escape(sub)}</b>"
                + (f"  (rule precision {conf:.2f})" if conf is not None else "")
                + (f"<br><span style='color:gray'>{html.escape(basis)}</span>" if isinstance(basis, str) else "")
            )
            self.title.setText(f"{name} — {sub}")
        else:
            status = row.get("subclass_status")
            self.lbl_sub.setText(f"–  ({status})" if isinstance(status, str) else "–")
        self.lbl_tags.setText(_tags_html(row.get("subclass_json")))
        self.lbl_paper.setText(_paper_html(row))
        ncomp = int(_num(row.get("n_components")) or 0)
        parent = row.get("parent_object_id")
        if ncomp and row.get("primary_class") == "STAR":
            self.lbl_parts.setText(f"Bright star: {ncomp} single-survey entries in its halo grouped under it")
        elif ncomp:
            z = _num(row.get("host_redshift"))
            self.lbl_parts.setText(
                f"Large galaxy: {ncomp} catalogue entries grouped as its parts"
                + (f", z = {z:.4f}" if z is not None else "")
            )
        elif isinstance(parent, str) and parent and row.get("component_role") == "bright_star_halo":
            self.lbl_parts.setText("Artefact or unmatched measurement in the halo of a bright star")
        elif isinstance(parent, str) and parent:
            self.lbl_parts.setText(f"Part of a large galaxy ({row.get('component_role', 'component')})")
        elif row.get("component_role") in RELATION_TEXT:
            self.lbl_parts.setText(RELATION_TEXT[row.get("component_role")])
        else:
            self.lbl_parts.setText("Single object")
        names = row.get("catalog_designations")
        self.lbl_names.setText(str(names).replace("; ", "\n") if isinstance(names, str) and names else "–")
        why = row.get("unknown_reason")
        hc = row.get("high_confidence_basis")
        self.lbl_status.setText(
            f"{row.get('classification_status', '')}  (confidence {_f(row.get('primary_confidence'), 3)})"
            + (
                f"<br><span style='color:#b8860b'>★ high confidence: {html.escape(hc)}</span>"
                if bool(row.get("high_confidence")) is True and isinstance(hc, str) and hc
                else ""
            )
            + (
                f"<br><span style='color:gray'>why UNKNOWN: {html.escape(why)}</span>"
                if isinstance(why, str) and why
                else ""
            )
        )
        self.lbl_cats.setText(str(row.get("catalogs", "")).replace("|", ", "))
        for c, bar in self.bars.items():
            v = _num(row.get(f"p_{c.lower()}"))
            bar.setValue(0 if v is None else int(round(v * 1000)))
        for e in _json(row.get("evidence_json")):
            item = QTreeWidgetItem(
                [
                    str(e.get("rule_id", "")),
                    str(e.get("class", "")),
                    _f(e.get("score"), 2),
                    _short(e.get("value")),
                    str(e.get("note", "")),
                ]
            )
            self.evidence.addTopLevelItem(item)
        for axis in AXES:
            label = row.get(f"{axis}_class")
            if _missing(label):
                continue
            self.axes.addTopLevelItem(
                QTreeWidgetItem(
                    [
                        axis,
                        str(label),
                        _short(row.get(f"{axis}_subtype")),
                        _f(row.get(f"{axis}_confidence"), 2),
                        str(row.get(f"{axis}_status", "")),
                    ]
                )
            )
        for t in (self.evidence, self.axes):
            for i in range(t.columnCount()):
                t.resizeColumnToContents(i)

    def _open(self, which):
        if self._row is None:
            return
        ra, dec = _num(self._row.get("ra")), _num(self._row.get("dec"))
        if ra is None or dec is None:
            return
        url = (
            f"https://www.legacysurvey.org/viewer?ra={ra:.6f}&dec={dec:.6f}&layer=ls-dr10&zoom=16&mark={ra:.6f},{dec:.6f}"
            if which == "ls"
            else f"https://simbad.cds.unistra.fr/simbad/sim-coo?Coord={ra:.6f}%20{dec:+.6f}&Radius=5&Radius.unit=arcsec"
        )
        QDesktopServices.openUrl(QUrl(url))

    def _copy(self):
        if self._row is not None:
            QGuiApplication.clipboard().setText(f"{_f(self._row.get('ra'), 6)} {_f(self._row.get('dec'), 6)}")


def _colour_html(colour) -> str:
    """A colour swatch and where the colour comes from (``colour`` = (rgb or None, text))."""
    if colour is None:
        return "–"
    rgb, text = colour
    if rgb is None:
        return f"<span style='color:gray'>{html.escape(str(text))}</span>"
    r, g, b = (int(v) for v in rgb)
    return (
        f"<span style='background-color: rgb({r},{g},{b}); border: 1px solid #555;'>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;</span> "
        f"<span style='color:gray'>{html.escape(str(text))}</span>"
    )


def _tags_html(raw) -> str:
    """One line per attribute: label and the measurement behind it."""
    try:
        tags = json.loads(raw).get("tags", []) if isinstance(raw, str) and raw else []
    except (ValueError, AttributeError):
        tags = []
    if not tags:
        return "–"
    return "<br>".join(
        f"{html.escape(str(t.get('label', '')))} <span style='color:gray'>— {html.escape(str(t.get('basis', '')))}</span>"
        for t in tags
    )


def _paper_html(row) -> str:
    """What the literature calls the object: class, source and the papers
    (linked to ADS)."""
    cls, src = row.get("paper_class"), row.get("paper_source")
    if not isinstance(cls, str) or not cls:
        return "–"
    lines = [f"<b>{html.escape(cls)}</b> <span style='color:gray'>— {html.escape(str(src or ''))}</span>"]
    refs = row.get("paper_refs")
    refs = refs.split("|") if isinstance(refs, str) and refs else []
    for ref in refs:
        bib = ref.split(" ", 1)[0]
        lines.append(
            f"<a href='https://ui.adsabs.harvard.edu/abs/{quote(bib, safe='')}'>{html.escape(bib)}</a>"
            f"{html.escape(ref[len(bib):])}"
        )
    return "<br>".join(lines)


def _angle(arcmin: float) -> str:
    if arcmin < 1.0:
        return f"±{arcmin * 60:.1f}″"
    return f"±{arcmin:.1f}′" if arcmin < 60 else f"±{arcmin / 60:.2f}°"


def _num(v):
    try:
        x = float(v)
        return x if math.isfinite(x) else None
    except (TypeError, ValueError):
        return None


def _f(v, nd):
    x = _num(v)
    return "–" if x is None else f"{x:.{nd}f}"


def _missing(v) -> bool:
    """None or a float NaN (a missing cell of a results row)."""
    return v is None or (isinstance(v, float) and v != v)


def _short(v, n=40):
    if _missing(v):
        return ""
    s = f"{v:.3g}" if isinstance(v, float) else str(v)
    return s if len(s) <= n else s[: n - 1] + "…"


def _json(v):
    if not isinstance(v, str) or not v:
        return []
    try:
        out = json.loads(v)
        return out if isinstance(out, list) else []
    except json.JSONDecodeError:
        return []


class LogWindow(QWidget):
    """Separate window showing the app's single log file (2.21.0).

    It follows the file live: new bytes are appended once a second while the
    window is visible; if the file shrank (trimmed, cleared, deleted and
    re-created) it is reloaded."""

    def __init__(self, log, parent=None):
        from PySide6.QtCore import QTimer
        from PySide6.QtWidgets import QPlainTextEdit

        super().__init__(parent, Qt.Window)
        self.setWindowTitle("Finding Objects — log")
        self.resize(900, 520)
        self._log = log
        self._offset = 0
        lay = QVBoxLayout(self)
        self.path_label = QLabel(str(log.path))
        self.path_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        lay.addWidget(self.path_label)
        self.text = QPlainTextEdit()
        self.text.setReadOnly(True)
        self.text.setLineWrapMode(QPlainTextEdit.NoWrap)
        f = self.text.font()
        f.setFamily("Monospace")
        f.setStyleHint(f.StyleHint.TypeWriter)
        self.text.setFont(f)
        lay.addWidget(self.text)
        row = QHBoxLayout()
        self.chk_follow = QCheckBox("Follow")
        self.chk_follow.setChecked(True)
        b_reload = QPushButton("Reload")
        b_reload.clicked.connect(self.reload)
        b_folder = QPushButton("Open folder")
        b_folder.clicked.connect(self._open_folder)
        b_clear = QPushButton("Clear log")
        b_clear.clicked.connect(self._clear)
        for wdg in (self.chk_follow, b_reload, b_folder, b_clear):
            row.addWidget(wdg)
        row.addStretch(1)
        lay.addLayout(row)
        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self.poll)

    def showEvent(self, event):
        self.reload()
        self._timer.start()
        super().showEvent(event)

    def hideEvent(self, event):
        self._timer.stop()
        super().hideEvent(event)

    def reload(self):
        # Text and offset from one read: a stat() after read_tail() counted
        # lines appended in between as shown, and poll() never added them.
        text, self._offset = self._log.read_tail_and_size()
        self.text.setPlainText(text)
        self._scroll_end()

    def poll(self):
        try:
            size = self._log.path.stat().st_size
        except OSError:  # deleted: re-create and start over
            self._log.ensure()
            self.reload()
            return
        if size < self._offset:
            self.reload()
            return
        if size == self._offset:
            return
        try:
            with open(self._log.path, "rb") as fh:
                fh.seek(self._offset)
                new = fh.read()
        except OSError:
            return
        cut = new.rfind(b"\n") + 1  # only whole lines; the rest is read next time
        if cut <= 0:
            return
        self._offset += cut
        bar = self.text.verticalScrollBar()
        at_end = bar.value() >= bar.maximum() - 2
        self.text.appendPlainText(new[:cut].decode("utf-8", "replace").rstrip("\n"))
        if self.chk_follow.isChecked() or at_end:
            self._scroll_end()

    def _scroll_end(self):
        bar = self.text.verticalScrollBar()
        bar.setValue(bar.maximum())

    def _open_folder(self):
        self._log.ensure()
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self._log.path.parent)))

    def _clear(self):
        self._log.clear()
        self.reload()
