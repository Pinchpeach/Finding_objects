#!/usr/bin/env python3
"""PREREG_DR4_CRITERIA ADDENDUM 5g supplement (2026-12-07): ten POST-HOC, report-only analyses of the stored D1-D4 values.

Nothing here decides anything.  The definitions were committed (797dab2) before any value below was computed; every function is the computation of one of them, on the stored
data only (no query).  Shares and widths on fewer than 30 (widths: 200) values are not printed, the cell says ``n<30`` / ``n<200`` and keeps its counts.

    python fix_dr4_reports.py layerdrop  --d2 D2 --sigma sigma.json --out DIR   # item 1
    python fix_dr4_reports.py d1plx      --d1 D1 --truth GT --out DIR           # item 2
    python fix_dr4_reports.py envruwe    --d2 D2 --out DIR                      # item 3
    python fix_dr4_reports.py secmotion  --d2 D2 --d4-tarball D4 --out DIR      # item 4
    python fix_dr4_reports.py fillratios --d2 D2 --d3 D3 --out DIR              # item 5
    python fix_dr4_reports.py d2density  --d2 D2 --out DIR                      # item 6
    python fix_dr4_reports.py worigin    --d4-tarball D4 --d1 D1 --out DIR      # item 7
    python fix_dr4_reports.py galg20     --d1 D1 --d1-dr3 DR3 --out DIR         # item 8
    python fix_dr4_reports.py retention  --d1 D1 --d1-dr3 DR3 --out DIR         # item 9

ADDENDUM 5i and 5g supplement 2 (2026-12-07; definitions committed in 76e2ab3 BEFORE this code and before any of their values):

    python fix_dr4_reports.py cstar5i    --d1 D1 --d1-dr3 DR3 --d2 D2 --sigma sigma.json --layerdrop layerdrop.json [--d1-all-columns matched_all_columns.csv.gz] --out DIR
    python fix_dr4_reports.py ext_plx    --d1 D1 --d1-dr3 DR3 --out DIR         # supplement 2 item 1
    python fix_dr4_reports.py unrel      --d1 D1 --d2 D2 --d3 D3 --d4-tarball D4 --out DIR   # item 2
    python fix_dr4_reports.py denscomp   --d3 D3 --density-regions CSV --out DIR # item 3
    python fix_dr4_reports.py plxtail    --d1 D1 --out DIR                      # item 4
    python fix_dr4_reports.py ruwefate   --d2 D2 --out DIR                      # item 5

ADDENDUM 5k (2026-12-07; definition committed in e6df214 BEFORE this code and before any value):

    python fix_dr4_reports.py newtag     --d2 D2 --ruwefate ruwefate.json --out DIR     # CLOSE_COMPANION: recovery with/without it, its sources' DR3 flag, overall shares

ADDENDUM 5l (2026-12-07; definition committed in 7eae75c BEFORE this code and before any value):

    python fix_dr4_reports.py paramscheck --d1 matched_all_columns.csv.gz --out DIR   # the 5j proxy for the parameter count against the real astrometric_params of D1, per astrometry_origin cell

ADDENDUM 5m (2026-12-07; definitions committed in 2385d0c BEFORE this code and before any of their values):

    python fix_dr4_reports.py nssmissing  --d1 D1 --d2 D2 --d3 D3 [--code-root V2] --out DIR   # ADDENDUM 3 N1 (i)(ii)(iii)
    python fix_dr4_reports.py bgs         --d1 D1 --d1-dr3 DR3 [--ls LS] --out DIR            # section 3.7 first item: delta_G of the BGS G - r window
    python fix_dr4_reports.py bprpmap     --d1 D1 --d1-dr3 DR3 [--truth GT] --out DIR         # section 3.7 second item: BP-RP shift per spectral letter

Item 10 (the (e1)(e2) additions to the 5-sigma flag exploration) is ``results_criteria_values_2026-12-07/door5/explore_door5_post_hoc.py``.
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
for _p in (HERE, V2 / "benchmark", V2 / "Preprocess", V2 / "benchmark" / "split_key"):
    sys.path.insert(0, str(_p))
import decide_dr4_gaia as DG  # noqa: E402
import fix_dr4_values as F  # noqa: E402

MIN_CELL = 30  # a share on fewer values is not printed ("n<30")
ENV = "gaia_source_environment"
ORD = "all_source_astrometry"
ENV_G_BINS = ((None, 14.0), (14.0, 16.0), (16.0, 17.0), (17.0, 18.0))  # item 3: G <= 18 split for the standardisation
FILL_G_BINS = ((None, 17.0), (17.0, 18.0), (18.0, 19.0), (19.0, 20.0), (20.0, 21.0), (21.0, None))  # item 5
MATCH_RADII = (0.5, 1.0)  # arcsec; the first is the main one
PM_YEARS = 1.5  # DR4 proper motion x 1.5 yr > 0.25 arcsec: how far an unmoved match can be off (item 3)
PM_OFFSET_ARCSEC = 0.25
RUWE_DR3 = 1.4
HIGH_LAYERS, LOW_LAYERS = (25, 45), (5, 11)
FILL_COLUMNS = ("astrometric_gof_al", "ruwe", "bp_rp", "phot_bp_mean_mag", "phot_rp_mean_mag")
NOT_IN_TABLES = ("astrometric_excess_noise", "ipd_frac_multi_peak", "colour_origin")  # asked for in item 5; checked against the real headers
PLX_BIAS_NULL = "tentative_parallax_bias"


# ---------------------------------------------------------------------------------------------------------------------------------------------------------------
# small helpers

def band_labels(g, bins, none_label: str = "G none") -> np.ndarray:
    """Label of each G in ``bins`` (a tuple of (lo, hi), None = open; [lo, hi)); NaN -> ``none_label``."""
    g = np.asarray(g, dtype=float)
    out = np.full(len(g), none_label, dtype=object)
    for lo, hi in bins:
        name = f"<{hi:g}" if lo is None else (f">={lo:g}" if hi is None else f"{lo:g}-{hi:g}")
        m = np.isfinite(g) & (True if lo is None else g >= lo) & (True if hi is None else g < hi)
        out[m] = name
    return out


def band_names(bins) -> list[str]:
    return [f"<{hi:g}" if lo is None else (f">={lo:g}" if hi is None else f"{lo:g}-{hi:g}") for lo, hi in bins]


def share_cell(k: int, n: int, min_n: int = MIN_CELL) -> dict:
    """Counts always, the share only when the denominator reaches ``min_n``."""
    k, n = int(k), int(n)
    return {"k": k, "n": n, "share": (k / n if n >= min_n else None), "note": "" if n >= min_n else f"n<{min_n}"}


def orig_group(origin) -> np.ndarray:
    """``astrometry_origin`` -> all_source_astrometry / gaia_source_environment / nss / crowded_field_source / other (empty and unknown values are 'other')."""
    s = pd.Series(origin).astype("string").fillna("").str.strip()
    out = np.full(len(s), "other", dtype=object)
    out[s.eq(ORD).to_numpy(bool)] = ORD
    out[s.eq(ENV).to_numpy(bool)] = ENV
    out[s.str.startswith("nss_").to_numpy(bool)] = "nss"
    out[s.eq("crowded_field_source").to_numpy(bool)] = "crowded_field_source"
    return out


def layer_of_stratum(stratum: str) -> str:
    n = F.abs_b_of_stratum(stratum)
    return f"|b|={n}" if n is not None else "unknown"


def _num(df: pd.DataFrame, col: str) -> np.ndarray:
    return pd.to_numeric(df[col], errors="coerce").to_numpy(float) if col in df else np.full(len(df), np.nan)


def _write_all(out: Path, name: str, obj) -> None:
    F._write(out, name, F._strip(obj))


# ---------------------------------------------------------------------------------------------------------------------------------------------------------------
# 1. layer drop  (sigma_C*(G) validation by |b| layer)

def per_bin_table(stars: pd.DataFrame, predict) -> list[dict]:
    """Per half-magnitude bin of ``stars``: the number of stars, sigma_bin (1.4826 x MAD about the bin median), sigma_fit at the bin's median G, their ratio, and whether the bin is 'counted'."""
    bins = DG.scatter_bins(stars)
    rows = []
    for r in bins.itertuples():
        fit = float(predict(np.array([r.g_median]))[0]) if r.n > 0 and np.isfinite(r.g_median) else float("nan")
        rows.append({"g_lo": r.g_lo, "g_hi": r.g_hi, "n": int(r.n), "counted": bool(r.counted), "sigma_bin": r.sigma, "sigma_fit": fit,
                     "ratio": (r.sigma / fit) if np.isfinite(fit) and fit > 0 and np.isfinite(r.sigma) else float("nan")})
    return rows


def layer_drop(cones_a: dict[str, pd.DataFrame], cones_b: dict[str, pd.DataFrame], layer_a: dict[str, str], layer_b: dict[str, str], dr3_b: dict[str, pd.DataFrame], fit: dict) -> dict:
    """Item 1: for each |b| layer L the validation of sigma_C* without L, (V1) the fit unchanged and B without L, (V2) F2 refitted on A without L and B without L.

    ``cones_*``: cone -> its ``DG.scatter_sample`` stars; ``layer_*``: cone -> '|b|=N'; ``dr3_b``: cone -> its DR3 base frame (for the DR3 reference share); ``fit``: ``fit_shape`` of all of A.
    No adoption is decided (``adopted`` is not computed): ``a_ok`` and ``b_ok`` only."""
    layers = sorted({*layer_a.values(), *layer_b.values()} - {"unknown"}, key=lambda s: int(s.split("=")[1]))
    out: dict = {"report_only": True, "layers": layers, "variants": {}}
    for layer in layers:
        keep_a = [n for n in cones_a if layer_a.get(n) != layer]
        keep_b = [n for n in cones_b if layer_b.get(n) != layer]
        block: dict = {"n_cones_a": len(keep_a), "n_cones_b": len(keep_b), "n_cones_a_removed": len(cones_a) - len(keep_a), "n_cones_b_removed": len(cones_b) - len(keep_b)}
        if not keep_b or not keep_a:
            out["variants"][layer] = {**block, "note": "no cone left"}
            continue
        stars_b = pd.concat([cones_b[n] for n in keep_b], ignore_index=True)
        stars_a = pd.concat([cones_a[n] for n in keep_a], ignore_index=True)
        ref = F.dr3_reference_share([dr3_b[n] for n in keep_b if n in dr3_b])
        bins_b = DG.scatter_bins(stars_b)
        for tag, f in (("V1_fit_unchanged", fit), ("V2_refit_without_layer", F.fit_shape(DG.scatter_bins(stars_a), "F2"))):
            if f is None:
                block[tag] = {"note": "F2 cannot be fitted on the remaining A"}
                continue
            ad = F.adopt_sigma(f, stars_b, ref["share_3sigma"])
            ad.pop("adopted", None)
            ad.pop("reason", None)
            block[tag] = {"fit_params": f["params"], "weighted_rms": ad.get("weighted_rms"), "a_ok": ad.get("a_ok"), "b_ok": ad.get("b_ok"), "share_1sigma": ad.get("share_1sigma"),
                          "share_3sigma": ad.get("share_3sigma"), "dr3_reference_3sigma": ref["share_3sigma"], "n_stars": ad.get("n_stars"), "n_bins": ad.get("n_bins"),
                          "per_bin": per_bin_table(stars_b, f["predict"]),
                          "median_z_of_remaining_layers": {k: v["median_z"] for k, v in F.b_layer_residuals({n: cones_b[n] for n in keep_b}, {n: layer_b[n] for n in keep_b}, bins_b, f["predict"]).items()}}
        out["variants"][layer] = block
    return out


def cmd_layerdrop(a) -> dict:
    split = pd.read_csv(a.split)
    sig = json.load(open(a.sigma))
    names_a, names_b = list(split.loc[split["split"] == "A", "name"]), list(split.loc[split["split"] == "B", "name"])
    regions = F.read_pair_state(a.d2)
    names_a, removed_a = F.without_incomplete(regions, names_a, "cstar_udf", split)
    names_b, removed_b = F.without_incomplete(regions, names_b, "cstar_udf", split)
    F.check_cstar_file_rows(a.d2, names_a + names_b, regions)
    fa, info_a = DG.read_scatter_sample(a.d2, names_a)
    fb, info_b = DG.read_scatter_sample(a.d2, names_b)
    d3f, info3 = F._read_dr3_for_reference(a.d2, info_b["used"])
    bad, unchecked = [], {}
    for rel, used, frames in (("DR4", info_a["used"], fa), ("DR4", info_b["used"], fb), ("DR3", info3["used"], d3f)):
        b, u = F.base_row_problems(rel, used, frames, regions)
        bad += b
        unchecked.setdefault(rel, []).extend(u)
    F.stop_on_base_mismatch(bad)
    cones_a = {n: DG.scatter_sample([f]) for n, f in zip(info_a["used"], fa)}
    cones_b = {n: DG.scatter_sample([f]) for n, f in zip(info_b["used"], fb)}
    fit = F.fit_shape(DG.scatter_bins(pd.concat(list(cones_a.values()), ignore_index=True)), "F2")
    # the recomputed fit and the B cones must be the ones of the adopted sigma.json, otherwise this is not a variant of that result
    same = all(math.isclose(fit["params"][k], sig["fit"]["params"][k], rel_tol=0, abs_tol=1e-15) for k in ("a", "b", "c")) and info_b["used"] == sig["cones_B"]["used"]
    if not same:
        raise SystemExit(f"the F2 fit or the B cones recomputed here differ from {a.sigma}: this is not a variant of the adopted result; nothing is written")
    labels = F.split_labels(split)
    layer_a = {n: layer_of_stratum(labels.get(n, ("", ""))[1]) for n in cones_a}
    layer_b = {n: layer_of_stratum(labels.get(n, ("", ""))[1]) for n in cones_b}
    out = layer_drop(cones_a, cones_b, layer_a, layer_b, dict(zip(info3["used"], d3f)), fit)
    out["matches_sigma_json"] = {"fit_params": True, "b_cones": True}
    out["extras_5d"] = {"removed": removed_a + removed_b, "base_rows_unchecked": unchecked}
    return out


# ---------------------------------------------------------------------------------------------------------------------------------------------------------------
# 2. D1 parallax, descriptive

def corrected_parallax(df: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    """The DR4 parallax of section 3.5 (zero point added, +0.046 where ``tentative_parallax_bias`` is empty) and its error."""
    import gaia_assumptions as GA

    bias = _num(df, PLX_BIAS_NULL)
    return _num(df, "parallax") + GA.for_release("DR4").parallax_shift(bias), _num(df, "parallax_error")


def weighted_mean(x: np.ndarray, err: np.ndarray) -> dict:
    ok = np.isfinite(x) & np.isfinite(err) & (err > 0)
    if not ok.any():
        return {"n": 0, "mean": float("nan"), "error": float("nan")}
    w = 1.0 / err[ok] ** 2
    return {"n": int(ok.sum()), "mean": float(np.sum(w * x[ok]) / w.sum()), "error": float(1.0 / math.sqrt(w.sum()))}


def d1_parallax_descriptive(q: pd.DataFrame, top: int = 10) -> dict:
    """Item 2.  ``q``: the D1 train truth quasars (columns parallax, parallax_error, tentative_parallax_bias, phot_g_mean_mag, astrometry_origin, benchmark_id, optional subclass)."""
    x, err = corrected_parallax(q)
    ok = np.isfinite(x) & np.isfinite(err) & (err > 0)
    has_bias = np.isfinite(_num(q, PLX_BIAS_NULL))
    lab = F.g_bin_labels(_num(q, "phot_g_mean_mag"))
    out: dict = {"n_quasars": int(len(q)), "n_usable": int(ok.sum()), "weighted_mean": {"all": weighted_mean(x, err), "with_tentative_bias": weighted_mean(np.where(has_bias, x, np.nan), err),
                                                                                    "without_tentative_bias": weighted_mean(np.where(~has_bias, x, np.nan), err)}}
    med = lambda m: {"n": int((ok & m).sum()), "median": float(np.median(x[ok & m])) if (ok & m).any() else float("nan")}  # noqa: E731
    out["unweighted_median"] = {"all": med(np.ones(len(q), dtype=bool)), "with_tentative_bias": med(has_bias), "without_tentative_bias": med(~has_bias),
                                "by_g_bin": {name: {"all": med(lab == name), "with_tentative_bias": med((lab == name) & has_bias), "without_tentative_bias": med((lab == name) & ~has_bias)}
                                             for name in [f"<{hi:g}" if lo is None else f"{lo:g}-{hi:g}" for lo, hi in F.CRF_G_BINS]}}
    sel = ok & (lab == "17-18")
    d = q.loc[sel, ["benchmark_id", "phot_g_mean_mag", "parallax_error", "astrometry_origin"] + (["subclass"] if "subclass" in q else [])].copy()
    d["corrected_parallax"] = x[sel]
    w = 1.0 / err[sel] ** 2
    d["weight_share"] = w / w.sum() if len(w) else w
    d["abs_corrected_parallax_over_error"] = np.abs(x[sel]) / err[sel]
    d = d.sort_values("weight_share", ascending=False).head(top)
    rest = sel.copy()
    rest[np.flatnonzero(sel)[np.argsort(-w)[:top]]] = False
    out["bin_17_18"] = {"n": int(sel.sum()), "top_weights": d.to_dict(orient="records"), "top_weight_share_sum": float(d["weight_share"].sum()) if len(d) else float("nan"),
                        "weighted_mean_all": weighted_mean(np.where(sel, x, np.nan), err), "weighted_mean_without_top": weighted_mean(np.where(rest, x, np.nan), err)}
    return out


def cmd_d1plx(a) -> dict:
    d1 = pd.read_csv(a.d1, low_memory=False)
    tr, info = F._d1_train(d1)
    q = tr[tr["truth_class"] == "QSO"].copy()
    gt = pd.read_csv(a.truth, low_memory=False, usecols=["benchmark_id", "subclass"]).drop_duplicates("benchmark_id")
    q = q.merge(gt, on="benchmark_id", how="left")
    return {"split_info": info, **d1_parallax_descriptive(q)}


# ---------------------------------------------------------------------------------------------------------------------------------------------------------------
# 3. environment-origin sources against DR3 RUWE

def _unit_vectors(ra, dec) -> np.ndarray:
    r, d = np.radians(np.asarray(ra, dtype=float)), np.radians(np.asarray(dec, dtype=float))
    return np.column_stack([np.cos(d) * np.cos(r), np.cos(d) * np.sin(r), np.sin(d)])


def match_nearest(ra1, dec1, ra2, dec2, radius_arcsec: float) -> np.ndarray:
    """For each source of set 1 the index of the nearest source of set 2 within ``radius_arcsec`` of angular distance (-1: none).  No proper-motion correction (ADDENDUM 5g supplement item 3)."""
    from scipy.spatial import cKDTree

    ra1, dec1, ra2, dec2 = (np.asarray(v, dtype=float) for v in (ra1, dec1, ra2, dec2))
    out = np.full(len(ra1), -1, dtype=int)
    ok1, ok2 = np.isfinite(ra1) & np.isfinite(dec1), np.isfinite(ra2) & np.isfinite(dec2)
    if not ok1.any() or not ok2.any():
        return out
    idx2 = np.flatnonzero(ok2)
    chord = 2.0 * math.sin(math.radians(radius_arcsec / 3600.0) / 2.0)
    dist, j = cKDTree(_unit_vectors(ra2[ok2], dec2[ok2])).query(_unit_vectors(ra1[ok1], dec1[ok1]), k=1, distance_upper_bound=chord)
    hit = np.isfinite(dist)
    res = np.full(int(ok1.sum()), -1, dtype=int)
    res[hit] = idx2[j[hit]]
    out[ok1] = res
    return out


def env_cone_rows(d3: pd.DataFrame, d4: pd.DataFrame, radius_arcsec: float) -> pd.DataFrame:
    """DR4 sources of one cone with G <= 18 and an origin of interest (environment 'env', ordinary 'ctrl', NSS 'nss'), each with its DR3 match: ``d3_row`` (-1 none), DR3 RUWE, PM offset."""
    g = _num(d4, "phot_g_mean_mag")
    grp = orig_group(d4["astrometry_origin"] if "astrometry_origin" in d4 else np.full(len(d4), ""))
    cls = np.where(grp == ENV, "env", np.where(grp == ORD, "ctrl", np.where(grp == "nss", "nss", "")))
    keep = np.isfinite(g) & (g <= 18.0) & (cls != "")
    sub = d4.loc[keep]
    j = match_nearest(_num(sub, "ra"), _num(sub, "dec"), _num(d3, "ra"), _num(d3, "dec"), radius_arcsec)
    ruwe3 = _num(d3, "ruwe")
    pm = np.hypot(_num(sub, "pmra"), _num(sub, "pmdec"))  # mas/yr
    return pd.DataFrame({"cls": cls[keep], "g": g[keep], "d3_row": j, "ruwe3": np.where(j >= 0, ruwe3[np.clip(j, 0, max(len(d3) - 1, 0))] if len(d3) else np.nan, np.nan),
                         "pm_offset_arcsec": pm * PM_YEARS / 1000.0})


def _standardised(env: pd.DataFrame, ctrl: pd.DataFrame) -> dict:
    """Environment share / control share standardised to the environment's G distribution (ENV_G_BINS); bins where the control has < 30 values or the environment none are left out (listed)."""
    ne = {b: 0 for b in band_names(ENV_G_BINS)}
    out_bins: dict = {}
    le = band_labels(env["g"].to_numpy(float), ENV_G_BINS)
    lc = band_labels(ctrl["g"].to_numpy(float), ENV_G_BINS)
    num = den = exp = 0.0
    used, left_out = [], []
    for name in ne:
        e, c = env[le == name], ctrl[lc == name]
        n_e, k_e = int(len(e)), int((e["ruwe3"] > RUWE_DR3).sum())
        n_c, k_c = int(len(c)), int((c["ruwe3"] > RUWE_DR3).sum())
        out_bins[name] = {"env": share_cell(k_e, n_e), "ctrl": share_cell(k_c, n_c)}
        if n_e == 0 or n_c < MIN_CELL:
            left_out.append(name)
            continue
        used.append(name)
        num += k_e
        den += n_e
        exp += n_e * (k_c / n_c)
    res = {"by_g_bin": out_bins, "bins_used": used, "bins_left_out": left_out, "n_env_in_used_bins": int(den)}
    if den < MIN_CELL:
        return {**res, "ratio": None, "note": f"n<{MIN_CELL}"}
    if exp == 0:
        return {**res, "ratio": None, "note": "control share 0 in every used bin: no ratio"}
    return {**res, "env_share": num / den, "control_share_standardised": exp / den, "ratio": (num / den) / (exp / den), "note": ""}


def env_ruwe_summary(rows: pd.DataFrame) -> dict:
    """One group of cones (all, A, B, a layer ...): per class the counts (matched / unmatched / with a DR3 RUWE / above 1.4), the standardised environment/control ratio, the proper-motion offset counts."""
    out: dict = {}
    for cls in ("env", "ctrl", "nss"):
        r = rows[rows["cls"] == cls]
        matched = r["d3_row"] >= 0
        with_ruwe = matched & np.isfinite(r["ruwe3"])
        k = int((with_ruwe & (r["ruwe3"] > RUWE_DR3)).sum())
        pm_ok = matched & np.isfinite(r["pm_offset_arcsec"])
        claimed = r.loc[matched, "d3_row"]
        out[cls] = {"n_sources": int(len(r)), "n_matched": int(matched.sum()), "n_unmatched": int((~matched).sum()), "ruwe_exceed": share_cell(k, int(with_ruwe.sum())),
                    "n_matched_without_ruwe": int((matched & ~np.isfinite(r["ruwe3"])).sum()), "n_dr3_sources_claimed_twice": int((claimed.value_counts() > 1).sum()) if len(claimed) else 0,
                    "pm_bearing_matched": int(pm_ok.sum()), "pm_offset_gt_0p25": share_cell(int((pm_ok & (r["pm_offset_arcsec"] > PM_OFFSET_ARCSEC)).sum()), int(pm_ok.sum()))}
    out["standardised"] = _standardised(rows[(rows["cls"] == "env") & (rows["d3_row"] >= 0) & np.isfinite(rows["ruwe3"])], rows[(rows["cls"] == "ctrl") & (rows["d3_row"] >= 0) & np.isfinite(rows["ruwe3"])])
    return out


def env_ruwe_report(cones: list[tuple[str, str, str, pd.DataFrame, pd.DataFrame]], radius: float) -> dict:
    """Item 3 for one radius.  ``cones``: (name, A/B, '|b|=N', DR3 frame, DR4 frame)."""
    parts = []
    for name, grp, layer, d3, d4 in cones:
        r = env_cone_rows(d3, d4, radius)
        r["cone"], r["split"], r["layer"] = name, grp, layer
        parts.append(r)
    rows = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(columns=["cls", "g", "d3_row", "ruwe3", "pm_offset_arcsec", "cone", "split", "layer"])
    out = {"radius_arcsec": radius, "all": env_ruwe_summary(rows), "by_split": {s: env_ruwe_summary(rows[rows["split"] == s]) for s in sorted(rows["split"].unique())},
           "by_layer": {l: env_ruwe_summary(rows[rows["layer"] == l]) for l in sorted(rows["layer"].unique())}}
    for tag, layers in (("high_latitude_25_45", HIGH_LAYERS), ("low_latitude_5_11", LOW_LAYERS)):
        out[tag] = env_ruwe_summary(rows[rows["layer"].isin([f"|b|={b}" for b in layers])])
    hi, lo = out["high_latitude_25_45"]["standardised"].get("ratio"), out["low_latitude_5_11"]["standardised"].get("ratio")
    r_all = out["all"]["standardised"].get("ratio")
    out["predictions"] = {"P-env1_ratio_ge_2": None if r_all is None else bool(r_all >= 2.0), "P-env2_high_gt_low": None if hi is None or lo is None else bool(hi > lo),
                          "ratio_all": r_all, "ratio_high": hi, "ratio_low": lo}
    return out


def cmd_envruwe(a) -> dict:
    split = pd.read_csv(a.split)
    labels = F.split_labels(split)
    cones, used, dropped = [], [], {}
    for n in split["name"]:
        c = F.read_pair_cone(a.d2, n)
        if c is None:
            dropped[str(n)] = "missing dr3 or dr4 file"
            continue
        cones.append((str(n), labels[str(n)][0], layer_of_stratum(labels[str(n)][1]), c[0], c[1]))
        used.append(str(n))
    if not cones:
        raise SystemExit(f"no cone has both files: {dropped}")
    regions = F.read_pair_state(a.d2, required=False)
    b3, u3 = F.base_row_problems("DR3", used, [c[3] for c in cones], regions)
    b4, u4 = F.base_row_problems("DR4", used, [c[4] for c in cones], regions)
    F.stop_on_base_mismatch(b3 + b4)
    return {"n_cones": len(cones), "dropped": dropped, "base_rows_unchecked": {"DR3": u3, "DR4": u4},
            **{f"radius_{r:g}": env_ruwe_report(cones, r) for r in MATCH_RADII}}


# ---------------------------------------------------------------------------------------------------------------------------------------------------------------
# 4. secondary-source motion significance

def residual_widths(df: pd.DataFrame) -> dict:
    """Widths (P84 - P16)/2 of pmra / pmra_error, pmdec / pmdec_error and the corrected parallax / parallax_error."""
    x = _num(df, "pmra") / _num(df, "pmra_error")
    y = _num(df, "pmdec") / _num(df, "pmdec_error")
    p, e = corrected_parallax(df)
    return {"n": int(len(df)), "w_pmra": F.width_p16_p84(x), "w_pmdec": F.width_p16_p84(y), "w_parallax": F.width_p16_p84(p / e)}


def secondary_motion_d4(d4: pd.DataFrame) -> dict:
    """Item 4 on D4: environment-origin quasars against ordinary-origin quasars in the same G bin; not computed when there are fewer than 30 environment quasars."""
    grp = orig_group(d4["astrometry_origin"])
    out: dict = {"counts_by_origin_group": {k: int(v) for k, v in pd.Series(grp).value_counts().items()}}
    env = d4[grp == ENV]
    if len(env) < MIN_CELL:
        return {**out, "n_env": int(len(env)), "computed": False, "note": f"n<{MIN_CELL}: fewer than 30 environment-origin quasars, no width"}
    lab = F.g_bin_labels(_num(d4, "phot_g_mean_mag"))
    out.update({"computed": True, "all_g": {"env": residual_widths(env), "ordinary": residual_widths(d4[grp == ORD])}, "by_g_bin": {}})
    for _, name in [(lo, f"<{hi:g}" if lo is None else f"{lo:g}-{hi:g}") for lo, hi in F.CRF_G_BINS]:
        e, o = d4[(grp == ENV) & (lab == name)], d4[(grp == ORD) & (lab == name)]
        out["by_g_bin"][name] = {"env_n": int(len(e)), "ordinary_n": int(len(o)),
                                 "env": residual_widths(e) if len(e) >= MIN_CELL else {"note": f"n<{MIN_CELL}"}, "ordinary": residual_widths(o) if len(o) >= MIN_CELL else {"note": f"n<{MIN_CELL}"}}
    return out


def significance_summary(df: pd.DataFrame) -> dict:
    """Item 4 on D2 (G <= 18): the median of the proper-motion significance (k = 1, floor 0) and of |parallax / error|, and the share above 10 sigma."""
    out: dict = {"n": int(len(df))}
    if len(df) < MIN_CELL:
        return {**out, "note": f"n<{MIN_CELL}"}
    with np.errstate(invalid="ignore", divide="ignore"):
        pm = F.pm_significance(df)
        plx = np.abs(_num(df, "parallax") / _num(df, "parallax_error"))
    for tag, v in (("pm", pm), ("plx", plx)):
        v = v[np.isfinite(v)]
        out[tag] = {"n": int(len(v)), "median": float(np.median(v)) if len(v) else float("nan"), "share_gt_10": share_cell(int((v > 10.0).sum()), len(v))}
    return out


def cmd_secmotion(a) -> dict:
    d4, d4_input = F.read_final_d4(a.d4_tarball)
    out: dict = {"d4_input": d4_input, "d4": secondary_motion_d4(d4)}
    split = pd.read_csv(a.split)
    frames = []
    for n in split["name"]:
        c = F.read_pair_cone(a.d2, n)
        if c is not None:
            f = c[1]
            frames.append(f[(_num(f, "phot_g_mean_mag") <= 18.0)])
    d2 = pd.concat(frames, ignore_index=True)
    grp = orig_group(d2["astrometry_origin"])
    out["d2_g_le_18"] = {"environment": significance_summary(d2[grp == ENV]), "ordinary": significance_summary(d2[grp == ORD]), "n_cones": len(frames)}
    return out


# ---------------------------------------------------------------------------------------------------------------------------------------------------------------
# 5. fill ratios and colour missing

def fill_ratios(df: pd.DataFrame, columns=FILL_COLUMNS) -> dict:
    """Item 5 (i): per ``astrometry_origin`` group value ('(none)' for an empty one) the share of non-null values of each column, the number of exact zeros in ``bp_rp``, and the per-column presence."""
    origin = df["astrometry_origin"].astype("string").fillna("(none)") if "astrometry_origin" in df else pd.Series(["(none)"] * len(df), dtype="string")
    out: dict = {"columns_present": {c: bool(c in df.columns) for c in tuple(columns) + NOT_IN_TABLES}, "by_origin": {}}
    for val in sorted(origin.unique()):
        m = (origin == val).to_numpy(bool)
        row = {"n": int(m.sum())}
        for c in columns:
            if c in df.columns:
                nn = int(df.loc[m, c].notna().sum())
                row[c] = share_cell(nn, int(m.sum()))
        if "bp_rp" in df.columns:
            row["bp_rp_exactly_zero"] = int((pd.to_numeric(df.loc[m, "bp_rp"], errors="coerce") == 0.0).sum())
        out["by_origin"][val] = row
    return out


def colour_missing_table(df: pd.DataFrame) -> dict:
    """Item 5 (ii): per origin the number of rows and of rows without ``bp_rp`` by G band ([lo, hi); 'G none' = no G); each cell has its denominator and 'n<30' below it."""
    origin = df["astrometry_origin"].astype("string").fillna("(none)") if "astrometry_origin" in df else pd.Series(["(none)"] * len(df), dtype="string")
    lab = band_labels(_num(df, "phot_g_mean_mag"), FILL_G_BINS)
    miss = ~np.isfinite(_num(df, "bp_rp"))
    out = {}
    for val in sorted(origin.unique()):
        m = (origin == val).to_numpy(bool)
        out[val] = {name: share_cell(int((m & (lab == name) & miss).sum()), int((m & (lab == name)).sum())) for name in band_names(FILL_G_BINS) + ["G none"]}
    return out


def _read_dr4_columns(pair: Path, name: str, wanted) -> pd.DataFrame | None:
    f = F._one(pair / name / "dr4", "gaia_dr3_ra*.csv")
    if f is None:
        return None
    return pd.read_csv(f, low_memory=False, usecols=lambda c: c in set(wanted))


def cmd_fillratios(a) -> dict:
    wanted = set(FILL_COLUMNS) | set(NOT_IN_TABLES) | {"astrometry_origin", "phot_g_mean_mag"}
    out: dict = {"definitions": "ADDENDUM 5g supplement item 5; D2 and D3 are not sky-uniform samples: do not divide a share of Q1 (6.8 %, 21.6 %) by G"}
    for tag, pair, names in (("d2", a.d2, list(pd.read_csv(a.split)["name"])), ("d3", a.d3, list(pd.read_csv(a.regions)["name"]))):
        frames, used, dropped = [], [], {}
        for n in names:
            f = _read_dr4_columns(pair, str(n), wanted)
            if f is None:
                dropped[str(n)] = "missing dr4 file"
                continue
            frames.append(f)
            used.append(str(n))
        regions = F.read_pair_state(pair, required=False)
        bad, unchecked = F.base_row_problems("DR4", used, frames, regions)
        F.stop_on_base_mismatch(bad)
        df = pd.concat(frames, ignore_index=True)
        out[tag] = {"n_cones": len(used), "dropped": dropped, "n_rows": int(len(df)), "base_rows_unchecked": unchecked, "fill": fill_ratios(df), "colour_missing_by_origin_and_g": colour_missing_table(df)}
    return out


# ---------------------------------------------------------------------------------------------------------------------------------------------------------------
# 6. D2 density ratio

def cmd_d2density(a) -> dict:
    split = pd.read_csv(a.split)
    labels = F.split_labels(split)
    rows, dropped = [], {}
    for n in split["name"]:
        c = F.read_pair_cone(a.d2, n)
        if c is None:
            dropped[str(n)] = "missing dr3 or dr4 file"
            continue
        d3, d4 = c
        rows.append({"name": str(n), "split": labels[str(n)][0], "stratum": labels[str(n)][1], "layer": layer_of_stratum(labels[str(n)][1]),
                     "rho3": F.local_density_s2(d3["ra"], d3["dec"], d3["phot_g_mean_mag"]), "rho4": F.local_density_s2(d4["ra"], d4["dec"], d4["phot_g_mean_mag"])})
    t = pd.DataFrame(rows)

    def R(m) -> dict:
        s = t[m]
        return F.density_ratio(s["rho3"].to_numpy(float), s["rho4"].to_numpy(float))

    out = {"n_cones": int(len(t)), "dropped": dropped, "all": R(np.ones(len(t), dtype=bool)), "by_layer": {l: R((t["layer"] == l).to_numpy(bool)) for l in sorted(t["layer"].unique())},
           "by_stratum": {s: R((t["stratum"] == s).to_numpy(bool)) for s in sorted(t["stratum"].unique())}, "d3_p104_R_for_reference": 1.0580191573721403,
           "note": "report only; no test against the D3 value"}
    out["abs_b_45"] = out["by_layer"].get("|b|=45")
    out["cones"] = t.to_dict(orient="records")
    return out


# ---------------------------------------------------------------------------------------------------------------------------------------------------------------
# 7-9. D4 / D1 by origin group; matched GALAXY at G >= 20; star retention per G band

def width_by_group(df: pd.DataFrame) -> dict:
    """Item 7: per origin group the ``crf_error_scale`` widths (G < 21, mean of the two proper-motion widths); under 200 objects only the count."""
    grp = orig_group(df["astrometry_origin"] if "astrometry_origin" in df else np.full(len(df), ""))
    out = {}
    for name in (ORD, ENV, "nss", "crowded_field_source", "other"):
        sub = df[grp == name]
        r = F.crf_error_scale(sub) if len(sub) else {"n": 0}
        n = int(r.get("n", 0))
        out[name] = {"n_rows": int(len(sub)), "n_g_lt_21": n, **({"w_pmra": r["w_pmra"], "w_pmdec": r["w_pmdec"], "mean_width": r.get("mean_width")} if n >= F.CRF_MIN_N else {"note": f"n<{F.CRF_MIN_N}"})}
    return out


def cmd_worigin(a) -> dict:
    d4, d4_input = F.read_final_d4(a.d4_tarball)
    d1 = pd.read_csv(a.d1, low_memory=False)
    tr, info = F._d1_train(d1)
    return {"d4_input": d4_input, "d4": width_by_group(d4), "d1_train_qso": {"split_info": info, "groups": width_by_group(tr[tr["truth_class"] == "QSO"])}}


def d1_matched_both(d1: pd.DataFrame, d3: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """The D1 train objects matched in both releases, DR4 side and DR3 side with the same row order (the construction of ``fix_dr4_values.cmd_crf``)."""
    tr, info = F._d1_train(d1)
    both = tr.merge(d3[["benchmark_id"] + [c for c in d3.columns if c in set(tr.columns) and c != "benchmark_id" and c not in ("truth_class",)]], on="benchmark_id", suffixes=("", "__dr3"))
    d4m = both[[c for c in both.columns if not c.endswith("__dr3")]].reset_index(drop=True)
    d3m = both[["benchmark_id"] + [c for c in both.columns if c.endswith("__dr3")]].rename(columns=lambda c: c[:-5] if c.endswith("__dr3") else c).reset_index(drop=True)
    return d4m, d3m, info


def galaxy_g20(d4m: pd.DataFrame, d3m: pd.DataFrame) -> dict:
    """Item 8: matched true GALAXY and how many are at G >= 20 (DR4 G the main one; DR3 G and both for reference)."""
    gal = (d4m["truth_class"].to_numpy() == "GALAXY")
    g4, g3 = _num(d4m, "phot_g_mean_mag"), _num(d3m, "phot_g_mean_mag")
    c = lambda m: int((gal & m).sum())  # noqa: E731
    return {"n_matched_galaxy": int(gal.sum()), "dr4_g_ge_20": c(g4 >= 20.0), "dr4_g_20_to_21": c((g4 >= 20.0) & (g4 < 21.0)), "dr4_g_ge_21": c(g4 >= 21.0), "dr4_g_missing": c(~np.isfinite(g4)),
            "dr3_g_ge_20": c(g3 >= 20.0), "both_g_ge_20": c((g4 >= 20.0) & (g3 >= 20.0)), "rule_min_30": "PREREG 3.4: fewer than 30 -> 'cannot be verified'; this item only counts"}


def retention_by_band(d4m: pd.DataFrame, d3m: pd.DataFrame, k: float, shift4, shift3: float = 0.017) -> dict:
    """Item 9: star retention (``choose_c8``: decisive triggers of true stars with G < 21 under the candidate / DR3 triggers of the same stars) per DR4 G band, for candidates 0 and 0+1."""
    truth = d4m["truth_class"].to_numpy()
    nz, star, sh4, gate = F._c8_masks(d4m, truth, shift4)
    lab = F.g_bin_labels(_num(d4m, "phot_g_mean_mag"))
    names = [f"<{hi:g}" if lo is None else f"{lo:g}-{hi:g}" for lo, hi in F.CRF_G_BINS]
    out: dict = {"k": k}
    for cand, scale in (("0: gate", 1.0), ("0+1: gate + k", k)):
        rows, tot_num, tot_den = {}, 0, 0
        for name in names:
            sel = star & (lab == name)
            num = int(F.decisive(d4m[sel], scale, 0.0, sh4[sel], gate[sel]).sum())
            den = int(F.decisive(d3m[sel], 1.0, 0.0, shift3).sum())
            tot_num, tot_den = tot_num + num, tot_den + den
            rows[name] = {"n_true_stars": int(sel.sum()), "dr4_triggers": num, "dr3_triggers": den, "retention": (num / den) if den >= MIN_CELL else None, "note": "" if den >= MIN_CELL else f"n<{MIN_CELL}"}
        out[cand] = {"bands": rows, "total": {"dr4_triggers": tot_num, "dr3_triggers": tot_den, "retention": (tot_num / tot_den) if tot_den else float("nan")}}
    return out


def _d1_pair(a):
    import gaia_assumptions as GA

    d1 = pd.read_csv(a.d1, low_memory=False)
    d3 = pd.read_csv(a.d1_dr3, low_memory=False)
    d4m, d3m, info = d1_matched_both(d1, d3)
    bias = _num(d4m, PLX_BIAS_NULL)
    return d4m, d3m, info, GA.for_release("DR4").parallax_shift(bias), GA.for_release("DR4").crf_error_scale


def cmd_galg20(a) -> dict:
    d4m, d3m, info, _, _ = _d1_pair(a)
    return {"split_info": info, "n_matched_both": int(len(d4m)), **galaxy_g20(d4m, d3m)}


def cmd_retention(a) -> dict:
    d4m, d3m, info, shift4, k = _d1_pair(a)
    return {"split_info": info, "n_matched_both": int(len(d4m)), **retention_by_band(d4m, d3m, k, shift4)}


# ---------------------------------------------------------------------------------------------------------------------------------------------------------------
# ADDENDUM 5i: cstar5i  (DR4 C* 5-sigma threshold candidates T0-T4, qualification on D1 train, report-only R1 / R2 / V2)

CAND_ALL = ("T0", "T1", "T2", "T3", "T4")
TIE_ORDER = ("T3", "T1", "T0", "T4", "T2")  # 5i section 4: candidates within 1 point of the best GALAXY share are taken in this order
CLASSES_5I = ("STAR", "QSO", "GALAXY")
K_SIGMA_5I = 5.0
QUAL_POOLED_PP = 0.01  # (a): pooled share <= DR3 share + 1 point
QUAL_BIN_FACTOR, QUAL_BIN_PP, QUAL_BIN_MIN_N = 2.0, 0.02, 100  # (b): per bin share <= max(2 x DR3, DR3 + 2 points), bins with >= 100 objects only
SELECT_TIE_PP = 0.01
SIGSYS_MIN_STARS = 200
SIGSYS_AB_FACTOR = 2.0
T2_MIN_N = 100
BPRP_BINS = ((None, 0.5), (0.5, 0.8), (0.8, 1.1), (1.1, 1.5), (1.5, 2.0), (2.0, 3.0), (3.0, None))
R1_MIN_N = 100
R1_G_RANGE = (11.0, 18.0)
R1_MIN_DIFF = 0.01
HOST5_BANDS = ((None, float(F.HOST5_EDGES[0])),) + tuple(zip((float(x) for x in F.HOST5_EDGES[:-1]), (float(x) for x in F.HOST5_EDGES[1:]))) + ((float(F.HOST5_EDGES[-1]), None),)
HOST5_INNER = [f"{lo:g}-{hi:g}" for lo, hi in HOST5_BANDS[1:-1]]


def wilson95(k: int, n: int) -> list[float] | None:
    return [float(x) for x in DG.wilson(int(k), int(n), 1.959964)] if n > 0 else None


def sigma_sys(stars: pd.DataFrame, min_stars: int = SIGSYS_MIN_STARS) -> dict:
    """T4's sigma_sys of ADDENDUM 5i section 2 (research-direction session 27.6): the root mean square about 0 of the per-G-bin MEDIANS of C* (bins of the sigma fit, ``DG.scatter_bins``)
    with at least ``min_stars`` isolated clean stars; every used bin has the same weight.  Also each bin's share of the sum of squares.  ``value`` is None when no bin has that many stars."""
    bins = DG.scatter_bins(stars)
    used = (bins["n"] >= min_stars).to_numpy(bool)
    med = bins["cstar_median"].to_numpy(float)
    ss = np.where(used, med**2, 0.0)
    total = float(np.nansum(ss))
    rows = [{"g_lo": float(r.g_lo), "g_hi": float(r.g_hi), "n": int(r.n), "cstar_median": (None if not np.isfinite(r.cstar_median) else float(r.cstar_median)), "used": bool(u),
             "share_of_sum_squares": (float(s / total) if u and total > 0 else None)} for r, u, s in zip(bins.itertuples(), used, ss)]
    n_used = int(used.sum())
    return {"value": (float(np.sqrt(ss[used].mean())) if n_used else None), "n_bins_used": n_used, "min_stars": int(min_stars), "n_stars": int(len(stars)), "bins": rows}


def sigma_sys_check(sa: dict, sb: dict, factor: float = SIGSYS_AB_FACTOR) -> dict:
    """The control of 5i section 2: A and B halves differing by more than ``factor`` (larger / smaller) drop T4; no value on either side drops it too."""
    a, b = sa.get("value"), sb.get("value")
    if a is None or b is None:
        return {"value_a": a, "value_b": b, "ratio": None, "t4_candidate": False, "reason": "no G bin with enough isolated stars in one half: the check cannot be done, T4 is dropped"}
    lo, hi = min(a, b), max(a, b)
    if lo <= 0:
        return {"value_a": a, "value_b": b, "ratio": None, "t4_candidate": False, "reason": "a sigma_sys of 0 in one half: no ratio, T4 is dropped"}
    ratio = hi / lo
    return {"value_a": a, "value_b": b, "ratio": float(ratio), "t4_candidate": bool(ratio <= factor), "reason": f"larger/smaller = {ratio:.3f} " + ("<=" if ratio <= factor else ">") + f" {factor:g}"}


def band_index(g, edges=F.HOST5_EDGES) -> np.ndarray:
    """Index (0 .. len(edges)-2) of the half-magnitude bin of each G, -1 outside [edges[0], edges[-1]) or NaN."""
    g = np.asarray(g, dtype=float)
    idx = np.digitize(g, np.asarray(edges)) - 1
    idx[~np.isfinite(g) | (idx < 0) | (idx >= len(edges) - 1)] = -1
    return idx


def t2_k_table(g4, c4, predict4, g3, c3, scatter3, min_n: int = T2_MIN_N, edges=F.HOST5_EDGES) -> list[dict]:
    """T2 of 5i section 2: per half-magnitude bin k = the (1 - DR3 flag share) quantile of |C*| / sigma_F2(G) of the DR4 sources of the D2-B cones; the DR3 flag share is the 5 sigma_Eq18 share of the DR3
    sources of the same cones in the same bin.  A bin with fewer than ``min_n`` sources in either release takes k of the judged bin whose centre is nearest (a tie goes to the brighter); no judged bin: k is None."""
    g4, c4, g3, c3 = (np.asarray(v, dtype=float) for v in (g4, c4, g3, c3))
    s4 = np.full(len(g4), np.nan)
    ok = np.isfinite(g4)
    s4[ok] = predict4(g4[ok])
    r4 = np.abs(c4) / s4
    v4 = np.isfinite(r4) & (s4 > 0)
    s3 = np.full(len(g3), np.nan)
    ok3 = np.isfinite(g3)
    s3[ok3] = scatter3(g3[ok3])
    f3 = np.abs(c3) > K_SIGMA_5I * s3
    v3 = np.isfinite(c3) & np.isfinite(s3) & (s3 > 0)
    i4, i3 = band_index(g4, edges), band_index(g3, edges)
    rows = []
    for b in range(len(edges) - 1):
        m4, m3 = v4 & (i4 == b), v3 & (i3 == b)
        n4, n3 = int(m4.sum()), int(m3.sum())
        share3 = float(f3[m3].mean()) if n3 else None
        judged = n4 >= min_n and n3 >= min_n
        k = float(np.quantile(r4[m4], 1.0 - share3)) if judged else None
        rows.append({"g_lo": float(edges[b]), "g_hi": float(edges[b + 1]), "n_dr4": n4, "n_dr3": n3, "dr3_share": share3, "judged": bool(judged), "k_own": k, "k": k, "k_from_bin": (float(edges[b]) if judged else None)})
    centres = np.array([(r["g_lo"] + r["g_hi"]) / 2 for r in rows])
    judged_idx = [i for i, r in enumerate(rows) if r["judged"]]
    for i, r in enumerate(rows):
        if r["judged"] or not judged_idx:
            continue
        j = min(judged_idx, key=lambda q: (abs(centres[q] - centres[i]), centres[q]))
        r["k"], r["k_from_bin"] = rows[j]["k_own"], rows[j]["g_lo"]
    return rows


def k_of_g(table: list[dict], g) -> np.ndarray:
    """k(G) of ``t2_k_table`` for each G (a G outside the bins takes the nearest bin's k; NaN stays NaN)."""
    g = np.asarray(g, dtype=float)
    lo = np.array([r["g_lo"] for r in table])
    k = np.array([np.nan if r["k"] is None else r["k"] for r in table])
    idx = np.clip(np.digitize(g, lo) - 1, 0, len(table) - 1)
    out = k[idx]
    out[~np.isfinite(g)] = np.nan
    return out


def candidate_flags(g, c, sig_f2, sig_eq18, sig_sys: float | None, k_g=None) -> dict[str, np.ndarray]:
    """The five flags of 5i section 2 for DR4 C* ``c`` at DR4 G ``g``; no median is subtracted.  A source without G, C* or a positive sigma is never flagged.  T2 / T4 are None-free: ``k_g`` / ``sig_sys`` None
    gives an all-False array for that candidate (the caller states that it was not run)."""
    g, c, f2, e18 = (np.asarray(v, dtype=float) for v in (g, c, sig_f2, sig_eq18))
    ok = np.isfinite(g) & np.isfinite(c) & np.isfinite(f2) & np.isfinite(e18) & (f2 > 0) & (e18 > 0)
    a = np.abs(c)
    with np.errstate(invalid="ignore", divide="ignore"):
        out = {"T0": ok & (a / f2 > K_SIGMA_5I), "T1": ok & (a > K_SIGMA_5I * e18), "T3": ok & (a > K_SIGMA_5I * np.maximum(f2, e18))}
        out["T4"] = (ok & (a > K_SIGMA_5I * np.sqrt(f2**2 + float(sig_sys) ** 2))) if sig_sys is not None else np.zeros(len(g), dtype=bool)
        out["T2"] = (ok & np.isfinite(k_g) & (a / f2 > k_g)) if k_g is not None else np.zeros(len(g), dtype=bool)
    return out


def dr3_flag(g3, c3, scatter3) -> np.ndarray:
    """The DR3 flag of 5i section 3: |C*_DR3| > 5 sigma_Eq18(G_DR3); no flag without G or C*."""
    g3, c3 = np.asarray(g3, dtype=float), np.asarray(c3, dtype=float)
    s = np.full(len(g3), np.nan)
    ok = np.isfinite(g3)
    s[ok] = scatter3(g3[ok])
    with np.errstate(invalid="ignore"):
        return np.isfinite(c3) & np.isfinite(s) & (s > 0) & (np.abs(c3) > K_SIGMA_5I * s)


def share_table(flags: dict[str, np.ndarray], f3: np.ndarray, sel: np.ndarray, g4) -> dict:
    """One class under one denominator: the pooled counts and the counts per half-magnitude DR4 G bin (the DR3 flag of the same objects beside every candidate)."""
    sel = np.asarray(sel, dtype=bool)
    idx = band_index(g4)
    out: dict = {"n": int(sel.sum()), "dr3": {"k": int((f3 & sel).sum())}, "candidates": {c: {"k": int((flags[c] & sel).sum())} for c in flags}}
    out["dr3"]["share"] = out["dr3"]["k"] / out["n"] if out["n"] else None
    for c in flags:
        out["candidates"][c]["share"] = out["candidates"][c]["k"] / out["n"] if out["n"] else None
        out["candidates"][c]["wilson95"] = wilson95(out["candidates"][c]["k"], out["n"])
    bins = []
    for b in range(len(F.HOST5_EDGES) - 1):
        m = sel & (idx == b)
        bins.append({"g_lo": float(F.HOST5_EDGES[b]), "g_hi": float(F.HOST5_EDGES[b + 1]), "n": int(m.sum()), "dr3_k": int((f3 & m).sum()), **{f"{c}_k": int((flags[c] & m).sum()) for c in flags}})
    out["by_bin"] = bins
    out["n_outside_bins"] = int((sel & (idx < 0)).sum())
    return out


def qualify(tab: dict, cand: str) -> dict:
    """5i section 3 for one class and one denominator: (a) pooled DR4 share <= DR3 share + 1 point, (b) every bin with >= 100 objects: DR4 share <= max(2 x DR3, DR3 + 2 points).
    A class under 100 objects is not verifiable (no qualification).  Reading chosen before any value (README 'reading choices'): a class with NO bin of >= 100 objects cannot satisfy (b) either, so it fails
    ('uncertain = not passed', like the class rule); the number of judged bins is in the output."""
    n = tab["n"]
    if n < QUAL_BIN_MIN_N:
        return {"qualifies": False, "reason": f"{n} objects (< {QUAL_BIN_MIN_N}): not verifiable", "pooled_ok": None, "bins_ok": None, "judged_bins": 0}
    s3, s4 = tab["dr3"]["share"], tab["candidates"][cand]["share"]
    pooled_ok = bool(s4 <= s3 + QUAL_POOLED_PP + 1e-12)
    bad, judged = [], 0
    for b in tab["by_bin"]:
        if b["n"] < QUAL_BIN_MIN_N:
            continue
        judged += 1
        p3, p4 = b["dr3_k"] / b["n"], b[f"{cand}_k"] / b["n"]
        if p4 > max(QUAL_BIN_FACTOR * p3, p3 + QUAL_BIN_PP) + 1e-12:
            bad.append({"g_lo": b["g_lo"], "g_hi": b["g_hi"], "n": b["n"], "dr3_share": p3, "dr4_share": p4})
    bins_ok = bool(judged > 0 and not bad)
    why = []
    if not pooled_ok:
        why.append(f"pooled {s4:.4f} > DR3 {s3:.4f} + {QUAL_POOLED_PP:g}")
    if judged == 0:
        why.append("no bin with >= 100 objects")
    if bad:
        why.append(f"{len(bad)} bin(s) above the limit")
    return {"qualifies": bool(pooled_ok and bins_ok), "reason": "; ".join(why), "pooled_ok": pooled_ok, "bins_ok": bins_ok, "judged_bins": judged, "bins_failing": bad}


def select_candidate(results: dict, candidates: tuple[str, ...]) -> dict:
    """5i section 4 over ``results[class][denominator]`` tables: a candidate qualifies when STAR and QSO pass under BOTH denominators ('A' = every matched object, 'B' = a C* in both releases);
    the best is the qualified candidate with the largest GALAXY share under denominator A; candidates within 1 point of that best are taken in ``TIE_ORDER``; none qualified: DR4 C* stays off."""
    qual = {}
    for c in candidates:
        per = {(cls, d): qualify(results[cls][d], c) for cls in ("STAR", "QSO") for d in ("A", "B")}
        qual[c] = {"qualifies": all(v["qualifies"] for v in per.values()), "detail": {f"{cls}_{d}": v for (cls, d), v in per.items()}}
    ok = [c for c in candidates if qual[c]["qualifies"]]
    gal = {c: results["GALAXY"]["A"]["candidates"][c]["share"] for c in candidates}
    if not ok:
        return {"selected": None, "qualified": [], "galaxy_share_denominator_A": gal, "qualification": qual, "reason": "no candidate qualifies: DR4 C* stays off"}
    best = max(gal[c] for c in ok)
    near = [c for c in ok if best - gal[c] < SELECT_TIE_PP - 1e-12]
    pick = min(near, key=TIE_ORDER.index)
    return {"selected": pick, "qualified": ok, "within_1pp_of_best": near, "galaxy_share_denominator_A": gal, "qualification": qual,
            "reason": f"best GALAXY share {best:.4f} among {ok}; within 1 point: {near}; first in {TIE_ORDER}: {pick}"}


def bprp_table(stars: pd.DataFrame, bins=BPRP_BINS, min_n: int = R1_MIN_N, g_range=R1_G_RANGE) -> list[dict]:
    """R1 (5i section 5 vi): per BP-RP bin the number of isolated clean stars and the median C* (all G, and G in ``g_range`` = [lo, hi)); under ``min_n`` stars the cell says 'n<100' and gives no median."""
    lab = band_labels(stars["bp_rp"].to_numpy(float), bins, none_label="no colour")
    g = stars["G"].to_numpy(float)
    c = stars["cstar"].to_numpy(float)
    inr = np.isfinite(g) & (g >= g_range[0]) & (g < g_range[1])
    rows = []
    for name in band_names(bins) + ["no colour"]:
        m = lab == name
        n_all, n_r = int(m.sum()), int((m & inr).sum())
        rows.append({"bprp": name, "all_g": {"n": n_all, "median": (float(np.median(c[m])) if n_all >= min_n else None), "note": "" if n_all >= min_n else f"n<{min_n}"},
                     f"g_{g_range[0]:g}_{g_range[1]:g}": {"n": n_r, "median": (float(np.median(c[m & inr])) if n_r >= min_n else None), "note": "" if n_r >= min_n else f"n<{min_n}"}})
    return rows


def r1_difference(table: list[dict]) -> dict:
    """The reddest minus the bluest bin (each with >= 100 stars, all G) of an R1 table: the quantity of P-5i-5."""
    ok = [r for r in table if r["bprp"] != "no colour" and r["all_g"]["median"] is not None]
    if len(ok) < 2:
        return {"difference": None, "note": "fewer than two bins with enough stars"}
    blue, red = ok[0], ok[-1]  # table order is blue to red
    d = red["all_g"]["median"] - blue["all_g"]["median"]
    return {"bluest": blue["bprp"], "reddest": red["bprp"], "difference": float(d), "abs_gt_0p01": bool(abs(d) > R1_MIN_DIFF)}


def clean_isolated(df: pd.DataFrame, cstar: np.ndarray) -> pd.DataFrame:
    """The sample of ``DG.scatter_sample`` (5 arcsec isolation inside the cone, RUWE not above ``CLEAN_RUWE``, no NSS origin, finite G and C*) with the colour kept; ``cstar`` = the C* of each row.
    Written beside ``DG.scatter_sample`` instead of calling it because it needs the colour and a DR3 C*; a test pins that the (G, C*) rows are the same as those of ``DG.scatter_sample`` for DR4."""
    g, c = _num(df, "phot_g_mean_mag"), np.asarray(cstar, dtype=float)
    ra, dec = _num(df, "ra"), _num(df, "dec")
    ok_pos = np.isfinite(ra) & np.isfinite(dec)
    iso = np.zeros(len(df), dtype=bool)
    iso[ok_pos] = DG._isolated(ra[ok_pos], dec[ok_pos])
    ruwe = _num(df, "ruwe")
    nss = (df["astrometry_origin"].astype("string").fillna("").str.startswith("nss_").to_numpy(bool)) if "astrometry_origin" in df else np.zeros(len(df), dtype=bool)
    keep = iso & np.isfinite(g) & np.isfinite(c) & ~(ruwe > DG.CLEAN_RUWE) & ~nss
    return pd.DataFrame({"G": g[keep], "cstar": c[keep], "bp_rp": _num(df, "bp_rp")[keep]})


def column_check(dr4_all_columns: Path | None, dr3_features: Path | None) -> dict:
    """R2 (5i section 5 vii): are the blending columns in both releases?  DR4 `SELECT *` table: phot_bp_n_obs, phot_bp_n_blended_transits; DR3 stored features: o_BPmag, NBPblend.  Header read only."""
    out: dict = {}
    for tag, path, names in (("dr4_select_star", dr4_all_columns, ("phot_bp_n_obs", "phot_bp_n_blended_transits")), ("dr3_features", dr3_features, ("o_BPmag", "NBPblend"))):
        if path is None:
            out[tag] = {"file": None, "note": "no file given"}
            continue
        cols = set(pd.read_csv(path, nrows=0).columns)
        out[tag] = {"file": str(path), "n_columns": len(cols), **{n: (n in cols) for n in names}}
    both = all(v for t in out.values() for k, v in t.items() if k in ("phot_bp_n_obs", "phot_bp_n_blended_transits", "o_BPmag", "NBPblend"))
    out["result"] = ("columns in both releases: the paired distribution is NOT computed here (the definition gives no formula; it was written when the DR4 column was absent)" if both
                     else "no data (one of the four columns is missing): nothing is counted, no new query")
    return out


def d1_split_rows(d1: pd.DataFrame, which: str) -> tuple[pd.DataFrame, dict]:
    """D1 rows of the frozen ``which`` split ('train' = ``F._d1_train``; 'test' = the same rule on the test split: the objects inside an evaluation cone are left out)."""
    if which == "train":
        return F._d1_train(d1)
    sp = d1["benchmark_id"].map(F._train_lookup())
    out = d1[sp == which]
    n_all = len(out)
    if "truth_in_evaluation" in out:
        out = out[~out["truth_in_evaluation"].astype(str).str.strip().str.lower().isin({"true", "1", "t"})]
    return out, {"n_split": n_all, "n_split_without_evaluation_cones": len(out), "n_d1": len(d1)}


def d1_cstar_frame(d1: pd.DataFrame, dr3: pd.DataFrame, which: str) -> tuple[pd.DataFrame, dict]:
    """The matched objects of one D1 split with both releases' G and C* (5i section 1): one row per object of ``truth_class`` STAR / QSO / GALAXY that is in the DR4 D1 table and the DR3 stored features.
    DR4 C* = ``phot_bp_rp_excess_factor_corr``; DR3 C* = ``cstar_dr3`` of (``E(BP/RP)``, ``bp_rp``)."""
    rows, info = d1_split_rows(d1, which)
    n_dup4 = int(rows["benchmark_id"].duplicated().sum())
    rows = rows.drop_duplicates("benchmark_id")
    d3 = dr3.drop_duplicates("benchmark_id")
    both = rows[["benchmark_id", "truth_class", "phot_g_mean_mag", "phot_bp_rp_excess_factor_corr"] + (["astrometry_origin"] if "astrometry_origin" in rows else [])].merge(
        d3[["benchmark_id", "phot_g_mean_mag", "bp_rp", "phot_bp_rp_excess_factor"]], on="benchmark_id", how="inner", suffixes=("", "_dr3"))
    both = both[both["truth_class"].isin(CLASSES_5I)].reset_index(drop=True)
    frame = pd.DataFrame({"benchmark_id": both["benchmark_id"], "truth_class": both["truth_class"], "g4": _num(both, "phot_g_mean_mag"), "c4": _num(both, "phot_bp_rp_excess_factor_corr"),
                          "g3": _num(both, "phot_g_mean_mag_dr3"), "c3": F.cstar_dr3(both),
                          "origin": orig_group(both["astrometry_origin"] if "astrometry_origin" in both else np.full(len(both), ""))})
    info = {**info, "n_matched_both_3_classes": int(len(frame)), "duplicates_dropped_dr3": int(dr3["benchmark_id"].duplicated().sum()), "duplicates_dropped_dr4": n_dup4}
    return frame, info


def d1_candidate_tables(frame: pd.DataFrame, predict4, scatter3, sig_sys: float | None, k_table: list[dict] | None) -> dict:
    """5i sections 1, 3 and 5 on one D1 frame: per class and denominator ('A' every matched object, 'B' a C* in both releases) the share tables, the by-origin shares (denominator A) and the missing-C* counts."""
    g4, c4, g3, c3 = (frame[k].to_numpy(float) for k in ("g4", "c4", "g3", "c3"))
    sig_f2 = np.full(len(g4), np.nan)
    ok = np.isfinite(g4)
    sig_f2[ok] = predict4(g4[ok])
    sig_e18 = np.full(len(g4), np.nan)
    sig_e18[ok] = scatter3(g4[ok])
    flags = candidate_flags(g4, c4, sig_f2, sig_e18, sig_sys, None if k_table is None else k_of_g(k_table, g4))
    f3 = dr3_flag(g3, c3, scatter3)
    both = np.isfinite(c3) & np.isfinite(c4)
    out: dict = {"flags": flags, "dr3_flag": f3, "tables": {}}
    og_frame = frame["origin"].to_numpy(object)
    for cls in CLASSES_5I:
        m = (frame["truth_class"] == cls).to_numpy(bool)
        t = {"A": share_table(flags, f3, m, g4), "B": share_table(flags, f3, m & both, g4)}
        t["n_missing_cstar"] = {"dr4": int((m & ~np.isfinite(c4)).sum()), "dr3": int((m & ~np.isfinite(c3)).sum()), "either": int((m & ~both).sum()), "n": int(m.sum())}
        t["n_g_dr4_vs_dr3_in_different_bin"] = int((m & (band_index(g4) != band_index(g3))).sum())
        # 5i section 5 (ii): three groups, 'general / environment / other' -- 'other' holds every origin that is neither (nss_*, crowded_field_source, empty), so the groups add up to the class
        og3 = np.where(og_frame == ORD, ORD, np.where(og_frame == ENV, ENV, "other"))
        t["by_origin_denominator_A"] = {grp: {"n": int((m & (og3 == grp)).sum()), "dr3": share_cell(int((f3 & m & (og3 == grp)).sum()), int((m & (og3 == grp)).sum())),
                                              **{c: share_cell(int((flags[c] & m & (og3 == grp)).sum()), int((m & (og3 == grp)).sum())) for c in CAND_ALL}} for grp in (ORD, ENV, "other")}
        out["tables"][cls] = t
    return out


def pooled_share(frame: pd.DataFrame, flags: dict[str, np.ndarray], cands=("T0", "T3", "T4")) -> dict:
    """Denominator A shares of the three classes pooled and per class (V2 sensitivity of 5i section 5 viii)."""
    out = {}
    for tag, m in (("pooled", np.ones(len(frame), dtype=bool)), *[(c, (frame["truth_class"] == c).to_numpy(bool)) for c in CLASSES_5I]):
        n = int(m.sum())
        out[tag] = {"n": n, **{c: (int((flags[c] & m).sum()) / n if n else None) for c in cands}}
    return out


def predictions_5i(tables: dict, selection: dict, ss: dict, check: dict, r1: dict, v1v2: dict) -> dict:
    """Scoring of P-5i-1 .. P-5i-6 (right / wrong only; each is also given with the numbers it used)."""
    out: dict = {}
    q = selection["qualification"]
    out["P-5i-1_T3_qualifies_STAR_QSO"] = q["T3"]["qualifies"] if "T3" in q else None
    out["P-5i-2_T0_does_not_qualify"] = (not q["T0"]["qualifies"]) if "T0" in q else None
    star = tables["STAR"]["A"]["by_bin"]
    def above(c):
        n = sum(b["n"] for b in star if b["g_lo"] >= 20.0 and b["n"])
        k = sum(b[f"{c}_k"] for b in star if b["g_lo"] >= 20.0)
        return (k / n) if n else None
    t1, t3 = above("T1"), above("T3")
    out["P-5i-3_STAR_G_gt_20_T1_share_gt_T3_share"] = {"T1": t1, "T3": t3, "right": (None if t1 is None or t3 is None else bool(t1 > t3))}
    pooled = v1v2["V1"]["pooled"]
    v = ss["A"]["value"]
    out["P-5i-4_sigma_sys_0p003_to_0p010"] = {"value": v, "right": (None if v is None else bool(0.003 <= v <= 0.010))}
    out["P-5i-4_T4_between_T3_and_T0_pooled_share"] = {"T0": pooled["T0"], "T4": pooled["T4"], "T3": pooled["T3"], "right": bool(pooled["T3"] < pooled["T4"] < pooled["T0"]) if check["t4_candidate"] else None,
                                                       "note": "" if check["t4_candidate"] else "T4 dropped by the A/B check"}
    out["P-5i-4_T3_selected"] = {"selected": selection["selected"], "right": selection["selected"] == "T3"}
    diffs = {h: r1[h]["dr4"] for h in ("A", "B")}
    n_ok = sum(1 for h in diffs.values() if h.get("abs_gt_0p01"))
    out["P-5i-5_R1_red_minus_blue_gt_0p01"] = {"A": diffs["A"], "B": diffs["B"], "right": ("both" if n_ok == 2 else "half" if n_ok == 1 else "none")}
    ch = {c: abs(v1v2["V2"]["pooled"][c] - v1v2["V1"]["pooled"][c]) for c in ("T0", "T3")}
    out["P-5i-6_V2_change_smaller_in_T3_than_T0"] = {"abs_change": ch, "right": bool(ch["T3"] < ch["T0"])}
    return out


def _read_d2_dr4(pair: Path, names: list[str]) -> tuple[list[pd.DataFrame], dict]:
    """Like ``DG.read_scatter_sample`` (the DR4 base rows of each cone with the archive-UDF C* merged by source_id) with ``bp_rp`` kept for R1; the rows are the base rows of the cone."""
    frames, used, dropped = [], [], {}
    want = ("source_id", "ra", "dec", "phot_g_mean_mag", "ruwe", "astrometry_origin", "bp_rp")
    for n in names:
        f4, fu = DG._one(pair / n / "dr4", "gaia_dr3_ra*.csv"), DG._one(pair / n / "dr4", "extras_cstar_udf_*.csv")
        miss = [k for k, f in (("dr4", f4), ("cstar_udf", fu)) if f is None]
        if miss:
            dropped[n] = "missing " + "+".join(miss)
            continue
        g = pd.read_csv(f4, low_memory=False, usecols=lambda c: c in want)
        for need in want[3:]:
            if need not in g.columns:
                g[need] = np.nan
        u = pd.read_csv(fu, low_memory=False, usecols=["source_id", "cstar_udf_dr4arg"]).drop_duplicates("source_id")
        frames.append(g.merge(u, on="source_id", how="left"))
        used.append(n)
    return frames, {"used": used, "dropped": dropped}


def cmd_cstar5i(a) -> dict:
    import gaia_assumptions as GA

    sig = json.loads(Path(a.sigma).read_text(encoding="utf-8"))
    if "fit" not in sig:
        raise SystemExit(f"{a.sigma} has no fit: sigma_C*(G) was not fitted there")
    predict1 = F.predict_from_fit(sig["fit"])
    ld = json.loads(Path(a.layerdrop).read_text(encoding="utf-8"))
    v2 = ld["variants"]["|b|=5"]["V2_refit_without_layer"]["fit_params"]
    predict2 = F.predict_from_fit({"shape": "F2", "params": v2})
    ga3 = GA.for_release("DR3")
    scatter3 = lambda x: ga3.cstar_scatter(np.asarray(x, dtype=float))  # noqa: E731
    split = pd.read_csv(a.split)
    labels = F.split_labels(split)
    layer = {n: layer_of_stratum(labels[n][1]) for n in labels}
    regions = F.read_pair_state(a.d2, required=False)
    names_a, names_b = list(sig["cones_A"]["used"]), list(sig["cones_B"]["used"])
    fa, ia = _read_d2_dr4(a.d2, names_a)
    fb, ib = _read_d2_dr4(a.d2, names_b)
    d3a, i3a = F._read_dr3_for_reference(a.d2, ia["used"])
    d3b, i3b = F._read_dr3_for_reference(a.d2, ib["used"])
    bad, unchecked = [], {}
    for rel, used, frames in (("DR4", ia["used"], fa), ("DR4", ib["used"], fb), ("DR3", i3a["used"], d3a), ("DR3", i3b["used"], d3b)):
        b, u = F.base_row_problems(rel, used, frames, regions)
        bad += b
        unchecked.setdefault(rel, []).extend(u)
    F.stop_on_base_mismatch(bad)
    out: dict = {"inputs_note": "ADDENDUM 5i; sigma.json fit (V1) and layerdrop.json |b|=5 V2 refit are read as stored", "sigma_V1": sig["fit"], "sigma_V2_params": v2,
                 "d2_cones": {"A": len(ia["used"]), "B": len(ib["used"]), "dropped": {**ia["dropped"], **ib["dropped"]}, "dr3_dropped": {**i3a["dropped"], **i3b["dropped"]}, "base_rows_unchecked": unchecked}}
    # ---- sigma_sys (T4), A and B halves, and A without the |b| = 5 layer for V2
    stars_a = {n: DG.scatter_sample([f]) for n, f in zip(ia["used"], fa)}
    stars_b = {n: DG.scatter_sample([f]) for n, f in zip(ib["used"], fb)}
    cat = lambda d, keep=lambda n: True: pd.concat([v for n, v in d.items() if keep(n)], ignore_index=True)  # noqa: E731
    ss = {"A": sigma_sys(cat(stars_a)), "B": sigma_sys(cat(stars_b))}
    check = sigma_sys_check(ss["A"], ss["B"])
    ss_v2 = sigma_sys(cat(stars_a, lambda n: layer.get(n) != "|b|=5"))
    out["sigma_sys"] = {"A": ss["A"], "B": ss["B"], "check": check, "A_without_b5_for_V2": ss_v2}
    # ---- T2: k(G) from the D2-B cones (all base rows)
    df4b, df3b = pd.concat(fb, ignore_index=True), pd.concat(d3b, ignore_index=True)
    k_table = t2_k_table(_num(df4b, "phot_g_mean_mag"), _num(df4b, "cstar_udf_dr4arg"), predict1, _num(df3b, "phot_g_mean_mag"), F.cstar_dr3(df3b), scatter3)
    t2_ok = any(r["k"] is not None for r in k_table)
    out["t2_k_table"] = k_table
    cands = tuple(c for c in CAND_ALL if (c != "T4" or check["t4_candidate"]) and (c != "T2" or t2_ok))
    out["candidates_run"] = {"in_selection": list(cands), "dropped": [c for c in CAND_ALL if c not in cands]}
    # ---- D1 train (selection) and D1 test (report only)
    d1 = pd.read_csv(a.d1, low_memory=False)
    dr3 = pd.read_csv(a.d1_dr3, low_memory=False, usecols=["benchmark_id", "bp_rp", "E(BP/RP)", "phot_g_mean_mag"]).rename(columns={"E(BP/RP)": "phot_bp_rp_excess_factor"})
    sig_sys_v = ss["A"]["value"]
    res: dict = {}
    for which in ("train", "test"):
        frame, info = d1_cstar_frame(d1, dr3, which)
        t = d1_candidate_tables(frame, predict1, scatter3, sig_sys_v, k_table if t2_ok else None)
        flags = t.pop("flags")
        t.pop("dr3_flag")
        res[which] = {"info": info, "tables": t["tables"]}
        if which == "train":
            train_frame, train_flags = frame, flags
    tt = {cls: {"A": res["train"]["tables"][cls]["A"], "B": res["train"]["tables"][cls]["B"]} for cls in CLASSES_5I}
    selection = select_candidate(tt, cands)
    out["d1_train"], out["d1_test_report_only"], out["selection"] = res["train"], res["test"], selection
    # ---- V2 sensitivity (T0, T3, T4)
    g4 = train_frame["g4"].to_numpy(float)
    f2b = np.full(len(g4), np.nan)
    e18 = np.full(len(g4), np.nan)
    ok = np.isfinite(g4)
    f2b[ok], e18[ok] = predict2(g4[ok]), scatter3(g4[ok])
    flags2 = candidate_flags(g4, train_frame["c4"].to_numpy(float), f2b, e18, ss_v2["value"], None)
    v1v2 = {"V1": pooled_share(train_frame, train_flags), "V2": pooled_share(train_frame, flags2),
            "note": "T4 under V2 uses sigma_sys of A without the |b| = 5 cones; T1 does not read sigma_F2 and is unchanged"}
    v1v2["change"] = {k: {c: (None if v1v2["V2"][k][c] is None else v1v2["V2"][k][c] - v1v2["V1"][k][c]) for c in ("T0", "T3", "T4")} for k in v1v2["V1"]}
    out["v2_sensitivity"] = v1v2
    # ---- R1: median C* per BP-RP bin of the isolated clean stars, D2 A and B, DR4 (UDF) and DR3 (Riello Eq. 6)
    r1: dict = {}
    for half, f4s, f3s in (("A", fa, d3a), ("B", fb, d3b)):
        s4 = pd.concat([clean_isolated(f, _num(f, "cstar_udf_dr4arg")) for f in f4s], ignore_index=True)
        s3 = pd.concat([clean_isolated(f, F.cstar_dr3(f)) for f in f3s], ignore_index=True)
        t4, t3 = bprp_table(s4), bprp_table(s3)
        r1[half] = {"dr4": {**r1_difference(t4), "table": t4}, "dr3": {**r1_difference(t3), "table": t3}, "n_stars_dr4": int(len(s4)), "n_stars_dr3": int(len(s3))}
    out["r1"] = r1
    out["r2_column_check"] = column_check(a.d1_all_columns, a.d1_dr3)
    out["predictions"] = predictions_5i(tt, selection, ss, check, r1, v1v2)
    return out


# ---------------------------------------------------------------------------------------------------------------------------------------------------------------
# ADDENDUM 5g supplement 2 (2026-12-07): ext_plx, unrel, denscomp, plxtail, ruwefate

EXT_PLX_MAS = 0.3  # gaia_assumptions.ext_max_parallax_error_mas
ORIGIN_GROUPS = (ORD, ENV, "nss", "crowded_field_source", "other")
NEW_CROSSERS = ("sb_m82", "sfr_onc", "sfr_m8", "sb_ngc253", "smc_wing")  # the five regions that newly cross the density threshold (README 10, density)
CONTROL_REGIONS = ("lmc_bar", "smc_bar")  # fixed before any composition value; ``control_regions`` re-derives them from density_regions.csv and the command stops when they differ
DENSITY_THRESHOLD = 1.0e5
MATCH_PM_KEYS = ("parent", "secondary", "matched")  # a D4 column whose name has one of these is searched (supplement 2 item 2 (b))


def control_regions(dens: pd.DataFrame, n: int = 2) -> list[str]:
    """Supplement 2 item 3: the ``n`` regions with the largest DR3 density among those at or above the threshold that are not globular clusters (``is_gc`` False)."""
    d = dens[(pd.to_numeric(dens["rho3"], errors="coerce") >= DENSITY_THRESHOLD) & ~dens["is_gc"].astype(str).str.lower().isin({"true", "1"})]
    return list(d.sort_values(["rho3", "name"], ascending=[False, True])["name"].astype(str).head(n))


def exceed_cells(p3, p4, label, names) -> dict:
    """Item 1: per label (G band of the DR4 G, or 'all') the number of objects with a finite parallax_error in each release, those above 0.3 mas, and the pair table (the same objects in both releases)."""
    p3, p4, label = np.asarray(p3, dtype=float), np.asarray(p4, dtype=float), np.asarray(label, dtype=object)
    out = {}
    for name in list(names) + ["all"]:
        m = np.ones(len(p3), dtype=bool) if name == "all" else (label == name)
        f3, f4 = m & np.isfinite(p3), m & np.isfinite(p4)
        e3, e4 = f3 & (p3 > EXT_PLX_MAS), f4 & (p4 > EXT_PLX_MAS)
        both = f3 & f4
        out[name] = {"n_objects": int(m.sum()), "dr3": share_cell(int(e3.sum()), int(f3.sum())), "dr4": share_cell(int(e4.sum()), int(f4.sum())),
                     "pairs_both_finite": {"n": int(both.sum()), "both_above": int((both & (p3 > EXT_PLX_MAS) & (p4 > EXT_PLX_MAS)).sum()), "dr3_only": int((both & (p3 > EXT_PLX_MAS) & ~(p4 > EXT_PLX_MAS)).sum()),
                                              "dr4_only": int((both & ~(p3 > EXT_PLX_MAS) & (p4 > EXT_PLX_MAS)).sum()), "neither": int((both & ~(p3 > EXT_PLX_MAS) & ~(p4 > EXT_PLX_MAS)).sum())}}
    return out


def cmd_extplx(a) -> dict:
    d1 = pd.read_csv(a.d1, low_memory=False)
    tr, info = F._d1_train(d1)
    q = tr[tr["truth_class"] == "QSO"].drop_duplicates("benchmark_id")
    dr3 = pd.read_csv(a.d1_dr3, low_memory=False, usecols=["benchmark_id", "parallax_error"]).drop_duplicates("benchmark_id").rename(columns={"parallax_error": "parallax_error_dr3"})
    m = q.merge(dr3, on="benchmark_id", how="inner")
    g = F.g_bin_labels(_num(m, "phot_g_mean_mag"))
    names = [f"<{hi:g}" if lo is None else f"{lo:g}-{hi:g}" for lo, hi in F.CRF_G_BINS]
    p3, p4 = _num(m, "parallax_error_dr3"), _num(m, "parallax_error")
    grp = orig_group(m["astrometry_origin"] if "astrometry_origin" in m else np.full(len(m), ""))
    return {"split_info": info, "n_train_qso": int(len(q)), "n_matched_both": int(len(m)), "threshold_mas": EXT_PLX_MAS, "by_dr4_g_bin": exceed_cells(p3, p4, g, names),
            "by_dr4_origin_group": exceed_cells(p3, p4, grp, list(ORIGIN_GROUPS))}


def flag_state(s: pd.Series) -> np.ndarray:
    """'true' / 'false' / 'null' of a boolean-like column (bool, 'True'/'False' text, 1/0; anything else, including NaN, is 'null')."""
    t = s.astype("string").str.strip().str.lower()
    out = np.full(len(t), "null", dtype=object)
    out[t.isin(["true", "1", "t"]).to_numpy(bool)] = "true"
    out[t.isin(["false", "0", "f"]).to_numpy(bool)] = "false"
    return out


def unrel_table(df: pd.DataFrame) -> dict:
    """Item 2: ``unreliable_astrometry`` true / false / null by ``astrometry_origin`` group x G band (the 6 FILL bands and 'G none'); a cell under 30 rows keeps its counts, no share.  Reading R8: true and null close the gate."""
    if "unreliable_astrometry" not in df:
        return {"note": "no unreliable_astrometry column in this table"}
    st = flag_state(df["unreliable_astrometry"])
    grp = orig_group(df["astrometry_origin"] if "astrometry_origin" in df else np.full(len(df), ""))
    lab = band_labels(_num(df, "phot_g_mean_mag"), FILL_G_BINS)
    bands = band_names(FILL_G_BINS) + ["G none"]

    def cell(m) -> dict:
        n = int(m.sum())
        k = {s: int((m & (st == s)).sum()) for s in ("true", "false", "null")}
        return {"n": n, **k, **({f"share_{s}": k[s] / n for s in k} if n >= MIN_CELL else {"note": f"n<{MIN_CELL}"})}

    return {"all": cell(np.ones(len(df), dtype=bool)), "by_origin": {g: {"all_g": cell(grp == g), **{b: cell((grp == g) & (lab == b)) for b in bands}} for g in ORIGIN_GROUPS}}


def env_quasar_report(d4: pd.DataFrame) -> dict:
    """Item 2 (a)-(c) on the final D4 table: the environment-origin quasars' flag counts, the optional split by a parent / secondary column, and the offline-class check."""
    grp = orig_group(d4["astrometry_origin"])
    env = d4[grp == ENV]
    st = flag_state(env["unreliable_astrometry"]) if "unreliable_astrometry" in env else np.full(len(env), "null", dtype=object)
    out: dict = {"n_env_quasars": int(len(env)), "flag": {s: int((st == s).sum()) for s in ("true", "false", "null")}, "share_closing_gate": (float((st != "false").mean()) if len(env) else None)}
    cols = [c for c in d4.columns if any(k in c.lower() for k in MATCH_PM_KEYS)]
    out["parent_like_columns"] = cols
    if not cols:
        out["pm_width_by_parent_column"] = "no column"
    else:
        out["pm_width_by_parent_column"] = {}
        for c in cols:
            vals = env[c].astype("string").fillna("(null)")
            if vals.nunique() > 5:
                out["pm_width_by_parent_column"][c] = f"{vals.nunique()} distinct values: not split"
                continue
            res = {}
            for v in sorted(vals.unique()):
                sub = env[(vals == v).to_numpy(bool)]
                w = residual_widths(sub) if len(sub) >= MIN_CELL else {"n": int(len(sub)), "note": f"n<{MIN_CELL}"}
                res[v] = {k: w[k] for k in w if k in ("n", "w_pmra", "w_pmdec", "note")}
            out["pm_width_by_parent_column"][c] = res
    out["final_class_offline"] = {"feasible": False, "reason": "the D4 table holds Gaia columns only (no truth class, no other-wavelength evidence), so s5.run has no evidence to classify: not computable offline",
                                  "d4_columns": list(d4.columns)}
    return out


def _dr4_cone_frame_list(pair: Path, names, wanted) -> tuple[list[str], list[pd.DataFrame], dict]:
    """The DR4 base file of each named cone / region (the columns in ``wanted`` only), each checked against its state record; (used names, frames, info)."""
    frames, used, dropped = [], [], {}
    for n in names:
        f = _read_dr4_columns(pair, str(n), wanted)
        if f is None:
            dropped[str(n)] = "missing dr4 file"
            continue
        frames.append(f)
        used.append(str(n))
    regions = F.read_pair_state(pair, required=False)
    bad, unchecked = F.base_row_problems("DR4", used, frames, regions)
    F.stop_on_base_mismatch(bad)
    return used, frames, {"n_cones": len(used), "dropped": dropped, "base_rows_unchecked": unchecked}


def _dr4_cone_frames(pair: Path, names, wanted) -> tuple[pd.DataFrame, dict]:
    used, frames, info = _dr4_cone_frame_list(pair, names, wanted)
    return (pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=sorted(wanted))), info


def cmd_unrel(a) -> dict:
    wanted = {"unreliable_astrometry", "astrometry_origin", "phot_g_mean_mag"}
    out: dict = {"reading": "R8: true and null close the gate; false opens it"}
    d1 = pd.read_csv(a.d1, low_memory=False)
    tr, info = F._d1_train(d1)
    out["d1"] = {"n_rows": int(len(d1)), "all_rows": unrel_table(d1), "train_split_info": info,
                 "train_by_truth_class": {c: unrel_table(tr[tr["truth_class"] == c]) for c in CLASSES_5I}}
    d2, i2 = _dr4_cone_frames(a.d2, list(pd.read_csv(a.split)["name"]), wanted)
    d3, i3 = _dr4_cone_frames(a.d3, list(pd.read_csv(a.regions)["name"]), wanted)
    out["d2"] = {**i2, "n_rows": int(len(d2)), **unrel_table(d2)}
    out["d3"] = {**i3, "n_rows": int(len(d3)), **unrel_table(d3)}
    d4, d4_input = F.read_final_d4(a.d4_tarball)
    out["d4"] = {"d4_input": d4_input, "n_rows": int(len(d4)), **unrel_table(d4), "environment_quasars": env_quasar_report(d4)}
    env = out["d4"]["environment_quasars"]
    out["predictions"] = {"P-s2-1_env_quasars_true_share_lt_50pct": {"n": env["n_env_quasars"], "flag": env["flag"], "right": (None if not env["n_env_quasars"] else bool(env["flag"]["true"] / env["n_env_quasars"] < 0.5))}}
    return out


# The solution-type column is ``astrometric_params_solved`` in Gaia DR3 and ``astrometric_params`` in the DR4 documentation (live_columns_2026-12-03.json, type short; the D1 DR4 ``SELECT *`` table has it,
# the D3 / D2 cone tables do not).  The values are read as DR3 codes (3 = 2 parameters, 31 = 5, 95 = 6; ADDENDUM 5l: the DR4 value table was not opened).  DR3 name first: a table never carries both.
PARAMS_COLUMNS = ("astrometric_params_solved", "astrometric_params")


def solved_params_column(df: pd.DataFrame):
    """The solution-type column of a table under either release's name, or None when it has neither (a missing column is not a missing value)."""
    for c in PARAMS_COLUMNS:
        if c in df:
            return df[c]
    return None


def composition(df: pd.DataFrame) -> dict:
    """Item 3 for one region: the DR4 base rows by origin group (and the raw astrometry_origin values), the solution type (``astrometric_params_solved`` or DR4 ``astrometric_params``; 'no column' when
    neither exists; the output key keeps the DR3 name so stored results read the same), G band and ``bp_rp`` missing / zero / present."""
    n = len(df)
    grp = orig_group(df["astrometry_origin"] if "astrometry_origin" in df else np.full(n, ""))
    raw = df["astrometry_origin"].astype("string").fillna("(none)") if "astrometry_origin" in df else pd.Series(["(none)"] * n, dtype="string")
    lab = band_labels(_num(df, "phot_g_mean_mag"), FILL_G_BINS)
    bp = _num(df, "bp_rp")
    out: dict = {"n_rows": int(n),
                 "origin_group": {g: share_cell(int((grp == g).sum()), n) for g in ORIGIN_GROUPS},
                 "astrometry_origin_raw": {k: int(v) for k, v in raw.value_counts().items()},
                 "g_band": {b: share_cell(int((lab == b).sum()), n) for b in band_names(FILL_G_BINS) + ["G none"]},
                 "bp_rp": {"missing": share_cell(int((~np.isfinite(bp)).sum()), n), "exactly_zero": share_cell(int((bp == 0.0).sum()), n), "other": share_cell(int((np.isfinite(bp) & (bp != 0.0)).sum()), n)}}
    col = solved_params_column(df)
    out["astrometric_params_solved"] = ({str(k): share_cell(int(v), n) for k, v in col.value_counts(dropna=False).items()} if col is not None else "no column")
    return out


def cmd_denscomp(a) -> dict:
    dens = pd.read_csv(a.density_regions)
    derived = control_regions(dens)
    if tuple(derived) != CONTROL_REGIONS:
        raise SystemExit(f"supplement 2 item 3 fixed the control regions {CONTROL_REGIONS} before any composition was seen; the density table now gives {derived}: stop, nothing is read")
    stored = dict(zip(dens["name"].astype(str), pd.to_numeric(dens["gaia_dr3_rows_stored_2026_10_24"], errors="coerce")))
    out: dict = {"controls_rule": "rho3 >= 1e5, is_gc False, largest rho3 (density values were seen before the names were fixed: post hoc)", "regions": {}}
    wanted = {"astrometry_origin", "phot_g_mean_mag", "bp_rp", *PARAMS_COLUMNS}
    for kind, names in (("new_crossing", NEW_CROSSERS), ("control_dr3_also_above", CONTROL_REGIONS)):
        for n in names:
            df, info = _dr4_cone_frames(a.d3, [n], wanted)
            row = dens[dens["name"] == n].iloc[0]
            out["regions"][n] = {"kind": kind, "rho3": float(row["rho3"]), "rho4": float(row["rho4"]), "dr3_rows_stored": (None if not np.isfinite(stored.get(n, np.nan)) else int(stored[n])), **info, **composition(df)}
    return out


def tail_rows(q: pd.DataFrame, truth: pd.DataFrame | None) -> dict:
    """Item 4: D1 train truth quasars with DR4 G in [17, 18): the rows with (corrected parallax) / parallax_error > 3 listed, the origin and flag distribution of those and of all quasars of the band."""
    g = _num(q, "phot_g_mean_mag")
    band = np.isfinite(g) & (g >= 17.0) & (g < 18.0)
    p, e = corrected_parallax(q)
    with np.errstate(invalid="ignore", divide="ignore"):
        ratio = p / e
    hi = band & np.isfinite(ratio) & (ratio > 3.0)
    sub = q[hi].copy()
    sub["corrected_parallax"], sub["ratio"] = p[hi], ratio[hi]
    if truth is not None and "subclass" in truth:
        sub = sub.merge(truth[["benchmark_id", "subclass"]].drop_duplicates("benchmark_id"), on="benchmark_id", how="left")
    cols = [c for c in ("benchmark_id", "phot_g_mean_mag", "parallax_error", "corrected_parallax", "ratio", "astrometry_origin", "unreliable_astrometry", "ruwe", PLX_BIAS_NULL, "subclass") if c in sub.columns]
    st_all, st_hi = flag_state(q["unreliable_astrometry"][band]) if "unreliable_astrometry" in q else None, flag_state(q["unreliable_astrometry"][hi]) if "unreliable_astrometry" in q else None
    og_all, og_hi = orig_group(q["astrometry_origin"][band]) if "astrometry_origin" in q else None, orig_group(q["astrometry_origin"][hi]) if "astrometry_origin" in q else None

    def dist(v):
        return None if v is None else {str(k): int(c) for k, c in pd.Series(v).value_counts().items()}

    return {"n_qso_g17_18": int(band.sum()), "n_ratio_gt_3": int(hi.sum()), "n_abs_ratio_gt_3": int((band & np.isfinite(ratio) & (np.abs(ratio) > 3.0)).sum()),
            "rows": sub[cols].sort_values("ratio", ascending=False).to_dict(orient="records"),
            "origin_group": {"ratio_gt_3": dist(og_hi), "all_g17_18": dist(og_all)}, "unreliable_astrometry": {"ratio_gt_3": dist(st_hi), "all_g17_18": dist(st_all)}}


def cmd_plxtail(a) -> dict:
    d1 = pd.read_csv(a.d1, low_memory=False)
    tr, info = F._d1_train(d1)
    q = tr[tr["truth_class"] == "QSO"].copy()
    truth = pd.read_csv(a.truth, low_memory=False, usecols=["benchmark_id", "subclass"])
    return {"split_info": info, **tail_rows(q, truth)}


def ruwefate_rows(d3: pd.DataFrame, d4: pd.DataFrame, radius: float) -> pd.DataFrame:
    """Item 5 for one cone: the DR3 sources with G <= 18 and a finite RUWE, each with its DR3 flag (RUWE > 1.4), its nearest DR4 source within ``radius`` (no proper-motion correction) and the DR4 state
    (first that applies): 'no_match', 'NSS_BINARY' (origin starts with nss_), 'ASTROMETRIC_BINARY' (finite DR4 RUWE above 1.158488), else 'none' ('none_ruwe_missing' when that DR4 RUWE is missing)."""
    g3, r3 = _num(d3, "phot_g_mean_mag"), _num(d3, "ruwe")
    keep = np.isfinite(g3) & (g3 <= 18.0) & np.isfinite(r3)
    s3 = d3[keep]
    j = match_nearest(_num(s3, "ra"), _num(s3, "dec"), _num(d4, "ra"), _num(d4, "dec"), radius)
    hit = j >= 0
    jj = np.clip(j, 0, max(len(d4) - 1, 0))
    grp4 = orig_group(d4["astrometry_origin"] if "astrometry_origin" in d4 else np.full(len(d4), ""))
    ruwe4 = _num(d4, "ruwe")
    pm = np.hypot(_num(d4, "pmra"), _num(d4, "pmdec")) * PM_YEARS / 1000.0
    origin = np.where(hit, grp4[jj] if len(d4) else "", "no_match").astype(object)
    r4 = np.where(hit, ruwe4[jj] if len(d4) else np.nan, np.nan)
    state = np.full(len(s3), "none", dtype=object)
    state[~hit] = "no_match"
    state[hit & (origin == "nss")] = "NSS_BINARY"
    state[hit & (origin != "nss") & np.isfinite(r4) & (r4 > F.RUWE_B)] = "ASTROMETRIC_BINARY"
    state[hit & (state == "none") & ~np.isfinite(r4)] = "none_ruwe_missing"
    claimed = pd.Series(j[hit]).value_counts()
    dup = np.zeros(len(s3), dtype=bool)
    dup[hit] = pd.Series(j[hit]).map(claimed).to_numpy() > 1
    pmk = np.where(hit, pm[jj] if len(d4) else np.nan, np.nan)
    return pd.DataFrame({"flag3": r3[keep] > RUWE_DR3, "origin4": origin, "state": state, "claimed_twice": dup, "pm_offset_gt_0p25": np.isfinite(pmk) & (pmk > PM_OFFSET_ARCSEC), "pm_known": np.isfinite(pmk),
                         "ruwe4": r4})  # ruwe4 (5k): the matched DR4 source's RUWE, NaN without a match; no summary of ruwefate reads it


TAGGED = ("NSS_BINARY", "ASTROMETRIC_BINARY")
STATES = ("NSS_BINARY", "ASTROMETRIC_BINARY", "none", "none_ruwe_missing", "no_match")


def ruwefate_summary(rows: pd.DataFrame) -> dict:
    """Item 5 (a)-(d) for one group of cones."""
    f = rows[rows["flag3"]]
    nf = rows[~rows["flag3"]]

    def shares(r, col, names):
        return {k: share_cell(int((r[col] == k).sum()), len(r)) for k in names}

    tag = lambda r: r["state"].isin(TAGGED)  # noqa: E731
    matched = rows["state"] != "no_match"
    return {"n_dr3_g_le_18": int(len(rows)), "n_flagged_dr3": int(len(f)), "n_claimed_twice": int(rows["claimed_twice"].sum()),
            "pm_bearing_matches": int((matched & rows["pm_known"]).sum()), "pm_offset_gt_0p25": int(rows["pm_offset_gt_0p25"].sum()),
            "a_flagged_by_dr4_origin": shares(f, "origin4", ("all_source_astrometry", ENV, "nss", "crowded_field_source", "other", "no_match")),
            "b_flagged_by_dr4_state": shares(f, "state", STATES), "b_recovery_any_tag": share_cell(int(tag(f).sum()), len(f)),
            "c_unflagged_by_dr4_state": shares(nf, "state", STATES), "c_unflagged_new_tag": share_cell(int(tag(nf).sum()), len(nf)),
            "d_overall": {"dr3_flag_share_all": share_cell(len(f), len(rows)), "dr4_tag_share_all": share_cell(int(tag(rows).sum()), len(rows)),
                          "dr3_flag_share_matched": share_cell(int((matched & rows["flag3"]).sum()), int(matched.sum())), "dr4_tag_share_matched": share_cell(int(tag(rows).sum()), int(matched.sum()))}}


def predict_s2_2(rec: dict) -> dict:
    """P-s2-2: 30 % to 60 % (both ends inclusive) of the DR3-flagged sources get no DR4 tag.  Whole-number arithmetic (3 n <= 10 (n - k) <= 6 n) so that 30.0 % and 60.0 % are not decided by a float rounding."""
    k, n = int(rec["k"]), int(rec["n"])
    return {"recovery": rec, "right": (None if not n or rec.get("share") is None else bool(3 * n <= 10 * (n - k) <= 6 * n))}


def _fate_cones(a):
    """The D2 cones that have both release files with their split and |b| layer labels, the names that were left out and why, and the unchecked-base-row notes (shared by ruwefate and newtag).
    Stops when no cone has both files or a base file disagrees with the state records."""
    split = pd.read_csv(a.split)
    labels = F.split_labels(split)
    cones = []
    dropped = {}
    for n in split["name"]:
        c = F.read_pair_cone(a.d2, n)
        if c is None:
            dropped[str(n)] = "missing dr3 or dr4 file"
            continue
        cones.append((str(n), labels[str(n)][0], layer_of_stratum(labels[str(n)][1]), c[0], c[1]))
    if not cones:
        raise SystemExit(f"no cone has both files: {dropped}")
    regions = F.read_pair_state(a.d2, required=False)
    b3, u3 = F.base_row_problems("DR3", [c[0] for c in cones], [c[3] for c in cones], regions)
    b4, u4 = F.base_row_problems("DR4", [c[0] for c in cones], [c[4] for c in cones], regions)
    F.stop_on_base_mismatch(b3 + b4)
    return cones, dropped, u3, u4


def _fate_table(cones, radius: float) -> pd.DataFrame:
    """``ruwefate_rows`` of every cone at one match radius, with the split and layer of the cone on each row."""
    parts = []
    for name, grp, layer, d3, d4 in cones:
        x = ruwefate_rows(d3, d4, radius)
        x["split"], x["layer"] = grp, layer
        parts.append(x)
    return pd.concat(parts, ignore_index=True)


def cmd_ruwefate(a) -> dict:
    out: dict = {}
    cones, dropped, u3, u4 = _fate_cones(a)
    for r in MATCH_RADII:
        rows = _fate_table(cones, r)
        out[f"radius_{r:g}"] = {"all": ruwefate_summary(rows), "by_split": {s: ruwefate_summary(rows[rows["split"] == s]) for s in sorted(rows["split"].unique())},
                                "by_layer": {l: ruwefate_summary(rows[rows["layer"] == l]) for l in sorted(rows["layer"].unique())}}
    out["n_cones"], out["dropped"], out["base_rows_unchecked"] = len(cones), dropped, {"DR3": u3, "DR4": u4}
    rec = out[f"radius_{MATCH_RADII[0]:g}"]["all"]["b_recovery_any_tag"]
    out["predictions"] = {"P-s2-2_no_tag_share_30_to_60pct": predict_s2_2(rec)}
    return out


# ---------------------------------------------------------------------------------------------------------------------------------------------------------------
# ADDENDUM 5k (2026-12-07): newtag -- what the DR4 sub-tag CLOSE_COMPANION (astrometry_origin = gaia_source_environment) adds to the DR3-flag recovery and to the overall tag share.
# Definitions were committed before any value (e6df214).  Gaia tables only: no class is known, so the counts are the sources that would carry the tag if classified STAR (an upper bound).

NEWTAG_KINDS = ("ruwe_tag_only", "nss_only", "env_only", "env_and_ruwe_tag", "no_tag", "no_match")
NEWTAG_TAGGED = ("ruwe_tag_only", "nss_only", "env_only", "env_and_ruwe_tag")  # a DR4 source with at least one of ASTROMETRIC_BINARY / NSS_BINARY / CLOSE_COMPANION
P5K1_EXPECTED = (3799, 4332)  # P-5k-1: (1,969 + 1,830) / 4,332 from the stored ruwefate counts (README 12.6), true if no environment source also carries the RUWE tag


def newtag_kind(rows: pd.DataFrame) -> np.ndarray:
    """Which DR4 marks each source of a ``ruwefate_rows`` table gets once the environment origin is a mark: 'no_match'; 'env_and_ruwe_tag' / 'env_only' (origin gaia_source_environment, with / without a
    finite RUWE above the DR4 limit); 'nss_only' (state NSS_BINARY; the origin groups are exclusive, so an NSS source is never an environment one); 'ruwe_tag_only'; else 'no_tag'."""
    env = (rows["origin4"] == ENV).to_numpy(bool)
    st = rows["state"].to_numpy(object)
    kind = np.full(len(rows), "no_tag", dtype=object)
    kind[st == "ASTROMETRIC_BINARY"] = "ruwe_tag_only"
    kind[st == "NSS_BINARY"] = "nss_only"
    kind[env] = "env_only"
    kind[env & (st == "ASTROMETRIC_BINARY")] = "env_and_ruwe_tag"
    kind[st == "no_match"] = "no_match"
    return kind


def _wcell(k: int, n: int) -> dict:
    """``share_cell`` plus the Wilson 95 % interval of the share (report only) where the share is printed."""
    c = share_cell(k, n)
    c["wilson95"] = wilson95(k, n) if c["share"] is not None else None
    return c


def newtag_summary(rows: pd.DataFrame) -> dict:
    """ADDENDUM 5k (a), (b), (c) for one group of cones, plus the check on the RUWE of environment sources."""
    kind = pd.Series(newtag_kind(rows), index=rows.index)
    flag3 = rows["flag3"].astype(bool)
    matched = kind != "no_match"
    new_tag = kind.isin(NEWTAG_TAGGED)
    old_tag = rows["state"].isin(TAGGED)
    env = rows["origin4"] == ENV
    f, nf = flag3, ~flag3

    def kinds(sel):
        return {k: share_cell(int((kind[sel] == k).sum()), int(sel.sum())) for k in NEWTAG_KINDS}

    ruwe4 = pd.to_numeric(rows["ruwe4"], errors="coerce")
    n_all, n_m = len(rows), int(matched.sum())
    return {"n_dr3_g_le_18": int(n_all), "n_flagged_dr3": int(f.sum()), "n_new_tag_sources": int(env.sum()),
            "a_recovery": {"without_new_tag": _wcell(int((old_tag & f).sum()), int(f.sum())), "with_new_tag": _wcell(int((new_tag & f).sum()), int(f.sum())), "kinds_among_flagged": kinds(f)},
            "b_new_tag_sources": {"dr3_ruwe_le_1p4": _wcell(int((env & nf).sum()), int(env.sum())), "dr3_ruwe_gt_1p4": _wcell(int((env & f).sum()), int(env.sum())),
                                  "kinds_among_unflagged": kinds(nf)},
            "c_overall": {"dr3_flag_share_all": _wcell(int(f.sum()), n_all), "dr3_flag_share_matched": _wcell(int((matched & f).sum()), n_m),
                          "dr4_old_tag_share_all": _wcell(int(old_tag.sum()), n_all), "dr4_old_tag_share_matched": _wcell(int(old_tag.sum()), n_m),
                          "dr4_new_tag_share_all": _wcell(int(new_tag.sum()), n_all), "dr4_new_tag_share_matched": _wcell(int(new_tag.sum()), n_m),
                          "cross_dr3_flag_by_dr4_kind": {"dr3_flagged": {k: int((kind[f] == k).sum()) for k in NEWTAG_KINDS}, "dr3_not_flagged": {k: int((kind[nf] == k).sum()) for k in NEWTAG_KINDS}}},
            "check_environment_ruwe": {"environment_sources": int(env.sum()), "with_finite_dr4_ruwe": int((env & ruwe4.notna()).sum()), "with_dr4_ruwe_above_limit": int((env & (ruwe4 > F.RUWE_B)).sum())}}


def predict_5k(s: dict) -> dict:
    """P-5k-1..3 on the main radius, all cones.  Whole-number arithmetic for the inequalities (2 k >= n; 2 k4 >= 3 k3) so that a boundary is not decided by a float rounding."""
    w = s["a_recovery"]["with_new_tag"]
    b = s["b_new_tag_sources"]["dr3_ruwe_le_1p4"]
    k3 = s["c_overall"]["dr3_flag_share_matched"]
    k4 = s["c_overall"]["dr4_new_tag_share_matched"]
    return {"P-5k-1_with_new_tag_is_3799_of_4332": {"cell": w, "expected": list(P5K1_EXPECTED), "right": bool((w["k"], w["n"]) == P5K1_EXPECTED)},
            "P-5k-2_new_tag_sources_unflagged_share_at_least_half": {"cell": b, "right": (None if not b["n"] else bool(2 * b["k"] >= b["n"]))},
            "P-5k-3_dr4_share_with_new_tag_at_least_1p5_times_dr3": {"dr3": k3, "dr4_with_new_tag": k4, "right": (None if not k3["k"] else bool(2 * k4["k"] >= 3 * k3["k"]))}}


def check_against_stored_ruwefate(s: dict, stored: dict, radius: float) -> None:
    """Stops when the recovery without the new tag differs from the stored ruwefate value of the same radius (the definition's identity check: same sample, same match, same states)."""
    old = s["a_recovery"]["without_new_tag"]
    ref = stored[f"radius_{radius:g}"]["all"]["b_recovery_any_tag"]
    if (old["k"], old["n"]) != (ref["k"], ref["n"]) or s["n_dr3_g_le_18"] != stored[f"radius_{radius:g}"]["all"]["n_dr3_g_le_18"]:
        raise SystemExit(f"newtag: recovery without the new tag at {radius:g} arcsec is {old['k']}/{old['n']} but the stored ruwefate says {ref['k']}/{ref['n']} (or the DR3 sample differs): the inputs are not those of ruwefate")


def cmd_newtag(a) -> dict:
    stored = json.loads(Path(a.ruwefate).read_text(encoding="utf-8"))
    cones, dropped, u3, u4 = _fate_cones(a)
    out: dict = {}
    for r in MATCH_RADII:
        rows = _fate_table(cones, r)
        total = newtag_summary(rows)
        check_against_stored_ruwefate(total, stored, r)
        out[f"radius_{r:g}"] = {"all": total, "by_split": {s: newtag_summary(rows[rows["split"] == s]) for s in sorted(rows["split"].unique())},
                                "by_layer": {l: newtag_summary(rows[rows["layer"] == l]) for l in sorted(rows["layer"].unique())}}
    out["n_cones"], out["dropped"], out["base_rows_unchecked"] = len(cones), dropped, {"DR3": u3, "DR4": u4}
    out["identity_with_stored_ruwefate"] = "checked at every radius: recovery without the new tag and the DR3 sample size equal the stored ruwefate.json values"
    out["predictions"] = predict_5k(out[f"radius_{MATCH_RADII[0]:g}"]["all"])
    return out


# ---------------------------------------------------------------------------------------------------------------------------------------------------------------
# ADDENDUM 5j (2026-12-07): denscomp2, flagcross, truthflag, qualtest, kboot, redend  (all post hoc, report only; definitions committed in bbf8ccc before any value)

OMEGA_CEN = "gc_omegacen"
PROXY_STATES = ("5/6-param", "2-param", "mixed")
FLAG_STATES = ("true", "false", "null")
KBOOT_DRAWS = 1000
KBOOT_SEED = F.SEED  # 20261206
EVIDENCE_SIGMA = 5.0  # a row "has evidence" when AST-GAL-001's x or AST-GAL-002's x reaches this
TOP_NULL_REGIONS = 10
RED_MIN_N = 100


def proxy_params(df: pd.DataFrame) -> np.ndarray:
    """5j item 1 (proxy for the solution-type column the cone tables lack; checked against the real column on D1 by ``paramscheck``, ADDENDUM 5l): '5/6-param' where ``pmra`` and ``parallax`` are both finite, '2-param' where neither is, 'mixed' where exactly one is."""
    pm, plx = np.isfinite(_num(df, "pmra")), np.isfinite(_num(df, "parallax"))
    out = np.full(len(df), "mixed", dtype=object)
    out[pm & plx] = "5/6-param"
    out[~pm & ~plx] = "2-param"
    return out


def proxy_table(df: pd.DataFrame) -> dict:
    """The proxy classes of one region: overall, by ``astrometry_origin`` group (five) and by G band (the six FILL bands and 'G none').  A table without ``pmra`` or ``parallax`` gives a note, never a
    count of '2-param' (a missing column is not a missing value)."""
    if "pmra" not in df or "parallax" not in df:
        return {"note": "no pmra or parallax column in this table"}
    st = proxy_params(df)
    grp = orig_group(df["astrometry_origin"] if "astrometry_origin" in df else np.full(len(df), ""))
    lab = band_labels(_num(df, "phot_g_mean_mag"), FILL_G_BINS)

    def cell(m) -> dict:
        n = int(m.sum())
        return {"n": n, **{s: share_cell(int((m & (st == s)).sum()), n) for s in PROXY_STATES}}

    return {"all": cell(np.ones(len(df), dtype=bool)), "by_origin": {g: cell(grp == g) for g in ORIGIN_GROUPS}, "by_g": {b: cell(lab == b) for b in band_names(FILL_G_BINS) + ["G none"]}}


def control_regions_cf0(dens: pd.DataFrame, cf_rows: dict, n: int = 2) -> list[str]:
    """5j item 1, the evaluation session's corrected rule: among the regions with ``rho3 >= 1e5`` that are not ``gc_omegacen`` and whose DR4 base table holds NO crowded-field-source row
    (``cf_rows[name] == 0``; a region whose count is unknown never qualifies), the ``n`` with the SMALLEST ``rho3``; a tie goes to the name in dictionary order."""
    d = dens[(pd.to_numeric(dens["rho3"], errors="coerce") >= DENSITY_THRESHOLD) & (dens["name"].astype(str) != OMEGA_CEN)]
    d = d[[cf_rows.get(str(x)) == 0 for x in d["name"]]]
    return list(d.sort_values(["rho3", "name"], ascending=[True, True])["name"].astype(str).head(n))


def derive_new_controls(dens: pd.DataFrame, d3: Path) -> tuple[list[str], dict]:
    """The two corrected control regions and the crowded-field-source row counts of every region the rule looks at (read from each region's DR4 base table)."""
    cand = [str(x) for x in dens.loc[(pd.to_numeric(dens["rho3"], errors="coerce") >= DENSITY_THRESHOLD) & (dens["name"].astype(str) != OMEGA_CEN), "name"]]
    cf_rows: dict = {}
    for n in cand:
        f = _read_dr4_columns(d3, n, {"astrometry_origin"})
        cf_rows[n] = None if f is None else int((orig_group(f["astrometry_origin"]) == "crowded_field_source").sum())
    return control_regions_cf0(dens, cf_rows), cf_rows


def cmd_denscomp2(a) -> dict:
    dens = pd.read_csv(a.density_regions)
    new_ctrl, cf_rows = derive_new_controls(dens, a.d3)
    stored = dict(zip(dens["name"].astype(str), pd.to_numeric(dens["gaia_dr3_rows_stored_2026_10_24"], errors="coerce")))
    out: dict = {"controls_rule": "rho3 >= 1e5, no crowded_field_source row in the DR4 base table, not gc_omegacen, the two smallest rho3 (ties by name); evaluation session 10:50Z/10:55Z; the density values were seen "
                                  "before the rule was applied: post hoc.  Source of the judgement: the D3 density-threshold analysis (README 10.3), not d2density",
                 "crowded_field_rows_of_candidates": cf_rows, "new_controls": new_ctrl,
                 "old_controls_note": "lmc_bar and smc_bar are kept and CARRY crowded-field-source rows (see their origin_group)", "regions": {}}
    wanted = {"astrometry_origin", "phot_g_mean_mag", "bp_rp", *PARAMS_COLUMNS, "pmra", "parallax"}
    for kind, names in (("new_crossing", NEW_CROSSERS), ("control_cf_mixed", CONTROL_REGIONS), ("control_cf0", tuple(new_ctrl))):
        for n in names:
            df, info = _dr4_cone_frames(a.d3, [n], wanted)
            row = dens[dens["name"] == n].iloc[0]
            out["regions"][n] = {"kind": kind, "rho3": float(row["rho3"]), "rho4": float(row["rho4"]), "dr3_rows_stored": (None if not np.isfinite(stored.get(n, np.nan)) else int(stored[n])), **info,
                                 **composition(df), "proxy_params": proxy_table(df)}
    return out


def e_quantities(df: pd.DataFrame, st: np.ndarray, grp: np.ndarray) -> dict:
    """5j item 2: E_pm = (rows with a finite ``pmra`` whose flag is not false) / (rows with a finite ``pmra``); E_plx the same with a finite ``parallax`` and ``parallax_error`` > 0; all origins and ordinary
    origin only.  An upper bound of the share of AST-GAL-002 / -001 evidence the gate switches off (rows whose evidence is near zero are counted too)."""
    pm = np.isfinite(_num(df, "pmra"))
    with np.errstate(invalid="ignore"):
        plx = np.isfinite(_num(df, "parallax")) & (_num(df, "parallax_error") > 0)
    out = {}
    for tag, m in (("pm", pm), ("plx", plx)):
        for scope, s in (("all", np.ones(len(df), dtype=bool)), ("ordinary", grp == ORD)):
            mm = m & s
            out[f"E_{tag}_{scope}"] = share_cell(int((mm & (st != "false")).sum()), int(mm.sum()))
    return out


def cross_table(df: pd.DataFrame) -> dict:
    """5j item 2 for one table: flag state (true / false / null) x finite ``pmra`` (motion / no motion) x origin group, with the E quantities.  No flag column: a note."""
    if "unreliable_astrometry" not in df:
        return {"note": "no unreliable_astrometry column in this table"}
    st = flag_state(df["unreliable_astrometry"])
    grp = orig_group(df["astrometry_origin"] if "astrometry_origin" in df else np.full(len(df), ""))
    motion = np.isfinite(_num(df, "pmra"))

    def counts(m) -> dict:
        n = int(m.sum())
        k = {s: int((m & (st == s)).sum()) for s in FLAG_STATES}
        return {"n": n, **k, **({"share_not_false": (n - k["false"]) / n} if n >= MIN_CELL else {"note": f"n<{MIN_CELL}"})}

    cells = {g: {"motion": counts((grp == g) & motion), "no_motion": counts((grp == g) & ~motion)} for g in ORIGIN_GROUPS}
    cells["all_origins"] = {"motion": counts(motion), "no_motion": counts(~motion)}
    return {"n_rows": int(len(df)), "pmra_column_present": bool("pmra" in df), "cells": cells, "E": e_quantities(df, st, grp)}


def region_row(name: str, df: pd.DataFrame) -> dict:
    """One line of ``flagcross_by_region.csv``: counts of flag states among the rows with a finite ``pmra`` (all origins and ordinary origin) and the E quantities as plain numbers (None: no denominator)."""
    st = flag_state(df["unreliable_astrometry"]) if "unreliable_astrometry" in df else np.full(len(df), "null", dtype=object)
    grp = orig_group(df["astrometry_origin"] if "astrometry_origin" in df else np.full(len(df), ""))
    motion = np.isfinite(_num(df, "pmra"))
    ordn = grp == ORD
    row: dict = {"region": name, "n": int(len(df)), "n_ordinary": int(ordn.sum()), "n_motion": int(motion.sum()), "n_ord_motion": int((ordn & motion).sum())}
    for s in FLAG_STATES:
        row[f"n_motion_flag_{s}"] = int((motion & (st == s)).sum())
        row[f"n_ord_motion_flag_{s}"] = int((ordn & motion & (st == s)).sum())
    e = e_quantities(df, st, grp)
    for k in ("E_pm_all", "E_pm_ordinary", "E_plx_all", "E_plx_ordinary"):
        row[k] = (e[k]["k"] / e[k]["n"]) if e[k]["n"] else None
    return row


def top_null_regions(rows: pd.DataFrame, n: int = TOP_NULL_REGIONS) -> list[str]:
    """The ``n`` regions with the most ordinary-origin rows that have a finite ``pmra`` and a null flag (ties: name)."""
    return list(rows.sort_values(["n_ord_motion_flag_null", "region"], ascending=[False, True])["region"].astype(str).head(n))


def cmd_flagcross(a) -> dict:
    wanted = {"unreliable_astrometry", "astrometry_origin", "pmra", "parallax", "parallax_error"}
    out: dict = {"reading": "R8: only a false flag opens the gate; true and null close it.  motion = a finite pmra"}
    out["d1"] = cross_table(pd.read_csv(a.d1, low_memory=False))
    d2, i2 = _dr4_cone_frames(a.d2, list(pd.read_csv(a.split)["name"]), wanted)
    out["d2"] = {**i2, **cross_table(d2)}
    names = [str(n) for n in pd.read_csv(a.regions)["name"]]
    used, frames, i3 = _dr4_cone_frame_list(a.d3, names, wanted)
    rows = pd.DataFrame([region_row(n, f) for n, f in zip(used, frames)])
    rows.to_csv(a.out / "flagcross_by_region.csv", index=False)
    out["d3"] = {**i3, **cross_table(pd.concat(frames, ignore_index=True))}
    new_ctrl, _ = derive_new_controls(pd.read_csv(a.density_regions), a.d3)
    named = [n for n in list(NEW_CROSSERS) + list(CONTROL_REGIONS) + list(new_ctrl) if n in set(rows["region"])]
    top = top_null_regions(rows)
    sel = list(dict.fromkeys(named + top))
    out["d3_regions_named_and_top_null"] = {"named_regions": named, "top_by_n_ord_motion_flag_null": top, "rows": rows[rows["region"].isin(sel)].to_dict(orient="records")}
    d4, d4_input = F.read_final_d4(a.d4_tarball)
    out["d4"] = {"d4_input": d4_input, **cross_table(d4)}
    ord_null = rows["n_ord_motion_flag_null"].sum()
    ord_motion = rows["n_ord_motion"].sum()
    out["d3_ordinary_motion_flag_null_share"] = share_cell(int(ord_null), int(ord_motion))
    n_null_ord = int(sum(((orig_group(f["astrometry_origin"]) == ORD) & (flag_state(f["unreliable_astrometry"]) == "null")).sum() for f in frames if "unreliable_astrometry" in f and "astrometry_origin" in f))
    out["predictions"] = {"P-5j-1_majority_of_ordinary_null_flags_have_pmra": {"ordinary_null_rows": n_null_ord, "ordinary_null_with_pmra": int(ord_null),
                                                                              "right": (None if not n_null_ord else bool(ord_null * 2 > n_null_ord))}}
    return out


def evidence_mask(df: pd.DataFrame, k_sigma: float = EVIDENCE_SIGMA) -> np.ndarray:
    """5j item 3: rows with AST-GAL evidence: x_plx = max(parallax, 0) / parallax_error >= ``k_sigma`` (AST-GAL-001) or x_pm = sqrt((pmra / pmra_error)^2 + (pmdec / pmdec_error)^2) >= ``k_sigma``
    (AST-GAL-002, the diagonal approximation of Stage 4)."""
    plx, e = _num(df, "parallax"), _num(df, "parallax_error")
    a, ae, d, de = (_num(df, c) for c in ("pmra", "pmra_error", "pmdec", "pmdec_error"))
    with np.errstate(invalid="ignore", divide="ignore"):
        x_plx = np.where(e > 0, np.maximum(plx, 0.0) / e, np.nan)
        x_pm = np.where((ae > 0) & (de > 0), np.sqrt((a / ae) ** 2 + (d / de) ** 2), np.nan)
        return (np.isfinite(x_plx) & (x_plx >= k_sigma)) | (np.isfinite(x_pm) & (x_pm >= k_sigma))


def truthflag_table(df: pd.DataFrame) -> dict:
    """5j item 3 for the rows of one truth class: flag counts and the share that is not false, in all rows, in the rows with a finite ``pmra``, in the rows with AST-GAL evidence, by origin (general /
    environment / other) and by G band."""
    if "unreliable_astrometry" not in df:
        return {"note": "no unreliable_astrometry column in this table"}
    st = flag_state(df["unreliable_astrometry"])
    motion = np.isfinite(_num(df, "pmra"))
    ev = evidence_mask(df)
    og = orig_group(df["astrometry_origin"] if "astrometry_origin" in df else np.full(len(df), ""))
    og3 = np.where(og == ORD, ORD, np.where(og == ENV, ENV, "other"))
    lab = band_labels(_num(df, "phot_g_mean_mag"), FILL_G_BINS)

    def cell(m) -> dict:
        n = int(m.sum())
        k = {s: int((m & (st == s)).sum()) for s in FLAG_STATES}
        return {"n": n, **k, "not_false": share_cell(n - k["false"], n)}

    return {"all": cell(np.ones(len(df), dtype=bool)), "pmra_finite": cell(motion), "with_evidence": cell(ev),
            "by_origin": {g: cell(og3 == g) for g in (ORD, ENV, "other")}, "by_g": {b: cell(lab == b) for b in band_names(FILL_G_BINS) + ["G none"]}}


def cmd_truthflag(a) -> dict:
    d1 = pd.read_csv(a.d1, low_memory=False)
    tr, info = F._d1_train(d1)
    tr = tr.drop_duplicates("benchmark_id")
    out: dict = {"split_info": info, "n_train_rows": int(len(tr)), "evidence_sigma": EVIDENCE_SIGMA, "classes": {c: truthflag_table(tr[tr["truth_class"] == c]) for c in CLASSES_5I}}
    star = out["classes"]["STAR"]
    cell = star["pmra_finite"]["not_false"] if "pmra_finite" in star else None
    out["predictions"] = {"P-5j-2_star_pmra_finite_not_false_share_lt_10pct": {"cell": cell, "right": (None if not cell or cell.get("share") is None else bool(cell["share"] < 0.10))}}
    return out


def qualtest_tables(tables: dict, cands) -> dict:
    """5j item 4: ``qualify`` for every candidate in ``cands`` on STAR and QSO x denominators A and B of a ``tables`` structure of ``cstar5i.json`` (``d1_train.tables`` or ``d1_test_report_only.tables``)."""
    out = {}
    for c in cands:
        per = {f"{cls}_{d}": qualify(tables[cls][d], c) for cls in ("STAR", "QSO") for d in ("A", "B")}
        out[c] = {"qualifies": bool(all(v["qualifies"] for v in per.values())), "detail": per, "galaxy_share_denominator_A": tables["GALAXY"]["A"]["candidates"][c]["share"],
                  "n": {f"{cls}_{d}": tables[cls][d]["n"] for cls in CLASSES_5I for d in ("A", "B")}}
    return out


def cmd_qualtest(a) -> dict:
    res = json.loads(Path(a.cstar5i).read_text(encoding="utf-8"))
    cands = list(res["candidates_run"]["in_selection"])
    tests = res["d1_test_report_only"]["tables"]
    out: dict = {"reading": "5i: a class cell under 100 objects, or without a bin of >= 100 objects, does not qualify; judged_bins says how many bins were judged", "candidates": cands,
                 "test_info": res["d1_test_report_only"]["info"], "train_info": res["d1_train"]["info"],
                 "test": qualtest_tables(tests, cands), "train_for_comparison": qualtest_tables(res["d1_train"]["tables"], cands),
                 "selection_on_test_for_reference_only": select_candidate({c: {d: tests[c][d] for d in ("A", "B")} for c in CLASSES_5I}, tuple(cands))}
    t2 = out["test"].get("T2")
    out["predictions"] = {"P-5j-3_T2_qualifies_on_all_four_test_cells": {"cells": (None if t2 is None else {k: v["qualifies"] for k, v in t2["detail"].items()}), "right": (None if t2 is None else bool(t2["qualifies"]))}}
    return out


def _cat(parts, key) -> np.ndarray:
    return np.concatenate([p[key] for p in parts]) if parts else np.array([], dtype=float)


def kboot_table(units: dict, predict4, scatter3, n_boot: int = KBOOT_DRAWS, seed: int = KBOOT_SEED) -> dict:
    """5j item 5: cone bootstrap of the T2 k(G) table.  ``units`` = {cone: {'g4','c4','g3','c3'}} (arrays; a cone without a release has empty arrays).  Each draw takes len(units) cones with replacement, pools their
    DR4 and DR3 rows together and rebuilds ``t2_k_table`` from scratch (neighbour inheritance and the ``judged`` rule included).  Per half-magnitude bin: the point k, the mean, the 2.5 / 50 / 97.5 percentiles of the draws that
    give a k, the share of draws in which the bin is judged (>= 100 sources in both releases), and whether the 95 % interval of the next bin overlaps."""
    names = sorted(units)
    parts = [units[n] for n in names]
    point = t2_k_table(_cat(parts, "g4"), _cat(parts, "c4"), predict4, _cat(parts, "g3"), _cat(parts, "c3"), scatter3)
    nb = len(point)
    ks, judged = np.full((n_boot, nb), np.nan), np.zeros((n_boot, nb), dtype=bool)
    rng = np.random.default_rng(seed)
    for b in range(n_boot):
        pick = [parts[i] for i in rng.integers(0, len(parts), len(parts))]
        tab = t2_k_table(_cat(pick, "g4"), _cat(pick, "c4"), predict4, _cat(pick, "g3"), _cat(pick, "c3"), scatter3)
        ks[b] = [np.nan if r["k"] is None else r["k"] for r in tab]
        judged[b] = [bool(r["judged"]) for r in tab]
    rows = []
    for j, r in enumerate(point):
        col = ks[:, j]
        ok = np.isfinite(col)
        lo, med, hi = (float(np.percentile(col[ok], q)) for q in (2.5, 50, 97.5)) if ok.any() else (None, None, None)
        rows.append({"g_lo": r["g_lo"], "g_hi": r["g_hi"], "n_dr4": r["n_dr4"], "n_dr3": r["n_dr3"], "judged_point": r["judged"], "k_point": r["k"], "k_mean": (float(col[ok].mean()) if ok.any() else None),
                     "k_p2_5": lo, "k_p50": med, "k_p97_5": hi, "share_draws_judged": float(judged[:, j].mean()), "n_draws_with_k": int(ok.sum())})
    for j in range(nb - 1):
        x, y = rows[j], rows[j + 1]
        both = None not in (x["k_p2_5"], x["k_p97_5"], y["k_p2_5"], y["k_p97_5"])
        x["interval_overlaps_next"] = bool(x["k_p2_5"] <= y["k_p97_5"] and y["k_p2_5"] <= x["k_p97_5"]) if both else None
    rows[-1]["interval_overlaps_next"] = None
    n_pairs = sum(1 for r in rows if r["interval_overlaps_next"] is not None)
    n_over = sum(1 for r in rows if r["interval_overlaps_next"])
    return {"n_cones": len(names), "n_draws": int(n_boot), "seed": int(seed), "bins": rows, "adjacent_pairs_judged": n_pairs, "adjacent_pairs_overlapping": n_over}


def cmd_kboot(a) -> dict:
    import gaia_assumptions as GA

    sig = json.loads(Path(a.sigma).read_text(encoding="utf-8"))
    stored = json.loads(Path(a.cstar5i).read_text(encoding="utf-8"))
    predict1 = F.predict_from_fit(sig["fit"])
    ga3 = GA.for_release("DR3")
    scatter3 = lambda x: ga3.cstar_scatter(np.asarray(x, dtype=float))  # noqa: E731
    names_b = list(sig["cones_B"]["used"])
    fb, ib = _read_d2_dr4(a.d2, names_b)
    d3b, i3b = F._read_dr3_for_reference(a.d2, ib["used"])
    regions = F.read_pair_state(a.d2, required=False)
    bad, unchecked = [], {}
    for rel, used, frames in (("DR4", ib["used"], fb), ("DR3", i3b["used"], d3b)):
        b, u = F.base_row_problems(rel, used, frames, regions)
        bad += b
        unchecked.setdefault(rel, []).extend(u)
    F.stop_on_base_mismatch(bad)
    units: dict = {}
    empty = {"g4": np.array([]), "c4": np.array([]), "g3": np.array([]), "c3": np.array([])}
    for n, f in zip(ib["used"], fb):
        units.setdefault(n, dict(empty)).update(g4=_num(f, "phot_g_mean_mag"), c4=_num(f, "cstar_udf_dr4arg"))
    for n, f in zip(i3b["used"], d3b):
        units.setdefault(n, dict(empty)).update(g3=_num(f, "phot_g_mean_mag"), c3=F.cstar_dr3(f))
    out = kboot_table(units, predict1, scatter3)
    ref = stored["t2_k_table"]
    same = len(ref) == len(out["bins"]) and all((r["k"] is None) == (b["k_point"] is None) and (r["k"] is None or abs(r["k"] - b["k_point"]) < 1e-9) for r, b in zip(ref, out["bins"]))
    if not same:
        raise SystemExit("the k table rebuilt from the D2-B cones differs from the stored t2_k_table of cstar5i.json: stop, nothing is bootstrapped on a different table")
    out["point_table_equals_stored_t2_k_table"] = True
    out["cones"] = {"used_dr4": ib["used"], "used_dr3": i3b["used"], "dropped": {**ib["dropped"], **i3b["dropped"]}, "base_rows_unchecked": unchecked}
    frac = out["adjacent_pairs_overlapping"] / out["adjacent_pairs_judged"] if out["adjacent_pairs_judged"] else None
    out["predictions"] = {"P-5j-4_at_least_80pct_adjacent_intervals_overlap": {"overlapping": out["adjacent_pairs_overlapping"], "pairs": out["adjacent_pairs_judged"], "share": frac,
                                                                                 "right": (None if frac is None else bool(frac >= 0.8))}}
    return out


def redend_tables(frame: pd.DataFrame, k_table: list, scatter3, predict4, bp: dict, min_n: int = RED_MIN_N) -> dict:
    """5j item 6: the truth-STAR flag share per BP-RP bin, DR3 flag against the DR4 T2 flag of the SAME objects, denominators A (every matched STAR) and B (a C* in both releases).  ``bp`` = {'dr4_colour',
    'dr3_colour'}: the bin of an object follows the named colour (a missing colour: 'no colour').  A cell under ``min_n`` objects gives counts only."""
    g4, c4, g3, c3 = (frame[k].to_numpy(float) for k in ("g4", "c4", "g3", "c3"))
    sig_f2, sig_e18 = np.full(len(g4), np.nan), np.full(len(g4), np.nan)
    ok = np.isfinite(g4)
    sig_f2[ok], sig_e18[ok] = predict4(g4[ok]), scatter3(g4[ok])
    t2 = candidate_flags(g4, c4, sig_f2, sig_e18, None, k_of_g(k_table, g4))["T2"]
    f3 = dr3_flag(g3, c3, scatter3)
    star = (frame["truth_class"] == "STAR").to_numpy(bool)
    both = np.isfinite(c3) & np.isfinite(c4)
    out = {}
    for tag, colour in bp.items():
        lab = band_labels(np.asarray(colour, dtype=float), BPRP_BINS, none_label="no colour")
        per_den = {}
        for den, dm in (("A", star), ("B", star & both)):
            rows = []
            for name in band_names(BPRP_BINS) + ["no colour"]:
                m = dm & (lab == name)
                n = int(m.sum())
                k3, k4 = int((f3 & m).sum()), int((t2 & m).sum())
                rows.append({"bprp": name, "n": n, "dr3": share_cell(k3, n, min_n), "dr4_T2": share_cell(k4, n, min_n), "dr3_wilson95": wilson95(k3, n), "dr4_T2_wilson95": wilson95(k4, n),
                             "dr4_minus_dr3": (None if n < min_n else (k4 - k3) / n), "ratio_dr4_over_dr3": (None if n < min_n or k3 == 0 else k4 / k3)})
            per_den[den] = rows
        out[tag] = per_den
    return out


def cmd_redend(a) -> dict:
    import gaia_assumptions as GA

    sig = json.loads(Path(a.sigma).read_text(encoding="utf-8"))
    stored = json.loads(Path(a.cstar5i).read_text(encoding="utf-8"))
    predict1 = F.predict_from_fit(sig["fit"])
    ga3 = GA.for_release("DR3")
    scatter3 = lambda x: ga3.cstar_scatter(np.asarray(x, dtype=float))  # noqa: E731
    d1 = pd.read_csv(a.d1, low_memory=False)
    dr3 = pd.read_csv(a.d1_dr3, low_memory=False, usecols=["benchmark_id", "bp_rp", "E(BP/RP)", "phot_g_mean_mag"]).rename(columns={"E(BP/RP)": "phot_bp_rp_excess_factor"})
    frame, info = d1_cstar_frame(d1, dr3, "train")
    bp4 = pd.Series(pd.to_numeric(d1.drop_duplicates("benchmark_id").set_index("benchmark_id")["bp_rp"], errors="coerce")).reindex(frame["benchmark_id"]).to_numpy(float)
    bp3 = pd.Series(pd.to_numeric(dr3.drop_duplicates("benchmark_id").set_index("benchmark_id")["bp_rp"], errors="coerce")).reindex(frame["benchmark_id"]).to_numpy(float)
    k_table = stored["t2_k_table"]
    out = {"info": info, "bprp_bins": band_names(BPRP_BINS), "min_n": RED_MIN_N, "t2_k_table_from": "cstar5i.json (stored; D2-B)", "tables": redend_tables(frame, k_table, scatter3, predict1, {"dr4_colour": bp4, "dr3_colour": bp3})}
    red = out["tables"]["dr4_colour"]["A"][-2]  # the last bin before 'no colour' (BP-RP >= 3)
    out["predictions"] = {"P-5j-5_red_end_dr4_T2_share_at_least_twice_dr3": {"bin": red, "right": (None if red["ratio_dr4_over_dr3"] is None else bool(red["ratio_dr4_over_dr3"] >= 2.0))}}
    return out


# ---------------------------------------------------------------------------------------------------------------------------------------------------------------
# ADDENDUM 5l  (``paramscheck``): the 5j proxy for the parameter count against the real ``astrometric_params`` of D1.  Report only; the rule of "match" was written before any value.
# ---------------------------------------------------------------------------------------------------------------------------------------------------------------
PARAMS_MATCH_MIN_N = 30                                     # a cell with fewer rows is counted, never judged
PARAMS_CODES = {"2-param": (3,), "5/6-param": (31, 95)}      # the DR3 codes read for DR4 (ADDENDUM 5l: the DR4 value table was not opened); 2079 and 2015 are counted as themselves


def params_value_labels(col: pd.Series) -> np.ndarray:
    """The real solution-type values as labels: integers as '3', '95', ...; anything that is not a finite number as 'null'."""
    v = pd.to_numeric(col, errors="coerce").to_numpy(float)
    return np.array([str(int(x)) if np.isfinite(x) else "null" for x in v], dtype=object)


def params_cross(df: pd.DataFrame) -> dict:
    """Proxy class (``proxy_params``) x real ``astrometric_params`` of one table, and the rows that break the pre-registered match rule: a proxy '2-param' row whose real value is not 3, a proxy
    '5/6-param' row whose real value is not 31 or 95, and every 'mixed' row.  ``match`` is None below ``PARAMS_MATCH_MIN_N`` rows (counted, not judged).  A table without ``pmra``, ``parallax`` or
    the real column gives a note, never a match."""
    col = solved_params_column(df)
    if col is None or "pmra" not in df or "parallax" not in df:
        return {"note": "no pmra, parallax or astrometric_params(_solved) column in this table", "n_rows": int(len(df))}
    st, lab = proxy_params(df), params_value_labels(col)
    n = len(df)
    values = sorted(set(lab.tolist()), key=lambda x: (x == "null", int(x) if x != "null" else 0))
    cross = {c: {v: int(((st == c) & (lab == v)).sum()) for v in values} for c in ("5/6-param", "2-param", "mixed")}
    ok = np.zeros(n, dtype=bool)
    for c, codes in PARAMS_CODES.items():
        ok |= (st == c) & np.isin(lab, [str(x) for x in codes])
    wrong = ~ok
    judged = n >= PARAMS_MATCH_MIN_N
    return {"n_rows": int(n), "actual_values": values, "crosstab": cross, "wrong_rows": int(wrong.sum()),
            "wrong_rows_proxy_2param": int((wrong & (st == "2-param")).sum()), "wrong_rows_proxy_5_6param": int((wrong & (st == "5/6-param")).sum()), "wrong_rows_proxy_mixed": int((wrong & (st == "mixed")).sum()),
            "judged": bool(judged), "match": (bool(wrong.sum() == 0) if judged else None)}


def cmd_paramscheck(a) -> dict:
    d1 = pd.read_csv(a.d1, low_memory=False)
    out: dict = {"source": "D1 DR4 SELECT * table (matched_all_columns.csv.gz), every row", "n_rows": int(len(d1)),
                 "column_used": next((c for c in PARAMS_COLUMNS if c in d1), None),
                 "match_rule": f"a cell (rows with the same raw astrometry_origin) with >= {PARAMS_MATCH_MIN_N} rows matches when NO row breaks: proxy 2-param needs real 3, proxy 5/6-param needs real 31 or 95, mixed never; "
                               "other codes (2079, 2015, null) are counted as themselves and break the match",
                 "overall": params_cross(d1)}
    if "astrometry_origin" in d1:
        raw = d1["astrometry_origin"].astype("string").fillna("(none)").str.strip()
        out["by_origin"] = {str(o): params_cross(d1[(raw == o).to_numpy()]) for o in sorted(raw.unique())}
    else:
        out["by_origin"] = {"note": "no astrometry_origin column"}
    cells = out["by_origin"] if "note" not in out["by_origin"] else {}
    ordinary, env = cells.get("all_source_astrometry"), cells.get("gaia_source_environment")
    nss_acc = cells.get("nss_acceleration_astro")
    all_wrong2 = out["overall"].get("wrong_rows_proxy_2param") if "note" not in out["overall"] else None
    out["predictions"] = {
        "P-5l-1_ordinary_origin_cell_matches": {"cell": None if ordinary is None else {k: ordinary.get(k) for k in ("n_rows", "wrong_rows", "judged", "match")}, "right": (None if ordinary is None or ordinary.get("match") is None else bool(ordinary["match"]))},
        "P-5l-2_environment_origin_cell_matches": {"cell": None if env is None else {k: env.get(k) for k in ("n_rows", "wrong_rows", "judged", "match")}, "right": (None if env is None or env.get("match") is None else bool(env["match"]))},
        "P-5l-3_nss_cells_not_judged_and_the_proxy_2param_rows_that_are_not_3_are_exactly_12_in_nss_acceleration":
            {"n_proxy_2param_real_not_3_overall": all_wrong2, "in_nss_acceleration": (None if nss_acc is None or "note" in nss_acc else nss_acc.get("wrong_rows_proxy_2param")),
             "nss_cells_judged": {k: v.get("judged") for k, v in cells.items() if k.startswith("nss") and isinstance(v, dict)},
             "right": (None if all_wrong2 is None or nss_acc is None or "note" in nss_acc else bool(all_wrong2 == 12 and nss_acc.get("wrong_rows_proxy_2param") == 12 and not any(v.get("judged") for k, v in cells.items() if k.startswith("nss"))))}}
    return out


# ---------------------------------------------------------------------------------------------------------------------------------------------------------------
# ADDENDUM 5m  (``nssmissing``, ``bgs``, ``bprpmap``): three report items that were registered long ago (ADDENDUM 3 N1, section 3.7 first and second item) and had no command.  The
# definitions were committed in 2385d0c BEFORE this code and before any of their values.  The decisions of ``bgs`` and ``bprpmap`` are the already tested pure functions
# ``F.bgs_shift`` and ``F.bprp_map``; the code below only reads the stored tables, matches the two releases by ``benchmark_id`` and ``source_id`` (reading R11) and counts.
# ---------------------------------------------------------------------------------------------------------------------------------------------------------------
NSS_ORIGINS = ("nss_acceleration_astro", "nss_two_body_orbit")  # the two values of the N1 identification query
NSS_AXES = ("parallax", "pmra", "pmdec")
NSS_CODE_DIRS = ("Preprocess", "Classifier", "app")  # under v2/; every *.py except below a folder named tests
NSS_CODE_PATTERNS = (("P1", r"isfinite\(.*(parallax|pmra|pmdec)"), ("P2", r"(parallax|pmra|pmdec).*isfinite\("),
                     ("P3", r"(isna|notna|isnull|notnull)\(.*(parallax|pmra|pmdec)"), ("P4", r"(parallax|pmra|pmdec).*\.(isna|notna|isnull|notnull)\("),
                     ("P5", r"_good_parallax"), ("P6", r"full_solution"), ("P7", r"_decisive_motion"))
BGS_TYPES = ("REX", "EXP", "DEV", "SER")  # the Legacy Surveys morphological types ``bgs_galaxy.galaxy_test`` is applied to
BGS_MIN_MATCHED = 30  # a cell with fewer matched objects is counted, never judged
BPRP_G_BANDS = FILL_G_BINS  # the repository's G bands of the 5g supplement (item 5); with the 'G none' label they are the seven bands of 5m definition 3
P8_RANGE = (0.02, 0.05)  # section 4, P8: the pooled shift median of the letters


def read_exact_ids(path: Path, usecols=None) -> pd.DataFrame:
    """A stored table with ``source_id`` read as TEXT: a 19-digit id is not exact in a float, and two different ids must never compare equal because a missing value turned the column into floats."""
    cols = None if usecols is None else set(usecols)
    return pd.read_csv(path, low_memory=False, dtype={"source_id": "string"}, usecols=None if cols is None else (lambda c: c in cols))


def read_pair_columns(pair: Path, names, wanted) -> tuple[pd.DataFrame, dict]:
    """The DR4 cone files of a D2 / D3 pair folder, the ``wanted`` columns only, every file's row count compared with its state record.  (``cmd_fillratios`` keeps its own copy of these lines: a command
    whose values are already reported is not edited.)"""
    frames, used, dropped = [], [], {}
    for n in names:
        f = _read_dr4_columns(pair, str(n), wanted)
        if f is None:
            dropped[str(n)] = "missing dr4 file"
            continue
        frames.append(f)
        used.append(str(n))
    bad, unchecked = F.base_row_problems("DR4", used, frames, F.read_pair_state(pair, required=False))
    F.stop_on_base_mismatch(bad)
    df = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
    return df, {"n_cones": len(used), "dropped": dropped, "n_rows": int(len(df)), "base_rows_unchecked": unchecked}


# ---- nssmissing (ADDENDUM 3 N1) -------------------------------------------------------------------------------------------------------------------------------------------------------

def nss_origin_table(df: pd.DataFrame) -> dict:
    """N1 (i) for one table: the sources whose astrometry comes from an NSS solution (the two ``NSS_ORIGINS``, raw value after ``strip`` / ``lower``), per value and in total, and how many of them have no parallax /
    pmra / pmdec (each, any of them, all three).  Other ``nss_`` values are only counted (the classifier's NSS tag takes the prefix, the N1 query the two values).  A missing column gives ``None``, never a zero.
    The totals are compared with the tested ``F.nss_missing_counts``; a difference stops the run."""
    out: dict = {"n_rows": int(len(df))}
    if "astrometry_origin" not in df:
        return {**out, "note": "no astrometry_origin column"}
    org = df["astrometry_origin"].astype("string").fillna("").str.strip().str.lower()
    miss = {c: df[c].isna().to_numpy(bool) for c in NSS_AXES if c in df}
    all_axes = len(miss) == len(NSS_AXES)

    def block(m: np.ndarray) -> dict:
        b: dict = {"n": int(m.sum())}
        for c in NSS_AXES:
            b[f"missing_{c}"] = int((m & miss[c]).sum()) if c in miss else None
        stack = np.column_stack([miss[c] for c in NSS_AXES]) if all_axes else None
        b["missing_any"] = int((m & stack.any(axis=1)).sum()) if all_axes else None
        b["missing_all"] = int((m & stack.all(axis=1)).sum()) if all_axes else None
        return b

    by = {o: block((org == o).to_numpy(bool)) for o in NSS_ORIGINS}
    total = block(org.isin(NSS_ORIGINS).to_numpy(bool))
    other = org[org.str.startswith("nss_") & ~org.isin(NSS_ORIGINS)].value_counts()
    out.update({"by_origin": by, "total": total, "other_nss_prefix": {str(k): int(v) for k, v in sorted(other.items())}})
    if all_axes:
        ref = F.nss_missing_counts(df)
        out["checked_against_nss_missing_counts"] = {"n_nss": ref["n_nss"], "n_nss_missing": ref["n_nss_missing"]}
        if ref["n_nss"] != total["n"] or ref["n_nss_missing"] != total["missing_any"]:
            raise SystemExit(f"ADDENDUM 5m nssmissing: the table counts ({total['n']} NSS rows, {total['missing_any']} with a missing value) disagree with F.nss_missing_counts {ref}; no value is reported.")
    return out


def nss_class_counts(df: pd.DataFrame) -> dict:
    """N1 (ii): the ``truth_class`` of the rows of the two NSS origins (D1 only)."""
    if "astrometry_origin" not in df or "truth_class" not in df:
        return {"note": "no astrometry_origin or truth_class column"}
    org = df["astrometry_origin"].astype("string").fillna("").str.strip().str.lower()
    cls = df.loc[org.isin(NSS_ORIGINS).to_numpy(bool), "truth_class"].astype("string").fillna("(none)").str.strip()
    return {str(k): int(v) for k, v in sorted(cls.value_counts().items())}


def patterns_sha256(patterns=NSS_CODE_PATTERNS) -> str:
    import hashlib

    return hashlib.sha256("\n".join(f"{pid}\t{rx}" for pid, rx in patterns).encode("utf-8")).hexdigest()


def scan_code(root: Path, dirs=NSS_CODE_DIRS, patterns=NSS_CODE_PATTERNS) -> dict:
    """N1 (iii): every line of every ``*.py`` under ``root/<dir>`` (a folder named ``tests`` left out) that one of the fixed regular expressions matches: (file, line, the patterns it matches, the line).
    The result also holds the patterns, their SHA-256 and how many files and lines were searched, so that 'every line' can be checked.  What each line DOES with a missing value is read by hand afterwards."""
    import re

    rx = [(pid, re.compile(p)) for pid, p in patterns]
    files = sorted(p for d in dirs if (root / d).is_dir() for p in (root / d).rglob("*.py") if "tests" not in p.relative_to(root).parts[:-1])
    hits, n_lines, per_pattern = [], 0, {pid: 0 for pid, _ in rx}
    for f in files:
        with open(f, encoding="utf-8", errors="replace") as fh:
            for i, line in enumerate(fh, 1):
                n_lines += 1
                got = [pid for pid, r in rx if r.search(line)]
                if got:
                    hits.append({"file": f.relative_to(root).as_posix(), "line": i, "patterns": got, "text": line.rstrip()})
                    for pid in got:
                        per_pattern[pid] += 1
    return {"dirs": list(dirs), "patterns": {pid: p for pid, p in patterns}, "patterns_sha256": patterns_sha256(patterns), "n_files": len(files), "n_lines": n_lines,
            "n_lines_matched": len(hits), "lines_per_pattern": per_pattern, "hits": hits}


def cmd_nssmissing(a) -> dict:
    wanted = {"astrometry_origin", *NSS_AXES}
    d1 = read_exact_ids(a.d1)
    tr, info = F._d1_train(d1)
    out: dict = {"definitions": "ADDENDUM 5m definition 1 (ADDENDUM 3 N1 (i)(ii)(iii)); report only", "nss_origins": list(NSS_ORIGINS),
                 "d1": {"split_info": info, "all": nss_origin_table(d1), "train": nss_origin_table(tr), "truth_class": {"all": nss_class_counts(d1), "train": nss_class_counts(tr)}}}
    for tag, pair, names in (("d2", a.d2, list(pd.read_csv(a.split)["name"])), ("d3", a.d3, list(pd.read_csv(a.regions)["name"]))):
        df, meta = read_pair_columns(pair, names, wanted)
        out[tag] = {**meta, **nss_origin_table(df)}
    out["code"] = scan_code(a.code_root)
    return out


# ---- the two releases of the D1 train objects (readings R11, R13) ---------------------------------------------------------------------------------------------------------------------

def _exact_id(col: pd.Series, what: str) -> np.ndarray:
    """``source_id`` as text (None where missing); a float column is refused, the ids in it would not be exact."""
    if pd.api.types.is_float_dtype(col):
        raise SystemExit(f"ADDENDUM 5m: {what} has source_id as a float column; a 19-digit id is not exact in it.  Read the table with read_exact_ids().")
    s = col.astype("string").fillna("").str.strip()
    return np.array([x if x else None for x in s], dtype=object)


def d1_release_pairs(d1: pd.DataFrame, d3: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """The D1 train objects (R13) with the Gaia values of both releases in one row: the DR4 side from ``d1``, the DR3 side from ``d3`` by ``benchmark_id``.  Only the three columns both tables carry under the same
    name are used (``source_id``, ``phot_g_mean_mag``, ``bp_rp``; R11).  ``both`` = a source_id in both releases, ``same`` = and it is the same id (the matched objects).  A ``benchmark_id`` twice in a table stops the run."""
    tr, info = F._d1_train(d1)
    for what, t in (("D1 DR4 table", tr), ("D1 DR3 table", d3)):
        for c in ("benchmark_id", "source_id"):
            if c not in t:
                raise SystemExit(f"ADDENDUM 5m: the {what} has no {c} column.")
        if t["benchmark_id"].duplicated().any():
            raise SystemExit(f"ADDENDUM 5m: the {what} has a benchmark_id twice; the two releases cannot be matched by it.")
    a = pd.DataFrame({"benchmark_id": tr["benchmark_id"].to_numpy(), "truth_class": tr["truth_class"].astype(object).to_numpy() if "truth_class" in tr else np.full(len(tr), None, dtype=object),
                      "sid4": _exact_id(tr["source_id"], "the D1 DR4 table"), "g4": _num(tr, "phot_g_mean_mag"), "bp4": _num(tr, "bp_rp")})
    b = pd.DataFrame({"benchmark_id": d3["benchmark_id"].to_numpy(), "sid3": _exact_id(d3["source_id"], "the D1 DR3 table"), "g3": _num(d3, "phot_g_mean_mag"), "bp3": _num(d3, "bp_rp")})
    m = a.merge(b, on="benchmark_id", how="left")
    has4, has3 = (m[c].map(lambda x: x is not None and x == x).to_numpy(bool) for c in ("sid4", "sid3"))  # the merge turns a missing DR3 id into NaN
    both = has4 & has3
    same = np.zeros(len(m), dtype=bool)
    same[both] = m.loc[both, "sid4"].astype(str).to_numpy() == m.loc[both, "sid3"].astype(str).to_numpy()
    m["both"], m["same"] = both, same
    info = {**info, "n_rows_train": int(len(m)), "n_both_releases": int(both.sum()), "n_same_source_id": int(same.sum()), "n_different_source_id": int((both & ~same).sum()),
            "n_without_dr3_row_or_id": int((~both).sum())}
    return m, info


# ---- bgs (section 3.7, first item) ----------------------------------------------------------------------------------------------------------------------------------------------------

def r_raw_mag(flux) -> np.ndarray:
    """R10: the Legacy Surveys r magnitude WITHOUT extinction correction, 22.5 - 2.5 log10(flux_r) where flux_r > 0 (the quantity of ``Preprocess.bgs_galaxy._raw_mag`` and of its ``G_MINUS_R`` rule); NaN elsewhere."""
    f = np.asarray(flux, dtype=float)
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(f > 0, 22.5 - 2.5 * np.log10(f), np.nan)


def bgs_cell(g3, g4, r_raw, min_matched: int = BGS_MIN_MATCHED) -> dict:
    """The counts and, from ``min_matched`` matched objects on, the two delta_G values of one set of matched objects: ``main`` windows the DR3 G - r (the decision; ``F.bgs_shift``), ``by_dr4_g`` the DR4 G - r
    (report only).  The window sizes are counted here independently and must equal the ``n`` of the tested function."""
    g3, g4, r = (np.asarray(x, dtype=float) for x in (g3, g4, r_raw))
    lo, hi = F.BGS_WINDOW
    c3, c4 = g3 - r, g4 - r
    inw = lambda c: np.isfinite(g3) & np.isfinite(g4) & np.isfinite(c) & (c >= lo) & (c <= hi)  # noqa: E731
    cell = {"n_matched": int(len(g3)), "n_flux_r_positive": int(np.isfinite(r).sum()), "n_in_window": int(inw(c3).sum()), "n_in_window_dr4_g": int(inw(c4).sum())}
    if len(g3) < min_matched:
        return {**cell, "judged": False, "note": f"n<{min_matched}: counts only"}
    main, side = F.bgs_shift(g3, g4, c3), F.bgs_shift(g3, g4, c4)
    if main["n"] != cell["n_in_window"] or side["n"] != cell["n_in_window_dr4_g"]:
        raise SystemExit(f"ADDENDUM 5m bgs: the window counts {cell} disagree with F.bgs_shift ({main['n']}, {side['n']}); no value is reported.")
    return {**cell, "judged": True, "main": main, "by_dr4_g": side}


def cmd_bgs(a) -> dict:
    d1 = read_exact_ids(a.d1)
    d3 = read_exact_ids(a.d1_dr3, usecols=["benchmark_id", "source_id", "phot_g_mean_mag", "bp_rp"])
    ls = pd.read_csv(a.ls, low_memory=False, usecols=lambda c: c in {"benchmark_id", "flux_r", "type"})
    if "flux_r" not in ls or ls["benchmark_id"].duplicated().any():
        raise SystemExit("ADDENDUM 5m bgs: the Legacy Surveys table has no flux_r column or a benchmark_id twice.")
    pairs, info = d1_release_pairs(d1, d3)
    ls = ls.set_index("benchmark_id")
    flux = pd.to_numeric(ls["flux_r"], errors="coerce").reindex(pairs["benchmark_id"]).to_numpy(float)
    has_type = "type" in ls
    ltype = ls["type"].astype("string").str.strip().str.upper().reindex(pairs["benchmark_id"]).to_numpy(object) if has_type else None
    r = r_raw_mag(flux)
    g3, g4 = pairs["g3"].to_numpy(float), pairs["g4"].to_numpy(float)
    out: dict = {"definitions": "ADDENDUM 5m definition 2 (section 3.7 first item): delta_G = median(G(DR4) - G(DR3)) of the matched objects with G(DR3) - r_raw in [0.3, 0.9]", "split_info": info,
                 "window": list(F.BGS_WINDOW), "min_shift": F.BGS_MIN_SHIFT, "min_matched": BGS_MIN_MATCHED, "boot": F.BOOT, "seed": F.SEED, "ls_rows": int(len(ls)),
                 "ls_type_column": has_type, "classes": {}}
    for cls in ("GALAXY", "STAR"):
        in_cls = (pairs["truth_class"] == cls).to_numpy(bool)
        same = in_cls & pairs["same"].to_numpy(bool)
        cell = {"n_d1_train": int(in_cls.sum()), "n_both_releases": int((in_cls & pairs["both"].to_numpy(bool)).sum()), "n_same_source_id": int(same.sum()),
                "n_with_ls_row": int((same & pairs["benchmark_id"].isin(ls.index).to_numpy(bool)).sum()), "all_types": bgs_cell(g3[same], g4[same], r[same])}
        if has_type:
            sel = same & pd.Series(ltype).isin(BGS_TYPES).to_numpy(bool)
            cell["ls_types_rex_exp_dev_ser"] = bgs_cell(g3[sel], g4[sel], r[sel])
        else:
            cell["ls_types_rex_exp_dev_ser"] = {"note": "no type column in the stored table"}
        out["classes"][cls] = cell
    gal = out["classes"]["GALAXY"]["all_types"]
    right = None if not gal.get("judged") else bool(gal["main"]["shift"] == 0.0)
    out["predictions"] = {"P-5m-1_galaxy_delta_G_is_no_candidate_for_a_threshold_shift": {"galaxy_main": (gal.get("main") if gal.get("judged") else None), "right": right}}
    return out


# ---- bprpmap (section 3.7, second item) -----------------------------------------------------------------------------------------------------------------------------------------------

def first_letters(subclass) -> np.ndarray:
    """The first character of the (stripped) ``subclass`` text, '' where there is none."""
    return pd.Series(subclass).astype("string").fillna("").str.strip().str[:1].to_numpy(object)


def pooled_median(letters, d, sel, judged) -> float | None:
    """The median of ``d`` over the rows of the judged letters (all of them together, whatever the spread of the letters' own medians) inside ``sel``."""
    m = np.asarray(sel, dtype=bool) & np.isin(np.asarray(letters, dtype=object), list(judged)) & np.isfinite(d)
    return float(np.median(d[m])) if m.any() else None


def bprp_tables(letters, bp3, bp4, g4) -> dict:
    """``F.bprp_map`` for the two decision scopes (all, G < 19) with the pooled median of the judged letters beside it, and for each of the seven G bands (report only; the 'all' scope of the function on the
    band's stars).  G is the DR4 ``phot_g_mean_mag`` (R14)."""
    L, bp3, bp4, g4 = np.asarray(letters, dtype=object), (np.asarray(bp3, dtype=float)), np.asarray(bp4, dtype=float), np.asarray(g4, dtype=float)
    d = bp4 - bp3
    res = F.bprp_map(L, bp3, bp4, g4)
    for scope, sel in (("all", np.ones(len(d), dtype=bool)), ("G<19", g4 < 19.0)):
        block = res["scopes"][scope]
        judged = [ch for ch, v in block["letters"].items() if v["judged"]]
        block["judged_letters"] = judged
        block["pooled_median_of_judged_letters"] = pooled_median(L, d, sel, judged)
    lab = band_labels(g4, BPRP_G_BANDS, none_label="G none")
    res["g_bands"] = {name: F.bprp_map(L[lab == name], bp3[lab == name], bp4[lab == name], g4[lab == name])["scopes"]["all"] for name in band_names(BPRP_G_BANDS) + ["G none"]}
    return res


def cmd_bprpmap(a) -> dict:
    d1 = read_exact_ids(a.d1)
    d3 = read_exact_ids(a.d1_dr3, usecols=["benchmark_id", "source_id", "phot_g_mean_mag", "bp_rp"])
    truth = pd.read_csv(a.truth, low_memory=False, usecols=["benchmark_id", "subclass"])
    if truth["benchmark_id"].duplicated().any():
        raise SystemExit("ADDENDUM 5m bprpmap: ground_truth.csv has a benchmark_id twice; the spectral letter cannot be joined.")
    pairs, info = d1_release_pairs(d1, d3)
    sub = truth.set_index("benchmark_id")["subclass"].reindex(pairs["benchmark_id"]).to_numpy(object)
    letter = first_letters(sub)
    star = (pairs["truth_class"] == "STAR").to_numpy(bool)
    same = star & pairs["same"].to_numpy(bool)
    colour = same & np.isfinite(pairs["bp3"].to_numpy(float)) & np.isfinite(pairs["bp4"].to_numpy(float))
    count = lambda ls: {str(k): int(v) for k, v in sorted(pd.Series(ls).value_counts().items())}  # noqa: E731
    out: dict = {"definitions": "ADDENDUM 5m definition 3 (section 3.7 second item): (BP-RP)(DR4) - (BP-RP)(DR3) per spectral letter of the truth subclass; stars of D1 train, matched, a colour in both releases",
                 "split_info": info, "letters": "OBAFGKM", "min_per_letter": F.BPRP_MIN_PER_LETTER, "max_spread": F.BPRP_LETTER_SPREAD,
                 "counts": {"n_star_train": int(star.sum()), "n_star_both_releases": int((star & pairs["both"].to_numpy(bool)).sum()), "n_star_same_source_id": int(same.sum()),
                            "n_star_colour_in_both": int(colour.sum()), "first_letter_all_star_train": count(letter[star]), "first_letter_matched_with_colour": count(letter[colour]),
                            "matched_with_colour_outside_OBAFGKM": int(sum(v for k, v in count(letter[colour]).items() if k not in set(F.LETTERS)))}}
    res = bprp_tables(letter[colour], pairs["bp3"].to_numpy(float)[colour], pairs["bp4"].to_numpy(float)[colour], pairs["g4"].to_numpy(float)[colour])
    out["tables"] = res
    p_all, p_19 = (res["scopes"][s]["pooled_median_of_judged_letters"] for s in ("all", "G<19"))
    out["predictions"] = {"P8_pooled_letter_shift_median_between_0.02_and_0.05": {"scope_all": p_all, "scope_G_lt_19": p_19, "range": list(P8_RANGE),
                                                                                  "right": (None if p_all is None else bool(P8_RANGE[0] <= p_all <= P8_RANGE[1]))}}
    return out


# ---------------------------------------------------------------------------------------------------------------------------------------------------------------
COMMANDS = {"layerdrop": cmd_layerdrop, "d1plx": cmd_d1plx, "envruwe": cmd_envruwe, "secmotion": cmd_secmotion, "fillratios": cmd_fillratios, "d2density": cmd_d2density,
            "worigin": cmd_worigin, "galg20": cmd_galg20, "retention": cmd_retention,
            "cstar5i": cmd_cstar5i, "ext_plx": cmd_extplx, "unrel": cmd_unrel, "denscomp": cmd_denscomp, "plxtail": cmd_plxtail, "ruwefate": cmd_ruwefate,
            "denscomp2": cmd_denscomp2, "flagcross": cmd_flagcross, "truthflag": cmd_truthflag, "qualtest": cmd_qualtest, "kboot": cmd_kboot, "redend": cmd_redend,
            "newtag": cmd_newtag, "paramscheck": cmd_paramscheck, "nssmissing": cmd_nssmissing, "bgs": cmd_bgs, "bprpmap": cmd_bprpmap}
NOTES = {"layerdrop": "ADDENDUM 5g supplement item 1: sigma_C* validation without each |b| layer (V1 fit unchanged, V2 F2 refitted on A without the layer)",
         "d1plx": "item 2: D1 train truth quasar corrected parallax, descriptive", "envruwe": "item 3: environment-origin sources against DR3 RUWE (nearest position, no proper-motion correction)",
         "secmotion": "item 4: motion significance of secondary-origin sources", "fillratios": "item 5: fill ratios and colour missing by origin x G",
         "d2density": "item 6: density ratio R on the D2 cones, |b| = 45 first", "worigin": "item 7: proper-motion widths by astrometry_origin group",
         "galg20": "item 8: matched true GALAXY at G >= 20", "retention": "item 9: star retention per G band, candidates 0 and 0+1",
         "cstar5i": "ADDENDUM 5i: DR4 C* 5-sigma threshold candidates T0-T4 on D1 train/test, qualification on two denominators, selection, R1/R2/V2 report items, predictions P-5i-1..6",
         "ext_plx": "ADDENDUM 5g supplement 2 item 1: share of truth quasars with parallax_error > 0.3 mas, DR3 and DR4, by DR4 G band",
         "unrel": "supplement 2 item 2: unreliable_astrometry true/false/null by origin group x G band on D1-D4, D4 environment quasars", "denscomp": "supplement 2 item 3: source composition of the five new density-threshold crossings and two controls",
         "plxtail": "supplement 2 item 4: D1 train truth quasars at G 17-18 with corrected parallax / error > 3", "ruwefate": "supplement 2 item 5: fate of DR3 RUWE-flagged sources (G <= 18) in DR4: origin and tag state",
         "denscomp2": "ADDENDUM 5j item 1: composition and proxy parameter classes of the five new density crossings, the two earlier controls and the two corrected (no crowded-field source) controls",
         "flagcross": "5j item 2: unreliable_astrometry x finite pmra x origin on D1-D4 and per D3 region (flagcross_by_region.csv)", "truthflag": "5j item 3: share of D1 train truth STAR / QSO / GALAXY whose flag is not false",
         "qualtest": "5j item 4 (a): the 5i qualification on the D1 test split from the stored cstar5i.json", "kboot": "5j item 5 (b): cone bootstrap (1,000 draws) of the T2 k(G) table",
         "redend": "5j item 6 (c): truth-STAR DR3 flag against DR4 T2 flag per BP-RP bin",
         "newtag": "ADDENDUM 5k: recovery of DR3 RUWE-flagged sources with and without the DR4 sub-tag CLOSE_COMPANION, share of its sources that were not DR3-flagged, overall tag shares",
         "paramscheck": "ADDENDUM 5l: the 5j proxy for the parameter count (pmra and parallax finite or not) against the real astrometric_params of D1, per astrometry_origin cell",
         "nssmissing": "ADDENDUM 5m definition 1 (N1): NSS-origin sources with a missing parallax / pmra / pmdec on D1-D3, their truth classes on D1, the fixed-pattern code survey",
         "bgs": "ADDENDUM 5m definition 2: delta_G = median(G(DR4) - G(DR3)) of the matched D1 train GALAXY (and STAR) with G(DR3) - r_raw in [0.3, 0.9], and the LS-type sensitivity row",
         "bprpmap": "ADDENDUM 5m definition 3: (BP-RP)(DR4) - (BP-RP)(DR3) per spectral letter of the D1 train truth STAR, all / G < 19 and the seven G bands"}


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="what", required=True)
    for name in COMMANDS:
        p = sub.add_parser(name, allow_abbrev=False)
        p.add_argument("--out", type=Path, required=True)
        if name in ("layerdrop", "envruwe", "secmotion", "fillratios", "d2density", "cstar5i", "unrel", "ruwefate", "flagcross", "kboot", "newtag", "nssmissing"):
            p.add_argument("--d2", type=Path, required=True)
            p.add_argument("--split", type=Path, default=HERE / "criteria_d2_split.csv")
        if name in ("layerdrop", "cstar5i", "kboot", "redend"):
            p.add_argument("--sigma", type=Path, required=True, help="the sigma.json of the sigma command")
        if name == "cstar5i":
            p.add_argument("--layerdrop", type=Path, required=True, help="the layerdrop.json of the layerdrop command (the |b| = 5 V2 refit)")
            p.add_argument("--d1-all-columns", type=Path, default=None, help="R2: the SELECT * table of D1 (matched_all_columns.csv.gz), header only")
        if name in ("fillratios", "unrel", "denscomp", "denscomp2", "flagcross", "nssmissing"):
            p.add_argument("--d3", type=Path, required=True)
        if name in ("fillratios", "unrel", "flagcross", "nssmissing"):
            p.add_argument("--regions", type=Path, default=HERE / "regions_criteria_d3.csv")
        if name in ("denscomp", "denscomp2", "flagcross"):
            p.add_argument("--density-regions", type=Path, dest="density_regions", required=True, help="density_regions.csv of the density command")
        if name in ("secmotion", "worigin", "unrel", "flagcross"):
            p.add_argument("--d4-tarball", type=Path, required=True)
        if name in ("d1plx", "worigin", "galg20", "retention", "cstar5i", "ext_plx", "unrel", "plxtail", "flagcross", "truthflag", "redend", "paramscheck", "nssmissing", "bgs", "bprpmap"):
            p.add_argument("--d1", type=Path, required=True)
        if name in ("galg20", "retention", "cstar5i", "ext_plx", "redend", "bgs", "bprpmap"):
            p.add_argument("--d1-dr3", type=Path, required=True)
        if name in ("qualtest", "kboot", "redend"):
            p.add_argument("--cstar5i", type=Path, required=True, help="the cstar5i.json of the cstar5i command (stored k table and 5i tables)")
        if name in ("d1plx", "plxtail", "bprpmap"):
            p.add_argument("--truth", type=Path, default=V2 / "benchmark" / "truth_data" / "ground_truth.csv")
        if name == "bgs":
            p.add_argument("--ls", type=Path, default=V2 / "benchmark" / "catalog_features" / "desi_legacy_trd.csv.gz", help="the stored Legacy Surveys table of D1 (flux_r, type); default benchmark/catalog_features/desi_legacy_trd.csv.gz")
        if name == "nssmissing":
            p.add_argument("--code-root", type=Path, dest="code_root", default=V2, help="the folder that holds Preprocess/, Classifier/ and app/ (the code survey of definition 1 item 3)")
        if name == "newtag":
            p.add_argument("--ruwefate", type=Path, required=True, help="the ruwefate.json of the ruwefate command (the recovery without the new tag must equal it)")
    return ap


def main() -> int:
    a = build_parser().parse_args()
    import run_info as RI

    t0 = RI.start()
    a.out.mkdir(parents=True, exist_ok=True)
    result = COMMANDS[a.what](a)
    _write_all(a.out, f"{a.what}.json", result)
    # a pair folder is recorded by its state files (hundreds of cone files would only slow the hashing; the tools above check every base file against them)
    inputs = [getattr(a, k) for k in ("d1", "d1_dr3", "d1_all_columns", "d4_tarball", "sigma", "layerdrop", "cstar5i", "ruwefate", "truth", "split", "regions", "density_regions", "ls") if getattr(a, k, None) is not None]
    for k in ("d2", "d3"):
        if getattr(a, k, None) is not None:
            inputs += F.pair_state_files(getattr(a, k))
    RI.write(a.out, inputs=inputs, t0=t0, note=NOTES[a.what], status="ok")
    print(json.dumps(F._strip(result), indent=1, default=str)[:4000])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
