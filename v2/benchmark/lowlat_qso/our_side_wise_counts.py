#!/usr/bin/env python3
"""How many objects could the Legacy Surveys forced W1/W2 photometry fill?  Counts only (OURSIDE_SPEC_2026-12-08.md, "추가 1"), offline.

    python our_side_wise_counts.py --truth sdss_sky/truth.csv --manifest sdss_sky/manifest.csv --catalog-root sdss_sky/catalog_features --out DIR

Per scope (``g_none_highb``, ``highb``) x truth class x LS r bin (and the cell as a whole): the number of objects with a stored AllWISE row, with W1mag and W2mag both finite,
with a Legacy Surveys forced-photometry flux and ``ivar > 0`` in W1 / W2 / both, with a usable one (``flux > 0`` and ``ivar > 0``, the condition of ``ls_forced_wise``), the same
numbers for the objects *without* a stored AllWISE row, and the S/N (``flux * sqrt(ivar)``) distribution of those.  It reads no label table and no list material, writes no W1-W2 colour and no
magnitude distribution, and opens nothing else than the sky benchmark files (the object table is the one of ``our_side_experiments.build``).

"AllWISE row" means a row of the stored ``allwise_trd`` table, not the result of the pipeline's association: the pipeline drops rows that fail its association rules, so its "no AllWISE row" set is
at least as large as the one counted here (these numbers are a lower bound of what the forced photometry could fill)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
import our_side_experiments as O  # noqa: E402
import run_info as RI  # noqa: E402
import score_m2 as SM  # noqa: E402

SCOPES = ("g_none_highb", "highb")
LS_COLUMNS = ("flux_w1", "flux_w2", "flux_ivar_w1", "flux_ivar_w2")
BANDS = ("w1", "w2")
R_CELLS = [*O.BIN_ORDER["r_fine"], "all"]
COUNT_COLUMNS = ("allwise_row", "allwise_w1w2_finite", "ivar_w1", "ivar_w2", "ivar_both", "usable_w1", "usable_w2", "usable_both")


def nearest_rows(df: pd.DataFrame) -> pd.DataFrame:
    """One row per ``benchmark_id``: the smallest ``_sep_arcsec`` (a missing one comes last) -- the rule of ``our_side_experiments.ls_r``, so the r bin and the WISE values are of the same LS row."""
    d = df.assign(benchmark_id=df["benchmark_id"].astype(str))
    d["_sep"] = pd.to_numeric(d.get("_sep_arcsec"), errors="coerce").fillna(np.inf)
    return d.sort_values(["benchmark_id", "_sep"], kind="mergesort").drop_duplicates("benchmark_id")


def add_wise_flags(out: pd.DataFrame) -> pd.DataFrame:
    """Per band: ``has_ivar`` (flux and ivar finite, ``ivar > 0``), ``usable`` (also ``flux > 0``: the condition of ``ls_forced_wise``) and the S/N ``flux * sqrt(ivar)`` where there is an ivar."""
    out = out.copy()
    for b in BANDS:
        f, iv = pd.to_numeric(out[f"flux_{b}"], errors="coerce"), pd.to_numeric(out[f"flux_ivar_{b}"], errors="coerce")
        out[f"has_ivar_{b}"] = np.isfinite(f) & np.isfinite(iv) & (iv > 0)
        out[f"usable_{b}"] = out[f"has_ivar_{b}"] & (f > 0)
        out[f"snr_{b}"] = np.where(out[f"has_ivar_{b}"], f * np.sqrt(iv.where(iv > 0, np.nan)), np.nan)
    return out


def wise_frame(frame: pd.DataFrame, root: Path) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """The object table of ``our_side_experiments.build`` with the AllWISE and LS forced-photometry flags; also the stored AllWISE nearest-row table and the LS columns present."""
    aw_all = pd.read_csv(root / "allwise_trd.csv.gz", usecols=lambda c: c in ("benchmark_id", "W1mag", "W2mag", "_sep_arcsec"), dtype={"benchmark_id": str}, low_memory=False)
    ls_all = pd.read_csv(root / "desi_legacy_trd.csv.gz", usecols=lambda c: c in ("benchmark_id", "_sep_arcsec", *LS_COLUMNS), dtype={"benchmark_id": str}, low_memory=False)
    for c in ("W1mag", "W2mag", "_sep_arcsec"):  # an older table without a column: every value of it is missing
        if c not in aw_all.columns:
            aw_all[c] = np.nan
    aw = nearest_rows(aw_all)
    aw = aw.assign(aw_finite=np.isfinite(pd.to_numeric(aw["W1mag"], errors="coerce")) & np.isfinite(pd.to_numeric(aw["W2mag"], errors="coerce")))
    out = frame.merge(aw[["benchmark_id", "aw_finite", "_sep_arcsec"]].rename(columns={"_sep_arcsec": "aw_sep"}), on="benchmark_id", how="left")
    out["aw_row"] = out["aw_finite"].notna()
    out["aw_finite"] = out["aw_finite"].fillna(False).astype(bool)
    ls = nearest_rows(ls_all)
    for c in LS_COLUMNS:
        ls[c] = pd.to_numeric(ls[c], errors="coerce") if c in ls.columns else np.nan
    out = out.merge(ls[["benchmark_id", *LS_COLUMNS]].assign(ls_row=True), on="benchmark_id", how="left")
    out["ls_row"] = out["ls_row"].fillna(False).astype(bool)
    out = add_wise_flags(out)
    return out, aw, ls_all


def scope_cells(frame: pd.DataFrame):
    for scope in SCOPES:
        sm = O.scope_mask(frame, scope)
        for cls in O.CLASSES:
            for rb in R_CELLS:
                m = sm & (frame["truth_class"] == cls)
                if rb != "all":
                    m = m & (frame["r_fine"] == rb)
                yield scope, cls, rb, m


def counts_table(f: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for scope, cls, rb, m in scope_cells(f):
        base = dict(scope=scope, truth_class=cls, r_bin=rb)
        for prefix, mm in (("", m), ("noaw_", m & ~f["aw_row"])):
            vals = dict(n=int(mm.sum()), allwise_row=int((mm & f["aw_row"]).sum()), allwise_w1w2_finite=int((mm & f["aw_finite"]).sum()),
                        ivar_w1=int((mm & f["has_ivar_w1"]).sum()), ivar_w2=int((mm & f["has_ivar_w2"]).sum()), ivar_both=int((mm & f["has_ivar_w1"] & f["has_ivar_w2"]).sum()),
                        usable_w1=int((mm & f["usable_w1"]).sum()), usable_w2=int((mm & f["usable_w2"]).sum()), usable_both=int((mm & f["usable_w1"] & f["usable_w2"]).sum()))
            if prefix:  # the objects without a stored AllWISE row: n and the LS counts (the AllWISE ones are zero by definition)
                base.update({"noaw_n": vals["n"], **{f"noaw_{k}": vals[k] for k in COUNT_COLUMNS if not k.startswith("allwise")}})
            else:
                base.update(vals)
        rows.append(base)
    cols = ["scope", "truth_class", "r_bin", "n", *COUNT_COLUMNS, "noaw_n", *[f"noaw_{k}" for k in COUNT_COLUMNS if not k.startswith("allwise")]]
    return pd.DataFrame(rows)[cols]


def snr_table(f: pd.DataFrame, min_cell: int = SM.MIN_CELL) -> pd.DataFrame:
    """S/N = flux * sqrt(ivar) of the objects without a stored AllWISE row that have ``ivar > 0`` in the band; counts only below ``min_cell``."""
    rows = []
    for scope, cls, rb, m in scope_cells(f):
        for b in BANDS:
            mm = m & ~f["aw_row"] & f[f"has_ivar_{b}"]
            n = int(mm.sum())
            row = dict(scope=scope, truth_class=cls, r_bin=rb, band=b, n=n)
            if n >= min_cell:
                s, fl = f.loc[mm, f"snr_{b}"], f.loc[mm, f"flux_{b}"]
                row.update(p10=float(np.percentile(s, 10)), p50=float(np.percentile(s, 50)), p90=float(np.percentile(s, 90)),
                           share_gt2=float((s > 2).mean()), share_gt3=float((s > 3).mean()), share_gt5=float((s > 5).mean()), share_flux_le0=float((fl <= 0).mean()), status="ok")
            else:
                row.update(p10=np.nan, p50=np.nan, p90=np.nan, share_gt2=np.nan, share_gt3=np.nan, share_gt5=np.nan, share_flux_le0=np.nan, status="not judgeable (n < %d)" % min_cell)
            rows.append(row)
    return pd.DataFrame(rows)[["scope", "truth_class", "r_bin", "band", "n", "p10", "p50", "p90", "share_gt2", "share_gt3", "share_gt5", "share_flux_le0", "status"]]


def columns_table(f: pd.DataFrame, ls_all: pd.DataFrame) -> pd.DataFrame:
    """(d): are the four LS forced-photometry columns in the stored table, and for how many train objects are they finite / positive."""
    rows = []
    for c in LS_COLUMNS:
        present = c in ls_all.columns
        v = f[c] if present and c in f.columns else pd.Series(np.nan, index=f.index)
        rows.append(dict(column=c, present_in_stored_table=bool(present), n_train=int(len(f)), n_train_with_ls_row=int(f["ls_row"].sum()),
                         n_finite=int(np.isfinite(v).sum()), n_gt0=int((v > 0).sum())))
    return pd.DataFrame(rows)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--truth", type=Path, required=True)
    ap.add_argument("--manifest", type=Path, required=True)
    ap.add_argument("--catalog-root", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    O.refuse_list_paths(a.truth, a.manifest, a.catalog_root, a.out)
    t0 = RI.start()
    a.out.mkdir(parents=True, exist_ok=True)
    manifest = pd.read_csv(a.manifest, dtype={"benchmark_id": str})
    truth = pd.read_csv(a.truth, usecols=["benchmark_id", "truth_class", "gal_b", "dec", "z"], dtype={"benchmark_id": str})
    frame = O.build(manifest, truth, a.catalog_root)
    f, aw, ls_all = wise_frame(frame, a.catalog_root)
    counts_table(f).to_csv(a.out / "wise_counts.csv", index=False)
    snr_table(f).to_csv(a.out / "wise_snr.csv", index=False)
    columns_table(f, ls_all).to_csv(a.out / "wise_columns.csv", index=False)
    sep = f.loc[f["aw_row"], "aw_sep"].astype(float)
    sep_info = dict(n=int(sep.notna().sum()))
    if sep.notna().any():
        sep_info.update({f"p{p}": float(np.percentile(sep.dropna(), p)) for p in (50, 90, 99)}, max=float(sep.max()))
    info = dict(n_train=int(len(f)), n_with_stored_allwise_row=int(f["aw_row"].sum()), min_cell=SM.MIN_CELL, allwise_nearest_row_sep_arcsec=sep_info)
    (a.out / "wise_info.json").write_text(json.dumps(info, indent=1, sort_keys=True) + "\n")
    RI.write(a.out, inputs=[a.truth, a.manifest, a.catalog_root], t0=t0, note="LS forced W1/W2 counts (OURSIDE_SPEC_2026-12-08.md, addendum 1); no label table opened")
    print(json.dumps(info, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
