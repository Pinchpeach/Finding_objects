#!/usr/bin/env python3
"""Our label for the M2 comparison (offline): the production pipeline's prediction for the TRAIN objects of the sky benchmark, as it is.

Why this file exists (PREREG_M2_SCORING_2026-12-07.md section 3, decision P):
    "our QSO label" of M2 is what the pipeline as released gives (``V2_COARSE_MODEL=fusion``, default switches; the abstention threshold is the ``min_confidence`` of the model file ``fusion_weights.json``, which the pipeline reads before its constant ``MIN_CONFIDENCE`` 0.50, and is recorded) on the 5,848 ``train``
    objects of ``benchmark/sdss_sky``.  No model is refitted (no fold refit, ``cv_folds`` is not used), nothing is read from the ``test`` split.  This tool is only a
    wrapper: it takes the train rows out of the truth / catalog tables, writes them to a work directory, starts ``evaluate_rule_baseline.py --split all`` on them with the
    model chosen, and keeps the label columns.  The class decision itself is the unchanged ``05_likelihood_vectors.py`` code.
    Auxiliary (never a decision): for the ``fusion`` run, ``fusion_argmax_class`` = the argmax of the stage-5 ``fuse_many`` probabilities (``p_*_training_prior``), i.e. the fusion stage
    alone, before any sky prior, veto, abstention or conflict gate (PREREG section 3.1).

Guards (each one is a test in ``test_make_our_label.py``):
    * the split guard: ``cv_folds.reject_split_ids(..., allowed=("train",))`` on the truth ids AND on the ids of every catalog table after the cut; an id of another
      split, or one the manifest does not list, stops the run;
    * every train id of the manifest has a truth row and the prediction table holds exactly those ids (no row lost, none added);
    * the files the pipeline reads (``Preprocess/*`` except ``tests``) have the same SHA-256 before and after the run: nothing was refitted or rewritten;
    * ``--prereg-commit``: the label table is written only when the pre-registration commit is an ancestor of HEAD and ``v2/`` is clean (define -> code -> value;
      the value is made from a clean checkout of the code that was reviewed).  ``--density-only`` needs neither: it reads three position / magnitude columns.

``--density-only`` (before the lock, decision of the evaluation / research sessions 2026-12-07): runs stages 3 and 4 on the train rows and reads ONLY ``ra``, ``dec`` and
the Gaia G magnitude (and the Gaia release column) of the stage-4 table.  It computes the 10th-neighbour Gaia density (``qso_options.local_density``, the function stage 5
calls) and the c1b factor ``min(1, rho_ref / rho)``, and writes counts: how many rows have c1b = 1.  No stage-5 output is made, no class or label column is read,
nothing is joined with the truth class.  A row with c1b != 1 is counted, not corrected.  Finding (2026-12-07, before the lock): the stage-4 table of the benchmark path has no ``ra`` / ``dec`` column
(``evaluate_rule_baseline.wide`` starts from ``benchmark_id`` only), so c1b, the latitude factor and the Magellanic factor are not applied to any row of the label.

Not measured here (limits written in the pre-registration): the pipeline is run with the six surveys the benchmark holds and without the association of stages 1-2, so
it is a benchmark-path label, not the label a user gets; ``field_prior`` stays False (the default).
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
BENCH = HERE.parent
V2 = BENCH.parent
PRE = V2 / "Preprocess"
sys.path.insert(0, str(BENCH))
import cv_folds  # noqa: E402
import run_info as RI  # noqa: E402

MODELS = ("fusion", "gbm")  # V2_COARSE_MODEL values the pipeline knows; the first one given is the label of the comparison
LABEL_COLUMNS = {"primary_class": "class", "classification_status": "status", "primary_confidence": "confidence", "primary_margin": "margin"}
# Fusion stage only (auxiliary, never a decision): the ``fuse_many`` probabilities of stage 5 before any sky prior, veto, abstention or conflict gate (``p_*_training_prior``, 05_likelihood_vectors.py);
# the class order is the stage-5 ``CLASSES``; a tie goes to the earlier class, so it is never QSO.
FUSION_PROBABILITIES = ("p_star_training_prior", "p_galaxy_training_prior", "p_qso_training_prior")
FUSION_CLASSES = ("STAR", "GALAXY", "QSO")
FUSION_ARGMAX = "fusion_argmax_class"
DENSITY_COLUMNS = ("ra", "dec", "gaia_dr3__phot_g_mean_mag", "gaia_dr3__gaia_release")


def train_subset(truth: pd.DataFrame, manifest: pd.DataFrame, allowed: str = "train") -> pd.DataFrame:
    """The truth rows of the allowed split.  Stops when an id is in another split / none, or when a manifest id of the split has no truth row."""
    manifest = manifest.assign(benchmark_id=manifest["benchmark_id"].astype(str))
    want = set(manifest.loc[manifest["split"].astype(str).eq(allowed), "benchmark_id"])
    sub = truth.assign(benchmark_id=truth["benchmark_id"].astype(str))
    sub = sub[sub["benchmark_id"].isin(want)].reset_index(drop=True)
    cv_folds.reject_split_ids(sub["benchmark_id"], manifest, allowed=(allowed,))
    if sub["benchmark_id"].duplicated().any():
        raise ValueError("the truth table lists an id twice")
    if set(sub["benchmark_id"]) != want:
        raise ValueError(f"{len(want - set(sub['benchmark_id']))} id(s) of split {allowed!r} have no truth row")
    if not len(sub):
        raise ValueError(f"split {allowed!r} is empty")
    return sub


def cut_catalogs(root: Path, ids: set[str], dest: Path, manifest: pd.DataFrame, allowed: str = "train") -> dict:
    """Copy every ``*_trd.csv[.gz]`` of ``root`` to ``dest`` keeping only the rows of ``ids`` (same relative path, so ``read_catalogs`` sees the same file names).
    The ids that remain are checked against the manifest again.  Returns rows in / out per file."""
    done = {}
    for f in sorted([*root.rglob("*_trd.csv"), *root.rglob("*_trd.csv.gz")]):
        d = pd.read_csv(f, low_memory=False)
        if "benchmark_id" not in d.columns:
            raise ValueError(f"{f.name} has no benchmark_id column")
        keep = d["benchmark_id"].astype(str).isin(ids)
        out = d[keep]
        cv_folds.reject_split_ids(out["benchmark_id"].astype(str), manifest, allowed=(allowed,))
        target = dest / f.relative_to(root)
        target.parent.mkdir(parents=True, exist_ok=True)
        out.to_csv(target, index=False)
        done[str(f.relative_to(root))] = {"rows_in": int(len(d)), "rows_kept": int(len(out))}
    if not done:
        raise ValueError(f"no *_trd.csv[.gz] under {root}")
    return done


def hash_tree(root: Path) -> dict[str, str]:
    """SHA-256 of every file under ``root`` except ``tests`` and caches: what the pipeline reads must not change while it runs."""
    out = {}
    for p in sorted(root.rglob("*")):
        rel = p.relative_to(root)
        if not p.is_file() or "tests" in rel.parts or "__pycache__" in rel.parts or p.suffix == ".pyc":
            continue
        out[str(rel)] = hashlib.sha256(p.read_bytes()).hexdigest()
    return out


def check_unchanged(before: dict[str, str], after: dict[str, str]) -> None:
    if before != after:
        changed = sorted({*before, *after} - {k for k in before if before.get(k) == after.get(k)})
        raise RuntimeError(f"files the pipeline reads changed during the run: {changed[:5]}")


def check_prediction_ids(pred_ids, train_ids) -> None:
    got, want = [str(i) for i in pred_ids], {str(i) for i in train_ids}
    if len(got) != len(set(got)):
        raise ValueError("the prediction table lists an id twice")
    if set(got) != want:
        raise ValueError(f"the prediction table does not hold exactly the train ids ({len(set(got) ^ want)} differ)")


def require_lock(commit: str, repo: Path = V2.parent) -> str:
    """The pre-registration commit must exist, be an ancestor of HEAD, and ``v2/`` must have no uncommitted change.  Returns the full hash."""
    def git(*a):
        return subprocess.run(["git", "-C", str(repo), *a], capture_output=True, text=True)

    full = git("rev-parse", "--verify", f"{commit}^{{commit}}")
    if full.returncode:
        raise RuntimeError(f"--prereg-commit {commit!r} is not a commit of this checkout")
    if git("merge-base", "--is-ancestor", full.stdout.strip(), "HEAD").returncode:
        raise RuntimeError("the pre-registration commit is not an ancestor of HEAD: the label would be made from code that did not follow the lock")
    dirty = git("status", "--porcelain", "--", "v2").stdout.strip()
    if dirty:
        raise RuntimeError(f"v2/ has uncommitted changes (the value must come from a clean checkout): {dirty.splitlines()[0]}")
    return full.stdout.strip()


def density_summary(rho: np.ndarray, ref: float) -> dict:
    """Counts of the c1b factor ``min(1, ref / rho)`` (floor 1e-4 as in ``qso_options.density_prior``): how many rows have c1b = 1, how many less, how many cannot be measured."""
    rho = np.asarray(rho, float)
    fin = np.isfinite(rho)
    with np.errstate(divide="ignore", invalid="ignore"):
        c1b = np.where(fin, np.maximum(np.minimum(1.0, ref / rho), 1e-4), np.nan)
    q = np.nanquantile(rho, [0, 0.5, 0.99, 1.0]) if fin.any() else [float("nan")] * 4
    return {
        "rows": int(len(rho)),
        "rho_measured": int(fin.sum()),
        "rho_not_measured": int((~fin).sum()),
        "rho_ref_deg2": float(ref),
        "rho_min_median_p99_max_deg2": [float(x) if np.isfinite(x) else None for x in q],  # None, not NaN: the summary is read as JSON
        "c1b_equal_1": int((c1b == 1.0).sum()),
        "c1b_below_1": int((c1b < 1.0).sum()),
        "c1b_nan": int(np.isnan(c1b).sum()),
    }


def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def stage4_table(truth_sub: pd.DataFrame, cat_root: Path, work: Path, usecols=None) -> pd.DataFrame:
    """Stages 3 and 4 of the pipeline on the (train) rows; returns the stage-4 table, only ``usecols`` of it when given.  No stage 5 is run."""
    sys.path.insert(0, str(BENCH))
    import evaluate_rule_baseline as E

    E.pre = E.load_script("02_integrate_objects.py")
    raw = E.wide(truth_sub, E.read_catalogs(cat_root))
    s3, s4 = E.load_script("03_extract_features.py"), E.load_script("04_build_evidence.py")
    p0, p3, p4 = work / "objects.csv", work / "features.csv", work / "evidence.csv"
    raw.to_csv(p0, index=False)
    s3.run(p0, PRE / "classification_rules.csv", p3)
    s4.run(p3, PRE / "classification_rules.csv", p4)
    return pd.read_csv(p4, usecols=usecols, low_memory=False)


def density_check(truth_sub: pd.DataFrame, cat_root: Path, work: Path) -> dict:
    """c1b counts of the benchmark path, as stage 5 would see them.  A missing ``ra`` / ``dec`` / G column is a RESULT, not an error: ``qso_options.local_density`` returns NaN
    for every row then (``_col`` of a missing column is NaN), c1b is not applied, and ``latitude_factor`` (same ``ra`` / ``dec`` columns) is 1 for every row.  Both are reported."""
    cols = stage4_table(truth_sub, cat_root, work, usecols=lambda c: c in DENSITY_COLUMNS)
    if len(cols) != len(truth_sub):
        raise ValueError(f"the stage-4 table has {len(cols)} rows, the train subset {len(truth_sub)}")
    qo = _load(PRE / "qso_options.py", "v2_qso_options")
    present = {f"stage4_has_{c}": bool(c in cols.columns) for c in DENSITY_COLUMNS[:3]}
    # What the two other position priors WOULD be if the position were there: stage 5's own functions on the truth table's ra / dec (positions, no label, no result).  The Magellanic
    # factor gets no proper-motion column, so it is its position part (the prior inside the Clouds) alone.  c1b is NOT counted: its density comes from the Gaia sources of a FIELD,
    # which a scattered sample does not have (the number from this table would be a different quantity: see the pre-registration).
    m5 = _load(PRE / "05_likelihood_vectors.py", "v2_stage5")
    pos = pd.DataFrame({"ra": pd.to_numeric(truth_sub["ra"], errors="coerce").to_numpy(), "dec": pd.to_numeric(truth_sub["dec"], errors="coerce").to_numpy()})
    would_be = {"position_latitude_factor_below_1_rows": int((m5.latitude_factor(pos) < 1).sum()), "position_magellanic_factor_below_1_rows": int((m5.magellanic_factor(pos) < 1).sum())}
    return {**present, **density_summary(qo.local_density(cols), qo.rho_ref(cols)), **would_be}


def fusion_argmax(res: pd.DataFrame) -> pd.Series:
    """The class with the largest fusion-stage probability (``FUSION_PROBABILITIES``); no abstention.  Missing (NaN) where any of the three is NaN (rows the pipeline keeps from the literature only)."""
    p = res[list(FUSION_PROBABILITIES)].apply(pd.to_numeric, errors="coerce").to_numpy(dtype=float)
    best = np.array(FUSION_CLASSES, dtype=object)[np.argmax(p, axis=1)]  # NaN rows are masked on the next line, whatever argmax picks there
    return pd.Series(np.where(np.isnan(p).any(axis=1), None, best), index=res.index, dtype=object)


def model_min_confidence(pre: Path = PRE):
    """``min_confidence`` of the stage-5 model file, the abstention threshold the pipeline reads BEFORE its constant ``MIN_CONFIDENCE`` (05_likelihood_vectors.py ``run``); ``None`` when the file does
    not have it.  The file is the one the pipeline reads: ``V2_FUSION_WEIGHTS`` when set, else ``fusion_weights.json`` next to the stage."""
    path = Path(os.environ.get("V2_FUSION_WEIGHTS") or pre / "fusion_weights.json")
    return json.loads(path.read_text()).get("min_confidence")


def run_model(model: str, truth_path: Path, cat_root: Path, manifest_path: Path, out: Path, log_dir: Path) -> pd.DataFrame:
    """``evaluate_rule_baseline.py --split all`` with ``V2_COARSE_MODEL=model`` on the cut tables.  Its console output (it prints a confusion matrix) goes to a log file."""
    env = {**os.environ, "V2_COARSE_MODEL": model}
    cmd = [sys.executable, "-B", str(BENCH / "evaluate_rule_baseline.py"), "--truth", str(truth_path), "--catalog-root", str(cat_root),
           "--manifest", str(manifest_path), "--out", str(out), "--split", "all"]
    r = subprocess.run(cmd, env=env, capture_output=True, text=True)
    (log_dir / f"evaluate_rule_baseline_{model}.log").write_text(r.stdout + "\n--- stderr ---\n" + r.stderr)
    if r.returncode:
        raise RuntimeError(f"evaluate_rule_baseline.py ({model}) exited with {r.returncode}; see {log_dir}")
    cols = ["benchmark_id", *LABEL_COLUMNS, "prior_gaia_density", *FUSION_PROBABILITIES]
    return pd.read_csv(out / "rule_baseline_test_predictions.csv", usecols=lambda c: c in cols, dtype={"benchmark_id": str})


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--truth", type=Path, required=True)
    ap.add_argument("--catalog-root", type=Path, required=True)
    ap.add_argument("--manifest", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--allowed-split", default="train")
    ap.add_argument("--density-only", action="store_true", help="only the c1b / Gaia-density counts (reads ra, dec, Gaia G of the stage-4 table; no stage 5, no label)")
    ap.add_argument("--models", nargs="+", default=["fusion"], choices=MODELS, help="V2_COARSE_MODEL values to run; the first is the label of the comparison")
    ap.add_argument("--prereg-commit", default=None, help="the pre-registration commit; required to write the label table")
    a = ap.parse_args()
    if not a.density_only and not a.prereg_commit:
        ap.error("--prereg-commit is required unless --density-only")
    lock = require_lock(a.prereg_commit) if not a.density_only else None
    t0 = RI.start()
    a.out.mkdir(parents=True, exist_ok=True)
    truth = pd.read_csv(a.truth, dtype={"benchmark_id": str})
    manifest = pd.read_csv(a.manifest, dtype={"benchmark_id": str})
    sub = train_subset(truth, manifest, a.allowed_split)
    ids = set(sub["benchmark_id"])
    work = Path(tempfile.mkdtemp(prefix="make_our_label_", dir=a.out))
    try:
        cats = work / "catalog_features"
        cut = cut_catalogs(a.catalog_root, ids, cats, manifest, a.allowed_split)
        info = {"allowed_split": a.allowed_split, "train_rows": len(ids), "catalog_cut": cut, "prereg_commit": lock}
        inputs = ("truth", "manifest", "catalog_root")  # names of the arguments run_info records (path, SHA-256)
        if a.density_only:
            info["density"] = density_check(sub, cats, work)
            (a.out / "prior_gaia_density_summary.json").write_text(json.dumps(info, indent=2) + "\n")
            RI.write_args(a, inputs, t0=t0, note="make_our_label --density-only: c1b counts from ra, dec, Gaia G of the train rows (no label, no class column read)")
            print(json.dumps(info["density"], indent=2))
            return 0
        truth_p, man_p = work / "truth.csv", work / "manifest.csv"
        sub.to_csv(truth_p, index=False)
        manifest[manifest["benchmark_id"].isin(ids)].to_csv(man_p, index=False)
        before = hash_tree(PRE)
        info["fusion_weights_min_confidence"] = model_min_confidence()
        label = None
        for m in a.models:
            res = run_model(m, truth_p, cats, man_p, work / f"eval_{m}", a.out)
            check_prediction_ids(res["benchmark_id"], ids)
            part = res.rename(columns={k: f"{m}_{v}" for k, v in LABEL_COLUMNS.items()})
            if m == "fusion":  # the gbm model replaces these columns with its own probabilities: its argmax is not the fusion stage
                part[FUSION_ARGMAX] = fusion_argmax(res)
            part = part.drop(columns=list(FUSION_PROBABILITIES))
            if m != a.models[0]:
                part = part.drop(columns=["prior_gaia_density"])
            label = part if label is None else label.merge(part, on="benchmark_id", how="outer", validate="one_to_one")
        check_unchanged(before, hash_tree(PRE))
        label.sort_values("benchmark_id").to_csv(a.out / "our_label.csv", index=False)
        info.update({"models": a.models, "pipeline_files_sha256": before, "label_rows": int(len(label))})
        (a.out / "make_our_label_info.json").write_text(json.dumps(info, indent=2) + "\n")
        RI.write_args(a, inputs, t0=t0, env={"V2_COARSE_MODEL": a.models[0]},
                      note="make_our_label: production-pipeline label of the train objects (no refit, no test row); models run: " + ",".join(a.models),
                      extra={"prereg_commit": lock, "models_run": a.models, "fusion_weights_min_confidence": info["fusion_weights_min_confidence"]})
        print(f"our_label.csv: {len(label)} rows, models {a.models}")
        return 0
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
