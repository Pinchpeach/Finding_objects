"""Vector glyphs for each kind of object, drawn with QPainter.

One glyph family per coarse class, varied by the sub-class:

* STAR    five-pointed star, filled with the blackbody colour of its
          spectral type (O blue ... M red; colours of Mitchell Charity's
          "What color are the stars?" table, D58 white point).  Giants
          (III) are drawn larger with a halo; white dwarfs are small white
          discs with a ring; carbon stars deep red; CVs get a burst.
* GALAXY  ellipse.  Early-type / quiescent: smooth warm ellipse.
          Star-forming / disc: blue ellipse with two spiral arms.
          AGN host: ellipse with a bright nucleus and short rays.
          Large galaxies (SGA host) additionally show their true D26
          ellipse on the map.
* QSO     diamond with four rays.  Radio-loud: two opposite jets.
          X-ray detected: small cross badge.
* UNKNOWN hollow grey circle.
"""

from __future__ import annotations
import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap, QPolygonF

# Representative stellar colours by spectral letter (sRGB, approximate
# blackbody colours at the dwarf-scale Teff of each class).
STAR_COLORS = {
    "O": "#9bb0ff",
    "B": "#aabfff",
    "A": "#cad7ff",
    "F": "#f8f7ff",
    "G": "#fff4ea",
    "K": "#ffd2a1",
    "M": "#ffb46c",
    "L": "#ff8a4c",
    "T": "#e0603a",
    "Y": "#b04020",
    "C": "#b3261e",
    "S": "#c45a2a",  # carbon and S-type (AGB) stars
    "YSO": "#f0a830",
    "WR": "#6a5acd",
    "PN": "#2e9e6a",
}  # Gaia ESP-ELS emission-line classes
GIANT_LUM = ("III", "II", "Ib", "Ia", "AGB")
OUTLINE = QColor("#3b3f45")
GAL_EARLY, GAL_DISK, GAL_AGN, GAL_UNK, GAL_GV = "#e8a85a", "#4f8fdc", "#d64f9a", "#8fa3c8", "#4caf50"
QSO_COLOR = "#7b3fb5"
UNKNOWN_COLOR = "#8a8f98"


def kind_of(row) -> dict:
    """Glyph parameters from a result row (dict / pandas Series)."""
    get = row.get if hasattr(row, "get") else (lambda k, d=None: d)
    cls = str(get("primary_class", "UNKNOWN") or "UNKNOWN")
    code = str(get("subclass_code", "") or "")
    parts = code.split(":")
    k = {"cls": cls, "code": code}
    tags = str(get("subclass_tags", "") or "").lower()
    k["binary"] = "binary" in tags
    k["halo"] = "halo star" in tags
    k["dwarf"] = "dwarf galaxy" in tags
    if cls == "STAR":
        k["letter"] = parts[1] if len(parts) > 1 and parts[1] not in ("", "?") else None
        k["lum"] = parts[2] if len(parts) > 2 and parts[2] not in ("", "?") else None
    elif cls == "GALAXY":
        k["activity"] = parts[1] if len(parts) > 1 and parts[1] != "?" else None
        k["profile"] = parts[2] if len(parts) > 2 and parts[2] != "?" else None
        try:
            k["host"] = int(float(get("n_components", 0) or 0)) > 0
        except (TypeError, ValueError):
            k["host"] = False
    elif cls == "QSO":
        k["radio"] = parts[1] if len(parts) > 1 else None
        k["xray"] = len(parts) > 3 and parts[3] == "X"
    return k


def _star_path(c: QPointF, r: float, points=5, inner=0.45) -> QPolygonF:
    poly = QPolygonF()
    for i in range(points * 2):
        rr = r if i % 2 == 0 else r * inner
        a = -math.pi / 2 + i * math.pi / points
        poly.append(QPointF(c.x() + rr * math.cos(a), c.y() + rr * math.sin(a)))
    return poly


NO_COLOUR = QColor("#8a8f98")  # outline of an object that has no apparent colour (colour mode, 2.65.0)


def draw(
    p: QPainter, k: dict, c: QPointF, size: float = 9.0, selected: bool = False, fill: QColor | None = None, no_colour: bool = False
) -> None:
    """Draw the glyph for kind ``k`` centred on ``c``; ``size`` is the radius in px.

    ``fill`` (colour mode, 2.65.0) replaces the fill of the glyph by the object's apparent colour; the shape and the
    outline, rays and arms that carry the class stay as they are.  ``no_colour`` draws the glyph hollow with a dashed
    grey outline (the object has no usable colour).  Both ``None`` / ``False`` draw exactly what was drawn before."""
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    cls = k.get("cls")
    if cls == "STAR":
        code = k.get("code", "")
        if code == "STAR:WD":
            p.setPen(QPen(QColor("#5b7bd5"), 1.2))
            p.setBrush(QColor("white"))
            p.drawEllipse(c, size * 0.45, size * 0.45)
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(c, size * 0.8, size * 0.8)
        else:
            col = QColor("#b3261e") if code == "STAR:C" else QColor(STAR_COLORS.get(k.get("letter") or "", "#d8d8d8"))
            if fill is not None:
                col = QColor(fill)
            r = size * (1.35 if k.get("lum") in GIANT_LUM else 1.0)
            if k.get("lum") in GIANT_LUM:
                halo = QColor(col)
                halo.setAlpha(70)
                p.setPen(Qt.NoPen)
                p.setBrush(halo)
                p.drawEllipse(c, r * 1.15, r * 1.15)
            if no_colour:
                p.setPen(QPen(NO_COLOUR, 1.1, Qt.DashLine))
                p.setBrush(Qt.NoBrush)
            else:
                p.setPen(QPen(OUTLINE, 1.0, Qt.DashLine if k.get("halo") else Qt.SolidLine))
                p.setBrush(col)
            p.drawPolygon(_star_path(c, r))
            if k.get("binary"):  # unresolved companion
                p.setPen(QPen(OUTLINE, 0.8))
                p.setBrush(col.darker(130))
                p.drawEllipse(QPointF(c.x() + r * 0.95, c.y() - r * 0.75), r * 0.32, r * 0.32)
            if code == "STAR:CV":
                p.setPen(QPen(QColor("#e0a000"), 1.2))
                for i in range(8):
                    a = i * math.pi / 4
                    p.drawLine(
                        QPointF(c.x() + r * 1.1 * math.cos(a), c.y() + r * 1.1 * math.sin(a)),
                        QPointF(c.x() + r * 1.5 * math.cos(a), c.y() + r * 1.5 * math.sin(a)),
                    )
    elif cls == "GALAXY":
        act, prof = k.get("activity"), k.get("profile")
        disk = act in ("STAR_FORMING", "STARBURST") or prof in ("DISK", "LATE_TYPE")
        early = act == "QUIESCENT" or prof == "EARLY_TYPE"
        col = QColor(
            GAL_AGN
            if act in ("AGN", "COMPOSITE")
            else GAL_GV if act == "GREEN_VALLEY" else GAL_DISK if disk else GAL_EARLY if early else GAL_UNK
        )
        p.translate(c)
        p.rotate(-30)
        sz = size * (0.7 if k.get("dwarf") else 1.0)
        rx, ry = sz * 1.25, sz * (0.55 if disk else 0.8)
        body = QColor(fill) if fill is not None else QColor(col)
        body.setAlpha(170)
        if no_colour:
            p.setPen(QPen(NO_COLOUR, 1.1, Qt.DashLine))
            p.setBrush(Qt.NoBrush)
        else:
            p.setPen(QPen(col.darker(150), 1.0))
            p.setBrush(body)
        p.drawEllipse(QPointF(0, 0), rx, ry)
        if disk:  # two spiral arms
            p.setPen(QPen(QColor("white"), 1.1))
            p.setBrush(Qt.NoBrush)
            path = QPainterPath()
            path.moveTo(0, 0)
            path.cubicTo(rx * 0.5, -ry * 0.9, rx * 0.95, -ry * 0.2, rx * 0.8, ry * 0.35)
            path.moveTo(0, 0)
            path.cubicTo(-rx * 0.5, ry * 0.9, -rx * 0.95, ry * 0.2, -rx * 0.8, -ry * 0.35)
            p.drawPath(path)
        core = QColor("white") if act == "AGN" else col.lighter(160)
        p.setPen(Qt.NoPen)
        p.setBrush(core)
        p.drawEllipse(QPointF(0, 0), size * 0.25, size * 0.25)
        if act == "AGN":
            p.setPen(QPen(QColor("white"), 1.0))
            for a in (0, 90, 180, 270):
                t = math.radians(a)
                p.drawLine(
                    QPointF(size * 0.3 * math.cos(t), size * 0.3 * math.sin(t)),
                    QPointF(size * 0.6 * math.cos(t), size * 0.6 * math.sin(t)),
                )
        if k.get("host"):  # large resolved galaxy: double outline
            p.setPen(QPen(col.darker(170), 1.2))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(QPointF(0, 0), rx * 1.25, ry * 1.25)
    elif cls == "QSO":
        col = QColor(QSO_COLOR)
        r = size * 0.85
        if k.get("radio") == "RADIO_LOUD":  # jets
            p.setPen(QPen(QColor("#c0392b"), 1.6))
            p.drawLine(QPointF(c.x() - r * 2.0, c.y() + r * 0.9), QPointF(c.x() + r * 2.0, c.y() - r * 0.9))
        p.setPen(QPen(col, 1.0))
        for a in (0, 90, 180, 270):
            t = math.radians(a + 45)
            p.drawLine(
                QPointF(c.x() + r * 0.7 * math.cos(t), c.y() + r * 0.7 * math.sin(t)),
                QPointF(c.x() + r * 1.45 * math.cos(t), c.y() + r * 1.45 * math.sin(t)),
            )
        diamond = QPolygonF(
            [QPointF(c.x(), c.y() - r), QPointF(c.x() + r, c.y()), QPointF(c.x(), c.y() + r), QPointF(c.x() - r, c.y())]
        )
        if no_colour:
            p.setPen(QPen(NO_COLOUR, 1.1, Qt.DashLine))
            p.setBrush(Qt.NoBrush)
        else:
            p.setPen(QPen(col.darker(140), 1.0))
            p.setBrush(QColor(fill) if fill is not None else col)
        p.drawPolygon(diamond)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("white"))
        p.drawEllipse(c, r * 0.28, r * 0.28)
        if k.get("xray"):
            p.setPen(QPen(QColor("#0b7a3b"), 1.6))
            bx, by = c.x() + r * 1.1, c.y() - r * 1.1
            p.drawLine(QPointF(bx - 3, by - 3), QPointF(bx + 3, by + 3))
            p.drawLine(QPointF(bx - 3, by + 3), QPointF(bx + 3, by - 3))
    else:
        col = QColor(UNKNOWN_COLOR)
        p.setPen(QPen(col, 1.2, Qt.DashLine if no_colour else Qt.SolidLine))
        p.setBrush(QColor(fill) if fill is not None and not no_colour else Qt.NoBrush)
        p.drawEllipse(c, size * 0.45, size * 0.45)
    if selected:
        _ring(p, c, size)
    p.restore()


def _ring(p: QPainter, c: QPointF, size: float) -> None:
    """The selection ring (black, 2 px), drawn in device coordinates.  Shared by ``draw`` and the compiled path so that both draw the same ring."""
    p.resetTransform()
    p.setPen(QPen(QColor("#111111"), 2))
    p.setBrush(Qt.NoBrush)
    p.drawEllipse(c, size * 1.9, size * 1.9)


HIGHLIGHT = QColor("#e0a800")  # gold: high-confidence objects (2.36.0)


def draw_highlight(p: QPainter, c: QPointF, size: float = 9.0) -> None:
    """Gold ring around a high-confidence object's glyph (drawn first, under it)."""
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QPen(HIGHLIGHT, max(1.6, size * 0.25)))
    p.setBrush(Qt.NoBrush)
    p.drawEllipse(c, size * 1.55, size * 1.55)
    p.restore()


# ---------------------------------------------------------------------------------------------------- compiled glyphs (2.65.4)
# ``draw`` spends about 70 % of its time on Python-side preparation (QColor / QPen objects, the star polygon by trigonometry, enum access) and about 25 % in the C++
# drawing (profile, 10,000 objects; ``LITERATURE_PAINT_CACHE_2026-12-01.md``).  The compiled path runs ``draw`` ONCE per glyph kind on a recording painter at the origin and
# replays the recorded calls under ``translate(position)``: the same painter, the same antialiasing and the same raster path as drawing directly, so the pixels are the
# same (a test compares the RGBA bytes).  The geometry therefore stays defined in ``draw`` alone.  A QPixmap sprite was NOT used: a pixmap blitted at an integer position
# cannot carry the sub-pixel position of an antialiased glyph (and ``QPixmapCache`` is main-thread only, string-keyed and shared by the whole application).
GLYPH_FIELDS = ("cls", "code", "letter", "lum", "halo", "binary", "activity", "profile", "dwarf", "host", "radio", "xray")  # what draw() reads from a kind (a test checks)


def glyph_key(k: dict) -> tuple:
    """Everything of a kind that changes the drawing (hashable)."""
    return tuple(k.get(f) for f in GLYPH_FIELDS)


MODE_CLASS, MODE_FILL, MODE_HOLLOW = 0, 1, 2  # class colours / the object's own fill colour / no usable colour (hollow, dashed)
_ORIGIN = QPointF(0.0, 0.0)
_PROBE = QColor(3, 5, 7)  # stands for the fill colour while a glyph is recorded; the colours draw() derives from a fill are the four of ``_variant``


def _variant(base: QColor, slot: int) -> QColor:
    """The colours ``draw`` derives from a fill colour: the fill itself (0), with alpha 70 (1: the halo of a giant), alpha 170 (2: the body of a galaxy), darker(130) (3: the companion of a binary)."""
    if slot == 0:
        return base
    if slot == 3:
        return base.darker(130)
    c = QColor(base)
    c.setAlpha(70 if slot == 1 else 170)
    return c


class _Recorder:
    """Stands in for the QPainter while ``draw`` runs once: keeps (method name, unbound QPainter method, arguments) of every call."""

    def __init__(self):
        self.ops = []

    def __getattr__(self, name):
        fn = getattr(QPainter, name)

        def record(*args):
            self.ops.append((name, fn, args))

        return record


def compile_glyph(k: dict, size: float, mode: int = MODE_CLASS, probe: QColor = _PROBE) -> tuple:
    """The calls ``draw(k, size)`` makes, at the origin, as ``((name, method, args, slot), ...)``; ``slot`` is None, or 0-3 for a brush that is the (derived) fill colour (mode ``MODE_FILL``)."""
    rec = _Recorder()
    if mode == MODE_FILL:
        draw(rec, k, _ORIGIN, size, fill=probe)
    elif mode == MODE_HOLLOW:
        draw(rec, k, _ORIGIN, size, no_colour=True)
    else:
        draw(rec, k, _ORIGIN, size)
    ops = rec.ops
    assert ops[0][0] == "save" and ops[-1][0] == "restore", "draw() no longer wraps its calls in save / restore"
    variants = [_variant(probe, s) for s in range(4)] if mode == MODE_FILL else []
    out = []
    for name, fn, args in ops[1:-1]:  # draw's own save / restore are replaced by the replay's
        if name == "setRenderHint":  # antialiasing is on in the painter the map gives (SkyMap sets it)
            continue
        slot = None
        if variants and name == "setBrush" and isinstance(args[0], QColor):
            slot = next((s for s, v in enumerate(variants) if args[0] == v), None)
        out.append((name, fn, args, slot))
    return tuple(out)


def draw_compiled(p: QPainter, ops: tuple, c: QPointF, fill: QColor | None = None) -> None:
    """Replay a compiled glyph centred on ``c`` (``fill``: the object's colour for ``MODE_FILL`` glyphs).  The painter must have Antialiasing on."""
    p.save()
    p.translate(c)
    for _name, fn, args, slot in ops:
        if slot is None:
            fn(p, *args)
        else:
            fn(p, _variant(fill, slot))
    p.restore()


def draw_ring(p: QPainter, c: QPointF, size: float) -> None:
    """The selection ring of an object drawn by ``draw_compiled`` (``draw`` draws it itself)."""
    p.save()
    _ring(p, c, size)
    p.restore()


_HL_PENS: dict = {}


def draw_highlight_compiled(p: QPainter, c: QPointF, size: float) -> None:
    """``draw_highlight`` with the pen made once per size (the painter has Antialiasing on)."""
    pen = _HL_PENS.get(size)
    if pen is None:
        pen = _HL_PENS[size] = QPen(HIGHLIGHT, max(1.6, size * 0.25))
    p.save()
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    p.drawEllipse(c, size * 1.55, size * 1.55)
    p.restore()


def icon(k: dict, px: int = 18) -> QIcon:
    pm = QPixmap(px, px)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    c = QPointF(px / 2, px / 2)
    if k.get("high"):
        draw_highlight(p, c, px * 0.28)
        draw(p, k, c, px * 0.22)
    else:
        draw(p, k, c, px * 0.36)
    p.end()
    return QIcon(pm)


# Legend entries: (label, kind)
LEGEND = [
    ("G/K dwarf", {"cls": "STAR", "code": "STAR:G:V", "letter": "G", "lum": "V"}),
    ("M dwarf", {"cls": "STAR", "code": "STAR:M:V", "letter": "M", "lum": "V"}),
    ("A/B star", {"cls": "STAR", "code": "STAR:A:V", "letter": "A", "lum": "V"}),
    ("Giant", {"cls": "STAR", "code": "STAR:K:III", "letter": "K", "lum": "III"}),
    ("Carbon star (C-rich AGB)", {"cls": "STAR", "code": "STAR:C:AGB", "letter": "C", "lum": "AGB"}),
    ("O-rich AGB star", {"cls": "STAR", "code": "STAR:M:AGB", "letter": "M", "lum": "AGB"}),
    ("White dwarf", {"cls": "STAR", "code": "STAR:WD"}),
    ("Star-forming galaxy", {"cls": "GALAXY", "activity": "STAR_FORMING"}),
    ("Quiescent galaxy", {"cls": "GALAXY", "activity": "QUIESCENT"}),
    ("AGN host", {"cls": "GALAXY", "activity": "AGN"}),
    ("Green-valley galaxy", {"cls": "GALAXY", "activity": "GREEN_VALLEY"}),
    ("Binary candidate", {"cls": "STAR", "code": "STAR:K:V", "letter": "K", "lum": "V", "binary": True}),
    ("Halo star (dashed)", {"cls": "STAR", "code": "STAR:G:VI", "letter": "G", "lum": "VI", "halo": True}),
    ("Galaxy", {"cls": "GALAXY"}),
    ("Quasar", {"cls": "QSO"}),
    ("Radio-loud QSO", {"cls": "QSO", "radio": "RADIO_LOUD"}),
    ("Unclassified", {"cls": "UNKNOWN"}),
]
