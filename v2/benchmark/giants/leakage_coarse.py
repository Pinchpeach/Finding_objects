#!/usr/bin/env python3
"""Does a ``V2_GIANT_EVIDENCE`` variant name other things a red giant? (task "처", 2026-11-30)

    python leakage_coarse.py --variant teff_colour --out OUT

Runs ``axes/physical.py`` twice (switch off, switch on) over the committed coarse-benchmark Gaia rows ``benchmark/catalog_features/gaia_dr3_trd.csv.gz`` (8,782 Gaia sources with a
spectroscopic truth: STAR, QSO, GALAXY) and counts, per truth class, the rows whose physical label the variant changes.  There is no ``primary_class`` in these per-catalogue rows, so a QSO or
galaxy is not stopped by the ``NOT_STELLAR_ROUTE`` gate here: the count is an upper bound of what the full pipeline would let through.  Output: ``leakage_by_class.csv``, ``changed_rows.csv``.
"""

from __future__ import annotations

import argparse
import math
import os
import subprocess
import sys
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
V2 = HERE.parents[1]
sys.path.insert(0, str(V2 / "benchmark"))
import run_info as RI  # noqa: E402

KEYS = ["parallax", "parallax_error", "phot_g_mean_mag", "bp_rp", "teff_gspphot", "logg_gspphot", "ruwe", "classprob_dsc_combmod_star", "classprob_dsc_combmod_quasar", "classprob_dsc_combmod_galaxy", "classprob_dsc_combmod_whitedwarf"]


def run(variant: str, rows: list[dict]) -> list[tuple[str, str]]:
    """Labels from a fresh interpreter, because the switch is read when the module is imported."""
    code = (
        "import sys,json,os;sys.path.insert(0,r'%s');from axes import physical as P;rows=json.load(sys.stdin);"
        "print(json.dumps([(P.classify(r)['label'],P.classify(r)['status']) for r in rows]))" % (V2 / "Classifier")
    )
    import json

    p = subprocess.run([sys.executable, "-c", code], input=json.dumps(rows), env=dict(os.environ, V2_GIANT_EVIDENCE=variant), capture_output=True, text=True, check=True)
    return [tuple(x) for x in json.loads(p.stdout)]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--variant", required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    t0 = RI.start()
    a.out.mkdir(parents=True, exist_ok=True)
    d = pd.read_csv(V2 / "benchmark" / "catalog_features" / "gaia_dr3_trd.csv.gz", low_memory=False)
    d["ebpminrp_gspphot"], d["ag_gspphot"] = d["E(BP-RP)"], d["AG"]
    cols = KEYS + ["ebpminrp_gspphot", "ag_gspphot"]
    rows = [{k: v for k, v in r.items() if isinstance(v, float) and not math.isnan(v)} for r in d[cols].to_dict("records")]
    off, on = run("", rows), run(a.variant, rows)
    d["off"], d["on"] = [x[0] for x in off], [x[0] for x in on]
    d["status_on"] = [x[1] for x in on]
    d["changed"] = d.off != d.on
    t = d.groupby("truth_class").agg(n=("changed", "size"), changed=("changed", "sum"), named_giant_off=("off", lambda s: int((s == "RED_GIANT").sum())), named_giant_on=("on", lambda s: int((s == "RED_GIANT").sum()))).reset_index()
    t.insert(0, "variant", a.variant)
    t.to_csv(a.out / "leakage_by_class.csv", index=False)
    d[d.changed][["benchmark_id", "truth_class", "truth_source", "source_id", "phot_g_mean_mag", "bp_rp", "parallax", "parallax_error", "teff_gspphot", "off", "on", "status_on"]].to_csv(a.out / "changed_rows.csv", index=False)
    print(t.to_string(index=False))
    RI.write_args(a, (), t0=t0)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
