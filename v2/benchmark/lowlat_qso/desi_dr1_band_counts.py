#!/usr/bin/env python3
"""How many items of the DESI DR1 list have the four DR10 bands observed (PREREG_DESI_DR1_BAND_COUNTS_2026-12-06.md): counts and shares only, nothing is chosen here.

    python desi_dr1_band_counts.py --truth desi_external/truth.csv --features desi_external/catalog_features/desi_legacy_trd.csv.gz --out DIR [--bricks S.fits.gz --north-bricks N.fits.gz]

``--truth`` is the DESI DR1 list of ``build_desi_truth.py`` (``V/161/zcatdr1``, primary spectrum, ``ZWARN=0``, ``DELTACHI2>25``: a DESI DR1 spectrum exists for every item by construction).
``--features`` is the Legacy Surveys DR10 row matched to each item (an *input* feature file of the classifier, not a classification table).  The list is capped per (class x r bin x RA window)
cell, so the per-cell item counts are caps and not sky densities; only shares inside a cell are meaningful (section 2 of the pre-registration).

Band states (``det`` / ``obs_undet`` / ``unobs``) and the entry conditions T1 / T2 / T3 of ``prior_gi`` are the functions of ``rless_missing_cause.py`` (the definitions of M3b); the S/N of a band is
the one of M3's ``photometry``.  "g, r, i, z all observed" is read three ways and all three are counted: ``all4_nobs`` (``nobs > 0`` in every band), ``all4_ivar`` (``flux_ivar > 0`` in every band) and, as
a second step when the brick tables are given, the pattern of the brick under the position.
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
import build_desi_truth as BT  # noqa: E402  (RA windows and r bins of the list)
import ls_dr10_band_map as BM  # noqa: E402  (brick tables and the position -> brick lookup)
import m3b_pattern_constants as M3B  # noqa: E402
import rless_missing_cause as RM  # noqa: E402  (band_state, assign_tier)
import run_info as RI  # noqa: E402

LS = RM.LS
CLASSES = BT.CLASSES  # ("STAR", "GALAXY", "QSO")
RBINS = tuple(f"{lo:g}-{hi:g}" for lo, hi in BT.R_BINS)
WINDOWS = tuple(f"{lo:g}-{hi:g}" for lo, hi in BT.RA_WINDOWS)
BANDS4 = "griz"
SOUTH, NORTH = (10000, 10002), (9010, 9011)  # LS releases: DR10 south, DR9 north (no i band)
BRICK_GROUPS = ("south_griz", "south_grz", "south_other", "north", "outside")
KEEP = ["benchmark_id", "release", "brickid", "type", "maskbits", "_sep_arcsec", "match_threshold_arcsec"] + [f"{p}_{b}" for p in ("flux", "flux_ivar", "mw_transmission") for b in ("g", "r", "i", "z", "w1", "w2")] + [f"nobs_{b}" for b in BANDS4]


def read_inputs(truth: Path, features: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    t = pd.read_csv(truth, low_memory=False)
    f = pd.read_csv(features, low_memory=False)
    if "catalog" in f:  # the feature file may also carry other catalogues; the Legacy Surveys DR10 row is the one this study reads
        f = f[f["catalog"].astype(str).str.contains("Legacy Surveys", na=False)]
    return t, f


def merge_items(t: pd.DataFrame, f: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """One row per list item with the nearest matched DR10 row (``has_row`` False when there is none within the file's own match threshold)."""
    f = f[[c for c in KEEP if c in f.columns]].copy()
    f["_sep_arcsec"] = pd.to_numeric(f.get("_sep_arcsec"), errors="coerce")
    n_rows, n_dup = len(f), int(f.duplicated("benchmark_id").sum())
    f = f.sort_values(["benchmark_id", "_sep_arcsec"]).drop_duplicates("benchmark_id", keep="first")
    x = t.merge(f, on="benchmark_id", how="left")
    thr = pd.to_numeric(x.get("match_threshold_arcsec"), errors="coerce")
    x["has_row"] = (x["release"].notna() & ~(x["_sep_arcsec"] > thr.fillna(np.inf))).to_numpy(bool)
    return x, dict(n_items=len(t), n_feature_rows=n_rows, n_duplicate_rows_dropped=n_dup, n_items_with_row=int(x["has_row"].sum()))


def bands(x: pd.DataFrame) -> pd.DataFrame:
    """The band columns of every item: detection (S/N >= 3), ``nobs``, ``flux_ivar > 0`` and the three readings of "all four observed" (all False without a row)."""
    c = pd.DataFrame(index=x.index)
    for k in KEEP:
        if k in x.columns and k != "benchmark_id":
            c[LS + k] = x[k]
    c["ra"], c["dec"] = pd.to_numeric(x["ra"], errors="coerce"), pd.to_numeric(x["dec"], errors="coerce")
    p = M3B.photometry_b(c)  # snr_*, seen_*, det_g/i/z: the definitions of M3 / M3b
    has = x["has_row"].to_numpy(bool)
    out = pd.DataFrame(index=x.index)
    for b in BANDS4:
        out[f"nobs_{b}"] = pd.to_numeric(x[f"nobs_{b}"], errors="coerce").to_numpy(float) if f"nobs_{b}" in x else np.nan
        out[f"seen_{b}"] = p[f"seen_{b}"].to_numpy(bool) & has
        out[f"det_{b}"] = (p[f"snr_{b}"].to_numpy(float) >= RM.SN_MIN) & has  # NaN (ivar <= 0) compares False
        out[f"unobs_{b}"] = has & ~(out[f"nobs_{b}"].to_numpy(float) > 0)
    out["all4_nobs"] = has & np.all([out[f"nobs_{b}"].to_numpy(float) > 0 for b in BANDS4], axis=0)
    out["all4_ivar"] = has & np.all([out[f"seen_{b}"].to_numpy(bool) for b in BANDS4], axis=0)
    out["all4_det"] = has & np.all([out[f"det_{b}"].to_numpy(bool) for b in BANDS4], axis=0)
    nobs = {b: out[f"nobs_{b}"].to_numpy(float) for b in BANDS4}
    out["nobs_pattern"] = [("".join(b for b in BANDS4 if nobs[b][k] > 0) or "none") if has[k] else "no_row" for k in range(len(x))]
    return out


def release_group(x: pd.DataFrame) -> np.ndarray:
    rel = pd.to_numeric(x["release"], errors="coerce")
    return np.where(~x["has_row"], "no_row", np.where(rel.isin(SOUTH), "south", np.where(rel.isin(NORTH), "north", "other")))


def brick_group(x: pd.DataFrame, bricks: Path, north: Path | None) -> np.ndarray:
    """The brick under each position: ``south_griz`` / ``south_grz`` / ``south_other`` / ``north`` (DR9, no i) / ``outside`` the brick tables (the lookup of ``ls_dr10_band_map.py``)."""
    df = BM.load_bricks(bricks)
    south = df[df.dec <= BM.DEC_MAX_DR10]
    full = pd.concat([south, BM.load_north(north)], ignore_index=True) if north else south
    idx = BM.brick_of(full, x["ra"].to_numpy(float), x["dec"].to_numpy(float))
    inside = idx >= 0
    b = full.iloc[np.where(inside, idx, 0)].reset_index(drop=True)
    is_south = inside & (b.region.to_numpy() == "south")
    pat = b.pattern.to_numpy()
    return np.where(~inside, "outside", np.where(~is_south, "north", np.where(pat == "griz", "south_griz", np.where(pat == "grz", "south_grz", "south_other"))))


def prepare(x: pd.DataFrame) -> pd.DataFrame:
    x = x.copy().reset_index(drop=True)
    b = bands(x)
    x = pd.concat([x.drop(columns=[c for c in b.columns if c in x.columns]), b], axis=1)  # ``nobs_*`` is in both: the band table is the one that is used
    x["rel_group"] = release_group(x)
    # T1 / T2 / T3: ``assign_tier`` reads det_[giz], nobs_g and seen_g; an item without a row has none of them and is counted apart as ``no_row``
    x["tier"] = RM.assign_tier(x).to_numpy()
    x["tier_strict"] = RM.assign_tier(x, strict=True).to_numpy()
    x.loc[~x["has_row"], ["tier", "tier_strict"]] = "no_row"
    x["t2_strict"] = (x["tier_strict"] == "T2")
    x["cls"] = x["truth_class"].astype(str)
    x["rbin"] = x["r_bin"].astype(str)
    return x


def _margins(x: pd.DataFrame):
    """(class, r bin, mask) with the class margin ``ALL`` and the r margin ``ALL``."""
    for cl in (*CLASSES, "ALL"):
        mc = np.ones(len(x), bool) if cl == "ALL" else (x["cls"] == cl).to_numpy()
        for rb in (*RBINS, "ALL"):
            mr = np.ones(len(x), bool) if rb == "ALL" else (x["rbin"] == rb).to_numpy()
            yield cl, rb, mc & mr


def band_counts(x: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for cl, rb, m in _margins(x):
        s = x[m]
        n = len(s)
        row = dict(truth_class=cl, r_bin=rb, n_items=n, n_has_row=int(s.has_row.sum()))
        for g in ("south", "north", "other", "no_row"):
            row[f"n_{g}"] = int((s.rel_group == g).sum())
        for k in ("all4_nobs", "all4_ivar", "all4_det"):
            row[f"n_{k}"] = int(s[k].sum())
        for b in BANDS4:
            row[f"n_unobs_{b}"] = int(s[f"unobs_{b}"].sum())
        for k in [k for k in row if k.startswith("n_") and k != "n_items"]:
            row["share_" + k[2:]] = row[k] / n if n else np.nan
        hr = int(s.has_row.sum())
        for k in ("all4_nobs", "all4_ivar", "all4_det"):
            row[f"share_{k}_of_rows"] = row[f"n_{k}"] / hr if hr else np.nan
        rows.append(row)
    return pd.DataFrame(rows)


def nobs_pattern(x: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for cl in (*CLASSES, "ALL"):
        s = x if cl == "ALL" else x[x.cls == cl]
        rows += [dict(truth_class=cl, nobs_pattern=k, n=int(n), share=n / len(s)) for k, n in s.nobs_pattern.value_counts().items()]
    return pd.DataFrame(rows).sort_values(["truth_class", "n"], ascending=[True, False]).reset_index(drop=True)


def tier_counts(x: pd.DataFrame) -> pd.DataFrame:
    subsets = {"has_row": x.has_row.to_numpy(bool), "all4_nobs": x.all4_nobs.to_numpy(bool), "south": (x.rel_group == "south").to_numpy(bool)}
    rows = []
    for cl, rb, m in _margins(x):
        for name, sm in subsets.items():
            s = x[m & sm]
            n = len(s)
            row = dict(truth_class=cl, r_bin=rb, subset=name, n=n, n_T1=int((s.tier == "T1").sum()), n_T2=int((s.tier == "T2").sum()), n_T3=int((s.tier == "T3").sum()), n_T2_strict=int(s.t2_strict.sum()))
            for k in ("T1", "T2", "T3", "T2_strict"):
                row[f"share_{k}"] = row[f"n_{k}"] / n if n else np.nan
            rows.append(row)
    return pd.DataFrame(rows)


def brick_counts(x: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for cl, rb, m in _margins(x):
        s = x[m]
        row = dict(truth_class=cl, r_bin=rb, n_items=len(s))
        for g in BRICK_GROUPS:
            row[f"n_{g}"] = int((s.brick_group == g).sum())
            row[f"share_{g}"] = row[f"n_{g}"] / len(s) if len(s) else np.nan
        row["n_south_griz_and_all4_nobs"] = int(((s.brick_group == "south_griz") & s.all4_nobs).sum())
        row["n_all4_nobs_not_south_griz"] = int((s.all4_nobs & (s.brick_group != "south_griz")).sum())
        rows.append(row)
    return pd.DataFrame(rows)


def cell_counts(x: pd.DataFrame) -> pd.DataFrame:
    ra = pd.to_numeric(x["ra"], errors="coerce").to_numpy(float)
    win = np.full(len(x), "other", dtype=object)
    for (lo, hi), name in zip(BT.RA_WINDOWS, WINDOWS):
        win[(ra >= lo) & (ra <= hi)] = name
    t = pd.DataFrame(dict(truth_class=x.cls.to_numpy(), r_bin=x.rbin.to_numpy(), ra_window=win))
    return t.groupby(["truth_class", "r_bin", "ra_window"]).size().rename("n_items").reset_index()


def items_table(x: pd.DataFrame) -> pd.DataFrame:
    cols = ["benchmark_id", "desi_targetid", "ra", "dec", "truth_class", "r_bin", "release", "rel_group", "has_row", *[f"nobs_{b}" for b in BANDS4], "nobs_pattern", "all4_nobs", "all4_ivar", "all4_det", "tier", "tier_strict", "brick_group"]
    return x[[c for c in cols if c in x]]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--truth", type=Path, required=True)
    ap.add_argument("--features", type=Path, required=True)
    ap.add_argument("--bricks", type=Path, default=None, help="survey-bricks-dr10-south.fits.gz (second step: the brick-level reading)")
    ap.add_argument("--north-bricks", type=Path, default=None, help="survey-bricks-dr9-north.fits.gz")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    t0 = RI.start()
    a.out.mkdir(parents=True, exist_ok=True)
    t, f = read_inputs(a.truth, a.features)
    x, info = merge_items(t, f)
    x = prepare(x)
    pd.DataFrame([info]).to_csv(a.out / "merge_summary.csv", index=False)
    if a.bricks:
        x["brick_group"] = brick_group(x, a.bricks, a.north_bricks)
    tabs = {"desi_band_counts.csv": band_counts(x), "desi_nobs_pattern.csv": nobs_pattern(x), "desi_tiers.csv": tier_counts(x), "desi_cells.csv": cell_counts(x)}
    if a.bricks:
        tabs["desi_bricks.csv"] = brick_counts(x)
    for name, tb in tabs.items():
        tb.to_csv(a.out / name, index=False)
    items_table(x).to_csv(a.out / "desi_items.csv.gz", index=False, float_format="%.9g")
    RI.write_args(a, ("truth", "features", "bricks", "north_bricks"), t0=t0, note="PREREG_DESI_DR1_BAND_COUNTS_2026-12-06: counts of DESI DR1 list items by DR10 band state")
    return 0


if __name__ == "__main__":
    sys.exit(main())
