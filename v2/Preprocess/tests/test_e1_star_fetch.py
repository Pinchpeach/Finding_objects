"""Tests of ``benchmark/lowlat_qso/e1_star_spectra/fetch_spectra.py`` (PREREG_E1_STAR_SPECTRA section 3, 5th edition): the three requests, the cap, the branches after a failure.

Nothing here reaches an SDSS host.  The plan is tested with made-up answers (a fake transport), the real transport (``urllib``) only against servers on the loopback interface
that the tests start themselves, and an autouse guard makes ``socket.connect`` refuse every address that is not loopback, so that even a mistake in a test cannot send a request.
"""

from __future__ import annotations

import itertools
import json
import socket
import sys
import threading
import time
import urllib.parse
import urllib.error
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

V2 = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(V2 / "benchmark" / "lowlat_qso" / "e1_star_spectra"))
import fetch_spectra as F  # noqa: E402

FITS = b"SIMPLE  =                    T / a made-up file" + b" " * 60
CSV = b"#Table1\nspecObjID,ra,dec,class,zWarning\n8068228804890613760,358.91569,-10.531536,STAR,0\n"
TARGETS = [
    {"id": "SKY000187", "specobjid": "8068228804890613760", "ra": 358.91569, "dec": -10.531536, "plate": 7166, "mjd": 56602, "fiber": 109},
    {"id": "SKY002168", "specobjid": "10289703287340161024", "ra": 317.87106, "dec": -1.6270134, "plate": 9139, "mjd": 58038, "fiber": 378},
]
COUNTED_KINDS = ("ok", "not_found", "server_error", "timeout", "connection", "bad_body", "http_other")


@pytest.fixture(autouse=True)
def only_loopback(monkeypatch):
    """The safety net: no test of this file can connect anywhere but to the loopback interface."""
    real = socket.socket.connect

    def guarded(self, address, *a, **k):
        host = address[0] if isinstance(address, tuple) else address
        if host not in ("127.0.0.1", "::1"):
            raise AssertionError(f"a test tried to connect to {address!r}")
        return real(self, address, *a, **k)

    monkeypatch.setattr(socket.socket, "connect", guarded)


# ------------------------------------------------------------------------------------------------------------------------------ made-up answers
def answer(kind, url="") -> F.Result:
    if kind == "ok":
        return F.Result("ok", 200, CSV if "SqlSearch" in url or "/sql" in url else FITS, 0)
    status = {"not_found": 404, "server_error": 503, "http_other": 403}.get(kind)
    return F.Result(kind, status, None, 0, kind)


class Fake:
    """A transport that gives the next made-up answer and remembers every call."""

    def __init__(self, *outcomes):
        self.outcomes, self.calls = list(outcomes), []

    def __call__(self, url, timeout):
        self.calls.append(url)
        o = self.outcomes[len(self.calls) - 1]
        return o if isinstance(o, F.Result) else answer(o, url)


def plan_of(res):
    return [(e["what"], e["path"]) for e in res["ledger"]]


F0, F1, SQL = "file0", "file1", "sql"


# ------------------------------------------------------------------------------------------------------------------------------ targets, urls, sql
def test_the_plate_mjd_fiber_of_the_two_objects_come_from_the_bits_of_specobjid():
    assert F.decode_specobjid(8068228804890613760) == {"plate": 7166, "fiber": 109, "mjd": 56602, "run2d_code": 1302}
    assert F.decode_specobjid(10289703287340161024) == {"plate": 9139, "fiber": 378, "mjd": 58038, "run2d_code": 1302}  # above 2**63: python ints
    got = F.load_targets(V2 / "benchmark" / "sdss_sky" / "truth.csv")
    assert [(t["id"], t["plate"], t["mjd"], t["fiber"]) for t in got] == [(t["id"], t["plate"], t["mjd"], t["fiber"]) for t in TARGETS] and got[1]["specobjid"] == TARGETS[1]["specobjid"]


def test_a_truth_row_that_disagrees_with_the_bits_or_with_run2d_1302_is_refused(tmp_path):
    import pandas as pd

    t = pd.read_csv(V2 / "benchmark" / "sdss_sky" / "truth.csv", dtype={"specobjid": str, "bestobjid": str})
    t.loc[t.benchmark_id == "SKY000187", "plate"] = 7167
    t.to_csv(tmp_path / "t.csv", index=False)
    with pytest.raises(SystemExit, match="SKY000187"):
        F.load_targets(tmp_path / "t.csv")
    t = pd.read_csv(V2 / "benchmark" / "sdss_sky" / "truth.csv", dtype={"specobjid": str, "bestobjid": str})
    t.loc[t.benchmark_id == "SKY002168", "specobjid"] = str(int(TARGETS[1]["specobjid"]) + (1 << 10))  # run2d code 1303
    t.to_csv(tmp_path / "t2.csv", index=False)
    with pytest.raises(SystemExit, match="SKY002168"):
        F.load_targets(tmp_path / "t2.csv")


def test_the_file_urls_are_the_dr17_rule_of_the_app_and_the_dr18_fallback_of_the_lock_document():
    assert F.file_url(TARGETS[0], "dr17") == "https://data.sdss.org/sas/dr17/sdss/spectro/redux/v5_13_2/spectra/lite/7166/spec-7166-56602-0109.fits"
    assert F.file_url(TARGETS[1], "dr17") == "https://data.sdss.org/sas/dr17/sdss/spectro/redux/v5_13_2/spectra/lite/9139/spec-9139-58038-0378.fits"
    assert F.file_url(TARGETS[0], "dr18") == "https://data.sdss.org/sas/dr18/spectro/sdss/redux/v5_13_2/spectra/lite/7166/spec-7166-56602-0109.fits"
    assert F.file_url(TARGETS[1], "dr18") == "https://data.sdss.org/sas/dr18/spectro/sdss/redux/v5_13_2/spectra/lite/9139/spec-9139-58038-0378.fits"
    assert F.file_name(TARGETS[0]) == "spec-7166-56602-0109.fits"


EXPECTED_SQL = ("SELECT * FROM SpecObjAll WHERE (ra BETWEEN 358.9151249 AND 358.9162551 AND dec BETWEEN -10.5320916 AND -10.5309804) OR "
                "(ra BETWEEN 317.8705042 AND 317.8716158 AND dec BETWEEN -1.6275690 AND -1.6264578)")


def test_the_sql_is_one_select_star_over_two_boxes_of_two_arcsec_without_a_column_name():
    sql = F.sql_text(TARGETS)
    assert sql == EXPECTED_SQL
    assert sql.startswith("SELECT * FROM SpecObjAll WHERE (") and sql.count(" OR ") == 1 and sql.count("BETWEEN") == 4 and "specObjID" not in sql  # no column chosen by name
    for t, ra_half in zip(TARGETS, (0.000565, 0.000556)):  # the numbers of section 3: dec +-0.0005556, ra +-2"/cos(dec)
        import re

        box = [float(x) for x in re.findall(r"-?\d+\.\d+", sql.split(" OR ")[TARGETS.index(t)])]
        assert box[1] - box[0] == pytest.approx(2 * ra_half, abs=2e-6) and (box[0] + box[1]) / 2 == pytest.approx(t["ra"], abs=1e-7)
        assert box[3] - box[2] == pytest.approx(2 * 0.0005556, abs=1e-7) and (box[2] + box[3]) / 2 == pytest.approx(t["dec"], abs=1e-7)


def test_the_sql_url_is_the_dr18_skyserver_endpoint_of_the_truth_builder_with_csv():
    u = urllib.parse.urlsplit(F.sql_url(TARGETS))
    q = urllib.parse.parse_qs(u.query)
    assert (u.scheme, u.netloc, u.path) == ("https", "skyserver.sdss.org", "/dr18/SkyServerWS/SearchTools/SqlSearch")
    assert q == {"cmd": [EXPECTED_SQL], "format": ["csv"]}
    assert F.SQL_ENDPOINT == "https://skyserver.sdss.org/dr18/SkyServerWS/SearchTools/SqlSearch"
    src = (V2 / "benchmark" / "build_sdss_sky_truth.py").read_text()
    assert f'SKY_URL = "{F.SQL_ENDPOINT}"' in src  # the endpoint that made the truth table


def test_every_url_the_tool_can_ask_for_is_on_an_sdss_host_and_none_on_a_vizier_or_cds_host():
    d = F.describe(TARGETS)
    urls = [d["request_1"], d["request_2"], d["request_3_url"], *d["fallback_404"]]
    hosts = {urllib.parse.urlsplit(u).hostname for u in urls}
    assert hosts == {"data.sdss.org", "skyserver.sdss.org"} and all(F.host_allowed(h) for h in hosts) and d["hosts"] == sorted(hosts)
    assert d["cap"] == 3 and d["request_3_sql"] == EXPECTED_SQL
    assert not any("vizier" in u or "cds" in u or "u-strasbg" in u for u in urls)
    assert F.host_allowed("sdss.org") and F.host_allowed("a.b.sdss.org") and not F.host_allowed("evil-sdss.org") and not F.host_allowed("sdss.org.evil.com") and not F.host_allowed(None)


# ------------------------------------------------------------------------------------------------------------------------------ what an answer is
def test_a_fits_file_and_a_csv_table_are_ok_and_anything_else_with_status_200_is_a_bad_body():
    ok = F.judge(F.Result("ok", 200, FITS), want="file")
    assert ok.kind == "ok"
    html = F.judge(F.Result("ok", 200, b"<html><body>Not found</body></html>"), want="file")
    assert html.kind == "bad_body" and "not a FITS" in html.detail and html.body is None
    assert F.judge(F.Result("ok", 200, CSV), want="sql").kind == "ok"
    assert F.judge(F.Result("ok", 200, CSV.replace(b"#Table1\n", b"")), want="sql").kind == "ok"  # with or without the comment line
    for body in (b"<html>error</html>", b"ERROR: Invalid object name 'SpecObjAll'.\n", b"ra,dec\n1,2\n", b"", b"#Table1\n", b"<!DOCTYPE html>\n<title>x</title>"):
        assert F.judge(F.Result("ok", 200, body), want="sql").kind == "bad_body", body
    assert F.judge(F.Result("not_found", 404), want="file").kind == "not_found"  # a failure stays what it was


def test_exceptions_are_sorted_into_the_failure_kinds_and_only_a_refused_connect_is_the_proxy():
    mk = lambda code: urllib.error.HTTPError("u", code, "reason", {}, None)  # noqa: E731
    assert F.classify_exception(mk(404))[:2] == ("not_found", 404)
    assert [F.classify_exception(mk(c))[0] for c in (500, 502, 503, 599)] == ["server_error"] * 4
    assert [F.classify_exception(mk(c))[0] for c in (301, 400, 401, 403, 429)] == ["http_other"] * 5
    assert F.classify_exception(urllib.error.URLError(socket.timeout("timed out")))[0] == "timeout"
    assert F.classify_exception(TimeoutError("read timed out"))[0] == "timeout"
    assert F.classify_exception(urllib.error.URLError(OSError("Tunnel connection failed: 403 Forbidden")))[0] == "proxy_refused"
    assert F.classify_exception(OSError("Tunnel connection failed: 407 Proxy Authentication Required"))[0] == "proxy_refused"
    assert F.classify_exception(urllib.error.URLError(ConnectionResetError("reset")))[0] == "connection"
    assert F.classify_exception(urllib.error.URLError(socket.gaierror("no name")))[0] == "connection"


# ------------------------------------------------------------------------------------------------------------------------------ the plan
@pytest.mark.parametrize("outcomes,expected,state", [
    (("ok", "ok", "ok"), [(F0, "dr17"), (F1, "dr17"), (SQL, "dr18")], "done"),
    (("ok", "ok", "not_found"), [(F0, "dr17"), (F1, "dr17"), (SQL, "dr18")], "done"),                 # a failed SQL is not asked again
    (("ok", "ok", "bad_body"), [(F0, "dr17"), (F1, "dr17"), (SQL, "dr18")], "done"),
    (("not_found", "ok", "ok"), [(F0, "dr17"), (F0, "dr18"), (F1, "dr18")], "done"),                  # 404: DR18; the third request uses the path that worked; no SQL
    (("timeout", "ok", "ok"), [(F0, "dr17"), (F0, "dr17"), (F1, "dr17")], "done"),                    # timeout: the same path
    (("server_error", "ok", "ok"), [(F0, "dr17"), (F0, "dr17"), (F1, "dr17")], "done"),               # 5xx: the same path
    (("connection", "ok", "ok"), [(F0, "dr17"), (F0, "dr17"), (F1, "dr17")], "done"),                 # the kinds the lock document does not name: the same path
    (("bad_body", "ok", "ok"), [(F0, "dr17"), (F0, "dr17"), (F1, "dr17")], "done"),
    (("http_other", "ok", "ok"), [(F0, "dr17"), (F0, "dr17"), (F1, "dr17")], "done"),
    (("not_found", "not_found"), [(F0, "dr17"), (F0, "dr18")], "stop_user"),                          # the same object twice without a file: stop, the third request is not spent
    (("timeout", "server_error"), [(F0, "dr17"), (F0, "dr17")], "stop_user"),
    (("server_error", "not_found"), [(F0, "dr17"), (F0, "dr17")], "stop_user"),
    (("ok", "not_found", "ok"), [(F0, "dr17"), (F1, "dr17"), (F1, "dr18")], "done"),                  # SKY002168 missing: asked again by the rule, no SQL
    (("ok", "not_found", "not_found"), [(F0, "dr17"), (F1, "dr17"), (F1, "dr18")], "done"),
    (("ok", "timeout", "ok"), [(F0, "dr17"), (F1, "dr17"), (F1, "dr17")], "done"),
    (("ok", "server_error", "timeout"), [(F0, "dr17"), (F1, "dr17"), (F1, "dr17")], "done"),
])
def test_the_requests_follow_the_lock_document_in_every_branch(tmp_path, outcomes, expected, state):
    fake = Fake(*outcomes)
    res = F.run(fake, TARGETS, tmp_path)
    assert plan_of(res) == expected and res["state"] == state and len(fake.calls) == len(expected)
    assert all(e["counted"] for e in res["ledger"])


def test_the_urls_asked_are_the_urls_of_the_branch(tmp_path):
    fake = Fake("not_found", "ok", "ok")
    F.run(fake, TARGETS, tmp_path)
    assert fake.calls == [F.file_url(TARGETS[0], "dr17"), F.file_url(TARGETS[0], "dr18"), F.file_url(TARGETS[1], "dr18")]
    fake = Fake("ok", "ok", "ok")
    F.run(fake, TARGETS, tmp_path / "b")
    assert fake.calls == [F.file_url(TARGETS[0], "dr17"), F.file_url(TARGETS[1], "dr17"), F.sql_url(TARGETS)]


def test_no_sequence_of_answers_can_make_the_tool_ask_more_than_three_times():
    """All 7^3 = 343 sequences of (counted) answers, through the real loop: the cap holds, the SQL is asked at most once and only after two files, nothing is asked after a stop."""
    import tempfile

    for seq in itertools.product(COUNTED_KINDS, repeat=3):
        with tempfile.TemporaryDirectory() as d:
            fake = Fake(*seq)
            res = F.run(fake, TARGETS, Path(d))
            plan = plan_of(res)
            assert len(plan) == len(fake.calls) <= 3, seq
            assert plan[0] == (F0, "dr17"), seq
            whats = [w for w, _ in plan]
            assert whats.count(SQL) <= 1 and (SQL not in whats or (whats == [F0, F1, SQL] and seq[:2] == ("ok", "ok"))), seq  # SQL only as the third request after two files
            assert whats.count(F0) <= 2 and whats.count(F1) <= 2, seq
            if F1 in whats:  # SKY002168 is asked only after SKY000187 has a file
                first_ok = [e for e in res["ledger"] if e["what"] == F0 and e["kind"] == "ok"]
                assert first_ok and res["ledger"].index(first_ok[0]) < whats.index(F1), seq
            if res["state"] == "stop_user":
                assert len(plan) == 2 and whats == [F0, F0], seq  # the third request is not spent
            assert res["state"] in ("done", "stop_user"), seq


def test_the_cap_stops_a_fourth_request_even_when_the_ledger_says_three_were_made():
    ledger = [{"counted": True, "kind": k, "what": w, "path": p} for k, w, p in (("ok", F0, "dr17"), ("not_found", F1, "dr17"), ("not_found", F1, "dr18"))]
    assert F.plan_next(ledger) == {"action": "stop", "why": "3 requests made", "exit": "done"}
    assert F.plan_next(ledger[:2])["action"] == "request"


def test_the_next_path_is_dr18_only_after_a_404():
    assert F.next_path({"kind": "not_found", "path": "dr17"}) == "dr18"
    assert F.next_path({"kind": "not_found", "path": "dr18"}) == "dr18"
    for kind in ("timeout", "server_error", "connection", "bad_body", "http_other"):
        assert F.next_path({"kind": kind, "path": "dr17"}) == "dr17" and F.next_path({"kind": kind, "path": "dr18"}) == "dr18"


# ------------------------------------------------------------------------------------------------------------------------------ what counts as a request
def test_a_refusal_by_the_proxy_is_written_down_but_is_not_a_request_and_stops_the_plan(tmp_path):
    fake = Fake(F.Result("proxy_refused", None, None, 0, "Tunnel connection failed: 403 Forbidden"))
    res = F.run(fake, TARGETS, tmp_path)
    assert res["state"] == "proxy_refused" and len(fake.calls) == 1 and res["new_requests"] == 0
    assert [(e["kind"], e["counted"]) for e in res["ledger"]] == [("proxy_refused", False)]
    assert json.loads((tmp_path / F.LEDGER).read_text().splitlines()[0])["detail"].startswith("Tunnel connection failed")  # the attempt stays on record
    again = F.run(Fake(), TARGETS, tmp_path)  # a second run in the same folder asks for nothing: go on in the workflow (a fresh folder)
    assert again["state"] == "proxy_refused" and again["new_requests"] == 0


def test_a_redirect_inside_one_call_is_one_request_and_is_recorded(tmp_path):
    fake = Fake(F.Result("ok", 200, FITS, n_redirects=2), "ok", "ok")
    res = F.run(fake, TARGETS, tmp_path)
    assert len(fake.calls) == 3 and sum(e["counted"] for e in res["ledger"]) == 3 and res["ledger"][0]["n_redirects"] == 2


def test_every_failure_kind_is_a_counted_request_even_one_that_may_not_have_reached_sdss(tmp_path):
    for kind in ("connection", "timeout", "bad_body", "server_error"):
        res = F.run(Fake(kind, "ok", "ok"), TARGETS, tmp_path / kind)
        assert res["ledger"][0]["counted"] is True, kind


def test_max_new_pauses_after_the_requests_it_allows_and_a_second_run_goes_on_from_the_ledger(tmp_path):
    first = F.run(Fake("ok"), TARGETS, tmp_path, max_new=1)
    assert first["state"] == "paused" and first["new_requests"] == 1 and plan_of(first) == [(F0, "dr17")]
    fake = Fake("ok", "ok")
    second = F.run(fake, TARGETS, tmp_path)  # the container tested request 1; the rest goes on from the ledger
    assert second["state"] == "done" and second["new_requests"] == 2 and plan_of(second) == [(F0, "dr17"), (F1, "dr17"), (SQL, "dr18")]
    assert fake.calls == [F.file_url(TARGETS[1], "dr17"), F.sql_url(TARGETS)]
    lines = [json.loads(x) for x in (tmp_path / F.LEDGER).read_text().splitlines()]
    assert [e["attempt"] for e in lines] == [1, 2, 3]


def test_the_files_and_the_ledger_are_written_where_the_next_tool_reads_them(tmp_path):
    F.run(Fake("ok", "ok", "ok"), TARGETS, tmp_path)
    assert (tmp_path / "spec-7166-56602-0109.fits").read_bytes() == FITS and (tmp_path / "spec-9139-58038-0378.fits").read_bytes() == FITS
    assert (tmp_path / F.SQL_FILE).read_bytes() == CSV
    e = [json.loads(x) for x in (tmp_path / F.LEDGER).read_text().splitlines()]
    assert [x["target"] for x in e] == ["SKY000187", "SKY002168", None] and e[0]["file"] == "spec-7166-56602-0109.fits" and e[2]["file"] == F.SQL_FILE and all(x["url"] for x in e)
    assert not list(tmp_path.glob("spec-*.fits.*"))
    bad = tmp_path / "b"
    res = F.run(Fake("bad_body", "bad_body"), TARGETS, bad)  # a page that is not a FITS file is not saved as one
    assert [p.name for p in bad.iterdir() if p.suffix == ".fits"] == [] and all("file" not in e for e in res["ledger"])
    mixed = tmp_path / "c"
    F.run(Fake("bad_body", "ok", "ok"), TARGETS, mixed)  # the bad answer leaves nothing; the two good ones are saved
    assert sorted(p.name for p in mixed.iterdir() if p.suffix == ".fits") == ["spec-7166-56602-0109.fits", "spec-9139-58038-0378.fits"]


# ------------------------------------------------------------------------------------------------------------------------------ the real transport, against the loopback interface
class Server:
    """A small HTTP server on 127.0.0.1 that runs ``respond(path, n_hit)`` -> (status, headers, body, delay) and remembers every hit; a CONNECT is refused with 403."""

    def __init__(self, respond):
        self.hits = []
        outer = self

        class H(BaseHTTPRequestHandler):
            def do_GET(self):
                outer.hits.append({"path": self.path, "headers": dict(self.headers)})
                status, headers, body, delay = respond(self.path, len(outer.hits))
                if delay:
                    time.sleep(delay)
                try:
                    self.send_response(status)
                    for k, v in headers.items():
                        self.send_header(k, v)
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                except (BrokenPipeError, ConnectionResetError):
                    pass

            def do_CONNECT(self):
                outer.hits.append({"connect": self.path})
                self.send_response(403)
                self.send_header("Content-Length", "0")
                self.end_headers()

            def log_message(self, *a):
                pass

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.httpd.daemon_threads = True
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def url(self, path="/"):
        return f"http://127.0.0.1:{self.port}{path}"

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()


@pytest.fixture
def serve():
    made = []

    def start(respond):
        s = Server(respond)
        made.append(s)
        return s

    yield start
    for s in made:
        s.close()


def local_transport():
    return F.UrllibTransport(allowed=("127.0.0.1",), proxies={})


def point_at(monkeypatch, srv):
    monkeypatch.setattr(F, "FILE_URL", {"dr17": srv.url("/dr17/{plate:04d}-{mjd}-{fiber:04d}.fits"), "dr18": srv.url("/dr18/{plate:04d}-{mjd}-{fiber:04d}.fits")})
    monkeypatch.setattr(F, "SQL_ENDPOINT", srv.url("/sql"))


def test_the_real_transport_reads_a_body_and_sorts_404_5xx_and_timeouts(serve):
    srv = serve(lambda path, n: (404, {}, b"no", 0) if path == "/a" else (503, {}, b"busy", 0) if path == "/b" else (200, {}, FITS, 0.5) if path == "/slow" else (200, {}, FITS, 0))
    t = local_transport()
    r = t(srv.url("/ok"), 5)
    assert (r.kind, r.status, r.body, r.n_redirects) == ("ok", 200, FITS, 0)
    assert t(srv.url("/a"), 5).kind == "not_found" and t(srv.url("/b"), 5).kind == "server_error"
    slow = t(srv.url("/slow"), 0.15)
    assert slow.kind == "timeout" and slow.body is None


def test_the_real_transport_does_not_retry_by_itself(serve):
    srv = serve(lambda path, n: (500, {}, b"boom", 0))
    r = local_transport()(srv.url("/x"), 5)
    assert r.kind == "server_error" and len(srv.hits) == 1  # one HTTP exchange per call
    slow = serve(lambda path, n: (200, {}, FITS, 0.4))
    assert local_transport()(slow.url("/x"), 0.1).kind == "timeout" and len(slow.hits) == 1


def test_a_redirect_is_followed_inside_one_call_and_the_whole_exchange_is_one_request(serve, monkeypatch, tmp_path):
    def respond(path, n):
        if path.startswith("/dr17/7166"):
            return 302, {"Location": "/hop1"}, b"", 0
        if path == "/hop1":
            return 302, {"Location": "/final.fits"}, b"", 0
        if path == "/sql" or path.startswith("/sql?"):
            return 200, {}, CSV, 0
        return 200, {}, FITS, 0

    srv = serve(respond)
    point_at(monkeypatch, srv)
    res = F.run(local_transport(), TARGETS, tmp_path)
    assert res["state"] == "done" and plan_of(res) == [(F0, "dr17"), (F1, "dr17"), (SQL, "dr18")]
    assert sum(e["counted"] for e in res["ledger"]) == 3 and res["ledger"][0]["n_redirects"] == 2 and res["ledger"][1]["n_redirects"] == 0
    assert len(srv.hits) == 5  # five HTTP exchanges (two of them redirects) but three requests in the ledger


def test_a_redirect_out_of_the_allowed_hosts_is_not_followed(serve):
    srv = serve(lambda path, n: (302, {"Location": "http://example.invalid/elsewhere"}, b"", 0))
    r = local_transport()(srv.url("/x"), 5)
    assert r.kind == "http_other" and "leaves the allowed hosts" in r.detail and len(srv.hits) == 1 and r.body is None


def test_a_redirect_loop_ends_after_a_few_hops_as_one_failed_call(serve):
    srv = serve(lambda path, n: (302, {"Location": "/again"}, b"", 0))
    r = local_transport()(srv.url("/x"), 5)
    assert r.kind == "http_other" and 1 < len(srv.hits) <= 12


def test_a_chain_of_distinct_redirects_is_followed_up_to_five_hops_and_a_longer_one_is_one_failed_call(serve):
    chain = lambda hops: serve(lambda path, n: (302, {"Location": f"/h{n}"}, b"", 0) if n <= hops else (200, {}, FITS, 0))  # noqa: E731 - every hop goes to a new address
    three = local_transport()(chain(3).url("/x"), 5)
    assert three.kind == "ok" and three.n_redirects == 3
    long_chain = chain(9)
    seven = local_transport()(long_chain.url("/x"), 5)  # more than the 5 hops this tool follows (a safety bound of this tool, the lock document names none)
    assert seven.kind == "http_other" and seven.n_redirects == 6 and len(long_chain.hits) == 6  # the first request + 5 hops followed; the 6th redirect answer is refused (and counted as received)


def test_a_failing_file_is_asked_exactly_twice_with_no_hidden_retry(serve, monkeypatch, tmp_path):
    srv = serve(lambda path, n: (500, {}, b"boom", 0))
    point_at(monkeypatch, srv)
    res = F.run(local_transport(), TARGETS, tmp_path)
    assert res["state"] == "stop_user" and len(res["ledger"]) == 2 and len(srv.hits) == 2  # two requests in the ledger, two on the server


def test_a_404_goes_to_the_dr18_path_and_the_second_file_follows_on_the_path_that_worked(serve, monkeypatch, tmp_path):
    srv = serve(lambda path, n: (404, {}, b"", 0) if path.startswith("/dr17") else (200, {}, FITS, 0))
    point_at(monkeypatch, srv)
    res = F.run(local_transport(), TARGETS, tmp_path)
    assert [h["path"] for h in srv.hits] == ["/dr17/7166-56602-0109.fits", "/dr18/7166-56602-0109.fits", "/dr18/9139-58038-0378.fits"] and res["state"] == "done"


def test_a_sql_answer_that_is_an_error_page_is_recorded_as_bad_and_is_not_asked_again(serve, monkeypatch, tmp_path):
    srv = serve(lambda path, n: (200, {}, b"<html>ERROR: Invalid object name 'SpecObjAll'</html>", 0) if path.startswith("/sql") else (200, {}, FITS, 0))
    point_at(monkeypatch, srv)
    res = F.run(local_transport(), TARGETS, tmp_path)
    assert res["state"] == "done" and res["ledger"][2]["kind"] == "bad_body" and not (tmp_path / F.SQL_FILE).exists() and len([h for h in srv.hits if h["path"].startswith("/sql")]) == 1


def test_a_proxy_that_refuses_the_connect_is_seen_as_a_refusal_and_not_asked_twice(serve, tmp_path):
    proxy = serve(lambda path, n: (200, {}, b"", 0))
    t = F.UrllibTransport(proxies={"https": proxy.url("/")})  # default allowed hosts: sdss.org; the CONNECT goes to the fake proxy and never further
    res = F.run(t, TARGETS, tmp_path)
    assert res["state"] == "proxy_refused" and res["ledger"][0]["counted"] is False and res["new_requests"] == 0
    assert [h for h in proxy.hits if "connect" in h] == [{"connect": "data.sdss.org:443"}]  # one attempt, no knocking


def test_the_transport_refuses_a_host_outside_sdss_before_any_connection(monkeypatch):
    t = F.UrllibTransport()
    for url in ("https://vizier.cds.unistra.fr/viz-bin/votable", "https://example.com/x", "https://evil-sdss.org/x", "https://sdss.org.example.com/x"):
        with pytest.raises(ValueError):
            t(url, 1)


def test_what_goes_out_carries_no_cookie_no_credentials_and_no_name_of_the_user_or_the_project(serve):
    srv = serve(lambda path, n: (200, {}, FITS, 0))
    local_transport()(srv.url("/dr17/7166-56602-0109.fits"), 5)
    h = {k.lower(): v for k, v in srv.hits[0]["headers"].items()}
    assert set(h) <= {"accept-encoding", "host", "user-agent", "connection"} and h["user-agent"].startswith("Python-urllib/")
    blob = json.dumps(srv.hits[0]).lower()
    assert not any(w in blob for w in ("finding", "pinchpeach", "claude", "anthropic", "gmail", "@"))


def test_the_guard_of_this_file_refuses_a_connection_to_anything_but_loopback():
    s = socket.socket()
    try:
        with pytest.raises(AssertionError, match="tried to connect"):
            s.connect(("203.0.113.7", 80))
    finally:
        s.close()


# ------------------------------------------------------------------------------------------------------------------------------ the command line
def test_the_dry_run_prints_the_plan_and_asks_for_nothing(monkeypatch, capsys):
    monkeypatch.setattr(F, "UrllibTransport", lambda *a, **k: pytest.fail("a transport was made in a dry run"))
    assert F.main(["--dry-run"]) == 0
    d = json.loads(capsys.readouterr().out)
    assert d["request_1"].endswith("spec-7166-56602-0109.fits") and d["request_2"].endswith("spec-9139-58038-0378.fits") and d["request_3_sql"] == EXPECTED_SQL
    assert "no automatic retry" in d["counting"] and "redirect" in d["counting"] and d["cap"] == 3


def test_the_command_line_exit_codes_and_the_run_info_record(monkeypatch, tmp_path, capsys):
    def with_transport(*outcomes):
        monkeypatch.setattr(F, "UrllibTransport", lambda *a, **k: Fake(*outcomes))

    with_transport("ok", "ok", "ok")
    assert F.main(["--out", str(tmp_path / "a")]) == 0
    info = json.loads((tmp_path / "a" / "run_info.json").read_text())
    assert info["extra"]["counted_requests"] == 3 and info["extra"]["state"] == "done"
    with_transport("ok")
    assert F.main(["--out", str(tmp_path / "b"), "--max-new", "1"]) == 5
    with_transport("not_found", "not_found")
    assert F.main(["--out", str(tmp_path / "c")]) == 3
    with_transport(F.Result("proxy_refused", None, None, 0, "Tunnel connection failed: 403 Forbidden"))
    assert F.main(["--out", str(tmp_path / "d")]) == 4
    out = capsys.readouterr().out
    assert "counted requests: 0 of 3" in out and "proxy refused" in out
    with pytest.raises(SystemExit):
        F.main([])  # --out is required unless --dry-run
