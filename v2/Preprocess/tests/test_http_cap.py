"""``V2_HTTP_CAP`` (Get_data/throttle.py): a hard upper bound on the requests one process sends, checked BEFORE a request goes out.

What these tests pin down, with a real HTTP server on 127.0.0.1 and child processes (the cap ends the process, so it can only be tested from outside):
the server sees exactly ``cap`` requests and not one more, whatever path the request took (``requests``, a redirect hop, a VizieR mirror retry, urllib / ``http.client``,
a refused connection); a request that passes through two layers is counted once; with no cap nothing changes; a malformed cap is an error; the log lines and the summary agree.
"""

from __future__ import annotations

import http.server
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

V2 = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(V2 / "Get_data"))
import throttle  # noqa: E402

GET = str(V2 / "Get_data")


class _Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.server.hits.append(self.path)
        if self.path.startswith("/redir"):
            self.send_response(302)
            self.send_header("Location", "/ok")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        body, code = (b"no", 503) if self.path.startswith("/fail") else (b"ok", 200)
        self.send_response(code)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


@pytest.fixture()
def server():
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    srv.hits = []
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield srv
    srv.shutdown()
    srv.server_close()


PRELUDE = f"""
import sys
sys.path.insert(0, {GET!r})
import throttle
throttle.MIN_PAUSE_S = throttle.MAX_PAUSE_S = 0.0
throttle.install()
import http.client, urllib.request, requests
PORT = int(sys.argv[1]); DEAD = int(sys.argv[2])
BASE = f"http://127.0.0.1:{{PORT}}"
def quiet(fn, *a):
    try:
        return fn(*a)
    except Exception as exc:
        print("caught", type(exc).__name__)
"""


def _closed_port() -> int:
    import socket

    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def run_child(tmp_path, server, code, cap=None, log=False, extra_env=None):
    """Run ``code`` in a child that installed the throttle; (completed process, summary lines of V2_HTTP_CAP_FILE)."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("V2_") and "proxy" not in k.lower()}
    env.update(NO_PROXY="127.0.0.1,localhost", V2_CACHE="0", V2_CACHE_DIR=str(tmp_path / "cache"))
    summary = tmp_path / "cap.jsonl"
    summary.unlink(missing_ok=True)  # one child, one record
    if cap is not None:
        env["V2_HTTP_CAP"] = str(cap)
        env["V2_HTTP_CAP_FILE"] = str(summary)
    if log:
        env["V2_HTTP_LOG"] = "1"
    env.update(extra_env or {})
    r = subprocess.run([sys.executable, "-c", PRELUDE + code, str(server.server_address[1]), str(_closed_port())], env=env, capture_output=True, text=True, timeout=120)
    lines = [json.loads(x) for x in summary.read_text().splitlines()] if summary.exists() else []
    return r, lines


# --- the setting ------------------------------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("raw,expected", [(None, None), ("", None), ("  ", None), ("1", 1), ("105", 105), (" 158 ", 158), ("1400", 1400)])
def test_the_cap_is_a_whole_number_or_not_set(monkeypatch, raw, expected):
    if raw is None:
        monkeypatch.delenv("V2_HTTP_CAP", raising=False)
    else:
        monkeypatch.setenv("V2_HTTP_CAP", raw)
    assert throttle.request_cap() == expected


@pytest.mark.parametrize("raw", ["0", "-5", "1.5", "abc", "1e3", "07", "10 0", "0x10", "None", "off"])
def test_a_malformed_cap_is_an_error_not_no_cap(monkeypatch, raw):
    monkeypatch.setenv("V2_HTTP_CAP", raw)
    with pytest.raises(ValueError, match="V2_HTTP_CAP"):
        throttle.request_cap()


def test_install_refuses_a_malformed_cap_before_any_request(tmp_path, server):
    r, _ = run_child(tmp_path, server, "print('installed')", extra_env={"V2_HTTP_CAP": "ten"})
    assert r.returncode != 0 and "V2_HTTP_CAP" in r.stderr and "installed" not in r.stdout and server.hits == []


# --- the count, in process --------------------------------------------------------------------------------------------------------------------------------------
@pytest.fixture()
def fresh_state(monkeypatch):
    monkeypatch.setitem(throttle._cap_state, "sent", 0)
    monkeypatch.setitem(throttle._cap_state, "stopped", False)
    monkeypatch.setitem(throttle._cap_state, "by_host", {})


class _Stopped(Exception):
    pass


def test_without_a_cap_nothing_is_counted(monkeypatch, fresh_state):
    monkeypatch.delenv("V2_HTTP_CAP", raising=False)
    for _ in range(50):
        throttle._count("http://a.example/x")
    assert throttle.request_count() == 0 and throttle._cap_state["by_host"] == {} and not throttle._cap_state["stopped"]


def test_the_cap_th_request_passes_and_the_next_stops(monkeypatch, fresh_state):
    monkeypatch.setenv("V2_HTTP_CAP", "3")
    stops = []
    monkeypatch.setattr(throttle, "_cap_stop", lambda cap: stops.append(cap))
    for i in range(3):
        throttle._count("https://a.example/q?x=1")
    assert throttle.request_count() == 3 and stops == [] and throttle._cap_state["by_host"] == {"a.example": 3}
    throttle._count("b.example:8080/path")
    assert stops == [3] and throttle.request_count() == 3 and throttle._cap_state["stopped"]  # not counted: it did not go out
    assert throttle._cap_state["by_host"] == {"a.example": 3}


@pytest.mark.parametrize("thing,host", [("https://vizier.cds.unistra.fr/viz-bin/votable?x=1", "vizier.cds.unistra.fr"), ("gea.esac.esa.int", "gea.esac.esa.int"), ("127.0.0.1:8080", "127.0.0.1"),
                                        (None, "?"), ("", "?"), ("http://[::1]:80/x", "::1")])
def test_the_host_of_a_request(thing, host):
    assert throttle._host_of(thing) == host


class _SlowDict(dict):
    """Every read yields the processor after reading: the value a thread sees can be stale by the time it acts on it -- unless the caller holds the lock."""

    def __getitem__(self, key):
        value = super().__getitem__(key)
        time.sleep(0.0002)
        return value


def test_threads_cannot_get_past_the_cap(monkeypatch, fresh_state):
    monkeypatch.setenv("V2_HTTP_CAP", "50")
    monkeypatch.setattr(throttle, "_cap_state", _SlowDict(sent=0, by_host={}, stopped=False))
    passed, stopped = [], []
    lock = threading.Lock()

    def stop(cap):
        with lock:
            stopped.append(cap)
        raise _Stopped

    monkeypatch.setattr(throttle, "_cap_stop", stop)

    def work():
        for _ in range(40):
            try:
                throttle._count("http://h.example/")
                with lock:
                    passed.append(1)
            except _Stopped:
                pass

    ts = [threading.Thread(target=work) for _ in range(8)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert len(passed) == 50 and len(stopped) == 8 * 40 - 50 and throttle.request_count() == 50
    assert dict.__getitem__(throttle._cap_state, "by_host") == {"h.example": 50}


def test_the_summary_line(monkeypatch, tmp_path, fresh_state):
    f = tmp_path / "s.jsonl"
    monkeypatch.setenv("V2_HTTP_CAP", "9")
    monkeypatch.setenv("V2_HTTP_CAP_FILE", str(f))
    monkeypatch.setattr(throttle, "_cap_stop", lambda cap: None)
    throttle._count("http://a.example/")
    throttle._count("http://b.example/")
    throttle._count("http://a.example/")
    throttle._cap_write_summary()
    throttle._cap_write_summary()  # one line per call: a process that writes twice shows twice
    rows = [json.loads(x) for x in f.read_text().splitlines()]
    assert len(rows) == 2 and rows[0] == dict(pid=os.getpid(), cap=9, sent=3, stopped=False, by_host={"a.example": 2, "b.example": 1})
    monkeypatch.delenv("V2_HTTP_CAP")
    f.unlink()
    throttle._cap_write_summary()  # no cap: no record
    assert not f.exists()


def test_an_unwritable_summary_never_breaks_the_run(monkeypatch, tmp_path, fresh_state):
    monkeypatch.setenv("V2_HTTP_CAP", "3")
    monkeypatch.setenv("V2_HTTP_CAP_FILE", str(tmp_path / "no_such_dir" / "s.jsonl"))
    throttle._cap_write_summary()


# --- the wire: a server counts what the process really sent ----------------------------------------------------------------------------------------------------------
def test_without_a_cap_the_requests_go_out_as_before(tmp_path, server):
    code = "\n".join(["for _ in range(5): requests.get(BASE + '/ok', timeout=10)", "urllib.request.urlopen(BASE + '/ok', timeout=10).read()", "print('done')"])
    r, lines = run_child(tmp_path, server, code)
    assert r.returncode == 0 and "done" in r.stdout and len(server.hits) == 6 and lines == []


def test_requests_urllib_and_http_client_are_each_counted_once(tmp_path, server):
    code = "\n".join([
        "requests.get(BASE + '/ok', timeout=10)",
        "urllib.request.urlopen(BASE + '/ok', timeout=10).read()",
        "c = http.client.HTTPConnection('127.0.0.1', PORT, timeout=10); c.request('GET', '/ok'); c.getresponse().read(); c.close()",
        "print('three sent')",
    ])
    r, lines = run_child(tmp_path, server, code, cap=3)  # a request counted twice (requests + http.client under it) would stop the second one
    assert r.returncode == 0 and "three sent" in r.stdout and len(server.hits) == 3
    assert lines == [dict(pid=lines[0]["pid"], cap=3, sent=3, stopped=False, by_host={"127.0.0.1": 3})]


def test_the_request_after_the_cap_is_never_sent(tmp_path, server):
    code = "\n".join(["for i in range(10):", "    requests.get(BASE + '/ok', timeout=10)", "    print('sent', i + 1, flush=True)"])
    r, lines = run_child(tmp_path, server, code, cap=4)
    assert r.returncode == throttle.CAP_EXIT_CODE == 87 and len(server.hits) == 4
    assert r.stdout.split() == ["sent", "1", "sent", "2", "sent", "3", "sent", "4"] and "[http-cap] 4 requests sent" in r.stderr
    assert lines == [dict(pid=lines[0]["pid"], cap=4, sent=4, stopped=True, by_host={"127.0.0.1": 4})]


def test_a_field_that_needs_exactly_the_cap_completes(tmp_path, server):
    r, lines = run_child(tmp_path, server, "for _ in range(4): requests.get(BASE + '/ok', timeout=10)", cap=4)
    assert r.returncode == 0 and len(server.hits) == 4 and lines[0]["sent"] == 4 and lines[0]["stopped"] is False


def test_the_cap_holds_between_the_hops_of_a_redirect(tmp_path, server):
    r, lines = run_child(tmp_path, server, "requests.get(BASE + '/redir', timeout=10)", cap=1)
    assert r.returncode == 87 and server.hits == ["/redir"]  # the first hop went out, the hop it points to did not
    r, lines = run_child(tmp_path, server, "print(requests.get(BASE + '/redir', timeout=10).status_code)", cap=2)
    assert r.returncode == 0 and r.stdout.split() == ["200"] and server.hits == ["/redir", "/redir", "/ok"] and lines[0]["sent"] == 2


def test_a_refused_connection_is_an_attempt(tmp_path, server):
    code = "\n".join(["for _ in range(5):", "    quiet(lambda: requests.get(f'http://127.0.0.1:{DEAD}/x', timeout=5))"])
    r, lines = run_child(tmp_path, server, code, cap=2)
    assert r.returncode == 87 and r.stdout.count("caught ConnectionError") == 2 and lines[0]["sent"] == 2 and lines[0]["stopped"] and server.hits == []


def test_every_vizier_mirror_attempt_is_counted_and_the_cap_stops_between_attempts(tmp_path, server):
    # a request to a "VizieR" host answered 503 is asked again at the next mirror: two attempts, two requests (the stand-in mirrors are this server under two names)
    mirrors = "throttle.VIZIER_HOSTS = ('127.0.0.1', 'localhost')\n"
    code = mirrors + "r = requests.get(BASE + '/fail', timeout=10)\nprint('status', r.status_code)"
    r, lines = run_child(tmp_path, server, code, cap=10)
    assert r.returncode == 0 and "status 503" in r.stdout and len(server.hits) == 2 and lines[0]["sent"] == 2
    server.hits.clear()
    r, lines = run_child(tmp_path, server, code, cap=1)
    assert r.returncode == 87 and len(server.hits) == 1 and lines[0]["sent"] == 1 and "status" not in r.stdout


def test_the_summary_and_the_http_log_count_the_same_requests(tmp_path, server):
    code = "\n".join([
        "requests.get(BASE + '/ok', timeout=10)",
        "requests.get(BASE + '/ok', timeout=10)",
        "urllib.request.urlopen(BASE + '/ok', timeout=10).read()",
        "c = http.client.HTTPConnection('127.0.0.1', PORT, timeout=10); c.request('GET', '/ok'); c.getresponse().read(); c.close()",
    ])
    r, lines = run_child(tmp_path, server, code, cap=50, log=True)
    n_log = sum(1 for x in r.stdout.splitlines() if x.startswith("[http] "))
    assert r.returncode == 0 and n_log == lines[0]["sent"] == len(server.hits) == 4
    # a redirect hop is a request on the wire but not a line of the log (one line per Session.request): the cap counts the hop, so it is the larger number
    server.hits.clear()
    r, lines = run_child(tmp_path, server, "requests.get(BASE + '/redir', timeout=10)", cap=50, log=True)
    assert sum(1 for x in r.stdout.splitlines() if x.startswith("[http] ")) == 1 and lines[0]["sent"] == len(server.hits) == 2


def test_a_request_that_passes_through_both_layers_is_counted_once(monkeypatch):
    """urllib3 1.x calls ``http.client.HTTPConnection.request`` under ``Session.send`` (urllib3 2.x does not): the request must still be one."""
    import types

    calls = []
    monkeypatch.setattr(throttle, "_count", lambda x: calls.append(x))
    monkeypatch.setattr(throttle, "MIN_PAUSE_S", 0.0)
    monkeypatch.setattr(throttle, "MAX_PAUSE_S", 0.0)

    class Conn:
        host = "h.example"

        def request(self, method, url, *a, **k):
            pass

    logged = throttle._logged_client(Conn.request)

    def session_send(self, prepared, *a, **k):
        logged(Conn(), "GET", "/x")  # what urllib3 1.x does under Session.send

    counted = throttle._counted_send(session_send)

    def session_request(self, method, url):
        return counted(self, types.SimpleNamespace(url=url))

    throttle._paced(session_request, via_requests=True)(None, "GET", "http://h.example/x")
    assert calls == ["http://h.example/x"]  # once, at Session.send; the http.client layer under it stays silent
    # a client that does not use requests (astroquery's Gaia TAP client): counted at the http.client layer, once
    calls.clear()
    throttle._paced(logged)(Conn(), "POST", "/tap-server/tap/sync")
    assert calls == ["h.example"]
