#!/usr/bin/env python3
"""PREREG_GAIA_ARMS_2026-12-01.md: three ways to handle Gaia in the colour of a star saturated in Legacy Surveys, on a NEW independent sample, against the colour of its SDSS spectrum.

    python measure_gaia_arms.py --out DIR [--cache DIR] [--dev]

The sample: the stars of the ``sdss_sky`` benchmark (a pseudo-random subset of SDSS spectra, zwarning 0, sciencePrimary, equal-area sky cells; no spectrum in common with the set B of the first Gaia study) with
Legacy Surveys g or r saturated (MASKBITS bits 2 / 3) and Gaia G, BP, RP magnitudes and fluxes (ESA-archive shape).  A star saturated in Legacy Surveys is saturated in Pan-STARRS1 and SDSS too
(``object_colour.apparent_colours``): Gaia is all that is left.  The three arms, all run through the app's colour code on a Gaia-only frame:
  A  the rule of 2.65.0 (flux S/N)                        GAIA_CSTAR_GATE = "off"
  B  the S/N rule AND |C*| < 3 sigma_C* for every row      GAIA_CSTAR_GATE = "cstar3all"
  C  no Gaia colour (hollow glyph)                         GAIA_FALLBACK = False
Delta E*ab (CIE76) of the arm's colour against the colour of the SDSS spectrum (the same CIE integration as M1), SDSS spectra fetched one at a time >= 3 s apart through ``spectra.fetch``.
Rule of the review session (2026-12-01 07:42): B if median Delta E <= 5 AND p90 <= 10 on the stars B colours; otherwise C.  A is not kept.  ``--dev``: sample and independence counts only, no request.
"""

from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import argparse
import hashlib
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
V2 = HERE.parents[1]
sys.path.insert(0, str(V2 / "app"))
sys.path.insert(0, str(V2 / "benchmark"))
sys.path.insert(0, str(HERE))
import http_log  # noqa: E402
import run_info as RI  # noqa: E402
from http_log import LoggedSession  # noqa: E402
from measure_gaia_colour import delta_e, parse_rgb, wilson_free_summary  # noqa: E402

RULES = dict(median=5.0, p90=10.0, min_n=30, near_arcsec=2.0, bright_g=14.0, boot=2000)
SEED = 20261201
GAIA_COLS = ["benchmark_id", "phot_g_mean_mag", "phot_bp_mean_mag", "phot_rp_mean_mag", "bp_rp", "phot_g_mean_flux", "phot_bp_mean_flux", "phot_rp_mean_flux",
             "phot_g_mean_flux_error", "phot_bp_mean_flux_error", "phot_rp_mean_flux_error"]


def load_sample():
    """(the saturated stars of sdss_sky with Gaia data, all STAR rows of sdss_sky with zwarning 0)."""
    sky = V2 / "benchmark/sdss_sky"
    t = pd.read_csv(sky / "truth.csv")
    stars = t[(t.truth_class == "STAR") & (t.zwarning == 0)].reset_index(drop=True)
    ls = pd.read_csv(sky / "catalog_features/desi_legacy_trd.csv.gz", low_memory=False, usecols=["benchmark_id", "maskbits"])
    ga = pd.read_csv(sky / "catalog_features/gaia_dr3_trd.csv.gz", low_memory=False, usecols=GAIA_COLS)
    d = stars.merge(ls, on="benchmark_id", how="left").merge(ga, on="benchmark_id", how="left")
    m = d.maskbits.fillna(0).astype("int64")
    sat = d[((m & 4) > 0) | ((m & 8) > 0)]
    need = [c for c in GAIA_COLS if c not in ("benchmark_id", "bp_rp")]
    sat = sat.dropna(subset=need).copy()
    sat["phot_bp_rp_excess_factor"] = (sat.phot_bp_mean_flux + sat.phot_rp_mean_flux) / sat.phot_g_mean_flux
    sat["bp_rp"] = sat.bp_rp.fillna(sat.phot_bp_mean_mag - sat.phot_rp_mean_mag)
    return sat.sort_values("benchmark_id").reset_index(drop=True), stars


def independence(sat: pd.DataFrame) -> dict:
    """Against the set B of the first Gaia study: no spectrum in common (specobjid) and no star of its saturated population within ``near_arcsec`` (the same star under another spectrum)."""
    import measure_gaia_colour as first

    b = first.load_stars()
    m = b.maskbits.fillna(0).astype("int64")
    bsat = b[((m & 4) > 0) | ((m & 8) > 0)]
    same_spec = int(sat.specobjid.isin(b.specobjid).sum())
    ra1, de1 = np.radians(sat.ra.to_numpy(float))[:, None], np.radians(sat.dec.to_numpy(float))[:, None]
    ra2, de2 = np.radians(bsat.ra.to_numpy(float))[None, :], np.radians(bsat.dec.to_numpy(float))[None, :]
    c = np.sin(de1) * np.sin(de2) + np.cos(de1) * np.cos(de2) * np.cos(ra1 - ra2)
    sep = np.degrees(np.arccos(np.clip(c, -1.0, 1.0))) * 3600.0
    near = (sep.min(axis=1) <= RULES["near_arcsec"]) if sep.size else np.zeros(len(sat), bool)
    return dict(first_study_saturated=len(bsat), same_specobjid=same_spec, within_2_arcsec=int(near.sum()), near_mask=near)


def gaia_frame(d: pd.DataFrame) -> pd.DataFrame:
    base = {"phot_g_mean_mag": d.phot_g_mean_mag, "phot_bp_mean_mag": d.phot_bp_mean_mag, "phot_rp_mean_mag": d.phot_rp_mean_mag, "bp_rp": d.bp_rp, "phot_bp_rp_excess_factor": d.phot_bp_rp_excess_factor}
    return pd.DataFrame({**base, **{f"phot_{b}_mean_flux": d[f"phot_{b}_mean_flux"] for b in ("g", "bp", "rp")}, **{f"phot_{b}_mean_flux_error": d[f"phot_{b}_mean_flux_error"] for b in ("g", "bp", "rp")}})


def boot_ci(x: np.ndarray, q: float, rng) -> tuple[float, float]:
    if len(x) < 5:
        return (np.nan, np.nan)
    v = [np.quantile(rng.choice(x, len(x), replace=True), q) for _ in range(RULES["boot"])]
    return float(np.quantile(v, 0.05)), float(np.quantile(v, 0.95))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--cache", type=Path, default=None)
    ap.add_argument("--dev", action="store_true", help="sample and independence counts only, no request")
    a = ap.parse_args()
    os.environ["V2_CACHE_DIR"] = str(a.cache or (a.out / "cache"))
    os.environ.pop("V2_CACHE", None)
    import object_colour as oc
    import spectra

    t0 = RI.start()
    a.out.mkdir(parents=True, exist_ok=True)
    sat, stars = load_sample()
    ind = independence(sat)
    sat = sat[~ind["near_mask"]].reset_index(drop=True)  # a star that is also in the first study under another spectrum is dropped
    if a.dev:
        print(f"dev run: {len(stars)} STAR rows of sdss_sky, {len(sat)} saturated with Gaia data after the independence check; first-study saturated stars {ind['first_study_saturated']}, "
              f"same specobjid {ind['same_specobjid']}, within {RULES['near_arcsec']:.0f} arcsec {ind['within_2_arcsec']}")
        RI.write(a.out, t0=t0, note="DEV run of measure_gaia_arms.py: sample and independence counts only")
        return 0
    # ---- the three arms through the app's colour code
    frame = gaia_frame(sat)
    old = (oc.GAIA_CSTAR_GATE, oc.GAIA_FALLBACK)
    try:
        oc.GAIA_FALLBACK, oc.GAIA_CSTAR_GATE = True, "off"
        arm_a = oc.apparent_colours(frame)
        oc.GAIA_CSTAR_GATE = "cstar3all"
        arm_b = oc.apparent_colours(frame)
        oc.GAIA_CSTAR_GATE, oc.GAIA_FALLBACK = "off", False
        arm_c = oc.apparent_colours(frame)
    finally:
        oc.GAIA_CSTAR_GATE, oc.GAIA_FALLBACK = old
    for nm, r in (("a", arm_a), ("b", arm_b), ("c", arm_c)):
        sat[f"ok_{nm}"] = r.ok
        sat[f"rgb_{nm}"] = [("%d,%d,%d" % tuple(v)) if ok else "" for v, ok in zip(r.rgb, r.ok)]
    cs = oc.corrected_excess_factor(sat.phot_bp_rp_excess_factor, sat.bp_rp)
    sat["n_sigma"] = np.abs(cs) / oc.sigma_corrected_excess(sat.phot_g_mean_mag)
    # ---- the colour of the SDSS spectrum
    rgb_spec, fetch_rows = [None] * len(sat), []
    logged = LoggedSession(spectra._session())
    for i, r in sat.iterrows():
        ref = spectra.SpectrumRef("sdss", f"{int(r.plate)}-{int(r.mjd)}-{int(r.fiberid)}", tuple(sorted({"specobjid": int(r.specobjid), "plate": int(r.plate), "mjd": int(r.mjd), "fiberid": int(r.fiberid)}.items())),
                                  float(r.z) if pd.notna(r.z) else None, "SDSS pipeline", f"SDSS {int(r.plate)}-{int(r.mjd)}-{int(r.fiberid)}")
        t = time.perf_counter()
        try:
            sp = spectra.fetch(ref, session=logged)
            xyz, _, cov = oc.xyz_from_spectrum(sp.wave, sp.flux, sp.good)
            if cov >= 0.95:
                rgb_spec[i], err = oc.xyz_to_rgb8(xyz[None, :])[0], ""
            else:
                err = "wavelength coverage < 95 % of 380-780 nm"
        except (spectra.SpectrumError, ValueError) as exc:
            err = "no spectrum: " + str(exc)
        fetch_rows.append(dict(benchmark_id=r.benchmark_id, ok=rgb_spec[i] is not None, seconds=round(time.perf_counter() - t, 2), error=err))
    sat["rgb_spectrum"] = ["" if v is None else "%d,%d,%d" % tuple(v) for v in rgb_spec]
    for nm in ("a", "b"):
        sat[f"delta_e_{nm}"] = delta_e(oc, [parse_rgb(s) for s in sat[f"rgb_{nm}"]], rgb_spec)
    keep = ["benchmark_id", "phot_g_mean_mag", "bp_rp", "phot_bp_rp_excess_factor", "n_sigma", "ok_a", "ok_b", "ok_c", "rgb_a", "rgb_b", "rgb_spectrum", "delta_e_a", "delta_e_b"]
    sat[keep].round(4).to_csv(a.out / "per_star.csv", index=False)
    pd.DataFrame(fetch_rows).to_csv(a.out / "fetch_log.csv", index=False)
    pop_sha = hashlib.sha256(sat[["benchmark_id"]].to_csv(index=False).encode()).hexdigest()
    (a.out / "populations.sha256").write_text(pop_sha + "  benchmark_id of per_star.csv\n")
    http = http_log.write([logged], a.out)
    # ---- the verdict
    rows = []

    def add(rule, population, n, statistic, value, line, verdict):
        rows.append(dict(rule=rule, population=population, n=n, statistic=statistic, value=round(float(value), 3) if value == value else np.nan, line=line, verdict=verdict))

    n_sat, n_sky = len(sat), len(stars)
    has_spec = sat.rgb_spectrum.ne("")
    add("sample", "saturated stars of sdss_sky with Gaia data, after the independence check", n_sat, "of which with a usable SDSS spectrum", int(has_spec.sum()), f"first-study saturated {ind['first_study_saturated']}; same specobjid {ind['same_specobjid']}; within 2 arcsec {ind['within_2_arcsec']}", "report")
    rng = np.random.default_rng(SEED)
    stat = {}
    for nm, label in (("a", "A flux S/N (2.65.0)"), ("b", "B S/N and C*")):
        got = sat[f"delta_e_{nm}"].dropna()
        s_ = wilson_free_summary(got)
        stat[nm] = s_
        lo_m, hi_m = boot_ci(got.to_numpy(), 0.5, rng)
        lo_p, hi_p = boot_ci(got.to_numpy(), 0.9, rng)
        add("arm", label, s_["n"], "median Delta E", s_["median"], f"90 % bootstrap interval [{lo_m:.2f}, {hi_m:.2f}]", "report")
        add("arm", label, s_["n"], "p90 Delta E", s_["p90"], f"90 % bootstrap interval [{lo_p:.2f}, {hi_p:.2f}]", "report")
        add("arm", label, s_["n"], "share Delta E <= 2.3 (one just-noticeable difference)", s_["share_le_2p3"], "(report)", "report")
        grey = int((~sat[f"ok_{nm}"]).sum())
        add("grey", label, n_sat, "saturated stars without a colour (hollow)", grey, f"{grey / n_sat:.1%} of the saturated stars; {grey / n_sky:.2%} of all {n_sky} stars of sdss_sky", "report")
    add("grey", "C no Gaia colour", n_sat, "saturated stars without a colour (hollow)", n_sat, f"100 % of the saturated stars; {n_sat / n_sky:.2%} of all {n_sky} stars of sdss_sky", "report")
    bright = sat.phot_g_mean_mag < RULES["bright_g"]
    for nm, label in (("a", "A"), ("b", "B")):
        g = sat[bright & sat[f"delta_e_{nm}"].notna()][f"delta_e_{nm}"]
        add("bright", f"G < {RULES['bright_g']:.0f}, arm {label}", len(g), "median / p90 Delta E; stars without a colour", g.median() if len(g) else np.nan, f"p90 {g.quantile(0.9) if len(g) else float('nan'):.2f}; hollow {int((bright & ~sat[f'ok_{nm}']).sum())} of {int(bright.sum())}", "report (too few to decide)")
    b = stat["b"]
    ok_b = b["n"] >= RULES["min_n"] and b["median"] <= RULES["median"] and b["p90"] <= RULES["p90"]
    add("DECISION", "B on the stars it colours", b["n"], "median Delta E", b["median"], f"<= {RULES['median']} (n >= {RULES['min_n']})", "pass" if b["n"] >= RULES["min_n"] and b["median"] <= RULES["median"] else "MISS")
    add("DECISION", "B on the stars it colours", b["n"], "p90 Delta E", b["p90"], f"<= {RULES['p90']}", "pass" if b["p90"] <= RULES["p90"] else "MISS")
    add("DECISION", "", 0, "B (median and p90) else C", float(ok_b), "rule of the review session", "ADOPT B (S/N and C* for every row)" if ok_b else "ADOPT C (no Gaia colour)")
    pd.DataFrame(rows).to_csv(a.out / "summary.csv", index=False)
    RI.write(a.out, t0=t0, inputs=[V2 / "benchmark/sdss_sky/truth.csv"], note="PREREG_GAIA_ARMS: three arms for the Gaia colour of Legacy-Surveys-saturated stars on the independent sdss_sky sample, against the SDSS spectrum colour",
             extra={"population_sha256": pop_sha, **http})
    print(pd.DataFrame(rows).to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
