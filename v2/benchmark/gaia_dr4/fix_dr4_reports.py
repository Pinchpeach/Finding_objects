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
COMMANDS = {"layerdrop": cmd_layerdrop, "d1plx": cmd_d1plx, "envruwe": cmd_envruwe, "secmotion": cmd_secmotion, "fillratios": cmd_fillratios, "d2density": cmd_d2density,
            "worigin": cmd_worigin, "galg20": cmd_galg20, "retention": cmd_retention}
NOTES = {"layerdrop": "ADDENDUM 5g supplement item 1: sigma_C* validation without each |b| layer (V1 fit unchanged, V2 F2 refitted on A without the layer)",
         "d1plx": "item 2: D1 train truth quasar corrected parallax, descriptive", "envruwe": "item 3: environment-origin sources against DR3 RUWE (nearest position, no proper-motion correction)",
         "secmotion": "item 4: motion significance of secondary-origin sources", "fillratios": "item 5: fill ratios and colour missing by origin x G",
         "d2density": "item 6: density ratio R on the D2 cones, |b| = 45 first", "worigin": "item 7: proper-motion widths by astrometry_origin group",
         "galg20": "item 8: matched true GALAXY at G >= 20", "retention": "item 9: star retention per G band, candidates 0 and 0+1"}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="what", required=True)
    for name in COMMANDS:
        p = sub.add_parser(name, allow_abbrev=False)
        p.add_argument("--out", type=Path, required=True)
        if name in ("layerdrop", "envruwe", "secmotion", "fillratios", "d2density"):
            p.add_argument("--d2", type=Path, required=True)
            p.add_argument("--split", type=Path, default=HERE / "criteria_d2_split.csv")
        if name == "layerdrop":
            p.add_argument("--sigma", type=Path, required=True, help="the sigma.json of the sigma command")
        if name == "fillratios":
            p.add_argument("--d3", type=Path, required=True)
            p.add_argument("--regions", type=Path, default=HERE / "regions_criteria_d3.csv")
        if name in ("secmotion", "worigin"):
            p.add_argument("--d4-tarball", type=Path, required=True)
        if name in ("d1plx", "worigin", "galg20", "retention"):
            p.add_argument("--d1", type=Path, required=True)
        if name in ("galg20", "retention"):
            p.add_argument("--d1-dr3", type=Path, required=True)
        if name == "d1plx":
            p.add_argument("--truth", type=Path, default=V2 / "benchmark" / "truth_data" / "ground_truth.csv")
    a = ap.parse_args()
    import run_info as RI

    t0 = RI.start()
    a.out.mkdir(parents=True, exist_ok=True)
    result = COMMANDS[a.what](a)
    _write_all(a.out, f"{a.what}.json", result)
    # a pair folder is recorded by its state files (hundreds of cone files would only slow the hashing; the tools above check every base file against them)
    inputs = [getattr(a, k) for k in ("d1", "d1_dr3", "d4_tarball", "sigma", "truth", "split", "regions") if getattr(a, k, None) is not None]
    for k in ("d2", "d3"):
        if getattr(a, k, None) is not None:
            inputs += F.pair_state_files(getattr(a, k))
    RI.write(a.out, inputs=inputs, t0=t0, note=NOTES[a.what], status="ok")
    print(json.dumps(F._strip(result), indent=1, default=str)[:4000])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
