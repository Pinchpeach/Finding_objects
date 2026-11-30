#!/usr/bin/env python3
"""Where the QSO labels of the r-less Legacy Surveys bricks come from (task "do", 2026-11-30; calibration sample = the cones of the tasks "teo" and "go").

    python dissect_rless_labels.py objects --cones NAME=SCRATCH_DIR ... --arms NAME=arms.csv ... --out DIR
    python dissect_rless_labels.py ablate  --cones ... --arms ... --out DIR [--jobs 4]
    python dissect_rless_labels.py tables  --out DIR
    python dissect_rless_labels.py r4b     --cones ... --arms ... --out DIR

``SCRATCH_DIR`` holds ``var/<variant>/<cone>/classified_objects.csv`` (variants ``none`` = the default and ``ki_pzq`` = ``V2_LS_BANDS=knn_imaged,prior_z_qso``)
and ``work/<cone>/raw`` (the saved blind raw files; ``ls_bands_variants.py classify`` made the classified tables from them).  ``arms.csv`` names the arm (``A_rless``: r-less
bricks, ``B_control``: bricks with r) of every cone.  Only independent objects are counted (``parent_object_id`` empty, ``dissect_ls_cones.top_level``).

``objects``  one row per independent object that either variant labels QSO: the label path, the evidence-only class, the prior factors, the QSO voters, morphology, observed bands, colours.
``ablate``   counterfactual.  The classified table, minus the columns of Stage 5, is the table Stage 5 reads (``Preprocess/05_likelihood_vectors.run``; run again unchanged it
             reproduces every label -- the ``none`` ablation checks this for every cone).  One evidence family at a time is removed from ``evidence_json`` of *every* object and
             Stage 5 is run again (same switch ``V2_LS_BANDS`` as the variant): the QSO labels that remain, and which baseline labels survive, show which family a label needs.
``tables``   summary tables of both.
``variants`` Stage 5 run again on every cone for the variants of ``VARIANT_SPECS`` (the switches of ``V2_LS_BANDS`` that act in Stage 5; ``knn_imaged`` / ``knn_robserved`` act in Stage 4 and are
             emulated by removing the ``LS-CKNN-001`` evidence of the rows they silence, which ``emu_imaged`` checks against the real candidate tables), the label of every independent object
``vtables``  the selection rule of ``PREREG_RLESS_VARIANTS_2026-11-30.md`` (A1-A4) per variant and sample, and the REX label composition.
``third``    the verdict (R0-R5) of ``PREREG_RLESS_THIRD_2026-11-30.md`` on the third sample: real-pipeline classified tables ``SCRATCH/var/<variant>/<cone>/classified_objects.csv``,
             the verdict of the selected variant, the same table for the other variants for information, the cost tables and the label destinations.
``r4b``      the QSO labels the candidate removes in the control bricks, object by object (their Legacy Surveys coverage in the raw rows).

A *family* is one rule (or a feature group of a rule) of ``evidence_json``; removing it is a thought experiment (the fusion was trained with it), not a proposed variant.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import math
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
V2 = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
import dissect_ls_cones as D  # noqa: E402
import run_info as RI  # noqa: E402

LS = "desi_legacy_surveys_dr10__"
VARIANTS = {"default": ("none", ""), "candidate": ("ki_pzq", "knn_imaged,prior_z_qso")}
CONE_RADIUS_ARCMIN = 4.0
AREA_EACH = math.pi * (CONE_RADIUS_ARCMIN / 60.0) ** 2  # deg^2 per cone
EXTENDED = D.EXTENDED
AB_TO_VEGA_W1W2 = 0.640  # (W1 - W2)_Vega = (W1 - W2)_AB + 0.640: AB = Vega + 2.699 (W1), + 3.339 (W2) (Jarrett et al. 2011; Preprocess/units.WISE_AB)

# evidence families (rule id, feature name without the "_present" flag)
LS_MORPH_FEATURES = {"dchisq_rex_rel_log", "size_sig_log"}
LS_COLOUR_FEATURES = {"g_r", "r_z", "z_w1", "w1_w2", "zw1_excess"}
FAMILIES = {
    "none": lambda rid, feat: False,
    "cknn": lambda rid, feat: rid == "LS-CKNN-001",
    "ls_morph_feat": lambda rid, feat: rid == "LS-COLOR-001" and feat in LS_MORPH_FEATURES,
    "ls_colour_feat": lambda rid, feat: rid == "LS-COLOR-001" and feat in LS_COLOUR_FEATURES,
    "ls_color_all": lambda rid, feat: rid == "LS-COLOR-001",
    "wise_color": lambda rid, feat: rid == "WISE-COLOR-001",
    "ls_morph_rules": lambda rid, feat: rid in ("LS-MORPH-001", "LS-MORPH-002"),
    "all_ls": lambda rid, feat: rid.startswith("LS-"),
    "no_qmag": lambda rid, feat: False,  # the magnitude prior is switched off in the worker (not an evidence family)
}
# columns Stage 5 writes (05_likelihood_vectors.run result_columns, secondary_class, lowlat hold column); they are removed before Stage 5 reads the table again
STAGE5_COLUMNS = (
    [f"likelihood_{c}" for c in ("star", "galaxy", "qso")] + [f"p_{c}" for c in ("star", "galaxy", "qso")] + [f"p_{c}_training_prior" for c in ("star", "galaxy", "qso")]
    + [f"field_prior_{c}" for c in ("star", "galaxy", "qso")]
    + ["prior_gaia_density", "prior_position", "prior_qso_magnitude", "prior_qso_veto", "prior_faint_star", "prior_faint_galaxy", "prior_layer",
       "coarse_probability_calibrated", "coarse_prior_adjusted", "coarse_score_semantics", "primary_class", "primary_confidence", "primary_margin",
       "classification_status", "classification_basis", "best_candidate_class", "best_candidate_probability", "primary_without_catalog",
       "secondary_class", "secondary_class_reason", "lowlat_qso_hold"]
)  # fmt: skip


def parse_pairs(items) -> dict[str, Path]:
    out = {}
    for it in items:
        k, _, v = it.partition("=")
        out[k] = Path(v)
    return out


def cone_list(a) -> pd.DataFrame:
    """One row per cone: task, arm, region, the scratch directory."""
    rows = []
    cones, arms = parse_pairs(a.cones), parse_pairs(a.arms)
    for task, root in cones.items():
        t = pd.read_csv(arms[task])
        for r in t.itertuples():
            rows.append(dict(task=task, arm=r.arm, region=r.region, root=str(root), ra=r.ra, dec=r.dec))
    out = pd.DataFrame(rows)
    if getattr(a, "limit", 0):
        out = out.groupby(["task", "arm"], group_keys=False).head(a.limit)
    return out


def classified(root: str, variant_dir: str, region: str) -> pd.DataFrame:
    return D.read_classified(Path(root) / "var" / variant_dir / region)


def num(c: pd.DataFrame, col: str) -> pd.Series:
    return pd.to_numeric(c[col], errors="coerce") if col in c else pd.Series(np.nan, index=c.index)


def observed_bands(c: pd.DataFrame) -> pd.Series:
    """The optical bands a Legacy Surveys row observed (``flux_ivar`` > 0), ``""`` for an object without any (including one without a Legacy Surveys row)."""
    s = pd.Series("", index=c.index, dtype=object)
    for b in "griz":
        s = s + np.where(num(c, f"{LS}flux_ivar_{b}").fillna(0) > 0, b, "")
    return s


def qso_voter_ids(ev_json) -> str:
    try:
        ev = json.loads(ev_json) if isinstance(ev_json, str) else []
    except ValueError:
        return ""
    return ";".join(sorted({e["rule_id"] for e in ev if e.get("class") in ("QSO", "EXTRAGALACTIC") and e.get("rule_id") and e.get("kind") != "linear_feature"}))


def families_present(ev_json) -> str:
    try:
        ev = json.loads(ev_json) if isinstance(ev_json, str) else []
    except ValueError:
        return ""
    f = set()
    for e in ev:
        rid = e.get("rule_id", "")
        feat = str(e.get("class", ""))[8:] if str(e.get("class", "")).startswith("FEATURE:") else ""
        feat = feat[:-8] if feat.endswith("_present") else feat
        for name, test in FAMILIES.items():
            if name not in ("none", "no_qmag", "ls_color_all", "all_ls") and test(rid, feat):
                f.add(name)
        if not rid.startswith(("LS-", "WISE-COLOR")):
            f.add("other:" + rid)
    return ";".join(sorted(f))


def cknn_score(ev_json) -> float:
    try:
        ev = json.loads(ev_json) if isinstance(ev_json, str) else []
    except ValueError:
        return np.nan
    for e in ev:
        if e.get("rule_id") == "LS-CKNN-001" and e.get("class") == "QSO":
            return float(e.get("score", np.nan))
    return np.nan


def object_rows(task, arm, region, root) -> pd.DataFrame:
    """The independent objects of one cone with the columns of both variants (rows aligned on ``object_id``)."""
    d = D.top_level(classified(root, "none", region))
    k = D.top_level(classified(root, "ki_pzq", region))
    if set(d.object_id) != set(k.object_id):
        raise SystemExit(f"{task}/{region}: the object ids of the two variants differ ({len(d)} against {len(k)})")
    k = k.set_index("object_id").loc[d.object_id.to_numpy()]
    out = pd.DataFrame(index=d.index)
    out["task"], out["arm"], out["region"] = task, arm, region
    out["object_id"], out["ra"], out["dec"] = d.object_id, num(d, "ra"), num(d, "dec")
    for tag, c in (("default", d.reset_index(drop=True)), ("candidate", k.reset_index(drop=True))):
        c.index = d.index
        out[f"label_{tag}"] = c.primary_class
        out[f"status_{tag}"] = c.classification_status
        out[f"basis_{tag}"] = c.classification_basis
        out[f"p_qso_{tag}"] = num(c, "p_qso")
        out[f"qmag_{tag}"] = num(c, "prior_qso_magnitude")
        out[f"voters_{tag}"] = c.evidence_json.map(qso_voter_ids)
        out[f"families_{tag}"] = c.evidence_json.map(families_present)
        out[f"cknn_qso_{tag}"] = c.evidence_json.map(cknn_score)
    out["p_qso_evidence"], out["p_galaxy_evidence"], out["p_star_evidence"] = num(d, "p_qso_training_prior"), num(d, "p_galaxy_training_prior"), num(d, "p_star_training_prior")
    ev = out[["p_star_evidence", "p_galaxy_evidence", "p_qso_evidence"]].to_numpy()
    out["evidence_class"] = np.where(np.isfinite(ev).all(axis=1), np.array(["STAR", "GALAXY", "QSO"])[np.nanargmax(np.where(np.isfinite(ev), ev, -1), axis=1)], "none")
    out["prior_position"], out["prior_qso_veto"] = num(d, "prior_position"), num(d, "prior_qso_veto")
    out["prior_faint_star"], out["prior_faint_galaxy"] = num(d, "prior_faint_star"), num(d, "prior_faint_galaxy")
    out["catalogs"] = d.catalogs
    out["obs"] = observed_bands(d)
    out["r_obs"] = out.obs.str.contains("r")
    out["has_ps1_r"] = num(d, "std_mag__ps1_r").notna()
    out["has_sdss_r"] = num(d, "std_mag__sdss_r").notna()
    out["gaia_g"] = num(d, "gaia_dr3__phot_g_mean_mag")
    raw = D.ls_raw(Path(root) / "work" / region)
    lc = D.ls_columns(d, raw)
    out["ls_type"], out["z_ab"] = lc.get("ls_type"), lc.ls_z
    out["ls_r_mag"] = num(d, "std_mag__ls_r")
    # W1 - W2 in the Vega system, the system of the literature thresholds (Stern et al. 2012: >= 0.8 Vega).  ``ls_w1_w2_color`` is AB (Legacy Surveys unWISE forced photometry); Vega = AB + 0.640
    # (units.WISE_AB: 2.699 - 3.339); ``wise_w1_w2_color`` is the AllWISE Vega colour (where an AllWISE row exists).  Review of task "do": the first tables compared the AB column with 0.8.
    out["w1_w2_ab"] = num(d, "ls_w1_w2_color")
    out["w1_w2_vega"] = (out.w1_w2_ab + AB_TO_VEGA_W1W2).fillna(num(d, "wise_w1_w2_color"))
    out["z_w1"] = num(d, "ls_z_w1_color")
    out["allwise_w1_w2"] = num(d, "wise_w1_w2_color")
    return out


def objects(a) -> int:
    t0 = RI.start()
    a.out.mkdir(parents=True, exist_ok=True)
    cones = cone_list(a)
    parts = []
    for r in cones.itertuples():
        parts.append(object_rows(r.task, r.arm, r.region, r.root))
    allo = pd.concat(parts, ignore_index=True)
    q = allo[(allo.label_default == "QSO") | (allo.label_candidate == "QSO")]
    q.to_csv(a.out / "qso_objects.csv.gz", index=False)
    cnt = allo.groupby(["task", "arm"]).agg(cones=("region", "nunique"), objects=("object_id", "size"), qso_default=("label_default", lambda s: int((s == "QSO").sum())), qso_candidate=("label_candidate", lambda s: int((s == "QSO").sum())))
    cnt["area_deg2"] = (cnt.cones * AREA_EACH).round(3)
    cnt.to_csv(a.out / "counts_by_task_arm.csv")
    allo[["task", "arm", "region", "object_id", "label_default", "label_candidate", "obs", "r_obs", "ls_type", "z_ab", "w1_w2_vega"]].to_csv(a.out / "objects_all_slim.csv.gz", index=False)
    print(cnt.to_string())
    RI.write_args(a, t0=t0)
    return 0


# ---------------------------------------------------------------- counterfactual
def _load_stage5():
    sys.path.insert(0, str(V2 / "Preprocess"))
    sys.path.insert(0, str(V2))
    spec = importlib.util.spec_from_file_location("lv5", V2 / "Preprocess" / "05_likelihood_vectors.py")
    lv = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(lv)
    return lv


_LV = None


def _init_worker(ls_bands: str):
    global _LV
    os.environ["V2_LS_BANDS"] = ls_bands
    os.environ["V2_LOWLAT_QSO"] = ""
    _LV = _load_stage5()


def drop_family(ev_json, family: str):
    try:
        ev = json.loads(ev_json) if isinstance(ev_json, str) else []
    except ValueError:
        return ev_json
    test = FAMILIES[family]
    keep = []
    for e in ev:
        rid = e.get("rule_id", "")
        feat = str(e.get("class", ""))[8:] if str(e.get("class", "")).startswith("FEATURE:") else ""
        feat = feat[:-8] if feat.endswith("_present") else feat
        if not test(rid, feat):
            keep.append(e)
    return json.dumps(keep)


def ablate_cone(job):
    """Stage 5 run again on one cone for every ablation; returns (counts rows, baseline-QSO-object label rows)."""
    task, arm, region, root, variant_dir, families = job
    import table_io  # noqa: E402  (Preprocess is on sys.path after _load_stage5)

    df = D.read_classified(Path(root) / "var" / variant_dir / region)
    ev = df.drop(columns=[c for c in STAGE5_COLUMNS if c in df.columns])
    tmp = Path("/dev/shm/rless_cause")
    tmp.mkdir(exist_ok=True)
    ev_path, out_path = tmp / f"ev_{os.getpid()}.csv", tmp / f"out_{os.getpid()}.csv"
    top = df.parent_object_id.isna() if "parent_object_id" in df else pd.Series(True, index=df.index)
    base_qso = (df.primary_class == "QSO") & top
    counts, labels = [], []
    orig_mag = _LV.QSO_OPT.magnitude_prior
    for fam in families:
        e = ev.copy()
        if fam == "no_qmag":
            _LV.QSO_OPT.magnitude_prior = lambda d, half=False: np.ones(len(d))
        else:
            _LV.QSO_OPT.magnitude_prior = orig_mag
            if fam != "none":
                e["evidence_json"] = e.evidence_json.map(lambda s: drop_family(s, fam))
        e.to_csv(ev_path, index=False)
        _LV.run(ev_path, out_path)
        o = table_io.read_table(out_path)
        _LV.QSO_OPT.magnitude_prior = orig_mag
        lab = o.primary_class.reset_index(drop=True)
        n_top = int(top.sum())
        counts.append(dict(task=task, arm=arm, region=region, variant=variant_dir, ablation=fam, objects=n_top, qso=int(((lab == "QSO").to_numpy() & top.to_numpy()).sum()),
                           baseline_qso=int(base_qso.sum()), baseline_qso_kept=int(((lab == "QSO").to_numpy() & base_qso.to_numpy()).sum()),
                           label_mismatch_all_rows=int((lab.to_numpy() != df.primary_class.to_numpy()).sum()) if fam == "none" else -1,
                           qso_mismatch=int(((lab == "QSO").to_numpy() != (df.primary_class == "QSO").to_numpy()).sum()) if fam == "none" else -1))  # a later stage (the 2.55.0 detection-quality gate) turns some Stage-5 labels into UNKNOWN / UNCONFIRMED
        sub = pd.DataFrame(dict(task=task, arm=arm, region=region, variant=variant_dir, ablation=fam, object_id=df.object_id[base_qso].to_numpy(), label=lab[base_qso.to_numpy()].to_numpy()))
        labels.append(sub)
    ev_path.unlink(missing_ok=True)
    out_path.unlink(missing_ok=True)
    return counts, pd.concat(labels, ignore_index=True)


def ablate(a) -> int:
    t0 = RI.start()
    a.out.mkdir(parents=True, exist_ok=True)
    cones = cone_list(a)
    families = a.families.split(",")
    counts, labels = [], []
    for tag, (vdir, ls_bands) in VARIANTS.items():
        jobs = [(r.task, r.arm, r.region, r.root, vdir, families) for r in cones.itertuples()]
        with ProcessPoolExecutor(max_workers=a.jobs, initializer=_init_worker, initargs=(ls_bands,)) as pool:
            for c, l in pool.map(ablate_cone, jobs):
                counts += c
                labels.append(l)
        print(f"{tag}: {len(jobs)} cones done", flush=True)
    C = pd.DataFrame(counts)
    C.to_csv(a.out / "ablation_counts_by_cone.csv", index=False)
    pd.concat(labels, ignore_index=True).to_csv(a.out / "ablation_baseline_qso_labels.csv.gz", index=False)
    n0 = C[C.ablation == "none"]
    print(f"baseline reproduction: {int((n0.label_mismatch_all_rows != 0).sum())} of {len(n0)} (variant, cone) runs differ from the stored labels in {int(n0.label_mismatch_all_rows.sum())} of {int(n0.objects.sum())} objects; "
          f"QSO labels that differ: {int(n0.qso_mismatch.sum())}")
    RI.write_args(a, t0=t0)
    return 0


# ---------------------------------------------------------------- tables
def tables(a) -> int:
    t0 = RI.start()
    out = a.out
    q = pd.read_csv(out / "qso_objects.csv.gz", low_memory=False)
    allo = pd.read_csv(out / "objects_all_slim.csv.gz", low_memory=False)
    area = allo.groupby(["task", "arm"]).region.nunique() * AREA_EACH
    area_arm = allo.groupby("arm").region.nunique() * AREA_EACH
    rows = []
    for tag in ("default", "candidate"):
        for arm, g in q.groupby("arm"):
            g = g[g[f"label_{tag}"] == "QSO"]
            n = len(g)
            if n == 0:
                continue
            ext = g.ls_type.isin(EXTENDED)
            rows.append(dict(variant=tag, arm=arm, qso_labels=n, per_deg2=round(n / area_arm[arm]),
                             basis_evidence=round((g[f"basis_{tag}"] == "evidence").mean(), 4),
                             evidence_class_qso=round((g.evidence_class == "QSO").mean(), 4),
                             qmag_is_1=round((g[f"qmag_{tag}"] == 1.0).mean(), 4),
                             r_observed=round(g.r_obs.mean(), 4),
                             extended=round(ext.mean(), 4), rex=round((g.ls_type == "REX").mean(), 4), psf=round((g.ls_type == "PSF").mean(), 4),
                             median_w1_w2_vega=round(g.w1_w2_vega.median(), 3), median_w1_w2_ab=round(g.w1_w2_ab.median(), 3), w1_w2_missing=round(g.w1_w2_vega.isna().mean(), 4),
                             w1_w2_vega_ge_0p8_stern_of_measured=round((g.w1_w2_vega.dropna() >= 0.8).mean(), 4), median_z=round(g.z_ab.median(), 2),
                             cknn_voter=round(g[f"families_{tag}"].fillna("").str.contains("cknn").mean(), 4),
                             cknn_qso_ge_0p5=round((g[f"cknn_qso_{tag}"] >= 0.5).mean(), 4)))
    pd.DataFrame(rows).to_csv(out / "provenance_summary.csv", index=False)
    print(pd.DataFrame(rows).T.to_string())
    # by observed-band pattern and arm (labels per object)
    p = allo.groupby(["arm", "obs"]).agg(objects=("object_id", "size"), qso_default=("label_default", lambda s: int((s == "QSO").sum())), qso_candidate=("label_candidate", lambda s: int((s == "QSO").sum()))).reset_index()
    p["rate_default_pct"] = (100 * p.qso_default / p.objects).round(3)
    p["rate_candidate_pct"] = (100 * p.qso_candidate / p.objects).round(3)
    p.sort_values(["arm", "objects"], ascending=[True, False]).to_csv(out / "by_observed_bands.csv", index=False)
    # ablations
    cf = out / "ablation_counts_by_cone.csv"
    if cf.exists():
        C = pd.read_csv(cf)
        C["area"] = AREA_EACH
        t = C.groupby(["variant", "arm", "ablation"]).agg(cones=("region", "nunique"), objects=("objects", "sum"), qso=("qso", "sum"), baseline_qso=("baseline_qso", "sum"), baseline_qso_kept=("baseline_qso_kept", "sum"), area=("area", "sum")).reset_index()
        t["per_deg2"] = (t.qso / t.area).round(0)
        t["baseline_labels_kept_pct"] = (100 * t.baseline_qso_kept / t.baseline_qso).round(1)
        base = t[t.ablation == "none"].set_index(["variant", "arm"]).qso
        t["qso_vs_none_pct"] = [round(100 * (r.qso - base[(r.variant, r.arm)]) / base[(r.variant, r.arm)], 1) for r in t.itertuples()]
        t.to_csv(out / "ablation_summary.csv", index=False)
        print(t[["variant", "arm", "ablation", "qso", "per_deg2", "qso_vs_none_pct", "baseline_labels_kept_pct"]].to_string())
    RI.write_args(a, t0=t0)
    return 0


# ---------------------------------------------------------------- R4b
def r4b(a) -> int:
    """The QSO labels the candidate removes in the control bricks, with the raw Legacy Surveys coverage of every object."""
    t0 = RI.start()
    a.out.mkdir(parents=True, exist_ok=True)
    cones = cone_list(a)
    cones = cones[cones.arm == "B_control"]
    rows = []
    for r in cones.itertuples():
        o = object_rows(r.task, r.arm, r.region, r.root)
        lost = o[(o.label_default == "QSO") & (o.label_candidate != "QSO")]
        if lost.empty:
            continue
        raw = D.ls_raw(Path(r.root) / "work" / r.region)
        d = D.top_level(classified(r.root, "none", r.region)).set_index("object_id")
        for x in lost.itertuples():
            row = d.loc[x.object_id]
            lid = row.get("ls_id")
            rr = raw[raw.ls_id == lid].iloc[0] if len(raw) and lid is not None and (raw.ls_id == lid).any() else None
            g = lambda c: (float(rr[c]) if rr is not None and c in rr.index and pd.notna(rr[c]) else np.nan)  # noqa: E731
            rows.append(dict(task=x.task, region=x.region, object_id=x.object_id, ra=x.ra, dec=x.dec, label_candidate=x.label_candidate, obs=x.obs, ls_type=x.ls_type, z_ab=x.z_ab,
                             w1_w2_vega=x.w1_w2_vega, allwise_w1_w2=x.allwise_w1_w2, catalogs=x.catalogs, p_qso_default=x.p_qso_default, p_qso_candidate=x.p_qso_candidate,
                             nobs_g=g("nobs_g"), nobs_r=g("nobs_r"), nobs_i=g("nobs_i"), nobs_z=g("nobs_z"), flux_r=g("flux_r"), flux_ivar_r=g("flux_ivar_r"), maskbits=g("maskbits"),
                             brickname=(str(rr["brickname"]) if rr is not None and "brickname" in rr.index else ""), has_ps1_r=x.has_ps1_r, has_sdss_r=x.has_sdss_r, gaia_g=x.gaia_g))
    L = pd.DataFrame(rows)
    L.to_csv(a.out / "r4b_lost_control_labels.csv", index=False)
    print(len(L), "lost control labels;  r observed (flux_ivar_r > 0):", int((L.flux_ivar_r > 0).sum()), " nobs_r == 0:", int((L.nobs_r == 0).sum()), " W1-W2 >= 0.8 (Vega; AllWISE):", int((L.allwise_w1_w2 >= 0.8).sum()), " (Vega; LS unWISE + 0.640 where there is a colour):", int((L.w1_w2_vega >= 0.8).sum()), " with a colour:", int(L.w1_w2_vega.notna().sum()))
    print(L.obs.value_counts().to_dict(), L.label_candidate.value_counts().to_dict())
    RI.write_args(a, t0=t0)
    return 0


# ---------------------------------------------------------------- variants
# name: (base table of the scratch directory, V2_LS_BANDS for Stage 5, emulated Stage-4 colour-kNN rule)
VARIANT_SPECS = {
    "default": ("none", "", ""),
    "candidate": ("ki_pzq", "knn_imaged,prior_z_qso", ""),
    "pz": ("none", "prior_z", ""),
    "pz_rc": ("none", "prior_z,rchain_clean", ""),
    "rc": ("none", "rchain_clean", ""),
    "hold": ("none", "hold_rless", ""),
    "hold_ls": ("none", "hold_rless_ls", ""),
    "ki_pz_rc": ("ki_pzq", "knn_imaged,prior_z,rchain_clean", ""),
    "kr_pz_rc": ("none", "knn_robserved,prior_z,rchain_clean", "robserved"),
    "cand_rc": ("ki_pzq", "knn_imaged,prior_z_qso,rchain_clean", ""),
    "emu_imaged": ("none", "knn_imaged,prior_z_qso", "imaged"),
    # added after the first calibration (PREREG_RLESS_VARIANTS addendum 1): the r stand-in with the control-brick colour offset
    "pzr_rc": ("none", "prior_zr,rchain_clean", ""),
    "ki_pzr_rc": ("ki_pzq", "knn_imaged,prior_zr,rchain_clean", ""),
    "kr_pzr_rc": ("none", "knn_robserved,prior_zr,rchain_clean", "robserved"),
}
FIRST_LIST = ("default", "candidate", "pz", "pz_rc", "rc", "hold", "hold_ls", "ki_pz_rc", "kr_pz_rc", "cand_rc", "emu_imaged")
Z_LIMIT = 22.7  # R2 / R3 of PREREG_RLESS_DENSITY (r < 23 -> z_AB < 22.7 with r - z = 0.3)
LITERATURE_U = 304.0  # deg^-2 to r < 23 (Palanque-Delabrouille et al. 2016, Sect. 6)
REX_BINS = ((21.5, 22.0), (22.0, 22.7))


def _observed(df: pd.DataFrame, band: str) -> pd.Series:
    return pd.to_numeric(df.get(f"{LS}flux_ivar_{band}", pd.Series(np.nan, index=df.index)), errors="coerce").fillna(0) > 0


def _drop_cknn(ev_json, silence: bool):
    if not silence:
        return ev_json
    try:
        ev = json.loads(ev_json) if isinstance(ev_json, str) else []
    except ValueError:
        return ev_json
    return json.dumps([e for e in ev if e.get("rule_id") != "LS-CKNN-001"])


def variant_job(job):
    import table_io  # noqa: E402

    task, arm, region, root, names = job
    base = {b: D.read_classified(Path(root) / "var" / b / region) for b in {VARIANT_SPECS[n][0] for n in names}}
    tmp = Path("/dev/shm/rless_cause")
    tmp.mkdir(exist_ok=True)
    ev_path, out_path = tmp / f"vev_{os.getpid()}.csv", tmp / f"vout_{os.getpid()}.csv"
    cols = {}
    for name in names:
        b, tokens, cknn = VARIANT_SPECS[name]
        df = base[b]
        ev = df.drop(columns=[c for c in STAGE5_COLUMNS if c in df.columns])
        if cknn:
            silence = ~(_observed(df, "g") | _observed(df, "r") | _observed(df, "i")) if cknn == "imaged" else ~_observed(df, "r")
            ev["evidence_json"] = [_drop_cknn(s, bool(m)) for s, m in zip(ev.evidence_json, silence)]
        os.environ["V2_LS_BANDS"] = tokens
        ev.to_csv(ev_path, index=False)
        _LV.run(ev_path, out_path)
        o = table_io.read_table(out_path)
        top = (df.parent_object_id.isna() if "parent_object_id" in df else pd.Series(True, index=df.index)).to_numpy()
        cols[name] = pd.Series(o.primary_class.to_numpy()[top], index=df.object_id[top].astype(str).to_numpy())
    ev_path.unlink(missing_ok=True)
    out_path.unlink(missing_ok=True)
    out = pd.DataFrame(cols)
    out.insert(0, "object_id", out.index)
    out.insert(0, "region", region)
    out.insert(0, "arm", arm)
    out.insert(0, "task", task)
    return out.reset_index(drop=True)


def variants(a) -> int:
    t0 = RI.start()
    a.out.mkdir(parents=True, exist_ok=True)
    cones = cone_list(a)
    names = ["default"] + [n for n in (a.only or [n for n in FIRST_LIST if n != "default"]) if n != "default"]
    jobs = [(r.task, r.arm, r.region, r.root, names) for r in cones.itertuples()]
    with ProcessPoolExecutor(max_workers=a.jobs, initializer=_init_worker, initargs=("",)) as pool:
        parts = list(pool.map(variant_job, jobs))
    L = pd.concat(parts, ignore_index=True)
    L.to_csv(a.out / ("variant_labels.csv.gz" if not a.only else "variant_labels_added.csv.gz"), index=False)
    d = L["default"]
    print(f"{len(L)} independent objects; labels that differ from the default: " + ", ".join(f"{v}={int((L[v] != d).sum())}" for v in names if v != "default"))
    if "emu_imaged" in L and "candidate" in L:
        print(f"emulation check: emu_imaged equals candidate for {(L.emu_imaged == L.candidate).mean():.5f} of the objects ({int((L.emu_imaged != L.candidate).sum())} differ)")
    RI.write_args(a, t0=t0)
    return 0


def _slim(a) -> pd.DataFrame:
    """The committed slim tables of the two tasks (z_AB as the density check defined it, LS type, the r flux ivar)."""
    parts = []
    for task, path in parse_pairs(a.slim).items():
        s = pd.read_csv(path / "objects_slim.csv.gz", low_memory=False)
        s["task"], s["object_id"] = task, s.object_id.astype(str)
        parts.append(s[["task", "arm", "region", "object_id", "z_ab", "ls_type", "ivar_r"]])
    return pd.concat(parts, ignore_index=True)


def vtables(a) -> int:
    t0 = RI.start()
    L = pd.read_csv(a.out / "variant_labels.csv.gz", low_memory=False)
    L["object_id"] = L.object_id.astype(str)
    for extra in a.extra_labels or []:
        E = pd.read_csv(extra, low_memory=False)
        E["object_id"] = E.object_id.astype(str)
        assert (E.default.to_numpy() == L.default.to_numpy()).all() and (E.object_id.to_numpy() == L.object_id.to_numpy()).all(), "the extra labels are not of the same objects / default"
        for c in E.columns:
            if c not in L.columns:
                L[c] = E[c].to_numpy()
    S = _slim(a)
    X = L.merge(S, on=["task", "arm", "region", "object_id"], how="left")
    assert X.z_ab.notna().sum() > 0.8 * len(X), "the slim tables do not match the labels"
    cones = X.groupby(["task", "arm"]).region.nunique()
    names = [n for n in VARIANT_SPECS if n in X.columns]
    r_obs = X.ivar_r > 0
    rows, comp = [], []
    for task, g in X.groupby("task"):
        area = {arm: cones[(task, arm)] * AREA_EACH for arm in ("A_rless", "B_control")}
        dens_b_default = ((g["default"] == "QSO") & (g.arm == "B_control") & (g.z_ab < Z_LIMIT)).sum() / area["B_control"]
        robs = g.ivar_r > 0
        for v in names:
            lab = g[v]
            qa = ((lab == "QSO") & (g.arm == "A_rless") & (g.z_ab < Z_LIMIT)).sum() / area["A_rless"]
            qb = ((lab == "QSO") & (g.arm == "B_control") & (g.z_ab < Z_LIMIT)).sum() / area["B_control"]
            changed_robs = int(((lab != g["default"]) & robs).sum())
            qso0_robs = int(((g["default"] == "QSO") & robs).sum())
            lost_robs = int(((g["default"] == "QSO") & (lab != "QSO") & robs).sum())
            lost_b_all = int(((g["default"] == "QSO") & (lab != "QSO") & (g.arm == "B_control")).sum())
            qso0_b = int(((g["default"] == "QSO") & (g.arm == "B_control")).sum())
            ok = {}
            # A4: REX without r in arm A against REX with r in arm B, per z bin
            a4 = True
            for lo, hi in REX_BINS:
                za = g[(g.arm == "A_rless") & ~robs & (g.ls_type == "REX") & (g.z_ab >= lo) & (g.z_ab < hi)]
                zb = g[(g.arm == "B_control") & robs & (g.ls_type == "REX") & (g.z_ab >= lo) & (g.z_ab < hi)]
                fa = {c: float((za[v] == c).mean()) if len(za) else np.nan for c in ("GALAXY", "STAR", "QSO", "UNKNOWN")}
                fb = {c: float((zb["default"] == c).mean()) if len(zb) else np.nan for c in ("GALAXY", "STAR", "QSO", "UNKNOWN")}
                comp.append(dict(task=task, variant=v, z_lo=lo, z_hi=hi, n_A_nor=len(za), n_B_r=len(zb), **{f"A_{c}": round(x, 4) for c, x in fa.items()}, **{f"B_{c}": round(x, 4) for c, x in fb.items()}))
                a4 &= bool(len(za) > 0 and len(zb) > 0 and abs(fa["GALAXY"] - fb["GALAXY"]) <= 0.10 and fa["STAR"] <= 0.10)
            ok["A1"] = bool(qa <= 1.5 * LITERATURE_U and qa <= 2.5 * dens_b_default)
            ok["A2"] = bool(changed_robs <= 0.001 * int(robs.sum()) and (qso0_robs == 0 or lost_robs <= 0.05 * qso0_robs))
            ok["A3"] = bool(qb >= 0.4 * LITERATURE_U)
            ok["A4"] = a4
            rows.append(dict(task=task, variant=v, tokens=VARIANT_SPECS[v][1], emulated_knn=VARIANT_SPECS[v][2], qso_A_per_deg2_z_lt_22p7=round(qa), qso_B_per_deg2_z_lt_22p7=round(qb), control_default_per_deg2=round(dens_b_default),
                             changed_r_observed=changed_robs, r_observed_objects=int(robs.sum()), qso_lost_r_observed=lost_robs, qso_default_r_observed=qso0_robs, qso_lost_control_all=lost_b_all, qso_default_control_all=qso0_b,
                             changed_all=int((lab != g["default"]).sum()), **ok, all_pass=all(ok.values())))
    R = pd.DataFrame(rows)
    R.to_csv(a.out / "variant_selection.csv", index=False)
    pd.DataFrame(comp).to_csv(a.out / "variant_rex_composition.csv", index=False)
    both = R.groupby("variant").agg(all_pass=("all_pass", "all"), A1=("A1", "all"), A2=("A2", "all"), A3=("A3", "all"), A4=("A4", "all")).reindex(names)
    both["tokens"] = [len([t for t in VARIANT_SPECS[v][1].split(",") if t]) for v in names]
    both["qso_A_density_max"] = R.groupby("variant").qso_A_per_deg2_z_lt_22p7.max().reindex(names)
    both.to_csv(a.out / "variant_selection_both_samples.csv")
    with pd.option_context("display.width", 220, "display.max_columns", 30):
        print(R[["task", "variant", "qso_A_per_deg2_z_lt_22p7", "qso_B_per_deg2_z_lt_22p7", "changed_r_observed", "qso_lost_r_observed", "A1", "A2", "A3", "A4"]].to_string(index=False))
        print(both.to_string())
    RI.write_args(a, t0=t0)
    return 0


def third(a) -> int:
    """Verdict of the pre-registered third sample (PREREG_RLESS_THIRD_2026-11-30.md, R0-R5).  Counts independent objects; z_AB as the density check (flux_z with the MW transmission guarded)."""
    t0 = RI.start()
    a.out.mkdir(parents=True, exist_ok=True)
    arms = pd.read_csv(a.arms)
    arms = arms[[(a.scratch / "var" / "none" / r / "classified_objects.csv").exists() for r in arms.region]]
    frames = []
    for r in arms.itertuples():
        d = D.top_level(D.read_classified(a.scratch / "var" / "none" / r.region))
        t = pd.to_numeric(d.get(f"{LS}mw_transmission_z", pd.Series(1.0, index=d.index)), errors="coerce")
        t = t.where((t > 0) & (t <= 1.2), 1.0)
        fz = pd.to_numeric(d.get("flux_z", pd.Series(np.nan, index=d.index)), errors="coerce")
        x = pd.DataFrame(dict(arm=r.arm, region=r.region, object_id=d.object_id.astype(str).to_numpy(), z_ab=(22.5 - 2.5 * np.log10((fz / t).where(fz > 0))).to_numpy(),
                              ls_type=d.get(f"{LS}type", pd.Series(np.nan, index=d.index)).to_numpy(), ivar_r=pd.to_numeric(d.get(f"{LS}flux_ivar_r", pd.Series(np.nan, index=d.index)), errors="coerce").to_numpy(),
                              has_ls=d.catalogs.astype(str).str.contains("DESI Legacy Surveys DR10", regex=False).to_numpy()))
        for v in a.variants:
            cv = D.top_level(D.read_classified(a.scratch / "var" / v / r.region))
            x[v] = pd.Series(cv.primary_class.to_numpy(), index=cv.object_id.astype(str).to_numpy()).reindex(x.object_id).to_numpy()
        frames.append(x)
    X = pd.concat(frames, ignore_index=True)
    cones = X.groupby("arm").region.nunique()
    area = {arm: cones[arm] * AREA_EACH for arm in cones.index}
    robs = X.ivar_r > 0
    base = "none"
    ctl_default = float(((X[base] == "QSO") & (X.arm == "B_control") & (X.z_ab < Z_LIMIT)).sum() / area["B_control"])
    a_default = float(((X[base] == "QSO") & (X.arm == "A_rless") & (X.z_ab < Z_LIMIT)).sum() / area["A_rless"])
    rows, comp, cost, dest = [], [], [], []
    for v in a.variants:
        lab = X[v]
        qa = float(((lab == "QSO") & (X.arm == "A_rless") & (X.z_ab < Z_LIMIT)).sum() / area["A_rless"])
        qb = float(((lab == "QSO") & (X.arm == "B_control") & (X.z_ab < Z_LIMIT)).sum() / area["B_control"])
        changed = int(((lab != X[base]) & robs).sum())
        q0 = int(((X[base] == "QSO") & robs).sum())
        lost = int(((X[base] == "QSO") & (lab != "QSO") & robs).sum())
        r5 = True
        for lo, hi in REX_BINS:
            za = X[(X.arm == "A_rless") & ~robs & (X.ls_type == "REX") & (X.z_ab >= lo) & (X.z_ab < hi)]
            zb = X[(X.arm == "B_control") & robs & (X.ls_type == "REX") & (X.z_ab >= lo) & (X.z_ab < hi)]
            fa = {c: float((za[v] == c).mean()) if len(za) else np.nan for c in ("GALAXY", "STAR", "QSO", "UNKNOWN")}
            fb = {c: float((zb[base] == c).mean()) if len(zb) else np.nan for c in ("GALAXY", "STAR", "QSO", "UNKNOWN")}
            comp.append(dict(variant=v, z_lo=lo, z_hi=hi, n_A_nor=len(za), n_B_r=len(zb), **{f"A_{c}": round(x, 4) for c, x in fa.items()}, **{f"B_{c}": round(x, 4) for c, x in fb.items()}))
            r5 &= bool(len(za) > 0 and len(zb) > 0 and abs(fa["GALAXY"] - fb["GALAXY"]) <= 0.10 and fa["STAR"] <= 0.10)
        flags = dict(R0=bool(0.4 * LITERATURE_U <= ctl_default <= 1.5 * LITERATURE_U), R1=bool(a_default > 3 * LITERATURE_U), R2=bool(qa <= 1.5 * LITERATURE_U), R3=bool(qa <= 2.5 * ctl_default),
                     R4=bool(changed <= 0.001 * int(robs.sum()) and (q0 == 0 or lost <= 0.05 * q0)), R5=r5)
        rows.append(dict(variant=v, qso_A_per_deg2_z_lt_22p7=round(qa), qso_B_per_deg2_z_lt_22p7=round(qb), control_default_per_deg2=round(ctl_default), default_A_per_deg2=round(a_default), changed_r_observed=changed,
                         r_observed_objects=int(robs.sum()), qso_lost_r_observed=lost, qso_default_r_observed=q0, **flags, passes=all(flags.values())))
        ctl = (X.arm == "B_control") & (X[base] == "QSO") & (lab != "QSO")
        cost.append(dict(variant=v, control_qso_default=int(((X.arm == "B_control") & (X[base] == "QSO")).sum()), lost_all=int(ctl.sum()), lost_r_observed=int((ctl & robs).sum()), lost_ls_row_without_r=int((ctl & ~robs & X.has_ls).sum()),
                         lost_no_ls_row=int((ctl & ~X.has_ls).sum()), control_density_all_mags_default=round(float(((X[base] == "QSO") & (X.arm == "B_control")).sum() / area["B_control"])),
                         control_density_all_mags_variant=round(float(((lab == "QSO") & (X.arm == "B_control")).sum() / area["B_control"]))))
        gone = (X.arm == "A_rless") & (X[base] == "QSO") & (lab != "QSO")
        dest.append(dict(variant=v, qso_removed_in_A=int(gone.sum()), **{f"to_{c}": int((gone & (lab == c)).sum()) for c in ("GALAXY", "STAR", "UNKNOWN")}))
    R = pd.DataFrame(rows)
    R.to_csv(a.out / "verdict.csv", index=False)
    pd.DataFrame(comp).to_csv(a.out / "rex_composition.csv", index=False)
    pd.DataFrame(cost).to_csv(a.out / "costs_control.csv", index=False)
    pd.DataFrame(dest).to_csv(a.out / "qso_destinations_arm_A.csv", index=False)
    X.drop(columns=["has_ls"]).to_csv(a.out / "objects_slim.csv.gz", index=False)
    with pd.option_context("display.width", 220, "display.max_columns", 30):
        print(R.to_string(index=False))
        print(pd.DataFrame(cost).to_string(index=False))
        print(pd.DataFrame(dest).to_string(index=False))
    RI.write_args(a, t0=t0)
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("objects", "ablate", "tables", "r4b", "variants", "vtables", "third"):
        p = sub.add_parser(name)
        p.add_argument("--out", type=Path, required=True)
        if name == "vtables":
            p.add_argument("--slim", nargs="+", required=True, help="NAME=results directory holding objects_slim.csv.gz (z_AB, LS type, ivar_r of the committed density tables)")
            p.add_argument("--extra-labels", nargs="*", default=[], help="further variant_labels files of the same objects (the variants added after the first calibration)")
        if name == "variants":
            p.add_argument("--only", nargs="*", default=None, help="run only these variants (and the default), write variant_labels_added.csv.gz")
        if name == "third":
            p.add_argument("--arms", type=Path, required=True)
            p.add_argument("--scratch", type=Path, required=True)
            p.add_argument("--variants", nargs="+", default=["none", "ki_pzq"], help="variant directory names of the scratch; the first is the default")
        if name not in ("tables", "vtables", "third"):
            p.add_argument("--cones", nargs="+", required=True, help="NAME=scratch directory (var/<variant>/<cone>/classified_objects.csv, work/<cone>/raw)")
            p.add_argument("--arms", nargs="+", required=True, help="NAME=arms.csv")
            p.add_argument("--limit", type=int, default=0, help="only the first N cones of every task and arm (tests)")
        if name in ("ablate", "variants"):
            p.add_argument("--jobs", type=int, default=4)
        if name == "ablate":
            p.add_argument("--families", default=",".join(FAMILIES))
    a = ap.parse_args()
    return dict(objects=objects, ablate=ablate, tables=tables, r4b=r4b, variants=variants, vtables=vtables, third=third)[a.cmd](a)


if __name__ == "__main__":
    raise SystemExit(main())
