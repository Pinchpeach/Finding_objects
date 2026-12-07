#!/usr/bin/env python3
"""The two aggregate Gaia DR4 queries of ``PREREG_DR4_CRITERIA_2026-12-06.md`` ADDENDUM 5f item 4 (c): how many ``gaia_source`` rows carry each (``g_photometry_origin``, ``colour_origin``,
``astrometry_origin``) combination.

    python collect_dr4_origin_counts.py --out DIR [--tries 2] [--wait 30] [--budget 1800]

Q1  a 0.1 % random sample of the whole sky (``random_index < 2000000``); Q2  the D3 cone ``gc_omegacen`` (centre 201.697, -47.48 deg, radius 6 arcmin = 0.1 deg of ``regions_criteria_d3.csv``), whose
value counts must add up to the 405,191 DR4 rows the D3 collection stored for it.  No star value comes back, only counts per combination (a few dozen rows).  The query texts are fixed in the
pre-registration; the test ``test_dr4_origin_counts.py`` pins them to it.

Failure rule (fixed in the ADDENDUM before the run): asked asynchronously; a query that fails is asked ONE more time in the same run (``--tries 2``); when it fails again it is reported as missing and
NOTHING replaces it (no smaller cone, no fewer columns, no third query).  The files are written whatever happened and the exit code is 1 if a query is missing, so the job fails after the files
are kept.  A ``NULL`` in a column is written as the word ``NULL``.  An answer of 2,000 rows or more may be cut by the archive and counts as a failure (the three columns cannot make that many groups).

Output (``DIR``): ``q1_counts.csv`` and ``q2_counts.csv`` (columns the three origins and ``n``), ``origin_counts.json`` (query text, start time, attempts with seconds and the error, status, rows, the sum
of ``n``, and for Q2 the comparison with 405,191), ``run_info.json``.  The tables are also printed between ``=== <file> ===`` markers so that a job log carries them.
"""

from __future__ import annotations

import argparse
import json
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
V2 = HERE.parents[1]
sys.path.insert(0, str(V2 / "Get_data"))
sys.path.insert(0, str(V2 / "benchmark"))
sys.path.insert(0, str(HERE))

GROUP_COLUMNS = ("g_photometry_origin", "colour_origin", "astrometry_origin")
_SELECT = "SELECT g_photometry_origin, colour_origin, astrometry_origin, COUNT(*) AS n FROM gaiadr4.gaia_source"
_GROUP = " GROUP BY g_photometry_origin, colour_origin, astrometry_origin"
Q1_SQL = _SELECT + " WHERE random_index < 2000000" + _GROUP
CONE = (201.697, -47.48, 0.1)  # gc_omegacen of regions_criteria_d3.csv: RA, Dec, radius in degrees (6 arcmin)
Q2_SQL = _SELECT + " WHERE 1=CONTAINS(POINT('ICRS',ra,dec),CIRCLE('ICRS',%s,%s,%s))" % CONE + _GROUP
D3_OMEGACEN_ROWS = 405191  # DR4 rows of the D3 collection for gc_omegacen (collection_state.json, run 47703777835)
MAX_ROWS = 2000
QUERIES = (("q1", Q1_SQL, None), ("q2", Q2_SQL, D3_OMEGACEN_ROWS))


def async_tap(query: str):
    """The archive's asynchronous endpoint (the one the pre-registration asks for): a job, then its result as a DataFrame."""
    from astroquery.gaia import Gaia

    return Gaia.launch_job_async(query).get_results().to_pandas()


def bounded(fn, budget_s: float, *args):
    """``fn(*args)`` in a daemon thread, abandoned (and reported) after ``budget_s`` seconds: the archive is not allowed to hold the job."""
    box: dict = {}

    def target():
        try:
            box["value"] = fn(*args)
        except BaseException as exc:  # reported, never raised in the thread
            box["error"] = exc

    t = threading.Thread(target=target, daemon=True, name="tap")
    t.start()
    t.join(budget_s)
    if t.is_alive():
        raise TimeoutError(f"Gaia TAP exceeded {budget_s:.0f} s")
    if "error" in box:
        raise box["error"]
    return box["value"]


def clean(df):
    """The counts as a table: the three origins as text (a missing value is the word ``NULL``) and ``n`` as an integer, biggest group first."""
    import pandas as pd

    out = pd.DataFrame({c: df[c].astype(object).where(df[c].notna(), "NULL").astype(str) for c in GROUP_COLUMNS})
    out["n"] = pd.to_numeric(df["n"]).astype("int64")
    return out.sort_values(["n", *GROUP_COLUMNS], ascending=[False, True, True, True], kind="stable").reset_index(drop=True)


def run_query(tap, sql: str, tries: int, wait: float, budget_s: float, run=bounded, sleep=time.sleep) -> dict:
    """One query with the failure rule: ``tries`` attempts in all, the same text each time.  Returns the record; ``table`` is set when an attempt worked."""
    rec: dict = {"sql": sql, "started_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "attempts": [], "status": "missing"}
    for attempt in range(1, tries + 1):
        t0 = time.monotonic()
        try:
            df = run(tap, budget_s, sql)
            if len(df) >= MAX_ROWS:
                raise RuntimeError(f"answer has {len(df)} rows (>= {MAX_ROWS}): possibly cut by the archive")
            if "n" not in df or any(c not in df for c in GROUP_COLUMNS):
                raise RuntimeError(f"answer lacks columns: has {sorted(df.columns)}")
            rec["attempts"].append({"attempt": attempt, "seconds": round(time.monotonic() - t0, 1), "error": None})
            rec["status"], rec["table"] = "ok", clean(df)
            return rec
        except Exception as exc:
            rec["attempts"].append({"attempt": attempt, "seconds": round(time.monotonic() - t0, 1), "error": f"{type(exc).__name__}: {exc}"[:300]})
            print(f"[origin_counts] attempt {attempt}/{tries} failed: {rec['attempts'][-1]['error']}", flush=True)
            if attempt < tries:
                sleep(wait)
    return rec


def collect(out: Path, tap, tries: int = 2, wait: float = 30.0, budget_s: float = 1800.0, run=bounded, sleep=time.sleep) -> dict:
    """Both queries, in order, the files written; returns the state (``status`` is ``failed`` if a query is missing)."""
    out.mkdir(parents=True, exist_ok=True)
    state: dict = {"tool": "collect_dr4_origin_counts.py", "tries": tries, "queries": {}}
    for name, sql, expected in QUERIES:
        rec = run_query(tap, sql, tries, wait, budget_s, run=run, sleep=sleep)
        table = rec.pop("table", None)
        if table is not None:
            rec["rows"], rec["sum_n"] = int(len(table)), int(table["n"].sum())
            rec["null_groups"] = int((table[list(GROUP_COLUMNS)] == "NULL").any(axis=1).sum())
            if expected is not None:
                rec["expected_sum"], rec["difference"] = expected, rec["sum_n"] - expected
                rec["matches_expected"] = rec["sum_n"] == expected
            table.to_csv(out / f"{name}_counts.csv", index=False)
            print(f"=== {name}_counts.csv ===\n{table.to_csv(index=False)}=== end ===", flush=True)
        state["queries"][name] = rec
    state["status"] = "ok" if all(q["status"] == "ok" for q in state["queries"].values()) else "failed"
    (out / "origin_counts.json").write_text(json.dumps(state, indent=1, ensure_ascii=False))
    print(json.dumps(state, indent=1, ensure_ascii=False), flush=True)
    return state


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--tries", type=int, default=2, help="attempts per query (the ADDENDUM: one more time = 2)")
    ap.add_argument("--wait", type=float, default=30.0)
    ap.add_argument("--budget", type=float, default=1800.0, help="seconds an attempt may take")
    a = ap.parse_args(argv)
    import run_info as RI

    t0 = RI.start()
    import throttle
    from collect_gaia_pair import count_requests

    throttle.install()  # 3-5 s before every archive request
    count_requests()
    state = collect(a.out, async_tap, a.tries, a.wait, a.budget)
    RI.write(a.out, inputs=[], t0=t0, note="Gaia DR4 origin-column counts, Q1 sky sample and Q2 omega Cen cone (PREREG_DR4_CRITERIA ADDENDUM 5f item 4), ESA archive only", status=state["status"])
    return 0 if state["status"] == "ok" else 1


if __name__ == "__main__":
    sys.exit(main())
