"""2.62.19: the cross validation compares its predictions with the committed run object by object (CHANGED), writes them sorted, and a push run
leaves out the PULSAR and SN shards (their rows carried over, "PULSAR·SN 빠짐")."""

import importlib.util
import json
import re
import os
import subprocess
import sys
from pathlib import Path

import pandas as pd
import yaml

CLS = Path(__file__).resolve().parents[1]
REPO = CLS.parents[1]


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


A = _load(CLS / "aggregate_independent_truth.py", "agg_changes_test")
V = _load(CLS / "validate_independent_truth_sets.py", "val_changes_test")


def _truth_dir(tmp_path):
    d = tmp_path / "truth"
    d.mkdir(exist_ok=True)
    (d / "pn_truth.csv").write_text("truth_id,ra,dec,truth_axis,truth_class\nPN1,1.0,2.0,phenomenon,PN\n")
    (d / "truth_manifest.json").write_text(json.dumps({"schema": 1, "sets": {}}))
    return d


def _row(tid, axis="phenomenon", cls="PN", pred="PN", err=False, score=0.9):
    logs = [{"collector": "hash_pn", "status": "error" if err else "ok", "rows": 1, "seconds": 3.0}]
    return {"truth_id": tid, "axis": axis, "truth_class": cls, "predicted_class": pred, "status": "HASH_PN_CATALOG_MATCH" if pred == cls else "NO_EVIDENCE",
            "raw_score": score, "match": pred == cls, "family_match": pred == cls, "classified": pred != "UNKNOWN", "sep_arcsec": 0.1, "collectors": json.dumps(logs)}  # fmt: skip


def _shards(tmp_path, name, rows):
    d = tmp_path / name / "s"
    d.mkdir(parents=True)
    pd.DataFrame(rows).to_csv(d / "independent_truth_predictions.csv", index=False)
    return tmp_path / name


def _previous(tmp_path, rows, commit="prev000", carried=None, code=None):
    d = tmp_path / "previous"
    d.mkdir(exist_ok=True)
    pd.DataFrame(rows).to_csv(d / "p.csv", index=False)
    (d / "s.json").write_text(json.dumps({"status": "OK", "source_commit": commit, "carried_over": carried, "code_sha256": code}))
    return d / "p.csv", d / "s.json"


def test_the_predictions_are_written_in_the_order_axis_class_truth_id(tmp_path):
    rows = [_row("PN9"), _row("PN10"), _row("J1", "compact", "PULSAR", "UNKNOWN"), _row("PN2")]
    A.aggregate(_shards(tmp_path, "sh", rows), _truth_dir(tmp_path), tmp_path / "out", frozen=True)
    p = pd.read_csv(tmp_path / "out" / "independent_truth_predictions.csv")
    assert list(p.truth_id) == ["J1", "PN10", "PN2", "PN9"]  # as text: compact < phenomenon, then the ids as strings


def test_the_same_predictions_are_ok_and_one_other_prediction_is_changed_not_degraded(tmp_path):
    rows = [_row("PN1"), _row("PN2")]
    prev, st = _previous(tmp_path, [_row("PN2"), _row("PN1")])  # another order, the same predictions
    s = A.aggregate(_shards(tmp_path, "a", rows), _truth_dir(tmp_path), tmp_path / "o1", True, "new111", previous=prev, previous_status=st, code_version="2.62.19")
    assert s["status"] == "OK" and s["changed_objects"] == 0 and s["compared_with"] == {"source_commit": "prev000", "rows": 2, "code_sha256": None}
    assert len(pd.read_csv(tmp_path / "o1" / "changed_objects.csv")) == 0
    rows2 = [_row("PN1"), _row("PN2", pred="UNKNOWN")]
    s2 = A.aggregate(_shards(tmp_path, "b", rows2), _truth_dir(tmp_path), tmp_path / "o2", True, "new222", previous=prev, previous_status=st, code_version="2.62.19")
    assert s2["status"] == "CHANGED" and s2["changed_objects"] == 1 and s2["code_version"] == "2.62.19"
    c = pd.read_csv(tmp_path / "o2" / "changed_objects.csv")
    assert list(c.truth_id) == ["PN2"] and c.change.iloc[0] == "changed" and "predicted_class" in c.changed_columns.iloc[0]
    md = (tmp_path / "o2" / "INDEPENDENT_TRUTH_VALIDATION.md").read_text()
    assert "**CHANGED**" in md and "DEGRADED" not in md and "| phenomenon | PN | PN2 | changed |" in md
    assert json.loads((tmp_path / "o2" / "validation_status.json").read_text())["status"] == "CHANGED"


def test_an_archive_error_keeps_the_run_degraded_and_still_counts_the_changes(tmp_path):
    prev, st = _previous(tmp_path, [_row("PN1"), _row("PN2")])
    s = A.aggregate(_shards(tmp_path, "a", [_row("PN1", err=True, pred="UNKNOWN"), _row("PN2")]), _truth_dir(tmp_path), tmp_path / "o", True, previous=prev, previous_status=st)
    assert s["status"] == "DEGRADED" and s["changed_objects"] == 1


def test_an_object_added_or_removed_is_a_change(tmp_path):
    prev, st = _previous(tmp_path, [_row("PN1"), _row("PN2")])
    s = A.aggregate(_shards(tmp_path, "a", [_row("PN1"), _row("PN3")]), _truth_dir(tmp_path), tmp_path / "o", True, previous=prev, previous_status=st)
    c = pd.read_csv(tmp_path / "o" / "changed_objects.csv").set_index("truth_id")
    assert s["status"] == "CHANGED" and c.loc["PN2", "change"] == "removed" and c.loc["PN3", "change"] == "added"


def test_a_score_or_a_separation_that_moved_is_a_change_but_text_and_flag_spellings_are_not():
    old = pd.DataFrame([_row("PN1"), _row("PN2")])
    new = old.copy()
    new["match"] = new["match"].map(str)  # "True" read back from a CSV is the same flag
    assert V.compare_predictions(old, new).empty
    new.loc[1, "raw_score"] = 0.91
    new.loc[0, "sep_arcsec"] = float("nan")
    c = V.compare_predictions(old, new).set_index("truth_id")
    assert c.loc["PN1", "changed_columns"] == "sep_arcsec" and c.loc["PN2", "changed_columns"] == "raw_score"


def test_a_push_run_carries_the_pulsar_and_sn_rows_over_and_says_so(tmp_path):
    prev_rows = [_row("PN1"), _row("J1", "compact", "PULSAR", "UNKNOWN"), _row("SN1", "phenomenon", "SN", "UNKNOWN")]
    prev, st = _previous(tmp_path, prev_rows, commit="full999")
    s = A.aggregate(_shards(tmp_path, "a", [_row("PN1")]), _truth_dir(tmp_path), tmp_path / "o", True, "push111", previous=prev, previous_status=st,
                    excluded=("compact|PULSAR", "phenomenon|SN"))  # fmt: skip
    assert s["status"] == "OK" and s["changed_objects"] == 0  # the classes left out are not "removed"
    assert s["carried_over"] == {"classes": ["compact|PULSAR", "phenomenon|SN"], "rows": 2, "from_source_commit": "full999", "code_sha256": None}
    assert s["compared_rows"] == 1  # the carried rows are not compared (they would count as unchanged), their number is apart
    p = pd.read_csv(tmp_path / "o" / "independent_truth_predictions.csv")
    assert sorted(p.truth_id) == ["J1", "PN1", "SN1"]
    md = (tmp_path / "o" / "INDEPENDENT_TRUTH_VALIDATION.md").read_text()
    assert "PULSAR·SN 빠짐" in md and "full999" in md
    assert "PULSAR·SN 빠짐" in A.summary_md(s)
    # a second push run: the carried rows keep the commit of the run that computed them
    prev2, st2 = _previous(tmp_path, p.to_dict("records"), commit="push111", carried=s["carried_over"])
    s2 = A.aggregate(_shards(tmp_path, "b", [_row("PN1")]), _truth_dir(tmp_path), tmp_path / "o2", True, "push222", previous=prev2, previous_status=st2,
                     excluded=("compact|PULSAR", "phenomenon|SN"))  # fmt: skip
    assert s2["carried_over"]["from_source_commit"] == "full999"


def test_the_summary_names_the_state_the_code_the_compared_run_and_the_changed_objects(tmp_path):
    prev, st = _previous(tmp_path, [_row("PN1")])
    s = A.aggregate(_shards(tmp_path, "a", [_row("PN1", pred="UNKNOWN")]), _truth_dir(tmp_path), tmp_path / "o", True, "abc123", previous=prev, previous_status=st,
                    code_version="2.62.19")  # fmt: skip
    md = A.summary_md(s)
    assert "Cross validation: CHANGED" in md and "2.62.19" in md and "prev000" in md and "| phenomenon | PN | PN1 | changed |" in md


def test_the_command_line_writes_the_summary_and_prints_the_state(tmp_path):
    prev, st = _previous(tmp_path, [_row("PN1")])
    sh = _shards(tmp_path, "a", [_row("PN1", pred="UNKNOWN")])
    r = subprocess.run([sys.executable, str(CLS / "aggregate_independent_truth.py"), "--shards", str(sh), "--truth-dir", str(_truth_dir(tmp_path)), "--out", str(tmp_path / "o"),
                        "--frozen", "true", "--previous", str(prev), "--previous-status", str(st), "--exclude", "", "--summary-md", str(tmp_path / "s.md")],
                       capture_output=True, text=True)  # fmt: skip
    assert r.returncode == 0, r.stderr
    assert "state=CHANGED" in r.stdout and (tmp_path / "s.md").read_text().startswith("### Cross validation: CHANGED")
    assert "_changes" not in json.loads((tmp_path / "o" / "validation_status.json").read_text())


def _shard_step():
    y = yaml.safe_load((REPO / ".github" / "workflows" / "v2_scientific_cross_validation.yml").read_text())
    return next(s for s in y["jobs"]["prepare"]["steps"] if s.get("id") == "shards"), y


def test_a_push_run_leaves_out_pulsar_and_sn_and_a_dispatch_or_the_weekly_run_does_every_class(tmp_path):
    step, y = _shard_step()
    script = step["run"].split("<<'PY' >> \"$GITHUB_OUTPUT\"\n", 1)[1].rsplit("PY", 1)[0]
    got = {}
    for event in ("push", "workflow_dispatch", "schedule"):
        env = dict(os.environ, EVENT=event, ALL=step["env"]["ALL"])
        out = subprocess.run([sys.executable, "-c", script], env=env, capture_output=True, text=True, check=True).stdout
        kv = dict(line.split("=", 1) for line in out.strip().splitlines())
        got[event] = ([s["class"] for s in json.loads(kv["shards"])], kv["excluded"])
    assert got["push"] == (["RGB", "AGB", "RR_LYRAE", "CEPHEID", "MIRA", "LPV", "PN"], "compact|PULSAR phenomenon|SN")
    assert len(got["workflow_dispatch"][0]) == 9 and got["workflow_dispatch"][1] == "" and got["schedule"] == got["workflow_dispatch"]
    on = y.get("on", y.get(True))
    assert "schedule" in on and on["push"]["branches"] == ["main"]
    assert y["jobs"]["validate-shard"]["strategy"]["matrix"]["include"] == "${{ fromJSON(needs.prepare.outputs.shards) }}"


def test_a_changed_run_is_committed_and_a_degraded_one_is_not():
    y = yaml.safe_load((REPO / ".github" / "workflows" / "v2_scientific_cross_validation.yml").read_text())
    steps = {s.get("name", ""): s for s in y["jobs"]["aggregate"]["steps"]}
    commit = next(s for n, s in steps.items() if n.startswith("Commit validation products"))
    assert "'CHANGED'" in commit["if"] and "'OK'" in commit["if"]
    degraded = next(s for n, s in steps.items() if n.startswith("DEGRADED run"))
    assert "== 'DEGRADED'" in degraded["if"]


def test_the_same_code_with_other_predictions_is_drifted_and_other_code_is_changed(tmp_path):
    """Review of 2.62.19: the reference must not follow the state of the archives silently (the models.json problem before 2.62.0)."""
    prev, st = _previous(tmp_path, [_row("PN1"), _row("PN2")], code="c0de")
    rows = [_row("PN1"), _row("PN2", pred="UNKNOWN")]
    same = A.aggregate(_shards(tmp_path, "a", rows), _truth_dir(tmp_path), tmp_path / "o1", True, previous=prev, previous_status=st, code_hash="c0de")
    assert same["status"] == "DRIFTED" and same["code_compared"] == "same" and same["changed_objects"] == 1
    md = (tmp_path / "o1" / "INDEPENDENT_TRUTH_VALIDATION.md").read_text()
    assert "**DRIFTED**" in md and "Not committed" in md and "DEGRADED" not in md
    other = A.aggregate(_shards(tmp_path, "b", rows), _truth_dir(tmp_path), tmp_path / "o2", True, previous=prev, previous_status=st, code_hash="beef")
    assert other["status"] == "CHANGED" and other["code_compared"] == "different" and other["compared_with"]["code_sha256"] == "c0de"
    unchanged = A.aggregate(_shards(tmp_path, "c", [_row("PN1"), _row("PN2")]), _truth_dir(tmp_path), tmp_path / "o3", True, previous=prev, previous_status=st,
                            code_hash="c0de")  # fmt: skip
    assert unchanged["status"] == "OK"
    prev_unknown, st_unknown = _previous(tmp_path, [_row("PN1"), _row("PN2")])  # a run before 2.62.19 has no code hash
    unknown = A.aggregate(_shards(tmp_path, "d", rows), _truth_dir(tmp_path), tmp_path / "o4", True, previous=prev_unknown, previous_status=st_unknown, code_hash="c0de")
    assert unknown["status"] == "CHANGED" and unknown["code_compared"] == "unknown"
    assert "code same (c0de -> c0de)" in A.summary_md(same)


def test_a_change_of_carried_classes_is_weighed_against_the_code_that_computed_them(tmp_path):
    """Codex review of 2.62.19: a code change merged by a push run (PULSAR carried over from the run of code H1) then a weekly run of the same new
    code H2.  The weekly run's PULSAR change was made by H2, not by the archives: CHANGED, not DRIFTED.  A change of a class the push run did
    compute (PN) under the same H2 is still drift."""
    psr = lambda pred="PULSAR": _row("J1", "compact", "PULSAR", pred)  # noqa: E731
    full = [_row("PN1"), psr()]
    prev, st = _previous(tmp_path, full, commit="full_h1", code="h1")
    push = A.aggregate(_shards(tmp_path, "push", [_row("PN1")]), _truth_dir(tmp_path), tmp_path / "o_push", True, "push_h2", previous=prev, previous_status=st,
                       excluded=("compact|PULSAR",), code_hash="h2")  # fmt: skip
    assert push["status"] == "OK" and push["code_compared"] == "different"
    assert push["carried_over"]["code_sha256"] == "h1" and push["carried_over"]["from_source_commit"] == "full_h1"
    # a second push run of h2 carries them again: still the code that computed them
    p_push = pd.read_csv(tmp_path / "o_push" / "independent_truth_predictions.csv").to_dict("records")
    prev2, st2 = _previous(tmp_path, p_push, commit="push_h2", carried=push["carried_over"], code="h2")
    push2 = A.aggregate(_shards(tmp_path, "push2", [_row("PN1")]), _truth_dir(tmp_path), tmp_path / "o_push2", True, "push2_h2", previous=prev2,
                        previous_status=st2, excluded=("compact|PULSAR",), code_hash="h2")  # fmt: skip
    assert push2["carried_over"]["code_sha256"] == "h1"
    # the weekly run of h2: the PULSAR prediction that h2 makes differs from h1's
    prev3, st3 = _previous(tmp_path, p_push, commit="push2_h2", carried=push2["carried_over"], code="h2")
    weekly = A.aggregate(_shards(tmp_path, "weekly", [_row("PN1"), psr("UNKNOWN")]), _truth_dir(tmp_path), tmp_path / "o_weekly", True, "weekly_h2",
                         previous=prev3, previous_status=st3, code_hash="h2")  # fmt: skip
    assert weekly["status"] == "CHANGED" and weekly["code_compared"] == "same" and weekly["drifted_objects"] == 0
    assert weekly["code_compared_carried"] == {"classes": ["compact|PULSAR"], "code_sha256": "h1", "compared": "different"}
    ch = pd.read_csv(tmp_path / "o_weekly" / "changed_objects.csv")
    assert list(ch.truth_id) == ["J1"] and list(ch.code_compared) == ["different"]
    assert "weighed against the code that computed them (h1: different)" in A.summary_md(weekly)
    # the same weekly run with PN changed too: PN was computed by h2 in the push run, so that change is drift and the run is DRIFTED
    drift = A.aggregate(_shards(tmp_path, "weekly2", [_row("PN1", pred="UNKNOWN"), psr("UNKNOWN")]), _truth_dir(tmp_path), tmp_path / "o_weekly2", True,
                        "weekly2_h2", previous=prev3, previous_status=st3, code_hash="h2")  # fmt: skip
    assert drift["status"] == "DRIFTED" and drift["drifted_objects"] == 1 and drift["changed_objects"] == 2


def test_the_code_hash_follows_the_code_not_the_tests_the_products_or_the_docs(tmp_path):
    v2 = tmp_path / "v2"
    for f, text in {"Get_data/c.py": "x = 1", "Preprocess/s.py": "y", "Classifier/calibration/models.json": "{}", "Classifier/tests/t.py": "t",
                    "Classifier/validation/independent_truth/p.csv": "a", "Classifier/README.md": "doc", "pipeline.py": "p"}.items():  # fmt: skip
        (v2 / f).parent.mkdir(parents=True, exist_ok=True)
        (v2 / f).write_text(text)
    h, n = A.code_sha256(v2)
    assert n == 4  # c.py, s.py, models.json, pipeline.py
    for f in ("Classifier/tests/t.py", "Classifier/validation/independent_truth/p.csv", "Classifier/README.md"):
        (v2 / f).write_text("changed")
        assert A.code_sha256(v2)[0] == h, f
    (v2 / "Classifier/calibration/models.json").write_text('{"a": 1}')
    assert A.code_sha256(v2)[0] != h


def _workflow_commits() -> list[tuple[str, str]]:
    """(workflow, path) for every ``git add`` of every workflow, with ``$VAR`` taken from the job's and the step's ``env`` and cut at the first part
    that is only known at run time (``${{ github.run_id }}``, a shell variable): what a bot may commit without a review."""
    out = []
    for wf in sorted((REPO / ".github" / "workflows").glob("*.yml")):
        y = yaml.safe_load(wf.read_text())
        for job in y.get("jobs", {}).values():
            for step in job.get("steps", []):
                env = {**job.get("env", {}), **step.get("env", {})}
                for line in str(step.get("run", "")).splitlines():
                    m = re.match(r"\s*(?:\[ -d [^\]]+\] && )?git add (.*)", line.split(" #")[0])
                    if not m:
                        continue
                    for tok in m.group(1).replace(";", " ").replace("||", " ").split():
                        tok = tok.strip("\"'")
                        if tok.startswith("-") or tok == "true":
                            continue
                        tok = re.sub(r"\$\{?(\w+)\}?", lambda v: str(env.get(v.group(1), "\x00")), tok)
                        tok = tok.split("${{")[0].split("\x00")[0]
                        if tok.startswith("v2/"):
                            out.append((wf.name, tok))
    return out


def test_no_file_a_workflow_commits_is_in_the_code_hash_but_the_frozen_truth_list():
    """A bot commit (no review) must not change the code hash, or an archive drift in the same week passes as CHANGED and is committed.  The one
    exception is the cross validation's own frozen truth list (``Classifier/truth/fixed``, committed by ``v2_commit_frozen_truth.yml`` after two
    identical freezes): a new list is a new set of objects, which the next run must take as its reference."""
    v2 = REPO / "v2"
    files = []
    for d in A.CODE_DIRS:
        for f in sorted((v2 / d).rglob("*")):
            rel = f.relative_to(v2)
            if f.is_file() and f.suffix in A.CODE_SUFFIXES and not any(p in A.NOT_CODE for p in rel.parts[1:-1]) and rel.as_posix() not in A.NOT_CODE_FILES:
                files.append("v2/" + rel.as_posix())
    assert len(files) == A.code_sha256(v2)[1] - len(list(v2.glob("*.py")))
    commits = _workflow_commits()
    assert any(p.startswith("v2/Classifier/wd_hr_gates_gaia_regenerated/") for _, p in commits), "the scan should resolve $NEW_DIR"
    assert any(p == "v2/Classifier/star_diverse_validation/inputs" for _, p in commits), "the scan should resolve $IN"
    bad = sorted({(wf, f) for wf, p in commits for f in files if (f == p or f.startswith(p.rstrip("/") + "/")) and not f.startswith("v2/Classifier/truth/fixed/")})
    assert not bad, "\n".join(f"{wf}: {f}" for wf, f in bad)


def test_a_drifted_run_is_uploaded_with_a_warning_not_committed():
    y = yaml.safe_load((REPO / ".github" / "workflows" / "v2_scientific_cross_validation.yml").read_text())
    steps = {s.get("name", ""): s for s in y["jobs"]["aggregate"]["steps"]}
    commit = next(s for n, s in steps.items() if n.startswith("Commit validation products"))
    assert "DRIFTED" not in commit["if"]
    drifted = next(s for n, s in steps.items() if n.startswith("DRIFTED run"))
    assert "== 'DRIFTED'" in drifted["if"] and "::warning::" in drifted["run"]
    upload = next(s for s in y["jobs"]["aggregate"]["steps"] if s.get("with", {}).get("name") == "degraded-validation-products")
    assert "'DRIFTED'" in upload["if"] and "'DEGRADED'" in upload["if"]
