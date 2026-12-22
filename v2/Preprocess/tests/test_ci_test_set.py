"""CI runs the tests the way CLAUDE.md says (2.62.4, task 타).

CLAUDE.md names the local command ``cd v2 && python -m pytest -q Preprocess/tests Classifier/tests app/tests``.  CI used to run Preprocess/tests (test-preprocess.yml) and
Classifier/tests (v2_scientific_cross_validation.yml) and never app/tests, so the 17 integration tests of the app -- "the only integration test that catches an association
regression" -- ran on a developer's machine only.  These tests keep three things the same set: the command in CLAUDE.md, the command of ``.github/workflows/unit-tests.yml`` and the
folders named ``tests`` under v2.

2.69.0: ``unit-tests.yml`` runs the command as two jobs at once (matrix ``shard: [0, 1]``; one job was cancelled by its 30 min limit on the pull request).  The Preprocess folder is split by
``.github/scripts/shard_tests.py``, shard 0 also runs the other two folders, and each shard checks its own junit file with its own ``--require``.  The set is then the union over the shards
(``_shards()``): every folder of the CLAUDE.md command in some shard, the folders that are not split (Classifier, app) in exactly one, and the ``--require`` of a shard equal to the folders
that shard runs -- a shard without a ``--require`` would pass ``assert_no_skips.py`` having checked nothing.
"""

import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest
import yaml

REPO = Path(__file__).resolve().parents[3]
V2 = REPO / "v2"
WORKFLOW = REPO / ".github" / "workflows" / "unit-tests.yml"
SCRIPT = REPO / ".github" / "scripts" / "assert_no_skips.py"


def _claude_md_folders() -> set[str]:
    m = re.search(r"`cd v2 && python -m pytest -q ([^`]+)`", (REPO / "CLAUDE.md").read_text(encoding="utf-8"))
    assert m, "CLAUDE.md no longer names the local test command (cd v2 && python -m pytest -q ...)"
    return {t for t in m.group(1).split() if not t.startswith("-")}


def _workflow_folders(path: Path) -> set[str]:
    """Folders a workflow runs, relative to v2 (``working-directory: v2`` or a ``v2/`` prefix): the ``pytest`` command, the folder the shard script splits
    (``shard_tests.py --shard K --of N <folder>``) and the ``other_folders`` the matrix adds to a shard."""
    text = path.read_text(encoding="utf-8")
    out = set()
    for line in text.splitlines():
        s = line.strip().removeprefix("run: ")
        if s.startswith("#") or "pip install" in s:
            continue
        if ("pytest" in s and "tests" in s) or "shard_tests.py" in s or s.startswith("other_folders:"):
            for t in s.split():
                t = t.strip("()\"'")
                if t.endswith("tests") and not t.startswith("-"):
                    out.add(t.removeprefix("v2/"))
    return out


def _job() -> dict:
    return yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))["jobs"]["tests"]


def _steps() -> list[dict]:
    return _job()["steps"]


def _tests_step() -> dict:
    hits = [s for s in _steps() if str(s.get("name", "")).startswith("Tests (the command of CLAUDE.md)")]
    assert len(hits) == 1, f"{len(hits)} steps start with 'Tests (the command of CLAUDE.md)'"
    return hits[0]


def _shards() -> dict[int, dict]:
    """Per shard of the matrix: the folders it runs (the one the shard script splits + its ``other_folders``) and the dotted folders it must report (``require``)."""
    matrix = _job()["strategy"]["matrix"]
    run = _tests_step()["run"]
    split = re.findall(r"shard_tests\.py --shard \$\{\{ matrix\.shard \}\} --of \d+ (\S+?)\)", run)
    assert len(split) == 1, f"the tests step must split one folder with shard_tests.py, found {split}"
    out = {}
    for entry in matrix["include"]:
        assert entry["shard"] not in out, f"two include entries for shard {entry['shard']}"
        other = str(entry["other_folders"]).split()
        folders = {split[0]} | set(other)
        out[entry["shard"]] = {"folders": folders, "other": other, "split": split[0], "require": set(str(entry["require"]).split())}
    return out


def test_ci_runs_the_folders_claude_md_names():
    assert _workflow_folders(WORKFLOW) == _claude_md_folders() == {"Preprocess/tests", "Classifier/tests", "app/tests"}


def test_the_shards_together_run_the_folders_claude_md_names():
    """The union over the shards is the CLAUDE.md set, the split folder is in every shard, and a folder that is not split runs in exactly one shard (twice would double the cost, never would drop it)."""
    shards = _shards()
    matrix_shards = _job()["strategy"]["matrix"]["shard"]
    assert sorted(shards) == sorted(matrix_shards) == list(range(len(matrix_shards))), "a matrix shard without an include entry has no --require and no other_folders (or the reverse)"
    assert set().union(*(v["folders"] for v in shards.values())) == _claude_md_folders()
    split = re.search(r"--of \d+ (\S+?)\)", _tests_step()["run"]).group(1)
    assert all(split in v["folders"] for v in shards.values())
    for k, v in shards.items():
        # the whole split folder in ``other_folders`` would make that shard run all of it (a set hides the repeat): the split would save nothing there
        assert split not in v["other"], f"shard {k} lists the split folder {split} in other_folders: it would run every file of it, not its share"
        assert len(v["other"]) == len(set(v["other"])), f"shard {k} lists a folder twice in other_folders: {v['other']}"
    for folder in _claude_md_folders() - {split}:
        assert sum(folder in v["folders"] for v in shards.values()) == 1, f"{folder} must run in exactly one shard"


def test_each_shard_requires_the_folders_it_runs():
    """``assert_no_skips.py --require`` is the only thing that notices a folder that collected nothing; a shard whose --require is shorter than what it runs, or empty, checks less than it ran."""
    for k, v in _shards().items():
        assert v["require"] == {f.replace("/", ".") for f in v["folders"]}, f"shard {k}: --require {sorted(v['require'])} differs from the folders it runs {sorted(v['folders'])}"
        assert v["require"], f"shard {k} requires nothing"


def test_the_workflow_runs_from_v2_like_the_local_command():
    # tests such as test_host_groups depend on the working directory; the shard script and the folders are paths relative to v2
    assert _tests_step()["working-directory"] == "v2"
    assert "../.github/scripts/shard_tests.py" in _tests_step()["run"]
    assert (V2 / ".." / ".github" / "scripts" / "shard_tests.py").is_file()


def test_every_pull_request_runs_the_tests():
    """2.62.5: the pull_request trigger has no path filter.  As a required check, a run that a filter skipped never reports and blocks the PR."""
    lines = WORKFLOW.read_text(encoding="utf-8").splitlines()
    start = lines.index("on:")
    block = []
    for line in lines[start + 1:]:
        if line and not line.startswith(" "):
            break
        block.append(line)
    pr = [i for i, line in enumerate(block) if line.strip() == "pull_request:"]
    assert pr, "unit-tests.yml no longer runs on pull_request"
    after = block[pr[0] + 1:]
    nested = []
    for line in after:
        if line.startswith("  ") and not line.startswith("    "):
            break
        nested.append(line.strip())
    assert not any(s.startswith(("paths", "paths-ignore", "branches")) for s in nested), nested


def test_every_tests_folder_of_v2_is_in_that_set():
    """A new folder of tests that nobody adds to CLAUDE.md and the workflow would run nowhere."""
    found = {str(p.parent.relative_to(V2)) for p in V2.rglob("test_*.py") if p.parent.name == "tests" and "__pycache__" not in p.parts}
    assert found == _claude_md_folders(), f"tests folders under v2 {sorted(found)} differ from the CLAUDE.md command {sorted(_claude_md_folders())}"


def test_the_other_workflows_run_only_folders_of_the_set():
    """test-preprocess.yml and the cross-validation workflow run a subset on their own triggers; none runs a tests folder the set does not name."""
    allowed = _claude_md_folders()
    for f in (REPO / ".github" / "workflows").glob("*.yml"):
        for folder in _workflow_folders(f):
            assert folder in allowed, f"{f.name} runs {folder}, which CLAUDE.md does not name"


def test_the_junit_check_asks_for_the_same_folders():
    """The union of what the shards require is the CLAUDE.md set, and each shard's check reads the file its own tests step wrote with the ``--require`` of its own matrix entry."""
    assert set().union(*(v["require"] for v in _shards().values())) == {f.replace("/", ".") for f in _claude_md_folders()}
    step = [s for s in _steps() if "assert_no_skips.py" in str(s.get("run", ""))]
    assert len(step) == 1
    m = re.fullmatch(r"python \.github/scripts/assert_no_skips\.py (\S.*?\.xml) --require \$\{\{ matrix\.require \}\}\s*", step[0]["run"])
    assert m, f"the check does not read its --require from the matrix entry: {step[0]['run']!r}"
    written = re.search(r"--junitxml=\.\./(\S.*?\.xml)", _tests_step()["run"]).group(1)
    assert m.group(1) == written and "${{ matrix.shard }}" in written, "each shard checks the report its own tests step wrote (one name for both shards would overwrite or read the wrong one)"


def _junit(tmp_path, cases):
    root = ET.Element("testsuites")
    suite = ET.SubElement(root, "testsuite")
    for cls, name, skipped in cases:
        tc = ET.SubElement(suite, "testcase", classname=cls, name=name)
        if skipped:
            ET.SubElement(tc, "skipped", message="could not import 'PySide6'")
    p = tmp_path / "r.xml"
    ET.ElementTree(root).write(p)
    return p


def _run(p, *require):
    return subprocess.run([sys.executable, str(SCRIPT), str(p), "--require", *require], capture_output=True, text=True)


def test_assert_no_skips_passes_a_complete_run(tmp_path):
    p = _junit(tmp_path, [("v2.Preprocess.tests.test_a", "t1", False), ("v2.Classifier.tests.test_b", "t2", False), ("v2.app.tests.test_app", "t3", False)])
    r = _run(p, "Preprocess.tests", "Classifier.tests", "app.tests")
    assert r.returncode == 0 and "3 tests, none skipped" in r.stdout


def test_assert_no_skips_fails_on_a_skipped_app_test(tmp_path):
    """No Qt on the runner: app/tests call importorskip('PySide6') and would be reported as skipped, not failed."""
    p = _junit(tmp_path, [("v2.Preprocess.tests.test_a", "t1", False), ("v2.app.tests.test_app", "t3", True)])
    r = _run(p, "Preprocess.tests", "app.tests")
    assert r.returncode == 1 and "app.tests.test_app::t3" in r.stdout


def test_assert_no_skips_fails_when_a_folder_collected_nothing(tmp_path):
    p = _junit(tmp_path, [("v2.Preprocess.tests.test_a", "t1", False)])
    r = _run(p, "Preprocess.tests", "app.tests")
    assert r.returncode == 1 and "no test of app.tests" in r.stdout


def test_every_workflow_that_fails_on_a_skip_gives_the_preprocess_tests_what_they_need():
    """2.69.3: 2.69.0 gave unit-tests.yml and test-preprocess.yml the git history and the user namespace that four tests need, but not
    dependency-canary.yml, whose next run failed on the four skips.  Any workflow that runs Preprocess/tests under assert_no_skips.py needs both."""
    found = []
    for path in sorted(WORKFLOW.parent.glob("*.yml")):
        text = path.read_text(encoding="utf-8")
        if "assert_no_skips.py" not in text or "Preprocess/tests" not in _workflow_folders(path):
            continue
        for name, job in yaml.safe_load(text)["jobs"].items():
            steps = job["steps"]
            if not any("Preprocess/tests" in str(s.get("run", "")) for s in steps):
                continue
            found.append(path.name)
            checkout = [s.get("with") or {} for s in steps if str(s.get("uses", "")).startswith("actions/checkout@")]
            assert checkout and checkout[0].get("fetch-depth") == 0, f"{path.name} ({name}): the checkout needs fetch-depth: 0"
            assert any("apparmor_restrict_unprivileged_userns=0" in str(s.get("run", "")) for s in steps), f"{path.name} ({name}): the AppArmor step is missing"
    assert {"unit-tests.yml", "test-preprocess.yml", "dependency-canary.yml"} <= set(found)
