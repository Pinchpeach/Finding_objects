#!/usr/bin/env python3
"""Field-level bootstrap of the proper-score differences against the default prior (task "bo", rule A2 of PREREG_QSO_PRIOR_BINS_2026-12-01.md).

    python bootstrap_scores.py --deep DIR --fields-file F --s5 S5 --variants lit,cos,... --halves conf --out OUT [--nboot 4000]

For each half, variant and LS r bin (``std_mag__ls_r``; 22-24 is the rule's bin) the graded objects (truth: Chandra type 1 = 1, COSMOS2020 galaxy/star and Chandra type 2 = 0, as in
``evaluate_bins.py``) give per-field sums of the squared error and of the log loss of ``p_qso`` for the variant and for the default (``none``).  The fields (not the objects: the 26
fields are neighbouring patches of one sky, and the objects of a field are not independent draws) are resampled with replacement ``nboot`` times (seed fixed); the difference
variant - none of the pooled score is the reported statistic.  Rule A2: the 84th percentile of the Brier difference must be below 0 (the Brier score decreases) and the log loss must
not increase.  Also written: the share of resamples with a lower score and the point difference.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
B = HERE.parent
sys.path.insert(0, str(B))
sys.path.insert(0, str(B / "rsn_prior"))
import measure_rsn as M  # noqa: E402
import run_info as RI  # noqa: E402

FQ = M.FQ
BINS = [(22.0, 24.0), (22.0, 23.0), (23.0, 24.0), (24.0, 26.0)]


def per_field_sums(x: pd.DataFrame, v: str, lo: float, hi: float) -> pd.DataFrame:
    """Per field: graded count, summed squared error and summed log loss of the variant's and the default's p_qso."""
    s = x[(x.o_std_mag__ls_r >= lo) & (x.o_std_mag__ls_r < hi)]
    y = (s.truth == "TYPE1").to_numpy().astype(float)
    rows = {}
    for name in ("none", v):
        p = np.clip(s[f"pq_{name}"].to_numpy(float), 1e-6, 1 - 1e-6)
        rows[f"se_{name}"] = (p - y) ** 2
        rows[f"ll_{name}"] = -(y * np.log(p) + (1 - y) * np.log(1 - p))
    d = pd.DataFrame(rows)
    d["field"] = s.field.to_numpy()
    return d.groupby("field").agg(n=("se_none", "size"), **{c: (c, "sum") for c in rows}).reset_index()


def bootstrap(sums: pd.DataFrame, v: str, nboot: int, seed: int) -> dict:
    n = sums.n.to_numpy(float)
    d_se = (sums[f"se_{v}"] - sums["se_none"]).to_numpy(float)
    d_ll = (sums[f"ll_{v}"] - sums["ll_none"]).to_numpy(float)
    rng = np.random.default_rng(seed)
    k = len(sums)
    idx = rng.integers(0, k, size=(nboot, k))
    nn = n[idx].sum(axis=1)
    ok = nn > 0
    bs = d_se[idx].sum(axis=1)[ok] / nn[ok]
    bl = d_ll[idx].sum(axis=1)[ok] / nn[ok]
    out = dict(fields=k, graded=int(n.sum()), brier_none=float(sums.se_none.sum() / n.sum()), brier_variant=float(sums[f"se_{v}"].sum() / n.sum()), d_brier=float(d_se.sum() / n.sum()),
               d_brier_p16=float(np.percentile(bs, 16)), d_brier_p84=float(np.percentile(bs, 84)), share_brier_lower=float((bs < 0).mean()),
               logloss_none=float(sums.ll_none.sum() / n.sum()), logloss_variant=float(sums[f"ll_{v}"].sum() / n.sum()), d_logloss=float(d_ll.sum() / n.sum()),
               d_logloss_p16=float(np.percentile(bl, 16)), d_logloss_p84=float(np.percentile(bl, 84)), share_logloss_lower=float((bl < 0).mean()))
    out["A2_brier_p84_below_0"] = bool(out["d_brier_p84"] < 0)
    out["A2_logloss_not_higher"] = bool(out["d_logloss"] <= 0)
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--deep", type=Path, required=True)
    ap.add_argument("--fields-file", type=Path, required=True)
    ap.add_argument("--s5", type=Path, required=True)
    ap.add_argument("--variants", required=True, help="comma list; the default prior (none) is always read")
    ap.add_argument("--halves", default="conf")
    ap.add_argument("--nboot", type=int, default=4000)
    ap.add_argument("--seed", type=int, default=20261201)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    t0 = RI.start()
    FQ.FIELDS = FQ.load_fields(a.fields_file)
    variants = [v for v in a.variants.split(",") if v != "none"]
    halves = a.halves.split(",")
    fields = [f for f in FQ.FIELDS if M.set_of(f) in halves]
    m = M.matched_frame(a.deep, a.s5, ["none"] + variants, fields)
    rows = []
    for h in halves:
        x = m[m.set == h]
        for v in variants:
            for lo, hi in BINS:
                r = bootstrap(per_field_sums(x, v, lo, hi), v, a.nboot, a.seed)
                rows.append(dict(half=h, variant=v, r_lo=lo, r_hi=hi, **r))
    a.out.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).round(6).to_csv(a.out / "bootstrap_scores.csv", index=False)
    RI.write(a.out, inputs=[a.fields_file, a.s5], t0=t0, note=f"task bo: field bootstrap of Brier / log loss differences against the default prior, halves {halves}, nboot {a.nboot}, seed {a.seed}; effective = the defaults of the Stage 5 re-run that made the inputs (s5/run_info.json), not of this reader", effective=M.stored_effective(a.s5))
    print("wrote", a.out / "bootstrap_scores.csv")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
