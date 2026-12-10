"""benchmark/e7b_vizier_diag.py: the VizieR diagnostic of ADDENDUM 2 (2026-12-10): 11 collectors x 2 mirrors = 22 cells at 12 arcmin, follow-up cells, at most 50 requests, one field, collection only.

NOTHING HERE MAY REACH THE NETWORK.  On 2026-12-10 a hand test of an earlier version of this tool's child sent six real requests to the six VizieR mirrors: the test pointed ``HTTPS_PROXY`` at a closed port, but the
container also has a lower-case ``https_proxy`` (the agent proxy) that ``requests`` reads first, and the container does reach some mirrors.  Therefore:

* every test of this file runs under a **socket-level guard** that does not depend on any environment variable: ``socket.socket.connect``, ``connect_ex``, ``create_connection`` and the name lookups raise in the
  test process (autouse fixture) and in every child process (the guard wrapper, which also checks on start that a connection to two documentation addresses and to the loopback is refused, and exits 99 otherwise);
* the real child processes are only started through the wrapper, and the fixture ``guarded`` fails every test that needs it unless the wrapper's own self-check passed;
* the tests of the parent use a fake child that counts through the REAL throttle counter (``_count``, cap, exit 87, summary line) but never opens a socket, and a fake identity checker;
* the log formats the classification reads are made by the REAL ``throttle._with_mirrors`` with a fake ``send`` (no socket), so a change of the throttle's wording cannot silently change a result.

What is pinned: the numbers of ADDENDUM 2 (read from the addendum's own text), the order of the first order's cells, the three result classes, the follow-up triggers (i) and (ii) and their order, the rule that a
follow-up needs at least four requests left, ``not_run`` cells, the cap (a constant, not raisable by ``--cap``) and the cut by the counter, the identity check before every cell (in the cell's environment, with an
expected-values file made for the cell's cap; a failure stops the run with exit 4), the environment of a cell (no inherited ``V2_*``, ``V2_HTTP_LOG=1``, ``V2_CACHE=0``, one fresh cache folder per cell), what is published
(no line that names a class; the CSVs), the verification of request counts (flag when records and the counter differ), that the child runs C*'s own collection call (same arguments and order as
``controller.collect_all``) with ONLY the mirror choice replaced, and that real children work against the real ``controller`` when every connection is refused.
"""

from __future__ import annotations

import ast
import csv
import inspect
import io
import json
import os
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

V2 = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(V2 / "benchmark"))
sys.path.insert(0, str(V2 / "Get_data"))
import e7b_vizier_diag as D  # noqa: E402

CSTAR = "d6de991dd12038608a70f648a085b163a998b7c3"
ADDENDUM2 = V2 / "benchmark" / "independent_fields_b_scores" / "e7b_rless_stage4" / "ADDENDUM2_E7B_RLESS_STAGE4_2026-12-10.md"
WAVE0_FAILED = ["twomass", "allwise", "nvss", "tgss", "vlass", "xmm", "chandra", "ztf_periodic", "galaxy_zoo_desi"]  # the nine collectors of wave 0 / method B, in ADDENDUM 2's order
FIELD = {"ra": 353.57611, "dec": -24.22222, "radius_arcmin": 12.0, "n_objects": 5}
CFA, CDS, IUCAA, NAO = (D.MIRRORS[k] for k in ("cfa", "cds", "iucaa", "nao"))

GUARD_PRELUDE = r'''
import errno, socket, sys


class Blocked(ConnectionRefusedError):
    pass


def _refuse(*args, **kwargs):
    raise Blocked(errno.ECONNREFUSED, "blocked by the test guard: tests never reach the network")


def _no_lookup(*args, **kwargs):
    raise socket.gaierror(socket.EAI_NONAME, "blocked by the test guard")


socket.socket.connect = _refuse
socket.socket.connect_ex = lambda self, address: errno.ECONNREFUSED
socket.create_connection = _refuse
socket.getaddrinfo = _no_lookup
socket.gethostbyname = _no_lookup
socket.gethostbyname_ex = _no_lookup
'''

GUARD_CHECK = r'''
for target in (("127.0.0.1", 9), ("192.0.2.1", 80), ("198.51.100.7", 443)):  # loopback and the documentation ranges of RFC 5737: nothing real is addressed if the guard failed
    for how in ("create_connection", "connect", "lookup"):
        try:
            if how == "create_connection":
                socket.create_connection(target, timeout=1)
            elif how == "connect":
                s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                s.settimeout(1)
                s.connect(target)
            else:
                socket.getaddrinfo("guard-check.invalid", 443)  # RFC 2606: cannot resolve
        except (Blocked, socket.gaierror):
            continue
        except OSError as exc:  # any other error means the guard did not stop the attempt
            print("GUARD FAILED", target, how, repr(exc))
            sys.exit(99)
        print("GUARD FAILED: connected", target, how)
        sys.exit(99)
'''

# The wrapper the real children run through: guard on, self-check, no pauses, then the tool as ``__main__``.
WRAPPER = GUARD_PRELUDE + GUARD_CHECK + r'''
import runpy
sys.path.insert(0, GET_DATA)
import throttle
throttle.MIN_PAUSE_S = throttle.MAX_PAUSE_S = 0.0
if "--selfcheck" in sys.argv:
    print("GUARD OK")
    sys.exit(0)
runpy.run_path(TOOL, run_name="__main__")
'''

# A fake cell child with the real child's protocol: it counts every request through the REAL throttle counter (cap, exit 87, summary line), writes the events file (send and log records) and the child JSON; it never
# opens a socket.  Behaviour per cell, found by "<collector>|<mirror short name>|<radius>", "<collector>|<mirror>", "<collector>", "*": {"steps": [{"send": {...}, "log": "..."}], "result": {...}, ...}.
FAKE_CHILD = r'''
import argparse, json, os, sys, time
from pathlib import Path
sys.path.insert(0, os.environ["FAKE_GET_DATA"])
import throttle

ap = argparse.ArgumentParser()
for f in ("--child", "--name", "--mirror", "--work", "--child-out", "--events"):
    ap.add_argument(f)
for f in ("--ra", "--dec", "--radius"):
    ap.add_argument(f, type=float)
a = ap.parse_args()
state_path = Path(os.environ["FAKE_STATE"])
state = json.loads(state_path.read_text())
short = {h: k for k, h in json.loads(os.environ["FAKE_MIRRORS"]).items()}[a.mirror]
beh, used = {}, None
for key in (f"{a.name}|{short}|{a.radius:g}", f"{a.name}|{short}", a.name, "*"):
    if key in state["behaviour"]:
        beh, used = state["behaviour"][key], key
        break
seen = {k: v for k, v in os.environ.items() if k.startswith("V2_") or k in ("XDG_CACHE_HOME", "PIP_CONSTRAINT")}
state["calls"].append({"key": used, "name": a.name, "mirror": short, "radius": a.radius, "argv": sys.argv[1:], "env": seen, "pid": os.getpid()})
state_path.write_text(json.dumps(state))
print("QSO: 123 objects, STAR: 456, primary classes {'QSO': 5}")  # lines that must never be published
for line in beh.get("log_lines", []):
    print(line)
if beh.get("sleep"):
    time.sleep(beh["sleep"])
events = Path(a.events)


def emit(rec):
    with open(events, "a") as fh:
        fh.write(json.dumps(rec) + "\n")


for step in beh.get("steps", [{"send": {}, "log": "200 plain"}]):
    send = step.get("send")
    if send is not None:
        host = send.get("host", a.mirror)
        throttle._count(f"https://{host}/viz-bin/votable")
        if not step.get("no_event"):
            rec = {"kind": "send", "host": host, "method": "POST", "path": "/viz-bin/votable", "timeout": send.get("timeout", [10.0, 60.0]), "status": send.get("status", 200), "exception": send.get("exception"),
                   "bytes": send.get("bytes", 100), "seconds": send.get("seconds", 1.0)}
            if "body_head" in send:
                rec["body_head"] = send["body_head"]
            emit(rec)
    if "log" in step:
        emit({"kind": "log", "thread": a.name, "host": a.mirror, "outcome": step["log"], "seconds": 1.0})
out = Path(a.child_out)
if beh.get("no_result"):
    pass
else:
    result = {"collector": a.name, "status": "ok", "rows": 3, "elapsed_seconds": 1.5, "output_file": "x.csv", "error": "", "cache": "off", **beh.get("result", {})}
    thresholds = beh.get("thresholds", {"vizier_read_timeout_s": 60.0, "connect_timeout_s": 10.0, "collector_budget_s": 300.0})
    out.write_text(json.dumps({"kind": "cell", "collector": a.name, "pid": os.getpid(), "pinned_host": a.mirror, "radius_arcmin": a.radius, "thresholds": thresholds, "result": result}))
sys.stdout.flush()
if not beh.get("no_summary_line"):
    throttle._cap_write_summary()
os._exit(beh.get("exit", 0))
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
if os.path.basename(a.expect_effective) == os.environ.get("FAKE_IDENT_FAIL_ON", ""):
    problems.append("forced failure")
json.dump({"cap_read": got, "cstar": a.cstar, "problems": problems, "xdg": os.environ.get("XDG_CACHE_HOME"), "expected_file": os.path.basename(a.expect_effective)}, open(a.out_json, "w"))
sys.exit(1 if problems else 0)
'''


# ---- behaviours of the fake child ---------------------------------------------------------------------------------------------------------------------------
def step(status=200, log="200 plain", seconds=1.0, exception=None, nbytes=100, timeout=(10.0, 60.0), host=None, body_head=None, **extra):
    send = {"status": status, "seconds": seconds, "exception": exception, "bytes": nbytes, "timeout": list(timeout), **({"host": host} if host else {}), **({"body_head": body_head} if body_head is not None else {})}
    return {"send": send, "log": log, **extra}


def beh_ok(seconds=1.0, **kw):
    return {"steps": [step(seconds=seconds)], **kw}


def beh_not_held(**kw):
    """The shape of a tableless answer of a mirror that lacks the catalogue: the answer, then the existence probe that says "lacks"; the collector ends in error."""
    return {"steps": [step(log="200 plain tableless", **{"nbytes": 150}), step(log="probe 200 lacks", nbytes=150)],
            "result": {"status": "error", "rows": 0, "error": "RuntimeError('VizieR: no mirror gave II/246/out: no table, and the mirror lacks the catalogue')"}, **kw}


def beh_fail(kind="504", **kw):
    if kind == "504":
        return {"steps": [step(status=504, log="504 plain", seconds=2.0)], "result": {"status": "error", "rows": 0, "error": "HTTPError('504 Server Error: Gateway Time-out for url: https://x')"}, **kw}
    if kind == "503":
        return {"steps": [step(status=503, log="503 plain", seconds=2.0)], "result": {"status": "error", "rows": 0, "error": "HTTPError('503 Server Error: Service Unavailable for url: https://x')"}, **kw}
    if kind == "timeout":
        return {"steps": [step(status=None, exception="ReadTimeout", log="ReadTimeout", seconds=60.3, nbytes=None)],
                "result": {"status": "error", "rows": 0, "error": "ReadTimeout(\"HTTPSConnectionPool: Read timed out. (read timeout=60)\")"}, **kw}
    if kind == "connect":
        return {"steps": [step(status=None, exception="ConnectionError", log="ConnectionError", seconds=0.1, nbytes=None)], "result": {"status": "error", "rows": 0, "error": "ConnectionError('refused')"}, **kw}
    raise AssertionError(kind)


def key(name, mirror=None, radius=None):
    return "|".join([name, *([mirror] if mirror else []), *([f"{radius:g}"] if radius is not None else [])])


@pytest.fixture(autouse=True)
def no_network_in_this_process(monkeypatch):
    """Belt and braces: whatever a test calls in this process cannot open a connection or look a name up."""
    import socket

    def refuse(*a, **k):
        raise ConnectionRefusedError("blocked by the test guard: tests never reach the network")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)


@pytest.fixture(autouse=True)
def no_run_info_cost(monkeypatch, request):
    if "real_run_info" in request.fixturenames:
        return

    def stub(a, input_names="auto", t0=None, note="", status="ok", env=None, out_name="out", **kw):
        (getattr(a, out_name) / "run_info.json").write_text(json.dumps({"note": note, "env": env, "status": status, **{k: v for k, v in kw.items() if k == "extra"}}))

    monkeypatch.setattr(D.RI, "write_args", stub)


@pytest.fixture(scope="session")
def guarded(tmp_path_factory):
    """The guard wrapper script; the fixture fails unless the wrapper's own self-check (connections to the loopback and two documentation addresses and a name lookup are all refused) passed."""
    path = tmp_path_factory.mktemp("guard") / "guarded_child.py"
    path.write_text(f"GET_DATA = {str(V2 / 'Get_data')!r}\nTOOL = {str(D.SELF)!r}\n" + WRAPPER)
    r = subprocess.run([sys.executable, str(path), "--selfcheck"], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0 and "GUARD OK" in r.stdout, f"the network guard does not work ({r.returncode}): {r.stdout} {r.stderr}; no test that starts a real child may run"
    return path


class Diag:
    """One diagnostic run with a fake child and a fake identity checker."""

    def __init__(self, tmp_path, monkeypatch):
        self.tmp = tmp_path
        self.child, self.ident = tmp_path / "fake_child.py", tmp_path / "ident.py"
        self.child.write_text(FAKE_CHILD)
        self.ident.write_text(IDENT)
        self.state = tmp_path / "state.json"
        self.fj = tmp_path / "field.json"
        self.fj.write_text(json.dumps(FIELD))
        self.exp = tmp_path / "collect_B.json"
        self.exp.write_text(json.dumps({"effective": {"C1B": True, "HTTP_CAP": 105}}))
        self.out, self.scratch = tmp_path / "out", tmp_path / "scratch"
        monkeypatch.setenv("FAKE_STATE", str(self.state))
        monkeypatch.setenv("FAKE_GET_DATA", str(V2 / "Get_data"))
        monkeypatch.setenv("FAKE_MIRRORS", json.dumps(D.MIRRORS))
        monkeypatch.setenv("V2_SOME_INHERITED_SWITCH", "1")  # must not reach a cell

    def go(self, behaviour=None, extra=(), run=True):
        # by default every cell sends one request and the collector is ok
        self.state.write_text(json.dumps({"behaviour": behaviour or {}, "calls": []}))
        argv = ["--field-json", str(self.fj), "--cstar", CSTAR, "--expected", str(self.exp), "--scratch", str(self.scratch), "--out", str(self.out), "--child-script", str(self.child),
                "--identity-tool", str(self.ident), *(["--run"] if run else []), *extra]
        return D.main(argv)

    @property
    def report(self):
        return json.loads((self.out / "diag_report.json").read_text())

    def calls(self):
        return json.loads(self.state.read_text())["calls"]

    def cells(self):
        return self.report["cells"]

    def by_id(self):
        return {c["id"]: c for c in self.cells()}

    def files(self):
        return sorted(p.relative_to(self.out).as_posix() for p in self.out.rglob("*") if p.is_file())


@pytest.fixture
def diag(tmp_path, monkeypatch):
    return Diag(tmp_path, monkeypatch)


# --- the numbers of ADDENDUM 2 ---------------------------------------------------------------------------------------------
def test_the_constants_are_the_numbers_of_addendum_2_read_from_its_own_text():
    text = ADDENDUM2.read_text()
    assert "**50건**" in text and D.HARD_CAP == 50
    assert "11개 × 2곳 = **22칸**" in text and len(D.COLLECTORS) == 11 and len(D.first_order_specs(D.COLLECTORS, 12.0)) == 22
    assert "반지름은 0파와 같은 **12′**" in text and "0.2′로 한 번" in text and D.FOLLOWUP_RADIUS_ARCMIN == 0.2
    assert "**남은 상한이 4건 이상일 때만**" in text and D.MIN_LEFT_FOR_FOLLOWUP == 4
    assert "**응답 시간이 읽기 시간 초과 문턱의 80 % 이상**" in text and D.SLOW_FRACTION == 0.8
    assert "cfa와 cds, **단일 미러**" in text and "수집기마다 cfa, cds 순" in text and D.FIRST_ORDER_MIRRORS == ("cfa", "cds")
    assert "세 번째 미러(iucaa; HTTP 상태를 받지 못하면 nao)" in text and D.THIRD_MIRRORS == ("iucaa", "nao")
    assert "(twomass, allwise, nvss, tgss, vlass, xmm, chandra, ztf_periodic, galaxy_zoo_desi)" in text and list(D.FAILED_NINE) == WAVE0_FAILED
    assert "**칸의 결과는 셋**" in text and [x for x in ("성공", "보유 안 함", "실패") if f"**{x}**" in text] == ["성공", "보유 안 함", "실패"]
    assert [D.LABEL_KO[c] for c in (D.SUCCESS, D.NOT_HELD, D.FAILURE)] == ["성공", "보유 안 함", "실패"] and D.LABEL_KO[D.NOT_RUN] == "미실행"
    assert "(i)을 모두 먼저, 그다음 (ii)" in text
    assert "**순서 고정**: 대조 2개 먼저" in text and D.COLLECTORS == D.CONTROLS + D.FAILED_NINE and len(D.CONTROLS) == 2


def test_the_mirrors_are_the_throttles_hosts():
    import throttle

    assert set(D.MIRRORS.values()) <= set(throttle.VIZIER_HOSTS)
    assert D.MIRRORS == {"cfa": "vizier.cfa.harvard.edu", "cds": "vizier.cds.unistra.fr", "iucaa": "vizier.iucaa.in", "nao": "vizier.nao.ac.jp"}
    assert set(D.FIRST_ORDER_MIRRORS) | set(D.THIRD_MIRRORS) == set(D.MIRRORS) and not set(D.FIRST_ORDER_MIRRORS) & set(D.THIRD_MIRRORS)


def test_the_nine_collectors_exist_and_the_controls_are_fixed_collectors_that_were_not_errors_in_wave_0_and_are_in_the_footprint_of_this_field():
    import controller
    import footprint

    assert [c for c in D.COLLECTORS if c not in controller.COLLECTORS] == [] and len(set(D.COLLECTORS)) == 11
    assert D.CONTROLS == ("sga2020", "galex") and not set(D.CONTROLS) & set(WAVE0_FAILED)
    for name in D.CONTROLS:
        module = controller._load_collector(name)
        assert getattr(module, "FOOTPRINT", None) is None or not footprint.outside(module.FOOTPRINT, FIELD["ra"], FIELD["dec"], FIELD["radius_arcmin"]), name
        assert "vizier" in inspect.getsource(module).lower(), f"{name}: a control must use the same collection function (VizieR) as the nine"
    for name in WAVE0_FAILED:  # the nine are inside their footprints too, or the cell would send nothing (a collector outside its footprint answers without a request)
        assert not footprint.outside(getattr(controller._load_collector(name), "FOOTPRINT", None), FIELD["ra"], FIELD["dec"], FIELD["radius_arcmin"]), name


def test_the_first_order_is_controls_first_then_the_nine_each_on_cfa_then_cds():
    specs = D.first_order_specs(D.COLLECTORS, 12.0)
    assert [(s["collector"], s["mirror"]) for s in specs] == [(c, m) for c in ["sga2020", "galex", *WAVE0_FAILED] for m in ("cfa", "cds")]
    assert [s["seq"] for s in specs] == list(range(1, 23)) and len({s["id"] for s in specs}) == 22 and all(s["radius_arcmin"] == 12.0 and s["kind"] == "first" for s in specs)
    assert all(s["host"] == D.MIRRORS[s["mirror"]] for s in specs) and specs[0]["id"] == "01_first_sga2020_cfa_r12"


# --- arguments and the plan ------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("cap", ["51", "100", "0", "-1", "x"])
def test_the_cap_cannot_be_raised_above_the_constant_or_set_to_nonsense(diag, cap):
    with pytest.raises(SystemExit) as e:
        diag.go(extra=["--cap", cap], run=False)
    assert e.value.code == 2
    assert not diag.out.exists() and not diag.scratch.exists()


@pytest.mark.parametrize("args", [["--collectors", "twomass,nope"], ["--collectors", "twomass,twomass"], ["--collectors", ","], ["--collectors", "lotss"]])
def test_bad_collector_lists_are_refused_before_anything_runs(diag, args):
    with pytest.raises(SystemExit) as e:
        diag.go(extra=args, run=False)
    assert e.value.code == 2 and not diag.out.exists()


def test_missing_arguments_are_refused():
    with pytest.raises(SystemExit) as e:
        D.main(["--run"])
    assert e.value.code == 2


def test_without_run_only_the_plan_is_printed_and_nothing_is_created(diag, capsys):
    assert diag.go(run=False) == 0
    plan = json.loads(capsys.readouterr().out)
    assert plan["hard_cap"] == 50 and "nothing is sent" in plan["mode"] and len(plan["first_order_cells"]) == 22 and plan["first_order_cells"][0] == "01_first_sga2020_cfa_r12"
    assert plan["followup_radius_arcmin"] == 0.2 and plan["min_left_for_followup"] == 4 and plan["slow_fraction"] == 0.8 and plan["third_mirrors"] == ["iucaa", "nao"]
    assert not diag.out.exists() and not diag.scratch.exists() and json.loads(diag.state.read_text())["calls"] == [] if diag.state.exists() else True


def test_a_non_empty_out_folder_is_refused_so_the_requests_are_not_spent_twice(diag):
    diag.out.mkdir(parents=True)
    (diag.out / "old.txt").write_text("x")
    assert diag.go() == 2
    assert json.loads(diag.state.read_text())["calls"] == []


# --- what the real throttle logs (no socket: a fake send), and how the tool reads it ------------------------------------------------------------------------
class Resp:
    def __init__(self, status=200, text="", content_type="application/x-votable+xml"):
        self.status_code, self.text = status, text
        self.content = text.encode()
        self.headers = {"Content-Type": content_type}


TABLE = "<VOTABLE><RESOURCE><TABLE ID='t'><FIELD name='a'/><DATA><TABLEDATA><TR><TD>1</TD></TR></TABLEDATA></DATA></TABLE></RESOURCE></VOTABLE>"
EMPTY = "<VOTABLE><RESOURCE><TABLE ID='t'><FIELD name='a'/></TABLE></RESOURCE></VOTABLE>"
NO_TABLE = "<VOTABLE version='1.4'><RESOURCE></RESOURCE></VOTABLE>"
NOT_FOUND = '<VOTABLE><RESOURCE><INFO name="ERROR" value="Table or Catalog not found"/></RESOURCE></VOTABLE>'
DB_DOWN = '<VOTABLE><RESOURCE><INFO name="ERROR" value="The database is not currently reachable. -- no connection"/></RESOURCE></VOTABLE>'
CUT = "<VOTABLE><RESOURCE><TABLE ID='t'><FIELD name='a'/><DATA><TABLEDATA><TR><TD>1</TD>"
BODY = "-source=II/246/out\n-c=353.57611 -24.22222\n-c.rm=12\n-out.form=mini\n-out.max=50"


def real_outcomes(monkeypatch, tmp_path, host, answers):
    """Run the REAL ``throttle._with_mirrors`` with one mirror (as the tool pins it) and a fake ``send`` that gives ``answers`` in turn (a Resp, or an exception to raise); the outcome texts it logged and what it raised/returned."""
    import requests
    import throttle

    monkeypatch.setenv("V2_CACHE", "0")
    monkeypatch.setenv("V2_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "xdg"))
    monkeypatch.delenv("V2_VIZIER_FORM", raising=False)
    monkeypatch.setattr(throttle, "pause", lambda: 0.0)
    monkeypatch.setattr(throttle, "_unreachable", {})
    monkeypatch.setattr(throttle, "_preferred", {"host": None, "until": 0.0})
    monkeypatch.setattr(throttle, "_vizier_order", lambda h, catalog=None: [host])  # exactly the tool's replacement
    logged, queue, sent = [], list(answers), []
    monkeypatch.setattr(throttle, "_log", lambda h, outcome, started: logged.append(str(outcome)))

    def send(self, method, url, *a, **kw):
        sent.append(url)
        item = queue.pop(0)
        if isinstance(item, BaseException):
            raise item
        return item

    request = throttle._with_mirrors(send)
    try:
        got = request(object(), "POST", f"https://{host}/viz-bin/votable", data=BODY, timeout=(10.0, 60.0))
        end = ("returned", got.status_code)
    except Exception as exc:  # noqa: BLE001
        end = ("raised", type(exc).__name__, str(exc)[:80])
    assert not queue, "the fake mirror was not asked as many times as the test expected"
    assert requests  # imported for the exception classes of the callers
    return logged, end, len(sent)


@pytest.mark.parametrize("host,answers,outcomes,state,sent", [
    # CfA: a table; an empty table; the three table-less shapes (probe holds / probe lacks / error reason 'not found'); a database error twice; 504; ReadTimeout; a cut answer; a probe that fails
    (CFA, [Resp(200, TABLE)], ["200 plain"], "ok", 1),
    (CFA, [Resp(200, EMPTY)], ["200 plain empty 1"], "ok", 1),
    (CFA, [Resp(200, NO_TABLE), Resp(200, TABLE)], ["200 plain tableless", "probe 200 holds"], "ok", 2),
    (CFA, [Resp(200, NO_TABLE), Resp(200, NO_TABLE)], ["200 plain tableless", "probe 200 lacks"], "lacks", 2),
    (CFA, [Resp(200, NOT_FOUND)], ["200 plain tableless error: Table or Catalog not found"], "lacks", 1),
    (CFA, [Resp(200, DB_DOWN), Resp(200, DB_DOWN)], ["200 plain tableless error: The database is not currently reachable. -- no connection"] * 2, "failure", 2),
    (CFA, [Resp(504, "")], ["504 plain"], "failure", 1),
    (CFA, [__import__("requests").exceptions.ReadTimeout("read timed out")], ["ReadTimeout"], "failure", 1),
    (CFA, [Resp(200, CUT)], ["200 truncated"], "failure", 1),
    (CFA, [Resp(200, NO_TABLE), Resp(503, "")], ["200 plain tableless", "probe 503 error"], "failure", 2),
    (CFA, [Resp(200, NO_TABLE), __import__("requests").exceptions.ConnectionError("refused")], ["200 plain tableless", "probe ConnectionError"], "failure", 2),
    (CFA, [Resp(200, NO_TABLE), Resp(200, DB_DOWN), Resp(200, DB_DOWN)], ["200 plain tableless", "probe backend error, again: The database is not currently reachable. -- no connection", "probe 200 backend"], "failure", 3),
    # CDS (the first of throttle.VIZIER_HOSTS) is not asked for an existence probe: a table-less answer there is the answer
    (CDS, [Resp(200, NO_TABLE)], ["200 plain tableless"], None, 1),
    (CDS, [Resp(200, TABLE)], ["200 plain"], "ok", 1),
])
def test_the_real_throttle_logs_the_texts_the_tool_reads(monkeypatch, tmp_path, host, answers, outcomes, state, sent):
    logged, end, n = real_outcomes(monkeypatch, tmp_path, host, answers)
    assert logged == outcomes and n == sent, (logged, end)
    assert [D.outcome_state(o) for o in logged] and D.final_state(logged) == state


def test_a_collector_ending_after_a_table_that_came_is_a_failure_of_parsing_not_of_the_mirror(monkeypatch, tmp_path):
    logged, end, _ = real_outcomes(monkeypatch, tmp_path, CFA, [Resp(200, TABLE)])
    assert end[0] == "returned" and D.final_state(logged) == "ok"
    assert D.classify("error", 1, 0, False, logged, True)[0] == D.FAILURE and "parsing" in D.classify("error", 1, 0, False, logged, True)[1]


@pytest.mark.parametrize("outcome,state", [
    ("200 plain", "ok"), ("200 plain empty 2", "ok"), ("200 plain tableless", None), ("200", "ok"), ("404", "failure"), ("503 plain", "failure"), ("200 truncated", "failure"),
    ("200 plain tableless error: Table or Catalog not found", "lacks"), ("200 plain tableless error: TABLE OR CATALOG NOT FOUND", "lacks"), ("200 plain tableless error: no connection", "failure"),
    ("ReadTimeout", "failure"), ("ConnectTimeout", "failure"), ("ChunkedEncodingError", "failure"), ("probe 200 holds", "ok"), ("probe 200 lacks", "lacks"), ("probe 200 backend", "failure"),
    ("probe 503 error", "failure"), ("probe ReadTimeout", "failure"), ("probe backend error, again: x", "failure"), ("confirm 200 empty table", "ok"), ("confirm 200 rows", "ok"), ("confirm 200 no table", None),
    ("confirm 200 not found: Table or Catalog not found", "lacks"), ("confirm 200 backend: x", "failure"), ("confirm 503 error", "failure"), ("confirm ReadTimeout", "failure"), ("  200 plain  ", "ok"),
])
def test_outcome_state_table(outcome, state):
    assert D.outcome_state(outcome) == state


def test_the_last_meaningful_outcome_decides():
    assert D.final_state([]) is None
    assert D.final_state(["200 plain tableless"]) is None
    assert D.final_state(["ReadTimeout", "200 plain"]) == "ok"
    assert D.final_state(["200 plain", "ReadTimeout"]) == "failure"
    assert D.final_state(["200 plain tableless", "probe 200 lacks", "200 plain tableless"]) == "lacks"


# --- classify ---------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("status,intended,code,stopped,outcomes,have,expected", [
    ("ok", 1, 0, False, ["200 plain"], True, D.SUCCESS),
    ("empty", 1, 0, False, ["200 plain empty 1"], True, D.SUCCESS),  # 0 rows is a success
    ("empty", 2, 0, False, ["200 plain tableless", "probe 200 holds"], True, D.SUCCESS),
    ("error", 2, 0, False, ["200 plain tableless", "probe 200 lacks"], True, D.NOT_HELD),
    ("error", 1, 0, False, ["200 plain tableless error: Table or Catalog not found"], True, D.NOT_HELD),
    ("error", 1, 0, False, ["504 plain"], True, D.FAILURE),
    ("error", 1, 0, False, ["ReadTimeout"], True, D.FAILURE),
    ("timeout", 1, 0, False, ["ReadTimeout"], True, D.FAILURE),  # the collector's own budget ran out
    ("error", 1, 0, False, [], True, D.FAILURE),  # nothing says the mirror holds it
    ("error", 2, 0, False, ["200 plain tableless", "probe 200 lacks", "200 plain tableless"], True, D.NOT_HELD),
    ("ok", 1, 87, True, ["200 plain"], True, D.CUT),  # the cap ended the call, whatever was read
    ("ok", 1, 87, False, [], True, D.CUT),
    (None, 1, 0, False, ["200 plain"], False, D.INVALID),  # no readable result
    ("ok", 0, 0, False, [], True, D.INVALID),  # nothing went to the intended mirror
    ("outside_footprint", 0, 0, False, [], True, D.INVALID),
])
def test_classify(status, intended, code, stopped, outcomes, have, expected):
    cls, why = D.classify(status, intended, code, stopped, outcomes, have)
    assert cls == expected and why


def test_a_table_less_answer_with_a_database_error_is_a_failure_not_a_missing_catalogue():
    assert D.classify("error", 2, 0, False, ["200 plain tableless error: The database is not currently reachable. -- no connection"] * 2, True)[0] == D.FAILURE


# --- the follow-up triggers ----------------------------------------------------------------------------------------------------
def rec_of(cls, kind="first", error="", outcomes=(), max_s=1.0, timeouts=((10.0, 60.0),), thresholds=None, collector="twomass", mirror="cfa"):
    return {"kind": kind, "class": cls, "error": error, "outcomes": list(outcomes), "max_response_s": max_s, "sends": [{"timeout": list(t)} for t in timeouts], "thresholds": thresholds or {"vizier_read_timeout_s": 60.0},
            "collector": collector, "mirror": mirror}


@pytest.mark.parametrize("rec,wanted", [
    (rec_of(D.FAILURE, error="ReadTimeout('Read timed out. (read timeout=60)')"), True),
    (rec_of(D.FAILURE, error="ChunkedEncodingError('Response ended prematurely')", outcomes=["ChunkedEncodingError"]), True),
    (rec_of(D.FAILURE, outcomes=["200 truncated"]), True),
    (rec_of(D.FAILURE, outcomes=["ReadTimeout"]), True),
    (rec_of(D.FAILURE, error="HTTPError('504 Server Error')", outcomes=["504 plain"]), False),  # a failure that says nothing about time or size and was fast
    (rec_of(D.FAILURE, error="ConnectionError('refused')", outcomes=["ConnectionError"]), False),
    (rec_of(D.SUCCESS, max_s=47.9), False),  # just below 80 % of 60 s
    (rec_of(D.SUCCESS, max_s=48.0), True),  # exactly 80 %: "80 % or more", whatever the result
    (rec_of(D.NOT_HELD, max_s=55.0), True),
    (rec_of(D.FAILURE, max_s=50.0, error="HTTPError('500')"), True),
    (rec_of(D.SUCCESS, max_s=24.0, timeouts=((10.0, 30.0),)), True),  # the read time-out the sends were given (30 s) outranks astroquery's 60 s
    (rec_of(D.SUCCESS, max_s=24.0, timeouts=()), False),  # no send carried one: the configured 60 s
    (rec_of(D.NOT_HELD, error="Table or Catalog not found"), False),
    (rec_of(D.SUCCESS, error="", max_s=None), False),
    (rec_of(D.CUT, error="ReadTimeout"), False),  # unfinished cells never trigger
    (rec_of(D.INVALID, error="ReadTimeout"), False),
    (rec_of(D.NOT_RUN, error="ReadTimeout"), False),
    (rec_of(D.SUCCESS, error="ReadTimeout earlier", outcomes=["ReadTimeout", "200 plain"]), False),  # the error text counts only for a failed cell
    (rec_of(D.NOT_HELD, error="read timed out", outcomes=["ReadTimeout"]), False),
    (rec_of(D.FAILURE, kind="followup_i", error="ReadTimeout"), False),  # only first-order cells have follow-ups
    (rec_of(D.FAILURE, kind="followup_ii", max_s=60.0), False),
])
def test_followup_i_triggers(rec, wanted):
    assert D.wants_followup_i(rec)[0] is wanted


def test_the_read_timeout_is_the_largest_one_a_request_was_given_else_the_configured_one():
    assert D.read_timeout_of({"sends": [{"timeout": [10.0, 30.0]}, {"timeout": [10.0, 45.0]}], "thresholds": {"vizier_read_timeout_s": 60.0}}) == 45.0
    assert D.read_timeout_of({"sends": [{"timeout": None}], "thresholds": {"vizier_read_timeout_s": 60.0}}) == 60.0
    assert D.read_timeout_of({"sends": [], "thresholds": None}) is None


@pytest.mark.parametrize("classes,wanted", [
    ((D.SUCCESS, D.FAILURE), True), ((D.FAILURE, D.SUCCESS), True), ((D.SUCCESS, D.SUCCESS), False), ((D.FAILURE, D.FAILURE), False), ((D.NOT_HELD, D.FAILURE), False),
    ((D.SUCCESS, D.NOT_HELD), False), ((D.NOT_HELD, D.NOT_HELD), False), ((D.SUCCESS, D.NOT_RUN), False), ((D.SUCCESS, D.CUT), False), ((D.SUCCESS, D.INVALID), False), ((D.FAILURE,), False),
])
def test_followup_ii_triggers_only_on_success_against_failure(classes, wanted):
    assert D.wants_followup_ii([{"class": c} for c in classes]) is wanted


@pytest.mark.parametrize("text,yes", [("ReadTimeout", True), ("Read timed out. (read timeout=60)", True), ("ConnectTimeout", True), ("Gateway Time-out", True), ("a mirror cut off a VOTable before </VOTABLE>", True),
                                      ("ChunkedEncodingError", True), ("IncompleteRead(0 bytes read)", True), ("response too large", True), ("exceeded maximum number of rows", True), ("504 plain", False),
                                      ("ConnectionError('refused')", False), ("Table or Catalog not found", False), ("", False), (None, False),
                                      ("socket.timeout: timed out", True), ("Connection to x timed-out", True), ("TIMEOUT", True),
                                      # urllib3 opens every connection failure with "Max retries exceeded": that alone says nothing about time or size
                                      ("ProxyError(MaxRetryError(\"HTTPSConnectionPool(host='x', port=443): Max retries exceeded with url: /viz-bin/votable (Caused by ProxyError('Unable to connect to proxy'))\"))", False),
                                      ("MaxRetryError('Max retries exceeded with url (Caused by NewConnectionError: Failed to establish a new connection)')", False),
                                      ("Max retries exceeded with url (Caused by ConnectTimeoutError('Connection to x timed out. (connect timeout=10)'))", True),
                                      ("Request exceeds the maximum number of rows", True), ("query exceeded the limit", True)])
def test_the_error_text_that_points_at_a_timeout_or_the_size_of_the_answer(text, yes):
    assert D.pointing_at_timeout_or_size(text) is yes


# --- the run: the first order ----------------------------------------------------------------------------------------------
def test_a_run_where_everything_answers_is_complete_and_leaves_the_products(diag):
    assert diag.go() == 0
    r = diag.report
    assert r["status"] == "complete" and r["sent_total"] == 22 and r["reasons"] == [] and len(r["cells"]) == 22 and len(r["calls"]) == 22
    assert all(c["class"] == D.SUCCESS and c["requests"] == 1 and c["kind"] == "first" for c in r["cells"])
    assert [(c["name"], c["mirror"]) for c in diag.calls()] == [(n, m) for n in ["sga2020", "galex", *WAVE0_FAILED] for m in ("cfa", "cds")]
    assert r["by_host_total"] == {CDS: 11, CFA: 11}
    assert r["verification"]["flag"] is False and r["verification"]["sum_counter"] == 22
    assert r["reading_guards"]["controls_finished_on_both_mirrors"] is True and r["reading_guards"]["collectors_not_held_on_both_mirrors"] == []
    f = diag.files()
    for name in ("diag_report.json", "cells.csv", "http_requests.csv", "http_log_lines.csv", "run_info.json", "logs/01_first_sga2020_cfa_r12.txt", "caps/01_first_sga2020_cfa_r12.jsonl", "identity/22_first_galaxy_zoo_desi_cds_r12.json"):
        assert name in f, name
    rows = list(csv.DictReader(open(diag.out / "cells.csv")))
    assert [x["id"] for x in rows][:3] == ["01_first_sga2020_cfa_r12", "02_first_sga2020_cds_r12", "03_first_galex_cfa_r12"] and rows[0]["class"] == "success" and rows[0]["class_ko"] == "성공" and rows[0]["requests"] == "1"
    assert rows[0]["read_timeout_s"] == "10.0" or rows[0]["read_timeout_s"] == "60.0"
    assert len(list(csv.DictReader(open(diag.out / "http_requests.csv")))) == 22 and len(list(csv.DictReader(open(diag.out / "http_log_lines.csv")))) == 22


def test_the_children_get_the_pinned_host_the_radius_and_the_field_centre(diag):
    assert diag.go() == 0
    calls = diag.calls()
    first = calls[0]["argv"]
    assert first[first.index("--ra") + 1] == "353.57611" and first[first.index("--dec") + 1] == "-24.22222" and first[first.index("--radius") + 1] == "12.0"
    assert first[first.index("--mirror") + 1] == CFA and calls[1]["argv"][calls[1]["argv"].index("--mirror") + 1] == CDS
    assert diag.report["ra"] == 353.57611 and diag.report["radius_arcmin"] == 12.0 and diag.report["order"] == list(D.COLLECTORS)


def test_a_subset_runs_in_the_given_order(diag):
    assert diag.go(extra=["--collectors", "chandra,twomass"]) == 0
    assert [(c["name"], c["mirror"]) for c in diag.calls()] == [("chandra", "cfa"), ("chandra", "cds"), ("twomass", "cfa"), ("twomass", "cds")] and diag.report["sent_total"] == 4


def test_the_cap_cuts_the_call_the_counter_ends_and_the_rest_is_not_run(diag):
    # 3 requests per cell: 16 cells use 48 of 50; the 17th gets a cap of 2, is ended by the counter (exit 87) and the other five are not run
    beh = {"*": {"steps": [step(), step(), step()]}}
    assert diag.go(beh) == 0
    r = diag.report
    cells = r["cells"]
    assert [c["class"] for c in cells[:16]] == [D.SUCCESS] * 16 and cells[16]["class"] == D.CUT and cells[16]["requests"] == 2 and cells[16]["cap"] == 2 and cells[16]["exit_code"] == 87
    assert [c["class"] for c in cells[17:22]] == [D.NOT_RUN] * 5 and all(c["requests"] == 0 and "requests left" in c["why"] for c in cells[17:22])
    assert r["sent_total"] == 50 and r["status"] == "partial" and len(diag.calls()) == 17 and len(cells) == 22
    assert [c["cap"] for c in r["calls"]][:3] == [50, 47, 44] and r["calls"][16]["cap"] == 2
    assert "INVARIANT" not in " ".join(r["reasons"])


def test_the_total_never_exceeds_the_cap_whatever_the_calls_send(diag):
    assert diag.go({"*": {"steps": [step()] * 200}}) == 0
    r = diag.report
    assert r["sent_total"] == 50 and sum(c["sent"] for c in r["calls"]) == 50 and all(c["sent"] <= c["cap"] for c in r["calls"]) and [c["class"] for c in r["cells"]][0] == D.CUT
    assert len(diag.calls()) == 1  # the first cell took the whole cap; no later cell has a request left


def test_a_lower_cap_bounds_the_run_and_the_cells_it_cuts_are_not_run(diag):
    assert diag.go(extra=["--cap", "10"]) == 0
    r = diag.report
    assert r["sent_total"] == 10 and r["cap_total"] == 10 and r["hard_cap"] == 50 and [c["class"] for c in r["cells"]] == [D.SUCCESS] * 10 + [D.NOT_RUN] * 12 and r["status"] == "partial"


def test_a_call_without_its_summary_line_counts_at_its_cap(diag):
    assert diag.go({key("sga2020", "cfa"): {"no_summary_line": True}}) == 0
    r = diag.report
    c0 = r["cells"][0]
    assert c0["requests"] == 50 and c0["requests_basis"] == "assumed_cap_no_summary_line" and r["sent_total"] == 50 + 0  # nothing is left for the other cells
    assert [c["class"] for c in r["cells"][1:]] == [D.NOT_RUN] * 21


def test_a_call_over_the_call_timeout_is_killed_counted_at_its_cap_and_not_classified_as_a_result(diag):
    assert diag.go({key("sga2020", "cfa"): {"sleep": 30, "no_result": True}}, extra=["--call-timeout", "2", "--cap", "20"]) == 0
    r = diag.report
    c0 = r["cells"][0]
    assert c0["timed_out"] is True and c0["requests"] == 20 and c0["class"] == D.INVALID and r["sent_total"] == 20


def test_a_cell_that_left_no_result_is_invalid_and_one_that_reached_another_host_too_is_counted_but_flagged(diag):
    assert diag.go({key("sga2020", "cfa"): {"no_result": True}, key("galex", "cfa"): {"steps": [step(), step(host="vizier.nao.ac.jp", log="200 plain")]}}) == 0
    cells = diag.by_id()
    assert cells["01_first_sga2020_cfa_r12"]["class"] == D.INVALID and "no readable result" in cells["01_first_sga2020_cfa_r12"]["why"]
    g = cells["03_first_galex_cfa_r12"]
    assert g["requests"] == 2 and g["requests_to_intended_mirror"] == 1 and g["requests_to_other_hosts"] == 1 and g["by_host"] == {CFA: 1, "vizier.nao.ac.jp": 1}


def test_the_report_and_the_headline_count_the_invalid_cells_next_to_the_status_complete(diag, capsys):
    beh = {key("sga2020", "cfa"): {"no_result": True},  # two first-order cells with no readable result (two, so that a headline that swapped the two numbers would show)
           key("galex", "cfa"): {"no_result": True},
           key("twomass", "cfa"): beh_fail("504"),  # fails at 12': follow-up (i) at 0.2'
           key("twomass", "cfa", 0.2): {"no_result": True}}  # and that follow-up leaves no result either
    assert diag.go(beh) == 0
    r = diag.report
    assert r["status"] == "complete"  # every first-order cell has a result of some kind, an invalid one included: that is why the invalid ones are counted
    inv = r["invalid_cells"]
    assert inv["first_order"] == ["01_first_sga2020_cfa_r12", "03_first_galex_cfa_r12"]
    assert len(inv["follow_up"]) == 1 and inv["follow_up"][0].endswith("_followup_i_twomass_cfa_r0.2")
    assert "invalid cells: 2 in the first order, 1 follow-up;" in capsys.readouterr().out


def test_a_run_without_invalid_cells_says_zero_of_them(diag, capsys):
    assert diag.go() == 0
    assert diag.report["invalid_cells"] == {"first_order": [], "follow_up": []}
    assert "invalid cells: 0 in the first order, 0 follow-up;" in capsys.readouterr().out


def test_the_three_classes_come_out_of_a_run_with_their_numbers(diag):
    beh = {key("twomass", "cfa"): beh_not_held(), key("twomass", "cds"): beh_not_held(), key("allwise", "cfa"): beh_fail("504"), key("allwise", "cds"): beh_ok(),
           key("nvss", "cfa"): beh_not_held()}  # nvss: not held on ONE mirror only
    assert diag.go(beh) == 0
    cells = diag.by_id()
    tw, aw = cells["05_first_twomass_cfa_r12"], cells["07_first_allwise_cfa_r12"]
    assert tw["class"] == D.NOT_HELD and tw["class_ko"] == "보유 안 함" and tw["requests"] == 2 and tw["http_statuses"] == [200, 200]
    assert aw["class"] == D.FAILURE and aw["class_ko"] == "실패" and aw["http_statuses"] == [504] and aw["status"] == "error" and "Gateway" in aw["error"]
    assert cells["08_first_allwise_cds_r12"]["class"] == D.SUCCESS
    guards = diag.report["reading_guards"]
    assert guards["collectors_not_held_on_both_mirrors"] == ["twomass"] and guards["controls_finished_on_both_mirrors"] is True


def test_the_recorded_numbers_of_a_cell(diag):
    beh = {key("galex", "cfa"): {"steps": [step(seconds=2.5, nbytes=1000), step(seconds=7.25, nbytes=34, log="200 plain empty 1")], "thresholds": {"vizier_read_timeout_s": 60.0, "connect_timeout_s": 10.0, "collector_budget_s": 300.0}}}
    assert diag.go(beh) == 0
    c = diag.by_id()["03_first_galex_cfa_r12"]
    assert c["max_response_s"] == 7.25 and c["bytes_total"] == 1034 and c["bytes_max"] == 1000 and c["read_timeout_s"] == 60.0 and c["budget_seconds"] == 300.0 and c["rows"] == 3 and c["outcomes"] == ["200 plain", "200 plain empty 1"]
    row = [r for r in csv.DictReader(open(diag.out / "cells.csv")) if r["id"] == c["id"]][0]
    assert row["max_response_s"] == "7.25" and row["bytes_total"] == "1034" and row["connect_timeout_s"] == "10.0" and row["collector_budget_s"] == "300.0" and row["http_statuses"] == "[200, 200]"


# --- controls and the reading guards -----------------------------------------------------------------------------------------
def test_when_a_control_did_not_finish_on_both_mirrors_the_table_is_not_to_be_read(diag):
    assert diag.go({key("galex", "cds"): {"no_result": True}}) == 0
    g = diag.report["reading_guards"]
    assert g["controls_finished_on_both_mirrors"] is False and g["table_not_read_without_finished_controls"] is True and "no rerun" in g["rule"]


def test_reading_guards_for_a_cut_run_and_a_subset_without_controls():
    cells = [{"kind": "first", "collector": c, "mirror": m, "class": D.SUCCESS} for c in D.CONTROLS for m in ("cfa", "cds")]
    assert D.reading_guards(cells, D.COLLECTORS)["controls_finished_on_both_mirrors"] is True
    cells[3]["class"] = D.CUT
    assert D.reading_guards(cells, D.COLLECTORS)["controls_finished_on_both_mirrors"] is False
    cells[3]["class"] = D.NOT_RUN
    assert D.reading_guards(cells, D.COLLECTORS)["table_not_read_without_finished_controls"] is True
    assert D.reading_guards([], ["twomass"])["controls_finished_on_both_mirrors"] is False  # no control in the run: nothing to read from
    cells[3]["class"] = D.SUCCESS
    one = [c for c in cells if c["collector"] == "galex"] + [{"kind": "first", "collector": "sga2020", "mirror": m, "class": D.SUCCESS} for m in ("cfa", "cds")]
    assert D.reading_guards(one, ["galex"])["controls_finished_on_both_mirrors"] is True and D.reading_guards([c for c in one if c["collector"] == "galex"], ["galex"])["controls_finished_on_both_mirrors"] is False  # both controls are needed, whatever subset ran


def test_a_failed_control_is_finished(diag):
    # "finished" is about the call, not the result: the ADDENDUM reads a control that failed as the sign of a failure outside (reading ①), which needs the table
    assert diag.go({key("sga2020", "cfa"): beh_fail("504"), key("galex", "cds"): beh_fail("timeout")}) == 0
    assert diag.report["reading_guards"]["controls_finished_on_both_mirrors"] is True


# --- follow-up cells in a run ------------------------------------------------------------------------------------------------
def test_a_slow_cell_gets_one_follow_up_at_0_2_arcmin_on_the_same_mirror(diag):
    assert diag.go({key("twomass", "cds"): beh_ok(seconds=50.0)}) == 0
    r = diag.report
    assert len(r["cells"]) == 23 and r["sent_total"] == 23
    f = r["cells"][22]
    assert f["kind"] == "followup_i" and f["collector"] == "twomass" and f["mirror"] == "cds" and f["radius_arcmin"] == 0.2 and f["seq"] == 23 and f["id"] == "23_followup_i_twomass_cds_r0.2"
    assert "08" not in f["because"] and "05_" not in f["because"] and "06_first_twomass_cds_r12" in f["because"] and "80" in f["because"] or "0.8" in f["because"]
    last = diag.calls()[-1]
    assert (last["name"], last["mirror"], last["radius"]) == ("twomass", "cds", 0.2) and last["argv"][last["argv"].index("--mirror") + 1] == CDS
    assert [int(e["V2_HTTP_CAP"]) for e in [last["env"]]] == [50 - 22]  # the cap of a follow-up is what is left


def test_a_failure_that_points_at_a_timeout_gets_a_follow_up_a_plain_failure_does_not(diag):
    assert diag.go({key("nvss", "cfa"): beh_fail("timeout"), key("nvss", "cds"): beh_fail("503"), key("tgss", "cfa"): beh_fail("connect"), key("tgss", "cds"): beh_fail("connect")}) == 0
    r = diag.report
    followups = [c for c in r["cells"] if c["kind"] != "first"]
    assert [(c["kind"], c["collector"], c["mirror"], c["radius_arcmin"]) for c in followups] == [("followup_i", "nvss", "cfa", 0.2)]
    # the slow ReadTimeout (60.3 s >= 80 % of 60 s) and its text both point that way; the 503 (2 s, "Service Unavailable") and the refused connection do not; no collector has one success and one failure: no (ii)


def test_a_504_gateway_time_out_counts_as_pointing_at_a_time_out_this_is_the_tools_reading_of_the_phrase(diag):
    # ADDENDUM 2: "an error sentence that points at a time-out or the size of the answer".  A gateway that timed out says so in its status text; the tool reads that as a time-out (to be confirmed by the evaluation session)
    assert diag.go({key("nvss", "cfa"): beh_fail("504"), key("nvss", "cds"): beh_fail("504")}) == 0
    assert [(c["kind"], c["collector"], c["mirror"]) for c in diag.cells() if c["kind"] != "first"] == [("followup_i", "nvss", "cfa"), ("followup_i", "nvss", "cds")]


def test_followups_i_come_before_ii_and_both_in_the_first_orders_collector_order(diag):
    beh = {key("twomass", "cfa"): beh_ok(), key("twomass", "cds"): beh_fail("503"),  # (ii): success against failure
           key("allwise", "cfa"): beh_ok(seconds=55.0), key("nvss", "cds"): beh_ok(seconds=49.0),  # (i) x2
           key("tgss", "cfa"): beh_ok(), key("tgss", "cds"): beh_fail("503")}  # (ii)
    assert diag.go(beh) == 0
    followups = [c for c in diag.report["cells"] if c["kind"] != "first"]
    assert [(c["kind"], c["collector"], c["mirror"], c["radius_arcmin"]) for c in followups] == [
        ("followup_i", "allwise", "cfa", 0.2), ("followup_i", "nvss", "cds", 0.2), ("followup_ii", "twomass", "iucaa", 12.0), ("followup_ii", "tgss", "iucaa", 12.0)]
    assert [c["seq"] for c in followups] == [23, 24, 25, 26]


def test_the_third_mirror_is_iucaa_and_nao_only_when_iucaa_gave_no_http_status(diag):
    split = {key("twomass", "cfa"): beh_ok(), key("twomass", "cds"): beh_fail("503")}
    assert diag.go({**split, key("twomass", "iucaa"): beh_fail("503")}) == 0  # iucaa answered with a status (an error one): nao is not asked
    assert [(c["mirror"], c["class"]) for c in diag.cells() if c["kind"] == "followup_ii"] == [("iucaa", D.FAILURE)]
    diag.out, diag.scratch = diag.tmp / "out2", diag.tmp / "scratch2"
    assert diag.go({**split, key("twomass", "iucaa"): beh_fail("connect"), key("twomass", "nao"): beh_ok()}) == 0  # iucaa gave no HTTP status: nao too
    assert [(c["mirror"], c["class"]) for c in diag.cells() if c["kind"] == "followup_ii"] == [("iucaa", D.FAILURE), ("nao", D.SUCCESS)]
    assert all(c["radius_arcmin"] == 12.0 for c in diag.cells() if c["kind"] == "followup_ii")


def test_a_follow_up_starts_only_with_four_requests_left(diag):
    slow = {key("twomass", "cfa"): beh_ok(seconds=55.0)}
    # the first order uses 21 + n requests; n = 25 leaves 4: the follow-up runs with a cap of 4; n = 26 leaves 3: it is not run
    assert diag.go({**slow, key("sga2020", "cfa"): {"steps": [step()] * 25}}) == 0
    f = [c for c in diag.cells() if c["kind"] != "first"]
    assert diag.report["cells"][0]["requests"] == 25 and len(f) == 1 and f[0]["class"] == D.SUCCESS and f[0]["cap"] == 4 and diag.report["sent_total"] == 47
    diag.out, diag.scratch = diag.tmp / "out2", diag.tmp / "scratch2"
    assert diag.go({**slow, key("sga2020", "cfa"): {"steps": [step()] * 26}}) == 0
    f = [c for c in diag.cells() if c["kind"] != "first"]
    assert len(f) == 1 and f[0]["class"] == D.NOT_RUN and f[0]["requests"] == 0 and "3 of 50 requests left" in f[0]["why"] and "at least 4" in f[0]["why"] and diag.report["sent_total"] == 47
    assert len(diag.calls()) == 22  # a not-run cell gets no process


def test_a_second_kind_follow_up_without_four_requests_left_is_not_run_and_the_next_mirror_is_not_asked(diag):
    beh = {key("twomass", "cfa"): beh_ok(), key("twomass", "cds"): beh_fail("503"), key("sga2020", "cfa"): {"steps": [step()] * 26}}  # the first order uses 47: 3 are left
    assert diag.go(beh) == 0
    f = [c for c in diag.cells() if c["kind"] != "first"]
    assert [(c["kind"], c["mirror"], c["class"]) for c in f] == [("followup_ii", "iucaa", D.NOT_RUN)] and "3 of 50 requests left" in f[0]["why"] and diag.report["sent_total"] == 47


def test_a_second_kind_follow_up_ended_by_the_cap_without_an_http_status_does_not_lead_to_the_next_mirror(diag):
    refused = step(status=None, exception="ConnectionError", log="ConnectionError", nbytes=None)
    beh = {key("twomass", "cfa"): beh_ok(), key("twomass", "cds"): beh_fail("503"), key("sga2020", "cfa"): {"steps": [step()] * 25}, key("twomass", "iucaa"): {"steps": [refused] * 9}}  # 46 used: 4 left
    assert diag.go(beh) == 0
    f = [c for c in diag.cells() if c["kind"] != "first"]
    assert [(c["mirror"], c["class"], c["requests"], c["got_http_status"]) for c in f] == [("iucaa", D.CUT, 4, False)] and diag.report["sent_total"] == 50


def test_the_invariant_guard_reports_loudly_if_more_requests_than_the_cap_are_ever_counted(diag, monkeypatch):
    real = D.E.account

    def inflated(lines, pid, cap):
        acc = real(lines, pid, cap)
        acc["sent"] = cap + 5  # cannot happen with the real counter
        return acc

    monkeypatch.setattr(D.E, "account", inflated)
    assert diag.go(extra=["--collectors", "galex", "--cap", "5"]) == 1
    r = diag.report
    assert r["status"] == "failed" and any("INVARIANT BROKEN: 10 requests counted, more than the cap 5" in x for x in r["reasons"])


def test_a_follow_up_is_ended_by_the_counter_if_it_needs_more_than_what_is_left(diag):
    slow = {key("twomass", "cfa"): beh_ok(seconds=55.0), key("twomass", "cfa", 0.2): {"steps": [step()] * 9}, key("sga2020", "cfa"): {"steps": [step()] * 25}}
    assert diag.go(slow) == 0
    f = [c for c in diag.cells() if c["kind"] != "first"][0]
    assert f["cap"] == 4 and f["requests"] == 4 and f["class"] == D.CUT and diag.report["sent_total"] == 50


def test_follow_ups_that_are_wanted_but_have_no_requests_left_are_recorded_as_not_run_not_hidden(diag):
    assert diag.go({"*": {"steps": [step(seconds=55.0)] * 3}}) == 0  # every cell slow, the cap ends the first order: the 16 finished cells each want a follow-up, none has four requests left
    cells = diag.cells()
    f = [c for c in cells if c["kind"] != "first"]
    assert [c["kind"] for c in cells[:22]] == ["first"] * 22 and len(f) == 16 and all(c["kind"] == "followup_i" and c["class"] == D.NOT_RUN and c["requests"] == 0 and "0 of 50 requests left" in c["why"] for c in f)
    assert diag.report["sent_total"] == 50 and len(diag.calls()) == 17 and [c["collector"] for c in f][:4] == ["sga2020", "sga2020", "galex", "galex"]


# --- the identity check ----------------------------------------------------------------------------------------------------
def test_the_identity_check_runs_before_every_cell_in_the_cells_environment_with_the_cells_cap(diag):
    assert diag.go() == 0
    for i, call in enumerate(diag.report["calls"]):
        rec = json.loads((diag.out / "identity" / f"{call['name']}.json").read_text())
        assert rec["cap_read"] == call["cap"] == 50 - i and rec["problems"] == [] and rec["expected_file"] == f"{call['name']}.json" and rec["cstar"] == CSTAR
        assert rec["xdg"] == str(diag.scratch / "xdg" / call["name"])


def test_an_identity_failure_before_the_first_cell_runs_nothing(diag, monkeypatch):
    monkeypatch.setenv("FAKE_IDENT_FAIL_ON", "01_first_sga2020_cfa_r12.json")
    assert diag.go() == 4
    r = diag.report
    assert r["status"] == "failed" and r["sent_total"] == 0 and diag.calls() == [] and any("code-identity check before the cell '01_first_sga2020_cfa_r12' failed" in x for x in r["reasons"])
    assert r["cells"] == []


def test_an_identity_failure_before_a_cell_stops_the_run_and_keeps_what_was_sent(diag, monkeypatch):
    monkeypatch.setenv("FAKE_IDENT_FAIL_ON", "05_first_twomass_cfa_r12.json")
    assert diag.go() == 4
    r = diag.report
    assert r["status"] == "failed" and r["sent_total"] == 4 and len(r["cells"]) == 4 and len(diag.calls()) == 4 and [c["name"] for c in diag.calls()] == ["sga2020", "sga2020", "galex", "galex"]
    assert r["calls"][-1]["identity_exit"] == 1 and r["verification"]["flag"] is False


def test_an_identity_failure_before_a_follow_up_stops_there(diag, monkeypatch):
    monkeypatch.setenv("FAKE_IDENT_FAIL_ON", "23_followup_i_twomass_cds_r0.2.json")
    assert diag.go({key("twomass", "cds"): beh_ok(seconds=50.0)}) == 4
    assert diag.report["sent_total"] == 22 and len(diag.calls()) == 22


# --- the environment of a cell -----------------------------------------------------------------------------------------------
def test_a_cell_gets_no_inherited_v2_switch_a_cap_a_cap_file_the_http_log_no_cache_and_its_own_cache_folder(diag):
    assert diag.go() == 0
    envs = [c["env"] for c in diag.calls()]
    assert all("V2_SOME_INHERITED_SWITCH" not in e for e in envs)
    assert all(e["V2_HTTP_LOG"] == "1" and e["V2_CACHE"] == "0" for e in envs)
    assert [int(e["V2_HTTP_CAP"]) for e in envs] == [50 - i for i in range(22)]
    assert len({e["XDG_CACHE_HOME"] for e in envs}) == 22 and all(Path(e["XDG_CACHE_HOME"]).parent == diag.scratch / "xdg" for e in envs)
    assert [Path(e["V2_HTTP_CAP_FILE"]).name for e in envs][:3] == ["01_first_sga2020_cfa_r12.jsonl", "02_first_sga2020_cds_r12.jsonl", "03_first_galex_cfa_r12.jsonl"]
    assert set(k for e in envs for k in e if k.startswith("V2_")) == {"V2_HTTP_CAP", "V2_HTTP_CAP_FILE", "V2_HTTP_LOG", "V2_CACHE"}


# --- the verification of request counts ---------------------------------------------------------------------------------------
def test_the_counter_the_send_records_and_the_log_lines_agree_in_a_normal_run(diag):
    assert diag.go({key("twomass", "cfa"): beh_not_held()}) == 0
    v = diag.report["verification"]
    assert v["flag"] is False and v["counter_equals_sent_total"] and v["send_records_equal_counter"] and v["log_lines_equal_counter"] and v["sum_counter"] == 23
    assert v["per_cell"]["05_first_twomass_cfa_r12"] == {"counter": 2, "send_records": 2, "log_lines": 2, "basis": "summary_line"}


def test_a_request_the_recorder_did_not_see_is_flagged_not_hidden(diag):
    assert diag.go({key("twomass", "cfa"): {"steps": [step(), {"send": {}, "no_event": True, "log": "200 plain"}]}}) == 0  # the log line is there; only the send record is missing
    r = diag.report
    v = r["verification"]
    assert v["flag"] is True and v["send_records_equal_counter"] is False and v["log_lines_equal_counter"] is True and v["cells_with_send_record_mismatch"] == ["05_first_twomass_cfa_r12"] and v["sum_counter"] == 23 and v["sum_send_records"] == 22
    assert any(x.startswith("FLAG:") for x in r["reasons"]) and r["sent_total"] == 23 and r["status"] == "complete"


def test_a_log_line_that_is_missing_is_flagged_too(diag):
    assert diag.go({key("twomass", "cfa"): {"steps": [{"send": {}}]}}) == 0  # a request without a throttle log line
    v = diag.report["verification"]
    assert v["flag"] is True and v["cells_with_log_line_mismatch"] == ["05_first_twomass_cfa_r12"] and v["send_records_equal_counter"] is True


def test_verification_ignores_cells_that_were_not_run():
    cells = [{"id": "a", "class": D.SUCCESS, "requests": 2, "send_records": 2, "log_lines": 2, "requests_basis": "summary_line"}, {"id": "b", "class": D.NOT_RUN, "requests": 0, "send_records": 0, "log_lines": 0, "requests_basis": None}]
    v = D.verification(cells, 2)
    assert v["flag"] is False and list(v["per_cell"]) == ["a"]
    assert D.verification(cells, 3)["flag"] is True and D.verification(cells, 3)["counter_equals_sent_total"] is False


# --- what is published -----------------------------------------------------------------------------------------------------
def test_no_published_file_holds_a_line_that_names_a_class_and_the_counts_are_recorded(diag):
    assert diag.go({key("twomass", "cfa"): {"log_lines": ["[http] twomass vizier.cfa.harvard.edu 200 plain 0.50s", "[twomass] ok: 3 rows (1.5 s, cache off)", "STAR counts: 77"]}}) == 0
    for p in diag.out.rglob("*"):
        if p.is_file():
            text = p.read_text(errors="replace")
            assert "QSO" not in text and "primary classes" not in text and "STAR" not in text, p
    log = (diag.out / "logs" / "05_first_twomass_cfa_r12.txt").read_text()
    assert "[http] twomass vizier.cfa.harvard.edu 200 plain 0.50s" in log and "[twomass] ok: 3 rows" in log
    assert diag.report["logs"]["05_first_twomass_cfa_r12"]["denied"] == 2 and diag.report["logs"]["05_first_twomass_cfa_r12"]["read"]


def test_the_request_rows_carry_the_answer_the_log_lines_and_the_body_head_of_a_failure(diag):
    beh = {key("allwise", "cfa"): {"steps": [step(status=503, log="503 plain", nbytes=33, body_head="<html>Service Unavailable</html>")], "result": {"status": "error", "error": "HTTPError('503')"}}}
    assert diag.go(beh) == 0
    rows = [r for r in csv.DictReader(open(diag.out / "http_requests.csv")) if r["cell"] == "07_first_allwise_cfa_r12"]
    assert len(rows) == 1 and rows[0]["status"] == "503" and rows[0]["bytes"] == "33" and rows[0]["body_head"] == "<html>Service Unavailable</html>" and rows[0]["host"] == CFA and json.loads(rows[0]["timeout"]) == [10.0, 60.0]
    logs = [r for r in csv.DictReader(open(diag.out / "http_log_lines.csv")) if r["cell"] == "07_first_allwise_cfa_r12"]
    assert [x["outcome"] for x in logs] == ["503 plain"]


def test_an_error_is_kept_in_full_in_the_json_and_cut_in_the_csv(diag):
    long = "ConnectionError(" + "x" * 3000 + ")"
    assert diag.go({key("allwise", "cfa"): beh_fail("connect") | {"result": {"status": "error", "rows": 0, "error": long}}}) == 0
    c = diag.by_id()["07_first_allwise_cfa_r12"]
    assert c["error"] == long
    row = [r for r in csv.DictReader(open(diag.out / "cells.csv")) if r["id"] == c["id"]][0]
    assert len(row["error"]) == D.ERROR_CSV_CHARS


def test_the_report_names_the_tool_version_the_cap_and_the_order(diag):
    assert diag.go() == 0
    r = diag.report
    assert r["tool"] == "e7b_vizier_diag" and r["tool_blob"] == D.E.blob_sha(D.SELF) and r["cstar"] == CSTAR and r["cap_total"] == 50 and r["hard_cap"] == 50 and r["order"] == list(D.COLLECTORS)
    assert r["addendum"] == ADDENDUM2.name
    info = json.loads((diag.out / "run_info.json").read_text())
    assert info["env"]["V2_HTTP_CAP"] == 50 and info["env"]["V2_HTTP_LOG"] == "1" and info["env"]["V2_CACHE"] == "0" and info["extra"]["sent_total"] == 22 and info["extra"]["status"] == "complete"


@pytest.fixture
def real_run_info():
    """Asking for this fixture keeps the real run_info (the autouse stub looks for it)."""
    return None


def test_the_real_run_info_is_written_and_lists_the_inputs(diag, real_run_info):
    # not stubbed: the tool's own call of run_info.write_args must be accepted by the real helper (the stub would not notice a wrong argument)
    assert diag.go(extra=["--collectors", "galex"]) == 0
    info = json.loads((diag.out / "run_info.json").read_text())
    assert info["status"] == "ok" and info["extra"]["sent_total"] == 2
    names = {Path(i["path"]).name for i in info["inputs"]}
    assert {"field.json", "collect_B.json"} <= names


def test_an_internal_error_still_leaves_a_report_with_what_was_sent(diag, monkeypatch):
    def boom(a, run, rep):
        run.sent = 7
        rep["calls"].append({"name": "x", "sent": 7})
        raise RuntimeError("kaput")

    monkeypatch.setattr(D, "run_diag", boom)
    assert diag.go() == 1
    r = diag.report
    assert r["status"] == "failed" and r["sent_total"] == 7 and any("internal error: RuntimeError('kaput')" in x for x in r["reasons"])


def test_the_log_filter_drops_class_lines_cuts_long_lines_and_elides_the_middle(tmp_path):
    p = tmp_path / "x.log"
    p.write_text("\n".join(["ok line", "primary_class counts", "a QSO here", "  GALAXY x", "STARS", "starlight is fine", "y" * 900]) + "\n")
    kept, info = D.filtered_log(p)
    assert kept == ["ok line", "starlight is fine", "y" * 500] and info == {"read": True, "lines": 7, "denied": 4, "elided": 0}
    p.write_text("\n".join(f"line {i}" for i in range(1000)) + "\n")
    kept, info = D.filtered_log(p)
    assert len(kept) == 300 + 1 + 100 and kept[299] == "line 299" and kept[300] == "... 600 lines elided ..." and kept[301] == "line 900" and info["elided"] == 600
    assert D.filtered_log(tmp_path / "missing.log") == ([], {"read": False, "lines": 0, "denied": 0, "elided": 0})


def test_by_host_total_adds_the_calls_and_skips_calls_without_hosts():
    assert D.by_host_total([{"by_host": {"a": 2, "b": 1}}, {"by_host": None}, {}, {"by_host": {"a": 1}}]) == {"a": 3, "b": 1}


def test_the_ids_of_cells_are_stable_and_name_what_they_are():
    assert D.cell_spec(23, "followup_i", "twomass", "cds", 0.2)["id"] == "23_followup_i_twomass_cds_r0.2"
    assert D.cell_spec(1, "first", "galex", "cfa", 12.0)["id"] == "01_first_galex_cfa_r12" and D.cell_spec(1, "first", "galex", "cfa", 12.0)["host"] == CFA


# --- the child: one cell, the pin and the recorders -----------------------------------------------------------------------------
def test_the_cell_child_makes_the_same_calls_with_the_same_arguments_as_collect_all():
    import controller

    tree = ast.parse(inspect.getsource(controller.collect_all))
    calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call)]
    by_name = lambda name: [c for c in calls if getattr(c.func, "id", getattr(c.func, "attr", None)) == name]  # noqa: E731
    (run_bounded,) = by_name("_run_bounded")
    job = run_bounded.args[0]
    assert isinstance(job, ast.Lambda) and [a.arg for a in job.args.args] == ["n", "c"]
    assert [ast.unparse(x) for x in job.body.args] == ["n", "ra", "dec", "radius_arcmin", "out_dir", "tag", "c"] and ast.unparse(job.body.func) == "_collect_one"
    (budget,) = by_name("_budget")
    assert ast.unparse(budget.keywords[0].value) == "(ra, dec, radius_arcmin)" and budget.keywords[0].arg == "cone"
    assert [ast.unparse(x) for x in budget.args] == ["n", "budget_s"]
    assert by_name("_disable_astroquery_cache") and by_name("_tag")
    src = inspect.getsource(D.child_cell)
    assert "controller._run_bounded(lambda n, c: controller._collect_one(n, a.ra, a.dec, a.radius, work, tag, c), [a.name], 1, {a.name: budget})" in src
    assert "controller._budget(a.name, controller.COLLECTOR_BUDGET_S, cone=(a.ra, a.dec, a.radius))" in src and "controller._tag(a.ra, a.dec, a.radius)" in src
    # the one step that is not repeated, and why: controller._preload imports astroquery.gaia, whose import sends a request; the modules kept are the ones the cells use
    assert "controller._preload()" not in src.replace("no controller._preload(): see", "")  # (named in a comment only)
    assert set(D.SHARED_IMPORTS) <= set(controller._SHARED_IMPORTS) and "astroquery.gaia" in controller._SHARED_IMPORTS and "astroquery.gaia" not in D.SHARED_IMPORTS


def test_the_pin_replaces_only_the_mirror_order_and_nothing_else_of_the_throttle():
    src = inspect.getsource(D.install_recorders)
    assert src.count("throttle._vizier_order =") == 1 and "throttle._log = log" in src and "requests.Session.send = send" in src
    assert [m for m in __import__("re").findall(r"throttle\.(\w+) =", src) if m not in ("_vizier_order", "_log")] == []
    assert "VIZIER_HOSTS" not in src and "VIZIER_SERVER" not in src


class Left(Exception):
    def __init__(self, code):
        self.code = code


def run_cell_child(tmp_path, monkeypatch, name="nvss", mirror=CFA, fake=None, skip=None):
    import controller
    import throttle

    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "xdg"))
    if skip:
        monkeypatch.setenv("V2_SKIP_COLLECTORS", skip)
    calls = []
    monkeypatch.setattr(throttle, "install", lambda: calls.append("throttle.install"))  # (the real one patches requests globally)
    monkeypatch.setattr(D, "install_recorders", lambda thr, req, events, pinned: calls.append(("recorders", str(events), pinned)))

    def fake_collect(n, ra, dec, radius, out_dir, tag, cancelled):
        calls.append((n, ra, dec, radius, Path(out_dir), tag, cancelled))
        return fake or {"collector": n, "status": "empty", "rows": 0, "elapsed_seconds": 0.1, "output_file": "", "error": "", "cache": "off"}

    monkeypatch.setattr(controller, "_collect_one", fake_collect)
    monkeypatch.setattr(controller, "_preload", lambda: calls.append("preload"))
    monkeypatch.setattr(controller, "_disable_astroquery_cache", lambda: calls.append("no-astroquery-cache"))

    def leave(code):
        raise Left(code)

    monkeypatch.setattr(D, "leave", leave)
    out = tmp_path / "child.json"
    with pytest.raises(Left) as e:
        D.main(["--child", "cell", "--name", name, "--mirror", mirror, "--ra", "353.57611", "--dec", "-24.22222", "--radius", "0.2", "--work", str(tmp_path / "work"), "--child-out", str(out),
                "--events", str(tmp_path / "ev.jsonl")])
    return e.value.code, calls, json.loads(out.read_text())


def test_the_cell_child_pins_records_then_runs_the_controllers_own_call_and_writes_thresholds_before_and_result_after(tmp_path, monkeypatch):
    import controller

    code, calls, out = run_cell_child(tmp_path, monkeypatch)
    assert code == 0 and calls[0] == "throttle.install" and calls[1] == ("recorders", str(tmp_path / "ev.jsonl"), CFA) and calls[2] == "no-astroquery-cache" and "preload" not in calls
    name, ra, dec, radius, work, tag, cancelled = calls[3]
    assert (name, ra, dec, radius) == ("nvss", 353.57611, -24.22222, 0.2) and work == tmp_path / "work" and tag == controller._tag(353.57611, -24.22222, 0.2) and hasattr(cancelled, "is_set")
    assert out["result"]["status"] == "empty" and out["kind"] == "cell" and out["collector"] == "nvss" and out["pid"] == os.getpid() and out["pinned_host"] == CFA and out["radius_arcmin"] == 0.2
    assert out["thresholds"]["collector_budget_s"] == controller._budget("nvss", controller.COLLECTOR_BUDGET_S, cone=(353.57611, -24.22222, 0.2))
    assert out["thresholds"]["connect_timeout_s"] == 10.0 and out["thresholds"]["vizier_read_timeout_s"] > 0


def test_the_thresholds_are_written_before_the_request_so_a_call_ended_by_the_cap_keeps_them(tmp_path, monkeypatch):
    import controller

    def ended_by_the_counter(*a, **k):
        raise Left(87)  # what the real counter does inside a request: the process ends here

    monkeypatch.setattr(controller, "_run_bounded", ended_by_the_counter)
    code, _, out = run_cell_child(tmp_path, monkeypatch)  # (the helper catches the child's exit and reads the JSON the child left on disk)
    assert code == 87 and out["result"] is None and out["thresholds"]["connect_timeout_s"] == 10.0 and out["thresholds"]["collector_budget_s"] > 0


def test_the_cell_child_refuses_a_collector_the_pipeline_would_not_run(tmp_path, monkeypatch):
    code, calls, out = run_cell_child(tmp_path, monkeypatch, skip="nvss")
    assert code == 5 and out["result"] is None and "not in controller.collectors_to_run()" in out["problem"] and "no-astroquery-cache" not in calls


def test_the_cell_child_reports_the_controllers_error_row_unchanged(tmp_path, monkeypatch):
    row = {"collector": "nvss", "status": "error", "rows": 0, "elapsed_seconds": 41.2, "output_file": "", "error": "ConnectionError('boom')", "cache": "miss"}
    code, _, out = run_cell_child(tmp_path, monkeypatch, fake=row)
    assert code == 0 and out["result"] == row


def fake_session(adapter_result):
    """A requests Session whose only adapter answers from memory (no socket): a Response, or an exception to raise."""
    import requests

    class Adapter(requests.adapters.BaseAdapter):
        def send(self, request, **kwargs):
            self.kwargs = kwargs
            if isinstance(adapter_result, BaseException):
                raise adapter_result
            resp = requests.Response()
            resp.status_code, resp._content, resp.url, resp.request, resp.raw = adapter_result[0], adapter_result[1].encode(), request.url, request, io.BytesIO(b"")
            return resp

        def close(self):
            pass

    s = requests.Session()
    s.mount("https://", Adapter())
    return s


def installed_recorders(monkeypatch, tmp_path, pinned=CFA):
    import requests
    import throttle

    monkeypatch.setattr(requests.Session, "send", requests.Session.send)  # restored at the end of the test
    monkeypatch.setattr(throttle, "_log", throttle._log)
    monkeypatch.setattr(throttle, "_vizier_order", throttle._vizier_order)
    events = tmp_path / "ev.jsonl"
    D.install_recorders(throttle, requests, events, pinned)
    return throttle, requests, events


def test_the_recorders_pin_the_mirror_record_each_request_and_pass_everything_through_unchanged(monkeypatch, tmp_path):
    throttle, requests, events = installed_recorders(monkeypatch, tmp_path)
    assert throttle._vizier_order(CDS, "II/246/out") == [CFA] and throttle._vizier_order(CFA) == [CFA]  # the one mirror, whatever the request names
    s = fake_session((200, NO_TABLE))
    prepared = s.prepare_request(requests.Request("POST", f"https://{CFA}/viz-bin/votable", data="-source=II/246/out"))
    resp = s.send(prepared, timeout=(10.0, 60.0))
    assert resp.status_code == 200 and resp.text == NO_TABLE  # the answer is the adapter's own
    throttle._log(CFA, "200 plain tableless", __import__("time").monotonic() - 1.5)
    rows = D.read_events(events)
    assert [r["kind"] for r in rows] == ["send", "log"]
    send, log = rows
    assert send["host"] == CFA and send["status"] == 200 and send["exception"] is None and send["bytes"] == len(NO_TABLE) and send["timeout"] == [10.0, 60.0] and send["method"] == "POST" and send["body_head"] == NO_TABLE[:200]
    assert log["outcome"] == "200 plain tableless" and log["host"] == CFA and 1.4 < log["seconds"] < 1.7


def test_the_recorders_keep_no_body_of_an_answer_that_carries_a_table_and_record_an_exception_before_raising_it_again(monkeypatch, tmp_path):
    throttle, requests, events = installed_recorders(monkeypatch, tmp_path)
    s = fake_session((200, TABLE))
    s.send(s.prepare_request(requests.Request("GET", f"https://{CFA}/viz-bin/votable?-source=x")), timeout=(10.0, 30.0))
    s2 = fake_session(requests.exceptions.ReadTimeout("read timed out"))
    with pytest.raises(requests.exceptions.ReadTimeout):
        s2.send(s2.prepare_request(requests.Request("GET", f"https://{CFA}/viz-bin/votable")), timeout=(10.0, 30.0))
    a, b = D.read_events(events)
    assert "body_head" not in a and a["status"] == 200 and a["bytes"] == len(TABLE) and a["timeout"] == [10.0, 30.0]
    assert b["status"] is None and b["exception"] == "ReadTimeout" and b["bytes"] is None and b["timeout"] == [10.0, 30.0]


def test_the_recorded_events_of_a_real_with_mirrors_call_match_the_texts_the_tool_reads(monkeypatch, tmp_path):
    # the real throttle._with_mirrors over a fake adapter, with the tool's recorders installed: no socket, one send per request, one log line per send
    import throttle

    throttle_, requests, events = installed_recorders(monkeypatch, tmp_path)
    monkeypatch.setenv("V2_CACHE", "0")
    monkeypatch.setenv("V2_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "xdg"))
    monkeypatch.setattr(throttle, "pause", lambda: 0.0)
    monkeypatch.setattr(throttle, "_unreachable", {})
    monkeypatch.setattr(throttle, "_preferred", {"host": None, "until": 0.0})
    answers = [(200, NO_TABLE), (200, NO_TABLE)]  # table-less, then the probe: "lacks"
    queue = list(answers)

    class Adapter(requests.adapters.BaseAdapter):
        def send(self, request, **kwargs):
            st, text = queue.pop(0)
            resp = requests.Response()
            resp.status_code, resp._content, resp.url, resp.request, resp.raw = st, text.encode(), request.url, request, io.BytesIO(b"")
            resp.headers["Content-Type"] = "application/x-votable+xml"
            return resp

        def close(self):
            pass

    s = requests.Session()
    s.mount("https://", Adapter())
    pristine_send = requests.Session.send
    request = throttle._with_mirrors(lambda self, method, url, *a, **kw: s.send(s.prepare_request(requests.Request(method, url, data=kw.get("data"))), timeout=kw.get("timeout")))
    with pytest.raises(RuntimeError, match="no mirror gave"):
        request(s, "POST", f"https://{CDS}/viz-bin/votable", data=BODY, timeout=(10.0, 60.0))  # the request names CDS: the pin sends it to CFA
    assert requests.Session.send is not pristine_send or True
    rows = D.read_events(events)
    sends = [r for r in rows if r["kind"] == "send"]
    logs = [r["outcome"] for r in rows if r["kind"] == "log"]
    assert [r["host"] for r in sends] == [CFA, CFA] and [r["timeout"] for r in sends] == [[10.0, 60.0]] * 2
    assert logs == ["200 plain tableless", "probe 200 lacks"] and len(sends) == len(logs) and D.final_state(logs) == "lacks"
    assert D.classify("error", 2, 0, False, logs, True)[0] == D.NOT_HELD


# --- the real children against the real controller, every connection refused --------------------------------------------------
def guarded_run(guarded, tmp_path, argv, cap):
    cap_file = tmp_path / "cap.jsonl"
    env = {k: v for k, v in os.environ.items() if not k.startswith("V2_")}
    env.update(V2_HTTP_CAP=str(cap), V2_HTTP_CAP_FILE=str(cap_file), XDG_CACHE_HOME=str(tmp_path / "xdg"), V2_HTTP_LOG="1", V2_CACHE="0")
    r = subprocess.run([sys.executable, "-u", str(guarded), *argv], env=env, capture_output=True, text=True, timeout=300, cwd=str(V2.parent))
    lines = [json.loads(x) for x in cap_file.read_text().splitlines()] if cap_file.exists() else []
    return r, lines


@pytest.mark.parametrize("name", ["twomass", "galex"])
def test_a_real_cell_child_asks_only_its_pinned_mirror_and_every_request_is_counted_recorded_and_refused(guarded, tmp_path, name):
    out, events = tmp_path / "c.json", tmp_path / "ev.jsonl"
    argv = ["--child", "cell", "--name", name, "--mirror", CFA, "--ra", "353.57611", "--dec", "-24.22222", "--radius", "12.0", "--work", str(tmp_path / "work"), "--child-out", str(out), "--events", str(events)]
    r, lines = guarded_run(guarded, tmp_path, argv, 8)
    assert r.returncode in (0, 87), (r.returncode, r.stdout[-2000:], r.stderr[-2000:])
    assert len(lines) == 1 and 1 <= lines[0]["sent"] <= 8 and lines[0]["stopped"] is (r.returncode == 87)
    assert set(lines[0]["by_host"]) == {CFA}, "the pin must keep every request on the one mirror (no failover to another)"
    rows = D.read_events(events)
    sends = [x for x in rows if x["kind"] == "send"]
    logs = [x for x in rows if x["kind"] == "log"]
    assert len(sends) == lines[0]["sent"] and all(s["host"] == CFA and s["status"] is None and s["exception"] for s in sends)  # refused by the guard: no HTTP status
    assert len(logs) == len(sends) and all(l["host"] == CFA for l in logs) and not D.got_http_status(sends)
    assert all(isinstance(s["timeout"], list) and s["timeout"][0] == 10.0 for s in sends)
    child = json.loads(out.read_text())
    assert child["thresholds"]["connect_timeout_s"] == 10.0 and child["thresholds"]["vizier_read_timeout_s"] > 0 and child["pinned_host"] == CFA
    if r.returncode == 0:
        assert child["result"]["collector"] == name and child["result"]["status"] in ("error", "timeout") and child["result"]["error"]
        assert D.classify(child["result"]["status"], len(sends), 0, False, [l["outcome"] for l in logs], True)[0] == D.FAILURE


def test_the_whole_tool_with_real_children_classifies_every_refused_cell_as_a_failure_and_its_counts_agree(guarded, tmp_path, monkeypatch):
    diag = Diag(tmp_path, monkeypatch)
    diag.exp.write_text(json.dumps({"effective": {"HTTP_CAP": 105}}))
    assert diag.go(extra=["--collectors", "galex", "--child-script", str(guarded), "--cap", "20"]) == 0
    r = diag.report
    assert [c["id"] for c in r["cells"]] == ["01_first_galex_cfa_r12", "02_first_galex_cds_r12"] and [c["class"] for c in r["cells"]] == [D.FAILURE, D.FAILURE]
    assert 2 <= r["sent_total"] <= 20 and all(c["requests_to_other_hosts"] == 0 and c["requests_to_intended_mirror"] == c["requests"] for c in r["cells"])
    assert r["verification"]["flag"] is False and set(r["by_host_total"]) <= {CFA, CDS} and r["status"] == "complete"
    assert r["reading_guards"]["controls_finished_on_both_mirrors"] is False  # only one of the two controls ran: the table would not be read


def test_the_guard_wrapper_itself_refuses_every_connection(guarded, tmp_path):
    probe = tmp_path / "probe.py"
    probe.write_text("import socket\ntry:\n    socket.create_connection(('192.0.2.1', 80), timeout=1)\nexcept ConnectionRefusedError as e:\n    print('REFUSED', e)\n")
    wrapper = tmp_path / "w.py"
    wrapper.write_text(f"GET_DATA = {str(V2 / 'Get_data')!r}\nTOOL = {str(probe)!r}\n" + WRAPPER)
    r = subprocess.run([sys.executable, str(wrapper)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0 and "REFUSED" in r.stdout and "blocked by the test guard" in r.stdout


def test_the_default_child_script_and_identity_tool_exist():
    assert D.SELF.exists() and (D.HERE / "e7b_code_identity.py").exists()
    assert textwrap.dedent(D.__doc__).startswith("E7b VizieR diagnostic")
