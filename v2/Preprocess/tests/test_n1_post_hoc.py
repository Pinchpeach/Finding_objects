"""Tests of the N1 post-hoc sensitivities tool (``benchmark/n1_n3/n1_post_lib.py``, ``n1_post_hoc.py``): every count against a hand-made answer, on synthetic stage-1 tables.

Nothing here runs the real stage 1 (the identity checks that need it are ``n1_post_hoc.py check``, run on real cones before any value is read); ``n1_chance_match.run_stage1`` is replaced by a stand-in
that writes a hand-made stage-1 table, so ``measure_cone`` and the report are tested end to end on a world whose every count is known:

REAL run (cone centre (10, 0), radius 4' -> the edge rule keeps anchors within 210'' of the centre; raw tables: AllWISE ``w1 w2 w3`` with W1 12 / 13 / 14, 2MASS ``t1 t2`` with Ks 10 / 14):
  G1 anchor AllWISE w1 (sigma 0.2, 100'' N, inside) + LS L1 (nsep 1.0, in) + SDSS S1 (nsep 2.0, out) + the 2MASS row t1 (sigma 0.1: absorbed by the group, so NOT an anchor);
  G2 anchor AllWISE w2 (sigma 0.5, 215'' N, OUTSIDE the edge) + LS L2 (nsep 3.0, out);  G3 anchor 2MASS t2 (sigma 0.3, 50'' E, inside) + LS L3 (nsep 2.4, in).
SHIFTED run (every one of the five): the same infrared detections, different groups and positions, other object ids:
  H1 anchor w1 (100'' N, inside) + L1 (in) + S1 (out);  H2 anchor w2 (150'' N, now INSIDE) + L2 (out);  H3 anchor t2 (50'' E) + L3 (nsep 3.0, out);  H4 anchor t1 (sigma 0.1, 60'' N, no pairs).
So the shifted runs hold 4 anchors in the edge, the real run 2; w1, w2, t2 were real anchors (w2 outside the real edge), t1 was not.
"""

from __future__ import annotations

import hashlib
import json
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
import n1_post_hoc as H  # noqa: E402
import n1_post_lib as P  # noqa: E402
import n1n3_measure as M  # noqa: E402

AW, TM = C.AW, C.TM


@pytest.fixture(scope="module", autouse=True)
def memoised_build_report():
    """``n1_chance_match.build_report`` takes seconds even on this tiny world (17 scopes x 6 runs of cell tables); the tests call it many times on the same inputs.  A wrapper keyed on the content of
    all of its arguments returns copies of one earlier result for the same inputs and calls the real function for any other input, so a changed argument (a restricted anchor table, another cone set) is
    always computed."""
    orig, memo, mp = CM.build_report, {}, pytest.MonkeyPatch()

    def wrapper(anchors, pairs, cones, objects, set_name, n_boot=2000):
        h = hashlib.sha256()
        for df in (anchors, pairs, cones, objects):
            h.update(("|".join(map(str, df.columns)) + f"#{len(df)}").encode())
            h.update(pd.util.hash_pandas_object(df.reset_index(drop=True), index=False).to_numpy().tobytes())
        h.update(f"{set_name}|{n_boot}".encode())
        k = h.hexdigest()
        if k not in memo:
            memo[k] = orig(anchors, pairs, cones, objects, set_name, n_boot=n_boot)
        return {name: t.copy() for name, t in memo[k].items()}

    mp.setattr(CM, "build_report", wrapper)
    yield
    mp.undo()


LS, SDSS = "DESI Legacy Surveys DR10", "SDSS DR18 PhotoObj"
THR = {"AllWISE": 1.75, "2MASS PSC": 2.5}
RA0, DEC0, RAD = 10.0, 0.0, 4.0
LSINFO = pd.DataFrame({"catalog_object_id": ["L1", "L2", "L3"], "ls_type": ["PSF", "EXP", "EXP"], "ls_flux_r": ["10", "5", "1.0"]})


def at(arcsec: float, pa: float):
    ra, dec = C.offset_positions([RA0], [DEC0], arcsec, pa)
    return float(ra[0]), float(dec[0])


def rows(*groups) -> pd.DataFrame:
    """Stage-1 rows.  A group = (object_id, anchor_catalog, anchor_position, [(detection_id, catalog, cid, input_file, source_row, sigma, status, nsep, own_position or None), ...])."""
    out = []
    for oid, anchor, apos, members in groups:
        for det, cat, cid, f, srow, sigma, status, nsep, own in members:
            own = apos if own is None else own
            out.append(dict(object_id=oid, detection_id=det, input_file=f, source_row=srow, catalog=cat, catalog_object_id=cid, ra=own[0], dec=own[1], poserr_arcsec=sigma, association_status=status,
                            normalized_separation=nsep, match_separation_arcsec=None if nsep is None else nsep * 0.4, object_anchor_catalog=anchor, object_ra=apos[0], object_dec=apos[1]))  # fmt: skip
    return pd.DataFrame(out)


def w(i, sigma, status="new", nsep=None, cid=None, own=None):
    return (f"allwise_x:{i}", AW, cid or f"w{i + 1}", "allwise_x.csv", i, sigma, status, nsep, own)


def t(i, sigma, status="new", nsep=None, cid=None, own=None):
    return (f"twomass_x:{i}", TM, cid or f"t{i + 1}", "twomass_x.csv", i, sigma, status, nsep, own)


def opt(det, cat, cid, nsep):
    return (det, cat, cid, "", None, None, "matched", nsep, None)


def real_world() -> pd.DataFrame:
    p1, p2, p3 = at(100, 0), at(215, 0), at(50, 90)
    return rows(("OBJ1", AW, p1, [w(0, 0.2), opt("d_l1", LS, "L1", 1.0), opt("d_s1", SDSS, "S1", 2.0), t(0, 0.1, "matched", 1.0)]),
                ("OBJ2", AW, p2, [w(1, 0.5), opt("d_l2", LS, "L2", 3.0)]),
                ("OBJ3", TM, p3, [t(1, 0.3), opt("d_l3", LS, "L3", 2.4)]))  # fmt: skip


def shifted_world() -> pd.DataFrame:
    return rows(("SH1", AW, at(100, 0), [w(0, 0.2), opt("d_l1", LS, "L1", 1.0), opt("d_s1", SDSS, "S1", 2.0)]),
                ("SH2", AW, at(150, 0), [w(1, 0.5), opt("d_l2", LS, "L2", 3.0)]),
                ("SH3", TM, at(50, 90), [t(1, 0.3), opt("d_l3", LS, "L3", 3.0)]),
                ("SH4", TM, at(60, 0), [t(0, 0.1)]))  # fmt: skip


def write_raw(folder: Path) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    pd.DataFrame({"catalog": [AW] * 3, "catalog_object_id": ["w1", "w2", "w3"], "ra": [10.0, 10.0, 10.1], "dec": [0.03, 0.06, 0.1], "W1mag": [12.0, 13.0, 14.0]}).to_csv(folder / "allwise_x.csv", index=False)
    pd.DataFrame({"catalog": [TM] * 2, "catalog_object_id": ["t1", "t2"], "ra": [10.0, 10.01], "dec": [0.02, 0.0], "Kmag": [10.0, 14.0]}).to_csv(folder / "twomass_x.csv", index=False)
    pd.DataFrame({"catalog": [LS] * 3, "catalog_object_id": ["L1", "L2", "L3"], "type": ["PSF", "EXP", "EXP"], "flux_r": [10, 5, 1.0]}).to_csv(folder / "desi_legacy_x.csv", index=False)
    (folder / "search.json").write_text(json.dumps({"ra": RA0, "dec": DEC0, "radius_arcmin": RAD}))
    return folder


def tables(cone: str, run: str, assoc: pd.DataFrame):
    pairs = C.pair_frame(assoc, THR, LSINFO)
    anchors = C.per_anchor(P.anchor_table(assoc, RA0, DEC0, RAD), pairs)
    return anchors.assign(run=run, cone=cone), pairs.assign(run=run, cone=cone)


def stored(cones=("tA_x", "tB_y"), raw=None, tmp=None):
    """The small tables a run leaves (anchors with magnitudes, pairs, cone table, id records), for the given cones; every cone is the same world."""
    raw = write_raw(tmp / "raw") if raw is None else raw
    a_all, p_all, ids, crow = [], [], [], []
    for cone in cones:
        a_cone = []
        for run in CM.ALL_RUNS:
            a, p = tables(cone, run, real_world() if run == "real" else shifted_world())
            a_cone.append(a)
            p_all.append(p[[c for c in CM.PAIR_KEEP if c in p.columns]])
            ids += P.ir_id_records(real_world() if run == "real" else shifted_world(), cone, run)
        a_all.append(P.add_anchor_mag(pd.concat(a_cone, ignore_index=True), raw))
        crow.append(dict(cone=cone, ra=150.0, dec=2.2, has_ls_rows=True))
    return pd.concat(a_all, ignore_index=True), pd.concat(p_all, ignore_index=True), pd.DataFrame(crow), pd.DataFrame(ids)


# ---- the anchor row of a group ------------------------------------------------------------------------------------------------------------------------------------------------------------
def test_anchor_rows_finds_the_row_of_the_anchor_catalogue_and_its_identity():
    a = P.anchor_rows(real_world()).set_index("object_id")
    assert list(a.index) == ["OBJ1", "OBJ2", "OBJ3"]
    assert a.loc["OBJ1", "anchor_detection_id"] == "allwise_x:0" and a.loc["OBJ1", "anchor_input_file"] == "allwise_x.csv" and a.loc["OBJ1", "anchor_source_row"] == 0
    assert a.loc["OBJ1", "anchor_catalog_object_id"] == "w1" and a.loc["OBJ1", "anchor_poserr_arcsec"] == 0.2
    assert a.loc["OBJ3", "anchor_detection_id"] == "twomass_x:1" and a.loc["OBJ3", "anchor_poserr_arcsec"] == 0.3  # the 2MASS anchor, not the LS row
    assert (a.n_anchor_rows == 1).all() and a.anchor_at_object_position.all()


def test_anchor_rows_skips_a_group_anchored_on_an_optical_row():
    d = pd.concat([real_world(), rows(("OBJ4", LS, at(5, 0), [("d_l4", LS, "L4", "", None, None, "new", None, None), w(2, 0.4, "matched", 5.0)]))], ignore_index=True)
    a = P.anchor_rows(d)
    assert "OBJ4" not in set(a.object_id) and len(a) == 3  # its AllWISE row is a member, not the anchor
    assert "OBJ4" not in set(P.anchor_table(d, RA0, DEC0, RAD).object_id)


def test_anchor_rows_ignores_the_absorbed_row_of_the_other_infrared_catalogue():
    a = P.anchor_rows(real_world()).set_index("object_id")
    assert a.loc["OBJ1", "anchor_detection_id"] == "allwise_x:0"  # OBJ1 also holds the 2MASS row t1 (sigma 0.1): it is not the anchor of an AllWISE-anchored group
    assert "twomass_x:0" not in set(a.anchor_detection_id)


def test_anchor_rows_premise_counts_two_rows_of_the_anchor_catalogue_and_a_row_off_the_anchor_position():
    d = real_world()
    extra = d[d.detection_id == "allwise_x:0"].copy()
    extra["detection_id"], extra["source_row"] = "allwise_x:7", 7
    extra["ra"] = extra.ra + 1e-4  # a second AllWISE row of OBJ1, 0.36'' away
    a = P.anchor_rows(pd.concat([d, extra], ignore_index=True)).set_index("object_id")
    assert a.loc["OBJ1", "n_anchor_rows"] == 2 and a.loc["OBJ1", "anchor_detection_id"] == "allwise_x:0"  # the first row is kept, the premise column says there were two
    off = d.copy()
    off.loc[off.detection_id == "allwise_x:1", "ra"] += 1e-4  # the anchor row of OBJ2 is not at the object's anchor position
    a2 = P.anchor_rows(off).set_index("object_id")
    assert not a2.loc["OBJ2", "anchor_at_object_position"] and a2.loc["OBJ1", "anchor_at_object_position"]
    pc = P.premise_counts(P.anchor_table(off, RA0, DEC0, RAD).assign(run="real"))
    assert pc == dict(n_anchors=3, n_anchor_rows_not_one=0, n_anchor_not_at_position=1)


def test_anchor_table_has_the_edge_rule_at_this_runs_position_and_zero_rows_for_a_group_without_an_anchor_row():
    a = P.anchor_table(real_world(), RA0, DEC0, RAD).set_index("object_id")
    assert a.loc["OBJ1", "in_edge"] and not a.loc["OBJ2", "in_edge"] and a.loc["OBJ3", "in_edge"]  # 215'' > 210''
    s = P.anchor_table(shifted_world(), RA0, DEC0, RAD).set_index("object_id")
    assert s.in_edge.all() and len(s) == 4  # the same detection w2 is inside after the shift
    d = real_world()
    d = d[d.detection_id != "allwise_x:0"]  # OBJ1 keeps its anchor catalogue label but loses the anchor row
    a0 = P.anchor_table(d, RA0, DEC0, RAD).set_index("object_id")
    assert a0.loc["OBJ1", "n_anchor_rows"] == 0 and not a0.loc["OBJ1", "anchor_at_object_position"] and a0.loc["OBJ2", "n_anchor_rows"] == 1
    assert P.premise_counts(a0)["n_anchor_rows_not_one"] == 1


# ---- the magnitude of the anchor row ---------------------------------------------------------------------------------------------------------------------------------------------------
def test_expected_catalog_object_id_follows_stage_one():
    assert P.expected_catalog_object_id("w1", 0) == "w1" and P.expected_catalog_object_id("  w1 ", 0) == "w1"
    assert P.expected_catalog_object_id(float("nan"), 5) == "5" and P.expected_catalog_object_id("", 7) == "7" and P.expected_catalog_object_id(None, 3) == "3" and P.expected_catalog_object_id("   ", 9) == "9"
    assert P.expected_catalog_object_id(pd.NA, 2) == "2"


def test_add_anchor_mag_reads_w1_for_allwise_and_ks_for_2mass_at_the_anchors_row(tmp_path):
    raw = write_raw(tmp_path / "raw")
    a = P.add_anchor_mag(P.anchor_table(real_world(), RA0, DEC0, RAD).assign(run="real"), raw).set_index("object_id")
    assert a.loc["OBJ1", "anchor_mag"] == 12.0 and a.loc["OBJ2", "anchor_mag"] == 13.0 and a.loc["OBJ3", "anchor_mag"] == 14.0
    assert a.loc["OBJ1", "anchor_mag_column"] == "W1mag" and a.loc["OBJ3", "anchor_mag_column"] == "Kmag"
    assert a.anchor_mag_row_ok.all() and P.mag_premise_counts(a.reset_index()) == dict(n_mag_row_not_anchor=0, n_mag_missing=0)
    assert P.MAG_COL == {AW: "W1mag", TM: "Kmag"} and P.SIGMA_COL == "poserr_arcsec"  # the two column names the definition document writes


def test_add_anchor_mag_flags_a_raw_row_that_is_not_the_anchor_and_a_missing_file_or_row(tmp_path):
    raw = write_raw(tmp_path / "raw")
    base = P.anchor_table(real_world(), RA0, DEC0, RAD).assign(run="real")
    wrong = base.copy()
    wrong.loc[wrong.object_id == "OBJ1", "anchor_catalog_object_id"] = "w9"  # the stage-1 table says another id than the raw row 0 holds
    a = P.add_anchor_mag(wrong, raw).set_index("object_id")
    assert not a.loc["OBJ1", "anchor_mag_row_ok"] and a.loc["OBJ2", "anchor_mag_row_ok"] and P.mag_premise_counts(a.reset_index())["n_mag_row_not_anchor"] == 1
    gone = base.copy()
    gone.loc[gone.object_id == "OBJ2", "anchor_input_file"] = "missing.csv"
    gone.loc[gone.object_id == "OBJ3", "anchor_source_row"] = 2  # the 2MASS raw table has rows 0 and 1: row 2 is one past the end
    g = P.add_anchor_mag(gone, raw).set_index("object_id")
    assert np.isnan(g.loc["OBJ2", "anchor_mag"]) and np.isnan(g.loc["OBJ3", "anchor_mag"]) and not g.loc["OBJ2", "anchor_mag_row_ok"] and not g.loc["OBJ3", "anchor_mag_row_ok"]
    assert g.loc["OBJ1", "anchor_mag"] == 12.0 and P.mag_premise_counts(g.reset_index()) == dict(n_mag_row_not_anchor=2, n_mag_missing=2)


def test_add_anchor_mag_a_raw_table_without_the_magnitude_column_gives_nan_and_keeps_the_row_check(tmp_path):
    raw = write_raw(tmp_path / "raw")
    pd.read_csv(raw / "allwise_x.csv").drop(columns="W1mag").to_csv(raw / "allwise_x.csv", index=False)
    a = P.add_anchor_mag(P.anchor_table(real_world(), RA0, DEC0, RAD).assign(run="real"), raw).set_index("object_id")
    assert np.isnan(a.loc["OBJ1", "anchor_mag"]) and np.isnan(a.loc["OBJ2", "anchor_mag"]) and a.loc["OBJ3", "anchor_mag"] == 14.0 and a.anchor_mag_row_ok.all()
    assert P.mag_premise_counts(a.reset_index()) == dict(n_mag_row_not_anchor=0, n_mag_missing=2)
    pd.read_csv(raw / "twomass_x.csv").drop(columns="Kmag").to_csv(raw / "twomass_x.csv", index=False)  # and 2MASS without Ks
    b = P.add_anchor_mag(P.anchor_table(real_world(), RA0, DEC0, RAD).assign(run="real"), raw)
    assert b.anchor_mag.isna().all()


def test_add_anchor_mag_an_empty_raw_id_is_the_row_number(tmp_path):
    raw = write_raw(tmp_path / "raw")
    t0 = pd.read_csv(raw / "allwise_x.csv", dtype={"catalog_object_id": str})
    t0.loc[1, "catalog_object_id"] = np.nan  # stage 1 writes str(row) for an empty id
    t0.to_csv(raw / "allwise_x.csv", index=False)
    d = real_world()
    d.loc[d.detection_id == "allwise_x:1", "catalog_object_id"] = "1"
    a = P.add_anchor_mag(P.anchor_table(d, RA0, DEC0, RAD).assign(run="real"), raw).set_index("object_id")
    assert a.loc["OBJ2", "anchor_mag_row_ok"] and a.loc["OBJ2", "anchor_mag"] == 13.0


def test_add_anchor_mag_takes_one_raw_read_per_file_and_keeps_the_row_order(tmp_path):
    raw = write_raw(tmp_path / "raw")
    anchors, *_ = stored(cones=("c1",), raw=raw)
    out = P.add_anchor_mag(anchors, raw)
    assert out.anchor_detection_id.tolist() == anchors.anchor_detection_id.tolist() and out.run.tolist() == anchors.run.tolist()
    assert out.groupby("anchor_detection_id").anchor_mag.nunique().max() == 1  # the same detection has the same magnitude in every run (a shift moves positions only)


# ---- the infrared detection ids of a run (the evaluation session's condition b) -------------------------------------------------------------------------------------------------
def test_ir_id_records_count_and_digest_per_infrared_catalogue():
    rec = {(r["catalog"]): r for r in P.ir_id_records(real_world(), "c1", "real")}
    assert rec[AW]["n"] == 2 and rec[TM]["n"] == 2 and rec[AW]["cone"] == "c1" and rec[AW]["run"] == "real"
    assert rec[AW]["sha256"] == hashlib.sha256("allwise_x:0\nallwise_x:1".encode()).hexdigest() and rec[TM]["sha256"] == hashlib.sha256("twomass_x:0\ntwomass_x:1".encode()).hexdigest()
    again = {(r["catalog"]): r for r in P.ir_id_records(real_world().iloc[::-1], "c1", "real")}
    assert again[AW]["sha256"] == rec[AW]["sha256"]  # row order is irrelevant: the ids are sorted first


def test_id_check_table_equal_sets_pass_and_any_difference_in_count_or_elements_fails():
    recs = P.ir_id_records(real_world(), "c1", "real") + P.ir_id_records(shifted_world(), "c1", "sh1")
    t1 = P.id_check_table(pd.DataFrame(recs))
    assert len(t1) == 2 and t1.equal.all()  # the shifted world holds the real world's detections, in other groups
    other = shifted_world()
    other.loc[other.detection_id == "allwise_x:1", "detection_id"] = "allwise_x:5"  # same count, one element differs
    t2 = P.id_check_table(pd.DataFrame(P.ir_id_records(real_world(), "c1", "real") + P.ir_id_records(other, "c1", "sh1"))).set_index("catalog")
    assert not t2.loc[AW, "equal"] and t2.loc[AW, "n_real"] == t2.loc[AW, "n_run"] == 2 and t2.loc[TM, "equal"]
    fewer = shifted_world()
    fewer = fewer[fewer.detection_id != "twomass_x:0"]  # one detection missing
    t3 = P.id_check_table(pd.DataFrame(P.ir_id_records(real_world(), "c1", "real") + P.ir_id_records(fewer, "c1", "sh1"))).set_index("catalog")
    assert not t3.loc[TM, "equal"] and t3.loc[TM, "n_real"] == 2 and t3.loc[TM, "n_run"] == 1 and t3.loc[AW, "equal"]


def test_id_check_table_a_cone_without_its_real_record_or_a_run_without_its_record_is_not_equal():
    recs = pd.DataFrame(P.ir_id_records(shifted_world(), "c1", "sh1"))  # no real run at all
    t0 = P.id_check_table(recs)
    assert len(t0) == 2 and not t0.equal.any()
    real_only = pd.DataFrame(P.ir_id_records(real_world(), "c1", "real"))
    t1 = P.id_check_table(real_only)  # a real run whose shifted runs are missing: nothing to compare, nothing equal
    assert not t1.equal.any()
    two = pd.DataFrame(P.ir_id_records(real_world(), "c1", "real") + P.ir_id_records(shifted_world(), "c1", "sh1") + P.ir_id_records(shifted_world(), "c2", "sh1"))
    t2 = P.id_check_table(two)
    assert not t2[t2.cone == "c2"].equal.any() and t2[t2.cone == "c1"].equal.all()  # c2 has no real record


# ---- the "same detection" subsets (ii) ------------------------------------------------------------------------------------------------------------------------------------------------
def flagged_anchors(tmp_path):
    anchors, pairs, cones, ids = stored(cones=("tA_x",), tmp=tmp_path)
    return P.mark_same_detection(anchors), pairs, cones, ids


def test_mark_same_detection_by_hand(tmp_path):
    f, *_ = flagged_anchors(tmp_path)
    sh = f[f.run == "sh1_aw_N_tm_S"].set_index("anchor_detection_id")
    assert sh.same_detection.to_dict() == {"allwise_x:0": True, "allwise_x:1": True, "twomass_x:1": True, "twomass_x:0": False}  # t1 was absorbed in the real run: not an anchor there
    assert sh.same_detection_real_edge.to_dict() == {"allwise_x:0": True, "allwise_x:1": False, "twomass_x:1": True, "twomass_x:0": False}  # w2 was a real anchor OUTSIDE the real edge
    re = f[f.run == "real"]
    assert re.same_detection.all() and re.same_detection_real_edge.all()  # the real rows are never cut
    assert (f.groupby("run").size().loc[list(C.RUNS)] == 4).all() and len(re) == 3


def test_mark_same_detection_matches_by_catalogue_and_id_not_by_object_id_and_not_across_cones(tmp_path):
    anchors, *_ = stored(cones=("c1", "c2"), tmp=tmp_path)
    a = anchors[~((anchors.cone == "c2") & (anchors.run == "real") & (anchors.anchor_detection_id == "allwise_x:0"))]  # c2's real run has no w1 anchor
    f = P.mark_same_detection(a)
    c1, c2 = f[(f.cone == "c1") & (f.run == "sh1_aw_N_tm_S")], f[(f.cone == "c2") & (f.run == "sh1_aw_N_tm_S")]
    assert c1.same_detection.sum() == 3 and c2.same_detection.sum() == 2  # w1 is a real anchor in c1 but not in c2: the match is inside the cone
    assert not c2[c2.anchor_detection_id == "allwise_x:0"].same_detection.iloc[0]
    assert set(a[a.run == "real"].object_id) <= {"OBJ1", "OBJ2", "OBJ3"} and set(a[a.run != "real"].object_id) <= {"SH1", "SH2", "SH3", "SH4"}  # the object ids of the two runs have nothing in common
    b = a.copy()
    b.loc[(b.cone == "c1") & (b.run != "real") & (b.anchor_detection_id == "twomass_x:1"), "anchor"] = AW  # the same id string under the other catalogue is another detection (the real anchor is a 2MASS one)
    f2 = P.mark_same_detection(b)
    assert not f2[(f2.cone == "c1") & (f2.run == "sh1_aw_N_tm_S") & (f2.anchor_detection_id == "twomass_x:1")].same_detection.iloc[0]


def test_restrict_keeps_the_real_run_whole_and_cuts_the_shifted_ones(tmp_path):
    f, *_ = flagged_anchors(tmp_path)
    for variant, n_shift in (("same_detection", 3), ("same_detection_real_edge", 2)):
        r = P.restrict(f, variant)
        assert (r.run == "real").sum() == 3  # the real run whole, the outside-edge anchor included
        for run in C.RUNS:
            assert int((r.run == run).sum()) == n_shift, (variant, run)
        assert list(r.index) == list(range(len(r)))
    with pytest.raises(ValueError, match="unknown variant"):
        P.restrict(f, "everything")


# ---- the quantile tables (i) -------------------------------------------------------------------------------------------------------------------------------------------------------------
def test_quantile_rows_by_hand(tmp_path):
    f, *_ = flagged_anchors(tmp_path)
    q = pd.DataFrame(P.quantile_rows(f, "arm X", ["tA_x"])).set_index(["scope", "anchors"])
    # all anchors in the edge: real 0.2 and 0.3 (OBJ2 is outside); pooled shifted 1' runs 4 x {0.1, 0.2, 0.3, 0.5}
    r = q.loc[("all", "real")]
    assert r.n == 2 and r.sigma_arcsec_q10 == pytest.approx(0.21) and r.sigma_arcsec_q50 == pytest.approx(0.25) and r.sigma_arcsec_q90 == pytest.approx(0.29)
    s = q.loc[("all", "shifted 1' runs pooled")]
    assert s.n == 16 and s.sigma_arcsec_q10 == pytest.approx(0.1) and s.sigma_arcsec_q50 == pytest.approx(0.25) and s.sigma_arcsec_q90 == pytest.approx(0.5)
    sd = q.loc[("all", "shifted 1' runs pooled, same detection")]
    assert sd.n == 12 and sd.sigma_arcsec_q10 == pytest.approx(0.2) and sd.sigma_arcsec_q50 == pytest.approx(0.3) and sd.sigma_arcsec_q90 == pytest.approx(0.5)  # {0.2, 0.3, 0.5} x 4
    se = q.loc[("all", "shifted 1' runs pooled, same detection, real anchor in the real edge")]
    assert se.n == 8 and se.sigma_arcsec_q10 == pytest.approx(0.2) and se.sigma_arcsec_q50 == pytest.approx(0.25) and se.sigma_arcsec_q90 == pytest.approx(0.3)  # {0.2, 0.3} x 4
    assert np.isnan(r.mag_q50) and r.mag_column == "" and np.isnan(r.n_mag_missing)  # two bands are never mixed
    aw, tm = q.loc[("anchor=AllWISE", "real")], q.loc[("anchor=2MASS PSC", "real")]
    assert aw.n == 1 and aw.mag_column == "W1mag" and aw.mag_q10 == aw.mag_q50 == aw.mag_q90 == 12.0 and tm.n == 1 and tm.mag_column == "Kmag" and tm.mag_q50 == 14.0
    assert q.loc[("anchor=AllWISE", "shifted 1' runs pooled"), "mag_q50"] == 12.5  # w1 x 4 and w2 x 4
    assert q.loc[("anchor=AllWISE", "shifted 1' runs pooled, same detection, real anchor in the real edge"), "mag_q50"] == 12.0  # w2 is cut
    assert q.loc[("anchor=2MASS PSC", "shifted 1' runs pooled"), "mag_q50"] == 12.0 and q.loc[("anchor=2MASS PSC", "shifted 1' runs pooled, same detection"), "mag_q50"] == 14.0  # t1 (Ks 10) is cut
    assert q.loc[("anchor=2MASS PSC", "shifted 1' runs pooled, same detection"), "n"] == 4 and (q.arm if "arm" in q.columns else pd.Series(["arm X"])).iloc[0] == "arm X"


def test_quantile_rows_only_the_arms_cones_and_only_anchors_inside_the_edge(tmp_path):
    anchors, _, _, _ = stored(cones=("tA_x", "tB_y"), tmp=tmp_path)
    f = P.mark_same_detection(anchors)
    one = pd.DataFrame(P.quantile_rows(f, "arm A", ["tA_x"]))
    both = pd.DataFrame(P.quantile_rows(f, "all", ["tA_x", "tB_y"]))
    assert one[(one.scope == "all") & (one.anchors == "real")].n.iloc[0] == 2 and both[(both.scope == "all") & (both.anchors == "real")].n.iloc[0] == 4
    assert set(one.arm) == {"arm A"} and len(one) == 3 * 4  # three scopes, four anchor groups
    none = pd.DataFrame(P.quantile_rows(f, "empty", []))
    assert (none.n == 0).all() and none.sigma_arcsec_q50.isna().all()


def test_quantile_rows_counts_missing_sigma_and_magnitude_and_keeps_them_out_of_the_quantiles(tmp_path):
    f, *_ = flagged_anchors(tmp_path)
    f.loc[(f.run == "real") & (f.anchor_detection_id == "allwise_x:0"), ["anchor_poserr_arcsec", "anchor_mag"]] = np.nan
    q = pd.DataFrame(P.quantile_rows(f, "arm X", ["tA_x"])).set_index(["scope", "anchors"])
    assert q.loc[("all", "real"), "n_sigma_missing"] == 1 and q.loc[("all", "real"), "sigma_arcsec_q50"] == pytest.approx(0.3)  # only t2 (0.3) is left
    assert q.loc[("anchor=AllWISE", "real"), "n_mag_missing"] == 1 and np.isnan(q.loc[("anchor=AllWISE", "real"), "mag_q50"])
    assert q.loc[("all", "shifted 1' runs pooled"), "n_sigma_missing"] == 0 and q.loc[("all", "shifted 1' runs pooled"), "n"] > 0  # shifted anchors with every sigma present: the present ones are not what is counted


# ---- the reproduction check (condition a) -----------------------------------------------------------------------------------------------------------------------------------------
def test_compare_tables_identical_and_each_kind_of_difference():
    a = pd.DataFrame(dict(arm=["A", "A"], scope=["all", "x"], run=["real", "real"], n=[3, 4], f=[0.5, np.nan]))
    assert P.compare_tables(a, a.copy(), keys=["arm", "scope", "run"])["identical"]
    b = a.copy()
    b.loc[0, "n"] = 4
    r = P.compare_tables(b, a, keys=["arm", "scope", "run"])
    assert not r["identical"] and r["n_cells_differing"] == 1 and r["n_cells_compared"] == 4
    two = a.copy()
    two.loc[:, "n"] = [4, 5]
    assert P.compare_tables(two, a, keys=["arm", "scope", "run"])["n_cells_differing"] == 2
    c = a.copy()
    c.loc[1, "f"] = 0.1  # NaN against a number is a difference, NaN against NaN is not
    assert P.compare_tables(c, a, keys=["arm", "scope", "run"])["n_cells_differing"] == 1
    r2 = P.compare_tables(a.iloc[:1], a, keys=["arm", "scope", "run"])
    assert not r2["identical"] and r2["n_only_earlier"] == 1 and r2["n_only_new"] == 0
    r3 = P.compare_tables(a.drop(columns="f"), a, keys=["arm", "scope", "run"])
    assert not r3["identical"] and r3["columns_missing_in_new"] == ["f"] and r3["n_columns_missing_in_new"] == 1 and r3["n_cells_differing"] == 0 and r3["n_cells_compared"] == 2
    more = pd.concat([a, a.assign(scope=["y", "z"])], ignore_index=True)
    r4 = P.compare_tables(more, a, keys=["arm", "scope", "run"])
    assert not r4["identical"] and r4["n_only_new"] == 2 and r4["n_only_earlier"] == 0 and r4["n_cells_differing"] == 0
    d = a.copy()
    d.loc[0, "f"] = 0.5 + 1e-12
    assert not P.compare_tables(d, a, keys=["arm", "scope", "run"])["identical"] and P.compare_tables(d, a, keys=["arm", "scope", "run"], rtol=1e-9)["identical"]  # exact unless a tolerance is given
    extra = a.copy()
    extra["new_col"] = 1  # a column only the new table has is not compared
    assert P.compare_tables(extra, a, keys=["arm", "scope", "run"])["identical"]


# ---- one cone ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
REAL_NAMES = ("real", "S1", "S1b", "S0")  # work folders that get the real world: the real run and the three runs of ``check`` that must reproduce it


def stand_in_stage1(monkeypatch, sent=0, worlds=None, write_cap=True):
    """Stage 1 replaced by a writer of the hand-made tables: a run whose work folder is in ``REAL_NAMES`` gets the real world, every other run the shifted world (``worlds``: work-folder name -> table
    to write instead); one request-cap record per call (``sent`` requests).  ``calls`` keeps (work folder name, raw folder, first AllWISE position, first 2MASS position) of the raw folder it was given."""
    calls = []

    def fake(v2_root, raw_dir, work, cap):
        work = Path(work)
        work.mkdir(parents=True, exist_ok=True)
        table = (worlds or {}).get(work.name)
        (table if table is not None else real_world() if work.name in REAL_NAMES else shifted_world()).to_csv(work / "source_association.csv", index=False)
        if write_cap:  # False: a stage-1 run that leaves no request record
            with open(cap, "a") as f:
                f.write(json.dumps({"cap": 1, "sent": sent, "stopped": False}) + "\n")
        aw, tm = (pd.read_csv(Path(raw_dir) / n, usecols=["ra", "dec"]).iloc[0].tolist() for n in ("allwise_x.csv", "twomass_x.csv"))
        calls.append((work.name, Path(raw_dir), aw, tm))
        return 0.25

    monkeypatch.setattr(CM, "run_stage1", fake)
    monkeypatch.setattr(M, "thresholds_from", lambda v2_root: THR)
    return calls


def job_for(tmp_path: Path, name="tA_x") -> dict:
    write_raw(tmp_path / "cones" / name / "raw")
    return dict(set="rless_third", name=name, ra=RA0, dec=DEC0, radius=RAD, raw=str(tmp_path / "cones" / name), scratch=str(tmp_path / "scr"), v2=str(V2))


def test_measure_cone_runs_stage_one_on_the_real_folder_and_five_shifted_copies_and_keeps_the_small_tables(tmp_path, monkeypatch):
    calls = stand_in_stage1(monkeypatch)
    res = H.measure_cone(job_for(tmp_path))
    assert [c[0] for c in calls] == ["real"] + [r for r in C.RUNS]  # six stage-1 runs, nothing else (no pipeline)
    assert calls[0][1] == tmp_path / "cones" / "tA_x" / "raw" and all(str(c[1]).endswith(f"{c[0]}/raw") for c in calls[1:])
    assert calls[0][2] == [10.0, 0.03] and calls[0][3] == [10.0, 0.02]  # the real run sees the original raw positions
    for name, _, aw, tm in calls[1:]:  # every shifted run: AllWISE moved arcmin along its position angle, 2MASS along ITS (the opposite one), from the original positions
        arcmin, pa_aw, pa_tm = C.RUNS[name]
        for got, (ra0, dec0), pa in ((aw, (10.0, 0.03), pa_aw), (tm, (10.0, 0.02), pa_tm)):
            assert C.sep_arcsec(ra0, dec0, got[0], got[1]) == pytest.approx(arcmin * 60.0, abs=1e-4), name
            exp = C.offset_positions([ra0], [dec0], arcmin * 60.0, pa)
            assert got == [pytest.approx(float(exp[0][0]), abs=1e-9), pytest.approx(float(exp[1][0]), abs=1e-9)], name
    a = res["anchors"]
    assert sorted(a.run.unique()) == sorted(CM.ALL_RUNS) and len(a) == 3 + 5 * 4 and set(a.cone) == {"tA_x"}
    assert a[a.run == "real"].anchor_mag.tolist() == [12.0, 13.0, 14.0] and a.anchor_mag_row_ok.all()  # the magnitudes come from the real raw folder for every run
    assert a[a.run == "real"].anchor_poserr_arcsec.tolist() == [0.2, 0.5, 0.3] and a[a.run == "sh2_aw_N_tm_S"].anchor_poserr_arcsec.tolist() == [0.2, 0.5, 0.3, 0.1]  # sigma of the anchor row, from the stage-1 table
    c = res["cone"]
    assert c["cone"] == "tA_x" and c["arm"] == "arm A" and c["n_ls_rows"] == 3 and c["has_ls_rows"] is True and c["radius_arcmin"] == RAD
    assert c["n_anchor_rows_not_one"] == 0 and c["n_anchor_not_at_position"] == 0 and c["n_mag_row_not_anchor"] == 0 and c["n_mag_missing"] == 0 and c["n_anchors"] == 23
    assert c["n_moved_allwise_sh1_aw_N_tm_S"] == 3 and c["n_moved_2mass_sh1_aw_N_tm_S"] == 2 and c["n_unmoved_sh1_aw_N_tm_S"] == 0  # every raw row moves in a shifted copy
    assert res["pairs"].run.nunique() == 6 and set(res["pairs"].columns) <= set(CM.PAIR_KEEP)
    ids = res["ids"]
    assert len(ids) == 12 and P.id_check_table(ids).equal.all() and len(res["caps"]) == 6 and all(x["sent"] == 0 for x in res["caps"])
    assert not (tmp_path / "scr" / "tA_x").exists()  # the scratch of the cone is removed


def test_measure_cone_with_a_header_only_ls_table_has_no_ls_rows(tmp_path, monkeypatch):
    stand_in_stage1(monkeypatch)
    j = job_for(tmp_path)
    (tmp_path / "cones" / "tA_x" / "raw" / "desi_legacy_x.csv").write_text("catalog,catalog_object_id,object_name,ra,dec\n")  # as 152 of the 169 lowlat_cal cones
    c = H.measure_cone(j)["cone"]
    assert c["n_ls_rows"] == 0 and c["has_ls_rows"] is False


@pytest.mark.parametrize("key, delta", [("ra", 1e-3), ("dec", 1e-3), ("radius", 0.01)])
def test_measure_cone_stops_when_the_cone_list_and_search_json_disagree(tmp_path, monkeypatch, key, delta):
    stand_in_stage1(monkeypatch)
    j = job_for(tmp_path)
    j[key] = j[key] + delta
    with pytest.raises(M.RunStopped, match="disagree"):
        H.measure_cone(j)


# ---- the report -----------------------------------------------------------------------------------------------------------------------------------------------------------------------------
def earlier_counts_of(anchors, pairs, cones):
    plain = anchors.drop(columns=[c for c in anchors.columns if c.startswith("anchor_") and c not in ("anchor",)])  # the first measurement's table had no identity columns
    return CM.build_report(plain, pairs, cones, H.placeholder_objects(cones), "rless_third", n_boot=20)["counts"]


def test_conditions_pass_on_the_hand_made_world_and_report_the_premise_counts(tmp_path):
    anchors, pairs, cones, ids = stored(tmp=tmp_path)
    c = H.conditions(anchors, cones, ids)
    assert c["stop"] == [] and c["premise"]["n_id_records"] == 2 * 6 * 2 == c["premise"]["n_id_records_expected"] and c["premise"]["n_id_unequal"] == 0 and c["premise"]["n_id_comparisons"] == 2 * 5 * 2


@pytest.mark.parametrize("what,said", [("id_element", "detection-id sets differ"), ("id_count", "detection-id sets differ"), ("missing_record", "infrared id records"), ("anchor_rows", "exactly one row"),
                                       ("anchor_position", "anchor position"), ("mag_row", "raw row")])  # fmt: skip
def test_conditions_stop_on_each_premise(tmp_path, what, said):
    anchors, pairs, cones, ids = stored(tmp=tmp_path)
    if what == "id_element":
        ids = ids.copy()
        ids.loc[(ids.cone == "tA_x") & (ids.run == "sh2_aw_N_tm_S") & (ids.catalog == AW), "sha256"] = "0" * 64
    elif what == "id_count":
        ids = ids.copy()
        ids.loc[(ids.cone == "tB_y") & (ids.run == "sh1_aw_E_tm_W") & (ids.catalog == TM), "n"] = 1
    elif what == "missing_record":
        ids = ids.iloc[1:]
    elif what == "anchor_rows":
        anchors = anchors.copy()
        anchors.loc[anchors.index[0], "n_anchor_rows"] = 2
    elif what == "anchor_position":
        anchors = anchors.copy()
        anchors.loc[anchors.index[0], "anchor_at_object_position"] = False
    else:
        anchors = anchors.copy()
        anchors.loc[anchors.index[0], "anchor_mag_row_ok"] = False
    c = H.conditions(anchors, cones, ids)
    assert len(c["stop"]) >= 1 and any(said in m for m in c["stop"]) and all(m.split(":")[0] in ("condition (b)", "premise") for m in c["stop"])


def test_build_post_report_reproduces_the_earlier_counts_and_writes_every_table(tmp_path):
    anchors, pairs, cones, ids = stored(tmp=tmp_path)
    earlier = earlier_counts_of(anchors, pairs, cones)
    rep = H.build_post_report(anchors, pairs, cones, ids, "rless_third", earlier, n_boot=20)
    assert rep["stop"] == [] and rep["reproduction"]["identical"] and rep["reproduction"]["n_cells_differing"] == 0 and rep["reproduction"]["n_cells_compared"] > 0
    assert set(rep["tables"]["post_sigma_mag_quantiles"].arm) == {"arm A", "arm B"} and set(rep["tables"]["post_same_detection_summary"].arm) == {"arm A", "arm B"}
    assert set(rep["tables"]) == {"post_sigma_mag_quantiles", "post_retained", *(f"post_{v}_{k}" for v in P.VARIANTS for k in ("counts", "summary", "quantiles", "edge"))}
    ret = rep["tables"]["post_retained"].set_index(["arm", "run"])
    for arm in ("arm A", "arm B"):  # one cone each, the same world
        assert ret.loc[(arm, "real"), "A_all"] == 2 and ret.loc[(arm, "real"), "share_same_detection"] == 1.0 and ret.loc[(arm, "real"), "share_same_detection_real_edge"] == 1.0
        for run in C.RUNS:
            assert ret.loc[(arm, run), "A_all"] == 4 and ret.loc[(arm, run), "A_same_detection"] == 3 and ret.loc[(arm, run), "A_same_detection_real_edge"] == 2
            assert ret.loc[(arm, run), "share_same_detection"] == 0.75 and ret.loc[(arm, run), "share_same_detection_real_edge"] == 0.5


def test_build_post_report_the_variants_cut_the_anchors_and_their_pairs_and_leave_the_real_side_alone(tmp_path):
    anchors, pairs, cones, ids = stored(cones=("tA_x",), tmp=tmp_path)
    earlier = earlier_counts_of(anchors, pairs, cones)
    rep = H.build_post_report(anchors, pairs, cones, ids, "rless_third", earlier, n_boot=20)
    full = earlier.set_index(["arm", "scope", "run"])
    assert set(rep["tables"]["post_sigma_mag_quantiles"].arm) == {"arm A"} and set(rep["tables"]["post_same_detection_summary"].arm) == {"arm A"}  # an arm without cones has no rows
    same = rep["tables"]["post_same_detection_counts"].set_index(["arm", "scope", "run"])
    edge = rep["tables"]["post_same_detection_real_edge_counts"].set_index(["arm", "scope", "run"])
    key = ("arm A", "all", "sh1_aw_N_tm_S")
    # the shifted run in full: A 4; S_in 1 (L1), S_out 3 (S1, L2, L3), A_with_out 3 (H1, H2, H3); the real run: A 2, S_in 2 (L1, L3), S_out 1 (S1)
    assert full.loc[key, ["A", "S_in", "S_out", "A_with_out"]].tolist() == [4, 1, 3, 3] and full.loc[("arm A", "all", "real"), ["A", "S_in", "S_out", "A_with_out"]].tolist() == [2, 2, 1, 1]
    assert same.loc[key, ["A", "S_in", "S_out", "A_with_out"]].tolist() == [3, 1, 3, 3]  # t1 (H4) is cut: it had no pairs, so only A drops
    assert edge.loc[key, ["A", "S_in", "S_out", "A_with_out"]].tolist() == [2, 1, 2, 2]  # w2 (H2, whose only pair is L2, out) is cut too: S_out 3 -> 2, A_with_out 3 -> 2 (H1 by S1, H3 by L3 stay)
    for v in (same, edge):
        assert v.loc[("arm A", "all", "real")].equals(full.loc[("arm A", "all", "real")][v.columns])  # the real side is not touched
    # the f of the sensitivity by hand: f_out = (S_out / A_shift) / (M_out / A_real)
    s = rep["tables"]["post_same_detection_summary"].set_index(["arm", "scope"])
    assert s.loc[("arm A", "all"), "f_out_mean"] == pytest.approx((3 / 3) / (1 / 2)) and s.loc[("arm A", "all"), "A_shift_mean_main"] == 3
    e = rep["tables"]["post_same_detection_real_edge_summary"].set_index(["arm", "scope"])
    assert e.loc[("arm A", "all"), "f_out_mean"] == pytest.approx((2 / 2) / (1 / 2))
    assert rep["tables"]["post_same_detection_summary"].scope.tolist() == [n for n, _ in CM.SCOPES] and "opt_catalog=LS" in set(rep["tables"]["post_same_detection_summary"].scope)  # the opt_catalog strata LS / SDSS / PS1 are there


def test_build_post_report_stops_without_any_sensitivity_when_the_id_check_fails(tmp_path):
    anchors, pairs, cones, ids = stored(tmp=tmp_path)
    ids = ids.copy()
    ids.loc[(ids.run == "sh1_aw_N_tm_S") & (ids.cone == "tA_x") & (ids.catalog == TM), "n"] += 1
    rep = H.build_post_report(anchors, pairs, cones, ids, "rless_third", earlier_counts_of(anchors, pairs, cones), n_boot=20)
    assert rep["stop"] and "condition (b)" in rep["stop"][0] and rep["tables"] == {} and rep["reproduction"] is None  # not even the main estimator was run


def test_build_post_report_stops_without_any_sensitivity_when_the_counts_do_not_reproduce(tmp_path):
    anchors, pairs, cones, ids = stored(tmp=tmp_path)
    earlier = earlier_counts_of(anchors, pairs, cones)
    earlier.loc[(earlier.arm == "arm B") & (earlier.scope == "all") & (earlier.run == "sh1_aw_E_tm_W"), "S_out"] += 1  # one cell of one run of the first measurement differs
    rep = H.build_post_report(anchors, pairs, cones, ids, "rless_third", earlier, n_boot=20)
    assert rep["stop"] and "condition (a)" in rep["stop"][0] and rep["tables"] == {} and rep["reproduction"]["n_cells_differing"] == 1 and not rep["reproduction"]["identical"]
    short = earlier_counts_of(anchors, pairs, cones).iloc[:-1]  # a row missing in the first measurement's table
    rep2 = H.build_post_report(anchors, pairs, cones, ids, "rless_third", short, n_boot=20)
    assert rep2["stop"] and rep2["tables"] == {} and rep2["reproduction"]["n_only_new"] == 1


def test_build_post_report_the_summary_comparison_is_informational_only(tmp_path):
    anchors, pairs, cones, ids = stored(tmp=tmp_path)
    full = CM.build_report(anchors, pairs, cones, H.placeholder_objects(cones), "rless_third", n_boot=20)
    bad = full["summary"].copy()
    bad.loc[0, "f_out_mean"] = 123.0
    rep = H.build_post_report(anchors, pairs, cones, ids, "rless_third", full["counts"], bad, n_boot=20)
    assert rep["stop"] == [] and rep["summary_comparison"]["n_cells_differing"] >= 1 and rep["tables"]  # counts equal -> the sensitivities are written; the summary difference is only recorded


# ---- the command line: files, stop file and exit status ---------------------------------------------------------------------------------------------------------------------------
def write_run_dir(out: Path, anchors, pairs, cones, ids) -> None:
    out.mkdir(parents=True, exist_ok=True)
    anchors.to_csv(out / "anchors.csv.gz", index=False)
    pairs.to_csv(out / "pairs.csv.gz", index=False)
    cones.to_csv(out / "cones.csv", index=False)
    ids.to_csv(out / "ir_ids.csv", index=False)


class Args:
    def __init__(self, **kw):
        self.__dict__.update(kw)


def test_cmd_report_writes_the_tables_with_the_post_hoc_note_and_exits_0(tmp_path):
    anchors, pairs, cones, ids = stored(tmp=tmp_path)
    out = tmp_path / "run"
    write_run_dir(out, anchors, pairs, cones, ids)
    ec = tmp_path / "earlier_counts.csv"
    earlier_counts_of(anchors, pairs, cones).to_csv(ec, index=False)
    code = H.cmd_report(Args(set="rless_third", out=out, n_boot=20, earlier_counts=ec, earlier_summary=None))
    rd = out / "report_post"
    assert code == 0 and not (rd / "STOP.json").exists()
    names = {p.name for p in rd.iterdir()}
    assert {"POSTHOC_NOTE.txt", "post_conditions.json", "post_ir_id_check.csv", "post_sigma_mag_quantiles.csv", "post_retained.csv", "post_same_detection_counts.csv", "post_same_detection_summary.csv", "post_same_detection_quantiles.csv",
            "post_same_detection_edge.csv", "post_same_detection_real_edge_counts.csv", "run_info.json"} <= names  # fmt: skip
    assert "Post hoc" in (rd / "POSTHOC_NOTE.txt").read_text() and "verdict" in (rd / "POSTHOC_NOTE.txt").read_text()
    cond = json.loads((rd / "post_conditions.json").read_text())
    assert cond["stop"] == [] and cond["reproduction"]["identical"] is True and cond["premise"]["n_id_unequal"] == 0
    assert json.loads((rd / "run_info.json").read_text())["status"] == "ok"
    back = pd.read_csv(rd / "post_retained.csv")
    assert set(back.columns) >= {"arm", "run", "A_all", "A_same_detection", "share_same_detection", "share_same_detection_real_edge"}


def test_cmd_report_exits_2_with_a_stop_file_and_no_sensitivity_table_when_a_condition_fails(tmp_path):
    anchors, pairs, cones, ids = stored(tmp=tmp_path)
    out = tmp_path / "run"
    write_run_dir(out, anchors, pairs, cones, ids)
    ec = tmp_path / "earlier_counts.csv"
    e = earlier_counts_of(anchors, pairs, cones)
    e.loc[0, "A"] += 1
    e.to_csv(ec, index=False)
    code = H.cmd_report(Args(set="rless_third", out=out, n_boot=20, earlier_counts=ec, earlier_summary=None))
    rd = out / "report_post"
    assert code == 2 and (rd / "STOP.json").exists() and json.loads((rd / "STOP.json").read_text())["stop"]
    assert not [p.name for p in rd.iterdir() if p.name.startswith("post_same_detection") or p.name in ("post_retained.csv", "post_sigma_mag_quantiles.csv")]  # no (i) or (ii) value is written
    assert json.loads((rd / "run_info.json").read_text())["extra"]["stopped"] is True


def test_cmd_report_id_check_failure_stops_before_the_reproduction_is_even_read(tmp_path):
    anchors, pairs, cones, ids = stored(tmp=tmp_path)
    ids = ids.copy()
    ids.loc[ids.index[7], "sha256"] = "f" * 64
    out = tmp_path / "run"
    write_run_dir(out, anchors, pairs, cones, ids)
    ec = tmp_path / "earlier_counts.csv"
    earlier_counts_of(anchors, pairs, cones).to_csv(ec, index=False)
    assert H.cmd_report(Args(set="rless_third", out=out, n_boot=20, earlier_counts=ec, earlier_summary=None)) == 2
    cond = json.loads((out / "report_post" / "post_conditions.json").read_text())
    assert cond["reproduction"] is None and "condition (b)" in cond["stop"][0]


def regions_and_raws(tmp_path: Path, names=("tA_x", "tB_y")):
    for n in names:
        write_raw(tmp_path / "raws" / n / "raw")
    reg = tmp_path / "regions.csv"
    pd.DataFrame(dict(name=list(names), ra=RA0, dec=DEC0, r=RAD)).to_csv(reg, index=False)
    return reg


def run_args(tmp_path, reg, **kw):
    d = dict(set="rless_third", raw_root=tmp_path / "raws", regions=reg, out=tmp_path / "out", scratch=tmp_path / "scr", jobs=1, radius=None, only=None, selection="a hand-made sample", raw_tar=None)
    return Args(**{**d, **kw})


def test_cmd_run_writes_the_small_tables_the_offline_proof_and_the_tool_hashes(tmp_path, monkeypatch):
    stand_in_stage1(monkeypatch)
    monkeypatch.setattr(M, "require_isolated_network", lambda read=None: ["lo"])
    reg = regions_and_raws(tmp_path)
    assert H.cmd_run(run_args(tmp_path, reg)) == 0
    out = tmp_path / "out"
    assert len(pd.read_csv(out / "cones.csv")) == 2 and len(pd.read_csv(out / "anchors.csv.gz")) == 2 * 23 and len(pd.read_csv(out / "ir_ids.csv")) == 2 * 6 * 2 and (out / "pairs.csv.gz").exists()
    proof = json.loads((out / "offline_proof.json").read_text())
    assert proof["n_cap_records"] == proof["n_runs_expected"] == 12 and proof["sent_total"] == 0 and proof["cap_values"] == [1] and proof["any_stopped"] is False
    assert (out / "selection_header.txt").read_text().startswith("rless_third: a hand-made sample | cones 2, radius 4 arcmin") and "Post hoc" in (out / "POSTHOC_NOTE.txt").read_text()
    info = json.loads((out / "run_info.json").read_text())
    assert info["status"] == "ok" and info["extra"]["n_cones"] == 2 and info["extra"]["sent_total"] == 0
    assert set(info["extra"]["tool_sha256"]) == {"n1_post_lib.py", "n1_post_hoc.py", "n1_chance_lib.py", "n1_chance_match.py", "_child_stage1.py"}
    assert info["extra"]["tool_sha256"]["n1_post_hoc.py"] == hashlib.sha256((TOOL / "n1_post_hoc.py").read_bytes()).hexdigest()
    assert info["env"] == {"PYTHONHASHSEED": "0", "V2_HTTP_CAP": "1"}
    assert len(pd.read_csv(out / "cones.csv").columns) > 10 and not (tmp_path / "scr" / "cones" / "tA_x").exists()


def test_cmd_run_sorts_the_cones_and_the_process_pool_writes_the_same_tables(tmp_path, monkeypatch):
    stand_in_stage1(monkeypatch)
    monkeypatch.setattr(M, "require_isolated_network", lambda read=None: ["lo"])
    reg = regions_and_raws(tmp_path, ("tB_y", "tA_x"))  # listed in the reverse of the sorted order
    assert H.cmd_run(run_args(tmp_path, reg, out=tmp_path / "out1")) == 0
    assert H.cmd_run(run_args(tmp_path, reg, out=tmp_path / "out2", jobs=2)) == 0
    for name in ("cones.csv", "anchors.csv.gz", "pairs.csv.gz", "ir_ids.csv"):
        a, b = pd.read_csv(tmp_path / "out1" / name), pd.read_csv(tmp_path / "out2" / name)
        a, b = a.drop(columns=[c for c in a.columns if c.startswith("seconds_")]), b.drop(columns=[c for c in b.columns if c.startswith("seconds_")])
        assert a.equals(b), name
    assert pd.read_csv(tmp_path / "out1" / "cones.csv").cone.tolist() == ["tA_x", "tB_y"]


def test_cmd_run_only_and_the_error_for_an_empty_selection(tmp_path, monkeypatch):
    stand_in_stage1(monkeypatch)
    monkeypatch.setattr(M, "require_isolated_network", lambda read=None: ["lo"])
    reg = regions_and_raws(tmp_path)
    assert H.cmd_run(run_args(tmp_path, reg, only=["tB_y"])) == 0
    assert pd.read_csv(tmp_path / "out" / "cones.csv").cone.tolist() == ["tB_y"] and json.loads((tmp_path / "out" / "offline_proof.json").read_text())["n_runs_expected"] == 6
    with pytest.raises(M.RunStopped, match="no cone"):
        H.cmd_run(run_args(tmp_path, reg, only=["nope"]))


def test_cmd_run_exits_1_when_a_request_was_sent(tmp_path, monkeypatch):
    stand_in_stage1(monkeypatch, sent=1)
    monkeypatch.setattr(M, "require_isolated_network", lambda read=None: ["lo"])
    assert H.cmd_run(run_args(tmp_path, regions_and_raws(tmp_path), only=["tA_x"])) == 1
    assert json.loads((tmp_path / "out" / "offline_proof.json").read_text())["sent_total"] == 6


def test_cmd_run_exits_1_when_a_stage_one_run_left_no_request_record(tmp_path, monkeypatch):
    stand_in_stage1(monkeypatch, write_cap=False)
    monkeypatch.setattr(M, "require_isolated_network", lambda read=None: ["lo"])
    assert H.cmd_run(run_args(tmp_path, regions_and_raws(tmp_path), only=["tA_x"])) == 1  # 0 requests sent is not proof when the runs did not record their requests
    proof = json.loads((tmp_path / "out" / "offline_proof.json").read_text())
    assert proof["sent_total"] == 0 and proof["n_cap_records"] == 0 and proof["n_runs_expected"] == 6


def test_cmd_run_refuses_to_start_with_a_network_interface(tmp_path, monkeypatch):
    stand_in_stage1(monkeypatch)
    reg = regions_and_raws(tmp_path)
    monkeypatch.setattr(M, "PROC_NET_DEV", str(tmp_path / "net_dev"))
    (tmp_path / "net_dev").write_text("Inter-|   Receive\n face |bytes\n    lo: 1 2 3\n  eth0: 1 2 3\n")
    with pytest.raises(M.RunStopped, match="unshare"):
        H.cmd_run(run_args(tmp_path, reg))
    assert not (tmp_path / "out").exists()


# ---- the checks that come before any value --------------------------------------------------------------------------------------------------------------------------------------
def test_check_verdict_needs_every_row_ok_and_a_clean_offline_proof():
    ok = [dict(ok=True), dict(ok=True)]
    proof = dict(sent_total=0, any_stopped=False, n_cap_records=12)
    assert H.check_verdict(ok, proof) is True
    assert H.check_verdict([dict(ok=True), dict(ok=False)], proof) is False
    assert H.check_verdict([], proof) is False  # nothing checked is not a pass
    assert H.check_verdict(ok, {**proof, "sent_total": 1}) is False and H.check_verdict(ok, {**proof, "any_stopped": True}) is False and H.check_verdict(ok, {**proof, "n_cap_records": 0}) is False


def check_args(tmp_path, reg):
    return Args(raw_root=tmp_path / "raws", regions=reg, radius=None, cones=["tA_x"], out=tmp_path / "chk", scratch=tmp_path / "chk_scr")


def test_cmd_check_passes_on_the_stand_in_stage_one(tmp_path, monkeypatch):
    stand_in_stage1(monkeypatch)
    monkeypatch.setattr(M, "require_isolated_network", lambda read=None: ["lo"])
    reg = regions_and_raws(tmp_path, ("tA_x",))
    assert H.cmd_check(check_args(tmp_path, reg)) == 0
    res = json.loads((tmp_path / "chk" / "identity_check.json").read_text())
    r = res["cones"][0]
    assert res["all_ok"] is True and r["ok"] is True and r["n_anchors"] == 3 and r["n_ir_id_comparisons"] == 12 and r["n_ir_id_sets_differing"] == 0
    assert (r["n_anchor_rows_not_one"], r["n_anchor_not_at_position"], r["n_mag_row_not_anchor"], r["n_anchor_table_rows_differing_twice"], r["n_zero_shift_anchors_not_same_detection"], r["n_zero_shift_anchor_count_differs"]) == (0,) * 6
    assert res["offline_proof"]["sent_total"] == 0 and res["offline_proof"]["n_cap_records"] == 8  # S1, S1b, the zero-shift copy and five shifted runs


def test_cmd_check_a_world_without_any_anchor_is_not_a_pass(tmp_path, monkeypatch):
    empty = rows(("OBJ4", LS, at(5, 0), [("d_l4", LS, "L4", "", None, None, "new", None, None)]))  # only an optical group: no AllWISE / 2MASS row at all, in any run
    stand_in_stage1(monkeypatch, worlds={n: empty for n in (*REAL_NAMES, *C.RUNS)})
    monkeypatch.setattr(M, "require_isolated_network", lambda read=None: ["lo"])
    assert H.cmd_check(check_args(tmp_path, regions_and_raws(tmp_path, ("tA_x",)))) == 1
    r = json.loads((tmp_path / "chk" / "identity_check.json").read_text())["cones"][0]
    assert r["n_anchors"] == 0 and r["n_ir_id_sets_differing"] == 0 and r["ok"] is False  # everything that could differ is equal; only the empty set of anchors fails it


def test_cmd_check_a_missing_shifted_run_is_not_a_pass_even_when_every_id_set_that_exists_is_equal(tmp_path, monkeypatch):
    stand_in_stage1(monkeypatch)
    monkeypatch.setattr(M, "require_isolated_network", lambda read=None: ["lo"])
    monkeypatch.setattr(C, "RUNS", dict(list(C.RUNS.items())[:-1]))  # the check would silently compare fewer runs than the six it is meant to compare
    assert H.cmd_check(check_args(tmp_path, regions_and_raws(tmp_path, ("tA_x",)))) == 1
    r = json.loads((tmp_path / "chk" / "identity_check.json").read_text())["cones"][0]
    assert r["n_ir_id_comparisons"] == 10 and r["n_ir_id_sets_differing"] == 0 and r["n_anchors"] == 3 and r["ok"] is False


@pytest.mark.parametrize("world, field", [("S1b", "n_anchor_table_rows_differing_twice"), ("S0", "n_zero_shift_anchors_not_same_detection"), ("S0_fewer", "n_zero_shift_anchor_count_differs"), ("sh1_aw_N_tm_S", "n_ir_id_sets_differing")])
def test_cmd_check_fails_on_each_identity_it_checks(tmp_path, monkeypatch, world, field):
    if world == "S0_fewer":  # the zero-shift copy loses the 2MASS anchor group (and its detection)
        world, broken = "S0", real_world()[lambda d: d.object_id != "OBJ3"]
    else:
        broken = shifted_world() if world != "sh1_aw_N_tm_S" else shifted_world()[lambda d: d.detection_id != "twomass_x:0"]  # a run that holds another anchor table / loses a detection
    stand_in_stage1(monkeypatch, worlds={world: broken})
    monkeypatch.setattr(M, "require_isolated_network", lambda read=None: ["lo"])
    reg = regions_and_raws(tmp_path, ("tA_x",))
    assert H.cmd_check(check_args(tmp_path, reg)) == 1
    res = json.loads((tmp_path / "chk" / "identity_check.json").read_text())
    assert res["all_ok"] is False and res["cones"][0]["ok"] is False and res["cones"][0][field] > 0


def test_cmd_check_fails_when_a_request_was_sent(tmp_path, monkeypatch):
    stand_in_stage1(monkeypatch, sent=1)
    monkeypatch.setattr(M, "require_isolated_network", lambda read=None: ["lo"])
    reg = regions_and_raws(tmp_path, ("tA_x",))
    assert H.cmd_check(check_args(tmp_path, reg)) == 1
    res = json.loads((tmp_path / "chk" / "identity_check.json").read_text())
    assert res["cones"][0]["ok"] is True and res["all_ok"] is False and res["offline_proof"]["sent_total"] == 8


def test_the_tool_has_no_network_import_and_never_writes_a_value_into_a_name():
    src = (TOOL / "n1_post_hoc.py").read_text() + (TOOL / "n1_post_lib.py").read_text()
    for banned in ("requests", "urllib", "astroquery", "socket", "http.client"):
        assert banned not in src, banned
    assert P.VARIANTS == ("same_detection", "same_detection_real_edge") and H.TOOL_FILES == ("n1_post_lib.py", "n1_post_hoc.py")
