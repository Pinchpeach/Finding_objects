"""benchmark/e7b_collect.py: the stage-4 collection of one field under the request cap (E7b lock, section A3).

A fake ``pipeline.py`` / ``independent_truth_field.py`` stands in for the archives: it reads ``V2_HTTP_CAP`` and ``V2_HTTP_CAP_FILE`` like the real throttle, writes its summary line (or not),
exits 87 at the cap (or not), and writes the work files the tool needs.  What is pinned:

* the cap of every call is the field's cap minus what the earlier calls sent; with nothing left the next call is not run;
* the sent count comes from the summary lines; a call without its own line counts at its cap (exit 87, crash, kill, timeout, and exit 0 without a line);
* exit 87, another non-zero exit, a timeout, a missing line, a collector in error/timeout all make the field incomplete, and an incomplete field leaves ``incomplete.json`` and nothing else;
* the identity check runs before every call, in the call's environment, against an expected-values file made for the call's cap, and a failure stops the field (exit 4);
* the environment of a call has no inherited ``V2_*``, a fresh cache directory, and only the call's own variables;
* method A and method B make the calls the lock names, with the skip lists the lock names;
* the tool prints no class counts.
"""

from __future__ import annotations

import ast
import gzip
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

V2 = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(V2 / "benchmark"))
import e7b_collect as E  # noqa: E402

FAKE = r'''
import gzip, json, os, sys, time
from pathlib import Path

argv = sys.argv[1:]
state_path = Path(os.environ["FAKE_STATE"])
state = json.loads(state_path.read_text())
env = {k: v for k, v in os.environ.items() if k.startswith("V2_") or k == "XDG_CACHE_HOME"}
if argv[:1] == ["compact"]:
    state["log"].append({"kind": "compact", "argv": argv, "env": env})
    state_path.write_text(json.dumps(state))
    if state.get("compact_exit"):
        sys.exit(state["compact_exit"])
    if state.get("compact_skip"):
        sys.exit(0)
    out = Path(argv[5]); out.mkdir(parents=True, exist_ok=True)
    with gzip.open(out / "objects_blind.csv.gz", "wt") as fh:
        fh.write("object_id,primary_class\n1,STAR\n")
    (out / "objects_blind_coverage.json").write_text("{}")
    sys.exit(0)
i = state["i"]
state["i"] += 1
beh = state["plan"][i] if i < len(state["plan"]) else {}
kind = "truth" if argv[:1] == ["truth"] else ("blind" if "--raw-dir" in argv else "collect")
rawlist = sorted(os.listdir(argv[argv.index("--raw-dir") + 1])) if kind == "blind" else None
state["log"].append({"kind": kind, "argv": argv, "env": env, "raw_files": rawlist, "cwd": os.getcwd()})
state_path.write_text(json.dumps(state))
print("QSO: 123 objects, STAR: 456")  # a class count the driver must never print
cap = int(os.environ.get("V2_HTTP_CAP", "0") or 0)
sent, code, stopped = beh.get("sent", 0), beh.get("exit", 0), beh.get("force_stopped", False)
if cap and sent > cap:
    sent, stopped, code = cap, True, 87
if beh.get("overreport"):
    sent = cap + 5
if beh.get("sleep"):
    time.sleep(beh["sleep"])
if cap and beh.get("line", True):
    with open(os.environ["V2_HTTP_CAP_FILE"], "a") as fh:
        fh.write(json.dumps({"pid": os.getpid() + beh.get("pid_offset", 0), "cap": cap, "sent": sent, "stopped": stopped, "by_host": {"vizier": sent}}) + "\n")
        if beh.get("torn"):
            fh.write('{"pid": 1, "sen')
if kind == "truth":
    out = Path(argv[4]); out.mkdir(parents=True, exist_ok=True); (out / "t.csv").write_text("a\n1\n")
elif beh.get("write_work", True) and not stopped and code in (0,):
    w = Path(argv[argv.index("--work") + 1]); w.mkdir(parents=True, exist_ok=True)
    for n in ("evidence.csv", "features.csv", "classified_objects.csv", "integrated_objects.csv"):
        (w / n).write_text("object_id,x\n1,2\n")
    if kind == "collect":
        raw = w / "raw" / "tag"; raw.mkdir(parents=True)
        if beh.get("second_raw"):
            (w / "raw" / "tag2").mkdir()
        for n in beh.get("raw_files", ["gaia_tag.csv", "lamost_spectroscopy_tag.csv", "ned_tag.csv", "simbad_tag.csv", "desi_legacy_surveys_tag.csv", "search.json"]):
            (raw / n).write_text("a\n1\n")
        if beh.get("summary", True):
            rows = beh.get("statuses", {"gaia": "ok", "ned": "empty", "bzcat": "outside_footprint"})
            (raw / "collection_summary_tag.csv").write_text("collector,status\n" + "".join(f"{k},{v}\n" for k, v in rows.items()))
if beh.get("no_evidence"):
    (Path(argv[argv.index("--work") + 1]) / "evidence.csv").unlink()
sys.exit(code)
'''

IDENT = r'''
import argparse, json, os, sys
ap = argparse.ArgumentParser(); ap.add_argument("--cstar"); ap.add_argument("--expect-effective"); ap.add_argument("--out-json"); a = ap.parse_args()
exp = json.load(open(a.expect_effective)); exp = exp.get("effective", exp)
cap = os.environ.get("V2_HTTP_CAP")
got = int(cap) if cap else None
problems = []
if exp.get("HTTP_CAP") != got:
    problems.append(f"HTTP_CAP read {got}, expected {exp.get('HTTP_CAP')}")
if os.environ.get("FAKE_IDENT_FAIL_CAP") == cap:
    problems.append("forced failure")
json.dump({"cap_read": got, "cstar": a.cstar, "problems": problems, "xdg": os.environ.get("XDG_CACHE_HOME")}, open(a.out_json, "w"))
sys.exit(1 if problems else 0)
'''

CSTAR = "d6de991dd12038608a70f648a085b163a998b7c3"


@pytest.fixture(autouse=True)
def no_run_info_cost(monkeypatch, request):
    """run_info starts a fresh interpreter (about a second); only the test that asks for ``real_run_info`` keeps the real record."""
    if "real_run_info" in request.fixturenames:
        return

    def stub(a, input_names="auto", t0=None, note="", status="ok", env=None, out_name="out", **kw):
        (getattr(a, out_name) / "run_info.json").write_text(json.dumps({"note": note, "env": env, **{k: v for k, v in kw.items() if k == "extra"}}))

    monkeypatch.setattr(E.RI, "write_args", stub)


class Run:
    def __init__(self, tmp_path, monkeypatch):
        self.tmp, self.mp = tmp_path, monkeypatch
        self.fake, self.ident = tmp_path / "fake.py", tmp_path / "ident.py"
        self.fake.write_text(FAKE)
        self.ident.write_text(IDENT)
        self.state = tmp_path / "state.json"
        self.fj = tmp_path / "field.json"
        self.fj.write_text(json.dumps({"ra": 353.67, "dec": -24.66, "radius_arcmin": 12.0, "n_objects": 5}))
        self.exp = tmp_path / "collect.json"
        self.exp.write_text(json.dumps({"effective": {"C1B": True, "HTTP_CAP": 999}}))
        self.out, self.scratch = tmp_path / "out", tmp_path / "scratch"
        monkeypatch.setenv("FAKE_STATE", str(self.state))

    def go(self, method, plan, cap=105, extra=(), compact_exit=0, compact_skip=False):
        self.state.write_text(json.dumps({"i": 0, "plan": plan, "log": [], "compact_exit": compact_exit, "compact_skip": compact_skip}))
        argv = ["--method", method, "--field", "bsgp_354m25", "--field-json", str(self.fj), "--cap", str(cap), "--cstar", CSTAR, "--expected", str(self.exp), "--scratch", str(self.scratch),
                "--out", str(self.out), "--pipeline", str(self.fake), "--truth-tool", str(self.fake), "--identity-tool", str(self.ident), *extra]
        return E.main(argv)

    @property
    def log(self):
        return json.loads(self.state.read_text())["log"]

    def calls(self, *kinds):
        return [c for c in self.log if c["kind"] in (kinds or ("truth", "collect", "blind"))]

    def files(self):
        return sorted(p.relative_to(self.out).as_posix() for p in self.out.rglob("*") if p.is_file())

    def report(self, name="collect_report.json"):
        return json.loads((self.out / name).read_text())


@pytest.fixture()
def run(tmp_path, monkeypatch):
    return Run(tmp_path, monkeypatch)


def cap_of(call):
    return int(call["env"]["V2_HTTP_CAP"])


# ----------------------------------------------------------------------------------------------------------------------
# method B: one call
# ----------------------------------------------------------------------------------------------------------------------
def test_method_b_is_one_pipeline_call_with_the_blind_skip_list_and_the_field_cap(run, capsys):
    code = run.go("B", [{"sent": 40}], cap=105)
    assert code == 0
    [c] = run.calls()
    assert c["kind"] == "collect" and cap_of(c) == 105
    assert c["env"]["V2_SKIP_COLLECTORS"] == "blind"
    assert c["argv"][c["argv"].index("--ra") + 1] == "353.67" and c["argv"][c["argv"].index("--radius") + 1] == "12.0"
    assert c["argv"][c["argv"].index("--work") + 1] == str(run.scratch / "field")
    assert "--retry-failed" not in c["argv"] and "--raw-dir" not in c["argv"]
    assert c["cwd"] == str(E.REPO)  # run from the repository root, like the stored workflows
    rep = run.report()
    assert rep["status"] == "complete" and rep["sent_total"] == 40 and rep["calls"][0]["cap"] == 105 and rep["calls"][0]["basis"] == "summary_line"
    assert run.files() == sorted(["caps/collect.jsonl", "collect_report.json", "collection_summary.csv", "evidence.csv.gz", "expected/collect.json", "field_used.json", "identity/collect.json",
                                  "objects_blind.csv.gz", "objects_blind_coverage.json", "run_info.json"])
    with gzip.open(run.out / "evidence.csv.gz", "rt") as fh:
        assert fh.read() == "object_id,x\n1,2\n"
    assert json.loads((run.out / "expected" / "collect.json").read_text())["effective"]["HTTP_CAP"] == 105
    assert "complete" in capsys.readouterr().out


def test_the_environment_of_a_call_has_no_inherited_v2_variables_and_a_fresh_cache(run, monkeypatch):
    monkeypatch.setenv("V2_LS_BANDS", "prior_zr,rchain_clean")
    monkeypatch.setenv("V2_CACHE", "0")
    monkeypatch.setenv("V2_HTTP_CAP", "7")
    monkeypatch.setenv("XDG_CACHE_HOME", "/somewhere/else")
    assert run.go("B", [{"sent": 3}]) == 0
    [c] = run.calls()
    assert sorted(k for k in c["env"] if k.startswith("V2_")) == ["V2_HTTP_CAP", "V2_HTTP_CAP_FILE", "V2_SKIP_COLLECTORS"]
    assert c["env"]["V2_HTTP_CAP"] == "105"
    assert c["env"]["V2_HTTP_CAP_FILE"] == str(run.scratch / "caps" / "collect.jsonl")
    assert c["env"]["XDG_CACHE_HOME"] == str(run.scratch / "xdg")
    assert json.loads((run.out / "identity" / "collect.json").read_text())["xdg"] == str(run.scratch / "xdg")  # the identity check ran in the same environment


def test_a_complete_field_keeps_the_work_files_named_by_keep(run):
    assert run.go("B", [{"sent": 3}], extra=["--keep", "features.csv, integrated_objects.csv"]) == 0
    assert "kept/features.csv.gz" in run.files() and "kept/integrated_objects.csv.gz" in run.files()
    assert run.report()["keep"] == ["features.csv", "integrated_objects.csv"]


def test_the_products_are_gzipped_deterministically(tmp_path, monkeypatch):
    import itertools
    import time

    ticks = itertools.count(1_700_000_000)
    monkeypatch.setattr(time, "time", lambda: next(ticks))  # a header with the time would differ between two copies
    src = tmp_path / "s.csv"
    src.write_text("a,b\n1,2\n" * 100)
    E.gzip_copy(src, tmp_path / "a.gz")
    E.gzip_copy(src, tmp_path / "sub" / "b.gz")
    assert (tmp_path / "a.gz").read_bytes() == (tmp_path / "sub" / "b.gz").read_bytes()
    assert gzip.decompress((tmp_path / "a.gz").read_bytes()) == src.read_bytes()


# ----------------------------------------------------------------------------------------------------------------------
# method A: three calls, one cap for all of them
# ----------------------------------------------------------------------------------------------------------------------
def test_method_a_runs_truth_collect_and_the_blind_rerun_with_the_remaining_cap_each(run):
    assert run.go("A", [{"sent": 20}, {"sent": 50}, {"sent": 0}], cap=158) == 0
    truth, collect, blind = run.calls()
    assert [c["kind"] for c in (truth, collect, blind)] == ["truth", "collect", "blind"]
    assert [cap_of(c) for c in (truth, collect, blind)] == [158, 138, 88]
    assert truth["argv"][:5] == ["truth", "353.67", "-24.66", "40", str(run.scratch / "truth")]
    assert collect["env"]["V2_SKIP_COLLECTORS"] == "ned"
    assert "V2_SKIP_COLLECTORS" not in truth["env"] and "V2_SKIP_COLLECTORS" not in blind["env"]
    assert "--raw-dir" in blind["argv"] and blind["argv"][blind["argv"].index("--work") + 1] == str(run.scratch / "blind")
    assert run.report()["sent_total"] == 70
    for call, cap in zip(("truth", "collect", "blind_rerun"), (158, 138, 88)):  # an expected-values file made for each call's cap
        assert json.loads((run.out / "expected" / f"{call}.json").read_text())["effective"]["HTTP_CAP"] == cap
        assert json.loads((run.out / "identity" / f"{call}.json").read_text())["cap_read"] == cap


def test_the_blind_rerun_gets_the_raw_files_minus_the_spectroscopic_and_literature_ones(run):
    assert run.go("A", [{"sent": 1}, {"sent": 1}, {"sent": 0}], cap=158) == 0
    blind = run.calls("blind")[0]
    # like the stored workflow's `for f in "$raw"*.csv` loop: search.json is not a csv, lamost/ned/simbad are dropped, the collection summary (a csv) is copied along
    assert blind["raw_files"] == ["collection_summary_tag.csv", "desi_legacy_surveys_tag.csv", "gaia_tag.csv"]


def test_the_label_table_of_method_a_comes_from_the_blind_rerun_and_the_summary_from_the_collection(run):
    assert run.go("A", [{"sent": 1}, {"sent": 1}, {"sent": 0}], cap=158) == 0
    [compact] = [c for c in run.log if c["kind"] == "compact"]
    assert compact["argv"][1] == str(run.scratch / "blind") and compact["argv"][-1] == "objects_blind"
    assert "V2_HTTP_CAP" not in compact["env"]  # offline: no cap
    assert run.report()["final_work"] == "blind"


def test_method_b_compacts_its_own_work_folder(run):
    assert run.go("B", [{"sent": 1}]) == 0
    [compact] = [c for c in run.log if c["kind"] == "compact"]
    assert compact["argv"][1] == str(run.scratch / "field")


def test_the_cap_exhausted_by_the_first_call_stops_the_field_before_the_next_call(run):
    code = run.go("A", [{"sent": 158}, {"sent": 5}, {"sent": 0}], cap=158)
    assert code == 3
    assert len(run.calls()) == 1  # truth only
    rep = run.report("incomplete.json")
    assert rep["status"] == "incomplete" and rep["sent_total"] == 158
    assert any("no request left for the call 'collect'" in r for r in rep["reasons"])


def test_the_second_call_gets_what_the_first_left(run):
    assert run.go("A", [{"sent": 100}, {"sent": 10}, {"sent": 0}], cap=158) == 0
    assert [cap_of(c) for c in run.calls()] == [158, 58, 48]


# ----------------------------------------------------------------------------------------------------------------------
# incomplete fields
# ----------------------------------------------------------------------------------------------------------------------
def only_incomplete(run):
    assert run.files() == ["incomplete.json"]


def test_exit_87_at_the_cap_makes_the_field_incomplete_and_leaves_only_incomplete_json(run):
    assert run.go("B", [{"sent": 500}], cap=105) == 3
    only_incomplete(run)
    rep = run.report("incomplete.json")
    assert rep["status"] == "incomplete" and rep["sent_total"] == 105
    call = rep["calls"][0]
    assert call["exit_code"] == 87 and call["stopped"] is True and call["summary_lines"][0]["sent"] == 105 and call["by_host"] == {"vizier": 105}
    assert any("stopped at its request cap 105" in r for r in rep["reasons"])


def test_a_later_call_is_not_run_after_an_incomplete_one(run):
    assert run.go("A", [{"sent": 10}, {"sent": 999}, {"sent": 0}], cap=158) == 3
    assert [c["kind"] for c in run.calls()] == ["truth", "collect"]  # no blind rerun
    assert run.report("incomplete.json")["sent_total"] == 10 + 148


def test_exit_87_without_a_summary_line_counts_at_the_calls_cap(run):
    assert run.go("B", [{"sent": 3, "exit": 87, "line": False}], cap=105) == 3
    call = run.report("incomplete.json")["calls"][0]
    assert call["sent"] == 105 and call["basis"] == "assumed_cap_no_summary_line" and call["summary_lines"] == []
    assert run.report("incomplete.json")["sent_total"] == 105
    assert any("stopped at its request cap 105 (exit 87)" in x for x in run.report("incomplete.json")["reasons"])


def test_a_crash_without_a_line_counts_at_the_cap_and_with_a_line_at_what_it_reports(run):
    assert run.go("B", [{"sent": 3, "exit": 1, "line": False}], cap=105) == 3
    r = run.report("incomplete.json")
    assert r["sent_total"] == 105 and any("ended with exit 1" in x for x in r["reasons"])
    assert not any("no summary line" in x or "left no summary" in x for x in r["reasons"])  # one cause is named once, with its own words
    run.out.joinpath("incomplete.json").unlink()
    shutil.rmtree(run.scratch)
    assert run.go("B", [{"sent": 30, "exit": 1}], cap=105) == 3
    r = run.report("incomplete.json")
    assert r["sent_total"] == 30 and r["calls"][0]["basis"] == "summary_line"


def test_exit_0_without_a_summary_line_is_incomplete_and_counted_at_the_cap(run):
    assert run.go("B", [{"sent": 3, "line": False}], cap=105) == 3
    r = run.report("incomplete.json")
    assert r["sent_total"] == 105 and any("no summary line" in x for x in r["reasons"])
    only_incomplete(run)


def test_a_line_of_another_process_is_not_the_calls_own_line(run):
    assert run.go("B", [{"sent": 3, "pid_offset": 12345}], cap=105) == 3
    c = run.report("incomplete.json")["calls"][0]
    assert c["basis"] == "assumed_cap_no_summary_line" and c["sent"] == 105


def test_a_torn_last_line_is_counted_as_unreadable_and_the_readable_line_counts(run):
    assert run.go("B", [{"sent": 12, "torn": True}], cap=105) == 0
    c = run.report()["calls"][0]
    assert c["sent"] == 12 and c["unreadable_summary_lines"] == 1


@pytest.mark.parametrize("status", ["error", "timeout"])
def test_a_collector_in_error_or_timeout_makes_the_field_incomplete(run, status):
    assert run.go("B", [{"sent": 5, "statuses": {"gaia": "ok", "vizier": status}}]) == 3
    r = run.report("incomplete.json")
    assert r["collectors_failed"] == {"vizier": status} and any("collectors ended in error/timeout" in x for x in r["reasons"])
    only_incomplete(run)


@pytest.mark.parametrize("status", ["ok", "empty", "outside_footprint"])
def test_other_collector_states_are_not_incomplete(run, status):
    assert run.go("B", [{"sent": 5, "statuses": {"gaia": status}}]) == 0


def test_no_collection_summary_is_incomplete(run):
    assert run.go("B", [{"sent": 5, "summary": False}]) == 3
    assert any("no collection_summary" in x for x in run.report("incomplete.json")["reasons"])


def test_a_call_that_hangs_is_killed_at_the_timeout_and_counted_at_its_cap(run):
    assert run.go("B", [{"sent": 5, "sleep": 30}], cap=105, extra=["--call-timeout-minutes", "0.03"]) == 3
    c = run.report("incomplete.json")["calls"][0]
    assert c["timed_out"] is True and c["exit_code"] is None and c["sent"] == 105
    reasons = run.report("incomplete.json")["reasons"]
    assert any("timed out after 2 s" in x for x in reasons) and not any("ended with exit" in x or "no summary" in x for x in reasons)
    assert c["seconds"] < 15  # the whole process group was killed, not waited for


def test_a_missing_stage_4_table_or_label_table_is_incomplete(run):
    assert run.go("B", [{"sent": 5, "no_evidence": True}]) == 3
    assert any("no evidence.csv" in x for x in run.report("incomplete.json")["reasons"])
    run.out.joinpath("incomplete.json").unlink()
    shutil.rmtree(run.scratch)
    assert run.go("B", [{"sent": 5}], compact_exit=2) == 3
    assert any("label table could not be made" in x for x in run.report("incomplete.json")["reasons"])
    only_incomplete(run)


def test_a_kept_file_that_is_missing_does_not_make_the_field_incomplete(run):
    assert run.go("B", [{"sent": 5}], extra=["--keep", "likelihood_vectors.csv,features.csv"]) == 0
    rep = run.report()
    assert rep["status"] == "complete" and rep["reasons"] == []
    assert rep["keep_missing"] == ["likelihood_vectors.csv"] and rep["keep_failed"] == []
    assert "kept/features.csv.gz" in run.files() and "kept/likelihood_vectors.csv.gz" not in run.files()
    assert "evidence.csv.gz" in run.files() and "objects_blind.csv.gz" in run.files() and "incomplete.json" not in run.files()


def test_a_kept_file_that_cannot_be_copied_is_written_down_and_leaves_no_partial_file(run, monkeypatch):
    real = E.gzip_copy

    def flaky(src, dst):
        if "kept" in Path(dst).parts:
            Path(dst).parent.mkdir(parents=True, exist_ok=True)
            Path(dst).write_bytes(b"half")  # a partial file that must not stay
            raise OSError("no space left on device")
        return real(src, dst)

    monkeypatch.setattr(E, "gzip_copy", flaky)
    assert run.go("B", [{"sent": 5}], extra=["--keep", "features.csv"]) == 0
    rep = run.report()
    assert rep["status"] == "complete" and rep["keep_missing"] == []
    assert len(rep["keep_failed"]) == 1 and rep["keep_failed"][0].startswith("features.csv: OSError")
    assert not any(f.startswith("kept/") for f in run.files()) and "evidence.csv.gz" in run.files()


def test_an_internal_error_still_writes_down_the_requests_already_sent(run):
    # the blind raw folder cannot be made when the collection left two raw folders
    assert run.go("A", [{"sent": 7}, {"sent": 9}, {"sent": 0}], cap=158) == 0  # the normal case first
    shutil.rmtree(run.out)
    shutil.rmtree(run.scratch)
    orig = E.build_calls

    def broken(method, a, dirs):
        calls = orig(method, a, dirs)
        calls[2].prepare = lambda: (_ for _ in ()).throw(RuntimeError("boom"))
        return calls

    run.mp.setattr(E, "build_calls", broken)
    assert run.go("A", [{"sent": 7}, {"sent": 9}, {"sent": 0}], cap=158) == 1
    r = run.report("incomplete.json")
    assert r["status"] == "failed" and r["sent_total"] == 16 and any("internal error" in x and "boom" in x for x in r["reasons"])
    only_incomplete(run)


# ----------------------------------------------------------------------------------------------------------------------
# the identity check
# ----------------------------------------------------------------------------------------------------------------------
def test_an_identity_failure_before_a_call_stops_the_field_and_keeps_what_was_sent(run, monkeypatch):
    monkeypatch.setenv("FAKE_IDENT_FAIL_CAP", "138")  # the second call of method A
    assert run.go("A", [{"sent": 20}, {"sent": 5}, {"sent": 0}], cap=158) == 4
    assert [c["kind"] for c in run.calls()] == ["truth"]  # the collection never ran
    r = run.report("incomplete.json")
    assert r["status"] == "identity_failed" and r["sent_total"] == 20
    assert r["calls"][-1]["identity_exit"] == 1 and any("code-identity check before the call 'collect' failed" in x for x in r["reasons"])
    only_incomplete(run)


def test_a_wrong_expected_cap_in_the_committed_file_does_not_matter_but_a_different_read_value_does(run):
    # the committed file says 999; the tool writes the file of the call (105): the check passes because it compares the call's own value
    assert run.go("B", [{"sent": 1}], cap=105) == 0


def test_the_identity_check_failing_on_the_first_call_runs_nothing(run, monkeypatch):
    monkeypatch.setenv("FAKE_IDENT_FAIL_CAP", "105")
    assert run.go("B", [{"sent": 1}], cap=105) == 4
    assert run.calls() == []
    assert run.report("incomplete.json")["sent_total"] == 0


def test_expected_for_replaces_only_the_cap_and_leaves_the_base_alone():
    base = {"effective": {"C1B": True, "HTTP_CAP": 158}}
    got = E.expected_for(base, 138)
    assert got == {"effective": {"C1B": True, "HTTP_CAP": 138}} and base["effective"]["HTTP_CAP"] == 158
    assert E.expected_for({"HTTP_CAP": 1, "x": 2}, 5) == {"HTTP_CAP": 5, "x": 2}
    with pytest.raises(ValueError):
        E.expected_for({"effective": {"C1B": True}}, 5)


# ----------------------------------------------------------------------------------------------------------------------
# counting
# ----------------------------------------------------------------------------------------------------------------------
def test_account_sums_the_lines_and_merges_hosts():
    lines = [{"pid": 7, "sent": 10, "stopped": False, "by_host": {"a": 6, "b": 4}}, {"pid": 8, "sent": 5, "stopped": True, "by_host": {"a": 5}}]
    acc = E.account(lines, 7, 100)
    assert acc == {"sent": 15, "basis": "summary_line", "stopped": True, "by_host": {"a": 11, "b": 4}}
    assert E.account([], 7, 100) == {"sent": 100, "basis": "assumed_cap_no_summary_line", "stopped": None, "by_host": None}
    assert E.account([{"pid": 8, "sent": 5}], 7, 100)["sent"] == 100


def test_read_summary_lines_skips_blank_and_torn_lines(tmp_path):
    p = tmp_path / "c.jsonl"
    p.write_text('{"pid": 1, "sent": 2}\n\n{"pid": 2, "se\n[1, 2]\n')
    lines, bad = E.read_summary_lines(p)
    assert lines == [{"pid": 1, "sent": 2}] and bad == 2
    assert E.read_summary_lines(tmp_path / "none") == ([], 0)


# ----------------------------------------------------------------------------------------------------------------------
# arguments and what is printed
# ----------------------------------------------------------------------------------------------------------------------
def test_bad_arguments_run_nothing(run):
    run.state.write_text(json.dumps({"i": 0, "plan": [], "log": []}))
    base = ["--method", "B", "--field", "f", "--field-json", str(run.fj), "--cstar", CSTAR, "--expected", str(run.exp), "--scratch", str(run.scratch), "--out", str(run.out),
            "--pipeline", str(run.fake), "--truth-tool", str(run.fake), "--identity-tool", str(run.ident)]
    with pytest.raises(SystemExit) as e:
        E.main([*base, "--cap", "0"])
    assert e.value.code == 2
    with pytest.raises(SystemExit) as e:
        E.main([*base, "--cap", "5", "--keep", "nonsense.csv"])
    assert e.value.code == 2
    run.fj.write_text(json.dumps({"ra": 1.0, "dec": 2.0}))
    with pytest.raises(SystemExit) as e:
        E.main([*base, "--cap", "5"])
    assert e.value.code == 2
    run.out.mkdir()
    (run.out / "old.txt").write_text("x")
    run.fj.write_text(json.dumps({"ra": 1.0, "dec": 2.0, "radius_arcmin": 3.0}))
    with pytest.raises(SystemExit) as e:
        E.main([*base, "--cap", "5"])
    assert e.value.code == 2
    run.out.joinpath("old.txt").unlink()
    run.scratch.mkdir()
    (run.scratch / "stale.jsonl").write_text("x")
    with pytest.raises(SystemExit) as e:
        E.main([*base, "--cap", "5"])
    assert e.value.code == 2  # an old cap file would add its lines to this run's count
    assert run.log == []  # nothing was run


def test_the_tool_prints_counts_and_states_but_no_class_counts(run, capsys):
    assert run.go("B", [{"sent": 40}]) == 0
    out = capsys.readouterr().out
    assert "40" in out and "QSO" not in out and "STAR" not in out
    log = (run.scratch / "logs" / "collect.log").read_text()
    assert "QSO: 123" in log  # the pipeline's own output went to the log file


def test_the_blind_prefixes_are_the_names_of_the_controllers_blind_list():
    tree = ast.parse((V2 / "Get_data" / "controller.py").read_text())
    names = None
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "BLIND_DROPPED" for t in node.targets):
            names = [ast.literal_eval(e) for e in node.value.elts]
    assert names, "BLIND_DROPPED not found"
    assert sorted(E.BLIND_DROP_PREFIXES) == sorted(n + "_" for n in names)
    assert E.SKIP_COLLECTORS == {"A": "ned", "B": "blind"}


def test_the_default_tool_paths_exist_and_the_identity_checker_has_the_options_used():
    assert (V2 / "pipeline.py").exists() and (E.REPO / ".github" / "scripts" / "independent_truth_field.py").exists()
    help_text = subprocess.run([sys.executable, str(E.HERE / "e7b_code_identity.py"), "--help"], capture_output=True, text=True).stdout
    for opt in ("--cstar", "--expect-effective", "--out-json"):
        assert opt in help_text
    src = (E.REPO / ".github" / "scripts" / "independent_truth_field.py").read_text()
    assert re.search(r'mode == "compact"', src) and re.search(r'mode == "truth"', src)


@pytest.fixture()
def real_run_info():
    return True


def test_the_real_run_info_record_says_what_the_pipelines_saw(run, real_run_info):
    assert run.go("B", [{"sent": 2}]) == 0
    info = json.loads((run.out / "run_info.json").read_text())
    assert info["status"] == "ok" and info["env"]["V2_SKIP_COLLECTORS"] == "blind" and info["env"]["V2_HTTP_CAP"] == "105"
    assert info["effective_scope"] == "pipelines" and info["effective"]["HTTP_CAP"] == 105
    assert info["extra"]["sent_total"] == 2


# ----------------------------------------------------------------------------------------------------------------------
# edges of the count
# ----------------------------------------------------------------------------------------------------------------------
def test_a_call_that_sends_exactly_its_cap_and_exits_0_is_complete(run):
    assert run.go("B", [{"sent": 105}], cap=105) == 0  # the cap-th request is sent; only the (cap+1)-th is refused
    assert run.report()["sent_total"] == 105


def test_the_last_request_of_the_field_is_still_available_to_the_next_call(run):
    assert run.go("A", [{"sent": 157}, {"sent": 1}, {"sent": 0}], cap=158) == 3
    assert [c["kind"] for c in run.calls()] == ["truth", "collect"]
    assert cap_of(run.calls()[1]) == 1
    r = run.report("incomplete.json")
    assert r["sent_total"] == 158 and any("no request left for the call 'blind_rerun'" in x for x in r["reasons"])


def test_a_cap_of_one_is_a_valid_cap(run):
    assert run.go("B", [{"sent": 1}], cap=1) == 0


def test_a_call_that_reports_more_than_its_cap_is_incomplete(run):
    assert run.go("B", [{"sent": 3, "overreport": True}], cap=105) == 3
    r = run.report("incomplete.json")
    assert any("reports 110 requests, more than its cap 105" in x for x in r["reasons"]) and r["sent_total"] == 110


def test_a_summary_line_that_says_stopped_makes_the_field_incomplete_whatever_the_exit_code(run):
    assert run.go("B", [{"sent": 105, "force_stopped": True}], cap=105) == 3
    assert any("stopped at its request cap 105 (exit 0)" in x for x in run.report("incomplete.json")["reasons"])


def test_two_raw_folders_stop_the_blind_rerun_and_the_requests_sent_stay_written_down(run):
    assert run.go("A", [{"sent": 7}, {"sent": 9, "second_raw": True}, {"sent": 0}], cap=158) == 1
    r = run.report("incomplete.json")
    assert r["status"] == "failed" and r["sent_total"] == 16 and any("expected one raw folder" in x for x in r["reasons"])
    assert [c["kind"] for c in run.calls()] == ["truth", "collect"]


def test_a_label_table_that_compact_did_not_write_is_incomplete(run):
    assert run.go("B", [{"sent": 5}], compact_skip=True) == 3
    assert any("label table could not be made (compact exit 0)" in x for x in run.report("incomplete.json")["reasons"])
    only_incomplete(run)


def test_a_failure_while_writing_the_products_leaves_only_incomplete_json(run):
    def boom(a, report):
        (a.out / "half.txt").write_text("x")
        raise OSError("disk full")

    run.mp.setattr(E, "write_products", boom)
    assert run.go("B", [{"sent": 5}]) == 1
    only_incomplete(run)
    r = run.report("incomplete.json")
    assert r["status"] == "failed" and r["sent_total"] == 5 and any("while writing the products" in x and "disk full" in x for x in r["reasons"])


def test_field_used_records_the_centre_the_radius_and_the_hash_of_the_field_json(run):
    import hashlib

    assert run.go("B", [{"sent": 1}]) == 0
    used = json.loads((run.out / "field_used.json").read_text())
    assert used["field"] == "bsgp_354m25" and (used["ra"], used["dec"], used["radius_arcmin"]) == (353.67, -24.66, 12.0)
    assert used["field_json_sha256"] == hashlib.sha256(run.fj.read_bytes()).hexdigest() and used["field_json"] == str(run.fj)


def test_the_second_summary_of_a_collection_is_the_one_kept_when_there_are_two(tmp_path):
    work = tmp_path / "w"
    (work / "raw" / "a").mkdir(parents=True)
    (work / "raw" / "a" / "collection_summary_a.csv").write_text("collector,status\nx,error\n")
    failed, found = E.collector_failures(work)
    assert found and failed == {"x": "error"}
    assert E.collector_failures(tmp_path / "none") == ({}, False)
    (work / "raw" / "a" / "collection_summary_a.csv").write_text("collector,status\nx, error \ny,ok\n")
    assert E.collector_failures(work)[0] == {"x": "error"}  # a status is compared without its blanks


# ----------------------------------------------------------------------------------------------------------------------
# the cap of a later call is what is left, in the count as well as in the checks
# ----------------------------------------------------------------------------------------------------------------------
def test_a_later_call_without_a_summary_line_counts_at_what_was_left_not_at_the_whole_cap(run):
    assert run.go("A", [{"sent": 20}, {"sent": 3, "exit": 1, "line": False}, {"sent": 0}], cap=158) == 3
    r = run.report("incomplete.json")
    assert r["calls"][1]["cap"] == 138 and r["calls"][1]["sent"] == 138 and r["sent_total"] == 158  # never more than the field's cap


def test_a_later_call_that_reports_more_than_what_was_left_is_incomplete_even_below_the_whole_cap(run):
    assert run.go("A", [{"sent": 20}, {"sent": 3, "overreport": True}, {"sent": 0}], cap=158) == 3
    r = run.report("incomplete.json")
    assert any("reports 143 requests, more than its cap 138" in x for x in r["reasons"])  # 143 <= 158, > 138


def test_a_failing_first_call_stops_the_field_before_the_collection(run):
    assert run.go("A", [{"sent": 5, "exit": 1}, {"sent": 3}, {"sent": 0}], cap=158) == 3
    assert [c["kind"] for c in run.calls()] == ["truth"]
    r = run.report("incomplete.json")
    assert r["sent_total"] == 5 and any("call 'truth' ended with exit 1" in x for x in r["reasons"])
