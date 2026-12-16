"""benchmark/e7b_g1_early.py: the E7b 0파 G1 pre-check (G1a', G1c, G1d of one region), label-free, with the lock's definitions (section A7).

Synthetic tables only (the tool needs no new data).  What is pinned:

* the lock's "equal" (printed strings; missing = "" / nan; max(1e-6 * max(|a|,|b|), 0.5 * 10**-d), d = the smaller printed decimal count, exact decimal arithmetic), at the exact boundaries;
* G1a' (mutual nearest within 1 arcsec, both shares >= 0.99), G1c (per object, the five source prefixes only), G1d (stratum rules, the R6 absent column), each at its boundary;
* the tool reads ONLY the allowed columns: no classification column is opened (``read_csv`` is spied on), and the result does not change when those columns change;
* a table compared with itself passes everything at 100 %;
* the command line writes the result files and ``run_info.json``.
"""

from __future__ import annotations

import gzip
import json
import subprocess
import sys
from decimal import Decimal
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

V2 = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(V2 / "benchmark"))
import e7b_g1_early as G  # noqa: E402

LS = "desi_legacy_surveys_dr10__"
SOURCE_DEFAULTS = {
    "gaia_dr3__parallax": "0.5123",
    "gaia_dr3__pmra": "1.25",
    "allwise__W1mag": "15.123",
    "2mass_psc__Kmag": "14.5",
    "pan_starrs1_dr2_meanobject__iMeanPSFMag": "19.1234",
    LS + "ls_id": "",
    LS + "type": "PSF",
    LS + "flux_z": "12.5",
    LS + "flux_ivar_r": "30.0",
}
STD_DEFAULTS = {"std_mag__ls_g": "20.5", "std_mag__ls_r": "20.1", "std_mag__ls_i": "19.9", "std_mag__ls_z": "19.8", "std_mag__ps1_g": "20.4"}
POISON = {"primary_class": "QSO", "classification_status": "x", "p_qso": "0.9", "prior_qso": "0.1", "lsgbm_qso": "0.2", "sdss_dr18_spectroscopy__class": "QSO", "ls_zw1_excess": "1.0"}


def obj(i: int, ra: float | None = None, dec: float = 20.0, parent: str = "", catalogs: str = "gaia_dr3|desi_legacy_surveys_dr10", **kw) -> dict:
    row = {"object_id": f"o{i}", "ra": repr(10.0 + 0.01 * i if ra is None else ra), "dec": repr(dec), "parent_object_id": parent, "catalogs": catalogs}
    row.update({**SOURCE_DEFAULTS, **STD_DEFAULTS})
    row[LS + "ls_id"] = str(1000 + i)
    row.update(kw)
    return row


def grid(n: int, **kw) -> list[dict]:
    """``n`` objects 36 arcsec apart (so every match is unambiguous)."""
    return [obj(i, **kw) for i in range(n)]


def frame(rows: list[dict], poison: bool = False) -> pd.DataFrame:
    df = pd.DataFrame(rows).astype(str)
    if poison:
        for k, v in POISON.items():
            df[k] = v
    return df


def write(rows, path: Path, poison: bool = False, drop: tuple[str, ...] = (), gz: bool = False) -> Path:
    df = frame(rows, poison).drop(columns=list(drop))
    df.to_csv(path, index=False, compression="gzip" if gz else None)
    return path


# ----------------------------------------------------------------------------------------------------------------------
# the lock's notion of "equal"
# ----------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize(
    "a,b,expected",
    [
        ("0.1234", "0.1234", True),
        ("12.3400", "12.34", True),  # trailing zeros
        ("0.1234", "0.12345", True),  # d = 4, tol = 5e-5, |diff| = 5e-5: the boundary is inside
        ("0.1234", "0.123451", False),  # one step over
        ("0.1234", "0.123456", False),
        ("0.9", "0.85", True),  # exact |diff| = 0.05 = 0.5 * 10**-1; the float difference is 0.05000000000000004
        ("1000000", "1000001", True),  # the relative term (1.000001) wins over 0.5
        ("1000000", "1000002", False),
        ("1.5e-05", "1.5e-5", True),
        ("1.5e-05", "1.6e-05", False),  # d = 6, tol = 5e-7, diff = 1e-6
        ("1.5e-05", "1.54e-05", True),  # d = 6 (1.5e-05), tol 5e-7, diff 4e-7
        ("nan", "", True),
        ("NaN", " ", True),
        ("", "0", False),
        ("nan", "0", False),
        ("abc", "abc ", True),
        ("abc", "abd", False),
        ("1", "x", False),
        ("x", "1", False),
        ("inf", "inf", True),
        ("inf", "+Infinity", True),
        ("-inf", "-Infinity", True),
        ("inf", "-inf", False),
        ("inf", "1e308", False),
        ("1e308", "inf", False),
        ("-0.0", "0.0", True),
        ("7", "7.0", True),
        ("7", "8", False),  # d = 0: tol = max(8e-6, 0.5) = 0.5 < 1
        # the relative term uses the LARGER magnitude: |diff| = 1.0000005 lies between 1e-6 * 1000000 and 1e-6 * 1000001.0000005
        ("1000000.0000000", "1000001.0000005", True),
        ("1000000.0000000", "1000001.0000011", False),
        # 41 printed decimals: one unit in the last place beyond the boundary (5e-5 + 1e-41) is still different; a 28-digit context would round it away
        ("0.1234", "0.12345" + "0" * 35 + "1", False),
        ("0.1234", "0.12345" + "0" * 36, True),
    ],
)
def test_values_equal_follows_the_locks_rule(a, b, expected):
    assert G.values_equal(a, b) is expected
    assert G.values_equal(b, a) is expected  # symmetric


def test_the_comparison_is_exact_not_float():
    assert 0.9 - 0.85 > 0.05  # why the 0.9 / 0.85 pair of the table is there: a float difference would call it unequal
    assert G.values_equal("0.9", "0.85")
    # a 30-digit value: the relative term (1e-6 * 1.2e29) dominates, exact arithmetic, no float overflow or rounding
    assert G.values_equal("123456789012345678901234567890", "123456789012345678901234567893")
    # a huge printed value against a small one stays different
    assert not G.values_equal("123456789012345678901234567890", "5")


def test_parse_number_and_printed_decimals():
    assert G.parse_number("12.3400") == Decimal("12.3400")
    assert G.parse_number(" 7 ") == Decimal(7)
    assert G.parse_number("-.5") == Decimal("-0.5")
    assert G.parse_number("5.") == Decimal(5)
    assert G.parse_number("1e5") == Decimal("1e5")
    assert G.parse_number("abc") is None
    assert G.parse_number("1,5") is None
    assert G.parse_number("") is None
    assert G.parse_number("-inf") == Decimal("-Infinity")
    assert G.parse_number("Infinity") == Decimal("Infinity")
    assert G.printed_decimals(Decimal("12.3400")) == 4
    assert G.printed_decimals(Decimal("7")) == 0
    assert G.printed_decimals(Decimal("1.5e-05")) == 6
    assert G.printed_decimals(Decimal("1e+20")) == -20


def test_finite_number_and_is_missing():
    assert G.finite_number("1.5") == 1.5
    assert G.finite_number("") is None
    assert G.finite_number("nan") is None
    assert G.finite_number("inf") is None
    assert G.finite_number("abc") is None
    assert G.is_missing("") and G.is_missing(" NaN ") and G.is_missing("nan")
    assert not G.is_missing("0") and not G.is_missing("null") and not G.is_missing("inf")


def test_column_differs_uses_the_fast_path_and_the_rule():
    a = np.array(["1.50", "2", "nan", "x", "0.1234"], dtype=object)
    b = np.array(["1.5", "3", "", "y", "0.12345"], dtype=object)
    assert G.column_differs(a, b).tolist() == [False, True, False, True, False]
    assert G.column_differs(a, a).tolist() == [False] * 5


# ----------------------------------------------------------------------------------------------------------------------
# which columns are read
# ----------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("name", ["object_id", "ra", "dec", "parent_object_id", "catalogs", "gaia_dr3__parallax", "allwise__snr3", "2mass_psc__Kmag", "pan_starrs1_dr2_meanobject__nDetections",
                                  "desi_legacy_surveys_dr10__flux_z", "std_mag__ls_r", "std_mag__wise_w1"])
def test_allowed_names(name):
    assert G.is_allowed(name)


@pytest.mark.parametrize("name", ["primary_class", "classification_status", "secondary_class", "p_qso", "p_star", "p_galaxy", "prior_qso", "lsgbm_qso", "likelihood_qso",
                                  "sdss_dr18_spectroscopy__class", "desi_dr1_spectroscopy__spectype", "ls_zw1_excess", "std_ebv_source", "gaia_dr3_parallax",
                                  "xgaia_dr3__parallax", "std_mag_ls_r", "STD_MAG__ls_r", "n_sources", "simbad__otype", "ned__type"])
def test_forbidden_names(name):
    assert not G.is_allowed(name)


def test_allowed_columns_keeps_the_header_order():
    header = ["object_id", "primary_class", "gaia_dr3__parallax", "p_qso", "ra", "dec", "std_mag__ls_r", "catalogs", "parent_object_id", "sdss_dr18_spectroscopy__class"]
    assert G.allowed_columns(header) == ["object_id", "gaia_dr3__parallax", "ra", "dec", "std_mag__ls_r", "catalogs", "parent_object_id"]


def test_read_allowed_reads_strings_and_only_the_allowed_columns(tmp_path, monkeypatch):
    path = write([obj(0, **{"gaia_dr3__parallax": "007"}), obj(1, **{"gaia_dr3__parallax": "nan"}), obj(2, **{"gaia_dr3__parallax": ""})], tmp_path / "t.csv", poison=True)
    calls = []
    real = pd.read_csv

    def spy(*a, **kw):
        calls.append(kw)
        return real(*a, **kw)

    monkeypatch.setattr(pd, "read_csv", spy)
    df = G.read_allowed(path)
    assert all(G.is_allowed(c) for c in df.columns)
    assert not set(POISON) & set(df.columns)
    assert df["gaia_dr3__parallax"].tolist() == ["007", "nan", ""]  # the printed characters, not parsed
    data_calls = [c for c in calls if c.get("nrows") != 0]
    assert data_calls, "the data was never read"
    for c in data_calls:
        assert c.get("usecols") is not None and all(G.is_allowed(u) for u in c["usecols"])
        assert c.get("dtype") is str and c.get("keep_default_na") is False
    header_calls = [c for c in calls if c.get("nrows") == 0]
    assert header_calls and all(c.get("usecols") is None for c in header_calls)  # the header only: no data row is read without usecols


def test_read_allowed_reads_gzip(tmp_path):
    path = write(grid(3), tmp_path / "t.csv.gz", gz=True)
    assert len(G.read_allowed(path)) == 3


@pytest.mark.parametrize("missing", ["object_id", "ra", "dec", "parent_object_id", "catalogs"])
def test_read_allowed_needs_the_base_columns(tmp_path, missing):
    path = write(grid(3), tmp_path / "t.csv", drop=(missing,))
    with pytest.raises(ValueError, match=missing):
        G.read_allowed(path)


def test_the_result_does_not_depend_on_the_classification_columns(tmp_path):
    rows_s = grid(30)
    rows_n = grid(30)
    rows_n[3]["gaia_dr3__parallax"] = "9.9"
    s0, n0 = write(rows_s, tmp_path / "s0.csv"), write(rows_n, tmp_path / "n0.csv")
    s1, n1 = write(rows_s, tmp_path / "s1.csv", poison=True), write(rows_n, tmp_path / "n1.csv", poison=True)
    r0, _ = G.check(s0, n0, "target", "S1")
    r1, _ = G.check(s1, n1, "target", "S1")
    assert json.dumps(G._clean(r0), sort_keys=True) == json.dumps(G._clean(r1), sort_keys=True)
    for side in ("stored", "new"):
        assert not set(POISON) & set(r1["columns_read"][side])
        assert all(G.is_allowed(c) for c in r1["columns_read"][side])


def test_check_never_opens_a_forbidden_column(tmp_path, monkeypatch):
    s, n = write(grid(10), tmp_path / "s.csv", poison=True), write(grid(10), tmp_path / "n.csv", poison=True)
    opened: list = []
    real = pd.read_csv

    def spy(*a, **kw):
        opened.append(kw)
        return real(*a, **kw)

    monkeypatch.setattr(pd, "read_csv", spy)
    G.check(s, n, "control", None)
    assert len(opened) == 4  # header + data, for each of the two tables
    for kw in opened:
        if kw.get("nrows") != 0:
            assert set(kw["usecols"]).isdisjoint(POISON)


# ----------------------------------------------------------------------------------------------------------------------
# top-level objects, G1a' (mutual nearest within 1 arcsec)
# ----------------------------------------------------------------------------------------------------------------------
def test_top_level_keeps_only_the_blank_parent_rows():
    df = frame([obj(0), obj(1, parent="o0"), obj(2, parent="  "), obj(3, parent="o0")])
    assert G.top_level(df)["object_id"].tolist() == ["o0", "o2"]


def pos(ra, dec):
    return pd.DataFrame({"ra": [repr(float(x)) for x in ra], "dec": [repr(float(x)) for x in dec]})


ARCSEC = 1.0 / 3600.0


def test_mutual_nearest_matches_within_one_arcsec_only():
    # on the equator a coordinate step is a sky step (the cos(dec) scaling has its own test below)
    s = pos([10.0, 10.1, 10.2, 10.3], [0.0] * 4)
    n = pos([10.0, 10.1 + 0.5 * ARCSEC, 10.2 + 0.99 * ARCSEC, 10.3 + 1.01 * ARCSEC], [0.0] * 4)
    si, ni = G.mutual_nearest(s, n)
    assert (si.tolist(), ni.tolist()) == ([0, 1, 2], [0, 1, 2])


def test_a_non_mutual_pair_is_dropped():
    # two stored objects near one new object: the new object's nearest is S0, so S1 (also pointing at N0) is left unmatched
    s = pos([10.0, 10.0 + 0.6 * ARCSEC], [20.0, 20.0])
    n = pos([10.0 + 0.2 * ARCSEC], [20.0])
    si, ni = G.mutual_nearest(s, n)
    assert (si.tolist(), ni.tolist()) == ([0], [0])
    # and the same the other way round
    si, ni = G.mutual_nearest(n, s)
    assert (si.tolist(), ni.tolist()) == ([0], [0])


def test_a_chain_is_matched_by_mutual_nearest_not_greedily():
    # S0 - N0 - S1 on a line 0.6" apart each: N0's nearest is S0 (the tie goes to the first), S1 has N0 as nearest but N0 does not point back
    s = pos([10.0, 10.0 + 1.2 * ARCSEC], [20.0, 20.0])
    n = pos([10.0 + 0.6 * ARCSEC], [20.0])
    si, ni = G.mutual_nearest(s, n)
    assert len(si) == 1 and len(ni) == 1


def test_the_separation_is_on_the_sky_not_in_coordinate_degrees():
    # at dec 60 deg a coordinate RA step of 1.8" is 0.9" on the sky; 2.2" is 1.1"
    s = pos([10.0, 10.1], [60.0, 60.0])
    n = pos([10.0 + 1.8 * ARCSEC, 10.1 + 2.2 * ARCSEC], [60.0, 60.0])
    si, ni = G.mutual_nearest(s, n)
    assert (si.tolist(), ni.tolist()) == ([0], [0])


def test_ra_wraps_around_zero():
    s = pos([359.99999], [0.0])
    n = pos([0.00001], [0.0])
    si, ni = G.mutual_nearest(s, n)
    assert (si.tolist(), ni.tolist()) == ([0], [0])


def test_rows_without_coordinates_are_skipped_and_indices_stay_original():
    s = pd.DataFrame({"ra": ["nan", "10.0", "", "11.0"], "dec": ["20.0", "20.0", "20.0", "nan"]})
    n = pd.DataFrame({"ra": ["x", "10.0", "11.0"], "dec": ["20.0", "20.0", ""]})
    si, ni = G.mutual_nearest(s, n)
    assert (si.tolist(), ni.tolist()) == ([1], [1])


def test_empty_tables_match_nothing():
    e = pos([], [])
    si, ni = G.mutual_nearest(e, pos([10.0], [20.0]))
    assert len(si) == len(ni) == 0
    si, ni = G.mutual_nearest(pos([10.0], [20.0]), e)
    assert len(si) == len(ni) == 0


def test_the_pairs_returned_are_aligned():
    s = pos([10.0, 10.2, 10.4], [20.0] * 3)
    n = pos([10.4, 10.0, 10.2 + 0.3 * ARCSEC], [20.0] * 3)  # a different order
    si, ni = G.mutual_nearest(s, n)
    pairs = sorted(zip(si.tolist(), ni.tolist()))
    assert pairs == [(0, 1), (1, 2), (2, 0)]


@pytest.mark.parametrize(
    "n_s,n_n,n_match,ok",
    [
        (10000, 10000, 9900, True),
        (10000, 10000, 9899, False),
        (100, 100, 99, True),
        (100, 100, 98, False),
        (100, 101, 100, True),  # 100/101 = 0.9901
        (100, 102, 100, False),  # 100/102 = 0.9804: the new table has too many unmatched
        (101, 100, 100, True),
        (102, 100, 100, False),
        (0, 5, 0, False),
        (5, 0, 0, False),
        (0, 0, 0, False),
    ],
)
def test_g1a_boundaries_apply_to_both_sides(n_s, n_n, n_match, ok):
    assert G.g1a_result(n_s, n_n, n_match)["pass"] is ok


def test_g1a_reports_the_counts_and_fractions():
    r = G.g1a_result(200, 100, 100)
    assert (r["n_stored"], r["n_new"], r["n_match"], r["frac_stored"], r["frac_new"]) == (200, 100, 100, 0.5, 1.0)
    assert r["pass"] is False


# ----------------------------------------------------------------------------------------------------------------------
# G1c
# ----------------------------------------------------------------------------------------------------------------------
def test_compared_columns_are_the_source_columns_of_both_headers_in_stored_order():
    s = ["object_id", "gaia_dr3__a", "std_mag__x", "allwise__b", "desi_legacy_surveys_dr10__c", "2mass_psc__d", "pan_starrs1_dr2_meanobject__e", "catalogs", "gaia_dr3__only_stored"]
    n = ["object_id", "allwise__b", "gaia_dr3__a", "std_mag__x", "2mass_psc__d", "desi_legacy_surveys_dr10__c", "pan_starrs1_dr2_meanobject__e", "gaia_dr3__only_new"]
    assert G.compared_columns(s, n) == ["gaia_dr3__a", "allwise__b", "desi_legacy_surveys_dr10__c", "2mass_psc__d", "pan_starrs1_dr2_meanobject__e"]


def test_g1c_counts_objects_not_columns():
    s = frame(grid(100))
    n = s.copy()
    n.loc[0, "gaia_dr3__parallax"] = "9.9"
    n.loc[0, "allwise__W1mag"] = "9.9"  # two columns of the same object: one object
    cols = ["gaia_dr3__parallax", "allwise__W1mag", "gaia_dr3__pmra"]
    r, diff = G.g1c_result(s, n, cols)
    assert (r["n_matched"], r["n_input_equal"], r["n_columns"], r["pass"]) == (100, 99, 3, True)  # 99/100 is the boundary
    assert diff["gaia_dr3__parallax"].sum() == 1 and diff["gaia_dr3__pmra"].sum() == 0
    n.loc[1, "gaia_dr3__pmra"] = "7.7"
    r, _ = G.g1c_result(s, n, cols)
    assert (r["n_input_equal"], r["pass"]) == (98, False)


def test_g1c_applies_the_equality_rule_not_string_equality():
    s = frame(grid(10))
    n = s.copy()
    n["gaia_dr3__parallax"] = "0.51230"  # trailing zero
    n["allwise__W1mag"] = "15.1230"
    n["2mass_psc__Kmag"] = "14.50"
    r, _ = G.g1c_result(s, n, ["gaia_dr3__parallax", "allwise__W1mag", "2mass_psc__Kmag"])
    assert r["n_input_equal"] == 10


def test_g1c_missing_against_missing_is_equal_and_missing_against_a_value_is_not():
    s = frame(grid(4, **{"gaia_dr3__parallax": ""}))
    n = s.copy()
    n["gaia_dr3__parallax"] = "nan"
    r, _ = G.g1c_result(s, n, ["gaia_dr3__parallax"])
    assert r["n_input_equal"] == 4
    n.loc[2, "gaia_dr3__parallax"] = "0.0"
    r, _ = G.g1c_result(s, n, ["gaia_dr3__parallax"])
    assert r["n_input_equal"] == 3


def test_g1c_with_no_matched_object_fails():
    r, _ = G.g1c_result(frame([]).iloc[0:0], frame([]).iloc[0:0], [])
    assert r["pass"] is False and r["n_matched"] == 0


def test_g1c_ignores_std_mag_columns_but_m1_reports_them(tmp_path):
    rows_s, rows_n = grid(20), grid(20)
    for r in rows_n:
        r["std_mag__ls_r"] = "99.0"  # a derived column differs for every object
    res, tables = G.check(write(rows_s, tmp_path / "s.csv"), write(rows_n, tmp_path / "n.csv"), "control", None)
    assert res["g1c"]["pass"] is True and res["g1c"]["n_input_equal"] == 20
    assert not any(c.startswith("std_mag__") for c in res["g1c"]["compared_columns"])
    m1 = tables["m1_std_mag_mismatch"].set_index("column")
    assert m1.loc["std_mag__ls_r", "n_differ"] == 20 and m1.loc["std_mag__ls_g", "n_differ"] == 0
    assert (m1["n_matched"] == 20).all()


def test_a_stored_column_missing_from_the_new_table_is_reported_not_silently_dropped(tmp_path):
    rows_s = grid(10)
    s, n = write(rows_s, tmp_path / "s.csv"), write(rows_s, tmp_path / "n.csv", drop=("allwise__W1mag",))
    rows_s2 = grid(10, **{"allwise__W1mag": ""})
    rows_s2[0]["allwise__W1mag"] = "15.1"
    rows_s2[1]["allwise__W1mag"] = "15.2"
    s2 = write(rows_s2, tmp_path / "s2.csv")
    res, tables = G.check(s2, n, "control", None)
    assert "allwise__W1mag" not in res["g1c"]["compared_columns"]
    absent = tables["g1c_absent_columns"]
    assert absent["column"].tolist() == ["allwise__W1mag"] and absent["n_stored_finite"].tolist() == [2]
    assert res["g1c"]["absent_in_new"] == [{"column": "allwise__W1mag", "n_stored_finite": 2}]
    # the other direction: a column only the new table has is named, not compared
    res2, _ = G.check(n, s, "control", None)
    assert res2["g1c"]["new_only_not_compared"] == ["allwise__W1mag"]
    assert res2["g1c"]["absent_in_new"] == []
    del s


def test_locked_column_list_reports_stored_columns_outside_it(tmp_path):
    rows = grid(5)
    s = write(rows, tmp_path / "s.csv")
    locked = [c for c in G.allowed_columns(frame(rows).columns) if G.is_source(c) and c != "gaia_dr3__pmra"]
    res, _ = G.check(s, s, "control", None, locked)
    assert res["g1c"]["stored_source_columns_not_in_locked_list"] == ["gaia_dr3__pmra"]
    res, _ = G.check(s, s, "control", None)
    assert "stored_source_columns_not_in_locked_list" not in res["g1c"]


# ----------------------------------------------------------------------------------------------------------------------
# G1d
# ----------------------------------------------------------------------------------------------------------------------
def band_frame(n_r: int, n_rless: int, n_rless_z: int, n_none: int = 0, extra_cols: bool = True) -> pd.DataFrame:
    """``n_r`` LS objects with r, ``n_rless`` LS objects without r (``n_rless_z`` of them with flux_z > 0), ``n_none`` objects with no LS band."""
    rows = []
    for _ in range(n_r):
        rows.append({"std_mag__ls_g": "21", "std_mag__ls_r": "20.5", "std_mag__ls_i": "20", "std_mag__ls_z": "19.8", LS + "flux_z": "5.0", LS + "flux_ivar_r": "10"})
    for k in range(n_rless):
        with_z = k < n_rless_z  # an LS object without r: either z-detected, or g-only (a finite band, but no positive z flux)
        rows.append({"std_mag__ls_g": "" if with_z else "22.0", "std_mag__ls_r": "", "std_mag__ls_i": "", "std_mag__ls_z": "19.0" if with_z else "",
                     LS + "flux_z": "5.0" if with_z else "0.0", LS + "flux_ivar_r": "0"})
    for _ in range(n_none):
        rows.append({"std_mag__ls_g": "", "std_mag__ls_r": "", "std_mag__ls_i": "", "std_mag__ls_z": "", LS + "flux_z": "", LS + "flux_ivar_r": ""})
    df = pd.DataFrame(rows, dtype=str)
    return df


def test_band_status_counts():
    st = G.band_status(band_frame(n_r=6, n_rless=4, n_rless_z=3, n_none=5))
    assert (st["n_top"], st["n_ls"], st["n_r_finite"], st["n_rless"], st["n_rless_z"]) == (15, 10, 6, 4, 3)
    assert st["ls_r_share"] == 0.6 and st["z_share"] == 0.75
    assert st["ivar_r_share_descriptive"] == 0.6
    assert all(st["columns_present"].values())


def test_the_z_share_counts_only_positive_flux():
    df = band_frame(0, 4, 0)
    df[LS + "flux_z"] = ["-1.0", "0", "nan", "0.001"]
    df["std_mag__ls_z"] = ["19", "19", "19", "19"]  # LS objects with no r: all four are r-less
    st = G.band_status(df)
    assert st["n_rless"] == 4 and st["n_rless_z"] == 1


def test_an_object_with_only_r_finite_or_nothing_is_counted_correctly():
    df = pd.DataFrame({"std_mag__ls_g": ["", "", "", "22"], "std_mag__ls_r": ["20", "", "", ""], "std_mag__ls_i": ["", "", "", ""], "std_mag__ls_z": ["", "", "", ""],
                       LS + "flux_z": ["1", "1", "1", "1"]})
    st = G.band_status(df)
    # objects: r only (LS, r), none, none, g only (LS, r-less)
    assert (st["n_ls"], st["n_r_finite"], st["n_rless"]) == (2, 1, 1)
    assert st["ivar_r_share_descriptive"] is None  # no flux_ivar_r column: not applicable


def test_the_ivar_share_is_descriptive_only():
    df = band_frame(10, 0, 0)
    df[LS + "flux_ivar_r"] = "0"
    st = G.band_status(df)
    assert st["ivar_r_share_descriptive"] == 0.0
    r = G.g1d_result(G.band_status(band_frame(10, 0, 0)), st, "control", None)
    assert r["pass"] is True  # the ivar share never enters the gate


def sdict(n_r, n_rless, n_rless_z, n_none=0, n_ls_extra=0):
    return G.band_status(band_frame(n_r, n_rless, n_rless_z, n_none))


def test_g1d_target_r_share_boundary():
    stored = G.band_status(band_frame(500, 500, 500))  # r share 0.5
    new_ok = G.band_status(band_frame(510, 490, 490))  # 0.51: exactly +0.01
    new_bad = G.band_status(band_frame(511, 489, 489))  # 0.511
    low_ok = G.band_status(band_frame(490, 510, 510))  # 0.49
    low_bad = G.band_status(band_frame(489, 511, 511))
    assert G.g1d_result(stored, new_ok, "target", "S1")["pass"] is True
    assert G.g1d_result(stored, low_ok, "target", "S1")["pass"] is True
    assert G.g1d_result(stored, new_bad, "target", "S1")["pass"] is False
    assert G.g1d_result(stored, low_bad, "target", "S1")["pass"] is False


@pytest.mark.parametrize("stratum,n_z,ok", [("S1", 5, True), ("S1", 4, False), ("S2", 4, True), ("S2", 5, False), ("S3", 4, True), ("S3", 5, False)])
def test_g1d_z_share_boundary_by_stratum(stratum, n_z, ok):
    st = G.band_status(band_frame(0, 10, n_z))
    r = G.g1d_result(st, st, "target", stratum)
    assert r["pass"] is ok, r["reasons"]


@pytest.mark.parametrize("n_r,ok", [(90, True), (89, False), (100, True), (0, False)])
def test_g1d_control_r_share_boundary(n_r, ok):
    stored = G.band_status(band_frame(100, 0, 0))
    new = G.band_status(band_frame(n_r, 100 - n_r, 100 - n_r))
    r = G.g1d_result(stored, new, "control", None)
    assert r["pass"] is ok, r["reasons"]


def test_a_control_does_not_need_the_z_rule_or_a_stratum():
    st = G.band_status(band_frame(95, 5, 0))  # z share of the r-less is 0: irrelevant for a control
    assert G.g1d_result(st, st, "control", None)["pass"] is True


@pytest.mark.parametrize("drop", list(G.G1D_COLUMNS))
def test_a_missing_g1d_column_fails_g1d_whatever_else_holds(drop):
    full = band_frame(0, 10, 10)
    cut = full.drop(columns=[drop])
    stored = G.band_status(full)
    new = G.band_status(cut)
    assert new["columns_present"][drop] is False
    r = G.g1d_result(stored, new, "target", "S1")
    assert r["pass"] is False and any("absent" in x and drop in x for x in r["reasons"])
    ctrl = G.g1d_result(G.band_status(band_frame(100, 0, 0)), G.band_status(band_frame(100, 0, 0).drop(columns=[drop])), "control", None)
    assert ctrl["pass"] is False and any("absent" in x for x in ctrl["reasons"])


def test_a_stored_table_without_a_g1d_column_cannot_be_compared():
    full = band_frame(10, 10, 10)
    stored = G.band_status(full.drop(columns=["std_mag__ls_r"]))
    r = G.g1d_result(stored, G.band_status(full), "target", "S1")
    assert r["pass"] is False and any("cannot be computed" in x for x in r["reasons"])


def test_g1d_z_share_cannot_be_computed_without_r_less_objects():
    st = G.band_status(band_frame(10, 0, 0))
    r = G.g1d_result(st, st, "target", "S1")
    assert r["pass"] is False and any("z share" in x for x in r["reasons"])


def test_g1d_needs_a_known_stratum_for_a_target():
    st = G.band_status(band_frame(0, 10, 10))
    assert G.g1d_result(st, st, "target", None)["pass"] is False
    assert G.g1d_result(st, st, "target", "S9")["pass"] is False


def test_g1d_without_ls_objects_fails():
    st = G.band_status(band_frame(0, 0, 0, n_none=5))
    assert G.g1d_result(st, st, "control", None)["pass"] is False
    assert G.g1d_result(st, st, "target", "S1")["pass"] is False


# ----------------------------------------------------------------------------------------------------------------------
# descriptive tables
# ----------------------------------------------------------------------------------------------------------------------
def test_m4a_catalog_sets(tmp_path):
    rows_s, rows_n = grid(10), grid(10)
    rows_n[0]["catalogs"] = "gaia_dr3"  # lost desi
    rows_n[1]["catalogs"] = "desi_legacy_surveys_dr10|gaia_dr3"  # the same set in a different order
    rows_n[2]["catalogs"] = "gaia_dr3|desi_legacy_surveys_dr10|allwise"  # gained allwise
    res, tables = G.check(write(rows_s, tmp_path / "s.csv"), write(rows_n, tmp_path / "n.csv"), "control", None)
    m4a = res["descriptive"]["m4a_catalogs"]
    assert (m4a["n_matched"], m4a["n_catalogs_set_differs"]) == (10, 2)
    per = tables["m4a_catalogs_by_catalog"].set_index("catalog")
    assert per.loc["desi_legacy_surveys_dr10"].tolist() == [1, 0]
    assert per.loc["allwise"].tolist() == [0, 1]
    assert per.loc["gaia_dr3"].tolist() == [0, 0]


def test_m4b_ls_id_overlap_and_equality(tmp_path):
    rows_s = grid(6)
    rows_n = grid(6)
    rows_n[0][LS + "ls_id"] = "555"  # ls_id changed: not common any more
    rows_n[1][LS + "flux_z"] = "99.0"  # common ls_id, a different LS value
    rows_s[2][LS + "ls_id"] = ""  # no id in the stored table
    rows_n[2][LS + "ls_id"] = ""
    res, _ = G.check(write(rows_s, tmp_path / "s.csv"), write(rows_n, tmp_path / "n.csv"), "control", None)
    b = res["descriptive"]["m4b_ls_id"]
    assert b["available"] is True
    assert (b["n_stored_ls_id"], b["n_new_ls_id"], b["n_common"]) == (5, 5, 4)
    assert b["n_common_all_equal"] == 3 and b["n_duplicate_stored"] == 0
    assert b["n_ls_columns"] >= 1


def test_m4b_counts_duplicate_ids_once(tmp_path):
    rows_s = grid(4)
    rows_s[1][LS + "ls_id"] = rows_s[0][LS + "ls_id"]
    res, _ = G.check(write(rows_s, tmp_path / "s.csv"), write(grid(4), tmp_path / "n.csv"), "control", None)
    b = res["descriptive"]["m4b_ls_id"]
    assert b["n_duplicate_stored"] == 1 and b["n_stored_ls_id"] == 4


def test_m4b_is_unavailable_without_an_ls_id_column(tmp_path):
    s = write(grid(4), tmp_path / "s.csv", drop=(LS + "ls_id",))
    res, _ = G.check(s, s, "control", None)
    assert res["descriptive"]["m4b_ls_id"] == {"available": False}


def test_m1_covers_only_the_std_mag_columns_both_tables_have(tmp_path):
    rows = grid(5)
    s, n = write(rows, tmp_path / "s.csv"), write(rows, tmp_path / "n.csv", drop=("std_mag__ps1_g",))
    res, tables = G.check(s, n, "control", None)
    assert "std_mag__ps1_g" not in tables["m1_std_mag_mismatch"]["column"].tolist()
    assert "std_mag__ls_r" in tables["m1_std_mag_mismatch"]["column"].tolist()
    assert res["g1a"]["pass"] is True


def test_m4b_needs_the_ls_id_in_both_tables(tmp_path):
    s, n = write(grid(4), tmp_path / "s.csv"), write(grid(4), tmp_path / "n.csv", drop=(LS + "ls_id",))
    assert G.check(s, n, "control", None)[0]["descriptive"]["m4b_ls_id"] == {"available": False}
    assert G.check(n, s, "control", None)[0]["descriptive"]["m4b_ls_id"] == {"available": False}
    assert G.check(s, s, "control", None)[0]["descriptive"]["m4b_ls_id"]["available"] is True


def test_m4c_family_mismatch_rates(tmp_path):
    rows_s, rows_n = grid(10), grid(10)
    for i in range(3):
        rows_n[i]["gaia_dr3__parallax"] = "7.7"
    rows_n[3]["allwise__W1mag"] = "7.7"
    res, tables = G.check(write(rows_s, tmp_path / "s.csv"), write(rows_n, tmp_path / "n.csv"), "control", None)
    fam = tables["m4c_family_mismatch_rate"].set_index("family")
    assert fam.loc["Gaia", "n_mismatch"] == 3 and fam.loc["Gaia", "denominator"] == 10 and fam.loc["Gaia", "rate"] == pytest.approx(0.3)
    assert fam.loc["AllWISE", "n_mismatch"] == 1
    assert fam.loc["LS", "n_mismatch"] == 0
    assert fam.loc["2MASS", "n_mismatch"] == 0
    assert set(fam.index) == {"2MASS", "AllWISE", "LS", "Gaia", "PS1"}


def test_m4c_denominator_is_objects_with_a_value_on_either_side(tmp_path):
    rows_s = grid(10, **{"gaia_dr3__parallax": "", "gaia_dr3__pmra": ""})
    rows_n = grid(10, **{"gaia_dr3__parallax": "", "gaia_dr3__pmra": ""})
    rows_s[0]["gaia_dr3__parallax"] = "1.0"
    rows_n[1]["gaia_dr3__pmra"] = "2.0"
    rows_n[1]["gaia_dr3__parallax"] = ""
    res, tables = G.check(write(rows_s, tmp_path / "s.csv"), write(rows_n, tmp_path / "n.csv"), "control", None)
    fam = tables["m4c_family_mismatch_rate"].set_index("family")
    assert fam.loc["Gaia", "denominator"] == 2 and fam.loc["Gaia", "n_mismatch"] == 2


def test_gaia_decimals_share():
    top = pd.DataFrame({"gaia_dr3__parallax": ["0.1234", "0.12345", "1.5", "", "nan", "7", "0.123456"]})
    r = G.gaia_decimals_share(top)
    assert r == {"available": True, "n_finite": 5, "n_le_4_decimals": 3, "share": 0.6}
    assert G.gaia_decimals_share(pd.DataFrame({"x": ["1"]})) == {"available": False}
    assert G.gaia_decimals_share(pd.DataFrame({"gaia_dr3__parallax": ["", "nan"]}))["share"] is None


def test_absent_columns_counts_the_stored_finite_values():
    s = frame([obj(0, **{"allwise__W1mag": "15"}), obj(1, **{"allwise__W1mag": ""}), obj(2, **{"allwise__W1mag": "nan"})])
    s_cols = list(s.columns)
    n_cols = [c for c in s_cols if c != "allwise__W1mag"] + ["gaia_dr3__new"]
    rows, new_only = G.absent_columns(s, s_cols, n_cols)
    assert rows == [{"column": "allwise__W1mag", "n_stored_finite": 1}]
    assert new_only == ["gaia_dr3__new"]


# ----------------------------------------------------------------------------------------------------------------------
# the whole check
# ----------------------------------------------------------------------------------------------------------------------
def test_a_table_compared_with_itself_passes_at_100_percent(tmp_path):
    rows = grid(40)
    for r in rows[:10]:
        r.update({"std_mag__ls_r": "", "std_mag__ls_g": "", "std_mag__ls_i": "", "std_mag__ls_z": "19.0"})  # r-less LS objects (z-detected)
    rows += [obj(100, parent="o0")]  # a child: not a top-level object
    path = write(rows, tmp_path / "t.csv.gz", poison=True, gz=True)
    res, _ = G.check(path, path, "target", "S1")
    assert res["g1a"]["n_stored"] == res["g1a"]["n_new"] == res["g1a"]["n_match"] == 40
    assert res["g1c"]["frac_input_equal"] == 1.0 and res["g1c"]["n_input_equal"] == 40
    assert res["g1d"]["stored"] == res["g1d"]["new"]
    assert res["all_pass"] is True
    res2, _ = G.check(path, path, "control", None)
    assert res2["g1d"]["pass"] is False  # r share 30/40 < 0.9: the role matters
    assert res2["all_pass"] is False


def test_children_are_neither_matched_nor_counted(tmp_path):
    rows = grid(20)
    rows_n = grid(20) + [obj(50, ra=10.0, dec=20.0, parent="o0")]  # a child exactly on top of a parent: ignored by the match
    res, _ = G.check(write(rows, tmp_path / "s.csv"), write(rows_n, tmp_path / "n.csv"), "control", None)
    assert res["g1a"]["n_new"] == 20 and res["g1a"]["n_match"] == 20


def test_g1a_failure_makes_the_check_fail_even_when_everything_else_holds(tmp_path):
    rows = grid(100)
    rows_n = grid(100)
    for r in rows_n[:2]:
        r["ra"] = repr(float(r["ra"]) + 0.01 / 3600 * 360)  # 3.6" away: unmatched
    res, _ = G.check(write(rows, tmp_path / "s.csv"), write(rows_n, tmp_path / "n.csv"), "control", None)
    assert res["g1a"]["n_match"] == 98 and res["g1a"]["pass"] is False
    assert res["g1c"]["pass"] is True and res["g1d"]["pass"] is True
    assert res["all_pass"] is False


def test_g1c_failure_makes_the_check_fail(tmp_path):
    rows = grid(100)
    rows_n = grid(100)
    for r in rows_n[:2]:
        r["gaia_dr3__parallax"] = "8.8"
    res, _ = G.check(write(rows, tmp_path / "s.csv"), write(rows_n, tmp_path / "n.csv"), "control", None)
    assert res["g1a"]["pass"] is True and res["g1c"]["pass"] is False and res["g1c"]["n_input_equal"] == 98
    assert res["all_pass"] is False
    assert res["g1c"]["column_differ_counts"] == {"gaia_dr3__parallax": 2}


def test_check_rejects_an_unknown_role(tmp_path):
    p = write(grid(3), tmp_path / "t.csv")
    with pytest.raises(ValueError, match="role"):
        G.check(p, p, "both", None)


def test_clean_makes_json_safe_values():
    from fractions import Fraction

    out = G._clean({"a": np.int64(3), "b": np.float64("nan"), "c": float("inf"), "d": Fraction(1, 4), "e": np.bool_(True), "f": [np.float32(1.5), (1, 2)], 5: "x"})
    assert out == {"a": 3, "b": None, "c": None, "d": 0.25, "e": True, "f": [1.5, [1, 2]], "5": "x"}
    json.dumps(out)


# ----------------------------------------------------------------------------------------------------------------------
# the command line
# ----------------------------------------------------------------------------------------------------------------------
def test_command_line_end_to_end_writes_the_files_and_run_info(tmp_path):
    rows = grid(30)
    for r in rows[:5]:
        r.update({"std_mag__ls_r": "", "std_mag__ls_g": "", "std_mag__ls_i": "", "std_mag__ls_z": "19.0"})
    s = write(rows, tmp_path / "s.csv.gz", poison=True, gz=True)
    out = tmp_path / "out"
    locked = tmp_path / "locked.txt"
    locked.write_text("\n".join(c for c in G.allowed_columns(frame(rows).columns) if G.is_source(c)) + "\n")
    proc = subprocess.run([sys.executable, str(V2 / "benchmark" / "e7b_g1_early.py"), "--stored", str(s), "--new", str(s), "--role", "target", "--stratum", "S2",
                           "--locked-columns", str(locked), "--out", str(out)], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
    printed = json.loads(proc.stdout)
    res = json.loads((out / "g1_early.json").read_text())
    assert res["role"] == "target" and res["stratum"] == "S2"
    assert printed["all_pass"] is False and res["all_pass"] is False  # S2 needs a z share < 0.5 and all five r-less objects here have z
    assert res["g1a"]["pass"] and res["g1c"]["pass"] and not res["g1d"]["pass"]
    for name in ("m1_std_mag_mismatch", "m4a_catalogs_by_catalog", "m4c_family_mismatch_rate", "g1c_absent_columns", "g1c_column_differ_counts"):
        assert (out / f"{name}.csv").exists(), name
    info = json.loads((out / "run_info.json").read_text())
    assert info["status"] == "ok"
    inputs = json.dumps(info["inputs"])
    assert str(s) in inputs and str(locked) in inputs
    assert info["extra"]["g1d_pass"] is False and info["extra"]["g1a_pass"] is True
    assert not set(POISON) & set(res["columns_read"]["stored"])
    assert "잠금 A3 허용 목록의 부분집합" in res["columns_read_scope"] and "subset of the lock A3 allowed list" in res["columns_read_scope"]
    assert json.loads((out / "g1_early.json").read_text())["columns_read_scope"] == res["columns_read_scope"]


def test_command_line_control_passes_and_target_needs_a_stratum(tmp_path):
    rows = grid(20)
    s = write(rows, tmp_path / "s.csv")
    base = [sys.executable, str(V2 / "benchmark" / "e7b_g1_early.py"), "--stored", str(s), "--new", str(s)]
    ok = subprocess.run([*base, "--role", "control", "--out", str(tmp_path / "c")], capture_output=True, text=True)
    assert ok.returncode == 0 and json.loads(ok.stdout)["all_pass"] is True
    bad = subprocess.run([*base, "--role", "target", "--out", str(tmp_path / "t")], capture_output=True, text=True)
    assert bad.returncode == 2 and "--stratum" in bad.stderr
    assert not (tmp_path / "t").exists()
