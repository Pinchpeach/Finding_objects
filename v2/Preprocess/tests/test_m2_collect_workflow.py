"""The "Parameters" step of ``.github/workflows/v2_m2_collect.yml``: which combinations of inputs it lets through (zenodo_limit 5-8 with ``only: zenodo``, request_cap 1-250 for the whole collection) and what it
hands to the collector.  The step's own shell script is run here, with the inputs as environment variables, exactly as the runner does."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[3]
WORKFLOW = ROOT / ".github" / "workflows" / "v2_m2_collect.yml"


def _steps():
    return yaml.safe_load(WORKFLOW.read_text())["jobs"]["collect"]["steps"]


def _par_script() -> str:
    return next(s for s in _steps() if s.get("id") == "par")["run"]


def _par(tmp_path, before, resume="", only="", zlimit="", cap="", event="workflow_dispatch", cwd=ROOT):
    out = tmp_path / "gh_output"
    out.unlink(missing_ok=True)
    env = {"PATH": "/usr/bin:/bin:/usr/local/bin", "EVENT": event, "IN_BEFORE": str(before), "IN_RESUME": resume, "IN_ONLY": only, "IN_ZLIMIT": str(zlimit), "IN_CAP": str(cap), "GITHUB_OUTPUT": str(out), "HOME": str(tmp_path)}
    r = subprocess.run(["bash", "-c", _par_script()], cwd=cwd, env=env, capture_output=True, text=True)
    values = dict(line.split("=", 1) for line in out.read_text().splitlines()) if out.exists() else {}
    return r.returncode, values, r.stdout + r.stderr


def test_the_inputs_exist_and_the_collect_step_passes_them_on():
    wf = yaml.safe_load(WORKFLOW.read_text())
    inputs = wf[True]["workflow_dispatch"]["inputs"]  # YAML reads the key "on" as True
    assert {"requests_used_before", "resume_run", "only", "zenodo_limit", "request_cap", "note"} <= set(inputs) and inputs["zenodo_limit"]["default"] == "" and inputs["request_cap"]["default"] == ""  # no default for either
    collect = next(s for s in _steps() if s.get("id") == "col")
    assert collect["env"]["ZLIMIT"] == "${{ steps.par.outputs.zlimit }}" and collect["env"]["CAP"] == "${{ steps.par.outputs.cap }}"
    assert '--only $ONLY --zenodo-limit $ZLIMIT' in collect["run"] and '--request-cap $CAP' in collect["run"]


def test_every_input_reaches_the_parameters_step_under_its_own_name():
    """The tests below hand the step its ``IN_*`` variables directly, so the line that fills them from the dispatch inputs is checked here: each one is the input of the same meaning, and the input exists.  (Found by the
    mutation pass: with ``IN_ZLIMIT`` or ``IN_CAP`` set to an empty text every behaviour test still passed.)"""
    inputs = yaml.safe_load(WORKFLOW.read_text())[True]["workflow_dispatch"]["inputs"]
    env = next(s for s in _steps() if s.get("id") == "par")["env"]
    want = {"IN_BEFORE": "requests_used_before", "IN_RESUME": "resume_run", "IN_ONLY": "only", "IN_ZLIMIT": "zenodo_limit", "IN_CAP": "request_cap"}
    assert {k: v for k, v in env.items() if k.startswith("IN_")} == {k: "${{ github.event.inputs." + name + " }}" for k, name in want.items()}
    assert set(want.values()) <= set(inputs)
    assert set(inputs) - set(want.values()) == {"note"}  # every other input is read by another step, none is forgotten here


@pytest.mark.parametrize("cap", ["0", "251", "-1", "abc"])
def test_a_request_cap_outside_one_to_250_is_refused_with_that_reason(tmp_path, cap):
    """Only the exit status is not enough for ``0``: the later check ``requests_used_before >= cap`` would stop it as well, with a message about a used-up cap that is not the reason."""
    code, out, text = _par(tmp_path, 0, cap=cap)
    assert code == 1 and out == {} and "request_cap" in text and "already used" not in text


@pytest.mark.parametrize("limit", [5, 6, 7, 8])
def test_only_zenodo_takes_a_limit_from_five_to_eight(tmp_path, limit):
    code, out, _ = _par(tmp_path, 201, only="zenodo", zlimit=limit)
    assert code == 0 and out == {"before": "201", "resume": "", "only": "zenodo", "zlimit": str(limit), "cap": ""}


@pytest.mark.parametrize("limit", ["", "4", "9", "0", "abc", "-5", "5.5", "5 "])
def test_only_zenodo_without_a_limit_or_with_one_outside_five_to_eight_stops_before_the_collection(tmp_path, limit):
    code, out, text = _par(tmp_path, 201, only="zenodo", zlimit=limit)
    assert code == 1 and out == {} and ("zenodo_limit" in text)


def test_a_cap_is_not_for_the_zenodo_run_and_a_limit_is_not_for_the_whole_collection_and_a_resume_is_not_for_zenodo(tmp_path):
    assert _par(tmp_path, 201, only="zenodo", zlimit=5, cap=100)[0] == 1
    assert _par(tmp_path, 100, zlimit=5)[0] == 1
    assert _par(tmp_path, 201, resume="123", only="zenodo", zlimit=5)[0] == 1
    assert _par(tmp_path, 201, only="vizier", zlimit=5)[0] == 1


@pytest.mark.parametrize("cap,before,ok", [("", 100, True), ("", 199, True), ("", 200, False), ("", 201, False), ("250", 201, True), ("250", 249, True), ("250", 250, False), ("1", 0, True), ("1", 1, False),
                                           ("0", 0, False), ("251", 0, False), ("abc", 0, False), ("-1", 0, False), ("200", 150, True)])
def test_the_request_cap_is_one_to_250_and_the_requests_used_before_must_be_below_it(tmp_path, cap, before, ok):
    code, out, _ = _par(tmp_path, before, resume="999", cap=cap)
    assert (code == 0) is ok
    if ok:
        assert out["cap"] == cap and out["before"] == str(before) and out["resume"] == "999" and out["only"] == "" and out["zlimit"] == ""


def test_the_trigger_file_gives_the_same_parameters_as_the_inputs(tmp_path):
    """A push event has no inputs: the step reads the lines of the trigger file.  Run in a scratch repository, so that the real trigger file of the branch is never touched."""
    repo = tmp_path / "repo"
    (repo / "v2" / "benchmark" / "lowlat_qso").mkdir(parents=True)
    (repo / "v2" / "benchmark" / "lowlat_qso" / "m2_list_columns_v1.json").write_text("{}")
    for argv in (["init", "-q"], ["-c", "user.name=t", "-c", "user.email=t@t", "commit", "--allow-empty", "-qm", "x"]):
        subprocess.run(["git", *argv], cwd=repo, check=True, capture_output=True)
    trigger = repo / "v2" / "benchmark" / "lowlat_qso" / "RUN_M2_COLLECT"
    trigger.write_text("requests_used_before=201\nonly=zenodo\nzenodo_limit=8\nrequest_cap=\nresume_run=\n")
    code, out, _ = _par(tmp_path, "", event="push", cwd=repo)
    assert code == 0 and out == {"before": "201", "resume": "", "only": "zenodo", "zlimit": "8", "cap": ""}
    trigger.write_text("requests_used_before=201\nresume_run=777\nrequest_cap=250\n")
    code, out, _ = _par(tmp_path, "", event="push", cwd=repo)
    assert code == 0 and out == {"before": "201", "resume": "777", "only": "", "zlimit": "", "cap": "250"}
    trigger.write_text("requests_used_before=201\nonly=zenodo\n")
    assert _par(tmp_path, "", event="push", cwd=repo)[0] == 1  # no zenodo_limit line: the run does not start
