#!/usr/bin/env python3
"""The QSO fraction per r bin split at r > 22 (task "bo", 2026-12-01): what a table of ``V2_PI_QSO`` does on the deep COSMOS fields (calibration 1-9, confirmation 10-26).

    python evaluate_bins.py --deep DIR --fields-file F --s5 S5 --variants none,lit,cos,rsn_post,lit_post,cos_post --halves cal --out OUT

Reads the Stage 5 re-runs of ``benchmark/rsn_prior/measure_rsn.py stage5`` (one thin table per variant and field), matches the truth (Chandra COSMOS Legacy type 1 / type 2, COSMOS2020 ACS
galaxies and stars; ``faint_qso_candidates.truth_table``) and writes, per half, variant and LS r bin (``std_mag__ls_r``):

* type-1 recall: the QSO label, and the QSO label or the candidate flag (not QSO, p_qso >= 0.1, 22 <= r < 24: the rule of 2.58.0);
* the graded QSO labels and what they are (type 1, galaxy, type 2, star): the purity of the QSO label is a lower bound (Chandra misses type-1 quasars that are not X-ray sources);
* the proper scores of p_qso against the type-1 indicator (Brier, log loss, mean p against the type-1 rate);
* accuracy of the primary class against the default (``none``): fixes, breaks, exact McNemar p (a type 2 counts as GALAXY, as in the other tools);
* ``unchanged_r_le_22``: rows with r <= 22 (chain) that differ from ``none`` (must be 0).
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
BINS = [(22.0, 23.0), (23.0, 24.0), (24.0, 25.0), (25.0, 26.0)]
CAND_P = 0.1


def wilson(k, n):
    return FQ.wilson(k, n)


def evaluate(m: pd.DataFrame, variants: list[str], halves: list[str]) -> tuple[pd.DataFrame, pd.DataFrame]:
    rows, acc = [], []
    for h in halves:
        x = m[m.set == h]
        for v in variants:
            lab, pq = x[f"lab_{v}"], x[f"pq_{v}"]
            for lo, hi in BINS + [(22.0, 24.0), (24.0, 26.0)]:
                s = x[(x.o_std_mag__ls_r >= lo) & (x.o_std_mag__ls_r < hi)]
                l, p = s[f"lab_{v}"], s[f"pq_{v}"]
                t1 = s.truth == "TYPE1"
                qso = l == "QSO"
                cand = (~qso) & (p >= CAND_P) & (lo >= 22.0) & (hi <= 24.0)
                n1 = int(t1.sum())
                k_lab, k_any = int((qso & t1).sum()), int(((qso | cand) & t1).sum())
                nq, nq1 = int(qso.sum()), int((qso & t1).sum())
                y = t1.to_numpy().astype(float)
                pp = np.clip(p.to_numpy(float), 1e-6, 1 - 1e-6)
                rows.append(dict(half=h, variant=v, r_lo=lo, r_hi=hi, graded=len(s), type1=n1, recall_label=k_lab / n1 if n1 else np.nan, recall_label_lo=wilson(k_lab, n1)[0] if n1 else np.nan,
                                 recall_label_hi=wilson(k_lab, n1)[1] if n1 else np.nan, recall_any=k_any / n1 if n1 else np.nan, qso_labels_graded=nq, qso_labels_type1=nq1,
                                 qso_labels_galaxy=int((qso & (s.truth == "GALAXY")).sum()), qso_labels_type2=int((qso & (s.truth == "TYPE2")).sum()), qso_labels_star=int((qso & (s.truth == "STAR")).sum()),
                                 purity=nq1 / nq if nq else np.nan, candidates=int(cand.sum()), candidates_type1=int((cand & t1).sum()), mean_p_qso=float(pp.mean()) if len(s) else np.nan, type1_rate=float(y.mean()) if len(s) else np.nan,
                                 brier=float(np.mean((pp - y) ** 2)) if len(s) else np.nan, logloss=float(-np.mean(y * np.log(pp) + (1 - y) * np.log(1 - pp))) if len(s) else np.nan))
            if v != "none":
                for lo, hi in [(-np.inf, np.inf), (22.0, 24.0), (24.0, 26.0)]:
                    s = x[(x.o_std_mag__ls_r >= lo) & (x.o_std_mag__ls_r < hi)] if np.isfinite(lo) else x
                    ok0, ok1 = M.correct(s.truth, s["lab_none"]), M.correct(s.truth, s[f"lab_{v}"])
                    fix, brk = int((ok1 & ~ok0).sum()), int((~ok1 & ok0).sum())
                    acc.append(dict(half=h, variant=v, r_lo=lo, r_hi=hi, graded=len(s), acc_none=float(ok0.mean()) if len(s) else np.nan, acc_variant=float(ok1.mean()) if len(s) else np.nan, fixes=fix, breaks=brk, mcnemar_p=M.exact_mcnemar(fix, brk)))
    return pd.DataFrame(rows), pd.DataFrame(acc)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--deep", type=Path, required=True)
    ap.add_argument("--fields-file", type=Path, required=True)
    ap.add_argument("--s5", type=Path, required=True)
    ap.add_argument("--variants", required=True)
    ap.add_argument("--halves", default="cal")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    t0 = RI.start()
    FQ.FIELDS = FQ.load_fields(a.fields_file)
    variants = a.variants.split(",")
    halves = a.halves.split(",")
    fields = [f for f in FQ.FIELDS if M.set_of(f) in halves]
    m = M.matched_frame(a.deep, a.s5, variants, fields)
    sc, ac = evaluate(m, variants, halves)
    a.out.mkdir(parents=True, exist_ok=True)
    sc.round(5).to_csv(a.out / "by_bin.csv", index=False)
    ac.round(5).to_csv(a.out / "accuracy_vs_none.csv", index=False)
    # rows with r <= 22 must not change
    chk = []
    for f in fields:
        b = M.load_s5(a.s5, "none", f)
        for v in variants:
            if v == "none":
                continue
            x = M.load_s5(a.s5, v, f)
            low = (b.r_chain <= 22) & ~b.touched.astype(bool)
            d = (b.primary_class.to_numpy() != x.primary_class.to_numpy()) | (np.abs(b.p_qso.to_numpy() - x.p_qso.to_numpy()) > 1e-12)
            chk.append(dict(field=f, half=M.set_of(f), variant=v, rows_r_le_22=int(low.sum()), changed_r_le_22=int((d & low.to_numpy()).sum()), changed_total=int(d.sum())))
    pd.DataFrame(chk).groupby(["half", "variant"])[["rows_r_le_22", "changed_r_le_22", "changed_total"]].sum().reset_index().to_csv(a.out / "unchanged_r_le_22.csv", index=False)
    RI.write(a.out, inputs=[a.fields_file, a.s5], t0=t0, note=f"task bo: V2_PI_QSO tables on the deep COSMOS fields, halves {halves}")
    print("wrote", a.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
