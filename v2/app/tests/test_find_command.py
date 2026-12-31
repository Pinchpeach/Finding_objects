"""The command for other programs (v2/find.py, 2.74.0), called the way they call it: a process, its standard output and its exit code.  Searches of the
sky use a stand-in for v2/pipeline.py, so nothing goes over the network."""

from __future__ import annotations

import csv
import io
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import pandas as pd
import pytest

V2 = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(V2), str(V2 / "app")]
import find  # noqa: E402

GAIA = "3836280147590979840"  # as a 64-bit float: ...840 -> 3.83628014759098e+18

# `pipeline.py --work … --ra … --dec … --radius …`: one quasar per degree of RA next to a shared one, and a star.
WORKER = r"""
import json, os, sys, threading, time, pathlib


def exit_now(code):
    sys.stdout.flush()
    os._exit(code)


def main():
    a = sys.argv[1:]
    arg = lambda k: a[a.index(k) + 1]
    work, ra = pathlib.Path(arg("--work")), float(arg("--ra"))
    work.mkdir(parents=True, exist_ok=True)
    with open(pathlib.Path(__file__).with_name("calls.txt"), "a") as f:
        f.write(f"{ra:g} {arg('--radius')} {work}\n")
    pathlib.Path(__file__).with_name("pid.txt").write_text(str(os.getpid()))
    print("[gaia_dr3] ok \u2713", flush=True)
    if ra == 66:
        print("boom", flush=True)
        sys.exit(3)
    if ra == 99:  # a long search that writes nothing, as while the archives are waited for
        print("still searching", flush=True)
        time.sleep(60)
    key = ra == 55
    failed = [{"collector": "allwise" if key else "vlass", "catalog": "AllWISE" if key else "VLASS", "status": "timeout", "impact": "x", "key": key}]
    cov = {"known": True, "attempted": 2, "failed": failed if ra >= 50 else [], "key_failed": key, "raw_dir": str(work / "raw")}
    (work / "catalog_coverage.json").write_text(json.dumps(cov))
    (work / "classified_objects.csv").write_text(
        "object_id,designation,ra,dec,separation_arcmin,primary_class,p_qso,catalogs,std_mag__ls_r,gaia_dr3__source_id,gaia_dr3__ruwe\n"
        f"OBJ1,Q{ra:g},{ra},1,0.5,QSO,0.9,Gaia DR3|NED,{20 + ra / 10},3836280147590979840,1.1\n"
        f"OBJ2,Shared,5,1,0.4,QSO,0.8,AllWISE,19,,\n"
        f"OBJ3,NoMag{ra:g},{ra},1,0.3,QSO,0.8,Gaia DR3,,3836280147590979841,\n"
        f"OBJ4,Star{ra:g},{ra},1,0.2,STAR,0.1,Gaia DR3,15,3836280147590979842,1.0\n"
    )
"""

# find.py with that stand-in, and with names found without the network
COMMAND = """
import sys
sys.path[:0] = [{v2!r}, {app!r}]
import find, positions
from pathlib import Path
find.PIPELINE = Path({worker!r})
find.worker_command = lambda: [sys.executable, __file__, "--pipeline"]
def resolve(name):
    if name != "NGC 1":
        raise ValueError("Unable to find coordinates")
    return 30.0, -2.0
positions.resolve = resolve
raise SystemExit(find.program())
"""


@pytest.fixture
def call(tmp_path):
    (tmp_path / "worker.py").write_text(WORKER, encoding="utf-8")
    script = tmp_path / "command.py"
    script.write_text(
        COMMAND.format(v2=str(V2), app=str(V2 / "app"), worker=str(tmp_path / "worker.py")), encoding="utf-8"
    )
    (tmp_path / "tmp").mkdir()

    def run(*args, stdin=None, start=False):
        env = {
            **os.environ,
            "TMPDIR": str(tmp_path / "tmp"),
            "TEMP": str(tmp_path / "tmp"),
            "TMP": str(tmp_path / "tmp"),
        }
        cmd = [sys.executable, str(script), *map(str, args)]
        if start:
            return subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
        p = subprocess.run(cmd, input=stdin, capture_output=True, timeout=120, env=env)
        p.err = p.stderr.decode("utf-8", "replace")
        return p

    run.calls = lambda: (tmp_path / "calls.txt").read_text().splitlines() if (tmp_path / "calls.txt").exists() else []
    run.temporary = lambda: list((tmp_path / "tmp").iterdir())
    return run


def _names(p):
    return [o["designation"] for o in json.loads(p.stdout)["objects"]]


@pytest.fixture
def results(tmp_path):
    folder = tmp_path / "earlier"
    folder.mkdir()
    pd.DataFrame(
        {
            "object_id": ["1", "2", "3", "4"],
            "designation": ["A", "B", "é", "D"],
            "ra": [1.0, 2.0, 3.0, 4.0],
            "dec": [0.0, 0.0, 0.0, 0.0],
            "primary_class": ["QSO", "QSO", "GALAXY", "QSO"],
            "p_qso": [0.9, 0.7, 0.1, 0.8],
            "high_confidence": [True, None, False, False],
            "catalogs": ["Gaia DR3|AllWISE", "Gaia DR3", "AllWISE", "AllWISE"],
            "std_mag__ls_r": [20.0, 19.0, 18.0, None],
            "gaia_dr3__source_id": [GAIA, GAIA[:-1] + "1", None, None],
            "allwise__W1mag": [15.0, None, 14.0, 13.0],
            "run_archives_status": ["key_archives_missing"] * 4,
            "run_archives_missing": ["allwise:timeout"] * 4,
        }
    ).to_csv(folder / "classified_objects.csv", index=False)
    return folder


def test_the_answer_is_one_json_document_and_nothing_else(call, results):
    (results / "catalog_coverage.json").write_text(json.dumps({"known": True, "failed": []}))
    p = call("QSO, r < 21", "--results", results, "--sort", "r", "--dataset", "gaia_dr3")
    assert p.returncode == 0 and all(b < 128 for b in p.stdout)
    a = json.loads(p.stdout)
    assert a["schema"] == 1 and a["complete"] is True and a["n_found"] == a["n_returned"] == 2
    assert [o["designation"] for o in a["objects"]] == ["B", "A"]
    first, second = a["objects"]
    assert second["gaia_dr3__source_id"] == GAIA  # every digit
    assert first["r"] == 19.0 and first["r_from"] == "Legacy Surveys"
    assert second["high_confidence"] is True and first["high_confidence"] is None  # no value is null, not NaN
    assert "allwise__W1mag" not in first
    assert a["cannot_be_judged"] == {"n": 1, "no_value_of": {"r magnitude (AB)": 1}}
    assert "Class is QSO" in p.err and "Class is QSO" in a["understood_as"]


def test_csv_is_the_file_of_the_window(call, results, tmp_path):
    import find_objects as fo
    from results_file import read_results

    p = call(
        "QSO or GALAXY",
        "--results",
        results / "classified_objects.csv",
        "--format",
        "csv",
        "--sort",
        "P(QSO)",
        "--descending",
    )
    df = read_results(results / "classified_objects.csv")
    conditions = fo.parse("QSO or GALAXY", df.columns)
    order = fo.find_field("P(QSO)")
    rows = fo.sort(df.iloc[fo.match(df, conditions).rows], order, True)
    path = fo.save(fo.table(rows, [conditions[0].field, order]), tmp_path / "w", "x")
    assert p.stdout == path.read_bytes().replace(b"\r\n", b"\n") and "é".encode() in p.stdout


def test_an_answer_from_incomplete_results_says_so(call, results):
    p = call("QSO", "--results", results)  # only the table was passed on: its own column tells
    a = json.loads(p.stdout)
    assert p.returncode == 3 and a["complete"] is False and len(a["objects"]) == 3
    assert a["searches"][0]["status"] == "key_archives_missing" and "allwise:timeout" in p.err


def test_nothing_found_is_an_answer(call, results):
    (results / "catalog_coverage.json").write_text(json.dumps({"known": True, "failed": []}))
    p = call("STAR", "--results", results)
    assert p.returncode == 0 and json.loads(p.stdout)["objects"] == []
    p = call("STAR, r < 20", "--results", results, "--format", "csv")
    header = next(csv.reader(io.StringIO(p.stdout.decode())))
    assert p.returncode == 0 and p.stdout.count(b"\n") == 1 and {"designation", "r", "r_from"} <= set(header)


def test_limit_and_catalogues(call, results):
    p = call("--results", results, "--sort", "r", "--limit", "1")
    a = json.loads(p.stdout)
    assert a["n_found"] == 4 and a["n_returned"] == 1 and _names(p) == ["é"]
    p = call("--results", results, "--dataset", "Gaia DR3", "--dataset", "wise", "--in-all-datasets")
    a = json.loads(p.stdout)
    assert _names(p) == ["A"] and a["datasets"] == ["Gaia DR3", "AllWISE"] and a["objects"][0]["allwise__W1mag"] == 15.0


@pytest.mark.parametrize(
    "args, message",
    [
        (["QSO, z < 2", "--results", "R"], "redshift or zmag"),
        (["QSO", "--results", "R", "--sort", "brightness of it"], "no field"),
        (["QSO", "--results", "R", "--dataset", "desi"], "more than one catalogue"),
        (["QSO", "--results", "R", "--dataset", "hubble"], "no catalogue"),
        (["QSO", "--results", "missing.csv"], "no results file"),
        (["QSO"], "Say where to look"),
        (["QSO", "--results", "R", "--target", "NGC 1"], "Say where to look"),
        (["QSO", "--target", "NGC 1", "--target", "NGC 1x"], "position of NGC 1x"),
        (["QSO", "--target", "NGC 1", "--radius", "31"], "at most 30"),
        (["QSO", "--target", "NGC 1", "--reuse", "5"], "--work"),
        (["QSO", "--target", "NGC 1", "--format", "xml"], "invalid choice"),
        (["QSO, r <", "--target", "NGC 1"], "needs a value"),
    ],
)
def test_a_request_that_cannot_be_used_searches_nothing(call, results, args, message):
    p = call(*[results if a == "R" else a for a in args])
    assert p.returncode == 2 and p.stdout == b"" and message in p.err
    assert "Traceback" not in p.err and not call.calls()


def test_targets_are_searched_and_the_files_removed(call):
    p = call("QSO, r < 24", "--target", "NGC 1", "--target", "10 +1", "--radius", "2", "--sort", "r")
    a = json.loads(p.stdout)
    assert p.returncode == 0 and [c.split()[:2] for c in call.calls()] == [["30", "2.000000"], ["10", "2.000000"]]
    assert _names(p) == ["Shared", "Q10", "Q30"] and a["in_more_than_one_search"] == 1
    assert [o["search_target"] for o in a["objects"]] == ["NGC 1", "10 +1", "NGC 1"]
    assert [(s["target"], s["ra"], s["dec"], s["entries"]) for s in a["searches"]] == [
        ("NGC 1", 30, -2, 4),
        ("10 +1", 10, 1, 4),
    ]
    assert "results" not in a["searches"][0] and not call.temporary()  # they went with the temporary folder
    assert "[gaia_dr3] ok" in p.err
    assert "[gaia_dr3] ok" not in call("QSO", "--target", "NGC 1", "--quiet").err


def test_targets_from_standard_input_and_from_a_file(call, tmp_path):
    p = call("QSO", "--targets-file", "-", stdin="\ufeffNGC 1\r\n\r\n10 +1\nNGC 1\n".encode())
    assert [s["target"] for s in json.loads(p.stdout)["searches"]] == ["NGC 1", "10 +1"]
    (tmp_path / "t.txt").write_text("20 -1\n")
    assert len(json.loads(call("QSO", "--targets-file", tmp_path / "t.txt").stdout)["searches"]) == 1
    p = call("QSO", "--targets-file", tmp_path / "none.txt")
    assert p.returncode in (1, 2) and p.stdout == b"" and "none.txt" in p.err


def test_one_failed_target_does_not_lose_the_others(call):
    p = call("QSO, r < 30", "--target", "66 +1", "--target", "10 +1")
    a = json.loads(p.stdout)
    assert p.returncode == 3 and a["complete"] is False and "Q10" in _names(p)
    assert a["searches"][0]["status"] == "failed" and "boom" in a["searches"][0]["message"]
    p = call("QSO", "--target", "66 +1", "--format", "csv")
    assert p.returncode == 3 and p.stdout == b""


def test_an_archive_that_did_not_answer(call):
    p = call("QSO", "--target", "55 +1")  # one the classification rests on
    assert p.returncode == 3 and json.loads(p.stdout)["searches"][0]["status"] == "key_archives_missing"
    p = call("QSO", "--target", "70 +1")  # another one: said, but the answer counts as complete
    s = json.loads(p.stdout)["searches"][0]
    assert p.returncode == 0 and s["status"] == "archives_missing" and "VLASS" in s["message"] and "VLASS" in p.err


def test_a_kept_search_is_used_again_only_when_it_fits(call, tmp_path):
    keep = ["--work", tmp_path / "keep"]
    p = call("QSO", "--target", "NGC 1", *keep)
    s = json.loads(p.stdout)["searches"][0]
    assert Path(s["results"]).is_file() and s["reused"] is False and len(call.calls()) == 1
    p = call("STAR", "--target", "NGC 1", *keep, "--reuse", "1")
    assert json.loads(p.stdout)["searches"][0]["reused"] is True and _names(p) == ["Star30"] and len(call.calls()) == 1
    call("QSO", "--target", "NGC 1", *keep)  # not asked for: searched again
    assert len(call.calls()) == 2
    call("QSO", "--target", "NGC 1", *keep, "--reuse", "1", "--radius", "4")
    assert len(call.calls()) == 3
    record = Path(s["results"]).with_name(find.RECORD)
    old = json.loads(record.read_text())
    for change in (
        {"finished": time.time() - 7200},
        {"version": "0"},
        {"ra": 30.1},
        {"complete": False},
        {"finished": None},
    ):
        record.write_text(json.dumps({**old, **change}))
        n = len(call.calls())
        call("QSO", "--target", "NGC 1", *keep, "--reuse", "1")
        assert len(call.calls()) == n + 1, change
    call("QSO", "--target", "55 +1", *keep)
    call("QSO", "--target", "55 +1", *keep, "--reuse", "1")  # an archive was missing: asked again
    assert sum(c.startswith("55 ") for c in call.calls()) == 2


def test_two_calls_for_one_kept_search_wait_for_each_other(call, tmp_path):
    args = ["QSO", "--target", "NGC 1", "--work", tmp_path / "keep", "--reuse", "1"]
    both = [call(*args, start=True) for _ in range(2)]
    out = [p.communicate(timeout=60)[0] for p in both]
    assert [p.returncode for p in both] == [0, 0] and len(call.calls()) == 1
    assert sorted(json.loads(o)["searches"][0]["reused"] for o in out) == [False, True]


def _running(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return (
            "Z" not in Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0]
            if Path("/proc").is_dir()
            else True
        )
    except OSError:
        return False


@pytest.mark.skipif(os.name == "nt", reason="Windows has no SIGTERM handler: terminate() ends the process at once")
@pytest.mark.parametrize("how", [signal.SIGTERM, signal.SIGINT, signal.SIGKILL])
def test_a_caller_that_stops_the_command_does_not_wait_for_the_search(call, tmp_path, how):
    p = call("QSO", "--target", "99 +1", start=True)
    while b"still searching" not in p.stderr.readline():
        assert p.poll() is None
    p.send_signal(how)
    t = time.monotonic()
    out, _ = p.communicate(timeout=20)
    assert time.monotonic() - t < 5 and out == b"" and p.returncode != 0
    if how != signal.SIGKILL:
        assert not call.temporary()
    pid = int((tmp_path / "pid.txt").read_text())  # the search itself is gone too
    for _ in range(40):
        if not _running(pid):
            break
        time.sleep(0.1)
    assert not _running(pid)


def test_the_answer_can_go_into_a_file(call, results, tmp_path):
    out = tmp_path / "new" / "answer.json"
    for _ in range(2):  # a second answer replaces the first
        p = call("QSO", "--results", results, "--out", out)
        assert p.stdout == b"" and p.returncode == 3 and len(json.loads(out.read_text())["objects"]) == 3
    assert [f.name for f in out.parent.iterdir()] == ["answer.json"]


def test_the_lists_name_what_can_be_written(call):
    import find_objects as fo

    a = json.loads(call("--list").stdout)
    for f in a["fields"]:
        assert fo.find_field(f["name"]).label == f["meaning"]
    assert [d["name"] for d in a["datasets"]] == list(fo.DATASETS) and a["classes"] == [
        "GALAXY",
        "QSO",
        "STAR",
        "UNKNOWN",
    ]
    assert b"--targets-file" in call("--help").stdout
    assert call("--version").stdout.decode().strip() == (V2 / "VERSION").read_text().strip()


def test_the_command_does_not_need_qt():
    code = "import sys; sys.path.insert(0, sys.argv[1]); import find; find.find('QSO', results=[sys.argv[2]]); print([m for m in sys.modules if m.startswith('PySide6')])"
    p = subprocess.run(
        [sys.executable, "-c", code, str(V2), str(V2 / "benchmark")], capture_output=True, text=True, timeout=60
    )
    assert "There is no results file" in p.stderr
    text = (V2 / "find.py").read_text(encoding="utf-8")
    assert "PySide6" not in text and "import qt_" not in text
    for name in ("positions.py", "results_file.py", "find_objects.py", "app_paths.py"):
        assert "import PySide6" not in (V2 / "app" / name).read_text(encoding="utf-8") and "from PySide6" not in (
            V2 / "app" / name
        ).read_text(encoding="utf-8")


def test_python_programs_get_a_table(results):
    a = find.find("QSO", results=[results], sort="P(QSO)", descending=True)
    assert list(a.table["designation"]) == ["A", "D", "B"] and a.exit_code == 3
    with pytest.raises(find.RequestError):
        find.find("QSO", results=[results], limit=-1)
