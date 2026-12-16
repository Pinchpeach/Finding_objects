"""``benchmark/lowlat_qso/posthoc_gates/`` (PREREG_POSTHOC_GATES_2026-12-11.md): the capture shim, the arm regeneration driver, the stage-5 replay and the decomposition tables.

What is pinned: the constants of the four arms equal the stored label hashes / lock commits / run records; the stage-5 blob of the criteria document equals the file of the checkout and of both arm
commits; the seven locked files are the same blob at both arm commits and in the document's table, and at HEAD either the same or a change registered by hand (CHANGED_AFTER_ANALYSIS); the driver's guards (network namespace without interface, no ``V2_*`` variable, clean checkout at the arm's commit, output outside the checkout, the SHA-256 comparison, the restore of
``make_our_label.BENCH``, ``sys.argv`` and ``V2_WISE_FILL``); the shim copies the stage-5 output of the ``fusion`` run only and refuses to import itself; the pair classification (iii / i / ii, NaN equal to
NaN, float noise reported apart); the cell-set definitions on a hand-made table; the aggregation functions and that the committed aggregates carry no object id; and, on a real 300-row slice of the train
rows, that the replay equals stage 5 on every row and that "no factor changed" gives back the actual Q.  No test opens a connection (sockets are blocked at the interpreter level) and none reads a test row.
"""

from __future__ import annotations

import ast
import dataclasses
import errno
import gzip
import hashlib
import io
import json
import re
import socket
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

V2 = Path(__file__).resolve().parents[2]
REPO = V2.parent
GATES = V2 / "benchmark" / "lowlat_qso" / "posthoc_gates"
sys.path.insert(0, str(GATES))
sys.path.insert(0, str(GATES / "sky_facts"))
sys.path.insert(0, str(GATES / "replay_facts"))
sys.path.insert(0, str(V2 / "benchmark" / "lowlat_qso"))
sys.path.insert(0, str(V2 / "benchmark" / "lowlat_qso" / "c10_forced_wise"))
sys.path.insert(0, str(V2 / "benchmark"))
import posthoc_capture_shim as SHIM  # noqa: E402
import posthoc_decompose as D  # noqa: E402
import posthoc_regen as R  # noqa: E402
import posthoc_replay as RP  # noqa: E402
import field_stratum_wise as SW  # noqa: E402
import field_files_scan as FFS  # noqa: E402

DOC = GATES / "PREREG_POSTHOC_GATES_2026-12-11.md"
STAGE5 = V2 / "Preprocess" / "05_likelihood_vectors.py"
C10_ARMS = V2 / "benchmark" / "lowlat_qso" / "c10_forced_wise" / "results_2026-12-11_c10_arms" / "arms"
C13_ARMS = V2 / "benchmark" / "lowlat_qso" / "c13_upper_limits" / "results_2026-12-11" / "arms"
STORED = {"C10_D": C10_ARMS / "arm_D", "C10_F1": C10_ARMS / "arm_F1", "C13_D": C13_ARMS / "arm_D", "C13_U": C13_ARMS / "arm_U"}


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def refuse(*a, **k):
        raise ConnectionRefusedError(errno.ECONNREFUSED, "blocked by the test guard")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: (_ for _ in ()).throw(socket.gaierror("blocked by the test guard")))


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=True).stdout.strip()


def commit_exists(c: str) -> bool:
    return subprocess.run(["git", "-C", str(REPO), "cat-file", "-e", c + "^{commit}"], capture_output=True).returncode == 0


# ---- constants -----------------------------------------------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("arm", sorted(R.ARMS))
def test_arm_constants_equal_the_stored_files(arm):
    spec, folder = R.ARMS[arm], STORED[arm]
    assert (folder / "our_label.sha256").read_text().split()[0] == spec["expected"]
    assert R.sha256_file(folder / "our_label.csv") == spec["expected"]
    info = json.loads((folder / "make_our_label_info.json").read_text())
    assert info["prereg_commit"] == spec["prereg"]
    ri = json.loads((folder / "run_info.json").read_text())
    assert ri["commit"] == spec["commit"] and ri["dirty"] is False
    assert ri["env"].get("V2_WISE_FILL") == spec["wise_fill"]
    assert (REPO / spec["stored"]).read_text().split()[0] == spec["expected"]
    assert spec["variant"] == arm.endswith("_U")


def test_the_four_label_hashes_and_the_stage5_blob_are_in_the_criteria_document():
    text = DOC.read_text()
    for spec in R.ARMS.values():
        assert spec["expected"] in text and spec["commit"][:7] in text
    assert D.STAGE5_BLOB in text


def test_the_stage5_blob_of_the_document_is_the_file_here_and_at_both_arm_commits():
    assert D.blob_of(STAGE5) == D.STAGE5_BLOB
    for commit in {s["commit"] for s in R.ARMS.values()}:
        if not commit_exists(commit):
            pytest.skip("the arm commits are not in this clone")
        assert git(REPO, "rev-parse", f"{commit}:v2/Preprocess/05_likelihood_vectors.py") == D.STAGE5_BLOB


LOCKED_FILES = ("v2/benchmark/lowlat_qso/make_our_label.py", "v2/benchmark/evaluate_rule_baseline.py", "v2/Preprocess/05_likelihood_vectors.py", "v2/Preprocess/class_prior.py",
                "v2/Preprocess/faint_class_prior.py", "v2/Preprocess/lowlat_qso.py", "v2/Preprocess/qso_options.py")
# The files of LOCKED_FILES that were changed after the post-hoc analysis was done (its results are committed in results_2026-12-11).  The replay is forced to a clean worktree at an arm's commit
# (criteria document section 1 condition 2, posthoc_regen.check_worktree), so the blob at HEAD is not what reproduces those results; the invariant the replay relies on is that the two arm commits and the
# blob table of the document agree (locked_file_problems, first two checks).  A change after the analysis must be written down here by hand, with the full blob it ends in and a one-line reason with
# the commit; a file that differs from the arm commits and is not listed with exactly the blob at HEAD fails the test.  The friction when the next locked file is edited is intended.
# Decision of the evaluation session, 2026-12-12 (task O2); the criteria document and its result folder are not edited.
CHANGED_AFTER_ANALYSIS = {
    "v2/benchmark/evaluate_rule_baseline.py": ("94102183309e71dee5e840016c70f820391facd0", "O2: the catalogs column uses the collectors' catalog names, ea78790"),
}


def doc_blobs(text: str) -> dict[str, str]:
    """{path: blob} of the blob table at the head of the criteria document (a row is ``| `v2/...` (note) | `<40 hex>` |``)."""
    return {m.group(1): m.group(2) for m in re.finditer(r"^\|\s*`(v2/[^`]+)`[^|]*\|\s*`([0-9a-f]{40})`\s*\|", text, re.M)}


def locked_file_problems(rels, commits, blob_at, head_blob, doc, changed) -> list[str]:
    """What is wrong with the locked files: ``blob_at(commit, path)`` and ``head_blob(path)`` are injected (git rev-parse in the real test), ``doc`` is the document's blob table,
    ``changed`` the registered changes.  Per path: (1) the arm commits agree with each other, (2) the document's table, where it has the path, equals them, (3) HEAD equals them or the path is
    registered in ``changed`` with exactly the blob at HEAD."""
    problems = []
    for rel in rels:
        at = {c: blob_at(c, rel) for c in commits}
        if len(set(at.values())) != 1:
            problems.append(f"{rel}: the arm commits differ from each other: {at}")
        ref = at[commits[0]]
        if rel in doc and doc[rel] != ref:
            problems.append(f"{rel}: the blob table of the criteria document ({doc[rel]}) differs from the arm commits ({ref})")
        head = head_blob(rel)
        if head == ref:
            continue
        if rel not in changed:
            problems.append(f"{rel}: changed after the analysis ({ref} -> {head}) and not registered in CHANGED_AFTER_ANALYSIS")
        elif changed[rel][0] != head:
            problems.append(f"{rel}: registered as {changed[rel][0]} but the blob at HEAD is {head}")
    return problems


def locked_file_problems_in_repo(repo, rels, commits, doc, changed) -> list[str]:
    """locked_file_problems with the blobs read by ``git rev-parse`` in ``repo`` (``HEAD:<path>`` for the checkout, ``<commit>:<path>`` for an arm commit)."""
    return locked_file_problems(rels, commits, lambda c, rel: git(repo, "rev-parse", f"{c}:{rel}"), lambda rel: git(repo, "rev-parse", f"HEAD:{rel}"), doc, changed)


def registry_problems(changed, rels) -> list[str]:
    """What is wrong with the registered changes: a path that is not a locked file, a blob that is not a full 40-character hex id, a reason that is empty or on more than one line."""
    problems = []
    for rel, (blob, reason) in changed.items():
        if rel not in rels:
            problems.append(f"{rel}: not one of the locked files")
        if not re.fullmatch(r"[0-9a-f]{40}", blob):
            problems.append(f"{rel}: the blob {blob!r} is not a full 40-character hex id")
        if not reason.strip() or "\n" in reason:
            problems.append(f"{rel}: the reason must be one non-empty line")
    return problems


def test_the_locked_files_equal_the_arm_commits_unless_the_change_is_registered():
    """The seven files the criteria document pins: the arm commits agree with each other and with the document's table, and HEAD is the same blob or a registered change."""
    commits = [c for c in sorted({s["commit"] for s in R.ARMS.values()}) if commit_exists(c)]
    if not commits:
        pytest.skip("the arm commits are not in this clone")
    assert locked_file_problems_in_repo(REPO, LOCKED_FILES, commits, doc_blobs(DOC.read_text()), CHANGED_AFTER_ANALYSIS) == []


def test_the_registered_changes_are_well_formed_and_the_document_table_is_the_list_of_locked_files():
    assert registry_problems(CHANGED_AFTER_ANALYSIS, LOCKED_FILES) == []
    table = doc_blobs(DOC.read_text())
    assert set(LOCKED_FILES) == set(table)  # a table the parser no longer reads would switch the second check off silently; a locked file without a row, or a row without a file, is a change of the lock


# The blobs below are made-up; git is injected, so the checks of locked_file_problems run on hand-made cases.
A1, A2, NEW, OTHER = "a1" * 20, "a2" * 20, "ee" * 20, "dd" * 20
PATH = "v2/Preprocess/qso_options.py"


def _problems(arm_blobs, head, doc, changed):
    commits = list(arm_blobs)
    return locked_file_problems([PATH], commits, lambda c, rel: arm_blobs[c], lambda rel: head, doc, changed)


def test_locked_files_unchanged_pass():
    assert _problems({"c1": A1, "c2": A1}, A1, {PATH: A1}, {}) == []


def test_locked_file_changed_and_not_registered_fails():
    out = _problems({"c1": A1, "c2": A1}, NEW, {PATH: A1}, {})
    assert len(out) == 1 and "not registered" in out[0] and PATH in out[0]
    out = _problems({"c1": A1, "c2": A1}, NEW, {PATH: A1}, {"v2/Preprocess/class_prior.py": (NEW, "another file")})
    assert len(out) == 1 and "not registered" in out[0]


def test_locked_file_registered_with_another_blob_fails():
    out = _problems({"c1": A1, "c2": A1}, NEW, {PATH: A1}, {PATH: (OTHER, "an older edit")})
    assert len(out) == 1 and OTHER in out[0] and NEW in out[0]


def test_locked_file_registered_with_exactly_the_blob_at_head_passes():
    assert _problems({"c1": A1, "c2": A1}, NEW, {PATH: A1}, {PATH: (NEW, "the edit")}) == []


def test_arm_commits_that_differ_from_each_other_fail_even_if_head_equals_one_of_them():
    out = _problems({"c1": A1, "c2": A2}, A1, {}, {})
    assert len(out) == 1 and "differ from each other" in out[0]
    out = _problems({"c1": A1, "c2": A2}, NEW, {}, {PATH: (NEW, "the edit")})
    assert len(out) == 1 and "differ from each other" in out[0]  # a registration does not cover a broken arm pair


def test_a_document_table_that_differs_from_the_arm_commits_fails_and_a_missing_row_does_not():
    out = _problems({"c1": A1, "c2": A1}, A1, {PATH: A2}, {})
    assert len(out) == 1 and "criteria document" in out[0]
    assert _problems({"c1": A1, "c2": A1}, A1, {}, {}) == []


def test_each_locked_file_is_checked_on_its_own():
    blobs = {"v2/a.py": (A1, A1), "v2/b.py": (A1, NEW)}  # (arm blob, head blob)
    out = locked_file_problems(list(blobs), ["c1", "c2"], lambda c, rel: blobs[rel][0], lambda rel: blobs[rel][1], {}, {"v2/a.py": (NEW, "x")})
    assert len(out) == 1 and out[0].startswith("v2/b.py")


def test_registry_problems():
    ok = {PATH: (NEW, "the edit, abc1234")}
    assert registry_problems(ok, [PATH]) == [] and registry_problems({}, [PATH]) == []
    assert "not one of the locked files" in registry_problems({"v2/other.py": (NEW, "x")}, [PATH])[0]
    assert "40-character" in registry_problems({PATH: (NEW[:39], "x")}, [PATH])[0]  # a short blob
    assert "40-character" in registry_problems({PATH: (NEW.upper(), "x")}, [PATH])[0]  # git prints lower case
    assert "one non-empty line" in registry_problems({PATH: (NEW, " ")}, [PATH])[0]
    assert "one non-empty line" in registry_problems({PATH: (NEW, "a\nb")}, [PATH])[0]


def test_the_blobs_are_read_with_git_at_head_and_at_the_arm_commits(tmp_path):
    """A throw-away repository: the arm commit holds the file, a later commit changes it; the checkout (HEAD) is read for the first and the arm commit for the second blob."""

    def run(*args):
        return subprocess.run(["git", "-C", str(tmp_path), "-c", "user.name=t", "-c", "user.email=t@example.org", "-c", "commit.gpgsign=false", *args], capture_output=True, text=True, check=True).stdout.strip()

    run("init", "-q")
    f = tmp_path / "v2" / "x.py"
    f.parent.mkdir()
    f.write_text("a = 1\n")
    run("add", "-A")
    run("commit", "-q", "-m", "arm")
    arm = run("rev-parse", "HEAD")
    arm_blob = run("rev-parse", "HEAD:v2/x.py")
    assert locked_file_problems_in_repo(tmp_path, ["v2/x.py"], [arm], {"v2/x.py": arm_blob}, {}) == []
    f.write_text("a = 2\n")
    run("commit", "-q", "-am", "edit after the analysis")
    head_blob = run("rev-parse", "HEAD:v2/x.py")
    assert head_blob != arm_blob
    out = locked_file_problems_in_repo(tmp_path, ["v2/x.py"], [arm], {"v2/x.py": arm_blob}, {})
    assert len(out) == 1 and "not registered" in out[0] and head_blob in out[0] and arm_blob in out[0]
    assert locked_file_problems_in_repo(tmp_path, ["v2/x.py"], [arm], {"v2/x.py": arm_blob}, {"v2/x.py": (head_blob, "the edit")}) == []
    assert "registered as" in locked_file_problems_in_repo(tmp_path, ["v2/x.py"], [arm], {"v2/x.py": arm_blob}, {"v2/x.py": (arm_blob, "the old blob")})[0]


def test_doc_blobs_reads_the_table_rows_with_a_note_after_the_path():
    text = "| 파일 | blob |\n|---|---|\n| `v2/Preprocess/05_likelihood_vectors.py` (이하 05) | `" + A1 + "` |\n| `v2/x.py` | `" + A2 + "` |\n| `v2/short.py` | `abc` |\n"
    assert doc_blobs(text) == {"v2/Preprocess/05_likelihood_vectors.py": A1, "v2/x.py": A2}


# ---- guards of the driver ----------------------------------------------------------------------------------------------------------------------------------------------------
NET_LO = "Inter-|   Receive\n face |bytes\n    lo: 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0\n"
NET_ETH = NET_LO + "  eth0: 5 1 0 0 0 0 0 0 0 0 0 0 0 0 0 0\n"


def test_network_interfaces_are_read_from_proc_net_dev_without_the_loopback():
    assert R.network_interfaces(lambda: NET_LO) == []
    assert R.network_interfaces(lambda: NET_ETH) == ["eth0"]
    assert isinstance(R.network_interfaces(), list)  # the real read path


def test_a_process_with_an_interface_is_refused():
    R.require_isolated_network(lambda: NET_LO)
    with pytest.raises(R.RegenStopped, match="eth0"):
        R.require_isolated_network(lambda: NET_ETH)


def test_a_v2_variable_in_the_environment_is_refused():
    R.require_clean_v2_env({"PATH": "/bin", "HOME": "/root"})
    with pytest.raises(R.RegenStopped, match="V2_X"):
        R.require_clean_v2_env({"PATH": "/bin", "V2_X": "1"})


def make_repo(tmp_path: Path) -> tuple[Path, str]:
    repo = tmp_path / "wt"
    repo.mkdir()
    # commit.gpgsign=false in the throw-away repository's own config: a global/system setting that demands a signature (and a signing program that needs
    # the network) must not decide whether these tests can commit; the repository-local value overrides the global one.
    for cmd in (["init", "-q"], ["config", "user.email", "t@example.org"], ["config", "user.name", "t"], ["config", "commit.gpgsign", "false"]):
        git(repo, *cmd)
    (repo / "a.txt").write_text("a\n")
    git(repo, "add", "a.txt")
    git(repo, "commit", "-q", "-m", "c")
    return repo, git(repo, "rev-parse", "HEAD")


def test_the_checkout_must_be_at_the_arm_commit_and_clean(tmp_path):
    repo, head = make_repo(tmp_path)
    assert R.check_worktree(repo, head) == {"head": head, "clean": True}
    with pytest.raises(R.RegenStopped, match="the arm was run at"):
        R.check_worktree(repo, "0" * 40)
    (repo / "untracked.txt").write_text("x")
    with pytest.raises(R.RegenStopped, match="not clean"):
        R.check_worktree(repo, head)
    (repo / "untracked.txt").unlink()
    (repo / "a.txt").write_text("changed\n")
    with pytest.raises(R.RegenStopped, match="not clean"):
        R.check_worktree(repo, head)


def test_the_output_must_be_outside_the_checkout(tmp_path):
    repo, _ = make_repo(tmp_path)
    R.ensure_outside(tmp_path / "elsewhere", repo)
    for bad in (repo, repo / "v2" / "x"):
        with pytest.raises(R.RegenStopped, match="inside the checkout"):
            R.ensure_outside(bad, repo)


def test_the_shim_folder_holds_the_shim_under_the_real_name_and_its_configuration(tmp_path):
    d = R.prepare_shim(tmp_path / "shim", Path("/real/bench"), tmp_path / "cap")
    assert (d / "evaluate_rule_baseline.py").read_bytes() == (GATES / "posthoc_capture_shim.py").read_bytes()
    assert json.loads((d / "capture_config.json").read_text()) == {"real_bench": "/real/bench", "capture_dir": str(tmp_path / "cap"), "capture_models": ["fusion"]}


# ---- the shim ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
def fake_evaluator(tmp_path: Path):
    """A stand-in for ``evaluate_rule_baseline``: ``load_script`` hands out modules, ``main`` runs stage 5 on a file it makes."""
    ran = []

    def stage5_run(evidence, out, *a, **k):
        Path(out).write_text("benchmark_id,primary_class\nSKY1,STAR\n")
        ran.append(str(out))

    mods = {"05_likelihood_vectors.py": SimpleNamespace(run=stage5_run), "04_build_evidence.py": SimpleNamespace(run=lambda *a, **k: "four")}
    E = SimpleNamespace(load_script=lambda name: mods[name], __file__=str(tmp_path / "fake_real" / "evaluate_rule_baseline.py"))

    def main():
        E.load_script("04_build_evidence.py").run(1, 2)
        E.load_script("05_likelihood_vectors.py").run(tmp_path / "ev.csv", tmp_path / "likelihood.csv")
        return 0

    E.main = main
    return E, mods, ran


def test_the_hook_copies_the_stage5_output_of_the_fusion_run_only(tmp_path):
    E, mods, ran = fake_evaluator(tmp_path)
    cfg = {"capture_dir": str(tmp_path / "cap"), "capture_models": ["fusion"]}
    SHIM.hook(E, cfg, "fusion")
    assert E.main() == 0
    got = tmp_path / "cap" / "likelihood_fusion.csv.gz"
    assert gzip.open(got).read() == b"benchmark_id,primary_class\nSKY1,STAR\n" and len(ran) == 1
    # the gbm run is not captured and its load_script is the original
    E2, _, _ = fake_evaluator(tmp_path)
    original = E2.load_script
    assert SHIM.hook(E2, cfg, "gbm") is original and E2.load_script is original
    E2.main()
    assert not (tmp_path / "cap" / "likelihood_gbm.csv.gz").exists()


def test_the_hook_leaves_the_other_stages_alone(tmp_path):
    E, mods, _ = fake_evaluator(tmp_path)
    SHIM.hook(E, {"capture_dir": str(tmp_path / "cap"), "capture_models": ["fusion"]}, "fusion")
    assert E.load_script("04_build_evidence.py").run(1, 2) == "four"
    assert not (tmp_path / "cap").exists()


def write_real_bench(path: Path) -> Path:
    path.mkdir(parents=True)
    (path / "evaluate_rule_baseline.py").write_text(
        "from pathlib import Path\nimport sys\n_STAGE = {}\n"
        "def load_script(name):\n    return _STAGE[name]\n"
        "def main():\n    import os\n    out = Path(os.environ['TEST_OUT'])\n    load_script('05_likelihood_vectors.py').run('ev', out)\n    return 0\n")
    return path


def test_the_shim_main_forwards_to_the_real_module_and_captures(tmp_path, monkeypatch):
    real = write_real_bench(tmp_path / "real")
    shim_dir = R.prepare_shim(tmp_path / "shim", real, tmp_path / "cap")
    monkeypatch.delitem(sys.modules, "evaluate_rule_baseline", raising=False)
    monkeypatch.setenv("V2_COARSE_MODEL", "fusion")
    monkeypatch.setenv("TEST_OUT", str(tmp_path / "out.csv"))
    monkeypatch.setattr(sys, "path", list(sys.path))
    shim = R.load_module("shim_copy_ok", shim_dir / "evaluate_rule_baseline.py")
    E_stub = SimpleNamespace()
    real_mod = R.load_module("real_stub", real / "evaluate_rule_baseline.py")
    real_mod._STAGE["05_likelihood_vectors.py"] = SimpleNamespace(run=lambda ev, out: Path(out).write_text("x,y\n1,2\n"))
    monkeypatch.setitem(sys.modules, "evaluate_rule_baseline", real_mod)
    real_mod.__file__ = str(real / "evaluate_rule_baseline.py")
    assert shim.main() == 0
    assert gzip.open(tmp_path / "cap" / "likelihood_fusion.csv.gz").read() == b"x,y\n1,2\n"
    del E_stub


def test_the_shim_refuses_to_import_itself(tmp_path, monkeypatch):
    shim_dir = R.prepare_shim(tmp_path / "shim", tmp_path / "shim", tmp_path / "cap")  # real_bench wrongly names the shim folder
    monkeypatch.delitem(sys.modules, "evaluate_rule_baseline", raising=False)
    monkeypatch.setattr(sys, "path", list(sys.path))
    shim = R.load_module("evaluate_rule_baseline", shim_dir / "evaluate_rule_baseline.py")
    try:
        with pytest.raises(RuntimeError, match="real evaluate_rule_baseline"):
            shim.main()
    finally:
        sys.modules.pop("evaluate_rule_baseline", None)


# ---- run_arm with a stand-in for make_our_label -----------------------------------------------------------------------------------------------------------------------
class FakeLabelModule:
    """``make_our_label``: ``main()`` reads ``sys.argv`` as the real one does, writes the label, and runs the shim's hook over a fake evaluator so the capture file exists."""

    def __init__(self, label_text="id,c\nSKY1,STAR\n", rc=0, capture=True):
        self.BENCH = Path("/real/bench")
        self.label_text, self.rc, self.capture = label_text, rc, capture
        self.seen = {}

    def main(self):
        import os

        argv = list(sys.argv)
        self.seen = dict(bench=Path(self.BENCH), argv=argv, wise_fill=os.environ.get("V2_WISE_FILL"))
        out = Path(argv[argv.index("--out") + 1])
        (out / "x").mkdir(parents=True, exist_ok=True)
        (out / "our_label.csv").write_text(self.label_text)
        if self.capture:
            cfg = json.loads((Path(self.BENCH) / "capture_config.json").read_text())
            SHIM.capture(out / "our_label.csv", Path(cfg["capture_dir"]) / R.STAGE5_CAPTURE)
        return self.rc


@pytest.fixture
def arm_env(tmp_path, monkeypatch):
    repo, head = make_repo(tmp_path)
    label = "id,c\nSKY1,STAR\n"
    spec = dict(commit=head, prereg="p" * 40, wise_fill="F1", variant=False, expected=hashlib.sha256(label.encode()).hexdigest(), stored="x")
    monkeypatch.setattr(R, "ARMS", {"T_F1": spec})
    monkeypatch.delenv("V2_WISE_FILL", raising=False)
    return SimpleNamespace(repo=repo, head=head, label=label, spec=spec, out=tmp_path / "out", tmp=tmp_path)


def run_with(arm_env, fake, **kw):
    loaded = {}

    def load(name, path):
        loaded[name] = path
        return fake

    s = R.run_arm("T_F1", arm_env.repo, arm_env.out, arm_env.tmp / "t.csv", arm_env.tmp / "m.csv", load=load, **kw)
    return s, loaded


def test_run_arm_points_the_evaluator_to_the_shim_and_restores_everything(arm_env, monkeypatch):
    fake = FakeLabelModule(arm_env.label)
    argv_before = list(sys.argv)
    summary, loaded = run_with(arm_env, fake)
    seen = fake.seen
    assert seen["bench"].name.startswith("shim_") and seen["bench"].parent == arm_env.out.resolve()
    assert seen["wise_fill"] == "F1"
    a = seen["argv"]
    assert a[a.index("--models") + 1: a.index("--models") + 3] == ["fusion", "gbm"] and a[a.index("--prereg-commit") + 1] == "p" * 40
    assert a[a.index("--catalog-root") + 1].endswith("sdss_sky/catalog_features")
    assert fake.BENCH == Path("/real/bench") and sys.argv == argv_before and "V2_WISE_FILL" not in __import__("os").environ
    assert summary["status"] == "complete" and summary["label_equals_stored"] and summary["captured"]["bytes"] > 0
    assert summary["worktree_before"]["clean"] and summary["worktree_after"]["clean"]
    assert not list(arm_env.out.glob("shim_*"))  # the scratch shim folder is removed
    assert loaded["make_our_label"] == arm_env.repo.resolve() / "v2" / "benchmark" / "lowlat_qso" / "make_our_label.py"


def test_run_arm_a_different_label_hash_is_reported_not_corrected(arm_env):
    summary, _ = run_with(arm_env, FakeLabelModule("id,c\nSKY1,GALAXY\n"))
    assert summary["status"] == "stopped_sha" and summary["label_equals_stored"] is False
    assert summary["got_sha256"] != summary["expected_sha256"]


def test_run_arm_a_failing_make_our_label_stops(arm_env):
    with pytest.raises(R.RegenStopped, match="returned 4"):
        run_with(arm_env, FakeLabelModule(arm_env.label, rc=4))
    assert "V2_WISE_FILL" not in __import__("os").environ


def test_run_arm_a_missing_capture_is_not_complete(arm_env):
    summary, _ = run_with(arm_env, FakeLabelModule(arm_env.label, capture=False))
    assert summary["captured"] is None and summary["status"] == "failed"


def test_run_arm_refuses_an_output_folder_inside_the_checkout_before_loading_anything(arm_env):
    called = []
    with pytest.raises(R.RegenStopped, match="inside the checkout"):
        R.run_arm("T_F1", arm_env.repo, arm_env.repo / "v2" / "out", load=lambda *a: called.append(a))
    assert not called and not (arm_env.repo / "v2").exists()


def test_run_arm_refuses_a_dirty_checkout_before_loading_anything(arm_env):
    (arm_env.repo / "stray.txt").write_text("x")
    called = []
    with pytest.raises(R.RegenStopped, match="not clean"):
        R.run_arm("T_F1", arm_env.repo, arm_env.out, load=lambda *a: called.append(a))
    assert not called


def test_run_arm_restores_the_environment_when_the_run_raises(arm_env):
    class Boom(FakeLabelModule):
        def main(self):
            raise ValueError("boom")

    fake = Boom(arm_env.label)
    with pytest.raises(ValueError):
        run_with(arm_env, fake)
    assert fake.BENCH == Path("/real/bench") and "V2_WISE_FILL" not in __import__("os").environ


def test_the_c13_variant_arm_checks_both_table_folders_and_the_row_table(arm_env, monkeypatch):
    repo, head = arm_env.repo, arm_env.head
    spec = dict(commit=head, prereg="q" * 40, wise_fill=None, variant=True, expected=arm_env.spec["expected"], stored="x")
    monkeypatch.setattr(R, "ARMS", {"C13_T": spec})
    calls = []
    rows_bytes = b"id\nSKY1\n"

    class Tools:
        UPPER_LIMIT_ROWS_SHA256 = hashlib.sha256(rows_bytes).hexdigest()

        @staticmethod
        def check_tables(root, which):
            calls.append(("check", Path(root).name, which))
            return {"which": which}

        @staticmethod
        def run(root, out):
            calls.append(("variant", Path(root).name, Path(out).name))
            (Path(out) / "catalog_features").mkdir(parents=True)
            (Path(out) / "upper_limit_rows.csv").write_bytes(rows_bytes)
            return {"rows_written": 1}

    fake = FakeLabelModule(arm_env.label)

    def load(name, path):
        return fake if name == "make_our_label" else Tools

    monkeypatch.setattr(sys, "path", list(sys.path))
    s = R.run_arm("C13_T", repo, arm_env.out, arm_env.tmp / "t.csv", arm_env.tmp / "m.csv", load=load)
    assert calls == [("check", "catalog_features", 0), ("variant", "catalog_features", "variant"), ("check", "catalog_features", 1)]
    assert Path(fake.seen["argv"][fake.seen["argv"].index("--catalog-root") + 1]) == arm_env.out.resolve() / "variant" / "catalog_features"
    assert fake.seen["wise_fill"] is None and s["status"] == "complete" and s["rows_written"] == 1
    Tools.UPPER_LIMIT_ROWS_SHA256 = "0" * 64
    shutil_out = arm_env.out / "variant"
    import shutil

    shutil.rmtree(shutil_out)
    with pytest.raises(R.RegenStopped, match="upper_limit_rows.csv has SHA-256"):
        R.run_arm("C13_T", repo, arm_env.out, arm_env.tmp / "t.csv", arm_env.tmp / "m.csv", load=load)


def test_the_driver_main_refuses_without_an_isolated_network_or_with_v2_variables(tmp_path, monkeypatch):
    monkeypatch.setattr(R, "network_interfaces", lambda read=None: ["eth0"])
    with pytest.raises(R.RegenStopped, match="eth0"):
        R.main(["--arm", "C10_D", "--worktree", str(tmp_path), "--out", str(tmp_path / "o")])
    monkeypatch.setattr(R, "network_interfaces", lambda read=None: [])
    monkeypatch.setenv("V2_WISE_FILL", "F1")
    with pytest.raises(R.RegenStopped, match="V2_"):
        R.main(["--arm", "C10_D", "--worktree", str(tmp_path), "--out", str(tmp_path / "o")])


# ---- the pair classification -----------------------------------------------------------------------------------------------------------------------------------------------
def factors(**kw):
    base = {k: 1.0 for k in RP.FACTOR_NAMES}
    base["F2_gaia_density"] = float("nan")
    base.update(kw)
    return base


def test_same_treats_two_nan_as_equal_and_nothing_else_as_equal_but_exact():
    assert RP.same(float("nan"), float("nan")) and RP.same(0.1, 0.1) and not RP.same(0.1, 0.1 + 1e-17 * 8) and not RP.same(float("nan"), 1.0)


def test_classify_pair_three_categories():
    f = factors()
    assert D.classify_pair("evidence", "evidence", f, dict(f))["category"] == "ii"  # NaN == NaN
    r = D.classify_pair("evidence", "abstain:conf", f, dict(f))
    assert r["category"] == "iii" and r["branch_pair"] == "evidence->abstain:conf"
    r = D.classify_pair("evidence", "abstain:conf", f, factors(F3_qmag=0.5))
    assert r["category"] == "iii"  # a different branch wins over a different factor
    r = D.classify_pair("evidence", "evidence", f, factors(F3_qmag=0.5, F6_xray=0.1))
    assert r["category"] == "i" and r["differing_factors"] == "F3_qmag+F6_xray" and r["float_noise_only"] is False


def test_classify_pair_reports_float_noise_apart_without_changing_the_category():
    f = factors(F3_qmag=0.3)
    r = D.classify_pair("evidence", "evidence", f, factors(F3_qmag=0.3 * (1 + 4e-16)))
    assert r["category"] == "i" and r["float_noise_only"] is True
    assert D.classify_pair("evidence", "evidence", f, factors(F3_qmag=0.3 * (1 + 1e-3)))["float_noise_only"] is False
    assert D.classify_pair("evidence", "evidence", factors(F3_qmag=float("nan")), factors(F3_qmag=0.3))["float_noise_only"] is False  # NaN vs a number is a difference, not noise


def test_effective_boundary_is_the_ratio_of_likelihood_to_prior_odds():
    P = np.array([[0.4, 0.2, 0.4]])
    Q = np.array([[0.2, 0.3, 0.5]])
    b = RP.effective_boundary(P, Q)
    assert b["b_star"][0] == pytest.approx((0.2 / 0.4) / (0.5 / 0.4)) and b["b_galaxy"][0] == pytest.approx((0.3 / 0.2) / (0.5 / 0.4))


# ---- the cell sets -----------------------------------------------------------------------------------------------------------------------------------------------------------------------
def test_cell_sets_on_a_hand_made_table():
    ids = [f"S{i}" for i in range(8)]
    frame = pd.DataFrame({"benchmark_id": ids, "truth_class": ["QSO"] * 4 + ["STAR", "STAR", "GALAXY", "GALAXY"]})
    masks = {"P": pd.Series([True] * 4 + [False] * 4), "main_cell": pd.Series([True] * 8)}
    argmax = ["QSO", "QSO", "QSO", "QSO", "QSO", "STAR", "QSO", "QSO"]
    d_cls = ["STAR", "QSO", "GALAXY", "QSO", "STAR", "QSO", "GALAXY", "QSO"]
    f_cls = ["QSO", "QSO", "GALAXY", "STAR", "STAR", "QSO", "QSO", "STAR"]
    mk = lambda cls: pd.DataFrame({"fusion_argmax_class": argmax, "fusion_class": cls}, index=ids)  # noqa: E731
    sets, per_arm = D.cell_sets(masks, frame, {"C10_D": mk(d_cls), "C10_F1": mk(f_cls)})
    assert sets["S1"] == ["S0", "S2"] and sets["S1a"] == ["S0"] and sets["S1p"] == ["S2", "S3"]
    assert sets["S2"] == ["S0"] and sets["S6"] == ["S3"] and sets["S5"] == list(D.C13_IDS)
    assert per_arm["S3"] == {"C10_D": ["S4"], "C10_F1": ["S4"]} and per_arm["S4"] == {"C10_D": ["S6"], "C10_F1": ["S7"]}
    assert D.set_union_for_pair("S4", sets, per_arm) == ["S6", "S7"] and D.set_union_for_pair("S1", sets, per_arm) == ["S0", "S2"]
    assert D.sets_of_arm("C13_U", sets, per_arm) == {"S5": list(D.C13_IDS)}
    c10 = D.sets_of_arm("C10_F1", sets, per_arm)
    assert set(c10) == {"S1", "S1a", "S1p", "S2", "S6", "S3", "S4"} and c10["S3"] == ["S4"] and c10["S4"] == ["S7"]


def test_the_known_set_sizes_are_the_ones_of_the_criteria_document():
    text = DOC.read_text()
    for k, n in D.KNOWN_SIZES.items():
        assert ("S1'" if k == "S1p" else k) in text and str(n) in text  # the document writes S1' where the tables say S1p
    assert D.KNOWN_SIZES == {"S1": 67, "S1a": 26, "S1p": 47, "S2": 27, "S6": 2, "S5": 8} and len(D.C13_IDS) == 8


# ---- aggregation ----------------------------------------------------------------------------------------------------------------------------------------------------------------------
def fake_pair_rows():
    rows = []
    for k, (cat, same_label, bp, df_, noise) in enumerate([("iii", False, "evidence->abstain:conf", "", False), ("iii", True, "moving->evidence", "", False), ("i", False, "evidence->evidence", "F3_qmag", False),
                                                          ("i", False, "evidence->evidence", "F3_qmag", True), ("ii", False, "evidence->evidence", "", False), ("ii", True, "evidence->evidence", "", False)]):
        rows.append(dict(set="S1", benchmark_id=f"SKY{k}", pair="C10_D|C10_F1", category=cat, same_label=same_label, branch_pair=bp, differing_factors=df_, float_noise_only=noise,
                         p_qso_over_p_star_x=1.0 + k, p_qso_over_p_galaxy_x=2.0, b_star_x=0.5, b_galaxy_x=0.7, conf_x=0.9, margin_x=0.1, F3_qmag_x=1.0))
    return pd.DataFrame(rows)


def test_aggregate_pairs_counts_category_by_final_label_axis_and_carries_no_id():
    agg = D.aggregate_pairs(fake_pair_rows())
    pc = agg["pair_classes"].set_index(["category", "final_label"])["n"]
    assert pc[("iii", "different")] == 1 and pc[("iii", "same")] == 1 and pc[("i", "different")] == 2 and pc[("ii", "same")] == 1 and pc.sum() == 6
    assert agg["branch_pairs"]["n"].sum() == 2 and agg["differing_factors"]["n"].sum() == 2
    assert set(agg["differing_factors"]["float_noise_only"]) == {False, True}
    for df in agg.values():
        assert "benchmark_id" not in df.columns
    assert all(df.empty for df in D.aggregate_pairs(fake_pair_rows().iloc[0:0]).values())


def test_boundary_table_is_count_min_max_only_of_category_ii():
    t = D.boundary_table(fake_pair_rows())
    assert "benchmark_id" not in t.columns and len(t) == 2  # final label different / same
    assert t["p_qso_over_p_star_x_count"].sum() == 2 and t["p_qso_over_p_star_x_min"].min() == 5.0 and t["p_qso_over_p_star_x_max"].max() == 6.0
    assert not any("quantile" in c or c.endswith(("_median", "_p50")) for c in t.columns)
    assert D.boundary_table(fake_pair_rows().assign(category="iii")).empty


def test_aggregate_single_and_cross_carry_no_id_and_count_replay_mismatches():
    single = pd.DataFrame({"set": "S1", "arm": "C10_D", "benchmark_id": ["a", "b", "c"], "variant": "F3_to_1", "label": ["QSO", "STAR", "QSO"], "status": "x", "branch": "evidence",
                           "actual_label": ["STAR", "STAR", "GALAXY"], "actual_branch": "evidence", "replay_ok": [True, True, False]})
    a = D.aggregate_single(single).iloc[0]
    assert (a["n"], a["n_final_qso"], a["n_label_differs_from_actual"], a["n_replay_not_ok"]) == (3, 2, 2, 1)
    cross = pd.DataFrame({"set": "S1", "direction": "C10_D_P_with_C10_F1_factors", "benchmark_id": ["a", "b", "c"], "label": ["QSO", "STAR", "QSO"], "branch": "evidence",
                          "label_x": ["QSO", "STAR", "STAR"], "label_y": ["STAR", "GALAXY", "QSO"], "replay_ok": [True, True, True]})
    c = D.aggregate_cross(cross).iloc[0]
    # own actual labels: QSO, STAR, STAR -> the replay differs on row c only; the other arm's labels: STAR, GALAXY, QSO -> equal on row c only
    # (comparing the replay with the own labels instead would count rows a and b, so this data tells the two columns apart)
    assert (c["n"], c["n_label_differs_from_own_actual"], c["n_label_equals_other_arm_actual"], c["n_replay_not_ok"]) == (3, 1, 1, 0)
    assert "benchmark_id" not in D.aggregate_single(single).columns and "benchmark_id" not in D.aggregate_cross(cross).columns
    empty = D.aggregate_cross(pd.DataFrame())
    assert empty.empty and list(empty.columns) == D.CROSS_COLUMNS == list(D.aggregate_cross(cross).columns)  # no category (i) pair: header only, the same columns as the filled table


def test_write_csv_puts_the_notice_on_the_first_line_and_the_table_reads_back(tmp_path):
    df = pd.DataFrame({"a": [1, 2], "b": ["x", "y"]})
    D.write_csv(df, tmp_path / "t.csv", D.NOTICE_CF)
    first = (tmp_path / "t.csv").read_text().splitlines()[0]
    assert first.startswith("# ") and "does not say why a label is what it is" in first
    assert pd.read_csv(tmp_path / "t.csv", comment="#").equals(df)
    D.write_csv(df, tmp_path / "u.csv")
    assert pd.read_csv(tmp_path / "u.csv").equals(df)
    assert not any(w in D.NOTICE_CF + D.NOTICE_POSTHOC for w in ("because", "caused", "blocked by", "원인"))


def test_pair_rows_on_two_synthetic_arms():
    def arm(name, label, branch, P, factor_val):
        n = 1
        prep = SimpleNamespace(P=np.array([P]))
        return D.ArmData(name, pd.DataFrame({"benchmark_id": ["SKY1"], "primary_class": [label]}), prep, np.array([[0.2, 0.3, 0.5]]),
                         pd.DataFrame({"branch": [branch], "confidence": [0.9], "margin": [0.1]}), pd.DataFrame([factors(F3_qmag=factor_val)]),
                         pd.DataFrame({"b_star": [0.4], "b_galaxy": [1.2]}), np.ones(n, dtype=bool), None, {})

    X, Y = arm("X", "STAR", "evidence", [0.4, 0.2, 0.4], 0.5), arm("Y", "QSO", "evidence", [0.3, 0.2, 0.5], 1.0)
    r = D.pair_rows(X, Y, ["SKY1"], "S1").iloc[0]
    assert r["category"] == "i" and r["differing_factors"] == "F3_qmag" and r["same_label"] is np.False_ or r["same_label"] is False
    assert r["p_qso_over_p_star_x"] == pytest.approx(1.0) and r["p_qso_over_p_star_y"] == pytest.approx(5 / 3) and r["F3_qmag_x"] == 0.5 and r["F3_qmag_y"] == 1.0
    X.ok[0] = False
    r = D.pair_rows(X, Y, ["SKY1"], "S1").iloc[0]
    assert r["category"] == "replay_mismatch" and bool(r["replay_ok"]) is False


def test_factor_activity_counts_rows_off_one_flags_and_given_values_per_arm():
    def f(**kw):  # the neutral row of the benchmark tables: position 1, no density, flags off, no faint prior
        return factors(**{"F4_wisecut": 0.0, "F6_xray": 0.0, "F9_faint_star": float("nan"), "F9_faint_galaxy": float("nan"), **kw})

    fa = pd.DataFrame([f(F3_qmag=0.5, F4_wisecut=1.0), f(F2_position=0.7, F2_gaia_density=0.3, F6_xray=1.0, F9_faint_star=2.0, F9_faint_galaxy=0.5),
                       f(F3_qmag=float("nan"), F4_wisecut=1.0, F6_xray=1.0), f(F3_qmag=0.25, F6_xray=1.0, F9_faint_star=1.5)])
    fb = pd.DataFrame([f(), f()])
    out = D.factor_activity({"A": SimpleNamespace(factors=fa), "B": SimpleNamespace(factors=fb)}).set_index("arm")
    a, b = out.loc["A"], out.loc["B"]
    assert (a["rows"], a["F2_position_not_1"], a["F2_gaia_density_given"], a["F3_qmag_nan"], a["F3_qmag_below_1"], a["F3_qmag_min"], a["F3_qmag_max"]) == (4, 1, 1, 1, 2, 0.25, 1.0)
    assert (a["F4_flag_rows"], a["F6_flag_rows"], a["F9_faint_star_given"], a["F9_faint_galaxy_given"]) == (2, 3, 2, 1)  # the two flag columns have different counts, so a mix-up shows
    assert (b["rows"], b["F2_position_not_1"], b["F2_gaia_density_given"], b["F3_qmag_nan"], b["F3_qmag_below_1"], b["F4_flag_rows"], b["F6_flag_rows"], b["F9_faint_star_given"], b["F9_faint_galaxy_given"]) == (2, 0, 0, 0, 0, 0, 0, 0, 0)


def test_branch_counts_all_rows_counts_branch_and_class_per_arm_and_lists_the_branches_no_row_took():
    def arm(branches, classes, ok):
        return SimpleNamespace(decided=pd.DataFrame({"branch": branches}), df=pd.DataFrame({"primary_class": classes}), ok=np.array(ok, dtype=bool))

    a = arm(["evidence", "evidence", "evidence", "moving", "abstain:conf"], ["QSO", "QSO", "STAR", "STAR", "UNKNOWN"], [True, True, False, True, True])
    b = arm(["evidence", "no_evidence"], ["GALAXY", "UNKNOWN"], [True, True])
    out = D.branch_counts_all_rows({"A": a, "B": b})
    ra = out[out["arm"] == "A"].set_index(["branch", "final_class"])
    assert int(ra.loc[("evidence", "QSO"), "n"]) == 2 and int(ra.loc[("evidence", "STAR"), "n"]) == 1 and int(ra.loc[("evidence", "STAR"), "n_replay_not_ok"]) == 1
    assert int(ra.loc[("moving", "STAR"), "n"]) == 1 and int(ra.loc[("abstain:conf", "UNKNOWN"), "n"]) == 1
    # arm A took evidence, moving and an abstain branch; it is listed with n = 0 for host, member, nir, bgs, sparse, no_evidence and conflict, and not for abstain
    zero_a = out[(out["arm"] == "A") & (out["n"] == 0)]
    assert set(zero_a["branch"]) == {"host", "member", "nir", "bgs", "sparse", "no_evidence", "conflict"} and set(zero_a["final_class"]) == {""}
    rb = out[out["arm"] == "B"]
    assert int(rb["n"].sum()) == 2 and set(rb[rb["n"] == 0]["branch"]) == {"host", "member", "nir", "bgs", "sparse", "moving", "conflict", "abstain"}
    assert int(out.groupby("arm")["n"].sum()["A"]) == 5 and int(out["n_replay_not_ok"].sum()) == 1


def test_check_arm_folder_refuses_a_label_that_is_not_the_stored_one(tmp_path, monkeypatch):
    label = "id,c\nSKY1,STAR\n"
    (tmp_path / "label").mkdir()
    (tmp_path / "label" / "our_label.csv").write_text(label)
    sha = hashlib.sha256(label.encode()).hexdigest()
    monkeypatch.setitem(R.ARMS, "C10_D", {**R.ARMS["C10_D"], "expected": sha})
    rec = {"label_equals_stored": True, "status": "complete", "commit": "c"}
    (tmp_path / "regen_C10_D.json").write_text(json.dumps(rec))
    assert D.check_arm_folder("C10_D", tmp_path)["equal"] is True
    (tmp_path / "label" / "our_label.csv").write_text(label + "SKY2,QSO\n")  # the file was changed after the regeneration said it was equal
    with pytest.raises(R.RegenStopped, match="not analysed"):
        D.check_arm_folder("C10_D", tmp_path)
    (tmp_path / "label" / "our_label.csv").write_text(label)
    (tmp_path / "regen_C10_D.json").write_text(json.dumps({**rec, "label_equals_stored": False}))
    with pytest.raises(R.RegenStopped):
        D.check_arm_folder("C10_D", tmp_path)


def test_agreement_counts_a_changed_stage5_column(real_slice):
    arm = build_arm(real_slice)
    df = arm.df.copy()
    n = len(df)
    df.loc[3, "primary_confidence"] = float(df.loc[3, "primary_confidence"]) + 1e-9
    other = "QSO" if df.loc[5, "primary_class"] != "QSO" else "STAR"
    df.loc[5, "primary_class"] = other
    a = RP.agreement(arm.prep, arm.Q, arm.decided, df)
    assert a["confidence_equal"] == n - 1 and a["label_equal"] == n - 1 and a["margin_equal"] == n and a["status_equal"] == n
    assert a["decision_replay_exact"] is False and a["rows_with_any_decision_difference"] == 2
    assert not D.row_ok(arm.decided, df)[[3, 5]].any() and D.row_ok(arm.decided, df).sum() == n - 2


def test_prepare_refuses_a_table_made_with_a_switch_the_replay_does_not_carry(real_slice, monkeypatch):
    P5, df = real_slice.P5, real_slice.df
    monkeypatch.setattr(P5.QSO_OPT, "parse", lambda *a, **k: {"some_option": True})
    with pytest.raises(RP.ReplayUnsupported, match="V2_QSO_OPTIONS"):
        RP.prepare(df, P5)
    monkeypatch.undo()
    monkeypatch.setattr(P5, "COARSE_MODEL", "gbm")
    with pytest.raises(RP.ReplayUnsupported):
        RP.prepare(df, P5)


def test_factor_table_is_the_prior_factors_of_the_prepared_rows(real_slice):
    arm = build_arm(real_slice)
    t = RP.factor_table(arm.prep, arm.df)
    assert tuple(t.columns) == RP.FACTOR_NAMES and len(t) == len(arm.df)
    assert (t["F3_qmag"].to_numpy() == arm.prep.qmag).all() and (t["F2_position"].to_numpy() == arm.prep.lat).all()
    assert (t["F4_wisecut"].to_numpy() == arm.prep.wisecut.astype(float)).all() and (t["F6_xray"].to_numpy() == arm.prep.xray.astype(float)).all()
    assert np.array_equal(t["F9_faint_star"].to_numpy(), arm.prep.faint_prior[:, 0], equal_nan=True) and np.array_equal(t["F9_faint_galaxy"].to_numpy(), arm.prep.faint_prior[:, 1], equal_nan=True)
    assert np.array_equal(t["F2_gaia_density"].to_numpy(), arm.df["prior_gaia_density"].to_numpy(float), equal_nan=True)


def test_load_arm_reads_the_captured_table_exactly_and_checks_the_label(real_slice, tmp_path, monkeypatch):
    """``load_arm`` on a folder made of the real slice: the gunzipped table is read with the exact float parser, so the replay equals stage 5 on every row."""
    label = "benchmark_id,c\nSKY1,STAR\n"
    (tmp_path / "label").mkdir()
    (tmp_path / "label" / "our_label.csv").write_text(label)
    (tmp_path / "captured").mkdir()
    SHIM.capture(real_slice.path, tmp_path / "captured" / R.STAGE5_CAPTURE)
    monkeypatch.setitem(R.ARMS, "C10_D", {**R.ARMS["C10_D"], "expected": hashlib.sha256(label.encode()).hexdigest()})
    (tmp_path / "regen_C10_D.json").write_text(json.dumps({"label_equals_stored": True, "status": "complete", "commit": "c"}))
    work = tmp_path / "work"
    work.mkdir()
    arm, sha = D.load_arm("C10_D", tmp_path, real_slice.P5, work)
    assert sha["equal"] and arm.agreement["decision_replay_exact"] is True and arm.ok.all() and arm.name == "C10_D"
    assert len(arm.ids) == len(real_slice.df) and set(arm.labels.columns) == {"c"}


def synthetic_prepared(real_slice, rows):
    """A ``Prepared`` of hand-made rows (one dict of overrides per row) with the real run's parameters: every branch of the decision loop gets a row."""
    base = build_arm(real_slice).prep
    n = len(rows)
    d = dict(used=1, star_conflict=False, conflict=False, in_host=False, moving=False, qso_min=0.5, qfaint=False, ll_i=False, nir=False, nir_p=0.9, bgs=False, member=False, gaia_star=False, wise_gal=False)
    col = lambda k: np.array([r.get(k, d[k]) for r in rows])  # noqa: E731
    return dataclasses.replace(base, n=n, P=np.full((n, 3), 1 / 3), lat=np.ones(n), qmag=np.ones(n), wisecut=np.zeros(n, bool), xray=np.zeros(n, bool), qf=np.ones(n), qveto=np.ones(n),
                               faint_prior=np.full((n, 2), np.nan), used=col("used"), star_conflict=col("star_conflict"), conflict=col("conflict"), in_host=col("in_host"), moving=col("moving"),
                               qso_min=col("qso_min"), qfaint=col("qfaint"), ll_i=col("ll_i"), nir=col("nir"), nir_p=col("nir_p"), bgs=col("bgs"), member=col("member"), gaia_star=col("gaia_star"),
                               wise_gal=col("wise_gal"), item_lists=[[] for _ in rows])


def test_decide_gives_every_branch_of_the_document_its_label_status_and_confidence(real_slice):
    P5 = real_slice.P5
    pr = build_arm(real_slice).prep.params
    hi = pr["conflict_resolved_p"] + (1 - pr["conflict_resolved_p"]) / 2  # above the confidence at which a conflict counts as resolved
    keep = max(pr["min_conf"], pr["bgs_keep_p"]) + 0.005  # a BGS row is "settled" (and keeps the evidence branch) from this confidence on
    star, gal, qso, flat = [0.8, 0.15, 0.05], [(1 - keep) / 2, keep, (1 - keep) / 2], [0.05, 0.05, 0.9], [0.4, 0.35, 0.25]
    cases = [  # (name, overrides, Q, label, status, branch, confidence)
        ("host", dict(in_host=True), star, "UNKNOWN", "WITHIN_LARGE_GALAXY", "host", None),
        ("member", dict(member=True), flat, "STAR", "CLASSIFIED", "member", max(pr["member_p"], 0.4)),
        ("member_moving", dict(member=True, moving=True), flat, "STAR", "CLASSIFIED", "moving", 0.99),
        ("nir_unused", dict(nir=True, used=0), flat, "STAR", "CLASSIFIED", "nir", 0.9),
        ("bgs_unsettled", dict(bgs=True), flat, "GALAXY", "CLASSIFIED", "bgs", max(pr["bgs_p_galaxy"], 0.35)),
        ("bgs_settled", dict(bgs=True), gal, "GALAXY", "CLASSIFIED", "evidence", keep),
        ("sparse_gaia", dict(used=0, gaia_star=True), flat, "STAR", "CLASSIFIED", "sparse", pr["sparse_p_gaia_star"]),
        ("sparse_wise", dict(used=0, wise_gal=True), flat, "GALAXY", "CLASSIFIED", "sparse", pr["sparse_p_wise_galaxy"]),
        ("no_evidence", dict(used=0), flat, "UNKNOWN", "NO_EVIDENCE", "no_evidence", None),
        ("moving", dict(moving=True), qso, "STAR", "CLASSIFIED", "moving", 0.99),
        ("conflict", dict(conflict=True), flat, "UNKNOWN", "CONFLICT", "conflict", None),
        ("conflict_resolved", dict(conflict=True), [(1 - hi) * 0.6, (1 - hi) * 0.4, hi], "QSO", "CLASSIFIED", "evidence", hi),
        ("abstain_conf_with_hold_flag_but_star_top", dict(ll_i=True), flat, "UNKNOWN", "LOW_CONFIDENCE", "abstain:conf", None),
        ("abstain_conf", {}, flat, "UNKNOWN", "LOW_CONFIDENCE", "abstain:conf", None),
        ("abstain_hold", dict(ll_i=True), qso, "UNKNOWN", "LOW_CONFIDENCE", "abstain:hold", None),
        ("abstain_qfaint", dict(qfaint=True), qso, "UNKNOWN", "LOW_CONFIDENCE", "abstain:qfaint", None),
        ("abstain_qmin", dict(qso_min=0.95), qso, "UNKNOWN", "LOW_CONFIDENCE", "abstain:qmin", None),
        ("evidence_star", {}, star, "STAR", "CLASSIFIED", "evidence", 0.8),
        ("evidence_qso", {}, qso, "QSO", "CLASSIFIED", "evidence", 0.9),
    ]
    prep = synthetic_prepared(real_slice, [c[1] for c in cases])
    Q = np.array([c[2] for c in cases], dtype=float)
    res = RP.decide(P5, prep, Q)
    for k, (name, _, _, label, status, branch, conf) in enumerate(cases):
        r = res.iloc[k]
        assert (r["label"], r["status"], r["branch"]) == (label, status, branch), name
        if conf is not None:
            assert r["confidence"] == pytest.approx(conf), name
    # a subset of rows gives the same rows: ``rows`` selects entries of the prepared arrays
    sub = RP.decide(P5, prep, Q[[2, 9]], rows=[2, 9])
    assert list(sub["branch"]) == ["moving", "moving"] and list(sub["label"]) == ["STAR", "STAR"]


def test_decide_marks_a_literature_only_label_without_changing_it(real_slice, monkeypatch):
    P5 = real_slice.P5
    pr = build_arm(real_slice).prep.params
    prep = synthetic_prepared(real_slice, [{}, {}])
    Q = np.array([[0.8, 0.15, 0.05], [0.8, 0.15, 0.05]])
    plain = RP.decide(P5, prep, Q)
    monkeypatch.setattr(P5, "literature_only", lambda item_lists, basis: np.array([True, False]))
    res = RP.decide(P5, prep, Q)
    assert list(res["label"]) == list(plain["label"]) == ["STAR", "STAR"]  # the label is the same; status, basis and branch are marked, confidence and margin are NaN
    assert res.at[0, "branch"] == "evidence+literature" and res.at[0, "status"] == pr["literature_status"] and res.at[0, "basis"] == pr["literature_basis"]
    assert np.isnan(res.at[0, "confidence"]) and np.isnan(res.at[0, "margin"])
    assert res.at[1, "branch"] == "evidence" and res.at[1, "confidence"] == pytest.approx(0.8)


def test_q_of_applies_the_position_prior_to_galaxy_and_qso_and_the_qso_factor_to_qso_only(real_slice):
    P5 = real_slice.P5
    P = np.array([[0.5, 0.3, 0.2]])
    train = [1 / 3, 1 / 3, 1 / 3]
    none = np.full((1, 2), np.nan)
    plain = RP.q_of(P5, train, P, np.array([1.0]), np.array([1.0]), none)
    assert plain[0] == pytest.approx([0.5, 0.3, 0.2])
    pos = RP.q_of(P5, train, P, np.array([0.5]), np.array([1.0]), none)  # position prior 0.5: GALAXY and QSO halved, then normalised
    assert pos[0] == pytest.approx(np.array([0.5, 0.15, 0.1]) / 0.75)
    qso = RP.q_of(P5, train, P, np.array([1.0]), np.array([0.1]), none)  # QSO factor 0.1: QSO only
    assert qso[0] == pytest.approx(np.array([0.5, 0.3, 0.02]) / 0.82)


# ---- the driver's main --------------------------------------------------------------------------------------------------------------------------------------------------------------
@pytest.fixture
def driver(tmp_path, monkeypatch):
    monkeypatch.setattr(R, "network_interfaces", lambda read=None: [])
    monkeypatch.setattr(sys, "dont_write_bytecode", True)
    monkeypatch.delenv("V2_WISE_FILL", raising=False)
    truth = tmp_path / "truth.csv"
    truth.write_text("benchmark_id\nSKY1\n")
    manifest = tmp_path / "manifest.csv"
    manifest.write_text("benchmark_id,split\nSKY1,train\n")
    calls = []

    def fake_run_arm(arm, worktree, out, truth, manifest, **kw):
        calls.append(arm)
        Path(out).mkdir(parents=True, exist_ok=True)  # the real run_arm creates the folder before it runs anything
        return fake_run_arm.summary

    fake_run_arm.summary = dict(arm="C10_F1", commit="c" * 40, prereg="p" * 40, wise_fill="F1", status="complete", expected_sha256="e" * 64, got_sha256="e" * 64, label_equals_stored=True, label_rows=5, wall_s=1.0,
                                captured={"path": "x"})
    monkeypatch.setattr(R, "run_arm", fake_run_arm)
    argv = ["--arm", "C10_F1", "--worktree", str(tmp_path / "wt"), "--out", str(tmp_path / "out"), "--truth", str(truth), "--manifest", str(manifest)]
    return SimpleNamespace(run=fake_run_arm, argv=argv, out=tmp_path / "out", calls=calls)


def test_main_writes_the_summary_and_the_run_info_and_exits_zero(driver, capsys):
    assert R.main(driver.argv) == 0
    rec = json.loads((driver.out / "regen_C10_F1.json").read_text())
    assert rec["label_equals_stored"] is True
    info = json.loads((driver.out / "run_info.json").read_text())
    assert info["env"] == {"V2_WISE_FILL": "F1"} and info["extra"]["label_equals_stored"] is True and "posthoc_regen C10_F1" in info["note"]
    assert driver.calls == ["C10_F1"]


def test_main_exits_three_and_says_so_when_the_label_hash_differs(driver, capsys):
    driver.run.summary = {**driver.run.summary, "label_equals_stored": False, "got_sha256": "f" * 64, "status": "stopped_sha"}
    assert R.main(driver.argv) == R.EXIT_SHA_DIFFERS == 3
    assert "not the stored one" in capsys.readouterr().err
    assert json.loads((driver.out / "regen_C10_F1.json").read_text())["label_equals_stored"] is False


def test_main_exits_two_when_the_run_stops(driver, capsys, monkeypatch):
    def stop(*a, **k):
        raise R.RegenStopped("a condition said stop")

    monkeypatch.setattr(R, "run_arm", stop)
    assert R.main(driver.argv) == 2
    assert "STOPPED: a condition said stop" in capsys.readouterr().err
    assert not (driver.out / "regen_C10_F1.json").exists()


def test_main_exits_one_for_an_incomplete_run_and_demands_python_dash_B(driver, monkeypatch):
    driver.run.summary = {**driver.run.summary, "status": "failed"}
    assert R.main(driver.argv) == 1
    monkeypatch.setattr(sys, "dont_write_bytecode", False)
    with pytest.raises(R.RegenStopped, match="-B"):
        R.main(driver.argv)


# ---- source-level guards ---------------------------------------------------------------------------------------------------------------------------------------------------------------
def tool_files():
    return sorted(GATES.glob("posthoc_*.py"))


def test_the_tools_have_no_way_to_open_a_connection_and_only_the_train_ids_are_accepted():
    banned = {"socket", "requests", "urllib", "urllib3", "http", "astroquery", "pyvo", "httpx", "aiohttp", "ftplib", "smtplib"}
    for f in tool_files():
        tree = ast.parse(f.read_text())
        mods = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                mods |= {a.name.split(".")[0] for a in node.names}
            elif isinstance(node, ast.ImportFrom) and node.module:
                mods.add(node.module.split(".")[0])
        assert not (mods & banned), (f.name, mods & banned)
    # a split is named nowhere except in the train filter and in the guard that refuses ids outside it
    assert 'split"].astype(str).eq("train")' in (GATES / "posthoc_decompose.py").read_text()
    for f in tool_files():  # no string constant of the code (docstrings left out) names the test split
        tree = ast.parse(f.read_text())
        doc_nodes = {id(n.body[0].value) for n in ast.walk(tree) if isinstance(n, (ast.Module, ast.FunctionDef, ast.ClassDef)) and n.body and isinstance(n.body[0], ast.Expr)
                     and isinstance(n.body[0].value, ast.Constant)}
        names = [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in doc_nodes]
        assert "test" not in names, f.name


def test_the_decomposition_refuses_ids_that_are_not_the_train_ids(tmp_path):
    """The check of ``run``: the captured ids must be exactly the ids of the scope table, and those must be train ids (a test row or a missing row stops the run)."""
    text = (GATES / "posthoc_decompose.py").read_text()
    assert "set(arm.ids) != ids_frame or not ids_frame <= train" in text and "RegenStopped" in text


def test_the_tools_do_not_write_into_the_locked_files():
    for f in tool_files():
        tree = ast.parse(f.read_text())
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in {"write_text", "write_bytes", "unlink", "rmtree"}:
                src = ast.get_source_segment(f.read_text(), node) or ""
                assert "Preprocess" not in src and "make_our_label" not in src, (f.name, src[:80])


def test_the_two_tools_with_an_out_argument_write_run_info():
    for name in ("posthoc_regen.py", "posthoc_decompose.py"):
        text = (GATES / name).read_text()
        assert 'add_argument("--out"' in text and "run_info" in text and "write_args" in text


# ---- the replay on a real slice of the train rows ------------------------------------------------------------------------------------------------------------------------
@pytest.fixture(scope="module")
def real_slice():
    """Stages 3-5 of the real pipeline on 300 train rows, in process: the table stage 5 wrote (read back exactly) and the stage-5 module."""
    import os

    if any(k.startswith("V2_") for k in os.environ):
        pytest.skip("V2_* variables in the environment: the replay carries the default switches only")
    bench = V2 / "benchmark"
    sky = bench / "sdss_sky"
    if not (sky / "truth.csv").exists() or not (sky / "catalog_features").exists():
        pytest.skip("the stored benchmark tables are not in this checkout")
    import evaluate_rule_baseline as E  # noqa: E402
    import make_our_label as M  # noqa: E402

    truth = pd.read_csv(sky / "truth.csv", dtype={"benchmark_id": str})
    man = pd.read_csv(sky / "manifest.csv", dtype={"benchmark_id": str})
    sub = M.train_subset(truth, man)
    assert set(man.set_index("benchmark_id").loc[sub["benchmark_id"], "split"].astype(str)) == {"train"}
    sub = sub.sort_values("benchmark_id").iloc[::max(1, len(sub) // 300)].head(300).reset_index(drop=True)
    td = Path(tempfile.mkdtemp(prefix="posthoc_slice_"))
    cats = td / "cats"
    M.cut_catalogs(sky / "catalog_features", set(sub["benchmark_id"]), cats, man)
    E.pre = E.load_script("02_integrate_objects.py")
    raw = E.wide(sub, E.read_catalogs(cats))
    s3, s4, s5 = (E.load_script(n) for n in ("03_extract_features.py", "04_build_evidence.py", "05_likelihood_vectors.py"))
    p0, p3, p4, p5 = td / "o.csv", td / "f.csv", td / "e.csv", td / "l.csv"
    raw.to_csv(p0, index=False)
    s3.run(p0, E.PRE / "classification_rules.csv", p3)
    s4.run(p3, E.PRE / "classification_rules.csv", p4)
    s5.run(p4, p5)
    P5 = RP.load_stage5(E.PRE)
    df = P5.TABLE_IO.read_table(p5, float_precision="round_trip")
    return SimpleNamespace(P5=P5, df=df, path=p5)


def build_arm(real_slice):
    P5, df = real_slice.P5, real_slice.df
    prep = RP.prepare(df, P5)
    Q = RP.full_q(P5, prep)
    decided = RP.decide(P5, prep, Q)
    ok = D.row_ok(decided, df)
    return D.ArmData("slice", df, prep, Q, decided, RP.factor_table(prep, df), RP.effective_boundary(prep.P, Q, prep.classes), ok, None, RP.agreement(prep, Q, decided, df))


def test_the_replay_equals_stage5_on_every_row_of_the_slice(real_slice):
    arm = build_arm(real_slice)
    a = arm.agreement
    n = a["rows"]
    assert n >= 200
    for key in ("label_equal", "status_equal", "basis_equal", "confidence_equal", "margin_equal", "P_STAR_equal", "P_GALAXY_equal", "P_QSO_equal", "Q_STAR_equal", "Q_GALAXY_equal", "Q_QSO_equal",
                "position_equal", "qmag_equal", "qveto_equal__qf_over_qmag", "faint_star_equal", "faint_galaxy_equal"):
        assert a[key] == n, key
    assert a["decision_replay_exact"] is True and a["rows_with_any_decision_difference"] == 0 and arm.ok.all()
    assert a["qveto_max_abs_diff__f4_times_f6"] < 1e-15  # the column is qf / qmag; the product of the two vetoes differs by float noise only


def _default_csv_parser_is_exact() -> bool:
    """Measured, not assumed (the same probe as ``recon_lib.exact_float_kwargs``): does this pandas return, for every decimal text, the double it was written from
    without ``float_precision``?  pandas 3.0.x does not (one ulp off for about a third of random doubles); pandas 3.1 does and deprecates the argument."""
    rng = np.random.default_rng(20261211)
    x = np.concatenate([rng.random(20000) * 10.0 ** rng.integers(-30, 30, 20000), rng.random(20000)])
    got = pd.read_csv(io.StringIO("x\n" + "\n".join(repr(float(v)) for v in x) + "\n"))["x"].to_numpy()
    return bool((got.view(np.int64) == x.view(np.int64)).all())


def test_the_default_pandas_reader_is_not_exact_and_the_round_trip_reader_is(real_slice):
    """Why the captured table is read with ``float_precision="round_trip"``: with the default parser of pandas 3.0.x, P / Q / confidence differ from the replay in the last digit.

    pandas 3.1 parses exactly by default (CI installs the newest pandas below the ``constraints.txt`` bound), so the premise is measured first.  Where the default parser is
    not exact the slice must show the difference (the argument is justified); where it is exact the two readers must agree bit for bit (nothing to justify, nothing lost).
    """
    default = pd.read_csv(real_slice.path, low_memory=False, dtype={c: str for c in ("benchmark_id",) if c in real_slice.df})
    exact = real_slice.df
    cols = [c for c in ("p_star_training_prior", "likelihood_qso", "primary_confidence") if c in exact]
    assert cols
    differ = [bool((default[c].to_numpy(float).view(np.int64) != exact[c].to_numpy(float).view(np.int64)).any()) for c in cols]
    if _default_csv_parser_is_exact():
        assert not any(differ), dict(zip(cols, differ))  # pandas >= 3.1: the default reader is the exact one
    else:
        assert any(differ)  # not guaranteed for every slice, but it is for this one; see the report
    prep = RP.prepare(exact, real_slice.P5)
    assert (prep.P == exact[["p_star_training_prior", "p_galaxy_training_prior", "p_qso_training_prior"]].to_numpy(float)).all()


def test_changing_no_factor_gives_back_the_actual_q_and_labels(real_slice):
    arm = build_arm(real_slice)
    idx = np.arange(len(arm.df))
    Q = D.variant_q(real_slice.P5, arm, idx, "none")
    assert (Q == arm.Q).all()
    d = RP.decide(real_slice.P5, arm.prep, Q, rows=idx)
    assert (d["label"].to_numpy() == arm.df["primary_class"].to_numpy()).all()
    sub = idx[::7]
    d2 = RP.decide(real_slice.P5, arm.prep, D.variant_q(real_slice.P5, arm, sub, "none"), rows=sub)
    assert (d2["label"].to_numpy() == arm.df["primary_class"].iloc[sub].to_numpy()).all() and (d2["branch"].to_numpy() == arm.decided["branch"].iloc[sub].to_numpy()).all()


def synthetic_flags(real_slice):
    """The slice has few or no veto flags and no faint factors; flags and factors are set on fixed rows so that every variant has something to change."""
    arm = build_arm(real_slice)
    n = len(arm.df)
    idx = np.arange(n)
    faint = np.full((n, 2), np.nan)
    faint[idx % 5 == 0] = [0.5, 2.0]
    prep = dataclasses.replace(arm.prep, wisecut=(idx % 7 == 0), xray=(idx % 11 == 0), faint_prior=faint, lat=np.where(idx % 3 == 0, 0.5, 1.0))
    return SimpleNamespace(prep=prep), idx, n


def expected_q(P5, prep, idx, lat=None, qmag=None, wc=None, xr=None, fp=None):
    n = len(idx)
    lat = prep.lat if lat is None else lat
    qmag = prep.qmag if qmag is None else qmag
    wc = prep.wisecut if wc is None else wc
    xr = prep.xray if xr is None else xr
    fp = prep.faint_prior if fp is None else fp
    return RP.q_of(P5, prep.train_prior, prep.P, lat, RP.qf_of(n, qmag, wc, xr, prep.veto), fp, prep.unified)


def test_each_variant_changes_its_own_factor_and_no_other(real_slice):
    P5 = real_slice.P5
    arm, idx, n = synthetic_flags(real_slice)
    prep = arm.prep
    ones, no, nan = np.ones(n), np.zeros(n, dtype=bool), np.full((n, 2), np.nan)
    want = {"none": {}, "F2_to_1": dict(lat=ones), "F3_to_1": dict(qmag=ones), "F4_to_1": dict(wc=no), "F6_to_1": dict(xr=no), "F9_to_1": dict(fp=nan),
            "F2_F3_F4_F6_to_1": dict(lat=ones, qmag=ones, wc=no, xr=no), "all_five_to_1": dict(lat=ones, qmag=ones, wc=no, xr=no, fp=nan)}
    assert set(want) == set(D.CF_VARIANTS)
    got = {v: D.variant_q(P5, arm, idx, v) for v in D.CF_VARIANTS}
    for v, kw in want.items():
        assert (got[v] == expected_q(P5, prep, idx, **kw)).all(), v
    # the variants are told apart by the rows (a mapping that swapped two of them would be caught here)
    assert not (got["F4_to_1"] == got["none"]).all() and not (got["F6_to_1"] == got["none"]).all() and not (got["F9_to_1"] == got["none"]).all() and not (got["F2_to_1"] == got["none"]).all()
    assert not (got["F4_to_1"] == got["F6_to_1"]).all()
    unflagged_wc, flagged_wc = ~prep.wisecut, prep.wisecut
    assert (got["F4_to_1"][unflagged_wc] == got["none"][unflagged_wc]).all() and (got["F4_to_1"][flagged_wc][:, 2] > got["none"][flagged_wc][:, 2]).all()
    assert (got["F6_to_1"][~prep.xray] == got["none"][~prep.xray]).all() and (got["F6_to_1"][prep.xray][:, 2] > got["none"][prep.xray][:, 2]).all()
    no_faint = np.isnan(prep.faint_prior).any(axis=1)
    assert (got["F9_to_1"][no_faint] == got["none"][no_faint]).all() and (got["F9_to_1"][~no_faint][:, 2] == got["none"][~no_faint][:, 2]).all()  # faint_split leaves the QSO mass alone
    assert (got["F2_to_1"][prep.lat == 1.0] == got["none"][prep.lat == 1.0]).all()


def test_nan_faint_factors_are_the_exact_no_faint_prior(real_slice):
    P5 = real_slice.P5
    Q = np.array([[0.5, 0.3, 0.2], [0.1, 0.1, 0.8]])
    assert (P5.CLASS_PRIOR.faint_split(Q, np.full((2, 2), np.nan)) == Q).all()
    split = P5.CLASS_PRIOR.faint_split(Q, np.array([[1.0, 2.0], [np.nan, np.nan]]))
    assert split[:, 2].tolist() == Q[:, 2].tolist() and (split[1] == Q[1]).all() and not (split[0] == Q[0]).all() and split[0].sum() == pytest.approx(1.0)


def test_with_every_factor_at_one_q_is_the_row_normalised_p(real_slice):
    arm = build_arm(real_slice)
    idx = np.arange(len(arm.df))
    Q = D.variant_q(real_slice.P5, arm, idx, "all_five_to_1")
    P = arm.prep.P
    assert np.allclose(Q, P / P.sum(axis=1, keepdims=True), rtol=1e-12, atol=1e-15)
    assert len(set(D.CF_VARIANTS)) == len(D.CF_VARIANTS) and D.CF_VARIANTS[0] == "none"


def test_the_position_prior_is_one_on_every_slice_row(real_slice):
    """Not a property of the code: of the stored benchmark tables (no ra / dec columns), so F2 cannot be the factor that differs between two arms of this benchmark."""
    assert (build_arm(real_slice).prep.lat == 1.0).all()


def test_the_branch_names_are_the_ones_of_the_document(real_slice):
    arm = build_arm(real_slice)
    allowed = {RP.BRANCH_HOST, RP.BRANCH_MEMBER, RP.BRANCH_NIR, RP.BRANCH_BGS, RP.BRANCH_SPARSE, RP.BRANCH_NO_EVIDENCE, RP.BRANCH_MOVING, RP.BRANCH_CONFLICT, RP.BRANCH_EVIDENCE}
    names = set(arm.decided["branch"])
    assert all(b in allowed or b.startswith(RP.BRANCH_ABSTAIN) for b in names)
    text = DOC.read_text()
    for b in allowed:
        assert b in text


# ---- the committed results (results_2026-12-11/) ------------------------------------------------------------------------------------------------------------------------------------
RESULTS = GATES / "results_2026-12-11"
SET_SIZES = {"S1": 67, "S1a": 26, "S1p": 47, "S2": 27, "S6": 2, "S5": 8}
PAIR_UNION = {**SET_SIZES, "S3": 4, "S4": 10}  # S3: the same four ids in both arms; S4: D's 8 and F1's 10 together
C13_EIGHT = {"SKY007116", "SKY008122", "SKY008324", "SKY008437", "SKY008687", "SKY008825", "SKY003332", "SKY004989"}


def result_csv(name: str) -> pd.DataFrame:
    return pd.read_csv(RESULTS / "committed" / name, comment="#", dtype={"benchmark_id": str})


def test_committed_results_every_table_says_it_is_post_hoc_and_only_the_c13_table_has_ids():
    files = sorted((RESULTS / "committed").glob("*.csv"))
    assert {f.name for f in files} == {"boundary_ii.csv", "branch_counts.csv", "branch_counts_all_rows.csv", "branch_pairs.csv", "c13_eight.csv", "counterfactual_cross.csv", "counterfactual_single.csv",
                                       "differing_factors.csv", "factor_activity.csv", "pair_classes.csv", "replay_agreement.csv", "set_sizes.csv"}
    for f in files:
        first = f.read_text().splitlines()[0]
        assert first.startswith("# ") and "Post hoc" in first, f.name
        assert ("benchmark_id" in pd.read_csv(f, comment="#", nrows=0).columns) == (f.name == "c13_eight.csv"), f.name
    for f in ("counterfactual_single.csv", "counterfactual_cross.csv"):
        assert "does not say why a label is what it is" in (RESULTS / "committed" / f).read_text().splitlines()[0]
    assert set(result_csv("c13_eight.csv")["benchmark_id"]) == C13_EIGHT and len(result_csv("c13_eight.csv")) == 16


def test_committed_results_sha_check_and_arm_records_equal_the_constants_of_the_arms():
    sha = {x["arm"]: x for x in json.loads((RESULTS / "committed" / "sha_check.json").read_text())}
    assert set(sha) == set(R.ARMS)
    for name, spec in R.ARMS.items():
        assert sha[name]["equal"] is True and sha[name]["expected"] == sha[name]["got"] == spec["expected"] and sha[name]["commit"] == spec["commit"]
        rec = json.loads((RESULTS / "arms" / f"regen_{name}.json").read_text())
        assert rec["status"] == "complete" and rec["label_equals_stored"] is True and rec["got_sha256"] == spec["expected"] and rec["label_rows"] == 5848
        assert rec["worktree_before"]["clean"] is True and rec["worktree_after"]["clean"] is True and rec["worktree_after"]["head"] == spec["commit"]
        info = json.loads((RESULTS / "arms" / f"run_info_{name}.json").read_text())
        assert info["dirty"] is False and info["status"] == "ok"
    assert json.loads((RESULTS / "run_info_decompose.json").read_text())["dirty"] is False


def test_committed_results_sets_have_the_known_sizes_and_the_tables_add_up_to_them():
    sizes = result_csv("set_sizes.csv")
    assert sizes["equal_to_known"].all() and len(sizes) == 10
    n = {(r["set"], r["arm"] if isinstance(r["arm"], str) else ""): int(r["n"]) for _, r in sizes.iterrows()}
    assert {k: v for k, v in n.items() if k[1] == ""} == {(k, ""): v for k, v in SET_SIZES.items()}
    assert (n[("S3", "C10_D")], n[("S3", "C10_F1")], n[("S4", "C10_D")], n[("S4", "C10_F1")]) == (4, 4, 8, 10)
    for _, r in result_csv("branch_counts.csv").groupby(["set", "arm"], as_index=False)["n"].sum().iterrows():
        assert r["n"] == (n[(r["set"], r["arm"])] if (r["set"], r["arm"]) in n else n[(r["set"], "")]), (r["set"], r["arm"])
    pairs = result_csv("pair_classes.csv").groupby("set")["n"].sum().to_dict()
    assert pairs == PAIR_UNION
    pc = result_csv("pair_classes.csv")
    iii = pc[pc["category"] == "iii"].groupby("set")["n"].sum().to_dict()
    assert result_csv("branch_pairs.csv").groupby("set")["n"].sum().to_dict() == iii  # every (iii) object has one branch-name pair


def test_committed_results_replay_equals_stage5_on_every_row_of_every_arm():
    ag = result_csv("replay_agreement.csv").set_index("arm")
    assert list(ag.index) == list(R.ARMS) and (ag["rows"] == 5848).all()
    equal_cols = [c for c in ag.columns if c.endswith("_equal") or "equal__" in c and "f4_times_f6" not in c]
    assert len(equal_cols) >= 15 and (ag[equal_cols] == 5848).all().all()
    assert ag["decision_replay_exact"].all() and (ag["rows_with_any_decision_difference"] == 0).all()
    assert ((ag["qveto_equal__f4_times_f6"] <= 5848) & (ag["qveto_equal__f4_times_f6"] >= 5848 - 40)).all() and (ag["qveto_max_abs_diff__f4_times_f6"] < 1e-15).all()
    assert (ag["ll_held_true"] == 0).all() and (ag["ll_held_column_nonempty"] == 0).all()


def test_committed_results_the_zero_variant_reproduces_every_label_and_no_replay_row_is_off():
    c = result_csv("counterfactual_single.csv")
    assert (c["n_replay_not_ok"] == 0).all()
    none = c[c["variant"] == "none"]
    assert len(none) > 0 and (none["n_final_qso"] == 0).all() and (none["n_label_differs_from_actual"] == 0).all()
    assert set(c["variant"]) == set(D.CF_VARIANTS)
    cross, pc = result_csv("counterfactual_cross.csv"), result_csv("pair_classes.csv")
    assert list(cross.columns) == D.CROSS_COLUMNS and (len(cross) > 0) == bool((pc["category"] == "i").any())
    assert set(pc["category"]) <= {"i", "ii", "iii"} and result_csv("differing_factors.csv").empty == (not (pc["category"] == "i").any())


def test_committed_results_factor_activity_and_the_arm_tables_are_the_ones_the_report_quotes():
    fa = result_csv("factor_activity.csv").set_index("arm")
    assert list(fa.index) == list(R.ARMS) and (fa["rows"] == 5848).all()
    assert (fa[["F2_position_not_1", "F2_gaia_density_given", "F3_qmag_nan", "F6_flag_rows", "F9_faint_star_given", "F9_faint_galaxy_given"]] == 0).all().all()
    assert (fa["F3_qmag_below_1"] == 5829).all() and (fa["F4_flag_rows"] == 405).all() and (fa["F3_qmag_max"] == 1.0).all()


def test_committed_results_all_rows_branch_table_adds_up_and_names_the_branches_the_data_never_took():
    t = result_csv("branch_counts_all_rows.csv")
    assert list(t.groupby("arm")["n"].sum().index) == list(R.ARMS) and (t.groupby("arm")["n"].sum() == 5848).all() and (t["n_replay_not_ok"] == 0).all()
    for arm, g in t.groupby("arm"):
        never = set(g.loc[g["n"] == 0, "branch"])
        taken = set(g.loc[g["n"] > 0, "branch"])
        assert never == {"host", "member", "nir", "bgs", "sparse"} and taken == {"abstain:conf", "conflict", "evidence", "moving", "no_evidence"}, arm
        assert not any("literature" in b for b in g["branch"]), arm
    # the arm records agree with the sets: C10 D takes the same branch counts as C13 D (the same stored label)
    d10, d13 = t[t["arm"] == "C10_D"].drop(columns="arm").reset_index(drop=True), t[t["arm"] == "C13_D"].drop(columns="arm").reset_index(drop=True)
    assert d10.equals(d13)


# ---- sky_facts/field_stratum_wise.py: the Gaia-less, |b| >= 20, LS PSF stratum split by "has an AllWISE row"

NGP_RA, NGP_DEC = 192.85948, 27.12825
LSN = "DESI Legacy Surveys DR10"


def _stratum_table():
    """Hand-made rows. b = 90 - (angular distance from the north galactic pole); on the pole's meridian that is dec shifted by the distance."""
    def row(cats, dec, ra=NGP_RA, typ="PSF", f1=10.0, f2=10.0, i1=1.0, i2=1.0, w1=np.nan, w2=np.nan):
        return {"catalogs": cats, "ra": ra, "dec": dec, "desi_legacy_surveys_dr10__type": typ, "desi_legacy_surveys_dr10__maskbits": 0,
                "desi_legacy_surveys_dr10__flux_w1": f1, "desi_legacy_surveys_dr10__flux_w2": f2,
                "desi_legacy_surveys_dr10__flux_ivar_w1": i1, "desi_legacy_surveys_dr10__flux_ivar_w2": i2, "allwise__W1mag": w1, "allwise__W2mag": w2}
    rows = [
        row(LSN, 80.0),                                           # 0 stratum, absent, S/N 10: filled, both bands usable
        row(LSN + "|AllWISE", 80.0, w1=18.0),                     # 1 stratum, present (token and a magnitude)
        row(LSN, 80.0, f1=1.0, f2=1.0),                           # 2 stratum, absent, S/N 1 < 5: below the listing threshold
        row(LSN, 80.0, f1=np.nan, f2=np.nan),                     # 3 stratum, absent, no forced photometry
        row(LSN + "|Gaia DR3", 80.0),                             # 4 has Gaia: not in the stratum
        row(LSN, -28.9, ra=266.4),                                # 5 |b| ~ 0: not in the stratum
        row(LSN, 80.0, typ="REX"),                                # 6 not PSF
        row("Pan-STARRS1 DR2 MeanObject", 80.0),                  # 7 PSF and Gaia-less but no LS token: only in the "without LS token" count
        row(LSN, 80.0, w2=17.0),                                  # 8 stratum, present by a magnitude although the tag has no AllWISE
        row(LSN, 80.0, f2=np.nan),                                # 9 stratum, absent, one usable band, S/N 10 in it: filled
        row(LSN + "|AllWISE", 80.0),                              # 10 stratum, present by the tag alone
        row(LSN, NGP_DEC - 70.1),                                 # 11 |b| = 19.9: not in the stratum
        row(LSN, NGP_DEC - 69.9),                                 # 12 |b| = 20.1: in the stratum, absent, filled
        row(LSN, -NGP_DEC, ra=NGP_RA - 180.0),                    # 13 b = -90: |b| counts; stratum, absent, filled
        row(LSN, 80.0, i1=0.0, i2=0.0),                           # 14 stratum, absent, a flux but ivar 0: no usable band
    ]
    return pd.DataFrame(rows)


def test_stratum_wise_counts_on_a_hand_made_table():
    r = SW.stratum_counts(_stratum_table(), "toy")
    assert r["n_rows"] == 15 and r["n_stratum"] == 10 and r["n_stratum_without_ls_token"] == 11
    assert r["n_present"] == 3 and r["n_absent"] == 7 and r["n_present"] + r["n_absent"] == r["n_stratum"]
    assert (r["absent_reason__filled"], r["absent_reason__snr_below_listing_threshold"], r["absent_reason__no_ls_forced_photometry"]) == (4, 1, 2)
    assert r["absent_reason__other"] == 0 and r["absent_reason__no_ls_columns_in_table"] == 0
    assert (r["absent_ls_ok_both"], r["absent_ls_ok_one"], r["absent_ls_ok_none"]) == (4, 1, 2)
    assert list(r) == SW.FIELDS


def test_stratum_wise_reason_without_the_forced_photometry_columns_is_named_apart():
    d = _stratum_table().drop(columns=[c for c in _stratum_table().columns if "flux" in c])
    r = SW.stratum_counts(d, "toy_no_flux")
    assert r["n_stratum"] == 10 and r["n_absent"] == 7 and r["absent_reason__no_ls_columns_in_table"] == 7
    assert r["absent_reason__filled"] == 0 and r["absent_ls_ok_none"] == 7 and r["absent_reason__other"] == 0


def test_stratum_wise_a_table_without_the_ls_type_column_has_an_empty_stratum():
    d = _stratum_table().drop(columns=["desi_legacy_surveys_dr10__type"])
    r = SW.stratum_counts(d, "toy_no_type")
    assert r["n_stratum"] == 0 and r["n_present"] == 0 and r["n_absent"] == 0 and r["n_stratum_without_ls_token"] == 0


def test_stratum_wise_reads_no_classification_column_and_the_bytes_reader_ignores_extra_columns():
    assert all(not c.startswith(("classified", "label", "prob", "p_", "fused")) for c in SW.COLUMNS)
    d = _stratum_table()
    d["classified_label"] = "QSO"
    d["classified_confidence"] = 0.9
    raw = gzip.compress(d.to_csv(index=False).encode())
    a, b = SW.stratum_counts_from_bytes(raw, "toy"), SW.stratum_counts(_stratum_table(), "toy")
    assert a == b


def test_stratum_wise_total_of_the_committed_table_is_the_stratum_of_the_facts_table():
    facts = pd.read_csv(GATES / "sky_facts" / "per_field_facts.csv")
    path = GATES / "sky_facts" / "per_field_stratum_wise.csv"
    if not path.exists():
        pytest.skip("the stratum table is not committed yet")
    t = pd.read_csv(path)
    assert list(t.columns) == SW.FIELDS and sorted(t["field"]) == sorted(facts["field"])
    m = facts.set_index("field")["n_gaialess_tok_highb_ls_PSF"]
    assert (t.set_index("field")["n_stratum"] == m.reindex(t["field"]).to_numpy()).all()
    assert (t["n_present"] + t["n_absent"] == t["n_stratum"]).all()
    reasons = t[[c for c in t.columns if c.startswith("absent_reason__")]].sum(axis=1)
    assert (reasons == t["n_absent"]).all()
    assert (t[["absent_ls_ok_both", "absent_ls_ok_one", "absent_ls_ok_none"]].sum(axis=1) == t["n_absent"]).all()


# ---- replay_facts/field_files_scan.py: which stored file of a field has which Stage-5 prior columns

FULL_2_52 = ["object_id", "ra", "dec", "evidence_json", "p_star", "p_galaxy", "p_qso", "p_star_training_prior", "p_galaxy_training_prior", "p_qso_training_prior",
             "prior_gaia_density", "prior_position", "prior_layer", "field_prior_star", "likelihood_star"]


def test_scan_columns_counts_the_prior_groups_and_not_look_alikes():
    r = FFS.scan_columns(FULL_2_52, 7, "objects_blind", "f")
    assert (r["has_prior_any"], r["n_prior_cols"], r["has_p_class"], r["has_p_training_prior"], r["has_prior_layer"]) == (1, 3, 1, 1, 1)
    assert r["n_rows"] == 7 and r["n_cols"] == len(FULL_2_52) and r["field"] == "f" and r["kind"] == "objects_blind" and r["present"] == 1
    assert r["n_p_prob_fused_cols"] == 9  # p_* x3, p_*_training_prior x3, prior_* x3; not field_prior_star, likelihood_star
    assert r["has_col__ra"] == 1 and r["has_col__evidence_json"] == 1 and r["has_col__ls_r_mag"] == 0 and r["options"] == ""
    # the look-alikes alone do not count: field_prior_* is not prior_*, p_*_training_prior is not prior_*, likelihood_* is not p_*
    r = FFS.scan_columns(["object_id", "field_prior_star", "likelihood_star", "p_star_training_prior"], 1, "objects", "g")
    assert (r["has_prior_any"], r["n_prior_cols"], r["has_p_class"], r["has_p_training_prior"], r["has_prior_layer"]) == (0, 0, 0, 0, 0)
    # one class missing: the group is incomplete
    r = FFS.scan_columns(["p_star", "p_galaxy", "p_star_training_prior", "p_galaxy_training_prior", "p_qso_training_prior"], 1, "objects", "g")
    assert (r["has_p_class"], r["has_p_training_prior"]) == (0, 1)
    r = FFS.scan_columns(["p_star", "p_galaxy", "p_qso", "p_star_training_prior", "p_galaxy_training_prior"], 1, "objects", "g")
    assert (r["has_p_class"], r["has_p_training_prior"]) == (1, 0)


def test_scan_columns_reads_the_option_names_of_the_replay_file_only():
    cols = ["object_id", "ra", "dec", "r", "base_class", "base_conf", "c1a_class", "c1a_conf", "c1a+c3b_class", "c1a+c3b_conf"]
    assert FFS.option_names(cols) == ["base", "c1a", "c1a+c3b"]
    assert FFS.scan_columns(cols, 3, "qso_options_blind", "f")["options"] == "base|c1a|c1a+c3b"
    assert FFS.scan_columns(cols, 3, "objects", "f")["options"] == ""


def test_scan_bytes_counts_rows_with_embedded_commas_and_header_only_files():
    d = pd.DataFrame({"object_id": ["a", "b", "c"], "evidence_json": ['[{"a": 1, "b": 2}]', "[]", '[{"x": "y,z"}]'], "prior_position": [1.0, 0.5, np.nan]})
    r = FFS.scan_bytes(gzip.compress(d.to_csv(index=False).encode()), "objects_evidence", "f")
    assert (r["n_rows"], r["n_cols"], r["has_prior_any"], r["has_col__evidence_json"]) == (3, 3, 1, 1)
    r = FFS.scan_bytes(gzip.compress(d.iloc[:0].to_csv(index=False).encode()), "objects_evidence", "f")
    assert (r["n_rows"], r["n_cols"]) == (0, 3)


def test_header_columns_reads_the_names_in_file_order_also_without_rows():
    d = pd.DataFrame({"z_col": ["a,b"], "a_col": [1], "m": [2.0]})
    assert FFS.header_columns(gzip.compress(d.to_csv(index=False).encode())) == ["z_col", "a_col", "m"]
    assert FFS.header_columns(gzip.compress(d.iloc[:0].to_csv(index=False).encode())) == ["z_col", "a_col", "m"]


def test_column_inventory_counts_fields_per_column_and_sorts_by_count_then_name():
    headers = {("a", "objects_blind"): ["object_id", "ra", "zz"], ("b", "objects_blind"): ["object_id", "ra", "dec"],
               ("c", "objects_blind"): ["object_id", "dec", "dec"],  # a repeated name inside one file counts once
               ("a", "objects_evidence"): ["object_id", "evidence_json"]}
    t = FFS.column_inventory(headers)
    b = t[t["kind"] == "objects_blind"]
    assert list(zip(b["column"], b["n_fields_with_column"])) == [("object_id", 3), ("dec", 2), ("ra", 2), ("zz", 1)]
    assert set(b["n_fields_with_file"]) == {3}
    e = t[t["kind"] == "objects_evidence"]
    assert list(e["column"]) == ["evidence_json", "object_id"] and set(e["n_fields_with_file"]) == {1}  # equal counts: by name
    assert list(t["kind"].drop_duplicates()) == ["objects_blind", "objects_evidence"]  # KINDS order, a kind without files has no rows
    assert list(t.columns) == ["kind", "column", "n_fields_with_column", "n_fields_with_file"] and len(FFS.column_inventory({})) == 0


def test_absent_row_has_the_columns_of_a_present_row():
    present = FFS.scan_columns(FULL_2_52, 2, "objects", "f")
    absent = FFS.absent_row("objects", "f")
    assert set(present) == set(absent) and absent["present"] == 0 and absent["n_rows"] == 0 and absent["has_prior_any"] == 0


def _scan_table():
    rows = [FFS.scan_columns(FULL_2_52, 10, "objects_blind", "a"), FFS.scan_columns(["object_id", "ra", "dec"], 20, "objects_blind", "b"),
            FFS.scan_columns(["object_id", "prior_position", "p_star_training_prior", "p_galaxy_training_prior", "p_qso_training_prior"], 5, "objects_blind", "c"),
            FFS.absent_row("objects_evidence", "a"), FFS.scan_columns(["object_id", "evidence_json"], 4, "objects_evidence", "b")]
    return pd.DataFrame(rows)


def _scan_table_with_d():
    """The table above plus field d: prior_* without p_*_training_prior (the two groups disagree)."""
    return pd.concat([_scan_table(), pd.DataFrame([FFS.scan_columns(["object_id", "prior_position"], 1, "objects_blind", "d")])], ignore_index=True)


def test_summarize_counts_fields_rows_and_groups_per_kind():
    e_row = pd.DataFrame([FFS.scan_columns(["object_id", "prior_position", "p_star", "p_galaxy", "p_qso"], 2, "objects_blind", "e")])  # prior_* and p_*, no training prior
    s = FFS.summarize(pd.concat([_scan_table_with_d(), e_row], ignore_index=True)).set_index("kind")
    b = s.loc["objects_blind"]
    assert (b["n_fields_with_file"], b["n_rows_total"], b["n_fields_prior_any"], b["n_fields_p_class"], b["n_fields_p_training_prior"], b["n_fields_prior_layer"]) == (5, 38, 4, 2, 2, 1)
    assert (b["n_fields_all_three_groups"], b["n_fields_no_prior_no_training"], b["n_fields_has_evidence_json"], b["n_fields_has_ra"]) == (1, 1, 1, 2)
    e = s.loc["objects_evidence"]
    assert (e["n_fields_with_file"], e["n_rows_total"], e["n_fields_no_prior_no_training"], e["n_fields_has_evidence_json"]) == (1, 4, 1, 1)
    assert list(s.index) == list(FFS.KINDS) and s.loc["objects", "n_fields_with_file"] == 0


def test_by_commit_date_splits_by_flag_and_reports_missing_dates():
    dates = pd.DataFrame({"field": ["a", "b", "c"], "kind": ["objects_blind"] * 3,
                          "last_commit_utc": ["2026-11-20T01:00:00Z", "2026-10-26T23:00:00Z", "2026-11-25T05:00:00Z"]})  # field d has no date row
    t = FFS.by_commit_date(_scan_table_with_d(), dates)
    row = lambda flag, v: t[(t["kind"] == "objects_blind") & (t["flag"] == flag) & (t["value"] == v)].iloc[0]
    one, zero = row("has_prior_any", 1), row("has_prior_any", 0)
    assert (one["n_fields"], one["n_without_date"], one["date_min"], one["date_max"]) == (3, 1, "2026-11-20", "2026-11-25")
    assert (zero["n_fields"], zero["n_without_date"], zero["date_min"], zero["date_max"]) == (1, 0, "2026-10-26", "2026-10-26")
    assert len(t) == len(FFS.KINDS) * 3 * 2


@pytest.mark.parametrize("sub", ["independent_fields", "independent_fields_b"])
def test_replay_facts_committed_tables_agree_with_each_other(sub):
    d = GATES / "replay_facts" / sub
    if not (d / "per_field_files.csv").exists():
        pytest.skip("the replay-facts tables are not committed yet")
    table = pd.read_csv(d / "per_field_files.csv")
    dates = pd.read_csv(d / "per_field_file_commit_dates.csv")
    # the summary and the date split are functions of the per-field table (and the dates): recompute them
    pd.testing.assert_frame_equal(pd.read_csv(d / "file_summary.csv"), FFS.summarize(table), check_dtype=False)
    pd.testing.assert_frame_equal(pd.read_csv(d / "flags_by_commit_date.csv").fillna(""), FFS.by_commit_date(table, dates).fillna(""), check_dtype=False)
    # the column inventory was counted from the headers, the per-field table from the column lists: the two must agree
    inv = pd.read_csv(d / "columns_by_kind.csv")
    files = pd.read_csv(d / "field_dir_files.csv").set_index("file_name")["n_fields"]
    for kind in FFS.KINDS:
        t = table[(table["kind"] == kind) & (table["present"] == 1)]
        i = inv[inv["kind"] == kind]
        assert i["n_fields_with_column"].sum() == t["n_cols"].sum() and set(i["n_fields_with_file"]) == {len(t)}
        assert (i[i["column"] == "object_id"]["n_fields_with_column"] == len(t)).all()
        assert files[f"{kind}.csv.gz"] == len(t)  # the folder listing and the files that were read
    src = json.loads((d / "source.json").read_text())
    assert src["same"] is True and src["field_set"] == sub and src["n_fields"] == table["field"].nunique() == 200
    assert len(dates) == int(table["present"].sum()) and dates["last_commit_utc"].str.match(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$").all()
