#!/usr/bin/env python3
"""M2 table-integrity counts (ADDENDUM 1 of PREREG_M2_SCORING_2026-12-07.md; descriptive, not a test): are the VizieR tables the lists the papers describe?

    python m2_integrity_counts.py --collect DIR_OF_m2_collect_lists --gaia sdss_train=sdss_sky/catalog_features/gaia_dr3_trd.csv.gz desi_external=desi_external/catalog_features/gaia_dr3_trd.csv.gz --out DIR

Why this exists: the row counts of the three VizieR tables could not be read (TAP did not answer twice), so "the table is the published list" is unverified.  CatGlobe contains CatNorth (its authors
build it from the northern list plus the southern one), so the objects of the sample should obey two things, whatever our classifier says:

 1. at G < 21 nothing is in CatNorth and not in CatGlobe (the count must be 0);
 2. "in CatGlobe and not in CatNorth" is expected only where CatSouth adds objects.  The count is given per declination band (dec > 0 deg; -30 < dec <= 0 deg; dec <= -30 deg).  Many such
    objects at dec > 0 deg would read as "the CatNorth table is a subset of the published list" (then CatNorth completeness comes out low: in our favour, and T1/T2 carry that remark);
    only in the -30..0 band they read as CatSouth's contribution (its declination boundary is not confirmed).

What it reads: the membership tables of the collection (``membership_catnorth_allrows`` = "a table row is inside the radius", ``membership_catnorth`` = the same or, when the config named the
author definition, the rows that satisfy it, ``membership_catglobe``; 1 arcsec), the positions that were queried and the Gaia DR3 ``phot_g_mean_mag`` of the sample.  It does NOT read a truth
file, a split table, a label or a prediction: the counts are about the lists only.  An object without a Gaia match has no G and is not counted at G < 21 (their number is in the table).
Counts only; no test, no p value, nothing decides.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[0]))  # v2/benchmark: run_info
G_MAX = 21.0
BANDS = (("dec>0", lambda d: d > 0), ("-30<dec<=0", lambda d: (d > -30) & (d <= 0)), ("dec<=-30", lambda d: d <= -30))
ALLROWS, CUT = "catnorth_allrows", "catnorth"  # with the author definition in the config both exist (all rows / the rows that satisfy it); without it only ``catnorth`` exists and it is the table-rows reading


def _members(path: Path) -> pd.Series:
    t = pd.read_csv(path, dtype={"benchmark_id": str}, usecols=["benchmark_id", "status"])
    if t["benchmark_id"].duplicated().any():
        raise ValueError(f"{path}: duplicate benchmark_id")
    return t.set_index("benchmark_id")["status"]


def counts_for(sample: str, collect: Path, gaia_file: Path, positions: pd.DataFrame, g_max: float = G_MAX) -> list[dict]:
    mdir = collect / f"membership_{sample}"
    glob_path = mdir / "membership_catglobe.csv.gz"
    gl = _members(glob_path)
    ids = set(gl.index)
    pos = positions[positions["sample"] == sample].set_index("benchmark_id")
    if set(pos.index) != ids:
        raise ValueError(f"{sample}: the positions that were queried and the membership table do not hold the same objects ({len(pos)} vs {len(ids)})")
    gaia = pd.read_csv(gaia_file, usecols=["benchmark_id", "phot_g_mean_mag"], dtype={"benchmark_id": str}, low_memory=False)
    gaia = gaia[gaia["benchmark_id"].isin(ids)].drop_duplicates("benchmark_id").set_index("benchmark_id")  # only the objects of the collected sample are read
    g = pd.to_numeric(gaia["phot_g_mean_mag"], errors="coerce").reindex(gl.index)
    dec = pd.to_numeric(pos["dec"], errors="coerce").reindex(gl.index)
    rows = []
    has_cut = (mdir / f"membership_{ALLROWS}.csv.gz").exists()
    for reading, listname in ((("table_rows", ALLROWS), ("author_definition", CUT)) if has_cut else (("table_rows", CUT),)):
        path = mdir / f"membership_{listname}.csv.gz"
        north = _members(path).reindex(gl.index)
        if north.isna().any():
            raise ValueError(f"{path}: not every object of the sample is in the table")
        n_in, g_in = (north == "member"), (gl == "member")
        usable = (north != "no_position") & (gl != "no_position") & dec.notna()
        for band, sel in BANDS:
            base = usable & sel(dec)
            has_g = base & g.notna()
            bright = has_g & (g < g_max)
            rows.append({"sample": sample, "north_reading": reading, "band": band, "objects": int(base.sum()), "no_gaia_g": int((base & g.isna()).sum()), f"g_lt_{g_max:g}": int(bright.sum()),
                         "both": int((bright & n_in & g_in).sum()), "north_only": int((bright & n_in & ~g_in).sum()), "globe_only": int((bright & ~n_in & g_in).sum()), "neither": int((bright & ~n_in & ~g_in).sum()),
                         "unusable_position": int((~usable).sum()) if band == BANDS[0][0] else ""})
    return rows


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--collect", type=Path, required=True, help="the output directory of m2_collect_lists.py")
    ap.add_argument("--gaia", nargs="+", required=True, metavar="SAMPLE=FILE", help="sdss_train=... desi_external=...: the Gaia DR3 feature file of each sample (phot_g_mean_mag)")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    import run_info as RI

    t0 = RI.start()
    gaia = dict(x.split("=", 1) for x in a.gaia)
    positions = pd.read_csv(a.collect / "positions_queried.csv.gz", dtype={"benchmark_id": str})
    rows = []
    for sample in ("sdss_train", "desi_external"):
        if sample not in gaia:
            raise SystemExit(f"--gaia lacks {sample}=FILE")
        rows += counts_for(sample, a.collect, Path(gaia[sample]), positions)
    a.out.mkdir(parents=True, exist_ok=True)
    table = pd.DataFrame(rows)
    table.to_csv(a.out / "m2_integrity_counts.csv", index=False)
    (a.out / "m2_integrity_counts.json").write_text(json.dumps({"g_max": G_MAX, "bands": [b for b, _ in BANDS], "readings": ["table_rows", "author_definition"], "note": __doc__.split("\n\n")[1] if "\n\n" in __doc__ else ""}, indent=1) + "\n")
    print(table.to_string(index=False))
    RI.write(a.out, inputs=[a.collect / "positions_queried.csv.gz", *[Path(v) for v in gaia.values()]], t0=t0, status="ok", note="M2 table-integrity counts (descriptive; no truth, no label)", extra={"g_max": G_MAX})
    return 0


if __name__ == "__main__":
    sys.exit(main())
