#!/usr/bin/env python3
"""Run ``axes/physical.py`` on the calibration sample (task "처", 2026-11-30) with one variant of ``V2_GIANT_EVIDENCE`` and count what it names.

    python evaluate_calibration.py --cal calibration --variant "" --out OUT/v0          # the classifier as it is
    python evaluate_calibration.py --cal calibration --variant teff_colour --out OUT/v1
    python evaluate_calibration.py --cal calibration --variant teff_colour_guarded --out OUT/v2
    python evaluate_calibration.py --cal calibration --ebv calibration/apogee_sfd_ebv.csv.gz --variant teff_colour --out OUT/v1e   # dereddened colours (Suh rows: unchanged)

The variant is the value of ``V2_GIANT_EVIDENCE`` (comma list of per-evidence toggles; empty = unchanged behaviour).  For every ``truth_group`` the share named ``RED_GIANT`` (or
``AGB`` / ``RGB``) is written to ``by_group.csv`` and, for the APOGEE dwarf control, the same on the colour / brightness matched part; ``rows.csv.gz`` keeps every row's answer so
two variants can be compared object by object (``compare_variants.py``).  The APOGEE rows carry no extinction columns, so the CMD route runs on observed colour and G, as in
``benchmark/evaluate_bright.py``.  ``--blank-teff`` removes every Teff the classifier could read (GSP-Phot, GSP-Spec, LAMOST) to see the route that must work without one.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
V2 = HERE.parents[1]
sys.path.insert(0, str(V2 / "benchmark"))
import run_info as RI  # noqa: E402


def clean(r: dict) -> dict:
    return {k: v for k, v in r.items() if not (isinstance(v, float) and math.isnan(v)) and v is not pd.NA and v is not None}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cal", type=Path, required=True)
    ap.add_argument("--variant", default="")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--blank-teff", action="store_true")
    ap.add_argument("--sets", default="apogee,suh")
    ap.add_argument("--ebv", type=Path, default=None, help="calibration/apogee_sfd_ebv.csv.gz: puts the SFD E(B-V) into the APOGEE rows as ``std_ebv`` (the column the pipeline reads), so the colour is dereddened")
    a = ap.parse_args()
    t0 = RI.start()
    os.environ["V2_GIANT_EVIDENCE"] = a.variant  # read by axes/physical.py at import
    sys.path.insert(0, str(V2 / "Classifier"))
    from axes import physical as PHYS  # noqa: E402

    a.out.mkdir(parents=True, exist_ok=True)
    frames = []
    for name in a.sets.split(","):
        d = pd.read_csv(a.cal / f"{name}.csv.gz", low_memory=False, dtype={"gaia_dr3__flags_gspspec": str})
        d["set"] = name
        if a.ebv is not None and name == "apogee":
            d = d.merge(pd.read_csv(a.ebv), on="cal_id", how="left")
        recs = []
        for r in d.to_dict("records"):
            row = clean(r)
            if "sfd_ebv" in row:
                row["std_ebv"] = row.pop("sfd_ebv")
            if a.blank_teff:
                for k in ("gaia_dr3__teff_gspphot", "gaia_dr3__teff_gspspec", "lamost_dr_catalog__lasp_teff"):
                    row.pop(k, None)
            res = PHYS.classify(row)
            recs.append(dict(cal_id=r["cal_id"], set=name, truth_group=r["truth_group"], matched=r.get("matched"), truth_lum=r.get("truth_lum"), truth_apogee_logg=r.get("truth_apogee_logg"), truth_apogee_teff=r.get("truth_apogee_teff"),
                             bp_rp=r.get("gaia_dr3__bp_rp"), g=r.get("gaia_dr3__phot_g_mean_mag"), plx_snr=(r.get("gaia_dr3__parallax") / r["gaia_dr3__parallax_error"]) if r.get("gaia_dr3__parallax_error") else None,
                             physical_class=res["label"], physical_status=res["status"]))
        frames.append(pd.DataFrame(recs))
    R = pd.concat(frames, ignore_index=True)
    R.to_csv(a.out / "rows.csv.gz", index=False, compression="gzip")
    R["named_giant"] = R.physical_class.isin(["RED_GIANT", "RGB", "AGB"])
    g = R.groupby(["set", "truth_group"]).agg(n=("cal_id", "size"), named_giant=("named_giant", "sum")).reset_index()
    g["share"] = (g.named_giant / g.n).round(4)
    gm = R[R.matched == True].groupby(["set", "truth_group"]).agg(n=("cal_id", "size"), named_giant=("named_giant", "sum")).reset_index()  # noqa: E712
    gm["share"] = (gm.named_giant / gm.n).round(4)
    gm.insert(2, "subset", "matched")
    g.insert(2, "subset", "all")
    T = pd.concat([g, gm], ignore_index=True)
    T.insert(0, "variant", a.variant or "none")
    T.to_csv(a.out / "by_group.csv", index=False)
    st = R.groupby(["truth_group", "physical_status"]).size().rename("n").reset_index()
    st.to_csv(a.out / "by_status.csv", index=False)
    with pd.option_context("display.width", 200):
        print(T.to_string(index=False))
    RI.write_args(a, ("cal",), t0=t0)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
