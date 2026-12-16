#!/usr/bin/env python3
"""Per-field logic of the reconstruction test: stored frames in, counters out (PREREG sections 4-11).  Pure functions on frames; the file and git handling is
``recon_io.py``, the engine ``recon_lib.py``.  Counters are flat ``key -> int`` (summed over fields), maxima ``key -> float`` (maximum over fields); nothing
here has a row-level output (object-level values are never written)."""
from __future__ import annotations

import collections
import re

import numpy as np
import pandas as pd

import recon_lib as L

CLASSES = L.CLASSES
XRAY_PREFIXES = ("chandra_csc_2_0", "xmm_4xmm_dr13", "erosita_erass1")
GROUPS = ("STAR", "GALAXY", "QSO", "OTHER")
LABEL_COLS = ("primary_class", "classification_status", "classification_basis", "parent_object_id")
LIGHT_COLS = ("object_id", "ra", "dec", "gaia_dr3__phot_g_mean_mag") + LABEL_COLS
SEP = "::"


class Acc:
    """Counters (summed) and maxima."""

    def __init__(self):
        self.c = collections.Counter()
        self.m = {}

    def add(self, key, n=1):
        self.c[key] += int(n)

    def max(self, key, v):
        self.m[key] = max(self.m.get(key, float("-inf")), float(v))

    def merge(self, o: "Acc"):
        self.c.update(o.c)
        for k, v in o.m.items():
            self.max(k, v)
        return self


# --------------------------------------------------------------------------------------------------------- small helpers
def catalog_prefix(name) -> str:
    """The era Stage 2 ``prefix()`` (``02_integrate_objects.py`` L18): the rule that made the stored column names of a catalogue."""
    s = re.sub(r"[^a-z0-9]+", "_", str(name).lower()).strip("_")
    return s[:32] or "catalog"


def xray_flag(catalogs) -> np.ndarray:
    """Row has an X-ray catalogue in ``catalogs`` (``|``-joined names).  Means "associated with an X-ray catalogue = the rejection may have fired";
    NOT that the associated flux was finite."""
    out = []
    for v in pd.Series(catalogs, dtype=object):
        toks = [] if not isinstance(v, str) else [catalog_prefix(t) for t in v.split("|") if t.strip()]
        out.append(any(t in XRAY_PREFIXES for t in toks))
    return np.array(out, bool)


def parent_flag(s) -> np.ndarray:
    s = pd.Series(s, dtype=object)
    return (s.notna() & (s.astype(str).str.strip() != "") & (s.astype(str).str.lower() != "nan")).to_numpy(bool)


def class_group(s) -> pd.Series:
    s = pd.Series(s, dtype=object)
    return s.where(s.isin(CLASSES), "OTHER").where(s.notna(), "NONE")


def _P(df, cols) -> np.ndarray:
    return df[list(cols)].to_numpy(float)


def rows_same3(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    return np.all([L.same_bits(a[:, j], b[:, j]) for j in range(a.shape[1])], axis=0)


def float_stage(acc: Acc, prefix: str, ours: np.ndarray, ref: np.ndarray, paired: np.ndarray) -> np.ndarray:
    """Bit comparison of an n x 3 block on the paired rows; returns the row mask "all three same bits" (False for an unpaired row)."""
    same = rows_same3(ours, ref) & paired
    acc.add(f"{prefix}.n", len(paired))
    acc.add(f"{prefix}.paired", paired.sum())
    acc.add(f"{prefix}.same_rows", same.sum())
    for j, c in enumerate(CLASSES):
        st = L.compare_float(ours[paired, j], ref[paired, j])
        for k in ("n_same_bits", "n_diff_bits", "n_nan_one_side", "n_nonfinite_other", "n_within_1ulp"):
            acc.add(f"{prefix}.{c}.{k}", st[k])
        acc.max(f"{prefix}.max_abs_diff", st["max_abs_diff"])
        acc.max(f"{prefix}.max_ulp", st["max_ulp"])
    return same


def tag_counts(acc: Acc, prefix: str, mis: np.ndarray, flags: dict, basis) -> None:
    """Reason tags (rows may carry several) and the stored ``classification_basis`` value of the mismatched rows."""
    acc.add(f"{prefix}.mismatch", mis.sum())
    for name, fl in flags.items():
        acc.add(f"{prefix}.tag.{name}", (mis & np.asarray(fl, bool)).sum())
    for v, k in collections.Counter(pd.Series(basis, dtype=object)[mis].fillna("<missing>").astype(str)).items():
        acc.add(f"{prefix}.basis{SEP}{v}", k)


# ------------------------------------------------------------------------------------------------------- the comparison
def compare_kind(*, n, paired, stored_PT, stored_P, runs, touch, target, stored_primary, stored_status, stored_basis, parent, xray,
                 o_r=None, r_arms=None) -> Acc:
    """All counters of one (field, evidence kind) for one code version.

    ``runs[arm] = {"real": frame, "stored": frame}`` (frames of the n evidence rows, ``L.OUT_KEEP`` columns; unpaired rows hold NaN): ``real`` = the version's
    own fusion (step 1 and the end to end result), ``stored`` = the stored P injected (steps 2 and 3).  ``target``: the label the word of step 3 is
    judged against (blind: ``base_class`` or NaN; full run: None); ``touch``: row whose r chain differs between arms N and S3."""
    acc = Acc()
    acc.add("n_rows", n)
    acc.add("n_unpaired", (~paired).sum())
    stored_primary = pd.Series(stored_primary, dtype=object).reset_index(drop=True)
    stored_status = pd.Series(stored_status, dtype=object).reset_index(drop=True)
    p_nan = np.isnan(stored_P).any(axis=1) | np.isnan(stored_PT).any(axis=1)
    has_target = target is not None
    tgt = pd.Series(target if has_target else stored_primary, dtype=object).reset_index(drop=True)
    post = (tgt.notna() & (tgt != stored_primary)).to_numpy(bool) if has_target else np.zeros(n, bool)
    if has_target:
        acc.add("post.rows", post.sum())
        acc.add("post.parent_rows", (post & parent).sum())
        acc.add("no_target.rows", tgt.isna().sum())
    acc.add("parent.rows", parent.sum())
    acc.add("xray.rows", xray.sum())
    acc.add("touch.rows", (touch & paired).sum())

    per_arm = {}
    for arm, rr in runs.items():
        real, stor = rr["real"], rr["stored"]
        a = f"arm.{arm}"
        s1 = float_stage(acc, f"{a}.s1", _P(real, L.PT_COLS), stored_PT, paired)
        s2 = float_stage(acc, f"{a}.s2", _P(stor, L.P_COLS), stored_P, paired)
        e2 = float_stage(acc, f"{a}.e2e_p", _P(real, L.P_COLS), stored_P, paired)
        lab = L.same_str(stor["primary_class"], tgt) & paired & tgt.notna().to_numpy(bool)
        lab_e2e = L.same_str(real["primary_class"], tgt) & paired & tgt.notna().to_numpy(bool)
        acc.add(f"{a}.s3.n", n)
        acc.add(f"{a}.s3.same_rows", lab.sum())
        acc.add(f"{a}.e2e_label.same_rows", lab_e2e.sum())
        lab_p = L.same_str(stor["primary_class"], stored_primary) & paired
        st_p = L.same_str(stor["classification_status"], stored_status) & paired
        acc.add(f"{a}.s3p.label_same", lab_p.sum())
        acc.add(f"{a}.s3p.status_same", st_p.sum())
        acc.add(f"{a}.s3p.both_same", (lab_p & st_p).sum())
        acc.add(f"{a}.e2e_primary.label_same", (L.same_str(real["primary_class"], stored_primary) & paired).sum())
        per_arm[arm] = dict(s1=s1, s2=s2, s3=lab, s3p=lab_p & st_p, lab_p=lab_p, st_p=st_p, stor=stor)

    if "N" in per_arm:
        N = per_arm["N"]
        flags = {"P_mismatch": ~N["s1"], "Q_mismatch": ~N["s2"], "touch": touch, "parent_row": parent, "p_nan": p_nan, "xray_catalog": xray,
                 "unpaired": ~paired}
        if "S3" in per_arm:
            S = per_arm["S3"]
            ne2 = ~rows_same3(_P(N["stor"], L.P_COLS), _P(S["stor"], L.P_COLS)) & paired
            ne3 = ~(L.same_str(N["stor"]["primary_class"], S["stor"]["primary_class"]) & L.same_str(N["stor"]["classification_status"],
                                                                                                    S["stor"]["classification_status"])) & paired
            flags["ne_s3_s2"], flags["ne_s3_s3"] = ne2, ne3
            flags["ne_s3"] = ne2 | ne3
            for stage, ne, eq_stored in ((2, ne2, N["s2"]), (3, ne3, N["s3"] if has_target else N["lab_p"])):
                acc.add(f"ne_s3.s{stage}", ne.sum())
                for tk, tv in (("touch", touch), ("notouch", ~touch)):
                    for nk, nv in (("eq_s3", ~ne), ("ne_s3", ne)):
                        for sk, sv in (("eq_stored", eq_stored), ("ne_stored", ~eq_stored)):
                            acc.add(f"cell8.s{stage}.{tk}.{nk}.{sk}", (tv & nv & sv & paired).sum())
        tag_counts(acc, "tag.s1", ~N["s1"], flags, stored_basis)
        tag_counts(acc, "tag.s2", ~N["s2"], flags, stored_basis)
        tag_counts(acc, "tag.s3", ~N["s3"], {**flags, "no_target": tgt.isna().to_numpy(bool)}, stored_basis)
        pflags = {**flags, "label_eq_status_diff": N["lab_p"] & ~N["st_p"]}
        tag_counts(acc, "tag.s3p", ~N["s3p"], pflags, stored_basis)
        # the arms that fill r (S2, S3, O) are compared with the same stored values, nothing is said about them
    if o_r is not None and r_arms is not None:
        o = np.asarray(o_r, float)
        for k, v in r_arms.items():
            ok = paired & np.isfinite(o)
            acc.add(f"d2.r_stored_finite.vs_{k}", ok.sum())
            acc.add(f"d2.r_stored_same_bits.vs_{k}", (L.same_bits(o, v) & ok).sum())
            acc.add(f"d2.r_chain_finite.{k}", (np.isfinite(v) & paired).sum())
    return acc


# --------------------------------------------------------------------------------------------------- stored-only tables
def cross_tables(blind_all: pd.DataFrame, qopt: pd.DataFrame | None, ev_ids) -> Acc:
    """base_class -> primary_class cross tables from the stored files only (PREREG section 10): scope (a) all rows of both files (join by object_id; rows in
    only one file are "짝 없음"), scope (b) the blind evidence rows.  Parent rows counted separately.  No truth column is read."""
    acc = Acc()
    if qopt is None or "base_class" not in qopt.columns:
        acc.add("cross.no_qso_options_file", 1)
        return acc
    b = blind_all[["object_id", "primary_class", "parent_object_id"]].drop_duplicates("object_id")
    q = qopt[["object_id", "base_class"]].drop_duplicates("object_id")
    m = b.merge(q, on="object_id", how="outer", indicator=True)
    ev = set(ev_ids)
    for scope, mm in (("a", m), ("b", m[m["object_id"].isin(ev)])):
        both = mm[mm["_merge"] == "both"]
        acc.add(f"cross.{scope}.rows_both", len(both))
        acc.add(f"cross.{scope}.only_blind", (mm["_merge"] == "left_only").sum())
        acc.add(f"cross.{scope}.only_qso_options", (mm["_merge"] == "right_only").sum())
        par = parent_flag(both["parent_object_id"])
        bg, pg = class_group(both["base_class"]).to_numpy(object), class_group(both["primary_class"]).to_numpy(object)
        post = both["base_class"].to_numpy(object) != both["primary_class"].to_numpy(object)
        acc.add(f"cross.{scope}.same", (~post).sum())
        acc.add(f"cross.{scope}.post_rows", post.sum())
        acc.add(f"cross.{scope}.post_parent_rows", (post & par).sum())
        for i in np.flatnonzero(post):
            acc.add(f"cross.{scope}.x{SEP}{bg[i]}{SEP}{pg[i]}{SEP}{'parent' if par[i] else 'own'}")
        for col, grp in (("base_class", bg), ("primary_class", pg)):
            for i in np.flatnonzero(grp == "OTHER"):
                acc.add(f"cross.{scope}.raw_other{SEP}{col}{SEP}{both[col].iloc[i]}")
    return acc


# ------------------------------------------------------------------------------------------------------------ the words
def words(c: dict, *, era: bool, blind: bool) -> dict:
    """Mechanical reading words of one cell (set x evidence kind) from its summed counters.  Only for the file-era version (PREREG 15.2)."""
    out = {"word_2": "", "word_3": "", "word_1": "", "word": ""}
    if not era:
        return out
    g = lambda k: c.get(k, 0)
    n = g("n_rows")
    if n == 0:
        return out
    ok1, ok2 = g("tag.s1.mismatch") == 0, g("tag.s2.mismatch") == 0
    ok3 = g("tag.s3.mismatch") == 0
    out["word_2"] = "재생 가능" if ok2 else "부분 재생"
    if blind:
        out["word_3"] = "재생 가능" if ok3 else "부분 재생"
        out["word"] = "재생 가능" if (ok2 and ok3) else "부분 재생"
        if ok2 and ok3 and not ok1:
            out["word_1"] = "C12류에는 지장 없음"
    else:  # full-run cell: no word on step 3 (no stored Stage 5 label), so no "C12류" word either (it needs steps 2 and 3)
        out["word"] = "②에서 " + out["word_2"]
        out["word_3"] = "(말 없음)"
    return out
