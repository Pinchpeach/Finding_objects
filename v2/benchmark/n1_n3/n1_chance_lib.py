"""N1 chance-match measurement (how much of the out-of-cut pairs on the anchor path is chance): the counting functions.

Definition: ``PREREG_DRAFT_N1_CHANCE_MATCH_2026-12-17.md`` on the research-direction branch (5th edition, ``294090f``); how this tool reads it: ``OPERATIONAL_DEFINITIONS_N1_CHANCE.md`` next to this file.
Everything here is a pure function of small tables or files given to it (no network, no pipeline call), so the synthetic tests in ``Preprocess/tests/test_n1_chance_match.py`` can check each count
against a hand-made answer.  The pipeline stays unchanged and is run by ``n1_chance_match.py``.

Why the shifted run is made from the raw folder and not inside the pipeline: the definition says "AllWISE and 2MASS coordinates moved in OPPOSITE directions, optical and Gaia unchanged" (the 2.49.0
test of ``WORK_REPORT_2026-11-09.md`` section 2.2; moving both the same way lets a moved WISE row find the moved 2MASS row of the same star, the 2.48.0 error).  A copy of the raw folder with the two
catalogues' ``ra``/``dec`` (and their native copies) moved, followed by the unchanged stage 1, is exactly that and changes no code under measurement.

Reuses the counting of the first N1 measurement (``n1n3_lib``: groups, the pairs M, the strict ``>`` cut read from ``Preprocess/assoc_max_nsep.csv``) so that the real run and the shifted runs are
counted by the same function.
"""

from __future__ import annotations

import math
import os
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

import n1n3_lib as L

AW, TM = "AllWISE", "2MASS PSC"
ANCHORS = (AW, TM)
EDGE_ARCSEC = 30.0  # definition 1.1: only anchors whose (moved) position is inside radius - 30'' are counted
# (run name -> (shift in arcmin, position angle of the AllWISE move, position angle of the 2MASS move)); position angle 0 = north, 90 = east; the two catalogues always go opposite ways
RUNS = {
    "sh1_aw_N_tm_S": (1.0, 0.0, 180.0),
    "sh1_aw_S_tm_N": (1.0, 180.0, 0.0),
    "sh1_aw_E_tm_W": (1.0, 90.0, 270.0),
    "sh1_aw_W_tm_E": (1.0, 270.0, 90.0),
    "sh2_aw_N_tm_S": (2.0, 0.0, 180.0),  # the 2' sensitivity run (one run; north/south as the 2.49.0 test, which moved dec only)
}
MAIN_RUNS = ("sh1_aw_N_tm_S", "sh1_aw_S_tm_N", "sh1_aw_E_tm_W", "sh1_aw_W_tm_E")
SENS_RUN = "sh2_aw_N_tm_S"
POSITION_PAIRS = (("ra", "dec"), ("RAJ2000", "DEJ2000"), ("RA_pm", "DE_pm"))  # the position columns a raw AllWISE / 2MASS table can carry; every pair that exists is moved together
PSF_GROUP, EXT_GROUP, OTHER_GROUP, NOT_LS = "PSF/REX", "EXP/DEV/SER", "other", "not LS"
R_BRIGHT, R_FAINT, R_NONE = "r<22", "r>=22", "none"


# ---- sky ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
def offset_positions(ra, dec, arcsec: float, pa_deg: float):
    """Great-circle displacement of positions (deg) by ``arcsec`` along position angle ``pa_deg`` (0 north, 90 east).  Returns (ra, dec) in degrees, ra in [0, 360)."""
    if arcsec == 0:  # a zero displacement is the identity, exactly (the trigonometric round trip below would change the last digits)
        return np.asarray(ra, dtype=float) % 360.0, np.asarray(dec, dtype=float)
    a, d = np.radians(np.asarray(ra, dtype=float)), np.radians(np.asarray(dec, dtype=float))
    delta, theta = math.radians(arcsec / 3600.0), math.radians(pa_deg)
    sin_d2 = np.sin(d) * math.cos(delta) + np.cos(d) * math.sin(delta) * math.cos(theta)
    d2 = np.arcsin(np.clip(sin_d2, -1.0, 1.0))
    a2 = a + np.arctan2(math.sin(theta) * math.sin(delta) * np.cos(d), math.cos(delta) - np.sin(d) * np.sin(d2))
    return np.degrees(a2) % 360.0, np.degrees(d2)


def sep_arcsec(ra1, dec1, ra2, dec2):
    """Angular separation in arcseconds (haversine), vectorised."""
    a1, d1, a2, d2 = (np.radians(np.asarray(x, dtype=float)) for x in (ra1, dec1, ra2, dec2))
    h = np.sin((d2 - d1) / 2) ** 2 + np.cos(d1) * np.cos(d2) * np.sin((a2 - a1) / 2) ** 2
    return np.degrees(2 * np.arcsin(np.sqrt(np.clip(h, 0.0, 1.0)))) * 3600.0


# ---- the shifted raw folder -----------------------------------------------------------------------------------------------------------------------------------------------------------------------
def shift_raw_folder(src: Path, dst: Path, arcmin: float, pa_allwise: float, pa_2mass: float) -> dict:
    """``dst`` = a copy of the raw folder ``src`` in which every row whose ``catalog`` is ``AllWISE`` is moved ``arcmin`` along ``pa_allwise`` and every ``2MASS PSC`` row along ``pa_2mass``;
    all other files are symbolic links (optical, Gaia and the rest are NOT moved).  Cells are read and written as text, only the position cells of moved rows change.

    Returns ``{"n_moved": {"AllWISE": n, "2MASS PSC": n}, "files": [names]}``.  Rows without a usable position are left as they are (counted in ``n_unmoved``)."""
    dst.mkdir(parents=True, exist_ok=True)
    arcsec = arcmin * 60.0
    n_moved = {AW: 0, TM: 0}
    n_unmoved = 0
    files = []
    for f in sorted(src.iterdir()):
        target = dst / f.name
        if f.suffix != ".csv":
            os.symlink(f.resolve(), target)
            continue
        t = pd.read_csv(f, dtype=str, keep_default_na=False)
        cats = set(t["catalog"]) if "catalog" in t.columns else set()
        if not (cats & set(ANCHORS)):
            os.symlink(f.resolve(), target)
            continue
        for cat, pa in ((AW, pa_allwise), (TM, pa_2mass)):
            sel = (t["catalog"] == cat).to_numpy()
            if not sel.any():
                continue
            if "ra" not in t.columns or "dec" not in t.columns:
                raise ValueError(f"{f}: a {cat} table without 'ra' / 'dec' columns cannot be moved")
            for ra_c, dec_c in POSITION_PAIRS:
                if ra_c not in t.columns or dec_c not in t.columns:
                    continue
                ra = pd.to_numeric(t[ra_c], errors="coerce").to_numpy()
                dec = pd.to_numeric(t[dec_c], errors="coerce").to_numpy()
                ok = sel & np.isfinite(ra) & np.isfinite(dec)
                if (ra_c, dec_c) == POSITION_PAIRS[0]:
                    n_moved[cat] += int(ok.sum())
                    n_unmoved += int((sel & ~ok).sum())
                if not ok.any():
                    continue
                new_ra, new_dec = offset_positions(ra[ok], dec[ok], arcsec, pa)
                t.loc[ok, ra_c] = [repr(float(x)) for x in new_ra]
                t.loc[ok, dec_c] = [repr(float(x)) for x in new_dec]
        t.to_csv(target, index=False)
        files.append(f.name)
    return {"n_moved": n_moved, "n_unmoved": n_unmoved, "files": files}


# ---- optical row strata ----------------------------------------------------------------------------------------------------------------------------------------------------------------------
def ls_type_group(t) -> str:
    """The LS morphological types of the definition: PSF and REX (compact), EXP / DEV / SER (extended), anything else (DUP, empty) 'other'."""
    t = "" if not isinstance(t, str) else t.strip().upper()
    if t in ("PSF", "REX"):
        return PSF_GROUP
    if t in ("EXP", "DEV", "SER"):
        return EXT_GROUP
    return OTHER_GROUP


def ls_r_stratum(flux_r) -> str:
    """LS r from the nanomaggies exactly as ``Preprocess/units.py`` (``22.5 - 2.5 log10 f`` for ``f > 0``, else missing): ``r<22``, ``r>=22``, ``none``."""
    try:
        f = float(flux_r)
    except (TypeError, ValueError):
        return R_NONE
    if not np.isfinite(f) or f <= 0.0:
        return R_NONE
    return R_BRIGHT if 22.5 - 2.5 * math.log10(f) < 22.0 else R_FAINT


def read_ls_info(raw_dir: Path) -> pd.DataFrame:
    """``catalog_object_id`` -> LS ``type`` and ``flux_r`` of the cone's LS raw table (the first ``desi_legacy_*.csv``); empty frame if there is none.  Text keys."""
    files = sorted(Path(raw_dir).glob("desi_legacy_*.csv"))
    if not files:
        return pd.DataFrame(columns=["catalog_object_id", "ls_type", "ls_flux_r"])
    t = pd.read_csv(files[0], usecols=lambda c: c in ("catalog_object_id", "type", "flux_r"), dtype=str, keep_default_na=False)
    for c in ("type", "flux_r"):
        if c not in t.columns:
            t[c] = ""
    t = t.rename(columns={"type": "ls_type", "flux_r": "ls_flux_r"}).drop_duplicates("catalog_object_id")
    return t[["catalog_object_id", "ls_type", "ls_flux_r"]]


def add_row_strata(pairs: pd.DataFrame, assoc: pd.DataFrame, ls: pd.DataFrame) -> pd.DataFrame:
    """Columns ``opt_catalog`` (LS / SDSS / PS1), ``type_group``, ``r_stratum``, ``ls_type`` on the pair rows: LS rows from the LS table (join on ``catalog_object_id`` read from the stage-1 table by
    ``detection_id``), SDSS and PS1 rows are ``not LS``."""
    ids = assoc[["detection_id", "catalog_object_id"]].drop_duplicates("detection_id")
    p = pairs.merge(ids, on="detection_id", how="left").merge(ls, on="catalog_object_id", how="left")
    is_ls = p.catalog == "DESI Legacy Surveys DR10"
    p["opt_catalog"] = p.catalog.map({"DESI Legacy Surveys DR10": "LS", "SDSS DR18 PhotoObj": "SDSS", "Pan-STARRS1 DR2 MeanObject": "PS1"})
    p["ls_type"] = np.where(is_ls, p.ls_type.fillna("").astype(str).str.upper(), "")
    p["type_group"] = np.where(is_ls, [ls_type_group(x) for x in p.ls_type], NOT_LS)
    p["r_stratum"] = np.where(is_ls, [ls_r_stratum(x) for x in p.ls_flux_r], NOT_LS)
    return p.drop(columns=["ls_flux_r"])


# ---- anchors and pairs of one stage-1 table -----------------------------------------------------------------------------------------------------------------------------------------
def anchor_frame(assoc: pd.DataFrame, ra0: float, dec0: float, radius_arcmin: float, edge_arcsec: float = EDGE_ARCSEC) -> pd.DataFrame:
    """One row per stage-1 group whose anchor is AllWISE or 2MASS PSC: ``object_id``, ``anchor``, ``sep_centre_arcsec`` (the anchor position to the cone centre) and ``in_edge``
    (``sep_centre <= radius - edge``; the anchor position is the one in the table the run made, so a shifted run is judged at the SHIFTED position)."""
    groups = L.groups_table(assoc)
    pos = assoc.groupby("object_id", sort=False).agg(object_ra=("object_ra", "first"), object_dec=("object_dec", "first")).reset_index()
    a = groups[groups.anchor.isin(ANCHORS)][["object_id", "anchor"]].merge(pos, on="object_id", how="left")
    a["sep_centre_arcsec"] = sep_arcsec(ra0, dec0, a.object_ra.astype(float), a.object_dec.astype(float))
    a["in_edge"] = a.sep_centre_arcsec <= (radius_arcmin * 60.0 - edge_arcsec)
    return a[["object_id", "anchor", "sep_centre_arcsec", "in_edge"]].reset_index(drop=True)


def pair_frame(assoc: pd.DataFrame, thresholds: dict, ls: pd.DataFrame) -> pd.DataFrame:
    """The pairs of the definition (S in a shifted run, M in the real run): matched optical rows inside groups anchored on AllWISE / 2MASS PSC, with ``out`` (``normalized_separation`` > the anchor
    catalogue's ``max_nsep``, strict) and the row strata."""
    groups = L.groups_table(assoc)
    m = L.m_rows(assoc, thresholds, groups)
    return add_row_strata(m, assoc, ls)


def per_anchor(anchors: pd.DataFrame, pairs: pd.DataFrame) -> pd.DataFrame:
    """The anchor table with, per anchor: ``n_pairs``, ``n_out`` and ``has_psf_in`` (a matched LS row of type PSF inside the cut: the anchors the sensitivity of the definition drops)."""
    p = pairs.assign(_psf_in=(pairs.ls_type == "PSF") & ~pairs.out)
    g = p.groupby("object_id").agg(n_pairs=("out", "size"), n_out=("out", "sum"), has_psf_in=("_psf_in", "any")).reset_index()
    a = anchors.merge(g, on="object_id", how="left")
    a["n_pairs"] = a.n_pairs.fillna(0).astype(int)
    a["n_out"] = a.n_out.fillna(0).astype(int)
    a["has_psf_in"] = a.has_psf_in.fillna(False).astype(bool)
    return a


# ---- ratios ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
def ratio(num: float, a_num: float, den: float, a_den: float) -> float:
    """``(num / a_num) / (den / a_den)``, NaN when a denominator is zero (the definition's f = (S / A_shift) / (M / A_real); it is NOT clipped at 1)."""
    if not a_num or not a_den or not den:
        return float("nan")
    return (num / a_num) / (den / a_den)


def quantiles(x, qs=(0, 5, 25, 50, 75, 95, 100)) -> dict:
    x = np.asarray(pd.to_numeric(pd.Series(x), errors="coerce").dropna(), dtype=float)
    if not len(x):
        return {f"q{q}": float("nan") for q in qs}
    return {f"q{q}": float(np.percentile(x, q)) for q in qs}


# North Galactic pole in J2000 equatorial coordinates, ESA 1997, The Hipparcos and Tycho Catalogues (ESA SP-1200) vol. 1, sect. 1.5.3: alpha = 192.85948 deg, delta = +27.12825 deg
# (the pole of the Galactic plane is all that the latitude needs; the values astropy's ``Galactic`` frame uses).  Used only to say how far from the plane the cones of a group lie.
NGP_RA_DEG, NGP_DEC_DEG = 192.85948, 27.12825


def galactic_latitude(ra_deg, dec_deg):
    """Galactic latitude b (deg) of J2000 equatorial positions: sin b = sin(dec) sin(dec_NGP) + cos(dec) cos(dec_NGP) cos(ra - ra_NGP)."""
    a, d = np.radians(np.asarray(ra_deg, dtype=float)), np.radians(np.asarray(dec_deg, dtype=float))
    a0, d0 = math.radians(NGP_RA_DEG), math.radians(NGP_DEC_DEG)
    return np.degrees(np.arcsin(np.clip(np.sin(d) * math.sin(d0) + np.cos(d) * math.cos(d0) * np.cos(a - a0), -1.0, 1.0)))


def scope_mask(df: pd.DataFrame, scope: dict) -> pd.Series:
    """Rows of ``df`` inside a scope ``{column: value}`` (an empty scope is every row); columns missing from ``df`` make the scope empty."""
    m = pd.Series(True, index=df.index)
    for k, v in scope.items():
        m &= (df[k] == v) if k in df.columns else False
    return m


CELL_COLS = ("A", "S_in", "S_out", "A_with_out")


def cell_table(anchors: pd.DataFrame, pairs: pd.DataFrame, scope: dict, drop_psf_in_anchors: bool = False) -> pd.DataFrame:
    """Per cone the counts one f needs from ONE run (``anchors`` = ``per_anchor`` rows, ``pairs`` = ``pair_frame`` rows, both with a ``cone`` column; ``object_id`` is only unique inside a cone):
    ``A`` anchors inside the edge, ``S_in`` / ``S_out`` pair rows of those anchors (inside / outside the cut), ``A_with_out`` anchors with at least one out pair.

    ``scope``: key ``anchor`` restricts the anchors AND the pairs to that anchor catalogue; keys ``type_group`` / ``r_stratum`` / ``opt_catalog`` restrict the pairs only (the anchor count stays the
    whole set of anchors: the definition's A is the number of anchors, not of anchors of a stratum).  ``drop_psf_in_anchors``: the sensitivity of the definition (anchors that have a PSF LS row
    inside the cut are left out, with their pairs)."""
    a_scope = {k: v for k, v in scope.items() if k == "anchor"}
    a = anchors[scope_mask(anchors, a_scope) & anchors.in_edge.astype(bool)]
    if drop_psf_in_anchors:
        a = a[~a.has_psf_in.astype(bool)]
    keys = a[["cone", "object_id"]]
    p = pairs[scope_mask(pairs, scope)].merge(keys, on=["cone", "object_id"], how="inner")
    out = p.out.astype(bool)
    t = pd.DataFrame({"A": a.groupby("cone").size(), "S_in": p[~out].groupby("cone").size(), "S_out": p[out].groupby("cone").size(), "A_with_out": p[out].groupby("cone").object_id.nunique()})
    return t.reindex(sorted(set(anchors.cone) | set(pairs.cone))).fillna(0).astype(int)[list(CELL_COLS)]


def cell_counts(anchors: pd.DataFrame, pairs: pd.DataFrame, scope: dict, drop_psf_in_anchors: bool = False) -> dict:
    """The sums of ``cell_table`` over cones."""
    t = cell_table(anchors, pairs, scope, drop_psf_in_anchors)
    return {c: int(t[c].sum()) for c in CELL_COLS}


def f_values(shift: dict, real: dict) -> dict:
    """The three ratios of the definition from the counts of a shifted run (``S_in``, ``S_out``, ``A``, ``A_with_out``) and of the real run (the same keys, its pairs are M).
    ``f_in`` and ``f_out`` per anchor (S / A_shift) / (M / A_real); ``f_out_anchor`` the same with 'anchors that have an out pair' in place of pair rows (the per-object unit at stage-1 group level)."""
    return dict(
        f_in=ratio(shift["S_in"], shift["A"], real["S_in"], real["A"]),
        f_out=ratio(shift["S_out"], shift["A"], real["S_out"], real["A"]),
        f_out_anchor=ratio(shift["A_with_out"], shift["A"], real["A_with_out"], real["A"]),
    )


def bootstrap_ci(real: np.ndarray, shifts: list, n_boot: int = 2000, seed: int = 20261217, level: float = 95.0) -> dict:
    """Cone bootstrap of the f's.  ``real`` = array (n_cones, 4) of ``CELL_COLS`` of the real run; ``shifts`` = list of such arrays, one per shifted run of the MAIN set (the same cone order).
    Each resample draws cones with replacement (the same cones for the real run and every shifted run), sums the four columns and computes the f's per run, then the mean over runs (the
    reported estimate is the mean over the main runs).  Returns ``{f_in|f_out|f_out_anchor: {lo, hi, n_nan}}``, percentile interval over the resamples that have a defined value."""
    n = real.shape[0]
    if n == 0:
        return {k: dict(lo=float("nan"), hi=float("nan"), n_nan=n_boot) for k in ("f_in", "f_out", "f_out_anchor")}
    rng = np.random.default_rng(seed)
    w = rng.multinomial(n, np.full(n, 1.0 / n), size=n_boot).astype(float)  # (B, n) counts of each cone
    rt = w @ real.astype(float)
    ts = [w @ s.astype(float) for s in shifts]

    def ratio_v(sn, an, rn, ar):
        with np.errstate(divide="ignore", invalid="ignore"):
            v = (sn / an) / (rn / ar)
        return np.where((an > 0) & (ar > 0) & (rn > 0), v, np.nan)

    res = {}
    lo_q, hi_q = (100.0 - level) / 2.0, 100.0 - (100.0 - level) / 2.0
    for name, (si, ri) in dict(f_in=(1, 1), f_out=(2, 2), f_out_anchor=(3, 3)).items():
        per_run = np.stack([ratio_v(t[:, si], t[:, 0], rt[:, ri], rt[:, 0]) for t in ts], axis=1)  # (B, runs)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)  # a resample in which no run has a defined f: mean of an empty slice, NaN by intention
            m = np.nanmean(per_run, axis=1) if len(ts) else np.full(n_boot, np.nan)
        ok = np.isfinite(m)
        res[name] = dict(lo=float(np.percentile(m[ok], lo_q)) if ok.any() else float("nan"), hi=float(np.percentile(m[ok], hi_q)) if ok.any() else float("nan"), n_nan=int((~ok).sum()))
    return res
