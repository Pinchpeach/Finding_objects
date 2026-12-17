"""N1 chance-match measurement (how much of the out-of-cut pairs on the anchor path is chance): the counting functions.

Definition: ``PREREG_DRAFT_N1_CHANCE_MATCH_2026-12-17.md`` on the research-direction branch (9th edition: file blob ``d2a3fa97``, branch commit ``849d7e2``; the slot correction is its section 1.2a); how this tool
reads it: ``OPERATIONAL_DEFINITIONS_N1_CHANCE.md`` next to this file.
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
# The slot correction (7th to 9th edition of the definition, section 1.2a; request of the evaluation session, 2026-12-17, before any value).  One stage-1 group takes ONE row per non-annotation
# catalogue: a detection whose catalogue the group already holds is not added (``Preprocess/01_source_association.py`` line 497, ``det["catalog"] in group["catalogs"]`` -> ``continue``).  So in
# the real run an anchor that already holds an in-cut row of catalogue c cannot also hold an out-of-cut row of c; in a shifted run an in-cut chance row of c takes the slot just the same.  The two runs
# hold different shares of their slots (``q_c``, ``in_cut_share``), and dividing by ALL anchors on both sides (f_out) ignores that: it is biased upward when the real run holds the larger share.  The
# corrected estimator counts the FREE slots on both sides (``A_free_c``: no matched in-cut row of c; 9th edition, symmetric): the rate per free shifted slot times the free real slots.  c runs over the
# three optical catalogues of the definition (the ``opt_catalog`` labels of ``add_row_strata``).
OPT_CATALOGS = ("LS", "SDSS", "PS1")
SLOT_COLS = tuple(f"{k}_{c}" for k in ("S_out", "A_with_out", "A_free") for c in OPT_CATALOGS)  # per catalogue: out pairs, anchors with an out pair of c, anchors whose slot of c holds no in-cut row
# Counts that are only REPORTED (no estimator uses them; 9th edition, evaluation session's request 2026-12-17): ``A_out_multi`` = anchors with out pairs of two or more optical catalogues (the size of the
# double count of the per-anchor star estimator, which sums the catalogues); ``slot_multi_rows`` = (anchor, catalogue) cases that hold two or more matched rows of the catalogue, in or out of the cut: the
# premise of the slot reading ("one row per catalogue per group", ``01_source_association.py`` line 497) predicts 0 in every run, so a non-zero value would be a fact against the reading.
EXTRA_COLS = ("A_out_multi", "slot_multi_rows")
ALL_COLS = CELL_COLS + SLOT_COLS + EXTRA_COLS  # the columns of ``cell_table`` and the width of the arrays of ``bootstrap_ci``
ESTIMATORS = ("f_in", "f_out", "f_out_anchor", "f_out_star", "f_out_anchor_star")  # the star ones are the slot-corrected f_out (per pair) and f_out_anchor (per anchor with an out pair); f_in has no star (see ``f_values``)


def cell_table(anchors: pd.DataFrame, pairs: pd.DataFrame, scope: dict, drop_psf_in_anchors: bool = False) -> pd.DataFrame:
    """Per cone the counts the f's need from ONE run (``anchors`` = ``per_anchor`` rows, ``pairs`` = ``pair_frame`` rows, both with a ``cone`` column; ``object_id`` is only unique inside a cone):
    ``A`` anchors inside the edge, ``S_in`` / ``S_out`` pair rows of those anchors (inside / outside the cut), ``A_with_out`` anchors with at least one out pair; per optical catalogue c (``SLOT_COLS``):
    ``S_out_c`` out pairs of c, ``A_with_out_c`` anchors with an out pair of c, ``A_free_c`` anchors without a matched IN-cut row of c (the free slots of the slot correction); and the reported-only
    counts of ``EXTRA_COLS`` (``A_out_multi``: anchors with out pairs of two or more catalogues; ``slot_multi_rows``: (anchor, catalogue) cases with two or more matched rows, whatever the cut or the stratum).

    ``scope``: key ``anchor`` restricts the anchors AND the pairs to that anchor catalogue; keys ``type_group`` / ``r_stratum`` / ``opt_catalog`` restrict the pairs only (the anchor count stays the
    whole set of anchors: the definition's A is the number of anchors, not of anchors of a stratum; likewise ``A_free_c`` is counted over the anchors of the anchor scope with ALL their in-cut rows,
    whatever the stratum: a slot is taken by a row of any stratum).  ``drop_psf_in_anchors``: the sensitivity of the definition (anchors that have a PSF LS row inside the cut are left out, with their pairs)."""
    if not pairs.opt_catalog.isin(OPT_CATALOGS).all():  # a pair of another catalogue would drop out of the per-catalogue sums without a trace
        raise ValueError(f"pair rows with an optical catalogue outside {OPT_CATALOGS}: {sorted(set(pairs.opt_catalog[~pairs.opt_catalog.isin(OPT_CATALOGS)].astype(str)))}")
    a_scope = {k: v for k, v in scope.items() if k == "anchor"}
    a = anchors[scope_mask(anchors, a_scope) & anchors.in_edge.astype(bool)]
    if drop_psf_in_anchors:
        a = a[~a.has_psf_in.astype(bool)]
    keys = a[["cone", "object_id"]]
    p = pairs[scope_mask(pairs, scope)].merge(keys, on=["cone", "object_id"], how="inner")
    out = p.out.astype(bool)
    every = pairs[scope_mask(pairs, a_scope)].merge(keys, on=["cone", "object_id"], how="inner")  # every matched row of the anchors in the anchor scope, whatever the stratum
    held = every[~every.out.astype(bool)]  # the in-cut rows: each holds the slot of its catalogue in its group
    n_cat_out = p[out].groupby(["cone", "object_id"]).opt_catalog.nunique()  # catalogues with an out pair, per anchor
    n_rows = every.groupby(["cone", "object_id", "opt_catalog"]).size()  # matched rows per (anchor, catalogue)
    cols = {"A": a.groupby("cone").size(), "S_in": p[~out].groupby("cone").size(), "S_out": p[out].groupby("cone").size(), "A_with_out": p[out].groupby("cone").object_id.nunique(),
            "A_out_multi": n_cat_out[n_cat_out >= 2].groupby(level="cone").size(), "slot_multi_rows": n_rows[n_rows >= 2].groupby(level="cone").size()}  # fmt: skip
    for c in OPT_CATALOGS:
        cols[f"S_out_{c}"] = p[out & (p.opt_catalog == c)].groupby("cone").size()
        cols[f"A_with_out_{c}"] = p[out & (p.opt_catalog == c)].groupby("cone").object_id.nunique()
        cols[f"_held_{c}"] = held[held.opt_catalog == c].groupby("cone").object_id.nunique()
    t = pd.DataFrame(cols).reindex(sorted(set(anchors.cone) | set(pairs.cone))).fillna(0).astype(int)
    for c in OPT_CATALOGS:
        t[f"A_free_{c}"] = t.A - t.pop(f"_held_{c}")
    return t[list(ALL_COLS)]


def cell_counts(anchors: pd.DataFrame, pairs: pd.DataFrame, scope: dict, drop_psf_in_anchors: bool = False) -> dict:
    """The sums of ``cell_table`` over cones."""
    t = cell_table(anchors, pairs, scope, drop_psf_in_anchors)
    return {c: int(t[c].sum()) for c in ALL_COLS}


def slot_expected(shift: dict, real: dict, num: str = "S_out") -> float:
    """E = sum over the optical catalogues c of ``(shift[num_c] / shift[A_free_c]) * real[A_free_c]``: the number of chance out-of-cut rows (``num`` = ``S_out``) or of anchors with a chance out-of-cut
    row (``num`` = ``A_with_out``) that the per-free-slot rate of the shifted run gives on the real anchors whose slot of c is free.  Both sides count a free slot the same way (no matched in-cut row of
    c; definition 1.2a, 9th edition): a shifted anchor whose slot of c holds an in-cut chance row cannot take an out-of-cut row of c either, so dividing by all shifted anchors would lower the rate by
    ``1 - q_c`` (``in_cut_share``).  Summed catalogue by catalogue (the slots of LS, SDSS and PS1 are separate); NaN when the shifted run has no free slot of one of them (the rate is undefined).
    For ``A_with_out`` the sum over c counts an anchor with out pairs of two catalogues twice (its size is the reported ``A_out_multi``)."""
    terms = []
    for c in OPT_CATALOGS:
        free = shift[f"A_free_{c}"]
        if not free:
            return float("nan")
        terms.append(shift[f"{num}_{c}"] / free * real[f"A_free_{c}"])
    return float(sum(terms))


def in_cut_share(counts: dict, c: str) -> float:
    """q_c = ``1 - A_free_c / A``: the share of the anchors whose slot of catalogue c holds a matched in-cut row (NaN without anchors).  Reported for the shifted runs (and the real run beside them)."""
    return float("nan") if not counts["A"] else 1.0 - counts[f"A_free_{c}"] / counts["A"]


def slot_ratio(shift: dict, real: dict, num: str = "S_out") -> float:
    """``slot_expected / real[num]``: the slot-corrected f_out* (``num`` = ``S_out``: M_out in the denominator) or f_out_anchor* (``num`` = ``A_with_out``).  NaN when a denominator is zero."""
    e = slot_expected(shift, real, num)
    if not real[num] or math.isnan(e):
        return float("nan")
    return e / real[num]


def f_values(shift: dict, real: dict) -> dict:
    """The ratios of the definition from the counts (``ALL_COLS`` keys) of a shifted run and of the real run (its pairs are M).
    ``f_in`` and ``f_out`` per anchor (S / A_shift) / (M / A_real); ``f_out_anchor`` the same with 'anchors that have an out pair' in place of pair rows (the per-object unit at stage-1 group level).
    ``f_out_star`` / ``f_out_anchor_star``: the slot-corrected versions (``slot_ratio``; both A_shift and A_real are replaced by the free slots per catalogue); the reading rule of the definition uses ``f_out_star``.
    There is no ``f_in_star``: ``A_free_c`` is defined by the ABSENCE of an in-cut row of c, so the in-cut pairs of the real run in the free slots are zero by construction and the same correction has no meaning."""
    return dict(
        f_in=ratio(shift["S_in"], shift["A"], real["S_in"], real["A"]),
        f_out=ratio(shift["S_out"], shift["A"], real["S_out"], real["A"]),
        f_out_anchor=ratio(shift["A_with_out"], shift["A"], real["A_with_out"], real["A"]),
        f_out_star=slot_ratio(shift, real, "S_out"),
        f_out_anchor_star=slot_ratio(shift, real, "A_with_out"),
    )


def bootstrap_ci(real: np.ndarray, shifts: list, n_boot: int = 2000, seed: int = 20261217, level: float = 95.0) -> dict:
    """Cone bootstrap of the f's.  ``real`` = array (n_cones, len(ALL_COLS)) of ``ALL_COLS`` of the real run; ``shifts`` = list of such arrays, one per shifted run of the MAIN set (the same cone order).
    Each resample draws cones with replacement (the same cones for the real run and every shifted run), sums the columns and computes the f's per run, then the mean over runs (the
    reported estimate is the mean over the main runs).  Returns ``{f_in|f_out|f_out_anchor|f_out_star|f_out_anchor_star: {lo, hi, n_nan}}``, percentile interval over the resamples that have a defined value."""
    for x in (real, *shifts):
        if x.ndim != 2 or x.shape[1] != len(ALL_COLS):
            raise ValueError(f"the cell arrays need {len(ALL_COLS)} columns ({ALL_COLS}); got shape {x.shape}")
    n = real.shape[0]
    if n == 0:
        return {k: dict(lo=float("nan"), hi=float("nan"), n_nan=n_boot) for k in ESTIMATORS}
    ix = {c: i for i, c in enumerate(ALL_COLS)}
    rng = np.random.default_rng(seed)
    w = rng.multinomial(n, np.full(n, 1.0 / n), size=n_boot).astype(float)  # (B, n) counts of each cone
    rt = w @ real.astype(float)
    ts = [w @ s.astype(float) for s in shifts]

    def ratio_v(t, col):
        sn, an, rn, ar = t[:, ix[col]], t[:, ix["A"]], rt[:, ix[col]], rt[:, ix["A"]]
        with np.errstate(divide="ignore", invalid="ignore"):
            v = (sn / an) / (rn / ar)
        return np.where((an > 0) & (ar > 0) & (rn > 0), v, np.nan)

    def slot_v(t, num):
        rn = rt[:, ix[num]]
        ok = rn > 0
        for c in OPT_CATALOGS:
            ok = ok & (t[:, ix[f"A_free_{c}"]] > 0)
        with np.errstate(divide="ignore", invalid="ignore"):
            e = sum(t[:, ix[f"{num}_{c}"]] / t[:, ix[f"A_free_{c}"]] * rt[:, ix[f"A_free_{c}"]] for c in OPT_CATALOGS)
            v = e / rn
        return np.where(ok, v, np.nan)

    per_estimator = dict(f_in=lambda t: ratio_v(t, "S_in"), f_out=lambda t: ratio_v(t, "S_out"), f_out_anchor=lambda t: ratio_v(t, "A_with_out"),
                         f_out_star=lambda t: slot_v(t, "S_out"), f_out_anchor_star=lambda t: slot_v(t, "A_with_out"))  # fmt: skip
    res = {}
    lo_q, hi_q = (100.0 - level) / 2.0, 100.0 - (100.0 - level) / 2.0
    for name in ESTIMATORS:
        per_run = np.stack([per_estimator[name](t) for t in ts], axis=1)  # (B, runs)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)  # a resample in which no run has a defined f: mean of an empty slice, NaN by intention
            m = np.nanmean(per_run, axis=1) if len(ts) else np.full(n_boot, np.nan)
        ok = np.isfinite(m)
        res[name] = dict(lo=float(np.percentile(m[ok], lo_q)) if ok.any() else float("nan"), hi=float(np.percentile(m[ok], hi_q)) if ok.any() else float("nan"), n_nan=int((~ok).sum()))
    return res
