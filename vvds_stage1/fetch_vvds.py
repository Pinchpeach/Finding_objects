#!/usr/bin/env python3
"""VVDS stage 1: fetch the CESAM download page and, after a separate confirmation, the catalogue files -- under a fixed budget of 6 HTTP requests.

Why this tool exists (and is not wget / astroquery): the approval is "download the VVDS list from CESAM with at most 6 requests and keep it on the
``validation-data`` branch", with the answer columns (quality flag, redshift, SSR/PSR weights, type names, spectra) left unread until the stage-2 rules are
locked.  Every property of that sentence is a line of code below:

* ONE HOST.  ``cesam.lam.fr`` only (exact host name; ``cesam.lam.fr.evil.com`` and ``user@host`` forms are refused).  Redirects are NOT followed by
  ``requests``: ``allow_redirects=False``, and every hop is checked against the host list before it is sent (``requests`` follows a redirect to any
  other host by default).  https only.
* SIX REQUESTS, counted twice.  (1) ``Ledger``: a JSON line is appended (and fsynced) BEFORE every request; a request is refused when 6 lines
  exist, across processes (the ledger file is shared by the ``page`` and ``get`` commands).  (2) ``throttle.py`` ``V2_HTTP_CAP`` (set to the remaining
  budget at process start): counts every ``requests.Session.send`` -- a redirect hop, a retry and a refused connection are one each -- and ends the
  process (exit 87) instead of sending the next one.  The ledger is the plan, the cap is the backstop.  There is no automatic retry: one failure ends
  the run and the request is spent.
* NO PARTIAL DOWNLOAD.  ``get`` refuses before the first request when ``len(urls)`` exceeds the remaining budget.  (A redirect that was not planned
  can still run the budget out in the middle; that is reported as a stop, not hidden.)
* NOTHING BUT FILES.  A response that is HTML (an error page, a login page) is a stop, not a file.  The size limit is 50 MB, checked from
  ``Content-Length`` before the body is read and by counting bytes when there is none (no HEAD request: that would cost one).
* ANSWER COLUMNS STAY CLOSED.  This tool never parses a table: it sniffs the first bytes for a file kind (FITS / gzip / ASCII / other) and records
  size and SHA-256.  An ASCII table is stored gzipped only (deterministic gzip, mtime 0), so that ``git show`` / ``git log -p`` cannot put values on
  a screen by accident; the SHA-256 of the received bytes and of the stored gzip are both recorded.  Reading columns is the job of a separate tool
  with an allow-list of columns (``summarize_vvds.py``, after the file list is confirmed), not of this one.
* NOTHING ABOUT THE CLIENT IS SENT.  ``requests`` default headers (``User-Agent: python-requests/x``), no contact header, no parameters; cookies only
  as the server sets them.

Commands (``--root`` defaults to the folder of this file; ``--repo`` is a checkout that has ``v2/Get_data/throttle.py`` and ``v2/benchmark/run_info.py``)::

    python3 -I fetch_vvds.py status                       # ledger count (no request)
    python3 -I fetch_vvds.py page                         # 1 request: the download page; prints a digest, saves it, stops
    python3 -I fetch_vvds.py get --urls-file urls.txt     # after the file list is confirmed: one request per URL (plus redirect hops)

Exit codes: 0 ok; 2 stop (a rule above said no: ``STOP <reason>`` is printed); 87 the ``V2_HTTP_CAP`` backstop fired; anything else = a bug.

Source of the data: Le Fevre et al. 2013, A&A 559, A14 (arXiv:1307.0545), "The VIMOS VLT Deep Survey final data release"; the files are published
by CeSAM (http://cesam.lam.fr/vvds).  The page and file layout are NOT known in advance (stage 1 has to find them, with this budget).
"""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import io
import json
import os
import re
import sys
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit

ALLOWED_HOST = "cesam.lam.fr"
PAGE_URL = "https://cesam.lam.fr/vvdspub/vvds_download.php"
BUDGET = 6
MAX_BYTES = 50 * 1024 * 1024
MAX_HOPS = 3
REDIRECT_STATUS = (301, 302, 303, 307, 308)
# (connect, read) seconds.  The first request of 2026-12-17 ended in a ReadTimeout after ~11 s of waiting behind the agent proxy.  /root/.ccr/README.md: the proxy can
# hold a connection for about a minute before it refuses it (429/503), so a client with a shorter limit of its own sees only a timeout.  The connect limit is therefore
# 75 s (longer than the proxy's hold: a failure then shows the proxy's status or reason), the read limit 120 s, for the one retry the budget allows.
TIMEOUT_S = (75, 120)
HERE = Path(__file__).resolve().parent
DEFAULT_REPO = Path(os.environ.get("VVDS_REPO", "/home/user/Finding_objects"))
MANIFEST_FIELDS = ["phase", "name", "url", "bytes", "kind", "sha256_received", "sha256_stored", "stored_as", "utc"]


class Stop(Exception):
    """A rule said no.  ``reason`` is one of: budget, host, scheme, port, plan, too_large, html_not_file, http_status, network, redirect_loop."""

    def __init__(self, reason: str, detail: str = ""):
        super().__init__(f"{reason}: {detail}" if detail else reason)
        self.reason, self.detail = reason, detail


def utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


# ---------------------------------------------------------------------------------------------------------------------------------- request ledger
class Ledger:
    """The request budget as a file: one JSON line per request, written BEFORE it is sent.  ``sent()`` = the number of ``send`` lines."""

    def __init__(self, path: Path, budget: int = BUDGET):
        self.path, self.budget = Path(path), budget

    def records(self) -> list[dict]:
        if not self.path.exists():
            return []
        return [json.loads(line) for line in self.path.read_text(encoding="utf-8").splitlines() if line.strip()]

    def sent(self) -> int:
        return sum(1 for r in self.records() if r.get("event") == "send")

    def remaining(self) -> int:
        return max(0, self.budget - self.sent())

    def append(self, rec: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"utc": utc(), **rec}, sort_keys=True) + "\n")
            fh.flush()
            os.fsync(fh.fileno())

    def before_send(self, method: str, url: str, phase: str) -> int:
        n = self.sent()
        if n >= self.budget:
            raise Stop("budget", f"{n} of {self.budget} requests are spent; the next one is not sent")
        self.append({"event": "send", "n": n + 1, "method": method, "url": url, "phase": phase})
        return n + 1


def check_url(url: str, allow_host: str = ALLOWED_HOST, allow_schemes=("https",), allow_ports=(None, 443)) -> None:
    """Raise ``Stop`` unless ``url`` is on the one allowed host (exact name), scheme and port, without credentials."""
    p = urlsplit(url)
    if p.scheme not in allow_schemes:
        raise Stop("scheme", f"{p.scheme!r} is not allowed")
    if (p.hostname or "").lower() != allow_host:
        raise Stop("host", f"{p.hostname!r} is not {allow_host!r}")
    if p.username or p.password:
        raise Stop("host", "credentials in the URL")
    if allow_ports is not None and p.port not in allow_ports:
        raise Stop("port", f"port {p.port}")


# ---------------------------------------------------------------------------------------------------------------------------------- fetching
class Rules:
    """The knobs of one run; the CLI uses the defaults, the tests use a local server."""

    def __init__(self, allow_host=ALLOWED_HOST, allow_schemes=("https",), allow_ports=(None, 443), max_bytes=MAX_BYTES, max_hops=MAX_HOPS, budget=BUDGET):
        self.allow_host, self.allow_schemes, self.allow_ports = allow_host, allow_schemes, allow_ports
        self.max_bytes, self.max_hops, self.budget = max_bytes, max_hops, budget

    def check(self, url: str) -> None:
        check_url(url, self.allow_host, self.allow_schemes, self.allow_ports)


def looks_like_html(head: bytes) -> bool:
    h = head[:2048].lstrip().lower()
    return h.startswith(b"<!doctype html") or h.startswith(b"<html") or b"<html" in h[:512] or b"<body" in h[:1024]


def sniff_kind(data: bytes) -> str:
    """Kind of a received file from its first bytes: fits / gzip / html / ascii / other.  Never prints or parses content."""
    if data.startswith(b"SIMPLE  ="):
        return "fits"
    if data[:2] == b"\x1f\x8b":
        return "gzip"
    if looks_like_html(data):
        return "html"
    head = data[:4096]
    try:
        head.decode("utf-8")
        return "ascii" if b"\x00" not in head else "other"
    except UnicodeDecodeError:
        return "other"


def read_capped(resp, max_bytes: int) -> bytes:
    cl = resp.headers.get("Content-Length")
    if cl and cl.isdigit() and int(cl) > max_bytes:
        raise Stop("too_large", f"Content-Length {cl} > {max_bytes}")
    buf = io.BytesIO()
    for chunk in resp.iter_content(chunk_size=65536):
        buf.write(chunk)
        if buf.tell() > max_bytes:
            raise Stop("too_large", f"more than {max_bytes} bytes")
    return buf.getvalue()


def fetch(session, ledger: Ledger, url: str, phase: str, rules: Rules, expect_file: bool) -> dict:
    """One GET (plus the redirect hops that pass the host check).  Every hop: host check -> ledger line -> send.  Returns the received file."""
    import requests

    hops: list[str] = []
    for _ in range(rules.max_hops + 1):
        rules.check(url)  # BEFORE the ledger line and the send: a refused URL costs nothing
        n = ledger.before_send("GET", url, phase)
        try:
            resp = session.get(url, stream=True, allow_redirects=False, timeout=TIMEOUT_S)
        except requests.RequestException as exc:
            ledger.append({"event": "recv", "n": n, "error": type(exc).__name__})
            raise Stop("network", type(exc).__name__) from exc
        try:
            status, ctype, loc = resp.status_code, resp.headers.get("Content-Type", ""), resp.headers.get("Location")
            if status in REDIRECT_STATUS and loc:
                ledger.append({"event": "recv", "n": n, "status": status, "location": loc})
                hops.append(url)
                url = urljoin(url, loc)
                continue
            if not 200 <= status < 300:
                ledger.append({"event": "recv", "n": n, "status": status, "content_type": ctype})
                raise Stop("http_status", str(status))
            try:
                body = read_capped(resp, rules.max_bytes)
            except Stop as stop:
                ledger.append({"event": "recv", "n": n, "status": status, "content_type": ctype, "stopped": stop.reason})
                raise
            ledger.append({"event": "recv", "n": n, "status": status, "content_type": ctype, "bytes": len(body)})
        finally:
            resp.close()
        kind = sniff_kind(body)
        if expect_file and (kind == "html" or "html" in ctype.lower()):
            raise Stop("html_not_file", f"{url} answered HTML (error or login page), not a data file")
        return {"url": url, "requested": hops[0] if hops else url, "hops": hops, "status": status, "content_type": ctype, "body": body, "kind": kind}
    raise Stop("redirect_loop", f"more than {rules.max_hops} redirect hops")


# ---------------------------------------------------------------------------------------------------------------------------------- page digest
class PageProbe(HTMLParser):
    """What a download page offers, without judging it: links, forms (and their input types), scripts, visible text.  The verdict is a person's."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links: list[tuple[str, str]] = []
        self.forms: list[dict] = []
        self.inputs: list[dict] = []
        self.scripts = 0
        self.refresh: list[str] = []
        self.text: list[str] = []
        self._a_href: str | None = None
        self._a_text: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        a = {k: (v or "") for k, v in attrs}
        if tag == "a" and "href" in a:
            self._a_href, self._a_text = a["href"], []
        elif tag == "form":
            self.forms.append({"action": a.get("action", ""), "method": a.get("method", "get").lower()})
        elif tag in ("input", "select", "textarea", "button"):
            self.inputs.append({"tag": tag, "type": a.get("type", ""), "name": a.get("name", "")})
        elif tag == "script":
            self.scripts += 1
            self._skip += 1
        elif tag == "style":
            self._skip += 1
        elif tag == "meta" and a.get("http-equiv", "").lower() == "refresh":
            self.refresh.append(a.get("content", ""))

    def handle_endtag(self, tag):
        if tag == "a" and self._a_href is not None:
            self.links.append((self._a_href, " ".join("".join(self._a_text).split())))
            self._a_href = None
        elif tag in ("script", "style") and self._skip:
            self._skip -= 1

    def handle_data(self, data):
        if self._skip:
            return
        if self._a_href is not None:
            self._a_text.append(data)
        if data.strip():
            self.text.append(" ".join(data.split()))


def digest_page(html: bytes, base_url: str, allow_host: str = ALLOWED_HOST) -> dict:
    p = PageProbe()
    p.feed(html.decode("utf-8", errors="replace"))
    low = html.decode("utf-8", errors="replace").lower()
    links = []
    for href, text in p.links:
        absu = urljoin(base_url, href)
        links.append({"url": absu, "text": text[:120], "same_host": (urlsplit(absu).hostname or "").lower() == allow_host})
    return {
        "bytes": len(html),
        "links": links,
        "n_links": len(links),
        "n_same_host_links": sum(1 for x in links if x["same_host"]),
        "forms": p.forms,
        "inputs": p.inputs,
        "has_password_input": any(i["type"].lower() == "password" for i in p.inputs),
        "mentions_captcha": "captcha" in low or "recaptcha" in low,
        "mentions_login": any(w in low for w in ("login", "log in", "sign in", "password", "register")),
        "n_scripts": p.scripts,
        "meta_refresh": p.refresh,
        "text_excerpt": " ".join(p.text)[:3000],
    }


# ---------------------------------------------------------------------------------------------------------------------------------- storing
def safe_name(url: str, index: int) -> str:
    base = Path(urlsplit(url).path).name or "index"
    return f"f{index:02d}_" + re.sub(r"[^A-Za-z0-9._-]", "_", base)[:100]


def gzip_deterministic(data: bytes) -> bytes:
    buf = io.BytesIO()
    with gzip.GzipFile(filename="", mode="wb", fileobj=buf, mtime=0, compresslevel=9) as gz:
        gz.write(data)
    return buf.getvalue()


def store(out_dir: Path, name: str, got: dict) -> dict:
    """Write the received file under ``out_dir``: ASCII as gzip only (the plain text never reaches the work tree), anything else as received."""
    out_dir.mkdir(parents=True, exist_ok=True)
    body, kind = got["body"], got["kind"]
    if kind == "ascii":
        stored = gzip_deterministic(body)
        stored_as = name if name.endswith(".gz") else name + ".gz"
    else:
        stored, stored_as = body, name
    (out_dir / stored_as).write_bytes(stored)
    return {"name": name, "url": got["url"], "bytes": len(body), "kind": kind, "sha256_received": sha256_bytes(body), "sha256_stored": sha256_bytes(stored),
            "stored_as": f"{out_dir.name}/{stored_as}", "utc": utc()}


def append_manifest(path: Path, phase: str, rows: list[dict]) -> None:
    new = not path.exists()
    with open(path, "a", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=MANIFEST_FIELDS, lineterminator="\n")
        if new:
            w.writeheader()
        for r in rows:
            w.writerow({"phase": phase, **{k: r[k] for k in MANIFEST_FIELDS if k != "phase"}})


# ---------------------------------------------------------------------------------------------------------------------------------- runs
def arm_backstop(ledger: Ledger, out: Path) -> int:
    """The ``V2_HTTP_CAP`` backstop: this process may send no more requests than the ledger has left (set BEFORE ``throttle.install()`` reads it)."""
    cap = ledger.remaining()
    os.environ["V2_HTTP_CAP"] = str(cap)
    os.environ["V2_HTTP_CAP_FILE"] = str(Path(out) / "http_cap.jsonl")
    return cap


def make_session(repo: Path):
    """A ``requests`` session with the project's throttle installed (3-5 s pause before every request, ``V2_HTTP_CAP`` backstop)."""
    sys.path.insert(0, str(Path(repo) / "v2" / "Get_data"))
    import requests
    import throttle

    throttle.install()
    return requests.Session()


def run_info_write(repo: Path, out: Path, note: str, status: str, extra: dict) -> None:
    sys.path.insert(0, str(Path(repo) / "v2" / "benchmark"))
    import run_info as RI

    extra = {**extra, "tool_sha256": sha256_bytes(Path(__file__).read_bytes()), "throttle_sha256": sha256_bytes((Path(repo) / "v2" / "Get_data" / "throttle.py").read_bytes())}
    RI.write(out, inputs=[], note=note, status=status, extra=extra)


def run_page(root: Path, session, rules: Rules, url: str = PAGE_URL) -> dict:
    root = Path(root)
    ledger = Ledger(root / "request_ledger.jsonl", rules.budget)
    got = fetch(session, ledger, url, "page", rules, expect_file=False)
    out = root / "page"
    row = store(out, "download_page.html", {**got, "kind": "html_page"})  # an HTML page is kept as received (it is the list, not a table)
    dig = digest_page(got["body"], got["url"], rules.allow_host)
    (out / "page_digest.json").write_text(json.dumps(dig, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    append_manifest(root / "sha256_manifest.csv", "page", [row])
    return {"row": row, "digest": dig, "sent": ledger.sent(), "remaining": ledger.remaining(), "hops": got["hops"], "kind": got["kind"], "content_type": got["content_type"]}


def run_get(root: Path, session, rules: Rules, urls: list[str]) -> dict:
    root = Path(root)
    ledger = Ledger(root / "request_ledger.jsonl", rules.budget)
    if not urls:
        raise Stop("plan", "no URLs")
    if len(set(urls)) != len(urls):
        raise Stop("plan", "duplicate URLs")
    for u in urls:
        rules.check(u)
    if len(urls) > ledger.remaining():  # never a partial download
        raise Stop("budget", f"{len(urls)} files need {len(urls)} requests, {ledger.remaining()} of {rules.budget} are left: nothing is downloaded")
    out, rows = root / "get", []
    try:
        for i, u in enumerate(urls, 1):
            got = fetch(session, ledger, u, "get", rules, expect_file=True)
            rows.append(store(out / "data", safe_name(got["url"], i), got))
    finally:
        if rows:
            append_manifest(root / "sha256_manifest.csv", "get", rows)
    return {"rows": rows, "sent": ledger.sent(), "remaining": ledger.remaining()}


def print_digest(res: dict) -> None:
    d, r = res["digest"], res["row"]
    print(f"PAGE bytes={r['bytes']} content_type={res['content_type']!r} redirect_hops={len(res['hops'])} sha256={r['sha256_received']}")
    print(f"LEDGER sent={res['sent']} remaining={res['remaining']}")
    print(f"FORMS n={len(d['forms'])} {d['forms'][:6]}")
    print(f"INPUTS n={len(d['inputs'])} types={sorted({i['type'] or i['tag'] for i in d['inputs']})}")
    print(f"FLAGS password_input={d['has_password_input']} captcha={d['mentions_captcha']} login_words={d['mentions_login']} scripts={d['n_scripts']} meta_refresh={d['meta_refresh']}")
    print(f"LINKS n={d['n_links']} same_host={d['n_same_host_links']}")
    for x in d["links"][:300]:
        print(f"  {'*' if x['same_host'] else ' '} {x['url']}  | {x['text']}")
    print("TEXT_EXCERPT (first 3000 chars of visible text):")
    print(d["text_excerpt"])


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["status", "page", "get"])
    ap.add_argument("--root", default=str(HERE))
    ap.add_argument("--repo", default=str(DEFAULT_REPO))
    ap.add_argument("--urls-file", help="get: one URL per line (blank lines and # lines ignored)")
    a = ap.parse_args(argv)
    root, repo = Path(a.root), Path(a.repo)
    rules = Rules()
    ledger = Ledger(root / "request_ledger.jsonl", rules.budget)
    if a.command == "status":
        print(f"LEDGER sent={ledger.sent()} remaining={ledger.remaining()} budget={rules.budget}")
        return 0
    if ledger.remaining() <= 0:
        print(f"STOP budget: {ledger.sent()} of {rules.budget} requests are spent")
        return 2
    urls = []
    if a.command == "get":
        if not a.urls_file:
            ap.error("get needs --urls-file")
        urls = [x.strip() for x in Path(a.urls_file).read_text(encoding="utf-8").splitlines() if x.strip() and not x.lstrip().startswith("#")]
    out = root / a.command
    out.mkdir(parents=True, exist_ok=True)
    arm_backstop(ledger, out)
    session = make_session(repo)
    status, result, note = "ok", None, ""
    try:
        result = run_page(root, session, rules) if a.command == "page" else run_get(root, session, rules, urls)
    except Stop as stop:
        status, note = "failed", f"STOP {stop.reason}: {stop.detail}"
        ledger.append({"event": "stop", "reason": stop.reason, "detail": stop.detail, "phase": a.command})
        print(f"STOP {stop.reason}: {stop.detail}")
        print(f"LEDGER sent={ledger.sent()} remaining={ledger.remaining()}")
    finally:
        run_info_write(repo, out, f"VVDS stage 1 `{a.command}`; budget {rules.budget} requests, host {rules.allow_host}; {note or 'ok'}", status, {"ledger_sent": ledger.sent(), "urls": urls})
    if result is None:
        return 2
    if a.command == "page":
        print_digest(result)
    else:
        print(f"LEDGER sent={result['sent']} remaining={result['remaining']}")
        for r in result["rows"]:
            print(f"FILE {r['stored_as']} kind={r['kind']} bytes={r['bytes']} sha256_received={r['sha256_received']} sha256_stored={r['sha256_stored']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
