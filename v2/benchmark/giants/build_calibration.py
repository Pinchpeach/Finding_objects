#!/usr/bin/env python3
"""The calibration sample of task "처": red giants, cool dwarfs and AGB stars that are NOT in the frozen Kepler RGB/AGB list (2026-11-30).

    python build_calibration.py --out calibration

Built from tables that are already committed (no archive is asked), so the sample cannot drift:

* ``benchmark/bright_truth/apogee.csv.gz``     APOGEE DR17 stars with Gaia DR3 photometry, parallax, GSP-Phot / GSP-Spec and LAMOST parameters (``build_bright_truth.py``,
                                               RA slices across the survey).  Truth = APOGEE log g and Teff, the same luminosity-class definition as ``evaluate_bright.strict_giants``:
                                               III  APOGEE log g <= Ciardi (2011) limit and < 3.5;   IV  <= the limit, >= 3.5;   V  above the limit.
* ``benchmark/agb_truth/agb_chemistry_truth.csv.gz``  Suh (2021) AGB stars with Gaia, 2MASS, AllWISE columns (``build_agb_chemistry_truth.py``).

Rules fixed before any variant is measured (each is written into ``manifest.json`` with the SHA-256 of the inputs and of the outputs):
1. an object within 3'' of an object of the frozen list ``Classifier/truth/fixed/rgb_agb_truth.csv`` is dropped (disjoint by coordinates; the count is in the manifest);
2. APOGEE groups: ``RG`` = III and APOGEE Teff < 5500 K (the classifier's ``GIANT_TEFF_MAX``); ``HOT_GIANT`` = III and Teff >= 5500 K; ``SUBGIANT`` = IV; ``DWARF`` = V;
3. the **dwarf control group** is matched in colour and brightness: ``matched`` is true for a star whose (BP-RP) and G lie between the 5th and 95th percentile of the RG group
   (the percentiles are computed on the RG group before the control is looked at and are in the manifest);
4. Suh stars: ``AGB_O`` / ``AGB_C`` by the catalogue's own table (``chem``); the classifier's ``AGB_MAX_MKS`` veto is NOT used here.
Output: ``apogee.csv.gz``, ``suh.csv.gz`` (columns named as the classifier rows are, plus ``truth_*`` columns), ``manifest.json``.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
V2 = HERE.parents[1]
sys.path.insert(0, str(V2 / "benchmark"))
import run_info as RI  # noqa: E402

MATCH_ARCSEC = 3.0
GIANT_TEFF_MAX = 5500.0


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def near(ra, dec, ra0, dec0, arcsec):
    """True where (ra, dec) lies within ``arcsec`` of any of (ra0, dec0) (small-angle, fine at 3'')."""
    ra, dec = np.asarray(ra, float), np.asarray(dec, float)
    hit = np.zeros(len(ra), bool)
    o = np.argsort(dec)
    ds = dec[o]
    for r0, d0 in zip(ra0, dec0):
        lo, hi = np.searchsorted(ds, d0 - arcsec / 3600), np.searchsorted(ds, d0 + arcsec / 3600)
        if hi > lo:
            idx = o[lo:hi]
            dra = ((ra[idx] - r0 + 180) % 360 - 180) * np.cos(np.radians(d0))
            ok = (dra * 3600) ** 2 + ((dec[idx] - d0) * 3600) ** 2 <= arcsec**2
            hit[idx[ok]] = True
    return hit


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    t0 = RI.start()
    a.out.mkdir(parents=True, exist_ok=True)
    frozen_p = V2 / "Classifier" / "truth" / "fixed" / "rgb_agb_truth.csv"
    apo_p = V2 / "benchmark" / "bright_truth" / "apogee.csv.gz"
    suh_p = V2 / "benchmark" / "agb_truth" / "agb_chemistry_truth.csv.gz"
    fz = pd.read_csv(frozen_p)
    man: dict = {"rule": __doc__.split("Rules fixed")[1].split("Output:")[0].strip(), "inputs": {p.name: sha256(p) for p in (frozen_p, apo_p, suh_p)}}

    # ---- APOGEE -------------------------------------------------------------------------------------------------------------------------------------------
    d = pd.read_csv(apo_p, low_memory=False, dtype={"ap_Flags": str})
    n0 = len(d)
    d = d.dropna(subset=["apo_teff", "apo_logg", "g_Gmag"]).reset_index(drop=True)
    ov = near(d.ra, d.dec, fz.ra, fz.dec, MATCH_ARCSEC)
    man["apogee"] = {"rows_in_file": n0, "with_apogee_teff_logg_and_G": len(d), "dropped_within_3arcsec_of_frozen_list": int(ov.sum())}
    d = d[~ov].reset_index(drop=True)
    lim = np.where(d.apo_teff <= 4250, 4.0, np.where(d.apo_teff < 6000, 5.2 - 2.8e-4 * d.apo_teff, 3.5))
    d["truth_lum"] = np.where((d.apo_logg <= lim) & (d.apo_logg < 3.5), "III", np.where(d.apo_logg <= lim, "IV", "V"))
    d["truth_group"] = np.select([(d.truth_lum == "III") & (d.apo_teff < GIANT_TEFF_MAX), d.truth_lum == "III", d.truth_lum == "IV"], ["RG", "HOT_GIANT", "SUBGIANT"], "DWARF")
    bprp = d.g_BPmag - d.g_RPmag
    rg = d.truth_group == "RG"
    qc, qg = bprp[rg].quantile([0.05, 0.95]).round(3).tolist(), d.g_Gmag[rg].quantile([0.05, 0.95]).round(3).tolist()
    d["matched"] = bprp.between(*qc) & d.g_Gmag.between(*qg)
    man["apogee"].update(match_range_bp_rp=qc, match_range_G=qg, groups={k: int(v) for k, v in d.truth_group.value_counts().items()}, matched={k: int(v) for k, v in d[d.matched].truth_group.value_counts().items()})
    out = pd.DataFrame(
        {
            "cal_id": "APO-" + d.apo_id.astype(str),
            "ra": d.ra,
            "dec": d.dec,
            "gaia_dr3__phot_g_mean_mag": d.g_Gmag,
            "gaia_dr3__bp_rp": bprp,
            "gaia_dr3__parallax": d.g_Plx,
            "gaia_dr3__parallax_error": d.g_e_Plx,
            "gaia_dr3__ruwe": d.g_RUWE,
            "gaia_dr3__teff_gspphot": d.ap_Teff,
            "gaia_dr3__logg_gspphot": d.ap_logg,
            "gaia_dr3__teff_gspspec": d["ap_Teff-S"],
            "gaia_dr3__logg_gspspec": d["ap_logg-S"],
            "gaia_dr3__mh_gspspec": d["ap_[M/H]-S"],
            "gaia_dr3__flags_gspspec": d.ap_Flags,
            "lamost_dr_catalog__lasp_teff": d.lam_Teff,
            "lamost_dr_catalog__lasp_logg": d.lam_logg,
            "lamost_dr_catalog__lasp_feh": d["lam_[Fe/H]"],
            "truth_apogee_teff": d.apo_teff,
            "truth_apogee_logg": d.apo_logg,
            "truth_apogee_feh": d.apo_feh,
            "truth_lum": d.truth_lum,
            "truth_group": d.truth_group,
            "matched": d.matched,
        }
    )
    out.to_csv(a.out / "apogee.csv.gz", index=False, compression="gzip")

    # ---- Suh (2021) AGB stars -----------------------------------------------------------------------------------------------------------------------------
    s = pd.read_csv(suh_p, low_memory=False)
    ovs = near(s.ra, s.dec, fz.ra, fz.dec, MATCH_ARCSEC)
    man["suh"] = {"rows_in_file": len(s), "dropped_within_3arcsec_of_frozen_list": int(ovs.sum())}
    s = s[~ovs].reset_index(drop=True)
    so = pd.DataFrame(
        {
            "cal_id": "SUH-" + s.agb_id.astype(str),
            "ra": s.ra,
            "dec": s.dec,
            "gaia_dr3__phot_g_mean_mag": s.g_gmag,
            "gaia_dr3__bp_rp": s.g_bp - s.g_rp,
            "gaia_dr3__parallax": s.g_plx,
            "gaia_dr3__parallax_error": s.g_eplx,
            "gaia_dr3__ruwe": s.g_ruwe,
            "2mass_psc__Kmag": s.tm_ks,
            "2mass_psc__Jmag": s.tm_j,
            "2mass_psc__Hmag": s.tm_h,
            "allwise__W1mag": s.aw_w1,
            "allwise__W2mag": s.aw_w2,
            "allwise__W3mag": s.aw_w3,
            "allwise__W4mag": s.aw_w4,
            "gaia_lpv_frequency": s.lpv_frequency,
            "gaia_lpv_amplitude": s.lpv_amplitude,
            "truth_group": np.where(s.chem == "C", "AGB_C", "AGB_O"),
        }
    )
    so.to_csv(a.out / "suh.csv.gz", index=False, compression="gzip")
    man["suh"]["groups"] = {k: int(v) for k, v in so.truth_group.value_counts().items()}
    man["outputs"] = {p.name: sha256(p) for p in (a.out / "apogee.csv.gz", a.out / "suh.csv.gz")}
    (a.out / "manifest.json").write_text(json.dumps(man, indent=1, ensure_ascii=False) + "\n")
    print(json.dumps({k: v for k, v in man.items() if k != "rule"}, indent=1, ensure_ascii=False))
    RI.write_args(a, (), t0=t0)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
