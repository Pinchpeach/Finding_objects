#!/usr/bin/env python3
"""Which bands do the Legacy Surveys DR10 rows have at random sky positions? (task "어", 2026-11-30; measurement only)

    python ls_band_coverage_sky.py draw --n 24 --seed 20261130 --min-abs-b 45 --out OUT/points.json
    python ls_band_coverage_sky.py collect --points OUT/points.json --work WORK            # only the desi_legacy collector, 3' cones
    python ls_band_coverage_sky.py tally --work WORK --points OUT/points.json --out OUT

``draw`` takes positions at random on the sphere with Dec in [-60, +30] deg and |b| > ``--min-abs-b``; ``collect`` runs ``Get_data/controller.py`` for the Legacy Surveys collector alone
(``V2_SKIP_COLLECTORS`` = every other collector); ``tally`` counts the rows by the optical bands with a non-zero flux (``z`` = a row of the DR10 Tractor catalogue that only the z band and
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
    """The optical bands of one Legacy Surveys row: a flux that is not zero.  A missing flux (NaN, an empty cell) is NOT a detection, as in ``dissect_ls_cones.ls_bands`` (2.62.16
    review: ``NaN != 0`` is true, so a z-only row with empty g / r cells would have been tallied as ``grz``)."""
    def has(b):
        v = pd.to_numeric(pd.Series([row.get(f"flux_{b}", 0)]), errors="coerce").iloc[0]
        return pd.notna(v) and v != 0
    return "".join(b for b in "griz" if has(b)) or "none"


def ls_status(out: Path) -> str | None:
    """The status ``Get_data/controller.py`` recorded for the Legacy Surveys collector in ``collection_summary_*.csv`` (``ok``, ``empty``, ``outside_footprint``, ``error``,
    ``timeout``), or ``None`` without a summary: the controller returns 0 also when a collector failed."""
    for f in sorted(out.glob("collection_summary_*.csv")):
        t = pd.read_csv(f)
        row = t[t.collector.astype(str) == "desi_legacy"]
        if len(row):
            return str(row.status.iloc[0])
    return None


def tally(work: Path, pts: list) -> pd.DataFrame:
    rows = []
    for i, (ra, dec) in enumerate(pts):
        f = glob.glob(str(work / f"p{i:02d}" / "desi_legacy_*.csv"))
        if not f:
            # a point is never dropped silently: collected without rows (empty, outside the footprint) or not collected (failed: retry ``collect``) is written as such
            done = (work / f"p{i:02d}" / "done").exists()
            rows.append(dict(point=i, ra=ra, dec=dec, b=round(gal_b(ra, dec), 1), bands="no LS row" if done else "not collected", ls_rows=0, release=""))
            continue
        d = pd.read_csv(f[0], low_memory=False)
        if not len(d):  # a successful query without sources: the collector still writes a header-only file (Codex review of 2.62.16); the point is in the sample with 0 rows
            rows.append(dict(point=i, ra=ra, dec=dec, b=round(gal_b(ra, dec), 1), bands="no LS row", ls_rows=0, release=""))
            continue
        b = d.apply(bands, axis=1)
        for k, v in b.value_counts().items():
            rows.append(dict(point=i, ra=ra, dec=dec, b=round(gal_b(ra, dec), 1), bands=k, ls_rows=int(v), release=";".join(map(str, sorted(d.release.unique()))) if "release" in d else ""))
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
            status = ls_status(out)
            if r.returncode == 0 and status in ("ok", "empty", "outside_footprint"):
                (out / "done").write_text(status)
            else:  # a failed or timed-out Legacy Surveys request is left retryable, not counted as a point without rows (Codex review of 2.62.16)
                print(f"point {i}: Legacy Surveys {status or 'no summary'} (exit {r.returncode}); not marked done", file=sys.stderr)
        return 0
    t0 = RI.start()
    a.out.mkdir(parents=True, exist_ok=True)
    t = tally(a.work, pts)
    t.to_csv(a.out / "coverage_by_point.csv", index=False)
    tot = t.groupby("bands").ls_rows.sum().rename("ls_rows").reset_index().sort_values("ls_rows", ascending=False)
    tot["share"] = (tot.ls_rows / tot.ls_rows.sum()).round(5)
    tot.to_csv(a.out / "coverage_total.csv", index=False)
    print(f"{t.point.nunique()} points, {int(t.ls_rows.sum())} Legacy Surveys rows\n{tot.to_string(index=False)}")
    RI.write_args(a, ("points", "work"), t0=t0)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
