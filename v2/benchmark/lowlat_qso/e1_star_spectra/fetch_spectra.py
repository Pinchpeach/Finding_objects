#!/usr/bin/env python3
"""The (at most) three requests of ``PREREG_E1_STAR_SPECTRA_2026-12-12.md`` section 3, 5th edition: two spectrum files and one SkyServer query.

Nothing here runs by itself on import, and the test suite never reaches an SDSS host: the transport is a parameter, the tests give it made-up answers or point it at a server
on the loopback interface.  ``--dry-run`` prints what would be asked (targets, URLs, the full SQL text, the rules) and asks for nothing.

The rules of section 3 (all of them are in ``plan_next``, a pure function of the ledger so far, so that they can be tested without any network):

* request 1 = the lite file of SKY000187, request 2 = the lite file of SKY002168, request 3 = ONE SkyServer query (DR18 ``SqlSearch``, format csv) with
  ``SELECT * FROM SpecObjAll WHERE (box 1) OR (box 2)``; boxes of dec +-2" and ra +-2"/cos(dec).
* the cap is 3 requests whatever happens; every request that SDSS can have received counts (success, failure, retry).  Automatic retry is OFF (the transport makes exactly
  one HTTP exchange; a redirect inside it is followed and the whole call counts as ONE request, and only inside the SDSS hosts).
* the next path after a failure: 404 -> the DR18 path, timeout / 5xx (and every other failure kind: INTERPRETATION, the lock document names only these three) -> the same path.
* request 1 gave no file -> request 2 asks for the SAME object on the path the rule gives; success -> request 3 = SKY002168 on the path that succeeded for request 2, no SQL;
  failure -> STOP and tell the user (the third request is not spent).
* request 2 (SKY002168) gave no file -> request 3 asks for it again on the path the rule gives; no SQL.
* the SQL is never asked twice, and not at all when a file had to be asked for again.  Without the SQL result the "QSO spectrum" term is "확인 못함".
* a refusal by the agent proxy of this container (the CONNECT never reached SDSS) is NOT a request: it is written to the ledger as an attempt with ``counted = false`` and the
  plan stops there (exit 4: go on in the workflow).

Ledger: ``requests.jsonl`` in ``--out`` (one line per attempt; resumable: the next step is derived from it).  ``--max-new N`` stops after N new counted requests
(the container test is ``--max-new 1``).  Exit codes: 0 plan finished, 3 stopped for the user (a file failed twice), 4 proxy refused (not counted), 5 paused by ``--max-new``.
"""

from __future__ import annotations

import argparse
import json
import math
import socket
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parent
BENCH = HERE.parent.parent
sys.path.insert(0, str(BENCH))
import run_info as RI  # noqa: E402

# ------------------------------------------------------------------------------------------------------------------------------ constants of the lock document
TARGET_IDS = ("SKY000187", "SKY002168")  # the order is the order of the requests
RUN2D, RUN2D_CODE = "v5_13_2", 1302
FILE_URL = {
    "dr17": "https://data.sdss.org/sas/dr17/sdss/spectro/redux/{run2d}/spectra/lite/{plate:04d}/spec-{plate:04d}-{mjd}-{fiber:04d}.fits",
    "dr18": "https://data.sdss.org/sas/dr18/spectro/sdss/redux/{run2d}/spectra/lite/{plate:04d}/spec-{plate:04d}-{mjd}-{fiber:04d}.fits",
}
SQL_ENDPOINT = "https://skyserver.sdss.org/dr18/SkyServerWS/SearchTools/SqlSearch"  # the one build_sdss_sky_truth.py used
BOX_ARCSEC = 2.0
SDSS_HOSTS = ("sdss.org",)
CAP = 3
SQL_FILE = "specobjall_boxes.csv"
LEDGER = "requests.jsonl"
# what a call can end as.  ``proxy_refused`` is the only kind that is not a request
KINDS = ("ok", "not_found", "server_error", "timeout", "connection", "bad_body", "http_other", "proxy_refused")
EXIT = {"done": 0, "stop_user": 3, "proxy_refused": 4, "paused": 5}


# ------------------------------------------------------------------------------------------------------------------------------ targets, urls, sql
def decode_specobjid(sid: int) -> dict:
    """plate, fiber, mjd and the run2d code from the bits of an SDSS specobjid (python ints: the id can pass 2**63)."""
    sid = int(sid)
    return {"plate": sid >> 50, "fiber": (sid >> 38) & 0xFFF, "mjd": ((sid >> 24) & 0x3FFF) + 50000, "run2d_code": (sid >> 10) & 0x3FFF}


def load_targets(truth_csv) -> list[dict]:
    """The two objects, in request order, with plate-mjd-fiber from the bits of specobjid; refuses when they disagree with the columns of the truth row or with run2d 1302."""
    import pandas as pd

    t = pd.read_csv(truth_csv, dtype={"specobjid": str, "bestobjid": str})
    out = []
    for bid in TARGET_IDS:
        r = t[t["benchmark_id"] == bid]
        if len(r) != 1:
            raise SystemExit(f"{bid}: {len(r)} rows in {truth_csv}")
        r = r.iloc[0]
        d = decode_specobjid(int(r["specobjid"]))
        if (d["plate"], d["mjd"], d["fiber"]) != (int(r["plate"]), int(r["mjd"]), int(r["fiberid"])) or d["run2d_code"] != RUN2D_CODE:
            raise SystemExit(f"{bid}: the bits of specobjid {r['specobjid']} give {d}, the truth row says {r['plate']}-{r['mjd']}-{r['fiberid']}, run2d code {RUN2D_CODE} expected")
        out.append({"id": bid, "specobjid": str(r["specobjid"]), "ra": float(r["ra"]), "dec": float(r["dec"]), "plate": d["plate"], "mjd": d["mjd"], "fiber": d["fiber"]})
    return out


def file_url(target: dict, path: str) -> str:
    return FILE_URL[path].format(run2d=RUN2D, plate=target["plate"], mjd=target["mjd"], fiber=target["fiber"])


def file_name(target: dict) -> str:
    return f"spec-{target['plate']:04d}-{target['mjd']}-{target['fiber']:04d}.fits"


def sql_text(targets: list[dict]) -> str:
    """One box per object: dec +-2", ra +-2"/cos(dec) (7 decimals).  No column is chosen by name (the lock document: one wrong name would cost the request)."""
    half = BOX_ARCSEC / 3600.0
    boxes = []
    for t in targets:
        dra = half / math.cos(math.radians(t["dec"]))
        boxes.append(f"(ra BETWEEN {t['ra'] - dra:.7f} AND {t['ra'] + dra:.7f} AND dec BETWEEN {t['dec'] - half:.7f} AND {t['dec'] + half:.7f})")
    return "SELECT * FROM SpecObjAll WHERE " + " OR ".join(boxes)


def sql_url(targets: list[dict]) -> str:
    return SQL_ENDPOINT + "?" + urllib.parse.urlencode({"cmd": sql_text(targets), "format": "csv"})


def host_allowed(host: str, allowed=SDSS_HOSTS) -> bool:
    host = (host or "").lower()
    return any(host == a or host.endswith("." + a) for a in allowed)


# ------------------------------------------------------------------------------------------------------------------------------ one answer
@dataclass
class Result:
    kind: str
    status: int | None = None
    body: bytes | None = None
    n_redirects: int = 0  # redirect ANSWERS received inside the one call (a refused one included); the whole call is still one request
    detail: str = ""


def sql_problem(body: bytes) -> str:
    """"" when the body is a CSV with a ``specobjid`` column; otherwise the reason.  SkyServer reports failures as an HTML page (or a text line) with HTTP 200."""
    text = body.decode("utf-8", "replace")
    lines = [ln for ln in text.splitlines() if ln.strip() and not ln.startswith("#")]
    if not lines:
        return "empty answer"
    head = lines[0]
    if "<" in head or "specobjid" not in [c.strip().lower() for c in head.split(",")]:
        return "the answer is not a table with a specobjid column: " + head[:120]
    return ""


def judge(result: Result, *, want: str) -> Result:
    """A 200 answer must also be what was asked for (a FITS file / a csv table); otherwise it is ``bad_body``."""
    if result.kind != "ok":
        return result
    body = result.body or b""
    if want == "file" and not body.startswith(b"SIMPLE"):
        return Result("bad_body", result.status, None, result.n_redirects, "the answer is not a FITS file: " + body[:60].decode("latin-1", "replace"))
    if want == "sql":
        why = sql_problem(body)
        if why:
            return Result("bad_body", result.status, None, result.n_redirects, why)
    return result


def classify_exception(exc: BaseException) -> tuple[str, int | None, str]:
    """(kind, HTTP status, detail).  Only a CONNECT refused by the proxy is ``proxy_refused`` (it never reached SDSS)."""
    if isinstance(exc, urllib.error.HTTPError):
        kind = "not_found" if exc.code == 404 else "server_error" if exc.code >= 500 else "http_other"
        return kind, exc.code, f"HTTP {exc.code} {exc.reason}"
    reason = exc.reason if isinstance(exc, urllib.error.URLError) else exc
    if isinstance(reason, (socket.timeout, TimeoutError)):
        return "timeout", None, f"{type(reason).__name__}: {reason}"
    if "Tunnel connection failed" in str(reason):
        return "proxy_refused", None, str(reason)
    return "connection", None, f"{type(reason).__name__}: {reason}"


class _Redirects(urllib.request.HTTPRedirectHandler):
    """Follows a redirect inside one call, only to an allowed host, at most ``max_redirections`` times; counts them."""

    max_redirections = 5

    def __init__(self, allowed):
        self.allowed, self.n = allowed, 0

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not host_allowed(urllib.parse.urlsplit(newurl).hostname or "", self.allowed):
            raise urllib.error.HTTPError(req.full_url, code, f"redirect leaves the allowed hosts: {newurl}", headers, fp)
        self.n += 1
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class UrllibTransport:
    """One HTTP exchange per call: no retry (urllib has none), redirects inside the allowed hosts followed within the call.  ``proxies=None`` = the environment's proxy
    settings (and CA file, ``SSL_CERT_FILE``); a dict replaces them (the tests pass ``{}`` so that nothing can leave the machine)."""

    def __init__(self, *, allowed=SDSS_HOSTS, proxies=None, cafile=None):
        self.allowed, self.proxies, self.cafile = allowed, proxies, cafile

    def __call__(self, url: str, timeout: float) -> Result:
        host = urllib.parse.urlsplit(url).hostname
        if not host_allowed(host, self.allowed):
            raise ValueError(f"{host!r} is not an allowed host {self.allowed}")
        redirects = _Redirects(self.allowed)
        handlers = [redirects, urllib.request.HTTPSHandler(context=ssl.create_default_context(cafile=self.cafile))]
        if self.proxies is not None:
            handlers.append(urllib.request.ProxyHandler(self.proxies))
        opener = urllib.request.build_opener(*handlers)
        try:
            with opener.open(url, timeout=timeout) as r:
                body = r.read()
                return Result("ok", r.status, body, redirects.n)
        except Exception as exc:  # noqa: BLE001 - every failure is classified, none is retried
            kind, status, detail = classify_exception(exc)
            return Result(kind, status, None, redirects.n, detail)


# ------------------------------------------------------------------------------------------------------------------------------ the plan
def next_path(failed: dict) -> str:
    """After a failed file request: 404 -> DR18; every other failure -> the same path."""
    return "dr18" if failed["kind"] == "not_found" else failed["path"]


def plan_next(ledger: list[dict]) -> dict:
    """The next step from the attempts so far: ``{"action": "request", "what": "file0"|"file1"|"sql", "path": ...}`` or ``{"action": "stop", "why": ..., "exit": ...}``.
    ``what`` names the target by its position in ``TARGET_IDS`` (file0 = SKY000187)."""
    if any(a["kind"] == "proxy_refused" for a in ledger):
        return {"action": "stop", "why": "the agent proxy refused the request before it reached SDSS (not counted); go on in the workflow", "exit": "proxy_refused"}
    counted = [a for a in ledger if a["counted"]]
    n = len(counted)
    if n >= CAP:
        return {"action": "stop", "why": f"{CAP} requests made", "exit": "done"}
    if n == 0:
        return {"action": "request", "what": "file0", "path": "dr17"}
    first = counted[0]
    if n == 1:
        if first["kind"] == "ok":
            return {"action": "request", "what": "file1", "path": "dr17"}
        return {"action": "request", "what": "file0", "path": next_path(first)}  # the same object once more
    second = counted[1]
    if first["kind"] == "ok":  # the second request was SKY002168
        if second["kind"] == "ok":
            return {"action": "request", "what": "sql", "path": "dr18"}
        return {"action": "request", "what": "file1", "path": next_path(second)}  # no SQL
    if second["kind"] == "ok":  # the second request was SKY000187 again; SKY002168 on the path that worked
        return {"action": "request", "what": "file1", "path": second["path"]}
    return {"action": "stop", "why": f"{second['what']} could not be fetched twice; the third request is not spent. Tell the user.", "exit": "stop_user"}


def step_url(step: dict, targets: list[dict]) -> str:
    return sql_url(targets) if step["what"] == "sql" else file_url(targets[int(step["what"][-1])], step["path"])


def load_ledger(out: Path) -> list[dict]:
    f = Path(out) / LEDGER
    return [json.loads(x) for x in f.read_text().splitlines() if x.strip()] if f.exists() else []


def run(transport, targets: list[dict], out: Path, *, max_new: int | None = None, timeout: float = 90.0, clock=time.time) -> dict:
    """Ask as the plan says until it stops; each attempt is appended to the ledger before the next step is planned."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    ledger, new = load_ledger(out), 0
    while True:
        step = plan_next(ledger)
        if step["action"] == "stop":
            return {"state": step["exit"], "why": step["why"], "ledger": ledger, "new_requests": new}
        if max_new is not None and new >= max_new:
            return {"state": "paused", "why": f"--max-new {max_new} reached", "ledger": ledger, "new_requests": new}
        url = step_url(step, targets)
        t_start = clock()
        res = judge(transport(url, timeout), want="sql" if step["what"] == "sql" else "file")
        entry = {"attempt": len(ledger) + 1, "what": step["what"], "target": None if step["what"] == "sql" else targets[int(step["what"][-1])]["id"], "path": step["path"], "url": url,
                 "kind": res.kind, "status": res.status, "n_redirects": res.n_redirects, "bytes": len(res.body) if res.body is not None else 0, "detail": res.detail,
                 "counted": res.kind != "proxy_refused", "t_start": t_start, "seconds": round(clock() - t_start, 3)}
        if res.kind == "ok":
            name = SQL_FILE if step["what"] == "sql" else file_name(targets[int(step["what"][-1])])
            (out / name).write_bytes(res.body)
            entry["file"] = name
        ledger.append(entry)
        with (out / LEDGER).open("a") as fh:
            fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
        new += entry["counted"]


def describe(targets: list[dict]) -> dict:
    """What would be asked: for the message to the evaluation session (nothing is sent)."""
    objs = [{"id": t["id"], "specobjid": t["specobjid"], "plate-mjd-fiber": f"{t['plate']}-{t['mjd']}-{t['fiber']}", "ra": t["ra"], "dec": t["dec"]} for t in targets]
    return {"targets": objs, "request_1": file_url(targets[0], "dr17"), "request_2": file_url(targets[1], "dr17"), "request_3_url": sql_url(targets), "request_3_sql": sql_text(targets),
            "fallback_404": [file_url(t, "dr18") for t in targets], "cap": CAP, "hosts": sorted({urllib.parse.urlsplit(u).hostname for u in (file_url(targets[0], "dr17"), sql_url(targets))}),
            "counting": "every transport call = 1 request (success or failure) except a CONNECT the proxy refused; a redirect inside one call is not another request; no automatic retry"}


# ------------------------------------------------------------------------------------------------------------------------------ command line
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--truth", type=Path, default=BENCH / "sdss_sky" / "truth.csv")
    ap.add_argument("--out", type=Path, help="folder for the ledger and the files (required unless --dry-run)")
    ap.add_argument("--max-new", type=int, help="stop after this many new counted requests (the container test: 1)")
    ap.add_argument("--timeout", type=float, default=90.0)
    ap.add_argument("--dry-run", action="store_true", help="print what would be asked and ask for nothing")
    a = ap.parse_args(argv)
    targets = load_targets(a.truth)
    if a.dry_run:
        print(json.dumps(describe(targets), ensure_ascii=False, indent=1))
        return 0
    if a.out is None:
        ap.error("--out is required unless --dry-run")
    t0 = RI.start()
    res = run(UrllibTransport(), targets, a.out, max_new=a.max_new, timeout=a.timeout)
    counted = sum(1 for e in res["ledger"] if e["counted"])
    RI.write(a.out, inputs=[a.truth], t0=t0, note="E1 star spectra (PREREG_E1_STAR_SPECTRA, 5th edition): the requests of section 3",
             extra={"counted_requests": counted, "attempts": len(res["ledger"]), "state": res["state"], "new_requests_this_run": res["new_requests"]})
    for e in res["ledger"]:
        print(f"#{e['attempt']} {e['what']:5s} {e['path']:5s} {e['kind']:12s} status={e['status']} redirects={e['n_redirects']} bytes={e['bytes']} counted={e['counted']}")
    print(f"state={res['state']}: {res['why']}  (counted requests: {counted} of {CAP})")
    return EXIT[res["state"]]


if __name__ == "__main__":
    raise SystemExit(main())
