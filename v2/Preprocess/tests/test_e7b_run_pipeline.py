"""benchmark/e7b_run_pipeline.py: the runner that makes the request counter leave its summary line on EVERY way a pipeline call can end (E7b lock, section A3).

The defects it removes (evaluation session review of f23f6b08, read from the code, 2026-12-10):

* ``pipeline.py`` ends with ``main(); exit_now(0)`` and ``exit_now`` is ``os._exit``: the ``atexit`` hook of ``throttle.install()`` never runs after a successful run, so a successful call had no line;
* ``pipeline.py --raw-dir`` never imports the controller, so ``throttle.install()`` never ran in it.

What is pinned here (the REAL ``Get_data/throttle.py`` counts and writes the lines; nothing in these tests writes a line by hand except where a test says it simulates a foreign process):

(i)   the real ``pipeline.py --raw-dir v2/rawdata`` run through the runner leaves one line (``sent == 0``, not stopped) and the same output files as a plain run; the argv the driver builds for the blind re-run
      of method A works the same way and is counted as ``summary_line``;
(iii) exactly one line on every ending: success, an exception, ``SystemExit``, the cap stop (written by ``throttle._cap_stop`` itself);
(iv)  ``throttle.install()`` runs before ``main()`` and once: the controller's own call finds it installed and wraps nothing a second time;
and: the pipeline's own ``__main__`` tail is not run twice, ``sys.argv`` / ``sys.path[0]`` are what ``python pipeline.py ARGS`` gives, no cap means no line and no file.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

V2 = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(V2 / "benchmark"))
import e7b_collect as E  # noqa: E402

RUNNER = V2 / "benchmark" / "e7b_run_pipeline.py"

TINY = r'''
import importlib.util, json, os, sys
from pathlib import Path

def main():
    import requests
    import throttle
    beh = json.loads(os.environ["TINY_BEH"])
    rec = {"name": __name__, "argv": sys.argv, "path0": sys.path[0], "file": __file__, "installed_at_start": throttle._installed, "pid": os.getpid()}
    if beh.get("controller"):  # what pipeline.py does when it collects: import the controller by path
        before = requests.Session.send
        spec = importlib.util.spec_from_file_location("v2_controller", str(Path(os.environ["TINY_V2"]) / "Get_data" / "controller.py"))
        spec.loader.exec_module(importlib.util.module_from_spec(spec))
        n, f = 0, requests.Session.send
        while hasattr(f, "__wrapped__"):
            n, f = n + 1, f.__wrapped__
        rec.update(send_unchanged_by_controller=requests.Session.send is before, send_layers=n, installed_after_controller=throttle._installed)
    with open(os.environ["TINY_MARK"], "a") as fh:
        fh.write(json.dumps(rec) + "\n")
    for _ in range(beh.get("sent", 0)):
        throttle._count("https://vizier.example/q")  # the real counter, the real cap
    if beh.get("raise"):
        raise RuntimeError("boom")
    if beh.get("exit") is not None:
        sys.exit(beh["exit"])

def exit_now(code=0):
    sys.stdout.flush(); sys.stderr.flush()
    if json.loads(os.environ["TINY_BEH"]).get("exit_returns"):
        return  # a pipeline whose exit_now does not end the process: the runner's own return code is the exit code then
    os._exit(code)

if __name__ == "__main__":  # must NOT run under the runner (it would run main twice)
    main()
    exit_now(0)
'''


def run_tiny(tmp_path, beh, cap="50", extra_args=("--x", "1"), controller_env=None, relative=False):
    pipe = tmp_path / "tiny_pipeline.py"
    pipe.write_text(TINY)
    mark, capfile = tmp_path / "mark.jsonl", tmp_path / "caps.jsonl"
    env = {k: v for k, v in os.environ.items() if not k.startswith("V2_")}
    env.update(TINY_BEH=json.dumps(beh), TINY_MARK=str(mark), TINY_V2=str(V2))
    if cap is not None:
        env.update(V2_HTTP_CAP=cap, V2_HTTP_CAP_FILE=str(capfile))
    p = subprocess.run([sys.executable, "-u", str(RUNNER), pipe.name if relative else str(pipe), *extra_args], env=env, capture_output=True, text=True, cwd=str(tmp_path))
    marks = [json.loads(x) for x in mark.read_text().splitlines()] if mark.exists() else []
    lines, bad = E.read_summary_lines(capfile)
    return SimpleNamespace(proc=p, marks=marks, lines=lines, bad=bad, capfile=capfile, pipe=pipe)


def test_a_successful_call_leaves_exactly_one_line_with_its_own_pid_and_count(tmp_path):
    r = run_tiny(tmp_path, {"sent": 3})
    assert r.proc.returncode == 0, r.proc.stderr
    assert len(r.marks) == 1  # main ran once: the file's own `main(); exit_now(0)` tail did not run as well
    [line] = r.lines
    assert line["sent"] == 3 and line["stopped"] is False and line["cap"] == 50 and line["by_host"] == {"vizier.example": 3} and line["pid"] == r.marks[0]["pid"]
    acc = E.account(r.lines, r.marks[0]["pid"], 50)
    assert acc["basis"] == "summary_line" and acc["sent"] == 3


def test_the_pipeline_sees_what_python_pipeline_py_args_would_give_it(tmp_path):
    r = run_tiny(tmp_path, {}, extra_args=("--ra", "1.5", "--work", "w"))
    m = r.marks[0]
    assert m["argv"] == [str(r.pipe), "--ra", "1.5", "--work", "w"]
    assert m["path0"] == str(r.pipe.parent) and m["file"] == str(r.pipe)
    assert m["name"] == "e7b_pipeline" and m["installed_at_start"] is True  # the counter is installed before the pipeline's first line runs


def test_an_exception_ends_the_process_normally_and_the_exit_hook_writes_the_one_line(tmp_path):
    r = run_tiny(tmp_path, {"sent": 2, "raise": True})
    assert r.proc.returncode == 1 and "RuntimeError: boom" in r.proc.stderr
    assert [ln["sent"] for ln in r.lines] == [2] and r.lines[0]["stopped"] is False


@pytest.mark.parametrize("code", [2, 5])
def test_a_system_exit_writes_the_one_line_and_keeps_its_code(tmp_path, code):
    r = run_tiny(tmp_path, {"sent": 1, "exit": code})
    assert r.proc.returncode == code
    assert [ln["sent"] for ln in r.lines] == [1]


def test_the_cap_stop_writes_one_line_by_itself_and_exits_87(tmp_path):
    r = run_tiny(tmp_path, {"sent": 50}, cap="5")
    assert r.proc.returncode == 87
    assert len(r.lines) == 1 and r.bad == 0  # the stop's own line; the exit hook did not run, the runner did not write a second one
    assert r.lines[0]["sent"] == 5 and r.lines[0]["stopped"] is True and r.lines[0]["cap"] == 5
    assert "[http-cap] 5 requests sent" in r.proc.stderr
    assert r.marks and len(r.marks) == 1


def test_the_cap_th_request_is_sent_and_a_call_that_needs_exactly_the_cap_ends_in_success(tmp_path):
    r = run_tiny(tmp_path, {"sent": 5}, cap="5")
    assert r.proc.returncode == 0
    assert len(r.lines) == 1 and r.lines[0]["sent"] == 5 and r.lines[0]["stopped"] is False


def test_install_runs_before_main_and_the_controllers_own_install_wraps_nothing_a_second_time(tmp_path):
    r = run_tiny(tmp_path, {"controller": True, "sent": 1})
    assert r.proc.returncode == 0, r.proc.stderr
    m = r.marks[0]
    assert m["installed_at_start"] is True
    assert m["send_unchanged_by_controller"] is True and m["send_layers"] == 1 and m["installed_after_controller"] is True
    assert len(r.lines) == 1 and r.lines[0]["sent"] == 1


def test_without_a_cap_nothing_is_written_and_the_run_is_the_plain_one(tmp_path):
    r = run_tiny(tmp_path, {"sent": 4}, cap=None)
    assert r.proc.returncode == 0 and r.lines == [] and not r.capfile.exists()


def test_a_malformed_cap_stops_before_the_pipeline_runs(tmp_path):
    r = run_tiny(tmp_path, {"sent": 1}, cap="0")
    assert r.proc.returncode != 0 and r.marks == [] and "V2_HTTP_CAP" in r.proc.stderr


def test_the_runner_without_arguments_says_how_to_use_it():
    p = subprocess.run([sys.executable, str(RUNNER)], capture_output=True, text=True)
    assert p.returncode == 2 and "PIPELINE.py" in p.stderr


@pytest.mark.parametrize("flag", ["-h", "--help"])
def test_the_help_flag_prints_the_usage_and_runs_no_pipeline(tmp_path, flag):
    pipe = tmp_path / flag  # a file with the name of the flag: if the runner took the flag for a pipeline it would run this one
    pipe.write_text("open('ran.txt', 'w').write('x')\n")
    p = subprocess.run([sys.executable, str(RUNNER), flag], capture_output=True, text=True, cwd=str(tmp_path))
    assert p.returncode == 2 and "usage: e7b_run_pipeline.py PIPELINE.py" in p.stderr and not (tmp_path / "ran.txt").exists()


def test_a_relative_pipeline_path_reaches_the_pipeline_as_an_absolute_one(tmp_path):
    r = run_tiny(tmp_path, {"sent": 1}, relative=True)  # python e7b_run_pipeline.py tiny_pipeline.py, run from the pipeline's folder
    assert r.proc.returncode == 0, r.proc.stderr
    m = r.marks[0]
    assert m["argv"][0] == str(r.pipe.resolve()) and m["path0"] == str(r.pipe.resolve().parent) and m["file"] == str(r.pipe.resolve())


def test_a_pipeline_whose_exit_now_returns_leaves_the_runner_with_exit_code_0(tmp_path):
    r = run_tiny(tmp_path, {"exit_returns": True})
    assert r.proc.returncode == 0, r.proc.stderr


# ----------------------------------------------------------------------------------------------------------------------
# (i) the real pipeline.py, offline: the blind re-run path of method A (--raw-dir), which never imports the controller
# ----------------------------------------------------------------------------------------------------------------------
RAW = V2 / "rawdata"
SAME_FILES = ("evidence.csv", "classified_objects.csv", "features.csv", "integrated_objects.csv", "objects_summary.csv")


def real_env(capfile, cap="5"):
    env = {k: v for k, v in os.environ.items() if not k.startswith("V2_")}
    env.update(V2_HTTP_CAP=cap, V2_HTTP_CAP_FILE=str(capfile))
    return env


def test_the_real_pipeline_rerun_through_the_runner_leaves_its_line_and_the_same_files_as_a_plain_run(tmp_path):
    plain, wrapped, capfile = tmp_path / "plain", tmp_path / "wrapped", tmp_path / "cap.jsonl"
    p1 = subprocess.run([sys.executable, "-u", str(V2 / "pipeline.py"), "--raw-dir", str(RAW), "--work", str(plain)], capture_output=True, text=True)
    assert p1.returncode == 0, p1.stderr[-500:]
    p2 = subprocess.run([sys.executable, "-u", str(RUNNER), str(V2 / "pipeline.py"), "--raw-dir", str(RAW), "--work", str(wrapped)], env=real_env(capfile), capture_output=True, text=True)
    assert p2.returncode == 0, p2.stderr[-500:]
    [line] = E.read_summary_lines(capfile)[0]
    assert line["sent"] == 0 and line["stopped"] is False and line["cap"] == 5 and line["by_host"] == {}
    for name in SAME_FILES:
        assert (plain / name).read_bytes() == (wrapped / name).read_bytes(), name  # the runner changes no value


def test_the_blind_rerun_call_the_driver_builds_is_counted_from_a_real_summary_line(tmp_path):
    a = SimpleNamespace(ra=188.4155, dec=9.1751, radius=0.5, runner=RUNNER, pipeline=V2 / "pipeline.py", truth_tool=Path("unused"))
    dirs = {k: tmp_path / k for k in ("field", "blind", "blindraw", "truth", "compact")}
    blind = E.build_calls("A", a, dirs)[2]
    assert blind.argv[:4] == [sys.executable, "-u", str(RUNNER), str(V2 / "pipeline.py")]
    argv = [str(RAW) if x == str(dirs["blindraw"]) else x for x in blind.argv]  # the real raw folder stands in for the blind copy of it
    capfile = tmp_path / "caps" / "blind_rerun.jsonl"
    capfile.parent.mkdir()
    env = E.child_env({}, tmp_path / "xdg", 88, capfile)
    code, pid, _, timed = E.run_process(argv, env, tmp_path / "blind.log", 600)
    assert code == 0 and not timed
    lines, bad = E.read_summary_lines(capfile)
    acc = E.account(lines, pid, 88)
    assert acc["basis"] == "summary_line" and acc["sent"] == 0 and acc["stopped"] is False and bad == 0
    assert (dirs["blind"] / "evidence.csv").exists()
