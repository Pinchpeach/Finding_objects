#!/usr/bin/env python3
"""E1, step 1 (SPEC_E1_E3_LISTS_2026-12-10.md section 1.7): the QSO probabilities behind the locked label table L, re-derived without the truth and without any list.

    python e1_derive_probs.py --pipeline-root WORKTREE_AT_2aebc29 --truth truth.csv --catalog-root catalog_features --manifest manifest.csv \
        --our-label results_2026-12-08_m2_label/our_label.csv --prereg-commit f29f247 --out DIR

Why this exists: ``our_label.csv`` keeps the class, status, confidence and margin of the stage-5 output but not the probability columns (``make_our_label.py`` filters them), and E1 moves a
threshold of the QSO probability.  Nothing new is computed: the same stages 3-5 are run by the same ``evaluate_rule_baseline.py`` of the SAME code that made L (a detached worktree of commit
2aebc29, ``--pipeline-root``), on the same train rows, with default switches, and the probability columns are kept.  The evaluator drops the ``likelihood_*`` columns of its stage-5 table, so it is run
through ``e1_stage5_capture.py`` (the evaluator itself unchanged; it saves a copy of those columns).

Guards (each is a test in ``test_e1_derive_probs.py``):
    * ``--pipeline-root`` is a git checkout whose HEAD is the commit that made L (``--expect-commit``, default 2aebc29...) and whose ``v2/`` is clean; no ``V2_*`` variable is set in the environment;
    * the split guard of ``make_our_label`` (train rows only, ids of every catalog table checked against the manifest);
    * the files the pipeline reads (``Preprocess/*`` except tests) have the same SHA-256 before and after;
    * ``--prereg-commit`` (the specification) is an ancestor of this checkout's HEAD and its ``v2/`` is clean (define -> code -> value);
    * **reproduction**: the re-derived class, status, confidence and margin equal the locked table L for every one of the 5,848 rows (class and status exactly, confidence and margin within 1e-9),
      and ``fusion_argmax_class`` equals the argmax of the re-derived fusion-stage probabilities.  One difference and no probability table is written.
The truth table is read only to cut the train rows (the ``make_our_label`` way: ids and the ``truth_class``-free columns go to the pipeline's own ``truth.csv``, which the pipeline needs to start);
the probability table that is written holds no truth column, and the class of the truth is never compared with anything here.
"""

from __future__ import annotations

import argparse
import hashlib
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
sys.path.insert(0, str(BENCH))
sys.path.insert(0, str(HERE))
import make_our_label as M  # noqa: E402
import run_info as RI  # noqa: E402
from e7b_code_identity import freeze_sha256  # noqa: E402  (the same pip-freeze hash the E7b code-identity step records)

L_COMMIT = "2aebc29d779514b5d29e32879fa902712b575a3d"  # the clean checkout that made L (results_2026-12-08_m2_label/README.md)
PROB_COLUMNS = ("p_star", "p_galaxy", "p_qso", "likelihood_star", "likelihood_galaxy", "likelihood_qso", "p_star_training_prior", "p_galaxy_training_prior", "p_qso_training_prior",
                "prior_gaia_density", "prior_position", "prior_qso_magnitude", "prior_qso_veto")
CLASS_COLUMNS = {"primary_class": "fusion_class", "classification_status": "fusion_status", "primary_confidence": "fusion_confidence", "primary_margin": "fusion_margin"}
TOL = 1e-9
CAPTURE_TOOL = HERE / "e1_stage5_capture.py"  # runs the evaluator of the checkout that made L unchanged and saves the likelihood_* columns the evaluator drops
CAPTURE_FILE = "stage5_likelihood.csv"


def check_environment(env=None) -> None:
    """No ``V2_*`` variable: L was made with default switches, so a switch in this shell would change the re-derived table."""
    e = os.environ if env is None else env
    bad = sorted(k for k in e if k.startswith("V2_"))
    if bad:
        raise RuntimeError(f"V2_* variable(s) set ({bad[:3]}...): L was made with default switches")


def check_pipeline_checkout(root: Path, expect: str) -> str:
    """``root`` (a git checkout) is at the commit that made L and ``v2/`` has no uncommitted change.  Returns the full commit."""
    def git(*a):
        return subprocess.run(["git", "-C", str(root), *a], capture_output=True, text=True)

    head = git("rev-parse", "HEAD")
    if head.returncode:
        raise RuntimeError(f"--pipeline-root {root} is not a git checkout")
    full = head.stdout.strip()
    want = git("rev-parse", "--verify", f"{expect}^{{commit}}")
    if want.returncode or want.stdout.strip() != full:
        raise RuntimeError(f"--pipeline-root is at {full[:10]}, not at the commit that made L ({expect[:10]})")
    dirty = git("status", "--porcelain", "--", "v2").stdout.strip()
    if dirty:
        raise RuntimeError(f"--pipeline-root v2/ has uncommitted changes: {dirty.splitlines()[0]}")
    return full


def compare_with_label(res: pd.DataFrame, label: pd.DataFrame) -> dict:
    """Row-by-row comparison of the re-derived class columns with the locked table; raises on the first kind of difference found (``info`` lists the counts)."""
    r = res.assign(benchmark_id=res["benchmark_id"].astype(str)).set_index("benchmark_id")
    lab = label.assign(benchmark_id=label["benchmark_id"].astype(str)).set_index("benchmark_id")
    if set(r.index) != set(lab.index) or r.index.duplicated().any() or lab.index.duplicated().any():
        raise ValueError(f"the re-derived table and the locked table do not hold the same ids ({len(set(r.index) ^ set(lab.index))} differ)")
    r = r.loc[lab.index]
    info = {"rows": int(len(lab))}
    for src, dst in CLASS_COLUMNS.items():
        if dst in ("fusion_class", "fusion_status"):
            bad = (r[src].astype(object).fillna("<NA>") != lab[dst].astype(object).fillna("<NA>"))
        else:
            a, b = pd.to_numeric(r[src], errors="coerce").to_numpy(float), pd.to_numeric(lab[dst], errors="coerce").to_numpy(float)
            bad = pd.Series(~((np.isnan(a) & np.isnan(b)) | (np.abs(a - b) <= TOL)), index=lab.index)
        info[f"differ_{dst}"] = int(bad.sum())
    arg = M.fusion_argmax(r)
    want = lab["fusion_argmax_class"].astype(object).where(lab["fusion_argmax_class"].notna(), None)
    info["differ_fusion_argmax_class"] = int(((arg.astype(object).fillna("<NA>")) != (want.astype(object).fillna("<NA>"))).sum())
    if "prior_gaia_density" in lab.columns and "prior_gaia_density" in r.columns:
        a, b = pd.to_numeric(r["prior_gaia_density"], errors="coerce").to_numpy(float), pd.to_numeric(lab["prior_gaia_density"], errors="coerce").to_numpy(float)
        info["differ_prior_gaia_density"] = int((~((np.isnan(a) & np.isnan(b)) | (np.abs(a - b) <= 1e-6 * np.maximum(1.0, np.abs(b))))).sum())
    bad_total = {k: v for k, v in info.items() if k.startswith("differ_") and v}
    if bad_total:
        raise RuntimeError(f"the re-derived table does not reproduce L: {bad_total}")
    return info


def run_fusion(pipeline_root: Path, truth_path: Path, cat_root: Path, manifest_path: Path, out: Path, log_dir: Path) -> pd.DataFrame:
    """``evaluate_rule_baseline.py --split all`` of ``pipeline_root`` (V2_COARSE_MODEL=fusion).  Only ids, class columns and probability columns are read back (never ``truth_class`` / ``split``).

    The evaluator keeps no ``likelihood_*`` column in its prediction table, so it is run through ``e1_stage5_capture.py`` (same evaluator, unchanged), which saves those columns of the stage-5
    table it reads; they are joined here by ``benchmark_id`` (a missing, extra or duplicated id is an error)."""
    env = {**os.environ, "V2_COARSE_MODEL": "fusion"}
    capture = out / CAPTURE_FILE
    out.mkdir(parents=True, exist_ok=True)
    cmd = [sys.executable, "-B", str(CAPTURE_TOOL), "--pipeline-root", str(pipeline_root), "--capture", str(capture), "--",
           "--truth", str(truth_path), "--catalog-root", str(cat_root), "--manifest", str(manifest_path), "--out", str(out), "--split", "all"]
    r = subprocess.run(cmd, env=env, capture_output=True, text=True)
    (log_dir / "evaluate_rule_baseline_fusion.log").write_text(r.stdout + "\n--- stderr ---\n" + r.stderr)
    if r.returncode:
        raise RuntimeError(f"evaluate_rule_baseline.py (through e1_stage5_capture.py) exited with {r.returncode}; see {log_dir}")
    cols = {"benchmark_id", *CLASS_COLUMNS, *PROB_COLUMNS}
    pred = pd.read_csv(out / "rule_baseline_test_predictions.csv", usecols=lambda c: c in cols, dtype={"benchmark_id": str})
    cap = pd.read_csv(capture, dtype={"benchmark_id": str})
    if cap["benchmark_id"].duplicated().any() or set(cap["benchmark_id"]) != set(pred["benchmark_id"]):
        raise RuntimeError("the captured stage-5 likelihood table does not hold exactly the evaluated ids")
    pred = pred.drop(columns=[c for c in pred.columns if c.startswith("likelihood_")])  # one source for these columns: the stage-5 table itself
    return pred.merge(cap, on="benchmark_id", how="left", validate="one_to_one")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--pipeline-root", type=Path, required=True, help="a git checkout (worktree) of the commit that made L; its v2/benchmark/evaluate_rule_baseline.py and v2/Preprocess are run")
    ap.add_argument("--expect-commit", default=L_COMMIT)
    ap.add_argument("--truth", type=Path, required=True)
    ap.add_argument("--catalog-root", type=Path, required=True)
    ap.add_argument("--manifest", type=Path, required=True)
    ap.add_argument("--our-label", type=Path, required=True, help="the locked L (its SHA-256 is recorded and checked against --label-sha256)")
    ap.add_argument("--label-sha256", default="e9ede0e215386833ff8afcedc385dce4919a71815d59e29f36a40ba51a44b32c")
    ap.add_argument("--prereg-commit", required=True, help="the specification commit (SPEC_E1_E3_LISTS_2026-12-10.md); must be an ancestor of HEAD, v2/ clean")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    check_environment()
    lock = M.require_lock(a.prereg_commit)
    pipe_commit = check_pipeline_checkout(a.pipeline_root, a.expect_commit)
    sha = hashlib.sha256(a.our_label.read_bytes()).hexdigest()
    if sha != a.label_sha256:
        raise RuntimeError(f"our_label.csv SHA-256 {sha} is not the locked {a.label_sha256}")
    t0 = RI.start()
    a.out.mkdir(parents=True, exist_ok=True)
    truth = pd.read_csv(a.truth, dtype={"benchmark_id": str})
    manifest = pd.read_csv(a.manifest, dtype={"benchmark_id": str})
    sub = M.train_subset(truth, manifest, "train")
    ids = set(sub["benchmark_id"])
    label = pd.read_csv(a.our_label, dtype={"benchmark_id": str})
    work = Path(tempfile.mkdtemp(prefix="e1_derive_", dir=a.out))
    try:
        cats = work / "catalog_features"
        cut = M.cut_catalogs(a.catalog_root, ids, cats, manifest, "train")
        truth_p, man_p = work / "truth.csv", work / "manifest.csv"
        sub.to_csv(truth_p, index=False)
        manifest[manifest["benchmark_id"].isin(ids)].to_csv(man_p, index=False)
        pre = a.pipeline_root / "v2" / "Preprocess"
        before = M.hash_tree(pre)
        res = run_fusion(a.pipeline_root, truth_p, cats, man_p, work / "eval", work)  # the console log holds a truth confusion matrix: it stays in the work directory and is deleted
        M.check_prediction_ids(res["benchmark_id"], ids)
        M.check_unchanged(before, M.hash_tree(pre))
        repro = compare_with_label(res, label)  # raises on any difference: no table is written then
        keep = ["benchmark_id", *CLASS_COLUMNS, *[c for c in PROB_COLUMNS if c in res.columns]]
        table = res[keep].rename(columns=CLASS_COLUMNS).sort_values("benchmark_id")  # the class columns under the names they have in L
        path = a.out / "our_prob.csv"
        table.to_csv(path, index=False)
        (a.out / "our_prob.sha256").write_text(hashlib.sha256(path.read_bytes()).hexdigest() + "\n")
        info = {"prereg_commit": lock, "pipeline_commit": pipe_commit, "label_sha256": sha, "train_rows": len(ids), "catalog_cut": cut, "reproduction": repro, "columns": list(table.columns),
                "n_nan": {c: int(pd.to_numeric(table[c], errors="coerce").isna().sum()) for c in PROB_COLUMNS if c in table.columns}, "pipeline_files_sha256": before,
                "python_version": sys.version.split()[0], "pip_freeze_sha256": freeze_sha256()}  # the interpreter that ran the pipeline: a different library set could give other probabilities
        (a.out / "derive_info.json").write_text(json.dumps(info, indent=2) + "\n")
        RI.write_args(a, ("truth", "manifest", "catalog_root", "our_label"), t0=t0, note="e1_derive_probs: probability columns of the stage-5 output behind the locked label L (same code, no refit, reproduction checked)",
                      extra={"prereg_commit": lock, "pipeline_commit": pipe_commit, "reproduction": repro})
        print(json.dumps({"rows": len(table), "reproduction": repro}, indent=2))
        return 0
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
