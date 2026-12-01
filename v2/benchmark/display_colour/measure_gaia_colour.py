#!/usr/bin/env python3
"""PREREG_GAIA_COLOUR_2026-12-01.md: the colour of a star from Gaia G, BP, RP alone, gated by the corrected BP/RP flux excess C*, against the colour of its SDSS spectrum.

    python measure_gaia_colour.py --out DIR [--cache DIR] [--m1 DIR] [--dev]

What the fallback is for: a star saturated in Legacy Surveys has no LS, PS1 or SDSS colour; Gaia is what is left, but without Gaia flux columns (the VizieR copy of Gaia) its
S/N cannot be formed.  ``object_colour.GAIA_CSTAR_GATE = "cstar3"`` takes the bands as valid when |C*| < 3 sigma_C*(G) (Riello et al. 2021).  The frame given to the colour code
here is exactly what such a result table carries: Gaia magnitudes, ``bp_rp`` and ``phot_bp_rp_excess_factor`` (made from the fluxes: C = (F_BP + F_RP) / F_G, which equals the
archive column to 6e-6), NO flux columns, no Legacy Surveys columns.

Populations (set B stars with an SDSS spectrum, zwarning = 0):
* ``sat``: every star with Legacy Surveys g or r saturated (MASKBITS bits 2 or 3) and Gaia G, BP, RP, fluxes: the population the fallback serves (<= 150, by benchmark_id).  Their
  SDSS spectra are fetched here (one request at a time, >= 3 s apart, through the app's ``spectra.fetch``).
* ``ctrl``: the stars of M1 (``--m1``/per_object.csv: not saturated, with a spectrum colour and their Legacy Surveys colour error already measured): paired comparison, no new request.
Delta E*ab (CIE76) of the Gaia colour against the spectrum colour, the same colour rule and the same 5 nm CIE integration as M1.  ``--dev``: the first stars of ``ctrl`` only,
no network, counts only (it does not look at the saturated stars' spectra).

ADDENDUM 1 of the pre-registration (the review session asked for TWO methods to be compared and one chosen): (i) the collector carries the VizieR flux columns (the colour of
the same stars from the frame WITH flux columns, the app's S/N rule), (ii) the C* gate.  Rules E1, E2, CE (the effect of (i) on ``branches/star.py::classify``, offline: the same
rows with their flux columns as they are and blanked), the selection (HELP / COVER) and the version class are printed in ``summary.csv`` next to G1-G5.
"""

from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # speed_colour imports Qt

import argparse
import glob
import hashlib
import importlib.util
import os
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
import run_info as RI  # noqa: E402
import http_log  # noqa: E402
from http_log import LoggedSession  # noqa: E402

MAX_SAT = 150
N_SIGMA = "cstar3"
RULES = dict(g1_median=5.0, g1_p90=10.0, g1_min_n=30, g2_median=5.0, g2_paired_median=2.0, g3_min_fail=10, g5_overhead=0.20,
             ce_max_family_share=0.01, help_min_rejected=10, help_ratio=2.0, cover_share=0.10)  # the last four: ADDENDUM 1 (A1.3-A1.5)
FLUX = [f"phot_{b}_mean_flux{s}" for b in ("g", "bp", "rp") for s in ("", "_error")]


def load_stars() -> pd.DataFrame:
    """Set B stars (zwarning 0, an SDSS spectrum) with Gaia G/BP/RP magnitudes, fluxes, the colour and C made from the fluxes, and the Legacy Surveys MASKBITS."""
    gt = pd.read_csv(V2 / "benchmark/truth_data/ground_truth.csv")
    ls = pd.read_csv(V2 / "benchmark/catalog_features/desi_legacy_trd.csv.gz", usecols=["benchmark_id", "maskbits"])
    cols = ["benchmark_id", "phot_g_mean_mag", "phot_bp_mean_mag", "phot_rp_mean_mag", "bp_rp", "phot_g_mean_flux", "phot_bp_mean_flux", "phot_rp_mean_flux",
            "phot_g_mean_flux_error", "phot_bp_mean_flux_error", "phot_rp_mean_flux_error"]
    ga = pd.read_csv(V2 / "benchmark/catalog_features/gaia_dr3_trd.csv.gz", usecols=cols)
    ga["phot_bp_rp_excess_factor"] = (ga.phot_bp_mean_flux + ga.phot_rp_mean_flux) / ga.phot_g_mean_flux
    d = gt[(gt.truth_class == "STAR") & (gt.zwarning == 0) & gt.plate.notna()].merge(ls, on="benchmark_id", how="left").merge(ga, on="benchmark_id", how="inner")
    need = ["phot_g_mean_mag", "phot_bp_mean_mag", "phot_rp_mean_mag", "bp_rp", "phot_bp_rp_excess_factor", "phot_g_mean_flux_error"]
    return d.dropna(subset=need).reset_index(drop=True)


def gaia_frames(d: pd.DataFrame):
    """(the frame a VizieR-path result carries, the same stars WITH flux columns).  Neither has Legacy Surveys columns."""
    base = {"phot_g_mean_mag": d.phot_g_mean_mag, "phot_bp_mean_mag": d.phot_bp_mean_mag, "phot_rp_mean_mag": d.phot_rp_mean_mag, "bp_rp": d.bp_rp,
            "phot_bp_rp_excess_factor": d.phot_bp_rp_excess_factor}
    vizier = pd.DataFrame(base)
    flux = pd.DataFrame({**base, **{f"phot_{b}_mean_flux": d[f"phot_{b}_mean_flux"] for b in ("g", "bp", "rp")}, **{f"phot_{b}_mean_flux_error": d[f"phot_{b}_mean_flux_error"] for b in ("g", "bp", "rp")}})
    return vizier, flux


def parse_rgb(s) -> np.ndarray | None:
    try:
        return np.array([int(x) for x in str(s).split(",")], np.uint8) if isinstance(s, str) else None
    except ValueError:
        return None


def delta_e(oc, rgb_a, rgb_b) -> np.ndarray:
    return np.array([float(oc.delta_e_ab(a[None, :], b[None, :])[0]) if a is not None and b is not None else np.nan for a, b in zip(rgb_a, rgb_b)])


def load_star_branch():
    """``Classifier/branches/star.py`` as the production code (the same loader as ``evaluate_wd_hr_gates.py``)."""
    s = importlib.util.spec_from_file_location("star_branch", V2 / "Classifier/branches/star.py")
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


def classification_effect() -> pd.DataFrame:
    """ADDENDUM 1, A1.4: ``star.classify`` on the same rows with their flux columns as they are and with the flux columns blanked (what a VizieR-path result has today).
    CE-A: the 8,782 Gaia rows of the benchmark table (bare names); CE-B: the Gaia rows of the 87 committed pipeline tables (``gaia_dr3__`` names, ``catalogs`` present)."""
    star = load_star_branch()
    pops = {"CE-A benchmark Gaia table": pd.read_csv(V2 / "benchmark/catalog_features/gaia_dr3_trd.csv.gz", low_memory=False)}
    parts = []
    for f in sorted(glob.glob(str(V2 / "reference_objects/validation/probe/*/full_classified_objects.csv.gz"))):
        d = pd.read_csv(f, low_memory=False)
        if "gaia_dr3__phot_g_mean_mag" in d.columns:
            parts.append(d[d.gaia_dr3__phot_g_mean_mag.notna()])
    pops["CE-B reference tables (TAP path)"] = pd.concat(parts, ignore_index=True)
    out = []
    for name, df in pops.items():
        cols = [c for c in df.columns if c in FLUX or c in {"gaia_dr3__" + x for x in FLUX}]
        recs = df.to_dict("records")
        blank = [{**r, **{c: float("nan") for c in cols}} for r in recs]
        with_flux = [star.classify(r) for r in recs]
        no_flux = [star.classify(r) for r in blank]
        sig_a = [x["wd_hr_locus_signal"] for x in with_flux]
        sig_b = [x["wd_hr_locus_signal"] for x in no_flux]
        fam_a = [x["stellar_family"] for x in with_flux]
        fam_b = [x["stellar_family"] for x in no_flux]
        wd = "WHITE_DWARF_CANDIDATE"
        out.append(dict(population=name, rows=len(recs), flux_columns_blanked=len(cols), usable_signal_with_flux=sum(s is not None for s in sig_a),
                        signal_changed=sum(a is not b for a, b in zip(sig_a, sig_b)), family_changed=sum(a != b for a, b in zip(fam_a, fam_b)),
                        wd_candidate_lost=sum(a == wd and b != wd for a, b in zip(fam_a, fam_b)), wd_candidate_new=sum(a != wd and b == wd for a, b in zip(fam_a, fam_b)),
                        family_changed_share=sum(a != b for a, b in zip(fam_a, fam_b)) / max(len(recs), 1)))
    return pd.DataFrame(out)


def wilson_free_summary(x: pd.Series) -> dict:
    x = x.dropna()
    return dict(n=len(x), median=float(x.median()) if len(x) else np.nan, p90=float(x.quantile(0.9)) if len(x) else np.nan, share_le_2p3=float((x <= 2.3).mean()) if len(x) else np.nan)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--cache", type=Path, default=None)
    ap.add_argument("--m1", type=Path, default=HERE / "results_container/m1")
    ap.add_argument("--dev", action="store_true", help="the first M1 stars only, no network, counts only")
    a = ap.parse_args()
    os.environ["V2_CACHE_DIR"] = str(a.cache or (a.out / "cache"))
    os.environ.pop("V2_CACHE", None)
    import object_colour as oc
    import spectra

    t0 = RI.start()
    a.out.mkdir(parents=True, exist_ok=True)
    stars = load_stars()
    m = stars.maskbits.fillna(0).astype("int64")
    sat = stars[((m & 4) > 0) | ((m & 8) > 0)].sort_values("benchmark_id").head(MAX_SAT).reset_index(drop=True)
    m1 = pd.read_csv(a.m1 / "per_object.csv")
    m1 = m1[(m1.cls == "STAR") & m1.rgb_spectrum.notna() & m1.delta_e_pchip.notna()]
    ctrl = stars.merge(m1[["benchmark_id", "rgb_spectrum", "delta_e_pchip", "subclass"]], on="benchmark_id", how="inner").sort_values("benchmark_id").reset_index(drop=True)
    if a.dev:
        ctrl = ctrl.head(5)
    # the Gaia colour of every star of both populations: gated (what a VizieR-path result gets) and ungated (S/N rule, flux columns)
    both = pd.concat([sat.assign(group="sat"), ctrl.assign(group="ctrl")], ignore_index=True)
    vizier, flux = gaia_frames(both)
    old = oc.GAIA_CSTAR_GATE
    try:
        oc.GAIA_CSTAR_GATE = "off"
        off = oc.apparent_colours(vizier)
        oc.GAIA_CSTAR_GATE = N_SIGMA
        gated = oc.apparent_colours(vizier)
        gated5 = None
        oc.GAIA_CSTAR_GATE = "cstar5"
        gated5 = oc.apparent_colours(vizier)
        ungated = oc.apparent_colours(flux)  # flux columns: the S/N rule, whatever C* says
    finally:
        oc.GAIA_CSTAR_GATE = old
    cs = oc.corrected_excess_factor(both.phot_bp_rp_excess_factor, both.bp_rp)
    sg = oc.sigma_corrected_excess(both.phot_g_mean_mag)
    both["cstar"], both["n_sigma"] = cs, np.abs(cs) / sg
    both["gate3"], both["gate5"], both["no_flux_old_ok"] = gated.ok, gated5.ok, off.ok
    both["ungated_ok"] = ungated.ok
    both["rgb_gaia_gated"] = [("%d,%d,%d" % tuple(r)) if ok else "" for r, ok in zip(gated.rgb, gated.ok)]
    both["rgb_gaia_ungated"] = [("%d,%d,%d" % tuple(r)) if ok else "" for r, ok in zip(ungated.rgb, ungated.ok)]
    same = gated.ok & ungated.ok
    consistent = bool((gated.rgb[same] == ungated.rgb[same]).all())  # the same magnitudes give the same colour whichever way they became valid
    # the spectrum colour: ctrl from M1, sat fetched here
    rgb_spec = [None] * len(both)
    fetch_rows = []
    logged = LoggedSession(spectra._session())
    for i, r in both.iterrows():
        if r["group"] == "ctrl":
            rgb_spec[i] = parse_rgb(r.rgb_spectrum)
            continue
        if a.dev:
            continue
        ref = spectra.SpectrumRef("sdss", f"{int(r.plate)}-{int(r.mjd)}-{int(r.fiberid)}", tuple(sorted({"specobjid": int(r.specobjid), "plate": int(r.plate), "mjd": int(r.mjd), "fiberid": int(r.fiberid)}.items())),
                                  float(r.z) if pd.notna(r.z) else None, "SDSS pipeline", f"SDSS {int(r.plate)}-{int(r.mjd)}-{int(r.fiberid)}")
        t = time.perf_counter()
        try:
            sp = spectra.fetch(ref, session=logged)
            xyz, n_filled, cov = oc.xyz_from_spectrum(sp.wave, sp.flux, sp.good)
            if cov >= 0.95:
                rgb_spec[i] = oc.xyz_to_rgb8(xyz[None, :])[0]
                err = ""
            else:
                err = "wavelength coverage < 95 % of 380-780 nm"
        except (spectra.SpectrumError, ValueError) as exc:
            err = "no spectrum: " + str(exc)
        fetch_rows.append(dict(benchmark_id=r.benchmark_id, ok=rgb_spec[i] is not None, seconds=round(time.perf_counter() - t, 2), error=err))
    both["rgb_spectrum_used"] = ["" if v is None else "%d,%d,%d" % tuple(v) for v in rgb_spec]
    both["delta_e_gaia_gated"] = delta_e(oc, [parse_rgb(s) for s in both.rgb_gaia_gated], rgb_spec)
    both["delta_e_gaia_ungated"] = delta_e(oc, [parse_rgb(s) for s in both.rgb_gaia_ungated], rgb_spec)
    both["delta_e_ls"] = both.delta_e_pchip  # M1: the Legacy Surveys colour of the same star against the same spectrum
    keep = ["benchmark_id", "group", "phot_g_mean_mag", "bp_rp", "phot_bp_rp_excess_factor", "cstar", "n_sigma", "gate3", "gate5", "no_flux_old_ok", "ungated_ok", "rgb_spectrum_used",
            "rgb_gaia_gated", "rgb_gaia_ungated", "delta_e_gaia_gated", "delta_e_gaia_ungated", "delta_e_ls"]
    both[keep].round(4).to_csv(a.out / "per_star.csv", index=False)
    if fetch_rows:
        pd.DataFrame(fetch_rows).to_csv(a.out / "fetch_log.csv", index=False)
    pop_sha = hashlib.sha256(both[["benchmark_id", "group"]].to_csv(index=False).encode()).hexdigest()
    (a.out / "populations.sha256").write_text(pop_sha + "  (benchmark_id, group) of per_star.csv\n")
    http = http_log.write([logged], a.out)
    if a.dev:
        c_ = both[both["group"] == "ctrl"]  # only the M1 stars are looked at; nothing about the saturated stars is printed
        print(f"dev run: {len(c_)} M1 stars, gate passes {int(c_.gate3.sum())}, a spectrum colour for {int(c_.rgb_spectrum_used.ne('').sum())}; same colour both ways: {consistent}")
        ce = classification_effect()  # offline; the rows of two committed tables, no request
        print(f"dev run: classification effect computed for {len(ce)} populations ({int(ce.rows.sum())} rows); the numbers are in the full run's summary only")
        RI.write(a.out, t0=t0, note="DEV run: counts only (the first M1 stars; no spectrum was requested)")
        return 0
    ce = classification_effect()
    ce.round(5).to_csv(a.out / "classification_effect.csv", index=False)
    s, c = both[both["group"] == "sat"], both[both["group"] == "ctrl"]
    rows = []

    def add(rule, pop, n, stat, value, line, verdict):
        rows.append(dict(rule=rule, population=pop, n=n, statistic=stat, value=round(float(value), 3) if value == value else np.nan, line=line, verdict=verdict))

    spass = s[s.gate3 & s.delta_e_gaia_gated.notna()]
    g1 = wilson_free_summary(spass.delta_e_gaia_gated)
    ok1 = g1["n"] >= RULES["g1_min_n"] and g1["median"] <= RULES["g1_median"] and g1["p90"] <= RULES["g1_p90"]
    add("G1", "sat, gate passed", g1["n"], "median Delta E", g1["median"], f"<= {RULES['g1_median']} (n >= {RULES['g1_min_n']})", "pass" if g1["n"] >= RULES["g1_min_n"] and g1["median"] <= RULES["g1_median"] else "MISS")  # the verdict of THIS line; G1 is the conjunction of the two lines (and was one row "ok1" in the run of 208e8f9: a label only)
    add("G1", "sat, gate passed", g1["n"], "p90 Delta E", g1["p90"], f"<= {RULES['g1_p90']}", "pass" if g1["p90"] <= RULES["g1_p90"] else "MISS")
    cpass = c[c.gate3 & c.delta_e_gaia_gated.notna() & c.delta_e_ls.notna()]
    paired = (cpass.delta_e_gaia_gated - cpass.delta_e_ls).median() if len(cpass) else np.nan
    ok2 = len(cpass) > 0 and cpass.delta_e_gaia_gated.median() <= RULES["g2_median"] and paired <= RULES["g2_paired_median"]
    add("G2", "ctrl, gate passed", len(cpass), "median Delta E (Gaia)", cpass.delta_e_gaia_gated.median(), f"<= {RULES['g2_median']}", "pass" if cpass.delta_e_gaia_gated.median() <= RULES["g2_median"] else "MISS")
    add("G2", "ctrl, gate passed", len(cpass), "median paired difference Gaia - LS", paired, f"<= +{RULES['g2_paired_median']}", "pass" if paired <= RULES["g2_paired_median"] else "MISS")
    allp = pd.concat([s, c])
    allp = allp[allp.delta_e_gaia_ungated.notna()]
    fail, ok_ = allp[~allp.gate3], allp[allp.gate3]
    if len(fail) >= RULES["g3_min_fail"]:
        ok3 = fail.delta_e_gaia_ungated.median() > ok_.delta_e_gaia_ungated.median()
        add("G3", "sat + ctrl", len(fail), "median Delta E, gate failed minus passed (ungated colour)", fail.delta_e_gaia_ungated.median() - ok_.delta_e_gaia_ungated.median(), "> 0", "pass" if ok3 else "MISS")
    else:
        ok3 = True
        add("G3", "sat + ctrl", len(fail), "stars that failed the gate", len(fail), f">= {RULES['g3_min_fail']} to judge", "not judged")
    add("coverage", "sat", len(s), "share with a gate-passed Gaia colour", s.gate3.mean(), "(report)", "report")
    add("coverage", "sat", len(s), "share with a gate-passed colour (5 sigma)", s.gate5.mean(), "(report only: not used for any decision)", "report")
    add("consistency", "sat + ctrl", int(same.sum()), "same colour gated and ungated for the stars valid both ways", float(consistent), "1", "pass" if consistent else "MISS")
    # G5: speed, offline, on the synthetic frame of M2 with Gaia columns
    import speed_colour as sc

    n_speed = 252780
    fr = sc.synthetic_frame(n_speed)
    rng = np.random.default_rng(20261201)
    g = rng.uniform(9.0, 17.0, n_speed)
    x = rng.uniform(0.3, 2.5, n_speed)
    fr = fr.assign(phot_g_mean_mag=g, phot_bp_mean_mag=g + 0.5 * x, phot_rp_mean_mag=g - 0.5 * x, bp_rp=x, phot_bp_rp_excess_factor=1.2 + 0.0 * x)
    secs = {"off": [], N_SIGMA: []}
    for _ in range(5):  # alternate: the container's noise hits both the same way
        for gate in ("off", N_SIGMA):
            oc.GAIA_CSTAR_GATE = gate
            tt = time.perf_counter()
            oc.apparent_colours(fr)
            secs[gate].append(time.perf_counter() - tt)
    oc.GAIA_CSTAR_GATE = old
    med = {k: float(np.median(v)) for k, v in secs.items()}
    overhead = med[N_SIGMA] / med["off"] - 1.0
    ok5 = overhead <= RULES["g5_overhead"]
    add("G5", "synthetic 252,780 rows without Gaia flux columns (this container, not the user's PC)", n_speed, "relative time overhead of the gate (median of 5, alternating)", overhead, f"<= {RULES['g5_overhead']}", "pass" if ok5 else "MISS")
    add("G5", "synthetic 252,780 rows (this container, not the user's PC)", n_speed, "seconds, gate cstar3 / gate off", med[N_SIGMA], f"(reference; off = {med['off']:.3f})", "report")
    elig_ii = bool(ok1 and ok2 and ok3 and ok5)
    add("(ii) eligible", "", 0, "G1 and G2 and G3 (or not judged) and G5", float(elig_ii), "all pass", "eligible" if elig_ii else "NOT eligible")
    # ---- ADDENDUM 1: (i) the collector carries the VizieR flux columns -> the stars' colour from the frame WITH flux columns (the app's S/N rule)
    si = s[s.ungated_ok & s.delta_e_gaia_ungated.notna()]
    e1 = wilson_free_summary(si.delta_e_gaia_ungated)
    ok_e1 = e1["n"] >= RULES["g1_min_n"] and e1["median"] <= RULES["g1_median"] and e1["p90"] <= RULES["g1_p90"]
    add("E1", "sat, colour from the flux-column frame", e1["n"], "median Delta E", e1["median"], f"<= {RULES['g1_median']} (n >= {RULES['g1_min_n']})", "pass" if e1["n"] >= RULES["g1_min_n"] and e1["median"] <= RULES["g1_median"] else "MISS")  # this line only; E1 = both lines
    add("E1", "sat, colour from the flux-column frame", e1["n"], "p90 Delta E", e1["p90"], f"<= {RULES['g1_p90']}", "pass" if e1["p90"] <= RULES["g1_p90"] else "MISS")
    ci = c[c.ungated_ok & c.delta_e_gaia_ungated.notna() & c.delta_e_ls.notna()]
    paired_i = (ci.delta_e_gaia_ungated - ci.delta_e_ls).median() if len(ci) else np.nan
    ok_e2 = len(ci) > 0 and ci.delta_e_gaia_ungated.median() <= RULES["g2_median"] and paired_i <= RULES["g2_paired_median"]
    add("E2", "ctrl, colour from the flux-column frame", len(ci), "median Delta E (Gaia)", ci.delta_e_gaia_ungated.median(), f"<= {RULES['g2_median']}", "pass" if ci.delta_e_gaia_ungated.median() <= RULES["g2_median"] else "MISS")
    add("E2", "ctrl, colour from the flux-column frame", len(ci), "median paired difference Gaia - LS", paired_i, f"<= +{RULES['g2_paired_median']}", "pass" if paired_i <= RULES["g2_paired_median"] else "MISS")
    ok_ce = bool((ce.family_changed_share <= RULES["ce_max_family_share"]).all())
    for _, r_ in ce.iterrows():
        add("CE", r_["population"], int(r_["rows"]), "share of rows whose stellar_family changes", r_["family_changed_share"], f"<= {RULES['ce_max_family_share']}", "pass" if r_["family_changed_share"] <= RULES["ce_max_family_share"] else "MISS")
        add("CE", r_["population"], int(r_["rows"]), "rows: signal changed / family changed / WD candidate lost / WD candidate new", r_["family_changed"], f"{int(r_['signal_changed'])} / {int(r_['family_changed'])} / {int(r_['wd_candidate_lost'])} / {int(r_['wd_candidate_new'])}", "report")
    elig_i = bool(ok_e1 and ok_e2 and ok_ce)
    add("(i) eligible", "", 0, "E1 and E2 and CE", float(elig_i), "all pass", "eligible" if elig_i else "NOT eligible")
    # selection (A1.5): (ii) only when the C* gate visibly removes bad colours (HELP) or covers stars the flux rule cannot (COVER); otherwise (i)
    rej, acc = allp[~allp.gate3], allp[allp.gate3]
    ratio = rej.delta_e_gaia_ungated.median() / acc.delta_e_gaia_ungated.median() if len(rej) and len(acc) else np.nan
    help_ = bool(len(rej) >= RULES["help_min_rejected"] and ratio >= RULES["help_ratio"])
    cover_share = float((s.gate3 & ~s.ungated_ok).mean())
    cover = cover_share >= RULES["cover_share"]
    add("HELP", "sat + ctrl", len(rej), "stars the flux rule colours but C* rejects; median Delta E of those / of the stars both accept", ratio, f">= {RULES['help_ratio']} with n >= {RULES['help_min_rejected']}", "HELP" if help_ else "no")
    add("COVER", "sat", len(s), "share coloured by the C* gate but not by the flux rule", cover_share, f">= {RULES['cover_share']}", "COVER" if cover else "no")
    if elig_i and elig_ii:
        choice = "(ii) C* gate" if (help_ or cover) else "(i) flux columns"
    elif elig_i:
        choice = "(i) flux columns"
    elif elig_ii:
        choice = "(ii) C* gate"
    else:
        choice = "none (default stays off; code as pushed)"
    changed_any = int(ce.family_changed.sum()) > 0
    add("selection", "", 0, "(i) / (ii) / none", float(elig_i) + 2 * float(elig_ii), "A1.5", choice)
    add("version", "", int(ce.family_changed.sum()), "stellar_family rows changed by (i) (both populations)", int(ce.family_changed.sum()), "any change -> MINOR, none -> PATCH", "MINOR" if changed_any else "PATCH")
    if choice.startswith("(ii)") and help_:
        add("recommendation", "", 0, "(iii) C* gate for rows WITH flux columns too", 1.0, "not implemented in this PATCH", "tell the review session")
    pd.DataFrame(rows).to_csv(a.out / "summary.csv", index=False)
    RI.write(a.out, inputs=[a.m1 / "per_object.csv"], t0=t0, note="PREREG_GAIA_COLOUR: Gaia-only colour gated by C*, against the SDSS spectrum colour; saturated stars fetched, M1 stars paired", extra={"population_sha256": pop_sha, **http})
    print(pd.DataFrame(rows).to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
