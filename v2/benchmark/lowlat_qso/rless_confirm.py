#!/usr/bin/env python3
"""Independent check of the candidate ``V2_LS_BANDS=knn_imaged,prior_z_qso`` on spectroscopic truth in Legacy Surveys DR10 bricks without r (task "터", 2026-11-30).

    python rless_confirm.py select  --bricks BRICKS_SLIM.csv.gz --tiles ../../Get_data/desi_dr1_tiles.csv.gz --out rless_confirm/        # arms, no data collected
    python rless_confirm.py collect --arms rless_confirm/arms.csv --scratch SCR [--jobs 3]       # blind pipeline cones + spectroscopy-only cones
    python rless_confirm.py truth   --arms ... --scratch SCR --out OUT                             # truth table from the spectroscopy cones
    python rless_confirm.py classify / score  (see ``PREREG_RLESS_CONFIRM_2026-11-30.md``)

Everything the rule says is in ``PREREG_RLESS_CONFIRM_2026-11-30.md`` (written and committed before ``collect`` was run).  ``select`` reads only the brick table and the DESI DR1 tile list:
no catalogue, no spectrum, no classification.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
V2 = HERE.parents[1]
sys.path.insert(0, str(V2 / "benchmark"))
import run_info as RI  # noqa: E402

TILE_RADIUS_DEG = 1.6  # DESI DR1 tile radius used for the arms: 1.7 deg holds every object (Get_data/footprint.py); 1.6 deg keeps the brick centre well inside
MIN_ABSB = 20.0
CONE_RADIUS_ARCMIN = 4.0  # the brick is 15' wide: a 4' cone around its centre lies inside it
CONTROL_MIN_SEP_DEG = 0.3  # a control brick is not a neighbour of an r-less brick
CONTROL_MAX_ZERO_FRAC_R = 0.05


def galactic_absb(ra, dec):
    r, d = np.radians(ra), np.radians(dec)
    x, y, z = np.cos(d) * np.cos(r), np.cos(d) * np.sin(r), np.sin(d)
    return np.abs(np.degrees(np.arcsin(-0.8676661490 * x - 0.1980763734 * y + 0.4559837762 * z)))


def sep_deg(ra1, dec1, ra2, dec2):
    a1, d1, a2, d2 = map(np.radians, (ra1, dec1, ra2, dec2))
    c = np.sin(d1) * np.sin(d2) + np.cos(d1) * np.cos(d2) * np.cos(a1 - a2)
    return np.degrees(np.arccos(np.clip(c, -1, 1)))


def min_tile_sep(ra, dec, tiles):
    out = np.empty(len(ra))
    tra, tde = np.radians(tiles.ra.values), np.radians(tiles.dec.values)
    a, d = np.radians(np.asarray(ra, float)), np.radians(np.asarray(dec, float))
    for k in range(0, len(a), 500):
        c = np.sin(d[k : k + 500, None]) * np.sin(tde[None, :]) + np.cos(d[k : k + 500, None]) * np.cos(tde[None, :]) * np.cos(a[k : k + 500, None] - tra[None, :])
        out[k : k + 500] = np.degrees(np.arccos(np.clip(c.max(axis=1), -1, 1)))
    return out


def select(a) -> int:
    t0 = RI.start()
    b = pd.read_csv(a.bricks)
    tiles = pd.read_csv(a.tiles)
    b = b[b.survey_primary.astype(bool)].copy()
    b["absb"] = galactic_absb(b.ra.values, b.dec.values)
    b = b[b.absb > MIN_ABSB].copy()
    b["pattern"] = ["".join(c for c, n in zip("griz", row) if n > 0) for row in zip(b.nexp_g, b.nexp_r, b.nexp_i, b.nexp_z)]
    b["tile_sep"] = min_tile_sep(b.ra.values, b.dec.values, tiles)
    b = b[b.tile_sep < TILE_RADIUS_DEG]
    arm_a = b[(b.nexp_r == 0) & (b.nexp_z > 0)].sort_values("brickname").copy()
    pool = b[(b.nexp_g > 0) & (b.nexp_r > 0) & (b.nexp_i > 0) & (b.nexp_z > 0) & (b.zero_frac_r < CONTROL_MAX_ZERO_FRAC_R)].copy()
    used, rows = set(), []
    for _, r in arm_a.iterrows():  # nearest unused control brick that is not a neighbour of any r-less brick (greedy, in brick-name order: no random numbers)
        s = sep_deg(r.ra, r.dec, pool.ra.values, pool.dec.values)
        far = np.array([sep_deg(p.ra, p.dec, arm_a.ra.values, arm_a.dec.values).min() >= CONTROL_MIN_SEP_DEG for p in pool.itertuples()]) if "far" not in locals() else far
        ok = far & ~pool.brickname.isin(used).values
        j = np.where(ok)[0][np.argmin(s[ok])]
        c = pool.iloc[j]
        used.add(c.brickname)
        rows.append(dict(arm="B_control", brickname=c.brickname, ra=c.ra, dec=c.dec, pattern=c.pattern, absb=round(c.absb, 2), tile_sep=round(c.tile_sep, 3), matched_to=r.brickname, matched_sep_deg=round(float(s[j]), 3)))
    A = pd.DataFrame(dict(arm="A_rless", brickname=arm_a.brickname, ra=arm_a.ra, dec=arm_a.dec, pattern=arm_a.pattern, absb=arm_a.absb.round(2), tile_sep=arm_a.tile_sep.round(3), matched_to="", matched_sep_deg=np.nan))
    out = pd.concat([A, pd.DataFrame(rows)], ignore_index=True)
    out["region"] = [("rA_" if x == "A_rless" else "rB_") + n for x, n in zip(out.arm, out.brickname)]
    a.out.mkdir(parents=True, exist_ok=True)
    out.to_csv(a.out / "arms.csv", index=False)
    print(out.groupby(["arm", "pattern"]).size().to_string())
    print(f"arms: A {len(A)} bricks, B {len(rows)} bricks -> {a.out / 'arms.csv'}")
    RI.write_args(a, ("bricks", "tiles"), t0=t0)
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("select")
    s.add_argument("--bricks", type=Path, required=True)
    s.add_argument("--tiles", type=Path, required=True)
    s.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    return {"select": select}[a.cmd](a)


if __name__ == "__main__":
    raise SystemExit(main())
