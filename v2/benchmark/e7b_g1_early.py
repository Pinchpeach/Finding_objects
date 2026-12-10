#!/usr/bin/env python3
"""E7b G1 pre-check (lock section A3 "0파 직후 G1 사전 점검", definitions in section A7): G1a', G1c and G1d of one region, label-free.

    python v2/benchmark/e7b_g1_early.py --stored STORED_objects_blind.csv.gz --new NEW_objects_blind.csv.gz --role target --stratum S1 --out DIR
    python v2/benchmark/e7b_g1_early.py ... --role control --out DIR

It compares the stored table S (``validation-data``, the blob of ``stored_blind_blobs.csv``) with the new table N (arm D of the new collection, same file name) of ONE region
and computes, exactly as defined in section A7 of ``PREREG_E7B_RLESS_STAGE4_2026-12-10.md`` (locked, approved by the evaluation session as e155f7b):

  * G1a'  mutual-nearest one-to-one match of the top-level objects within 1 arcsec; n_match/|S| >= 0.99 and n_match/|N| >= 0.99;
  * G1c   the share of matched objects whose SOURCE columns (five catalogue prefixes; ``std_mag__*`` is not a source column) are all equal is >= 0.99.  Equality is the
          lock's: values are the printed strings; missing = "" / nan; numbers equal within max(1e-6 * max(|a|,|b|), 0.5 * 10**-d) with d = the smaller printed decimal count
          (exact ``decimal`` arithmetic);
  * G1d   band status equals the stratum definition (target: LS r share within 1 percentage point of the stored one and the z share >= 0.5 for S1 / < 0.5 for S2, S3;
          control: LS r share >= 0.9; one of the five G1d columns absent from N fails the gate, R6).

and the descriptive tables of the lock (M1 ``std_mag__`` mismatches, M4 ``catalogs`` sets / ``ls_id`` overlap / family mismatch rates, absent columns, the Gaia decimals share).

**Label-free by construction.**  The tables are read with ``usecols`` = ``object_id``, ``ra``, ``dec``, ``parent_object_id``, ``catalogs`` and the columns whose name starts with one of
the six prefixes of ``ALLOWED_PREFIXES`` (the five source catalogues and ``std_mag__``).  No classification column (``primary_class``, ``classification_status``, ``p_*``, ``prior_*``,
``lsgbm_*`` ...) is opened, and neither are the spectroscopic or literature class columns that also carry ``__`` in their name (``sdss_dr18_spectroscopy__class`` ...): this is
stricter than the lock's sentence ("the columns with ``__`` in the name"), which this set is a subset of.  The columns actually read are written to the result (``columns_read``), next to the statement ``columns_read_scope``: a subset of the lock A3 allowed list
(잠금 A3 허용 목록의 부분집합; evaluation session, 2026-12-10).
D_qso, G1b' and ``primary_class`` are neither computed nor seen here; the whole-region G1 tool (with G1b') is a separate tool.
"""

from __future__ import annotations

import argparse
import decimal
import json
import math
import re
import sys
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.spatial import cKDTree

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import run_info as RI  # noqa: E402

BASE_COLUMNS = ("object_id", "ra", "dec", "parent_object_id", "catalogs")
SOURCE_PREFIXES = ("2mass_psc__", "allwise__", "desi_legacy_surveys_dr10__", "gaia_dr3__", "pan_starrs1_dr2_meanobject__")
STD_PREFIX = "std_mag__"
ALLOWED_PREFIXES = (*SOURCE_PREFIXES, STD_PREFIX)
COLUMNS_READ_SCOPE = ("a subset of the lock A3 allowed list (잠금 A3 허용 목록의 부분집합): object_id, ra, dec, parent_object_id, catalogs and the columns of the six prefixes; "
                      "no classification column and no spectroscopic / literature class column is read")
FAMILY_NAMES = {"2mass_psc__": "2MASS", "allwise__": "AllWISE", "desi_legacy_surveys_dr10__": "LS", "gaia_dr3__": "Gaia", "pan_starrs1_dr2_meanobject__": "PS1"}
G1D_COLUMNS = ("std_mag__ls_g", "std_mag__ls_r", "std_mag__ls_i", "std_mag__ls_z", "desi_legacy_surveys_dr10__flux_z")
LS_PREFIX = "desi_legacy_surveys_dr10__"
LS_ID = LS_PREFIX + "ls_id"
MATCH_ARCSEC = 1.0
GATE = Fraction(99, 100)  # G1a' (both sides) and G1c; the gates compare exact fractions of counts, never floats
G1D_TARGET_R_TOL = Fraction(1, 100)  # target: |new LS r share - stored LS r share| <= 0.01
G1D_Z_THRESHOLD = Fraction(1, 2)  # S1: z share >= 0.5; S2, S3: z share < 0.5
G1D_CONTROL_R_MIN = Fraction(9, 10)
REL_TOL = Decimal("1e-6")
PREC = 200  # decimal digits: the arithmetic below is exact for any printed CSV value

_NUMBER = re.compile(r"^[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?$")
_INFINITY = re.compile(r"^([+-]?)(?:inf|infinity)$", re.I)


def is_allowed(name: str) -> bool:
    return name in BASE_COLUMNS or name.startswith(ALLOWED_PREFIXES)


def allowed_columns(header) -> list[str]:
    return [c for c in header if is_allowed(c)]


def is_source(name: str) -> bool:
    return name.startswith(SOURCE_PREFIXES)


def family_of(name: str) -> str | None:
    for p in SOURCE_PREFIXES:
        if name.startswith(p):
            return p
    return None


# --- reading ------------------------------------------------------------------------------------------------------------------------------------------------------------
def read_allowed(path) -> pd.DataFrame:
    """The table as strings (the printed characters), only the allowed columns (``usecols``); the header is read first, nothing else is opened."""
    header = list(pd.read_csv(path, nrows=0, dtype=str).columns)
    cols = allowed_columns(header)
    missing = [c for c in BASE_COLUMNS if c not in cols]
    if missing:
        raise ValueError(f"{path}: no {missing} column")
    df = pd.read_csv(path, usecols=cols, dtype=str, keep_default_na=False)
    return df[cols]


def top_level(df: pd.DataFrame) -> pd.DataFrame:
    """The top-level objects: no ``parent_object_id`` (a blank cell)."""
    return df[df["parent_object_id"].str.strip().eq("")].reset_index(drop=True)


# --- the lock's notion of "equal" (section A7, M2) --------------------------------------------------------------------------------------------------------------------------
def is_missing(s: str) -> bool:
    return s.strip().lower() in ("", "nan")


def parse_number(s: str) -> Decimal | None:
    """The value of a printed number (exact), or None when the string is not a plain decimal number (``inf`` is a number; a Decimal keeps the printed exponent)."""
    t = s.strip()
    if _NUMBER.match(t):
        return Decimal(t)
    m = _INFINITY.match(t)
    if m:
        return Decimal("-Infinity" if m.group(1) == "-" else "Infinity")
    return None


def printed_decimals(d: Decimal) -> int:
    """How many decimals the CSV printed: ``12.3400`` -> 4, ``7`` -> 0, ``1.5e-05`` -> 6, ``1e+20`` -> -20."""
    return -d.as_tuple().exponent


def values_equal(a: str, b: str) -> bool:
    if a == b:
        return True
    ma, mb = is_missing(a), is_missing(b)
    if ma or mb:
        return ma and mb
    na, nb = parse_number(a), parse_number(b)
    if na is None and nb is None:
        return a.strip() == b.strip()
    if na is None or nb is None:
        return False
    if not na.is_finite() or not nb.is_finite():
        return na == nb  # both infinite of the same sign (Decimal compares those equal); an infinity against a finite number is different
    with decimal.localcontext() as ctx:
        ctx.prec = PREC
        d = min(printed_decimals(na), printed_decimals(nb))
        tol = max(REL_TOL * max(abs(na), abs(nb)), Decimal(5).scaleb(-d - 1))
        return abs(na - nb) <= tol


def finite_number(s: str) -> float | None:
    """The float of a finite printed number, else None (missing, text, inf)."""
    n = parse_number(s)
    if n is None or not n.is_finite():
        return None
    return float(n)


def column_differs(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Element-wise "not equal" of two string arrays: identical strings by the fast path, the lock's rule for the rest."""
    differs = a != b
    for i in np.flatnonzero(differs):
        if values_equal(a[i], b[i]):
            differs[i] = False
    return differs


# --- G1a' ---------------------------------------------------------------------------------------------------------------------------------------------------------------
def unit_vectors(ra, dec) -> np.ndarray:
    r, d = np.radians(ra), np.radians(dec)
    return np.column_stack([np.cos(d) * np.cos(r), np.cos(d) * np.sin(r), np.sin(d)])


def mutual_nearest(s_top: pd.DataFrame, n_top: pd.DataFrame, arcsec: float = MATCH_ARCSEC) -> tuple[np.ndarray, np.ndarray]:
    """Index arrays (into ``s_top``, into ``n_top``) of the mutual nearest pairs within ``arcsec``: each object's nearest object of the other table (within the radius) points back."""
    rs, ds = pd.to_numeric(s_top["ra"], errors="coerce").to_numpy(), pd.to_numeric(s_top["dec"], errors="coerce").to_numpy()
    rn, dn = pd.to_numeric(n_top["ra"], errors="coerce").to_numpy(), pd.to_numeric(n_top["dec"], errors="coerce").to_numpy()
    ok_s, ok_n = np.isfinite(rs) & np.isfinite(ds), np.isfinite(rn) & np.isfinite(dn)
    ids_s, ids_n = np.flatnonzero(ok_s), np.flatnonzero(ok_n)
    if not len(ids_s) or not len(ids_n):
        return np.array([], dtype=int), np.array([], dtype=int)
    vs, vn = unit_vectors(rs[ids_s], ds[ids_s]), unit_vectors(rn[ids_n], dn[ids_n])
    radius = 2.0 * math.sin(math.radians(arcsec / 3600.0) / 2.0)  # chord length of the angular radius
    ts, tn = cKDTree(vs), cKDTree(vn)
    d_sn, i_sn = tn.query(vs, k=1, distance_upper_bound=radius)  # nearest N of each S (inf distance = none)
    d_ns, i_ns = ts.query(vn, k=1, distance_upper_bound=radius)
    has = np.isfinite(d_sn)
    s_pos = np.flatnonzero(has)
    n_pos = i_sn[s_pos]
    back = i_ns[n_pos]  # the S the N object points to (== len(vs) when none)
    mutual = (np.isfinite(d_ns[n_pos])) & (back == s_pos)
    return ids_s[s_pos[mutual]], ids_n[n_pos[mutual]]


def g1a_result(n_s: int, n_n: int, n_match: int) -> dict:
    fs = n_match / n_s if n_s else float("nan")
    fn = n_match / n_n if n_n else float("nan")
    ok = bool(n_s and n_n and Fraction(n_match, n_s) >= GATE and Fraction(n_match, n_n) >= GATE)
    return {"n_stored": n_s, "n_new": n_n, "n_match": n_match, "frac_stored": fs, "frac_new": fn, "pass": ok}


# --- G1c ----------------------------------------------------------------------------------------------------------------------------------------------------------------
def compared_columns(s_cols, n_cols) -> list[str]:
    """Source columns of both headers (the intersection, in the stored order)."""
    n_set = set(n_cols)
    return [c for c in s_cols if is_source(c) and c in n_set]


def g1c_result(s_m: pd.DataFrame, n_m: pd.DataFrame, columns: list[str]) -> tuple[dict, dict[str, np.ndarray]]:
    """Per matched object "all compared columns equal"; ``s_m`` / ``n_m`` are the matched rows in the same order.  Also the per-column "differs" arrays."""
    n = len(s_m)
    diff_by_col = {c: column_differs(s_m[c].to_numpy(dtype=object), n_m[c].to_numpy(dtype=object)) for c in columns}
    any_diff = np.zeros(n, dtype=bool)
    for v in diff_by_col.values():
        any_diff |= v
    n_equal = int(n - any_diff.sum())
    frac = n_equal / n if n else float("nan")
    return {"n_matched": n, "n_input_equal": n_equal, "frac_input_equal": frac, "n_columns": len(columns), "pass": bool(n and Fraction(n_equal, n) >= GATE)}, diff_by_col


# --- G1d ----------------------------------------------------------------------------------------------------------------------------------------------------------------
def _finite_mask(series: pd.Series) -> np.ndarray:
    return np.array([finite_number(v) is not None for v in series.to_numpy(dtype=object)], dtype=bool)


def _positive_mask(series: pd.Series) -> np.ndarray:
    out = []
    for v in series.to_numpy(dtype=object):
        x = finite_number(v)
        out.append(x is not None and x > 0)
    return np.array(out, dtype=bool)


def band_status(top: pd.DataFrame) -> dict:
    """The LS bands of a table's top-level objects (section A7, G1d): LS objects, LS r share, r-less objects, z share of the r-less, and the descriptive ivar share.  ``None`` where a column is absent."""
    have = {c: c in top.columns for c in G1D_COLUMNS}
    out: dict = {"columns_present": have, "n_top": len(top)}
    mags = [c for c in G1D_COLUMNS[:4] if have[c]]
    fin = {c: _finite_mask(top[c]) for c in mags}
    is_ls = np.zeros(len(top), dtype=bool)
    for m in fin.values():
        is_ls |= m
    n_ls = int(is_ls.sum())
    out["n_ls"] = n_ls
    if not all(have[c] for c in G1D_COLUMNS[:4]):
        out.update(n_r_finite=None, ls_r_share=None, n_rless=None, n_rless_z=None, z_share=None)
    else:
        r_fin = fin["std_mag__ls_r"]
        n_r = int((is_ls & r_fin).sum())
        rless = is_ls & ~r_fin & (fin["std_mag__ls_g"] | fin["std_mag__ls_i"] | fin["std_mag__ls_z"])
        n_rless = int(rless.sum())
        z_ok = None
        if have["desi_legacy_surveys_dr10__flux_z"]:
            z_ok = int((rless & _positive_mask(top["desi_legacy_surveys_dr10__flux_z"])).sum())
        out.update(n_r_finite=n_r, ls_r_share=(n_r / n_ls) if n_ls else None, n_rless=n_rless, n_rless_z=z_ok, z_share=(z_ok / n_rless) if (z_ok is not None and n_rless) else None)
    ivar = LS_PREFIX + "flux_ivar_r"
    if ivar in top.columns and n_ls:
        out["ivar_r_share_descriptive"] = int((is_ls & _positive_mask(top[ivar])).sum()) / n_ls
    else:
        out["ivar_r_share_descriptive"] = None  # "해당 없음"
    return out


def _share(status: dict, num: str, den: str) -> Fraction | None:
    """The exact share ``status[num] / status[den]`` (None when a count is absent or the denominator is 0)."""
    n, d = status.get(num), status.get(den)
    return Fraction(n, d) if (n is not None and d) else None


def g1d_result(stored: dict, new: dict, role: str, stratum: str | None) -> dict:
    reasons: list[str] = []
    absent = [c for c, ok in new["columns_present"].items() if not ok]
    if absent:
        reasons.append(f"G1d column(s) absent from the new table (R6): {absent}")
    new_r = _share(new, "n_r_finite", "n_ls")
    if role == "control":
        if new_r is None:
            reasons.append("the new LS r share cannot be computed")
        elif not new_r >= G1D_CONTROL_R_MIN:
            reasons.append(f"control: new LS r share {float(new_r):.4f} < {float(G1D_CONTROL_R_MIN)}")
    else:
        old_r = _share(stored, "n_r_finite", "n_ls")
        if new_r is None or old_r is None:
            reasons.append("the LS r share of the stored or the new table cannot be computed")
        elif not abs(new_r - old_r) <= G1D_TARGET_R_TOL:
            reasons.append(f"target: |new LS r share {float(new_r):.4f} - stored {float(old_r):.4f}| > {float(G1D_TARGET_R_TOL)}")
        z = _share(new, "n_rless_z", "n_rless")
        if stratum not in ("S1", "S2", "S3"):
            reasons.append(f"unknown stratum {stratum!r}")
        elif z is None:
            reasons.append("the z share of the r-less objects cannot be computed (no r-less object or flux_z absent)")
        elif stratum == "S1" and not z >= G1D_Z_THRESHOLD:
            reasons.append(f"S1: z share {float(z):.4f} < {float(G1D_Z_THRESHOLD)}")
        elif stratum in ("S2", "S3") and not z < G1D_Z_THRESHOLD:
            reasons.append(f"{stratum}: z share {float(z):.4f} >= {float(G1D_Z_THRESHOLD)}")
    return {"role": role, "stratum": stratum, "stored": stored, "new": new, "reasons": reasons, "pass": not reasons}


# --- descriptive tables ------------------------------------------------------------------------------------------------------------------------------------------------
def catalogs_set(s: str) -> frozenset:
    return frozenset(p for p in s.split("|") if p)


def descriptive_tables(s_top: pd.DataFrame, n_top: pd.DataFrame, si: np.ndarray, ni: np.ndarray, columns: list[str], diff_by_col: dict[str, np.ndarray], s_cols, n_cols) -> dict:
    s_m, n_m = s_top.iloc[si].reset_index(drop=True), n_top.iloc[ni].reset_index(drop=True)
    n = len(s_m)
    # M1: std_mag__ columns present in both
    std_cols = [c for c in s_cols if c.startswith(STD_PREFIX) and c in set(n_cols)]
    m1 = [{"column": c, "n_matched": n, "n_differ": int(column_differs(s_m[c].to_numpy(dtype=object), n_m[c].to_numpy(dtype=object)).sum())} for c in std_cols]
    # M4 a: catalogs
    cs_s = [catalogs_set(v) for v in s_m["catalogs"]]
    cs_n = [catalogs_set(v) for v in n_m["catalogs"]]
    n_diff = sum(a != b for a, b in zip(cs_s, cs_n))
    names = sorted(set().union(*cs_s, *cs_n)) if n else []
    per_cat = [{"catalog": c, "stored_only": sum(1 for a, b in zip(cs_s, cs_n) if c in a and c not in b), "new_only": sum(1 for a, b in zip(cs_s, cs_n) if c in b and c not in a)} for c in names]
    # M4 b: ls_id overlap and equality of the LS columns on the common ls_id
    ls_cols = [c for c in columns if c.startswith(LS_PREFIX) and c != LS_ID]  # the key itself is the index of the keyed frames
    ls_block: dict = {"available": LS_ID in s_top.columns and LS_ID in n_top.columns}
    if ls_block["available"]:
        def keyed(top):
            fin = top[~top[LS_ID].map(is_missing)]
            dup = int(fin[LS_ID].duplicated().sum())
            return fin.drop_duplicates(LS_ID, keep="first").set_index(LS_ID), dup, len(fin)
        ks, dups, n_fs = keyed(s_top)
        kn, dupn, n_fn = keyed(n_top)
        common = ks.index.intersection(kn.index)
        eq = 0
        if len(common) and ls_cols:
            any_diff = np.zeros(len(common), dtype=bool)
            for c in ls_cols:
                any_diff |= column_differs(ks.loc[common, c].to_numpy(dtype=object), kn.loc[common, c].to_numpy(dtype=object))
            eq = int(len(common) - any_diff.sum())
        elif len(common):
            eq = len(common)
        ls_block.update(n_stored_ls_id=n_fs, n_new_ls_id=n_fn, n_duplicate_stored=dups, n_duplicate_new=dupn, n_common=int(len(common)),
                        frac_of_stored=(len(common) / len(ks)) if len(ks) else None, frac_of_new=(len(common) / len(kn)) if len(kn) else None,
                        n_ls_columns=len(ls_cols), n_common_all_equal=eq, frac_common_all_equal=(eq / len(common)) if len(common) else None)
    # M4 c: per family mismatch rate
    fam = []
    for p in SOURCE_PREFIXES:
        cols = [c for c in columns if c.startswith(p)]
        if not cols:
            fam.append({"family": FAMILY_NAMES[p], "n_columns": 0, "denominator": 0, "n_mismatch": 0, "rate": None})
            continue
        has_value = np.zeros(n, dtype=bool)
        mism = np.zeros(n, dtype=bool)
        for c in cols:
            has_value |= ~s_m[c].map(is_missing).to_numpy() | ~n_m[c].map(is_missing).to_numpy()
            mism |= diff_by_col[c]
        den = int(has_value.sum())
        nm = int((mism & has_value).sum())
        fam.append({"family": FAMILY_NAMES[p], "n_columns": len(cols), "denominator": den, "n_mismatch": nm, "rate": (nm / den) if den else None})
    return {"m1_std_mag": m1, "m4a_catalogs": {"n_matched": n, "n_catalogs_set_differs": int(n_diff), "per_catalog": per_cat}, "m4b_ls_id": ls_block, "m4c_family": fam}


def gaia_decimals_share(top: pd.DataFrame) -> dict:
    """The stored side of "which path did Gaia come by": of the finite ``gaia_dr3__parallax`` strings, the share with <= 4 printed decimals (a lower bound: pandas drops trailing zeros)."""
    col = "gaia_dr3__parallax"
    if col not in top.columns:
        return {"available": False}
    vals = [parse_number(v) for v in top[col].to_numpy(dtype=object)]
    fin = [v for v in vals if v is not None and v.is_finite()]
    short = sum(1 for v in fin if printed_decimals(v) <= 4)
    return {"available": True, "n_finite": len(fin), "n_le_4_decimals": short, "share": (short / len(fin)) if fin else None}


def absent_columns(s_top: pd.DataFrame, s_cols, n_cols) -> tuple[list[dict], list[str]]:
    """Stored source columns the new table lacks (name and the stored top-level objects with a finite value), and the source columns only the new table has."""
    n_set, s_set = set(n_cols), set(s_cols)
    rows = [{"column": c, "n_stored_finite": int((~s_top[c].map(is_missing)).sum())} for c in s_cols if is_source(c) and c not in n_set]
    new_only = [c for c in n_cols if is_source(c) and c not in s_set]
    return rows, new_only


# --- the whole check --------------------------------------------------------------------------------------------------------------------------------------------------------
def check(stored_path, new_path, role: str, stratum: str | None, locked_columns: list[str] | None = None) -> tuple[dict, dict[str, pd.DataFrame]]:
    if role not in ("target", "control"):
        raise ValueError("role must be 'target' or 'control'")
    s_all, n_all = read_allowed(stored_path), read_allowed(new_path)
    s_cols, n_cols = list(s_all.columns), list(n_all.columns)
    s_top, n_top = top_level(s_all), top_level(n_all)
    si, ni = mutual_nearest(s_top, n_top)
    g1a = g1a_result(len(s_top), len(n_top), len(si))
    cols = compared_columns(s_cols, n_cols)
    s_m, n_m = s_top.iloc[si].reset_index(drop=True), n_top.iloc[ni].reset_index(drop=True)
    g1c, diff_by_col = g1c_result(s_m, n_m, cols)
    g1c["compared_columns"] = cols
    absent, new_only = absent_columns(s_top, s_cols, n_cols)
    g1c["absent_in_new"] = absent
    g1c["new_only_not_compared"] = new_only
    if locked_columns is not None:
        g1c["stored_source_columns_not_in_locked_list"] = [c for c in s_cols if is_source(c) and c not in set(locked_columns)]
    g1c["column_differ_counts"] = {c: int(v.sum()) for c, v in diff_by_col.items() if v.any()}
    g1d = g1d_result(band_status(s_top), band_status(n_top), role, stratum)
    desc = descriptive_tables(s_top, n_top, si, ni, cols, diff_by_col, s_cols, n_cols)
    result = {
        "role": role, "stratum": stratum,
        "columns_read": {"stored": s_cols, "new": n_cols},
        "columns_read_scope": COLUMNS_READ_SCOPE,
        "g1a": g1a, "g1c": g1c, "g1d": g1d,
        "all_pass": bool(g1a["pass"] and g1c["pass"] and g1d["pass"]),
        "descriptive": {"m4a_catalogs": desc["m4a_catalogs"], "m4b_ls_id": desc["m4b_ls_id"], "gaia_decimals_stored": gaia_decimals_share(s_top)},
    }
    tables = {"m1_std_mag_mismatch": pd.DataFrame(desc["m1_std_mag"]), "m4a_catalogs_by_catalog": pd.DataFrame(desc["m4a_catalogs"]["per_catalog"]),
              "m4c_family_mismatch_rate": pd.DataFrame(desc["m4c_family"]), "g1c_absent_columns": pd.DataFrame(absent),
              "g1c_column_differ_counts": pd.DataFrame([{"column": c, "n_differ": n} for c, n in g1c["column_differ_counts"].items()])}
    return result, tables


def _clean(o):
    """JSON-ready: numpy scalars to Python, NaN/inf to None, Fractions to floats."""
    if isinstance(o, dict):
        return {str(k): _clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_clean(v) for v in o]
    if isinstance(o, (np.bool_, bool)):
        return bool(o)
    if isinstance(o, (np.integer, int)):
        return int(o)
    if isinstance(o, Fraction):
        return float(o)
    if isinstance(o, (np.floating, float)):
        return None if not math.isfinite(float(o)) else float(o)
    return o


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--stored", type=Path, required=True, help="the stored objects_blind.csv.gz of the region (the blob listed in stored_blind_blobs.csv)")
    ap.add_argument("--new", type=Path, required=True, help="the new objects_blind.csv.gz of the same region (arm D)")
    ap.add_argument("--role", choices=("target", "control"), required=True)
    ap.add_argument("--stratum", choices=("S1", "S2", "S3"), help="required for a target region (S1: z share >= 0.5; S2, S3: z share < 0.5)")
    ap.add_argument("--locked-columns", type=Path, help="g1c_compared_columns.txt (the 54 candidate columns of the lock); stored columns outside it are reported")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    if a.role == "target" and not a.stratum:
        ap.error("--stratum is required for a target region")
    t0 = RI.start()
    locked = [ln.strip() for ln in a.locked_columns.read_text().splitlines() if ln.strip()] if a.locked_columns else None
    result, tables = check(a.stored, a.new, a.role, a.stratum, locked)
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / "g1_early.json").write_text(json.dumps(_clean(result), indent=2) + "\n")
    for name, t in tables.items():
        t.to_csv(a.out / f"{name}.csv", index=False)
    RI.write_args(a, ("stored", "new", "locked_columns"), t0=t0, note="e7b_g1_early: G1a', G1c, G1d of one region from the allowed columns only (no classification column is read)",
                  extra={"all_pass": result["all_pass"], "g1a_pass": result["g1a"]["pass"], "g1c_pass": result["g1c"]["pass"], "g1d_pass": result["g1d"]["pass"]})
    print(json.dumps({"role": a.role, "g1a": result["g1a"], "g1c": {k: v for k, v in result["g1c"].items() if k in ("n_matched", "n_input_equal", "frac_input_equal", "n_columns", "pass")},
                      "g1d_pass": result["g1d"]["pass"], "g1d_reasons": result["g1d"]["reasons"], "all_pass": result["all_pass"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
