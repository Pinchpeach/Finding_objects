"""2.62.19: the cross validation compares its predictions with the committed run object by object (CHANGED), writes them sorted, and a push run
leaves out the PULSAR and SN shards (their rows carried over, "PULSAR·SN 빠짐")."""

import importlib.util
import json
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


def _previous(tmp_path, rows, commit="prev000", carried=None):
    d = tmp_path / "previous"
    d.mkdir(exist_ok=True)
    pd.DataFrame(rows).to_csv(d / "p.csv", index=False)
    (d / "s.json").write_text(json.dumps({"status": "OK", "source_commit": commit, "carried_over": carried}))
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
    assert s["status"] == "OK" and s["changed_objects"] == 0 and s["compared_with"] == {"source_commit": "prev000", "rows": 2}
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
    assert s["carried_over"] == {"classes": ["compact|PULSAR", "phenomenon|SN"], "rows": 2, "from_source_commit": "full999"}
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
