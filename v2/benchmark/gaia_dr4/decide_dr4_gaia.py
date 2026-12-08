#!/usr/bin/env python3
"""The two Gaia-only decisions that precede the DR4 classification: the RUWE threshold (PREREG section 7.2, A1.3) and the C* path (section 7.3).

    python decide_dr4_gaia.py ruwe  --pair DIR --regions regions_ruwe_cal.csv --out OUT   # RUWE candidates (a) (b) (c) on the ruwe_cal cones
    python decide_dr4_gaia.py cstar --pair DIR --regions regions_pair.csv     --out OUT   # C* path (a): does the archive's UDF hold DR4 coefficients?
    python decide_dr4_gaia.py cstar-scatter --pair DIR --regions regions_ruwe_cal.csv --out OUT   # path (a): refit sigma_C*(G) on isolated stars of the calibration cones

``--pair`` is the output of ``collect_gaia_pair.py`` (``<region>/dr3/gaia_dr3_<tag>.csv``, ``<region>/dr4/gaia_dr3_<tag>.csv``, ``<region>/dr4/extras_*``).
Nothing here reads a classification result, a truth table or a label: only Gaia files.  The rules and the numbers below are the ones of the pre-registration,
written down BEFORE the first DR4 row of the pair collection was read (this file is pushed before the data are fetched), so that the choice is a computation and not a judgement.

RUWE (the threshold is one decision for two places: the stage-3 weight ``min(1, threshold / RUWE)`` and ``subclass.ruwe_binary_for``):
  (a) 1.4, carried over from DR3 (the current default);
  (b) the DR4 quantile that flags the same share of G <= 18 sources as RUWE > 1.4 flags in DR3 on the same cones;
  (c) the DR4 reliability flags: ``unreliable_astrometry`` is true, or ``astrometric_gof_al`` > 3.  Both ingredients are the DR4 data model's own wording
      ("unreliable AGIS astrometry ... risk (higher than usual) that the solution is wrong"; "values exceeding, say, +3 indicate a significantly bad fit";
      astrometry_res_quality.txt / archive_dm_all_source_astrometry.txt of docs_2026-12-03.tar.gz, original text).  A null flag (2-parameter solutions)
      is not flagged.  The data model warns the flag "is raised for many perfectly reasonable and useful solutions": that is why (c) must earn its place by the rule below.
  (d) the astrometry of the source comes from a non-single-star solution: ``astrometry_origin`` starts with ``nss_`` (original text of the DR4 data model, gaia_source: "Non-single star astrometric
      solutions: nss_acceleration_astro, nss_two_body_orbit, nss_vim_fl, nss_multiple_orbits"; added at the evaluation session's request, PREREG A1.10).
  Positives = the DR4 sources with a two-body orbit solution in ``nss_two_body_orbit`` (confirmed binaries), on the same cones, G <= 18.  The data model says RUWE "is set to null for sources that only have a
  two-parameter solution, as well as sources for which the astrometry is stemming from gaia_source_environment, crowded_field_source, nss_two_body_orbit, nss_vim_fl, nss_multiple_orbits, and for non-Jerk
  solutions stemming from nss_acceleration_astro" (original text): many positives therefore have no RUWE.  Before any choice the tool reports how many (``null_ruwe_fraction``); the recall of every
  candidate is computed on the positives that HAVE a RUWE (the ones a RUWE threshold could see; their count is the 30-positives test), and the recall over ALL positives is printed beside it for information.
  Circularity of (d): the truth (an NSS orbit) and the flag (the astrometry comes from an NSS solution) are the same archive module, so (d)'s recall over all positives is high by construction; it identifies
  binaries that are already solved, it does not detect the unresolved ones the RUWE weighting is for.  It is kept as a candidate because the evaluation session asked, and it is judged by the same rule.
  Rule: candidates whose flagged share is at most DR3's share + 2 percentage points are eligible; the eligible one with the highest recall of the positives wins; within 3 percentage
  points of that recall the simplest wins in the order (a), (b), (c), (d); fewer than 30 positives with a RUWE: no conclusion and (a) is kept.
  The wiring of (c), if it wins, is stated in ADDENDUM 2 before any classification (a flag has no threshold to put into the stage-3 weight).

C* path (a): the archive's ``GAIA_PHOT_BP_RP_EXCESS_FACTOR_CORR`` evaluated with the release argument 'DR4' and, on the same inputs, 'DR3'.  If the two differ by more than 1e-6 in more than 1 %
  of the rows (both finite, at least 100 such rows), the UDF holds DR4 coefficients and its 'DR4' value is the C*; otherwise path (b) or (c) of the pre-registration.

C* scatter refit (path (a) only, PREREG ADDENDUM 2; the rule is written down before the first row of the calibration cones is read):
  The C* of a source is divided by sigma_C*(G) (``gaia_assumptions.cstar_scatter``).  DR3's sigma, Riello+2021 Eq. 18 ``0.0059898 + 8.817481e-12 * G**7.618399``, belongs to the DR3 coefficients; the UDF's DR4
  coefficients give C* values that differ by +0.08 ... +0.19 from DR3's, so the DR3 sigma is not carried over (it is unverified for DR4).  The same form is refitted: ``sigma(G) = a + b * G**7.618399``
  (the exponent is kept: 19 half-magnitude bins cannot constrain three parameters, and the bright floor ``a`` and the faint rise ``b`` are the two things DR4 can change).
  Sample: the calibration cones only (``regions_ruwe_cal.csv``, PREREG A1.3; never the 29 pair cones that are classified later), DR4 ``gaia_source`` rows (arm A) with a finite UDF value ('DR4' argument)
  and a finite ``phot_g_mean_mag``; **isolated** = no other source of the same file within 5 arcsec; **clean** = ``ruwe`` <= 1.4 where it exists and ``astrometry_origin`` not starting with ``nss_``;
  no colour cut (the UDF handles every colour and sigma_C* is applied to every colour).  Bins: 0.5 mag, G 11 ... 20.5; a bin counts when it has >= 15 stars; sigma_bin = 1.4826 * MAD of C* around the bin
  median (robust against the blends and extended sources that C* exists to find); its standard error ``sigma_bin / sqrt(2 (N - 1))`` is the weight.  (a, b) = non-negative weighted least squares.
  The fit is used only if: >= 8 counted bins, at least one below G = 14 and one at G >= 18, and the weighted rms of ``sigma_bin / sigma_fit - 1`` is <= 0.25.  Otherwise no coefficients are written, DR4's C*
  stays off (path (c): ``has_cstar`` False) and the report says why.  The median of C* per bin (centring) is reported, not judged.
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

RUWE_DR3 = 1.4  # Lindegren+2018; the DR3 threshold that the DR4 candidate (a) carries over
G_MAX = 18.0
SHARE_MARGIN = 0.02  # eligible: share <= DR3 share + 2 percentage points
RECALL_TIE = 0.03  # within 3 percentage points of the best recall the simpler candidate wins
MIN_POSITIVES = 30  # fewer positives: no conclusion, (a) is kept
GOF_BAD = 3.0  # DR4 data model: "values exceeding, say, +3 indicate a significantly bad fit"
ORDER = ("a", "b", "c", "d")  # simplest first
CSTAR_ABS = 1e-6
CSTAR_ROW_FRACTION = 0.01
CSTAR_MIN_ROWS = 100
SCATTER_EXPONENT = 7.618399  # Riello+2021 Eq. 18 exponent (kept, see the docstring)
SCATTER_BIN_EDGES = tuple(np.arange(11.0, 20.5001, 0.5))
SCATTER_MIN_STARS = 15
SCATTER_MIN_BINS = 8
SCATTER_BRIGHT_BELOW = 14.0
SCATTER_FAINT_FROM = 18.0
SCATTER_MAX_RMS = 0.25
ISOLATION_ARCSEC = 5.0
CLEAN_RUWE = 1.4


def wilson(k: int, n: int, z: float = 1.0) -> tuple[float, float]:
    """Wilson interval (z = 1: about 68 %), only for the report; the decision uses the point estimate."""
    if n == 0:
        return (float("nan"), float("nan"))
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (c - h, c + h)


def _truthy(s: pd.Series) -> pd.Series:
    """CSV booleans come back as bool, as 'True'/'False' text or empty (null): only a true value flags."""
    if s.dtype == bool:
        return s
    return s.astype(str).str.strip().str.lower().isin({"true", "t", "1", "1.0"})


def bright(df: pd.DataFrame, g_max: float = G_MAX) -> pd.DataFrame:
    """G <= g_max sources that have a RUWE (2-parameter solutions have none; they are in no denominator and in no candidate).

    The numeric ``ruwe`` is written back with the same mask as the rows.  (Until 2026-12-07 this was ``.assign(ruwe=r)`` with the FULL-length series: pandas aligns it on the index, so a filter
    that kept no row at all gave rows back, one per index label of ``r``: the NSS-origin check of the DR4 values counted 994 'positives with a RUWE' where there are none.  A non-empty
    filter was never affected, because the labels of the kept rows are a subset of those of ``r``.  ADDENDUM 5g of PREREG_DR4_CRITERIA_2026-12-06.md.)"""
    g = pd.to_numeric(df["phot_g_mean_mag"], errors="coerce")
    r = pd.to_numeric(df["ruwe"], errors="coerce")
    keep = (g <= g_max) & np.isfinite(r)
    out = df[keep].copy()
    out["ruwe"] = r[keep]
    return out


def bright_counts(df: pd.DataFrame, g_max: float = G_MAX) -> dict:
    """Rows before and after the ``bright`` filter, counted from the masks (not from the frame it returns), so that the number written beside a result can be compared with ``len(bright(df))``.

    ``n_rows`` = rows in, ``n_g_le_max`` = rows with G <= g_max, ``n_kept`` = rows with G <= g_max and a finite RUWE (= what ``bright`` must return)."""
    g = pd.to_numeric(df["phot_g_mean_mag"], errors="coerce")
    r = pd.to_numeric(df["ruwe"], errors="coerce")
    return {"n_rows": int(len(df)), "n_g_le_max": int((g <= g_max).sum()), "n_kept": int(((g <= g_max) & np.isfinite(r)).sum())}


def flag_c(df: pd.DataFrame) -> pd.Series:
    """Candidate (c): unreliable_astrometry true or astrometric_gof_al above 3 (columns missing: that ingredient is absent, never invented)."""
    flag = _truthy(df["unreliable_astrometry"]) if "unreliable_astrometry" in df else pd.Series(False, index=df.index)
    gof = pd.to_numeric(df["astrometric_gof_al"], errors="coerce") if "astrometric_gof_al" in df else pd.Series(np.nan, index=df.index)
    return flag | (gof > GOF_BAD)


def flag_d(df: pd.DataFrame) -> pd.Series:
    """Candidate (d): the astrometry of the source comes from a non-single-star solution (``astrometry_origin`` is one of the ``nss_*`` table names)."""
    if "astrometry_origin" not in df:
        return pd.Series(False, index=df.index)
    return df["astrometry_origin"].astype(str).str.strip().str.lower().str.startswith("nss_")


def g18(df: pd.DataFrame, g_max: float = G_MAX) -> pd.DataFrame:
    """G <= g_max sources whether or not they have a RUWE (the 'all sources' view that the null-RUWE positives need)."""
    g = pd.to_numeric(df["phot_g_mean_mag"], errors="coerce")
    return df[g <= g_max].copy().assign(ruwe=lambda d: pd.to_numeric(d["ruwe"], errors="coerce"))


def ruwe_candidates(dr3: pd.DataFrame, dr4: pd.DataFrame, nss_ids) -> pd.DataFrame:
    """The table of the selection rule: one row per candidate with its threshold, flagged share (of the G <= 18 sources with a RUWE), positives and recall.

    ``n_positives`` / ``recall`` are the positives that have a RUWE (the selection basis); ``n_positives_all`` / ``recall_all`` and ``share_all`` (flagged / all G <= 18 sources of the file, null RUWE
    included) are information, and so are ``n_positives_null_ruwe`` and ``null_ruwe_fraction``, which the CLI prints before anything is chosen."""
    d3, d4, a4 = bright(dr3), bright(dr4), g18(dr4)
    c3, c4 = bright_counts(dr3), bright_counts(dr4)  # the rows in and the rows the masks keep, written beside the rows the filter returned (n_dr3, n_dr4)
    n3 = len(d3)
    share3 = float((d3["ruwe"] > RUWE_DR3).mean()) if n3 else float("nan")
    keep = {int(x) for x in nss_ids}
    pos = pd.to_numeric(d4["source_id"], errors="coerce").isin(keep)
    pos_all = pd.to_numeric(a4["source_id"], errors="coerce").isin(keep)
    n_pos, n_pos_all = int(pos.sum()), int(pos_all.sum())
    n_null = n_pos_all - n_pos  # positives of G <= 18 whose RUWE is null
    # (b): the value above which the DR4 RUWE flags the DR3 share (a quantile; ties can only make the flagged share smaller)
    t_b = float(np.quantile(d4["ruwe"], 1.0 - share3)) if len(d4) and np.isfinite(share3) else float("nan")
    flags = {"a": lambda d: d["ruwe"] > RUWE_DR3, "b": lambda d: d["ruwe"] > t_b, "c": flag_c, "d": flag_d}
    thr = {"a": RUWE_DR3, "b": t_b, "c": float("nan"), "d": float("nan")}
    rows = []
    for k in ORDER:
        f, fa = flags[k](d4), flags[k](a4)
        n_flag = int(f.sum())
        k_pos, k_pos_all = int((f & pos).sum()), int((fa & pos_all).sum())
        share = n_flag / len(d4) if len(d4) else float("nan")
        lo, hi = wilson(k_pos, n_pos)
        available = k != "d" or "astrometry_origin" in dr4  # (d) cannot be judged without its column; it is never invented
        rows.append({
            "candidate": k, "threshold": thr[k], "n_dr4": len(d4), "n_flagged": n_flag, "share": share, "dr3_share": share3, "n_dr3": n3,
            "n_dr3_rows_in": c3["n_rows"], "n_dr4_rows_in": c4["n_rows"], "n_dr3_kept_by_mask": c3["n_kept"], "n_dr4_kept_by_mask": c4["n_kept"],
            "n_positives": n_pos, "n_positives_flagged": k_pos, "recall": (k_pos / n_pos) if n_pos else float("nan"), "recall_lo68": lo, "recall_hi68": hi,
            "n_positives_all": n_pos_all, "n_positives_null_ruwe": n_null, "null_ruwe_fraction": (n_null / n_pos_all) if n_pos_all else float("nan"),
            "recall_all": (k_pos_all / n_pos_all) if n_pos_all else float("nan"), "share_all": (int(fa.sum()) / len(a4)) if len(a4) else float("nan"),
            "available": available,
            "eligible": bool(available and np.isfinite(share) and np.isfinite(share3) and share <= share3 + SHARE_MARGIN + 1e-12),
        })
    return pd.DataFrame(rows)


def choose_ruwe(table: pd.DataFrame) -> dict:
    """The pre-registered selection rule applied to ``ruwe_candidates``' table."""
    n_pos = int(table["n_positives"].iloc[0]) if len(table) else 0
    facts = {"n_positives_with_ruwe": n_pos}
    for col in ("n_positives_all", "n_positives_null_ruwe", "null_ruwe_fraction"):
        if col in table:
            facts[col] = table[col].iloc[0]
    if n_pos < MIN_POSITIVES:
        return {"choice": "a", "conclusive": False, **facts, "reason": f"{n_pos} positives with a RUWE (< {MIN_POSITIVES}): no conclusion, (a) is kept"}
    elig = table[table["eligible"]]
    if elig.empty:
        return {"choice": "a", "conclusive": False, **facts, "reason": "no candidate is eligible (flagged share above DR3's + 2 points): (a) is kept"}
    best = float(elig["recall"].max())
    near = elig[elig["recall"] >= best - RECALL_TIE - 1e-12]
    pick = min(near["candidate"], key=ORDER.index)
    r = table.set_index("candidate").loc[pick]
    return {"choice": pick, "conclusive": True, "best_recall": best, **facts,
            "reason": f"best eligible recall {best:.3f}; {', '.join(near['candidate'])} within {RECALL_TIE:.2f} of it; the simplest is ({pick}): recall {r['recall']:.3f}, share {r['share']:.4f} vs DR3 {r['dr3_share']:.4f}"}


def cstar_path_a(udf: pd.DataFrame) -> dict:
    """Does the archive's UDF give different values for the arguments 'DR4' and 'DR3' (so that it holds DR4 coefficients)?"""
    a = pd.to_numeric(udf["cstar_udf_dr4arg"], errors="coerce")
    b = pd.to_numeric(udf["cstar_udf_dr3arg"], errors="coerce")
    ok = np.isfinite(a) & np.isfinite(b)
    n = int(ok.sum())
    if n < CSTAR_MIN_ROWS:
        return {"path": "not_decidable", "n_rows": n, "reason": f"only {n} rows with both values finite (< {CSTAR_MIN_ROWS}): the UDF probe cannot decide; (b) or (c)"}
    diff = (a[ok] - b[ok]).abs()
    frac = float((diff > CSTAR_ABS).mean())
    path = "a" if frac > CSTAR_ROW_FRACTION else "not_a"
    return {"path": path, "n_rows": n, "fraction_differing": frac, "max_abs_difference": float(diff.max()), "median_abs_difference": float(diff.median()),
            "reason": (f"{frac:.4f} of {n} rows differ by more than {CSTAR_ABS:g} between the 'DR4' and 'DR3' arguments: "
                       + ("the UDF holds DR4 coefficients (path a)" if path == "a" else "same coefficients as DR3 (path a rejected; (b) or (c))"))}


def _isolated(ra: np.ndarray, dec: np.ndarray, arcsec: float = ISOLATION_ARCSEC) -> np.ndarray:
    """True where no other row is within ``arcsec`` (flat-sky distance about the mean position: the cones are a few arcminutes wide)."""
    from scipy.spatial import cKDTree

    if len(ra) < 2:
        return np.ones(len(ra), dtype=bool)
    x = (ra - ra.mean()) * math.cos(math.radians(float(dec.mean()))) * 3600.0
    y = (dec - dec.mean()) * 3600.0
    tree = cKDTree(np.column_stack([x, y]))
    n = np.asarray([len(v) for v in tree.query_ball_point(np.column_stack([x, y]), r=arcsec)])
    return n <= 1  # the source itself


def scatter_sample(frames: list[pd.DataFrame]) -> pd.DataFrame:
    """The isolated, clean stars (one frame per cone; isolation is judged inside a cone).  Each frame: ra, dec, phot_g_mean_mag, ruwe, astrometry_origin, cstar_udf_dr4arg."""
    out = []
    for df in frames:
        g = pd.to_numeric(df["phot_g_mean_mag"], errors="coerce").to_numpy(float)
        c = pd.to_numeric(df["cstar_udf_dr4arg"], errors="coerce").to_numpy(float)
        ra = pd.to_numeric(df["ra"], errors="coerce").to_numpy(float)
        dec = pd.to_numeric(df["dec"], errors="coerce").to_numpy(float)
        ok_pos = np.isfinite(ra) & np.isfinite(dec)
        iso = np.zeros(len(df), dtype=bool)
        iso[ok_pos] = _isolated(ra[ok_pos], dec[ok_pos])
        ruwe = pd.to_numeric(df["ruwe"], errors="coerce").to_numpy(float)
        origin = df["astrometry_origin"].astype("string").fillna("").str.startswith("nss_").to_numpy(bool)
        keep = iso & np.isfinite(g) & np.isfinite(c) & ~(ruwe > CLEAN_RUWE) & ~origin
        out.append(pd.DataFrame({"G": g[keep], "cstar": c[keep]}))
    return pd.concat(out, ignore_index=True) if out else pd.DataFrame(columns=["G", "cstar"])


def scatter_bins(stars: pd.DataFrame) -> pd.DataFrame:
    """Robust scatter of C* per half-magnitude bin of G."""
    edges = np.asarray(SCATTER_BIN_EDGES)
    rows = []
    idx = np.digitize(stars["G"].to_numpy(float), edges) - 1
    for i in range(len(edges) - 1):
        v = stars["cstar"].to_numpy(float)[idx == i]
        g = stars["G"].to_numpy(float)[idx == i]
        n = len(v)
        med = float(np.median(v)) if n else float("nan")
        sig = float(1.4826 * np.median(np.abs(v - med))) if n else float("nan")
        rows.append({"g_lo": float(edges[i]), "g_hi": float(edges[i + 1]), "g_median": float(np.median(g)) if n else float("nan"), "n": n, "cstar_median": med, "sigma": sig,
                     "se": sig / math.sqrt(2.0 * (n - 1)) if n > 1 else float("nan"), "counted": bool(n >= SCATTER_MIN_STARS and sig > 0)})
    return pd.DataFrame(rows)


def fit_scatter(bins: pd.DataFrame) -> dict:
    """``sigma(G) = a + b * G**7.618399`` by non-negative weighted least squares over the counted bins; the acceptance rule of the module docstring."""
    from scipy.optimize import nnls

    t = bins[bins.counted]
    out: dict = {"exponent": SCATTER_EXPONENT, "n_bins_counted": int(len(t)), "n_stars": int(bins.n.sum()), "accepted": False}
    if len(t) < SCATTER_MIN_BINS:
        return {**out, "reason": f"only {len(t)} bins with >= {SCATTER_MIN_STARS} stars (< {SCATTER_MIN_BINS}): no fit; DR4 C* stays off"}
    if not (t.g_median.min() < SCATTER_BRIGHT_BELOW and t.g_median.max() >= SCATTER_FAINT_FROM):
        return {**out, "reason": f"the counted bins span G {t.g_median.min():.1f} ... {t.g_median.max():.1f}: need one below {SCATTER_BRIGHT_BELOW:g} and one at {SCATTER_FAINT_FROM:g} or fainter; DR4 C* stays off"}
    w = 1.0 / t.se.to_numpy(float)
    A = np.column_stack([np.ones(len(t)), t.g_median.to_numpy(float) ** SCATTER_EXPONENT]) * w[:, None]
    (a, b), _ = nnls(A, t.sigma.to_numpy(float) * w)
    pred = a + b * t.g_median.to_numpy(float) ** SCATTER_EXPONENT
    rel = t.sigma.to_numpy(float) / pred - 1.0
    rms = float(np.sqrt(np.average(rel**2, weights=1.0 / t.se.to_numpy(float) ** 2)))
    out.update({"a": float(a), "b": float(b), "weighted_rms_relative_residual": rms, "max_abs_relative_residual": float(np.abs(rel).max()),
                "median_over_sigma_max": float(np.max(np.abs(t.cstar_median.to_numpy(float)) / pred))})
    if not (a > 0 or b > 0) or not np.isfinite(rms):
        return {**out, "reason": "degenerate fit; DR4 C* stays off"}
    out["accepted"] = rms <= SCATTER_MAX_RMS
    out["reason"] = (f"sigma(G) = {a:.7g} + {b:.7g} * G**{SCATTER_EXPONENT}; weighted rms of sigma_bin/sigma_fit - 1 = {rms:.3f} "
                     + ("<= " if out["accepted"] else "> ") + f"{SCATTER_MAX_RMS} ({'accepted' if out['accepted'] else 'rejected: DR4 C* stays off'})")
    return out


# ---------------------------------------------------------------------------------------------------------------------------------------------------------------
# file readers (only column moving; the decisions above are pure functions of data frames)

def _one(folder: Path, pattern: str) -> Path | None:
    hits = sorted(folder.glob(pattern))
    return hits[0] if hits else None


def read_ruwe_sample(pair: Path, names: list[str]) -> tuple[pd.DataFrame, pd.DataFrame, set, dict]:
    """DR3 rows, DR4 rows and the NSS source ids of the regions that have all three files; the others are listed (never silently dropped)."""
    d3, d4, ids, used, dropped = [], [], set(), [], {}
    for n in names:
        f3 = _one(pair / n / "dr3", "gaia_dr3_ra*.csv")
        f4 = _one(pair / n / "dr4", "gaia_dr3_ra*.csv")
        fn = _one(pair / n / "dr4", "extras_nss_two_body_orbit_*.csv")
        miss = [k for k, f in (("dr3", f3), ("dr4", f4), ("nss", fn)) if f is None]
        if miss:
            dropped[n] = "missing " + "+".join(miss)
            continue
        d3.append(pd.read_csv(f3, low_memory=False).assign(region=n))
        d4.append(pd.read_csv(f4, low_memory=False).assign(region=n))
        nss = pd.read_csv(fn, low_memory=False, usecols=["source_id"])
        ids |= {int(x) for x in nss["source_id"].dropna()}
        used.append(n)
    if not used:
        raise SystemExit(f"no region of {len(names)} has the three files: {dropped}")
    return pd.concat(d3, ignore_index=True), pd.concat(d4, ignore_index=True), ids, {"used": used, "dropped": dropped}


def read_udf(pair: Path, names: list[str]) -> tuple[pd.DataFrame, dict]:
    frames, dropped = [], {}
    for n in names:
        f = _one(pair / n / "dr4", "extras_cstar_udf_*.csv")
        if f is None:
            dropped[n] = "no extras_cstar_udf file"
            continue
        frames.append(pd.read_csv(f, low_memory=False).assign(region=n))
    if not frames:
        return pd.DataFrame(columns=["source_id", "cstar_udf_dr4arg", "cstar_udf_dr3arg", "region"]), {"used": [], "dropped": dropped}
    return pd.concat(frames, ignore_index=True), {"used": [n for n in names if n not in dropped], "dropped": dropped}


def read_scatter_sample(pair: Path, names: list[str]) -> tuple[list[pd.DataFrame], dict]:
    """Per cone: the DR4 gaia_source rows with the UDF value merged by source_id; cones without the DR4 file or the probe file are listed."""
    frames, used, dropped = [], [], {}
    for n in names:
        f4 = _one(pair / n / "dr4", "gaia_dr3_ra*.csv")
        fu = _one(pair / n / "dr4", "extras_cstar_udf_*.csv")
        miss = [k for k, f in (("dr4", f4), ("cstar_udf", fu)) if f is None]
        if miss:
            dropped[n] = "missing " + "+".join(miss)
            continue
        g = pd.read_csv(f4, low_memory=False, usecols=lambda c: c in ("source_id", "ra", "dec", "phot_g_mean_mag", "ruwe", "astrometry_origin"))
        for need in ("ruwe", "astrometry_origin"):
            if need not in g.columns:
                g[need] = np.nan
        u = pd.read_csv(fu, low_memory=False, usecols=["source_id", "cstar_udf_dr4arg"]).drop_duplicates("source_id")
        frames.append(g.merge(u, on="source_id", how="left"))
        used.append(n)
    if not used:
        raise SystemExit(f"no region of {len(names)} has the DR4 file and the UDF probe file: {dropped}")
    return frames, {"used": used, "dropped": dropped}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("what", choices=["ruwe", "cstar", "cstar-scatter"])
    ap.add_argument("--pair", type=Path, required=True)
    ap.add_argument("--regions", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    import run_info as RI

    t0 = RI.start()
    names = list(pd.read_csv(a.regions).name)
    a.out.mkdir(parents=True, exist_ok=True)
    if a.what == "ruwe":
        d3, d4, ids, info = read_ruwe_sample(a.pair, names)
        table = ruwe_candidates(d3, d4, ids)
        t = table.iloc[0]
        print(f"positives (nss_two_body_orbit, G<=18, in the DR4 file): {int(t['n_positives_all'])}; without a RUWE: {int(t['n_positives_null_ruwe'])} "
              f"({t['null_ruwe_fraction']:.3f}); with a RUWE (the recall basis): {int(t['n_positives'])}")
        result = {**choose_ruwe(table), "regions": info, "n_nss_sources": len(ids)}
        table.to_csv(a.out / "ruwe_candidates.csv", index=False)
        (a.out / "ruwe_choice.json").write_text(json.dumps(result, indent=2, default=str), encoding="utf-8")
        print(table.to_string(index=False))
        print(json.dumps({k: v for k, v in result.items() if k != "regions"}, indent=2, default=str), f"| regions used {len(info['used'])}, dropped {info['dropped']}")
    elif a.what == "cstar-scatter":
        frames, info = read_scatter_sample(a.pair, names)
        stars = scatter_sample(frames)
        bins = scatter_bins(stars)
        result = {**fit_scatter(bins), "regions": info, "rule": "decide_dr4_gaia.py module docstring, 'C* scatter refit'"}
        bins.to_csv(a.out / "cstar_scatter_bins.csv", index=False)
        (a.out / "cstar_scatter.json").write_text(json.dumps(result, indent=2, default=str), encoding="utf-8")
        print(bins.to_string(index=False))
        print(json.dumps({k: v for k, v in result.items() if k != "regions"}, indent=2, default=str), f"| regions used {len(info['used'])}, dropped {info['dropped']}")
    else:
        udf, info = read_udf(a.pair, names)
        result = {**cstar_path_a(udf), "regions": info}
        (a.out / "cstar_path_a.json").write_text(json.dumps(result, indent=2, default=str), encoding="utf-8")
        print(json.dumps(result, indent=2, default=str))
    RI.write(a.out, inputs=[a.regions], t0=t0, note=f"Gaia-only decision ({a.what}) of PREREG_DR4_PAIRED_2026-12-03.md section 7.2/7.3", status="ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
