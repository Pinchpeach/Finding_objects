#!/usr/bin/env python3
"""Collect the raw catalogues of the new low-latitude confirmation cones of the output-position study (task "퍼", 2026-12-01).

    python collect_cones.py --list fields_lowlat_posconf.csv --out DIR [--names lp1_000,lp1_001] [--workers 6] [--retries 2] [--require-gaia-tap] [--cosmos-truth]

The cones: ``fields_lowlat_posconf.csv`` (130 cones drawn from the pool that remains after the 169 calibration and 140 confirmation cones of the low-latitude quasar study, by the rule of
``benchmark/lowlat_qso/select_fields_lowlat.py``; SHA-256 locked in ``PREREG_BEST_POSITION_2026-12-01.md`` and in the workflow).  Every collector except the spectroscopic and literature ones
(the blind list of ``collect_deep_cosmos.py``, the same one the 169 + 140 cones were collected with), radius 3 arcmin, written as ``DIR/<name>/{raw/<tag>/*.csv, field.json}``.
Nothing here measures a position: the raw files are not opened before the rules of the study are pre-registered.  The Gaia rows come from the ESA archive (``tap``) or the VizieR copy
(``vizier_fallback``; the positions and proper motions are the same Gaia DR3 values, 24 other columns are missing): ``collection_state.json`` records which, per cone.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
V2 = HERE.parents[1]
sys.path.insert(0, str(V2 / "benchmark"))
import collect_deep_cosmos as D  # noqa: E402  (the loader, the blind list and the Gaia-source check of the deep COSMOS collector)
import run_info as RI  # noqa: E402

RADIUS_ARCMIN = 3.0


TRUTH_MARGIN_ARCMIN = 0.35  # the COSMOS2020 rows are asked for the disc + this margin (the deep COSMOS fields do the same: 6' disc, 6.35' truth), so a source just outside the disc can still match


def collect_cone(name: str, ra: float, dec: float, out: Path, workers: int, retries: int, cosmos_truth: bool = False) -> dict:
    ctl = D._load(V2 / "Get_data" / "controller.py", "cone_controller")
    cov = D._load(V2 / "catalog_coverage.py", "cone_coverage")
    fdir = out / name
    raw = fdir / "raw" / ctl._tag(ra, dec, RADIUS_ARCMIN)
    (fdir).mkdir(parents=True, exist_ok=True)
    (fdir / "field.json").write_text(json.dumps({"ra": ra, "dec": dec, "radius_arcmin": RADIUS_ARCMIN}))
    if cosmos_truth and not (fdir / "truth" / "J_ApJS_258_11_classic.csv.gz").exists():  # the truth of the faint side (collect_deep_cosmos.py does the same for the 6' fields)
        truth = D._load(D.REPO / ".github" / "scripts" / "independent_truth_field.py", "cone_truth")
        truth.truth_deep(ra, dec, RADIUS_ARCMIN + TRUTH_MARGIN_ARCMIN, fdir / "truth")
    full = list(ctl.COLLECTORS)
    ctl.COLLECTORS[:] = [c for c in full if c not in D.NOT_BLIND]
    try:
        if not list(raw.glob("collection_summary_*.csv")):
            ctl.collect_all(ra, dec, RADIUS_ARCMIN, raw, workers)
        for k in range(retries):
            todo = ctl.failed_collectors(raw, "key")
            if not todo:
                break
            print(f"[{name}] key archives to ask again ({k + 1}/{retries}): {todo}", flush=True)
            ctl.retry_failed(raw, ra, dec, RADIUS_ARCMIN, workers, "key")
    finally:
        ctl.COLLECTORS[:] = full
    state = cov.summarize(raw)
    return {"field": name, "gaia_source": D.gaia_source(raw), "failed": [f["collector"] for f in state.get("failed", [])],
            "alternative": [a["collector"] for a in state.get("alternative", [])], "key_failed": state.get("key_failed", False)}


def main() -> int:
    import pandas as pd

    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--list", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--names", default="", help="comma list; default: every cone of the list")
    p.add_argument("--workers", type=int, default=6)
    p.add_argument("--retries", type=int, default=2)
    p.add_argument("--require-gaia-tap", action="store_true", help="fail unless every cone's Gaia rows are the ESA archive's")
    p.add_argument("--cosmos-truth", action="store_true", help="also fetch the COSMOS2020 Classic rows of every disc (the faint-side truth; needs VizieR)")
    a = p.parse_args()
    t0 = RI.start()
    t = pd.read_csv(a.list)
    if "r" in t and not (t.r.astype(float) == RADIUS_ARCMIN).all():
        p.error(f"every disc of {a.list} must have radius {RADIUS_ARCMIN}'")
    want = [n.strip() for n in a.names.split(",") if n.strip()] or list(t.name)
    unknown = [n for n in want if n not in set(t.name)]
    if unknown:
        p.error(f"not in the list: {unknown}")
    a.out.mkdir(parents=True, exist_ok=True)
    results = []
    for r in t[t.name.isin(want)].itertuples():
        results.append(collect_cone(r.name, float(r.ra), float(r.dec), a.out, a.workers, a.retries, a.cosmos_truth))
        print(json.dumps(results[-1]), flush=True)
    (a.out / "collection_state.json").write_text(json.dumps(results, indent=1))
    copy = [r["field"] for r in results if r["gaia_source"] == "vizier_fallback"]
    failed = any(r["key_failed"] for r in results)
    rc = 2 if (a.require_gaia_tap and copy) else (1 if failed else 0)
    if rc == 2:
        print(f"Gaia came from the VizieR copy in {len(copy)} cones: not a baseline collection (ESA archive down?)", flush=True)
    RI.write(a.out, inputs=[a.list], t0=t0, status="ok" if rc == 0 else "failed", note="PREREG_BEST_POSITION part 1: the blind raw collection of the confirmation cones (collectors only)",
             extra={"cones": len(results), "gaia_vizier_copy": copy, "key_failed": [r["field"] for r in results if r["key_failed"]], "require_gaia_tap": a.require_gaia_tap})
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
