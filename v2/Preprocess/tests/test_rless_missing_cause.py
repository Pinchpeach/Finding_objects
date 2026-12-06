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
    return len(s)


def _run(tmp_path, root, out):
    a = type("A", (), {"scratch": root, "arms": tmp_path / "arms.csv", "slim": tmp_path / "slim.csv.gz", "out": out})()
    old = sys.argv
    sys.argv = ["x", "--scratch", str(root), "--arms", str(a.arms), "--slim", str(a.slim), "--out", str(out)]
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
    assert zero.n == 2 and zero.n_changed_none_to_pzr_rc == 1  # the two nobs_r == 0 objects are a galaxy and a star: only the star changes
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
    assert r["independent objects of the re-run"] == 7 and r["key matched"] == 7 and r["  of the key matched: z_AB differs"] == 1
    assert r["key matched and z_AB, LS type, ivar_r, none label agree (the re-judgement's rule)"] == 6
    obj = pd.read_csv(out / "objects_cause.csv.gz")
    assert len(obj) == 7 and (~obj["fields_agree"]).sum() == 1  # still in the table, flagged


def test_an_arm_without_a_classified_table_stops_the_tool(tmp_path):
    root = tmp_path / "empty"
    (root / "var" / "none").mkdir(parents=True)
    pd.DataFrame({"arm": ["A_rless"], "region": ["tA_x"]}).to_csv(tmp_path / "arms.csv", index=False)
    pd.DataFrame({"arm": [], "region": [], "object_id": [], "z_ab": [], "ls_type": [], "ivar_r": [], "none": [], "pzr_rc": []}).to_csv(tmp_path / "slim.csv.gz", index=False)
    old = sys.argv
    sys.argv = ["x", "--scratch", str(root), "--arms", str(tmp_path / "arms.csv"), "--slim", str(tmp_path / "slim.csv.gz"), "--out", str(tmp_path / "o")]
    try:
        with pytest.raises(SystemExit):
            R.main()
    finally:
        sys.argv = old
