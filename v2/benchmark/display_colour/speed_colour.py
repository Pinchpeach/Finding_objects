#!/usr/bin/env python3
"""M2 of PREREG_DISPLAY_2026-12-01.md: speed of the colour computation and of redrawing the sky map in colour mode (offline).

    python speed_colour.py --out DIR [--real-glob 'DIR/run_*/*/classified_objects.csv'] [--n-synth 252780] [--repeats 3]

(a) ``apparent_colours`` on a frame: the real frame (the ``classified_objects.csv`` files matching ``--real-glob``, only the photometry columns) and a seeded synthetic frame (star-like Legacy Surveys g r i z of
black bodies with random r magnitudes and errors); median of ``--repeats`` runs for ``eye``, ``enhanced`` and ``eye`` with the extinction option.  (b) ``SkyMap.grab()`` with 5,000 objects in view (offscreen):
class colours against eye and enhanced colours, median of 10.
"""

from __future__ import annotations

import argparse
import glob
import os
import statistics
import sys
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
V2 = HERE.parents[1]
sys.path.insert(0, str(V2 / "app"))
sys.path.insert(0, str(V2 / "benchmark"))
import object_colour as oc  # noqa: E402
import run_info as RI  # noqa: E402

SEED = 20261201


def synthetic_frame(n: int) -> pd.DataFrame:
    rng = np.random.default_rng(SEED)
    teff = np.exp(rng.uniform(np.log(3000.0), np.log(15000.0), n))
    lam = np.array([oc.PIVOT["ls"][b] for b in "griz"])
    f = oc.planck_flambda(lam / 10.0, teff) * lam[None, :] ** 2
    m = -2.5 * np.log10(f)
    m = m - m[:, [1]] + rng.uniform(17.0, 24.0, n)[:, None]
    err = np.clip(0.02 * 10 ** (0.4 * (m[:, [1]] - 19.0)), 0.01, 1.0) * np.ones((n, 4))
    d = {f"std_mag__ls_{b}": m[:, i] for i, b in enumerate("griz")}
    d.update({f"std_magerr__ls_{b}": err[:, i] for i, b in enumerate("griz")})
    d.update({f"mw_transmission_{b}": 0.9 for b in "griz"})
    return pd.DataFrame(d)


def real_frame(pattern: str) -> pd.DataFrame | None:
    files = sorted(glob.glob(pattern))
    if not files:
        return None
    keep = lambda c: c.startswith(("std_mag__", "std_magerr__", "std_mag_gaia", "phot_", "gaia_dr3__phot", "desi_legacy_surveys_dr10__maskbits", "desi_legacy_surveys_dr10__mw_transmission", "mw_transmission", "maskbits"))  # the prefixed LS transmissions too: without them "eye+extinction" timed the uncorrected path (merge review of 2.65.0)  # noqa: E731
    return pd.concat([pd.read_csv(f, low_memory=False, usecols=keep) for f in files], ignore_index=True)


def time_colours(df: pd.DataFrame, repeats: int, label: str) -> list[dict]:
    oc.apparent_colours(df.iloc[:1000])  # warm-up (imports, first allocations)
    rows = []
    for name, kw in (("eye", {}), ("enhanced", {"mode": "enhanced"}), ("eye+extinction", {"extinction_corrected": True})):
        ts = []
        for _ in range(repeats):
            t = time.perf_counter()
            r = oc.apparent_colours(df, **kw)
            ts.append(time.perf_counter() - t)
        rows.append(dict(frame=label, rows=len(df), mode=name, seconds_median=statistics.median(ts), seconds_min=min(ts), seconds_max=max(ts), with_colour=int(r.ok.sum())))
    return rows


def paint_times(n_view: int = 5000, repeats: int = 10) -> list[dict]:
    from PySide6.QtWidgets import QApplication

    import qt_widgets

    app = QApplication.instance() or QApplication([])
    rng = np.random.default_rng(SEED)
    df = pd.DataFrame({"ra": 10.0 + rng.uniform(-0.05, 0.05, n_view), "dec": rng.uniform(-0.05, 0.05, n_view), "designation": [f"o{i}" for i in range(n_view)],
                       "primary_class": rng.choice(["STAR", "GALAXY", "QSO", "UNKNOWN"], n_view, p=[0.4, 0.4, 0.05, 0.15]),
                       "subclass_code": rng.choice(["STAR:G:V", "STAR:M:V", "GALAXY:STAR_FORMING:?", "GALAXY:QUIESCENT:?", "QSO:RADIO_QUIET:?:?", ""], n_view)})
    v = qt_widgets.SkyView()
    v.resize(900, 900)
    v.show()
    v.map.set_frame(df)
    app.processEvents()
    phot = synthetic_frame(n_view)
    rows = []
    for name in ("class", "eye", "enhanced"):
        if name == "class":
            v.map.set_colours(None)
        else:
            res = oc.apparent_colours(phot, mode=name)
            v.map.set_colours(res.rgb, res.ok)
        v.map.grab()  # warm-up
        ts = []
        for _ in range(repeats):
            t = time.perf_counter()
            v.map.grab()
            ts.append(time.perf_counter() - t)
        rows.append(dict(colour_mode=name, objects_in_view=n_view, grab_seconds_median=statistics.median(ts), grab_seconds_max=max(ts)))
    v.close()
    return rows


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--real-glob", default="")
    ap.add_argument("--n-synth", type=int, default=252780)
    ap.add_argument("--repeats", type=int, default=3)
    a = ap.parse_args()
    t0 = RI.start()
    a.out.mkdir(parents=True, exist_ok=True)
    rows = time_colours(synthetic_frame(a.n_synth), a.repeats, "synthetic (seed %d)" % SEED)
    inputs = []
    if a.real_glob:
        real = real_frame(a.real_glob)
        if real is not None:
            rows += time_colours(real, a.repeats, "real: " + a.real_glob)
            inputs = [Path(p) for p in sorted(glob.glob(a.real_glob))[:1]]
    t = pd.DataFrame(rows)
    t.round(4).to_csv(a.out / "colour_seconds.csv", index=False)
    p = pd.DataFrame(paint_times())
    p.round(5).to_csv(a.out / "paint_seconds.csv", index=False)
    RI.write(a.out, inputs=inputs, t0=t0, note="PREREG_DISPLAY M2: apparent_colours time and SkyMap.grab() time", extra={"cpu_count": os.cpu_count()})
    print(t.round(3).to_string(index=False)); print(p.round(4).to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
