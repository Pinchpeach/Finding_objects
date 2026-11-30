#!/usr/bin/env python3
"""Which input is missing when an RGB / AGB truth object stays ``STAR_LIKE_NO_VALIDATED_PHYSICAL_STATE`` (task "처", 2026-11-30).

    python diagnose_rows.py --rows ROWS.csv.gz --baseline independent_truth_predictions.csv --out OUT [--label B]

``ROWS.csv.gz`` is the output of ``collect_rows.py`` (the row the classifier received for every truth object).  The classifier is run again on those rows
(``Classifier/axes/physical.py``, nothing changed) and every object is put in the **first** branch of ``physical.classify`` that stopped it, so the branches do not overlap:

    CLASSIFIED_FLAME / CLASSIFIED_LOGG / CLASSIFIED_CMD / CLASSIFIED_OTHER   a red giant was named (``physical_class == RED_GIANT``)
    NO_GAIA_ROW          the picked row has no Gaia astrophysical-parameter row at all (no ``dsc`` probability, no GSP-Phot)
    OFFSET_GT_3ARCSEC    the picked row lies > 3'' from the truth position (another star may have been read)
    NO_INPUT             ``star_luminosity_class`` has no input: no usable parallax + photometry, no spectroscopic logg, no GSP-Phot Teff + logg
    PLX_SNR_LT_5         there is a parallax, but S/N < 5, and no other luminosity input
    LUM_V / LUM_IV       the luminosity class is dwarf (V) or subgiant (IV) (CMD, spectroscopic or GSP-Phot log g)
    LUM_III_TEFF_MISSING class III (CMD, spectroscopic or GSP-Phot log g) but no Teff (``physical._teff``: GSP-Spec / LAMOST, else GSP-Phot) to test < 5500 K
    TEFF_GE_5500         class III but Teff >= GIANT_TEFF_MAX
    OTHER                anything else (checked by hand)

The truth list is used for the label only (which class the object is), never to choose a rule.  Output: ``branches.csv`` (one line per object), ``branch_counts.csv``
(class x branch), ``reproduction.csv`` (this run against the committed baseline), ``summary.json``, ``run_info.json``.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
V2 = HERE.parents[1]
sys.path.insert(0, str(V2 / "benchmark"))
sys.path.insert(0, str(V2 / "Classifier"))
import run_info as RI  # noqa: E402
from axes import physical as PHYS  # noqa: E402  (loaded the way control_axes does)


def plx_snr(row) -> float | None:
    p, e = PHYS.ROW.num(row, "gaia_dr3__parallax", "parallax", "std_parallax_mas"), PHYS.ROW.num(row, "gaia_dr3__parallax_error", "parallax_error", "std_parallax_err_mas")
    return None if p is None or e is None or e <= 0 else p / e


def has_gaia_row(row) -> bool:
    keys = ("gaia_dr3__teff_gspphot", "teff_gspphot", "gaia_dr3__logg_gspphot", "logg_gspphot", "gaia_dr3__classprob_dsc_combmod_star", "classprob_dsc_combmod_star", "gaia_dr3__parallax", "std_parallax_mas")
    return any(PHYS.ROW.num(row, k) is not None for k in keys) or str(row.get("catalogs", "")).find("Gaia") >= 0


def branch(row: dict) -> dict:
    sub = PHYS._subclass()
    res = PHYS.classify(row)
    out = dict(physical_class=res["label"], physical_status=res["status"])
    teff = PHYS._teff(row)
    logg = PHYS.ROW.num(row, "gaia_dr3__logg_gspphot", "logg_gspphot")
    snr = plx_snr(row)
    lum, rule, basis = sub.star_luminosity_class(row)
    out.update(teff=teff, logg=logg, plx_snr=snr, lum=lum, lum_rule=rule, has_gspphot=bool(teff is not None and logg is not None))
    if res["label"] == "RED_GIANT":
        st = str(res["status"])
        out["branch"] = "CLASSIFIED_FLAME" if "FLAME" in st else "CLASSIFIED_LOGG" if st.endswith("LOGG") else "CLASSIFIED_CMD" if st.endswith("CMD") else "CLASSIFIED_OTHER"
        return out
    if not has_gaia_row(row):
        out["branch"] = "NO_GAIA_ROW"
    elif (row.get("select_sep_arcsec") or 0) > 3.0:
        out["branch"] = "OFFSET_GT_3ARCSEC"
    elif lum is None and rule is None:
        out["branch"] = "PLX_SNR_LT_5" if snr is not None and snr < 5 else "NO_INPUT"
    elif lum in ("V", "VI"):
        out["branch"] = "LUM_V"
    elif lum == "IV":
        out["branch"] = "LUM_IV"
    elif lum == "III" and teff is None:
        out["branch"] = "LUM_III_TEFF_MISSING"  # a giant by luminosity, dropped because ``physical.classify`` also wants a Teff (GSP-Phot / spectroscopic)
    elif lum == "III" and teff >= PHYS.GIANT_TEFF_MAX:
        out["branch"] = "TEFF_GE_5500"
    else:
        out["branch"] = "OTHER"
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--rows", type=Path, required=True)
    ap.add_argument("--baseline", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--label", default="B")
    a = ap.parse_args()
    t0 = RI.start()
    a.out.mkdir(parents=True, exist_ok=True)
    rows = pd.read_csv(a.rows, low_memory=False)
    recs = []
    for r in rows.to_dict("records"):
        b = branch(r)
        recs.append(dict(truth_id=r["truth_id"], truth_class=r["truth_class"], sep_arcsec=r.get("select_sep_arcsec"), **b))
    B = pd.DataFrame(recs)
    B.to_csv(a.out / "branches.csv", index=False)
    cnt = pd.crosstab(B.truth_class, B.branch, margins=True)
    cnt.to_csv(a.out / "branch_counts.csv")
    base = pd.read_csv(a.baseline)
    base = base[base.axis == "physical"][["truth_id", "truth_class", "predicted_class", "status"]].rename(columns={"predicted_class": "base_class", "status": "base_status"})
    base["truth_id"] = base.truth_id.astype(str)
    B["truth_id"] = B.truth_id.astype(str)
    rep = base.merge(B[["truth_id", "physical_class", "physical_status"]], on="truth_id", how="left")
    rep["same_class"] = rep.base_class == rep.physical_class
    rep["same_status"] = rep.base_status == rep.physical_status
    rep.to_csv(a.out / "reproduction.csv", index=False)
    summ = {
        "label": a.label,
        "objects": int(len(B)),
        "reproduced_class": float(rep.same_class[rep.physical_class.notna()].mean()) if rep.physical_class.notna().any() else None,
        "reproduced_status": float(rep.same_status[rep.physical_class.notna()].mean()) if rep.physical_class.notna().any() else None,
        "not_run": int(rep.physical_class.isna().sum()),
        "red_giant_share_by_class": B.groupby("truth_class").physical_class.apply(lambda s: float((s == "RED_GIANT").mean())).round(4).to_dict(),
    }
    (a.out / "summary.json").write_text(json.dumps(summ, indent=1, ensure_ascii=False) + "\n")
    with pd.option_context("display.width", 200, "display.max_columns", 30):
        print(cnt.to_string())
        print(json.dumps(summ, indent=1))
    RI.write_args(a, ("rows", "baseline"), t0=t0)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
