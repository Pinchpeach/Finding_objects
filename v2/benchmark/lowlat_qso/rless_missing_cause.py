#!/usr/bin/env python3
"""r-missing causes of the third r-less sample (PREREG_RLESS_MISSING_CAUSE_2026-12-06.md): counts and an object table, nothing is chosen here.

    python rless_missing_cause.py --scratch SCRATCH --arms rless_third/arms.csv --slim results_2026-12-06_rejudge/Q/objects_slim.csv.gz --out DIR

``SCRATCH`` holds ``var/none/<region>/classified_objects.csv`` (the real pipeline, variant ``none``, classified under the Q settings of the re-judgement
``V2_POSERR_UNITS=legacy V2_ASSOC_AMBIG=none V2_SPEC_Z=legacy``).  ``--slim`` is the ``objects_slim.csv.gz`` of the re-judgement's Q run: its ``pzr_rc`` label and the
fields (z_AB, LS type, ``ivar_r``, ``none`` label) the re-run must reproduce.

Every independent object (``parent_object_id`` empty) gets exactly one ``cause`` (rules of section 2 of the pre-registration, in this order):
    ``ivar_r > 0`` ("r observed" of the re-judgement)   ``low_sn`` (S/N_r < 3) / ``detected``
    otherwise ("r not observed")                         ``no_ls_row`` / ``nobs_r_zero`` / ``nobs_r_missing`` / ``masked_ivar0`` (``maskbits`` != 0) / ``other_ivar0``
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
import run_info as RI  # noqa: E402

LS = "desi_legacy_surveys_dr10__"
SN_MIN = 3.0  # the detection threshold of M3 / M3b
Z_EDGES = (20.0, 21.0, 21.5, 22.0, 22.7, 23.5)  # fixed before the data were classified (pre-registration section 3, table 2)
Z_LABELS = ("<20", "20-21", "21-21.5", "21.5-22", "22-22.7", "22.7-23.5", ">=23.5", "no z")
CAUSES = ("no_ls_row", "nobs_r_zero", "nobs_r_missing", "masked_ivar0", "other_ivar0", "low_sn", "detected")
NOT_OBSERVED = CAUSES[:5]  # "r not observed" of the re-judgement: ivar_r is not > 0
MORPH = ("PSF", "REX", "other")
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
    m["changed"] = np.where(agree, m["none"].astype(str) != m["pzr_rc"].astype(str), None)
    m["_n_z"], m["_n_t"], m["_n_r"], m["_n_c"] = ~same_z & matched, ~same_t & matched, ~same_r & matched, ~same_c & matched
    return m.drop(columns=["z_ab_slim", "ls_type_slim", "ivar_r_slim", "none_slim", "_merge"])


def _count(x: pd.DataFrame, keys: list[str]) -> pd.DataFrame:
    return x.groupby(keys, observed=True, dropna=False).size().rename("n").reset_index()


def tables(x: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """The tables of section 3 of the pre-registration (counts and shares only)."""
    x = x.copy()
    x["group"] = np.where(x["cause"].isin(NOT_OBSERVED), "r_not_observed", "r_observed")
    x["zbin"] = z_bin(x["z_ab"]).to_numpy()
    x["morph"] = morph_group(x["ls_type"]).to_numpy()
    x["ls_type_text"] = x["ls_type"].fillna("(none)").astype(str)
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

    # 1. cause by arm, with the changed labels
    rows = []
    for a in arms:
        sub = x if a == "ALL" else x[x["arm"] == a]
        n_arm = len(sub)
        for grp, causes in (("r_not_observed", NOT_OBSERVED), ("r_observed", CAUSES[5:])):
            for cs in causes:
                s = sub[sub["cause"] == cs]
                ag = s[s["fields_agree"]]
                rows.append(dict(arm=a, group=grp, cause=cs, n=len(s), share_in_arm=len(s) / n_arm if n_arm else np.nan, n_matched_with_rejudge=len(ag), n_changed_none_to_pzr_rc=int((ag["changed"] == True).sum()),  # noqa: E712
                                 share_changed=float((ag["changed"] == True).sum() / len(ag)) if len(ag) else np.nan))  # noqa: E712
            g = sub[sub["group"] == grp]
            ag = g[g["fields_agree"]]
            rows.append(dict(arm=a, group=grp, cause="(group total)", n=len(g), share_in_arm=len(g) / n_arm if n_arm else np.nan, n_matched_with_rejudge=len(ag), n_changed_none_to_pzr_rc=int((ag["changed"] == True).sum()),  # noqa: E712
                             share_changed=float((ag["changed"] == True).sum() / len(ag)) if len(ag) else np.nan))  # noqa: E712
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
    t4 = ag.groupby(["cause", "none", "pzr_rc"], observed=True).size().rename("n").reset_index() if len(ag) else pd.DataFrame(columns=["cause", "none", "pzr_rc", "n"])
    t4 = t4[t4["none"] != t4["pzr_rc"]].reset_index(drop=True)
    bits = []
    mk = x[x["cause"] == "masked_ivar0"]
    for b in range(0, 31):
        have = (mk["maskbits"].fillna(0).astype("int64").to_numpy() >> b) & 1
        if have.sum():
            bits.append(dict(bit=b, n=int(have.sum()), share_of_masked=float(have.mean()), **{f"n_{a}": int(have[(mk["arm"] == a).to_numpy()].sum()) for a in sorted(x["arm"].unique())}))
    t5 = pd.DataFrame(bits, columns=["bit", "n", "share_of_masked", *[f"n_{a}" for a in sorted(x["arm"].unique())]])
    return {"cause_by_arm.csv": t1, "cause_by_z.csv": t2, "cause_by_morph.csv": t3, "cause_by_type.csv": t3b, "cause_changed_matrix.csv": t4, "maskbits_bits.csv": t5}


def reconcile(x: pd.DataFrame, slim: pd.DataFrame) -> pd.DataFrame:
    """Re-run against the re-judgement's Q run (counts) and the README numbers of the re-judgement (3,818 / 83,363 / 112,615 / 13,447; changed 0 / 1,022 / 0 / 10)."""
    rows = [dict(item="independent objects of the re-run", n=len(x)), dict(item="objects of the re-judgement Q run (objects_slim)", n=len(slim)),
            dict(item="key matched", n=int(x["matched"].sum())), dict(item="key matched and z_AB, LS type, ivar_r, none label agree (the re-judgement's rule)", n=int(x["fields_agree"].sum())),
            dict(item="  of the key matched: z_AB differs", n=int(x["_n_z"].sum())), dict(item="  LS type differs", n=int(x["_n_t"].sum())), dict(item="  ivar_r differs", n=int(x["_n_r"].sum())),
            dict(item="  none label differs", n=int(x["_n_c"].sum())), dict(item="re-run objects without a key match", n=int((~x["matched"]).sum())),
            dict(item="slim objects not in the re-run", n=int(len(slim) - x["matched"].sum()))]
    for (arm, grp), (n_ref, ch_ref) in REJUDGE_README.items():
        g = x[(x["arm"] == arm) & (x["fields_agree"]) & (np.where(x["cause"].isin(NOT_OBSERVED), "r_not_observed", "r_observed") == grp)]
        rows.append(dict(item=f"{arm} {grp}: matched (re-run)", n=len(g), readme=n_ref))
        rows.append(dict(item=f"{arm} {grp}: changed none -> pzr_rc (re-run)", n=int((g["changed"] == True).sum()), readme=ch_ref))  # noqa: E712
    return pd.DataFrame(rows)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--scratch", type=Path, required=True)
    ap.add_argument("--arms", type=Path, required=True)
    ap.add_argument("--slim", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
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
    a.out.mkdir(parents=True, exist_ok=True)
    rec = reconcile(x, slim)
    rec.to_csv(a.out / "reconcile.csv", index=False)
    for name, t in tables(x).items():
        t.to_csv(a.out / name, index=False)
    cols = ["region", "object_id", "ra", "dec", "arm", "cause", "z_ab", "ls_type", "nobs_r", "flux_r", "ivar_r", "maskbits", "none", "pzr_rc", "changed", "matched", "fields_agree"]
    x[cols].to_csv(a.out / "objects_cause.csv.gz", index=False, float_format="%.9g")
    n_pos_nobs0 = int(((x["ivar_r"] > 0) & (x["nobs_r"] == 0)).sum())
    pd.DataFrame([dict(item="ivar_r > 0 with nobs_r == 0 (prediction C4)", n=n_pos_nobs0)]).to_csv(a.out / "ivar_pos_nobs0.csv", index=False)
    print(rec.to_string(index=False))
    print(x.assign(group=np.where(x["cause"].isin(NOT_OBSERVED), "r_not_observed", "r_observed")).groupby(["arm", "group", "cause"]).size().to_string())
    RI.write_args(a, t0=t0, note="PREREG_RLESS_MISSING_CAUSE_2026-12-06: r missing causes (counts only)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
