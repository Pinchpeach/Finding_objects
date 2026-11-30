#!/usr/bin/env python3
"""The ``V2_LS_BANDS`` variants on stored low-latitude cones (task "커", 2026-11-30).

    python ls_bands_variants.py classify --raw-root ROOT --names n1 n2 ... --regions fields.csv --scratch SCR [--raw-sub work|mask2] [--jobs 3]
    python ls_bands_variants.py tables   --scratch SCR --names n1 n2 ... --regions fields.csv --truth lowlat_truth.csv.gz --out OUT [--tag NAME]

``--raw-root ROOT`` holds ``<raw-sub>/<name>/raw/<tag>/`` (the blind raw files of a 3' cone, ``V2_SKIP_COLLECTORS=blind``; ``--raw-sub mask2`` = the copies of ``mask_ls_bands.py`` with the g, r, i
columns zeroed).  ``classify`` runs ``pipeline.py --raw-dir`` for every cone and every variant of ``VARIANTS`` (the switch value ``V2_LS_BANDS`` x ``V2_LOWLAT_QSO`` = nothing or ``surveys2``) and keeps
only ``classified_objects.csv`` (``SCR/<variant>/<name>/``).  ``tables`` counts, per cone and variant: the objects, the QSO labels that are NOT on a sample quasar (the sample quasar of a cone is
the object ``score_lowlat_qso.match_truth`` pairs with the quasar of the locked list inside it, ``dissect_ls_cones.sample_ids``), the sample quasars labelled QSO, and the objects whose primary class
differs from the run with no switch (matched by position; object ids are not stable between runs).  Nothing is chosen here: the table is the measurement.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
V2 = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
import dissect_ls_cones as D  # noqa: E402
import run_info as RI  # noqa: E402

TOKENS = {
    "none": "",
    "knn_optical": "knn_optical",
    "knn_imaged": "knn_imaged",
    "prior_z": "prior_z",
    "zonly_independent": "zonly_independent",
    "all3": "knn_imaged,prior_z,zonly_independent",
    "pz_qso": "prior_z_qso",  # post hoc decomposition of prior_z
    "pz_sg": "prior_z_sg",
    "ki_pzq": "knn_imaged,prior_z_qso",  # post hoc: the QSO-prior part of prior_z carries its whole effect on the QSO labels, the star/galaxy part is collateral
    "kr": "knn_robserved",  # post hoc: the kNN needs an observed r band
    "kr_pzq": "knn_robserved,prior_z_qso",
    "ki_zi": "knn_imaged,zonly_independent",  # the two-token bundles (the smallest bundle that meets the selection rule has to be searched)
    "ki_pz": "knn_imaged,prior_z",
    "pz_zi": "prior_z,zonly_independent",
    # task "do" (2.62.28): the variants of PREREG_RLESS_VARIANTS_2026-11-30.md (tokens rchain_clean, hold_rless, hold_rless_ls are new)
    "pz": "prior_z",
    "rc": "rchain_clean",
    "pz_rc": "prior_z,rchain_clean",
    "hold": "hold_rless",
    "hold_ls": "hold_rless_ls",
    "ki_pz_rc": "knn_imaged,prior_z,rchain_clean",
    "kr_pz_rc": "knn_robserved,prior_z,rchain_clean",
    "cand_rc": "knn_imaged,prior_z_qso,rchain_clean",
    "pzr_rc": "prior_zr,rchain_clean",  # the variant of the third sample selected on the calibration (rless_third/selected_variant.txt)
    "ki_pzr_rc": "knn_imaged,prior_zr,rchain_clean",
    "kr_pzr_rc": "knn_robserved,prior_zr,rchain_clean",
}
LOWLAT = {"": "", "s2": "surveys2"}
VARIANTS = [f"{t}{'' if l == '' else '+' + l}" for t in list(TOKENS)[:6] for l in LOWLAT]  # none, none+s2, knn_optical, ...; the bundles ki_zi, ki_pz, pz_zi are asked for by name


def spec(variant: str) -> tuple[str, str]:
    t, _, l = variant.partition("+")
    return TOKENS[t], LOWLAT[l]


def run_one(raw: Path, ra: float, dec: float, work: Path, ls_bands: str, lowlat: str, radius: float = 3.0, extra_env: dict | None = None) -> None:
    if (work / "classified_objects.csv").exists():
        return
    env = {k: v for k, v in os.environ.items() if k not in ("V2_LS_BANDS", "V2_LOWLAT_QSO")}
    env.update(V2_LS_BANDS=ls_bands, V2_LOWLAT_QSO=lowlat, **(extra_env or {}))
    r = subprocess.run([sys.executable, str(V2 / "pipeline.py"), "--raw-dir", str(raw), "--ra", str(ra), "--dec", str(dec), "--radius", f"{radius:g}", "--work", str(work)], env=env, capture_output=True, text=True)
    if r.returncode:
        raise SystemExit(f"pipeline failed for {work} (V2_LS_BANDS={ls_bands!r}, V2_LOWLAT_QSO={lowlat!r}):\n{r.stderr[-1500:]}")
    keep = work / "classified_objects.csv"
    tmp = work.parent / (work.name + ".keep")
    shutil.move(str(keep), tmp)
    shutil.rmtree(work)
    work.mkdir(parents=True)
    shutil.move(str(tmp), str(keep))  # the other tables of 14 cones x 12 variants are tens of GB


def classify(a) -> int:
    fields = pd.read_csv(a.regions).set_index("name")
    jobs = []
    for name in a.names:
        raw = sorted((a.raw_root / a.raw_sub / name / "raw").glob("*"))[0]
        for v in a.variants:
            ls, ll = spec(v)
            rad = float(fields.at[name, "r"]) if "r" in fields.columns else 3.0  # deep COSMOS fields: radius 6'
            jobs.append((raw, float(fields.at[name, "ra"]), float(fields.at[name, "dec"]), a.scratch / v / name, ls, ll, rad, {"V2_LOWLAT_QSO_ABSB": a.absb} if a.absb else None))
    with ThreadPoolExecutor(max_workers=a.jobs) as pool:
        list(pool.map(lambda j: run_one(*j), jobs))
    print(f"done: {len(jobs)} runs")
    return 0


def tables(a) -> int:
    fields = pd.read_csv(a.regions).set_index("name")
    truth = pd.read_csv(a.truth) if a.truth else None  # none: the deep COSMOS fields have no cone-centre sample quasar (their truth is faint_cost.py's)
    rows = []
    for name in a.names:
        ra, dec = float(fields.at[name, "ra"]), float(fields.at[name, "dec"])
        ref = {}
        for v in a.variants:
            rad = float(fields.at[name, "r"]) if "r" in fields.columns else 3.0
            # the independent objects only: a component grouped under a parent keeps its row and its class (Codex review of 2.62.22; the same rule as
            # dissect_ls_cones.top_level, score_lowlat_qso.score_regions and faint_cost.py).  The tables committed with 2.62.22 were counted before this.
            c = D.top_level(pd.read_csv(a.scratch / v / name / "classified_objects.csv", low_memory=False))
            ids = D.sample_ids(c, truth, ra, dec, rad) if truth is not None else set()
            is_sample = c.object_id.astype(str).isin(ids)
            qso = c.primary_class == "QSO"
            key = (c.ra.round(6).astype(str) + "," + c.dec.round(6).astype(str))
            cls = pd.Series(c.primary_class.to_numpy(), index=key.to_numpy())
            cls = cls[~cls.index.duplicated()]
            if v in ("none", "none+s2"):
                ref[v] = cls
            base = ref.get(v.partition("+")[1] and "none+s2" or "none")  # the run with no V2_LS_BANDS and the same V2_LOWLAT_QSO
            if base is None:
                changed = qso_gain = qso_loss = np.nan
            else:
                j = pd.concat([base.rename("base"), cls.rename("var")], axis=1, join="inner")
                changed = int((j.base != j["var"]).sum())
                qso_loss = int(((j.base == "QSO") & (j["var"] != "QSO")).sum())
                qso_gain = int(((j.base != "QSO") & (j["var"] == "QSO")).sum())
            rows.append(dict(region=name, variant=v, objects=len(c), qso_labels_not_sample=int((qso & ~is_sample).sum()), sample_quasars=len(ids), sample_quasars_labelled_qso=int((qso & is_sample).sum()), objects_changed_vs_no_switch=changed, qso_lost=qso_loss, qso_gained=qso_gain))
    t = pd.DataFrame(rows)
    tot = t.groupby("variant", sort=False)[["objects", "qso_labels_not_sample", "sample_quasars", "sample_quasars_labelled_qso", "objects_changed_vs_no_switch", "qso_lost", "qso_gained"]].sum().reset_index()
    tot.insert(0, "region", "all")
    out = pd.concat([t, tot], ignore_index=True)
    a.out.mkdir(parents=True, exist_ok=True)
    out.to_csv(a.out / f"variants_by_cone{('_' + a.tag) if a.tag else ''}.csv", index=False)
    tot.to_csv(a.out / f"variants_total{('_' + a.tag) if a.tag else ''}.csv", index=False)
    with pd.option_context("display.width", 220, "display.max_columns", 20):
        print(tot.to_string(index=False))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for n in ("classify", "tables"):
        p = sub.add_parser(n)
        p.add_argument("--names", nargs="+", required=True)
        p.add_argument("--regions", type=Path, required=True)
        p.add_argument("--scratch", type=Path, required=True)
        p.add_argument("--variants", nargs="+", default=VARIANTS)
    c = sub.choices["classify"]
    c.add_argument("--raw-root", type=Path, required=True)
    c.add_argument("--raw-sub", default="work")
    c.add_argument("--jobs", type=int, default=3)
    c.add_argument("--absb", default="", help="V2_LOWLAT_QSO_ABSB for the switches of the low-latitude set (90 lifts the latitude limit, as faint_cost.py does for COSMOS)")
    t = sub.choices["tables"]
    t.add_argument("--truth", type=Path, default=None)
    t.add_argument("--out", type=Path, required=True)
    t.add_argument("--tag", default="")
    a = ap.parse_args()
    t0 = RI.start()
    rc = classify(a) if a.cmd == "classify" else tables(a)
    if a.cmd == "tables":
        RI.write_args(a, ("regions", "truth") if a.truth else ("regions",), t0=t0)
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
