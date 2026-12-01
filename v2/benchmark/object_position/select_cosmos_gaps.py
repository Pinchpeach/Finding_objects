#!/usr/bin/env python3
"""Fresh COSMOS2020 discs for the faint side of the output-position study (task "퍼", 2026-12-01; review session 2026-12-01 08:27, item 3).

    python select_cosmos_gaps.py [--csv fields_cosmos_gaps.csv]

Why gaps and not 6' fields.  The 26 deep COSMOS fields (``deep_cosmos_1`` ... ``26``) already cover the COSMOS2020 area on two interleaved grids (0.27 and 0.21 degrees, discs of radius 6'); the 17 fields of the
second grid are all the points of that grid that passed the Chandra coverage rule (``select_deep_cosmos_2.py``).  No 6' disc fits between them without overlapping.  Smaller discs do: inside the convex hull of
the 26 centres (so inside the surveyed area without having to know the footprint of COSMOS2020: every point of that hull is within 6' of a surveyed field or between surveyed fields), 33 discs of radius 3'
fit without touching an old field or each other.  The 26 fields chose the Pan-STARRS1 floor of the old rule, so they are not a fresh confirmation; objects in the gaps are other objects on the same sky
(the same COSMOS2020 reduction, so the zero point of the truth is shared: a stated limit).

The rule (fixed here, before anything is collected; the SHA-256 of the output is locked in the workflow, the tests and ``PREREG_BEST_POSITION_2026-12-01.md``):
  1. Candidates: points of a square grid of step 0.005 degrees (RA step 0.005 / cos(Dec)) inside the convex hull of the 26 centres (``association_truth/fields_split.csv``).
  2. A candidate must be at least 6' (the radius of an old field) + 3' (the radius of the new disc) + 0.2' away from every old centre, so that no raw row of an old field (6') or of a new disc (3') is shared.
  3. Order: ``sha256(SALT + "ra,dec")`` of the candidates (the order of the low-latitude draw, ``select_fields_lowlat.py``); take a candidate if it is at least 2 x 3' + 0.2' from every disc taken, until 15.
  4. Names ``cg_001`` ... ``cg_015`` in the order taken.
The collection (``collect_cones.py --cosmos-truth``) is blind (no spectroscopic or literature collector) and fetches the COSMOS2020 Classic rows of the disc + 0.35'.
"""

from __future__ import annotations

import argparse
import hashlib
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.spatial import Delaunay

HERE = Path(__file__).resolve().parent
FIELDS = HERE.parent / "association_truth" / "fields_split.csv"
OUT = HERE / "fields_cosmos_gaps.csv"
SALT = "cosmos-gaps-20261201"
RADIUS_OLD, RADIUS_NEW, MARGIN, N_DISCS = 6.0, 3.0, 0.2, 15
STEP_DEG = 0.005
CENTRE = (150.12, 2.21)


def sep_arcmin(ra1, dec1, ra2, dec2):
    d = np.radians((np.asarray(dec1) + np.asarray(dec2)) / 2.0)
    return np.hypot((np.asarray(ra1) - np.asarray(ra2)) * np.cos(d), np.asarray(dec1) - np.asarray(dec2)) * 60.0


def select(fields: pd.DataFrame | None = None) -> pd.DataFrame:
    f = pd.read_csv(FIELDS) if fields is None else fields
    pts = np.c_[(f.ra.to_numpy() - CENTRE[0]) * np.cos(np.radians(CENTRE[1])), f.dec.to_numpy() - CENTRE[1]]
    hull = Delaunay(pts)
    dec_grid = np.arange(f.dec.min(), f.dec.max() + 1e-9, STEP_DEG)
    cand = []
    for dec in dec_grid:
        step_ra = STEP_DEG / np.cos(np.radians(dec))
        for ra in np.arange(f.ra.min(), f.ra.max() + 1e-9, step_ra):
            cand.append((round(float(ra), 5), round(float(dec), 5)))
    c = np.array(cand)
    inside = hull.find_simplex(np.c_[(c[:, 0] - CENTRE[0]) * np.cos(np.radians(CENTRE[1])), c[:, 1] - CENTRE[1]]) >= 0
    c = c[inside]
    d = np.min([sep_arcmin(c[:, 0], c[:, 1], r.ra, r.dec) for r in f.itertuples()], axis=0)
    c = c[d >= RADIUS_OLD + RADIUS_NEW + MARGIN]
    order = sorted(range(len(c)), key=lambda i: hashlib.sha256(f"{SALT}{c[i, 0]:.5f},{c[i, 1]:.5f}".encode()).hexdigest())
    taken: list[tuple[float, float]] = []
    for i in order:
        ra, dec = c[i]
        if all(sep_arcmin(ra, dec, ta, td) >= 2 * RADIUS_NEW + MARGIN for ta, td in taken):
            taken.append((float(ra), float(dec)))
            if len(taken) == N_DISCS:
                break
    return pd.DataFrame({"name": [f"cg_{k + 1:03d}" for k in range(len(taken))], "ra": [t[0] for t in taken], "dec": [t[1] for t in taken], "r": RADIUS_NEW})


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--csv", type=Path, default=OUT)
    a = ap.parse_args()
    t = select()
    t.to_csv(a.csv, index=False, float_format="%.5f")
    print(t.to_string(index=False))
    print("sha256", hashlib.sha256(a.csv.read_bytes()).hexdigest())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
