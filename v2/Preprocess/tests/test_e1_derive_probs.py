"""e1_derive_probs.py (E1 step 1): the probabilities behind the locked label table L, re-derived and checked against L.  Synthetic tables only; the pipeline run is a stub."""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

V2 = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(V2 / "benchmark" / "lowlat_qso"))
import e1_derive_probs as E  # noqa: E402
import make_our_label as M  # noqa: E402

IDS = ["A", "B", "E"]
MAN = pd.DataFrame({"benchmark_id": ["A", "B", "C", "D", "E"], "split": ["train", "train", "test", "valid", "train"]})
PROB = {"p_star_training_prior": [0.1, 0.2, 0.6], "p_galaxy_training_prior": [0.2, 0.5, 0.3], "p_qso_training_prior": [0.7, 0.3, 0.1]}  # argmax QSO, GALAXY, STAR


def _label() -> pd.DataFrame:
    return pd.DataFrame({"benchmark_id": IDS, "fusion_class": ["QSO", "GALAXY", "UNKNOWN"], "fusion_status": ["CLASSIFIED", "CLASSIFIED", "LOW_CONFIDENCE"], "fusion_confidence": [0.9, 0.8, 0.4],
                         "fusion_margin": [0.5, 0.4, 0.1], "prior_gaia_density": [10.0, 20.0, np.nan], "fusion_argmax_class": ["QSO", "GALAXY", "STAR"]})


def _res() -> pd.DataFrame:
    """What the pipeline would give for the same rows: the label's class columns and the probabilities (the order of the rows is not the label's)."""
    lab = _label()
    r = pd.DataFrame({"benchmark_id": lab["benchmark_id"], "primary_class": lab["fusion_class"], "classification_status": lab["fusion_status"], "primary_confidence": lab["fusion_confidence"],
                      "primary_margin": lab["fusion_margin"], "prior_gaia_density": lab["prior_gaia_density"], **PROB,
                      "p_qso": [0.8, 0.2, 0.05], "likelihood_qso": [0.8, 0.2, 0.05], "p_star": [0.1, 0.3, 0.7], "p_galaxy": [0.1, 0.5, 0.25]})
    return r.iloc[::-1].reset_index(drop=True)


def _git(repo, *a):
    return subprocess.run(["git", "-C", str(repo), *a], capture_output=True, text=True, check=True).stdout.strip()


# --- guards ----------------------------------------------------------------------------------------------------------------------------------------------------
def test_environment_must_have_no_v2_variable():
    E.check_environment({"PATH": "/bin", "HOME": "/root"})
    with pytest.raises(RuntimeError, match="V2_"):
        E.check_environment({"V2_C1B": "off"})
    with pytest.raises(RuntimeError, match="V2_"):
        E.check_environment({"V2_GAIA_RELEASE": "DR3"})


def test_pipeline_checkout_must_be_the_commit_that_made_l_and_clean(tmp_path):
    repo = tmp_path / "r"
    (repo / "v2").mkdir(parents=True)
    _git(repo, "init", "-q", "-b", "main")
    (repo / "v2" / "a.py").write_text("1")
    _git(repo, "add", "-A")
    _git(repo, "-c", "user.email=a@b", "-c", "user.name=n", "commit", "-q", "-m", "L")
    made_l = _git(repo, "rev-parse", "HEAD")
    assert E.check_pipeline_checkout(repo, made_l[:12]) == made_l
    (repo / "v2" / "a.py").write_text("2")
    with pytest.raises(RuntimeError, match="uncommitted"):
        E.check_pipeline_checkout(repo, made_l)
    _git(repo, "-c", "user.email=a@b", "-c", "user.name=n", "commit", "-q", "-am", "later")
    with pytest.raises(RuntimeError, match="not at the commit that made L"):
        E.check_pipeline_checkout(repo, made_l)
    with pytest.raises(RuntimeError, match="not at the commit that made L"):
        E.check_pipeline_checkout(repo, "0" * 40)
    with pytest.raises(RuntimeError, match="not a git checkout"):
        E.check_pipeline_checkout(tmp_path / "nowhere", made_l)


def test_the_expected_commit_default_is_the_one_in_the_label_readme():
    readme = (V2 / "benchmark" / "lowlat_qso" / "results_2026-12-08_m2_label" / "README.md").read_text()
    assert E.L_COMMIT in readme


# --- the reproduction check -----------------------------------------------------------------------------------------------------------------------------------
def test_reproduction_passes_when_everything_is_equal_whatever_the_row_order():
    info = E.compare_with_label(_res(), _label())
    assert info["rows"] == 3 and all(v == 0 for k, v in info.items() if k.startswith("differ_"))
    assert "differ_fusion_argmax_class" in info and "differ_prior_gaia_density" in info  # the argmax and the density are compared too


@pytest.mark.parametrize("col,value,key", [("primary_class", "STAR", "differ_fusion_class"), ("classification_status", "CONFLICT", "differ_fusion_status"),
                                          ("primary_confidence", 0.9 + 1e-6, "differ_fusion_confidence"), ("primary_margin", 0.0, "differ_fusion_margin")])
def test_one_difference_in_a_class_column_stops_the_run(col, value, key):
    r = _res()
    r.loc[r["benchmark_id"] == "A", col] = value
    with pytest.raises(RuntimeError, match=key):
        E.compare_with_label(r, _label())


def test_a_difference_inside_the_tolerance_is_not_a_difference():
    r = _res()
    r["primary_confidence"] = r["primary_confidence"] + 1e-12
    assert E.compare_with_label(r, _label())["differ_fusion_confidence"] == 0


def test_the_fusion_argmax_must_follow_the_rederived_fusion_probabilities():
    r = _res()
    r.loc[r["benchmark_id"] == "E", ["p_star_training_prior", "p_qso_training_prior"]] = [0.1, 0.6]  # argmax of E becomes QSO, the label says STAR
    with pytest.raises(RuntimeError, match="differ_fusion_argmax_class"):
        E.compare_with_label(r, _label())


def test_missing_ids_or_duplicates_are_an_error_not_a_difference():
    with pytest.raises(ValueError, match="same ids"):
        E.compare_with_label(_res().iloc[:2], _label())
    dup = pd.concat([_res(), _res().iloc[:1]], ignore_index=True)
    with pytest.raises(ValueError, match="same ids"):
        E.compare_with_label(dup, _label())


def test_nan_confidence_equal_on_both_sides_is_not_a_difference():
    lab, r = _label(), _res()
    lab.loc[2, "fusion_confidence"] = np.nan
    r.loc[r["benchmark_id"] == "E", "primary_confidence"] = np.nan
    assert E.compare_with_label(r, lab)["differ_fusion_confidence"] == 0
    r.loc[r["benchmark_id"] == "E", "primary_confidence"] = 0.4
    with pytest.raises(RuntimeError, match="differ_fusion_confidence"):
        E.compare_with_label(r, lab)


# --- run_fusion: what is read back ----------------------------------------------------------------------------------------------------------------------------
def _fake_run_factory(seen, capture_ids=None, pred_extra=None, duplicate_pred_row=False):
    """A stand-in for the capture tool: writes what the evaluator would (a prediction table WITHOUT likelihood_* columns) and the captured stage-5 likelihood columns."""

    def fake_run(cmd, env=None, capture_output=None, text=None):
        seen["cmd"], seen["env"] = cmd, env
        out = Path(cmd[cmd.index("--out") + 1])
        out.mkdir(parents=True, exist_ok=True)
        res = _res()
        pred = res.drop(columns=[c for c in res.columns if c.startswith("likelihood_")]).assign(truth_class="QSO", split="train", extra_column=1)
        for k, v in (pred_extra or {}).items():
            pred[k] = v
        if duplicate_pred_row:
            pred = pd.concat([pred, pred.iloc[[0]]], ignore_index=True)
        pred.to_csv(out / "rule_baseline_test_predictions.csv", index=False)
        lik = pd.DataFrame({"benchmark_id": res["benchmark_id"] if capture_ids is None else capture_ids, "likelihood_star": 0.25, "likelihood_galaxy": 0.25})
        lik["likelihood_qso"] = (res["likelihood_qso"].to_numpy() if capture_ids is None else 0.5)
        lik.to_csv(Path(cmd[cmd.index("--capture") + 1]), index=False)
        return subprocess.CompletedProcess(cmd, 0, stdout="confusion matrix with truth\n", stderr="")

    return fake_run


def test_run_fusion_reads_back_no_truth_column_and_logs_where_it_is_told(tmp_path, monkeypatch):
    seen = {}
    monkeypatch.setattr(E.subprocess, "run", _fake_run_factory(seen))
    root = tmp_path / "pipe"
    log_dir = tmp_path / "logs"
    log_dir.mkdir()
    got = E.run_fusion(root, tmp_path / "t.csv", tmp_path / "c", tmp_path / "m.csv", tmp_path / "o", log_dir)
    assert "truth_class" not in got.columns and "split" not in got.columns and "extra_column" not in got.columns
    assert {"p_qso", "p_qso_training_prior", "likelihood_qso", "primary_class"} <= set(got.columns)
    assert seen["env"]["V2_COARSE_MODEL"] == "fusion"
    assert seen["cmd"][2] == str(E.CAPTURE_TOOL)  # the evaluator runs through the capture tool ...
    assert seen["cmd"][seen["cmd"].index("--pipeline-root") + 1] == str(root)  # ... which runs the script of the checkout that made L
    assert seen["cmd"][seen["cmd"].index("--") + 1:][:2] == ["--truth", str(tmp_path / "t.csv")] and "--split" in seen["cmd"] and seen["cmd"][-1] == "all"
    assert (log_dir / "evaluate_rule_baseline_fusion.log").exists()


def test_the_likelihood_columns_come_from_the_captured_stage5_table_joined_by_id(tmp_path, monkeypatch):
    monkeypatch.setattr(E.subprocess, "run", _fake_run_factory({}))
    (tmp_path / "logs").mkdir()
    got = E.run_fusion(tmp_path / "pipe", tmp_path / "t.csv", tmp_path / "c", tmp_path / "m.csv", tmp_path / "o", tmp_path / "logs").set_index("benchmark_id")
    ref = _res().set_index("benchmark_id")
    assert got.loc[ref.index, "likelihood_qso"].tolist() == ref["likelihood_qso"].tolist()  # the id decides the row, not the position (the stub writes both tables in the row order of _res())
    assert (got["likelihood_star"] == 0.25).all() and (got["likelihood_galaxy"] == 0.25).all()
    assert len(got) == 3 and got.index.is_unique


def test_a_likelihood_column_of_the_prediction_table_never_wins_over_the_captured_one(tmp_path, monkeypatch):
    monkeypatch.setattr(E.subprocess, "run", _fake_run_factory({}, pred_extra={"likelihood_qso": 99.0}))
    (tmp_path / "logs").mkdir()
    got = E.run_fusion(tmp_path / "pipe", tmp_path / "t.csv", tmp_path / "c", tmp_path / "m.csv", tmp_path / "o", tmp_path / "logs")
    assert "likelihood_qso_x" not in got.columns and "likelihood_qso_y" not in got.columns
    assert (got["likelihood_qso"] < 1).all()


@pytest.mark.parametrize("ids", [["A", "B"], ["A", "B", "E", "Z"], ["A", "A", "B"], ["A", "B", "Z"], ["A", "B", "E", "E"]])
def test_captured_ids_that_do_not_match_the_evaluated_ids_are_an_error(tmp_path, monkeypatch, ids):
    monkeypatch.setattr(E.subprocess, "run", _fake_run_factory({}, capture_ids=ids))
    (tmp_path / "logs").mkdir()
    with pytest.raises(RuntimeError, match="captured stage-5"):
        E.run_fusion(tmp_path / "pipe", tmp_path / "t.csv", tmp_path / "c", tmp_path / "m.csv", tmp_path / "o", tmp_path / "logs")


def test_a_duplicated_row_in_the_prediction_table_is_not_multiplied_silently_by_the_join(tmp_path, monkeypatch):
    monkeypatch.setattr(E.subprocess, "run", _fake_run_factory({}, duplicate_pred_row=True))
    (tmp_path / "logs").mkdir()
    with pytest.raises(pd.errors.MergeError):
        E.run_fusion(tmp_path / "pipe", tmp_path / "t.csv", tmp_path / "c", tmp_path / "m.csv", tmp_path / "o", tmp_path / "logs")


def test_a_failing_capture_run_is_an_error_and_its_log_is_kept(tmp_path, monkeypatch):
    def failing(cmd, env=None, capture_output=None, text=None):
        return subprocess.CompletedProcess(cmd, 3, stdout="out", stderr="the stage-5 table was read 0 times")

    monkeypatch.setattr(E.subprocess, "run", failing)
    (tmp_path / "logs").mkdir()
    with pytest.raises(RuntimeError, match="exited with 3"):
        E.run_fusion(tmp_path / "pipe", tmp_path / "t.csv", tmp_path / "c", tmp_path / "m.csv", tmp_path / "o", tmp_path / "logs")
    assert "read 0 times" in (tmp_path / "logs" / "evaluate_rule_baseline_fusion.log").read_text()


# --- the command ----------------------------------------------------------------------------------------------------------------------------------------------
def _setup(tmp_path):
    ids = ["A", "B", "C", "D", "E"]
    pd.DataFrame({"benchmark_id": ids, "ra": [1.0, 2.0, 3.0, 4.0, 5.0], "dec": 0.0, "truth_class": ["QSO", "STAR", "GALAXY", "QSO", "STAR"]}).to_csv(tmp_path / "truth.csv", index=False)
    MAN.to_csv(tmp_path / "manifest.csv", index=False)
    cat = tmp_path / "cat"
    cat.mkdir()
    pd.DataFrame({"benchmark_id": ids, "phot_g_mean_mag": [18.0, 19.0, 20.0, 21.0, 17.0]}).to_csv(cat / "gaia_dr3_trd.csv.gz", index=False)
    lab = tmp_path / "our_label.csv"
    _label().to_csv(lab, index=False)
    return hashlib.sha256(lab.read_bytes()).hexdigest()


def _main(tmp_path, monkeypatch, sha, *extra):
    monkeypatch.setattr(E, "check_environment", lambda env=None: None)
    monkeypatch.setattr(E.M, "require_lock", lambda c: "f" * 40)
    monkeypatch.setattr(E, "check_pipeline_checkout", lambda root, expect: "a" * 40)
    monkeypatch.setattr(E.M, "hash_tree", lambda root: {"x": "1"})
    monkeypatch.setattr(sys, "argv", ["e1_derive_probs.py", "--pipeline-root", str(tmp_path / "pipe"), "--truth", str(tmp_path / "truth.csv"), "--catalog-root", str(tmp_path / "cat"),
                                     "--manifest", str(tmp_path / "manifest.csv"), "--our-label", str(tmp_path / "our_label.csv"), "--label-sha256", sha, "--prereg-commit", "abc",
                                     "--out", str(tmp_path / "res"), *extra])
    return E.main()


def test_main_writes_the_probability_table_for_the_train_rows_only(tmp_path, monkeypatch):
    sha = _setup(tmp_path)
    got = {}

    def stub(root, truth_path, cat_root, manifest_path, out, log_dir):
        got["truth_ids"] = pd.read_csv(truth_path)["benchmark_id"].tolist()
        got["cat_ids"] = pd.read_csv(Path(cat_root) / "gaia_dr3_trd.csv.gz")["benchmark_id"].tolist()
        got["log_dir"] = Path(log_dir)
        return _res()

    monkeypatch.setattr(E, "run_fusion", stub)
    assert _main(tmp_path, monkeypatch, sha) == 0
    assert got["truth_ids"] == ["A", "B", "E"] and got["cat_ids"] == ["A", "B", "E"]  # the pipeline gets the train rows and nothing else
    assert got["log_dir"].parent == tmp_path / "res"  # the console log (a truth confusion matrix) goes to the work directory
    out = pd.read_csv(tmp_path / "res" / "our_prob.csv")
    assert list(out["benchmark_id"]) == IDS and "truth_class" not in out.columns and "split" not in out.columns
    assert {"p_qso", "p_qso_training_prior", "likelihood_qso", "fusion_class", "fusion_confidence"} <= set(out.columns)
    assert (tmp_path / "res" / "our_prob.sha256").read_text().strip() == hashlib.sha256((tmp_path / "res" / "our_prob.csv").read_bytes()).hexdigest()
    info = json.loads((tmp_path / "res" / "derive_info.json").read_text())
    assert info["reproduction"]["rows"] == 3 and info["label_sha256"] == sha and info["pipeline_commit"] == "a" * 40 and info["prereg_commit"] == "f" * 40
    assert info["python_version"] == sys.version.split()[0] and re.fullmatch(r"[0-9a-f]{64}", info["pip_freeze_sha256"]) and info["pip_freeze_sha256"] == E.freeze_sha256()  # the library set is on record
    assert (tmp_path / "res" / "run_info.json").exists()
    assert not list((tmp_path / "res").glob("e1_derive_*/")) and not list((tmp_path / "res").glob("*.log"))  # nothing but the results stays


def test_main_writes_no_table_when_l_is_not_reproduced(tmp_path, monkeypatch):
    sha = _setup(tmp_path)
    bad = _res()
    bad.loc[bad["benchmark_id"] == "B", "primary_class"] = "STAR"
    monkeypatch.setattr(E, "run_fusion", lambda *a, **k: bad)
    with pytest.raises(RuntimeError, match="does not reproduce L"):
        _main(tmp_path, monkeypatch, sha)
    assert not (tmp_path / "res" / "our_prob.csv").exists() and not (tmp_path / "res" / "our_prob.sha256").exists()


def test_main_refuses_a_label_file_that_is_not_the_locked_one(tmp_path, monkeypatch):
    _setup(tmp_path)
    monkeypatch.setattr(E, "run_fusion", lambda *a, **k: pytest.fail("no pipeline run before the label file is checked"))
    with pytest.raises(RuntimeError, match="not the locked"):
        _main(tmp_path, monkeypatch, "0" * 64)


def test_main_stops_when_the_pipeline_lost_a_row_or_changed_a_file(tmp_path, monkeypatch):
    sha = _setup(tmp_path)
    monkeypatch.setattr(E, "run_fusion", lambda *a, **k: _res().iloc[:2])
    with pytest.raises(ValueError, match="exactly the train ids"):
        _main(tmp_path, monkeypatch, sha)
    monkeypatch.setattr(E, "run_fusion", lambda *a, **k: _res())
    calls = iter([{"x": "1"}, {"x": "2"}])
    monkeypatch.setattr(E.M, "hash_tree", lambda root: next(calls))
    monkeypatch.setattr(E, "check_environment", lambda env=None: None)
    monkeypatch.setattr(E.M, "require_lock", lambda c: "f" * 40)
    monkeypatch.setattr(E, "check_pipeline_checkout", lambda root, expect: "a" * 40)
    monkeypatch.setattr(sys, "argv", ["e1_derive_probs.py", "--pipeline-root", str(tmp_path / "pipe"), "--truth", str(tmp_path / "truth.csv"), "--catalog-root", str(tmp_path / "cat"),
                                     "--manifest", str(tmp_path / "manifest.csv"), "--our-label", str(tmp_path / "our_label.csv"), "--label-sha256", sha, "--prereg-commit", "abc",
                                     "--out", str(tmp_path / "res2")])
    with pytest.raises(RuntimeError, match="changed during the run"):
        E.main()


def test_main_refuses_an_environment_with_a_v2_switch(tmp_path, monkeypatch):
    sha = _setup(tmp_path)
    monkeypatch.setenv("V2_C1B", "off")
    monkeypatch.setattr(E.M, "require_lock", lambda c: "f" * 40)
    monkeypatch.setattr(E, "run_fusion", lambda *a, **k: pytest.fail("no run with a switch set"))
    monkeypatch.setattr(sys, "argv", ["e1_derive_probs.py", "--pipeline-root", str(tmp_path / "pipe"), "--truth", str(tmp_path / "truth.csv"), "--catalog-root", str(tmp_path / "cat"),
                                     "--manifest", str(tmp_path / "manifest.csv"), "--our-label", str(tmp_path / "our_label.csv"), "--label-sha256", sha, "--prereg-commit", "abc",
                                     "--out", str(tmp_path / "res")])
    with pytest.raises(RuntimeError, match="V2_"):
        E.main()
