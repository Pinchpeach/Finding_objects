"""The VizieR diagnostic workflow (.github/workflows/v2_e7b_vizier_diag.yml) says what the decision requires of it (ADDENDUM 2 of the E7b lock: 22 cells, at most 50 requests).

A workflow is not run by the test suite, so what can go wrong in it is pinned by reading it:

1. two triggers, both confirmed: a manual dispatch with a ``confirm`` input that must be ``50``, and (the evaluation session's B1: a dispatch needs the file on the default branch, which this one is not) a push to the
   review branch that changes the one file ``v2/benchmark/RUN_E7B_VIZIER_DIAG``, whose content must read exactly ``confirm=50``; a job ``gate`` decides (the shell of its step is run here with every event, branch and file
   content that matters) and the job ``diag`` runs only when the gate says go; nothing in the file starts another run; the run is refused on ``main``;
2. the cap is the tool's own constant: the workflow passes no ``--cap`` or ``--collectors`` (so nothing in the workflow can differ from the decision), and the literal 50 of the workflow
   (the confirm value, the expected-values file, the job-level identity step) equals ``HARD_CAP`` and ADDENDUM 2's own number;
3. the code-identity step comes before the tool and cannot continue on error; the tool step does not hide its failure (the job ends red) and the commit runs after it either way;
4. two checkouts: ``code/`` with the history (C* must be an ancestor), ``data/`` = ``validation-data``; the product is written into ``data/`` and pushed to the literal branch ``validation-data`` through
   ``push_with_retry.sh``; the product folder is where the wave planner looks for diagnostic runs (``e7b_diag`` next to the stage-4 collection's folder, which the pinned stage-4 workflow passes as ``--out-root``), so the
   run's ``sent_total`` is counted in the ledger without a change of the pinned stage-4 workflow;
5. same concurrency group as the stage-4 collection (never in parallel with a wave); the unfiltered logs (``--scratch``) are on the runner and are not uploaded; every flag the workflow passes exists in the tool.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

REPO = Path(__file__).resolve().parents[3]
V2 = REPO / "v2"
sys.path.insert(0, str(V2 / "benchmark"))
import e7b_vizier_diag as D  # noqa: E402
import e7b_wave_plan as W  # noqa: E402

WF = REPO / ".github" / "workflows" / "v2_e7b_vizier_diag.yml"
STAGE4 = REPO / ".github" / "workflows" / "v2_e7b_stage4.yml"
ADDENDUM2 = V2 / "benchmark" / "independent_fields_b_scores" / "e7b_rless_stage4" / "ADDENDUM2_E7B_RLESS_STAGE4_2026-12-10.md"
TEXT = WF.read_text()
DOC = yaml.safe_load(TEXT)
# PyYAML reads the key `on` as True
TRIGGERS = DOC.get("on", DOC.get(True))
JOB = DOC["jobs"]["diag"]
STEPS = JOB["steps"]
GATE = DOC["jobs"]["gate"]
RUN_FILE = "v2/benchmark/RUN_E7B_VIZIER_DIAG"
REVIEW_BRANCH = "claude/code-review-7ox8zn"


def by_id(ident):
    hits = [i for i, s in enumerate(STEPS) if s.get("id") == ident]
    assert len(hits) == 1, (ident, hits)
    return hits[0]


def step(needle, key="run"):
    hits = [i for i, s in enumerate(STEPS) if needle in str(s.get(key, ""))]
    assert len(hits) == 1, (needle, hits)
    return hits[0]


def gate_script():
    (s,) = [s for s in GATE["steps"] if s.get("id") == "gate"]
    return s["run"]


def test_two_jobs_a_gate_and_the_diagnostic_and_the_diagnostic_runs_only_when_the_gate_says_go():
    assert set(DOC["jobs"]) == {"gate", "diag"}
    assert JOB["needs"] == "gate" and JOB["if"] == "${{ needs.gate.outputs.go == 'true' }}" and "needs" not in GATE and "if" not in GATE
    assert GATE["outputs"] == {"go": "${{ steps.gate.outputs.go }}"} and GATE["permissions"] == {"contents": "read"}
    # the gate touches no astronomy service and runs no tool of ours: a checkout (a push only: it reads the RUN file) and one shell step
    assert [bool(s.get("uses")) for s in GATE["steps"]] == [True, False]
    assert GATE["steps"][0]["uses"].startswith("actions/checkout") and GATE["steps"][0]["if"] == "${{ github.event_name == 'push' }}" and "with" not in GATE["steps"][0]
    for needle in ("python", "pip", "curl", "e7b_", "gh ", "git "):
        assert needle not in gate_script(), needle
    env = [s for s in GATE["steps"] if s.get("id") == "gate"][0]["env"]
    assert env == {"EVENT": "${{ github.event_name }}", "REF": "${{ github.ref_name }}", "CONFIRM": "${{ github.event.inputs.confirm }}"}


def test_the_triggers_are_a_dispatch_with_a_confirm_input_and_a_push_to_the_review_branch_that_changes_the_one_run_file():
    assert list(TRIGGERS) == ["workflow_dispatch", "push"]  # no schedule, pull_request, workflow_run
    assert list(TRIGGERS["workflow_dispatch"]["inputs"]) == ["confirm"] and TRIGGERS["workflow_dispatch"]["inputs"]["confirm"]["required"] is True
    # exactly this: one branch, one file; no tags, no other branch, no paths-ignore
    assert TRIGGERS["push"] == {"branches": [REVIEW_BRANCH], "paths": [RUN_FILE]}
    assert f"RUN_FILE={RUN_FILE}" in gate_script()  # the file the push filter watches is the file the gate reads
    assert not (REPO / RUN_FILE).exists()  # the review session adds it for the run and removes it afterwards; it is never committed with the tool
    first = STEPS[0]
    assert 'ref_name }}" = "main"' in first["run"] and "CONFIRM" not in first["run"]  # the diagnostic job refuses main again; the confirmation is the gate's


def run_gate(tmp_path, event, ref, confirm="", run_file=None):
    """Run the shell of the gate step the way Actions does (bash -e -o pipefail) in a folder that holds the RUN file (or not)."""
    out, summary = tmp_path / "github_output", tmp_path / "github_step_summary"
    out.write_text("")
    summary.write_text("")
    if run_file is not None:
        f = tmp_path / RUN_FILE
        f.parent.mkdir(parents=True)
        f.write_bytes(run_file)
    env = {"PATH": os.environ["PATH"], "EVENT": event, "REF": ref, "CONFIRM": confirm, "GITHUB_OUTPUT": str(out), "GITHUB_STEP_SUMMARY": str(summary)}
    r = subprocess.run(["bash", "--noprofile", "--norc", "-e", "-o", "pipefail", "-c", gate_script()], cwd=tmp_path, env=env, capture_output=True, text=True, timeout=30)
    go = [line for line in out.read_text().splitlines() if line.startswith("go=")]
    return r.returncode, (go[-1] if go else None), r, summary.read_text()  # Actions takes the last value of a name


GATE_CASES = [
    # (event, ref, confirm input, RUN file content or None for no file, exit code, go)
    ("workflow_dispatch", REVIEW_BRANCH, "50", None, 0, "go=true"),
    ("workflow_dispatch", "some-other-branch", "50", None, 0, "go=true"),  # a dispatch is not tied to the branch (the code under test is the dispatched commit); only main is refused
    ("workflow_dispatch", REVIEW_BRANCH, "50", b"nonsense", 0, "go=true"),  # a dispatch reads the input, not the file
    ("workflow_dispatch", REVIEW_BRANCH, "", None, 1, "go=false"),
    ("workflow_dispatch", REVIEW_BRANCH, "5", None, 1, "go=false"),
    ("workflow_dispatch", REVIEW_BRANCH, "500", None, 1, "go=false"),
    ("workflow_dispatch", REVIEW_BRANCH, "50 ", None, 1, "go=false"),
    ("workflow_dispatch", REVIEW_BRANCH, "yes", None, 1, "go=false"),
    ("workflow_dispatch", REVIEW_BRANCH, "confirm=50", b"confirm=50\n", 1, "go=false"),  # the file does not stand in for the input of a dispatch
    ("workflow_dispatch", "main", "50", None, 1, "go=false"),
    ("push", REVIEW_BRANCH, "", b"confirm=50\n", 0, "go=true"),
    ("push", REVIEW_BRANCH, "", b"confirm=50", 0, "go=true"),  # no final newline
    ("push", REVIEW_BRANCH, "", b"confirm=50\n\n", 0, "go=true"),  # trailing newlines are not content
    ("push", REVIEW_BRANCH, "", b"confirm=5\n", 1, "go=false"),
    ("push", REVIEW_BRANCH, "", b"confirm=500\n", 1, "go=false"),
    ("push", REVIEW_BRANCH, "", b"confirm=49\n", 1, "go=false"),
    ("push", REVIEW_BRANCH, "", b"confirm=\n", 1, "go=false"),
    ("push", REVIEW_BRANCH, "", b"", 1, "go=false"),  # an empty file is a file with wrong content: red, not a quiet skip
    ("push", REVIEW_BRANCH, "", b"\n", 1, "go=false"),
    ("push", REVIEW_BRANCH, "", b"50\n", 1, "go=false"),
    ("push", REVIEW_BRANCH, "", b"confirm = 50\n", 1, "go=false"),
    ("push", REVIEW_BRANCH, "", b"confirm=50 \n", 1, "go=false"),
    ("push", REVIEW_BRANCH, "", b"confirm=50\r\n", 1, "go=false"),
    ("push", REVIEW_BRANCH, "", b"# confirm=50\n", 1, "go=false"),
    ("push", REVIEW_BRANCH, "", b"confirm=50\nconfirm=50\n", 1, "go=false"),  # one line
    ("push", REVIEW_BRANCH, "", b"x\nconfirm=50\n", 1, "go=false"),
    ("push", REVIEW_BRANCH, "", b"confirm=50\nx\n", 1, "go=false"),
    ("push", REVIEW_BRANCH, "", b"confirm=\n50\n", 1, "go=false"),  # the line is not split over two
    ("push", REVIEW_BRANCH, "", b"con\nfirm=50\n", 1, "go=false"),
    ("push", REVIEW_BRANCH, "50", b"confirm=5\n", 1, "go=false"),  # an input does not count on a push
    ("push", "main", "", b"confirm=50\n", 1, "go=false"),
    ("push", "some-other-branch", "", b"confirm=50\n", 1, "go=false"),  # the trigger names one branch; the gate says it again
    ("push", REVIEW_BRANCH + "-x", "", b"confirm=50\n", 1, "go=false"),
    ("push", REVIEW_BRANCH, "", None, 0, "go=false"),  # the removing commit: no file, nothing starts, and the run is green (diag is skipped)
    ("schedule", REVIEW_BRANCH, "50", b"confirm=50\n", 1, "go=false"),
    ("pull_request", REVIEW_BRANCH, "50", b"confirm=50\n", 1, "go=false"),
    ("workflow_run", REVIEW_BRANCH, "50", b"confirm=50\n", 1, "go=false"),
    ("", REVIEW_BRANCH, "50", b"confirm=50\n", 1, "go=false"),
]


@pytest.mark.parametrize("event,ref,confirm,run_file,code,go", GATE_CASES, ids=[f"{i:02d}-{c[0] or 'none'}-{c[1][-6:]}-{c[2]!r}-{c[3]!r}" for i, c in enumerate(GATE_CASES)])
def test_the_gate_lets_a_dispatch_with_50_and_a_push_with_the_one_line_run_file_through_and_nothing_else(tmp_path, event, ref, confirm, run_file, code, go):
    rc, last, r, summary = run_gate(tmp_path, event, ref, confirm, run_file)
    assert (rc, last) == (code, go), (rc, last, r.stdout, r.stderr)
    if code == 1:
        assert "::error::" in r.stdout


def test_a_push_without_the_run_file_says_that_nothing_was_started():
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        rc, last, r, summary = run_gate(Path(d), "push", REVIEW_BRANCH)
    assert rc == 0 and last == "go=false" and "::error::" not in r.stdout and "nothing started, 0 requests" in r.stdout
    assert "no RUN file at this commit, nothing started, 0 requests sent" in summary


def test_no_step_starts_another_workflow():
    everything = "\n".join(str(s.get("run", "")) for job in DOC["jobs"].values() for s in job["steps"])
    for needle in ("gh workflow", "gh api", "actions/workflows", "repository_dispatch", "curl "):
        assert needle not in everything, needle
    # "workflow_dispatch" is the name of an event the gate compares with (case label); no step of the diagnostic job mentions it
    assert "workflow_dispatch" not in "\n".join(str(s.get("run", "")) for s in STEPS)


def test_the_cap_is_the_tools_constant_and_the_workflow_overrides_nothing():
    run = STEPS[by_id("diag")]["run"]
    for flag in ("--cap", "--collectors", "--call-timeout", "--child-script", "--identity-tool"):
        assert flag not in run, flag
    assert "--run" in run
    assert D.HARD_CAP == 50 and "**50건**" in ADDENDUM2.read_text()
    assert re.findall(r"\b50\b", TEXT) and not re.findall(r"\b36\b", TEXT)  # the literal exists, and the 36 of the first edition of the decision is gone
    assert STEPS[by_id("expected")]["run"].count("expected_for(base, 50)") == 1
    assert STEPS[by_id("identity")]["env"]["V2_HTTP_CAP"] == "50"
    assert "expected_50.json" in STEPS[by_id("identity")]["run"]
    assert TRIGGERS["workflow_dispatch"]["inputs"]["confirm"]["description"].startswith("type 50")


def test_the_headline_step_prints_the_invalid_cells_the_tool_writes():
    head = STEPS[step("Show the report's headline", key="name")]
    assert 'inv = r["invalid_cells"]' in head["run"] and "len(inv['first_order'])" in head["run"] and "len(inv['follow_up'])" in head["run"] and "invalid cells:" in head["run"]


def test_every_flag_the_workflow_passes_exists_in_the_tool():
    run = STEPS[by_id("diag")]["run"]
    flags = set(re.findall(r"(--[a-z][a-z-]*)", run))
    known = {opt for action in D.build_parser()._actions for opt in action.option_strings}
    assert flags and flags <= known, flags - known
    assert {"--run", "--field-json", "--cstar", "--expected", "--scratch", "--out"} <= flags


def test_the_identity_check_comes_before_the_tool_and_cannot_continue_on_error():
    ident, tool = by_id("identity"), by_id("diag")
    assert ident < tool and not STEPS[ident].get("continue-on-error") and "e7b_code_identity.py" in STEPS[ident]["run"]
    assert '--cstar "$CSTAR"' in STEPS[ident]["run"] and DOC["env"]["CSTAR"] == "d6de991dd12038608a70f648a085b163a998b7c3"
    assert step("pip install") < ident  # the checker records the SHA-256 of `pip freeze`


def test_the_tool_step_does_not_hide_a_failure_and_the_commit_and_the_fail_step_run_after_it():
    tool = STEPS[by_id("diag")]
    assert tool["continue-on-error"] is True and "e7b_vizier_diag.py" in tool["run"]
    commit = STEPS[step("push_with_retry.sh")]
    assert "always()" in commit["if"] and "steps.diag.outcome != 'skipped'" in commit["if"] and step("push_with_retry.sh") > by_id("diag")
    fail = STEPS[-1]
    assert "steps.diag.outcome == 'failure'" in fail["if"] and "exit 1" in fail["run"]


def test_two_checkouts_the_product_goes_into_validation_data_and_the_push_is_to_that_literal_branch():
    checkouts = [s for s in STEPS if str(s.get("uses", "")).startswith("actions/checkout")]
    assert [c["with"]["path"] for c in checkouts] == ["code", "data"]
    assert checkouts[0]["with"]["fetch-depth"] == 0 and checkouts[1]["with"]["ref"] == "validation-data"
    run = STEPS[by_id("diag")]["run"]
    assert 'code/v2/benchmark/e7b_vizier_diag.py' in run and '--out "data/$DIAG_OUT"' in run and "data/v2/benchmark/independent_fields_b/bsgp_354m25/field.json" in run
    commit = STEPS[step("push_with_retry.sh")]
    assert commit["working-directory"] == "data" and commit["run"].rstrip().endswith('push_with_retry.sh" validation-data') and 'git add -A "$DIAG_OUT"' in commit["run"]
    assert "git push" not in TEXT


def test_the_product_folder_is_where_the_planner_looks_for_diagnostic_runs_without_a_change_of_the_pinned_stage_4_workflow():
    out = Path(DOC["env"]["DIAG_OUT"])
    stage4 = STAGE4.read_text()
    (out_root,) = re.findall(r"--out-root (\S+)", stage4)  # data/v2/benchmark/e7b_stage4_collect: the planner's default diag root is its sibling
    assert not stage4.count("--diag-root") and out_root == "data/v2/benchmark/e7b_stage4_collect"
    assert out.parent == Path(out_root).parent.relative_to("data") / W.DIAG_DIRNAME and out.parent.name == "e7b_diag" and out.name == "vizier_bsgp_354m25"
    assert STEPS[by_id("diag")]["run"].count('--out "data/$DIAG_OUT"') == 1 and W.DIAG_REPORT == "diag_report.json"  # the file name the tool writes and the planner reads


def test_same_concurrency_group_as_the_stage_4_collection_and_the_scratch_logs_are_not_uploaded():
    assert DOC["concurrency"] == yaml.safe_load(STAGE4.read_text())["concurrency"] and DOC["concurrency"]["cancel-in-progress"] is False
    assert not [s for s in STEPS if "upload-artifact" in str(s.get("uses", ""))]
    assert "$RUNNER_TEMP/e7b_diag" in STEPS[by_id("diag")]["run"] and "RUNNER_TEMP/e7b_diag" not in STEPS[step("push_with_retry.sh")]["run"]


def test_pip_constraint_is_set_and_the_job_time_out_covers_the_calls():
    assert DOC["env"]["PIP_CONSTRAINT"] == "${{ github.workspace }}/code/v2/constraints.txt"
    # up to about 30 cells; the tool's own call time-out is 900 s per cell, the requests (50 at most, each at most a 60 s read time-out and a 5 s pause) bound it far lower
    assert JOB["timeout-minutes"] >= 50 * 65 / 60 + 10
    assert D.CALL_TIMEOUT_S == 900.0


def test_the_expected_values_file_is_the_one_of_method_b_in_the_lock_folder():
    run = STEPS[by_id("expected")]["run"]
    assert "independent_fields_b_scores/e7b_rless_stage4/expected_effective/collect_B.json" in run
    assert (V2 / "benchmark/independent_fields_b_scores/e7b_rless_stage4/expected_effective/collect_B.json").exists()
    assert "independent_fields_b_scores/e7b_rless_stage4/expected_effective/collect_B.json" in STEPS[by_id("diag")]["run"]
