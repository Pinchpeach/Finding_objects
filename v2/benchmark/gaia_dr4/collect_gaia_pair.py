#!/usr/bin/env python3
"""Collect the Gaia cone of every region of the paired comparison TWICE, from the ESA archive on the same day: Gaia DR3 and Gaia DR4 (protocol (b) of ``GAIA_DR4_READINESS_2026-11-25.md``;
pre-registration ``PREREG_DR4_PAIRED_2026-12-03.md``).

    python collect_gaia_pair.py --regions regions_pair.csv --out DIR [--names a,b] [--tries 6] [--wait 90] [--allow-empty]

Output ``DIR/<name>/dr3/gaia_dr3_<tag>.csv`` and ``DIR/<name>/dr4/gaia_dr3_<tag>.csv`` (the DR4 rows keep the file name of the DR3 ones: the pipeline reads ``gaia_dr3_*.csv``, and each row says its
release in ``gaia_release``), ``DIR/collection_state.json`` and ``DIR/run_info.json``.

Why both releases are collected here and the stored DR3 rows are not used: the raw catalogues of the real-use regions were collected on 2026-11-25..12-01 while the ESA archive was closed for DR4, so their
Gaia rows are the VizieR copy's (``gaia_base_query_status = vizier_fallback``, 24 columns missing); a pair against them would measure the copy, not the release.  The other archives' raw files are the stored
ones, identical for both variants.  Nothing is accepted from the VizieR copy: a row set whose ``gaia_release`` is not the asked release, whose base query was not ``tap``, or whose optional tables did not all
answer ``ok`` is retried (``--tries``, ``--wait`` s between, the anonymous TAP queue answers HTTP 429 on busy days) and, failing that, the region is recorded as incomplete and the exit code is 1.
Requests are paced by ``Get_data/throttle.py`` (3-5 s per host).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
V2 = HERE.parents[1]
sys.path.insert(0, str(V2 / "Get_data"))
sys.path.insert(0, str(V2 / "benchmark"))

def cone_tag(ra: float, dec: float, radius_arcmin: float) -> str:
    """The folder / file tag of a cone, the formula of ``Get_data/controller._tag`` (a test holds the two equal): the stored raw folders are named with it."""

    def clean(value: float) -> str:
        return f"{value:.6f}".rstrip("0").rstrip(".").replace("-", "m").replace(".", "p")

    return f"ra{clean(ra)}_dec{clean(dec)}_r{clean(radius_arcmin)}arcmin"


STATUS_COLUMNS = ("gaia_base_query_status", "gaia_ap_query_status", "gaia_vari_classifier_query_status", "gaia_vari_summary_query_status")


def check(df, release: str, allow_empty: bool) -> str | None:
    """None when the row set is what was asked for, else the reason it is not."""
    if df.empty:
        return None if allow_empty else "no rows (an empty answer cannot be told from a failed one)"
    got = sorted(set(df["gaia_release"].astype(str)))
    if got != [release]:
        return f"rows labelled {got}, asked {release}"
    bad = {c: sorted(set(df[c].astype(str))) for c in STATUS_COLUMNS if c in df.columns and set(df[c].astype(str)) - {"ok", "tap"}}
    if bad:
        return f"not all tables answered from the archive: {bad}"
    if set(df["gaia_base_query_status"].astype(str)) != {"tap"}:
        return "the base rows are not the archive's (TAP) rows"
    return None


def collect_one(gaia, release: str, ra: float, dec: float, r: float, tries: int, wait: float, allow_empty: bool) -> tuple["object", dict]:
    """(rows, record).  The release is chosen through ``V2_GAIA_RELEASE`` (read at every call); ``V2_GAIA_SOURCE`` is left unset so the archive is asked first."""
    saved = {k: os.environ.get(k) for k in ("V2_GAIA_RELEASE", "V2_GAIA_SOURCE")}  # put back afterwards: this function is also called from tests in one process
    os.environ["V2_GAIA_RELEASE"] = release
    os.environ.pop("V2_GAIA_SOURCE", None)
    rec = {"release": release, "attempts": 0, "seconds": 0.0, "ok": False, "reason": None, "rows": 0}
    df = None
    t0 = time.monotonic()
    try:
        for k in range(1, tries + 1):
            rec["attempts"] = k
            try:
                df = gaia.fetch(ra, dec, r)
                why = check(df, release, allow_empty)
            except Exception as exc:  # a collector error is a failed attempt, not a stop
                df, why = None, f"{type(exc).__name__}: {exc}"
            rec["reason"] = why
            if why is None:
                rec["ok"] = True
                break
            print(f"[collect_gaia_pair] {release} ({ra}, {dec}, r={r}) attempt {k}/{tries}: {why}", flush=True)
            if k < tries:
                time.sleep(wait)
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    rec["seconds"] = round(time.monotonic() - t0, 1)
    rec["rows"] = 0 if df is None else int(len(df))
    return df, rec


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--regions", type=Path, default=HERE / "regions_pair.csv")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--names", default="")
    ap.add_argument("--tries", type=int, default=6)
    ap.add_argument("--wait", type=float, default=90.0)
    ap.add_argument("--allow-empty", action="store_true")
    ap.add_argument("--releases", default="DR3,DR4")
    a = ap.parse_args()

    os.environ["V2_CACHE"] = "0"  # a measurement never reads an earlier answer
    import pandas as pd
    import run_info as RI

    t0 = RI.start()
    import gaia_dr3 as gaia

    regions = pd.read_csv(a.regions)
    if a.names:
        want = [x for x in a.names.replace(",", " ").split() if x]
        unknown = [n for n in want if n not in set(regions["name"])]
        if unknown:
            print("not in the region list:", unknown, file=sys.stderr)
            return 2
        regions = regions[regions["name"].isin(want)]
    a.out.mkdir(parents=True, exist_ok=True)
    state: dict = {"regions": {}, "tool": "collect_gaia_pair.py"}
    failed = 0
    for row in regions.itertuples(index=False):
        tag = cone_tag(float(row.ra), float(row.dec), float(row.r))
        entry = {"ra": float(row.ra), "dec": float(row.dec), "radius_arcmin": float(row.r), "tag": tag, "group": getattr(row, "group", "")}
        for release in [x.strip().upper() for x in a.releases.split(",") if x.strip()]:
            df, rec = collect_one(gaia, release, float(row.ra), float(row.dec), float(row.r), a.tries, a.wait, a.allow_empty)
            entry[release] = rec
            if df is not None and not df.empty:
                path = a.out / row.name / release.lower() / f"gaia_dr3_{tag}.csv"
                gaia.save(df, path)
            if not rec["ok"]:
                failed += 1
            print(f"[collect_gaia_pair] {row.name} {release}: {rec['rows']} rows, ok={rec['ok']}, {rec['seconds']} s", flush=True)
        state["regions"][row.name] = entry
        (a.out / "collection_state.json").write_text(json.dumps(state, indent=1))
    RI.write(a.out, inputs=[a.regions], t0=t0, note="Gaia DR3 and DR4 cones of the paired comparison, same day, ESA archive only", status="ok" if not failed else "failed")
    print(f"[collect_gaia_pair] {len(regions)} regions, {failed} incomplete release answers")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
