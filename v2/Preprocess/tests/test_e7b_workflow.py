"""The E7b stage-4 workflow (.github/workflows/v2_e7b_stage4.yml) says what the lock requires of it (sections A1 and A3 of PREREG_E7B_RLESS_STAGE4_2026-12-10.md).

A workflow is not run by the test suite, so what can go wrong in it is pinned by reading it:

1. the code-identity step is the first collection step of every job and nothing that may continue on error stands in the way;
2. method A and method B are different jobs, and each job drives one method;
3. every field is one driver call that gets the field's whole cap; the driver step does not hide a failure (the job ends red) and the commit step runs after a failed driver too (the requests sent must be written down);
4. ``PIP_CONSTRAINT`` points at ``v2/constraints.txt`` and ``fetch-depth: 0`` is set where the identity check runs;
5. one wave per run: the only trigger is ``workflow_dispatch`` with ``wave``, the wave goes through the planner, and nothing in the file starts another workflow;
6. the run is refused on ``main``; the pipelines' output (class counts) is not uploaded or printed.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml

REPO = Path(__file__).resolve().parents[3]
WF = REPO / ".github" / "workflows" / "v2_e7b_stage4.yml"
TEXT = WF.read_text()
DOC = yaml.safe_load(TEXT)
JOBS = DOC["jobs"]
COLLECT = ("collect_a", "collect_b")


def steps(job):
    return JOBS[job]["steps"]


def step_index(job, needle, key="run"):
    for i, s in enumerate(steps(job)):
        if needle in str(s.get(key, "")):
            return i
    raise AssertionError(f"{job}: no step with {needle!r} in {key}")


def test_the_file_parses_and_has_a_plan_job_and_two_collection_jobs():
    assert set(JOBS) == {"plan", "collect_a", "collect_b"}
    assert JOBS["collect_a"]["needs"] == "plan" and JOBS["collect_b"]["needs"] == "plan"


# --- 1. the identity step ------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("job", COLLECT)
def test_the_identity_step_comes_before_any_collection_and_cannot_continue_on_error(job):
    ident = step_index(job, "e7b_code_identity.py")
    driver = step_index(job, "e7b_collect.py")
    assert ident < driver
    s = steps(job)[ident]
    assert not s.get("continue-on-error") and s.get("if") is None  # a failure stops the job: the later steps carry no always()
    assert "--cstar" in s["run"] and '"$CSTAR"' in s["run"] and "--expect-effective" in s["run"] and '"$EXPECTED"' in s["run"]
    assert s["env"]["V2_HTTP_CAP"] == "${{ matrix.cap }}"  # the expected file names the cap the job's field gets
    assert DOC["env"]["CSTAR"] == "d6de991dd12038608a70f648a085b163a998b7c3"
    between = steps(job)[ident + 1:driver]
    assert between == []  # nothing runs between the identity check and the collection
    before = steps(job)[:ident]
    assert [("pip install" in str(b.get("run", ""))) for b in before if "run" in b and "main" not in b["run"]] == [True]  # only the installation precedes it (the checker records pip freeze)


@pytest.mark.parametrize("job", COLLECT)
def test_every_step_after_the_identity_check_stops_when_it_failed_except_the_ones_that_need_the_driver(job):
    ident = step_index(job, "e7b_code_identity.py")
    for s in steps(job)[ident + 1:]:
        cond = str(s.get("if", ""))
        # the steps that run after a failed driver are guarded by the driver's outcome, which is 'skipped' when the identity check stopped the job
        if "always()" in cond:
            assert "steps.driver.outcome" in cond


# --- 2. A and B are different jobs ----------------------------------------------------------------------------------------
def test_method_a_and_method_b_are_different_jobs():
    a = steps("collect_a")[step_index("collect_a", "e7b_collect.py")]["run"]
    b = steps("collect_b")[step_index("collect_b", "e7b_collect.py")]["run"]
    assert "--method A" in a and "--method B" not in a
    assert "--method B" in b and "--method A" not in b
    assert JOBS["collect_a"]["strategy"]["matrix"] != JOBS["collect_b"]["strategy"]["matrix"]
    assert "matrix_a" in str(JOBS["collect_a"]["strategy"]["matrix"]) and "matrix_b" in str(JOBS["collect_b"]["strategy"]["matrix"])
    assert JOBS["collect_a"]["if"] != JOBS["collect_b"]["if"] and "has_a" in JOBS["collect_a"]["if"] and "has_b" in JOBS["collect_b"]["if"]


# --- 3. caps, failures, accounting ----------------------------------------------------------------------------------------
@pytest.mark.parametrize("job", COLLECT)
def test_one_driver_call_per_field_with_the_whole_cap_and_the_commit_runs_after_a_failed_driver(job):
    drivers = [s for s in steps(job) if "e7b_collect.py" in str(s.get("run", ""))]
    assert len(drivers) == 1
    d = drivers[0]
    assert d["id"] == "driver" and d["continue-on-error"] is True
    assert '--cap "$CAP"' in d["run"] and d["env"]["CAP"] == "${{ matrix.cap }}" and "--retry-failed" not in d["run"] and "pipeline.py" not in d["run"]
    assert "--call-timeout-minutes 100" in d["run"]
    commit = steps(job)[step_index(job, "push_with_retry.sh")]
    assert "always()" in commit["if"] and "steps.driver.outcome != 'skipped'" in commit["if"]
    assert 'bash .github/scripts/push_with_retry.sh "${{ github.ref_name }}"' in commit["run"]
    final = steps(job)[-1]
    assert "steps.driver.outcome == 'failure'" in final["if"] and "exit 1" in final["run"]  # an incomplete field makes the job red


def test_the_job_time_outs_are_longer_than_the_calls_they_hold():
    # the driver kills a call after 100 minutes and writes incomplete.json; the runner must not be gone before that
    assert JOBS["collect_b"]["timeout-minutes"] >= 100 + 30
    assert JOBS["collect_a"]["timeout-minutes"] >= 3 * 100 + 30


# --- 4. packages and history ----------------------------------------------------------------------------------------------
def test_pip_constraint_is_set_for_every_install_and_the_checkout_has_the_history():
    assert DOC["env"]["PIP_CONSTRAINT"] == "${{ github.workspace }}/v2/constraints.txt"
    for job in COLLECT:
        checkout = [s for s in steps(job) if str(s.get("uses", "")).startswith("actions/checkout")][0]
        assert checkout["with"]["fetch-depth"] == 0  # C* must be an ancestor of HEAD
        assert "pip install" in steps(job)[step_index(job, "pip install")]["run"]
    assert not any("pip install -U" in str(s.get("run", "")) or "--upgrade" in str(s.get("run", "")) for j in JOBS.values() for s in j["steps"])


# --- 5. one wave per run, nothing starts another ---------------------------------------------------------------------------
def test_the_only_trigger_is_a_manual_dispatch_with_a_wave_and_no_step_starts_another_run():
    on = DOC[True]  # PyYAML reads the key `on` as the boolean True
    assert list(on) == ["workflow_dispatch"]
    assert set(on["workflow_dispatch"]["inputs"]) == {"wave", "keep"} and on["workflow_dispatch"]["inputs"]["wave"]["required"] is True
    for forbidden in ("gh workflow run", "workflow_run", "repository_dispatch", "actions/github-script", "createWorkflowDispatch", "api.github.com", "curl "):
        assert forbidden not in TEXT, forbidden
    assert "schedule" not in on


def test_the_wave_goes_through_the_planner_and_the_collection_takes_only_what_the_planner_printed():
    plan = steps("plan")[step_index("plan", "e7b_wave_plan.py")]
    assert plan["id"] == "plan" and plan["env"]["WAVE"] == "${{ github.event.inputs.wave }}" and '--wave "$WAVE"' in plan["run"] and "--github-output" in plan["run"]
    for job in COLLECT:
        assert "fromJSON(needs.plan.outputs.matrix_" in JOBS[job]["strategy"]["matrix"]
    assert JOBS["plan"]["outputs"]["wave"] == "${{ steps.plan.outputs.wave }}"
    assert re.search(r"github\.event\.inputs\.wave", TEXT) and TEXT.count("github.event.inputs.wave") == 1  # the input is read once, into an environment variable
    assert "concurrency" in DOC and DOC["concurrency"]["cancel-in-progress"] is False  # a second dispatch waits and then finds the reports of the first


# --- 6. main, logs ---------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("job", ("plan", *COLLECT))
def test_every_job_refuses_to_run_on_main(job):
    first = steps(job)[0]
    assert first["name"] == "Not on main" and '"${{ github.ref_name }}" = "main"' in first["run"] and "exit 1" in first["run"]


def test_no_pipeline_output_is_uploaded_or_printed():
    for job in COLLECT:
        for s in steps(job):
            if str(s.get("uses", "")).startswith("actions/upload-artifact"):
                paths = s["with"]["path"]
                assert "logs" not in paths and "e7b/field" not in paths and "e7b/blind" not in paths and "*.csv" not in paths
                assert "e7b/caps" in paths and "e7b/identity" in paths
            run = str(s.get("run", ""))
            assert not re.search(r"\b(cat|head|tail|zcat|less|grep)\b[^\n]*(\.csv|\.log|logs)", run), run
    assert "cat \"$RUNNER_TEMP/plan.json\"" in str(steps("plan")[step_index("plan", "e7b_wave_plan.py")]["run"])  # the plan (caps, counts), nothing else


def test_the_driver_does_not_pass_variables_the_lock_says_the_collection_must_not_get():
    for job in COLLECT:
        d = steps(job)[step_index(job, "e7b_collect.py")]
        assert not any(k.startswith("V2_") for k in d["env"])  # V2_* of a call are the driver's business (it scrubs and sets them)
    assert not any(k.startswith("V2_") for k in DOC["env"])
