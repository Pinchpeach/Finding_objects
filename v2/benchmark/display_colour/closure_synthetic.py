#!/usr/bin/env python3
"""M0 of PREREG_DISPLAY_2026-12-01.md: closure of the photometric colour method on synthetic SEDs (offline).

    python closure_synthetic.py --out DIR

Synthetic Legacy Surveys g r i z AB magnitudes of black bodies (3000-30000 K), power laws f_lambda ~ lambda^a (a = -3 ... 0) and a break galaxy (a 4500 K black body with a 0.6 step below 4000 A) are made at the
filters' PIVOT wavelengths only (no filter width, no lines, no noise), run through ``object_colour.apparent_colours`` and compared with the CIE colour of the SED itself (Delta E*ab, CIE76), for both
interpolations (``pchip`` the default, ``linear``).  Also: the colour difference between the 5 nm integration grid and a 1 nm grid.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
V2 = HERE.parents[1]
sys.path.insert(0, str(V2 / "app"))
sys.path.insert(0, str(V2 / "benchmark"))
import object_colour as oc  # noqa: E402
import run_info as RI  # noqa: E402


def seds() -> dict:
    out = {f"BB{int(t)}": (lambda lam_A, t=t: oc.planck_flambda(lam_A / 10.0, [t])[0]) for t in (3000, 3500, 4000, 4500, 5000, 5800, 7000, 8500, 10000, 15000, 20000, 30000)}
    out.update({f"PL{a:+g}": (lambda lam_A, a=a: lam_A**a) for a in (-3.0, -2.0, -1.0, 0.0)})
    out["break_gal"] = lambda lam_A: oc.planck_flambda(lam_A / 10.0, [4500.0])[0] * np.where(lam_A < 4000.0, 0.6, 1.0)
    return out


def photometry_row(sed, r_mag: float = 18.0) -> dict:
    lam = np.array([oc.PIVOT["ls"][b] for b in "griz"])
    m = -2.5 * np.log10(sed(lam) * lam**2)  # AB: f_nu ~ f_lambda lambda^2
    m = m - m[1] + r_mag
    d = {f"std_mag__ls_{b}": float(x) for b, x in zip("griz", m)}
    d.update({f"std_magerr__ls_{b}": 0.02 for b in "griz"})
    return d


def direct_rgb(sed, lam_nm=None):
    lam_nm = oc.LAM_NM if lam_nm is None else lam_nm
    f = sed(lam_nm * 10.0)[None, :]
    return oc.xyz_to_rgb8(oc.xyz_from_flambda(lam_nm, f))[0]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    t0 = RI.start()
    a.out.mkdir(parents=True, exist_ok=True)
    s = seds()
    df = pd.DataFrame([photometry_row(f) for f in s.values()])
    rows = []
    for mode in ("pchip", "linear"):
        oc.INTERPOLATION = mode
        res = oc.apparent_colours(df)
        assert res.ok.all()
        for i, (name, sed) in enumerate(s.items()):
            ref = direct_rgb(sed)
            rows.append(dict(sed=name, interpolation=mode, delta_e=float(oc.delta_e_ab(res.rgb[i][None, :], ref[None, :])[0]), rgb_method="%d,%d,%d" % tuple(res.rgb[i]), rgb_direct="%d,%d,%d" % tuple(ref)))
    oc.INTERPOLATION = "pchip"
    t = pd.DataFrame(rows)
    t.round(3).to_csv(a.out / "closure_by_sed.csv", index=False)
    summ = t.groupby("interpolation").delta_e.agg(n="size", median="median", p90=lambda x: float(np.percentile(x, 90)), max="max").reset_index()
    summ["sed_group"] = "all"
    for grp, pat in (("black bodies", "BB"), ("power laws", "PL"), ("break galaxy", "break")):
        sub = t[t.sed.str.startswith(pat)].groupby("interpolation").delta_e.agg(n="size", median="median", p90=lambda x: float(np.percentile(x, 90)), max="max").reset_index()
        sub["sed_group"] = grp
        summ = pd.concat([summ, sub], ignore_index=True)
    summ.round(3).to_csv(a.out / "closure_summary.csv", index=False)
    # the integration step: 5 nm against 1 nm
    fine = np.arange(380.0, 780.01, 1.0)
    g = []
    for name, sed in s.items():
        a5 = oc.xyz_to_rgb8(oc.xyz_from_flambda(oc.LAM_NM, sed(oc.LAM_NM * 10.0)[None, :]))
        a1 = oc.xyz_to_rgb8(oc.xyz_from_flambda(fine, sed(fine * 10.0)[None, :]))
        g.append(dict(sed=name, delta_e_5nm_vs_1nm=float(oc.delta_e_ab(a5, a1)[0])))
    pd.DataFrame(g).round(4).to_csv(a.out / "grid_5nm_vs_1nm.csv", index=False)
    RI.write(a.out, t0=t0, note="PREREG_DISPLAY M0: closure of the photometric colour on synthetic SEDs; INTERPOLATION pchip and linear")
    print(summ.round(2).to_string(index=False))
    print("5 nm vs 1 nm: max Delta E", round(max(x["delta_e_5nm_vs_1nm"] for x in g), 4))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
