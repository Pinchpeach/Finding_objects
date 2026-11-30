#!/usr/bin/env python3
"""Variants of the ambiguity rules against the baseline on the COSMOS2020 association truth: rates, exchange table, intervals (2.61.7).

    python compare_variants.py --measure DIR --variants base same_nearest ... --out OUT [--fields deep_cosmos_1,...]

``DIR/<variant>/`` is the output of ``association_truth/measure_association.py`` for that variant (``rows_<v>.csv.gz``,
``false_missed_<v>.csv``, ``structure_<v>.csv``, ``fragments_<v>.csv``, ``per_field_<v>.json``).

Since 2.62.14 the tables that compare variants are made only of the readings that do not move when the ANCHOR of an object changes (``association_truth/METRICS.md``; the rule is
``association_truth/metric_names.py``, which this tool runs on its own output): the class of the object a row sits in (``right_object`` / ``wrong_object`` / ``unidentified``: the object holds an
acceptable counterpart / holds another truth source / holds none), and ``shared`` (the row's object holds a counterpart another object holds too: a fragment) and ``displaced`` (the row's object
holds none while another object does).  They need the per-row columns ``own_read`` / ``shared`` / ``displaced`` that ``measure_association.py`` writes since 2.62.14; a measurement made before
has none and gets only the ``*_legacy.csv`` files.  Written:

  rates.csv       per variant and catalogue (AllWISE, 2MASS, GALEX): rows with an expected counterpart and the share of them in a right / wrong / no-truth object (Wilson interval of the
                  right share, pooled over the fields), the rows ``shared`` and ``displaced``
  exchange.csv    against the first variant (the baseline), row by row: how many rows moved from one object class to another (``<from>_to_<to>``, three classes), rows that became (``_added``) / stopped being
                  (``_removed``) ``shared`` or ``displaced``, and the net change of each of the five readings over all paired rows
  paired.csv      the paired change of each reading in percentage points of the rows with an expected counterpart, with a field-bootstrap 95 % interval (the fields are the unit of
                  independence; the same fields in both variants)
  structure.csv   objects, merged objects (two truth sources more than 1'' / 2'' apart), truth sources with an extra one-catalogue top-level object (fragments) and the extra objects
  rates_legacy.csv, exchange_legacy.csv, paired_legacy.csv
                  the tables of 2.61.7 - 2.62.13 (joined / correct / false / missed, the exchange of joined rows, the change of the false and missed rates).  They move with the anchor of an
                  object (``missed`` turns into ``correct`` when a row anchors or joins), so a decision is not made from them; kept for the history and for the old results
"""

from __future__ import annotations

import sys

import argparse
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

CATS = ["AllWISE", "2MASS PSC", "GALEX AIS"]


def wilson(k, n, z=1.96):
    if n == 0:
        return (math.nan, math.nan)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (100 * (c - h), 100 * (c + h))


def rows_of(d: Path, v: str, fields) -> pd.DataFrame:
    r = pd.read_csv(d / v / f"rows_{v}.csv.gz", low_memory=False)
    return r[r.field.isin(fields)] if fields else r


def per_field_counts(r: pd.DataFrame, cat: str) -> pd.DataFrame:
    x = r[(r.catalog == cat) & r.outcome.isin(["correct", "false", "unknown", "missed", "rightly_alone"])]
    g = x.groupby("field").outcome.value_counts().unstack(fill_value=0)
    for c in ("correct", "false", "unknown", "missed", "rightly_alone"):
        if c not in g:
            g[c] = 0
    g["joined"] = g.correct + g.false + g.unknown
    g["known"] = g.correct + g.false
    g["unjoined"] = g.missed + g.rightly_alone
    return g


def rates(r: pd.DataFrame, cat: str) -> dict:
    g = per_field_counts(r, cat).sum()
    lo_f, hi_f = wilson(g.false, g.known)
    lo_m, hi_m = wilson(g.missed, g.unjoined)
    return dict(rows=int(g.joined + g.unjoined), joined=int(g.joined), correct=int(g.correct), false=int(g.false), unknown=int(g.unknown), missed=int(g.missed),
                false_pct=round(100 * g.false / g.known, 3) if g.known else math.nan, false_ci=f"{lo_f:.2f}-{hi_f:.2f}",
                missed_pct=round(100 * g.missed / g.unjoined, 3) if g.unjoined else math.nan, missed_ci=f"{lo_m:.2f}-{hi_m:.2f}")  # fmt: skip


def boot_paired(rb: pd.DataFrame, rv: pd.DataFrame, cat: str, n=4000, seed=1):
    a, b = per_field_counts(rb, cat), per_field_counts(rv, cat)
    f = sorted(set(a.index) & set(b.index))
    a, b = a.loc[f], b.loc[f]
    rng = np.random.default_rng(seed)

    def stat(idx):
        x, y = a.iloc[idx].sum(), b.iloc[idx].sum()
        with np.errstate(invalid="ignore", divide="ignore"):
            return (100 * (y.false / y.known - x.false / x.known), 100 * (y.missed / y.unjoined - x.missed / x.unjoined))

    est = stat(np.arange(len(f)))
    s = np.array([stat(rng.integers(0, len(f), len(f))) for _ in range(n)])
    return est, np.nanpercentile(s, [2.5, 97.5], axis=0)


def exchange(rb: pd.DataFrame, rv: pd.DataFrame, cat: str) -> dict:
    cols = ["field_row", "joined", "outcome"]
    b = rb[rb.catalog == cat][cols]
    v = rv[rv.catalog == cat][cols]
    m = b.merge(v, on="field_row", suffixes=("_b", "_v"))
    new = m[~m.joined_b & m.joined_v]
    lost = m[m.joined_b & ~m.joined_v]
    out = dict(newly_joined=len(new), new_correct=int((new.outcome_v == "correct").sum()), new_false=int((new.outcome_v == "false").sum()),
               new_unknown=int((new.outcome_v == "unknown").sum()), unjoined_now=len(lost), lost_correct=int((lost.outcome_b == "correct").sum()),
               lost_false=int((lost.outcome_b == "false").sum()), lost_unknown=int((lost.outcome_b == "unknown").sum()))  # fmt: skip
    # rows joined in both runs whose outcome changed (joined to another object): left out until the Codex review of 2.61.8, so the
    # net counts were not the real net change (GALEX same_nearest: false 80 -> 79 in rates.csv, net_false 0 here)
    both = m[m.joined_b & m.joined_v & (m.outcome_b != m.outcome_v)]
    out.update(switched=len(both), switched_to_correct=int((both.outcome_v == "correct").sum()), switched_to_false=int((both.outcome_v == "false").sum()),
               switched_from_correct=int((both.outcome_b == "correct").sum()), switched_from_false=int((both.outcome_b == "false").sum()))  # fmt: skip
    # net change over every paired row: (joined with this outcome in the variant) - (in the base)
    for k in ("correct", "false", "unknown"):
        out[f"net_{k}"] = int(((m.outcome_v == k) & m.joined_v).sum() - ((m.outcome_b == k) & m.joined_b).sum())
    return out


OWN = ("right_object", "wrong_object", "unidentified")
READINGS = OWN + ("shared", "displaced")


def has_own_read(r: pd.DataFrame) -> bool:
    """The per-row classes of 2.62.14 are in the rows file (an older measurement has none and cannot give the anchor independent tables)."""
    return {"own_read", "shared", "displaced"} <= set(r.columns)


def per_field_readings(r: pd.DataFrame, cat: str) -> pd.DataFrame:
    """Per field: rows with an expected counterpart by the class of their object, and the ``shared`` / ``displaced`` rows."""
    x = r[(r.catalog == cat) & r.own_read.isin(OWN)]
    g = x.groupby("field").own_read.value_counts().unstack(fill_value=0)
    for c in OWN:
        if c not in g:
            g[c] = 0
    g = g[list(OWN)]
    g["shared"] = x.groupby("field").shared.sum()
    g["displaced"] = x.groupby("field").displaced.sum()
    g["with_expected"] = g[list(OWN)].sum(axis=1)
    return g.astype(int)


def rates_invariant(r: pd.DataFrame, cat: str) -> dict:
    g = per_field_readings(r, cat).sum()
    n = int(g.with_expected)
    lo, hi = wilson(g.right_object, n)
    out = dict(with_expected=n)
    for k in OWN:
        out[k] = int(g[k])
        out[f"{k}_pct"] = round(100 * g[k] / n, 3) if n else math.nan
    out["right_object_ci"] = f"{lo:.2f}-{hi:.2f}"
    out["shared"], out["displaced"] = int(g.shared), int(g.displaced)
    return out


def boot_paired_invariant(rb: pd.DataFrame, rv: pd.DataFrame, cat: str, n=4000, seed=1):
    """Change of each reading in percentage points of the rows with an expected counterpart (variant - base) and its field-bootstrap 95 % interval."""
    a, b = per_field_readings(rb, cat), per_field_readings(rv, cat)
    f = sorted(set(a.index) & set(b.index))
    a, b = a.loc[f], b.loc[f]
    rng = np.random.default_rng(seed)

    def stat(idx):
        x, y = a.iloc[idx].sum(), b.iloc[idx].sum()
        return [100 * (y[k] - x[k]) / x.with_expected if x.with_expected else math.nan for k in READINGS]

    est = stat(np.arange(len(f)))
    s = np.array([stat(rng.integers(0, len(f), len(f))) for _ in range(n)])
    return est, np.nanpercentile(s, [2.5, 97.5], axis=0)


def exchange_invariant(rb: pd.DataFrame, rv: pd.DataFrame, cat: str) -> dict:
    """Row by row (rows with an expected counterpart in both runs): the move between the three object classes, and the rows that became / stopped being shared or displaced."""
    key = ["field", "field_row"] if "field" in rb and "field" in rv else ["field_row"]  # a detection id is only unique within its field
    cols = key + ["own_read", "shared", "displaced"]
    b = rb[(rb.catalog == cat) & rb.own_read.isin(OWN)][cols]
    v = rv[(rv.catalog == cat) & rv.own_read.isin(OWN)][cols]
    m = b.merge(v, on=key, suffixes=("_b", "_v"))
    out = dict(paired_rows=len(m))
    for x in OWN:
        for y in OWN:
            if x != y:
                out[f"{x}_to_{y}"] = int(((m.own_read_b == x) & (m.own_read_v == y)).sum())
    for k in ("shared", "displaced"):
        out[f"{k}_added"] = int(((m[f"{k}_b"] == 0) & (m[f"{k}_v"] == 1)).sum())
        out[f"{k}_removed"] = int(((m[f"{k}_b"] == 1) & (m[f"{k}_v"] == 0)).sum())
    for k in OWN:
        out[f"d_{k}"] = int((m.own_read_v == k).sum() - (m.own_read_b == k).sum())
    for k in ("shared", "displaced"):
        out[f"d_{k}"] = int(m[f"{k}_v"].sum() - m[f"{k}_b"].sum())
    return out


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # benchmark/: run_info
import run_info as RI  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "association_truth"))
import metric_names as MN  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--measure", type=Path, required=True)
    ap.add_argument("--variants", nargs="+", required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--fields", default="")
    ap.add_argument("--boot", type=int, default=4000, help="field-bootstrap resamples of the paired intervals")
    a = ap.parse_args()
    t0 = RI.start()
    fields = [f for f in a.fields.split(",") if f]
    a.out.mkdir(parents=True, exist_ok=True)
    R = {v: rows_of(a.measure, v, fields) for v in a.variants}
    base = a.variants[0]
    rt, ex, pr, st = [], [], [], []  # the legacy tables (joined / correct / false / missed)
    ri, ei, pi = [], [], []  # the anchor independent tables (2.62.14)
    invariant = all(has_own_read(r) for r in R.values())
    if not invariant:
        print("the rows files have no own_read / shared / displaced (measure_association.py before 2.62.14): only the *_legacy.csv tables are written; re-run measure_association.py", file=sys.stderr)
        # the anchor independent tables of an earlier run in the same folder would sit next to this run's legacy tables under names that promise the new readings (Codex review
        # of 2.62.14): they are removed, so the folder holds only what this run wrote
        for name in ("rates", "exchange", "paired"):
            stale = a.out / f"{name}.csv"
            if stale.exists():
                stale.unlink()
                print(f"removed {stale}: a table of an earlier run that this run does not write", file=sys.stderr)
    for v in a.variants:
        for c in CATS:
            rt.append(dict(variant=v, catalog=c, **rates(R[v], c)))
            if invariant:
                ri.append(dict(variant=v, catalog=c, **rates_invariant(R[v], c)))
            if v != base:
                ex.append(dict(variant=v, catalog=c, **exchange(R[base], R[v], c)))
                est, ci = boot_paired(R[base], R[v], c, n=a.boot)
                pr.append(dict(variant=v, catalog=c, d_false_pp=round(est[0], 3), d_false_ci=f"{ci[0][0]:.3f} to {ci[1][0]:.3f}", d_missed_pp=round(est[1], 3),
                               d_missed_ci=f"{ci[0][1]:.3f} to {ci[1][1]:.3f}"))  # fmt: skip
                if invariant:
                    ei.append(dict(variant=v, catalog=c, **exchange_invariant(R[base], R[v], c)))
                    e2, ci2 = boot_paired_invariant(R[base], R[v], c, n=a.boot)
                    pi.append(dict(variant=v, catalog=c, **{f"d_{k}_pp": round(e2[i], 3) for i, k in enumerate(READINGS)}, **{f"d_{k}_ci": f"{ci2[0][i]:.3f} to {ci2[1][i]:.3f}" for i, k in enumerate(READINGS)}))  # fmt: skip
        s = pd.read_csv(a.measure / v / f"structure_{v}.csv")
        s = s[s.field.isin(fields)] if fields else s
        row = dict(variant=v, fields=len(s), objects=int(s.n_objects.sum()), merged_gt1=int(s.merged_objects_gt1.sum()), merged_gt2=int(s.merged_objects_gt2.sum()))
        f_fr = a.measure / v / f"fragments_{v}.csv"  # only from a full pipeline run (objects_summary.csv)
        if f_fr.exists():
            fr = pd.read_csv(f_fr)
            fr = fr[fr.field.isin(fields)] if fields else fr
            row.update(top_level_objects=int(fr.top_level_objects.sum()), truth_sources=int(fr.truth_sources.sum()), truth_with_fragments=int(fr.truth_with_fragments.sum()),
                       extra_fragment_objects=int(fr.extra_fragment_objects.sum()))  # fmt: skip
        st.append(row)
    tables = [("rates_legacy", rt), ("exchange_legacy", ex), ("paired_legacy", pr), ("structure", st)]
    if invariant:
        tables = [("rates", ri), ("exchange", ei), ("paired", pi)] + tables
    for name, rows in tables:
        df = pd.DataFrame(rows)
        if not name.endswith("_legacy"):
            MN.check(df.columns, f"compare_variants {name}.csv")
        df.to_csv(a.out / f"{name}.csv", index=False)
        if not name.endswith("_legacy"):
            with pd.option_context("display.width", 250, "display.max_columns", 30):
                print(f"== {name}\n{df.to_string(index=False)}")
    RI.write_args(a, t0=t0)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
