"""Tests of the N1 COSMOS truth-pairs tool (``benchmark/n1_n3/n1_cosmos_lib.py``, ``n1_cosmos_truth.py``): every count against a hand-made answer, on a synthetic stage-1 table and a synthetic truth.

Nothing here runs the real stage 1 (the identity checks that need it are ``n1_cosmos_truth.py check``, run on real fields before any value is read); ``n1_chance_match.run_stage1`` is replaced by a
stand-in that writes the hand-made table, so ``measure_field`` / ``cmd_run`` / ``cmd_report`` / ``cmd_check`` are tested end to end on a world whose every verdict is known.

THE WORLD (field centre (10, 0), radius 4' -> the edge rule keeps anchors within 210'' of the centre; positions are (east, north) offsets in arcsec from (10, 0)):
truth sources (id: position, HSC i, IRAC ch1 flux F1, UltraVISTA Ks flux FK)
  T0 (0, 100) i22 F1 10 | T1 (4, 100) i23 F1 4 | T2 (0, 112) i21 F1 100 | T3 (30, 100) i26 (not in R) F1 50 | T4 (-1.5, -100) i22 F1 10 | T5 (1.5, -100) i22 F1 6 | T6 (50, 0) i22 F1 1 FK 3 |
  T7 (-100, 50) i22, no flux at all
anchors, expected counterparts (AllWISE: s = 6.1/2.355 = 2.59'', 3 FWHM = 18.3''; 2MASS: s = 1.06'', 3 FWHM = 7.5''):
  A1 AllWISE (0.5, 100): w(T0) = 9.81, w(T1) = 1.60 (ratio 0.16 < 0.25), T2 is 11.5'' away with w = 0.005, T3 is beyond reach  -> dominant T0, acceptable {T0}
  A2 AllWISE (0, -100): w(T4) = 8.46, w(T5) = 5.07 (ratio 0.6)                                                               -> dominant T4, acceptable {T4, T5}
  A3 2MASS (50, 0): only T6 has a Ks flux                                                                                     -> dominant T6, acceptable {T6}
  A4 AllWISE (0, 215): OUTSIDE the edge rule (215'' > 210'')
  A5 AllWISE (-100, 50): the only source in reach (T7) has no flux                                                           -> no expected counterpart
optical rows (cut of AllWISE 1.75, 2MASS PSC 2.5; ``out`` = nsep strictly above it)
  G1 (A1): o1 LS at T0, nsep 1.0 (in) | o2 SDSS at T1, nsep 2.0 (out) | o3 PS1 at 0.28'' from T0, nsep 3.0 (out) | o4 LS with no truth source near, nsep 2.2 (out) | o5 Gaia at T0, nsep 2.0 (out; descriptive)
       + a row that is not matched, a GALEX row (not a pair catalogue)
  G2 (A2): o6 LS at T5, nsep 2.5 (out) | o7 LS at T4, nsep 1.75 (exactly the cut: in)
  G3 (A3): o8 LS at T6, nsep 2.5 (exactly the cut: in) | o9 SDSS at 2'' from T6 (no truth within 0.6''), nsep 2.6 (out)
  G4 (A4): o12 LS, nsep 3.0 (out; the anchor is outside the edge: not counted)
  G5 (A5): o10 LS 2'' from T7, nsep 1.0 (in) | o11 LS at T7, nsep 3.0 (out)
  G6 anchored on a Legacy Surveys row (no IR anchor): not a pair
verdicts (lenient / strict): o1 c/c, o2 w/w, o3 c/c, o4 u/u, o6 c/w, o7 c/c, o8 c/c, o9 u/u, o10 u/u, o11 u/u (A5 has no expected counterpart), o5 (Gaia) c/c.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

V2 = Path(__file__).resolve().parents[2]
TOOL = V2 / "benchmark" / "n1_n3"
sys.path.insert(0, str(TOOL))
sys.path.insert(0, str(V2 / "benchmark"))
import n1_chance_lib as C  # noqa: E402
import n1_chance_match as CM  # noqa: E402
import n1_cosmos_lib as CL  # noqa: E402
import n1_cosmos_truth as T  # noqa: E402
import n1n3_lib as L  # noqa: E402
import n1n3_measure as M  # noqa: E402

REAL_REQUIRE_ISOLATED_NETWORK = M.require_isolated_network
AW, TM = C.AW, C.TM
LS, SDSS, PS1, GAIA = "DESI Legacy Surveys DR10", "SDSS DR18 PhotoObj", "Pan-STARRS1 DR2 MeanObject", "Gaia DR3"
THR = {AW: 1.75, TM: 2.5}
RA0, DEC0, RAD = 10.0, 0.0, 4.0


def pos(east: float, north: float):
    return (RA0 + east / 3600.0, DEC0 + north / 3600.0)  # dec ~ 0: cos(dec) = 1 to 1e-6


TRUTH = pd.DataFrame({
    "ra": [pos(*p)[0] for p in ((0, 100), (4, 100), (0, 112), (30, 100), (-1.5, -100), (1.5, -100), (50, 0), (-100, 50))],
    "dec": [pos(*p)[1] for p in ((0, 100), (4, 100), (0, 112), (30, 100), (-1.5, -100), (1.5, -100), (50, 0), (-100, 50))],
    "HSCimagAuto": [22.0, 23.0, 21.0, 26.0, 22.0, 22.0, 22.0, 22.0],
    "FIRACCH1": [10.0, 4.0, 100.0, 50.0, 10.0, 6.0, 1.0, np.nan],
    "FUVISTAKs": [0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 3.0, np.nan],
})  # fmt: skip
LSINFO = pd.DataFrame({"catalog_object_id": ["L1", "L4", "L6", "L7", "L8", "L10", "L11", "L12"], "ls_type": ["PSF", "EXP", "REX", "DEV", "PSF", "SER", "DUP", "PSF"], "ls_flux_r": ["10", "0.5", "3", "", "1.0", "5", "5", "5"]})


def rows(*groups) -> pd.DataFrame:
    """Stage-1 rows.  A group = (object_id, anchor catalogue, anchor position, [(detection_id, catalog, catalog_object_id, input_file, source_row, sigma, status, nsep, own position or None), ...])."""
    out = []
    for oid, anchor, apos, members in groups:
        for det, cat, cid, f, srow, sigma, status, nsep, own in members:
            own = apos if own is None else own
            out.append(dict(object_id=oid, detection_id=det, input_file=f, source_row=srow, catalog=cat, catalog_object_id=cid, ra=own[0], dec=own[1], poserr_arcsec=sigma, association_status=status,
                            normalized_separation=nsep, match_separation_arcsec=None if nsep is None else nsep * 0.4, object_anchor_catalog=anchor, object_ra=apos[0], object_dec=apos[1]))  # fmt: skip
    return pd.DataFrame(out)


def ir(cat, i, sigma=0.3):
    stem = "allwise_x" if cat == AW else "twomass_x"
    return (f"{stem}:{i}", cat, f"{stem[0]}{i + 1}", f"{stem}.csv", i, sigma, "new", None, None)


def opt(det, cat, cid, nsep, own=None, status="matched"):
    return (det, cat, cid, "", None, None, status, nsep, None if own is None else pos(*own))


def world() -> pd.DataFrame:
    return rows(
        ("OBJ1", AW, pos(0.5, 100), [ir(AW, 0), opt("o1", LS, "L1", 1.0, (0, 100)), opt("o2", SDSS, "S2", 2.0, (4, 100)), opt("o3", PS1, "P3", 3.0, (0.2, 100.2)), opt("o4", LS, "L4", 2.2, (100, 100)),
                                       opt("o5", GAIA, "G5", 2.0, (0, 100)), opt("o13", LS, "L13", 5.0, (0, 100), status="ambiguous_new"), opt("o14", "GALEX AIS", "X14", 9.0, (0, 100))]),
        ("OBJ2", AW, pos(0, -100), [opt("o6", LS, "L6", 2.5, (1.5, -100)), opt("o7", LS, "L7", 1.75, (-1.5, -100)), ir(AW, 1)]),  # the optical rows come first: the anchor position is the group's, not the first row's
        ("OBJ3", TM, pos(50, 0), [ir(TM, 0), opt("o8", LS, "L8", 2.5, (50, 0)), opt("o9", SDSS, "S9", 2.6, (52, 0))]),
        ("OBJ4", AW, pos(0, 215), [ir(AW, 2), opt("o12", LS, "L12", 3.0, (0, 215.3))]),
        ("OBJ5", AW, pos(-100, 50), [ir(AW, 3), opt("o10", LS, "L10", 1.0, (-100, 52)), opt("o11", LS, "L11", 3.0, (-100, 50))]),
        ("OBJ6", LS, pos(-60, -60), [opt("o15", LS, "L15", None, status="new"), opt("o16", SDSS, "S16", 0.5, (-60, -60)), ir(AW, 4)[:7] + (1.0, None)]),
    )  # fmt: skip


EXPECT = {  # detection id -> (out, lenient, strict)
    "o1": (False, "correct", "correct"), "o2": (True, "wrong", "wrong"), "o3": (True, "correct", "correct"), "o4": (True, "unknown", "unknown"), "o5": (True, "correct", "correct"),
    "o6": (True, "correct", "wrong"), "o7": (False, "correct", "correct"), "o8": (False, "correct", "correct"), "o9": (True, "unknown", "unknown"), "o10": (False, "unknown", "unknown"),
    "o11": (True, "unknown", "unknown"), "o12": (True, "unknown", "unknown"),
}  # fmt: skip


def tables(assoc=None, truth=None, ls=None):
    return CL.measure_tables(world() if assoc is None else assoc, TRUTH if truth is None else truth, THR, LSINFO if ls is None else ls, RA0, DEC0, RAD)


@pytest.fixture(scope="module")
def tabs():
    return tables()


def verdict_of(pairs: pd.DataFrame, det: str):
    r = pairs[pairs.detection_id == det].iloc[0]
    return bool(r.out), r.verdict_lenient, r.verdict_strict


# ---- the locked fields -----------------------------------------------------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("name", [f"deep_cosmos_{i}" for i in range(1, 10)] + ["DEEP_COSMOS_3", " deep_cosmos_4 ", "deepcosmos5", "deep_cosmos_07"])
def test_the_calibration_fields_are_accepted(name):
    assert CL.canonical_field(name) == f"deep_cosmos_{int(name.strip().lower().replace('deepcosmos', 'deep_cosmos_').split('_')[-1])}"


@pytest.mark.parametrize("name", [*CL.LOCKED_FIELDS, "DEEP_COSMOS_10", "deepcosmos26", "deep_cosmos_010", "deep_cosmos_0", "deep_cosmos_27", "cosmos_1", "deep_cosmos_1/", "../deep_cosmos_12", "deep_cosmos_1x", "", "1", "deep_cosmos_-1"])
def test_the_locked_fields_and_every_other_name_are_refused(name):
    with pytest.raises(CL.LockedFieldError):
        CL.canonical_field(name)


def test_a_list_with_one_locked_name_is_refused_whole_and_repeats_and_empty_lists_too():
    with pytest.raises(CL.LockedFieldError, match="LOCKED"):
        CL.canonical_fields(["deep_cosmos_1", "deep_cosmos_2", "deep_cosmos_17"])
    with pytest.raises(CL.LockedFieldError, match="twice"):
        CL.canonical_fields(["deep_cosmos_1", "deepcosmos1"])
    with pytest.raises(CL.LockedFieldError):
        CL.canonical_fields([])
    assert CL.canonical_fields(["deep_cosmos_5", "deep_cosmos_1"]) == ["deep_cosmos_5", "deep_cosmos_1"]


def test_the_field_lists_are_the_calibration_split_and_the_locked_rest():
    assert CL.FIELDS == tuple(f"deep_cosmos_{i}" for i in range(1, 10)) and len(CL.LOCKED_FIELDS) == 17 and not set(CL.FIELDS) & set(CL.LOCKED_FIELDS)
    assert set(CL.SENSITIVITY_FIELDS) == {"deep_cosmos_1", "deep_cosmos_2", "deep_cosmos_4", "deep_cosmos_5", "deep_cosmos_8"} <= set(CL.FIELDS)


# ---- the truth ids and the expected counterparts -----------------------------------------------------------------------------------------------------------------------------
def test_the_truth_id_is_the_nearest_reference_source_within_0_6_arcsec():
    t = pd.DataFrame(dict(ra=[10.0, 10.0 + 0.5 / 3600, 10.0 + 5.0 / 3600, 10.0 + 1000.0 / 3600], dec=[0.0] * 4, HSCimagAuto=[24.0, 22.0, np.nan, 25.0], FIRACCH1=1.0, FUVISTAKs=1.0))
    # source 0 (i 24) and 1 (i 22, 0.5'' east) are in R; 2 (no i) and 3 (i = 25, NOT < 25) are not
    ids = CL.truth_ids([10.0 + 0.4 / 3600, 10.0 + 0.7 / 3600, 10.0 + 5.0 / 3600, 10.0 + 1000.0 / 3600, 10.0 - 0.59 / 3600, 10.0 - 0.61 / 3600, np.nan], [0.0] * 6 + [0.0], t)
    assert ids.tolist() == [1, 1, -1, -1, 0, -1, -1]  # 0.4'': both within, source 1 is nearer (0.1''); 0.7'': source 1 at 0.2'' (source 0 is 0.7''); the unreferenced ones give -1; 0.59'' yes, 0.61'' no; NaN position -1


def test_the_expected_counterparts_of_the_anchors(tabs):
    a = tabs["anchors"].set_index("anchor_detection_id")
    assert (a.loc["allwise_x:0", "dom"], a.loc["allwise_x:0", "n_acc"]) == (0, 1)  # A1: T1 is at 0.16 of the dominant weight, below 0.25
    assert (a.loc["allwise_x:1", "dom"], a.loc["allwise_x:1", "n_acc"]) == (4, 2)  # A2: T5 at 0.6
    assert (a.loc["twomass_x:0", "dom"], a.loc["twomass_x:0", "n_acc"]) == (6, 1)  # A3: the Ks column is used for 2MASS
    assert (a.loc["allwise_x:3", "dom"], a.loc["allwise_x:3", "n_acc"]) == (-1, 0)  # A5: the only source in reach has no flux
    exp = CL.expectations(tabs["anchors"], TRUTH)
    assert set(exp.loc[tabs["anchors"].anchor_detection_id == "allwise_x:1", "acc"].iloc[0]) == {4, 5}


def test_the_acceptable_set_threshold_is_a_quarter_of_the_dominant_weight_and_all_truth_sources_count_not_only_the_reference_set():
    s = 6.1 / 2.355
    # a second source at r with F so that w2 / w1 is just above / below 0.25 (same flux 10 for the dominant, at 0)
    r = 3.0
    f_above, f_below = 10.0 * 0.26 / np.exp(-0.5 * (r / s) ** 2), 10.0 * 0.24 / np.exp(-0.5 * (r / s) ** 2)
    for f2, n_expected in ((f_above, 2), (f_below, 1)):
        t = pd.DataFrame(dict(ra=[10.0, 10.0 + r / 3600], dec=[0.0, 0.0], HSCimagAuto=[22.0, 27.0], FIRACCH1=[10.0, f2], FUVISTAKs=[0.0, 0.0]))  # the second source is NOT in R (i 27)
        a = pd.DataFrame(dict(anchor=[AW], anchor_ra=[10.0], anchor_dec=[0.0]))
        assert len(CL.expectations(a, t).acc.iloc[0]) == n_expected


def test_a_truth_table_without_the_flux_column_of_an_anchor_catalogue_stops():
    t = TRUTH.drop(columns=["FIRACCH1"])
    with pytest.raises(KeyError, match="FIRACCH1"):
        tables(truth=t)


def test_the_source_weight_is_the_definitions_and_zero_beyond_three_fwhm_or_without_flux():
    s = 6.1 / 2.355
    w = CL.source_weight(TRUTH, [0, 3, 7, -1], [pos(0.5, 100)[0]] * 4, [pos(0.5, 100)[1]] * 4, "FIRACCH1", 6.1)
    assert w[0] == pytest.approx(10.0 * np.exp(-0.5 * (0.5 / s) ** 2), rel=1e-3)
    assert w[1] == 0.0 and w[2] == 0.0 and w[3] == 0.0  # T3 is 29.5'' away (> 18.3''); T7 has no flux; id -1


def test_a_source_with_a_negative_or_zero_flux_has_no_weight():
    t = TRUTH.copy()
    t.loc[0, "FIRACCH1"], t.loc[1, "FIRACCH1"] = -10.0, 0.0  # a negative flux (a non-detection of the catalogue) must not become a negative weight
    w = CL.source_weight(t, [0, 1], [pos(0.5, 100)[0]] * 2, [pos(0.5, 100)[1]] * 2, "FIRACCH1", 6.1)
    assert (w == 0.0).all()


def test_an_anchor_of_another_catalogue_has_no_expected_counterpart_and_the_others_keep_theirs():
    a = pd.DataFrame(dict(anchor=[GAIA, AW], anchor_ra=[pos(0.5, 100)[0]] * 2, anchor_dec=[pos(0.5, 100)[1]] * 2))
    e = CL.expectations(a, TRUTH)
    assert list(e.dom) == [-1, 0] and e.acc.iloc[0] == () and e.acc.iloc[1] == (0,)  # the same position: the Gaia row gets nothing, the AllWISE row T0


def test_the_anchor_position_is_the_groups_own_not_the_first_rows():
    w = world()
    w.loc[w.detection_id == "o6", ["ra", "dec"]] += 2.0 / 3600.0  # the first row of OBJ2 (an optical row) is 2'' off the anchor in both coordinates
    a = CL.anchor_table(w, RA0, DEC0, RAD).set_index("object_id")
    assert a.loc["OBJ2", "anchor_ra"] == pytest.approx(pos(0, -100)[0], abs=1e-12) and a.loc["OBJ2", "anchor_dec"] == pytest.approx(pos(0, -100)[1], abs=1e-12)


# ---- the verdicts --------------------------------------------------------------------------------------------------------------------------------------------------------------------------
def test_the_verdict_table():
    # (t, dom, acc) -> (lenient, strict)
    cases = [((3, 3, (3,)), ("correct", "correct")), ((5, 3, (3, 5)), ("correct", "wrong")), ((4, 3, (3, 5)), ("wrong", "wrong")), ((-1, 3, (3,)), ("unknown", "unknown")),
             ((3, -1, ()), ("unknown", "unknown")), ((-1, -1, ()), ("unknown", "unknown")), ((3, 5, (3, 5)), ("correct", "wrong"))]  # fmt: skip
    for (t, d, a), want in cases:
        assert tuple(x[0] for x in CL.verdicts([t], [d], [a])) == want


def test_every_pair_of_the_world_gets_its_hand_made_verdict(tabs):
    p = tabs["pairs"]
    for det, want in EXPECT.items():
        assert verdict_of(p, det) == want, det
    assert set(p.detection_id) == set(EXPECT) and len(p) == 12


def test_the_pair_table_holds_the_right_rows(tabs):
    p = tabs["pairs"].set_index("detection_id")
    assert "o13" not in p.index and "o14" not in p.index and "o15" not in p.index and "o16" not in p.index  # not matched / not a pair catalogue / a group anchored on an optical row
    assert p.loc["o5", "catalog"] == GAIA and not p.loc["o5", "rule"] and p.loc[["o1", "o2", "o3", "o4", "o6", "o7", "o8", "o9", "o10", "o11", "o12"], "rule"].all()
    assert p.loc["o7", "out"] == False and p.loc["o8", "out"] == False and p.loc["o6", "out"] == True  # noqa: E712  # exactly at the cut is in (strict >), AllWISE 1.75 and 2MASS 2.5
    assert p.loc["o1", "threshold"] == 1.75 and p.loc["o8", "threshold"] == 2.5  # the cut of the ANCHOR's catalogue
    assert p.loc["o12", "in_edge"] == False and p.loc["o2", "in_edge"] == True  # noqa: E712
    assert p.loc["o3", "truth_id"] == 0 and p.loc["o4", "truth_id"] == -1 and p.loc["o9", "truth_id"] == -1  # 0.28'' from T0; no source within 0.6''
    assert p.loc["o11", "dom"] == -1 and p.loc["o11", "truth_id"] == 7


def test_a_pair_without_a_separation_is_not_out_and_is_flagged():
    w = world()
    w.loc[w.detection_id == "o2", "normalized_separation"] = np.nan
    p = CL.build_pairs(w, THR).set_index("detection_id")
    assert p.loc["o2", "nsep_missing"] and not p.loc["o2", "out"] and not p.loc["o1", "nsep_missing"]
    assert "o2" not in set(CL.main_scope(CL.judge(p.reset_index(), tabs_anchors(w), CL.expectations(tabs_anchors(w), TRUTH), TRUTH)).detection_id)


def tabs_anchors(w):
    return CL.anchor_table(w, RA0, DEC0, RAD)


def test_the_rule_rows_are_m_rows_row_for_row_and_a_difference_is_counted():
    w = world()
    pairs = CL.build_pairs(w, THR)
    assert CL.rule_identity_mismatches(pairs, w, THR) == 0
    assert len(L.m_rows(w, THR)) == int(pairs.rule.sum())
    assert CL.rule_identity_mismatches(pairs[pairs.detection_id != "o2"], w, THR) == 1  # a row lost
    assert CL.rule_identity_mismatches(pairs.assign(out=~pairs.out), w, THR) == int(pairs.rule.sum())  # every ``out`` flipped
    assert CL.rule_identity_mismatches(pairs.assign(threshold=pairs.threshold + 1.0), w, THR) == int(pairs.rule.sum())
    assert CL.rule_identity_mismatches(pairs.assign(object_id="OBJX"), w, THR) == int(pairs.rule.sum())
    assert CL.rule_identity_mismatches(pairs.assign(anchor="2MASS PSC"), w, THR) > 0


def test_a_pair_table_that_is_not_m_rows_is_counted_in_the_premises(monkeypatch):
    real = L.m_rows
    monkeypatch.setattr(L, "m_rows", lambda *args, **kw: real(*args, **kw).iloc[1:])  # the N1 table lost a row: this tool's rule rows are not m_rows any more
    assert tables()["premise"]["n_rule_identity_mismatch"] == 1


def test_the_premises_of_the_world_hold(tabs):
    pr = tabs["premise"]
    assert pr["n_anchor_rows_not_one"] == 0 and pr["n_anchor_not_at_position"] == 0 and pr["n_rule_identity_mismatch"] == 0 and pr["n_rule_nsep_missing"] == 0
    assert pr["n_anchors_in_edge"] == 4 and pr["n_truth_rows"] == 8 and pr["n_reference"] == 7 and pr["n_pair_position_missing"] == 0


def test_the_premise_counts_read_the_rule_rows_the_reference_set_and_the_anchors_without_pairs():
    w = world()
    for det, n_rule in (("o5", 0), ("o2", 1)):  # a Gaia row (not the rule cell) or an SDSS row (rule cell) without a separation
        w2 = w.copy()
        w2.loc[w2.detection_id == det, "normalized_separation"] = np.nan
        assert tables(assoc=w2)["premise"]["n_rule_nsep_missing"] == n_rule
    t = TRUTH.copy()
    t.loc[3, "HSCimagAuto"] = 25.0  # i = 25 is NOT in R (i < 25)
    assert tables(truth=t)["premise"]["n_reference"] == 7
    ir_only = w[w.catalog.isin([AW, TM])]
    a = tables(assoc=ir_only)["anchors"]
    assert (a.n_pairs_rule == 0).all() and (a.n_out_rule == 0).all() and len(a) == 5 and len(tables(assoc=ir_only)["pairs"]) == 0  # five IR anchors (the infrared member of the group anchored on an LS row is not one)


def test_the_anchor_table_counts_pairs_and_edge(tabs):
    a = tabs["anchors"].set_index("anchor_detection_id")
    assert a.in_edge.to_dict() == {"allwise_x:0": True, "allwise_x:1": True, "twomass_x:0": True, "allwise_x:2": False, "allwise_x:3": True}
    assert a.n_pairs_rule.astype(int).to_dict() == {"allwise_x:0": 4, "allwise_x:1": 2, "twomass_x:0": 2, "allwise_x:2": 1, "allwise_x:3": 2}
    assert a.n_out_rule.astype(int).to_dict() == {"allwise_x:0": 3, "allwise_x:1": 1, "twomass_x:0": 1, "allwise_x:2": 1, "allwise_x:3": 1}
    assert len(a) == 5  # the group anchored on an optical row is not an anchor


def test_the_content_of_wrong_pairs(tabs):
    p = tabs["pairs"].set_index("detection_id")
    s = 6.1 / 2.355
    r2 = p.loc["o2"]  # SDSS row at T1: wrong; T1 is 3.5'' from A1 and 4.0'' from the dominant T0
    assert r2.dist_anchor_arcsec == pytest.approx(3.5, abs=0.01) and r2.dist_dom_arcsec == pytest.approx(4.0, abs=0.01)
    assert r2.w_ratio == pytest.approx(0.4 * np.exp(-0.5 * (3.5**2 - 0.5**2) / s**2), rel=1e-3)
    r6 = p.loc["o6"]  # strict wrong: T5 is 1.5'' from A2 and 3.0'' from the dominant T4; same distance, F 6 against 10
    assert r6.dist_dom_arcsec == pytest.approx(3.0, abs=0.01) and r6.w_ratio == pytest.approx(0.6, rel=1e-6)
    assert np.isnan(p.loc["o4", "dist_anchor_arcsec"]) and np.isnan(p.loc["o11", "w_ratio"])  # no truth id; no dominant source
    r1 = p.loc["o1"]  # a correct pair: its truth source IS the dominant source (truth id 0 is a valid id)
    assert r1.dist_dom_arcsec == pytest.approx(0.0, abs=1e-6) and r1.w_ratio == pytest.approx(1.0) and r1.dist_anchor_arcsec == pytest.approx(0.5, abs=0.01)


# ---- the strata ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------
def test_the_strata_of_the_pairs(tabs):
    p = tabs["pairs"].set_index("detection_id")
    assert p.loc[["o1", "o2", "o3", "o5"], "opt_catalog"].tolist() == ["LS", "SDSS", "PS1", "Gaia"]
    assert p.loc[["o1", "o4", "o6", "o7", "o8", "o10", "o11", "o12"], "type_group"].tolist() == ["PSF/REX", "EXP/DEV/SER", "PSF/REX", "EXP/DEV/SER", "PSF/REX", "EXP/DEV/SER", "other", "PSF/REX"]
    assert p.loc[["o1", "o4", "o6", "o7", "o8"], "r_stratum"].tolist() == ["r<22", "r>=22", "r<22", "none", "r>=22"]  # r = 20, 23.25, 21.3, none, 22.5
    assert p.loc[["o2", "o3", "o9"], "type_group"].tolist() == ["not LS"] * 3 and p.loc["o2", "r_stratum"] == "not LS"
    # match_separation_arcsec = 0.4 x nsep in the world: bins <1 | 1-2 | 2-3 | 3-4 | 4-6 | >=6
    assert p.loc[["o1", "o2", "o3", "o12"], "sep_bin"].tolist() == ["<1", "<1", "1-2", "1-2"]
    edges = [(0.999, "<1"), (1.0, "1-2"), (1.999, "1-2"), (2.0, "2-3"), (2.999, "2-3"), (3.0, "3-4"), (3.999, "3-4"), (4.0, "4-6"), (5.999, "4-6"), (6.0, ">=6"), (50.0, ">=6"), (float("nan"), "missing")]
    assert [L.bin_label(x, CL.SEP_BINS) for x, _ in edges] == [n for _, n in edges]


def test_the_constants_of_the_definition():
    assert CL.SEED == 20261221 and CL.N_BOOT == 2000 and CL.WRONG_QUANTILES == (5, 25, 50, 75, 95) and CL.KINDS == ("lenient", "strict") and CL.VERDICTS == ("correct", "wrong", "unknown")
    assert CL.RULE_CATALOGS == (LS, SDSS, PS1) and set(CL.DESCRIPTIVE_CATALOGS) == {"Gaia DR3", "SGA-2020", "Galaxy Zoo DESI"} and CL.ANCHOR_SCOPES == ("all", AW, TM)
    assert (CL.MA.ID_RADIUS, CL.MA.REF_MAG, CL.MA.BLEND_REACH, CL.MA.ACCEPT_FRACTION) == (0.6, 25.0, 3.0, 0.25) and CL.MA.LOWRES[AW] == ("FIRACCH1", 6.1) and CL.MA.LOWRES[TM] == ("FUVISTAKs", 2.5)  # the 2.60.9 constants are the ones used
    assert CL.SHORT == {LS: "LS", SDSS: "SDSS", PS1: "PS1", "Gaia DR3": "Gaia", "SGA-2020": "SGA", "Galaxy Zoo DESI": "GalaxyZoo"}


def with_field(pairs: pd.DataFrame, name="deep_cosmos_1") -> pd.DataFrame:
    return pairs.assign(field=name)


def test_the_main_scope_is_rule_catalogues_inside_the_edge_with_a_separation(tabs):
    p = with_field(tabs["pairs"])
    assert sorted(CL.main_scope(p).detection_id) == sorted(["o1", "o2", "o3", "o4", "o6", "o7", "o8", "o9", "o10", "o11"])  # not the Gaia row, not o12 (anchor outside the edge)
    assert sorted(CL.descriptive_scope(p).detection_id) == sorted(["o1", "o2", "o3", "o4", "o5", "o6", "o7", "o8", "o9", "o10", "o11"])
    q = p.copy()
    q.loc[q.detection_id.isin(["o5", "o2"]), "nsep_missing"] = True
    assert "o5" not in set(CL.descriptive_scope(q).detection_id) and "o2" not in set(CL.main_scope(q).detection_id) and "o2" not in set(CL.descriptive_scope(q).detection_id)


def test_the_tally_per_anchor_scope_and_side(tabs):
    anchors = tabs["anchors"].assign(field="deep_cosmos_1")
    fc = CL.field_counts(with_field(tabs["pairs"]), ["deep_cosmos_1"], anchors).set_index(["anchor_scope", "side"])
    assert fc.loc[("AllWISE", "out"), COUNT_ROW].tolist() == [5, 2, 1, 2, 1, 2, 2]  # o2 w/w, o3 c/c, o4 u/u, o6 c/w, o11 u/u
    assert fc.loc[("AllWISE", "in"), COUNT_ROW].tolist() == [3, 2, 0, 1, 2, 0, 1]  # o1, o7, o10
    assert fc.loc[("2MASS PSC", "in"), COUNT_ROW].tolist() == [1, 1, 0, 0, 1, 0, 0] and fc.loc[("2MASS PSC", "out"), COUNT_ROW].tolist() == [1, 0, 0, 1, 0, 0, 1]
    assert fc.loc[("all", "out"), COUNT_ROW].tolist() == [6, 2, 1, 3, 1, 2, 3] and fc.loc[("all", "in"), COUNT_ROW].tolist() == [4, 3, 0, 1, 3, 0, 1]
    assert fc.loc[("AllWISE", "out"), "n_anchors"] == 3 and fc.loc[("2MASS PSC", "out"), "n_anchors"] == 1 and fc.loc[("all", "in"), "n_anchors"] == 4  # anchors inside the edge rule


COUNT_ROW = list(CL.COUNT_COLS)


def test_a_field_without_a_pair_in_a_cell_gets_zeros_so_that_the_bootstrap_sums_every_field(tabs):
    p = with_field(tabs["pairs"])
    fc = CL.field_counts(p, ["deep_cosmos_1", "deep_cosmos_2"])
    z = fc[(fc.field == "deep_cosmos_2")]
    assert len(fc) == 3 * 2 * 2 and len(z) == 3 * 2 and (z[COUNT_ROW] == 0).all().all()  # 3 anchor scopes x 2 sides per field


def test_x1_value_is_the_out_counts(tabs):
    fc = CL.field_counts(with_field(tabs["pairs"]), ["deep_cosmos_1"])
    s = CL.pooled_summary(fc, ["deep_cosmos_1"], "t", n_boot=50)
    x = CL.x1_value(s).set_index(["anchor_scope", "kind"])
    assert x.loc[("all", "lenient"), ["n_out_pairs", "correct_pairs_lost", "wrong_pairs_removed", "unknown_pairs_cut"]].tolist() == [6, 2, 1, 3]
    assert x.loc[("all", "strict"), ["n_out_pairs", "correct_pairs_lost", "wrong_pairs_removed", "unknown_pairs_cut"]].tolist() == [6, 1, 2, 3]
    assert x.loc[("all", "lenient"), "correct_share_of_known"] == pytest.approx(2 / 3)


def test_strata_tables_pool_counts_and_the_descriptive_catalogues_are_marked(tabs):
    p = with_field(tabs["pairs"])
    t = CL.strata_table(p, "opt_catalog", descriptive=True).set_index(["opt_catalog", "anchor_scope", "side"])
    assert t.loc[("LS", "all", "out"), "n_pairs"] == 3 and t.loc[("SDSS", "all", "out"), "n_wrong_lenient"] == 1 and t.loc[("Gaia", "all", "out"), "n_correct_lenient"] == 1
    assert not t.loc[("Gaia", "all", "out"), "in_rule_scope"] and t.loc[("LS", "all", "out"), "in_rule_scope"]
    assert "Gaia" not in set(CL.strata_table(p, "opt_catalog").opt_catalog)  # the rule scope has the three catalogues only
    g = CL.strata_table(p, "type_group").set_index(["type_group", "anchor_scope", "side"])
    assert g.loc[("PSF/REX", "all", "in"), "n_pairs"] == 2  # o1, o8 (o12 is outside the edge)
    assert g.loc[("PSF/REX", "all", "out"), "n_pairs"] == 1 and g.loc[("EXP/DEV/SER", "all", "out"), "n_pairs"] == 1 and g.loc[("EXP/DEV/SER", "all", "out"), "n_unknown_lenient"] == 1  # o6 | o4 (EXP, unknown)
    assert g.loc[("other", "all", "out"), "n_pairs"] == 1 and g.loc[("other", "all", "out"), "n_unknown_lenient"] == 1  # o11, an LS row of type DUP
    assert t.loc[("SDSS", "all", "out"), "p_lenient"] == 0.0 and t.loc[("LS", "all", "in"), "p_lenient"] == 1.0  # SDSS out: o2 wrong, o9 unknown; LS in: o1, o7, o8 correct, o10 unknown


def test_wrong_content_quantiles(tabs):
    w = CL.wrong_content(with_field(tabs["pairs"])).set_index(["anchor_scope", "side", "kind"])
    assert w.loc[("all", "out", "lenient"), "n_wrong"] == 1 and w.loc[("all", "out", "strict"), "n_wrong"] == 2
    assert w.loc[("all", "out", "strict"), "dist_dom_arcsec_q50"] == pytest.approx(3.5, abs=0.01)  # 3.0 (o6) and 4.0 (o2)
    assert w.loc[("all", "in", "lenient"), "n_wrong"] == 0 and np.isnan(w.loc[("all", "in", "lenient"), "dist_dom_arcsec_q50"])
    assert w.loc[("all", "out", "strict"), "w_ratio_q50"] == pytest.approx((0.6 + 0.4 * np.exp(-0.5 * (3.5**2 - 0.5**2) / (6.1 / 2.355) ** 2)) / 2, rel=1e-3)


# ---- intervals -----------------------------------------------------------------------------------------------------------------------------------------------------------------------------
def test_the_wilson_interval_in_fractions():
    lo, hi = CL.wilson(5, 10)
    assert (lo, hi) == pytest.approx((0.2366, 0.7634), abs=1e-3)
    lo, hi = CL.wilson(0, 10)
    assert lo == 0.0 and hi == pytest.approx(0.2775, abs=1e-3)
    assert CL.wilson(10, 10)[1] == 1.0
    assert all(np.isnan(CL.wilson(0, 0)))
    assert CL.p_value(2, 1) == pytest.approx(2 / 3) and np.isnan(CL.p_value(0, 0))


def test_the_field_bootstrap_is_seeded_draws_fields_and_counts_undefined_resamples():
    b1, b2 = CL.field_bootstrap([0, 10], [10, 10]), CL.field_bootstrap([0, 10], [10, 10])
    assert b1 == b2 and b1["lo"] == 0.0 and b1["hi"] == 1.0 and b1["n_undefined"] == 0  # P(both fields 0) = P(both fields 1) = 1/4
    assert CL.field_bootstrap([1, 1], [2, 2])["lo"] == CL.field_bootstrap([1, 1], [2, 2])["hi"] == 0.5
    u = CL.field_bootstrap([5, 0], [10, 0], n_boot=2000)  # a resample that draws only the empty field has no ratio
    assert 0 < u["n_undefined"] < 2000 and u["lo"] == u["hi"] == 0.5
    e = CL.field_bootstrap([], [])
    assert np.isnan(e["lo"]) and np.isnan(e["hi"]) and e["n_undefined"] == 2000
    assert CL.field_bootstrap([3, 7, 5, 2], [10, 10, 10, 10], n_boot=500, seed=7) == CL.field_bootstrap([3, 7, 5, 2], [10, 10, 10, 10], n_boot=500, seed=7)


def test_the_field_bootstrap_interval_is_the_central_95_percent_of_the_seeded_resamples():
    num, den = np.array([3.0, 7, 5, 2, 9, 4, 6]), np.array([10.0, 10, 9, 8, 12, 7, 10])

    def reference(n_boot, seed, lo_q, hi_q):
        w = np.random.default_rng(seed).multinomial(len(num), np.full(len(num), 1.0 / len(num)), size=n_boot).astype(float)
        r = (w @ num) / (w @ den)
        return float(np.percentile(r, lo_q)), float(np.percentile(r, hi_q))

    b = CL.field_bootstrap(num, den)  # the definition's defaults: 2,000 resamples, seed 20261221, 95 %
    assert (CL.N_BOOT, CL.SEED) == (2000, 20261221) and (b["lo"], b["hi"]) == reference(2000, 20261221, 2.5, 97.5)
    b2 = CL.field_bootstrap(num, den, n_boot=300, seed=11)  # the arguments given are the ones used
    assert (b2["lo"], b2["hi"]) == reference(300, 11, 2.5, 97.5)
    assert (b["lo"], b["hi"]) != reference(2000, CL.SEED + 1, 2.5, 97.5)
    b90 = CL.field_bootstrap(num, den, level=90.0)
    assert (b90["lo"], b90["hi"]) == reference(2000, 20261221, 5.0, 95.0)


def hand_counts() -> pd.DataFrame:
    """``field_counts``-shaped table of three fields, anchor scope ``all``, side ``out``: (correct, wrong, unknown) lenient = (8, 2, 4), (3, 7, 0), (0, 0, 5) and strict (4, 6, 4), (1, 9, 0), (0, 0, 5)."""
    rows_ = []
    for f, ln, st in (("deep_cosmos_1", (8, 2, 4), (4, 6, 4)), ("deep_cosmos_2", (3, 7, 0), (1, 9, 0)), ("deep_cosmos_4", (0, 0, 5), (0, 0, 5))):
        for scope in CL.ANCHOR_SCOPES:
            for side in ("in", "out"):
                z = scope != "all" or side != "out"
                rows_.append(dict(field=f, anchor_scope=scope, side=side, n_pairs=0 if z else sum(ln), n_correct_lenient=0 if z else ln[0], n_wrong_lenient=0 if z else ln[1], n_unknown_lenient=0 if z else ln[2],
                                  n_correct_strict=0 if z else st[0], n_wrong_strict=0 if z else st[1], n_unknown_strict=0 if z else st[2]))  # fmt: skip
    return pd.DataFrame(rows_)


def test_the_pooled_summary_pools_counts_and_takes_the_wider_interval():
    s = CL.pooled_summary(hand_counts(), ["deep_cosmos_1", "deep_cosmos_2", "deep_cosmos_4"], "three fields", n_boot=500).set_index(["anchor_scope", "side", "kind"])
    r = s.loc[("all", "out", "lenient")]
    assert (r.n_pairs, r.n_correct, r.n_wrong, r.n_unknown, r.n_fields) == (29, 11, 9, 9, 3) and r.p == pytest.approx(11 / 20) and r.unknown_share == pytest.approx(9 / 29)
    lo, hi = CL.wilson(11, 20)
    assert (r.wilson_lo, r.wilson_hi) == pytest.approx((lo, hi))
    b = CL.field_bootstrap([8, 3, 0], [10, 10, 0], n_boot=500)
    assert (r.boot_lo, r.boot_hi, r.boot_n_undefined) == pytest.approx((b["lo"], b["hi"], b["n_undefined"]))
    assert r.wide_lo == pytest.approx(min(lo, b["lo"])) and r.wide_hi == pytest.approx(max(hi, b["hi"]))
    st = s.loc[("all", "out", "strict")]
    assert (st.n_correct, st.n_wrong) == (5, 15) and st.p == pytest.approx(0.25)
    assert s.loc[("AllWISE", "out", "lenient"), "n_pairs"] == 0 and np.isnan(s.loc[("AllWISE", "out", "lenient"), "p"])
    assert set(s.fields_set) == {"three fields"}


def test_a_subset_of_fields_is_pooled_alone_and_an_undefined_bound_is_left_out_of_the_wide_interval():
    s = CL.pooled_summary(hand_counts(), ["deep_cosmos_2"], "one", n_boot=200).set_index(["anchor_scope", "side", "kind"])
    r = s.loc[("all", "out", "lenient")]
    assert (r.n_pairs, r.n_correct, r.n_wrong, r.n_fields) == (10, 3, 7, 1)
    e = s.loc[("AllWISE", "out", "lenient")]
    assert np.isnan(e.wide_lo) and np.isnan(e.wide_hi)  # nothing known: nothing to interval
    only = hand_counts()
    only.loc[(only.field != "deep_cosmos_1") | (only.anchor_scope != "all") | (only.side != "out"), CL.COUNT_COLS] = 0
    z = CL.pooled_summary(only, ["deep_cosmos_1"], "x", n_boot=100).set_index(["anchor_scope", "side", "kind"]).loc[("all", "out", "lenient")]
    assert z.wide_lo <= z.p <= z.wide_hi


# ---- the contrast with the first N1 measurement ----------------------------------------------------------------------------------------------------------------------------------
def test_the_contrast_table_has_the_cosmos_side_and_copies_the_first_measurement_without_changing_it(tabs):
    ec = pd.DataFrame(dict(arm=["arm A", "arm A", "arm B", "arm A"], scope=["all", "all", "all", "AllWISE"], run=["real", "sh1_aw_N_tm_S", "real", "real"], S_in=[1857, 5, 100, 7], S_out=[482, 6, 50, 8]))
    eq = pd.DataFrame(dict(arm=["arm A", "arm A", "arm A", "arm B"], scope=["AllWISE", "all", "all", "all"], rows=["real (M_out)", "shifted 1' runs pooled (S_out)", "real (M_out)", "real (M_out)"],
                           **{f"sep_arcsec_q{q}": [i + q for i in (100.0, 0.5, 0.25, 0.1)] for q in (5, 25, 50, 75, 95)}))  # the rows that must NOT be copied come first
    c = CL.n1_contrast(with_field(tabs["pairs"]), ec, eq).set_index(["source", "anchor_scope"])
    cos = c.loc[("COSMOS deep_cosmos_1-9", "all")]
    assert (cos.n_pairs, cos.n_out) == (10, 6) and cos.out_share == pytest.approx(0.6)
    assert cos.sep_arcsec_q50 == pytest.approx(np.median([2.0 * 0.4, 3.0 * 0.4, 2.2 * 0.4, 2.5 * 0.4, 2.6 * 0.4, 3.0 * 0.4]))  # separation of the six out pairs (0.4 x nsep in the world)
    a = c.loc[("rless_third arm A (first N1 measurement)", "all")]
    assert (a.n_pairs, a.n_out) == (1857 + 482, 482) and a.out_share == pytest.approx(482 / (1857 + 482)) and a.sep_arcsec_q50 == pytest.approx(50.25)
    b = c.loc[("rless_third arm B (first N1 measurement)", "all")]
    assert (b.n_pairs, b.n_out) == (150, 50) and b.sep_arcsec_q50 == pytest.approx(50.1) and b.sep_arcsec_q5 == pytest.approx(5.1) and len(c) == 3 + 2  # three COSMOS scopes + two arms; the shifted run and the restricted scope are not copied
    assert len(CL.n1_contrast(with_field(tabs["pairs"]))) == 3  # no first-measurement files given


# ---- the stop conditions of the report -----------------------------------------------------------------------------------------------------------------------------------------------
def fields_frame(n=2) -> pd.DataFrame:
    return pd.DataFrame([dict(field=f"deep_cosmos_{i + 1}", n_anchor_rows_not_one=0, n_anchor_not_at_position=0, n_rule_identity_mismatch=0, n_rule_nsep_missing=0, n_anchors_in_edge=4, n_reference=7, flux_manifest_ok=True)
                         for i in range(n)])  # fmt: skip


GOOD_PROOF = dict(sent_total=0, n_cap_records=2, n_fields_expected=2, any_stopped=False, cap_values=[1])


def test_conditions_pass_on_a_clean_run():
    assert T.conditions(fields_frame(), GOOD_PROOF) == []


@pytest.mark.parametrize("change, text", [
    (lambda f, p: f.__setitem__("field", ["deep_cosmos_1", "deep_cosmos_12"]), "LOCKED"),
    (lambda f, p: p.update(sent_total=1), "sent_total"),
    (lambda f, p: p.update(n_cap_records=1), "request-cap records"),
    (lambda f, p: p.update(n_fields_expected=3), "request-cap records"),
    (lambda f, p: p.update(n_cap_records=3, n_fields_expected=3), "request-cap records"),  # as many records as were expected, but not as many as there are fields in the table
    (lambda f, p: f.__setitem__("n_rule_nsep_missing", [np.nan, 0.0]), "n_rule_nsep_missing"),  # a premise count that was not computed is not a pass
    (lambda f, p: p.update(any_stopped=True), "stopped"),
    (lambda f, p: p.update(cap_values=[1, 5]), "cap values"),
    (lambda f, p: f.loc.__setitem__((1, "n_anchor_rows_not_one"), 2), "n_anchor_rows_not_one"),
    (lambda f, p: f.loc.__setitem__((0, "n_anchor_not_at_position"), 1), "n_anchor_not_at_position"),
    (lambda f, p: f.loc.__setitem__((0, "n_rule_identity_mismatch"), 1), "n_rule_identity_mismatch"),
    (lambda f, p: f.loc.__setitem__((0, "n_rule_nsep_missing"), 3), "n_rule_nsep_missing"),
    (lambda f, p: f.loc.__setitem__((1, "n_anchors_in_edge"), 0), "no anchor inside the edge"),
    (lambda f, p: f.loc.__setitem__((1, "n_reference"), 0), "reference set"),
    (lambda f, p: f.loc.__setitem__((0, "flux_manifest_ok"), False), "manifest"),
])  # fmt: skip
def test_every_stop_condition_stops(change, text):
    f, p = fields_frame(), dict(GOOD_PROOF)
    change(f, p)
    stop = T.conditions(f, p)
    assert stop and any(text in s for s in stop), stop


def test_the_stop_names_the_fields_with_a_broken_premise():
    f = fields_frame(3)
    f.loc[[0, 2], "n_rule_identity_mismatch"] = 1
    (s,) = [x for x in T.conditions(f, {**GOOD_PROOF, "n_cap_records": 3, "n_fields_expected": 3}) if "identity" in x]
    assert "deep_cosmos_1" in s and "deep_cosmos_3" in s and "deep_cosmos_2" not in s


# ---- the inputs ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------
GOOD_SHA = "a" * 64


def test_the_flux_manifest_is_parsed_and_a_bad_line_or_a_locked_field_stops():
    m = T.parse_flux_manifest(f"# a comment\nfield 1 rows=19573 sha256={GOOD_SHA}\nfield 2 rows=5 sha256={'b' * 64}\n\n")
    assert m == {"deep_cosmos_1": (19573, GOOD_SHA), "deep_cosmos_2": (5, "b" * 64)}
    with pytest.raises(M.RunStopped, match="cannot read"):
        T.parse_flux_manifest("field 1 rows=x sha256=" + GOOD_SHA)
    with pytest.raises(M.RunStopped, match="cannot read"):
        T.parse_flux_manifest("field 1 rows=3 sha256=" + "g" * 64)
    with pytest.raises(CL.LockedFieldError):
        T.parse_flux_manifest(f"field 12 rows=3 sha256={GOOD_SHA}")


def write_field(root: Path, flux_root: Path, name="deep_cosmos_1", truth=TRUTH, ra=RA0, dec=DEC0, rad=RAD, search=None):
    """A field folder (field.json, raw/<tag>/search.json and an LS table) and its flux file."""
    f = root / name
    raw = f / "raw" / "ra10p0_dec0p0_r4arcmin"
    raw.mkdir(parents=True, exist_ok=True)
    (f / "field.json").write_text(json.dumps({"ra": ra, "dec": dec, "radius_arcmin": rad}))
    (raw / "search.json").write_text(json.dumps(search or {"ra": ra, "dec": dec, "radius_arcmin": rad}))
    ls = LSINFO.rename(columns={"ls_type": "type", "ls_flux_r": "flux_r"})
    ls.to_csv(raw / "desi_legacy_x.csv", index=False)
    flux_root.mkdir(parents=True, exist_ok=True)
    t = truth.rename(columns={"ra": "RAJ2000", "dec": "DEJ2000"})
    t.to_csv(flux_root / f"{name}.csv.gz", index=False)
    return f


def stand_in_stage1(monkeypatch, sent=0, worlds=None, write_cap=True):
    """Stage 1 replaced by a writer of the hand-made table (``worlds``: work-folder name -> table to write instead); one request-cap record per call."""
    calls = []

    def fake(v2_root, raw_dir, work, cap):
        work = Path(work)
        work.mkdir(parents=True, exist_ok=True)
        table = (worlds or {}).get(work.name)
        (world() if table is None else table).to_csv(work / "source_association.csv", index=False)
        if write_cap:
            with open(cap, "a") as f:
                f.write(json.dumps({"cap": 1, "sent": sent, "stopped": False}) + "\n")
        calls.append((work.name, Path(raw_dir), os.getpid()))
        return 0.25

    monkeypatch.setattr(CM, "run_stage1", fake)
    monkeypatch.setattr(M, "thresholds_from", lambda v2_root: THR)
    monkeypatch.setattr(M, "require_isolated_network", lambda read=None: ["lo"])
    return calls


def job(tmp_path: Path, name="deep_cosmos_1", manifest=None) -> dict:
    write_field(tmp_path / "raw", tmp_path / "flux", name)
    return dict(name=name, raw=str(tmp_path / "raw" / name), flux=str(tmp_path / "flux" / f"{name}.csv.gz"), scratch=str(tmp_path / "scr"), v2=str(V2), manifest=manifest)


def test_read_field_returns_the_position_the_flux_table_and_its_facts(tmp_path):
    f = T.read_field(job(tmp_path))
    assert (f["name"], f["ra"], f["dec"], f["radius"]) == ("deep_cosmos_1", RA0, DEC0, RAD) and len(f["truth"]) == 8 and "r_arcmin" in f["truth"].columns
    assert f["flux_facts"]["n_rows"] == 8 and f["flux_facts"]["sha256"] == hashlib.sha256((tmp_path / "flux" / "deep_cosmos_1.csv.gz").read_bytes()).hexdigest()
    assert f["raw_dir"].name == "ra10p0_dec0p0_r4arcmin"


@pytest.mark.parametrize("key, delta", [("ra", 0.001), ("dec", 0.001), ("radius_arcmin", 0.5)])
def test_read_field_stops_when_field_json_and_search_json_disagree(tmp_path, key, delta):
    base = {"ra": RA0, "dec": DEC0, "radius_arcmin": RAD}
    write_field(tmp_path / "raw", tmp_path / "flux", search={**base, key: base[key] + delta})
    with pytest.raises(M.RunStopped, match="disagree"):
        T.read_field(dict(name="deep_cosmos_1", raw=str(tmp_path / "raw" / "deep_cosmos_1"), flux=str(tmp_path / "flux" / "deep_cosmos_1.csv.gz")))


def test_read_field_stops_for_a_flux_file_of_another_name_a_missing_file_a_missing_column_or_a_manifest_mismatch(tmp_path):
    j = job(tmp_path)
    (tmp_path / "flux" / "deep_cosmos_1.csv.gz").rename(tmp_path / "flux" / "other.csv.gz")
    with pytest.raises(M.RunStopped, match="must be named"):
        T.read_field({**j, "flux": str(tmp_path / "flux" / "other.csv.gz")})
    with pytest.raises(M.RunStopped, match="no flux file"):
        T.read_field(j)
    write_field(tmp_path / "raw", tmp_path / "flux")
    with pytest.raises(M.RunStopped, match="manifest"):
        T.read_field({**j, "manifest": {"deep_cosmos_1": (8, "0" * 64)}})
    with pytest.raises(M.RunStopped, match="manifest"):
        T.read_field({**j, "manifest": {"deep_cosmos_1": (9, T.flux_facts(tmp_path / "flux" / "deep_cosmos_1.csv.gz")["sha256"])}})
    ok = T.flux_facts(tmp_path / "flux" / "deep_cosmos_1.csv.gz")
    assert T.read_field({**j, "manifest": {"deep_cosmos_1": (8, ok["sha256"])}})["name"] == "deep_cosmos_1"
    with pytest.raises(M.RunStopped, match="not in the flux manifest"):
        T.read_field({**j, "manifest": {"deep_cosmos_2": (8, ok["sha256"])}})
    for col in ("FUVISTAKs", "FIRACCH1", "HSCimagAuto"):
        write_field(tmp_path / "raw", tmp_path / "flux", truth=TRUTH.drop(columns=[col]))
        with pytest.raises(M.RunStopped, match=col):
            T.read_field(j)


def test_read_field_and_measure_field_refuse_a_locked_name_before_touching_any_file(tmp_path):
    j = {**job(tmp_path), "name": "deep_cosmos_12"}
    with pytest.raises(CL.LockedFieldError):
        T.read_field(j)
    with pytest.raises(CL.LockedFieldError):
        T.measure_field(j)
    assert not (tmp_path / "scr").exists()


# ---- one field, end to end on the stand-in stage 1 -----------------------------------------------------------------------------------------------------------------------------
def test_measure_field_runs_stage_one_once_and_keeps_the_small_tables(tmp_path, monkeypatch):
    calls = stand_in_stage1(monkeypatch)
    r = T.measure_field(job(tmp_path))
    assert [c[0] for c in calls] == ["S1"] and len(r["caps"]) == 1 and r["caps"][0]["sent"] == 0
    assert len(r["pairs"]) == 12 and (r["pairs"].field == "deep_cosmos_1").all() and len(r["anchors"]) == 5
    f = r["field"]
    assert f["field"] == "deep_cosmos_1" and f["n_flux_rows"] == 8 and f["n_anchors_in_edge"] == 4 and f["n_rule_identity_mismatch"] == 0 and f["n_ls_rows"] == 8 and f["flux_manifest_ok"] is True
    assert not (tmp_path / "scr" / "deep_cosmos_1").exists()  # the work folder is removed
    assert {verdict_of(r["pairs"], d) for d in ("o2",)} == {(True, "wrong", "wrong")}


# ---- cmd_run / cmd_report ------------------------------------------------------------------------------------------------------------------------------------------------------------
def run_args(tmp_path, fields=("deep_cosmos_1", "deep_cosmos_2"), **kw):
    for n in fields:
        write_field(tmp_path / "raw", tmp_path / "flux", n)
    (tmp_path / "art.txt").write_text("field 1 artifact 15444950259 zip_sha256 abc zip_bytes 12\n")
    d = dict(raw_root=tmp_path / "raw", flux_root=tmp_path / "flux", out=tmp_path / "out", scratch=tmp_path / "scr", fields=list(fields), jobs=1, flux_manifest=None, artifact_manifest=tmp_path / "art.txt")
    d.update(kw)
    return argparse.Namespace(**d)


def test_cmd_run_writes_the_small_tables_the_offline_proof_and_the_record(tmp_path, monkeypatch):
    stand_in_stage1(monkeypatch)
    assert T.cmd_run(run_args(tmp_path)) == 0
    out = tmp_path / "out"
    f = pd.read_csv(out / "fields.csv")
    assert f.field.tolist() == ["deep_cosmos_1", "deep_cosmos_2"] and len(pd.read_csv(out / "anchors.csv.gz")) == 10 and len(pd.read_csv(out / "pairs.csv.gz")) == 24
    proof = json.loads((out / "offline_proof.json").read_text())
    assert proof["n_cap_records"] == proof["n_fields_expected"] == 2 and proof["sent_total"] == 0 and proof["cap_values"] == [1] and proof["any_stopped"] is False
    assert (out / "selection_header.txt").read_text().startswith("cosmos_truth: deep COSMOS fields 1-9") and "NOT a verdict" in (out / "COSMOS_NOTE.txt").read_text()
    info = json.loads((out / "run_info.json").read_text())
    assert info["status"] == "ok" and info["extra"]["n_fields"] == 2 and info["extra"]["fields"] == ["deep_cosmos_1", "deep_cosmos_2"] and info["extra"]["sent_total"] == 0
    assert info["extra"]["flux_artifacts"] == ["field 1 artifact 15444950259 zip_sha256 abc zip_bytes 12"]
    assert set(info["extra"]["tool_sha256"]) == {*T.TOOL_FILES, *T.FOREIGN_FILES} and info["extra"]["tool_sha256"]["n1_cosmos_lib.py"] == hashlib.sha256((TOOL / "n1_cosmos_lib.py").read_bytes()).hexdigest()
    assert info["extra"]["measure_association_sha256"] == hashlib.sha256((V2 / "benchmark" / "association_truth" / "measure_association.py").read_bytes()).hexdigest()
    assert info["env"] == {"PYTHONHASHSEED": "0", "V2_HTTP_CAP": "1"}
    names = {Path(i["path"]).name for i in info["inputs"]}
    assert {"deep_cosmos_1.csv.gz", "deep_cosmos_2.csv.gz", "deep_cosmos_1", "deep_cosmos_2", "art.txt"} <= names and all(i.get("sha256") for i in info["inputs"])


def test_cmd_run_refuses_a_locked_field_before_anything_is_read_or_written(tmp_path, monkeypatch):
    stand_in_stage1(monkeypatch)
    a = run_args(tmp_path, fields=("deep_cosmos_1",))
    a.fields = ["deep_cosmos_1", "deep_cosmos_10"]
    with pytest.raises(CL.LockedFieldError):
        T.cmd_run(a)
    assert not (tmp_path / "out").exists() and not (tmp_path / "scr").exists()


def test_cmd_run_exits_1_when_a_request_was_sent_and_when_a_request_record_is_missing(tmp_path, monkeypatch):
    stand_in_stage1(monkeypatch, sent=1)
    assert T.cmd_run(run_args(tmp_path)) == 1
    stand_in_stage1(monkeypatch, write_cap=False)
    assert T.cmd_run(run_args(tmp_path, out=tmp_path / "out2")) == 1  # no record is not a proof of zero requests


def test_cmd_run_refuses_to_start_with_a_network_interface(tmp_path, monkeypatch):
    stand_in_stage1(monkeypatch)
    monkeypatch.setattr(M, "require_isolated_network", REAL_REQUIRE_ISOLATED_NETWORK)  # the real check, reading a fake /proc/net/dev
    monkeypatch.setattr(M, "PROC_NET_DEV", str(tmp_path / "net_dev"))
    (tmp_path / "net_dev").write_text("Inter-|   Receive\n face |bytes\n    lo: 1 2 3\n  eth0: 1 2 3\n")
    with pytest.raises(M.RunStopped, match="unshare"):
        T.cmd_run(run_args(tmp_path))
    assert not (tmp_path / "out").exists()


def test_the_process_pool_writes_the_same_tables_as_the_in_process_loop(tmp_path, monkeypatch):
    stand_in_stage1(monkeypatch)
    a = run_args(tmp_path, out=tmp_path / "o1", jobs=1)  # made once: writing the flux files again would change their gzip header (the SHA-256 in fields.csv)
    assert T.cmd_run(a) == 0
    a.out, a.jobs = tmp_path / "o2", 2  # a process pool needs the stand-in in the workers: fork inherits the patched module
    assert T.cmd_run(a) == 0
    for n in ("fields.csv", "pairs.csv.gz", "anchors.csv.gz"):
        a, b = pd.read_csv(tmp_path / "o1" / n), pd.read_csv(tmp_path / "o2" / n)
        if n == "fields.csv":
            a, b = a.drop(columns="seconds_stage1"), b.drop(columns="seconds_stage1")
        assert a.equals(b), n


def test_one_job_runs_in_this_process_and_two_jobs_in_a_pool(tmp_path, monkeypatch):
    calls = stand_in_stage1(monkeypatch)
    a = run_args(tmp_path, out=tmp_path / "o1", jobs=1)
    assert T.cmd_run(a) == 0 and [c[2] for c in calls] == [os.getpid()] * 2  # the fields ran here, one after the other
    n_before = len(calls)
    a.out, a.jobs = tmp_path / "o2", 2
    assert T.cmd_run(a) == 0 and len(calls) == n_before  # the pool's workers appended to their own copies of the list


def report_args(out, **kw):
    d = dict(out=out, n_boot=200, n1_report=None)
    d.update(kw)
    return argparse.Namespace(**d)


def test_cmd_report_writes_every_table_of_the_definition_and_no_verdict(tmp_path, monkeypatch):
    stand_in_stage1(monkeypatch)
    assert T.cmd_run(run_args(tmp_path, fields=("deep_cosmos_1", "deep_cosmos_2", "deep_cosmos_3"))) == 0
    assert T.cmd_report(report_args(tmp_path / "out")) == 0
    rep = tmp_path / "report"
    rep = tmp_path / "out" / "report"
    names = {p.stem for p in rep.glob("*.csv")}
    assert names == {"counts_by_field", "summary_pooled", "x1_value", "wrong_content", "strata_opt_catalog", "strata_type_group", "strata_sep_bin", "strata_r_stratum", "n1_contrast", "wrong_content_5fields", "n1_contrast_5fields"}
    s = pd.read_csv(rep / "summary_pooled.csv")
    assert set(s.fields_set) == {"3 fields", "fields 1,2,4,5,8 (sensitivity)"}  # the sensitivity subset is made of the fields of the run that belong to it
    a = s[(s.fields_set == "3 fields") & (s.anchor_scope == "all") & (s.side == "out") & (s.kind == "lenient")].iloc[0]
    assert (a.n_pairs, a.n_correct, a.n_wrong, a.n_unknown, a.n_fields) == (18, 6, 3, 9, 3)  # three copies of the world: 3 x (6, 2, 1, 3)
    b = s[(s.fields_set != "3 fields") & (s.anchor_scope == "all") & (s.side == "out") & (s.kind == "lenient")].iloc[0]
    assert (b.n_pairs, b.n_correct, b.n_wrong, b.n_fields) == (12, 4, 2, 2)  # the sensitivity subset holds fields 1 and 2 only (3 is not one of 1, 2, 4, 5, 8)
    w5, w9 = pd.read_csv(rep / "wrong_content_5fields.csv"), pd.read_csv(rep / "wrong_content.csv")
    pick = lambda w: w[(w.anchor_scope == "all") & (w.side == "out") & (w.kind == "strict")].n_wrong.iloc[0]  # noqa: E731
    assert (pick(w9), pick(w5)) == (6, 4)
    c5, c9 = pd.read_csv(rep / "n1_contrast_5fields.csv"), pd.read_csv(rep / "n1_contrast.csv")
    assert (c9[c9.anchor_scope == "all"].n_pairs.iloc[0], c5[c5.anchor_scope == "all"].n_pairs.iloc[0]) == (30, 20) and c5.source.iloc[0] == "COSMOS 2 fields"
    oc = pd.read_csv(rep / "strata_opt_catalog.csv")
    assert {"LS", "SDSS", "PS1", "Gaia"} <= set(oc.opt_catalog) and oc[oc.opt_catalog == "LS"].in_rule_scope.all()
    assert len(oc[oc.opt_catalog == "Gaia"]) > 0 and not oc[oc.opt_catalog == "Gaia"].in_rule_scope.any()  # Gaia rows are in the descriptive table and marked as outside the rule scope
    text = " ".join(p.read_text() for p in rep.glob("*.txt")).lower()
    assert "no reading rule applied" in text and "verdict" in text and not any(w in text for w in ("raise x1", "leave x1", "미정"))
    assert not any(c in " ".join(s.columns) for c in ("reading", "decision", "verdict"))
    info = json.loads((rep / "run_info.json").read_text())
    assert info["status"] == "ok" and {Path(i["path"]).name for i in info["inputs"]} >= {"pairs.csv.gz", "fields.csv", "offline_proof.json"} and info["env"] == {}


def test_cmd_report_with_the_first_measurement_adds_the_contrast_rows(tmp_path, monkeypatch):
    stand_in_stage1(monkeypatch)
    assert T.cmd_run(run_args(tmp_path)) == 0
    n1 = tmp_path / "n1"
    n1.mkdir()
    pd.DataFrame(dict(arm=["arm A"], scope=["all"], run=["real"], S_in=[10], S_out=[5])).to_csv(n1 / "chance_counts.csv", index=False)
    pd.DataFrame(dict(arm=["arm A"], scope=["all"], rows=["real (M_out)"], **{f"sep_arcsec_q{q}": [3.0] for q in (5, 25, 50, 75, 95)})).to_csv(n1 / "chance_quantiles.csv", index=False)
    assert T.cmd_report(report_args(tmp_path / "out", n1_report=n1)) == 0
    c = pd.read_csv(tmp_path / "out" / "report" / "n1_contrast.csv")
    assert c.source.str.startswith("rless_third arm A").sum() == 1 and c[c.source.str.startswith("rless_third")].out_share.iloc[0] == pytest.approx(5 / 15)


def test_cmd_report_stops_and_writes_no_table_when_a_premise_fails_the_proof_fails_or_a_locked_name_is_in_the_run(tmp_path, monkeypatch):
    stand_in_stage1(monkeypatch)
    assert T.cmd_run(run_args(tmp_path)) == 0
    out = tmp_path / "out"
    f = pd.read_csv(out / "fields.csv")
    for col, val in (("n_rule_identity_mismatch", 1), ("n_anchor_not_at_position", 2)):
        g = f.copy()
        g.loc[0, col] = val
        g.to_csv(out / "fields.csv", index=False)
        assert T.cmd_report(report_args(out)) == 2
        assert (out / "report" / "STOP.json").exists() and not list((out / "report").glob("*.csv"))
    f.assign(field=["deep_cosmos_1", "deep_cosmos_11"]).to_csv(out / "fields.csv", index=False)
    assert T.cmd_report(report_args(out)) == 2 and "LOCKED" in (out / "report" / "STOP.json").read_text()
    f.to_csv(out / "fields.csv", index=False)
    proof = json.loads((out / "offline_proof.json").read_text())
    (out / "offline_proof.json").write_text(json.dumps({**proof, "sent_total": 3}))
    assert T.cmd_report(report_args(out)) == 2 and not list((out / "report").glob("*.csv"))
    (out / "offline_proof.json").write_text(json.dumps(proof))
    assert T.cmd_report(report_args(out)) == 0 and not (out / "report" / "STOP.json").exists()  # a clean run clears an old stop file and writes the tables


# ---- the checks that come before any value -----------------------------------------------------------------------------------------------------------------------------------------
def check_args(tmp_path, fields=("deep_cosmos_1",), manifest=None):
    for n in fields:
        write_field(tmp_path / "raw", tmp_path / "flux", n)
    return argparse.Namespace(raw_root=tmp_path / "raw", flux_root=tmp_path / "flux", out=tmp_path / "chk", scratch=tmp_path / "chk_scr", fields=list(fields), flux_manifest=manifest)


def test_cmd_check_passes_on_the_stand_in_stage_one_and_prints_no_table_value(tmp_path, monkeypatch, capsys):
    stand_in_stage1(monkeypatch)
    assert T.cmd_check(check_args(tmp_path)) == 0
    res = json.loads((tmp_path / "chk" / "identity_check.json").read_text())
    assert res["all_ok"] is True and res["offline_proof"]["n_cap_records"] == 2 and res["refusals"] == dict(n_locked_forms_not_refused=0, n_calibration_names_refused=0)
    r = res["fields"][0]
    assert r["ok"] and r["n_pair_table_differs_twice"] == 0 and r["n_anchor_table_differs_twice"] == 0 and r["n_rule_identity_mismatch"] == 0 and r["n_unknown_differs"] == 0
    printed = capsys.readouterr().out
    assert "check all_ok: True" in printed and not any(w in printed for w in ("p_lenient", "p_strict", "n_correct", "n_wrong", "verdict"))  # only booleans and mismatch counts
    assert json.loads((tmp_path / "chk" / "run_info.json").read_text())["extra"]["all_ok"] is True


def test_cmd_check_fails_when_stage_one_is_not_deterministic(tmp_path, monkeypatch):
    changed = world()
    changed.loc[changed.detection_id == "o4", "normalized_separation"] = 1.0  # o4 moves into the cut in the second run
    stand_in_stage1(monkeypatch, worlds={"S1b": changed})
    assert T.cmd_check(check_args(tmp_path)) == 1
    r = json.loads((tmp_path / "chk" / "identity_check.json").read_text())["fields"][0]
    assert r["n_pair_table_differs_twice"] == 1 and r["ok"] is False


def test_cmd_check_a_world_without_a_rule_pair_a_sent_request_and_a_flux_manifest_mismatch_are_not_a_pass(tmp_path, monkeypatch):
    no_pairs = world()[world().catalog.isin([AW, TM])]  # IR rows only: anchors but no optical row
    stand_in_stage1(monkeypatch, worlds={"S1": no_pairs, "S1b": no_pairs})
    assert T.cmd_check(check_args(tmp_path)) == 1
    stand_in_stage1(monkeypatch, sent=1)
    assert T.cmd_check(check_args(tmp_path)) == 1
    stand_in_stage1(monkeypatch)
    (tmp_path / "man.txt").write_text(f"field 1 rows=8 sha256={'0' * 64}\n")
    with pytest.raises(M.RunStopped, match="manifest"):
        T.cmd_check(check_args(tmp_path, manifest=tmp_path / "man.txt"))


def test_cmd_check_fails_when_the_tally_does_not_add_up_to_the_pairs(tmp_path, monkeypatch):
    stand_in_stage1(monkeypatch)
    real = CL.tally
    monkeypatch.setattr(CL, "tally", lambda p, by: real(p, by).assign(n_pairs=lambda d: d.n_pairs + 1))  # a tally that counts one pair too many in every cell
    assert T.cmd_check(check_args(tmp_path)) == 1
    r = json.loads((tmp_path / "chk" / "identity_check.json").read_text())["fields"][0]
    assert r["n_tally_not_pairs"] == 1 and r["ok"] is False


def test_cmd_check_refuses_a_locked_field(tmp_path, monkeypatch):
    stand_in_stage1(monkeypatch)
    a = check_args(tmp_path)
    a.fields = ["deep_cosmos_1", "deep_cosmos_26"]
    with pytest.raises(CL.LockedFieldError):
        T.cmd_check(a)
    assert not (tmp_path / "chk_scr").exists()


def test_check_verdict_needs_every_field_ok_a_clean_proof_two_records_per_field_and_no_refusal_failure():
    ok = [dict(ok=True), dict(ok=True)]
    proof = dict(sent_total=0, any_stopped=False, n_cap_records=4)
    clean = dict(n_locked_forms_not_refused=0, n_calibration_names_refused=0)
    assert T.check_verdict(ok, proof, clean) is True
    assert T.check_verdict([dict(ok=True), dict(ok=False)], proof, clean) is False and T.check_verdict([], {**proof, "n_cap_records": 0}, clean) is False  # nothing checked is not a pass, even with a clean proof of zero records
    assert T.check_verdict(ok, {**proof, "sent_total": 1}, clean) is False and T.check_verdict(ok, {**proof, "any_stopped": True}, clean) is False and T.check_verdict(ok, {**proof, "n_cap_records": 2}, clean) is False
    assert T.check_verdict(ok, proof, {**clean, "n_locked_forms_not_refused": 1}) is False and T.check_verdict(ok, proof, {**clean, "n_calibration_names_refused": 1}) is False


def test_the_synthetic_truth_of_the_check_is_made_of_the_rows_own_positions_and_the_verdict_invariants_are_counted(tabs):
    syn = T.synthetic_truth_from_rows(world())
    assert len(syn) == len(syn.drop_duplicates(["ra", "dec"])) and (syn.HSCimagAuto == 20.0).all() and not set(syn.columns) - {"ra", "dec", "HSCimagAuto", "FIRACCH1", "FUVISTAKs"}
    t = tables(truth=syn)
    p = t["pairs"]
    assert (p.truth_id >= 0).all() and T.verdict_invariants(p) == dict(n_bad_verdict_values=0, n_unknown_differs=0, n_strict_correct_not_lenient=0)
    broken = p.copy()
    broken.loc[broken.index[0], "verdict_strict"] = "correct"
    broken.loc[broken.index[0], "verdict_lenient"] = "wrong"
    broken.loc[broken.index[1], "verdict_lenient"] = "unknown"
    broken.loc[broken.index[2], "verdict_strict"] = "maybe"
    inv = T.verdict_invariants(broken)
    assert inv["n_strict_correct_not_lenient"] == 1 and inv["n_unknown_differs"] >= 1 and inv["n_bad_verdict_values"] == 1


def test_the_refusal_check_covers_every_locked_name_in_every_form():
    assert T.refusal_check() == dict(n_locked_forms_not_refused=0, n_calibration_names_refused=0)


def test_the_refusal_check_counts_a_locked_name_let_through_and_a_calibration_name_refused(monkeypatch):
    monkeypatch.setattr(CL, "canonical_field", lambda n: n)  # a refusal that lets everything through
    assert T.refusal_check() == dict(n_locked_forms_not_refused=4 * len(CL.LOCKED_FIELDS), n_calibration_names_refused=0)

    def refuse(n):
        raise CL.LockedFieldError(n)

    monkeypatch.setattr(CL, "canonical_field", refuse)  # a refusal that stops everything
    assert T.refusal_check() == dict(n_locked_forms_not_refused=0, n_calibration_names_refused=len(CL.FIELDS))


# ---- more checks of the pieces ---------------------------------------------------------------------------------------------------------------------------------------------------------
def test_the_fields_are_written_in_name_order_whatever_the_order_given(tmp_path, monkeypatch):
    stand_in_stage1(monkeypatch)
    assert T.cmd_run(run_args(tmp_path, fields=("deep_cosmos_2", "deep_cosmos_1"))) == 0
    assert pd.read_csv(tmp_path / "out" / "fields.csv").field.tolist() == ["deep_cosmos_1", "deep_cosmos_2"]
    assert pd.read_csv(tmp_path / "out" / "pairs.csv.gz").field.drop_duplicates().tolist() == ["deep_cosmos_1", "deep_cosmos_2"]


def test_the_inputs_of_the_run_are_hashed_by_content(tmp_path, monkeypatch):
    stand_in_stage1(monkeypatch)
    assert T.cmd_run(run_args(tmp_path, fields=("deep_cosmos_1",))) == 0
    info = json.loads((tmp_path / "out" / "run_info.json").read_text())
    d = [i for i in info["inputs"] if i["kind"] == "directory"]
    assert d and all("content" in i["hashed"] for i in d)


def test_the_nine_field_run_is_labelled_and_the_tables_are_built_from_the_small_tables_alone():
    names = list(CL.FIELDS)
    pairs = pd.concat([with_field(tables()["pairs"], n) for n in names], ignore_index=True)
    anchors = pd.concat([tables()["anchors"].assign(field=n) for n in names], ignore_index=True)
    t = T.build_tables(pairs, anchors, names, n_boot=20)
    assert set(t["summary_pooled"].fields_set) == {"fields 1-9", "fields 1,2,4,5,8 (sensitivity)"} and {"wrong_content_5fields", "n1_contrast_5fields"} <= set(t)
    s = t["summary_pooled"]
    nine = s[(s.fields_set == "fields 1-9") & (s.anchor_scope == "all") & (s.side == "out") & (s.kind == "strict")].iloc[0]
    assert (nine.n_pairs, nine.n_correct, nine.n_wrong, nine.n_unknown, nine.n_fields) == (54, 9, 18, 27, 9)
    c = t["counts_by_field"]
    assert c[c.anchor_scope == "all"].groupby("field").n_pairs.sum().eq(10).all()  # 10 main-scope pairs per field


def test_cmd_check_fails_when_the_anchor_table_differs_between_two_runs(tmp_path, monkeypatch):
    changed = world()
    changed.loc[changed.object_id == "OBJ4", ["object_dec"]] = pos(0, 200)[1]  # the anchor of group 4 moves inside the edge rule in the second run
    stand_in_stage1(monkeypatch, worlds={"S1b": changed})
    assert T.cmd_check(check_args(tmp_path)) == 1
    r = json.loads((tmp_path / "chk" / "identity_check.json").read_text())["fields"][0]
    assert r["n_anchor_table_differs_twice"] == 1 and r["n_pair_table_differs_twice"] == 1 and r["ok"] is False  # (the pair table carries in_edge too)


def test_the_synthetic_truth_gives_every_anchor_an_expected_counterpart_and_a_pair_in_the_cell_of_every_catalogue(tabs):
    syn = T.synthetic_truth_from_rows(world())
    t = tables(truth=syn)
    assert (t["anchors"].n_acc >= 1).all() and (t["anchors"].dom >= 0).all()
    assert set(t["pairs"].verdict_lenient) <= set(CL.VERDICTS) and len(set(t["pairs"].verdict_lenient)) >= 2
