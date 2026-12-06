#!/usr/bin/env python3
"""r-missing causes of the third r-less sample (PREREG_RLESS_MISSING_CAUSE_2026-12-06.md): counts and an object table, nothing is chosen here.

    python rless_missing_cause.py --scratch SCRATCH --arms rless_third/arms.csv --slim results_2026-12-06_rejudge/Q/objects_slim.csv.gz --old-slim results/objects_slim.csv.gz --out DIR

``SCRATCH`` holds ``var/none/<region>/classified_objects.csv`` (the real pipeline, variant ``none``, classified under the Q settings of the re-judgement
``V2_POSERR_UNITS=legacy V2_ASSOC_AMBIG=none V2_SPEC_Z=legacy``).  ``--old-slim`` is the earlier judgement's ``objects_slim.csv.gz`` (ADDENDUM 2: the "changed" of the re-judgement README is this earlier ``pzr_rc`` label against the Q label).
``--slim`` is the ``objects_slim.csv.gz`` of the re-judgement's Q run: its ``pzr_rc`` label and the
fields (z_AB, LS type, ``ivar_r``, ``none`` label) the re-run must reproduce.

Every independent object (``parent_object_id`` empty) gets exactly one ``cause`` (rules of section 2 of the pre-registration, in this order):
    ``ivar_r > 0`` ("r observed" of the re-judgement)   ``low_sn`` (S/N_r < 3) / ``detected``
    otherwise ("r not observed")                         ``no_ls_row`` / ``nobs_r_zero`` / ``nobs_r_missing`` / ``masked_ivar0`` (``maskbits`` != 0) / ``other_ivar0``

ADDENDUM 1 (requests of the research session, section 7 of the pre-registration): the state of g, i, z (``det`` / ``obs_undet`` / ``unobs``, the definitions of M3b), the entry conditions
T1 / T2 / T3 of ``prior_gi`` (counted only, no constant is computed) and the ``nobs`` diagnostic (also on the 120 control cones of M3 / M3b: ``--control-cones`` / ``--control-arms``).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
import dissect_ls_cones as D  # noqa: E402
import m3b_pattern_constants as M3B  # noqa: E402  (det / seen / nobs per band: the definitions of M3b)
import run_info as RI  # noqa: E402

LS = "desi_legacy_surveys_dr10__"
SN_MIN = 3.0  # the detection threshold of M3 / M3b
Z_EDGES = (20.0, 21.0, 21.5, 22.0, 22.7, 23.5)  # fixed before the data were classified (pre-registration section 3, table 2)
Z_LABELS = ("<20", "20-21", "21-21.5", "21.5-22", "22-22.7", "22.7-23.5", ">=23.5", "no z")
CAUSES = ("no_ls_row", "nobs_r_zero", "nobs_r_missing", "masked_ivar0", "other_ivar0", "low_sn", "detected")
NOT_OBSERVED = CAUSES[:5]  # "r not observed" of the re-judgement: ivar_r is not > 0
MORPH = ("PSF", "REX", "other")
BANDS = "giz"
STATUSES = ("det", "obs_undet", "unobs")
TIERS = ("T1", "T2", "T3")
T2_MISMATCH_LIMIT = 0.01  # the research session's rule, set before the number: more than 1 % of the T2 objects -> T2 is narrowed to "both conditions"
TIER_SHARE_LIMIT = 0.20  # the research session's rule, set before the number: T1 + T2 below 20 % -> prior_gi leaves the candidates
# rejudge README section 2 (Q against the earlier judgement): matched objects and changed labels per arm and r group
REJUDGE_README = {("A_rless", "r_observed"): (3818, 0), ("A_rless", "r_not_observed"): (83363, 1022), ("B_control", "r_observed"): (112615, 0), ("B_control", "r_not_observed"): (13447, 10)}


def _num(d: pd.DataFrame, name: str) -> pd.Series:
    """The Legacy Surveys column ``name`` (its prefixed copy first, then the plain column the pipeline also writes), numeric; NaN where there is none."""
    for c in (LS + name, name):
        if c in d:
            return pd.to_numeric(d[c], errors="coerce")
    return pd.Series(np.nan, index=d.index)


def read_cone(scratch: Path, region: str) -> pd.DataFrame:
    """The independent objects of one cone with the columns of this study (z_AB as in ``dissect_rless_labels.third``)."""
    d = D.top_level(D.read_classified(scratch / "var" / "none" / region))
    t = _num(d, "mw_transmission_z")
    t = t.where((t > 0) & (t <= 1.2), 1.0)
    fz = pd.to_numeric(d["flux_z"], errors="coerce") if "flux_z" in d else pd.Series(np.nan, index=d.index)
    cat = d["catalogs"].astype(str) if "catalogs" in d else pd.Series("", index=d.index)
    out = pd.DataFrame({"region": region, "object_id": d["object_id"].astype(str).to_numpy(), "ra": pd.to_numeric(d["ra"], errors="coerce").to_numpy(), "dec": pd.to_numeric(d["dec"], errors="coerce").to_numpy(),
                        "has_ls": cat.str.contains("DESI Legacy Surveys DR10", regex=False).to_numpy(), "z_ab": (22.5 - 2.5 * np.log10((fz / t).where(fz > 0))).to_numpy(),
                        "ls_type": (d[LS + "type"] if LS + "type" in d else pd.Series(np.nan, index=d.index)).to_numpy(), "nobs_r": _num(d, "nobs_r").to_numpy(), "flux_r": _num(d, "flux_r").to_numpy(),
                        "ivar_r": pd.to_numeric(d[LS + "flux_ivar_r"], errors="coerce").to_numpy() if LS + "flux_ivar_r" in d else np.full(len(d), np.nan),
                        "maskbits": _num(d, "maskbits").to_numpy(), "none": d["primary_class"].to_numpy() if "primary_class" in d else np.full(len(d), None, dtype=object)})
    p = M3B.photometry_b(d.reset_index(drop=True))  # det_b (S/N >= 3), seen_b (ivar > 0), nobs_b: the definitions of M3b
    for b in BANDS:
        out[f"det_{b}"], out[f"seen_{b}"], out[f"nobs_{b}"] = p[f"det_{b}"].to_numpy(bool), p[f"seen_{b}"].to_numpy(bool), p[f"nobs_{b}"].to_numpy(float)
    return out


def assign_cause(x: pd.DataFrame) -> pd.Series:
    """Exactly one cause per object, the rules of section 2 of the pre-registration."""
    ivar = x["ivar_r"].to_numpy(float)
    robs = ivar > 0
    with np.errstate(invalid="ignore"):
        sn = x["flux_r"].to_numpy(float) * np.sqrt(np.where(robs, ivar, np.nan))
    nobs = x["nobs_r"].to_numpy(float)
    mask = x["maskbits"].to_numpy(float)
    has = x["has_ls"].to_numpy(bool)
    c = np.full(len(x), "", dtype=object)
    c[robs & (sn >= SN_MIN)] = "detected"
    c[robs & ~(sn >= SN_MIN)] = "low_sn"  # a NaN flux with a positive ivar is not detected
    no = ~robs
    c[no & ~has] = "no_ls_row"
    c[no & has & (nobs == 0)] = "nobs_r_zero"
    c[no & has & np.isnan(nobs)] = "nobs_r_missing"
    seen = no & has & (nobs > 0)
    c[seen & (np.nan_to_num(mask, nan=0.0) != 0)] = "masked_ivar0"
    c[seen & (np.nan_to_num(mask, nan=0.0) == 0)] = "other_ivar0"
    # a negative nobs would be nothing of the above: it is listed under nobs_r_missing, never dropped
    c[no & has & (nobs < 0)] = "nobs_r_missing"
    return pd.Series(c, index=x.index)


def z_bin(z) -> pd.Series:
    z = np.asarray(z, dtype=float)
    lab = np.full(len(z), Z_LABELS[-1], dtype=object)
    ok = np.isfinite(z)
    idx = np.searchsorted(np.asarray(Z_EDGES), z[ok], side="right")
    lab[ok] = np.asarray(Z_LABELS, dtype=object)[idx]
    return pd.Series(lab)


def morph_group(t) -> pd.Series:
    s = pd.Series(t).astype(str).str.strip().str.upper()
    return pd.Series(np.where(s == "PSF", "PSF", np.where(s == "REX", "REX", "other")))


def join_rejudge(x: pd.DataFrame, slim: pd.DataFrame) -> pd.DataFrame:
    """``x`` + the ``pzr_rc`` label of the re-judgement's Q run.  A key match is believed only when z_AB, LS type, ``ivar_r`` and the ``none`` label agree (the re-judgement's own rule);
    the others get ``matched`` False / ``fields_agree`` False and ``pzr_rc`` empty -- they are counted by ``reconcile``, never dropped."""
    s = slim[["region", "object_id", "z_ab", "ls_type", "ivar_r", "none", "pzr_rc"]].copy()
    s["object_id"] = s["object_id"].astype(str)
    m = x.merge(s, on=["region", "object_id"], how="left", suffixes=("", "_slim"), indicator=True)
    matched = (m["_merge"] == "both").to_numpy()
    same_z = np.isclose(m["z_ab"].astype(float), m["z_ab_slim"].astype(float), rtol=0, atol=1e-6, equal_nan=True)
    same_t = (m["ls_type"].fillna("-").astype(str) == m["ls_type_slim"].fillna("-").astype(str)).to_numpy()
    same_r = np.isclose(m["ivar_r"].astype(float), m["ivar_r_slim"].astype(float), rtol=1e-9, atol=0, equal_nan=True)
    same_c = (m["none"].astype(str) == m["none_slim"].astype(str)).to_numpy()
    agree = matched & same_z & same_t & same_r & same_c
    m["matched"], m["fields_agree"] = matched, agree
    m["pzr_rc"] = np.where(agree, m["pzr_rc"], None)
    m["differs_none_pzr_rc"] = np.where(agree, m["none"].astype(str) != m["pzr_rc"].astype(str), None)
    m["_n_z"], m["_n_t"], m["_n_r"], m["_n_c"] = ~same_z & matched, ~same_t & matched, ~same_r & matched, ~same_c & matched
    return m.drop(columns=["z_ab_slim", "ls_type_slim", "ivar_r_slim", "none_slim", "_merge"])


def join_old(x: pd.DataFrame, old: pd.DataFrame) -> pd.DataFrame:
    """The ``pzr_rc`` label of the earlier judgement and whether it changed against Q: the "changed" of the re-judgement README (ADDENDUM 2).  The match rule is the re-judgement's own
    (``rejudge_compare.match_objects``): same region and ``object_id``, and the same z_AB, LS type and ``ivar_r``; the others have no old label and are counted, not dropped."""
    o = old[["region", "object_id", "z_ab", "ls_type", "ivar_r", "pzr_rc"]].copy()
    o["object_id"] = o["object_id"].astype(str)
    m = x[["region", "object_id", "z_ab", "ls_type", "ivar_r"]].merge(o, on=["region", "object_id"], how="left", suffixes=("", "_old"), indicator=True)
    if len(m) != len(x):
        raise SystemExit("the earlier judgement has a duplicated (region, object_id): the join would add rows")
    ok = ((m["_merge"] == "both").to_numpy()
          & np.isclose(m["z_ab"].astype(float), m["z_ab_old"].astype(float), rtol=0, atol=1e-6, equal_nan=True)
          & (m["ls_type"].fillna("-").astype(str) == m["ls_type_old"].fillna("-").astype(str)).to_numpy()
          & np.isclose(m["ivar_r"].astype(float), m["ivar_r_old"].astype(float), rtol=1e-9, atol=0, equal_nan=True))
    x = x.copy()
    x["matched_old"] = ok
    x["old_pzr_rc"] = np.where(ok, m["pzr_rc"], None)
    x["changed_old_to_Q_pzr_rc"] = np.where(ok & x["fields_agree"].to_numpy(bool), x["old_pzr_rc"].astype(str) != x["pzr_rc"].astype(str), None)
    return x


def _count(x: pd.DataFrame, keys: list[str]) -> pd.DataFrame:
    return x.groupby(keys, observed=True, dropna=False).size().rename("n").reset_index()


def band_state(x: pd.DataFrame, b: str) -> np.ndarray:
    """``det`` (S/N >= 3) / ``obs_undet`` (not detected, ``nobs > 0``) / ``unobs`` (not detected, ``nobs`` 0 or NaN) of band ``b``."""
    det = x[f"det_{b}"].to_numpy(bool)
    seen = x[f"nobs_{b}"].to_numpy(float) > 0
    return np.where(det, "det", np.where(seen, "obs_undet", "unobs")).astype(object)


def assign_tier(x: pd.DataFrame, strict: bool = False) -> pd.Series:
    """The entry conditions of the three steps of ``prior_gi`` (counting only): T1 = g and i detected; T2 = not T1, z and i detected, g observed but not detected
    (``nobs_g > 0``; ``strict``: also ``flux_ivar_g > 0``); T3 = everything else."""
    det_g, det_i, det_z = (x[f"det_{b}"].to_numpy(bool) for b in "giz")
    g_obs = ~det_g & (x["nobs_g"].to_numpy(float) > 0)
    if strict:
        g_obs &= x["seen_g"].to_numpy(bool)
    t1 = det_g & det_i
    t2 = ~t1 & det_z & det_i & g_obs
    return pd.Series(np.where(t1, "T1", np.where(t2, "T2", "T3")), index=x.index)


def prepare(x: pd.DataFrame) -> pd.DataFrame:
    """The derived columns the tables share: group, z bin, morphology, the band states and the tiers."""
    x = x.copy()
    x["group"] = np.where(x["cause"].isin(NOT_OBSERVED), "r_not_observed", "r_observed")
    x["zbin"] = z_bin(x["z_ab"]).to_numpy()
    x["morph"] = morph_group(x["ls_type"]).to_numpy()
    x["ls_type_text"] = x["ls_type"].fillna("(none)").astype(str)
    for b in BANDS:
        x[f"st_{b}"] = band_state(x, b)
    x["tier"] = assign_tier(x).to_numpy()
    x["tier_strict"] = assign_tier(x, strict=True).to_numpy()
    return x


def _strata(sub: pd.DataFrame):
    """(stratum type, stratum, mask): the whole set, each cause, each morphology group, each z bin."""
    yield "all", "all", np.ones(len(sub), bool)
    for c in CAUSES:
        yield "cause", c, (sub["cause"] == c).to_numpy()
    for m in MORPH:
        yield "morph", m, (sub["morph"] == m).to_numpy()
    for z in Z_LABELS:
        yield "zbin", z, (sub["zbin"] == z).to_numpy()


def _arm_group_sets(x: pd.DataFrame):
    for a in [*sorted(x["arm"].unique()), "ALL"]:
        sa = x if a == "ALL" else x[x["arm"] == a]
        for g in ("r_not_observed", "r_observed", "all"):
            yield a, g, (sa if g == "all" else sa[sa["group"] == g])


def band_tables(x: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """Tables 8-10 of the pre-registration's ADDENDUM 1: band states, the joint states of arm A's r-not-observed objects, the tiers."""
    st, tr = [], []
    for a, g, sub in _arm_group_sets(x):
        for stype, label, m in _strata(sub):
            s = sub[m]
            n = len(s)
            for b in BANDS:
                cnt = s[f"st_{b}"].value_counts()
                obs = int(cnt.get("det", 0) + cnt.get("obs_undet", 0))
                for state in STATUSES:
                    st.append(dict(arm=a, group=g, stratum_type=stype, stratum=label, band=b, state=state, n=int(cnt.get(state, 0)), n_stratum=n, share=int(cnt.get(state, 0)) / n if n else np.nan,
                                   n_observed=obs, share_observed=obs / n if n else np.nan))
            row = dict(arm=a, group=g, stratum_type=stype, stratum=label, n_stratum=n)
            for t in TIERS:
                row[f"n_{t}"] = int((s["tier"] == t).sum())
            row["n_T2_strict"] = int((s["tier_strict"] == "T2").sum())
            for t in TIERS:
                row[f"share_{t}"] = row[f"n_{t}"] / n if n else np.nan
            row["share_T1_T2"] = (row["n_T1"] + row["n_T2"]) / n if n else np.nan
            row["share_T1_T2_strict"] = (row["n_T1"] + row["n_T2_strict"]) / n if n else np.nan
            tr.append(row)
    a_no = x[(x["arm"] == "A_rless") & (x["group"] == "r_not_observed")]
    joint = a_no.groupby(["st_g", "st_i", "st_z"]).size().rename("n").reset_index().sort_values("n", ascending=False).reset_index(drop=True) if len(a_no) else pd.DataFrame(columns=["st_g", "st_i", "st_z", "n"])
    joint["share"] = joint["n"] / len(a_no) if len(a_no) else np.nan
    return {"band_status.csv": pd.DataFrame(st), "band_status_joint_A.csv": joint, "tier_share.csv": pd.DataFrame(tr)}


def nobs_diag(samples: dict[str, pd.DataFrame]) -> dict[str, pd.DataFrame]:
    """Tables 11-12: ``nobs`` against ``flux_ivar`` per band, and among the T2-condition objects (z and i detected, g not detected) the split of g by (``nobs_g``, ``flux_ivar_g``).
    ``samples``: name -> a frame with ``det_b`` / ``seen_b`` / ``nobs_b`` columns (the 120 control cones of M3b, or the objects of this study)."""
    rows, t2 = [], []
    for name, P in samples.items():
        for b in BANDS:
            nobs, seen = P[f"nobs_{b}"].to_numpy(float), P[f"seen_{b}"].to_numpy(bool)
            pos, zero, nan = nobs > 0, nobs == 0, np.isnan(nobs)
            rows.append(dict(sample=name, band=b, n=len(P), nobs_pos_ivar_pos=int((pos & seen).sum()), nobs_pos_ivar_nonpos=int((pos & ~seen).sum()), nobs_zero_ivar_pos=int((zero & seen).sum()),
                             nobs_zero_ivar_nonpos=int((zero & ~seen).sum()), nobs_nan_ivar_pos=int((nan & seen).sum()), nobs_nan_ivar_nonpos=int((nan & ~seen).sum())))
        cond = P["det_z"].to_numpy(bool) & P["det_i"].to_numpy(bool) & ~P["det_g"].to_numpy(bool)
        ng, sg = P["nobs_g"].to_numpy(float)[cond], P["seen_g"].to_numpy(bool)[cond]
        a, b_, c, d = int(((ng > 0) & sg).sum()), int(((ng > 0) & ~sg).sum()), int((ng == 0).sum()), int(np.isnan(ng).sum())
        # ADDENDUM 3: the request also asked for ``nobs == 0`` with ``flux_ivar > 0`` among the T2-condition objects; C is split by ivar (the C column stays the total).
        c_pos, c_nonpos = int(((ng == 0) & sg).sum()), int(((ng == 0) & ~sg).sum())
        t2.append(dict(sample=name, n_objects=len(P), n_t2_condition=int(cond.sum()), A_nobs_pos_ivar_pos=a, B_nobs_pos_ivar_nonpos=b_, C_nobs_zero=c, D_nobs_nan=d,
                       mismatch_share_B_over_AB=b_ / (a + b_) if (a + b_) else np.nan, mismatch_share_B_over_condition=b_ / int(cond.sum()) if cond.sum() else np.nan,
                       C_nobs_zero_ivar_pos=c_pos, C_nobs_zero_ivar_nonpos=c_nonpos))
    return {"nobs_diag.csv": pd.DataFrame(rows), "t2_nobs_diag.csv": pd.DataFrame(t2)}


def criteria(tiers: pd.DataFrame, t2_diag: pd.DataFrame) -> pd.DataFrame:
    """Table 13: the values the two rules of the research session read, with the rules as they were given (before the numbers) and the plain arithmetic comparison; nothing is decided here."""
    a = tiers[(tiers.arm == "A_rless") & (tiers.group == "r_not_observed") & (tiers.stratum_type == "all")]
    v = float(a["share_T1_T2"].iloc[0]) if len(a) else np.nan
    vs = float(a["share_T1_T2_strict"].iloc[0]) if len(a) else np.nan
    rows = [dict(item="arm A r not observed: T1 + T2 share", value=v, rule="below 20 % -> prior_gi leaves the candidates (research session, set before the number)", threshold=TIER_SHARE_LIMIT,
                 arithmetic="below_threshold" if v < TIER_SHARE_LIMIT else "not_below_threshold"),
            dict(item="arm A r not observed: T1 + T2_strict share (information)", value=vs, rule="", threshold=np.nan, arithmetic="")]
    for r in t2_diag.itertuples():
        m = float(r.mismatch_share_B_over_AB)
        rows.append(dict(item=f"{r.sample}: T2-condition objects with nobs_g > 0 but flux_ivar_g not > 0, share of those with nobs_g > 0 (n_condition={r.n_t2_condition})", value=m,
                         rule="more than 1 % of the T2 objects -> T2 is narrowed to both conditions (research session, set before the number)", threshold=T2_MISMATCH_LIMIT,
                         arithmetic=("" if not np.isfinite(m) else "above_threshold" if m > T2_MISMATCH_LIMIT else "not_above_threshold")))
    return pd.DataFrame(rows)


def _pairs(items) -> dict[str, Path]:
    out = {}
    for it in items or []:
        k, _, v = it.partition("=")
        if not v:
            raise SystemExit(f"{it!r}: NAME=PATH expected")
        out[k] = Path(v)
    return out


def tables(x: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """The tables of section 3 of the pre-registration (counts and shares only)."""
    x = prepare(x)
    arms = [*sorted(x["arm"].unique()), "ALL"]

    def per_arm(keys: list[str]) -> pd.DataFrame:
        parts = []
        for a in arms:
            sub = x if a == "ALL" else x[x["arm"] == a]
            c = _count(sub, keys)
            c.insert(0, "arm", a)
            parts.append(c)
        out = pd.concat(parts, ignore_index=True)
        out["share_in_arm"] = out["n"] / out.groupby("arm")["n"].transform("sum") if len(out) else []
        return out

    # 1. cause by arm; ``changed_old_to_Q_pzr_rc`` is the "changed" of the re-judgement README (ADDENDUM 2), ``differs_none_pzr_rc`` the variant effect inside the Q run
    def counts(s: pd.DataFrame) -> dict:
        ao = s[s["matched_old"] & s["fields_agree"]]
        an = s[s["fields_agree"]]
        ch, df = int((ao["changed_old_to_Q_pzr_rc"] == True).sum()), int((an["differs_none_pzr_rc"] == True).sum())  # noqa: E712
        return dict(n=len(s), n_matched_old=len(ao), n_changed_old_to_Q_pzr_rc=ch, share_changed_old_to_Q=ch / len(ao) if len(ao) else np.nan,
                    n_differs_none_pzr_rc=df, share_differs_none_pzr_rc=df / len(an) if len(an) else np.nan)

    rows = []
    for a in arms:
        sub = x if a == "ALL" else x[x["arm"] == a]
        n_arm = len(sub)
        for grp, causes in (("r_not_observed", NOT_OBSERVED), ("r_observed", CAUSES[5:])):
            for cs in causes:
                s = sub[sub["cause"] == cs]
                rows.append(dict(arm=a, group=grp, cause=cs, share_in_arm=len(s) / n_arm if n_arm else np.nan, **counts(s)))
            g = sub[sub["group"] == grp]
            rows.append(dict(arm=a, group=grp, cause="(group total)", share_in_arm=len(g) / n_arm if n_arm else np.nan, **counts(g)))
    t1 = pd.DataFrame(rows)
    t2 = per_arm(["cause", "zbin"])
    t2["zbin"] = pd.Categorical(t2["zbin"], categories=Z_LABELS, ordered=True)
    t2["cause"] = pd.Categorical(t2["cause"], categories=CAUSES, ordered=True)
    t2 = t2.sort_values(["arm", "cause", "zbin"]).reset_index(drop=True)
    t3 = per_arm(["cause", "morph"])
    t3["cause"] = pd.Categorical(t3["cause"], categories=CAUSES, ordered=True)
    t3["morph"] = pd.Categorical(t3["morph"], categories=MORPH, ordered=True)
    t3 = t3.sort_values(["arm", "cause", "morph"]).reset_index(drop=True)
    t3b = per_arm(["cause", "ls_type_text"]).sort_values(["arm", "cause", "n"], ascending=[True, True, False]).reset_index(drop=True)
    ag = x[x["fields_agree"]]
    t4b = ag.groupby(["cause", "none", "pzr_rc"], observed=True).size().rename("n").reset_index() if len(ag) else pd.DataFrame(columns=["cause", "none", "pzr_rc", "n"])
    t4b = t4b[t4b["none"] != t4b["pzr_rc"]].reset_index(drop=True)
    ao = x[x["matched_old"] & x["fields_agree"]]
    t4 = ao.groupby(["cause", "old_pzr_rc", "pzr_rc"], observed=True).size().rename("n").reset_index() if len(ao) else pd.DataFrame(columns=["cause", "old_pzr_rc", "pzr_rc", "n"])
    t4 = t4[t4["old_pzr_rc"] != t4["pzr_rc"]].reset_index(drop=True)
    bits = []
    mk = x[x["cause"] == "masked_ivar0"]
    for b in range(0, 31):
        have = (mk["maskbits"].fillna(0).astype("int64").to_numpy() >> b) & 1
        if have.sum():
            bits.append(dict(bit=b, n=int(have.sum()), share_of_masked=float(have.mean()), **{f"n_{a}": int(have[(mk["arm"] == a).to_numpy()].sum()) for a in sorted(x["arm"].unique())}))
    t5 = pd.DataFrame(bits, columns=["bit", "n", "share_of_masked", *[f"n_{a}" for a in sorted(x["arm"].unique())]])
    return {"cause_by_arm.csv": t1, "cause_by_z.csv": t2, "cause_by_morph.csv": t3, "cause_by_type.csv": t3b, "cause_changed_matrix.csv": t4, "cause_differs_none_pzr_rc_matrix.csv": t4b, "maskbits_bits.csv": t5}


def reconcile(x: pd.DataFrame, slim: pd.DataFrame, old: pd.DataFrame) -> pd.DataFrame:
    """Re-run against the re-judgement's Q run (counts) and the README numbers of the re-judgement (3,818 / 83,363 / 112,615 / 13,447; changed 0 / 1,022 / 0 / 10, the earlier ``pzr_rc`` against Q)."""
    rows = [dict(item="independent objects of the re-run", n=len(x)), dict(item="objects of the re-judgement Q run (objects_slim)", n=len(slim)), dict(item="objects of the earlier judgement (objects_slim)", n=len(old)),
            dict(item="key matched with Q", n=int(x["matched"].sum())), dict(item="key matched and z_AB, LS type, ivar_r, none label agree (the re-judgement's rule)", n=int(x["fields_agree"].sum())),
            dict(item="  of the key matched: z_AB differs", n=int(x["_n_z"].sum())), dict(item="  LS type differs", n=int(x["_n_t"].sum())), dict(item="  ivar_r differs", n=int(x["_n_r"].sum())),
            dict(item="  none label differs", n=int(x["_n_c"].sum())), dict(item="re-run objects without a key match", n=int((~x["matched"]).sum())),
            dict(item="slim objects not in the re-run", n=int(len(slim) - x["matched"].sum())), dict(item="re-run objects matched with the earlier judgement (the re-judgement's rule)", n=int(x["matched_old"].sum()))]
    for (arm, grp), (n_ref, ch_ref) in REJUDGE_README.items():
        g = x[(x["arm"] == arm) & (x["matched_old"]) & (x["fields_agree"]) & (np.where(x["cause"].isin(NOT_OBSERVED), "r_not_observed", "r_observed") == grp)]
        rows.append(dict(item=f"{arm} {grp}: matched with the earlier judgement (re-run)", n=len(g), readme=n_ref))
        rows.append(dict(item=f"{arm} {grp}: pzr_rc changed, earlier judgement -> Q (re-run)", n=int((g["changed_old_to_Q_pzr_rc"] == True).sum()), readme=ch_ref))  # noqa: E712
        rows.append(dict(item=f"{arm} {grp}: none != pzr_rc inside Q (not the README's changed)", n=int((g["differs_none_pzr_rc"] == True).sum())))  # noqa: E712
    return pd.DataFrame(rows)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--scratch", type=Path, required=True)
    ap.add_argument("--arms", type=Path, required=True)
    ap.add_argument("--slim", type=Path, required=True)
    ap.add_argument("--old-slim", type=Path, required=True, help="objects_slim.csv.gz of the earlier judgement (rless_third/results)")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--control-cones", nargs="*", default=[], help="NAME=ROOT of the control cones of M3 / M3b (ROOT/var/none/<region>/classified_objects.csv) for the nobs diagnostic")
    ap.add_argument("--control-arms", nargs="*", default=[], help="NAME=arms.csv of those cones (the B_control rows are read)")
    a = ap.parse_args()
    t0 = RI.start()
    arms = pd.read_csv(a.arms)
    arms = arms[[(a.scratch / "var" / "none" / r / "classified_objects.csv").exists() for r in arms.region]]
    if arms.empty:
        raise SystemExit(f"no cone of {a.arms} has a classified table under {a.scratch}/var/none")
    frames = []
    for r in arms.itertuples():
        f = read_cone(a.scratch, r.region)
        f.insert(0, "arm", r.arm)
        frames.append(f)
    x = pd.concat(frames, ignore_index=True)
    x["cause"] = assign_cause(x).to_numpy()
    slim = pd.read_csv(a.slim, low_memory=False)
    x = join_rejudge(x, slim)
    old = pd.read_csv(a.old_slim, low_memory=False)
    x = join_old(x, old)
    a.out.mkdir(parents=True, exist_ok=True)
    rec = reconcile(x, slim, old)
    rec.to_csv(a.out / "reconcile.csv", index=False)
    for name, t in tables(x).items():
        t.to_csv(a.out / name, index=False)
    xp = prepare(x)
    bt = band_tables(xp)
    samples = {"rless_third_A_rless": xp[xp["arm"] == "A_rless"], "rless_third_B_control": xp[xp["arm"] == "B_control"]}
    cones, carms = _pairs(a.control_cones), _pairs(a.control_arms)
    if cones:
        samples = {"m3_control": M3B.load(cones, carms), **samples}
    nd = nobs_diag(samples)
    for name, t in {**bt, **nd, "criteria.csv": criteria(bt["tier_share.csv"], nd["t2_nobs_diag.csv"])}.items():
        t.to_csv(a.out / name, index=False)
    cols = ["region", "object_id", "ra", "dec", "arm", "cause", "z_ab", "ls_type", "nobs_r", "flux_r", "ivar_r", "maskbits", "none", "pzr_rc", "differs_none_pzr_rc", "old_pzr_rc", "changed_old_to_Q_pzr_rc", "matched", "fields_agree", "matched_old"]
    x[cols].to_csv(a.out / "objects_cause.csv.gz", index=False, float_format="%.9g")
    n_pos_nobs0 = int(((x["ivar_r"] > 0) & (x["nobs_r"] == 0)).sum())
    pd.DataFrame([dict(item="ivar_r > 0 with nobs_r == 0 (prediction C4)", n=n_pos_nobs0)]).to_csv(a.out / "ivar_pos_nobs0.csv", index=False)
    # ADDENDUM 3: where those objects are (arm x cause; counts only; maskbits != 0 counted, not interpreted)
    pn = x[(x["ivar_r"] > 0) & (x["nobs_r"] == 0)]
    by = pn.groupby(["arm", "cause"]).agg(n=("object_id", "size"), n_maskbits_nonzero=("maskbits", lambda s: int((s.fillna(0) != 0).sum()))).reset_index()
    by.to_csv(a.out / "ivar_pos_nobs0_by_arm_cause.csv", index=False)
    print(rec.to_string(index=False))
    print(x.assign(group=np.where(x["cause"].isin(NOT_OBSERVED), "r_not_observed", "r_observed")).groupby(["arm", "group", "cause"]).size().to_string())
    RI.write_args(a, t0=t0, note="PREREG_RLESS_MISSING_CAUSE_2026-12-06: r missing causes (counts only)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
