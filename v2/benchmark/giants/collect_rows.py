#!/usr/bin/env python3
"""The input rows the classifier sees for the RGB / AGB truth objects (task "처", 2026-11-30).

    python collect_rows.py --truth TRUTH.csv --out OUT [--extra gaia_dr3,twomass,allwise] [--max-workers 6] [--limit N]

It runs the very function of the cross-validation (``Classifier/validate_independent_truth_sets.py: evaluate_one``: collectors -> Stage 1-5 -> ``control.py``)
on every row of a truth list and keeps, per object, the row ``select`` picks from ``classified.csv`` together with the prediction.  Nothing of the classifier is
changed; ``--extra`` only ADDS collectors to the ones the validation uses for the truth class (``COLLECTORS`` of that file; RGB: Gaia ``I/355/paramp`` only, AGB: that + AllWISE,
2MASS, Suh 2021), to ask what the production evidence set would give for the same objects.  The truth list is used as coordinates + labels (diagnosis), never to pick a rule.
Output: ``rows.csv.gz`` (one record per truth object: ``truth_id``, ``truth_class``, prediction, every ``classified.csv`` column of the picked row), ``predictions.csv`` (the
validation's own columns), and ``run_info.json``.  The work directories (raw collector answers) stay in ``OUT/work`` so a result can be redone without the archives.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import math
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
V2 = HERE.parents[1]
sys.path.insert(0, str(V2 / "benchmark"))
sys.path.insert(0, str(V2 / "Get_data"))
import run_info as RI  # noqa: E402


def load_validator():
    spec = importlib.util.spec_from_file_location("vits", V2 / "Classifier" / "validate_independent_truth_sets.py")
    m = importlib.util.module_from_spec(spec)
    sys.modules["vits"] = m
    spec.loader.exec_module(m)
    return m


def one(V, rec, work: Path, radius: float) -> tuple[dict, dict | None]:
    res = V.evaluate_one(rec, work, radius)
    safe = str(rec.truth_id).replace("/", "_").replace(" ", "_")
    cls = work / f"{rec.truth_axis}_{rec.truth_class}_{safe}" / "cls" / "classified.csv"
    row = None
    if cls.exists():
        df = pd.read_csv(cls, low_memory=False)
        r, sep = V.select(df, float(rec.ra), float(rec.dec), radius)
        if r is not None:
            row = {k: v for k, v in r.to_dict().items() if not str(k).startswith("_")}
            row["truth_id"], row["truth_class"], row["select_sep_arcsec"] = rec.truth_id, rec.truth_class, sep
    return res, row


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--truth", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--extra", default="", help="comma list of collectors added to every truth class (production evidence)")
    ap.add_argument("--radius-arcmin", type=float, default=0.5)
    ap.add_argument("--max-workers", type=int, default=6)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--classes", default="", help="comma list of truth classes to run (default all)")
    a = ap.parse_args()
    t0 = RI.start()
    V = load_validator()
    extra = tuple(x for x in a.extra.split(",") if x)
    for k in list(V.COLLECTORS):
        if k[0] == "physical" and extra:
            V.COLLECTORS[k] = tuple(dict.fromkeys(V.COLLECTORS[k] + extra))
    truth = pd.read_csv(a.truth)
    if a.classes:
        truth = truth[truth.truth_class.isin(a.classes.split(","))]
    if a.limit:
        truth = truth.head(a.limit)
    work = a.out / "work"
    work.mkdir(parents=True, exist_ok=True)
    recs = list(truth.itertuples(index=False))
    preds, rows = [], []
    with ThreadPoolExecutor(max_workers=a.max_workers) as pool:
        fs = {pool.submit(one, V, r, work, a.radius_arcmin): r for r in recs}
        for i, f in enumerate(as_completed(fs), 1):
            r = fs[f]
            try:
                res, row = f.result()
            except Exception as exc:  # keep going: a crash is a row, not a stop
                res, row = dict(truth_id=r.truth_id, axis=r.truth_axis, truth_class=r.truth_class, predicted_class="ERROR", status=repr(exc), collectors="[]"), None
            preds.append(res)
            if row is not None:
                rows.append(row)
            if i % 20 == 0:
                print(f"{i}/{len(recs)}", flush=True)
                pd.DataFrame(preds).to_csv(a.out / "predictions.csv", index=False)
    P = pd.DataFrame(preds).sort_values(["truth_class", "truth_id"], ignore_index=True)
    P.to_csv(a.out / "predictions.csv", index=False)
    pd.DataFrame(rows).sort_values(["truth_class", "truth_id"], ignore_index=True).to_csv(a.out / "rows.csv.gz", index=False, compression="gzip")
    errs = [r for r in preds if any(str(l.get("status", "")).startswith("error") for l in json.loads(r.get("collectors") or "[]"))]
    print(f"done: {len(P)} objects, {len(rows)} rows, {len(errs)} with a collector error")
    print(pd.crosstab([P.truth_class, P.predicted_class], P.status).to_string())
    RI.write_args(a, ("truth",), t0=t0)
    return 0


if __name__ == "__main__":
    rc = main()
    sys.stdout.flush()
    import os

    os._exit(rc)  # the same interpreter-teardown guard as the validation script
