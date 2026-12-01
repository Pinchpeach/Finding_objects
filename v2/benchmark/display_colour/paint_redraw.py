#!/usr/bin/env python3
"""Redraw time of the sky map in ABSOLUTE milliseconds, class colours against apparent colours (decision 5 of the review session, 2026-12-01).

    python paint_redraw.py --out DIR [--sizes 5000 10000] [--repeats 15]

``SkyMap.grab()`` on an offscreen widget (900 x 900, software rendering of the container) with N objects in view: 5,000 (the M2 table) and 10,000 (about the size of one deep COSMOS field,
252,823 objects / 26 fields = 9,724).  Per mode (``class``, ``eye``): median, p90 and maximum of ``--repeats`` redraws after one warm-up, and the same with a mode change included
(``set_colours`` then the first redraw).  The rule of the review session: a redraw under 100 ms is left as it is (the perceptual limit of 0.1 s, Nielsen 1993, Usability
Engineering, ch. 5); above it, the per-object QColor is computed once when the mode changes.  Measured in the work-session container (NOT the user's PC).
"""

from __future__ import annotations

import argparse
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


def frame(n: int) -> pd.DataFrame:
    rng = np.random.default_rng(SEED)
    return pd.DataFrame({"ra": 10.0 + rng.uniform(-0.05, 0.05, n), "dec": rng.uniform(-0.05, 0.05, n), "designation": [f"o{i}" for i in range(n)],
                         "primary_class": rng.choice(["STAR", "GALAXY", "QSO", "UNKNOWN"], n, p=[0.4, 0.4, 0.05, 0.15]),
                         "subclass_code": rng.choice(["STAR:G:V", "STAR:M:V", "GALAXY:STAR_FORMING:?", "GALAXY:QUIESCENT:?", "QSO:RADIO_QUIET:?:?", ""], n)})


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--sizes", type=int, nargs="+", default=[5000, 10000])
    ap.add_argument("--repeats", type=int, default=15)
    a = ap.parse_args()
    from PySide6.QtWidgets import QApplication

    import object_colour as oc
    import qt_widgets
    import speed_colour as sc

    t0 = RI.start()
    app = QApplication.instance() or QApplication([])
    rows = []
    v = qt_widgets.SkyView()  # ONE view for all sizes: a second SkyView in the same process ended in a segmentation fault at exit
    v.resize(900, 900)
    v.show()
    for n in a.sizes:
        v.map.set_colours(None)
        v.map.set_frame(frame(n))
        app.processEvents()
        res = oc.apparent_colours(sc.synthetic_frame(n), mode="eye")
        for mode in ("class", "eye"):
            ts, change = [], []
            for rep in range(a.repeats + 1):
                t = time.perf_counter()
                v.map.set_colours(None) if mode == "class" else v.map.set_colours(res.rgb, res.ok)  # the mode change ...
                v.map.grab()  # ... and the first redraw after it
                change.append(time.perf_counter() - t)
            v.map.grab()
            for _ in range(a.repeats):
                t = time.perf_counter()
                v.map.grab()
                ts.append(time.perf_counter() - t)
            q = lambda x, p: float(np.percentile(x, p)) * 1000.0  # noqa: E731
            rows.append(dict(objects_in_view=n, mode=mode, redraw_median_ms=round(q(ts, 50), 1), redraw_p90_ms=round(q(ts, 90), 1), redraw_max_ms=round(max(ts) * 1000.0, 1),
                             mode_change_plus_redraw_median_ms=round(q(change[1:], 50), 1)))
    v.close()
    v.deleteLater()  # destroy the widget before the application: a run ended in a segmentation fault at exit once (not in the numbers, after run_info)
    app.processEvents()
    t = pd.DataFrame(rows)
    a.out.mkdir(parents=True, exist_ok=True)
    t.to_csv(a.out / "redraw_ms.csv", index=False)
    print(t.to_string(index=False))
    RI.write(a.out, t0=t0, note="decision 5 of the review session: absolute redraw time of the sky map, class against apparent colours; the work-session container, not the user's PC",
             extra={"repeats": a.repeats, "statistics": statistics.__name__})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
