#!/usr/bin/env python3
"""E7b VizieR diagnostic (ADDENDUM 2 of the lock, 2026-12-10): why did nine collectors of wave 0 / method B end in ``error``?  At most 50 requests, one field, collection only.

    python v2/benchmark/e7b_vizier_diag.py --field-json F --cstar C --expected E --scratch S --out O --run        # sends requests (the workflow's step)
    python v2/benchmark/e7b_vizier_diag.py [same arguments without --run]                                          # prints the plan, sends nothing

**Where this runs.**  The real call path (``--run``) runs only in the workflow ``v2_e7b_vizier_diag.yml``.  The container of the work session REACHES some VizieR mirrors (6 accidental requests of 2026-12-10 18:27Z, see
``independent_fields_b_scores/e7b_rless_stage4/outside_workflow_requests.md``), so every test that starts a child process does it under a socket-level guard (``test_e7b_vizier_diag.py``).

**What it measures** (ADDENDUM 2, ``independent_fields_b_scores/e7b_rless_stage4/ADDENDUM2_E7B_RLESS_STAGE4_2026-12-10.md``, copied byte for byte from the research-direction session's text).  A *cell* is one collector asked
of ONE VizieR mirror at one radius.  The first order is 11 collectors x 2 mirrors = 22 cells at the field's own 12 arcmin: two controls first (``sga2020``, ``galex``: the same collection function, not an error in
wave 0, inside the survey's footprint for this field by ``footprint.py``), then the nine that failed (``twomass``, ``allwise``, ``nvss``, ``tgss``, ``vlass``, ``xmm``, ``chandra``, ``ztf_periodic``,
``galaxy_zoo_desi``), each on ``cfa`` and then ``cds``.  A cell is NOT one request: with one mirror the collection function still sends an existence probe after a table-less answer (not at CDS) and asks a failing
database once more.  The cap is on requests (``HARD_CAP`` = 50) and is enforced in code; cells the cap cuts off are ``not_run``.  Follow-up cells use what is left: (i) the same mirror at 0.2 arcmin once, for a cell
that failed at 12 arcmin with an error pointing at a timeout or the size of the answer, or whose slowest answer took >= 80 % of the read time-out (whatever its result); (ii) for a collector whose two mirrors split
"success" from "failure" (not "not held"), a third mirror (``iucaa``; ``nao`` only if ``iucaa`` gave no HTTP status) at 12 arcmin.  (i) cells come first, then (ii), each in the first order's collector order; a
follow-up cell starts only with >= 4 requests left.

**A cell's result is one of three** (plus the states of a cell that did not finish): ``success`` (a table came; 0 rows is a success), ``not_held`` (the mirror does not have the catalogue: the existence probe says
"lacks", or the table-less answer carries an error reason that is not a database failure, "Table or Catalog not found"), ``failure`` (HTTP error, connection failure, time-out, cut answer, database error, parsing error).
Not finished: ``not_run`` (the cap or an earlier stop), ``cut_by_cap`` (the cap ended the call), ``invalid`` (no request went to the intended mirror, or the call left no readable result).  Nothing here classifies an
object, writes a label or reads a class: the product is statuses, row counts, seconds, bytes, error sentences and request counts.

**How the mirror is pinned, and why.**  C*'s collection function asks the mirrors in the order ``throttle._vizier_order`` gives (the request's host first, then the others, the recently failing ones last) and falls over
to the next one.  The diagnostic needs ONE mirror per cell but must keep everything else of that loop as it is (the plain-form request, the existence probe, the second ask after a database error, the
cut-answer rule), so the child process replaces ONLY ``throttle._vizier_order`` with "the intended mirror alone" before the collector starts.  Alternatives that were dropped: (a) setting
``throttle.VIZIER_HOSTS`` to one mirror: a host not in the list skips ``_with_mirrors`` altogether, i.e. no probe and no database re-ask (not C*'s behaviour); (b) ``Vizier.VIZIER_SERVER``: the loop still fails over
to the other mirrors; (c) a new throttle switch: ``Get_data`` is inside the code-identity path of C*, a change there needs a new pinned commit C**.  The patch is in a file under ``v2/benchmark`` (outside that path).
Two more patches only *record*: ``throttle._log`` (the text of each logged outcome, the semantic annotation of every answer) and ``requests.Session.send`` (host, HTTP status or exception name, bytes and seconds of
every request on the wire, and the time-out it was given).  Both call the original and return its result unchanged.

**One process per cell, a fresh cache folder per cell.**  Every call that can send a request is its own process with its own ``V2_HTTP_CAP`` (the real counter of ``Get_data/throttle.py``: the cap-th request goes
out, the next one ends the process with exit 87 after writing its summary line).  The cap of a call is what is left of ``HARD_CAP``; what is left is reduced by the call's own summary line (a call without one counts at
its whole cap: never less than what went out).  The total can only exceed ``HARD_CAP`` if a process sent more than its own cap, which the counter does not allow.  A fresh process and cache folder per cell keeps
the mirror memory of one cell (``_unreachable``, the existence-probe memory) from changing the requests of the next; the cost is one start of Python and astropy per cell (a few seconds, against 3-5 s of pause per request).
The code-identity checker (``e7b_code_identity.py``) runs before EVERY call that can send a request, with the expected-values file of method B (``collect_B.json``) made for that call's cap.  The parent sends no
request.  The environment is the driver's (``e7b_collect.child_env``: no inherited ``V2_*``, own cap and cap file) plus ``V2_CACHE=0`` and ``V2_HTTP_LOG=1`` (it only prints).

**The collection is C*'s own.**  ``controller._collect_one`` under ``controller._run_bounded`` with the collector's own budget, the arguments of ``controller.collect_all`` (a test compares the two).  One step of
``collect_all`` is not repeated: ``controller._preload()`` imports ``astroquery.gaia``, whose import alone sends one request to the Gaia archive; the nine do not use Gaia (``SHARED_IMPORTS`` are imported in the
main thread instead, which is what ``_preload`` is for).

**What is written** (``--out``): ``diag_report.json`` (everything, ``sent_total`` for the ledger), ``cells.csv``, ``http_requests.csv`` (one row per request on the wire), ``http_log_lines.csv`` (the throttle's
outcome text of each request), ``logs/<cell>.txt`` (the child's output without lines that name a class), ``caps/``, ``identity/``, ``run_info.json``.  Raw collector files and unfiltered logs stay in ``--scratch``.
Exit status: 0 a report was written, 4 the identity check failed (no later call was made), 1 an internal error, 2 ``--out`` was not empty.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
GET_DATA = REPO / "v2" / "Get_data"
sys.path.insert(0, str(HERE))
import e7b_collect as E  # noqa: E402  (child_env, expected_for, run_process, read_summary_lines, account, LOG_DENIED: the driver's own, so the two cannot drift apart)
import run_info as RI  # noqa: E402

# ---- the numbers of ADDENDUM 2 (a test reads the addendum's text and compares) -------------------------------------------------------------------------------
HARD_CAP = 50  # requests on the wire, all calls together; counted in the 1,400 ledger (ADDENDUM 2 says 240 + 50 = 290; with the 8 requests that went out outside the workflows the ledger holds at most 298 after this run)
FOLLOWUP_RADIUS_ARCMIN = 0.2
MIN_LEFT_FOR_FOLLOWUP = 4  # a follow-up cell starts only with at least this many requests left
SLOW_FRACTION = 0.8  # (i): slowest answer >= this fraction of the read time-out
CONTROLS = ("sga2020", "galex")  # fixed before the run; see the docstring
FAILED_NINE = ("twomass", "allwise", "nvss", "tgss", "vlass", "xmm", "chandra", "ztf_periodic", "galaxy_zoo_desi")
COLLECTORS = CONTROLS + FAILED_NINE
MIRRORS = {"cfa": "vizier.cfa.harvard.edu", "cds": "vizier.cds.unistra.fr", "iucaa": "vizier.iucaa.in", "nao": "vizier.nao.ac.jp"}
FIRST_ORDER_MIRRORS = ("cfa", "cds")
THIRD_MIRRORS = ("iucaa", "nao")  # iucaa first; nao only if iucaa gave no HTTP status
CALL_TIMEOUT_S = 900.0  # a collector's own budget is at most 300 s (controller.COLLECTOR_BUDGET_S); this only guards a hung process
SHARED_IMPORTS = ("astropy", "astropy.units", "astropy.coordinates", "astropy.table", "requests", "astroquery.vizier")  # controller._SHARED_IMPORTS without the ones these collectors do not use
ERROR_CSV_CHARS = 500
ERROR_JSON_CHARS = 20000
BODY_HEAD_CHARS = 200
LOG_KEEP_HEAD, LOG_KEEP_TAIL, LOG_LINE_CHARS = 300, 100, 500
SELF = Path(__file__).resolve()

SUCCESS, NOT_HELD, FAILURE, NOT_RUN, CUT, INVALID = "success", "not_held", "failure", "not_run", "cut_by_cap", "invalid"
FINISHED = (SUCCESS, NOT_HELD, FAILURE)
LABEL_KO = {SUCCESS: "성공", NOT_HELD: "보유 안 함", FAILURE: "실패", NOT_RUN: "미실행", CUT: "상한에서 끊김", INVALID: "무효"}
# (i): "an error sentence that points at a time-out or the size of the answer" -- this tool's reading of that phrase (a time-out word, or a word for a cut / too large answer); the README of the lock folder asks the evaluation session to confirm it
# (urllib3's "Max retries exceeded with url ..." opens EVERY connection failure, so a bare "exceed" is not a size word; found by the whole-tool test with refused connections)
TIMEOUT_OR_SIZE = re.compile(r"time(?:d)?[ -]?out|truncat|cut off|before </votable>|incomplete ?read|chunked ?encoding|content ?decoding|too (?:large|big|long|many)|exceed(?:s|ed)? (?:the )?(?:max(?:imum)?|limit|size|row)|max(?:imum)? (?:size|number|rows)|response size", re.I)
STATUS_HEAD = re.compile(r"^(\d{3})\b")
ERROR_REASON = re.compile(r" error: (.*)$")
PROBE_RESULT = re.compile(r"^(\d{3}) (holds|lacks|backend|error)\b")
CONFIRM_RESULT = re.compile(r"^(\d{3}) (empty table|rows|no table|not found|backend|error)\b")


class IdentityFailed(Exception):
    """The code-identity check before a call failed: the call and every later one are not made."""


# ---- the child process: the only code of this file that sends requests ---------------------------------------------------------------------------------------
def write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, indent=1, default=str) + "\n")
    tmp.replace(path)


def leave(code: int) -> None:
    """End a child: the counter's summary line first (``os._exit`` skips ``atexit``; one line per process, like ``e7b_run_pipeline.py``), then out without waiting for abandoned collector threads."""
    import throttle

    sys.stdout.flush()
    sys.stderr.flush()
    throttle._cap_write_summary()
    os._exit(code)


def install_recorders(throttle, requests, events_path: Path, pinned_host: str) -> None:
    """Pin the mirror and record.  ``_vizier_order`` is the ONLY behaviour changed; ``_log`` and ``Session.send`` call the original and return its result unchanged."""
    import threading
    from urllib.parse import urlsplit

    lock = threading.Lock()

    def emit(rec: dict) -> None:
        line = json.dumps(rec, default=str)
        with lock, open(events_path, "a", encoding="utf-8") as fh:
            fh.write(line + "\n")

    throttle._vizier_order = lambda host, catalog=None: [pinned_host]
    original_log = throttle._log

    def log(host, outcome, started):
        emit({"kind": "log", "thread": threading.current_thread().name, "host": str(host), "outcome": str(outcome), "seconds": round(time.monotonic() - started, 3)})
        return original_log(host, outcome, started)

    throttle._log = log
    original_send = requests.Session.send  # the counted send of throttle.install(): it counts first, then ours records

    def send(self, prepared, *args, **kwargs):
        t0 = time.monotonic()
        host = urlsplit(str(getattr(prepared, "url", ""))).hostname
        timeout = kwargs.get("timeout")
        rec = {"kind": "send", "host": host, "method": getattr(prepared, "method", None), "path": str(getattr(prepared, "path_url", ""))[:120], "timeout": list(timeout) if isinstance(timeout, (tuple, list)) else timeout}
        try:
            resp = original_send(self, prepared, *args, **kwargs)
        except Exception as exc:  # noqa: BLE001  (every way a request can fail is a record, then it is raised again unchanged)
            rec.update(status=None, exception=type(exc).__name__, bytes=None, seconds=round(time.monotonic() - t0, 3))
            emit(rec)
            raise
        try:
            body = resp.content or b""
        except Exception:  # noqa: BLE001
            body = None
        rec.update(status=resp.status_code, exception=None, bytes=None if body is None else len(body), seconds=round(time.monotonic() - t0, 3))
        try:
            text = resp.text or ""
            if resp.status_code != 200 or "<TABLE" not in text.upper():  # an answer that carries no table cannot carry rows: its start is the error sentence
                rec["body_head"] = text[:BODY_HEAD_CHARS]
        except Exception:  # noqa: BLE001
            pass
        emit(rec)
        return resp

    requests.Session.send = send


def child_cell(a) -> int:
    sys.path.insert(0, str(GET_DATA))
    import importlib

    import requests
    import throttle

    throttle.install()  # idempotent; makes the counter before the recorder wraps it
    out = {"kind": "cell", "collector": a.name, "pid": os.getpid(), "pinned_host": a.mirror, "ra": a.ra, "dec": a.dec, "radius_arcmin": a.radius, "result": None}
    install_recorders(throttle, requests, a.events, a.mirror)
    import controller

    if a.name not in controller.collectors_to_run():
        out["problem"] = f"{a.name} is not in controller.collectors_to_run() of this checkout"
        write_json(a.child_out, out)
        leave(5)
    controller._disable_astroquery_cache()
    for module in SHARED_IMPORTS:
        importlib.import_module(module)
    from astroquery.vizier import conf as vizier_conf

    work = Path(a.work)
    work.mkdir(parents=True, exist_ok=True)
    tag = controller._tag(a.ra, a.dec, a.radius)
    budget = controller._budget(a.name, controller.COLLECTOR_BUDGET_S, cone=(a.ra, a.dec, a.radius))
    out["thresholds"] = {"vizier_read_timeout_s": float(vizier_conf.timeout), "connect_timeout_s": float(throttle.CONNECT_TIMEOUT_S), "collector_budget_s": float(budget)}
    write_json(a.child_out, out)  # before the request: a cut by the cap keeps what was read
    # the same calls, in the same order and with the same arguments as controller.collect_all, for one collector (no controller._preload(): see the module docstring)
    results = controller._run_bounded(lambda n, c: controller._collect_one(n, a.ra, a.dec, a.radius, work, tag, c), [a.name], 1, {a.name: budget})
    out["result"] = results[0]
    write_json(a.child_out, out)
    leave(0)
    return 0


# ---- the parent: reading what a cell left, classifying it, choosing the follow-ups -----------------------------------------------------------------------------
def outcome_state(outcome: str):
    """What one logged outcome (the text ``throttle._log`` is given) says about the mirror: ``"ok"`` (a table or an existing catalogue), ``"lacks"`` (the mirror does not have the catalogue), ``"failure"``, or ``None``
    (an answer without a table and without an error: the existence probe decides).  The formats are those of ``Get_data/throttle.py``; a test makes them with the real ``_with_mirrors``."""
    o = str(outcome).strip()
    if o.startswith("probe "):
        m = PROBE_RESULT.match(o[len("probe "):])
        if m:
            return {"holds": "ok", "lacks": "lacks", "backend": "failure", "error": "failure"}[m.group(2)]
        return "failure"  # "probe backend error, again: ..." or "probe <ExceptionName>"
    if o.startswith("confirm "):
        m = CONFIRM_RESULT.match(o[len("confirm "):])
        if m:
            return {"empty table": "ok", "rows": "ok", "no table": None, "not found": "lacks", "backend": "failure", "error": "failure"}[m.group(2)]
        return "failure"
    m = STATUS_HEAD.match(o)
    if not m:
        return "failure"  # an exception name: ReadTimeout, ConnectionError, ChunkedEncodingError, ...
    if "truncated" in o:
        return "failure"
    reason = ERROR_REASON.search(o)
    if reason:
        return "lacks" if re.search(r"not found", reason.group(1), re.I) else "failure"
    if int(m.group(1)) >= 400:
        return "failure"
    return None if "tableless" in o else "ok"


def final_state(outcomes) -> str | None:
    """The last word of the mirror: the last logged outcome that says something (``outcome_state`` not None)."""
    state = None
    for o in outcomes:
        s = outcome_state(o)
        if s is not None:
            state = s
    return state


def got_http_status(sends) -> bool:
    return any(isinstance(s.get("status"), int) for s in sends)


def classify(status: str | None, intended_sends: int, exit_code, stopped: bool, outcomes, have_result: bool) -> tuple[str, str]:
    """(class, why) of a finished call.  ``status`` is the collector's own state (ok, empty, error, timeout, outside_footprint), None without a result."""
    if stopped or exit_code == E.CAP_EXIT_CODE:
        return CUT, "the cap ended the call before the collector returned"
    if not have_result:
        return INVALID, f"the call left no readable result (exit code {exit_code})"
    if intended_sends == 0:
        return INVALID, f"no request went to the intended mirror (collector state: {status})"
    if status in ("ok", "empty"):
        return SUCCESS, "a table came" if status == "ok" else "a table came with no rows"
    state = final_state(outcomes)
    if state == "lacks":
        return NOT_HELD, "the mirror's last word is that it does not have the catalogue"
    if state == "ok":
        return FAILURE, "the mirror answered with a table but the collector failed afterwards (parsing)"
    return FAILURE, "the mirror's last word is a failure" if state == "failure" else "no answer that says the mirror holds the catalogue"


def pointing_at_timeout_or_size(text: str) -> bool:
    return bool(TIMEOUT_OR_SIZE.search(text or ""))


def read_timeout_of(rec: dict):
    """The read time-out the cell's requests were given (the largest read part of the time-outs the sends carried), else the value read from astroquery's configuration."""
    reads = [t[1] for t in (s.get("timeout") for s in rec.get("sends", [])) if isinstance(t, (list, tuple)) and len(t) == 2 and isinstance(t[1], (int, float))]
    if reads:
        return float(max(reads))
    return (rec.get("thresholds") or {}).get("vizier_read_timeout_s")


def wants_followup_i(rec: dict) -> tuple[bool, str]:
    """(i): a first-order cell that failed with an error pointing at a time-out or the size of the answer, or whose slowest answer took >= SLOW_FRACTION of the read time-out (any result)."""
    if rec.get("kind") != "first" or rec.get("class") not in FINISHED:
        return False, ""
    limit = read_timeout_of(rec)
    slowest = rec.get("max_response_s")
    if limit and slowest is not None and slowest >= SLOW_FRACTION * limit:
        return True, f"slowest answer {slowest} s >= {SLOW_FRACTION:g} x read time-out {limit:g} s"
    if rec["class"] == FAILURE and pointing_at_timeout_or_size(" ".join([rec.get("error") or "", *rec.get("outcomes", [])])):
        return True, "failed with an error that points at a time-out or the size of the answer"
    return False, ""


def wants_followup_ii(first_cells: list[dict]) -> bool:
    """(ii): the collector's two first-order cells are 'success' and 'failure' (one each; 'not_held' is not a failure)."""
    classes = sorted(c["class"] for c in first_cells)
    return len(first_cells) == len(FIRST_ORDER_MIRRORS) and classes == sorted([SUCCESS, FAILURE])


def cell_spec(seq: int, kind: str, collector: str, mirror: str, radius: float) -> dict:
    return {"id": f"{seq:02d}_{kind}_{collector}_{mirror}_r{radius:g}", "seq": seq, "kind": kind, "collector": collector, "mirror": mirror, "host": MIRRORS[mirror], "radius_arcmin": radius}


def first_order_specs(collectors, radius: float) -> list[dict]:
    """The first order: the collectors in the given order, each on cfa and then cds."""
    return [cell_spec(i + 1, "first", c, m, radius) for i, (c, m) in enumerate((c, m) for c in collectors for m in FIRST_ORDER_MIRRORS)]


def read_events(path: Path) -> list[dict]:
    rows = []
    try:
        for line in path.read_text(errors="replace").splitlines():
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            if isinstance(rec, dict):
                rows.append(rec)
    except OSError:
        pass
    return rows


def read_child_json(path: Path) -> dict | None:
    try:
        obj = json.loads(path.read_text())
    except (OSError, ValueError):
        return None
    return obj if isinstance(obj, dict) else None


def filtered_log(path: Path) -> tuple[list[str], dict]:
    """The lines of a child's output that may be published: every line cut to ``LOG_LINE_CHARS``, lines that name a class or a classification dropped (the driver's rule), the first ``LOG_KEEP_HEAD`` and last
    ``LOG_KEEP_TAIL`` lines when it is longer.  The numbers of what was dropped are returned too."""
    try:
        raw = path.read_text(errors="replace").splitlines()
    except OSError:
        return [], {"read": False, "lines": 0, "denied": 0, "elided": 0}
    kept = [line[:LOG_LINE_CHARS] for line in raw if not E.LOG_DENIED.search(line)]
    denied = len(raw) - len(kept)
    elided = 0
    if len(kept) > LOG_KEEP_HEAD + LOG_KEEP_TAIL:
        elided = len(kept) - LOG_KEEP_HEAD - LOG_KEEP_TAIL
        kept = kept[:LOG_KEEP_HEAD] + [f"... {elided} lines elided ..."] + kept[-LOG_KEEP_TAIL:]
    return kept, {"read": True, "lines": len(raw), "denied": denied, "elided": elided}


def cell_record(spec: dict, entry: dict, child: dict | None, events: list[dict]) -> dict:
    """What one finished call is, as a record: counts from the counter, answers from the recorders, the class from ``classify``."""
    sends = [e for e in events if e.get("kind") == "send"]
    logs = [e for e in events if e.get("kind") == "log"]
    intended = [s for s in sends if s.get("host") == spec["host"]]
    result = (child or {}).get("result")
    have = isinstance(result, dict)
    outcomes = [str(l.get("outcome", "")) for l in logs]
    cls, why = classify(str(result.get("status")) if have else None, len(intended), entry.get("exit_code"), bool(entry.get("stopped")), outcomes, have)
    seconds = [s["seconds"] for s in sends if isinstance(s.get("seconds"), (int, float))]
    sizes = [s["bytes"] for s in sends if isinstance(s.get("bytes"), int)]
    thresholds = (child or {}).get("thresholds") if isinstance((child or {}).get("thresholds"), dict) else None
    rec = {**spec, "class": cls, "class_ko": LABEL_KO[cls], "why": why,
           "requests": entry["sent"], "requests_basis": entry["basis"], "by_host": entry.get("by_host") or {}, "cap": entry["cap"],
           "send_records": len(sends), "log_lines": len(logs), "requests_to_intended_mirror": len(intended), "requests_to_other_hosts": len(sends) - len(intended),
           "http_statuses": [s.get("status") for s in sends], "exceptions": [s.get("exception") for s in sends if s.get("exception")], "got_http_status": got_http_status(sends),
           "max_response_s": max(seconds) if seconds else None, "bytes_total": sum(sizes) if sizes else None, "bytes_max": max(sizes) if sizes else None,
           "thresholds": thresholds, "exit_code": entry.get("exit_code"), "timed_out": entry.get("timed_out"), "seconds": entry.get("seconds"), "sends": sends, "outcomes": outcomes}
    if have:
        rec.update(status=str(result.get("status")), rows=result.get("rows"), elapsed_seconds=result.get("elapsed_seconds"), cache=result.get("cache"), error=str(result.get("error", ""))[:ERROR_JSON_CHARS])
    else:
        rec.update(status=None, rows=None, elapsed_seconds=None, cache=None, error="")
    rec["budget_seconds"] = thresholds.get("collector_budget_s") if thresholds else None
    rec["read_timeout_s"] = read_timeout_of(rec)
    return rec


def not_run_record(spec: dict, why: str) -> dict:
    return {**spec, "class": NOT_RUN, "class_ko": LABEL_KO[NOT_RUN], "why": why, "requests": 0, "requests_basis": None, "by_host": {}, "cap": 0, "send_records": 0, "log_lines": 0,
            "requests_to_intended_mirror": 0, "requests_to_other_hosts": 0, "http_statuses": [], "exceptions": [], "got_http_status": False, "max_response_s": None, "bytes_total": None, "bytes_max": None,
            "thresholds": None, "exit_code": None, "timed_out": False, "seconds": 0, "sends": [], "outcomes": [], "status": None, "rows": None, "elapsed_seconds": None, "cache": None, "error": "",
            "budget_seconds": None, "read_timeout_s": None}


class Run:
    """The state of one diagnostic run: paths, the request count so far, the cells."""

    def __init__(self, a, report: dict):
        self.a = a
        self.report = report
        s = a.scratch
        self.caps, self.exp, self.logs, self.idn, self.children, self.work, self.events = (s / n for n in ("caps", "expected", "logs", "identity", "children", "work", "events"))
        self.xdg = s / "xdg"
        for d in (self.caps, self.exp, self.logs, self.idn, self.children, self.work, self.events, self.xdg):
            d.mkdir(parents=True, exist_ok=True)
        self.base = json.loads(a.expected.read_text())
        self.sent = 0
        self.cells: list[dict] = []
        self.seq = 0

    @property
    def left(self) -> int:
        return self.a.cap - self.sent

    def run_cell(self, spec: dict, ra: float, dec: float) -> dict:
        """One cell: identity check in the call's environment, then the child process with the whole of what is left as its cap.  Raises ``IdentityFailed``."""
        a = self.a
        name = spec["id"]
        cap = self.left
        cap_file = self.caps / f"{name}.jsonl"
        xdg = self.xdg / name
        xdg.mkdir(parents=True, exist_ok=True)
        env = E.child_env({"V2_HTTP_LOG": "1", "V2_CACHE": "0"}, xdg, cap, cap_file)
        exp = self.exp / f"{name}.json"
        exp.write_text(json.dumps(E.expected_for(self.base, cap), indent=1))
        ident = subprocess.run([sys.executable, str(a.identity_tool), "--cstar", a.cstar, "--expect-effective", str(exp), "--out-json", str(self.idn / f"{name}.json")], env=env, cwd=str(REPO),
                               capture_output=True, text=True)
        entry = {"name": name, "cap": cap, "identity_exit": ident.returncode}
        self.report["calls"].append(entry)
        if ident.returncode:
            entry["identity_stderr"] = ident.stderr.strip().splitlines()[-5:]
            raise IdentityFailed(f"the code-identity check before the cell '{name}' failed (exit {ident.returncode}); the cell was not run")
        child_json, events = self.children / f"{name}.json", self.events / f"{name}.jsonl"
        argv = [sys.executable, "-u", str(a.child_script), "--child", "cell", "--name", spec["collector"], "--mirror", spec["host"], "--ra", repr(ra), "--dec", repr(dec), "--radius", repr(spec["radius_arcmin"]),
                "--work", str(self.work / name), "--child-out", str(child_json), "--events", str(events)]
        code, pid, seconds, timed_out = E.run_process(argv, env, self.logs / f"{name}.log", a.call_timeout)
        lines, bad = E.read_summary_lines(cap_file)
        acc = E.account(lines, pid, cap)
        entry.update(exit_code=code, pid=pid, seconds=round(seconds, 1), timed_out=timed_out, summary_lines=lines, unreadable_summary_lines=bad, **acc)
        self.sent += acc["sent"]
        self.report["sent_total"] = self.sent
        rec = cell_record(spec, entry, read_child_json(child_json), read_events(events))
        self.cells.append(rec)
        return rec

    def next_spec(self, kind: str, collector: str, mirror: str, radius: float) -> dict:
        self.seq += 1
        return cell_spec(self.seq, kind, collector, mirror, radius)

    def go(self, spec: dict, ra: float, dec: float, minimum: int = 1) -> dict:
        """Run the cell if at least ``minimum`` requests are left, else record it as ``not_run``."""
        if self.left < minimum:
            rec = not_run_record(spec, f"{self.left} of {self.a.cap} requests left, a cell here needs at least {minimum}")
            self.cells.append(rec)
            return rec
        return self.run_cell(spec, ra, dec)


def run_diag(a, run: Run, rep: dict) -> None:
    fj = json.loads(a.field_json.read_text())
    ra, dec, radius = float(fj["ra"]), float(fj["dec"]), float(fj["radius_arcmin"])
    rep.update(ra=ra, dec=dec, radius_arcmin=radius)
    # 1. the first order: collectors in order, each on cfa then cds; the cap cuts the rest (not_run)
    first: dict = {}
    for spec in first_order_specs(a.collectors, radius):
        run.seq = spec["seq"]
        first.setdefault(spec["collector"], []).append(run.go(spec, ra, dec))
    # 2. follow-ups, (i) first and then (ii), each in the first order's collector order; each only with >= MIN_LEFT_FOR_FOLLOWUP requests left
    for collector in a.collectors:
        for rec in first[collector]:
            wanted, why = wants_followup_i(rec)
            if wanted:
                spec = run.next_spec("followup_i", collector, rec["mirror"], FOLLOWUP_RADIUS_ARCMIN)
                spec["because"] = f"cell {rec['id']}: {why}"
                run.go(spec, ra, dec, MIN_LEFT_FOR_FOLLOWUP)
    for collector in a.collectors:
        if wants_followup_ii(first[collector]):
            for mirror in THIRD_MIRRORS:
                spec = run.next_spec("followup_ii", collector, mirror, radius)
                spec["because"] = "the two mirrors split success and failure: " + ", ".join(f"{r['mirror']}={r['class']}" for r in first[collector])
                rec = run.go(spec, ra, dec, MIN_LEFT_FOR_FOLLOWUP)
                if rec["class"] in (NOT_RUN, CUT) or rec["got_http_status"]:
                    break  # one place: iucaa; nao only when iucaa gave no HTTP status
    rep["cells"] = run.cells


def reading_guards(cells: list[dict], collectors) -> dict:
    """The procedural conditions of ADDENDUM 2 for reading the table (not the reading itself): both controls finished on both mirrors; collectors 'not held' on both mirrors."""
    by: dict = {}
    for c in cells:
        if c["kind"] == "first":
            by.setdefault(c["collector"], {})[c["mirror"]] = c["class"]
    controls = list(CONTROLS)  # both, whatever subset was run: ADDENDUM 2 reads the table only when BOTH controls finished on BOTH mirrors
    controls_finished = all(by.get(c, {}).get(m) in FINISHED for c in controls for m in FIRST_ORDER_MIRRORS)
    both_not_held = [c for c in collectors if all(by.get(c, {}).get(m) == NOT_HELD for m in FIRST_ORDER_MIRRORS)]
    return {"controls": controls, "controls_finished_on_both_mirrors": controls_finished, "table_not_read_without_finished_controls": not controls_finished,
            "collectors_not_held_on_both_mirrors": both_not_held, "rule": "ADDENDUM 2: the table is not read, and no rerun is made, unless both controls finished on both mirrors; a collector not held on both mirrors is not read"}


def verification(cells: list[dict], sent_total: int) -> dict:
    """Per-cell request counts against the counter: the requests on the wire the recorder saw, and the lines the throttle logged, must each add up to the counter's total; a difference is flagged, not hidden."""
    ran = [c for c in cells if c["class"] != NOT_RUN]
    per_cell = {c["id"]: {"counter": c["requests"], "send_records": c["send_records"], "log_lines": c["log_lines"], "basis": c["requests_basis"]} for c in ran}
    sum_counter = sum(c["requests"] for c in ran)
    sum_sends = sum(c["send_records"] for c in ran)
    sum_logs = sum(c["log_lines"] for c in ran)
    return {"per_cell": per_cell, "sum_counter": sum_counter, "sum_send_records": sum_sends, "sum_log_lines": sum_logs, "sent_total": sent_total,
            "counter_equals_sent_total": sum_counter == sent_total, "send_records_equal_counter": sum_sends == sum_counter, "log_lines_equal_counter": sum_logs == sum_counter,
            "cells_with_send_record_mismatch": [c["id"] for c in ran if c["send_records"] != c["requests"]], "cells_with_log_line_mismatch": [c["id"] for c in ran if c["log_lines"] != c["requests"]],
            "flag": not (sum_counter == sent_total and sum_sends == sum_counter and sum_logs == sum_counter)}


def by_host_total(calls: list[dict]) -> dict:
    total: dict = {}
    for call in calls:
        for h, n in (call.get("by_host") or {}).items():
            total[h] = total.get(h, 0) + int(n)
    return dict(sorted(total.items()))


def write_products(a, rep: dict) -> None:
    out = a.out
    (out / "logs").mkdir(parents=True, exist_ok=True)
    rep["logs"] = {}
    for call in rep["calls"]:
        name = call["name"]
        lines, info = filtered_log(a.scratch / "logs" / f"{name}.log")
        rep["logs"][name] = info
        if info["read"]:
            (out / "logs" / f"{name}.txt").write_text("\n".join(lines) + "\n")
    for sub in ("caps", "identity"):
        src = a.scratch / sub
        if src.exists():
            shutil.copytree(src, out / sub, dirs_exist_ok=True)
    cut = lambda s: "" if s is None else str(s)[:ERROR_CSV_CHARS]  # noqa: E731
    cells = rep.get("cells", [])
    with open(out / "cells.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["id", "kind", "collector", "mirror", "host", "radius_arcmin", "class", "class_ko", "collector_status", "rows", "requests", "requests_to_intended_mirror", "http_statuses", "max_response_s",
                    "bytes_total", "read_timeout_s", "connect_timeout_s", "collector_budget_s", "elapsed_seconds", "exit_code", "timed_out", "seconds", "why", "because", "error"])
        for c in cells:
            th = c.get("thresholds") or {}
            w.writerow([c["id"], c["kind"], c["collector"], c["mirror"], c["host"], c["radius_arcmin"], c["class"], c["class_ko"], c.get("status"), c.get("rows"), c["requests"], c["requests_to_intended_mirror"],
                        json.dumps(c["http_statuses"]), c["max_response_s"], c["bytes_total"], c.get("read_timeout_s"), th.get("connect_timeout_s"), th.get("collector_budget_s"), c.get("elapsed_seconds"),
                        c.get("exit_code"), c.get("timed_out"), c.get("seconds"), cut(c["why"]), cut(c.get("because")), cut(c.get("error"))])
    with open(out / "http_requests.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["cell", "n", "host", "method", "path", "status", "exception", "bytes", "seconds", "timeout", "body_head"])
        for c in cells:
            for i, s in enumerate(c["sends"], 1):
                w.writerow([c["id"], i, s.get("host"), s.get("method"), s.get("path"), s.get("status"), s.get("exception"), s.get("bytes"), s.get("seconds"), json.dumps(s.get("timeout")), cut(s.get("body_head"))])
    with open(out / "http_log_lines.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["cell", "n", "host", "outcome"])
        for c in cells:
            for i, o in enumerate(c["outcomes"], 1):
                w.writerow([c["id"], i, c["host"], cut(o)])


def print_plan(a) -> None:
    fj = json.loads(a.field_json.read_text()) if a.field_json and a.field_json.exists() else {}
    radius = float(fj.get("radius_arcmin", 12.0))
    print(json.dumps({"mode": "plan (nothing is sent; add --run to send requests)", "hard_cap": HARD_CAP, "cap": a.cap, "first_order_cells": [c["id"] for c in first_order_specs(a.collectors, radius)],
                      "followup_radius_arcmin": FOLLOWUP_RADIUS_ARCMIN, "min_left_for_followup": MIN_LEFT_FOR_FOLLOWUP, "slow_fraction": SLOW_FRACTION, "third_mirrors": list(THIRD_MIRRORS),
                      "controls": list(CONTROLS), "call_timeout_seconds": a.call_timeout}, indent=1))


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--child", choices=("cell",), help="internal: run one cell (the parent starts these)")
    ap.add_argument("--name")
    ap.add_argument("--mirror", help="internal: the one VizieR host this cell asks")
    ap.add_argument("--ra", type=float)
    ap.add_argument("--dec", type=float)
    ap.add_argument("--radius", type=float)
    ap.add_argument("--work", type=Path)
    ap.add_argument("--child-out", type=Path)
    ap.add_argument("--events", type=Path)
    ap.add_argument("--field-json", type=Path, help="the stored field.json of the field (centre and radius)")
    ap.add_argument("--cstar", help="C*: the full 40-hex commit id the identity check compares with")
    ap.add_argument("--expected", type=Path, help="expected_effective/collect_B.json of the lock folder (method B's switches; HTTP_CAP is replaced by each call's cap)")
    ap.add_argument("--scratch", type=Path, help="work folder on the runner (raw collector files and unfiltered logs; not published)")
    ap.add_argument("--out", type=Path, help="the published products")
    ap.add_argument("--cap", type=int, default=HARD_CAP, help=f"total request cap; at most {HARD_CAP} (a constant of this file)")
    ap.add_argument("--collectors", default=",".join(COLLECTORS), help="comma list, a subset of the eleven in any order; default all eleven in the fixed order (controls first)")
    ap.add_argument("--call-timeout", type=float, default=CALL_TIMEOUT_S)
    ap.add_argument("--identity-tool", type=Path, default=HERE / "e7b_code_identity.py")
    ap.add_argument("--child-script", type=Path, default=SELF)
    ap.add_argument("--run", action="store_true", help="send the requests; without it only the plan is printed")
    return ap


def parse_args(argv):
    ap = build_parser()
    a = ap.parse_args(argv)
    if a.child:
        return a
    missing = [n for n in ("field_json", "cstar", "expected", "scratch", "out") if getattr(a, n) in (None, "")]
    if missing:
        ap.error("missing: " + ", ".join("--" + n.replace("_", "-") for n in missing))
    if not 1 <= a.cap <= HARD_CAP:
        ap.error(f"--cap must be between 1 and {HARD_CAP} (HARD_CAP is a constant of this file and is raised only by editing it, in a reviewed commit)")
    names = tuple(x for x in a.collectors.split(",") if x)
    bad = [n for n in names if n not in COLLECTORS]
    if bad or not names or len(set(names)) != len(names):
        ap.error(f"--collectors must be distinct names from {list(COLLECTORS)}; got {a.collectors!r}")
    a.collectors = names
    return a


def main(argv=None) -> int:
    a = parse_args(sys.argv[1:] if argv is None else argv)
    if a.child == "cell":
        return child_cell(a)
    if not a.run:
        print_plan(a)
        return 0
    if a.out.exists() and any(a.out.iterdir()):
        print(f"FAIL: {a.out} is not empty: running again would spend the requests twice", file=sys.stderr)
        return 2
    t0 = RI.start()
    a.out.mkdir(parents=True, exist_ok=True)
    rep = {"tool": "e7b_vizier_diag", "tool_blob": E.blob_sha(SELF), "cstar": a.cstar, "hard_cap": HARD_CAP, "cap_total": a.cap, "addendum": "ADDENDUM2_E7B_RLESS_STAGE4_2026-12-10.md",
           "order": list(a.collectors), "controls": list(CONTROLS), "started_utc": E.now(), "status": "failed", "reasons": [], "calls": [], "cells": [], "sent_total": 0}
    code = 0
    run = None
    try:
        run = Run(a, rep)
        try:
            run_diag(a, run, rep)
            first = [c for c in run.cells if c["kind"] == "first"]
            rep["status"] = "complete" if first and all(c["class"] in FINISHED + (INVALID,) for c in first) else "partial"
        except IdentityFailed as exc:
            rep["reasons"].append(str(exc))
            rep["cells"] = run.cells
            code = 4
    except Exception as exc:  # noqa: BLE001  (an internal error must not hide what was already sent)
        rep["reasons"].append(f"internal error: {exc!r}")
        if run is not None:
            rep["cells"] = run.cells
        code = 1
    rep["sent_total"] = sum(c.get("sent", 0) for c in rep["calls"])
    rep["by_host_total"] = by_host_total(rep["calls"])
    rep["reading_guards"] = reading_guards(rep["cells"], a.collectors)
    rep["verification"] = verification(rep["cells"], rep["sent_total"])
    rep["finished_utc"] = E.now()
    # "complete" only says every first-order cell has a result of some kind, an invalid one included; the invalid cells are counted next to it so that a reader of the headline cannot take 22 cells for 22 readings
    rep["invalid_cells"] = {"first_order": [c["id"] for c in rep["cells"] if c["kind"] == "first" and c["class"] == INVALID],
                            "follow_up": [c["id"] for c in rep["cells"] if c["kind"] != "first" and c["class"] == INVALID]}
    if rep["sent_total"] > a.cap:  # cannot happen with the counter; written down loudly if it ever does
        rep["reasons"].append(f"INVARIANT BROKEN: {rep['sent_total']} requests counted, more than the cap {a.cap}")
        rep["status"], code = "failed", code or 1
    if rep["verification"]["flag"]:
        rep["reasons"].append("FLAG: the request records or log lines do not add up to the counter's total (see verification)")
    try:
        write_products(a, rep)
    except Exception as exc:  # noqa: BLE001
        rep["reasons"].append(f"internal error while writing the products: {exc!r}")
        code = code or 1
    write_json(a.out / "diag_report.json", rep)
    classes = ", ".join(f"{c['id']}={c['class']}" for c in rep["cells"])
    inv = rep["invalid_cells"]
    print(f"[diag] {rep['status']}: {rep['sent_total']} of {a.cap} requests counted; invalid cells: {len(inv['first_order'])} in the first order, {len(inv['follow_up'])} follow-up; cells: {classes}" + (f"; {'; '.join(rep['reasons'])}" if rep["reasons"] else ""), flush=True)
    RI.write_args(a, ("field_json", "expected"), t0=t0, status="ok" if code == 0 else "failed", note=f"e7b_vizier_diag: VizieR diagnostic (ADDENDUM 2), cap {a.cap}",
                  env={"V2_HTTP_CAP": a.cap, "V2_HTTP_LOG": "1", "V2_CACHE": "0"}, replace_env=True, extra={"sent_total": rep["sent_total"], "status": rep["status"]})
    return code


if __name__ == "__main__":
    raise SystemExit(main())
