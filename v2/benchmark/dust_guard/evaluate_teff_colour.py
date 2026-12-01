#!/usr/bin/env python3
"""Teff of the red giants from the dereddened Gaia colour, against the APOGEE Teff, for each ``V2_DUST_GUARD`` policy (task "mo", 2026-12-01).

    python evaluate_teff_colour.py --out OUT --policies "" "scale,cap" "scale,cap,sequence" ...

Uses the classifier's own function (``Classifier/axes/physical.teff_from_colour``: Mucciarelli, Bellazzini & Massari 2021, [Fe/H] from GSP-Phot else 0) on the APOGEE ``RG`` stars with the SFD
E(B-V) as ``std_ebv`` (``benchmark/giants/calibration/apogee_sfd_ebv.csv.gz``), so the colour is dereddened by ``subclass._bprp0`` under the policy.  Per |b| bin and half (``cal`` / ``conf``:
20-degree longitude bins, even / odd): number of stars that get a Teff, median and 84th percentile of |Teff_colour - Teff_APOGEE|, the share with an error > 300 K, and the share of the stars
named a giant by ``physical.classify`` with ``teff_colour_guarded``.
"""

from __future__ import annotations

import argparse
import math
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
V2 = HERE.parents[1]
sys.path.insert(0, str(V2 / "benchmark"))
import run_info as RI  # noqa: E402


def clean(r: dict) -> dict:
    return {k: v for k, v in r.items() if not (isinstance(v, float) and math.isnan(v)) and v is not pd.NA and v is not None}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cal", type=Path, default=V2 / "benchmark" / "giants" / "calibration")
    ap.add_argument("--table", type=Path, required=True, help="apogee_spec_reddening.csv.gz (for l, b and the half)")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--policies", nargs="+", required=True)
    ap.add_argument("--halves", default="cal")
    a = ap.parse_args()
    t0 = RI.start()
    os.environ["V2_GIANT_EVIDENCE"] = "teff_colour_guarded"
    sys.path.insert(0, str(V2 / "Classifier"))
    from axes import physical as PHYS  # noqa: E402

    d = pd.read_csv(a.cal / "apogee.csv.gz", low_memory=False, dtype={"gaia_dr3__flags_gspspec": str}).merge(pd.read_csv(a.cal / "apogee_sfd_ebv.csv.gz"), on="cal_id", how="left")
    t = pd.read_csv(a.table, usecols=["cal_id", "l", "b"])
    d = d.merge(t, on="cal_id")
    d["half"] = np.where((np.floor(d.l / 20).astype(int) % 2) == 0, "cal", "conf")
    d["abs_b"] = d.b.abs()
    d = d[d.truth_group == "RG"].copy()
    halves = a.halves.split(",")
    d = d[d.half.isin(halves)]
    recs = []
    for pol in a.policies:
        os.environ["V2_DUST_GUARD"] = pol
        for r in d.to_dict("records"):
            row = clean(r)
            if "sfd_ebv" in row:
                row["std_ebv"] = row.pop("sfd_ebv")
            res = PHYS.teff_from_colour(row, guarded=True)
            lab = PHYS.classify(row)["label"]
            recs.append(dict(policy=pol or "current", cal_id=r["cal_id"], half=r["half"], abs_b=r["abs_b"], teff_apogee=r["truth_apogee_teff"], teff_colour=(res or {}).get("teff"), named_giant=lab in ("RED_GIANT", "RGB", "AGB")))
    R = pd.DataFrame(recs)
    R["err"] = (R.teff_colour - R.teff_apogee).abs()
    rows = []
    for (pol, half), g in R.groupby(["policy", "half"]):
        for lo, hi in ((0, 5), (5, 10), (10, 20), (20, 91), (0, 10)):
            x = g[(g.abs_b >= lo) & (g.abs_b < hi)]
            e = x.err.dropna()
            rows.append(dict(policy=pol, half=half, absb=f"{lo}-{hi}", n=len(x), with_teff=int(len(e)), median_signed=round(float((x.teff_colour - x.teff_apogee).median()), 1) if len(e) else np.nan,
                             median_abs=round(float(e.median()), 1) if len(e) else np.nan, p84_abs=round(float(e.quantile(0.84)), 1) if len(e) else np.nan, share_gt_300=round(float((e > 300).mean()), 3) if len(e) else np.nan,
                             named_giant=int(x.named_giant.sum())))
    a.out.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(a.out / "teff_colour_by_policy.csv", index=False)
    R.to_csv(a.out / "teff_colour_rows.csv.gz", index=False)
    RI.write(a.out, inputs=[a.table, a.cal / "apogee.csv.gz"], t0=t0, note=f"task mo: Teff from the dereddened colour of the APOGEE red giants, policies {a.policies}")
    print(pd.DataFrame(rows).to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
