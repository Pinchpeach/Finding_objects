"""The two shards of the Preprocess tests in CI stay whole (2.69.0).

``test-preprocess.yml`` runs ``v2/Preprocess/tests`` as two jobs at once (matrix ``shard: [0, 1]``); ``.github/scripts/shard_tests.py`` says which test files belong to a shard
(``sha256(path inside the folder) % N``).  What would go wrong without a guard: a file that falls in no shard (its tests run nowhere and nobody sees it), a file in two shards
(it runs twice), an empty shard (``pytest`` with no file collects everything under the working directory), a matrix and an ``--of`` that disagree (``--of 3`` with two jobs drops a
third of the files), and the pipeline or the upload running in both jobs (``upload-artifact`` v4 refuses the second upload of one name).  Each of these is one test here, on a made-up
list of names and on the real folder; the balance of the two shards is not tested (it is a speed matter, measured in CHANGELOG 2.69.0, and a test would fail for a slow file).

``unit-tests.yml`` splits the same folder the same way (the last section: job key ``tests``, ``working-directory: v2``, so the script and the folder are given relative to v2) because one job
there was cancelled by its 30 min limit on the pull request (run 49765591954).  Which folders each of its shards runs and requires is ``test_ci_test_set.py``'s business.
"""

import importlib.util
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

REPO = Path(__file__).resolve().parents[3]
SCRIPT = REPO / ".github" / "scripts" / "shard_tests.py"
WORKFLOW = REPO / ".github" / "workflows" / "test-preprocess.yml"
UNIT = REPO / ".github" / "workflows" / "unit-tests.yml"
V2 = REPO / "v2"
FOLDER = REPO / "v2" / "Preprocess" / "tests"

# loaded as a module object and used through attributes: ``from ... import list_test_files``-style names that start with ``test_`` would be collected as tests
_spec = importlib.util.spec_from_file_location("shard_tests", SCRIPT)
SHARD = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(SHARD)


def _names(n: int) -> list[str]:
    return [f"test_made_up_{i:04d}.py" for i in range(n)]


def _cli(folder, shard, of):
    return subprocess.run([sys.executable, str(SCRIPT), "--shard", str(shard), "--of", str(of), str(folder)], capture_output=True, text=True)


def _step(name_prefix: str) -> dict:
    steps = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))["jobs"]["preprocess"]["steps"]
    hits = [s for s in steps if str(s.get("name", "")).startswith(name_prefix)]
    assert len(hits) == 1, f"{len(hits)} steps start with {name_prefix!r}"
    return hits[0]


# ------------------------------------------------------------------------------------------------------------ (a)(b)(c) the split, made-up names
@pytest.mark.parametrize("n", [1, 2, 3, 5])
def test_made_up_names_are_split_exactly_once(n):
    names = _names(300)
    shards = [SHARD.select(names, k, n) for k in range(n)]
    assert sorted(x for s in shards for x in s) == sorted(names)  # (a) the union is everything, and with the length below (b) nothing twice
    assert sum(len(s) for s in shards) == len(names)  # (b) disjoint
    assert all(shards)  # (c) no shard of 300 names is empty


def test_the_shard_of_a_name_is_the_documented_rule():
    """sha256 of the UTF-8 name, as a big-endian integer, modulo N -- not Python's ``hash`` (salted per process) and not a position in a list."""
    import hashlib

    for name in ["test_a.py", "test_replay_reconstruct.py", "test_e1_star_fetch.py"]:
        assert SHARD.shard_of(name, 2) == int(hashlib.sha256(name.encode()).hexdigest(), 16) % 2
        assert SHARD.shard_of(name, 3) == int(hashlib.sha256(name.encode()).hexdigest(), 16) % 3


def test_a_new_file_lands_in_exactly_one_shard_without_changing_the_others():
    names = _names(100)
    before = [SHARD.select(names, k, 2) for k in (0, 1)]
    after = [SHARD.select(names + ["test_brand_new.py"], k, 2) for k in (0, 1)]
    assert sum("test_brand_new.py" in s for s in after) == 1
    assert [[x for x in s if x != "test_brand_new.py"] for s in after] == before


# ------------------------------------------------------------------------------------------------------------ (a)(b)(c) the split, real folder
def test_the_real_folder_is_split_exactly_once():
    names = SHARD.list_test_files(FOLDER)
    assert len(names) > 100  # a glob that finds nothing would pass every check below
    assert names == sorted(p.name for p in FOLDER.glob("test_*.py"))  # flat folder: the same files pytest collects (no test_*.py in a subfolder)
    shards = [SHARD.select(names, k, 2) for k in (0, 1)]
    assert sorted(shards[0] + shards[1]) == names and not set(shards[0]) & set(shards[1])
    assert shards[0] and shards[1]


def test_the_command_line_prints_the_paths_of_the_shard_with_the_prefix_it_was_given():
    out = [subprocess.run([sys.executable, str(SCRIPT), "--shard", str(k), "--of", "2", "v2/Preprocess/tests"], cwd=REPO, capture_output=True, text=True) for k in (0, 1)]
    assert [r.returncode for r in out] == [0, 0]
    printed = [r.stdout.split() for r in out]
    assert all(p.startswith("v2/Preprocess/tests/test_") and p.endswith(".py") for s in printed for p in s)
    assert sorted(Path(p).name for s in printed for p in s) == SHARD.list_test_files(FOLDER)
    assert all((REPO / p).is_file() for s in printed for p in s)  # the paths are the ones pytest is given from the repository root


# ------------------------------------------------------------------------------------------------------------ an empty shard and bad arguments stop the step
def test_an_empty_shard_exits_non_zero_and_prints_no_file(tmp_path):
    (tmp_path / "test_only_one.py").write_text("")
    codes = {k: _cli(tmp_path, k, 2) for k in (0, 1)}
    empty = [k for k, r in codes.items() if r.returncode == 1]
    full = [k for k, r in codes.items() if r.returncode == 0]
    assert len(empty) == 1 and len(full) == 1  # one file: one shard has it, the other is empty
    assert codes[empty[0]].stdout == "" and "empty" in codes[empty[0]].stderr
    assert codes[full[0]].stdout.strip().endswith("test_only_one.py")


def test_a_folder_without_tests_and_a_bad_shard_number_exit_with_2(tmp_path):
    assert _cli(tmp_path, 0, 2).returncode == 2
    (tmp_path / "test_x.py").write_text("")
    assert _cli(tmp_path, 2, 2).returncode == 2 and _cli(tmp_path, -1, 2).returncode == 2 and _cli(tmp_path, 0, 0).returncode == 2


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash is the shell of the CI step")
def test_the_assignment_form_stops_the_step_and_the_inline_form_does_not():
    """Why the workflow reads the shard into a variable: under ``bash -e`` a failing ``$(...)`` inside a command line is ignored (the command still runs, with no argument),
    while ``files=$(...)`` stops the shell."""
    inline = subprocess.run(["bash", "-e", "-c", "echo ran $(exit 1)"], capture_output=True, text=True)
    assigned = subprocess.run(["bash", "-e", "-c", "files=$(exit 1); echo ran $files"], capture_output=True, text=True)
    assert inline.returncode == 0 and "ran" in inline.stdout
    assert assigned.returncode != 0 and "ran" not in assigned.stdout


# ------------------------------------------------------------------------------------------------------------ (d) matrix and --of agree
def test_the_matrix_lists_every_shard_and_the_command_asks_for_that_many():
    job = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))["jobs"]["preprocess"]
    shards = job["strategy"]["matrix"]["shard"]
    assert shards == list(range(len(shards))) and len(shards) >= 2
    assert job["strategy"]["fail-fast"] is False  # one failing shard must not hide the result of the other
    run = _step("Unit and smoke tests")["run"]
    assert re.findall(r"--of (\d+)", run) == [str(len(shards))]
    assert re.findall(r"--shard (\$\{\{ matrix\.shard \}\})", run) == ["${{ matrix.shard }}"]
    assert "v2/Preprocess/tests" in run  # the folder the shards split is the one the job always ran
    assert re.search(r"^\s*files=\$\(python \.github/scripts/shard_tests\.py ", run, re.M)  # the assignment form, see the test above
    assert re.search(r"^\s*python -m pytest -q \$files\s*$", run, re.M) and "$(" not in re.search(r"python -m pytest[^\n]*", run).group(0)
    assert job["timeout-minutes"] == 20  # the split is the answer to the limit, not a higher limit


def test_the_workflow_has_the_one_matrix_job():
    """The job key stays ``preprocess`` (GitHub names the matrix jobs 'preprocess (0)' and 'preprocess (1)'); a second job added beside it would run the tests twice."""
    jobs = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))["jobs"]
    assert list(jobs) == ["preprocess"]


# ------------------------------------------------------------------------------------------------------------ (e) once, not per shard
def test_the_pipeline_summary_and_upload_run_in_shard_0_only():
    assert _step("Run pipeline")["if"] == "matrix.shard == 0"
    assert _step("Show summary")["if"] == "always() && matrix.shard == 0"
    up = _step("Upload pipeline outputs")
    assert up["if"] == "always() && matrix.shard == 0"
    assert up["with"]["name"] == "preprocess-results"  # the name the download of a finished run (and the people who read it) already knows


def test_the_script_is_in_the_push_paths_of_the_workflow():
    """A change of the shard rule must start the tests it can break (the workflow's own path filter lists the workflow file and ``v2/Preprocess/**``)."""
    on = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    on = on.get("on", on.get(True))
    assert ".github/scripts/shard_tests.py" in on["push"]["paths"]


# ------------------------------------------------------------------------------------------------------------ unit-tests.yml: the same split, from v2
def _unit_job() -> dict:
    return yaml.safe_load(UNIT.read_text(encoding="utf-8"))["jobs"]["tests"]


def _unit_tests_step() -> dict:
    hits = [s for s in _unit_job()["steps"] if str(s.get("name", "")).startswith("Tests (the command of CLAUDE.md)")]
    assert len(hits) == 1
    return hits[0]


def test_unit_tests_matrix_lists_every_shard_and_the_command_asks_for_that_many():
    job = _unit_job()
    shards = job["strategy"]["matrix"]["shard"]
    assert shards == list(range(len(shards))) and len(shards) >= 2
    assert job["strategy"]["fail-fast"] is False  # one failing shard must not hide the result of the other
    step = _unit_tests_step()
    run = step["run"]
    assert re.findall(r"--of (\d+)", run) == [str(len(shards))]
    assert re.findall(r"--shard (\$\{\{ matrix\.shard \}\})", run) == ["${{ matrix.shard }}"]
    # the assignment form (a failing `$(...)` inside the pytest line is ignored under bash -e, and pytest would then run only the other folders as if all were well)
    assert re.search(r"^\s*files=\$\(python \.\./\.github/scripts/shard_tests\.py ", run, re.M)
    pytest_line = re.search(r"^\s*python -m pytest[^\n]*", run, re.M).group(0)
    assert "$(" not in pytest_line and "$files" in pytest_line
    assert run.index("files=$(") < run.index("python -m pytest")
    assert step["working-directory"] == "v2"
    assert job["timeout-minutes"] <= 30  # the limit that cancelled the single job; the answer to it is the split, not a higher limit


def test_the_unit_tests_command_runs_from_v2_and_prints_every_file_once():
    """The command of the workflow as it is written (script and folder relative to v2), run the way the runner runs it: every file of the folder in exactly one shard, each path real from v2."""
    run = _unit_tests_step()["run"]
    m = re.search(r"files=\$\(python (\S+shard_tests\.py) --shard \$\{\{ matrix\.shard \}\} --of (\d+) (\S+?)\)", run)
    assert m, run
    script, of, folder = m.group(1), int(m.group(2)), m.group(3)
    printed = []
    for k in range(of):
        r = subprocess.run([sys.executable, script, "--shard", str(k), "--of", str(of), folder], cwd=V2, capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
        files = r.stdout.split()
        assert files and all((V2 / f).is_file() and f.startswith(folder + "/") for f in files)
        printed.append(files)
    flat = [f for files in printed for f in files]
    assert sorted(flat) == sorted(f"{folder}/{n}" for n in SHARD.list_test_files(FOLDER)) and len(flat) == len(set(flat))


def test_the_unit_tests_split_is_the_one_of_the_preprocess_workflow():
    """Both workflows hand the same files to the same shard number (the sha256 rule of the one script); a different ``--of`` in one of them would be a second, unrelated split."""
    a = re.search(r"--of (\d+)", _unit_tests_step()["run"]).group(1)
    b = re.search(r"--of (\d+)", _step("Unit and smoke tests")["run"]).group(1)
    assert a == b


def test_the_script_is_in_the_push_paths_of_the_unit_tests_workflow():
    on = yaml.safe_load(UNIT.read_text(encoding="utf-8"))
    on = on.get("on", on.get(True))
    assert ".github/scripts/shard_tests.py" in on["push"]["paths"]
    assert "pull_request" in on  # no path filter there (test_ci_test_set.py): every pull request runs both shards


def test_the_unit_tests_workflow_has_the_one_matrix_job():
    """The job key stays ``tests`` (GitHub names the matrix jobs 'tests (0)' and 'tests (1)'); a second job beside it would run the tests twice."""
    assert list(yaml.safe_load(UNIT.read_text(encoding="utf-8"))["jobs"]) == ["tests"]
