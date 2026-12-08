"""Compiled glyphs of the sky map (2.65.4): the same pixels as drawing every glyph, with the Python-side preparation done once per glyph kind.  Offline, offscreen Qt.
The pre-registered measurement (``benchmark/display_colour/PREREG_PAINT_CACHE_2026-12-01.md``) compares the RGBA bytes on bigger frames; these tests keep the identity in the suite."""

import os
import random
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


@pytest.fixture(autouse=True)
def _needs_pyside6():
    """Every test here draws with Qt.  Where PySide6 is not installed (a cloud container, the CLAUDE.md test command run without the app's dependencies) they are skipped one by one,
    as ``test_app.py`` does with ``pytest.importorskip`` in each test, instead of failing with ModuleNotFoundError and burying a real failure among nine known ones."""
    pytest.importorskip("PySide6")


def _qapp():
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


# every kind the glyph code distinguishes: the legend, the flags of each class, and a kind with fields the glyph does not read
def _kinds():
    import qt_icons as qi

    ks = [k for _, k in qi.LEGEND]
    ks += [dict(cls="STAR", code="STAR:CV", letter="B", lum="V"), dict(cls="STAR", code="STAR:C", letter="C", lum="AGB", binary=True),
           dict(cls="STAR", code="STAR:K:III", letter="K", lum="III", halo=True, binary=True), dict(cls="STAR", code="STAR:WD", binary=True),
           dict(cls="STAR", code="STAR:G:V", letter=None, lum=None), dict(cls="GALAXY", activity="STAR_FORMING", host=True),
           dict(cls="GALAXY", activity="AGN", dwarf=True), dict(cls="GALAXY", activity="AGN", host=True), dict(cls="GALAXY", profile="LATE_TYPE", host=True),
           dict(cls="GALAXY", profile="EARLY_TYPE", dwarf=True), dict(cls="QSO", radio="RADIO_LOUD", xray=True), dict(cls="QSO", xray=True), dict(cls="UNKNOWN"),
           dict(cls="UNKNOWN", code="x", unrelated="field")]
    return ks


def _image(size=420):
    from PySide6.QtGui import QColor, QImage, QPainter

    img = QImage(size, size, QImage.Format_ARGB32_Premultiplied)
    img.fill(QColor("white"))
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    return img, p


def _bytes(img) -> bytes:
    return bytes(img.constBits())


def test_the_key_covers_every_field_the_glyph_reads():
    """``glyph_key`` must contain everything ``draw`` reads from a kind, or a changed field would silently keep an old glyph.  A dict that records its ``get`` calls shows what is read."""
    import qt_icons as qi

    class Spy(dict):
        seen: set = set()

        def get(self, key, default=None):
            Spy.seen.add(key)
            return super().get(key, default)

    _qapp()
    img, p = _image(60)
    for k in _kinds():
        for kw in ({}, {"selected": True}, {"no_colour": True}):
            qi.draw(p, Spy(k), qi.QPointF(30.0, 30.0), 7.5, **kw)
    p.end()
    assert Spy.seen <= set(qi.GLYPH_FIELDS), sorted(Spy.seen - set(qi.GLYPH_FIELDS))


def test_the_fill_slots_do_not_depend_on_the_probe_colour():
    """The colours ``draw`` derives from a fill (the fill, alpha 70, alpha 170, darker(130)) are found by comparing with the recorded probe; a different probe must give the same program."""
    import qt_icons as qi
    from PySide6.QtGui import QColor

    _qapp()
    for k in _kinds():
        a = qi.compile_glyph(k, 7.5, qi.MODE_FILL, probe=QColor(3, 5, 7))
        b = qi.compile_glyph(k, 7.5, qi.MODE_FILL, probe=QColor(200, 100, 50))
        assert [(n, s) for n, _, _, s in a] == [(n, s) for n, _, _, s in b]
        for (n, _, x, s), (_, _, y, _) in zip(a, b):
            if s is None:
                assert x == y, (k, n)  # whatever is not the fill is the same recorded argument


@pytest.mark.parametrize("mode", ["class", "fill", "hollow"])
def test_compiled_glyphs_draw_the_same_pixels_as_draw(mode):
    """RGBA bytes of every glyph kind at random sub-pixel positions: ``draw`` against the compiled replay (antialiased, the painter of the map)."""
    import qt_icons as qi
    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QColor

    _qapp()
    rnd = random.Random(11)
    pts = [(rnd.uniform(15, 405), rnd.uniform(15, 405), rnd.choice(_kinds()), QColor(rnd.randrange(256), rnd.randrange(256), rnd.randrange(256))) for _ in range(500)]
    ia, pa = _image()
    ib, pb = _image()
    cache = {}
    for x, y, k, col in pts:
        fill, nc = (col, False) if mode == "fill" else (None, mode == "hollow")
        qi.draw(pa, k, QPointF(x, y), 7.5, selected=False, fill=fill, no_colour=nc)
        m = {"class": qi.MODE_CLASS, "fill": qi.MODE_FILL, "hollow": qi.MODE_HOLLOW}[mode]
        key = (qi.glyph_key(k), m)
        ops = cache.get(key) or cache.setdefault(key, qi.compile_glyph(k, 7.5, m))
        qi.draw_compiled(pb, ops, QPointF(x, y), fill)
    pa.end()
    pb.end()
    assert _bytes(ia) == _bytes(ib)
    assert len(cache) <= len(_kinds())  # one compiled glyph per kind and mode, not per object


def test_the_selection_ring_and_the_highlight_are_the_same_pixels():
    import qt_icons as qi
    from PySide6.QtCore import QPointF

    _qapp()
    ia, pa = _image(120)
    ib, pb = _image(120)
    k = dict(cls="GALAXY", activity="AGN", host=True)
    for x, y in ((40.3, 41.7), (80.9, 77.2)):
        qi.draw_highlight(pa, QPointF(x, y), 7.5)
        qi.draw(pa, k, QPointF(x, y), 7.5, selected=True)
        qi.draw_highlight_compiled(pb, QPointF(x, y), 7.5)
        qi.draw_compiled(pb, qi.compile_glyph(k, 7.5), QPointF(x, y))
        qi.draw_ring(pb, QPointF(x, y), 7.5)
    pa.end()
    pb.end()
    assert _bytes(ia) == _bytes(ib)


CODES = ["STAR:G:V", "STAR:M:V", "STAR:K:III", "STAR:WD", "STAR:C:AGB", "STAR:CV", "STAR:A:V", "GALAXY:STAR_FORMING:DISK", "GALAXY:AGN:?", "GALAXY:QUIESCENT:EARLY_TYPE",
         "GALAXY:GREEN_VALLEY:?", "QSO:RADIO_LOUD:?:X", "QSO:RADIO_QUIET:?:?", ""]
TAGS = ["", "", "binary candidate", "halo star", "dwarf galaxy"]


def _frame(n, seed):
    rnd = random.Random(seed)
    codes = [rnd.choice(CODES) for _ in range(n)]
    cls = ["UNKNOWN" if not c else c.split(":")[0] for c in codes]
    return pd.DataFrame({"ra": [10.0 + rnd.uniform(-0.05, 0.05) for _ in range(n)], "dec": [rnd.uniform(-0.05, 0.05) for _ in range(n)], "designation": [f"o{i}" for i in range(n)],
                         "primary_class": cls, "subclass_code": codes, "subclass_tags": [rnd.choice(TAGS) for _ in range(n)],
                         "n_components": [rnd.choice([0, 0, 2]) for _ in range(n)], "high_confidence": [rnd.random() < 0.2 for _ in range(n)]})


def _grab(m) -> bytes:
    from PySide6.QtGui import QImage

    img = m.grab().toImage().convertToFormat(QImage.Format_RGBA8888)  # kept alive while its memory is read (a temporary here was freed under constBits: a segfault)
    return bytes(img.constBits())


@pytest.mark.parametrize("n", [30, 600])  # 30: the objects carry labels; 600: they do not
def test_the_sky_map_grab_is_identical_with_and_without_the_glyph_cache(n):
    """The whole widget (cone, host ellipses, highlight, glyphs, selection, labels, scale bar), in the class colours, in apparent colours (10 % without a colour), zoomed and panned."""
    import qt_widgets

    _qapp()
    m = qt_widgets.SkyMap()
    m.resize(520, 520)
    m.set_frame(_frame(n, 5))
    m.set_area((10.0, 0.0, 3.0))
    rnd = np.random.default_rng(3)
    rgb = rnd.integers(0, 256, (n, 3), dtype=np.uint8)
    has = rnd.random(n) > 0.1
    states = [(None, None, 1.0, (0, 0), None), (rgb, has, 1.0, (0, 0), n // 2), (rgb, has, 3.0, (0.2, -0.1), 3), (None, None, 2.0, (-0.3, 0.2), 1)]
    try:
        for colours, ok, zoom, pan, sel in states:
            m.set_colours(colours, ok) if colours is not None else m.set_colours(None)
            m._zoom, m._pan = zoom, list(pan)
            m.set_selected(sel)
            m.GLYPH_CACHE = False
            direct = _grab(m)
            m.GLYPH_CACHE = True
            compiled = _grab(m)
            assert direct == compiled, (n, zoom, colours is not None)
            assert _grab(m) == compiled  # a second redraw from the compiled glyphs: the same
        assert 0 < m.compiled_glyph_count() <= 3 * len(CODES) * len(TAGS) * 2
        m.clear_glyph_cache()
        assert m.compiled_glyph_count() == 0
    finally:
        m.GLYPH_CACHE = False


def test_the_glyph_cache_is_on_by_default_because_the_measurement_adopted_it():
    import qt_widgets

    assert qt_widgets.SkyMap.GLYPH_CACHE is True  # PREREG_PAINT_CACHE: R1-R6 passed (results_container/paint_cache); the identity tests above compare it with drawing every glyph
