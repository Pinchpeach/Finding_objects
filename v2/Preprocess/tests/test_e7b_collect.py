"""benchmark/e7b_collect.py: the stage-4 collection of one field under the request cap (E7b lock, section A3).

A fake ``pipeline.py`` / ``independent_truth_field.py`` stands in for the archives: it reads ``V2_HTTP_CAP`` and ``V2_HTTP_CAP_FILE`` like the real throttle, writes its summary line (or not),
exits 87 at the cap (or not), and writes the work files the tool needs.  What is pinned:

* the cap of every call is the field's cap minus what the earlier calls sent; with nothing left the next call is not run;
* the sent count comes from the summary lines; a call without its own line counts at its cap (exit 87, crash, kill, timeout, and exit 0 without a line);
* exit 87, another non-zero exit, a timeout, a missing line, a collector in error/timeout all make the field incomplete, and an incomplete field leaves ``incomplete.json`` (and the copy of the collection summary, when there is one) and nothing else;
* the identity check runs before every call, in the call's environment, against an expected-values file made for the call's cap, and a failure stops the field (exit 4);
* the environment of a call has no inherited ``V2_*``, a fresh cache directory, and only the call's own variables;
* method A and method B make the calls the lock names, with the skip lists the lock names;
* the tool prints no class counts;
* what an incomplete field says about its collectors (wave 0 of 2026-12-10 lost the cause of nine collector errors): every row of the collection summary (six columns, the error cut to 500
  characters) in ``incomplete.json`` and ``collect_report.json``, the CSV copied byte for byte when its columns are the controller's, a named limitation and a filtered log supplement when the call
  ended at the cap before the CSV existed, and no class, label or classification text anywhere in it.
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

COMMON = r'''
import gzip, json, os, sys, time
from pathlib import Path

GET_DATA = os.environ["FAKE_GET_DATA"]
state_path = Path(os.environ["FAKE_STATE"])
LOGGED = ("XDG_CACHE_HOME", "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy", "NO_PROXY", "no_proxy")


def start(kind, argv, raw_dir=None, compact=False):
    # the next behaviour of the plan (one counter for the truth, collection and re-run calls); write down what the call saw
    state = json.loads(state_path.read_text())
    if compact:
        beh = state.get("compact", {})
    else:
        i = state["i"]
        state["i"] += 1
        beh = state["plan"][i] if i < len(state["plan"]) else {}
    env = {k: v for k, v in os.environ.items() if k.startswith("V2_") or k in LOGGED}
    rawlist = sorted(os.listdir(raw_dir)) if raw_dir else None
    state["log"].append({"kind": kind, "argv": argv, "env": env, "raw_files": rawlist, "cwd": os.getcwd(), "pid": os.getpid()})
    state_path.write_text(json.dumps(state))
    print("QSO: 123 objects, STAR: 456")  # a class count the driver must never print
    for line in beh.get("log_lines", []):  # what the real controller prints before it writes its summary (and before an os._exit at the cap)
        print(line)
    return beh


def act(beh, throttle):
    # What the call does with the network.  The requests go through the REAL counter (throttle._count), so the cap, the exit 87 at the cap and the summary line are the real ones.
    cap = int(os.environ.get("V2_HTTP_CAP", "0") or 0)
    if beh.get("sleep"):
        time.sleep(beh["sleep"])
    for _ in range(beh.get("sent", 0)):
        throttle._count("https://vizier/query")
    if beh.get("overreport"):
        throttle._cap_state["sent"] = cap + 5
    if beh.get("force_stopped"):
        throttle._cap_state["stopped"] = True


def finish_work(beh, argv, kind):
    if kind == "truth":
        out = Path(argv[4]); out.mkdir(parents=True, exist_ok=True); (out / "t.csv").write_text("a\n1\n")
    elif beh.get("write_work", True) and not beh.get("exit"):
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
                text = beh["summary_csv"] if beh.get("summary_csv") is not None else "collector,status\n" + "".join(f"{k},{v}\n" for k, v in rows.items())
                (raw / "collection_summary_tag.csv").write_text(text)
    if beh.get("no_evidence"):
        (Path(argv[argv.index("--work") + 1]) / "evidence.csv").unlink()


def leave(beh):
    # the endings without the exit hook: a line of ANOTHER process (the only line written by hand), or a hard exit (kill, os._exit)
    if beh.get("foreign_line"):
        with open(os.environ["V2_HTTP_CAP_FILE"], "a") as fh:
            fh.write(json.dumps({"pid": os.getpid() + 12345, "cap": 1, "sent": 3, "stopped": False, "by_host": {"vizier": 3}}) + "\n")
        os._exit(0)
    if beh.get("bypass") is not None:
        os._exit(beh["bypass"])
'''

# stands in for v2/pipeline.py: it is started by the REAL runner (benchmark/e7b_run_pipeline.py), which has installed the real throttle; its tail is the real file's (exit_now is os._exit)
FAKE_PIPELINE = COMMON + r'''
def main():
    sys.path.insert(0, GET_DATA)
    import throttle
    argv = sys.argv[1:]
    kind = "blind" if "--raw-dir" in argv else "collect"
    beh = start(kind, argv, argv[argv.index("--raw-dir") + 1] if kind == "blind" else None)
    act(beh, throttle)
    finish_work(beh, argv, kind)
    leave(beh)
    if beh.get("exit"):
        sys.exit(beh["exit"])


def exit_now(code=0):
    sys.stdout.flush()
    sys.stderr.flush()
    if json.loads(state_path.read_text()).get("torn"):  # a torn last line of a killed process, behind the line the runner just wrote
        with open(os.environ["V2_HTTP_CAP_FILE"], "a") as fh:
            fh.write('{"pid": 1, "sen')
    os._exit(code)


if __name__ == "__main__":
    main()
    exit_now(0)
'''

# stands in for .github/scripts/independent_truth_field.py: installs the real throttle at import like the real tool and ends normally (the exit hook writes the line)
FAKE_TOOL = COMMON + r'''
sys.path.insert(0, GET_DATA)
import throttle
throttle.install()
argv = sys.argv[1:]
if argv[:1] == ["compact"]:
    beh = start("compact", argv, compact=True)
    act(beh, throttle)
    leave(beh)
    if beh.get("exit"):
        sys.exit(beh["exit"])
    if beh.get("skip"):
        sys.exit(0)
    out = Path(argv[5]); out.mkdir(parents=True, exist_ok=True)
    with gzip.open(out / "objects_blind.csv.gz", "wt") as fh:
        fh.write("object_id,primary_class\n1,STAR\n")
    (out / "objects_blind_coverage.json").write_text("{}")
    if beh.get("bypass_after") is not None:  # the table is made, the process ends without the exit hook
        os._exit(beh["bypass_after"])
    sys.exit(0)
beh = start("truth", argv)
act(beh, throttle)
finish_work(beh, argv, "truth")
leave(beh)
if beh.get("exit"):
    sys.exit(beh["exit"])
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
        self.fake, self.tool, self.ident = tmp_path / "fake_pipeline.py", tmp_path / "fake_tool.py", tmp_path / "ident.py"
        self.fake.write_text(FAKE_PIPELINE)
        self.tool.write_text(FAKE_TOOL)
        self.ident.write_text(IDENT)
        self.state = tmp_path / "state.json"
        self.fj = tmp_path / "field.json"
        self.fj.write_text(json.dumps({"ra": 353.67, "dec": -24.66, "radius_arcmin": 12.0, "n_objects": 5}))
        self.exp = tmp_path / "collect.json"
        self.exp.write_text(json.dumps({"effective": {"C1B": True, "HTTP_CAP": 999}}))
        self.out, self.scratch = tmp_path / "out", tmp_path / "scratch"
        monkeypatch.setenv("FAKE_STATE", str(self.state))
        monkeypatch.setenv("FAKE_GET_DATA", str(V2 / "Get_data"))  # the fakes count and write their lines with the real throttle

    def go(self, method, plan, cap=105, extra=(), compact_exit=0, compact_skip=False, compact=None, torn=False):
        self.state.write_text(json.dumps({"i": 0, "plan": plan, "log": [], "torn": torn, "compact": {"exit": compact_exit, "skip": compact_skip, **(compact or {})}}))
        argv = ["--method", method, "--field", "bsgp_354m25", "--field-json", str(self.fj), "--cap", str(cap), "--cstar", CSTAR, "--expected", str(self.exp), "--scratch", str(self.scratch),
                "--out", str(self.out), "--pipeline", str(self.fake), "--truth-tool", str(self.tool), "--identity-tool", str(self.ident), *extra]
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
    assert run.files() == sorted(["caps/collect.jsonl", "caps/compact.jsonl", "collect_report.json", "collection_summary.csv", "evidence.csv.gz", "expected/collect.json", "field_used.json", "identity/collect.json",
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
    assert compact["env"]["V2_HTTP_CAP"] == "1" and compact["env"]["V2_HTTP_CAP_FILE"] == str(run.scratch / "caps" / "compact.jsonl")  # a cap of 1 and a cap file of its own ...
    assert {compact["env"][k] for k in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy")} == {"http://127.0.0.1:9"}  # ... and every proxy variable on a closed port
    assert compact["env"]["NO_PROXY"] == "" and compact["env"]["no_proxy"] == ""
    assert "V2_SKIP_COLLECTORS" not in compact["env"]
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
def only_incomplete(run, summary=False):
    """An incomplete field leaves incomplete.json, and next to it the CSV copy when the collection call left a collection summary (``summary=True``): nothing else."""
    assert run.files() == (["collection_summary.csv", "incomplete.json"] if summary else ["incomplete.json"])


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
    assert run.go("B", [{"sent": 3, "bypass": 87}], cap=105) == 3
    call = run.report("incomplete.json")["calls"][0]
    assert call["sent"] == 105 and call["basis"] == "assumed_cap_no_summary_line" and call["summary_lines"] == []
    assert run.report("incomplete.json")["sent_total"] == 105
    assert any("stopped at its request cap 105 (exit 87)" in x for x in run.report("incomplete.json")["reasons"])


def test_a_crash_without_a_line_counts_at_the_cap_and_with_a_line_at_what_it_reports(run):
    assert run.go("B", [{"sent": 3, "bypass": 1}], cap=105) == 3
    r = run.report("incomplete.json")
    assert r["sent_total"] == 105 and any("ended with exit 1" in x for x in r["reasons"])
    assert not any("no summary line" in x or "left no summary" in x for x in r["reasons"])  # one cause is named once, with its own words
    only_incomplete(run, summary=True)  # the call wrote its work files before it ended: the collection summary exists and is copied
    shutil.rmtree(run.out)
    shutil.rmtree(run.scratch)
    assert run.go("B", [{"sent": 30, "exit": 1}], cap=105) == 3
    r = run.report("incomplete.json")
    assert r["sent_total"] == 30 and r["calls"][0]["basis"] == "summary_line"


def test_exit_0_without_a_summary_line_is_incomplete_and_counted_at_the_cap(run):
    assert run.go("B", [{"sent": 3, "bypass": 0}], cap=105) == 3
    r = run.report("incomplete.json")
    assert r["sent_total"] == 105 and any("no summary line" in x for x in r["reasons"])
    only_incomplete(run, summary=True)


def test_a_line_of_another_process_is_not_the_calls_own_line(run):
    assert run.go("B", [{"sent": 3, "foreign_line": True}], cap=105) == 3
    c = run.report("incomplete.json")["calls"][0]
    assert c["basis"] == "assumed_cap_no_summary_line" and c["sent"] == 105


def test_a_torn_last_line_is_counted_as_unreadable_and_the_readable_line_counts(run):
    assert run.go("B", [{"sent": 12}], cap=105, torn=True) == 0
    c = run.report()["calls"][0]
    assert c["sent"] == 12 and c["unreadable_summary_lines"] == 1


@pytest.mark.parametrize("status", ["error", "timeout"])
def test_a_collector_in_error_or_timeout_makes_the_field_incomplete(run, status):
    assert run.go("B", [{"sent": 5, "statuses": {"gaia": "ok", "vizier": status}}]) == 3
    r = run.report("incomplete.json")
    assert r["collectors_failed"] == {"vizier": status} and any("collectors ended in error/timeout" in x for x in r["reasons"])
    only_incomplete(run, summary=True)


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
    shutil.rmtree(run.out)
    shutil.rmtree(run.scratch)
    assert run.go("B", [{"sent": 5}], compact_exit=2) == 3
    assert any("label table could not be made" in x for x in run.report("incomplete.json")["reasons"])
    only_incomplete(run, summary=True)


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
    only_incomplete(run, summary=True)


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
            "--pipeline", str(run.fake), "--truth-tool", str(run.tool), "--identity-tool", str(run.ident)]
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
    only_incomplete(run, summary=True)


def test_a_failure_while_writing_the_products_leaves_only_incomplete_json(run):
    def boom(a, report):
        (a.out / "half.txt").write_text("x")
        raise OSError("disk full")

    run.mp.setattr(E, "write_products", boom)
    assert run.go("B", [{"sent": 5}]) == 1
    only_incomplete(run, summary=True)  # the half-written products are gone; the collection summary copy and incomplete.json are the diagnostics of a failed field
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
    assert run.go("A", [{"sent": 20}, {"sent": 3, "bypass": 1}, {"sent": 0}], cap=158) == 3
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


# ----------------------------------------------------------------------------------------------------------------------
# the runner: every pipeline.py call goes through it, the lines come from the real counter (evaluation session review of f23f6b08)
# ----------------------------------------------------------------------------------------------------------------------
def cap_lines(run, name):
    return E.read_summary_lines(run.scratch / "caps" / f"{name}.jsonl")[0]


def test_every_pipeline_call_is_started_through_the_runner_and_the_truth_call_is_not(run):
    assert run.go("A", [{"sent": 2}, {"sent": 3}, {"sent": 0}], cap=158) == 0
    calls = run.report()["calls"]
    head = [sys.executable, "-u", str(E.HERE / "e7b_run_pipeline.py"), str(run.fake)]
    assert calls[0]["argv"][:3] == [sys.executable, "-u", str(run.tool)]  # the truth tool installs the counter itself, at import
    assert calls[1]["argv"][:4] == head and calls[2]["argv"][:4] == head
    run.mp.setattr(E, "HERE", E.HERE)  # (the default is read from HERE at import: the option overrides it)
    shutil.rmtree(run.out)
    shutil.rmtree(run.scratch)
    other = run.tmp / "my_runner.py"
    other.write_text("import runpy, sys\nrunpy.run_path(sys.argv[1], run_name='__main__') if False else None\nfrom pathlib import Path\nns = runpy.run_path(sys.argv[1], run_name='e7b_pipeline')\nsys.argv = sys.argv[1:]\nns['main']()\nns['exit_now'](0)\n")
    assert run.go("B", [{"sent": 1}], extra=["--runner", str(other)]) == 3  # its own runner never writes a line: counted at the cap, incomplete
    assert run.report("incomplete.json")["calls"][0]["argv"][2] == str(other)


def test_a_successful_call_has_exactly_one_line_written_by_the_real_counter_and_the_stop_has_exactly_one(run):
    assert run.go("A", [{"sent": 4}, {"sent": 6}, {"sent": 0}], cap=158) == 0
    for name, n in (("truth", 4), ("collect", 6), ("blind_rerun", 0)):
        [line] = cap_lines(run, name)
        assert line["sent"] == n and line["stopped"] is False and line["by_host"] == ({"vizier": n} if n else {})
    shutil.rmtree(run.out)
    shutil.rmtree(run.scratch)
    assert run.go("B", [{"sent": 500}], cap=105) == 3
    [line] = cap_lines(run, "collect")  # the stop writes its own line; the exit hook and the runner write none after it
    assert line["sent"] == 105 and line["stopped"] is True and run.report("incomplete.json")["calls"][0]["exit_code"] == 87


def test_a_call_that_ends_in_an_exception_or_a_system_exit_still_has_its_line_and_its_count(run):
    assert run.go("B", [{"sent": 7, "exit": 2}], cap=105) == 3
    c = run.report("incomplete.json")["calls"][0]
    assert c["exit_code"] == 2 and c["basis"] == "summary_line" and c["sent"] == 7  # counted from the line, not assumed at the cap


# ----------------------------------------------------------------------------------------------------------------------
# the offline label table is checked to be offline
# ----------------------------------------------------------------------------------------------------------------------
def test_the_complete_report_says_the_label_table_call_sent_nothing_and_counts_it_as_zero(run):
    assert run.go("B", [{"sent": 11}]) == 0
    rep = run.report()
    comp = rep["compact"]
    assert comp["cap"] == 1 and comp["exit_code"] == 0 and comp["sent"] == 0 and comp["basis"] == "summary_line" and comp["stopped"] is False and comp["timed_out"] is False
    assert rep["sent_total"] == 11 and rep["compact_exit"] == 0
    [line] = E.read_summary_lines(run.out / "caps" / "compact.jsonl")[0]
    assert line["sent"] == 0 and line["cap"] == 1


def test_a_label_table_call_that_sends_a_request_makes_the_field_incomplete_and_the_request_is_counted(run):
    assert run.go("B", [{"sent": 11}], compact={"sent": 1}) == 3
    rep = run.report("incomplete.json")
    assert any("label table call sent 1 request(s); it must send none" in x for x in rep["reasons"])
    assert rep["sent_total"] == 12 and rep["compact"]["sent"] == 1
    only_incomplete(run, summary=True)


def test_a_label_table_call_whose_line_says_stopped_is_incomplete_even_when_it_counts_no_request(run):
    # (a line that says "stopped" with sent 0 cannot come from the real counter; the driver does not rely on that: stopped alone makes the field incomplete)
    assert run.go("B", [{"sent": 11}], compact={"force_stopped": True}) == 3
    rep = run.report("incomplete.json")
    assert rep["compact"]["exit_code"] == 0 and rep["compact"]["stopped"] is True and rep["compact"]["sent"] == 0 and rep["compact"]["basis"] == "summary_line"
    assert any("label table call sent 0 request(s); it must send none" in x for x in rep["reasons"]) and rep["sent_total"] == 11
    only_incomplete(run, summary=True)


def test_a_label_table_call_that_tries_two_requests_is_stopped_by_its_cap_of_one(run):
    assert run.go("B", [{"sent": 11}], compact={"sent": 2}) == 3
    rep = run.report("incomplete.json")
    assert rep["compact"]["exit_code"] == 87 and rep["compact"]["stopped"] is True and rep["compact"]["sent"] == 1
    assert any("label table could not be made (compact exit 87)" in x for x in rep["reasons"]) and rep["sent_total"] == 12


def test_a_label_table_call_without_a_summary_line_is_incomplete_because_offline_is_not_checked(run):
    assert run.go("B", [{"sent": 11}], compact={"bypass_after": 0}) == 3  # the table is made, the process ends without its line
    rep = run.report("incomplete.json")
    assert rep["compact"]["basis"] == "assumed_cap_no_summary_line" and rep["compact"]["sent"] == 1  # counted at its cap
    assert any("label table call left no summary line" in x for x in rep["reasons"]) and rep["sent_total"] == 12
    only_incomplete(run, summary=True)


def test_a_label_table_call_that_fails_leaves_the_reason_of_the_failure_first(run):
    assert run.go("B", [{"sent": 11}], compact={"bypass": 0}) == 3  # ends at once without a table and without a line
    assert any("label table could not be made (compact exit 0)" in x for x in run.report("incomplete.json")["reasons"])


def test_the_label_table_call_has_its_own_time_out(run, monkeypatch):
    seen = {}
    real = E.run_process

    def spy(argv, env, log, timeout):
        seen[log.stem] = timeout
        return real(argv, env, log, timeout)

    monkeypatch.setattr(E, "run_process", spy)
    assert run.go("B", [{"sent": 1}]) == 0
    assert seen["collect"] == 100 * 60 and seen["compact"] == 20 * 60  # 20 minutes by default: far above its seconds, far below a job
    shutil.rmtree(run.out)
    shutil.rmtree(run.scratch)
    assert run.go("B", [{"sent": 1}], extra=["--compact-timeout-minutes", "0.01", "--call-timeout-minutes", "5"], compact={"sleep": 30}) == 3
    rep = run.report("incomplete.json")
    assert rep["compact"]["timed_out"] is True and any("label table call timed out after 1 s" in x for x in rep["reasons"])
    assert seen["compact"] == pytest.approx(0.6)


# ----------------------------------------------------------------------------------------------------------------------
# which files made the products
# ----------------------------------------------------------------------------------------------------------------------
def test_blob_sha_is_what_git_hash_object_prints(tmp_path):
    f = tmp_path / "x.py"
    f.write_bytes(b"print(1)\n\x00\xff" * 50)
    git = subprocess.run(["git", "hash-object", str(f)], capture_output=True, text=True, check=True).stdout.strip()
    assert E.blob_sha(f) == git


def test_the_report_names_the_tool_files_by_blob_and_sha256_also_when_the_field_is_incomplete(run):
    import hashlib

    for method_plan, name in (([{"sent": 5}], "collect_report.json"), ([{"sent": 500}], "incomplete.json")):
        if run.out.exists():
            shutil.rmtree(run.out)
            shutil.rmtree(run.scratch)
        run.go("B", method_plan)
        tf = run.report(name)["tool_files"]
        assert set(tf) == {"driver", "runner", "pipeline", "truth_tool", "identity_tool"}
        assert tf["pipeline"]["path"] == str(run.fake) and tf["pipeline"]["git_blob"] == E.blob_sha(run.fake)
        assert tf["truth_tool"]["sha256"] == hashlib.sha256(run.tool.read_bytes()).hexdigest()
        assert tf["runner"]["path"] == str(E.HERE / "e7b_run_pipeline.py") and tf["driver"]["path"] == str(E.HERE / "e7b_collect.py")


# ----------------------------------------------------------------------------------------------------------------------
# what an incomplete (or complete) field says about its collectors
# ----------------------------------------------------------------------------------------------------------------------
def csv_text(rows, header=("collector", "status", "rows", "elapsed_seconds", "output_file", "error", "cache")):
    """A collection summary like the controller's (``DataFrame.to_csv``: quoted when a field has a comma, a quote or a newline)."""
    import csv
    import io

    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(header)
    w.writerows(rows)
    return buf.getvalue()


ROW_KEYS = {"collector", "status", "rows", "elapsed_seconds", "cache", "error", "error_chars", "file"}
SUMMARY_FILE = "raw/tag/collection_summary_tag.csv"
FAILED_CSV = csv_text([["gaia", "ok", 12, 3.5, "raw/tag/gaia_tag.csv", "", "miss"],
                       ["vizier_x", "error", 0, 28.25, "", "ReadTimeout('HTTPSConnectionPool(host=\"vizier.cds\", port=443): Read timed out.')", "miss"],
                       ["ned", "empty", 0, 0.5, "", "", "hit"]])


def test_every_collector_row_is_in_the_incomplete_report_with_exactly_the_allowed_keys(run):
    assert run.go("B", [{"sent": 5, "summary_csv": FAILED_CSV}]) == 3
    r = run.report("incomplete.json")
    assert [c["collector"] for c in r["collectors"]] == ["gaia", "vizier_x", "ned"]  # the ok and empty rows too, in the file's order
    assert all(set(c) == ROW_KEYS for c in r["collectors"])
    assert r["collectors"][0] == {"collector": "gaia", "status": "ok", "rows": 12, "elapsed_seconds": 3.5, "cache": "miss", "error": "", "error_chars": 0, "file": SUMMARY_FILE}
    bad = r["collectors"][1]
    assert bad["status"] == "error" and bad["rows"] == 0 and bad["elapsed_seconds"] == 28.25
    assert bad["error"] == "ReadTimeout('HTTPSConnectionPool(host=\"vizier.cds\", port=443): Read timed out.')" and bad["error_chars"] == len(bad["error"])
    s = r["collection_summary"]
    assert s["found"] is True and s["files"] == [SUMMARY_FILE] and s["unexpected_columns"] == [] and s["unreadable"] == []
    assert s["call"] == "collect" and s["call_exit_code"] == 0 and s["call_timed_out"] is False and "limitation" not in s and "log_supplement" not in s
    assert s["copy"] == {"copied": True, "source": SUMMARY_FILE}
    assert "rows" not in s  # the rows are in ``collectors``, once
    assert r["collectors_failed"] == {"vizier_x": "error"}  # the earlier record is unchanged
    only_incomplete(run, summary=True)


def test_the_collection_summary_is_copied_byte_for_byte_beside_the_incomplete_report(run):
    assert run.go("B", [{"sent": 5, "summary_csv": FAILED_CSV}]) == 3
    assert (run.out / "collection_summary.csv").read_bytes() == FAILED_CSV.encode()  # the error text is whole there (the report cuts it)


def test_a_complete_field_has_the_collector_rows_in_its_report_and_the_same_csv_copy(run):
    ok_csv = csv_text([["gaia", "ok", 12, 3.5, "raw/tag/gaia_tag.csv", "", "miss"], ["ned", "empty", 0, 0.5, "", "", "hit"]])
    assert run.go("B", [{"sent": 5, "summary_csv": ok_csv}]) == 0
    r = run.report()
    assert [c["collector"] for c in r["collectors"]] == ["gaia", "ned"] and all(set(c) == ROW_KEYS for c in r["collectors"])
    assert r["collection_summary"]["found"] is True and r["collection_summary"]["copy"] == {"copied": True, "source": SUMMARY_FILE}
    assert (run.out / "collection_summary.csv").read_bytes() == ok_csv.encode()


def test_method_a_reports_the_rows_of_its_collection_call(run):
    assert run.go("A", [{"sent": 5}, {"sent": 5, "summary_csv": FAILED_CSV}, {"sent": 0}], cap=158) == 3
    r = run.report("incomplete.json")
    assert [c["collector"] for c in r["collectors"]] == ["gaia", "vizier_x", "ned"] and r["collection_summary"]["call"] == "collect"
    only_incomplete(run, summary=True)


def test_an_error_text_is_cut_to_500_characters_and_its_length_is_kept(run):
    long, exact = "E" * 700, "x" * 500
    assert run.go("B", [{"sent": 5, "summary_csv": csv_text([["a", "error", 0, 1.0, "", long, "miss"], ["b", "error", 0, 1.0, "", exact, "miss"], ["c", "error", 0, 1.0, "", exact + "y", "miss"]])}]) == 3
    a, b, c = run.report("incomplete.json")["collectors"]
    assert a["error"] == "E" * 500 and a["error_chars"] == 700
    assert b["error"] == exact and b["error_chars"] == 500
    assert c["error"] == exact and c["error_chars"] == 501
    assert len((run.out / "collection_summary.csv").read_text()) > 1500  # the copy is not cut


def test_a_call_that_ended_at_the_cap_before_the_summary_existed_says_so(run):
    assert run.go("B", [{"sent": 500}], cap=105) == 3
    r = run.report("incomplete.json")
    assert r["collectors"] == []
    s = r["collection_summary"]
    assert s["found"] is False and s["files"] == [] and s["call_exit_code"] == 87 and s["call_timed_out"] is False
    assert "os._exit" in s["limitation"] and "87" in s["limitation"] and "request cap" in s["limitation"]
    assert "copy" not in s
    assert s["log_supplement"] == {"source": s["log_supplement"]["source"], "file": None, "kept": 0, "matched": 0, "denied": 0, "limit": 200, "line_chars": 500, "rule": s["log_supplement"]["rule"]}
    only_incomplete(run)  # the fake printed no collector line: no supplement file, only the statement that there was nothing to keep


SUPPLEMENT_LOG = [
    "[preload] gaia ready (1.2 s)",
    "[gaia] ok: 3 rows (1.0 s, cache miss)",
    "[twomass] error: 0 rows (28.1 s, cache miss)",
    "Traceback (most recent call last):",
    '  File "x.py", line 3, in vizier_cone',
    "requests.exceptions.ReadTimeout: HTTPSConnectionPool(host='vizier.cds', port=443): Read timed out.",
    "primary classes {'QSO': 3, 'STAR': 9}",
    "[http] GET https://vizier.cds/viz-bin/VizieR 200",
    "[pipeline] QSO fraction 0.25",
    "Warning: a slow Error is not a result",
    "ClassifierError: QSO prior missing",
    "[vizier_y] error: QSO table missing",
    "[ned] timeout: abandoned after 60 s",
    "[desi] outside_footprint: not queried",
    "ValueError",
    "  IndentedError: not a last line",
]


def test_a_call_cut_at_the_cap_leaves_the_collector_lines_of_its_log_and_never_a_class_line(run):
    assert run.go("B", [{"sent": 500, "log_lines": SUPPLEMENT_LOG}], cap=105) == 3
    kept = (run.out / "collector_log_lines.txt").read_text().splitlines()
    assert kept == ["[preload] gaia ready (1.2 s)", "[gaia] ok: 3 rows (1.0 s, cache miss)", "[twomass] error: 0 rows (28.1 s, cache miss)",
                    "requests.exceptions.ReadTimeout: HTTPSConnectionPool(host='vizier.cds', port=443): Read timed out.",
                    "[ned] timeout: abandoned after 60 s", "[desi] outside_footprint: not queried", "ValueError"]
    sup = run.report("incomplete.json")["collection_summary"]["log_supplement"]
    assert sup["file"] == "collector_log_lines.txt" and sup["kept"] == 7 and sup["matched"] == 9 and sup["denied"] == 2 and sup["limit"] == 200 and sup["line_chars"] == 500
    assert run.files() == ["collector_log_lines.txt", "incomplete.json"]
    for name in ("collector_log_lines.txt", "incomplete.json"):
        text = (run.out / name).read_text()
        assert "QSO" not in text and "primary classes" not in text and "STAR" not in text and "GALAXY" not in text and "[http]" not in text


def test_the_supplement_is_not_made_when_the_collection_summary_exists(run):
    assert run.go("B", [{"sent": 5, "summary_csv": FAILED_CSV, "log_lines": SUPPLEMENT_LOG}]) == 3
    assert "collector_log_lines.txt" not in run.files() and "log_supplement" not in run.report("incomplete.json")["collection_summary"]


def test_a_killed_call_has_the_same_limitation_and_the_supplement(run):
    assert run.go("B", [{"sent": 5, "sleep": 30, "log_lines": ["[gaia] ok: 3 rows (1.0 s, cache miss)"]}], cap=105, extra=["--call-timeout-minutes", "0.03"]) == 3
    s = run.report("incomplete.json")["collection_summary"]
    assert s["found"] is False and s["call_exit_code"] is None and s["call_timed_out"] is True and "limitation" in s
    assert s["log_supplement"]["kept"] == 1 and (run.out / "collector_log_lines.txt").read_text() == "[gaia] ok: 3 rows (1.0 s, cache miss)\n"


def test_the_log_supplement_keeps_the_first_200_lines_of_500_characters_and_counts_the_rest(tmp_path):
    log = tmp_path / "collect.log"
    lines = [f"[c{i}] ok: 1 rows (0.1 s, cache miss)" for i in range(250)] + ["[long] error: " + "z" * 900]
    log.write_text("\n".join(lines) + "\n")
    kept, matched, denied = E.collector_log_lines(log)
    assert len(kept) == 200 and kept[0] == "[c0] ok: 1 rows (0.1 s, cache miss)" and kept[-1] == "[c199] ok: 1 rows (0.1 s, cache miss)"  # the first ones
    assert matched == 251 and denied == 0
    log.write_text("[long] error: " + "z" * 900 + "\n")
    [line], matched, denied = E.collector_log_lines(log)
    assert len(line) == 500 and line.startswith("[long] error: zzz") and matched == 1
    assert E.collector_log_lines(tmp_path / "missing.log") == ([], 0, 0)
    log.write_bytes(b"[x] ok: 1 rows \xff\xfe (0.1 s, cache miss)\r\n\r\n")  # bytes that are not text, and a CRLF line end
    [line], matched, denied = E.collector_log_lines(log)
    assert line.startswith("[x] ok: 1 rows") and not line.endswith("\r") and matched == 1
    log.write_bytes(b"[x] ok: 1 rows   \t \n[y] error: boom \n")  # trailing blanks are not part of a line
    assert E.collector_log_lines(log)[0] == ["[x] ok: 1 rows", "[y] error: boom"]


@pytest.mark.parametrize("line, kept", [
    ("[gaia_dr3] ok: 0 rows (1.0 s, cache miss)", True), ("[gaia_dr3] empty: 0 rows (1.0 s, cache miss)", True), ("[x] error: boom", True), ("[x] timeout: abandoned after 9 s", True),
    ("[x] outside_footprint: not queried", True), ("[preload] x", True), ("[preload]", False), ("[x] started", False), ("[x] failed: boom", False),
    ("ReadTimeout('x')", False), ("TimeoutError", True), ("urllib3.exceptions.MaxRetryError: HTTPSConnectionPool", True), ("socket.timeout: timed out", True),
    ("Exception", True), ("SystemExit: 1", True), ("ConnectionRefusedError: [Errno 111]", True), ("ConnectionResetError: x", True), ("BrokenPipeError: x", True),
    ("RuntimeFailure: x", True), ("RuntimeAbort", True), ("  ValueError: indented", False), ("a ValueError: x", False),
    ("socket.gaierror: [Errno -2] Name or service not known", True), ("FooException: x", True), ("requests.exceptions.ReadTimeout: x", True), ("builtins.SystemExit: 1", True),
    ("BuildFailure: x", True), ("ServiceRefused: x", True), ("PeerReset: x", True), ("RunAbort: x", True), ("http.client.RemoteDisconnected: Remote end closed connection without response", True),
    ("http.client.IncompleteRead: IncompleteRead(0 bytes read)", True), ("readtimeout: x", True), ("READTIMEOUT", True), ("gaierror", True), ("ValueError is not a last line", False),
    ("Exception happened here", False), ("Timeout (30 s) reached", False), ("[] ok: x", False), ("[x] okay", False), ("[x] errors: x", False), ("[x] ok", False),
    ("[x] error: primary class QSO", False), ("[x] error: Classification failed", False), ("[x] ok: p_qso 0.2", False), ("[x] ok: prior_zr 3", False), ("[x] ok: lsgbm", False),
    ("ValueError: class counts 3", False), ("[x] error: STAR", False), ("[x] error: GALAXY", False), ("[x] error: QSO", False), ("[x] error: quasi-stellar", True),
    ("[x] error: Qsorted", True), ("[x] error: the star tracker", True),
    ("[x] ok: p_star 0.2", False), ("[x] ok: p_galaxy 0.2", False), ("[x] ok: primary_class", False), ("[x] ok: primaryclass", False), ("[x] ok: PRIMARY CLASS", False),
    ("[x] ok: class count 3", False), ("[x] ok: Class Counts", False), ("[x] ok: a_prior_b", False), ("[x] ok: LSGBM", False), ("[x] ok: CLASSIFICATION", False), ("[x] ok: qso", True),
    ("[x] ok: heap_qso", True), ("[x] ok: P_QSO", False), ("[x] ok: QSOs found", False), ("[x] ok: STARTUP", False), ("[x] ok: GALAXIES", False), ("[x] ok: xQSO", True), ("[x] ok: ASTAR", True),
    ("[x] ok: GALAXY_ZOO", False),
    ("ValueError", True), ("a.b.c.ValueError: x", True), ("xyz.Nothing: x", False), ("[x] ok: x", True), ("[x]ok: x", False), ("[x] busy: x", False),
    # a class named by a code in a package called "exceptions" (the evaluation session's E19 case, 2026-12-10 18:19Z)
    ("astropy.io.votable.exceptions.E19: File does not appear to be a VOTABLE", True), ("astropy.io.votable.exceptions.W42: x", True), ("astropy.io.votable.exceptions.E19", True),
    ("astropy.io.votable.exceptions.VOWarning: x", True), ("votable.exceptions.E02: x", True),
    ("exceptions.E19: x", False), ("see astropy.io.votable.exceptions.E19: x", False), ("astropy.io.votable.exceptions.E19 extra words", False), ("astropy.io.votable.Exceptions.E19: x", False),
    ("a.exceptions.b.E19: x", False), ("astropy.io.votable.exceptions.: x", False), ("astropy.io.votable.exceptions.E19: class QSO", False), ("astropy.io.votable.exceptions.E19: primary class", False),
    ("  astropy.io.votable.exceptions.E19: x", False),
])
def test_the_log_filter_rule(tmp_path, line, kept):
    log = tmp_path / "l.log"
    log.write_text(line + "\n")
    assert bool(E.collector_log_lines(log)[0]) is kept


def test_a_summary_column_outside_the_controllers_list_is_neither_copied_nor_read_out(run):
    text = csv_text([["gaia", "ok", 1, 1.0, "g.csv", "", "miss", "GALAXY_LABEL_X"], ["vizier_x", "error", 0, 2.0, "", "boom", "miss", "STAR_LABEL_Y"]],
                    header=("collector", "status", "rows", "elapsed_seconds", "output_file", "error", "cache", "primary_class"))
    assert run.go("B", [{"sent": 5, "summary_csv": text}]) == 3
    r = run.report("incomplete.json")
    assert r["collection_summary"]["unexpected_columns"] == ["primary_class"]
    assert r["collection_summary"]["copy"]["copied"] is False and "primary_class" in r["collection_summary"]["copy"]["why"]
    assert all(set(c) == ROW_KEYS for c in r["collectors"]) and len(r["collectors"]) == 2
    only_incomplete(run)  # no CSV copy
    assert "GALAXY_LABEL_X" not in (run.out / "incomplete.json").read_text() and "STAR_LABEL_Y" not in (run.out / "incomplete.json").read_text()
    shutil.rmtree(run.out)
    shutil.rmtree(run.scratch)
    assert run.go("B", [{"sent": 5, "summary_csv": csv_text([["gaia", "ok", 1, 1.0, "g.csv", "", "miss", "GALAXY_LABEL_X"]], header=("collector", "status", "rows", "elapsed_seconds", "output_file", "error",
                                                                                                                              "cache", "primary_class"))}]) == 0
    rep = run.report()
    assert rep["collection_summary"]["copy"]["copied"] is False and "collection_summary.csv" not in run.files() and "GALAXY_LABEL_X" not in (run.out / "collect_report.json").read_text()


def test_a_summary_that_cannot_be_read_in_full_is_written_down_and_the_rows_before_it_stay(run):
    text = csv_text([["gaia", "ok", 1, 1.0, "g.csv", "", "miss"], ["vizier_x", "error", 0, 2.0, "", "x" * 200_000, "miss"]])  # a field over the csv module's limit of 131072
    assert run.go("B", [{"sent": 5, "summary_csv": text}]) == 1  # the existing failure check reads the same file and raises: the field is failed (an internal error), never complete
    r = run.report("incomplete.json")
    assert r["status"] == "failed" and any("field larger than field limit" in x for x in r["reasons"])
    assert [c["collector"] for c in r["collectors"]] == ["gaia"] and len(r["collection_summary"]["unreadable"]) == 1 and "field larger than field limit" in r["collection_summary"]["unreadable"][0]
    assert r["collection_summary"]["found"] is True


def test_two_summaries_are_both_read_and_the_newest_is_the_one_copied(tmp_path):
    work, out = tmp_path / "w", tmp_path / "o"
    for tag, text in (("a", "collector,status,primary_class\nx,error,STAR\n"), ("b", "collector,status,error,primary_class\ny,ok,,GALAXY\n")):
        (work / "raw" / tag).mkdir(parents=True)
        (work / "raw" / tag / f"collection_summary_{tag}.csv").write_text(text)
    s = E.collector_summary(work)
    assert s["files"] == ["raw/a/collection_summary_a.csv", "raw/b/collection_summary_b.csv"]
    assert [(c["collector"], c["file"]) for c in s["rows"]] == [("x", "raw/a/collection_summary_a.csv"), ("y", "raw/b/collection_summary_b.csv")]
    assert s["unexpected_columns"] == ["primary_class"]  # named once, though both files have it
    assert all(set(c) == ROW_KEYS for c in s["rows"]) and "STAR" not in json.dumps(s) and "GALAXY" not in json.dumps(s)
    assert E.copy_collection_summary(work, out)["copied"] is False and not (out / "collection_summary.csv").exists()  # the newest file has a column outside the list
    (work / "raw" / "b" / "collection_summary_b.csv").write_text("collector,status,error\ny,ok,\n")
    assert E.copy_collection_summary(work, out) == {"copied": True, "source": "raw/b/collection_summary_b.csv"}
    assert (out / "collection_summary.csv").read_text() == "collector,status,error\ny,ok,\n"
    assert E.copy_collection_summary(tmp_path / "none", tmp_path / "o2") == {"copied": False, "why": "no collection summary"}
    assert not (tmp_path / "o2").exists()
    none = E.collector_summary(tmp_path / "none")
    assert none == {"found": False, "files": [], "unexpected_columns": [], "unreadable": [], "rows": []}


@pytest.mark.parametrize("raw, expected", [
    ({"collector": " gaia ", "status": " ok ", "rows": " 12 ", "elapsed_seconds": " 3.5 ", "cache": " miss ", "error": ""}, ("gaia", "ok", 12, 3.5, "miss")),
    ({"collector": "", "status": "error", "rows": "-1", "elapsed_seconds": "7", "cache": "", "error": "e"}, ("?", "error", -1, 7.0, "")),
    ({"collector": "x", "status": "error", "rows": "1.5", "elapsed_seconds": "nan", "cache": "hit", "error": ""}, ("x", "error", "1.5", "nan", "hit")),
    ({"collector": "x", "status": "error", "rows": "", "elapsed_seconds": "inf", "cache": "hit", "error": ""}, ("x", "error", "", "inf", "hit")),
    ({"collector": "x", "status": "timeout", "rows": "abc", "elapsed_seconds": "", "cache": None, "error": None}, ("x", "timeout", "abc", "", "")),
    ({"collector": None, "status": None}, ("?", "", "", "", "")),
    ({"collector": "x", "status": "error", "rows": "  ", "elapsed_seconds": "  ", "cache": "  ", "error": ""}, ("x", "error", "", "", "")),
])
def test_summary_row_reads_numbers_as_numbers_and_leaves_the_rest_as_text(raw, expected):
    row = E.summary_row(raw, "f.csv")
    assert (row["collector"], row["status"], row["rows"], row["elapsed_seconds"], row["cache"]) == expected
    assert row["file"] == "f.csv" and set(row) == ROW_KEYS
    assert json.dumps(row)  # strict JSON: no NaN or Infinity


def test_a_failure_while_writing_the_diagnostics_never_hides_the_incomplete_state(run):
    def boom(a, report):
        raise OSError("disk full")

    run.mp.setattr(E, "write_incomplete_extras", boom)
    assert run.go("B", [{"sent": 5, "summary_csv": FAILED_CSV}]) == 3
    r = run.report("incomplete.json")
    assert r["status"] == "incomplete" and r["diagnostics_error"] == "OSError('disk full')" and r["collectors"][1]["collector"] == "vizier_x" and r["sent_total"] == 5
    only_incomplete(run)


def test_a_field_stopped_before_its_collection_has_no_collector_diagnostics_at_all(run, monkeypatch):
    assert run.go("A", [{"sent": 999}], cap=158) == 3  # the truth call hits the cap: the collection never runs
    r = run.report("incomplete.json")
    assert "collectors" not in r and "collection_summary" not in r
    only_incomplete(run)
    shutil.rmtree(run.out)
    shutil.rmtree(run.scratch)
    monkeypatch.setenv("FAKE_IDENT_FAIL_CAP", "105")
    assert run.go("B", [{"sent": 5, "summary_csv": FAILED_CSV}], cap=105) == 4
    r = run.report("incomplete.json")
    assert "collectors" not in r and "collection_summary" not in r and r["sent_total"] == 0
    only_incomplete(run)


def test_the_log_rules_match_the_print_formats_of_the_real_controller():
    """The supplement rules were written from the controller's own output sentences (Get_data/controller.py); when one of them changes, this fails and the rule is looked at again."""
    src = (V2 / "Get_data" / "controller.py").read_text()
    for fmt in ('print(f"[{name}] outside_footprint: not queried"', 'print(f"[{name}] error: skipped, failed {age:.0f} s ago"', "print(f\"[{name}] {status}: {rows} rows ({result['elapsed_seconds']} s, cache {cache})\"",
                'print(f"[{name}] timeout: abandoned after {limit(name):.0f} s"', 'print(f"[preload] {name}: {exc!r}"', 'print(f"[preload] collector {name}: {exc!r}"'):
        assert fmt in src, fmt
    rendered = ["[gaia_dr3] outside_footprint: not queried", "[twomass] error: skipped, failed 12 s ago", "[twomass] error: 0 rows (28.1 s, cache miss)", "[allwise] ok: 7 rows (1.5 s, cache hit)",
                "[nvss] empty: 0 rows (0.3 s, cache miss)", "[xmm] timeout: abandoned after 60 s", "[preload] gaia_dr3: ReadTimeout('x')", "[preload] collector gaia_dr3: ImportError('y')"]
    for line in rendered:
        assert E.LOG_RESULT_LINE.match(line) or E.LOG_PRELOAD_LINE.match(line), line
        assert not E.LOG_DENIED.search(line), line
    statuses = set(re.findall(r'"(ok|empty|error|timeout|outside_footprint)"', src))
    assert statuses == {"ok", "empty", "error", "timeout", "outside_footprint"}  # the five states the rule names are the controller's vocabulary (a sixth one would be missed by the rule)


def test_a_summary_with_bytes_that_are_not_text_is_still_read_and_copied(tmp_path):
    work, out = tmp_path / "w", tmp_path / "o"
    (work / "raw" / "a").mkdir(parents=True)
    raw = b"collector,status,error\nx,error,bad \xff\xfe byte\n"
    (work / "raw" / "a" / "collection_summary_a.csv").write_bytes(raw)
    s = E.collector_summary(work)
    assert s["unreadable"] == [] and [c["collector"] for c in s["rows"]] == ["x"] and s["rows"][0]["error"].startswith("bad ") and s["rows"][0]["error"].endswith(" byte")
    assert E.copy_collection_summary(work, out)["copied"] is True and (out / "collection_summary.csv").read_bytes() == raw  # the copy is the original bytes
