"""benchmark/e7b_code_identity.py: exit status 0 only when the code paths are exactly those of C*; anything else fails (a workflow step must stop, not be read)."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

V2 = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(V2 / "benchmark"))
import e7b_code_identity as CI  # noqa: E402

FILES = {
    "v2/pipeline.py": "print(1)\n",
    "v2/top.py": "A = 1\n",
    "v2/Preprocess/a.py": "x = 1\n",
    "v2/Preprocess/tests/test_a.py": "def test_a(): pass\n",
    "v2/Classifier/b.py": "y = 1\n",
    "v2/Classifier/models.json": "{}\n",
    "v2/Get_data/c.py": "z = 1\n",
    "v2/reference_objects/r.csv": "a,b\n1,2\n",
    "v2/rawdata/x.csv": "a\n1\n",
    "v2/constraints.txt": "numpy==1.0\n",
    "pyproject.toml": "[project]\nname='x'\n",
    "v2/benchmark/tool.py": "t = 1\n",
    "v2/CHANGELOG.md": "# c\n",
    "v2/VERSION": "1.0\n",
    "README.md": "r\n",
}


def sh(root, *args):
    return subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture()
def repo(tmp_path):
    root = tmp_path / "repo"
    for rel, text in FILES.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
    sh(root.parent, "init", "-q", str(root))
    sh(root, "config", "user.email", "t@example.org")
    sh(root, "config", "user.name", "t")
    sh(root, "add", "-A")
    sh(root, "commit", "-q", "-m", "c*")
    return root, sh(root, "rev-parse", "HEAD")


def commit_change(root, rel, text="changed\n", mode="w"):
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, mode) as fh:
        fh.write(text)
    sh(root, "add", "-A")
    sh(root, "commit", "-q", "-m", f"change {rel}")


def verdict(root, cstar):
    r = CI.check_identity(root, cstar)
    return r, not r["diff"] and not r["status"] and r["ancestor"]


def test_the_same_commit_is_identical(repo):
    root, c = repo
    r, ok = verdict(root, c)
    assert ok and r["head"] == c


@pytest.mark.parametrize("rel", ["v2/Preprocess/tests/test_a.py", "v2/Preprocess/tests/test_new.py", "v2/benchmark/tool.py", "v2/benchmark/new_tool.py", "v2/CHANGELOG.md", "v2/VERSION", "README.md", "v2/Get_data/__pycache__/c.pyc", "v2/Classifier/tests/test_b.py"])
def test_changes_outside_the_code_do_not_count(repo, rel):
    root, c = repo
    commit_change(root, rel)
    _, ok = verdict(root, c)
    assert ok, rel


@pytest.mark.parametrize("rel", ["v2/pipeline.py", "v2/top.py", "v2/new_top.py", "v2/Preprocess/a.py", "v2/Preprocess/new_stage.py", "v2/Classifier/b.py", "v2/Classifier/models.json", "v2/Get_data/c.py",
                                 "v2/reference_objects/r.csv", "v2/rawdata/x.csv", "v2/constraints.txt", "pyproject.toml"])
def test_a_commit_after_cstar_in_the_code_fails(repo, rel):
    root, c = repo
    commit_change(root, rel, "more\n", mode="a")
    r, ok = verdict(root, c)
    assert not ok and r["diff"] == [rel]


@pytest.mark.parametrize("rel", ["v2/Preprocess/a.py", "v2/Get_data/c.py", "pyproject.toml", "v2/top.py"])
def test_an_uncommitted_change_fails(repo, rel):
    root, c = repo
    with open(root / rel, "a") as fh:
        fh.write("# edit\n")
    r, ok = verdict(root, c)
    assert not ok and r["diff"] == [] and any(rel in s for s in r["status"])


def test_an_untracked_file_in_the_code_fails_but_pycache_does_not(repo):
    root, c = repo
    (root / "v2/Get_data/__pycache__").mkdir(parents=True)
    (root / "v2/Get_data/__pycache__/c.cpython-311.pyc").write_text("x")
    assert verdict(root, c)[1]
    (root / "v2/Classifier/stray.py").write_text("x = 1\n")
    r, ok = verdict(root, c)
    assert not ok and any("stray.py" in s for s in r["status"])


def test_a_change_that_was_reverted_is_identical_again(repo):
    root, c = repo
    commit_change(root, "v2/Preprocess/a.py", "more\n", mode="a")
    assert not verdict(root, c)[1]
    sh(root, "revert", "--no-edit", "HEAD")
    r, ok = verdict(root, c)
    assert ok and r["head"] != c  # a different commit with the same code is the same code


def test_cstar_must_be_an_ancestor_a_full_id_and_a_commit(repo, tmp_path):
    root, c = repo
    sh(root, "checkout", "-q", "-b", "other")
    commit_change(root, "README.md", "x\n", mode="a")
    other = sh(root, "rev-parse", "HEAD")
    sh(root, "checkout", "-q", "-")
    r = CI.check_identity(root, other)
    assert not r["ancestor"]  # same code paths, but not a commit this history contains
    with pytest.raises(ValueError, match="40-hex"):
        CI.check_identity(root, c[:10])
    with pytest.raises(ValueError, match="not a commit"):
        CI.check_identity(root, "0" * 40)


def test_the_pathspec_names_the_dependency_files_and_leaves_out_tests():
    assert "v2/constraints.txt" in CI.PATHSPEC and "pyproject.toml" in CI.PATHSPEC and ":(exclude)**/tests/**" in CI.PATHSPEC and ":(glob)v2/*.py" in CI.PATHSPEC


def test_freeze_hash_is_the_sha256_of_the_text():
    import hashlib

    assert CI.freeze_sha256("a==1\nb==2\n") == hashlib.sha256(b"a==1\nb==2\n").hexdigest()
    assert CI.freeze_sha256("a==1\n") != CI.freeze_sha256("a==2\n")


def test_compare_effective_names_every_difference():
    got = {"C1B": True, "HTTP_CAP": 105, "LS_BANDS": [], "GAIA_RELEASE": "DR3"}
    assert CI.compare_effective(got, {"C1B": True, "GAIA_RELEASE": "DR3"}) == []  # only the named keys are compared
    assert CI.compare_effective(got, {"effective": {"C1B": False, "LS_BANDS": ["prior_zr"], "NOPE": 1}}) == [
        "C1B: read True, expected False", "LS_BANDS: read [], expected ['prior_zr']", "NOPE: read '<absent>', expected 1"]


def run_cli(args, env_extra=None):
    env = {k: v for k, v in os.environ.items() if not k.startswith("V2_")}
    env.update(env_extra or {})
    return subprocess.run([sys.executable, str(V2 / "benchmark" / "e7b_code_identity.py"), *args], capture_output=True, text=True, env=env)


def test_the_command_line_exit_status_and_record(repo, tmp_path):
    root, c = repo
    out = tmp_path / "ci.json"
    exp = tmp_path / "exp.json"
    exp.write_text(json.dumps({"effective": {"C1B": True, "HTTP_CAP": None, "GAIA_RELEASE": "DR3"}}))
    r = run_cli(["--repo", str(root), "--cstar", c, "--out-json", str(out), "--expect-effective", str(exp)])
    rec = json.loads(out.read_text())
    assert r.returncode == 0 and rec["identical"] is True and rec["problems"] == [] and len(rec["pip_freeze_sha256"]) == 64 and rec["python"] == sys.version.split()[0]
    assert rec["effective"]["C1B"] is True and rec["v2_env"] == {} and rec["head"] == c
    # a switch of another arm in the environment: the values read differ from the ones expected -> fail, and the record says why
    r = run_cli(["--repo", str(root), "--cstar", c, "--out-json", str(out), "--expect-effective", str(exp)], {"V2_C1B": "off"})
    rec = json.loads(out.read_text())
    assert r.returncode == 1 and rec["identical"] is False and "FAIL: effective C1B: read False, expected True" in r.stderr and rec["v2_env"] == {"V2_C1B": "off"}
    # changed code
    commit_change(root, "v2/Preprocess/a.py", "more\n", mode="a")
    r = run_cli(["--repo", str(root), "--cstar", c])
    assert r.returncode == 1 and "changed since C*: v2/Preprocess/a.py" in r.stderr
    # not a commit / not a full id: status 2, nothing read as passing
    assert run_cli(["--repo", str(root), "--cstar", "abc"]).returncode == 2
    assert run_cli(["--repo", str(root), "--cstar", "1" * 40]).returncode == 2


def test_the_command_line_fails_on_every_kind_of_difference_not_only_a_later_commit(repo, tmp_path):
    """The workflow step is the exit status: an edit that was never committed, a stray file, and a C* that is not in this history (same code, other branch) each fail on their own."""
    root, c = repo
    out = tmp_path / "ci.json"
    # (1) a tracked file edited and not committed: `git diff C* HEAD` compares commits and is empty, only `git status` sees it
    with open(root / "v2/Preprocess/a.py", "a") as fh:
        fh.write("# edit\n")
    r = run_cli(["--repo", str(root), "--cstar", c, "--out-json", str(out)])
    rec = json.loads(out.read_text())
    assert r.returncode == 1 and rec["diff"] == [] and "FAIL: not committed / untracked:" in r.stderr and "v2/Preprocess/a.py" in r.stderr and rec["identical"] is False
    sh(root, "checkout", "--", "v2/Preprocess/a.py")
    assert run_cli(["--repo", str(root), "--cstar", c]).returncode == 0
    # (2) a stray file in a code directory
    (root / "v2/Classifier/stray.py").write_text("x = 1\n")
    r = run_cli(["--repo", str(root), "--cstar", c])
    assert r.returncode == 1 and "FAIL: not committed / untracked:" in r.stderr and "stray.py" in r.stderr
    (root / "v2/Classifier/stray.py").unlink()
    # (3) C* on another branch: the code paths are equal, the commit is not an ancestor of HEAD
    sh(root, "checkout", "-q", "-b", "other")
    commit_change(root, "README.md", "x\n", mode="a")
    other = sh(root, "rev-parse", "HEAD")
    sh(root, "checkout", "-q", "-")
    assert CI.check_identity(root, other)["diff"] == [] and CI.check_identity(root, other)["status"] == []
    r = run_cli(["--repo", str(root), "--cstar", other])
    assert r.returncode == 1 and f"FAIL: C* {other} is not an ancestor of HEAD" in r.stderr
