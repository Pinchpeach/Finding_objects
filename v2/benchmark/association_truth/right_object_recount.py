#!/usr/bin/env python3
"""Association variants counted with the metrics of METRICS.md, on any split of the deep COSMOS fields (2.62.7, task "러").

    python right_object_recount.py --root DIR --variants base file position same nearest same_nearest floored --out OUT [--base base]

``--root``  holds, per variant ``V``: ``meas_V/per_field_V.json`` (``measure_association.py``; one record per field, the catalogue counts of ``measure_field``).
Splits (the fields are the 26 deep COSMOS fields; the numbers of a split are SUMS of the field counts, the unit of independence is the field):

* ``cal9`` / ``conf17``  COSMOS fields 1-9 / 10-26: the calibration and the confirmation of the 2.61.8 study (``association_ambiguity``; the +46 / +32 claim is the confirmation);
* ``cal15`` / ``test11`` the split of ``fields_split.csv`` fixed for 2.60.9 (name hash; ``measure_association.py``'s "calibration" and "test");
* ``all26``.

Written (``OUT``):
* ``recount_counts.csv``  per variant, split and catalogue: rows, with_expected, matched, correct, false, unknown, missed, rightly_alone, alone_identified / alone_wrong / alone_unidentified, right_object (= correct + alone_identified), wrong_object (= false + alone_wrong), unidentified (= unknown + alone_unidentified), shared (own object holds a counterpart another object holds too: a fragment), displaced (own object holds none, another does) and the shifted-control counts
                          (``shift_false`` = joined to an object anchored by an unshifted catalogue, the 2.49.0 reading; ``shift_any`` = the object holds any unshifted row, anchor independent);
* ``recount_delta.csv``   the same against the base variant: delta of each count, the share of the change in ``correct`` that is only relabelling (``-d_alone_identified / d_correct``), the rates and
                          their change, and a field-bootstrap 95 % interval (2000 resamples of the fields of the split, seed 1) of the change in the five anchor independent readings per 100 rows with an
                          expected counterpart.  Since 2.62.14 the changes of the counts that move with the anchor are written as ``d_correct_legacy``, ``d_missed_legacy``, ``d_alone_identified_legacy``, ... and
                          the rates ``missed_pct_legacy``, ``false_pct_of_matched_known_legacy``, ``shifted_false_pct_legacy`` (``metric_names.py`` checks both files).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import run_info as RI  # noqa: E402

sys.path.insert(0, str(HERE))
import metric_names as MN  # noqa: E402

CATS = ("AllWISE", "GALEX AIS", "2MASS PSC")
# The readings a variant comparison may be concluded from: the ones METRICS.md marks as independent of who anchors an object (a test keeps the two in step).  The tables also carry
# correct / missed / rightly_alone / shifted_false_pct, which DO move with the anchor, only as side columns and for the relabel share.
HEADLINE = ("right_object", "wrong_object", "unidentified", "shared", "displaced", "shifted_any_pct")
COUNTS = ("rows", "no_expected", "matched", "correct", "false", "unknown", "missed", "rightly_alone", "alone_identified", "alone_wrong", "alone_unidentified", "shared", "displaced", "shift_rows", "shift_false", "shift_any")


SHIFT = ("shift_rows", "shift_false", "shift_any")  # only when the shifted-catalogue copy was measured
LEGACY_COUNTS = frozenset({"matched", "correct", "false", "unknown", "missed", "rightly_alone", "alone_identified", "shift_false"})  # the counts whose change moves with the anchor (METRICS.md)


def field_table(root: Path, variant: str) -> pd.DataFrame:
    """Per field and catalogue the counts of ``measure_association.py``.  A count the measurement does not have is NOT read as 0 (Codex review of 2.62.10): a measurement
    made before ``alone_*`` / ``shared`` / ``displaced`` existed would report no fragments and turn right_object into the anchor-dependent ``correct``.  A missing
    required count stops the tool with the name of the folder to re-measure; the shift counts, which exist only with a shifted copy, stay missing (NaN)."""
    recs = json.loads((root / f"meas_{variant}" / f"per_field_{variant}.json").read_text())
    rows = []
    for r in recs:
        for c in CATS:
            if c in r:
                missing = [k for k in COUNTS if k not in r[c] and k not in SHIFT]
                if missing:
                    raise SystemExit(f"meas_{variant} {r['field']} {c}: the measurement has no {', '.join(missing)}; re-run measure_association.py (2.62.10) on this variant")
                rows.append({"variant": variant, "field": r["field"], "catalog": c, **{k: r[c].get(k, float("nan")) for k in COUNTS}})
    return pd.DataFrame(rows)


def split_fields(fields: list[str], split_csv: Path) -> dict[str, list[str]]:
    num = {f: int(f.rsplit("_", 1)[1]) for f in fields}
    sp = pd.read_csv(split_csv).set_index("name").split
    return {"cal9": [f for f in fields if num[f] <= 9], "conf17": [f for f in fields if num[f] >= 10],
            "cal15": [f for f in fields if sp.get(f) == "calibration"], "test11": [f for f in fields if sp.get(f) == "test"], "all26": list(fields)}  # fmt: skip


def totals(t: pd.DataFrame) -> pd.DataFrame:
    g = t.groupby(["variant", "catalog"])[list(COUNTS)].sum(min_count=1).reset_index()  # min_count: a count missing in every field stays missing
    g["with_expected"] = g.rows - g.no_expected
    # the anchor independent reading (review of 2.62.7): the row sits in an object that holds an acceptable counterpart, joined (correct) or as the anchor (alone_identified)
    g["right_object"] = g.correct + g.alone_identified
    g["wrong_object"] = g["false"] + g.alone_wrong
    g["unidentified"] = g.unknown + g.alone_unidentified
    return g


def rates(g: pd.DataFrame) -> pd.DataFrame:
    g = g.copy()
    g["right_object_pct"] = (100 * g.right_object / g.with_expected).round(2)
    # 2.62.14: the three rates that move with the anchor keep their old reading for the history under the suffix _legacy (metric_names.py); a comparison is not made from them
    g["missed_pct_legacy"] = (100 * g.missed / g.with_expected).round(2)
    g["false_pct_of_matched_known_legacy"] = (100 * g.false / (g.correct + g.false)).round(2)
    g["shifted_false_pct_legacy"] = (100 * g.shift_false / g.shift_rows).round(2)
    g["shifted_any_pct"] = (100 * g.shift_any / g.shift_rows).round(2)
    return g


def bootstrap(per: pd.DataFrame, base: str, variant: str, cat: str, n: int = 2000, seed: int = 1) -> dict:
    """Field-level bootstrap of the change in the five anchor independent readings (per 100 rows with an expected counterpart) of ``variant`` against ``base`` (2.62.14: ``missed``, which
    moves with the anchor, is no longer bootstrapped; ``shared`` and ``displaced`` are)."""
    a = per[(per.variant == base) & (per.catalog == cat)].set_index("field")
    b = per[(per.variant == variant) & (per.catalog == cat)].set_index("field").reindex(a.index)
    we = (a.rows - a.no_expected).to_numpy(float)
    d_ro = ((b.correct + b.alone_identified) - (a.correct + a.alone_identified)).to_numpy(float)
    d_wr = ((b["false"] + b.alone_wrong) - (a["false"] + a.alone_wrong)).to_numpy(float)
    d_un = ((b.unknown + b.alone_unidentified) - (a.unknown + a.alone_unidentified)).to_numpy(float)
    d_sh = (b.shared - a.shared).to_numpy(float)
    d_di = (b.displaced - a.displaced).to_numpy(float)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(a), size=(n, len(a)))
    den = we[idx].sum(axis=1)
    out = {}
    for name, d in (("right_object", d_ro), ("wrong_object", d_wr), ("unidentified", d_un), ("shared", d_sh), ("displaced", d_di)):
        v = 100 * d[idx].sum(axis=1) / np.maximum(den, 1)
        lo, hi = np.percentile(v, [2.5, 97.5])
        out[f"d_{name}_pp"] = round(100 * float(d.sum()) / max(float(we.sum()), 1), 3)
        out[f"d_{name}_ci"] = f"{lo:.3f} to {hi:.3f}"
    out["fields_with_positive_d_right_object"] = int((d_ro > 0).sum())
    out["fields_with_negative_d_right_object"] = int((d_ro < 0).sum())
    return out


def check_coverage(per: pd.DataFrame, base_name: str) -> None:
    """Every variant must hold the same (field, catalogue) pairs as the base (Codex review of 2.62.10): a variant whose measurement lacks a field would be summed over fewer
    fields than the base while the tables report the same ``fields`` for both, and the field bootstrap would carry NaN for it.  The same holds for the pairs with a shifted
    control, among the variants that have one.  Stop instead, naming the pairs."""
    if base_name not in set(per.variant):
        raise SystemExit(f"the base variant {base_name!r} is not among the variants read: {', '.join(sorted(set(per.variant)))}")
    pairs = {v: set(zip(g.field, g.catalog)) for v, g in per.groupby("variant")}
    want = pairs[base_name]
    bad = []
    for v, have in sorted(pairs.items()):
        if v == base_name or have == want:
            continue
        lack, extra = sorted(want - have), sorted(have - want)
        bad.append(f"{v}: " + "; ".join(x for x in (("lacks " + ", ".join(f"{f}/{c}" for f, c in lack)) if lack else "", ("has besides " + ", ".join(f"{f}/{c}" for f, c in extra)) if extra else "") if x))
    # the shifted control (shift_*) only exists where the shifted copy was measured: a variant without any keeps NaN differences, but every variant that has one must cover the
    # same (field, catalogue) pairs, or d_shift_any / d_shifted_any_pct would compare different field sets (Codex review of 2.62.10)
    shifted = {v: set(zip(g.field[g.shift_rows.notna()], g.catalog[g.shift_rows.notna()])) for v, g in per.groupby("variant")}
    shifted = {v: s for v, s in shifted.items() if s}
    if shifted:
        ref = base_name if base_name in shifted else sorted(shifted)[0]
        for v, have in sorted(shifted.items()):
            if have != shifted[ref]:
                lack, extra = sorted(shifted[ref] - have), sorted(have - shifted[ref])
                bad.append(f"shifted control of {v} (against {ref}): " + "; ".join(x for x in (("lacks " + ", ".join(f"{f}/{c}" for f, c in lack)) if lack else "", ("has besides " + ", ".join(f"{f}/{c}" for f, c in extra)) if extra else "") if x))
    if bad:
        raise SystemExit(f"the variants do not cover the same fields and catalogues as {base_name!r} (re-measure them, or give only complete variants):\n  " + "\n  ".join(bad))


def compute(per: pd.DataFrame, splits: dict[str, list[str]], base_name: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(counts, deltas) of every split; ``per`` is the concatenation of ``field_table`` of the variants."""
    check_coverage(per, base_name)
    counts, deltas = [], []
    for sname, fields in splits.items():
        p = per[per.field.isin(fields)]
        g = rates(totals(p))
        g.insert(1, "split", sname)
        g.insert(2, "fields", len(fields))
        counts.append(g)
        base = g[g.variant == base_name].set_index("catalog")
        for _, r in g[g.variant != base_name].iterrows():
            b = base.loc[r.catalog]
            d = dict(variant=r.variant, split=sname, catalog=r.catalog, fields=len(fields), with_expected=int(r.with_expected))
            for k in ("matched", "correct", "false", "unknown", "missed", "rightly_alone", "alone_identified", "right_object", "wrong_object", "unidentified", "shared", "displaced", "shift_false", "shift_any"):
                x = r[k] - b[k]
                # 2.62.14: the change of a count that moves with the anchor is written with the suffix _legacy (the old names d_correct, d_missed, ... are gone): a decision is made from the
                # anchor independent ones.  ``relabel_share``: the part of the change in ``correct`` that is only a row going from "anchors an object that holds its counterpart" to "joined to it"
                d[f"d_{k}_legacy" if k in LEGACY_COUNTS else f"d_{k}"] = int(x) if pd.notna(x) else np.nan  # the shift counts are missing (NaN) without a shifted copy (Codex review of 2.62.10)
            d["relabel_share_of_d_correct_legacy_pct"] = round(100 * (-d["d_alone_identified_legacy"]) / d["d_correct_legacy"], 1) if d["d_correct_legacy"] else np.nan
            for k in ("right_object_pct", "missed_pct_legacy", "false_pct_of_matched_known_legacy", "shifted_false_pct_legacy", "shifted_any_pct"):
                d[f"d_{k}"] = round(float(r[k] - b[k]), 2)
            d.update(bootstrap(p, base_name, r.variant, r.catalog))
            deltas.append(d)
    return pd.concat(counts, ignore_index=True), pd.DataFrame(deltas)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", type=Path, required=True)
    ap.add_argument("--variants", nargs="+", required=True)
    ap.add_argument("--base", default="base")
    ap.add_argument("--split-csv", type=Path, default=HERE / "fields_split.csv")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    t0 = RI.start()
    a.out.mkdir(parents=True, exist_ok=True)
    per = pd.concat([field_table(a.root, v) for v in a.variants], ignore_index=True)
    splits = split_fields(sorted(per.field.unique(), key=lambda f: int(f.rsplit("_", 1)[1])), a.split_csv)
    counts_df, dd = compute(per, splits, a.base)
    MN.check(counts_df.columns, "right_object_recount recount_counts.csv")
    MN.check(dd.columns, "right_object_recount recount_delta.csv")
    counts_df.to_csv(a.out / "recount_counts.csv", index=False)
    dd.to_csv(a.out / "recount_delta.csv", index=False)
    with pd.option_context("display.width", 260, "display.max_columns", 40, "display.max_rows", 400):
        print(dd[dd.split.isin(["cal9", "conf17", "all26"])].drop(columns=["fields"]).sort_values(["split", "catalog", "variant"]).to_string(index=False))
    RI.write_args(a, ["root", "split_csv"], t0=t0, note="variants: " + " ".join(a.variants))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
