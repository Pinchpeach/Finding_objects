#!/usr/bin/env python3
"""Colour offsets of the r stand-in of ``V2_LS_BANDS=prior_zr`` (task "do"): median (r - b) of the objects of the CONTROL arm (bricks with r) that have Legacy Surveys r and band b detected.

    python stand_in_offsets.py --cones NAME=SCRATCH ... --arms NAME=arms.csv ... --out DIR

``b`` = z, i, g (the stand-in tries them in this order, the reddest first).  An object counts with its dereddened AB magnitudes (flux / MW transmission, ``22.5 - 2.5 log10``), b inside the window
that the r-less arm's QSO labels occupy (``WINDOW``: b in 20.5-23.0 for z and i, 21.0-23.5 for g), split into two groups by the Legacy Surveys type (PSF; extended = REX, EXP, DEV, SER).  No label is
read: the number is a property of the colours of objects whose r was observed, taken from the 240 calibration cones, before any label of a variant with it is measured.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
import dissect_ls_cones as D  # noqa: E402
import run_info as RI  # noqa: E402

LS = "desi_legacy_surveys_dr10__"
WINDOW = {"z": (20.5, 23.0), "i": (20.5, 23.0), "g": (21.0, 23.5)}
EXTENDED = ("REX", "EXP", "DEV", "SER")


def ab(d: pd.DataFrame, b: str) -> np.ndarray:
    f = pd.to_numeric(d.get(f"{LS}flux_{b}"), errors="coerce").to_numpy(float)
    t = pd.to_numeric(d.get(f"{LS}mw_transmission_{b}"), errors="coerce").to_numpy(float)
    t = np.where(np.isfinite(t) & (t > 0), t, 1.0)
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(f > 0, 22.5 - 2.5 * np.log10(f / t), np.nan)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cones", nargs="+", required=True)
    ap.add_argument("--arms", nargs="+", required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    t0 = RI.start()
    a.out.mkdir(parents=True, exist_ok=True)
    cones = dict(x.split("=", 1) for x in a.cones)
    arms = dict(x.split("=", 1) for x in a.arms)
    parts = []
    for task, root in cones.items():
        t = pd.read_csv(arms[task])
        for r in t[t.arm == "B_control"].itertuples():
            d = D.top_level(D.read_classified(Path(root) / "var" / "none" / r.region))
            typ = d.get(f"{LS}type", pd.Series("", index=d.index)).astype(str).str.strip().str.upper()
            x = pd.DataFrame(dict(task=task, group=np.where(typ.isin(EXTENDED), "extended", np.where(typ == "PSF", "PSF", "other")), r=ab(d, "r")))
            for b in "zig":
                x[b] = ab(d, b)
            parts.append(x)
    X = pd.concat(parts, ignore_index=True)
    rows = []
    for b, (lo, hi) in WINDOW.items():
        sel = X[X.r.notna() & X[b].between(lo, hi)]
        for grp, g in list(sel.groupby("group")) + [("all", sel)]:
            c = g.r - g[b]
            rows.append(dict(band=b, window=f"{lo}-{hi}", group=grp, n=len(c), median_r_minus_b=round(float(c.median()), 3), q25=round(float(c.quantile(0.25)), 3), q75=round(float(c.quantile(0.75)), 3)))
    T = pd.DataFrame(rows)
    T.to_csv(a.out / "stand_in_offsets.csv", index=False)
    print(T.to_string(index=False))
    RI.write_args(a, t0=t0)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
