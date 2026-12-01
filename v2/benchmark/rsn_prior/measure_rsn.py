#!/usr/bin/env python3
"""The QSO magnitude prior of objects whose Legacy Surveys r has S/N < 3 (task "ro", 2026-12-01).  Plan, rules and predictions: ``PREREG_RSN_PRIOR_2026-12-01.md``.

    python measure_rsn.py stage5 --deep ROOT --fields-file F --run base --out S5 [--variants none,rsn_flux,...] [--fields a,b] [--jobs 4]
    python measure_rsn.py tables --deep ROOT --fields-file F --s5 S5 --out TABLES
    python measure_rsn.py l3 --cones rless_confirm=DIR rless_density=DIR rless_third=DIR --out TABLES   (control arms of the r-less samples, no truth)

``stage5`` reads ``ROOT/run_<run>/<field>/classified_objects.csv`` (the stored products of the pipeline on the blind raw files of a deep COSMOS field), removes the Stage 5 columns and runs
``Preprocess/05_likelihood_vectors.run`` again for every variant (``none`` = the default, ``rsn_flux`` / ``rsn_limit`` / ``rsn_post`` = the ``V2_LS_BANDS`` token, ``probe24`` = the magnitude
prior switched off for every object whose chain r is >= 24, which emulates what an object with r S/N < 3 gets today, on objects that have a truth label).  It writes one thin table per variant and field
(``S5/<variant>/<field>.csv.gz``).  ``tables`` matches the truth (``faint_qso_candidates.truth_table`` / ``match``, 2.60.2) and writes the tables of the pre-registration.
"""

from __future__ import annotations

import argparse
import importlib.util
import math
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
B = HERE.parent
V2 = B.parent
sys.path.insert(0, str(B))
sys.path.insert(0, str(B / "lowlat_qso"))
import dissect_rless_labels as R  # noqa: E402  (Stage 5 loader and the list of the Stage 5 columns)
import faint_qso_candidates as FQ  # noqa: E402  (truth table, matching, candidate rule)
import run_info as RI  # noqa: E402  (what the result directory was made with, including the defaults the code read)

VARIANT_TOKENS = {"none": "", "rsn_flux": "rsn_flux", "rsn_limit": "rsn_limit", "rsn_post": "rsn_post", "probe24": ""}
# task "bo" (QSO fraction per r bin split at r > 22): the V2_PI_QSO table of a variant (the V2_LS_BANDS token stays as above); ``<table>_post`` = that table with rsn_post
PI_TABLES = ("lit", "cos")
for _t in PI_TABLES:
    VARIANT_TOKENS[_t] = ""
    VARIANT_TOKENS[_t + "_post"] = "rsn_post"
    VARIANT_TOKENS[_t + "_probe24"] = ""  # that table with the prior switched off at chain r >= 24 (the L1 probe of task "ro" on the table's own values)


def pi_table_of(variant: str) -> str:
    base = variant.split("_post")[0].split("_probe24")[0]
    return base if base in PI_TABLES else ""
PROBE_R = 24.0
L = "desi_legacy_surveys_dr10__"
KEEP = ["object_id", "parent_object_id", "ra", "dec", "primary_class", "p_star", "p_galaxy", "p_qso", "secondary_class", "secondary_class_reason", "prior_qso_magnitude", "std_mag__ls_r"]
SETS = {"cal": range(1, 10), "conf": range(10, 27)}  # original 9 / new 17 fields


def set_of(field: str) -> str:
    return "cal" if int(field.rsplit("_", 1)[1]) <= 9 else "conf"


# ------------------------------------------------------------------------- stage 5
def _field_job(job):
    deep, run, field, variants, out = job
    import table_io  # noqa: E402  (Preprocess is on sys.path after the Stage 5 loader)

    LV = R._LV
    df = pd.read_csv(Path(deep) / f"run_{run}" / field / "classified_objects.csv", low_memory=False)
    ev = df.drop(columns=[c for c in R.STAGE5_COLUMNS if c in df.columns])
    os.environ["V2_LS_BANDS"] = ""
    r0 = LV.QSO_OPT.r_mag(df)  # the chain of the default
    fl, iv = pd.to_numeric(df[L + "flux_r"], errors="coerce").to_numpy(float), pd.to_numeric(df[L + "flux_ivar_r"], errors="coerce").to_numpy(float)
    sn = fl * np.sqrt(np.clip(iv, 0, None))
    touched = ~np.isfinite(r0) & (iv > 0) & (sn < 3)
    tmp = Path("/dev/shm/rsn_prior")
    tmp.mkdir(exist_ok=True)
    ev_path, out_path = tmp / f"ev_{os.getpid()}.csv", tmp / f"out_{os.getpid()}.csv"
    orig_r_mag = LV.QSO_OPT.r_mag
    for v in variants:
        os.environ["V2_LS_BANDS"] = VARIANT_TOKENS[v]
        os.environ["V2_PI_QSO"] = pi_table_of(v)
        LV.QSO_OPT.r_mag = orig_r_mag
        if v.endswith("probe24"):
            LV.QSO_OPT.r_mag = lambda d, _o=orig_r_mag: np.where(_o(d) >= PROBE_R, np.nan, _o(d))
        ev.to_csv(ev_path, index=False)
        LV.run(ev_path, out_path)
        o = table_io.read_table(out_path)
        LV.QSO_OPT.r_mag = orig_r_mag
        t = o[[c for c in KEEP if c in o.columns]].copy()
        t["touched"] = touched
        t["r_chain"] = r0
        t["flux_r"], t["flux_ivar_r"] = fl, iv
        if v == "none":
            t["stored_class"] = df.primary_class.to_numpy()
        d = Path(out) / v
        d.mkdir(parents=True, exist_ok=True)
        t.to_csv(d / f"{field}.csv.gz", index=False)
    os.environ["V2_LS_BANDS"] = ""
    os.environ["V2_PI_QSO"] = ""
    ev_path.unlink(missing_ok=True)
    out_path.unlink(missing_ok=True)
    return field, int(touched.sum()), len(df)


def stage5(a) -> int:
    fields = list(FQ.FIELDS) if not a.fields else a.fields.split(",")
    variants = a.variants.split(",")
    jobs = [(str(a.deep), a.run, f, variants, str(a.out)) for f in fields if not all((a.out / v / f"{f}.csv.gz").exists() for v in variants)]
    t0 = time.time()
    with ProcessPoolExecutor(max_workers=a.jobs, initializer=R._init_worker, initargs=("",)) as ex:
        for f, nt, n in ex.map(_field_job, jobs):
            print(f"{f}: {n} rows, {nt} touched ({time.time() - t0:.0f} s)", flush=True)
    return 0


# ------------------------------------------------------------------------- tables
def exact_mcnemar(fix: int, brk: int) -> float:
    from scipy.stats import binomtest

    n = fix + brk
    return 1.0 if n == 0 else float(binomtest(min(fix, brk), n, 0.5).pvalue)


def correct(truth: pd.Series, label: pd.Series, type2_is_galaxy: bool = True) -> pd.Series:
    ok = ((truth == "GALAXY") & (label == "GALAXY")) | ((truth == "STAR") & (label == "STAR")) | ((truth == "TYPE1") & (label == "QSO"))
    if type2_is_galaxy:
        ok |= (truth == "TYPE2") & (label == "GALAXY")
    return ok


def rule_a2(e: pd.DataFrame) -> pd.DataFrame:
    """Rule A2 of the pre-registration (L1: objects with a chain r >= 24 and S/N >= 3, the prior on in ``none`` and off in ``probe24``), per set.
    ``type2_is_galaxy=True``: TYPE2 counts as GALAXY (the accuracy of the rule).  ``False``: the value "with TYPE2 left out" of section 3 -- the TYPE2 objects are removed
    from every count of the row (Codex review of 2.64.2: the first version marked them wrong and kept them in the denominator)."""
    a2 = []
    prec = lambda z: (float((z.truth == "TYPE1").sum()) / len(z)) if len(z) else float("nan")
    for s in ("cal", "conf", "all"):
        xs = e if s == "all" else e[e.set == s]
        for t2g in (True, False):
            x = xs if t2g else xs[xs.truth != "TYPE2"]
            rem = x[(x.lab_probe24 == "QSO") & (x.lab_none != "QSO")]
            t1p = x[(x.truth == "TYPE1") & (x.lab_probe24 == "QSO")]
            q_n, q_p = x[x.lab_none == "QSO"], x[x.lab_probe24 == "QSO"]
            ok_n, ok_p = correct(x.truth, x.lab_none, t2g), correct(x.truth, x.lab_probe24, t2g)
            a2.append(dict(set=s, type2_is_galaxy=t2g, graded=len(x), n_removed_by_prior=len(rem), removed_truth_not_type1=int((rem.truth != "TYPE1").sum()),
                           share_not_type1=round(float((rem.truth != "TYPE1").mean()), 4) if len(rem) else float("nan"),
                           type1_qso_with_prior_off=len(t1p), type1_lost_by_prior=int(((t1p.lab_none != "QSO")).sum()),
                           qso_labels_prior_on=len(q_n), qso_labels_prior_off=len(q_p), qso_precision_prior_on=round(prec(q_n), 4), qso_precision_prior_off=round(prec(q_p), 4),
                           acc_prior_on=round(float(ok_n.mean()), 5), acc_prior_off=round(float(ok_p.mean()), 5), fixes_by_prior=int((ok_n & ~ok_p).sum()), breaks_by_prior=int((~ok_n & ok_p).sum()),
                           mcnemar_p=exact_mcnemar(int((ok_n & ~ok_p).sum()), int((~ok_n & ok_p).sum()))))
    return pd.DataFrame(a2)


def load_s5(s5: Path, variant: str, field: str) -> pd.DataFrame:
    return pd.read_csv(s5 / variant / f"{field}.csv.gz", low_memory=False)


def stored_effective(s5: Path):
    """The ``effective`` block of the Stage 5 re-run that made the files of ``s5`` (its ``run_info.json``; the defaults the inputs were produced under, which a tool that only READS them must record
    instead of its own: 2.64.0 changed the defaults, and a reader run after the merge would otherwise write the new ones over inputs made with the old ones).  None when there is no record."""
    import json

    f = Path(s5) / "run_info.json"
    try:
        return json.loads(f.read_text()).get("effective")
    except Exception:
        return None


def matched_frame(deep: Path, s5: Path, variants: list[str], fields: list[str]) -> pd.DataFrame:
    out = []
    for f in fields:
        base = load_s5(s5, "none", f)
        m = FQ.match(base, FQ.truth_table(deep, f))
        m.insert(0, "field", f)
        m.insert(1, "set", set_of(f))
        ids = m.o_object_id
        for v in variants:
            t = load_s5(s5, v, f).set_index("object_id")
            m[f"lab_{v}"] = t.primary_class.reindex(ids).to_numpy()
            m[f"pq_{v}"] = t.p_qso.reindex(ids).to_numpy()
            m[f"sec_{v}"] = t.secondary_class.reindex(ids).to_numpy()
        out.append(m)
    return pd.concat(out, ignore_index=True)


def wilson(k, n):
    return FQ.wilson(k, n)


def tables(a) -> int:
    fields = list(FQ.FIELDS) if not a.fields else a.fields.split(",")
    variants = a.variants.split(",")
    a.out.mkdir(parents=True, exist_ok=True)
    # ---- T1 / T2: the objects the switch touches, and nothing else changes
    t1, t2, moves = [], [], []
    base_all = {f: load_s5(a.s5, "none", f) for f in fields}
    for v in variants:
        if v in ("none", "probe24"):  # probe24 changes untouched objects on purpose
            continue
        for f in fields:
            b, x = base_all[f], load_s5(a.s5, v, f)
            top = b.parent_object_id.isna().to_numpy()
            tch = b.touched.to_numpy().astype(bool)
            chg = (b.primary_class.to_numpy() != x.primary_class.to_numpy()) | (b.secondary_class.fillna("").to_numpy() != x.secondary_class.fillna("").to_numpy()) | (
                np.abs(b.p_qso.to_numpy() - x.p_qso.to_numpy()) > 1e-12
            )
            t2.append(dict(variant=v, field=f, set=set_of(f), rows=len(b), touched_rows=int(tch.sum()), changed_outside_touched=int((chg & ~tch).sum()), changed_in_touched=int((chg & tch).sum())))
            sel = top & tch
            for c0 in ("QSO", "GALAXY", "STAR", "UNKNOWN"):
                for c1 in ("QSO", "GALAXY", "STAR", "UNKNOWN"):
                    n = int(((b.primary_class.to_numpy() == c0) & (x.primary_class.to_numpy() == c1) & sel).sum())
                    if n:
                        moves.append(dict(variant=v, field=f, set=set_of(f), none=c0, variant_label=c1, objects=n))
    t2 = pd.DataFrame(t2)
    t2.groupby(["variant", "set"])[["rows", "touched_rows", "changed_outside_touched", "changed_in_touched"]].sum().reset_index().to_csv(a.out / "T2_changed_outside_touched.csv", index=False)
    mv = pd.DataFrame(moves)
    mv.groupby(["variant", "set", "none", "variant_label"]).objects.sum().reset_index().to_csv(a.out / "T1_touched_label_moves.csv", index=False)
    counts = []
    for f in fields:
        b = base_all[f]
        top = b.parent_object_id.isna()
        counts.append(dict(field=f, set=set_of(f), independent=int(top.sum()), touched=int((top & b.touched).sum()),
                           **{f"none_{c}": int(((b.primary_class == c) & top & b.touched).sum()) for c in ("QSO", "GALAXY", "STAR", "UNKNOWN")},
                           qso_all=int(((b.primary_class == "QSO") & top).sum()), gate_mismatch_qso=int(((b.primary_class == "QSO") != (b.stored_class == "QSO")).sum()), stored_qso=int((b.stored_class == "QSO").sum())))
    pd.DataFrame(counts).to_csv(a.out / "T1_counts_by_field.csv", index=False)
    # ---- T7: do the tokens agree on the objects they touch
    rows7 = []
    for st in ("cal", "conf"):
        n = fl = lm = no = 0
        qs = {v: 0 for v in ("none", "rsn_flux", "rsn_limit", "rsn_post")}
        for f in [x for x in fields if set_of(x) == st]:
            t = {v: load_s5(a.s5, v, f) for v in qs}
            top = (t["rsn_post"].parent_object_id.isna() & t["rsn_post"].touched).to_numpy()
            c = {v: t[v].primary_class.to_numpy() for v in qs}
            n += int(top.sum())
            fl += int((c["rsn_flux"][top] == c["rsn_post"][top]).sum())
            lm += int((c["rsn_limit"][top] == c["rsn_post"][top]).sum())
            no += int((c["none"][top] == c["rsn_post"][top]).sum())
            for v in qs:
                qs[v] += int(((c[v] == "QSO") & top).sum())
        rows7.append(dict(set=st, touched=n, flux_same_as_post=fl, limit_same_as_post=lm, none_same_as_post=no, **{f"qso_{v}": q for v, q in qs.items()}))
    pd.DataFrame(rows7).to_csv(a.out / "T7_token_agreement_on_touched.csv", index=False)
    # ---- matched truth
    m = matched_frame(a.deep, a.s5, variants, fields)
    m.to_pickle(a.s5 / "matched.pkl")  # not a result (large); the thin table below is
    r_chain = m.o_r_chain
    # T3 (L1): objects with a chain r >= 24 and S/N >= 3 (not touched): the prior is on in none, off in probe24
    e = m[(~m.o_touched.astype(bool)) & (r_chain >= PROBE_R)].copy()
    e["rbin"] = pd.cut(e.o_r_chain, [PROBE_R, 25, 26, 99], right=False, labels=["24-25", "25-26", ">=26"])
    rows = []
    for s in ("cal", "conf", "all"):
        x = e if s == "all" else e[e.set == s]
        for rb in ("24-25", "25-26", ">=26", "all"):
            y = x if rb == "all" else x[x.rbin == rb]
            for tr in ("GALAXY", "STAR", "TYPE1", "TYPE2"):
                z = y[y.truth == tr]
                rows.append(dict(set=s, rbin=rb, truth=tr, n=len(z), **{f"QSO_{v}": int((z[f"lab_{v}"] == "QSO").sum()) for v in ("none", "probe24")},
                                 changed=int((z.lab_none != z.lab_probe24).sum())))
    pd.DataFrame(rows).to_csv(a.out / "T3_L1_probe_by_truth.csv", index=False)
    rule_a2(e).to_csv(a.out / "T3_L1_rule_A2.csv", index=False)
    cols = ["field", "set", "truth", "spec", "ra", "dec", "o_object_id", "o_r_chain", "o_std_mag__ls_r", "o_touched"] + [c for c in m.columns if c.startswith(("lab_", "pq_"))]
    m[m.o_touched.astype(bool) | (m.o_r_chain >= PROBE_R)][cols].to_csv(a.out / "graded_touched_or_r24_objects.csv.gz", index=False)
    # T4 (L2): graded objects the switch touches
    t = m[m.o_touched.astype(bool)]
    rows = []
    for s in ("cal", "conf", "all"):
        x = t if s == "all" else t[t.set == s]
        for tr in ("GALAXY", "STAR", "TYPE1", "TYPE2"):
            z = x[x.truth == tr]
            rows.append(dict(set=s, truth=tr, n=len(z), **{f"QSO_{v}": int((z[f"lab_{v}"] == "QSO").sum()) for v in variants}, **{f"correct_{v}": int(correct(z.truth, z[f"lab_{v}"]).sum()) for v in variants}))
    pd.DataFrame(rows).to_csv(a.out / "T4_L2_touched_graded.csv", index=False)
    # T5: the candidate range 22 <= r < 24 (std_mag__ls_r): recall of type 1 (label QSO or candidate flag at p_qso >= 0.1)
    rows = []
    for s in ("cal", "conf", "all"):
        x = m if s == "all" else m[m.set == s]
        z = x[(x.truth == "TYPE1") & (x.o_std_mag__ls_r >= 22.0) & (x.o_std_mag__ls_r < 24.0)]
        for v in variants:
            lab = (z[f"lab_{v}"] == "QSO")
            cand = (~lab) & (z[f"pq_{v}"] >= 0.1)  # the candidate rule of 2.58.0: not labelled QSO, 22 <= r < 24 (selected above), p_qso >= 0.1
            k = int((lab | cand).sum())
            lo, hi = wilson(k, len(z))
            rows.append(dict(set=s, variant=v, type1_22_24=len(z), label_qso=int(lab.sum()), candidate=int(cand.sum()), recall_any=round(k / len(z), 4) if len(z) else float("nan"), wilson_lo=lo, wilson_hi=hi,
                             touched_in_range=int(z.o_touched.astype(bool).sum())))
    pd.DataFrame(rows).to_csv(a.out / "T5_candidate_range_type1_recall.csv", index=False)
    # T6: p_qso scores of the graded objects of the touched set and of L1
    rows = []
    for name, sel in (("touched", m.o_touched.astype(bool)), ("L1_r>=24", (~m.o_touched.astype(bool)) & (r_chain >= PROBE_R))):
        x = m[sel]
        y = (x.truth == "TYPE1").to_numpy().astype(float)
        for v in variants:
            p = np.clip(x[f"pq_{v}"].to_numpy(float), 1e-6, 1 - 1e-6)
            rows.append(dict(group=name, variant=v, n=len(x), type1=int(y.sum()), mean_p_qso=round(float(p.mean()), 6), type1_rate=round(float(y.mean()), 6) if len(x) else float("nan"),
                             brier=round(float(np.mean((p - y) ** 2)), 8) if len(x) else float("nan"), logloss=round(float(-np.mean(y * np.log(p) + (1 - y) * np.log(1 - p))), 6) if len(x) else float("nan")))
    pd.DataFrame(rows).to_csv(a.out / "T6_p_qso_scores.csv", index=False)
    print("tables written to", a.out)
    return 0


# ------------------------------------------------------------------------- L3: control arms of the r-less samples (no truth)
def _cone_job(job):
    task, arm, region, root, variants = job
    import table_io  # noqa: E402

    LV = R._LV
    df = pd.read_csv(Path(root) / "var" / "none" / region / "classified_objects.csv", low_memory=False)
    ev = df.drop(columns=[c for c in R.STAGE5_COLUMNS if c in df.columns])
    os.environ["V2_LS_BANDS"] = ""
    r0 = LV.QSO_OPT.r_mag(df)
    fl, iv = pd.to_numeric(df[L + "flux_r"], errors="coerce").to_numpy(float), pd.to_numeric(df[L + "flux_ivar_r"], errors="coerce").to_numpy(float)
    touched = ~np.isfinite(r0) & (iv > 0) & (fl * np.sqrt(np.clip(iv, 0, None)) < 3)
    top = df.parent_object_id.isna().to_numpy() if "parent_object_id" in df else np.ones(len(df), bool)
    tmp = Path("/dev/shm/rsn_prior")
    tmp.mkdir(exist_ok=True)
    ev_path, out_path = tmp / f"cev_{os.getpid()}.csv", tmp / f"cout_{os.getpid()}.csv"
    cols = {}
    for v in variants:
        os.environ["V2_LS_BANDS"] = VARIANT_TOKENS[v]
        os.environ["V2_PI_QSO"] = pi_table_of(v)
        ev.to_csv(ev_path, index=False)
        LV.run(ev_path, out_path)
        o = table_io.read_table(out_path)
        cols[v] = o.primary_class.to_numpy()
        cols[f"pq_{v}"] = o.p_qso.to_numpy()
    os.environ["V2_LS_BANDS"] = ""
    os.environ["V2_PI_QSO"] = ""
    ev_path.unlink(missing_ok=True)
    out_path.unlink(missing_ok=True)
    d = pd.DataFrame(cols)[top]
    d["std_r"] = pd.to_numeric(df.get("std_mag__ls_r"), errors="coerce").to_numpy()[top] if "std_mag__ls_r" in df else np.nan
    d.insert(0, "object_id", df.object_id.to_numpy()[top])
    d.insert(0, "region", region)
    d.insert(0, "arm", arm)
    d.insert(0, "task", task)
    d["touched"] = touched[top]
    d["flux_pos"] = (fl > 0)[top]
    d["has_r_chain"] = np.isfinite(r0)[top]
    return d


def l3(a) -> int:
    jobs = []
    for item in a.cones:
        task, root = item.split("=", 1)
        arms = pd.read_csv(B / "lowlat_qso" / task / "arms.csv")
        arms = arms[arms.arm == "B_control"]
        jobs += [(task, "B_control", r, root, a.variants.split(",")) for r in arms.region]
    t0 = time.time()
    parts = []
    with ProcessPoolExecutor(max_workers=a.jobs, initializer=R._init_worker, initargs=("",)) as ex:
        for i, d in enumerate(ex.map(_cone_job, jobs)):
            parts.append(d)
            if i % 20 == 0:
                print(f"{i + 1}/{len(jobs)} ({time.time() - t0:.0f} s)", flush=True)
    X = pd.concat(parts, ignore_index=True)
    a.out.mkdir(parents=True, exist_ok=True)
    X[X.touched].to_csv(a.out / "L3_control_arm_touched_objects.csv.gz", index=False)  # the objects the switch touches (the counts below use every independent object)
    area = R.AREA_EACH
    rows, moves = [], []
    for task, g in X.groupby("task"):
        cones = g.region.nunique()
        for v in a.variants.split(","):
            q = g[v] == "QSO"
            rows.append(dict(task=task, variant=v, cones=cones, area_deg2=round(cones * area, 3), independent=len(g), touched=int(g.touched.sum()), qso_all=int(q.sum()), qso_touched=int((q & g.touched).sum()),
                             qso_density_all=round(q.sum() / (cones * area), 1), qso_density_touched=round((q & g.touched).sum() / (cones * area), 1)))
            if v != "none":
                for c1 in ("GALAXY", "STAR", "UNKNOWN", "QSO"):
                    moves.append(dict(task=task, variant=v, qso_none_to=c1, objects=int(((g["none"] == "QSO") & (g[v] == c1)).sum())))
                moves.append(dict(task=task, variant=v, qso_none_to="(other->QSO)", objects=int(((g["none"] != "QSO") & (g[v] == "QSO")).sum())))
    cand = []
    for task, g in X.groupby("task"):
        rr = (g.std_r >= 22.0) & (g.std_r < 24.0) & g.touched
        for v in a.variants.split(","):
            cand.append(dict(task=task, variant=v, touched_with_std_r_22_24=int(rr.sum()), qso_label=int((rr & (g[v] == "QSO")).sum()), candidate_p_ge_0_1=int((rr & (g[v] != "QSO") & (g[f"pq_{v}"] >= 0.1)).sum())))
    pd.DataFrame(cand).to_csv(a.out / "L3_candidate_range.csv", index=False)
    pd.DataFrame(rows).to_csv(a.out / "L3_control_arm_counts.csv", index=False)
    pd.DataFrame(moves).to_csv(a.out / "L3_control_arm_moves.csv", index=False)
    print(pd.DataFrame(rows).to_string(index=False))
    print(pd.DataFrame(moves).to_string(index=False))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("stage5")
    s.add_argument("--run", default="base")
    s.add_argument("--out", type=Path, required=True)
    s.add_argument("--fields", default="")
    s.add_argument("--jobs", type=int, default=4)
    c = sub.add_parser("l3")
    c.add_argument("--cones", nargs="+", required=True, metavar="TASK=DIR", help="e.g. rless_confirm=SCRATCH/rless (DIR holds var/none/<region>/classified_objects.csv)")
    c.add_argument("--out", type=Path, required=True)
    c.add_argument("--variants", default="none,rsn_flux,rsn_limit,rsn_post")
    c.add_argument("--jobs", type=int, default=4)
    t = sub.add_parser("tables")
    t.add_argument("--s5", type=Path, required=True)
    t.add_argument("--out", type=Path, required=True)
    t.add_argument("--fields", default="")
    for name in ("stage5", "tables"):
        sp = sub.choices[name]
        sp.add_argument("--deep", type=Path, required=True)
        sp.add_argument("--fields-file", type=Path, required=True)
        sp.add_argument("--variants", default="none,rsn_flux,rsn_limit,rsn_post,probe24")
    a = ap.parse_args()
    t0 = RI.start()
    if a.cmd == "l3":
        rc = l3(a)
        RI.write(a.out, inputs=[Path(c.split("=", 1)[1]) / "var" / "none" for c in a.cones] + [B / "lowlat_qso" / c.split("=", 1)[0] / "arms.csv" for c in a.cones], t0=t0, note="task ro, L3: Stage 5 re-run on the control cones of the r-less samples")
        return rc
    FQ.FIELDS = FQ.load_fields(a.fields_file)
    rc = stage5(a) if a.cmd == "stage5" else tables(a)
    RI.write(a.out, inputs=[a.fields_file, a.deep / f"run_{getattr(a, 'run', 'base')}"] + ([a.s5] if a.cmd == "tables" else []), t0=t0, note=f"task ro, {a.cmd}: variants {a.variants}")
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
