#!/usr/bin/env python3
"""Does a ``V2_LS_BANDS`` variant change the predictions of the coarse SDSS / DESI benchmark? (task "커", 2026-11-30)

    python ls_bands_coarse.py --truth TRUTH.csv --catalog-root DIR --manifest MANIFEST.csv --out OUT [--variants none knn_optical knn_imaged prior_z zonly_independent all3] [--split test]

Runs ``benchmark/evaluate_rule_baseline.py`` (the local coarse benchmark of CLAUDE.md: Stage 4-5 on the preserved catalogue features of 9,999 spectroscopically classified SDSS / DESI objects,
all bands present for all but 18 of them) once per variant with ``V2_LS_BANDS`` set and writes, against the run with no switch, how many test objects change their predicted class
(``coarse_changes.csv``) and the accuracy of every run.  Expected for every variant that touches only rows without optical imaging: 0 changes.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
V2 = HERE.parents[1]
sys.path.insert(0, str(V2 / "benchmark"))
import run_info as RI  # noqa: E402

TOKENS = {"none": "", "knn_optical": "knn_optical", "knn_imaged": "knn_imaged", "prior_z": "prior_z", "zonly_independent": "zonly_independent", "all3": "knn_imaged,prior_z,zonly_independent"}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--truth", type=Path, required=True)
    ap.add_argument("--catalog-root", type=Path, required=True)
    ap.add_argument("--manifest", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--variants", nargs="+", default=list(TOKENS))
    ap.add_argument("--split", default="test")
    a = ap.parse_args()
    t0 = RI.start()
    a.out.mkdir(parents=True, exist_ok=True)
    preds, acc = {}, {}
    for v in a.variants:
        d = a.out / f"eval_{v}"
        if not (d / "rule_baseline_metrics.json").exists():
            env = {k: x for k, x in os.environ.items() if k != "V2_LS_BANDS"}
            env["V2_LS_BANDS"] = TOKENS[v]
            r = subprocess.run([sys.executable, str(V2 / "benchmark" / "evaluate_rule_baseline.py"), "--truth", str(a.truth), "--catalog-root", str(a.catalog_root), "--manifest", str(a.manifest), "--out", str(d), "--split", a.split], env=env, capture_output=True, text=True)
            if r.returncode:
                raise SystemExit(f"{v}: {r.stderr[-1500:]}")
        # evaluate_rule_baseline.py writes the rows of the --split it scores under this one name, whatever the split (Codex review of 2.62.22)
        p = pd.read_csv(d / "rule_baseline_test_predictions.csv", low_memory=False)
        preds[v] = p
        acc[v] = json.loads((d / "rule_baseline_metrics.json").read_text())
    base = preds["none"] if "none" in preds else next(iter(preds.values()))
    key = "benchmark_id"
    pcol = next(c for c in base.columns if c in ("pred_class", "predicted_class", "pred", "prediction", "primary_class"))
    rows = []
    for v, p in preds.items():
        m = base[[key, pcol]].merge(p[[key, pcol]], on=key, suffixes=("_none", "_variant"))
        ch = m[pcol + "_none"] != m[pcol + "_variant"]
        rows.append(dict(variant=v, ls_bands=TOKENS[v], objects=len(m), changed=int(ch.sum()), changed_pct=round(100 * float(ch.mean()), 4)))
    t = pd.DataFrame(rows)
    t.to_csv(a.out / "coarse_changes.csv", index=False)
    (a.out / "coarse_metrics.json").write_text(json.dumps(acc, indent=1, default=str))
    print(t.to_string(index=False))
    RI.write_args(a, ("truth", "manifest"), t0=t0)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
