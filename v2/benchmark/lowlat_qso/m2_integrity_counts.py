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

Partial mode (``--partial DIR``, ADDENDUM 2 B3): when the collection is incomplete (CatGlobe has only the blocks that finished) DIR is the output of ``m2_partial_catglobe.py``.  The CatGlobe tables and rows come from
DIR, the CatNorth tables come from the collection as before and are used only for the objects that DIR covers, the CatNorth rows of count 3 are the rows of the SAME blocks (``DIR/vizier_rows_partial``).  Every
output file gets the suffix ``_partial`` and every table a ``coverage`` column that says how many objects of each sample it covers: the covered objects are the first positions of ``positions_queried.csv.gz``
(sorted by ``benchmark_id`` as text), NOT a random part of the sample.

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
GLOBE_PARTIAL, GLOBE_PARTIAL_CUT = "catglobe_partial", "catglobe_partial_catnorthcut"  # the names ``m2_partial_catglobe.py`` gives its tables
ALLROWS, CUT, GLOBE, GLOBE_CUT = "catnorth_allrows", "catnorth", "catglobe", "catglobe_catnorthcut"  # with the author definition in the config ALLROWS and CUT both exist (all rows / the rows that satisfy it); without it only CUT exists and it is the table-rows reading
READINGS = (("table_rows", "table_rows"), ("author_definition", "table_rows"), ("author_definition", "catnorth_definition"))


def _members(path: Path) -> pd.Series:
    t = pd.read_csv(path, dtype={"benchmark_id": str}, usecols=["benchmark_id", "status"])
    if t["benchmark_id"].duplicated().any():
        raise ValueError(f"{path}: duplicate benchmark_id")
    return t.set_index("benchmark_id")["status"]


def _lists_of(reading: tuple[str, str], has_cut: bool, has_globe_cut: bool, globe: str = GLOBE, globe_cut: str = GLOBE_CUT):
    """(north list, globe list) of a reading, or None when the collection does not have it.  ``globe``/``globe_cut``: the names of the CatGlobe tables (the partial tables have their own)."""
    north_r, globe_r = reading
    if north_r == "table_rows":
        return (ALLROWS if has_cut else CUT), globe
    if not has_cut:
        return None
    if globe_r == "table_rows":
        return CUT, globe
    return (CUT, globe_cut) if has_globe_cut else None


def counts_for(sample: str, collect: Path, gaia_file: Path, positions: pd.DataFrame, g_max: float = G_MAX, partial: Path | None = None) -> list[dict]:
    """``partial``: the output of ``m2_partial_catglobe.py``; the CatGlobe tables come from there and ``positions`` must be the positions it covers (the check below says whether they are)."""
    mdir = collect / f"membership_{sample}"
    gdir = mdir if partial is None else partial / f"membership_{sample}"
    globe_name, globe_cut_name = (GLOBE, GLOBE_CUT) if partial is None else (GLOBE_PARTIAL, GLOBE_PARTIAL_CUT)
    gl = _members(gdir / f"membership_{globe_name}.csv.gz")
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
    has_globe_cut = (gdir / f"membership_{globe_cut_name}.csv.gz").exists()
    for reading in READINGS:
        lists = _lists_of(reading, has_cut, has_globe_cut, globe_name, globe_cut_name)
        if lists is None:
            continue
        north = _members(mdir / f"membership_{lists[0]}.csv.gz").reindex(gl.index)
        globe = _members(gdir / f"membership_{lists[1]}.csv.gz").reindex(gl.index)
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


def north_link_table(collect: Path, globe_rows: Path | None = None, north_rows: Path | None = None) -> pd.DataFrame:
    """Count 3: the CatGlobe rows inside the cones, ``North`` link present (not empty and not 0) or absent (empty or 0) x the row's id is the id of a CatNorth row inside the cones.  Table rows, one per ``GaiaDR3``."""
    info = json.loads((collect / "collect_info.json").read_text())["config"]["vizier"]
    link, gid, nid = info["catglobe"].get("north_link_col"), info["catglobe"]["id"], info["catnorth"]["id"]
    if not link:
        raise ValueError("the config of the collection names no north_link_col for catglobe: count 3 cannot be made")
    globe_rows = globe_rows or collect / "vizier_rows" / "catglobe_rows.csv.gz"
    north_rows = north_rows or collect / "vizier_rows" / "catnorth_rows.csv.gz"
    globe = pd.read_csv(globe_rows, dtype=str, keep_default_na=False, usecols=[gid, link])
    has_id = globe[gid].str.strip() != ""
    north_ids = set(pd.read_csv(north_rows, dtype=str, keep_default_na=False, usecols=[nid])[nid])
    if globe.loc[has_id, gid].duplicated().any():  # rows without an id may repeat the empty id (they are told apart by their position)
        raise ValueError(f"{globe_rows.name}: a repeated id")
    value = globe[link].str.strip()
    has_link = (value != "") & (value != "0")  # North is an int16: a link that is "not there" may come as 0 as well as empty (VizieR links are row numbers, which start at 1)
    in_north = globe[gid].isin(north_ids)  # a blank id is counted in no_id only: every count below needs has_id
    out = []
    for lk, lname in ((True, "link_present"), (False, "link_absent")):
        for inn, nname in ((True, "in_catnorth_rows"), (False, "not_in_catnorth_rows")):
            out.append({"north_link": lname, "catnorth_row": nname, "catglobe_rows": int((has_id & (has_link == lk) & (in_north == inn)).sum())})
    out.append({"north_link": "no_id", "catnorth_row": "", "catglobe_rows": int((~has_id).sum())})
    return pd.DataFrame(out)


def north_value_summary(collect: Path, globe_rows: Path | None = None) -> pd.DataFrame:
    """The values of the ``North`` column of the CatGlobe rows: how many are empty, how many are the text "0", how many are other values and how many different other values there are, so that the reading of
    "link present" (not empty and not 0) can be checked against what the column holds."""
    info = json.loads((collect / "collect_info.json").read_text())["config"]["vizier"]
    link = info["catglobe"].get("north_link_col")
    if not link:
        raise ValueError("the config of the collection names no north_link_col for catglobe: the summary cannot be made")
    value = pd.read_csv(globe_rows or collect / "vizier_rows" / "catglobe_rows.csv.gz", dtype=str, keep_default_na=False, usecols=[link])[link].str.strip()
    other = value[(value != "") & (value != "0")]
    return pd.DataFrame([{"column": link, "rows": int(len(value)), "empty": int((value == "").sum()), "zero_text": int((value == "0").sum()), "other_values": int(len(other)), "distinct_other_values": int(other.nunique())}])


def partial_positions(collect: Path, partial: Path) -> tuple[pd.DataFrame, dict]:
    """The positions a partial CatGlobe covers, after checking that they are the first ones of the queried positions of THIS collection."""
    info = json.loads((partial / "partial_info.json").read_text())
    ci = json.loads((collect / "collect_info.json").read_text())
    if info["positions_sha256"] != ci["positions_sha256"]:
        raise ValueError("partial_info.json was made for other positions than collect_info.json")
    queried = pd.read_csv(collect / "positions_queried.csv.gz", dtype={"benchmark_id": str})
    part = pd.read_csv(partial / "positions_partial.csv.gz", dtype={"benchmark_id": str})
    n = int(info["positions_covered"])
    if len(part) != n or not part["benchmark_id"].equals(queried["benchmark_id"].iloc[:n].reset_index(drop=True)):
        raise ValueError("positions_partial.csv.gz is not the first positions of positions_queried.csv.gz")
    return part, info


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--collect", type=Path, required=True, help="the output directory of m2_collect_lists.py")
    ap.add_argument("--gaia", nargs="+", required=True, metavar="SAMPLE=FILE", help="sdss_train=... desi_external=...: the Gaia DR3 feature file of each sample (phot_g_mean_mag)")
    ap.add_argument("--partial", type=Path, default=None, help="the output of m2_partial_catglobe.py: the collection is incomplete, count the objects that directory covers (ADDENDUM 2 B3)")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    import run_info as RI

    t0 = RI.start()
    gaia = dict(x.split("=", 1) for x in a.gaia)
    positions = pd.read_csv(a.collect / "positions_queried.csv.gz", dtype={"benchmark_id": str})
    coverage, suffix, globe_rows, north_rows = "", "", None, None
    if a.partial is not None:
        positions, pinfo = partial_positions(a.collect, a.partial)
        coverage, suffix = pinfo["coverage"], "_partial"
        k = int(pinfo["finished_blocks"])
        globe_rows, north_rows = a.partial / "vizier_rows_partial" / f"catglobe_rows_blocks0-{k - 1}.csv.gz", a.partial / "vizier_rows_partial" / f"catnorth_rows_blocks0-{k - 1}.csv.gz"
    rows = []
    for sample in ("sdss_train", "desi_external"):
        if sample not in gaia:
            raise SystemExit(f"--gaia lacks {sample}=FILE")
        rows += counts_for(sample, a.collect, Path(gaia[sample]), positions, partial=a.partial)
    a.out.mkdir(parents=True, exist_ok=True)

    def with_coverage(frame: pd.DataFrame) -> pd.DataFrame:
        return frame.assign(coverage=coverage) if a.partial is not None else frame

    table = with_coverage(pd.DataFrame(rows))
    table.to_csv(a.out / f"m2_integrity_counts{suffix}.csv", index=False)
    link = with_coverage(north_link_table(a.collect, globe_rows, north_rows))
    link.to_csv(a.out / f"m2_integrity_north_link{suffix}.csv", index=False)
    values = with_coverage(north_value_summary(a.collect, globe_rows))
    values.to_csv(a.out / f"m2_integrity_north_values{suffix}.csv", index=False)
    meta = {"g_max": G_MAX, "bands": [b for b, _ in BANDS], "readings": [list(r) for r in READINGS], "note": __doc__.split("\n\n")[1] if "\n\n" in __doc__ else ""}
    if a.partial is not None:
        meta.update(partial=True, coverage=coverage, per_sample=pinfo["per_sample"], finished_blocks=pinfo["finished_blocks"])
    (a.out / f"m2_integrity_counts{suffix}.json").write_text(json.dumps(meta, indent=1) + "\n")
    if coverage:
        print(coverage)
    print(table.drop(columns="coverage", errors="ignore").to_string(index=False))
    print(link.drop(columns="coverage", errors="ignore").to_string(index=False))
    print(values.drop(columns="coverage", errors="ignore").to_string(index=False))
    RI.write(a.out, inputs=[a.collect / "positions_queried.csv.gz", a.collect / "collect_info.json", *[Path(v) for v in gaia.values()], *([a.partial] if a.partial is not None else [])], t0=t0, status="ok",
             note="M2 table-integrity counts (descriptive; no truth, no label)" + (" -- PARTIAL: " + coverage if coverage else ""), extra={"g_max": G_MAX, **({"partial": True, "coverage": coverage} if coverage else {})})
    return 0


if __name__ == "__main__":
    sys.exit(main())
