"""``benchmark/lowlat_qso/c10_forced_wise/c10_counts_before_values.py`` (PREREG_C10_LOCK_2026-12-10.md, section 2): the counts that are fixed before any arm value --
``n_P`` and its rule, the nearest-row versus first-row check, the H3 column check and the position counts -- against answers worked out with plain loops and an independent
(textbook) sky-coordinate conversion.  The tool has no argument for a label table or an arm output; a test pins that too."""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

V2 = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(V2 / "benchmark" / "lowlat_qso" / "c10_forced_wise"))
sys.path.insert(0, str(V2 / "benchmark" / "lowlat_qso"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import c10_counts_before_values as C  # noqa: E402
from test_our_side_experiments import _benchmark  # noqa: E402

N = 70
TYPES = ["PSF", "REX", "SER", "DEV", " exp ", "psf", "XYZ"]  # object i gets TYPES[i % 7]; the label rule strips and upper-cases, an unknown value is "other"
EXPECT_LABEL = {"PSF": "PSF", "REX": "REX", "SER": "SER", "DEV": "DEV", " exp ": "EXP", "psf": "PSF", "XYZ": "other"}


# ---- an independent sky-coordinate conversion (textbook J2000 formulas; the pipeline uses its own rotation matrix) -----------------------------------------------------------------------
NGP_RA, NGP_DEC, L_NCP = math.radians(192.85948), math.radians(27.12825), math.radians(122.93192)


def gal_to_icrs(l_deg, b_deg):
    l, b = math.radians(l_deg), math.radians(b_deg)
    dec = math.asin(math.sin(b) * math.sin(NGP_DEC) + math.cos(b) * math.cos(NGP_DEC) * math.cos(L_NCP - l))
    ra = NGP_RA + math.atan2(math.cos(b) * math.sin(L_NCP - l), math.sin(b) * math.cos(NGP_DEC) - math.cos(b) * math.sin(NGP_DEC) * math.cos(L_NCP - l))
    return math.degrees(ra) % 360.0, math.degrees(dec)


def icrs_to_gal(ra_deg, dec_deg):
    a, d = math.radians(ra_deg), math.radians(dec_deg)
    b = math.asin(math.sin(d) * math.sin(NGP_DEC) + math.cos(d) * math.cos(NGP_DEC) * math.cos(a - NGP_RA))
    l = L_NCP - math.atan2(math.cos(d) * math.sin(a - NGP_RA), math.sin(d) * math.cos(NGP_DEC) - math.cos(d) * math.sin(NGP_DEC) * math.cos(a - NGP_RA))
    return math.degrees(l) % 360.0, math.degrees(b)


def test_the_independent_conversion_round_trips_and_puts_the_centre_where_it_belongs():
    ra, dec = gal_to_icrs(0.0, 0.0)
    assert (ra, dec) == pytest.approx((266.405, -28.936), abs=0.01)
    for l, b in ((0, 25), (90, 8), (210, -40), (359.5, 0.1)):
        l2, b2 = icrs_to_gal(*gal_to_icrs(l, b))
        assert (l2 % 360, b2) == pytest.approx((l % 360, b), abs=1e-6)


# ---- the synthetic benchmark: positions at the edges of the R90 mask, LS types, one object with two LS rows ----------------------------------------------------------------------------------
POSITIONS = {  # object index -> (l, b) of the position; the truth latitude column stays 50 (the scope is truth-based, the position counts are position-based)
    4: (0.0, 0.0),       # the Galactic Centre: removed, within 30 deg, |b| <= 10
    12: (0.0, 25.0),     # 25 deg from the centre, b = 25: removed (within 30 deg), not |b| <= 10
    16: (0.0, 35.0),     # 35 deg from the centre: kept
    18: (90.0, 8.0),     # |b| <= 10: removed, far from the centre
    20: (90.0, 19.9),    # below the lowlat limit (20) but inside R90: kept, counted as below the limit
    24: (90.0, 10.5),    # just above 10: kept
}
NO_POSITION = 22


def _files(tmp_path, drop_maskbits=False):
    sky = _benchmark(tmp_path)
    ids = [f"SKY{i:06d}" for i in range(N)]
    t = pd.read_csv(sky / "truth.csv")
    ra, dec = np.full(len(t), 150.0), np.full(len(t), 10.0)
    for i, (l, b) in POSITIONS.items():
        ra[i], dec[i] = gal_to_icrs(l, b)
    ra[NO_POSITION], dec[NO_POSITION] = np.nan, np.nan
    t["ra"], t["dec"] = ra, dec
    t.to_csv(sky / "truth.csv", index=False)
    ls = pd.DataFrame({"benchmark_id": ids, "flux_r": 10.0, "nobs_r": 2, "type": [TYPES[i % 7] for i in range(N)], "_sep_arcsec": 0.1,
                       "flux_w1": [np.nan if i == 3 else 5.0 for i in range(N)], "flux_ivar_w1": 4.0, "flux_w2": 3.0, "flux_ivar_w2": 1.0, "maskbits": 0})
    ls.loc[2, "_sep_arcsec"] = 0.9  # object 2: its first row (SER) is farther than the second row (PSF): the nearest row says PSF, the pipeline's first row says SER
    ls = ls[ls["benchmark_id"] != ids[13]]  # object 13 has no LS row
    extra = ls[ls["benchmark_id"] == ids[2]].assign(type="PSF", _sep_arcsec=0.3)
    ls = pd.concat([ls, extra], ignore_index=True)
    if drop_maskbits:
        ls = ls.drop(columns=["maskbits"])
    ls.to_csv(sky / "catalog_features" / "desi_legacy_trd.csv.gz", index=False)
    return sky


def _run(tmp_path, **kw):
    sky = _files(tmp_path, **kw)
    out = tmp_path / "out"
    assert C.main(["--truth", str(sky / "truth.csv"), "--manifest", str(sky / "manifest.csv"), "--catalog-root", str(sky / "catalog_features"), "--out", str(out)]) == 0
    return out


def _scope_flags(i):
    cls = "QSO" if i % 3 else "STAR"
    g_none = i % 2 == 0 or i == 1
    low = i % 7 == 0 or i in (8, 10)  # truth |b| < 20 (object 11 has no latitude: it counts as high, like score_m2)
    return cls, {"highb": not low, "g_none_highb": g_none and not low}


def _nearest_label(i):
    if i == 13:
        return "none"
    if i == 2:
        return "PSF"  # the second, nearer row
    return EXPECT_LABEL[TYPES[i % 7]]


def _first_label(i):
    if i == 13:
        return "none"
    return EXPECT_LABEL[TYPES[i % 7]]  # the file's first row (object 2: SER)


def _row(t, **kw):
    q = t
    for k, v in kw.items():
        q = q[q[k] == v]
    assert len(q) == 1, kw
    return q.iloc[0]


def test_the_type_table_equals_the_plain_loop_count_with_the_nearest_row_and_every_type_is_a_row(tmp_path):
    out = _run(tmp_path)
    t = pd.read_csv(out / "ls_type_counts.csv", keep_default_na=False)
    assert len(t) == 2 * 3 * len(C.TYPE_ORDER)  # scopes x classes x types: an empty one is a row of 0
    exp = {}
    for i in range(N):
        cls, flags = _scope_flags(i)
        for scope, inside in flags.items():
            if inside:
                exp[(scope, cls, _nearest_label(i))] = exp.get((scope, cls, _nearest_label(i)), 0) + 1
    for scope in C.SCOPES:
        for cls in C.CLASSES:
            for ty in C.TYPE_ORDER:
                assert int(_row(t, scope=scope, truth_class=cls, ls_type=ty)["n"]) == exp.get((scope, cls, ty), 0), (scope, cls, ty)
    assert exp.get(("highb", "QSO", "other"), 0) > 0 and exp.get(("highb", "QSO", "none"), 0) >= 0  # the odd labels are exercised: "other" occurs, " exp " is EXP, "psf" is PSF


def test_the_pipeline_row_check_counts_objects_with_two_ls_rows_and_the_psf_count_under_each_reading(tmp_path):
    out = _run(tmp_path)
    t = pd.read_csv(out / "pipeline_row_check.csv")
    exp = {}
    for i in range(N):
        cls, flags = _scope_flags(i)
        for scope, inside in flags.items():
            if not inside:
                continue
            d = exp.setdefault((scope, cls), dict(n=0, n_more_than_one_ls_row=0, n_type_differs=0, n_psf_nearest=0, n_psf_pipeline=0, n_psf_both=0, n_psf_nearest_only=0, n_psf_pipeline_only=0))
            near, first = _nearest_label(i), _first_label(i)
            d["n"] += 1
            d["n_more_than_one_ls_row"] += i == 2
            d["n_type_differs"] += near != first
            d["n_psf_nearest"] += near == "PSF"
            d["n_psf_pipeline"] += first == "PSF"
            d["n_psf_both"] += near == "PSF" and first == "PSF"
            d["n_psf_nearest_only"] += near == "PSF" and first != "PSF"
            d["n_psf_pipeline_only"] += near != "PSF" and first == "PSF"
    for (scope, cls), d in exp.items():
        r = _row(t, scope=scope, truth_class=cls)
        assert {k: int(r[k]) for k in d} == d, (scope, cls)
    assert exp[("g_none_highb", "QSO")]["n_type_differs"] == 1 and exp[("g_none_highb", "QSO")]["n_psf_nearest_only"] == 1  # object 2 is a quasar of the main cell: the check can see it


def test_n_p_is_the_psf_quasars_of_the_main_cell_and_the_rule_switches_the_population_at_200():
    def frame(n_psf, n_other):
        n = n_psf + n_other
        return pd.DataFrame({"benchmark_id": [f"a{i}" for i in range(n)], "truth_class": "QSO", "g_none": True, "highb": True, "ls_type_nearest": ["PSF"] * n_psf + ["REX"] * n_other})

    m = C.main_population(frame(200, 398))
    assert (m["n_P"], m["population"], m["n_population"], m["n_qso_main_cell"]) == (200, "P", 200, 598)  # 200 is enough (the draft: "n_P < 200" switches)
    m = C.main_population(frame(199, 399))
    assert (m["n_P"], m["population"], m["n_population"], m["n_qso_main_cell"]) == (199, "all", 598, 598)
    f = pd.concat([frame(250, 0), pd.DataFrame({"benchmark_id": ["s1", "s2", "g1"], "truth_class": ["STAR", "STAR", "GALAXY"], "g_none": True, "highb": True, "ls_type_nearest": ["PSF", "REX", "PSF"]}),
                   pd.DataFrame({"benchmark_id": ["x"], "truth_class": "QSO", "g_none": False, "highb": True, "ls_type_nearest": "PSF"}),  # has a Gaia G: not in the main cell
                   pd.DataFrame({"benchmark_id": ["y"], "truth_class": "QSO", "g_none": True, "highb": False, "ls_type_nearest": "PSF"})], ignore_index=True)  # low |b|: not in the main cell
    m = C.main_population(f)
    assert (m["n_P"], m["n_qso_main_cell"], m["n_star_main_cell"], m["n_psf_star_main_cell"], m["n_galaxy_main_cell"], m["n_psf_galaxy_main_cell"]) == (250, 250, 2, 1, 1, 1)


def test_the_type_label_strips_upper_cases_and_separates_no_row_from_an_unknown_type():
    got = C.ls_type_label(pd.Series(["PSF", " psf ", "rex", "DUP", "", None, np.nan, "XYZ", "Ser"]))
    assert list(got) == ["PSF", "PSF", "REX", "DUP", "none", "none", "none", "other", "SER"]


def test_the_position_counts_equal_the_plain_loop_with_the_independent_conversion(tmp_path):
    out = _run(tmp_path)
    t = pd.read_csv(out / "position_counts.csv")
    exp = {}
    for i in range(N):
        cls, flags = _scope_flags(i)
        for scope, inside in flags.items():
            if not inside:
                continue
            d = exp.setdefault((scope, cls), dict(n=0, n_no_position=0, n_removed_by_r90_sky=0, n_within_30deg_of_galactic_centre=0, n_abs_b_le_10_by_position=0, n_abs_b_below_lowlat_limit_by_position=0))
            d["n"] += 1
            if i == NO_POSITION:
                d["n_no_position"] += 1  # an unknown position is allowed by the mask: not removed
                continue
            l, b = icrs_to_gal(*gal_to_icrs(*POSITIONS[i])) if i in POSITIONS else icrs_to_gal(150.0, 10.0)
            gc = math.degrees(math.acos(max(-1.0, min(1.0, math.cos(math.radians(b)) * math.cos(math.radians(l))))))
            d["n_removed_by_r90_sky"] += not (abs(b) > 10.0 and gc > 30.0)
            d["n_within_30deg_of_galactic_centre"] += gc <= 30.0
            d["n_abs_b_le_10_by_position"] += abs(b) <= 10.0
            d["n_abs_b_below_lowlat_limit_by_position"] += abs(b) < 20.0
    assert sum(d["n_removed_by_r90_sky"] for d in exp.values()) >= 3 and sum(d["n_no_position"] for d in exp.values()) >= 1  # the edge objects fall into the cells that are counted
    for (scope, cls), d in exp.items():
        r = _row(t, scope=scope, truth_class=cls)
        assert {k: int(r[k]) for k in d} == d, (scope, cls)
    # the objects of the construction, by hand: centre (4, QSO), 25 deg (12, STAR) and |b| 8 (18, STAR) are removed; b = 19.9 (20, QSO) and b = 10.5 (24, STAR) and 35 deg (16, QSO) are kept
    assert int(_row(t, scope="highb", truth_class="QSO")["n_removed_by_r90_sky"]) == 1 and int(_row(t, scope="highb", truth_class="STAR")["n_removed_by_r90_sky"]) == 2
    assert int(_row(t, scope="highb", truth_class="QSO")["n_abs_b_below_lowlat_limit_by_position"]) == 2  # objects 4 (b = 0) and 20 (b = 19.9)
    assert int(_row(t, scope="highb", truth_class="STAR")["n_no_position"]) == 0 and int(_row(t, scope="highb", truth_class="QSO")["n_no_position"]) == 1  # object 22 is a quasar


def test_the_h3_check_names_the_columns_the_fill_reads_and_counts_finite_values_of_the_whole_table(tmp_path):
    out = _run(tmp_path)
    info = json.loads((out / "c10_counts.json").read_text())
    h = info["h3_columns"]
    assert set(h) == {f"desi_legacy_surveys_dr10__{c}" for c in C.LS_FILL_COLUMNS}
    assert all(v["present"] and v["numeric"] and v["n_rows"] == N for v in h.values())
    assert h["desi_legacy_surveys_dr10__flux_w1"]["n_finite"] == N - 2  # object 13 has no LS row, object 3 has no W1 flux
    assert h["desi_legacy_surveys_dr10__flux_ivar_w1"]["n_finite"] == N - 1 and h["desi_legacy_surveys_dr10__maskbits"]["n_finite"] == N - 1
    wf_cols = __import__("importlib.util").util.spec_from_file_location("wf", V2 / "Preprocess" / "wise_fill.py")
    mod = __import__("importlib.util").util.module_from_spec(wf_cols)
    wf_cols.loader.exec_module(mod)
    assert all(k.startswith(mod.LS) for k in h)  # the names are those of the fill itself


def test_a_stored_table_without_a_column_is_reported_missing_not_an_error(tmp_path):
    out = _run(tmp_path, drop_maskbits=True)
    h = json.loads((out / "c10_counts.json").read_text())["h3_columns"]
    assert h["desi_legacy_surveys_dr10__maskbits"] == dict(present=False, numeric=False, n_rows=N, n_finite=0)
    assert h["desi_legacy_surveys_dr10__flux_w1"]["present"] is True


def test_the_summary_and_run_info_are_written_and_nothing_else_is(tmp_path):
    out = _run(tmp_path)
    assert sorted(p.name for p in out.iterdir()) == ["c10_counts.json", "ls_type_counts.csv", "pipeline_row_check.csv", "position_counts.csv", "run_info.json"]
    info = json.loads((out / "c10_counts.json").read_text())
    assert info["n_train"] == N and info["lowlat_limit_deg"] == 20.0 and "no label table" in info["opened"]
    assert info["main_population"]["population"] == "all"  # 70 objects: n_P is far below 200, the rule switches to all quasars of the cell
    ri = json.loads((out / "run_info.json").read_text())
    assert ri["status"] == "ok" and {Path(i["path"]).name for i in ri["inputs"]} == {"truth.csv", "manifest.csv", "catalog_features"}


def test_the_tool_has_no_argument_for_a_label_or_an_arm_output_and_refuses_list_material(tmp_path):
    sky = _files(tmp_path)
    base = ["--truth", str(sky / "truth.csv"), "--manifest", str(sky / "manifest.csv"), "--catalog-root", str(sky / "catalog_features")]
    for flag in ("--label", "--arm", "--our-label"):
        with pytest.raises(SystemExit):
            C.main([*base, flag, "x", "--out", str(tmp_path / "o")])
    with pytest.raises(ValueError, match="M2 list material"):
        C.main([*base, "--out", str(tmp_path / "membership_catnorth")])
    assert not (tmp_path / "o").exists()


# ---- the edges, with exact values (a position cannot be put on 30.000 deg exactly, the functions can be replaced by stand-ins) -------------------------------------------------------------
def _edge_frame(ids):
    return pd.DataFrame({"benchmark_id": ids, "truth_class": "QSO", "g_none": True, "highb": True, "ls_type_nearest": "PSF", "gal_b": 50.0, "dec": 10.0})


def test_the_edges_follow_the_pipeline_rule_exactly_30_deg_and_10_deg_are_removed_and_20_deg_is_not_below_the_limit():
    """``_r90_sky`` keeps an object only when |b| > 10 AND the distance from the centre is > 30 (strict); the lowlat switches act only for |b| < the limit (strict).  Stand-in functions return the edge values exactly."""
    ids = ["e0", "e1", "e2", "e3", "e4"]
    pos = pd.DataFrame({"benchmark_id": ids, "ra": [1.0, 2.0, 3.0, 4.0, 5.0], "dec": 0.0})
    gc = {1.0: 30.0, 2.0: 30.0001, 3.0: 29.9999, 4.0: 90.0, 5.0: 90.0}
    bb = {1.0: 50.0, 2.0: 50.0, 3.0: 50.0, 4.0: 10.0, 5.0: 20.0}
    def r90(ra, dec):
        return abs(bb[ra]) > 10.0 and gc[ra] > 30.0  # the pipeline's rule, with the stand-in geometry
    t = C.position_counts(_edge_frame(ids), pos, r90, lambda ra, dec: np.array([gc[x] for x in ra]), lambda ra, dec: np.array([bb[x] for x in ra]), 20.0)
    r = t[(t["scope"] == "g_none_highb") & (t["truth_class"] == "QSO")].iloc[0]
    assert (r["n"], r["n_no_position"]) == (5, 0)
    assert r["n_within_30deg_of_galactic_centre"] == 2  # 30.0 (<= 30) and 29.9999; not 30.0001
    assert r["n_abs_b_le_10_by_position"] == 1  # b = 10.0 exactly is "<= 10"
    assert r["n_abs_b_below_lowlat_limit_by_position"] == 1  # only b = 10 is below 20; b = 20.0 exactly is not (the switches act below the limit); b = 50 is not
    assert r["n_removed_by_r90_sky"] == 3  # e0 (30.0 deg: not > 30), e2 (29.9999) and e3 (|b| = 10.0: not > 10) are removed; e1 (30.0001) and e4 (|b| = 20) stay


def test_a_duplicated_truth_id_counts_the_first_row_once():
    frame = _edge_frame(["d0", "d1"])
    pos = pd.DataFrame({"benchmark_id": ["d0", "d1", "d0"], "ra": [1.0, 4.0, 3.0], "dec": 0.0})  # d0's first row is at the centre-ish stand-in position 1.0, its second one far away
    gc = {1.0: 10.0, 3.0: 90.0, 4.0: 90.0}
    t = C.position_counts(frame, pos, lambda ra, dec: gc[ra] > 30.0, lambda ra, dec: np.array([gc[x] for x in ra]), lambda ra, dec: np.full(len(ra), 50.0), 20.0)
    r = t[(t["scope"] == "g_none_highb") & (t["truth_class"] == "QSO")].iloc[0]
    assert (r["n"], r["n_removed_by_r90_sky"], r["n_within_30deg_of_galactic_centre"]) == (2, 1, 1)  # two objects, not three rows; d0 is read at its first row (10 deg from the centre)


def test_h3_reports_a_text_column_as_present_but_not_numeric():
    w = pd.DataFrame({"ns__flux_w1": ["1.5", "x", None, "4"], "ns__flux_w2": [1.0, np.nan, 2.0, np.inf], "ns__flux_ivar_w1": [1, 2, 3, 4]})
    h = C.h3_columns(w, "ns__")
    assert h["ns__flux_w1"] == dict(present=True, numeric=False, n_rows=4, n_finite=2)  # the text is read as numbers where it can be ("1.5", "4"), and flagged as not numeric
    assert h["ns__flux_w2"] == dict(present=True, numeric=True, n_rows=4, n_finite=2)  # NaN and inf are not finite
    assert h["ns__flux_ivar_w1"]["numeric"] is True and h["ns__maskbits"] == dict(present=False, numeric=False, n_rows=4, n_finite=0)
