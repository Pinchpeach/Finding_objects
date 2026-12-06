#!/usr/bin/env python3
"""PREREG_PAINT_CACHE_2026-12-01.md (+ ADDENDUM 1): the compiled glyph cache of the sky map against drawing every glyph.

    python paint_cache.py --out DIR [--pairs 15] [--dev]

PIX    RGBA SHA-256 of ``SkyMap.grab()`` with the cache off and on: 3 modes (class, eye, enhanced) x 3 sizes (200, 2,000, 10,000) x 3 view states x 3 seeds = 81 pairs.
SPEED  ``--pairs`` alternating (off, on) grabs per mode and size (200, 5,000, 10,000), the order of each pair swapped every time; the median of the ratio on / off.
COLD   the first grab after ``clear_glyph_cache()`` (compiling included) against a grab with the cache off, 200 and 10,000 objects, class mode.
PANZOOM 10,000 objects, class and eye: 4 zoom-ins x1.25, 20 pans of 80 px, 4 zoom-outs per sequence, 3 alternating repeats; the redraws with >= 2,000 objects in view decide.
MEM    the compiled glyphs held and the longest program.
COMPARABLE (``--comparable``) the speed on the frame of ``paint_redraw.py`` (the table of 2.65.1), a report outside the rules.
A      a QPixmap sprite blitted at the rounded position, against drawing directly (class mode, 2,000 glyphs): the share of differing pixels (reference only).
Container values (software rendering, NOT the user's PC); the ratio on / off is the figure to trust.  ``--dev``: small sizes, 2 pairs, prints only whether the hashes agree.
"""

from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import argparse
import hashlib
import random
import statistics
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
V2 = HERE.parents[1]
sys.path.insert(0, str(V2 / "app"))
sys.path.insert(0, str(V2 / "benchmark"))
sys.path.insert(0, str(HERE))
import run_info as RI  # noqa: E402

SEED = 20261201
MODES = ("class", "eye", "enhanced")
CODES = ["STAR:G:V", "STAR:M:V", "STAR:K:III", "STAR:WD", "STAR:C:AGB", "STAR:CV", "STAR:A:V", "GALAXY:STAR_FORMING:DISK", "GALAXY:AGN:?", "GALAXY:QUIESCENT:EARLY_TYPE",
         "GALAXY:GREEN_VALLEY:?", "QSO:RADIO_LOUD:?:X", "QSO:RADIO_QUIET:?:?", ""]
TAGS = ["", "", "binary candidate", "halo star", "dwarf galaxy"]
RULES = dict(r2_class=0.65, r2_colour=0.75, r3_small=1.05, r3_5k_class=0.75, r3_5k_eye=0.80, r4_small=1.25, r4_big=1.00, r5=0.75, r6=512, heavy_in_view=2000)


def make_frame(n: int, seed: int) -> pd.DataFrame:
    """Every glyph kind mixed (the codes and tags of the test), 20 % high-confidence, 15 % of the galaxies hosts."""
    rnd = random.Random(seed)
    codes = [rnd.choice(CODES) for _ in range(n)]
    return pd.DataFrame({"ra": [10.0 + rnd.uniform(-0.05, 0.05) for _ in range(n)], "dec": [rnd.uniform(-0.05, 0.05) for _ in range(n)], "designation": [f"o{i}" for i in range(n)],
                         "primary_class": ["UNKNOWN" if not c else c.split(":")[0] for c in codes], "subclass_code": codes, "subclass_tags": [rnd.choice(TAGS) for _ in range(n)],
                         "n_components": [rnd.choice([0, 0, 0, 0, 0, 0, 2]) for _ in range(n)], "high_confidence": [rnd.random() < 0.2 for _ in range(n)]})


def colours(mode: str, n: int, seed: int):
    """(rgb, has_colour) for ``eye`` / ``enhanced``: the app's colours of the synthetic photometry, with a seeded 10 % of the objects without a colour; (None, None) for ``class``."""
    if mode == "class":
        return None, None
    import object_colour as oc
    import speed_colour as sc

    res = oc.apparent_colours(sc.synthetic_frame(n), mode=mode)
    return res.rgb, np.random.default_rng(seed).random(n) > 0.10


def sha(m) -> str:
    from PySide6.QtGui import QImage

    img = m.grab().toImage().convertToFormat(QImage.Format_RGBA8888)  # kept alive while its memory is read
    return hashlib.sha256(bytes(img.constBits())).hexdigest()


def grab_s(m) -> float:
    t = time.perf_counter()
    m.grab()
    return time.perf_counter() - t


def in_view(m) -> int:
    ax, ay, shown = m._screen_all()
    return int((shown & (ax >= -20) & (ax <= m.width() + 20) & (ay >= -20) & (ay <= m.height() + 20)).sum())


def set_state(m, state: str) -> None:
    from PySide6.QtCore import QPointF

    m._zoom, m._pan = 1.0, [0.0, 0.0]
    if state == "x2":
        m.zoom_by(2.0, QPointF(300.0, 400.0))
    elif state == "x4pan":
        m.zoom_by(4.0, QPointF(450.0, 450.0))
        m._pan[0] += 80.0 / m._scale()[2]
    m.update()


def load(m, n: int, seed: int, mode: str, selected: int | None = None) -> None:
    m.set_frame(make_frame(n, seed))
    rgb, ok = colours(mode, n, seed)
    m.set_colours(rgb, ok) if rgb is not None else m.set_colours(None)
    m.set_selected(selected)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--pairs", type=int, default=15)
    ap.add_argument("--dev", action="store_true")
    ap.add_argument("--comparable", action="store_true", help="only the speed of the earlier redraw table (paint_redraw.frame: five glyph kinds), class and eye, 5,000 and 10,000 objects; a report outside the adoption rules")
    a = ap.parse_args()
    from PySide6.QtCore import QPointF
    from PySide6.QtWidgets import QApplication

    import qt_widgets

    t0 = RI.start()
    app = QApplication.instance() or QApplication([])
    m = qt_widgets.SkyMap()  # ONE map for the whole run (a second view in one process ended in a segmentation fault at exit)
    m.resize(900, 900)
    m.show()
    app.processEvents()
    if a.comparable:
        # the frame and the colours of paint_redraw.py (the table of 2.65.1: 5,000 / 10,000 objects, class 167-177 / 342-350 ms), so the numbers can be compared with it
        import object_colour as oc
        import paint_redraw
        import speed_colour as sc

        a.out.mkdir(parents=True, exist_ok=True)
        out = []
        for md in ("class", "eye"):
            for n in (5000, 10000):
                m.set_frame(paint_redraw.frame(n))
                if md == "eye":
                    res = oc.apparent_colours(sc.synthetic_frame(n), mode="eye")
                    m.set_colours(res.rgb, res.ok)
                else:
                    m.set_colours(None)
                m.GLYPH_CACHE = False
                grab_s(m)
                m.GLYPH_CACHE = True
                grab_s(m)
                for i in range(a.pairs):
                    t = {}
                    for flag in ((False, True) if i % 2 == 0 else (True, False)):
                        m.GLYPH_CACHE = flag
                        t[flag] = grab_s(m) * 1000
                    out.append(dict(mode=md, n=n, pair=i, off_ms=t[False], on_ms=t[True], ratio=t[True] / t[False]))
        m.GLYPH_CACHE = False
        d = pd.DataFrame(out)
        d.round(3).to_csv(a.out / "speed_pairs_paint_redraw_frame.csv", index=False)
        s = d.groupby(["mode", "n"]).agg(off_median_ms=("off_ms", "median"), on_median_ms=("on_ms", "median"), ratio_median=("ratio", "median")).reset_index()
        s.round(3).to_csv(a.out / "speed_summary_paint_redraw_frame.csv", index=False)
        print(s.to_string(index=False))
        RI.write(a.out, t0=t0, note="paint_cache --comparable: the frame of paint_redraw.py (the table of 2.65.1), glyph cache off against on, alternating; the work-session container", extra={"pairs": a.pairs})
        m.close()
        m.deleteLater()
        app.processEvents()
        return 0
    pix_sizes, speed_sizes, cold_sizes, pairs, seeds = ((60, 200), (60, 200), (60, 200), 2, (1,)) if a.dev else ((200, 2000, 10000), (200, 5000, 10000), (200, 10000), a.pairs, (1, 2, 3))
    a.out.mkdir(parents=True, exist_ok=True)
    rows = []

    def add(rule, population, statistic, value, line, verdict):
        rows.append(dict(rule=rule, population=population, statistic=statistic, value=round(float(value), 4) if value == value else np.nan, line=line, verdict=verdict))

    # ---------------------------------------------------------------- PIX
    pix = []
    for seed in seeds:
        for n in pix_sizes:
            for mode in MODES:
                load(m, n, seed, mode, selected=n // 2)
                for state in ("x1", "x2", "x4pan"):
                    set_state(m, state)
                    m.GLYPH_CACHE = False
                    h_off = sha(m)
                    m.GLYPH_CACHE = True
                    h_on = sha(m)
                    pix.append(dict(seed=seed, n=n, mode=mode, state=state, sha_off=h_off, sha_on=h_on, identical=h_off == h_on))
    m.GLYPH_CACHE = False
    pix = pd.DataFrame(pix)
    pix.to_csv(a.out / "pix.csv", index=False)
    n_same = int(pix.identical.sum())
    if a.dev:
        print(f"dev run: {len(pix)} hash pairs, identical {n_same}")
        RI.write(a.out, t0=t0, note="DEV run of paint_cache.py: hashes only")
        m.close()
        m.deleteLater()
        app.processEvents()
        return 0
    add("R1", "3 modes x 3 sizes x 3 view states x 3 seeds", "hash pairs identical / total", n_same, f"= {len(pix)} (all)", "pass" if n_same == len(pix) else "MISS")

    # ---------------------------------------------------------------- SPEED and COLD
    speed = []
    for mode in MODES:
        for n in speed_sizes:
            load(m, n, 1, mode)
            m.GLYPH_CACHE = False
            grab_s(m)
            m.GLYPH_CACHE = True
            grab_s(m)  # warm-up of both
            for i in range(pairs):
                order = (False, True) if i % 2 == 0 else (True, False)  # the order of the pair alternates
                t = {}
                for flag in order:
                    m.GLYPH_CACHE = flag
                    t[flag] = grab_s(m)
                speed.append(dict(mode=mode, n=n, pair=i, off_ms=t[False] * 1000, on_ms=t[True] * 1000, ratio=t[True] / t[False]))
    m.GLYPH_CACHE = False
    speed = pd.DataFrame(speed)
    speed.round(4).to_csv(a.out / "speed_pairs.csv", index=False)
    ss = speed.groupby(["mode", "n"]).agg(off_median_ms=("off_ms", "median"), off_p90_ms=("off_ms", lambda x: x.quantile(0.9)), off_max_ms=("off_ms", "max"), on_median_ms=("on_ms", "median"),
                                           on_p90_ms=("on_ms", lambda x: x.quantile(0.9)), on_max_ms=("on_ms", "max"), ratio_median=("ratio", "median")).reset_index()
    ss.round(3).to_csv(a.out / "speed_summary.csv", index=False)
    r = lambda mode, n: float(ss[(ss["mode"] == mode) & (ss.n == n)].ratio_median.iloc[0])  # noqa: E731
    big = {"class": RULES["r2_class"], "eye": RULES["r2_colour"], "enhanced": RULES["r2_colour"]}
    ok2 = all(r(md, 10000) <= big[md] for md in MODES)
    for md in MODES:
        add("R2", f"10,000 objects, {md}", "ratio on / off (median of pairs)", r(md, 10000), f"<= {big[md]}", "pass" if r(md, 10000) <= big[md] else "MISS")
    ok3 = all(r(md, 200) <= RULES["r3_small"] for md in MODES) and r("class", 5000) <= RULES["r3_5k_class"] and r("eye", 5000) <= RULES["r3_5k_eye"]
    for md in MODES:
        add("R3", f"200 objects, {md}", "ratio on / off", r(md, 200), f"<= {RULES['r3_small']}", "pass" if r(md, 200) <= RULES["r3_small"] else "MISS")
    add("R3", "5,000 objects, class", "ratio on / off", r("class", 5000), f"<= {RULES['r3_5k_class']}", "pass" if r("class", 5000) <= RULES["r3_5k_class"] else "MISS")
    add("R3", "5,000 objects, eye", "ratio on / off", r("eye", 5000), f"<= {RULES['r3_5k_eye']}", "pass" if r("eye", 5000) <= RULES["r3_5k_eye"] else "MISS")
    for md in MODES:
        for n in speed_sizes:
            x = ss[(ss["mode"] == md) & (ss.n == n)].iloc[0]
            add("report", f"{n:,} objects, {md}", "median ms off / on", x.on_median_ms, f"off {x.off_median_ms:.1f} ms; p90 off {x.off_p90_ms:.1f} on {x.on_p90_ms:.1f}", "report")
    cold = []
    for n in cold_sizes:
        load(m, n, 1, "class")
        m.GLYPH_CACHE = False
        grab_s(m)
        for i in range(pairs):
            m.GLYPH_CACHE = False
            off = grab_s(m)
            m.GLYPH_CACHE = True
            m.clear_glyph_cache()
            on = grab_s(m)  # compiling included
            cold.append(dict(n=n, pair=i, off_ms=off * 1000, cold_on_ms=on * 1000, ratio=on / off))
    m.GLYPH_CACHE = False
    cold = pd.DataFrame(cold)
    cold.round(4).to_csv(a.out / "cold_pairs.csv", index=False)
    cr = {n: float(cold[cold.n == n].ratio.median()) for n in cold_sizes}
    ok4 = cr[200] <= RULES["r4_small"] and cr[10000] <= RULES["r4_big"]
    add("R4", "first grab after clearing the cache, 200 objects, class", "ratio on / off", cr[200], f"<= {RULES['r4_small']}", "pass" if cr[200] <= RULES["r4_small"] else "MISS")
    add("R4", "first grab after clearing the cache, 10,000 objects, class", "ratio on / off", cr[10000], f"<= {RULES['r4_big']}", "pass" if cr[10000] <= RULES["r4_big"] else "MISS")

    # ---------------------------------------------------------------- PANZOOM (ADDENDUM 1)
    pz = []
    for mode in ("class", "eye"):
        load(m, 10000, 1, mode)
        for rep in range(3):
            for flag in ((False, True) if rep % 2 == 0 else (True, False)):
                m.GLYPH_CACHE = flag
                m._zoom, m._pan = 1.0, [0.0, 0.0]
                steps = [("zoom_in", None)] * 4 + [("pan", +1)] * 10 + [("pan", -1)] * 10 + [("zoom_out", None)] * 4
                for k, (kind, arg) in enumerate(steps):
                    if kind == "zoom_in":
                        m.zoom_by(1.25, QPointF(450.0, 450.0))
                    elif kind == "zoom_out":
                        m.zoom_by(1 / 1.25, QPointF(450.0, 450.0))
                    else:
                        m._pan[0] += arg * 80.0 / m._scale()[2]
                    nv = in_view(m)
                    pz.append(dict(mode=mode, rep=rep, cache=flag, step=k, kind=kind, in_view=nv, ms=grab_s(m) * 1000))
    m.GLYPH_CACHE = False
    pz = pd.DataFrame(pz)
    pz.round(3).to_csv(a.out / "panzoom.csv", index=False)
    ok5 = True
    for md in ("class", "eye"):
        d = pz[(pz["mode"] == md)]
        for label, sel in (("redraws with >= 2,000 objects in view", d.in_view >= RULES["heavy_in_view"]), ("all redraws", d.in_view >= 0)):
            off, on = d[sel & ~d.cache].ms, d[sel & d.cache].ms
            ratio = on.median() / off.median() if len(off) and len(on) else np.nan
            decisive = label.startswith("redraws")
            if decisive:
                ok5 &= bool(ratio <= RULES["r5"])
            add("R5" if decisive else "report", f"{md}: {label} (n off {len(off)}, on {len(on)})", "ratio of median redraw time on / off", ratio, f"<= {RULES['r5']}" if decisive else f"(report; p90 off {off.quantile(0.9):.0f} on {on.quantile(0.9):.0f} ms)", ("pass" if ratio <= RULES["r5"] else "MISS") if decisive else "report")

    # ---------------------------------------------------------------- MEM
    load(m, 10000, 1, "eye")
    m.GLYPH_CACHE = True
    m.grab()
    load_modes = m.compiled_glyph_count()
    for md in ("class", "eye"):
        load(m, 10000, 1, md)
        m.GLYPH_CACHE = True
        m.grab()
    import qt_icons as qi

    longest = max(len(qi.compile_glyph(k, 7.5, mode)) for k in m._gkinds for mode in (0, 1, 2))
    m.GLYPH_CACHE = False
    n_kinds = len(m._gkinds)
    ok6 = 3 * n_kinds <= RULES["r6"]
    add("R6", "10,000 objects, 14 kinds x 3 modes at most", "compiled glyphs held (eye mode) / kinds in the frame / longest program", load_modes, f"<= {RULES['r6']}; kinds {n_kinds}; longest {longest} calls", "pass" if load_modes <= RULES["r6"] else "MISS")

    # ---------------------------------------------------------------- A: a QPixmap sprite at the rounded position (reference only)
    from PySide6.QtGui import QColor, QImage, QPainter, QPixmap

    import qt_icons as qi

    rnd = random.Random(SEED)
    kinds = [qi.kind_of(r) for r in make_frame(2000, 1).to_dict("records")]
    pts = [(rnd.uniform(30, 870), rnd.uniform(30, 870)) for _ in kinds]

    def canvas():
        img = QImage(900, 900, QImage.Format_ARGB32_Premultiplied)
        img.fill(QColor("white"))
        p = QPainter(img)
        p.setRenderHint(QPainter.Antialiasing)
        return img, p

    ia, pa = canvas()
    for k, (x, y) in zip(kinds, pts):
        qi.draw(pa, k, QPointF(x, y), 7.5)
    pa.end()
    ib, pb = canvas()
    sprites = {}
    half = 24
    for k, (x, y) in zip(kinds, pts):
        key = qi.glyph_key(k)
        sp = sprites.get(key)
        if sp is None:
            sp = QPixmap(2 * half, 2 * half)
            sp.fill(QColor(0, 0, 0, 0))
            ps = QPainter(sp)
            ps.setRenderHint(QPainter.Antialiasing)
            qi.draw(ps, k, QPointF(half, half), 7.5)
            ps.end()
            sprites[key] = sp
        pb.drawPixmap(int(round(x)) - half, int(round(y)) - half, sp)
    pb.end()
    A = np.frombuffer(bytes(ia.constBits()), np.uint8).reshape(-1, 4)
    B = np.frombuffer(bytes(ib.constBits()), np.uint8).reshape(-1, 4)
    ink = (A != 255).any(axis=1) | (B != 255).any(axis=1)  # a pixel that is not background in either image
    differ = (A != B).any(axis=1)
    share = float(differ[ink].mean()) if ink.any() else float("nan")
    add("A", "QPixmap sprite at the rounded position, class mode, 2,000 glyphs", "share of non-background pixels that differ", share, "reference only (identity required: R1)", "differs" if differ.any() else "identical")

    adopt = bool(n_same == len(pix) and ok2 and ok3 and ok4 and ok5 and ok6)
    add("adoption", "", "R1 and R2 and R3 and R4 and R5 and R6", float(adopt), "all pass", "ADOPT" if adopt else "DO NOT ADOPT")
    pd.DataFrame(rows).to_csv(a.out / "summary.csv", index=False)
    RI.write(a.out, t0=t0, note="PREREG_PAINT_CACHE: compiled glyph cache against direct drawing: RGBA SHA-256 identity, alternating timings; the work-session container, not the user's PC",
             extra={"pairs": pairs, "statistics": statistics.__name__, "rules": RULES})
    print(pd.DataFrame(rows).to_string(index=False))
    m.close()
    m.deleteLater()
    app.processEvents()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
