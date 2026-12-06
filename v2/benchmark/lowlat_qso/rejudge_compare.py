#!/usr/bin/env python3
"""Compare a re-judgement of the third r-less sample with the committed one (ROADMAP_2026-12-06.md stage 1; PREREG_RLESS_REJUDGE_2026-12-06.md).

    python rejudge_compare.py labels   --old OLD/objects_slim.csv.gz --new NEW/objects_slim.csv.gz --out DIR [--variants none ki_pzq pzr_rc hold hold_ls]
    python rejudge_compare.py verdict  --old OLD_RESULTS_DIR --new NEW_RESULTS_DIR --out DIR
    python rejudge_compare.py identity --a SCRATCH_A --b SCRATCH_B --variants none pzr_rc --out DIR

``labels``    the objects of the two ``dissect_rless_labels.py third`` runs are matched by (region, object_id) -- the id is a counter of one pipeline run, so a match is only
              believed when z_AB, the Legacy Surveys morphology and ``ivar_r`` also agree; the others are counted and listed, never dropped silently.  For every variant: how many
              matched objects changed their primary class (all / r observed / r not observed) and the old -> new class matrix.
``verdict``   ``verdict.csv``, ``rex_composition.csv``, ``costs_control.csv`` and ``qso_destinations_arm_A.csv`` of the two result folders side by side (old, new, new - old).
``identity``  two scratch trees (``SCRATCH/<variant>/<cone>/classified_objects.csv``, e.g. two code versions classifying the same raw files): the tables are compared cell by cell as text,
              so "the same" means byte-equal cells, not "close".  Rows are compared in file order (the pipeline's own order is part of the output).
Nothing is chosen here; the tables are the measurement.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import run_info as RI  # noqa: E402

KEY = ["region", "object_id"]
KNOWN_VARIANTS = ["none", "ki_pzq", "pzr_rc", "hold", "hold_ls"]
CLASSES = ["QSO", "GALAXY", "STAR", "UNKNOWN"]
TABLES = {  # file -> key columns of its rows
    "verdict.csv": ["variant"],
    "rex_composition.csv": ["variant", "z_lo", "z_hi"],
    "costs_control.csv": ["variant"],
    "qso_destinations_arm_A.csv": ["variant"],
}


def match_objects(old: pd.DataFrame, new: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(matched rows with ``_old``/``_new`` columns, a one-row-per-arm match count table).  A match needs the same key and the same z_AB, morphology and ``ivar_r``."""
    m = old.merge(new, on=KEY, how="outer", suffixes=("_old", "_new"), indicator=True)
    both = m[m["_merge"] == "both"].copy()
    same_z = np.isclose(both.z_ab_old.astype(float), both.z_ab_new.astype(float), rtol=0, atol=1e-6, equal_nan=True)
    same_t = (both.ls_type_old.fillna("-").astype(str) == both.ls_type_new.fillna("-").astype(str)).to_numpy()
    same_r = np.isclose(both.ivar_r_old.astype(float), both.ivar_r_new.astype(float), rtol=1e-9, atol=0, equal_nan=True)
    ok = same_z & same_t & same_r
    arm = m.arm_old.fillna(m.arm_new)
    rows = []
    for name, sel in [("all", np.ones(len(m), bool))] + [(a, (arm == a).to_numpy()) for a in sorted(arm.dropna().unique())]:
        mm = m[sel]
        okk = ok[both.index.isin(mm.index)]
        rows.append(dict(arm=name, n_old=int((mm["_merge"] != "right_only").sum()), n_new=int((mm["_merge"] != "left_only").sum()), n_matched=int(((mm["_merge"] == "both")).sum()),
                         old_only=int((mm["_merge"] == "left_only").sum()), new_only=int((mm["_merge"] == "right_only").sum()), matched_but_fields_differ=int((~okk).sum())))
    return both[ok], pd.DataFrame(rows)


def label_tables(old: pd.DataFrame, new: pd.DataFrame, variants: list[str]) -> dict[str, pd.DataFrame]:
    both, match = match_objects(old, new)
    robs = both.ivar_r_old.astype(float) > 0
    groups = {"all": np.ones(len(both), bool), "r_observed": robs.to_numpy(), "r_not_observed": (~robs).to_numpy()}
    summary, matrix, by_arm = [], [], []
    arm = both.arm_old.fillna(both.arm_new).astype(str)
    for v in variants:
        a, b = both[f"{v}_old"].astype(str), both[f"{v}_new"].astype(str)
        for an in sorted(arm.unique()):  # the same count by arm (A_rless / B_control) and by whether r was observed
            for g in ("r_observed", "r_not_observed"):
                sel = ((arm == an) & (robs if g == "r_observed" else ~robs)).to_numpy()
                n, ch = int(sel.sum()), int((a[sel] != b[sel]).sum())
                by_arm.append(dict(variant=v, arm=an, group=g, n_matched=n, n_changed=ch, frac_changed=(ch / n if n else np.nan)))
        for g, sel in groups.items():
            n, ch = int(sel.sum()), int((a[sel] != b[sel]).sum())
            summary.append(dict(variant=v, group=g, n_matched=n, n_changed=ch, frac_changed=(ch / n if n else np.nan)))
            ct = pd.crosstab(a[sel], b[sel])
            for o in ct.index:
                for c in ct.columns:
                    if ct.at[o, c]:
                        matrix.append(dict(variant=v, group=g, old_class=o, new_class=c, n=int(ct.at[o, c])))
    return {"match.csv": match, "label_change_summary.csv": pd.DataFrame(summary), "label_change_by_arm.csv": pd.DataFrame(by_arm), "label_change_matrix.csv": pd.DataFrame(matrix)}


def side_by_side(old: pd.DataFrame, new: pd.DataFrame, keys: list[str]) -> pd.DataFrame:
    """One row per key; every non-key column as ``col_old`` / ``col_new`` and, where both are numbers, ``col_delta`` = new - old."""
    m = old.merge(new, on=keys, how="outer", suffixes=("_old", "_new"))
    cols = [c for c in old.columns if c not in keys and c in new.columns]
    out = m[keys].copy()
    for c in cols:
        out[f"{c}_old"], out[f"{c}_new"] = m[f"{c}_old"], m[f"{c}_new"]
        o, n = pd.to_numeric(m[f"{c}_old"], errors="coerce"), pd.to_numeric(m[f"{c}_new"], errors="coerce")
        if o.notna().any() and n.notna().any() and m[f"{c}_old"].dtype != bool:
            out[f"{c}_delta"] = n - o
    return out


def identity_tables(a: Path, b: Path, variants: list[str]) -> dict[str, pd.DataFrame]:
    rows = []
    for v in variants:
        regions = sorted({p.parent.name for p in (a / v).glob("*/classified_objects.csv")} | {p.parent.name for p in (b / v).glob("*/classified_objects.csv")})
        for r in regions:
            pa, pb = a / v / r / "classified_objects.csv", b / v / r / "classified_objects.csv"
            if not (pa.exists() and pb.exists()):
                rows.append(dict(variant=v, region=r, rows_a=np.nan, rows_b=np.nan, same_columns=False, rows_differing=np.nan, cells_differing=np.nan, columns_differing="", note="missing on one side"))
                continue
            x, y = (pd.read_csv(p, dtype=str, keep_default_na=False, low_memory=False) for p in (pa, pb))
            same_cols = list(x.columns) == list(y.columns)
            if same_cols and len(x) == len(y):
                d = x.to_numpy() != y.to_numpy()
                bad = d.any(axis=1)
                rows.append(dict(variant=v, region=r, rows_a=len(x), rows_b=len(y), same_columns=True, rows_differing=int(bad.sum()), cells_differing=int(d.sum()),
                                 columns_differing=";".join(sorted(x.columns[d.any(axis=0)])), note=""))
            else:
                rows.append(dict(variant=v, region=r, rows_a=len(x), rows_b=len(y), same_columns=same_cols, rows_differing=np.nan, cells_differing=np.nan, columns_differing="",
                                 note="different shape" if same_cols else "different columns"))
    by = pd.DataFrame(rows)
    summ = []
    for v, g in by.groupby("variant", sort=False):
        cols = sorted({c for s in g.columns_differing for c in str(s).split(";") if c})
        summ.append(dict(variant=v, regions=len(g), regions_identical=int(((g.rows_differing == 0) & g.same_columns).sum()), rows=int(g.rows_a.sum()),
                         rows_differing=int(g.rows_differing.sum()), cells_differing=int(g.cells_differing.sum()), regions_not_comparable=int(g.rows_differing.isna().sum()), columns_differing=";".join(cols)))
    return {"identity_by_region.csv": by, "identity_summary.csv": pd.DataFrame(summ)}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for n in ("labels", "verdict", "identity"):
        p = sub.add_parser(n)
        p.add_argument("--out", type=Path, required=True)
    for n in ("labels", "verdict"):
        sub.choices[n].add_argument("--old", type=Path, required=True)
        sub.choices[n].add_argument("--new", type=Path, required=True)
    sub.choices["labels"].add_argument("--variants", nargs="+", default=KNOWN_VARIANTS)
    sub.choices["identity"].add_argument("--a", type=Path, required=True)
    sub.choices["identity"].add_argument("--b", type=Path, required=True)
    sub.choices["identity"].add_argument("--variants", nargs="+", default=["none", "pzr_rc"])
    a = ap.parse_args()
    t0 = RI.start()
    a.out.mkdir(parents=True, exist_ok=True)
    if a.cmd == "labels":
        old, new = (pd.read_csv(p, low_memory=False) for p in (a.old, a.new))
        tables = label_tables(old, new, [v for v in a.variants if v in old.columns and v in new.columns])
    elif a.cmd == "verdict":
        tables = {f"{f[:-4]}_compare.csv": side_by_side(pd.read_csv(a.old / f), pd.read_csv(a.new / f), k) for f, k in TABLES.items()}
    else:
        tables = identity_tables(a.a, a.b, a.variants)
    for name, t in tables.items():
        t.to_csv(a.out / name, index=False)
        with pd.option_context("display.width", 220, "display.max_columns", 30, "display.max_rows", 40):
            print(f"--- {name}\n{t.head(40).to_string(index=False)}")
    RI.write_args(a, t0=t0)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
