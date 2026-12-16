"""The CI checkout keeps the git history and the runner may start a network namespace (2.69.0).

Four tests used to skip on the runner and ``.github/scripts/assert_no_skips.py`` fails a run with a skipped test:

* ``test_c13_run_arms``: the lock commit is a commit of this history and its document names the hash of the edition -- "git history not available" (``actions/checkout`` fetches one commit by default);
* ``test_posthoc_gates``: the stage-5 blob of the document is the file here and at both arm commits, and the locked files equal the arm commits -- "the arm commits are not in this clone" (twice);
* ``test_c13_run_arms``: the real read path sees only the loop-back inside ``unshare -n`` -- the runner user is not root, so ``unshare -n`` is refused, and ``unshare -rn`` needs
  ``kernel.apparmor_restrict_unprivileged_userns=0`` (AppArmor, Ubuntu 23.10 and later).

The fix is two inputs of the workflows, not a looser assert: ``fetch-depth: 0`` with ``filter: blob:none`` (every commit and tree, no file contents) and a ``sysctl`` step before the tests.
If either is dropped the tests skip again, which only shows up as a red run after a pull request is opened -- this file makes it a red test at the commit that drops it.  It does not run the
tests that need the history (they run in the folder as they are); it checks that the workflow gives them what they need and that the strictness of ``assert_no_skips.py`` is not weakened.
"""

import re
from pathlib import Path

import pytest
import yaml

REPO = Path(__file__).resolve().parents[3]
WORKFLOWS = {"unit-tests.yml": "tests", "test-preprocess.yml": "preprocess"}
SYSCTL = "kernel.apparmor_restrict_unprivileged_userns=0"


def _steps(workflow: str) -> list[dict]:
    doc = yaml.safe_load((REPO / ".github" / "workflows" / workflow).read_text(encoding="utf-8"))
    return doc["jobs"][WORKFLOWS[workflow]]["steps"]


def _job(workflow: str) -> dict:
    return yaml.safe_load((REPO / ".github" / "workflows" / workflow).read_text(encoding="utf-8"))["jobs"][WORKFLOWS[workflow]]


def _index(steps: list[dict], pred) -> int:
    hits = [i for i, s in enumerate(steps) if pred(s)]
    assert len(hits) == 1, f"expected exactly one such step, found {len(hits)}"
    return hits[0]


def _is_checkout(step: dict) -> bool:
    return str(step.get("uses", "")).startswith("actions/checkout@")


def _runs_pytest(step: dict) -> bool:
    return "python -m pytest" in str(step.get("run", ""))  # not the `pip install ... pytest` steps


@pytest.mark.parametrize("workflow", sorted(WORKFLOWS))
def test_the_checkout_fetches_the_whole_history_without_file_contents(workflow):
    steps = _steps(workflow)
    with_ = steps[_index(steps, _is_checkout)].get("with") or {}
    depth = with_.get("fetch-depth")
    # 0 and False compare equal in Python; the YAML scalar must be the integer 0
    assert isinstance(depth, int) and not isinstance(depth, bool) and depth == 0, f"fetch-depth is {depth!r}, not 0: the lock and arm commits are not in a shallow clone"
    assert with_.get("filter") == "blob:none", f"filter is {with_.get('filter')!r}: a full checkout of about 7 GB, or (without a filter) nothing that says why"


@pytest.mark.parametrize("workflow", sorted(WORKFLOWS))
def test_the_user_namespace_is_allowed_before_the_tests_start(workflow):
    steps = _steps(workflow)
    sysctl = _index(steps, lambda s: SYSCTL in str(s.get("run", "")))
    tests = _index(steps, _runs_pytest)
    assert sysctl < tests, "the sysctl step comes after the tests: the unshare test has already skipped"
    run = steps[sysctl]["run"]
    assert run.strip().startswith("sudo sysctl -w "), "sysctl needs root; the runner user has sudo"
    # a runner image whose kernel has no such key must not fail the whole job: the test then runs without it, or skips loudly (assert_no_skips)
    assert re.search(r"\|\|\s*echo\b", run), "the step fails the job where the key does not exist"
    assert "continue-on-error" not in steps[sysctl], "continue-on-error would hide a failure of the step that does not come from a missing key"


@pytest.mark.parametrize("workflow", sorted(WORKFLOWS))
def test_the_checkout_comes_first_so_every_later_step_sees_the_history(workflow):
    steps = _steps(workflow)
    assert _index(steps, _is_checkout) == 0


def test_assert_no_skips_is_not_loosened_in_the_unit_tests_workflow():
    steps = _steps("unit-tests.yml")
    step = steps[_index(steps, lambda s: "assert_no_skips.py" in str(s.get("run", "")))]
    run = step["run"]
    # 2.69.0: two shards; the folders each one must have run come from its matrix entry (test_ci_test_set.py checks them against what the shard runs and against CLAUDE.md)
    assert "--require ${{ matrix.require }}" in run
    include = {e["shard"]: set(e["require"].split()) for e in _job("unit-tests.yml")["strategy"]["matrix"]["include"]}
    assert include[0] == {"Preprocess.tests", "Classifier.tests", "app.tests"} and include[1] == {"Preprocess.tests"}
    # no allow-list, no ignore, no "|| true": a skipped test fails the run
    for forbidden in ("--allow", "--ignore", "--skip", "|| true", "|| echo"):
        assert forbidden not in run, f"{forbidden!r} in the assert_no_skips step"
    assert step.get("if") == "always()"
    assert "continue-on-error" not in step


def test_the_tests_step_of_unit_tests_writes_the_report_that_assert_no_skips_reads():
    steps = _steps("unit-tests.yml")
    run = steps[_index(steps, _runs_pytest)]["run"]
    assert "-rs" in run  # the reasons of a skip are in the log
    # the report is the file the next step reads and the step after it uploads; one file per shard (the shards run on two machines, but the artifact of v4 is named per job)
    assert "--junitxml=../unit-tests-${{ matrix.shard }}.xml" in run
    check = steps[_index(steps, lambda s: "assert_no_skips.py" in str(s.get("run", "")))]["run"]
    assert "assert_no_skips.py unit-tests-${{ matrix.shard }}.xml " in check
    upload = steps[_index(steps, lambda s: str(s.get("uses", "")).startswith("actions/upload-artifact@"))]
    assert upload["with"]["path"] == "unit-tests-${{ matrix.shard }}.xml"
    assert "${{ matrix.shard }}" in upload["with"]["name"], "two jobs uploading one artifact name: upload-artifact v4 refuses the second"
    assert upload.get("if") == "always()"  # a failed shard keeps its report for the person who reads the run


def test_the_skip_reasons_this_fixes_are_still_the_ones_the_tests_give():
    """The two skip sites of the history tests and the one of the unshare test: if a test is renamed or its reason rewritten, this file's premise (and its docstring) should be looked at again."""
    posthoc = (REPO / "v2" / "Preprocess" / "tests" / "test_posthoc_gates.py").read_text(encoding="utf-8")
    c13 = (REPO / "v2" / "Preprocess" / "tests" / "test_c13_run_arms.py").read_text(encoding="utf-8")
    assert posthoc.count("the arm commits are not in this clone") == 2
    assert 'pytest.skip("git history not available")' in c13
    assert "def test_the_real_read_path_sees_only_the_loop_back_inside_unshare_n" in c13
    assert 'UNSHARE_NET_PREFIXES = (["unshare", "-n"], ["unshare", "-rn"])' in c13
