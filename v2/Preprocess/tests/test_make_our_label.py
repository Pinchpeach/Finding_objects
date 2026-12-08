"""make_our_label.py (M2): the wrapper that produces "our label" from the production pipeline on the TRAIN objects only.

What is tested: the cut to the allowed split (truth and catalog tables, the split guard, a missing / duplicated / empty case), the exactness of the cut copy, the
file-hash guard (nothing the pipeline reads may change), the prediction-id check, the lock guard (pre-registration commit is an ancestor of HEAD and v2/ is clean, in a real
temporary git repository), the c1b counts, and the command end to end with the model run replaced by a stub (the stub gets the CUT tables, so the test also shows that
no test row reaches the pipeline).  Synthetic tables only: no benchmark was opened, no model was run.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

V2 = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(V2 / "benchmark" / "lowlat_qso"))
import make_our_label as M  # noqa: E402


def _manifest(split_by_id: dict) -> pd.DataFrame:
    return pd.DataFrame({"benchmark_id": list(split_by_id), "split": list(split_by_id.values())})


def _truth(ids) -> pd.DataFrame:
    return pd.DataFrame({"benchmark_id": list(ids), "ra": np.arange(len(ids)) * 0.1, "dec": 1.0, "truth_class": ["QSO", "STAR", "GALAXY", "QSO"][: len(ids)] if len(ids) <= 4 else "STAR"})


MAN = _manifest({"A": "train", "B": "train", "C": "test", "D": "valid", "E": "train"})


# --- the cut -------------------------------------------------------------------------------------------------------------------------------------------------
def test_train_subset_keeps_only_the_allowed_split():
    sub = M.train_subset(_truth(["A", "B", "C", "D", "E"]), MAN)
    assert list(sub["benchmark_id"]) == ["A", "B", "E"]
    assert list(M.train_subset(_truth(["A", "B", "C", "D", "E"]), MAN, "valid")["benchmark_id"]) == ["D"]
    with pytest.raises(ValueError, match="forbidden"):  # the test split cannot be asked for, even by name
        M.train_subset(_truth(["A", "B", "C", "D", "E"]), MAN, "test")


def test_train_subset_refuses_a_missing_duplicated_or_empty_split():
    with pytest.raises(ValueError, match="no truth row"):
        M.train_subset(_truth(["A", "B", "C"]), MAN)  # E (train) has no truth row
    dup = pd.concat([_truth(["A", "B", "E"]), _truth(["A"])], ignore_index=True)
    with pytest.raises(ValueError, match="twice"):
        M.train_subset(dup, MAN)
    with pytest.raises(ValueError, match="empty"):
        M.train_subset(_truth(["A", "B", "E"]), MAN, "nosuchsplit")


def test_train_subset_reads_ids_as_text():
    man = _manifest({"1": "train", "2": "test"})
    t = pd.DataFrame({"benchmark_id": [1, 2], "ra": [0.0, 1.0], "dec": [0.0, 1.0]})
    assert list(M.train_subset(t, man)["benchmark_id"]) == ["1"]


def test_cut_catalogs_copies_exactly_the_train_rows(tmp_path):
    root, dest = tmp_path / "in", tmp_path / "out"
    (root / "sub").mkdir(parents=True)
    gaia = pd.DataFrame({"benchmark_id": ["A", "C", "B", "E", "D"], "x": [0.1 + 0.2, 1e-300, np.nan, 123456789.123456789, 4.0], "s": ["a,b", "q\"r", "", "z", "y"]})
    wise = pd.DataFrame({"benchmark_id": ["E", "C"], "w": [1, 2]})
    gaia.to_csv(root / "gaia_dr3_trd.csv.gz", index=False)
    wise.to_csv(root / "sub" / "allwise_trd.csv", index=False)
    (root / "readme.txt").write_text("not a catalog")
    done = M.cut_catalogs(root, {"A", "B", "E"}, dest, MAN)
    assert done == {"gaia_dr3_trd.csv.gz": {"rows_in": 5, "rows_kept": 3}, "sub/allwise_trd.csv": {"rows_in": 2, "rows_kept": 1}}
    got = pd.read_csv(dest / "gaia_dr3_trd.csv.gz", low_memory=False)
    want = pd.read_csv(root / "gaia_dr3_trd.csv.gz", low_memory=False)
    want = want[want["benchmark_id"].isin(["A", "B", "E"])].reset_index(drop=True)
    pd.testing.assert_frame_equal(got, want)  # floats (incl. 0.1 + 0.2, 1e-300), NaN, quotes and commas survive the copy
    assert not (dest / "readme.txt").exists()
    assert list(pd.read_csv(dest / "sub" / "allwise_trd.csv")["benchmark_id"]) == ["E"]


def test_cut_catalogs_guards(tmp_path):
    root = tmp_path / "in"
    root.mkdir()
    with pytest.raises(ValueError, match="no \\*_trd"):
        M.cut_catalogs(root, {"A"}, tmp_path / "o1", MAN)
    pd.DataFrame({"id": ["A"]}).to_csv(root / "gaia_dr3_trd.csv", index=False)
    with pytest.raises(ValueError, match="no benchmark_id"):
        M.cut_catalogs(root, {"A"}, tmp_path / "o2", MAN)
    pd.DataFrame({"benchmark_id": ["A", "C"]}).to_csv(root / "gaia_dr3_trd.csv", index=False)
    # the ids the caller asks for must be train ids: a test id in `ids` is refused by the guard after the cut
    with pytest.raises(ValueError, match="forbidden|outside the allowed"):
        M.cut_catalogs(root, {"A", "C"}, tmp_path / "o3", MAN)


# --- file hashes, ids ------------------------------------------------------------------------------------------------------------------------------------------
def test_hash_tree_sees_changes_and_ignores_tests_and_caches(tmp_path):
    (tmp_path / "tests").mkdir()
    (tmp_path / "__pycache__").mkdir()
    (tmp_path / "m.json").write_text("{}")
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "w.npz").write_bytes(b"abc")
    before = M.hash_tree(tmp_path)
    assert set(before) == {"m.json", str(Path("sub") / "w.npz")}
    (tmp_path / "tests" / "t.py").write_text("x")
    (tmp_path / "__pycache__" / "m.cpython.pyc").write_bytes(b"1")
    (tmp_path / "__pycache__" / "note.txt").write_bytes(b"1")  # a cache directory is skipped whatever the suffix
    (tmp_path / "x.pyc").write_bytes(b"1")
    M.check_unchanged(before, M.hash_tree(tmp_path))
    (tmp_path / "sub" / "w.npz").write_bytes(b"abd")
    with pytest.raises(RuntimeError, match="changed"):
        M.check_unchanged(before, M.hash_tree(tmp_path))
    (tmp_path / "sub" / "w.npz").write_bytes(b"abc")
    (tmp_path / "new.csv").write_text("1")
    with pytest.raises(RuntimeError, match="new.csv"):
        M.check_unchanged(before, M.hash_tree(tmp_path))


def test_check_prediction_ids():
    M.check_prediction_ids(["B", "A"], {"A", "B"})
    with pytest.raises(ValueError, match="differ"):
        M.check_prediction_ids(["A"], {"A", "B"})
    with pytest.raises(ValueError, match="differ"):
        M.check_prediction_ids(["A", "B", "C"], {"A", "B"})
    with pytest.raises(ValueError, match="twice"):
        M.check_prediction_ids(["A", "A", "B"], {"A", "B"})


# --- the lock ---------------------------------------------------------------------------------------------------------------------------------------------------
def _git(repo: Path, *a) -> str:
    r = subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t", *a], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return r.stdout.strip()


def test_require_lock(tmp_path):
    repo = tmp_path / "r"
    (repo / "v2").mkdir(parents=True)
    _git(repo, "init", "-q", "-b", "main")
    (repo / "v2" / "a.txt").write_text("1")
    (repo / "outside.txt").write_text("1")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "one")
    lock = _git(repo, "rev-parse", "HEAD")
    (repo / "v2" / "a.txt").write_text("2")
    _git(repo, "commit", "-q", "-am", "two")
    assert M.require_lock(lock[:10], repo) == lock  # an ancestor of HEAD, v2/ clean
    (repo / "outside.txt").write_text("changed")  # a change outside v2/ does not matter
    assert M.require_lock(lock, repo) == lock
    (repo / "v2" / "a.txt").write_text("dirty")
    with pytest.raises(RuntimeError, match="uncommitted"):
        M.require_lock(lock, repo)
    (repo / "v2" / "untracked.txt").write_text("x")
    (repo / "v2" / "a.txt").write_text("2")
    with pytest.raises(RuntimeError, match="uncommitted"):  # a new file in v2/ counts
        M.require_lock(lock, repo)
    (repo / "v2" / "untracked.txt").unlink()
    with pytest.raises(RuntimeError, match="not a commit"):
        M.require_lock("0" * 40, repo)
    _git(repo, "checkout", "-q", "-b", "side", lock)
    (repo / "v2" / "b.txt").write_text("b")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "side")
    other = _git(repo, "rev-parse", "HEAD")
    _git(repo, "checkout", "-q", "main")
    with pytest.raises(RuntimeError, match="not an ancestor"):
        M.require_lock(other, repo)


# --- c1b counts -------------------------------------------------------------------------------------------------------------------------------------------------
def test_density_summary_counts():
    s = M.density_summary(np.array([100.0, 5300.0, 10600.0, np.nan, 5301.0]), 5300.0)
    assert s["rows"] == 5 and s["rho_measured"] == 4 and s["rho_not_measured"] == 1
    assert s["c1b_equal_1"] == 2  # 100 and 5300 (ref / rho = 1 exactly); 5301 gives 0.99981
    assert s["c1b_below_1"] == 2 and s["c1b_nan"] == 1
    assert s["rho_min_median_p99_max_deg2"][0] == 100.0 and s["rho_min_median_p99_max_deg2"][3] == 10600.0
    t = M.density_summary(np.array([np.nan, np.nan]), 5300.0)
    assert t["rho_measured"] == 0 and t["c1b_nan"] == 2 and t["c1b_equal_1"] == 0
    assert t["rho_min_median_p99_max_deg2"] == [None] * 4 and json.loads(json.dumps(t, allow_nan=False)) == t  # strict JSON
    u = M.density_summary(np.array([1e12]), 5300.0)  # the 1e-4 floor of qso_options.density_prior counts as below 1
    assert u["c1b_below_1"] == 1


def test_density_check_reports_missing_position_columns_as_a_result(tmp_path, monkeypatch):
    # Galactic pole (b = 90), Galactic centre (b ~ 0: latitude factor < 1), LMC centre (Magellanic prior < 1; b = -32.9: latitude factor 1)
    sub = pd.DataFrame({"benchmark_id": list("ABC"), "ra": [192.85948, 266.405, 80.89], "dec": [27.12825, -28.936, -69.76]})
    monkeypatch.setattr(M, "stage4_table", lambda truth_sub, cat_root, work, usecols=None: pd.DataFrame({"gaia_dr3__phot_g_mean_mag": [18.0, 19.0, 20.0]}))
    got = M.density_check(sub, tmp_path, tmp_path)
    assert got["stage4_has_ra"] is False and got["stage4_has_dec"] is False and got["stage4_has_gaia_dr3__phot_g_mean_mag"] is True
    assert got["rows"] == 3 and got["rho_measured"] == 0 and got["c1b_nan"] == 3 and got["c1b_equal_1"] == 0
    assert got["position_latitude_factor_below_1_rows"] == 1 and got["position_magellanic_factor_below_1_rows"] == 1  # the centre; the LMC centre
    # with positions the production function measures a density: 40 sources in 0.02 x 0.02 deg are about 1e5 deg^-2, far above the reference 5,300
    rng = np.random.default_rng(1)
    n = 40
    monkeypatch.setattr(M, "stage4_table", lambda truth_sub, cat_root, work, usecols=None: pd.DataFrame({"ra": rng.uniform(0, 0.02, n), "dec": rng.uniform(0, 0.02, n),
                                                                                                          "gaia_dr3__phot_g_mean_mag": 19.0}))
    got = M.density_check(pd.DataFrame({"benchmark_id": [str(i) for i in range(n)], "ra": 192.85948, "dec": 27.12825}), tmp_path, tmp_path)
    assert got["position_latitude_factor_below_1_rows"] == 0 and got["position_magellanic_factor_below_1_rows"] == 0  # at the pole nothing changes
    assert got["stage4_has_ra"] is True and got["rho_measured"] == n and got["c1b_below_1"] == n and got["c1b_equal_1"] == 0
    with pytest.raises(ValueError, match="rows"):
        M.density_check(pd.DataFrame({"benchmark_id": ["A"], "ra": 1.0, "dec": 1.0}), tmp_path, tmp_path)


def test_run_model_command_environment_log_and_columns(tmp_path, monkeypatch):
    seen = {}

    class R:
        returncode = 0
        stdout = "confusion matrix text"
        stderr = "warn"

    def fake_run(cmd, env=None, capture_output=None, text=None):
        seen.update(cmd=cmd, env=env, capture=capture_output, text=text)
        out = Path(cmd[cmd.index("--out") + 1])
        out.mkdir(parents=True, exist_ok=True)
        pd.DataFrame({"benchmark_id": ["A", "B"], "truth_class": ["QSO", "STAR"], "primary_class": ["QSO", "UNKNOWN"], "classification_status": "ok", "primary_confidence": 0.8,
                      "primary_margin": 0.3, "prior_gaia_density": [1.0, 2.0], "p_star_training_prior": [0.1, 0.8], "p_galaxy_training_prior": [0.2, 0.1], "p_qso_training_prior": [0.7, 0.1],
                      "p_qso": [0.9, 0.1]}).to_csv(out / "rule_baseline_test_predictions.csv", index=False)
        return R()

    monkeypatch.setattr(M.subprocess, "run", fake_run)
    logs = tmp_path / "logs"
    logs.mkdir()
    got = M.run_model("gbm", tmp_path / "t.csv", tmp_path / "cat", tmp_path / "m.csv", tmp_path / "ev", logs)
    cmd = seen["cmd"]
    assert cmd[cmd.index("--split") + 1] == "all" and cmd[cmd.index("--truth") + 1] == str(tmp_path / "t.csv")
    assert cmd[cmd.index("--catalog-root") + 1] == str(tmp_path / "cat") and cmd[cmd.index("--manifest") + 1] == str(tmp_path / "m.csv")
    assert cmd[1] == "-B" and cmd[2].endswith("evaluate_rule_baseline.py")
    assert seen["env"]["V2_COARSE_MODEL"] == "gbm" and seen["capture"] is True and seen["text"] is True
    assert "truth_class" not in got.columns and "p_qso" not in got.columns  # only the label columns, the density column and the three fusion probabilities are read
    assert list(got.columns) == ["benchmark_id", "primary_class", "classification_status", "primary_confidence", "primary_margin", "prior_gaia_density",
                                 "p_star_training_prior", "p_galaxy_training_prior", "p_qso_training_prior"]
    assert "confusion matrix text" in (logs / "evaluate_rule_baseline_gbm.log").read_text()
    R.returncode = 3
    with pytest.raises(RuntimeError, match="exited with 3"):
        M.run_model("fusion", tmp_path / "t.csv", tmp_path / "cat", tmp_path / "m.csv", tmp_path / "ev2", logs)
    assert (logs / "evaluate_rule_baseline_fusion.log").exists()  # the log is written before the error is raised


# --- the command, with the model run replaced by a stub --------------------------------------------------------------------------------------------------------
def _setup_sample(tmp_path):
    ids = ["A", "B", "C", "D", "E"]
    truth = pd.DataFrame({"benchmark_id": ids, "ra": [1.0, 2.0, 3.0, 4.0, 5.0], "dec": 0.0, "truth_class": ["QSO", "STAR", "GALAXY", "QSO", "STAR"]})
    truth.to_csv(tmp_path / "truth.csv", index=False)
    MAN.to_csv(tmp_path / "manifest.csv", index=False)
    cat = tmp_path / "cat"
    cat.mkdir()
    pd.DataFrame({"benchmark_id": ids, "phot_g_mean_mag": [18.0, 19.0, 20.0, 21.0, 17.0]}).to_csv(cat / "gaia_dr3_trd.csv.gz", index=False)
    return ids


def _run_main(tmp_path, monkeypatch, *extra):
    monkeypatch.setattr(sys, "argv", ["make_our_label.py", "--truth", str(tmp_path / "truth.csv"), "--catalog-root", str(tmp_path / "cat"), "--manifest", str(tmp_path / "manifest.csv"),
                                     "--out", str(tmp_path / "res"), *extra])
    return M.main()


def _fusion_p(model):
    """Stage-5 fusion probabilities of the three rows of the stub (A, B, E): the fusion model's argmax is QSO, GALAXY, STAR; the gbm model's would be QSO, QSO, QSO."""
    if model == "fusion":
        return {"p_star_training_prior": [0.1, 0.2, 0.6], "p_galaxy_training_prior": [0.2, 0.5, 0.3], "p_qso_training_prior": [0.7, 0.3, 0.1]}
    return {"p_star_training_prior": [0.0, 0.0, 0.0], "p_galaxy_training_prior": [0.0, 0.0, 0.0], "p_qso_training_prior": [1.0, 1.0, 1.0]}


def test_main_writes_the_label_of_train_rows_only(tmp_path, monkeypatch):
    _setup_sample(tmp_path)
    seen = {}

    def stub(model, truth_path, cat_root, manifest_path, out, log_dir):
        seen[model] = (pd.read_csv(truth_path)["benchmark_id"].tolist(), pd.read_csv(Path(cat_root) / "gaia_dr3_trd.csv.gz")["benchmark_id"].tolist(),
                       pd.read_csv(manifest_path)["benchmark_id"].tolist())
        ids = seen[model][0]
        cls = ["QSO", "STAR", "UNKNOWN"] if model == "fusion" else ["STAR", "QSO", "QSO"]
        return pd.DataFrame({"benchmark_id": ids, "primary_class": cls, "classification_status": "ok", "primary_confidence": 0.9, "primary_margin": 0.5,
                             "prior_gaia_density": [10.0, 20.0, 30.0], **_fusion_p(model)})

    monkeypatch.setattr(M, "run_model", stub)
    monkeypatch.setattr(M, "require_lock", lambda c: "f" * 40)
    monkeypatch.setattr(M, "hash_tree", lambda root: {"x": "1"})
    assert _run_main(tmp_path, monkeypatch, "--prereg-commit", "abc", "--models", "fusion", "gbm") == 0
    for m in ("fusion", "gbm"):  # the pipeline got the train rows and nothing else, in the truth, the catalog and the manifest
        assert seen[m] == (["A", "B", "E"], ["A", "B", "E"], ["A", "B", "E"])
    out = pd.read_csv(tmp_path / "res" / "our_label.csv")
    assert list(out["benchmark_id"]) == ["A", "B", "E"]
    assert list(out["fusion_class"]) == ["QSO", "STAR", "UNKNOWN"] and list(out["gbm_class"]) == ["STAR", "QSO", "QSO"]
    assert "gbm_status" in out and list(out["prior_gaia_density"]) == [10.0, 20.0, 30.0]
    assert "truth_class" not in out.columns
    want = json.loads((M.PRE / "fusion_weights.json").read_text())["min_confidence"]  # the abstention threshold the pipeline reads first, recorded where the value is read
    assert json.loads((tmp_path / "res" / "make_our_label_info.json").read_text())["fusion_weights_min_confidence"] == want
    assert json.loads((tmp_path / "res" / "run_info.json").read_text())["extra"]["fusion_weights_min_confidence"] == want
    assert list(out["fusion_argmax_class"]) == ["QSO", "GALAXY", "STAR"]  # the fusion stage only, from the fusion run (the gbm run would say QSO, QSO, QSO)
    assert not [c for c in out.columns if "training_prior" in c]  # the probabilities themselves are not kept
    info = json.loads((tmp_path / "res" / "make_our_label_info.json").read_text())
    assert info["train_rows"] == 3 and info["prereg_commit"] == "f" * 40 and info["models"] == ["fusion", "gbm"]
    assert (tmp_path / "res" / "run_info.json").exists()
    assert not list((tmp_path / "res").glob("make_our_label_*/"))  # the work directory is removed


def test_main_stops_when_the_pipeline_lost_or_added_a_row_or_changed_a_file(tmp_path, monkeypatch):
    _setup_sample(tmp_path)
    monkeypatch.setattr(M, "require_lock", lambda c: "f" * 40)

    def lost(model, truth_path, cat_root, manifest_path, out, log_dir):
        return pd.DataFrame({"benchmark_id": ["A", "B"], "primary_class": "QSO", "classification_status": "ok", "primary_confidence": 1.0, "primary_margin": 1.0, "prior_gaia_density": 1.0,
                             "p_star_training_prior": 0.2, "p_galaxy_training_prior": 0.3, "p_qso_training_prior": 0.5})

    monkeypatch.setattr(M, "run_model", lost)
    with pytest.raises(ValueError, match="differ"):
        _run_main(tmp_path, monkeypatch, "--prereg-commit", "abc")
    assert not (tmp_path / "res" / "our_label.csv").exists()

    def full(model, truth_path, cat_root, manifest_path, out, log_dir):
        return pd.DataFrame({"benchmark_id": ["A", "B", "E"], "primary_class": "QSO", "classification_status": "ok", "primary_confidence": 1.0, "primary_margin": 1.0, "prior_gaia_density": 1.0,
                             "p_star_training_prior": 0.2, "p_galaxy_training_prior": 0.3, "p_qso_training_prior": 0.5})

    monkeypatch.setattr(M, "run_model", full)
    calls = iter([{"f": "1"}, {"f": "2"}])
    monkeypatch.setattr(M, "hash_tree", lambda root: next(calls))
    with pytest.raises(RuntimeError, match="changed"):
        _run_main(tmp_path, monkeypatch, "--prereg-commit", "abc")
    assert not (tmp_path / "res" / "our_label.csv").exists()


def test_main_needs_the_lock_unless_density_only(tmp_path, monkeypatch):
    _setup_sample(tmp_path)
    with pytest.raises(SystemExit) as e:
        _run_main(tmp_path, monkeypatch)
    assert e.value.code == 2
    monkeypatch.setattr(M, "density_check", lambda sub, cats, work: {"rows": len(sub), "c1b_equal_1": len(sub)})
    monkeypatch.setattr(M, "run_model", lambda *a, **k: pytest.fail("the density check must not run a model"))
    assert _run_main(tmp_path, monkeypatch, "--density-only") == 0
    got = json.loads((tmp_path / "res" / "prior_gaia_density_summary.json").read_text())
    assert got["density"] == {"rows": 3, "c1b_equal_1": 3} and got["train_rows"] == 3 and got["prereg_commit"] is None
    assert not (tmp_path / "res" / "our_label.csv").exists()


def test_allowed_split_is_followed_and_the_test_split_is_refused(tmp_path, monkeypatch):
    _setup_sample(tmp_path)
    monkeypatch.setattr(M, "density_check", lambda sub, cats, work: {"rows": len(sub)})
    assert _run_main(tmp_path, monkeypatch, "--density-only", "--allowed-split", "valid") == 0
    got = json.loads((tmp_path / "res" / "prior_gaia_density_summary.json").read_text())
    assert got["allowed_split"] == "valid" and got["train_rows"] == 1 and got["density"] == {"rows": 1}  # D only
    with pytest.raises(ValueError, match="forbidden"):
        _run_main(tmp_path, monkeypatch, "--density-only", "--allowed-split", "test")


def test_a_label_run_with_an_unlocked_checkout_is_refused(tmp_path, monkeypatch):
    _setup_sample(tmp_path)
    monkeypatch.setattr(M, "run_model", lambda *a, **k: pytest.fail("no model may run without the lock"))
    with pytest.raises(RuntimeError, match="not a commit"):
        _run_main(tmp_path, monkeypatch, "--prereg-commit", "0" * 40)


# --- the fusion-stage auxiliary class ------------------------------------------------------------------------------------------------------------------------
def _p(star, galaxy, qso):
    return pd.DataFrame({"p_star_training_prior": star, "p_galaxy_training_prior": galaxy, "p_qso_training_prior": qso})


def test_fusion_argmax_takes_the_largest_probability_and_never_abstains():
    got = M.fusion_argmax(_p([0.6, 0.2, 0.1], [0.3, 0.7, 0.2], [0.1, 0.1, 0.7]))
    assert list(got) == ["STAR", "GALAXY", "QSO"]
    assert list(M.fusion_argmax(_p([0.34, 0.34], [0.33, 0.33], [0.33, 0.33]))) == ["STAR", "STAR"]  # a weak winner is still the winner: no abstention, no threshold


def test_fusion_argmax_ties_go_to_the_earlier_class_never_to_qso():
    assert list(M.fusion_argmax(_p([0.5, 0.3, 1 / 3], [0.5, 0.3, 1 / 3], [0.0, 0.4, 1 / 3]))) == ["STAR", "QSO", "STAR"]
    assert list(M.fusion_argmax(_p([0.2, 0.0], [0.4, 0.5], [0.4, 0.5]))) == ["GALAXY", "GALAXY"]


def test_fusion_argmax_is_missing_where_a_probability_is_missing_and_keeps_the_index():
    res = _p([0.1, np.nan, 0.1, "x"], [0.1, 0.5, np.nan, 0.5], [0.8, 0.5, 0.5, 0.5])
    res.index = [10, 11, 12, 13]
    got = M.fusion_argmax(res)
    assert list(got.index) == [10, 11, 12, 13]
    assert got[10] == "QSO" and got[11] is None and got[12] is None and got[13] is None  # NaN or text: no class (counted by the scorer as not QSO and reported as missing)


def test_main_without_the_fusion_model_writes_no_fusion_argmax(tmp_path, monkeypatch):
    _setup_sample(tmp_path)

    def stub(model, truth_path, cat_root, manifest_path, out, log_dir):
        ids = pd.read_csv(truth_path)["benchmark_id"].tolist()
        return pd.DataFrame({"benchmark_id": ids, "primary_class": "STAR", "classification_status": "ok", "primary_confidence": 0.9, "primary_margin": 0.5, "prior_gaia_density": 1.0, **_fusion_p(model)})

    monkeypatch.setattr(M, "run_model", stub)
    monkeypatch.setattr(M, "require_lock", lambda c: "f" * 40)
    monkeypatch.setattr(M, "hash_tree", lambda root: {"x": "1"})
    assert _run_main(tmp_path, monkeypatch, "--prereg-commit", "abc", "--models", "gbm") == 0
    out = pd.read_csv(tmp_path / "res" / "our_label.csv")
    assert "fusion_argmax_class" not in out.columns and "gbm_class" in out.columns  # the gbm model's p_*_training_prior are its own probabilities: its argmax is not the fusion stage


def test_model_min_confidence_reads_the_model_file_the_pipeline_reads(tmp_path, monkeypatch):
    (tmp_path / "fusion_weights.json").write_text(json.dumps({"min_confidence": 0.62, "other": 1}))
    monkeypatch.delenv("V2_FUSION_WEIGHTS", raising=False)
    assert M.model_min_confidence(tmp_path) == 0.62
    (tmp_path / "other.json").write_text(json.dumps({"min_confidence": 0.7}))
    monkeypatch.setenv("V2_FUSION_WEIGHTS", str(tmp_path / "other.json"))  # the pipeline's MODEL_PATH follows this variable
    assert M.model_min_confidence(tmp_path) == 0.7
    (tmp_path / "other.json").write_text(json.dumps({"x": 1}))
    assert M.model_min_confidence(tmp_path) is None  # not in the file: the pipeline falls back to its constant, which this does not report
    monkeypatch.delenv("V2_FUSION_WEIGHTS")
    assert M.model_min_confidence() == json.loads((M.PRE / "fusion_weights.json").read_text())["min_confidence"] == 0.5
