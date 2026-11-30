#!/usr/bin/env python3
"""Which bands do the Legacy Surveys DR10 rows have at random sky positions? (task "어", 2026-11-30; measurement only)

    python ls_band_coverage_sky.py draw --n 24 --seed 20261130 --min-abs-b 45 --out OUT/points.json
    python ls_band_coverage_sky.py collect --points OUT/points.json --work WORK            # only the desi_legacy collector, 3' cones
    python ls_band_coverage_sky.py tally --work WORK --points OUT/points.json --out OUT

``draw`` takes positions at random on the sphere with Dec in [-60, +30] deg and |b| > ``--min-abs-b``; ``collect`` runs ``Get_data/controller.py`` for the Legacy Surveys collector alone
(``V2_SKIP_COLLECTORS`` = every other collector); ``tally`` counts the rows by the optical bands with imaging (``flux_ivar > 0``; since the 2026-11-30 review an empty cell is no band, the first version counted it as present) (``z`` = a row of the DR10 Tractor catalogue that only the z band and
the WISE forced photometry cover) and writes ``coverage_by_point.csv`` and ``coverage_total.csv``.
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd

V2 = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(V2 / "benchmark"))
import run_info as RI  # noqa: E402


def gal_b(ra, dec):
    a, d = np.radians(192.85948), np.radians(27.12825)  # the north Galactic pole (J2000)
    ra, dec = np.radians(ra), np.radians(dec)
    return float(np.degrees(np.arcsin(np.sin(dec) * np.sin(d) + np.cos(dec) * np.cos(d) * np.cos(ra - a))))


def draw(n: int, seed: int, min_abs_b: float) -> list:
    rng = np.random.default_rng(seed)
    pts = []
    while len(pts) < n:
        ra = rng.uniform(0, 360)
        dec = float(np.degrees(np.arcsin(rng.uniform(np.sin(np.radians(-60)), np.sin(np.radians(30))))))
        if abs(gal_b(ra, dec)) > min_abs_b:
            pts.append((round(float(ra), 3), round(dec, 3)))
    return pts


def bands(row: pd.Series) -> str:
    """The optical bands the row has imaging in: flux_ivar > 0 (a band without imaging is flux = flux_ivar = nobs = 0).  An empty cell (NaN) is NOT a band (2026-11-30 review: the first
    version asked ``flux != 0`` and NaN != 0 is True, so a missing cell counted as "present")."""
    def has(b):
        iv, f = pd.to_numeric(row.get(f"flux_ivar_{b}"), errors="coerce"), pd.to_numeric(row.get(f"flux_{b}"), errors="coerce")
        return bool(np.isfinite(iv) and iv > 0 and np.isfinite(f))

    return "".join(b for b in "griz" if has(b)) or "none"


def bands_old_rule(row: pd.Series) -> str:
    """The rule of the first version (kept to show how many rows differ): NaN counted as present."""
    return "".join(b for b in "griz" if row.get(f"flux_{b}", 0) != 0) or "none"


def tally(work: Path, pts: list) -> pd.DataFrame:
    rows = []
    for i, (ra, dec) in enumerate(pts):
        f = glob.glob(str(work / f"p{i:02d}" / "desi_legacy_*.csv"))
        if not f:
            continue
        d = pd.read_csv(f[0], low_memory=False)
        b = d.apply(bands, axis=1) if len(d) else pd.Series(dtype=object)
        old = d.apply(bands_old_rule, axis=1) if len(d) else pd.Series(dtype=object)
        for k, v in b.value_counts().items():
            rows.append(dict(point=i, ra=ra, dec=dec, b=round(gal_b(ra, dec), 1), bands=k, ls_rows=int(v), rows_where_the_old_rule_differs=int(((b == k) & (old != b)).sum()), release=";".join(map(str, sorted(d.release.unique()))) if "release" in d else ""))
    return pd.DataFrame(rows)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["draw", "collect", "tally"])
    ap.add_argument("--n", type=int, default=24)
    ap.add_argument("--seed", type=int, default=20261130)
    ap.add_argument("--min-abs-b", type=float, default=45.0)
    ap.add_argument("--points", type=Path)
    ap.add_argument("--work", type=Path)
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    if a.cmd == "draw":
        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.write_text(json.dumps(draw(a.n, a.seed, a.min_abs_b)))
        return 0
    pts = json.loads(a.points.read_text())
    if a.cmd == "collect":
        sys.path.insert(0, str(V2 / "Get_data"))
        import controller as C

        env = dict(os.environ, V2_SKIP_COLLECTORS=",".join(n for n in C.COLLECTORS if n != "desi_legacy"))
        for i, (ra, dec) in enumerate(pts):
            out = a.work / f"p{i:02d}"
            if (out / "done").exists():
                continue
            r = subprocess.run([sys.executable, str(V2 / "Get_data" / "controller.py"), "--ra", str(ra), "--dec", str(dec), "--radius", "3", "--out-dir", str(out)], env=env, capture_output=True, text=True, timeout=900)
            out.mkdir(parents=True, exist_ok=True)
            (out / "done").write_text(str(r.returncode))
        return 0
    t0 = RI.start()
    a.out.mkdir(parents=True, exist_ok=True)
    t = tally(a.work, pts)
    t.to_csv(a.out / "coverage_by_point.csv", index=False)
    tot = t.groupby("bands").agg(ls_rows=("ls_rows", "sum"), old_rule_differs=("rows_where_the_old_rule_differs", "sum")).reset_index().sort_values("ls_rows", ascending=False)
    tot["share"] = (tot.ls_rows / tot.ls_rows.sum()).round(5)
    tot.to_csv(a.out / "coverage_total.csv", index=False)
    print(f"{t.point.nunique()} points, {int(t.ls_rows.sum())} Legacy Surveys rows\n{tot.to_string(index=False)}")
    RI.write_args(a, ("points", "work"), t0=t0)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
