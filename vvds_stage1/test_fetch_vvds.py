"""Offline tests of ``fetch_vvds.py`` (a local HTTP server on 127.0.0.1; no request leaves this machine).

What is pinned: the host rule, the 6-request ledger (a refused request is never sent: the SERVER counts what arrived), redirects checked hop by hop,
no partial download, HTML is not a file, size limits (declared and counted), an ASCII table is stored gzipped only, minimal request headers, and the
``V2_HTTP_CAP`` backstop (a subprocess that is ended with exit 87).  ``VVDS_TOOL`` points the tests at another copy of the tool (``mutation_check.py``).

Run:  cd vvds_stage1 && PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -q -p no:cacheprovider test_fetch_vvds.py
"""

from __future__ import annotations

import gzip
import importlib.util
import json
import os
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
TOOL = Path(os.environ.get("VVDS_TOOL", HERE / "fetch_vvds.py"))
REPO = Path(os.environ.get("VVDS_REPO", "/home/user/Finding_objects"))

spec = importlib.util.spec_from_file_location("fetch_vvds_under_test", TOOL)
F = importlib.util.module_from_spec(spec)
sys.modules["fetch_vvds_under_test"] = F
spec.loader.exec_module(F)

needs_repo = pytest.mark.skipif(not (REPO / "v2" / "Get_data" / "throttle.py").exists(), reason="a checkout with v2/Get_data/throttle.py is needed")

ASCII_TABLE = b"# col_a col_b\n1 2\n3 4\n" * 50
FITS = b"SIMPLE  =                    T" + b" " * (2880 - 30) + b"\x00\x01\x02" * 100
PAGE = b"""<html><body><h1>Data</h1><a href="/files/a.dat">a</a> <a href="b.fits">b</a> <a href="https://other.example/x">x</a></body></html>"""
LOGIN = b"""<html><body><form method="post" action="/login"><input type="text" name="u"><input type="password" name="p"><div>captcha</div></form></body></html>"""
SCRIPTY = b"""<html><body><script>document.write('<a href=x>x</a>')</script></body></html>"""


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    seen: list = []
    base = ""

    def log_message(self, *a):  # silence
        pass

    def handle(self):
        try:
            super().handle()
        except (ConnectionResetError, BrokenPipeError):  # the client ended the transfer on purpose (a size limit): not an error of the test
            pass

    def _send(self, status, body=b"", ctype="application/octet-stream", extra=None, declared=None):
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body) if declared is None else declared))
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(body)
        self.close_connection = True

    def do_GET(self):
        Handler.seen.append({"path": self.path, "headers": {k.lower(): v for k, v in self.headers.items()}})
        p = self.path.split("?")[0]
        if p == "/page":
            self._send(200, PAGE, "text/html")
        elif p == "/login":
            self._send(200, LOGIN, "text/html")
        elif p == "/scripty":
            self._send(200, SCRIPTY, "text/html")
        elif p == "/a.dat":
            self._send(200, ASCII_TABLE, "text/plain")
        elif p == "/b.fits":
            self._send(200, FITS, "application/fits")
        elif p == "/html_file":
            self._send(200, b"<html><body>Please log in</body></html>", "text/html")
        elif p == "/html_labelled_octet":
            self._send(200, b"<!DOCTYPE html><html><body>error</body></html>", "application/octet-stream")
        elif p == "/redir_same":
            self._send(302, b"", extra={"Location": "/a.dat"})
        elif p == "/redir_other":
            self._send(302, b"", extra={"Location": f"http://localhost:{self.server.server_port}/a.dat"})
        elif p == "/redir_loop":
            self._send(302, b"", extra={"Location": "/redir_loop"})
        elif p == "/big":
            self._send(200, b"x" * 1000, "application/octet-stream")
        elif p == "/declared_big":
            self._send(200, b"x" * 10, "application/octet-stream", declared=10_000_000)
        elif p == "/chunked_big":
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Transfer-Encoding", "chunked")
            self.send_header("Connection", "close")
            self.end_headers()
            for _ in range(20):
                self.wfile.write(b"64\r\n" + b"y" * 100 + b"\r\n")
            self.wfile.write(b"0\r\n\r\n")
            self.close_connection = True
        else:
            self._send(404, b"nope", "text/plain")


@pytest.fixture()
def server():
    Handler.seen = []
    srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    srv.url = f"http://127.0.0.1:{srv.server_port}"
    yield srv
    srv.shutdown()
    srv.server_close()


def local_rules(**kw):
    return F.Rules(allow_host="127.0.0.1", allow_schemes=("http",), allow_ports=None, **kw)


@pytest.fixture()
def session():
    if not (REPO / "v2" / "Get_data" / "throttle.py").exists():
        pytest.skip("no checkout with throttle.py")
    s = F.make_session(REPO)
    import throttle

    throttle.MIN_PAUSE_S = throttle.MAX_PAUSE_S = 0.0
    return s


@pytest.fixture(autouse=True)
def no_leftover_cap():
    """``arm_backstop`` (and ``main``) set V2_HTTP_CAP in this process; a cap that outlives its test would end the pytest process (exit 87) in a later one."""
    for k in ("V2_HTTP_CAP", "V2_HTTP_CAP_FILE"):
        os.environ.pop(k, None)
    yield
    for k in ("V2_HTTP_CAP", "V2_HTTP_CAP_FILE"):
        os.environ.pop(k, None)


def prefill(path: Path, n: int):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        for i in range(n):
            fh.write(json.dumps({"event": "send", "n": i + 1, "url": "earlier", "phase": "earlier"}) + "\n")


# ------------------------------------------------------------------------------------------------------------------------------------ URL rules
@pytest.mark.parametrize(
    "url,reason",
    [
        ("https://cesam.lam.fr.evil.example/x", "host"),
        ("https://evil.example/cesam.lam.fr", "host"),
        ("https://cesam.lam.fr@evil.example/x", "host"),
        ("https://user:pw@cesam.lam.fr/x", "host"),
        ("http://cesam.lam.fr/x", "scheme"),
        ("ftp://cesam.lam.fr/x", "scheme"),
        ("https://cesam.lam.fr:8443/x", "port"),
        ("https://vizier.cds.unistra.fr/x", "host"),
        ("https:///x", "host"),
    ],
)
def test_check_url_refuses(url, reason):
    with pytest.raises(F.Stop) as e:
        F.check_url(url)
    assert e.value.reason == reason


@pytest.mark.parametrize("url", ["https://cesam.lam.fr/vvdspub/vvds_download.php", "https://CESAM.lam.fr/x", "https://cesam.lam.fr:443/x?a=b"])
def test_check_url_accepts(url):
    F.check_url(url)


def test_defaults_are_the_approved_ones():
    assert (F.ALLOWED_HOST, F.BUDGET, F.MAX_BYTES) == ("cesam.lam.fr", 6, 50 * 1024 * 1024)
    assert F.TIMEOUT_S == (75, 120)  # the retry's limits: connect longer than the ~60 s the proxy may hold a connection (the first run used 10 s and saw only a timeout)
    assert F.PAGE_URL.startswith("https://cesam.lam.fr/")
    r = F.Rules()
    assert (r.allow_host, r.allow_schemes, r.budget) == ("cesam.lam.fr", ("https",), 6)


# ------------------------------------------------------------------------------------------------------------------------------------ ledger
def test_ledger_refuses_the_seventh(tmp_path):
    led = F.Ledger(tmp_path / "l.jsonl", 6)
    prefill(led.path, 6)
    before = led.path.read_text()
    assert led.sent() == 6 and led.remaining() == 0
    with pytest.raises(F.Stop) as e:
        led.before_send("GET", "https://cesam.lam.fr/x", "t")
    assert e.value.reason == "budget"
    assert led.path.read_text() == before  # nothing was written for the refused request


def test_ledger_counts_across_instances(tmp_path):
    a, b = F.Ledger(tmp_path / "l.jsonl", 6), F.Ledger(tmp_path / "l.jsonl", 6)
    a.before_send("GET", "u1", "p")
    b.before_send("GET", "u2", "p")
    assert (a.sent(), b.sent(), a.remaining()) == (2, 2, 4)
    a.append({"event": "recv", "n": 1})  # recv / stop lines are not requests
    assert a.sent() == 2


def test_arm_backstop_sets_the_remaining_budget(tmp_path):
    led = F.Ledger(tmp_path / "l.jsonl", 6)
    prefill(led.path, 2)
    assert F.arm_backstop(led, tmp_path / "out") == 4
    assert os.environ["V2_HTTP_CAP"] == "4"
    assert os.environ["V2_HTTP_CAP_FILE"] == str(tmp_path / "out" / "http_cap.jsonl")


# ------------------------------------------------------------------------------------------------------------------------------------ the page
@needs_repo
def test_page_is_one_request_and_digested(server, session, tmp_path):
    res = F.run_page(tmp_path, session, local_rules(), url=server.url + "/page")
    assert len(Handler.seen) == 1 and res["sent"] == 1 and res["remaining"] == 5
    d = res["digest"]
    assert d["n_links"] == 3 and d["n_same_host_links"] == 2
    assert {x["url"] for x in d["links"]} == {server.url + "/files/a.dat", server.url + "/b.fits", "https://other.example/x"}
    assert not d["has_password_input"] and not d["mentions_captcha"] and d["forms"] == []
    assert (tmp_path / "page" / "download_page.html").read_bytes() == PAGE
    rows = (tmp_path / "sha256_manifest.csv").read_text().splitlines()
    assert len(rows) == 2 and rows[1].startswith("page,download_page.html,")
    led = [json.loads(x) for x in (tmp_path / "request_ledger.jsonl").read_text().splitlines()]
    assert [r["event"] for r in led] == ["send", "recv"]


@needs_repo
def test_page_digest_flags_login_and_scripts(server, session, tmp_path):
    res = F.run_page(tmp_path, session, local_rules(), url=server.url + "/login")
    d = res["digest"]
    assert d["has_password_input"] and d["mentions_captcha"] and d["mentions_login"]
    assert d["forms"] == [{"action": "/login", "method": "post"}]
    res2 = F.run_page(tmp_path / "second", session, local_rules(), url=server.url + "/scripty")
    assert res2["digest"]["n_links"] == 0 and res2["digest"]["n_scripts"] == 1  # a link made by script is not an href


# ------------------------------------------------------------------------------------------------------------------------------------ redirects
@needs_repo
def test_redirect_on_the_same_host_costs_two_requests(server, session, tmp_path):
    res = F.run_get(tmp_path, session, local_rules(), [server.url + "/redir_same"])
    assert [h["path"] for h in Handler.seen] == ["/redir_same", "/a.dat"] and res["sent"] == 2 and res["remaining"] == 4


@needs_repo
def test_redirect_to_another_host_is_not_sent(server, session, tmp_path):
    with pytest.raises(F.Stop) as e:
        F.run_get(tmp_path, session, local_rules(), [server.url + "/redir_other"])
    assert e.value.reason == "host"
    assert [h["path"] for h in Handler.seen] == ["/redir_other"]  # the second host never saw a request
    assert F.Ledger(tmp_path / "request_ledger.jsonl").sent() == 1


@needs_repo
def test_redirect_loop_stops_within_hops(server, session, tmp_path):
    with pytest.raises(F.Stop) as e:
        F.run_get(tmp_path, session, local_rules(max_hops=2), [server.url + "/redir_loop"])
    assert e.value.reason == "redirect_loop" and len(Handler.seen) == 3


# ------------------------------------------------------------------------------------------------------------------------------------ files
@needs_repo
def test_html_is_not_a_file(server, session, tmp_path):
    for path in ("/html_file", "/html_labelled_octet"):
        with pytest.raises(F.Stop) as e:
            F.run_get(tmp_path / path.strip("/"), session, local_rules(), [server.url + path])
        assert e.value.reason == "html_not_file"
        assert not list((tmp_path / path.strip("/")).glob("get/data/*"))  # nothing stored


@needs_repo
def test_http_error_stops_and_the_request_is_spent(server, session, tmp_path):
    with pytest.raises(F.Stop) as e:
        F.run_get(tmp_path, session, local_rules(), [server.url + "/missing"])
    assert e.value.reason == "http_status" and e.value.detail == "404"
    assert F.Ledger(tmp_path / "request_ledger.jsonl").sent() == 1


@needs_repo
def test_declared_size_over_the_limit_stops(server, session, tmp_path):
    with pytest.raises(F.Stop) as e:
        F.run_get(tmp_path, session, local_rules(max_bytes=100), [server.url + "/big"])
    assert e.value.reason == "too_large"
    assert not list(tmp_path.glob("get/data/*"))


@needs_repo
def test_declared_size_is_checked_before_the_body(server, session, tmp_path):
    with pytest.raises(F.Stop) as e:  # the server declares 10 MB and sends 10 bytes: only the header check says too_large
        F.run_get(tmp_path, session, local_rules(max_bytes=1_000_000), [server.url + "/declared_big"])
    assert e.value.reason == "too_large"


@needs_repo
def test_undeclared_size_is_cut_at_the_limit(server, session, tmp_path):
    with pytest.raises(F.Stop) as e:  # chunked: no Content-Length, 2000 bytes against a limit of 500
        F.run_get(tmp_path, session, local_rules(max_bytes=500), [server.url + "/chunked_big"])
    assert e.value.reason == "too_large"
    assert not list(tmp_path.glob("get/data/*"))


@needs_repo
def test_ascii_table_is_stored_gzipped_only(server, session, tmp_path):
    res = F.run_get(tmp_path, session, local_rules(), [server.url + "/a.dat"])
    row = res["rows"][0]
    stored = tmp_path / "get" / "data"
    names = sorted(p.name for p in stored.iterdir())
    assert names == ["f01_a.dat.gz"]  # no plain-text copy anywhere
    assert not any(ASCII_TABLE[:20] in p.read_bytes() for p in tmp_path.rglob("*") if p.is_file() and p.suffix != ".gz")
    assert gzip.decompress((stored / names[0]).read_bytes()) == ASCII_TABLE
    assert row["kind"] == "ascii" and row["sha256_received"] == F.sha256_bytes(ASCII_TABLE)
    assert row["sha256_stored"] == F.sha256_bytes((stored / names[0]).read_bytes()) != row["sha256_received"]
    assert F.gzip_deterministic(ASCII_TABLE) == F.gzip_deterministic(ASCII_TABLE)  # same bytes, same SHA-256, run after run


@needs_repo
def test_fits_is_stored_as_received(server, session, tmp_path):
    res = F.run_get(tmp_path, session, local_rules(), [server.url + "/b.fits"])
    row = res["rows"][0]
    assert row["kind"] == "fits" and row["sha256_received"] == row["sha256_stored"]
    assert (tmp_path / "get" / "data" / "f01_b.fits").read_bytes() == FITS


@needs_repo
def test_no_partial_download(server, session, tmp_path):
    prefill(tmp_path / "request_ledger.jsonl", 4)
    with pytest.raises(F.Stop) as e:
        F.run_get(tmp_path, session, local_rules(), [server.url + "/a.dat", server.url + "/b.fits", server.url + "/a.dat?x=1"])
    assert e.value.reason == "budget" and Handler.seen == []  # three files, two requests left: not one is requested
    assert not (tmp_path / "get").exists() and not (tmp_path / "sha256_manifest.csv").exists()


@needs_repo
def test_the_whole_budget_can_be_used_and_the_next_request_is_not_sent(server, session, tmp_path):
    prefill(tmp_path / "request_ledger.jsonl", 4)
    res = F.run_get(tmp_path, session, local_rules(), [server.url + "/a.dat", server.url + "/b.fits"])
    assert res["sent"] == 6 and res["remaining"] == 0 and len(Handler.seen) == 2
    with pytest.raises(F.Stop) as e:
        F.run_get(tmp_path, session, local_rules(), [server.url + "/a.dat"])
    assert e.value.reason == "budget" and len(Handler.seen) == 2  # the seventh never reached the server


@needs_repo
def test_plan_rules(server, session, tmp_path):
    for urls in ([], [server.url + "/a.dat", server.url + "/a.dat"]):
        with pytest.raises(F.Stop) as e:
            F.run_get(tmp_path, session, local_rules(), urls)
        assert e.value.reason == "plan"
    with pytest.raises(F.Stop) as e:  # a foreign host in the plan: nothing is requested, also not the files before it
        F.run_get(tmp_path, session, local_rules(), [server.url + "/a.dat", "http://localhost:1/x"])
    assert e.value.reason == "host" and Handler.seen == []
    with pytest.raises(F.Stop) as e:
        F.run_get(tmp_path, session, local_rules(), ["http://user@127.0.0.1:1/x"])
    assert e.value.reason == "host"


# ------------------------------------------------------------------------------------------------------------------------------------ what is sent
@needs_repo
def test_only_default_headers_are_sent(server, session, tmp_path):
    F.run_page(tmp_path, session, local_rules(), url=server.url + "/page")
    h = Handler.seen[0]["headers"]
    assert h["user-agent"].startswith("python-requests/")
    assert set(h) <= {"host", "user-agent", "accept-encoding", "accept", "connection"}  # no From / Referer / Cookie / X-* / Authorization


# ------------------------------------------------------------------------------------------------------------------------------------ backstop
@needs_repo
def test_throttle_cap_ends_the_process_before_the_next_request(server, tmp_path):
    code = f"""
import sys, pathlib
sys.path.insert(0, {str(TOOL.parent)!r})
import importlib.util
spec = importlib.util.spec_from_file_location("t", {str(TOOL)!r}); F = importlib.util.module_from_spec(spec); sys.modules["t"] = F; spec.loader.exec_module(F)
s = F.make_session(pathlib.Path({str(REPO)!r}))
import throttle; throttle.MIN_PAUSE_S = throttle.MAX_PAUSE_S = 0.0
rules = F.Rules(allow_host="127.0.0.1", allow_schemes=("http",), allow_ports=None, budget=99)
led = F.Ledger(pathlib.Path({str(tmp_path / "l.jsonl")!r}), 99)   # a ledger that would allow all five: only the cap stops the third
for i in range(5):
    F.fetch(s, led, {server.url + "/a.dat"!r} + "?i=" + str(i), "t", rules, expect_file=True)
print("NOT REACHED")
"""
    env = {**os.environ, "V2_HTTP_CAP": "2", "V2_HTTP_CAP_FILE": str(tmp_path / "cap.jsonl")}
    r = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, env=env, timeout=120)
    assert r.returncode == 87, (r.returncode, r.stdout, r.stderr[-500:])
    assert "NOT REACHED" not in r.stdout and "[http-cap]" in r.stderr
    assert len(Handler.seen) == 2  # the third request was never put on the wire
    summary = json.loads((tmp_path / "cap.jsonl").read_text().splitlines()[-1])
    assert summary["cap"] == 2 and summary["sent"] == 2 and summary["stopped"] is True


# ------------------------------------------------------------------------------------------------------------------------------------ command line
@needs_repo
def test_cli_refuses_a_local_url_and_a_spent_budget(server, tmp_path, capsys):
    urls = tmp_path / "urls.txt"
    urls.write_text(f"# a comment\n{server.url}/a.dat\n")
    assert F.main(["get", "--root", str(tmp_path), "--repo", str(REPO), "--urls-file", str(urls)]) == 2  # the CLI has the real host rule: http://127.0.0.1 is not it
    assert "STOP scheme" in capsys.readouterr().out and Handler.seen == []
    assert F.Ledger(tmp_path / "request_ledger.jsonl").sent() == 0
    prefill(tmp_path / "request_ledger.jsonl", 6)
    assert F.main(["page", "--root", str(tmp_path), "--repo", str(REPO)]) == 2
    assert "STOP budget" in capsys.readouterr().out and Handler.seen == []
    assert F.main(["status", "--root", str(tmp_path)]) == 0
    assert "sent=6 remaining=0" in capsys.readouterr().out
    assert not (tmp_path / "page").exists()  # a spent budget does not even create a run folder
