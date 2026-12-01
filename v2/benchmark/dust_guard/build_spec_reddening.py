#!/usr/bin/env python3
"""Spectroscopic reddening of the APOGEE calibration stars (task "mo", 2026-12-01): E(BP-RP) of each star = observed Gaia (BP-RP) minus the intrinsic colour that its APOGEE Teff, log g and [Fe/H]
predict, the relation being fitted on the stars that have almost no reddening (|b| > 30 deg and SFD E(B-V) < 0.03).  This is an extinction estimate that does not use a dust map, a Gaia distance or
Gaia's own GSP-Phot, so the SFD column and the fraction in front of the star can be compared with it.

    python build_spec_reddening.py --giants ../giants/calibration --out OUT.csv.gz
"""

from __future__ import annotations

import argparse
import math
from pathlib import Path

import sys

import numpy as np
import pandas as pd
from sklearn.linear_model import RidgeCV
from sklearn.model_selection import KFold, cross_val_predict
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import PolynomialFeatures, StandardScaler

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import run_info as RI  # noqa: E402

E_BPRP_PER_EBV = 1.339  # Classifier/subclass.py (the factor the classifier itself uses)


def galactic(ra, dec):
    r, d = np.radians(ra), np.radians(dec)
    x, y, z = np.cos(d) * np.cos(r), np.cos(d) * np.sin(r), np.sin(d)
    gx = -0.0548755604 * x - 0.8734370902 * y - 0.4838350155 * z
    gy = 0.4941094279 * x - 0.4448296300 * y + 0.7469822445 * z
    gz = -0.8676661490 * x - 0.1980763734 * y + 0.4559837762 * z
    return np.degrees(np.arctan2(gy, gx)) % 360.0, np.degrees(np.arcsin(np.clip(gz, -1, 1)))


def features(d):
    return np.c_[5040.0 / d.truth_apogee_teff, d.truth_apogee_logg, d.truth_apogee_feh.fillna(-0.2)]


def build(giants: Path) -> pd.DataFrame:
    a = pd.read_csv(giants / "apogee.csv.gz", low_memory=False).merge(pd.read_csv(giants / "apogee_sfd_ebv.csv.gz"), on="cal_id")
    a["l"], a["b"] = galactic(a.ra.to_numpy(float), a.dec.to_numpy(float))
    a["plx_snr"] = a.gaia_dr3__parallax / a.gaia_dr3__parallax_error
    ok = a.gaia_dr3__bp_rp.notna() & a.truth_apogee_teff.notna() & a.truth_apogee_logg.notna() & (a.gaia_dr3__ruwe < 1.4)
    clean = ok & (a.b.abs() > 30) & (a.sfd_ebv < 0.03) & (a.truth_apogee_teff < 8000)
    model = make_pipeline(PolynomialFeatures(3), StandardScaler(), RidgeCV(alphas=np.logspace(-3, 2, 12)))
    X, y = features(a[clean]), a.gaia_dr3__bp_rp[clean].to_numpy(float)
    cv = cross_val_predict(model, X, y, cv=KFold(5, shuffle=True, random_state=20261201))
    resid = y - cv
    model.fit(X, y)
    a["bprp0_spec"] = np.nan
    a.loc[ok, "bprp0_spec"] = model.predict(features(a[ok]))
    a["e_bprp_spec"] = a.gaia_dr3__bp_rp - a.bprp0_spec
    a["e_bprp_sfd_full"] = E_BPRP_PER_EBV * a.sfd_ebv
    a.attrs["fit"] = dict(n=int(clean.sum()), cv_rms=float(np.sqrt(np.mean(resid**2))), cv_mad=float(1.4826 * np.median(np.abs(resid - np.median(resid)))))
    return a


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--giants", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    t0 = RI.start()
    d = build(a.giants)
    keep = ["cal_id", "ra", "dec", "l", "b", "gaia_dr3__phot_g_mean_mag", "gaia_dr3__bp_rp", "gaia_dr3__parallax", "gaia_dr3__parallax_error", "plx_snr", "gaia_dr3__ruwe", "truth_apogee_teff", "truth_apogee_logg", "truth_apogee_feh",
            "truth_group", "sfd_ebv", "bprp0_spec", "e_bprp_spec", "e_bprp_sfd_full"]
    d[keep].to_csv(a.out, index=False)
    RI.write(a.out, inputs=[a.giants / "apogee.csv.gz", a.giants / "apogee_sfd_ebv.csv.gz"], t0=t0, note=f"task mo: spectroscopic reddening of the APOGEE calibration stars; intrinsic-colour fit {d.attrs['fit']}")
    print(d.attrs["fit"])


if __name__ == "__main__":
    main()
