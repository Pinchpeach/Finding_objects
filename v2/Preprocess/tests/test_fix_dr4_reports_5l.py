"""ADDENDUM 5l (``paramscheck``) of ``fix_dr4_reports.py`` on synthetic data.

The definition (committed in 7eae75c, before any value) is pinned to a computation: the match rule of a cell (no row that breaks it; at least 30 rows to be judged), the three kinds of rows that
break it, that the DR3 codes 3 / 31 / 95 are the only readings and 2079, 2015 and null are counted as themselves, that a missing column never gives a match, the scoring of the three predictions, and
that the cone tables are read under either release's name for the solution-type column (results unchanged where the column is absent).  No stored value is read here.
"""

from __future__ import annotations

import gzip
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd

V2 = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(V2 / "benchmark" / "gaia_dr4"))
import fix_dr4_reports as R  # noqa: E402

NAN = np.nan


def _tbl(rows, name="astrometric_params"):
    """rows = [(pmra, parallax, real_value, origin, count), ...]"""
    out = []
    for pm, plx, real, origin, n in rows:
        out += [{"pmra": pm, "parallax": plx, name: real, "astrometry_origin": origin}] * n
    return pd.DataFrame(out)


ORD, ENV, ACC, ORB = "all_source_astrometry", "gaia_source_environment", "nss_acceleration_astro", "nss_two_body_orbit"


# ---- the column under either release's name -------------------------------------------------------------------------------------------------------------------------------------------

def test_the_solution_type_column_is_read_under_the_dr3_or_the_dr4_name():
    assert R.PARAMS_COLUMNS == ("astrometric_params_solved", "astrometric_params")
    d3 = pd.DataFrame({"astrometric_params_solved": [3, 31]})
    d4 = pd.DataFrame({"astrometric_params": [95, 3]})
    both = pd.DataFrame({"astrometric_params_solved": [3, 3], "astrometric_params": [95, 95]})
    assert R.solved_params_column(d3).tolist() == [3, 31] and R.solved_params_column(d4).tolist() == [95, 3]
    assert R.solved_params_column(both).tolist() == [3, 3]  # the DR3 name wins: a table never carries both, the answer must not depend on column order
    assert R.solved_params_column(both[["astrometric_params", "astrometric_params_solved"]]).tolist() == [3, 3]
    assert R.solved_params_column(pd.DataFrame({"x": [1]})) is None


def test_the_composition_counts_the_solution_types_under_either_name_and_says_no_column_otherwise():
    base = {"astrometry_origin": [ORD] * 5, "phot_g_mean_mag": [12.0, 15.0, 17.0, 19.0, 21.5], "bp_rp": [0.5, 1.0, 0.0, NAN, 2.0]}
    c3 = R.composition(pd.DataFrame({**base, "astrometric_params_solved": [95, 95, 3, 31, 3]}))["astrometric_params_solved"]
    c4 = R.composition(pd.DataFrame({**base, "astrometric_params": [95, 95, 3, 31, 3]}))["astrometric_params_solved"]
    assert c3 == c4 and {k: v["k"] for k, v in c4.items()} == {"95": 2, "3": 2, "31": 1}  # the output key keeps the DR3 name: stored results read the same
    assert R.composition(pd.DataFrame(base))["astrometric_params_solved"] == "no column"


# ---- the match rule of one table ------------------------------------------------------------------------------------------------------------------------------------------------------

def test_a_cell_matches_when_no_row_breaks_the_rule_and_the_wrong_rows_are_counted_by_kind():
    ok = _tbl([(1.0, 0.5, 95, ORD, 20), (1.0, 0.5, 31, ORD, 5), (NAN, NAN, 3, ORD, 20)])
    r = R.params_cross(ok)
    assert (r["n_rows"], r["wrong_rows"], r["judged"], r["match"]) == (45, 0, True, True) and r["actual_values"] == ["3", "31", "95"]
    assert r["crosstab"] == {"5/6-param": {"3": 0, "31": 5, "95": 20}, "2-param": {"3": 20, "31": 0, "95": 0}, "mixed": {"3": 0, "31": 0, "95": 0}}
    # one row of each wrong kind: a 2-param proxy row that is not 3 (here 2015), a 5/6 proxy row that is 3, a mixed row, and a null real value on a 5/6 proxy row
    bad = pd.concat([ok, _tbl([(NAN, NAN, 2015, ORD, 3), (1.0, 0.5, 3, ORD, 1), (1.0, NAN, 95, ORD, 1), (1.0, 0.5, NAN, ORD, 1)])], ignore_index=True)  # 3 + 2 + 1 wrong rows: the counters differ
    r = R.params_cross(bad)
    assert (r["wrong_rows"], r["wrong_rows_proxy_2param"], r["wrong_rows_proxy_5_6param"], r["wrong_rows_proxy_mixed"], r["match"]) == (6, 3, 2, 1, False)
    assert r["actual_values"] == ["3", "31", "95", "2015", "null"]  # null last, numbers in numerical order; unknown codes are kept as themselves
    # 31 and 95 are both 5/6 readings, 3 is the only 2-param reading, and 31 on a 2-param proxy row is wrong
    assert R.params_cross(_tbl([(NAN, NAN, 31, ORD, 30)]))["match"] is False and R.params_cross(_tbl([(1.0, 1.0, 31, ORD, 30)]))["match"] is True
    assert R.params_cross(_tbl([(1.0, 1.0, 3, ORD, 30)]))["match"] is False


def test_a_cell_with_fewer_than_thirty_rows_is_counted_and_never_judged():
    assert R.PARAMS_MATCH_MIN_N == 30
    r29, r30 = R.params_cross(_tbl([(1.0, 1.0, 95, ORD, 29)])), R.params_cross(_tbl([(1.0, 1.0, 95, ORD, 30)]))
    assert (r29["judged"], r29["match"], r29["n_rows"]) == (False, None, 29) and (r30["judged"], r30["match"]) == (True, True)
    assert R.params_cross(_tbl([(1.0, 1.0, 2015, ORD, 12)]))["wrong_rows"] == 12  # still counted when not judged


def test_a_table_without_the_columns_gives_a_note_and_never_a_match():
    for df in (pd.DataFrame({"pmra": [1.0] * 40, "parallax": [1.0] * 40}), pd.DataFrame({"parallax": [1.0] * 40, "astrometric_params": [95] * 40}), pd.DataFrame({"pmra": [1.0] * 40, "astrometric_params": [95] * 40})):
        r = R.params_cross(df)
        assert "note" in r and "match" not in r and r["n_rows"] == 40


# ---- the command on a synthetic D1 table -----------------------------------------------------------------------------------------------------------------------------------------------

def _d1(tmp_path, rows, name="astrometric_params"):
    p = tmp_path / "matched_all_columns.csv.gz"
    with gzip.open(p, "wt") as f:
        _tbl(rows, name).to_csv(f, index=False)
    return p


GOOD = [(1.0, 0.5, 95, ORD, 40), (NAN, NAN, 3, ORD, 5), (1.0, 0.5, 31, ENV, 35), (NAN, NAN, 2015, ACC, 12), (1.0, 0.5, 2079, ORB, 13)]


def test_the_command_reads_the_cells_and_scores_the_three_predictions(tmp_path):
    out = R.cmd_paramscheck(SimpleNamespace(d1=_d1(tmp_path, GOOD)))
    assert out["n_rows"] == 105 and out["column_used"] == "astrometric_params"
    assert set(out["by_origin"]) == {ORD, ENV, ACC, ORB}
    assert out["by_origin"][ORD]["match"] is True and out["by_origin"][ENV]["match"] is True
    assert out["by_origin"][ACC]["judged"] is False and out["by_origin"][ORB]["judged"] is False and out["by_origin"][ACC]["wrong_rows_proxy_2param"] == 12
    assert out["overall"]["wrong_rows_proxy_2param"] == 12 and out["overall"]["match"] is False  # 12 acceleration rows + 13 orbit rows (5/6 proxy, real 2079)
    pr = out["predictions"]
    assert pr["P-5l-1_ordinary_origin_cell_matches"]["right"] is True and pr["P-5l-2_environment_origin_cell_matches"]["right"] is True
    p3 = pr["P-5l-3_nss_cells_not_judged_and_the_proxy_2param_rows_that_are_not_3_are_exactly_12_in_nss_acceleration"]
    assert p3["right"] is True and (p3["n_proxy_2param_real_not_3_overall"], p3["in_nss_acceleration"]) == (12, 12) and p3["nss_cells_judged"] == {ACC: False, ORB: False}
    json.dumps(R.F._strip(out), default=str)


def test_one_row_that_breaks_the_rule_flips_the_prediction_it_belongs_to(tmp_path):
    out = R.cmd_paramscheck(SimpleNamespace(d1=_d1(tmp_path, GOOD + [(NAN, NAN, 2015, ORD, 1)])))
    assert out["by_origin"][ORD]["match"] is False and out["predictions"]["P-5l-1_ordinary_origin_cell_matches"]["right"] is False
    assert out["predictions"]["P-5l-2_environment_origin_cell_matches"]["right"] is True
    p3 = out["predictions"]["P-5l-3_nss_cells_not_judged_and_the_proxy_2param_rows_that_are_not_3_are_exactly_12_in_nss_acceleration"]
    assert p3["n_proxy_2param_real_not_3_overall"] == 13 and p3["right"] is False
    # an NSS cell that grows to 30 rows is judged, which also makes P-5l-3's "not judged" false
    big = GOOD[:3] + [(NAN, NAN, 2015, ACC, 30)]
    assert R.cmd_paramscheck(SimpleNamespace(d1=_d1(tmp_path, big)))["predictions"]["P-5l-3_nss_cells_not_judged_and_the_proxy_2param_rows_that_are_not_3_are_exactly_12_in_nss_acceleration"]["right"] is False


def test_each_of_the_two_conditions_of_the_third_prediction_can_fail_on_its_own(tmp_path):
    key = "P-5l-3_nss_cells_not_judged_and_the_proxy_2param_rows_that_are_not_3_are_exactly_12_in_nss_acceleration"
    base = GOOD[:3]
    # exactly 12 wrong 2-param rows, all in the acceleration cell, but the cell has 30 rows so it IS judged: the "not judged" condition fails alone
    judged = R.cmd_paramscheck(SimpleNamespace(d1=_d1(tmp_path, base + [(1.0, 0.5, 31, ACC, 18), (NAN, NAN, 2015, ACC, 12)])))["predictions"][key]
    assert (judged["n_proxy_2param_real_not_3_overall"], judged["in_nss_acceleration"], judged["nss_cells_judged"][ACC], judged["right"]) == (12, 12, True, False)
    # exactly 12 wrong 2-param rows overall and both NSS cells unjudged, but the 12 are in the orbit cell (the acceleration cell has none): the "in the acceleration cell" condition fails alone
    elsewhere = R.cmd_paramscheck(SimpleNamespace(d1=_d1(tmp_path, base + [(1.0, 0.5, 2079, ACC, 12), (NAN, NAN, 2015, ORB, 12)])))["predictions"][key]
    assert (elsewhere["n_proxy_2param_real_not_3_overall"], elsewhere["in_nss_acceleration"], elsewhere["right"]) == (12, 0, False)
    assert elsewhere["nss_cells_judged"] == {ACC: False, ORB: False}


def test_without_the_real_column_nothing_is_scored_as_right(tmp_path):
    p = tmp_path / "d1.csv.gz"
    with gzip.open(p, "wt") as f:
        pd.DataFrame({"pmra": [1.0] * 40, "parallax": [1.0] * 40, "astrometry_origin": [ORD] * 40}).to_csv(f, index=False)
    out = R.cmd_paramscheck(SimpleNamespace(d1=p))
    assert out["column_used"] is None and "note" in out["overall"] and "note" in out["by_origin"][ORD]
    assert all(v.get("right") is None for v in out["predictions"].values())


def test_the_dr3_name_is_read_too_and_the_origin_cells_use_the_raw_values(tmp_path):
    out = R.cmd_paramscheck(SimpleNamespace(d1=_d1(tmp_path, [(1.0, 0.5, 95, "  " + ORD, 31), (NAN, NAN, 3, ORD, 5)], name="astrometric_params_solved")))
    assert out["column_used"] == "astrometric_params_solved" and set(out["by_origin"]) == {ORD}  # stripped; one cell, 36 rows
    assert out["by_origin"][ORD]["n_rows"] == 36 and out["by_origin"][ORD]["match"] is True


def test_the_command_is_registered_with_a_required_d1_and_a_note(capsys):
    assert "paramscheck" in R.COMMANDS and "paramscheck" in R.NOTES and R.COMMANDS["paramscheck"] is R.cmd_paramscheck
    old = sys.argv
    try:
        sys.argv = ["fix_dr4_reports.py", "paramscheck", "--out", "x"]
        try:
            R.main()
        except SystemExit as e:
            assert e.code == 2
        else:
            raise AssertionError("--d1 must be required")
    finally:
        sys.argv = old
    assert "--d1" in capsys.readouterr().err
