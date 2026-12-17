"""Tests of the N1 / N3 measurement tool (``benchmark/n1_n3``): every count against a hand-made answer, on synthetic tables.

The tool runs the real pipeline on stored raw data; nothing here does.  The two things that need the real code are the replay (call-site counters on the real ``subclass.py`` / ``phenomenon.py``,
fed with hand-made rows) and the patch of the measurement copy (applied to the real ``01_source_association.py`` in a temporary folder).
"""

from __future__ import annotations

import json
import math
import os
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

V2 = Path(__file__).resolve().parents[2]
TOOL = V2 / "benchmark" / "n1_n3"
sys.path.insert(0, str(TOOL))
sys.path.insert(0, str(V2 / "benchmark"))
import n1n3_lib as L  # noqa: E402
import n1n3_measure as M  # noqa: E402
import n1n3_replay as R  # noqa: E402

THR = {"AllWISE": 1.75, "2MASS PSC": 2.5}
LS, SDSS, PS1 = "DESI Legacy Surveys DR10", "SDSS DR18 PhotoObj", "Pan-STARRS1 DR2 MeanObject"


# ---- the sky --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
def test_galactic_centre_pole_and_a_known_point():
    l, b = L.galactic(266.40499, -28.93617)  # Sgr A*
    assert min(l, 360 - l) < 0.01 and abs(b) < 0.01
    assert L.galactic(192.85948, 27.12825)[1] == pytest.approx(90.0, abs=1e-6)
    l, b = L.galactic(0.0, 0.0)  # (ra, dec) = (0, 0) is at (96.337, -60.189)
    assert l == pytest.approx(96.337, abs=0.01) and b == pytest.approx(-60.189, abs=0.01)


def test_b_strata_edges():
    assert [L.b_stratum(x) for x in (0, 19.99, -19.99, 20.0, -20.0, 39.99, 40.0, -85)] == ["|b|<20", "|b|<20", "|b|<20", "20<=|b|<40", "20<=|b|<40", "20<=|b|<40", "|b|>=40", "|b|>=40"]


def test_thresholds_are_read_from_the_file_the_pipeline_reads():
    t = L.load_max_nsep(V2 / "Preprocess" / "assoc_max_nsep.csv")
    assert t == THR  # a change of the file must be seen here: the definition quotes 1.75 and 2.5


# ---- N1 ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
def assoc_table():
    """Five stage-1 objects.  OBJ1: AllWISE anchor + LS (nsep 1.0 in) + SDSS (nsep 2.0 out); OBJ2: AllWISE anchor + Gaia + PS1 (nsep 3.0 out);
    OBJ3: 2MASS anchor + LS (nsep 2.4 in) + PS1 (nsep 2.6 out) + a GALEX row (nsep 9.9, not an optical row); OBJ4: LS anchor + AllWISE (matched, nsep 5, not in G_A); OBJ5: AllWISE alone."""
    r = lambda oid, det, cat, status, nsep, anchor: dict(object_id=oid, detection_id=det, catalog=cat, association_status=status, normalized_separation=nsep, match_separation_arcsec=None if nsep is None else nsep * 0.4, object_anchor_catalog=anchor)  # fmt: skip
    return pd.DataFrame([
        r("OBJ1", "a1", "AllWISE", "new", None, "AllWISE"), r("OBJ1", "l1", LS, "matched", 1.0, "AllWISE"), r("OBJ1", "s1", SDSS, "matched", 2.0, "AllWISE"),
        r("OBJ2", "a2", "AllWISE", "new", None, "AllWISE"), r("OBJ2", "g2", "Gaia DR3", "matched", 0.5, "AllWISE"), r("OBJ2", "p2", PS1, "matched", 3.0, "AllWISE"),
        r("OBJ3", "t3", "2MASS PSC", "new", None, "2MASS PSC"), r("OBJ3", "l3", LS, "matched", 2.4, "2MASS PSC"), r("OBJ3", "p3", PS1, "matched", 2.6, "2MASS PSC"), r("OBJ3", "x3", "GALEX", "matched", 9.9, "2MASS PSC"),
        r("OBJ4", "l4", LS, "new", None, LS), r("OBJ4", "a4", "AllWISE", "matched", 5.0, LS),
        r("OBJ5", "a5", "AllWISE", "new", None, "AllWISE"),
    ])  # fmt: skip


def test_groups_and_the_pairs_M():
    a = assoc_table()
    g = L.groups_table(a).set_index("object_id")
    assert g.loc["OBJ2", "has_gaia"] and not g.loc["OBJ1", "has_gaia"] and g.loc["OBJ4", "anchor"] == LS and g.loc["OBJ3", "n_members"] == 4
    m = L.m_rows(a, THR).set_index("detection_id")
    assert sorted(m.index) == ["l1", "l3", "p2", "p3", "s1"]  # optical, matched, G_A only: not the GALEX row, not the LS-anchored OBJ4
    assert m.loc[["l1", "s1", "p2", "l3", "p3"], "out"].tolist() == [False, True, True, False, True]
    assert m.loc["p2", "threshold"] == 1.75 and m.loc["p3", "threshold"] == 2.5  # the ANCHOR's threshold, not the row's
    assert bool(m.loc["p2", "has_gaia"]) and not bool(m.loc["s1", "has_gaia"])


def test_the_cut_is_strictly_greater_than():
    a = assoc_table()
    a.loc[a.detection_id == "s1", "normalized_separation"] = 1.75  # on the threshold: kept (the pipeline cuts at ">")
    a.loc[a.detection_id == "p3", "normalized_separation"] = 2.5000001
    m = L.m_rows(a, THR).set_index("detection_id")
    assert not m.loc["s1", "out"] and m.loc["p3", "out"]


def test_n1_counts_for_the_independent_objects_only():
    a = assoc_table()
    g = L.groups_table(a)
    m = L.m_rows(a, THR, g)
    objs = pd.DataFrame({"object_id": ["OBJ1", "OBJ2", "OBJ3", "OBJ4"]})  # OBJ5 is a fragment attached to a parent: not an independent object
    c = L.n1_counts(objs, g, m)
    assert c["n_objects"] == 4 and c["n_ga"] == 3 and c["n_ga_anchor_allwise"] == 2 and c["n_ga_anchor_2mass"] == 1
    assert c["n_ga_with_gaia"] == 1 and c["n_ga_without_gaia"] == 2
    assert c["n_m"] == 5 and c["n_m_out"] == 3 and c["n_objects_with_m_out"] == 3 and c["n_objects_with_m"] == 3 and c["n_m_missing_nsep"] == 0
    a2 = assoc_table()
    a2.loc[a2.detection_id == "s1", "normalized_separation"] = np.nan  # a matched row without a separation: counted, and not M_out
    m2 = L.m_rows(a2, THR, g)
    c3 = L.n1_counts(objs, g, m2)
    assert c3["n_m_missing_nsep"] == 1 and c3["n_m_out"] == 2 and not m2.set_index("detection_id").loc["s1", "out"]
    c2 = L.n1_counts(pd.DataFrame({"object_id": ["OBJ1"]}), g, m)  # M rows of the other objects are reported apart, not dropped silently
    assert c2["n_m"] == 2 and c2["n_m_rows_in_non_top_objects"] == 3


# ---- N3 ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
def objs_table():
    nan = np.nan
    return pd.DataFrame({
        "2mass_psc__Qflg": ["AAA", "UUU", "AUX", "EFA", "", "UAU", ""],
        "2mass_psc__Jmag": [10.0, 17.5, 16.5, 15.0, nan, 16.2, nan],
        "2mass_psc__Hmag": [9.5, 16.5, 15.6, 14.0, nan, 15.9, nan],
        "2mass_psc__Kmag": [9.4, 15.9, nan, 13.9, nan, 15.0, nan],
        "2mass_psc__e_Jmag": [0.03, nan, 0.2, 0.1, nan, 0.5, nan],
        "2mass_psc__e_Hmag": [0.03, nan, nan, nan, nan, 0.3, nan],
        "2mass_psc__e_Kmag": [0.03, nan, nan, 0.1, nan, nan, nan],
        "allwise__Jmag": [nan, nan, nan, nan, 14.0, nan, 15.0],
        "allwise__Hmag": [nan, nan, nan, nan, 13.0, nan, 14.0],
        "allwise__Kmag": [nan, nan, nan, nan, 12.5, nan, 13.5],
        "allwise__e_Jmag": [nan, nan, nan, nan, 0.05, nan, nan],
        "allwise__e_Hmag": [nan, nan, nan, nan, nan, nan, 0.1],
        "allwise__e_Kmag": [nan, nan, nan, nan, 0.06, nan, nan],
    })  # fmt: skip


def test_band_status_row_function_and_vector_function_agree():
    o = objs_table()
    f = L.n3_frame(o)
    for i, row in o.iterrows():
        for b in L.BANDS:
            assert L.band_source(row, b) == f.loc[i, f"{b}_src"]
            want = L.band_is_upper_limit(row, b)
            assert (False if want is None else want) == bool(f.loc[i, f"{b}_u"])


def test_n3_hand_counts():
    f = L.n3_frame(objs_table())
    # rows 0-3 and 5 have a PSC member (Qflg with three letters); rows 4 and 6 have the 2MASS values on their AllWISE row only
    assert f.psc_row.tolist() == [True, True, True, True, False, True, False]
    assert f.J_src.tolist() == ["psc", "psc", "psc", "psc", "allwise", "psc", "allwise"] and f.K_src.tolist() == ["psc", "psc", "none", "psc", "allwise", "psc", "allwise"]  # row 2 has no K magnitude (letter X)
    r1 = L.n3_report1(f).set_index(["path", "band"])
    psc = r1.loc["psc"]
    assert psc.n_rows.tolist() == [5, 5, 5]  # per band: ALL PSC rows, also those whose letter says there is no magnitude
    assert psc.n_u.tolist() == [2, 2, 2] and psc.n_x.tolist() == [0, 0, 1] and psc.n_f.tolist() == [0, 1, 0] and psc.n_e.tolist() == [1, 0, 0]  # J: rows 1, 5 U, row 3 E; H: rows 1, 2 U, row 3 F; K: rows 1, 5 U, row 2 X
    assert psc.n_err_empty.tolist() == [1, 3, 3]
    assert psc.n_u_with_error.tolist() == [1, 0, 0] and psc.n_error_empty_not_u.tolist() == [0, 1, 1]  # the two definitions disagree: J row 5 (U, error 0.5); H row 3 (F, no error); K row 2 (X, no error)
    # the AllWISE path: row 4 has J, K errors (not limits), H without error (a limit); row 6 has J, K without error (limits) and an H error
    aw = r1.loc["allwise"]
    assert aw.n_rows.tolist() == [2, 2, 2] and aw.n_u.tolist() == [1, 1, 1]


def test_faint_rows_and_j_bins():
    f = L.n3_frame(objs_table())
    c = L.n3_faint_rows(f)
    assert c == {"n_psc_rows": 5, "n_psc_j_gt_16": 3, "n_psc_j_gt_16_any_u": 3}  # J 17.5 (UUU), 16.5 (AUX), 16.2 (UAU)
    b = L.n3_by_j_bin(f).set_index("j_bin")
    assert b.loc["J>=17", "n_rows"] == 1 and b.loc["16<=J<17", "n_rows"] == 2 and b.loc["15<=J<16", "n_rows"] == 1 and b.loc["J<14", "n_rows"] == 1


# ---- counterfactual comparison ----------------------------------------------------------------------------------------------------------------------------------------------------------------
def two_runs():
    base = pd.DataFrame({"object_id": ["O1", "O2", "O3", "O4"], "ra": ["1", "2", "3", "4"], "dec": ["0", "0", "0", "0"], "primary_class": ["STAR", "STAR", "GALAXY", "STAR"], "subclass_tags": ["RED_CLUMP", "", "a; b", ""],
                         "subclass_code": ["S1", "S2", "", ""], "phenomenon_class": ["UNKNOWN", "UNKNOWN", "UNKNOWN", "UNKNOWN"], "2mass_psc__Jmag": ["16", "17", "18", "19"], "physical_class": ["", "", "", ""]})  # fmt: skip
    cf = base.copy()
    cf.loc[0, "subclass_tags"] = ""  # O1 loses a tag
    cf.loc[2, "subclass_tags"] = "a; c"  # O3: b removed, c added
    cf.loc[1, "phenomenon_class"] = "PN"
    cf.loc[3, "2mass_psc__Jmag"] = ""  # an input column only
    cf.loc[3, "object_id"] = "O9"  # O4 is gone and a new id appears
    return base, cf


def test_align_requires_the_same_id_and_position():
    base, cf = two_runs()
    cf2 = cf.copy()
    cf2.loc[1, "ra"] = "2.5"  # O2 has the id of the baseline's O2 but sits elsewhere: not the same object
    b, c, info = L.align(base, cf2)
    assert info == dict(n_base=4, n_cf=4, n_aligned=2, n_id_moved=1, n_only_base=1, n_only_cf=1) and list(b.index) == ["O1", "O3"]


def test_changed_columns_groups_tags_and_transitions():
    base, cf = two_runs()
    b, c, info = L.align(base, cf)
    assert info["n_aligned"] == 3
    cols = L.changed_columns(b, c).set_index("column")
    assert cols.loc["subclass_tags", "n_changed"] == 2 and cols.loc["phenomenon_class", "n_changed"] == 1 and "2mass_psc__Jmag" not in cols.index  # O4 (the changed input) is not aligned
    by = L.changed_objects_by_group(b, c)
    assert by["subclass"] == 2 and by["phenomenon"] == 1 and by["primary"] == 0 and by["physical"] == 0
    t = L.tag_changes(b, c).set_index(["direction", "label"]).n_objects
    assert t.to_dict() == {("added", "c"): 1, ("removed", "RED_CLUMP"): 1, ("removed", "b"): 1}
    tr = L.transitions(b, c, "phenomenon_class")
    assert tr.to_dict("records") == [dict(column="phenomenon_class", old="UNKNOWN", new="PN", n_objects=1)]
    assert L.transitions(b, c, "primary_class").empty


def test_a_column_equal_after_filling_empty_is_not_a_change():
    base, _ = two_runs()
    other = base.copy()
    other.loc[1, "subclass_tags"] = np.nan  # "" read back as NaN
    b, c, _ = L.align(base, other)
    assert L.changed_columns(b, c).empty


# ---- raw copy with the upper limits blanked ---------------------------------------------------------------------------------------------------------------------------------------------------------
def test_blank_upper_limits_changes_only_the_upper_limit_magnitudes(tmp_path):
    raw = tmp_path / "raw"
    raw.mkdir()
    (raw / "twomass_x.csv").write_text("catalog,Jmag,e_Jmag,Hmag,e_Hmag,Kmag,e_Kmag,Qflg,Rflg\n2MASS PSC,17.5,,16.5,,15.9,,UUU,222\n2MASS PSC,10.0,0.03,9.5,0.03,9.4,0.03,AAA,222\n2MASS PSC,16.2,,15.9,0.3,15.0,,UAU,222\n")
    (raw / "allwise_x.csv").write_text("catalog,W1mag,Jmag,e_Jmag,Hmag,e_Hmag,Kmag,e_Kmag\nAllWISE,12.0,14.0,0.05,13.0,,12.5,0.06\nAllWISE,12.0,,,,,,\n")
    (raw / "search.json").write_text('{"ra": 1}')
    (raw / "gaia_x.csv").write_text("catalog,Jmag\nG,1\n")
    changed = M.blank_upper_limits(raw, tmp_path / "cf")
    assert changed["twomass"] == {"J": 2, "H": 1, "K": 2} and changed["allwise"] == {"J": 0, "H": 1, "K": 0}
    t = pd.read_csv(tmp_path / "cf" / "twomass_x.csv", dtype=str, keep_default_na=False)
    assert t.Jmag.tolist() == ["", "10.0", ""] and t.Hmag.tolist() == ["", "9.5", "15.9"] and t.Kmag.tolist() == ["", "9.4", ""]
    assert t.Qflg.tolist() == ["UUU", "AAA", "UAU"] and t.Rflg.tolist() == ["222"] * 3 and t.e_Jmag.tolist() == ["", "0.03", ""]  # nothing else touched, text kept
    w = pd.read_csv(tmp_path / "cf" / "allwise_x.csv", dtype=str, keep_default_na=False)
    assert w.Hmag.tolist() == ["", ""] and w.Jmag.tolist() == ["14.0", ""] and w.Kmag.tolist() == ["12.5", ""]
    assert (tmp_path / "cf" / "gaia_x.csv").is_symlink() and (tmp_path / "cf" / "search.json").read_text() == '{"ra": 1}'
    assert (raw / "twomass_x.csv").read_text().startswith("catalog,Jmag") and "UUU" in (raw / "twomass_x.csv").read_text() and "17.5" in (raw / "twomass_x.csv").read_text()  # the original is untouched


# ---- the offline guard --------------------------------------------------------------------------------------------------------------------------------------------------------------------------
NET = "Inter-|   Receive                                                |  Transmit\n face |bytes    packets errs drop fifo frame compressed multicast|bytes    packets errs drop fifo colls carrier compressed\n"


def test_offline_guard_accepts_loopback_only():
    assert M.require_isolated_network(lambda: NET + "    lo: 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0\n") == ["lo"]
    with pytest.raises(M.RunStopped, match="eth0"):
        M.require_isolated_network(lambda: NET + "    lo: 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0\n  eth0: 1 1 0 0 0 0 0 0 1 1 0 0 0 0 0 0\n")
    with pytest.raises(M.RunStopped, match="header"):
        M.require_isolated_network(lambda: "nothing\n")
    with pytest.raises(M.RunStopped, match="cannot read"):
        M.require_isolated_network(lambda: (_ for _ in ()).throw(OSError("denied")))


def test_the_tool_refuses_to_run_outside_an_isolated_namespace_if_one_has_an_interface():
    if M.parse_net_dev(Path("/proc/self/net/dev").read_text()) == ["lo"]:
        assert M.require_isolated_network() == ["lo"]
    else:
        with pytest.raises(M.RunStopped):
            M.require_isolated_network()


# ---- the measurement copy -----------------------------------------------------------------------------------------------------------------------------------------------------------------------
def test_the_counterfactual_patch_applies_once_to_the_real_stage_1_and_only_there(tmp_path):
    src = tmp_path / "v2"
    (src / "Preprocess").mkdir(parents=True)
    (src / "benchmark").mkdir()
    (src / "benchmark" / "big.txt").write_text("x")
    real = (V2 / "Preprocess" / "01_source_association.py").read_text(encoding="utf-8")
    (src / "Preprocess" / "01_source_association.py").write_text(real)
    (src / "Preprocess" / "assoc_max_nsep.csv").write_text("catalog,max_nsep\nAllWISE,1.75\n")
    rec = M.make_cf_copy(tmp_path / "copy", src)
    patched = (tmp_path / "copy" / "Preprocess" / "01_source_association.py").read_text(encoding="utf-8")
    assert patched.count(M.CF_NEW) == 1 and patched.replace(M.CF_NEW, M.CF_OLD) == real  # the patch adds the block and nothing else
    assert not (tmp_path / "copy" / "benchmark").exists() and (src / "Preprocess" / "01_source_association.py").read_text(encoding="utf-8") == real  # main's file is untouched
    assert rec["original_sha256"] != rec["patched_sha256"]
    compile(patched, "01_source_association.py", "exec")


def test_the_patch_refuses_a_checkout_where_the_line_is_not_there_exactly_once(tmp_path):
    src = tmp_path / "v2"
    (src / "Preprocess").mkdir(parents=True)
    (src / "Preprocess" / "01_source_association.py").write_text("nothing to patch\n")
    with pytest.raises(M.RunStopped, match="0 times"):
        M.make_cf_copy(tmp_path / "copy", src)


# ---- the replay -----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
def test_the_pinned_lines_are_the_lines_the_definition_names():
    R.verify_pins(V2 / "Classifier")


def test_a_moved_line_stops_the_replay(tmp_path):
    cls = tmp_path / "Classifier"
    shutil.copytree(V2 / "Classifier", cls, ignore=shutil.ignore_patterns("*.csv", "*.gz", "*.npz", "__pycache__", "truth", "validation", "reference", "*_data", "star_diverse_validation", "wd_hr_gates_gaia"))
    p = cls / "subclass.py"
    lines = p.read_text(encoding="utf-8").splitlines(keepends=True)
    lines.insert(0, "# one line more\n")
    p.write_text("".join(lines), encoding="utf-8")
    with pytest.raises(R.PinError, match="subclass.py"):
        R.verify_pins(cls)


@pytest.fixture(scope="module")
def replayer():
    return R.Replayer(V2)


def row(**kw):
    base = {"object_id": "O1", "primary_class": "STAR", "catalogs": "2MASS PSC"}
    base.update(kw)
    return base


def test_phenomenon_line_counts_a_reach_an_upper_limit_and_a_decision(replayer):
    # a PN-like row: J-H small, W1-W4 large (AB values; the Vega offsets are removed inside)
    kw = {"std_mag__2mass_j": 0.91 + 12.0, "std_mag__2mass_h": 1.39 + 11.8, "std_mag__2mass_ks": 1.85 + 11.5, "std_mag__wise_w1": 2.699 + 10.0, "std_mag__wise_w4": 6.62 + 1.0, "std_mag__wise_w2": 3.339 + 9.0, "std_mag__wise_w3": 5.174 + 5.0}
    ok = replayer.replay(row(**kw, **{"2mass_psc__Jmag": 12.9, "2mass_psc__Hmag": 13.2, "2mass_psc__Kmag": 13.35, "2mass_psc__Qflg": "AAA", "2mass_psc__e_Jmag": 0.03, "2mass_psc__e_Hmag": 0.03, "2mass_psc__e_Kmag": 0.03}))
    assert ok["reach:phenomenon:249"] and not ok["T:phenomenon:249"] and ok["fired:phenomenon:249"]
    lim = replayer.replay(row(**kw, **{"2mass_psc__Jmag": 12.9, "2mass_psc__Hmag": 13.2, "2mass_psc__Kmag": 13.35, "2mass_psc__Qflg": "AUA", "2mass_psc__e_Jmag": 0.03, "2mass_psc__e_Kmag": 0.03}))
    assert lim["reach:phenomenon:249"] and lim["T:phenomenon:249"] and lim["fired:phenomenon:249"]  # H is a limit and it was read: T; the PN decision was taken
    gal = replayer.replay(row(**kw, primary_class="GALAXY"))
    assert not gal["reach:phenomenon:249"]  # a GALAXY is not tested: the line is not reached
    no_mag = replayer.replay(row(primary_class="STAR"))
    assert no_mag["reach:phenomenon:249"] and not no_mag["T:phenomenon:249"] and not no_mag["fired:phenomenon:249"]  # reached, nothing to read


def test_subclass_lines_count_reach_before_the_condition(replayer):
    r = row(**{"2mass_psc__Jmag": 16.0, "2mass_psc__Kmag": 15.0, "2mass_psc__Qflg": "UAU", "2mass_psc__e_Kmag": np.nan})
    replayer.events = {}
    replayer.sub.star_tags(r)  # no Gaia magnitude and no position: the red-clump condition cannot hold, but the Ks line is executed
    assert replayer.events["subclass:873"]["K"] == (True, True)
    replayer.events, replayer.ctx = {}, "subclass"
    replayer.sub.agb_features(r)
    assert replayer.events["subclass:1039"]["J"] == (True, True) and replayer.events["subclass:1040"]["K"] == (True, True)
    assert replayer.events["subclass:1030"]["J"] == (True, True) and replayer.events["subclass:1031"]["K"] == (True, True)  # the Wesenheit colour reads the same two bands
    replayer.events, replayer.ctx = {}, "subclass"
    replayer.sub.abs_mags(r)
    assert "subclass:1107" not in replayer.events  # the Ks line of abs_mags is only reached with a good Gaia parallax: without one the function returns before it, and the site counts "not reached"
    r_plx = {**r, "gaia_dr3__parallax": 2.0, "gaia_dr3__parallax_error": 0.1, "gaia_dr3__ruwe": 1.0}
    replayer.events, replayer.ctx = {}, "subclass"
    replayer.sub.abs_mags(r_plx)
    assert replayer.events["subclass:1107"]["K"] == (True, True)
    replayer.events, replayer.ctx = {}, "physical"
    replayer.sub.abs_mags(r_plx)
    assert "physical:1107" in replayer.events and "subclass:1107" not in replayer.events  # the physical axis' call is its own site


def test_a_value_from_the_allwise_columns_is_judged_by_the_allwise_error(replayer):
    plx = {"gaia_dr3__parallax": 2.0, "gaia_dr3__parallax_error": 0.1, "gaia_dr3__ruwe": 1.0}
    r = row(**{"allwise__Kmag": 12.5, "allwise__e_Kmag": 0.06}, **plx)
    replayer.events, replayer.ctx = {}, "subclass"
    replayer.sub.abs_mags(r)
    assert replayer.events["subclass:1107"]["K"] == (True, False)
    r2 = row(**{"allwise__Kmag": 12.5}, **plx)
    replayer.events = {}
    replayer.sub.abs_mags(r2)
    assert replayer.events["subclass:1107"]["K"] == (True, True)


def test_replay_outputs_are_compared_with_the_stored_ones(replayer):
    res = replayer.replay(row())
    stored = {"subclass_code": res["replay_subclass_code"], "subclass_tags": res["replay_subclass_tags"], "subclass_rule": res["replay_subclass_rule"], "phenomenon_class": res["replay_phenomenon_class"],
              "phenomenon_status": res["replay_phenomenon_status"], "physical_status": res["replay_physical_status"]}  # fmt: skip
    assert R.compare_with_stored(res, stored)
    assert R.compare_with_stored(res, {**stored, "subclass_tags": "something else"}) is False


def test_prepare_rows_adds_the_eight_axis_columns_of_the_same_object():
    rows = R.prepare_rows([{"object_id": "O1", "x": 1}, {"object_id": "O2"}], {"O1": {"physical_class": "AGB", "phenomenon_status": "S", "not_an_axis_column": 9}})
    assert rows[0] == {"object_id": "O1", "x": 1, "physical_class": "AGB", "phenomenon_status": "S"} and rows[1] == {"object_id": "O2"}


# ---- additions after the first mutation run (each kills a mutant that the first version of the tests let through) ---------------------------------------------------------------------------
def test_ambiguous_new_rows_are_not_matched_pairs():
    extra = pd.DataFrame([dict(object_id="OBJ6", detection_id="a6", catalog="AllWISE", association_status="new", normalized_separation=None, match_separation_arcsec=None, object_anchor_catalog="AllWISE"),
                          dict(object_id="OBJ6", detection_id="l6", catalog=LS, association_status="ambiguous_new", normalized_separation=3.0, match_separation_arcsec=1.2, object_anchor_catalog="AllWISE")])  # fmt: skip
    m = L.m_rows(pd.concat([assoc_table(), extra], ignore_index=True), THR)
    assert "l6" not in set(m.detection_id)  # only status "matched" is a pair of the definition; an ambiguous row belongs to no object


def test_a_value_is_read_from_the_psc_columns_before_the_allwise_columns():
    nan = np.nan
    o = pd.DataFrame({"2mass_psc__Qflg": ["AAA"], "2mass_psc__Jmag": [16.0], "2mass_psc__e_Jmag": [0.1], "allwise__Jmag": [15.0], "allwise__e_Jmag": [nan]})
    f = L.n3_frame(o)
    assert f.J_src.tolist() == ["psc"] and f.J_mag.tolist() == [16.0] and not f.J_u.iloc[0]  # the classifier's _num takes the first column that has a value
    assert L.band_source(o.iloc[0], "J") == "psc" and L.band_is_upper_limit(o.iloc[0], "J") is False


def test_only_a_three_letter_flag_makes_a_psc_row():
    o = pd.DataFrame({"2mass_psc__Qflg": ["A", "", np.nan, "AAA", "UU"]})
    assert L.n3_frame(o).psc_row.tolist() == [False, False, False, True, False]


def test_faint_rows_are_strictly_fainter_than_j_16_and_the_r_strata_edges():
    o = pd.DataFrame({"2mass_psc__Qflg": ["UUU", "UUU", "AAA"], "2mass_psc__Jmag": [16.0, 16.01, 16.5], "2mass_psc__e_Jmag": [np.nan, np.nan, 0.1]})
    c = L.n3_faint_rows(L.n3_frame(o))
    assert c["n_psc_j_gt_16"] == 2 and c["n_psc_j_gt_16_any_u"] == 1  # J = 16.0 exactly is not "J > 16"
    assert [L.bin_label(v, L.LS_R_STRATA) for v in (19.99, 20.0, 21.999, 22.0, 22.2, 22.999, 23.0, np.nan)] == ["r<20", "20<=r<21", "21<=r<22", "22<=r<23", "22<=r<23", "22<=r<23", "r>=23", "missing"]


def test_the_allwise_path_counts_its_own_upper_limits():
    nan = np.nan
    o = pd.DataFrame({"2mass_psc__Qflg": ["", "", ""], "allwise__Jmag": [14.0, 15.0, 16.0], "allwise__e_Jmag": [0.1, nan, 0.2]})
    aw = L.n3_report1(L.n3_frame(o)).set_index(["path", "band"]).loc[("allwise", "J")]
    assert aw.n_rows == 3 and aw.n_u == 1  # one of three has no error: a limit.  (Not 2: the count is of the empty errors)


def test_the_offline_guard_rejects_a_header_that_is_not_the_net_dev_header():
    bad = "Inter-|   Receive |  Transmit\n nothing here at all\n    lo: 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0\n"
    with pytest.raises(M.RunStopped, match="header"):
        M.parse_net_dev(bad)
    with pytest.raises(M.RunStopped, match="name: counters"):
        M.parse_net_dev(NET + "garbage without a colon\n")


def test_an_x_flag_band_is_not_blanked_even_if_a_magnitude_is_there(tmp_path):
    raw = tmp_path / "raw"
    raw.mkdir()
    (raw / "twomass_x.csv").write_text("catalog,Jmag,e_Jmag,Hmag,e_Hmag,Kmag,e_Kmag,Qflg\n2MASS PSC,12.0,0.1,16.0,,12.5,0.1,AXA\n")  # X: no valid brightness estimate; the file still carries a value: only U is blanked
    changed = M.blank_upper_limits(raw, tmp_path / "cf")
    assert changed["twomass"] == {"J": 0, "H": 0, "K": 0}
    assert pd.read_csv(tmp_path / "cf" / "twomass_x.csv", dtype=str, keep_default_na=False).Hmag.tolist() == ["16.0"]


def test_the_patch_is_refused_where_its_line_occurs_twice(tmp_path):
    src = tmp_path / "v2"
    (src / "Preprocess").mkdir(parents=True)
    real = (V2 / "Preprocess" / "01_source_association.py").read_text(encoding="utf-8")
    (src / "Preprocess" / "01_source_association.py").write_text(real + "\n" + real)
    with pytest.raises(M.RunStopped, match="2 times"):
        M.make_cf_copy(tmp_path / "copy", src)


def _run_added_block(det_catalog, nsep, anchor_catalog):
    """Execute the lines the patch adds (and only those) with hand-made variables; return the ``accepted`` flag it leaves."""
    import textwrap

    added = textwrap.dedent(M.CF_NEW[len(M.CF_OLD):])
    ns = {"det": {"catalog": det_catalog}, "result": {"normalized_separation": nsep, "accepted": True}, "group": {"anchor": {"catalog": anchor_catalog}}, "_MAX_NSEP": dict(THR)}
    exec(compile(added, "<cf block>", "exec"), ns)
    return ns["result"]["accepted"]


def test_the_patched_cut_is_the_stage_1_cut_seen_from_the_anchor():
    assert M.CF_NEW.startswith(M.CF_OLD)
    assert _run_added_block(LS, 1.75, "AllWISE") is True  # on the threshold: kept, as the stage-1 cut keeps it
    assert _run_added_block(LS, 1.7500001, "AllWISE") is False
    assert _run_added_block(PS1, 2.4, "2MASS PSC") is True and _run_added_block(PS1, 2.6, "2MASS PSC") is False  # the ANCHOR's threshold
    assert _run_added_block(SDSS, 2.0, "AllWISE") is False  # all three optical catalogues
    assert _run_added_block("GALEX", 9.9, "AllWISE") is True and _run_added_block("Gaia DR3", 9.9, "AllWISE") is True  # no other catalogue is touched
    assert _run_added_block(LS, 9.9, LS) is True and _run_added_block(LS, 9.9, "Gaia DR3") is True  # an anchor without a threshold: no cut
    assert _run_added_block(LS, None, "AllWISE") is True  # no separation: nothing to cut on (and no TypeError)


def test_the_cone_centre_object_is_the_one_with_most_members_within_2_arcsec():
    top = pd.DataFrame({"object_id": ["A", "B", "C"], "ra": [10.0, 10.0 + 1.0 / 3600, 10.0 + 5.0 / 3600], "dec": [0.0, 0.0, 0.0]})
    groups = pd.DataFrame({"object_id": ["A", "B", "C"], "n_members": [1, 3, 9]})
    assert M.centre_object(top, groups, 10.0, 0.0) == "B"  # C has most members but lies 5'' away
    assert M.centre_object(top.iloc[[2]], groups, 10.0, 0.0) is None
    tie = pd.DataFrame({"object_id": ["A", "B"], "ra": [10.0 + 1.5 / 3600, 10.0 + 0.5 / 3600], "dec": [0.0, 0.0]})
    assert M.centre_object(tie, pd.DataFrame({"object_id": ["A", "B"], "n_members": [2, 2]}), 10.0, 0.0) == "B"  # equal members: the nearest


def test_the_pipeline_environment_is_clean_and_capped(monkeypatch, tmp_path):
    monkeypatch.setenv("V2_FOO", "1")
    monkeypatch.setenv("V2_HTTP_CAP", "500")
    env = M.clean_env(tmp_path / "cap.jsonl")
    assert "V2_FOO" not in env and env["V2_HTTP_CAP"] == "1" and env["V2_HTTP_CAP_FILE"] == str(tmp_path / "cap.jsonl")
    assert env["PYTHONHASHSEED"] == "0" and env["PYTHONDONTWRITEBYTECODE"] == "1"


def test_the_red_clump_line_reports_a_decision_also_when_ks_is_an_upper_limit(replayer):
    clump = {"gaia_dr3__parallax": 1.0, "gaia_dr3__parallax_error": 0.05, "gaia_dr3__ruwe": 1.0, "gaia_dr3__phot_g_mean_mag": 10.6, "gaia_dr3__ag_gspphot": 0.1, "gaia_dr3__bp_rp": 1.35,
             "gaia_dr3__ebpminrp_gspphot": 0.05, "2mass_psc__Jmag": 9.3, "2mass_psc__Kmag": 8.5, "catalogs": "2MASS PSC|Gaia DR3"}  # a synthetic red-clump star (M_G 0.50 at G-Ks 2.1)
    a = replayer.replay(row(**clump, **{"2mass_psc__Qflg": "AAA"}))
    assert a["reach:subclass:873"] and not a["T:subclass:873"] and a["fired:subclass:873"]
    u = replayer.replay(row(**clump, **{"2mass_psc__Qflg": "AAU"}))
    assert u["reach:subclass:873"] and u["T:subclass:873"] and u["fired:subclass:873"]  # Ks is a limit and the tag was set on it: the (T and fired) cell of the report
    no = replayer.replay(row(**{**clump, "gaia_dr3__phot_g_mean_mag": 14.0}, **{"2mass_psc__Qflg": "AAU"}))
    assert no["reach:subclass:873"] and no["T:subclass:873"] and not no["fired:subclass:873"]  # reached, an upper limit, and no tag


def test_the_selection_header_line_has_the_cone_count_the_b_range_and_the_area():
    regions = pd.DataFrame({"name": ["a", "b", "c"], "ra": [192.85948, 0.0, 266.40499], "dec": [27.12825, 0.0, -28.93617], "r": [4.0, 4.0, 4.0]})  # |b| = 90, 60.2, 0.0
    line = M.selection_line("setX", regions, "chosen by a rule")
    assert line.startswith("setX: chosen by a rule | cones 3, radius 4 arcmin, |b| of the cone centres 0.0-90.0 deg, ")
    assert line.endswith("area %.3f deg^2 (sum of pi r^2, overlaps not subtracted)" % (3 * math.pi * (4 / 60) ** 2))
    mixed = pd.DataFrame({"name": ["a", "b"], "ra": [0.0, 0.0], "dec": [0.0, 0.0], "r": [3.0, 4.0]})
    assert "radius 3, 4 arcmin" in M.selection_line("s", mixed, "t") and "area %.3f" % (math.pi * ((3 / 60) ** 2 + (4 / 60) ** 2)) in M.selection_line("s", mixed, "t")


# ---- the request-0 proof is a record -------------------------------------------------------------------------------------------------------------------------------------------------------------
STUB_PIPELINE = """import os
import sys


def main():
    print("ran", sys.argv[1:])


def exit_now(code=0):
    sys.stdout.flush()
    os._exit(code)


if __name__ == "__main__":
    main()
    exit_now(0)
"""


def test_the_child_wrapper_leaves_its_cap_line_although_the_pipeline_ends_with_os_exit(tmp_path):
    v2 = tmp_path / "v2"
    (v2 / "Get_data").mkdir(parents=True)
    shutil.copy(V2 / "Get_data" / "throttle.py", v2 / "Get_data" / "throttle.py")
    (v2 / "pipeline.py").write_text(STUB_PIPELINE)
    cap = tmp_path / "cap.jsonl"
    env = {k: v for k, v in os.environ.items() if not k.startswith("V2_")}
    env.update(V2_HTTP_CAP="1", V2_HTTP_CAP_FILE=str(cap))
    r = subprocess.run([sys.executable, str(TOOL / "_child_pipeline.py"), str(v2), "--work", "w"], env=env, capture_output=True, text=True)
    assert r.returncode == 0 and "ran ['--work', 'w']" in r.stdout, r.stderr
    lines = [json.loads(x) for x in cap.read_text().splitlines()]
    assert len(lines) == 1 and lines[0]["cap"] == 1 and lines[0]["sent"] == 0 and lines[0]["stopped"] is False  # one line, written although the stub's exit_now is os._exit


def _stub_child(tmp_path, body):
    p = tmp_path / "child.py"
    p.write_text(body)
    return p


WRITE_LINE = 'import json, os\nopen(os.environ["V2_HTTP_CAP_FILE"], "a").write(json.dumps({"cap": %s, "sent": %s, "stopped": False}) + "\\n")\n'


def test_run_pipeline_demands_one_cap_record_with_cap_1_and_sent_0(tmp_path, monkeypatch):
    cap = tmp_path / "cap.jsonl"
    run = lambda: M.run_pipeline(tmp_path, tmp_path, 1.0, 2.0, 4.0, tmp_path / "w", cap)  # noqa: E731
    monkeypatch.setattr(M, "CHILD", _stub_child(tmp_path, WRITE_LINE % (1, 0)))
    assert run() >= 0 and run() >= 0 and len(M.read_cap_lines(cap)) == 2  # each run adds exactly one line
    monkeypatch.setattr(M, "CHILD", _stub_child(tmp_path, "pass\n"))
    with pytest.raises(M.RunStopped, match="proof is missing"):
        run()  # exit 0 and no line: the absence of a record is not a proof
    monkeypatch.setattr(M, "CHILD", _stub_child(tmp_path, WRITE_LINE % (1, 1)))
    with pytest.raises(M.RunStopped, match="not an offline run"):
        run()  # a request was attempted
    monkeypatch.setattr(M, "CHILD", _stub_child(tmp_path, WRITE_LINE % (5, 0)))
    with pytest.raises(M.RunStopped, match="not an offline run"):
        run()  # the cap was not 1
    monkeypatch.setattr(M, "CHILD", _stub_child(tmp_path, "import sys\nsys.exit(3)\n"))
    with pytest.raises(RuntimeError, match="pipeline failed"):
        run()


# ---- the aggregation (the numbers of the reports) -----------------------------------------------------------------------------------------------------------------------------------------------
def fake_results():
    """Three cones the way ``measure_base`` returns them, hand-made.  c1 and c3 (|b|<20): the seven objects of the 2MASS table ``objs_table`` (rows 0-3 and 4-6); c2 (|b|>=40): two objects, its first two rows.
    N3 counterfactual: c1 and c3 had nothing to blank (skipped), c2 was run."""
    nan = np.nan
    n3 = L.n3_frame(objs_table())
    c1 = pd.concat([pd.DataFrame({
        "object_id": [f"A{i}" for i in range(1, 8)], "cone": "c1", "b_stratum": "|b|<20",
        "anchor": ["AllWISE", "AllWISE", "2MASS PSC", LS, "AllWISE", LS, "AllWISE"], "has_gaia": [False, True, False, False, False, False, False],
        "has_m_out": [True, False, True, False, False, False, False], "wise_rule": [True, True, False, False, False, False, False],
        "ls_type": ["PSF", "none (no LS row)", "none (no LS row)", "REX", "PSF", "PSF", "PSF"], "ls_r_stratum": ["r>=23", "missing", "missing", "r<20", "r<20", "r<20", "r<20"],
        "primary_class": ["QSO", "STAR", "STAR", "GALAXY", "STAR", "STAR", "STAR"], "catalog_confidence_allwise": [0.5, nan, nan, nan, nan, nan, nan],
        "is_centre": [True, False, False, False, False, False, False], "n3_cf_changed": False,
    }), n3], axis=1)
    c1["in_ga"] = c1.anchor.isin(L.ANCHOR_CATALOGS)
    n3b = L.n3_frame(objs_table().iloc[:2].reset_index(drop=True))
    c2 = pd.concat([pd.DataFrame({
        "object_id": ["B1", "B2"], "cone": "c2", "b_stratum": "|b|>=40", "anchor": ["AllWISE", LS], "has_gaia": [True, False], "has_m_out": [True, False], "wise_rule": [True, False],
        "ls_type": ["REX", "PSF"], "ls_r_stratum": ["21<=r<22", "r<20"], "primary_class": ["GALAXY", "STAR"], "catalog_confidence_allwise": [0.2, nan], "is_centre": [False, False], "n3_cf_changed": [False, True],
    }), n3b], axis=1)
    c2["in_ga"] = c2.anchor.isin(L.ANCHOR_CATALOGS)
    c3 = c1.iloc[4:].reset_index(drop=True).assign(cone="c3")
    c1 = c1.iloc[:4].reset_index(drop=True)
    cone = lambda name, b_strat, n_obj, n_ga, n_gaia, n_m, n_out, n_obj_out, nontop: dict(cone=name, ra=10.0, dec=20.0, l=100.0, b=5.0, b_stratum=b_strat, n_objects=n_obj, n_ga=n_ga, n_ga_with_gaia=n_gaia, n_m=n_m, n_m_out=n_out, n_objects_with_m_out=n_obj_out, n_m_rows_in_non_top_objects=nontop)  # noqa: E731
    mrow = lambda cone_name, oid, det, cat, anchor, gaia, nsep, out: dict(cone=cone_name, object_id=oid, detection_id=det, catalog=cat, anchor=anchor, has_gaia=gaia, normalized_separation=nsep, match_separation_arcsec=nsep * 0.4, threshold=1.75, out=out)  # noqa: E731
    m1 = pd.DataFrame([mrow("c1", "A1", "l1", LS, "AllWISE", False, 1.0, False), mrow("c1", "A1", "s1", SDSS, "AllWISE", False, 2.0, True), mrow("c1", "A3", "p3", PS1, "2MASS PSC", False, 2.6, True)])
    m2 = pd.DataFrame([mrow("c2", "B1", "p9", PS1, "AllWISE", True, 3.0, True)])
    zero = {"twomass": {b: 0 for b in L.BANDS}, "allwise": {b: 0 for b in L.BANDS}}
    cf_skipped = dict(skipped=True, n_blanked=zero)
    cf_ran = dict(skipped=False, n_blanked={"twomass": {"J": 1, "H": 0, "K": 2}, "allwise": {"J": 0, "H": 0, "K": 0}}, align=dict(n_base=2, n_cf=2, n_aligned=2, n_id_moved=0, n_only_base=0, n_only_cf=0),
                  by_group={g: (1 if g == "subclass" else 0) for g in L.OUTPUT_GROUPS}, columns=pd.DataFrame([dict(column="subclass_tags", n_changed=1, group="subclass")]),
                  tags=pd.DataFrame([dict(direction="removed", label="RED_CLUMP", n_objects=1)]), trans={c: pd.DataFrame(columns=["column", "old", "new", "n_objects"]) for c in ("primary_class", "subclass_code", "phenomenon_class", "physical_class", "physical_status")})  # fmt: skip
    cap = lambda: dict(cap=1, sent=0, stopped=False)  # noqa: E731
    return [dict(cone=cone("c1", "|b|<20", 4, 3, 1, 3, 2, 2, 0), objects=c1, m=m1, n3cf=cf_skipped, caps=[cap()]),
            dict(cone=cone("c2", "|b|>=40", 2, 1, 1, 1, 1, 1, 0), objects=c2, m=m2, n3cf=cf_ran, caps=[cap(), cap()]),
            dict(cone=cone("c3", "|b|<20", 3, 2, 0, 0, 0, 0, 0), objects=c3, m=m1.iloc[:0], n3cf=cf_skipped, caps=[cap()])]  # fmt: skip


def test_aggregate_writes_the_counts_a_hand_count_gives(tmp_path, monkeypatch):
    monkeypatch.setattr(M, "require_isolated_network", lambda: ["lo"])
    s = M.aggregate(fake_results(), tmp_path, {"selection_line": "set X: hand-made"})
    assert (tmp_path / "selection_header.txt").read_text().strip() == "set X: hand-made"
    assert pd.read_csv(tmp_path / "cones.csv").cone.tolist() == ["c1", "c2", "c3"]
    n1 = s["n1"]
    assert n1["n_objects"] == 9 and n1["n_ga"] == 6 and n1["n_m"] == 4 and n1["n_m_out"] == 3 and n1["n_objects_with_m_out"] == 3 and n1["n_with_m_out_and_wise_agn_001"] == 2
    assert n1["share_ga"] == pytest.approx(6 / 9) and n1["share_m_out"] == pytest.approx(3 / 4) and n1["share_objects_with_m_out"] == pytest.approx(3 / 9)
    assert n1["report5_centre_objects"] == dict(n=1, n_in_m_out_object=1, n_in_ga=1)
    r1 = pd.read_csv(tmp_path / "n1_report1_ga_share_by_b.csv").set_index("b_stratum")
    assert r1.loc["|b|<20", ["n_objects", "n_ga"]].tolist() == [7, 5] and r1.loc["|b|>=40", ["n_objects", "n_ga"]].tolist() == [2, 1] and r1.loc["all", ["n_objects", "n_ga"]].tolist() == [9, 6]
    r2 = pd.read_csv(tmp_path / "n1_report2_m_and_m_out.csv").set_index("group")
    assert r2.loc["all", ["n_m", "n_m_out"]].tolist() == [4, 3] and r2.loc["anchor=AllWISE", ["n_m", "n_m_out"]].tolist() == [3, 2] and r2.loc["anchor=2MASS PSC", ["n_m", "n_m_out"]].tolist() == [1, 1]
    assert r2.loc["with Gaia row, anchor=AllWISE", "n_m"] == 1 and r2.loc["without Gaia row, anchor=AllWISE", "n_m"] == 2
    # the report-3 tables have the same columns whatever strata the sample has
    r_cols = ["r<20", "20<=r<21", "21<=r<22", "22<=r<23", "r>=23", "missing"]
    t = pd.read_csv(tmp_path / "n1_report3_m_out_objects_ls_type_by_r.csv", index_col=0)
    assert t.columns.tolist() == r_cols and t.loc["PSF", "r>=23"] == 1 and t.loc["none (no LS row)", "missing"] == 1 and t.loc["REX", "21<=r<22"] == 1 and int(t.to_numpy().sum()) == 3
    tb = pd.read_csv(tmp_path / "n1_report3_m_out_objects_b_by_r.csv", index_col=0)
    assert tb.columns.tolist() == r_cols and tb.loc["|b|<20", "r>=23"] == 1 and tb.loc["|b|<20", "missing"] == 1 and tb.loc["|b|>=40", "21<=r<22"] == 1
    r4 = pd.read_csv(tmp_path / "n1_report4_m_out_objects_labels.csv").set_index("primary_class")
    assert r4.loc["QSO"].tolist() == [1, 1, 1] and r4.loc["STAR"].tolist() == [1, 0, 0] and r4.loc["GALAXY"].tolist() == [1, 1, 1]  # n_objects, n_wise_agn_001, n_cc_allwise_present
    assert s["n3_faint_rows"] == {"n_psc_rows": 7, "n_psc_j_gt_16": 4, "n_psc_j_gt_16_any_u": 4}
    assert s["n3"]["n_objects"] == 9 and s["n3"]["n_with_any_2mass_value"] == 9 and s["n3"]["n_T_any"] == 6 and s["n3"]["n_T_psc"] == 4 and s["n3"]["n_T_allwise_path"] == 2
    assert s["n3"]["report4_centre_objects"] == dict(n=1, n_in_T=0)
    cf = s["n3_counterfactual"]
    assert cf["n_cones"] == 3 and cf["n_cones_run"] == 1 and cf["n_cones_skipped_nothing_to_blank"] == 2 and cf["n_blanked_cells"]["twomass:K"] == 2 and cf["n_blanked_cells"]["twomass:J"] == 1
    assert cf["n_objects_changed_by_group"]["subclass"] == 1 and cf["align"]["n_aligned"] == 2
    p = s["offline_proof"]
    assert p["n_cap_records"] == 4 and p["n_pipeline_runs_expected"] == 4 and p["sent_total"] == 0 and p["cap_values"] == [1] and p["any_stopped"] is False  # c1: 1, c2: 2 (baseline + counterfactual), c3: 1
    assert json.loads((tmp_path / "offline_proof.json").read_text())["n_cap_records"] == 4


# ---- the N1 counterfactual pass ---------------------------------------------------------------------------------------------------------------------------------------------------------------
def n1cf_inputs():
    """Baseline: O1 (QSO; anchor row a1; M_out rows s1, p1) and O2 (STAR; anchor a2; M_out row s2).  Counterfactual: s1 left O1 and is an object of its own (GALAXY); p1 stays; a1's object is now a STAR;
    O2 is unchanged; a detection id (s9) of the baseline pairs is not in the counterfactual table at all."""
    bm = dict(m_out_ids=["O1", "O2", "O3"], anchor_det={"O1": "a1", "O2": "a2", "O3": "a3"}, obj_class={"O1": "QSO", "O2": "STAR", "O3": "STAR"})
    m = pd.DataFrame([dict(object_id="O1", detection_id="s1", out=True), dict(object_id="O1", detection_id="p1", out=True), dict(object_id="O1", detection_id="l1", out=False),
                      dict(object_id="O2", detection_id="s2", out=True), dict(object_id="O3", detection_id="s9", out=True)])  # fmt: skip
    assoc = pd.DataFrame(dict(detection_id=["a1", "p1", "l1", "s1", "a2", "s2", "a3"], object_id=["P1", "P1", "P1", "P2", "P3", "P3", "P4"]))
    fin = pd.DataFrame(dict(object_id=["P1", "P2", "P3", "P4"], primary_class=["STAR", "GALAXY", "STAR", "STAR"]))
    return assoc, fin, bm, m


def test_the_n1_counterfactual_compares_by_detection_id():
    assoc, fin, bm, m = n1cf_inputs()
    r = M.n1cf_compare("c", assoc, fin, bm, m).set_index("object_id")
    assert r.loc["O1", ["n_m_out", "base_class", "cf_anchor_class", "anchor_label_changed", "n_detached", "n_missing_in_cf", "detached_classes"]].tolist() == [2, "QSO", "STAR", True, 1, 0, "GALAXY"]
    assert r.loc["O2", ["n_m_out", "anchor_label_changed", "n_detached", "n_missing_in_cf", "detached_classes"]].tolist() == [1, False, 0, 0, ""]  # s2 stayed with a2: not detached, and its class is not listed
    assert r.loc["O3", ["n_m_out", "n_detached", "n_missing_in_cf", "detached_classes"]].tolist() == [1, 0, 1, ""]  # a row that is not in the counterfactual table is reported apart, not as detached
    assert r.anchor_found.tolist() == [True, True, True]
    bm2 = dict(bm, m_out_ids=["O1", "O4"], anchor_det={"O1": "a1"}, obj_class={"O1": "QSO", "O4": "STAR"})  # O4: no anchor detection stored
    m2 = pd.concat([m, pd.DataFrame([dict(object_id="O4", detection_id="s2", out=True)])], ignore_index=True)
    r2 = M.n1cf_compare("c", assoc, fin, bm2, m2).set_index("object_id")
    assert not r2.loc["O4", "anchor_found"] and r2.loc["O4", "cf_anchor_class"] == "" and r2.loc["O1", "anchor_found"]  # not given the class of some other object


def fake_n1cf_results(n_runs=2):
    assoc, fin, bm, m = n1cf_inputs()
    rows = M.n1cf_compare("c", assoc, fin, bm, m)
    cap = dict(cap=1, sent=0, stopped=False)
    return [dict(cone=f"c{i}", rows=rows.assign(cone=f"c{i}"), n_objects_base=5, n_objects_cf=6, caps=[cap]) for i in range(n_runs)]


def test_write_n1cf_counts_the_objects_the_rows_and_the_proof(tmp_path):
    s = M.write_n1cf(fake_n1cf_results(2), tmp_path, {"original_sha256": "x", "patched_sha256": "y"})
    assert s["n_cones_run"] == 2 and s["n_objects_with_m_out"] == 6 and s["n_anchor_label_changed"] == 2 and s["n_detached_rows"] == 2 and s["n_missing_in_cf"] == 2 and s["n_objects_base"] == 10 and s["n_objects_cf"] == 12
    assert s["offline"] == dict(n_cap_records=2, n_pipeline_runs_expected=2, sent_total=0, cap_values=[1], any_stopped=False)
    d = pd.read_csv(tmp_path / "n1_counterfactual_detached_classes.csv").set_index("class_of_detached_optical_object")
    assert d.loc["GALAXY", "n"] == 2 and len(d) == 1  # only the detached rows' classes
    t = pd.read_csv(tmp_path / "n1_counterfactual_anchor_label_transitions.csv", index_col=0)
    assert t.loc["QSO", "STAR"] == 2 and t.loc["STAR", "STAR"] == 4
    assert json.loads((tmp_path / "n1_counterfactual_summary.json").read_text())["n_cones_run"] == 2
    assert s["n_anchor_not_found"] == 0


def test_the_proofs_add_up_the_requests_that_were_sent(tmp_path, monkeypatch):
    monkeypatch.setattr(M, "require_isolated_network", lambda: ["lo"])
    res = fake_results()
    res[0]["caps"] = [dict(cap=1, sent=3, stopped=True)]  # not reachable through run_pipeline (it stops the run); the aggregation still reports it as it is
    p = M.aggregate(res, tmp_path / "a", {})["offline_proof"]
    assert p["sent_total"] == 3 and p["any_stopped"] is True
    r = fake_n1cf_results(2)
    r[1]["caps"] = [dict(cap=1, sent=2, stopped=False)]
    assert M.write_n1cf(r, tmp_path / "b", {})["offline"]["sent_total"] == 2


def test_write_n1cf_with_no_cone_writes_an_empty_summary(tmp_path):
    s = M.write_n1cf([], tmp_path, {"original_sha256": "x", "patched_sha256": "y"})
    assert s["n_cones_run"] == 0 and s["n_objects_with_m_out"] == 0 and s["n_detached_rows"] == 0 and s["offline"]["n_cap_records"] == 0


# ---- the control cones of the N1 counterfactual, and the cell comparison -------------------------------------------------------------------------------------------------------------------------
def test_cell_diff_compares_every_cell_as_text(tmp_path):
    a, b, c, d = (tmp_path / n for n in ("a.csv", "b.csv", "c.csv", "d.csv"))
    a.write_text("x,y\n1,\n2.0,z\n")
    b.write_text("x,y\n1,\n2.0,z\n")
    c.write_text("x,y\n1,\n2,z\n")  # 2.0 against 2: the same number, not the same cell
    d.write_text("x,y\n1,\n")
    same = M.cell_diff(a, b)
    assert same["identical"] and same["bytes_identical"] and same["n_cells_different"] == 0 and same["columns_with_difference"] == []
    diff = M.cell_diff(a, c)
    assert not diff["identical"] and not diff["bytes_identical"] and diff["n_cells_different"] == 1 and diff["columns_with_difference"] == ["x"]
    short = M.cell_diff(a, d)
    assert not short["identical"] and short["n_cells_different"] is None


def test_the_controls_are_the_first_cones_by_name_without_m_out():
    maps = {"c3": (dict(m_out_ids=[]), None), "c1": (dict(m_out_ids=["O"]), None), "c2": (dict(m_out_ids=[]), None), "c0": (dict(m_out_ids=[]), None)}
    assert M.select_controls(maps, 2) == ["c0", "c2"] and M.select_controls(maps, 0) == [] and M.select_controls(maps, 9) == ["c0", "c2", "c3"]


def stub_pipeline(monkeypatch, differ_in_patched: bool):
    """``run_pipeline`` replaced by a function that writes the two tables (the patched copy's table differs in one cell if asked) and one cap line."""
    def run(v2_root, raw_dir, ra, dec, radius, work, cap_file):
        work.mkdir(parents=True, exist_ok=True)
        patched = "v2_cf" in str(v2_root)
        (work / "classified_objects.csv").write_text("object_id,primary_class\nO1," + ("GALAXY" if patched and differ_in_patched else "STAR") + "\n")
        (work / "source_association.csv").write_text("detection_id,object_id\nd1,O1\n")
        with open(cap_file, "a") as f:
            f.write(json.dumps(dict(cap=1, sent=0, stopped=False)) + "\n")
        return 0.5

    monkeypatch.setattr(M, "run_pipeline", run)
    monkeypatch.setattr(M, "find_raw_dir", lambda p: p)


def test_a_control_cone_is_identical_when_the_patched_copy_changes_nothing(tmp_path, monkeypatch):
    stub_pipeline(monkeypatch, differ_in_patched=False)
    job = dict(name="c0", ra=1.0, dec=2.0, radius=4.0, raw=str(tmp_path), scratch=str(tmp_path / "s"), v2=str(tmp_path / "v2"), v2_cf=str(tmp_path / "v2_cf"))
    r = M.measure_n1cf_control(job)
    assert r["identical"] and len(r["caps"]) == 2 and r["tables"]["classified_objects.csv"]["n_cells_different"] == 0
    stub_pipeline(monkeypatch, differ_in_patched=True)
    r2 = M.measure_n1cf_control(job)
    assert not r2["identical"] and r2["tables"]["classified_objects.csv"]["n_cells_different"] == 1 and r2["tables"]["source_association.csv"]["identical"]


def test_write_n1cf_reports_the_controls_and_their_runs(tmp_path):
    cap = dict(cap=1, sent=0, stopped=False)
    ok = dict(cone="k0", identical=True, caps=[cap, cap], tables={t: dict(n_cells_different=0, identical=True) for t in M.TABLES})
    bad = dict(cone="k1", identical=False, caps=[cap, cap], tables={"classified_objects.csv": dict(n_cells_different=4, identical=False), "source_association.csv": dict(n_cells_different=None, identical=False)})
    s = M.write_n1cf(fake_n1cf_results(2), tmp_path / "a", {}, [ok])
    assert s["controls"]["n"] == 1 and s["controls"]["all_identical"] is True and s["controls"]["n_cells_different"] == 0
    assert s["offline"]["n_cap_records"] == 4 and s["offline"]["n_pipeline_runs_expected"] == 4  # two counterfactual runs + two runs of the one control
    s2 = M.write_n1cf(fake_n1cf_results(2), tmp_path / "b", {}, [ok, bad])
    assert s2["controls"]["all_identical"] is False and s2["controls"]["n_cells_different"] == 4 and s2["controls"]["cones"] == ["k0", "k1"] and s2["offline"]["n_pipeline_runs_expected"] == 6


def test_the_n1_counterfactual_removes_its_work_folder_when_it_has_read_it(tmp_path, monkeypatch):
    """A cone's pipeline work folder is tens of MB: the pass over ~100 cones filled the disk when the folders stayed."""
    assoc, fin, bm, m = n1cf_inputs()

    def run(v2_root, raw_dir, ra, dec, radius, work, cap_file):
        work.mkdir(parents=True, exist_ok=True)
        assoc.to_csv(work / "source_association.csv", index=False)
        fin.to_csv(work / "classified_objects.csv", index=False)
        with open(cap_file, "a") as f:
            f.write(json.dumps(dict(cap=1, sent=0, stopped=False)) + "\n")
        return 0.1

    monkeypatch.setattr(M, "run_pipeline", run)
    monkeypatch.setattr(M, "find_raw_dir", lambda p: p)
    job = dict(name="c0", ra=1.0, dec=2.0, radius=4.0, raw=str(tmp_path), scratch=str(tmp_path / "s"), v2_cf=str(tmp_path / "v2_cf"), base_map=dict(bm, top_ids=["O1", "O2", "O3"], n_objects_all=4), m=m)
    r = M.measure_n1cf(job)
    assert len(r["rows"]) == 3 and r["n_objects_cf"] == 4 and len(r["caps"]) == 1  # what was read before the folder went
    assert not (tmp_path / "s" / "c0_n1cf").exists()


# ---- sets A / B: the letters of the stored final tables ------------------------------------------------------------------------------------------------------------------------------------------
def test_ab_n3_counts_the_letters_by_band_reads_only_the_table_and_records_what_it_read(tmp_path):
    """Field f1: PSC flags UUA, AEX, AAA, FFE and AAU, one non-PSC value ('AB', two letters) and an empty cell; f2 has no Qflg column (skipped, but opened); f3 has no table (not read);
    a ``truth`` folder inside f1 holds a file that is not a table (any read of it would fail)."""
    import argparse
    import hashlib

    root = tmp_path / "fields"
    (root / "f1" / "truth").mkdir(parents=True)
    (root / "f1" / "truth" / "objects.csv.gz").write_bytes(b"not a table")
    (root / "f3").mkdir()
    pd.DataFrame({"2mass_psc__Qflg": ["UUA", "AEX", "AAA", "FFE", "AAU", "AB", None], "other": range(7)}).to_csv(root / "f1" / "objects.csv.gz", index=False)
    (root / "f2").mkdir()
    pd.DataFrame({"other": [1, 2]}).to_csv(root / "f2" / "objects.csv.gz", index=False)
    out = tmp_path / "out"
    assert M.cmd_ab_n3(argparse.Namespace(fields_root=str(root), table="objects.csv.gz", out=str(out))) == 0
    by = pd.read_csv(out / "n3_report1_ab_by_field.csv").set_index("field")
    assert list(by.index) == ["f1"]  # f2 has no flag column
    r = by.loc["f1"]
    assert (r.n_objects, r.n_psc_rows) == (7, 5)
    assert [int(r[f"n_{b}_U"]) for b in "JHK"] == [1, 1, 1]
    assert [int(r[f"n_{b}_X"]) for b in "JHK"] == [0, 0, 1]
    assert [int(r[f"n_{b}_F"]) for b in "JHK"] == [1, 1, 0]
    assert [int(r[f"n_{b}_E"]) for b in "JHK"] == [0, 1, 1]
    assert r.n_any_u == 2  # UUA and AAU (the second has its upper limit in K only)
    tot = pd.read_csv(out / "n3_report1_ab_total.csv", index_col=0)["total"]
    assert tot["n_psc_rows"] == 5 and tot["n_J_U"] == 1
    info = json.loads((out / "run_info.json").read_text())
    got = {i["path"]: i["sha256"] for i in info["inputs"]}
    want = {str(root / f / "objects.csv.gz"): hashlib.sha256((root / f / "objects.csv.gz").read_bytes()).hexdigest() for f in ("f1", "f2")}
    assert got == want  # the files that were opened, with their SHA-256 (not the unread f3, not the truth file)


def test_a_cone_list_is_read_by_the_four_columns_the_tool_needs_only(tmp_path):
    """The lowlat_cal list has columns that say what each cone is centred on (kind, z, imag, stratum): they are not read, not even into memory."""
    f = tmp_path / "list.csv"
    pd.DataFrame({"name": ["a", "b"], "stratum": ["b0-5", "b5-10"], "kind": ["qso", "star"], "ra": [1.0, 2.0], "dec": [3.0, 4.0], "z": [2.1, 0.0], "imag": [18.0, 17.0]}).to_csv(f, index=False)
    t = M.load_regions(f, 3.0)
    assert sorted(t.columns) == ["dec", "name", "r", "ra"] and list(t.r) == [3.0, 3.0]
    pd.DataFrame({"name": ["a"], "ra": [1.0], "dec": [3.0], "r": [4.0], "kind": ["qso"]}).to_csv(f, index=False)
    assert M.load_regions(f, 3.0).r.tolist() == [4.0]  # a list that has its own radius keeps it
