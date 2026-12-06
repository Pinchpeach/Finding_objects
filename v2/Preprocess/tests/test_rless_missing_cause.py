"""The r-missing cause tables (PREREG_RLESS_MISSING_CAUSE_2026-12-06.md) on synthetic classified tables: one cause per object, counts add up, ra/dec are kept, a disagreeing re-judgement object is counted."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

V2 = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(V2 / "benchmark" / "lowlat_qso"))
import rless_missing_cause as R  # noqa: E402

LS = R.LS


def _x(rows):
    """rows: (has_ls, nobs_r, flux_r, ivar_r, maskbits)"""
    return pd.DataFrame(rows, columns=["has_ls", "nobs_r", "flux_r", "ivar_r", "maskbits"])


def test_every_object_gets_exactly_one_cause_by_the_rules_of_section_2():
    x = _x([
        (False, np.nan, np.nan, np.nan, np.nan),  # no LS row
        (True, 0, 0.0, 0.0, 0),  # nobs_r == 0
        (True, np.nan, np.nan, 0.0, 0),  # nobs_r missing
        (True, 2, 1.0, 0.0, 4),  # observed, ivar 0, maskbits set
        (True, 2, 1.0, 0.0, 0),  # observed, ivar 0, no maskbits
        (True, 2, 1.0, np.nan, np.nan),  # observed, ivar NaN, maskbits NaN -> other
        (True, 3, 2.0, 1.0, 0),  # S/N 2 < 3
        (True, 3, -5.0, 4.0, 0),  # negative flux: not detected
        (True, 3, 6.0, 1.0, 0),  # S/N 6
        (True, 3, 3.0, 1.0, 0),  # S/N exactly 3 is detected
        (True, 3, np.nan, 1.0, 0),  # NaN flux with a positive ivar: not detected
    ])
    c = R.assign_cause(x).tolist()
    assert c == ["no_ls_row", "nobs_r_zero", "nobs_r_missing", "masked_ivar0", "other_ivar0", "other_ivar0", "low_sn", "low_sn", "detected", "detected", "low_sn"]
    assert set(c) <= set(R.CAUSES)


def test_the_two_groups_of_the_rejudgement_follow_ivar_r():
    x = _x([(True, 5, 9.0, 1.0, 0), (True, 0, 0.0, 0.0, 0), (False, np.nan, np.nan, np.nan, np.nan), (True, 2, 0.5, 4.0, 0)])
    c = R.assign_cause(x)
    robs = (x["ivar_r"] > 0).to_numpy()
    assert (c.isin(R.NOT_OBSERVED).to_numpy() == ~robs).all()


def test_z_bins_use_the_fixed_edges_and_a_missing_z_has_its_own_bin():
    b = R.z_bin([19.99, 20.0, 21.49, 21.5, 22.69, 22.7, 23.49, 23.5, 30.0, np.nan]).tolist()
    assert b == ["<20", "20-21", "21-21.5", "21.5-22", "22-22.7", "22.7-23.5", "22.7-23.5", ">=23.5", ">=23.5", "no z"]


def test_morphology_groups_psf_rex_and_everything_else():
    assert R.morph_group(["PSF", "REX", "DEV", "EXP", "SER", None, "psf"]).tolist() == ["PSF", "REX", "other", "other", "other", "other", "PSF"]


def _cone(root: Path, region: str, rows: list[dict]):
    d = root / "var" / "none" / region
    d.mkdir(parents=True)
    out = []
    for i, r in enumerate(rows):
        out.append({"object_id": f"OBJ{i:06d}", "ra": 10.0 + i * 0.001, "dec": -20.0 + i * 0.001, "catalogs": "Gaia DR3; DESI Legacy Surveys DR10" if r.get("has_ls", True) else "Gaia DR3", "flux_z": r.get("flux_z", 5.0),
                    LS + "mw_transmission_z": 0.9, LS + "type": r.get("type", "PSF"), LS + "nobs_r": r.get("nobs_r", 3), LS + "flux_r": r.get("flux_r", 5.0), LS + "flux_ivar_r": r.get("ivar_r", 1.0),
                    LS + "maskbits": r.get("maskbits", 0), "primary_class": r.get("cls", "STAR")})
        for b in "giz":  # (flux, ivar, nobs) of the other bands: S/N 5 and three images unless a row says otherwise
            f, iv, nb = r.get(b, (5.0, 1.0, 3))
            out[-1].update({LS + f"flux_{b}": f, LS + f"flux_ivar_{b}": iv, LS + f"nobs_{b}": nb, LS + f"mw_transmission_{b}": 0.9})
    pd.DataFrame(out).to_csv(d / "classified_objects.csv", index=False)


def _tree(tmp_path):
    root = tmp_path / "scratch"
    _cone(root, "tA_x", [dict(nobs_r=0, ivar_r=0.0, flux_r=0.0, type="REX", cls="GALAXY"), dict(nobs_r=0, ivar_r=0.0, flux_r=0.0, type="PSF", cls="STAR"), dict(nobs_r=2, ivar_r=1.0, flux_r=1.0, type="REX"),
                         dict(has_ls=False, ivar_r=np.nan, nobs_r=np.nan, flux_r=np.nan, type=None)])
    _cone(root, "tB_x", [dict(nobs_r=3, ivar_r=0.0, flux_r=0.0, maskbits=8, type="DEV"), dict(nobs_r=3, ivar_r=1.0, flux_r=9.0), dict(nobs_r=3, ivar_r=0.0, flux_r=0.0, maskbits=0)])
    pd.DataFrame({"arm": ["A_rless", "B_control"], "region": ["tA_x", "tB_x"]}).to_csv(tmp_path / "arms.csv", index=False)
    return root


def _slim(tmp_path, root, flip_one=False):
    x = pd.concat([R.read_cone(root, r) for r in ("tA_x", "tB_x")], ignore_index=True)
    arm = np.where(x["region"] == "tA_x", "A_rless", "B_control")
    s = pd.DataFrame({"arm": arm, "region": x["region"], "object_id": x["object_id"], "z_ab": x["z_ab"], "ls_type": x["ls_type"], "ivar_r": x["ivar_r"], "none": x["none"]})
    s["pzr_rc"] = np.where(s["none"] == "STAR", "GALAXY", s["none"])  # every star becomes a galaxy: the changed objects are the stars
    if flip_one:
        s.loc[s.index[0], "z_ab"] = s.loc[s.index[0], "z_ab"] + 1.0  # one object whose fields no longer agree
    s.to_csv(tmp_path / "slim.csv.gz", index=False)
    old = s.copy()
    old["z_ab"] = x["z_ab"].to_numpy()  # the earlier judgement saw the unflipped z_AB
    old.loc[1, "pzr_rc"] = "STAR"  # object 1 (the star with nobs_r == 0 of cone tA_x): STAR in the earlier judgement, GALAXY in Q -> the README's "changed"
    old.to_csv(tmp_path / "old_slim.csv.gz", index=False)
    return len(s)


def _run(tmp_path, root, out):
    a = type("A", (), {"scratch": root, "arms": tmp_path / "arms.csv", "slim": tmp_path / "slim.csv.gz", "out": out})()
    old = sys.argv
    sys.argv = ["x", "--scratch", str(root), "--arms", str(a.arms), "--slim", str(a.slim), "--old-slim", str(tmp_path / "old_slim.csv.gz"), "--out", str(out)]
    try:
        assert R.main() == 0
    finally:
        sys.argv = old


def test_command_counts_causes_by_arm_keeps_ra_dec_and_counts_changed_labels(tmp_path):
    root = _tree(tmp_path)
    n = _slim(tmp_path, root)
    out = tmp_path / "out"
    _run(tmp_path, root, out)
    obj = pd.read_csv(out / "objects_cause.csv.gz")
    assert len(obj) == n == 7 and {"ra", "dec"} <= set(obj.columns) and obj["ra"].notna().all() and obj["dec"].notna().all()
    assert obj.set_index("object_id")["cause"].value_counts().to_dict() == {"nobs_r_zero": 2, "detected": 1, "low_sn": 1, "no_ls_row": 1, "masked_ivar0": 1, "other_ivar0": 1}
    t1 = pd.read_csv(out / "cause_by_arm.csv")
    tot = t1[t1.cause == "(group total)"].set_index(["arm", "group"])["n"]
    assert tot[("A_rless", "r_not_observed")] == 3 and tot[("A_rless", "r_observed")] == 1 and tot[("B_control", "r_not_observed")] == 2 and tot[("B_control", "r_observed")] == 1
    assert tot[("ALL", "r_not_observed")] + tot[("ALL", "r_observed")] == 7
    zero = t1[(t1.arm == "A_rless") & (t1.cause == "nobs_r_zero")].iloc[0]
    assert zero.n == 2 and zero.n_differs_none_pzr_rc == 1 and zero.n_changed_old_to_Q_pzr_rc == 1  # a galaxy and a star: only the star differs between none and pzr_rc, and only it changed against the earlier judgement
    tot_a = t1[(t1.arm == "A_rless") & (t1.cause == "(group total)")].set_index("group")
    assert tot_a.loc["r_not_observed", "n_differs_none_pzr_rc"] == 2 and tot_a.loc["r_not_observed", "n_changed_old_to_Q_pzr_rc"] == 1 and tot_a.loc["r_observed", "n_changed_old_to_Q_pzr_rc"] == 0
    mat = pd.read_csv(out / "cause_changed_matrix.csv")
    assert mat.to_dict("records") == [{"cause": "nobs_r_zero", "old_pzr_rc": "STAR", "pzr_rc": "GALAXY", "n": 1}]
    rec = pd.read_csv(out / "reconcile.csv").set_index("item")["n"]
    assert rec["re-run objects matched with the earlier judgement (the re-judgement's rule)"] == 7 and rec["A_rless r_not_observed: pzr_rc changed, earlier judgement -> Q (re-run)"] == 1
    for name in ("cause_by_z.csv", "cause_by_morph.csv", "cause_by_type.csv"):  # every table adds up to the objects
        t = pd.read_csv(out / name)
        assert t[t.arm == "ALL"]["n"].sum() == 7, name
    bits = pd.read_csv(out / "maskbits_bits.csv")
    assert bits.bit.tolist() == [3] and bits.n.tolist() == [1]  # maskbits 8 = bit 3
    assert (out / "run_info.json").exists()


def test_a_re_run_object_that_disagrees_with_the_rejudgement_is_counted_not_dropped(tmp_path):
    root = _tree(tmp_path)
    _slim(tmp_path, root, flip_one=True)
    out = tmp_path / "out"
    _run(tmp_path, root, out)
    r = pd.read_csv(out / "reconcile.csv").set_index("item")["n"]
    assert r["independent objects of the re-run"] == 7 and r["key matched with Q"] == 7 and r["  of the key matched: z_AB differs"] == 1
    assert r["key matched and z_AB, LS type, ivar_r, none label agree (the re-judgement's rule)"] == 6
    obj = pd.read_csv(out / "objects_cause.csv.gz")
    assert len(obj) == 7 and (~obj["fields_agree"]).sum() == 1  # still in the table, flagged


def test_an_arm_without_a_classified_table_stops_the_tool(tmp_path):
    root = tmp_path / "empty"
    (root / "var" / "none").mkdir(parents=True)
    pd.DataFrame({"arm": ["A_rless"], "region": ["tA_x"]}).to_csv(tmp_path / "arms.csv", index=False)
    pd.DataFrame({"arm": [], "region": [], "object_id": [], "z_ab": [], "ls_type": [], "ivar_r": [], "none": [], "pzr_rc": []}).to_csv(tmp_path / "slim.csv.gz", index=False)
    old = sys.argv
    sys.argv = ["x", "--scratch", str(root), "--arms", str(tmp_path / "arms.csv"), "--slim", str(tmp_path / "slim.csv.gz"), "--old-slim", str(tmp_path / "slim.csv.gz"), "--out", str(tmp_path / "o")]
    try:
        with pytest.raises(SystemExit):
            R.main()
    finally:
        sys.argv = old


def _tier_frame(rows):
    """rows: (det_g, det_i, det_z, nobs_g, seen_g)"""
    d = pd.DataFrame(rows, columns=["det_g", "det_i", "det_z", "nobs_g", "seen_g"])
    return d


def test_the_three_steps_of_prior_gi_are_counted_by_their_entry_conditions():
    x = _tier_frame([
        (True, True, False, 3, True),  # g and i detected -> T1 whatever z is
        (True, True, True, 3, True),  # T1
        (False, True, True, 3, True),  # g observed, S/N < 3, z and i detected -> T2 (also strict)
        (False, True, True, 2, False),  # nobs_g > 0 but flux_ivar_g not > 0 -> T2, not T2_strict
        (False, True, True, 0, False),  # g not observed -> T3
        (False, True, True, np.nan, False),  # nobs_g empty -> T3
        (False, True, False, 3, True),  # z not detected -> T3
        (False, False, True, 3, True),  # i not detected -> T3
        (True, False, True, 3, True),  # g detected only with z (no i) -> T3
    ])
    assert R.assign_tier(x).tolist() == ["T1", "T1", "T2", "T2", "T3", "T3", "T3", "T3", "T3"]
    assert R.assign_tier(x, strict=True).tolist() == ["T1", "T1", "T2", "T3", "T3", "T3", "T3", "T3", "T3"]


def test_band_state_separates_detected_observed_undetected_and_unobserved():
    x = pd.DataFrame({"det_g": [True, False, False, False], "nobs_g": [4, 2, 0, np.nan]})
    assert R.band_state(x, "g").tolist() == ["det", "obs_undet", "unobs", "unobs"]


def test_command_writes_the_band_tier_and_nobs_tables_and_the_two_rules_with_plain_arithmetic(tmp_path):
    root = tmp_path / "scratch"
    _cone(root, "tA_x", [dict(nobs_r=0, ivar_r=0.0, flux_r=0.0, g=(1.0, 1.0, 3)),  # r not observed; g S/N 1 (observed, undetected), i z detected -> T2
                         dict(nobs_r=0, ivar_r=0.0, flux_r=0.0),  # r not observed; g i z detected -> T1
                         dict(nobs_r=0, ivar_r=0.0, flux_r=0.0, g=(0.0, 0.0, 0), i=(0.0, 0.0, 0)),  # g, i not observed -> T3
                         dict(nobs_r=0, ivar_r=0.0, flux_r=0.0, g=(1.0, 0.0, 2)),  # nobs_g > 0 but ivar 0 -> T2 by nobs, not strict
                         dict(nobs_r=3, ivar_r=1.0, flux_r=9.0)])  # r observed
    _cone(root, "tB_x", [dict(nobs_r=3, ivar_r=1.0, flux_r=9.0), dict(nobs_r=3, ivar_r=1.0, flux_r=9.0, g=(1.0, 1.0, 3)), dict(nobs_r=3, ivar_r=1.0, flux_r=9.0, g=(1.0, 0.0, 2))])
    pd.DataFrame({"arm": ["A_rless", "B_control"], "region": ["tA_x", "tB_x"]}).to_csv(tmp_path / "arms.csv", index=False)
    _slim(tmp_path, root)
    out = tmp_path / "out"
    old = sys.argv
    sys.argv = ["x", "--scratch", str(root), "--arms", str(tmp_path / "arms.csv"), "--slim", str(tmp_path / "slim.csv.gz"), "--old-slim", str(tmp_path / "old_slim.csv.gz"), "--out", str(out),
                "--control-cones", f"c={root}", "--control-arms", f"c={tmp_path / 'arms.csv'}"]
    try:
        assert R.main() == 0
    finally:
        sys.argv = old
    tier = pd.read_csv(out / "tier_share.csv")
    a = tier[(tier.arm == "A_rless") & (tier.group == "r_not_observed") & (tier.stratum_type == "all")].iloc[0]
    assert a.n_stratum == 4 and (a.n_T1, a.n_T2, a.n_T3, a.n_T2_strict) == (1, 2, 1, 1) and a.share_T1_T2 == pytest.approx(0.75) and a.share_T1_T2_strict == pytest.approx(0.5)
    bs = pd.read_csv(out / "band_status.csv")
    g = bs[(bs.arm == "A_rless") & (bs.group == "r_not_observed") & (bs.stratum_type == "all") & (bs.band == "g")].set_index("state")
    assert g.loc["det", "n"] == 1 and g.loc["obs_undet", "n"] == 2 and g.loc["unobs", "n"] == 1 and g.loc["det", "share_observed"] == pytest.approx(0.75)
    assert bs[(bs.stratum_type == "all") & (bs.arm == "ALL") & (bs.group == "all") & (bs.band == "i")]["n"].sum() == 8
    joint = pd.read_csv(out / "band_status_joint_A.csv")
    assert joint["n"].sum() == 4 and set(joint.columns) == {"st_g", "st_i", "st_z", "n", "share"}
    nd = pd.read_csv(out / "nobs_diag.csv")
    assert set(nd["sample"]) == {"m3_control", "rless_third_A_rless", "rless_third_B_control"} and nd[(nd["sample"] == "m3_control") & (nd.band == "g")].iloc[0].nobs_pos_ivar_nonpos == 1
    t2 = pd.read_csv(out / "t2_nobs_diag.csv").set_index("sample")
    assert t2.loc["rless_third_A_rless", "n_t2_condition"] == 2 and t2.loc["rless_third_A_rless", "A_nobs_pos_ivar_pos"] == 1 and t2.loc["rless_third_A_rless", "B_nobs_pos_ivar_nonpos"] == 1
    assert t2.loc["rless_third_A_rless", "mismatch_share_B_over_AB"] == pytest.approx(0.5)
    assert {"C_nobs_zero_ivar_pos", "C_nobs_zero_ivar_nonpos"} <= set(t2.columns)  # ADDENDUM 3: C is split by ivar
    by = pd.read_csv(out / "ivar_pos_nobs0_by_arm_cause.csv")  # ADDENDUM 3
    assert list(by.columns) == ["arm", "cause", "n", "n_maskbits_nonzero"] and by["n"].sum() == pd.read_csv(out / "ivar_pos_nobs0.csv")["n"].iloc[0]
    cr = pd.read_csv(out / "criteria.csv")
    assert cr.iloc[0].arithmetic == "not_below_threshold" and cr.iloc[0].threshold == 0.2 and "set before the number" in cr.iloc[0].rule
    assert (cr[cr.item.str.startswith("rless_third_A_rless")].arithmetic == "above_threshold").all()


def test_t2_condition_objects_with_nobs_zero_are_split_by_ivar_addendum_3():
    """Among z-detected, i-detected, g-not-detected objects: nobs_g == 0 with ivar_g > 0 and with ivar_g <= 0 are counted apart; the C total stays the sum."""
    def frame(nobs_g, seen_g):
        n = len(nobs_g)
        d = {"det_z": [True] * n, "det_i": [True] * n, "det_g": [False] * n, "nobs_g": nobs_g, "seen_g": seen_g}
        for b in "iz":
            d[f"nobs_{b}"], d[f"seen_{b}"] = [3] * n, [True] * n
        for b in "giz":
            d.setdefault(f"det_{b}", [False] * n)
        return pd.DataFrame(d)
    P = frame([0, 0, 0, 2, 2, np.nan], [True, False, False, True, False, False])
    t2 = R.nobs_diag({"s": P})["t2_nobs_diag.csv"].iloc[0]
    assert (t2.n_t2_condition, t2.C_nobs_zero, t2.C_nobs_zero_ivar_pos, t2.C_nobs_zero_ivar_nonpos) == (6, 3, 1, 2)
    assert (t2.A_nobs_pos_ivar_pos, t2.B_nobs_pos_ivar_nonpos, t2.D_nobs_nan) == (1, 1, 1)
