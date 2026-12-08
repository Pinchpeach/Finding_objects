#!/usr/bin/env python3
"""M2 table-integrity counts (ADDENDUM 1 of PREREG_M2_SCORING_2026-12-07.md; descriptive, not a test): are the VizieR tables the lists the papers describe?

    python m2_integrity_counts.py --collect DIR_OF_m2_collect_lists --gaia sdss_train=sdss_sky/catalog_features/gaia_dr3_trd.csv.gz desi_external=desi_external/catalog_features/gaia_dr3_trd.csv.gz --out DIR

Why this exists: the row counts of the three VizieR tables could not be read (TAP did not answer twice), so "the table is the published list" is unverified.  CatGlobe contains CatNorth (its authors
build it from the northern list plus the southern one), so the objects of the sample should obey two things, whatever our classifier says:

 1. at G < 21 nothing is in CatNorth and not in CatGlobe (the count ``north_only`` must be 0 for the final CatNorth list, i.e. the reading "author definition");
 2. "in CatGlobe and not in CatNorth" (``globe_only``) is expected only where CatSouth adds objects.  The count is given in four declination bands: dec > 30, 0 < dec <= 30, -30 < dec <= 0 and
    dec <= -30 deg.  The CatSouth table describes its ``DE_ICRS`` with the range [-90/29] (the column description of the VizieR table, read from ``columns.csv`` of the test queries; the paper's
    southern boundary is not confirmed), so CatSouth can reach +29 deg and ``globe_only`` at 0 < dec <= 30 deg can be CatSouth's.  ONLY in the band dec > 30 deg does "in CatGlobe and not in CatNorth"
    read as "the CatNorth table is a subset of the published list" (then CatNorth completeness comes out low: in our favour, and T1/T2 carry that remark); in the other bands it reads as CatSouth's contribution.

The readings (``north_reading`` x ``globe_reading``; every count is made under each of them, because the tables are looser than the lists the papers define: pQSO from 0.3, log f_PM0 from -4 up to 99):

 * ``table_rows`` / ``table_rows``                    a table row is inside the radius, for both (the VizieR tables as they are);
 * ``author_definition`` / ``table_rows``             CatNorth by its authors' definition (pQSO > 0.95 and logfpm0 >= -4: the list that is scored), CatGlobe by row presence (as scored);
 * ``author_definition`` / ``catnorth_definition``    the same two conditions on both lists (the CatNorth definition applied to the CatGlobe columns: a description, never scored).

Without the author definition in the config only the first reading exists.  The counts are about the objects of the sample at 1 arcsec.

Count 3 (``m2_integrity_north_link.csv``, rows of the TABLES, not objects): the CatGlobe rows inside the cones as a 2 x 2 table, ``North`` link present or absent x the row's ``GaiaDR3`` is the ``Gaia`` of a CatNorth row inside the
cones (``vizier_rows/``); how many CatGlobe rows have no id is listed too.  ``North`` is an int16 column: "present" means NOT empty and NOT 0 (a missing link may be written as 0; VizieR links are row numbers from 1), and
``m2_integrity_north_values.csv`` gives what the column holds (empty, "0", other values, how many different ones).  A CatGlobe row that links to CatNorth and is not in the CatNorth table (or the reverse) is what a CatNorth table with missing rows would show.

What it reads: the membership tables of the collection (1 arcsec), the rows of the VizieR tables, the positions that were queried and the Gaia DR3 ``phot_g_mean_mag`` of the sample.  It does NOT read a truth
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
BANDS = (("dec>30", lambda d: d > 30), ("0<dec<=30", lambda d: (d > 0) & (d <= 30)), ("-30<dec<=0", lambda d: (d > -30) & (d <= 0)), ("dec<=-30", lambda d: d <= -30))
ALLROWS, CUT, GLOBE, GLOBE_CUT = "catnorth_allrows", "catnorth", "catglobe", "catglobe_catnorthcut"  # with the author definition in the config ALLROWS and CUT both exist (all rows / the rows that satisfy it); without it only CUT exists and it is the table-rows reading
READINGS = (("table_rows", "table_rows"), ("author_definition", "table_rows"), ("author_definition", "catnorth_definition"))


def _members(path: Path) -> pd.Series:
    t = pd.read_csv(path, dtype={"benchmark_id": str}, usecols=["benchmark_id", "status"])
    if t["benchmark_id"].duplicated().any():
        raise ValueError(f"{path}: duplicate benchmark_id")
    return t.set_index("benchmark_id")["status"]


def _lists_of(reading: tuple[str, str], has_cut: bool, has_globe_cut: bool):
    """(north list, globe list) of a reading, or None when the collection does not have it."""
    north_r, globe_r = reading
    if north_r == "table_rows":
        return (ALLROWS if has_cut else CUT), GLOBE
    if not has_cut:
        return None
    if globe_r == "table_rows":
        return CUT, GLOBE
    return (CUT, GLOBE_CUT) if has_globe_cut else None


def counts_for(sample: str, collect: Path, gaia_file: Path, positions: pd.DataFrame, g_max: float = G_MAX) -> list[dict]:
    mdir = collect / f"membership_{sample}"
    gl = _members(mdir / f"membership_{GLOBE}.csv.gz")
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
    has_globe_cut = (mdir / f"membership_{GLOBE_CUT}.csv.gz").exists()
    for reading in READINGS:
        lists = _lists_of(reading, has_cut, has_globe_cut)
        if lists is None:
            continue
        north = _members(mdir / f"membership_{lists[0]}.csv.gz").reindex(gl.index)
        globe = _members(mdir / f"membership_{lists[1]}.csv.gz").reindex(gl.index)
        for path, st in ((lists[0], north), (lists[1], globe)):
            if st.isna().any():
                raise ValueError(f"membership_{path}: not every object of the sample is in the table")
        n_in, g_in = (north == "member"), (globe == "member")
        usable = (north != "no_position") & (globe != "no_position") & dec.notna()
        for band, sel in BANDS:
            base = usable & sel(dec)
            has_g = base & g.notna()
            bright = has_g & (g < g_max)
            rows.append({"sample": sample, "north_reading": reading[0], "globe_reading": reading[1], "band": band, "objects": int(base.sum()), "no_gaia_g": int((base & g.isna()).sum()), f"g_lt_{g_max:g}": int(bright.sum()),
                         "both": int((bright & n_in & g_in).sum()), "north_only": int((bright & n_in & ~g_in).sum()), "globe_only": int((bright & ~n_in & g_in).sum()), "neither": int((bright & ~n_in & ~g_in).sum()),
                         "unusable_position": int((~usable).sum()) if band == BANDS[0][0] else ""})
    return rows


def north_link_table(collect: Path) -> pd.DataFrame:
    """Count 3: the CatGlobe rows inside the cones, ``North`` link present (not empty and not 0) or absent (empty or 0) x the row's id is the id of a CatNorth row inside the cones.  Table rows, one per ``GaiaDR3``."""
    info = json.loads((collect / "collect_info.json").read_text())["config"]["vizier"]
    link, gid, nid = info["catglobe"].get("north_link_col"), info["catglobe"]["id"], info["catnorth"]["id"]
    if not link:
        raise ValueError("the config of the collection names no north_link_col for catglobe: count 3 cannot be made")
    globe = pd.read_csv(collect / "vizier_rows" / "catglobe_rows.csv.gz", dtype=str, keep_default_na=False, usecols=[gid, link])
    has_id = globe[gid].str.strip() != ""
    north_ids = set(pd.read_csv(collect / "vizier_rows" / "catnorth_rows.csv.gz", dtype=str, keep_default_na=False, usecols=[nid])[nid])
    if globe.loc[has_id, gid].duplicated().any():  # rows without an id may repeat the empty id (they are told apart by their position)
        raise ValueError("vizier_rows/catglobe_rows.csv.gz: a repeated id")
    value = globe[link].str.strip()
    has_link = (value != "") & (value != "0")  # North is an int16: a link that is "not there" may come as 0 as well as empty (VizieR links are row numbers, which start at 1)
    in_north = globe[gid].isin(north_ids)  # a blank id is counted in no_id only: every count below needs has_id
    out = []
    for lk, lname in ((True, "link_present"), (False, "link_absent")):
        for inn, nname in ((True, "in_catnorth_rows"), (False, "not_in_catnorth_rows")):
            out.append({"north_link": lname, "catnorth_row": nname, "catglobe_rows": int((has_id & (has_link == lk) & (in_north == inn)).sum())})
    out.append({"north_link": "no_id", "catnorth_row": "", "catglobe_rows": int((~has_id).sum())})
    return pd.DataFrame(out)


def north_value_summary(collect: Path) -> pd.DataFrame:
    """The values of the ``North`` column of the CatGlobe rows: how many are empty, how many are the text "0", how many are other values and how many different other values there are, so that the reading of
    "link present" (not empty and not 0) can be checked against what the column holds."""
    info = json.loads((collect / "collect_info.json").read_text())["config"]["vizier"]
    link = info["catglobe"].get("north_link_col")
    if not link:
        raise ValueError("the config of the collection names no north_link_col for catglobe: the summary cannot be made")
    value = pd.read_csv(collect / "vizier_rows" / "catglobe_rows.csv.gz", dtype=str, keep_default_na=False, usecols=[link])[link].str.strip()
    other = value[(value != "") & (value != "0")]
    return pd.DataFrame([{"column": link, "rows": int(len(value)), "empty": int((value == "").sum()), "zero_text": int((value == "0").sum()), "other_values": int(len(other)), "distinct_other_values": int(other.nunique())}])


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
    link = north_link_table(a.collect)
    link.to_csv(a.out / "m2_integrity_north_link.csv", index=False)
    values = north_value_summary(a.collect)
    values.to_csv(a.out / "m2_integrity_north_values.csv", index=False)
    (a.out / "m2_integrity_counts.json").write_text(json.dumps({"g_max": G_MAX, "bands": [b for b, _ in BANDS], "readings": [list(r) for r in READINGS], "note": __doc__.split("\n\n")[1] if "\n\n" in __doc__ else ""}, indent=1) + "\n")
    print(table.to_string(index=False))
    print(link.to_string(index=False))
    print(values.to_string(index=False))
    RI.write(a.out, inputs=[a.collect / "positions_queried.csv.gz", a.collect / "collect_info.json", *[Path(v) for v in gaia.values()]], t0=t0, status="ok", note="M2 table-integrity counts (descriptive; no truth, no label)", extra={"g_max": G_MAX})
    return 0


if __name__ == "__main__":
    sys.exit(main())
