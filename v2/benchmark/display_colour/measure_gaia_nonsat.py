#!/usr/bin/env python3
"""PREREG_GAIA_NONSAT_2026-12-01.md: the Gaia colour of the stars that the app paints from Gaia although they are NOT saturated (nothing else gives them a colour), against the colour of their SDSS spectrum.

    python measure_gaia_nonsat.py --out DIR [--cache DIR] [--dev]

The sample: the STAR rows (ZWARNING 0) of ``sdss_sky`` and of set B (``benchmark/truth_data``) for which ``object_colour.apparent_colours`` with the switches of the app before this decision
(``GAIA_FALLBACK = True``, ``GAIA_FOR_SATURATED = False``, ``GAIA_CSTAR_GATE = "off"``; the tool sets them itself) picks the Gaia system: no Legacy Surveys or Pan-STARRS1 (g, r) colour, no saturation flag, a valid Gaia BP and RP.  The SDSS
photometry tables are not part of these benchmarks, so a star that the real app would paint from SDSS g, r cannot be removed (disclosed in the pre-registration).  The colour is the app's own (arm A); the
C* gate (arm B) is reported only.  Delta E*ab (CIE76) of the colour against the SDSS spectrum (the CIE integration of M1), spectra one at a time >= 3 s apart through ``spectra.fetch``.
Rule of the review session (2026-12-01 08:21): median <= 5 AND p90 <= 10 (n >= 30) keeps the Gaia colour, otherwise ``GAIA_FALLBACK = False``; n < 30 decides nothing.  ``--dev``: sample counts only, no request.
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
from measure_gaia_arms import boot_ci  # noqa: E402
from measure_gaia_colour import delta_e, parse_rgb, wilson_free_summary  # noqa: E402
from weight_m1_by_composition import letter, weighted  # noqa: E402

RULES = dict(median=5.0, p90=10.0, min_n=30, bright_g=14.0)
SEED = 20261201
GAIA = ["phot_g_mean_mag", "phot_bp_mean_mag", "phot_rp_mean_mag", "bp_rp", "phot_g_mean_flux", "phot_bp_mean_flux", "phot_rp_mean_flux", "phot_g_mean_flux_error", "phot_bp_mean_flux_error", "phot_rp_mean_flux_error"]
SETS = {"sdss_sky": (V2 / "benchmark/sdss_sky", V2 / "benchmark/sdss_sky/truth.csv"), "setB": (V2 / "benchmark", V2 / "benchmark/truth_data/ground_truth.csv")}
GROUPS = {"O": "O/B/A", "B": "O/B/A", "A": "O/B/A", "F": "F/G", "G": "F/G", "K": "K/M/L", "M": "K/M/L", "other": "other"}


def frame_of(name: str) -> pd.DataFrame:
    """One benchmark's STAR rows with the columns the app's colour code reads (Legacy Surveys flux columns, Pan-STARRS1 PSF magnitudes as ``std_mag__ps1_*``, Gaia)."""
    root, truth = SETS[name]
    t = pd.read_csv(truth)
    st = t[(t.truth_class == "STAR") & (t.zwarning == 0) & t.plate.notna()].copy()
    ls = pd.read_csv(root / "catalog_features/desi_legacy_trd.csv.gz", low_memory=False)
    ps = pd.read_csv(root / "catalog_features/panstarrs1_trd.csv.gz", low_memory=False)
    ga = pd.read_csv(root / "catalog_features/gaia_dr3_trd.csv.gz", low_memory=False)
    d = st.merge(ls, on="benchmark_id", how="left", suffixes=("", "_ls"))
    px = pd.DataFrame({"benchmark_id": ps.benchmark_id})
    for b in "grizy":
        px[f"std_mag__ps1_{b}"] = pd.to_numeric(ps[f"{b}MeanPSFMag"], errors="coerce")
        px[f"std_magerr__ps1_{b}"] = pd.to_numeric(ps[f"{b}MeanPSFMagErr"], errors="coerce")
    d = d.merge(px, on="benchmark_id", how="left")
    d = d.merge(ga[["benchmark_id"] + [c for c in GAIA if c in ga.columns]], on="benchmark_id", how="left", suffixes=("", "_ga"))
    d["phot_bp_rp_excess_factor"] = (d.phot_bp_mean_flux + d.phot_rp_mean_flux) / d.phot_g_mean_flux
    d["bp_rp"] = d.bp_rp.fillna(d.phot_bp_mean_mag - d.phot_rp_mean_mag)
    d["source_set"] = name
    return d.reset_index(drop=True)


def load_sample(oc) -> tuple[pd.DataFrame, dict]:
    """(the stars the default colour code paints from Gaia, counts of every step)."""
    parts, counts = [], {}
    for name in SETS:
        d = frame_of(name)
        res = oc.apparent_colours(d)
        m = d.maskbits.fillna(0).astype("int64")
        sat = ((m & 4) > 0) | ((m & 8) > 0)
        pick = (res.system == "gaia") & ~sat
        counts[name] = dict(stars=len(d), saturated=int(sat.sum()), gaia_painted=int((res.system == "gaia").sum()), nonsaturated_gaia=int(pick.sum()))
        x = d[pick].copy()
        x["ok_a"] = res.ok[pick.to_numpy()]
        x["rgb_a"] = ["%d,%d,%d" % tuple(v) for v in res.rgb[pick.to_numpy()]]
        parts.append(x)
    return pd.concat(parts, ignore_index=True).sort_values(["source_set", "benchmark_id"]).reset_index(drop=True), counts


def independence(smp: pd.DataFrame) -> dict:
    prev = {}
    for tag, p in (("first_study", "gaia_colour"), ("second_study", "gaia_arms")):
        t = pd.read_csv(HERE / f"results_container/{p}/per_star.csv", usecols=["benchmark_id"])
        prev[tag] = set(t.benchmark_id)
    return {tag: int(smp.benchmark_id.isin(s).sum()) for tag, s in prev.items()}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--cache", type=Path, default=None)
    ap.add_argument("--dev", action="store_true", help="sample counts only, no request")
    a = ap.parse_args()
    os.environ["V2_CACHE_DIR"] = str(a.cache or (a.out / "cache"))
    os.environ.pop("V2_CACHE", None)
    import object_colour as oc
    import spectra

    t0 = RI.start()
    a.out.mkdir(parents=True, exist_ok=True)
    # the population is defined by the colour code as it was BEFORE this measurement's decision (Gaia colour on for stars nothing else covers; the default is GAIA_FALLBACK = False since it)
    oc.GAIA_FALLBACK, oc.GAIA_FOR_SATURATED, oc.GAIA_CSTAR_GATE = True, False, "off"
    smp, counts = load_sample(oc)
    ind = independence(smp)
    smp = smp.dropna(subset=["phot_g_mean_flux", "phot_bp_mean_flux", "phot_rp_mean_flux"]).reset_index(drop=True)
    print("counts", counts, "independence (overlap with earlier studies)", ind, "with Gaia fluxes:", len(smp), flush=True)
    if a.dev:
        RI.write(a.out, t0=t0, note="DEV run of measure_gaia_nonsat.py: sample counts only")
        return 0
    # ---- arm B (C* gate, report only) on the same rows
    old = oc.GAIA_CSTAR_GATE
    try:
        oc.GAIA_CSTAR_GATE = "cstar3all"
        res_b = oc.apparent_colours(smp)
    finally:
        oc.GAIA_CSTAR_GATE = old
    smp["ok_b"] = res_b.ok
    smp["rgb_b"] = [("%d,%d,%d" % tuple(v)) if ok else "" for v, ok in zip(res_b.rgb, res_b.ok)]
    cs = oc.corrected_excess_factor(smp.phot_bp_rp_excess_factor, smp.bp_rp)
    smp["n_sigma"] = np.abs(cs) / oc.sigma_corrected_excess(smp.phot_g_mean_mag)
    # ---- the colour of the SDSS spectrum, one request at a time
    rgb_spec, fetch_rows = [None] * len(smp), []
    logged = LoggedSession(spectra._session())
    for i, r in smp.iterrows():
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
    smp["rgb_spectrum"] = ["" if v is None else "%d,%d,%d" % tuple(v) for v in rgb_spec]
    for nm in ("a", "b"):
        smp[f"delta_e_{nm}"] = delta_e(oc, [parse_rgb(s) for s in smp[f"rgb_{nm}"]], rgb_spec)
    smp["letter"] = letter(smp.subclass)
    smp["group"] = smp.letter.map(GROUPS)
    keep = ["source_set", "benchmark_id", "specobjid", "subclass", "letter", "group", "phot_g_mean_mag", "bp_rp", "phot_bp_rp_excess_factor", "n_sigma", "ok_a", "ok_b", "rgb_a", "rgb_b", "rgb_spectrum", "delta_e_a", "delta_e_b"]
    smp[keep].round(4).to_csv(a.out / "per_star.csv", index=False)
    pd.DataFrame(fetch_rows).to_csv(a.out / "fetch_log.csv", index=False)
    pop_sha = hashlib.sha256(smp[["benchmark_id"]].to_csv(index=False).encode()).hexdigest()
    (a.out / "populations.sha256").write_text(pop_sha + "  benchmark_id of per_star.csv\n")
    http = http_log.write([logged], a.out)
    # ---- the verdict
    rows = []

    def add(rule, population, n, statistic, value, line, verdict):
        rows.append(dict(rule=rule, population=population, n=n, statistic=statistic, value=round(float(value), 3) if value == value else np.nan, line=line, verdict=verdict))

    has = smp.rgb_spectrum.ne("")
    add("sample", "non-saturated stars painted from Gaia (sdss_sky + set B)", len(smp), "of which with a usable SDSS spectrum", int(has.sum()),
        f"counts {counts}; overlap with earlier studies {ind}", "report")
    rng = np.random.default_rng(SEED)
    got = smp.delta_e_a.dropna()
    s_ = wilson_free_summary(got)
    lo_m, hi_m = boot_ci(got.to_numpy(), 0.5, rng)
    lo_p, hi_p = boot_ci(got.to_numpy(), 0.9, rng)
    add("arm", "A (the app today)", s_["n"], "median Delta E", s_["median"], f"90 % bootstrap interval [{lo_m:.2f}, {hi_m:.2f}]", "report")
    add("arm", "A (the app today)", s_["n"], "p90 Delta E", s_["p90"], f"90 % bootstrap interval [{lo_p:.2f}, {hi_p:.2f}]", "report")
    add("arm", "A (the app today)", s_["n"], "share Delta E <= 2.3 (one just-noticeable difference)", s_["share_le_2p3"], "(report)", "report")
    gb = smp.delta_e_b.dropna()
    sb = wilson_free_summary(gb)
    add("arm", "B (S/N and C*; report only)", sb["n"], "median / p90 Delta E", sb["median"], f"p90 {sb['p90']:.2f}; hollow {int((~smp.ok_b).sum())} of {len(smp)}", "report")
    for nm in SETS:
        g = smp[smp.source_set == nm].delta_e_a.dropna()
        if len(g):
            add("by_set", nm, len(g), "median / p90 Delta E (arm A)", g.median(), f"p90 {g.quantile(0.9):.2f}", "report")
    for lab, mask in (("G < 14", smp.phot_g_mean_mag < RULES["bright_g"]), ("G >= 14", smp.phot_g_mean_mag >= RULES["bright_g"])):
        g = smp[mask].delta_e_a.dropna()
        add("by_G", lab, len(g), "median / p90 Delta E (arm A)", g.median() if len(g) else np.nan, f"p90 {g.quantile(0.9) if len(g) else float('nan'):.2f}; stars {int(mask.sum())}", "report")
    comp = smp.groupby("group").agg(stars=("benchmark_id", "size"), with_spectrum=("delta_e_a", lambda x: int(x.notna().sum())), median=("delta_e_a", "median"), p90=("delta_e_a", lambda x: float(np.nanpercentile(x.dropna(), 90)) if x.notna().any() else np.nan)).round(3)
    comp["share_pct"] = (100 * comp.stars / comp.stars.sum()).round(1)
    comp.to_csv(a.out / "composition_by_group.csv")
    byl = smp.groupby("letter").agg(stars=("benchmark_id", "size"), with_spectrum=("delta_e_a", lambda x: int(x.notna().sum())), median=("delta_e_a", "median")).round(3)
    byl.to_csv(a.out / "composition_by_letter.csv")
    # post hoc: the median / p90 if the stars had the sdss_sky spectral-letter mix
    sky = pd.read_csv(V2 / "benchmark/sdss_sky/truth.csv")
    sky = sky[(sky.truth_class == "STAR") & (sky.zwarning == 0)]
    share = letter(sky.subclass).value_counts(normalize=True).to_dict()
    gg = smp[smp.delta_e_a.notna()]
    wm, wp = weighted(gg.delta_e_a.to_numpy(float), gg.letter.to_numpy(), share)
    add("post_hoc", "arm A re-weighted to the sdss_sky spectral-letter mix", len(gg), "weighted median Delta E", wm, f"weighted p90 {wp:.2f} (no verdict uses it)", "report")
    # ---- the decision
    n = s_["n"]
    if n < RULES["min_n"]:
        verdict, decision = "n < 30", "NO VERDICT (too few stars with a spectrum): the Gaia colour stays as it is, reported as not measurable"
    elif s_["median"] <= RULES["median"] and s_["p90"] <= RULES["p90"]:
        verdict, decision = "pass", "KEEP the Gaia colour of non-saturated stars"
    else:
        verdict, decision = "MISS", "GAIA_FALLBACK = False (no Gaia colour anywhere)"
    add("DECISION", "arm A on the stars with a spectrum", n, "median Delta E", s_["median"], f"<= {RULES['median']} (n >= {RULES['min_n']})", "pass" if n >= RULES["min_n"] and s_["median"] <= RULES["median"] else "MISS")
    add("DECISION", "arm A on the stars with a spectrum", n, "p90 Delta E", s_["p90"], f"<= {RULES['p90']}", "pass" if s_["p90"] <= RULES["p90"] else "MISS")
    add("DECISION", "", 0, "rule of the review session", float(verdict == "pass"), "median and p90, else GAIA_FALLBACK = False", decision)
    out = pd.DataFrame(rows)
    out.to_csv(a.out / "summary.csv", index=False)
    RI.write(a.out, t0=t0, inputs=[V2 / "benchmark/sdss_sky/truth.csv", V2 / "benchmark/truth_data/ground_truth.csv"],
             note="PREREG_GAIA_NONSAT: the Gaia colour of the non-saturated stars painted from Gaia, against the SDSS spectrum colour", extra={"population_sha256": pop_sha, "counts": counts, "overlap": ind, **http})
    with pd.option_context("display.width", 220, "display.max_colwidth", 90):
        print(out.to_string(index=False))
        print(comp)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
