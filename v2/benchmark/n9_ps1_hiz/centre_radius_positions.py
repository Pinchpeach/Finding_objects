#!/usr/bin/env python3
"""Positions-only check behind the cone-centre exclusion radius of ``n9_measure.py`` (``OPERATIONAL_DEFINITIONS_N9.md`` section 3, item 4).

Reads ONLY the ``ra`` and ``dec`` columns of the raw PS1 table of every ``lowlat_cal`` cone (no magnitude, error, flag or truth) and the cone list, and prints to stdout:
the histogram of the distance from the cone centre to its nearest PS1 row, the number of PS1 rows within 0.5 / 1 / 2 arcsec of the centres, and the number of rows in the 1-2 arcsec
ring against what a uniform spread of each cone's rows would put there (expected = rows x ring area / cone area; a rough yardstick, clustering and close pairs are not separated).
No file is written (so the tool needs no ``run_info``); the output of the run that chose the radius is kept in ``results/tool_*/centre_radius_positions.txt``.

    python centre_radius_positions.py --raw-root DIR --fields ../lowlat_qso/fields_lowlat.csv [--radius-arcmin 3]
"""

from __future__ import annotations

import argparse
import glob
from pathlib import Path

import numpy as np
import pandas as pd

BINS = [0, 0.1, 0.5, 1, 2, 3, 10, 1e9]
LABELS = ["<0.1", "0.1-0.5", "0.5-1", "1-2", "2-3", "3-10", ">10"]


def separations_arcsec(ra: pd.Series, dec: pd.Series, ra0: float, dec0: float) -> np.ndarray:
    """Flat-sky distance (arcsec) of each row from (ra0, dec0): the right-ascension offset is wrapped to +-180 deg and scaled by cos(dec0)."""
    dx = ((ra.to_numpy(float) - ra0 + 180.0) % 360.0 - 180.0) * np.cos(np.radians(dec0))
    dy = dec.to_numpy(float) - dec0
    return np.hypot(dx, dy) * 3600.0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--raw-root", required=True)
    ap.add_argument("--fields", required=True)
    ap.add_argument("--radius-arcmin", type=float, default=3.0)
    a = ap.parse_args()
    fields = pd.read_csv(a.fields).set_index("name")
    nearest, n05, n1, n2, rows, ring, missing = [], [], [], [], [], 0, []
    for cone in fields.index:
        hits = glob.glob(str(Path(a.raw_root) / cone / "raw" / "panstarrs1*.csv*"))
        if not hits:
            missing.append(cone)
            continue
        p = pd.read_csv(hits[0], usecols=["ra", "dec"])
        sep = separations_arcsec(p.ra, p.dec, float(fields.loc[cone, "ra"]), float(fields.loc[cone, "dec"]))
        rows.append(len(p))
        nearest.append(sep.min() if len(p) else np.nan)
        n05.append(int((sep < 0.5).sum()))
        n1.append(int((sep < 1).sum()))
        n2.append(int((sep < 2).sum()))
        ring += int(((sep >= 1) & (sep < 2)).sum())
    near = np.array(nearest, float)
    ok = ~np.isnan(near)
    print(f"cones with a raw PS1 table: {len(rows)} of {len(fields)}; without: {len(missing)}; cones with no PS1 row: {int((~ok).sum())}")
    print("nearest-row separation (arcsec):", dict(zip(LABELS, np.histogram(near[ok], BINS)[0].tolist())))
    for name, arr in (("0.5", n05), ("1", n1), ("2", n2)):
        counts = {k: arr.count(k) for k in sorted(set(arr))}
        print(f"rows within {name} arcsec of the centre: total {sum(arr)}; rows per cone {counts}")
    area = (a.radius_arcmin * 60.0) ** 2
    print(f"rows in the 1-2 arcsec ring: observed {ring}; expected if each cone's {sum(rows)} rows were spread uniformly: {sum(rows) * 3.0 / area:.1f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
