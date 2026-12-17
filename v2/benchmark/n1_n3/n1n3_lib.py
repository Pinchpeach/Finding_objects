"""N1 (association cut missing on the anchor path) and N3 (2MASS upper limits read as measurements): the counting functions.

Definition: ``v2/MEASURE_DRAFT_N1_N3_2026-12-17.md`` on the research-direction branch (4th edition ``a7f64f26``); how this tool reads it: ``OPERATIONAL_DEFINITIONS.md`` next to this file.
Everything here is a pure function of tables (no file, no network), so the synthetic tests in ``Preprocess/tests/test_n1_n3_measure.py`` can check each count against a hand-made answer.

Why pure functions on slim tables (and not counting inside the pipeline): the pipeline is the thing under measurement; it runs unchanged (one child process per cone, see ``n1n3_measure.py``),
and the numbers are read from its stage-1 table (``source_association.csv``) and its final table (``classified_objects.csv``) afterwards.  A counter inside the pipeline would be a change of the code
under measurement, and the definition says no code change.

The literature behind the two cuts and the 2MASS quality flag is in the definition document (Stern et al. 2012 for the AllWISE rule, the 2MASS Explanatory Supplement for ``Qflg``); nothing here
chooses a threshold: the two association thresholds are READ from ``Preprocess/assoc_max_nsep.csv`` (the file the pipeline reads).
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

OPTICAL_CATALOGS = ("DESI Legacy Surveys DR10", "SDSS DR18 PhotoObj", "Pan-STARRS1 DR2 MeanObject")  # definition N1: "광학 행 (LS DR10, SDSS, PS1)"; the stage-1 catalogue names
ANCHOR_CATALOGS = ("AllWISE", "2MASS PSC")  # definition N1: G_A = groups whose anchor is one of these
GAIA = "Gaia DR3"
BANDS = ("J", "H", "K")  # 2MASS PSC columns Jmag / Hmag / Kmag; the Qflg letters come in this order
QFLG_STATES = ("U", "X", "F", "E")  # U upper limit (4'' aperture, 95 %); X no valid brightness estimate; F error not reliable; E poor fit (2MASS Explanatory Supplement, definition N3 report 1)
LS_R_STRATA = ((-np.inf, 20.0, "r<20"), (20.0, 21.0, "20<=r<21"), (21.0, 22.0, "21<=r<22"), (22.0, 23.0, "22<=r<23"), (23.0, np.inf, "r>=23"))
J_BINS = ((-np.inf, 14.0, "J<14"), (14.0, 15.0, "14<=J<15"), (15.0, 16.0, "15<=J<16"), (16.0, 17.0, "16<=J<17"), (17.0, np.inf, "J>=17"))


def load_max_nsep(path: Path) -> dict:
    """``catalog -> max_nsep`` from ``assoc_max_nsep.csv`` (the file ``01_source_association.py`` reads, with the same columns)."""
    t = pd.read_csv(path)
    return t.set_index("catalog").max_nsep.astype(float).to_dict()


# ---- sky ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
_RA_NGP, _DEC_NGP, _L_NCP = math.radians(192.85948), math.radians(27.12825), math.radians(122.93192)  # IAU 1958 galactic pole, J2000 (Hipparcos documentation)


def galactic(ra_deg: float, dec_deg: float) -> tuple[float, float]:
    """(l, b) in degrees of a J2000 position.  The rotation of the Hipparcos documentation (Vol. 1, sect. 1.5.3); no astropy so the tool imports nothing that could open a socket."""
    a, d = math.radians(ra_deg), math.radians(dec_deg)
    sin_b = math.sin(d) * math.sin(_DEC_NGP) + math.cos(d) * math.cos(_DEC_NGP) * math.cos(a - _RA_NGP)
    b = math.asin(max(-1.0, min(1.0, sin_b)))
    y = math.cos(d) * math.sin(a - _RA_NGP)
    x = math.sin(d) * math.cos(_DEC_NGP) - math.cos(d) * math.sin(_DEC_NGP) * math.cos(a - _RA_NGP)
    l = (_L_NCP - math.atan2(y, x)) % (2 * math.pi)
    return math.degrees(l), math.degrees(b)


def b_stratum(b: float) -> str:
    """The |b| strata of the definition (N1 report 1): < 20, 20-40, >= 40 degrees."""
    ab = abs(b)
    return "|b|<20" if ab < 20.0 else ("20<=|b|<40" if ab < 40.0 else "|b|>=40")


def bin_label(value: float, bins) -> str:
    if value is None or not np.isfinite(value):
        return "missing"
    for lo, hi, name in bins:
        if lo <= value < hi:
            return name
    return "missing"


# ---- N1 -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
def groups_table(assoc: pd.DataFrame) -> pd.DataFrame:
    """One row per stage-1 object: its anchor catalogue (``object_anchor_catalog``), whether a Gaia row is among its members, the number of its members.

    ``assoc`` = ``source_association.csv`` (columns used: object_id, catalog, object_anchor_catalog)."""
    g = assoc.groupby("object_id", sort=False)
    out = pd.DataFrame({"anchor": g.object_anchor_catalog.first(), "n_members": g.size(), "has_gaia": g.catalog.agg(lambda s: bool((s == GAIA).any()))})
    return out.reset_index()


def m_rows(assoc: pd.DataFrame, thresholds: dict, groups: pd.DataFrame | None = None) -> pd.DataFrame:
    """The pairs M of the definition: matched optical rows inside groups whose anchor is AllWISE or 2MASS PSC, with the cut they would have met from the anchor's side.

    ``out`` = ``normalized_separation`` > the ``max_nsep`` of the ANCHOR's catalogue (AllWISE 1.75, 2MASS PSC 2.5: the keys of ``assoc_max_nsep.csv``).  A matched row without a separation
    (it does not happen in the stage-1 table; counted by ``n_missing_nsep`` of the caller) is not ``out``."""
    groups = groups_table(assoc) if groups is None else groups
    ga = groups[groups.anchor.isin(ANCHOR_CATALOGS)][["object_id", "anchor", "has_gaia"]]
    m = assoc[(assoc.association_status == "matched") & assoc.catalog.isin(OPTICAL_CATALOGS)].merge(ga, on="object_id", how="inner")
    m = m.assign(threshold=m.anchor.map(thresholds).astype(float))
    nsep = pd.to_numeric(m.normalized_separation, errors="coerce")
    m = m.assign(normalized_separation=nsep, out=(nsep > m.threshold).fillna(False))
    keep = [c for c in ("object_id", "detection_id", "catalog", "anchor", "has_gaia", "normalized_separation", "match_separation_arcsec", "threshold", "out") if c in m.columns]
    return m[keep].reset_index(drop=True)


def n1_counts(objs: pd.DataFrame, groups: pd.DataFrame, m: pd.DataFrame) -> dict:
    """Per-cone counts for N1 report 1 and 2.  ``objs`` = the independent final objects (no parent) with ``object_id``."""
    top = objs[["object_id"]].merge(groups, on="object_id", how="left")
    in_ga = top.anchor.isin(ANCHOR_CATALOGS)
    m_top = m[m.object_id.isin(objs.object_id)]
    return {
        "n_objects": int(len(top)),
        "n_ga": int(in_ga.sum()),
        "n_ga_anchor_allwise": int((top.anchor == "AllWISE").sum()),
        "n_ga_anchor_2mass": int((top.anchor == "2MASS PSC").sum()),
        "n_ga_with_gaia": int((in_ga & top.has_gaia.fillna(False)).sum()),
        "n_ga_without_gaia": int((in_ga & ~top.has_gaia.fillna(False).astype(bool)).sum()),
        "n_m": int(len(m_top)),
        "n_m_out": int(m_top.out.sum()),
        "n_m_missing_nsep": int(m_top.normalized_separation.isna().sum()),  # matched rows without a separation (not M_out; expected 0)
        "n_m_rows_in_non_top_objects": int(len(m) - len(m_top)),
        "n_objects_with_m_out": int(m_top[m_top.out].object_id.nunique()),
        "n_objects_with_m": int(m_top.object_id.nunique()),
    }


# ---- N3 -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
def qflg_letter(q, band: str) -> str:
    """The Qflg letter of a band (J, H, K order); '' when the flag is missing or shorter than the position."""
    if not isinstance(q, str):
        return ""
    i = BANDS.index(band)
    return q[i] if len(q) > i else ""


def band_source(row, band: str) -> str:
    """Where a reading ``_num(row, '2mass_psc__<band>mag', 'allwise__<band>mag')`` gets its value from: 'psc' (the 2MASS PSC member), 'allwise' (the 2MASS value that rides on the AllWISE row), 'none'."""
    if _finite(row.get(f"2mass_psc__{band}mag")):
        return "psc"
    if _finite(row.get(f"allwise__{band}mag")):
        return "allwise"
    return "none"


def band_is_upper_limit(row, band: str) -> bool | None:
    """Is the value the code reads for this band an upper limit?  PSC member: ``Qflg`` letter U.  AllWISE-attached 2MASS value: the band's AllWISE error column is empty (definition N3).  None: no value."""
    src = band_source(row, band)
    if src == "psc":
        return qflg_letter(row.get("2mass_psc__Qflg"), band) == "U"
    if src == "allwise":
        return not _finite(row.get(f"allwise__e_{band}mag"))
    return None


def _finite(v) -> bool:
    try:
        return v is not None and np.isfinite(float(v))
    except (TypeError, ValueError):
        return False


def n3_frame(objs: pd.DataFrame) -> pd.DataFrame:
    """Per object and band the columns of the N3 counts.

    ``psc_row``                a 2MASS PSC member exists (its ``Qflg`` has three letters): the rows of report 1, the PSC path;
    ``<b>_psc_letter/_psc_u/_psc_err_empty/_x/_f/_e``   the PSC member's letter, "letter is U", "PSC error column empty", letters X, F, E: counted over ALL PSC rows, whether or not the band has a magnitude
                               (a band with letter X has NO magnitude, so counting it only among rows with a magnitude would count none);
    ``<b>_src/_mag/_u``        what the classifier code READS (first finite of ``2mass_psc__<b>mag``, ``allwise__<b>mag``): its source, its value, and whether that value is an upper limit (PSC letter U; AllWISE error empty): the T of the definition.

    Vectorised twin of ``band_source`` / ``band_is_upper_limit`` (the tests compare the two on the same rows)."""
    out = pd.DataFrame(index=objs.index)
    q = objs["2mass_psc__Qflg"] if "2mass_psc__Qflg" in objs else pd.Series("", index=objs.index, dtype=object)
    out["psc_row"] = q.map(lambda s: isinstance(s, str) and len(s) >= 3).astype(bool)
    nan = pd.Series(np.nan, index=objs.index)
    num = lambda name: pd.to_numeric(objs[name], errors="coerce") if name in objs else nan
    for i, b in enumerate(BANDS):
        psc, aw = num(f"2mass_psc__{b}mag"), num(f"allwise__{b}mag")
        e_psc, e_aw = num(f"2mass_psc__e_{b}mag"), num(f"allwise__e_{b}mag")
        letter = q.map(lambda s: s[i] if isinstance(s, str) and len(s) > i else "")
        src = np.where(psc.notna(), "psc", np.where(aw.notna(), "allwise", "none"))
        out[f"{b}_src"] = src
        out[f"{b}_mag"] = psc.where(psc.notna(), aw)
        out[f"{b}_psc_letter"] = letter
        out[f"{b}_psc_u"] = (out.psc_row & (letter == "U")).astype(bool)
        out[f"{b}_psc_err_empty"] = (out.psc_row & e_psc.isna()).astype(bool)
        out[f"{b}_u"] = np.where(src == "psc", letter == "U", np.where(src == "allwise", e_aw.isna(), False)).astype(bool)
        for st in "XFE":
            out[f"{b}_{st.lower()}"] = (out.psc_row & (letter == st)).astype(bool)
    return out


def n3_report1(frame: pd.DataFrame) -> pd.DataFrame:
    """Band-wise rates (definition N3 report 1), the PSC path and the AllWISE path apart.  One row per (path, band).

    PSC path: all PSC rows (letters U, X, F, E; the PSC error column empty; the two definitions of "upper limit" against each other).
    AllWISE path: the objects whose value for the band comes from the AllWISE columns (no PSC magnitude); upper limit = AllWISE error empty."""
    rows = []
    for b in BANDS:
        s = frame[frame.psc_row]
        rows.append(dict(path="psc", band=b, n_rows=len(s), n_u=int(s[f"{b}_psc_u"].sum()), n_err_empty=int(s[f"{b}_psc_err_empty"].sum()), n_x=int(s[f"{b}_x"].sum()), n_f=int(s[f"{b}_f"].sum()), n_e=int(s[f"{b}_e"].sum()),
                         n_u_with_error=int((s[f"{b}_psc_u"] & ~s[f"{b}_psc_err_empty"]).sum()), n_error_empty_not_u=int((~s[f"{b}_psc_u"] & s[f"{b}_psc_err_empty"]).sum())))  # fmt: skip
    for b in BANDS:
        s = frame[frame[f"{b}_src"] == "allwise"]
        rows.append(dict(path="allwise", band=b, n_rows=len(s), n_u=int(s[f"{b}_u"].sum()), n_err_empty=int(s[f"{b}_u"].sum())))
    return pd.DataFrame(rows)


def _any_psc_u(frame: pd.DataFrame) -> pd.Series:
    return frame[["J_psc_u", "H_psc_u", "K_psc_u"]].any(axis=1)


def n3_faint_rows(frame: pd.DataFrame) -> dict:
    """The prediction row of the definition: PSC rows with J > 16 (J as stored; an upper limit's value is its limit) and how many have at least one band U."""
    psc = frame[frame.psc_row]
    faint = psc[psc.J_mag.where(psc.J_src == "psc") > 16.0]
    return {"n_psc_rows": int(len(psc)), "n_psc_j_gt_16": int(len(faint)), "n_psc_j_gt_16_any_u": int(_any_psc_u(faint).sum())}


def n3_by_j_bin(frame: pd.DataFrame) -> pd.DataFrame:
    psc = frame[frame.psc_row & (frame.J_src == "psc")].copy()
    psc["bin"] = [bin_label(v, J_BINS) for v in psc.J_mag]
    rows = []
    for name in [b[2] for b in J_BINS] + ["missing"]:
        s = psc[psc.bin == name]
        rows.append(dict(j_bin=name, n_rows=len(s), n_any_u=int(_any_psc_u(s).sum()), **{f"n_{b.lower()}_u": int(s[f"{b}_psc_u"].sum()) for b in BANDS}))
    return pd.DataFrame(rows)


# ---- counterfactual comparison ----------------------------------------------------------------------------------------------------------------------------------------------------------------------
OUTPUT_GROUPS = {  # column-name prefixes of the outputs a counterfactual may change (definition N3 report 3: subclass* and the phenomenon axis; 1st label separately)
    "primary": ("primary_",),
    "subclass": ("subclass", "detailed_", "stellar_family", "spectral_type"),
    "phenomenon": ("phenomenon_",),
    "physical": ("physical_",),
    "variability": ("variability_",),
    "compact": ("compact_",),
    "extragalactic": ("extragalactic_",),
}


def column_group(col: str) -> str | None:
    for name, prefixes in OUTPUT_GROUPS.items():
        if any(col.startswith(p) for p in prefixes):
            return name
    return None


def align(base: pd.DataFrame, cf: pd.DataFrame, key: str = "object_id") -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """Rows of two runs that are the same object: same ``object_id`` AND the same position (the ids are run-local, so an id that moved to another position is NOT the same object)."""
    b = base.set_index(key)
    c = cf.set_index(key)
    common = b.index.intersection(c.index)
    same_pos = (b.loc[common, "ra"].astype(str) == c.loc[common, "ra"].astype(str)) & (b.loc[common, "dec"].astype(str) == c.loc[common, "dec"].astype(str))
    keep = common[same_pos.to_numpy()]
    info = {"n_base": int(len(b)), "n_cf": int(len(c)), "n_aligned": int(len(keep)), "n_id_moved": int((~same_pos).sum()), "n_only_base": int(len(b.index.difference(c.index))), "n_only_cf": int(len(c.index.difference(b.index)))}
    return b.loc[keep], c.loc[keep], info


def changed_columns(b: pd.DataFrame, c: pd.DataFrame) -> pd.DataFrame:
    """Number of objects whose cell differs, per column (text compared as read: both tables are read as strings, so no float noise).  Only columns present in both."""
    rows = []
    for col in b.columns.intersection(c.columns):
        n = int((b[col].fillna("") != c[col].fillna("")).sum())
        if n:
            rows.append(dict(column=col, n_changed=n, group=column_group(col) or "other"))
    return pd.DataFrame(rows, columns=["column", "n_changed", "group"]).sort_values("n_changed", ascending=False, ignore_index=True)


def changed_objects_by_group(b: pd.DataFrame, c: pd.DataFrame) -> dict:
    """Per output group the number of objects with at least one differing column in it (an object counted once per group)."""
    out = {}
    cols = b.columns.intersection(c.columns)
    for name, prefixes in OUTPUT_GROUPS.items():
        gc = [x for x in cols if any(x.startswith(p) for p in prefixes)]
        out[name] = int((b[gc].fillna("") != c[gc].fillna("")).any(axis=1).sum()) if gc else 0
    return out


def tag_changes(b: pd.DataFrame, c: pd.DataFrame, column: str = "subclass_tags") -> pd.DataFrame:
    """Tags added and removed (``; ``-separated labels of ``subclass_tags``): one row per (direction, label) with the number of objects."""
    if column not in b or column not in c:
        return pd.DataFrame(columns=["direction", "label", "n_objects"])
    rows: dict = {}
    for old, new in zip(b[column].fillna(""), c[column].fillna("")):
        if old == new:
            continue
        o = {t for t in old.split("; ") if t}
        n = {t for t in new.split("; ") if t}
        for t in o - n:
            rows[("removed", t)] = rows.get(("removed", t), 0) + 1
        for t in n - o:
            rows[("added", t)] = rows.get(("added", t), 0) + 1
    return pd.DataFrame([dict(direction=k[0], label=k[1], n_objects=v) for k, v in sorted(rows.items())], columns=["direction", "label", "n_objects"])


def transitions(b: pd.DataFrame, c: pd.DataFrame, column: str) -> pd.DataFrame:
    if column not in b or column not in c:
        return pd.DataFrame(columns=["column", "old", "new", "n_objects"])
    x = pd.DataFrame({"old": b[column].fillna(""), "new": c[column].fillna("")})
    x = x[x.old != x.new]
    t = x.groupby(["old", "new"]).size().rename("n_objects").reset_index()
    t.insert(0, "column", column)
    return t.sort_values("n_objects", ascending=False, ignore_index=True)


def quantiles(values, qs=(0.0, 0.05, 0.25, 0.5, 0.75, 0.95, 1.0)) -> dict:
    v = pd.to_numeric(pd.Series(values), errors="coerce").dropna()
    if v.empty:
        return {f"q{int(q * 100):03d}": None for q in qs}
    return {f"q{int(q * 100):03d}": float(v.quantile(q)) for q in qs}


def json_default(o):
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating,)):
        return float(o)
    if isinstance(o, (np.bool_,)):
        return bool(o)
    raise TypeError(type(o))


def dumps(obj) -> str:
    return json.dumps(obj, default=json_default, indent=1, sort_keys=True)
