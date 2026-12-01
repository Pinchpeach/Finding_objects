#!/usr/bin/env python3
"""Field-to-field dispersion of the Chandra type-1 counts against Poisson (task "bo", prediction P7) and the COSMOS densities against the literature (P8).

    python dispersion_vs_poisson.py --census results/census/census_by_field.csv --fields-file ../deep_cosmos_confirmation/fields_all26.csv --out results/census

Per LS r bin: the 26 fields have equal area, so the Poisson null is ``n_i ~ Poisson(mean)``; the index of dispersion D = sum (n_i - mean)^2 / mean has chi-square(k - 1) under the
null (the conditional test of Poisson dispersion; Cochran 1954).  Clustering of the type 1 AGN (and the depth of the Chandra COSMOS Legacy exposure, which is not uniform
over the field) adds variance, D / (k - 1) > 1.  The same table lists the half (calibration 1-9, confirmation 10-26) densities and their ratio, and the density against the
Palanque-Delabrouille et al. 2016 (A&A 587, A41) Table 7 values (per 0.5 mag pairs summed; mean of PLE and PLE+LEDE) in LITERATURE_QSO_PRIOR_BINS_2026-12-01.md.
Exploratory (seen after the variant output, not pre-registered): the Spearman correlation of a field's type-1 count with the angular distance of its centre from the COSMOS centre
(RA 150.12, Dec +2.21 deg, approximate), because the Chandra COSMOS Legacy exposure is not uniform over the field and the calibration fields (1-9) lie nearer the centre than the confirmation fields.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

B = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(B))
import run_info as RI  # noqa: E402

# PD16 Table 7, r bins 22-23 and 23-24, deg^-2 (PLE, PLE+LEDE), from LITERATURE_QSO_PRIOR_BINS_2026-12-01.md (Table 7 per 10,000 deg^2; two 0.5 mag rows summed)
PD16 = {(22.0, 23.0): (649595 + 841048, 600426 + 754956), (23.0, 24.0): (1083262 + 1390804, 948101 + 1190284)}
# Angular two-point amplitudes w(theta) = A theta^-delta, theta in arcmin (LITERATURE_QSO_PRIOR_BINS_2026-12-01.md, clustering section; all READ ORIGINAL by the literature helper):
#   Elyiv+12 (arXiv 1111.5982) Table 5, soft XMM-LSS point sources: theta0 = 1.5 arcsec, gamma = 1.80 -> A = (1.5/60)^0.8 arcmin^0.8, delta = 0.8
#   Myers+07a (astro-ph/0612190): A = 0.0493, delta = 0.928 (g < 21 SDSS photometric quasars, mean z 1.4)
#   Myers+06 (astro-ph/0510371): A = 0.066, delta = 0.98 (all z); Table 1 per-z maximum A = 0.218 (z_phot 1.20, gamma = 1.98 fixed)
CLUSTERING = {"Elyiv+12 soft": ((1.5 / 60) ** 0.8, 0.8), "Myers+07a": (0.0493, 0.928), "Myers+06 all z": (0.066, 0.98), "Myers+06 per-z maximum": (0.218, 0.98)}
VVDS = {(22.0, 23.0): 131.0, (23.0, 24.0): 145.0}  # deg^-2 (spectroscopic BLAGN counts of the literature note)


def circle_integral(delta: float, n: int = 4_000_000, seed: int = 1) -> float:
    """Mean of theta^-delta over pairs of points uniform in a circle of unit diameter (Monte Carlo): sigma_omega^2 = A * D^-delta * this, D the cell diameter in arcmin."""
    rng = np.random.default_rng(seed)

    def pts():
        r, t = 0.5 * np.sqrt(rng.random(n)), 2 * np.pi * rng.random(n)
        return r * np.cos(t), r * np.sin(t)

    (x1, y1), (x2, y2) = pts(), pts()
    return float(np.mean(np.hypot(x1 - x2, y1 - y2) ** -delta))


def poisson_trend(n: np.ndarray, x: np.ndarray) -> dict:
    """Poisson regression ln(mean) = a + b x (maximum likelihood); Pearson chi-square per degree of freedom (k - 2) and the likelihood-ratio p of b = 0."""
    from scipy.optimize import minimize

    def nll(p):
        mu = np.exp(p[0] + p[1] * x)
        return float((mu - n * np.log(mu)).sum())

    fit = minimize(nll, [np.log(max(n.mean(), 1e-3)), 0.0], method="BFGS")
    mu = np.exp(fit.x[0] + fit.x[1] * x)
    chi2 = float(((n - mu) ** 2 / mu).sum())
    mu0 = np.full_like(n, n.mean())
    d0 = 2 * float((n * np.log(np.where(n > 0, n / mu0, 1)) - (n - mu0)).sum())
    d1 = 2 * float((n * np.log(np.where(n > 0, n / mu, 1)) - (n - mu)).sum())
    return dict(slope_per_deg=float(fit.x[1]), pearson_chi2_per_dof=chi2 / (len(n) - 2), p_slope=float(stats.chi2.sf(d0 - d1, 1)))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--census", type=Path, required=True)
    ap.add_argument("--fields-file", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    t0 = RI.start()
    c = pd.read_csv(a.census)
    rows = []
    for (lo, hi), g in c.groupby(["r_lo", "r_hi"]):
        for h, x in [("all", g), ("cal", g[g.half == "cal"]), ("conf", g[g.half == "conf"])]:
            n = x.n_type1.to_numpy(float)
            k, mean = len(n), n.mean()
            d = float(((n - mean) ** 2).sum() / mean) if mean > 0 else np.nan
            area = float(x.area_deg2.sum())
            row = dict(half=h, r_lo=lo, r_hi=hi, fields=k, area_deg2=round(area, 4), type1_total=int(n.sum()), type1_per_field_mean=round(mean, 3), type1_per_field_var=round(float(n.var(ddof=1)), 3),
                       var_over_mean=round(float(n.var(ddof=1) / mean), 3) if mean > 0 else np.nan, dispersion_chi2=round(d, 2) if mean > 0 else np.nan, dof=k - 1,
                       p_overdispersed=round(float(stats.chi2.sf(d, k - 1)), 4) if mean > 0 else np.nan, type1_dens_deg2=round(n.sum() / area, 1))
            rows.append(row)
    t = pd.DataFrame(rows)
    # field-to-field range of the share per half (same bins), and the literature densities
    lit = []
    for (lo, hi), v in PD16.items():
        al = t[(t.half == "all") & (t.r_lo == lo)].iloc[0]
        ple, lede = v[0] / 1e4, v[1] / 1e4
        lit.append(dict(r_lo=lo, r_hi=hi, cosmos_type1_deg2=al.type1_dens_deg2, pd16_ple_deg2=round(ple, 1), pd16_lede_deg2=round(lede, 1), pd16_mean_deg2=round((ple + lede) / 2, 1), ratio_to_pd16_mean=round(al.type1_dens_deg2 / ((ple + lede) / 2), 3),
                        vvds_blagn_deg2=VVDS[(lo, hi)], ratio_to_vvds=round(al.type1_dens_deg2 / VVDS[(lo, hi)], 3)))
    # exploratory: the count against the distance from the COSMOS centre
    f = pd.read_csv(a.fields_file)
    f["sep_deg"] = np.hypot((f.ra - 150.12) * np.cos(np.radians(2.21)), f.dec - 2.21)
    dist = []
    for lo, hi in [(22.0, 23.0), (23.0, 24.0), (24.0, 25.0), (25.0, 26.0), (23.0, 25.0)]:
        g = c[(c.r_lo >= lo) & (c.r_hi <= hi)].groupby("field").agg(n=("n_type1", "sum"), half=("half", "first")).reset_index().merge(f[["name", "sep_deg"]], left_on="field", right_on="name")
        rho, p = stats.spearmanr(g.sep_deg, g.n)
        dist.append(dict(r_lo=lo, r_hi=hi, fields=len(g), spearman_rho=round(float(rho), 3), p_value=round(float(p), 4), mean_count_cal=round(float(g[g.half == "cal"].n.mean()), 3),
                         mean_count_conf=round(float(g[g.half == "conf"].n.mean()), 3), mean_sep_cal_deg=round(float(g[g.half == "cal"].sep_deg.mean()), 3), mean_sep_conf_deg=round(float(g[g.half == "conf"].sep_deg.mean()), 3)))
    # the expected excess of the variance over Poisson from the angular clustering of the type 1 AGN (cell = the circle of the field, diameter D)
    area1 = float(c.area_deg2.iloc[0])
    diam = 2 * 60 * float(np.sqrt(area1 / np.pi))
    clus = []
    for name, (amp, delta) in CLUSTERING.items():
        sig2 = amp * diam ** -delta * circle_integral(delta)
        for mean in (1.0, 2.3, 3.0, 4.0):
            clus.append(dict(source=name, A_arcmin_delta=round(amp, 4), delta=delta, cell_diameter_arcmin=round(diam, 2), sigma_omega2=round(sig2, 4), mean_count=mean, var_over_mean_expected=round(1 + mean * sig2, 3)))
    # the dispersion left after a log-linear trend with the distance from the centre
    trend = []
    for lo, hi in [(22.0, 23.0), (23.0, 24.0), (24.0, 25.0), (25.0, 26.0), (23.0, 25.0)]:
        g = c[(c.r_lo >= lo) & (c.r_hi <= hi)].groupby("field").agg(n=("n_type1", "sum")).reset_index().merge(f[["name", "sep_deg"]], left_on="field", right_on="name")
        n_, x_ = g.n.to_numpy(float), g.sep_deg.to_numpy(float)
        trend.append(dict(r_lo=lo, r_hi=hi, fields=len(g), var_over_mean_constant=round(float(n_.var(ddof=1) / n_.mean()), 3), **{k: round(v, 4) for k, v in poisson_trend(n_, x_).items()}))
    a.out.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(clus).to_csv(a.out / "clustering_excess_expected.csv", index=False)
    pd.DataFrame(trend).to_csv(a.out / "dispersion_after_distance_trend.csv", index=False)
    pd.DataFrame(dist).to_csv(a.out / "count_vs_distance_from_centre.csv", index=False)
    t.to_csv(a.out / "dispersion_vs_poisson.csv", index=False)
    pd.DataFrame(lit).to_csv(a.out / "density_vs_literature.csv", index=False)
    RI.write(a.out, inputs=[a.census, a.fields_file], t0=t0, note="task bo: dispersion of the per-field type-1 counts against Poisson (P7) and densities against the literature (P8)")
    print(t.to_string(index=False)); print(pd.DataFrame(lit).to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
