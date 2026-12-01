"""Independent record of the HTTP requests a network measurement really sent (PREREG_DISPLAY ADDENDUM 1, condition (c): >= 3 s between two requests to one service).

``spectra.Pacer`` is what keeps the gap; this is a second, separate witness: a session wrapper that notes host, start, end and status of every request that left the
tool, so that the gap can be read from the table afterwards and does not rest on the pacer's own bookkeeping.  Only ``session.request`` is used by ``spectra``.
"""

from __future__ import annotations

import time
from pathlib import Path
from urllib.parse import urlparse

import pandas as pd

MIN_GAP_S = 3.0


class LoggedSession:
    """Wraps a ``requests.Session``: ``request`` is logged, everything else is passed through."""

    def __init__(self, inner):
        self.inner = inner
        self.log: list[dict] = []

    def request(self, method, url, **kw):
        t0, status = time.monotonic(), None
        try:
            r = self.inner.request(method, url, **kw)
            status = r.status_code
            return r
        finally:
            self.log.append(dict(host=urlparse(url).netloc, method=method, t_start=t0, t_end=time.monotonic(), status=status))

    def __getattr__(self, name):
        return getattr(self.inner, name)


def gap_table(log: list[dict]) -> pd.DataFrame:
    """Per host: number of requests and the smallest gap between the END of one request and the START of the next one to the same host."""
    if not log:
        return pd.DataFrame(columns=["host", "requests", "min_gap_s", "gaps_below_3s"])
    d = pd.DataFrame(log).sort_values("t_start")
    rows = []
    for host, g in d.groupby("host"):
        gaps = (g.t_start.to_numpy()[1:] - g.t_end.to_numpy()[:-1]) if len(g) > 1 else []
        rows.append(dict(host=host, requests=len(g), min_gap_s=round(float(min(gaps)), 3) if len(gaps) else float("nan"), gaps_below_3s=int(sum(x < MIN_GAP_S for x in gaps))))
    return pd.DataFrame(rows)


def write(sessions, out: Path) -> dict:
    """Write ``http_requests.csv`` (times relative to the first request, no URL) and ``http_gaps.csv``; return a summary for ``run_info`` ``extra``."""
    log = [x for s in sessions for x in s.log]
    out.mkdir(parents=True, exist_ok=True)
    if log:
        d = pd.DataFrame(log).sort_values("t_start")
        t0 = d.t_start.min()
        d.assign(t_start=(d.t_start - t0).round(3), t_end=(d.t_end - t0).round(3))[["host", "method", "t_start", "t_end", "status"]].to_csv(out / "http_requests.csv", index=False)
    gaps = gap_table(log)
    gaps.to_csv(out / "http_gaps.csv", index=False)
    below = int(gaps.gaps_below_3s.sum()) if len(gaps) else 0
    if below:
        print(f"WARNING: {below} gap(s) below {MIN_GAP_S} s between two requests to one host (see http_gaps.csv)")
    return dict(http_requests=len(log), gaps_below_3s=below)
