"""``benchmark/lowlat_qso/c13_upper_limits/c13_count_upper_limits.py`` (DEFINITION_C13_UPPER_LIMITS_2026-12-10.md section 5): the counts that the C13 lock fixes before any label is read.

What is pinned: the pure helpers (missing-aware comparison, aligned-table check, the band letter, the two AGN S/N rules at their boundaries) against plain loops or hand-written expectations; ``consumer_changes`` on a hand-made
pair of stage-3 tables in which every consumer of section 1.3 has its own object (so a consumer that reads the wrong column, or a count that is routed to the wrong name, fails) and with fake pipeline modules (the tool must take
the values from the pipeline's functions, not re-implement them); the four scopes, the count tables and the colour split against loops over a hand-built frame; the stored-table facts; and a whole run on a small synthetic
benchmark whose U rows are known by construction (the counts equal the designed counts; the files are written; the tool has no label argument and opens no label).  Nothing here reaches the network (socket guard).
"""

from __future__ import annotations

import ast
import errno
import importlib.util
import json
import socket
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

V2 = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(V2 / "benchmark" / "lowlat_qso" / "c13_upper_limits"))
sys.path.insert(0, str(V2 / "benchmark" / "lowlat_qso" / "c10_forced_wise"))
sys.path.insert(0, str(V2 / "benchmark" / "lowlat_qso"))
sys.path.insert(0, str(V2 / "benchmark"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import c13_count_upper_limits as C  # noqa: E402
import c13_make_upper_limit_table as T  # noqa: E402
from test_our_side_experiments import _benchmark  # noqa: E402

TOOL = V2 / "benchmark" / "lowlat_qso" / "c13_upper_limits" / "c13_count_upper_limits.py"
PRE = V2 / "Preprocess"


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def refuse(*a, **k):
        raise ConnectionRefusedError(errno.ECONNREFUSED, "blocked by the test guard")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: (_ for _ in ()).throw(socket.gaierror("blocked by the test guard")))


def _module(name):
    spec = importlib.util.spec_from_file_location(f"t_{name}", PRE / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


GBM, SPARSE, QSO = _module("coarse_gbm"), _module("sparse_priors"), _module("qso_options")


# ---- helpers ---------------------------------------------------------------------------------------------------------------------------------------------------------------------
def test_nan_differ_treats_two_missing_values_as_the_same_and_compares_numbers_as_numbers_and_the_rest_as_text():
    a = pd.Series([1.0, np.nan, np.nan, 2.0, 0.1 + 0.2])
    b = pd.Series([1.0, np.nan, 3.0, np.nan, 0.3])
    assert C.nan_differ(a, b).tolist() == [False, False, True, True, True]  # 0.1 + 0.2 != 0.3 exactly: numbers are compared exactly, not rounded
    s, t = pd.Series(["a", None, "x", None]), pd.Series(["a", None, None, "y"])
    assert C.nan_differ(s, t).tolist() == [False, False, True, True]
    assert C.nan_differ(pd.Series([1, 2]), pd.Series([1.0, 2.5])).tolist() == [False, True]  # int against float


def test_differing_columns_lists_only_the_columns_that_differ_and_refuses_misaligned_tables():
    d = pd.DataFrame({"benchmark_id": ["a", "b", "c"], "x": [1.0, np.nan, 3.0], "y": ["p", "q", "r"], "only_d": [1, 2, 3]})
    u = pd.DataFrame({"benchmark_id": ["a", "b", "c"], "x": [1.0, np.nan, 4.0], "y": ["p", "q", "r"], "only_u": [1, 2, 3]})
    got = C.differing_columns(d, u)
    assert list(got) == ["x"] and got["x"].tolist() == [False, False, True]  # a column in one table only is not compared; equal columns are not listed
    with pytest.raises(ValueError, match="same rows in the same order"):
        C.differing_columns(d, u.iloc[::-1].reset_index(drop=True))
    with pytest.raises(ValueError, match="same rows in the same order"):
        C.differing_columns(d, u.iloc[:2])
    assert C.differing_columns(d, d) == {}


def test_band_is_upper_reads_the_letter_position_of_the_band_and_a_missing_qph_is_not_an_upper_limit():
    q = pd.Series(["UAAA", "AUAA", "UUAA", "AAAA", "uAAA", np.nan, "AAUU", "U", ""])
    assert C.band_is_upper(q, "W1").tolist() == [True, False, True, False, False, False, False, True, False]
    assert C.band_is_upper(q, "W2").tolist() == [False, True, True, False, False, False, False, False, False]
    # the loop
    for band, pos in (("W1", 0), ("W2", 1)):
        loop = [isinstance(s, str) and len(s) > pos and s[pos] == "U" for s in q]
        assert C.band_is_upper(q, band).tolist() == loop


@pytest.mark.parametrize("s1,s2", [(10.0, 10.0), (9.999, 10.0), (10.0, 9.999), (3.0, 5.0), (3.0, 5.0001), (2.999, 6.0), (3.0, np.nan), (np.nan, 20.0), (50.0, 50.0), (0.0, 0.0)])
def test_the_two_agn_snr_conditions_at_their_boundaries(s1, s2):
    got = C.agn_snr_condition(pd.Series([s1]), pd.Series([s2]))
    assert set(got) == {"WISE-AGN-001", "WISE-AGN-R90-001"}
    ok1 = bool(s1 >= 10.0 and s2 >= 10.0)  # WISE-AGN-001: S/N W1 >= 10 and S/N W2 >= 10
    ok2 = bool(s1 >= 3.0 and s2 > 5.0)  # WISE-AGN-R90-001: S/N W1 >= 3 and S/N W2 > 5
    assert bool(got["WISE-AGN-001"].iloc[0]) is ok1 and bool(got["WISE-AGN-R90-001"].iloc[0]) is ok2


def test_the_agn_snr_conditions_read_text_numbers_and_a_missing_value_meets_no_condition():
    got = C.agn_snr_condition(pd.Series(["12.5", "x", None]), pd.Series(["11", "11", "11"]))
    assert got["WISE-AGN-001"].tolist() == [True, False, False] and got["WISE-AGN-R90-001"].tolist() == [True, False, False]


# ---- consumer_changes on a hand-made pair of stage-3 tables ------------------------------------------------------------------------------------------------------------------
def line_of(flux):
    """The Salvato+2018 line of ``qso_options.xray_star_side`` for a Chandra broad-band flux, written out by hand (Gamma = 1.8)."""
    band = (3.5**0.2 - 0.3**0.2) / (7.0**0.2 - 0.5**0.2)
    soft = flux * band * (2.0**0.2 - 0.5**0.2) / (3.5**0.2 - 0.3**0.2)
    return -1.625 * np.log10(soft) - 8.8


XFLUX = 1e-13
W1_XRAY = round(line_of(XFLUX) - 1.0, 3)  # a W1 that is brighter than the line: "stellar side"
#      row: what it is for
# 0  the whole story: W2 of an AllWISE-only object with a red W2-W3 and a high latitude becomes missing (a, c, f, g wise_vega); the stored qph has U in W2
# 1  only the W1-W2 colour column differs                    (a)
# 2  only its error column differs                           (a2)
# 3  only the W2-W3 colour column differs                    (b)
# 4  only the confidence column differs                      (e)
# 5  W1 becomes missing: colour and W1 differ                (a; not c; g wise_vega, replaced by the LS W1 value)
# 6  a Gaia source for which the Quaia colour cut fails in D and has no W2 in U  (a, c, g wise_vega, g c4); has the Gaia tag so it is not an IR-only object
# 7  a Chandra source on the stellar side in D, W1 missing in U  (a, g wise_vega, g c6)
# 8  nothing differs; qph has no U
# 9  U in W1 with S/N 12 and 12: both AGN S/N conditions are met on a U row (d); rows 0, 5, 6, 7 have U too and the default S/N 20 / 15 (both conditions met)
# 10 U in W2 with S/N 3.0 and 5.0: neither condition
# 11 U in W2 with S/N 3.0 and 5.0001: only the R90 condition
# 12 U in W2 in the stored qph but the object has NO AllWISE tag (a different survey row only): not an IR-only AllWISE object, nothing differs
N = 13
CATALOGS = ["AllWISE", "AllWISE", "AllWISE", "AllWISE", "AllWISE", "AllWISE", "AllWISE|Gaia DR3", "AllWISE|Chandra CSC 2.0", "AllWISE", "AllWISE", "AllWISE", "AllWISE", "2MASS PSC"]
QPH = ["AUAA", "AAAA", "AAAA", "AAAA", "AAAA", "UAAA", "AUAA", "UAAA", "AAAA", "UAAA", "AUAA", "AUAA", "AUAA"]


def stage3_pair():
    fd = pd.DataFrame(
        {
            "benchmark_id": [f"S{i}" for i in range(N)],
            "catalogs": CATALOGS,
            "ra": 150.0,
            "dec": 30.0,
            "allwise__W1mag": 15.0,
            "allwise__W2mag": 14.0,
            "allwise__W3mag": 11.0,
            "allwise__snr1": 20.0,
            "allwise__snr2": 15.0,
            "allwise__snr3": 8.0,
            "allwise__qph": QPH,
            "wise_w1_w2_color": 1.0,
            "wise_w1_w2_color_err": 0.1,
            "wise_w2_w3_color": 3.0,
            "catalog_confidence_allwise": 0.9,
            "gaia_dr3__phot_g_mean_mag": np.nan,
            "gaia_dr3__phot_bp_mean_mag": np.nan,
            "chandra_csc_2_0__Fluxb": np.nan,
            "desi_legacy_surveys_dr10__flux_w1": np.nan,
            "desi_legacy_surveys_dr10__flux_w2": np.nan,
        }
    )
    fd.loc[5, "desi_legacy_surveys_dr10__flux_w1"] = 100.0  # a usable LS W1 flux: row 5 loses its AllWISE W1 and wise_vega falls back to this value
    fd.loc[6, "desi_legacy_surveys_dr10__flux_w2"] = -1.0  # an LS flux that is not positive means "not detected": it does not replace the AllWISE W2 that row 6 loses
    fd.loc[0, ["allwise__W1mag", "allwise__W2mag", "allwise__W3mag"]] = [14.0, 13.0, 10.0]  # W2 - W3 = 3 > 2, snr3 8 >= 3
    fd.loc[6, ["allwise__W1mag", "allwise__W2mag", "gaia_dr3__phot_g_mean_mag", "gaia_dr3__phot_bp_mean_mag"]] = [15.0, 14.8, 19.0, 19.2]  # W1 - W2 = 0.2 <= 0.4: fails the cut
    fd.loc[7, ["allwise__W1mag", "chandra_csc_2_0__Fluxb"]] = [W1_XRAY, XFLUX]
    fd.loc[9, ["allwise__snr1", "allwise__snr2"]] = [12.0, 12.0]
    fd.loc[10, ["allwise__snr1", "allwise__snr2"]] = [3.0, 5.0]
    fd.loc[11, ["allwise__snr1", "allwise__snr2"]] = [3.0, 5.0001]
    fu = fd.copy()
    fu.loc[0, ["allwise__W2mag", "wise_w1_w2_color"]] = np.nan
    fu.loc[1, "wise_w1_w2_color"] = np.nan
    fu.loc[2, "wise_w1_w2_color_err"] = np.nan
    fu.loc[3, "wise_w2_w3_color"] = np.nan
    fu.loc[4, "catalog_confidence_allwise"] = 0.5
    fu.loc[5, ["allwise__W1mag", "wise_w1_w2_color"]] = np.nan
    fu.loc[6, ["allwise__W2mag", "wise_w1_w2_color"]] = np.nan
    fu.loc[7, ["allwise__W1mag", "wise_w1_w2_color"]] = np.nan
    return fd, fu


def rows_of(v: pd.Series) -> set[int]:
    return {int(i) for i in np.flatnonzero(v.to_numpy())}


def test_the_position_the_xray_line_and_the_designed_rows_are_what_the_comments_say():
    fd, _ = stage3_pair()
    assert SPARSE._abs_b(fd)[0] >= 20.0  # the high-latitude row of the f consumer
    assert bool(QSO.xray_star_side(fd)[7]) and not QSO.xray_star_side(fd)[[i for i in range(N) if i != 7]].any()  # only row 7 is on the stellar side
    assert bool(QSO.quaia_fail(fd)[6]) and not QSO.quaia_fail(fd)[[i for i in range(N) if i != 6]].any()
    assert bool(SPARSE.wise_only_galaxy(fd)[0])


def test_every_consumer_of_the_definition_gets_exactly_its_designed_objects():
    fd, fu = stage3_pair()
    out, facts = C.consumer_changes(fd, fu, GBM, SPARSE, QSO)
    expect = {
        "a_wise_w1_w2_colour": {0, 1, 5, 6, 7},
        "a2_wise_w1_w2_colour_err": {2},
        "b_wise_w2_w3_colour": {3},
        "e_catalog_confidence_allwise": {4},
        "c_gbm_w2_raw": {0, 6},
        "gbm_any_input": {0, 1, 3, 5, 6, 7},  # the GBM reads the W1-W2 colour, the W2-W3 colour and W2; not the colour error
        "f_wise_only_galaxy_output": {0},
        "f_u_w2_and_only_ir_by_tag": {0, 10, 11},  # U in W2 (the stored qph) and an AllWISE row without an optical tag; row 6 carries the Gaia tag, row 12 has no AllWISE tag
        "g_wise_vega": {0, 5, 6, 7},
        "g_wise_vega_w1_replaced_by_ls": {5},  # row 5: the AllWISE W1 is gone and a positive LS flux takes its place
        "g_wise_vega_w1_becomes_missing": {7},  # row 7: no LS W1 flux at all
        "g_wise_vega_w2_replaced_by_ls": set(),
        "g_wise_vega_w2_becomes_missing": {0, 6},  # row 0: no LS W2 flux; row 6: an LS flux that is not positive is not a detection
        "g_quaia_fail_c4_off": {6},
        "g_xray_star_side_c6": {7},
        "d_WISE-AGN-001_snr_condition_met_on_a_u_row": {0, 5, 6, 7, 9, 12},  # the other U rows (0, 5, 6, 7, 12) carry the default S/N 20 and 15, which meets both conditions; rows 10 and 11 are the boundary rows
        "d_WISE-AGN-R90-001_snr_condition_met_on_a_u_row": {0, 5, 6, 7, 9, 11, 12},
        "any_stage3_column": {0, 1, 2, 3, 4, 5, 6, 7},
    }
    assert set(out) == set(expect)
    for name, rows in expect.items():
        assert rows_of(out[name]) == rows, name
        assert out[name].dtype == bool and len(out[name]) == N
    assert not (out["g_wise_vega_w1_replaced_by_ls"] & out["g_wise_vega_w1_becomes_missing"]).any() and not (out["g_wise_vega_w2_replaced_by_ls"] & out["g_wise_vega_w2_becomes_missing"]).any()
    assert facts["stage3_differing_columns"] == {"allwise__W1mag": 2, "allwise__W2mag": 2, "catalog_confidence_allwise": 1, "wise_w1_w2_color": 5, "wise_w1_w2_color_err": 1, "wise_w2_w3_color": 1}
    assert facts["gbm_input_columns_differing"] == {"w2": 2, "wise_w1_w2_color": 5, "wise_w2_w3_color": 1}
    assert facts["wide_has_position_columns"] == ["ra", "dec"] and facts["table_has_xray_columns"] == ["chandra_csc_2_0__Fluxb"]


def test_two_identical_tables_change_nothing_anywhere():
    fd, _ = stage3_pair()
    out, facts = C.consumer_changes(fd, fd.copy(), GBM, SPARSE, QSO)
    assert [k for k, v in out.items() if v.any() and not k.startswith(("d_", "f_u_w2"))] == []  # d and the tag-based f read only the D table
    assert facts["stage3_differing_columns"] == {} and facts["gbm_input_columns_differing"] == {}


def test_without_position_columns_the_f_consumer_cannot_change_and_the_fact_says_so():
    fd, fu = stage3_pair()
    out, facts = C.consumer_changes(fd.drop(columns=["ra", "dec"]), fu.drop(columns=["ra", "dec"]), GBM, SPARSE, QSO)
    assert not out["f_wise_only_galaxy_output"].any() and facts["wide_has_position_columns"] == []
    assert rows_of(out["a_wise_w1_w2_colour"]) == {0, 1, 5, 6, 7}  # the other consumers are not affected


def test_the_pipelines_own_functions_are_the_source_of_the_f_and_g_and_gbm_numbers():
    fd, fu = stage3_pair()

    class FakeSparse:
        OPTICAL = SPARSE.OPTICAL
        _catalogs = staticmethod(SPARSE._catalogs)

        @staticmethod
        def wise_only_galaxy(df):
            return np.arange(len(df)) == 4 if df["wise_w1_w2_color"].isna().sum() == 0 else np.arange(len(df)) == 2

    class FakeQso:
        @staticmethod
        def wise_vega(df):
            n = len(df)
            return (np.arange(n) == 1).astype(float) * (1 if df["wise_w1_w2_color"].isna().sum() else 2), np.zeros(n)

        @staticmethod
        def quaia_fail(df):
            return np.arange(len(df)) == (3 if df["wise_w1_w2_color"].isna().sum() else 9)

        @staticmethod
        def xray_star_side(df):
            return np.zeros(len(df), bool)

    class FakeGbm:
        @staticmethod
        def features(df):
            return pd.DataFrame({"w2": df["allwise__W2mag"].fillna(-1.0) * 0 + np.where(df["wise_w1_w2_color"].isna(), 1.0, 2.0)}, index=df.index)

    out, _ = C.consumer_changes(fd, fu, FakeGbm, FakeSparse, FakeQso)
    assert rows_of(out["f_wise_only_galaxy_output"]) == {2, 4}  # D says row 4, U says row 2
    assert rows_of(out["g_quaia_fail_c4_off"]) == {3, 9}
    assert rows_of(out["g_wise_vega"]) == {1}  # W1 of row 1 is 2.0 in D and 1.0 in U (the second element is zero on both sides)
    assert rows_of(out["g_wise_vega_w1_replaced_by_ls"]) == {1} and not out["g_wise_vega_w1_becomes_missing"].any() and not out["g_wise_vega_w2_replaced_by_ls"].any()  # the changed value is finite in U
    assert rows_of(out["c_gbm_w2_raw"]) == {0, 1, 5, 6, 7}  # the fake feature "w2" is 1 where the colour is missing in U and 2 in D: where it differs
    assert rows_of(out["gbm_any_input"]) == {0, 1, 5, 6, 7}


# ---- scopes, counts, colour split ----------------------------------------------------------------------------------------------------------------------------------------------
def scope_frame():
    n = 16
    return pd.DataFrame(
        {
            "benchmark_id": [f"F{i}" for i in range(n)],
            "truth_class": ["QSO", "STAR", "GALAXY", "QSO"] * 4,
            "highb": [True, True, True, False] * 4,
            "g_none": [True, True, False, True, False, True, True, True, False, False, True, False, True, True, True, True],
            "ls_type_nearest": ["SER", "PSF", "PSF", "PSF", "SER", "PSF", "none", "PSF", "PSF", "PSF", "SER", "PSF", "PSF", "PSF", "PSF", "PSF"],
        }
    )


def test_the_four_scopes_follow_their_definitions():
    f = scope_frame()
    m = C.scope_masks(f)
    assert set(m) == {"all", "highb", "g_none_highb", "P"}
    for i in range(len(f)):
        assert bool(m["all"][i])
        assert bool(m["highb"][i]) == f.loc[i, "highb"]
        main = bool(f.loc[i, "g_none"] and f.loc[i, "highb"])
        assert bool(m["g_none_highb"][i]) == main
        assert bool(m["P"][i]) == (main and f.loc[i, "truth_class"] == "QSO" and f.loc[i, "ls_type_nearest"] == "PSF")


def test_count_rows_counts_the_objects_per_scope_class_and_quantity_by_a_loop():
    f = scope_frame()
    v = {"x": pd.Series([i % 2 == 0 for i in range(len(f))]), "y": pd.Series([i < 5 for i in range(len(f))])}
    t = C.count_rows(f, v)
    m = C.scope_masks(f)
    for scope in C.SCOPES:
        for cls in C.SCOPE_CLASSES[scope]:
            ids = [i for i in range(len(f)) if m[scope][i] and f.loc[i, "truth_class"] == cls]
            row = t[(t["scope"] == scope) & (t["truth_class"] == cls)].set_index("quantity")["n"]
            assert row["n_objects"] == len(ids) and row["x"] == sum(1 for i in ids if i % 2 == 0) and row["y"] == sum(1 for i in ids if i < 5)
    assert set(t[t["scope"] == "P"]["truth_class"]) == {"QSO"}  # P is a quasar population


def test_the_u_count_table_has_the_section_five_columns_and_counts_either_and_both_from_the_two_bands():
    f = scope_frame()
    has_row = pd.Series([i != 5 for i in range(len(f))])
    u1 = pd.Series([i in (0, 3, 8, 12) for i in range(len(f))])
    u2 = pd.Series([i in (0, 4, 8, 13, 15) for i in range(len(f))])
    t = C.u_count_table(f, has_row, u1, u2)
    assert list(t.columns) == ["scope", "truth_class", "n_objects", "n_allwise_row", "n_u_w1", "n_u_w2", "n_u_either", "n_u_both"]
    assert [tuple(x) for x in t[["scope", "truth_class"]].to_numpy()] == [(s, c) for s in C.SCOPES for c in C.SCOPE_CLASSES[s]]
    m = C.scope_masks(f)
    for _, r in t.iterrows():
        ids = [i for i in range(len(f)) if m[r["scope"]][i] and f.loc[i, "truth_class"] == r["truth_class"]]
        assert r["n_objects"] == len(ids)
        assert r["n_allwise_row"] == sum(bool(has_row[i]) for i in ids)
        assert r["n_u_w1"] == sum(bool(u1[i]) for i in ids) and r["n_u_w2"] == sum(bool(u2[i]) for i in ids)
        assert r["n_u_either"] == sum(bool(u1[i] or u2[i]) for i in ids) and r["n_u_both"] == sum(bool(u1[i] and u2[i]) for i in ids)


def test_the_colour_split_puts_each_u_object_in_one_group_and_one_colour_bin():
    f = scope_frame()
    u1 = pd.Series([i in (0, 3, 8, 12) for i in range(len(f))])
    u2 = pd.Series([i in (0, 4, 8, 13, 15) for i in range(len(f))])
    colour = pd.Series([0.8, 0.79999, np.nan, 1.5, 0.2, 2.0, 0.0, 0.8, 0.8, 0.1, np.nan, 3.0, 0.9, "1.2", "x", np.nan], dtype=object)
    t = C.colour_split(f, u1, u2, colour)
    c = pd.to_numeric(colour, errors="coerce")
    m = C.scope_masks(f)
    for _, r in t.iterrows():
        ids = [i for i in range(len(f)) if m[r["scope"]][i] and f.loc[i, "truth_class"] == r["truth_class"]]
        grp = {"w1_only": lambda i: u1[i] and not u2[i], "w2_only": lambda i: u2[i] and not u1[i], "both": lambda i: u1[i] and u2[i]}[r["u_group"]]
        binf = {"colour_ge_0.8": lambda i: c[i] >= 0.8, "colour_lt_0.8": lambda i: c[i] < 0.8, "colour_none": lambda i: np.isnan(c[i])}[r["colour_bin"]]
        assert r["n"] == sum(1 for i in ids if grp(i) and binf(i)), r.to_dict()
    # an object with U sits in exactly one (group, bin) cell per scope it belongs to
    per = t[t["scope"] == "all"].groupby("truth_class")["n"].sum()
    for cls in C.CLASSES:
        assert per[cls] == sum(1 for i in range(len(f)) if f.loc[i, "truth_class"] == cls and (u1[i] or u2[i]))


# ---- the stored table's facts ------------------------------------------------------------------------------------------------------------------------------------------------------
def test_the_stored_table_facts_are_counted_as_text_with_the_s_n_cases_of_the_definition():
    text = pd.DataFrame(
        {
            "benchmark_id": ["a", "b", "c", "d", "e", "f"],
            "qph": ["UAAA", "AUAA", "UUAA", "AAAA", "ABCX", "AZUA"],
            "W1mag": ["15.0", "14.0", "17.0", "13.0", "12.0", "11.0"],
            "e_W1mag": ["", "0.1", "", "0.05", "0.2", ""],
            "W2mag": ["14.0", "16.0", "17.5", "13.0", "", "11.5"],
            "e_W2mag": ["0.1", "", "", "0.04", "", "0.1"],
            "snr1": ["1.1", "9.0", "0.5", "30.0", "3.0", "1.0"],
            "snr2": ["8.0", "2.0", "-0.5", "30.0", "0.0", "1.9"],
        }
    )
    f = C.stored_table_facts(text)
    assert f["n_rows"] == 6 and f["n_ids"] == 6 and f["n_upper_either"] == 3 and f["n_upper_both"] == 1
    assert f["W1"] == dict(n_upper=2, n_upper_with_empty_e_mag=2, n_upper_with_snr_below_2=2, n_upper_with_snr_exactly_2_0=0, n_upper_with_snr_above_2=0, n_upper_with_empty_mag=0, n_not_upper_with_snr_below_2=1)
    assert f["W2"] == dict(n_upper=2, n_upper_with_empty_e_mag=2, n_upper_with_snr_below_2=1, n_upper_with_snr_exactly_2_0=1, n_upper_with_snr_above_2=0, n_upper_with_empty_mag=0, n_not_upper_with_snr_below_2=2)
    assert f["letters_seen"] == sorted(set("UAAAAUAAUUAAAAAAABCXAZUA"))


# ---- a whole run on a small synthetic benchmark -------------------------------------------------------------------------------------------------------------------------------
NS = 70
U_W2 = {i for i in range(NS) if i % 5 == 1}  # U in W2
U_W1 = {6, 12, 13}  # U in W1; 6 % 5 == 1 makes object 6 a U in both bands; object 13 has no stored W2mag (its W1 - W2 colour is missing in D and in U)
U_BOTH = U_W1 & U_W2
NO_W2 = 13
TEST_IDS = ("SKY900000", "SKY900001")  # the two test-split ids of the helper benchmark; their AllWISE rows (U in W2) must never be counted


def synthetic(tmp_path):
    sky = _benchmark(tmp_path, n=NS)
    ids = [f"SKY{i:06d}" for i in range(NS)]
    qph = []
    for i in range(NS):
        a = "U" if i in U_W1 else "A"
        b = "U" if i in U_W2 else "A"
        qph.append(a + b + "AA")
    n_all = NS + len(TEST_IDS)
    pd.DataFrame(
        {
            "benchmark_id": ids + list(TEST_IDS),
            "W1mag": [(14.5 if i % 4 == 0 else 15.0) for i in range(n_all)],  # the D colour W1 - W2 is 0.5 for i % 4 == 0 and 1.0 otherwise
            "e_W1mag": [("" if i in U_W1 else "0.04") for i in range(n_all)],
            "W2mag": [("" if i == NO_W2 else "14.0") for i in range(n_all)],
            "e_W2mag": [("" if (i in U_W2 or i == NO_W2) else "0.05") for i in range(n_all)],
            "W3mag": 11.0,
            "e_W3mag": 0.2,
            "snr1": [(1.0 if i in U_W1 else 20.0) for i in range(n_all)],
            "snr2": [(1.2 if (i in U_W2 or i >= NS) else 15.0) for i in range(n_all)],
            "snr3": 8.0,
            "qph": qph + ["AUAA"] * len(TEST_IDS),
            "_sep_arcsec": 0.1,
        }
    ).to_csv(sky / "catalog_features" / "allwise_trd.csv.gz", index=False)
    ls = pd.read_csv(sky / "catalog_features" / "desi_legacy_trd.csv.gz")
    ls["type"] = ["SER" if i % 4 == 0 else "PSF" for i in range(len(ls))]  # the C10 population P needs the nearest LS row to be PSF
    ls.to_csv(sky / "catalog_features" / "desi_legacy_trd.csv.gz", index=False)
    truth = pd.read_csv(sky / "truth.csv")
    truth.iloc[::-1].to_csv(sky / "truth.csv", index=False)  # the truth table in the opposite order to the manifest: the counts must follow the ids, not the row positions
    return sky


def args_of(sky, out):
    return ["--truth", str(sky / "truth.csv"), "--manifest", str(sky / "manifest.csv"), "--catalog-root", str(sky / "catalog_features"), "--out", str(out)]


@pytest.fixture(scope="module")
def whole_run(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("c13_whole")
    sky = synthetic(tmp)
    out = tmp / "out"
    assert C.main(args_of(sky, out)) == 0
    return sky, out


def expected_counts(scope):
    low = {i for i in range(NS) if i % 7 == 0 or i in (8, 10)}
    g_none = {i for i in range(NS) if i % 2 == 0 or i == 1}
    in_scope = {"all": set(range(NS)), "highb": set(range(NS)) - low, "g_none_highb": g_none - low}
    in_scope["P"] = {i for i in in_scope["g_none_highb"] if i % 3 and i % 4 != 0}  # quasars of the main cell whose LS type is PSF (the synthetic LS type is SER at i % 4 == 0)
    return in_scope[scope]


def test_the_u_counts_equal_the_designed_counts(whole_run):
    _, out = whole_run
    t = pd.read_csv(out / "u_counts.csv").set_index(["scope", "truth_class"])
    for scope in C.SCOPES:
        for cls in C.SCOPE_CLASSES[scope]:
            ids = {i for i in expected_counts(scope) if ("QSO" if i % 3 else "STAR") == cls}
            r = t.loc[(scope, cls)]
            assert r["n_objects"] == len(ids) and r["n_allwise_row"] == len(ids)
            assert r["n_u_w1"] == len(ids & U_W1) and r["n_u_w2"] == len(ids & U_W2) and r["n_u_either"] == len(ids & (U_W1 | U_W2)) and r["n_u_both"] == len(ids & U_BOTH)


def test_the_input_changes_of_the_colour_and_w2_consumers_equal_the_u_objects(whole_run):
    _, out = whole_run
    c = pd.read_csv(out / "consumer_counts.csv")
    for scope in C.SCOPES:
        for cls in C.SCOPE_CLASSES[scope]:
            ids = {i for i in expected_counts(scope) if ("QSO" if i % 3 else "STAR") == cls}
            row = c[(c["scope"] == scope) & (c["truth_class"] == cls)].set_index("quantity")["n"]
            assert row["a_wise_w1_w2_colour"] == len(ids & (U_W1 | U_W2) - {NO_W2}), (scope, cls)  # the colour is missing wherever W1 or W2 is, but it was already missing for the object without a stored W2
            assert row["c_gbm_w2_raw"] == len(ids & U_W2)
            assert row["g_wise_vega"] == len(ids & (U_W1 | U_W2))
            assert row["g_wise_vega_w2_becomes_missing"] == len(ids & U_W2) and row["g_wise_vega_w1_becomes_missing"] == len(ids & U_W1)  # no LS flux columns in the synthetic benchmark
            assert row["g_wise_vega_w1_replaced_by_ls"] == 0 and row["g_wise_vega_w2_replaced_by_ls"] == 0
            assert row["f_wise_only_galaxy_output"] == 0  # no position columns in the benchmark path: this consumer cannot change
            assert row["g_xray_star_side_c6"] == 0 and row["e_catalog_confidence_allwise"] == 0


def test_the_files_are_written_and_the_facts_say_what_was_opened(whole_run):
    _, out = whole_run
    names = {p.name for p in out.iterdir()}
    assert {"u_counts.csv", "consumer_counts.csv", "u_colour_split.csv", "stage3_differing_columns.csv", "c13_counts.json", "run_info.json"} <= names
    info = json.loads((out / "c13_counts.json").read_text())
    assert info["n_train"] == NS and info["wide_has_position_columns"] == [] and info["table_has_xray_columns"] == []
    assert "no label table" in info["opened"]
    assert info["u_rows_in_train_by_band"] == info["u_rows_seen_in_stage3_table"] == {"W1": len(U_W1), "W2": len(U_W2)}
    assert set(info["wide_columns_differing"]) <= C.ALLWISE_WIDE_COLUMNS and info["wide_objects_differing"] == len(U_W1 | U_W2)
    # the stored-table facts cover every row of the table, the two test-split rows included; the counts above cover the train objects only
    assert info["stored_table"]["n_rows"] == NS + 2 and info["stored_table"]["W2"]["n_upper"] == len(U_W2) + 2 and info["stored_table"]["n_upper_both"] == len(U_BOTH)
    diffs = pd.read_csv(out / "stage3_differing_columns.csv").set_index("stage3_column")["n_objects"]
    assert diffs["wise_w1_w2_color"] == len(U_W1 | U_W2) - 1 and diffs["allwise__W2mag"] == len(U_W2) and diffs["allwise__W1mag"] == len(U_W1)
    rec = json.loads((out / "run_info.json").read_text())
    assert rec["status"] == "ok" and rec["inputs"]


def test_the_colour_split_of_the_whole_run_matches_the_designed_colours(whole_run):
    _, out = whole_run
    s = pd.read_csv(out / "u_colour_split.csv")
    # the designed D colour W1 - W2: 0.5 at i % 4 == 0, 1.0 otherwise, none for the object without a stored W2 (the W2 - W3 colour is 3.0 for all: reading that column instead would put every U object in the >= 0.8 bin)
    def bin_of(i):
        return "colour_none" if i == NO_W2 else ("colour_lt_0.8" if i % 4 == 0 else "colour_ge_0.8")

    groups = {"w1_only": U_W1 - U_W2, "w2_only": U_W2 - U_W1, "both": U_BOTH}
    got = s.set_index(["scope", "truth_class", "u_group", "colour_bin"])["n"]
    for scope in C.SCOPES:
        for cls in C.SCOPE_CLASSES[scope]:
            ids = {i for i in expected_counts(scope) if ("QSO" if i % 3 else "STAR") == cls}
            for g, members in groups.items():
                for b in ("colour_ge_0.8", "colour_lt_0.8", "colour_none"):
                    assert got[(scope, cls, g, b)] == sum(1 for i in ids & members if bin_of(i) == b), (scope, cls, g, b)
    assert got[("all", "QSO", "w1_only", "colour_none")] == 1 and got[("all", "QSO", "w2_only", "colour_lt_0.8")] > 0  # the bins are not all empty


def test_the_run_stops_when_the_variant_changes_a_column_that_arm_u_may_not_change(tmp_path, monkeypatch):
    sky = synthetic(tmp_path)
    real = T.apply_upper_limit

    def wider(df):
        v, rows = real(df)
        v.loc[v["qph"].str[1] == "U", "W3mag"] = ""
        return v, rows

    monkeypatch.setattr(T, "apply_upper_limit", wider)
    monkeypatch.setattr(T, "check_variant", lambda a, b: dict(ok=True))
    with pytest.raises(RuntimeError, match="may not change"):
        C.main(args_of(sky, tmp_path / "out"))
    assert not (tmp_path / "out" / "u_counts.csv").exists()


def test_the_run_stops_when_the_table_tool_and_the_stage_three_table_disagree_about_the_u_rows(tmp_path, monkeypatch):
    sky = synthetic(tmp_path)
    real = T.apply_upper_limit

    def extra_row(df):
        v, rows = real(df)
        return v, pd.concat([rows, rows.iloc[[0]]], ignore_index=True)  # the same (object, band) listed twice

    monkeypatch.setattr(T, "apply_upper_limit", extra_row)
    with pytest.raises(RuntimeError, match="not the U rows seen"):
        C.main(args_of(sky, tmp_path / "out"))
    assert not (tmp_path / "out" / "u_counts.csv").exists()


def test_a_truth_table_that_lacks_a_train_object_stops_the_run_before_any_table_is_written(tmp_path):
    sky = synthetic(tmp_path)
    truth = pd.read_csv(sky / "truth.csv")
    truth[truth["benchmark_id"] != "SKY000005"].to_csv(sky / "truth.csv", index=False)
    with pytest.raises(ValueError, match="lacks 1 of the 70 train objects"):
        C.main(args_of(sky, tmp_path / "out"))
    assert not (tmp_path / "out" / "u_counts.csv").exists()


def test_a_list_path_stops_the_run(tmp_path):
    sky = synthetic(tmp_path)
    with pytest.raises(ValueError, match="M2 list material"):
        C.main(args_of(sky, tmp_path / "membership_out"))


# ---- what the tool does not do ----------------------------------------------------------------------------------------------------------------------------------------------
def test_the_tool_has_no_label_argument_and_opens_no_label_or_arm_output():
    import argparse

    seen = []
    orig = argparse.ArgumentParser.add_argument

    def spy(self, *a, **k):
        seen.extend(a)
        return orig(self, *a, **k)

    argparse.ArgumentParser.add_argument = spy
    try:
        with pytest.raises(SystemExit):
            C.main(["--help"])
    finally:
        argparse.ArgumentParser.add_argument = orig
    assert sorted(a for a in seen if a not in ("-h", "--help")) == ["--catalog-root", "--manifest", "--out", "--truth"]
    tree = ast.parse(TOOL.read_text())
    reads = [ast.unparse(n.args[0]) for n in ast.walk(tree) if isinstance(n, ast.Call) and ast.unparse(n.func) in ("pd.read_csv", "T.read_table_text") and n.args]
    # the manifest, the truth table, the stored AllWISE table, the variant table read back from its text, and the stage-3 feature table that the tool itself has just written to a temporary folder: no label table, no arm output
    assert sorted(reads) == sorted(["manifest_path", "truth_path", "root / T.TABLE", "io.StringIO(T.csv_bytes(variant).decode('utf-8'))", "td / 'features.csv'"])
    assert "make_our_label" not in TOOL.read_text()  # the label table is made by that tool: it is not called, not even named


NETWORK_MODULES = {"requests", "urllib", "urllib3", "http", "httpx", "aiohttp", "socket", "ftplib", "smtplib", "telnetlib", "xmlrpc", "astroquery", "pyvo", "websocket", "websockets", "grpc", "subprocess"}


def test_the_counting_tool_imports_no_network_library_and_starts_no_process():
    tree = ast.parse(TOOL.read_text())
    mods = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            mods |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            mods.add(node.module.split(".")[0])
    assert not (mods & NETWORK_MODULES), mods & NETWORK_MODULES
    calls = {ast.unparse(n.func) for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)}
    assert not any(c.startswith(("os.system", "os.popen", "os.exec", "os.spawn")) for c in calls)
