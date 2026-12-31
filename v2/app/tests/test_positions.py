"""An object name is still found when the first Sesame servers send the request round in a circle (v2/app/positions.py, 2.74.1).  Local servers stand in
for them, so nothing goes over the network."""

from __future__ import annotations

import http.client
import inspect
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import positions  # noqa: E402

ANSWER = b"# NGC 4522\n#=S=Simbad (CDS, via client/server):    1\n%@ 1532\n%J 188.4154600 +09.1750500 = 12 33 39.71 +09 10 30.1\n"


@pytest.fixture
def server(monkeypatch):
    """``server(answers)``: the URL of a Sesame that answers, or that redirects every request to itself as CfA did in December 2026."""
    monkeypatch.setenv("no_proxy", "127.0.0.1")
    # a test before this one may have installed the collectors' 3-5 s before every request (Get_data/throttle.py), which the app's process never has
    monkeypatch.setattr(http.client.HTTPConnection, "request", inspect.unwrap(http.client.HTTPConnection.request))
    running, asked = [], []

    def start(answers: bool) -> str:
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                asked.append((self.server.server_port, self.path))
                self.send_response(200 if answers else 301)
                if not answers:
                    self.send_header("Location", f"http://127.0.0.1:{self.server.server_port}{self.path}")
                body = ANSWER if answers else b""
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *_):
                pass

        s = HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=s.serve_forever, daemon=True).start()
        running.append(s)
        return f"http://127.0.0.1:{s.server_port}/nph-sesame/"

    start.asked = asked
    yield start
    for s in running:
        s.shutdown()
        s.server_close()


def test_the_third_server_is_asked_when_two_redirect_in_a_circle(server, monkeypatch):
    urls = [server(False), server(False), server(True)]
    monkeypatch.setattr(positions, "SESAME", urls)
    assert positions.resolve("NGC 4522") == pytest.approx((188.41546, 9.17505))
    assert server.asked[-1][1] == "/nph-sesame/SNV?NGC%204522"
    monkeypatch.setattr(positions, "SESAME", urls[:2])  # what astropy up to 8.0.3 asks
    with pytest.raises(Exception, match="All Sesame queries failed"):
        positions.resolve("NGC 4522")


def test_the_first_server_that_answers_is_the_last_one_asked(server, monkeypatch):
    monkeypatch.setattr(positions, "SESAME", [server(True), server(True)])
    positions.resolve("NGC 4522")
    assert len(server.asked) == 1


def test_three_sites_are_asked_and_strasbourg_first():
    hosts = [u.split("/")[2] for u in positions.SESAME]
    assert hosts == ["cds.unistra.fr", "vizier.cfa.harvard.edu", "vizier.idia.ac.za"]
    assert all(u.startswith("https://") and u.endswith("/nph-sesame/") for u in positions.SESAME)
