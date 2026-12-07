"""ADDENDUM 5j (``denscomp2``, ``flagcross``, ``truthflag``, ``qualtest``, ``kboot``, ``redend``) of ``fix_dr4_reports.py`` on synthetic data.

Each test pins one rule of the definitions (committed in bbf8ccc, before any value was computed) to a computation: the corrected control-region rule, the proxy for the missing
``astrometric_params_solved``, the flag x motion cross-table and its E quantities, the "has evidence" rows, the 5i qualification applied to the stored test tables, the cone bootstrap of k(G),
and the red-end table.  No stored value is read here.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

V2 = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(V2 / "benchmark" / "gaia_dr4"))
import fix_dr4_reports as R  # noqa: E402
import fix_dr4_values as F  # noqa: E402


def _scatter3(x):
    import gaia_assumptions as GA

    return GA.for_release("DR3").cstar_scatter(np.asarray(x, dtype=float))


F2 = F.predict_from_fit({"shape": "F2", "params": {"a": 0.0039, "b": 0.0004, "c": 1.03}})
NAN = float("nan")
ORD_ = "all_source_astrometry"


# --- item 1: proxy and control regions -----------------------------------------------------------------------------------------------------------------------------
def test_the_proxy_is_five_six_param_with_both_values_two_param_with_neither_and_mixed_with_one():
    d = pd.DataFrame({"pmra": [1.0, NAN, 1.0, NAN], "parallax": [1.0, NAN, NAN, 1.0]})
    assert R.proxy_params(d).tolist() == ["5/6-param", "2-param", "mixed", "mixed"]


def test_a_table_without_the_columns_gives_a_note_and_not_a_count_of_two_param():
    assert "note" in R.proxy_table(pd.DataFrame({"parallax": [1.0]})) and "note" in R.proxy_table(pd.DataFrame({"pmra": [1.0]}))


def test_the_proxy_table_adds_up_by_origin_and_g_band_and_withholds_shares_under_30_rows():
    n = 40
    d = pd.DataFrame({"pmra": np.r_[np.ones(25), np.full(15, NAN)], "parallax": np.r_[np.ones(25), np.full(15, NAN)], "phot_g_mean_mag": np.r_[np.full(30, 16.0), np.full(10, 21.5)],
                      "astrometry_origin": ["all_source_astrometry"] * 35 + ["gaia_source_environment"] * 5})
    t = R.proxy_table(d)
    assert t["all"]["n"] == n and t["all"]["5/6-param"]["k"] == 25 and t["all"]["2-param"]["k"] == 15 and t["all"]["mixed"]["k"] == 0
    assert t["by_origin"]["gaia_source_environment"]["n"] == 5 and t["by_origin"]["gaia_source_environment"]["2-param"]["share"] is None  # 5 rows: counts only
    assert sum(t["by_origin"][g]["n"] for g in R.ORIGIN_GROUPS) == n
    assert t["by_g"]["<17"]["n"] == 30 and t["by_g"][">=21"]["n"] == 10


def _dens(rows):
    return pd.DataFrame(rows, columns=["name", "rho3"])


def test_the_corrected_controls_are_the_two_smallest_rho3_at_or_above_1e5_without_crowded_field_rows_and_not_omega_cen():
    dens = _dens([("r_a", 5e5), ("r_b", 1.0e5), ("r_c", 9.9e4), ("r_d", 1.2e5), ("gc_omegacen", 1.01e5), ("r_cf", 1.05e5), ("r_unknown", 1.06e5), ("r_e", 2e5)])
    cf = {"r_a": 0, "r_b": 0, "r_c": 0, "r_d": 0, "gc_omegacen": 0, "r_cf": 3, "r_e": 0}  # r_unknown has no count
    assert R.control_regions_cf0(dens, cf) == ["r_b", "r_d"]  # rho3 = 1e5 itself counts; 9.9e4 is below; omega Cen, the CF region and the unknown one never qualify
    assert R.control_regions_cf0(dens, cf, n=3) == ["r_b", "r_d", "r_e"]  # ascending in rho3


def test_a_tie_in_rho3_goes_to_the_name_in_dictionary_order_and_another_globular_cluster_is_not_excluded():
    dens = _dens([("zz", 2e5), ("aa", 2e5), ("gc_m5", 1.5e5), ("mm", 3e5)])
    assert R.control_regions_cf0(dens, {"zz": 0, "aa": 0, "gc_m5": 0, "mm": 0}) == ["gc_m5", "aa"]  # only gc_omegacen is excluded by name; a cluster with no CF row may be a control
    assert R.control_regions_cf0(dens, {"zz": 0, "aa": 0, "gc_m5": 0, "mm": 0}, n=3) == ["gc_m5", "aa", "zz"]


def test_a_region_without_a_crowded_field_count_of_exactly_zero_is_not_a_control():
    dens = _dens([("a", 1e5), ("b", 2e5)])
    assert R.control_regions_cf0(dens, {"a": None, "b": 0}) == ["b"] and R.control_regions_cf0(dens, {}) == []


# --- item 2: the cross-table ----------------------------------------------------------------------------------------------------------------------------------------
def _flag_frame():
    n = 100
    flag = ["True"] * 20 + ["False"] * 50 + [""] * 30  # 30 null
    pmra = np.r_[np.ones(20), np.ones(50), np.ones(10), np.full(20, NAN)]  # the 30 null rows: 10 with motion, 20 without
    origin = ["all_source_astrometry"] * 90 + ["gaia_source_environment"] * 10  # the last 10 (null rows without motion) are environment
    return pd.DataFrame({"unreliable_astrometry": flag, "pmra": pmra, "parallax": pmra, "parallax_error": 0.1, "astrometry_origin": origin}).iloc[:n]


def test_the_cross_table_counts_flag_state_by_motion_and_origin_and_the_cells_add_up():
    t = R.cross_table(_flag_frame())
    c = t["cells"]
    assert t["n_rows"] == 100 and c["all_origins"]["motion"]["n"] == 80 and c["all_origins"]["no_motion"]["n"] == 20
    assert (c["all_origins"]["motion"]["true"], c["all_origins"]["motion"]["false"], c["all_origins"]["motion"]["null"]) == (20, 50, 10)
    assert (c["all_origins"]["no_motion"]["true"], c["all_origins"]["no_motion"]["false"], c["all_origins"]["no_motion"]["null"]) == (0, 0, 20)
    assert c["gaia_source_environment"]["no_motion"]["n"] == 10 and c["gaia_source_environment"]["motion"]["n"] == 0
    assert sum(c[g][m]["n"] for g in R.ORIGIN_GROUPS for m in ("motion", "no_motion")) == 100
    assert c["all_origins"]["motion"]["share_not_false"] == pytest.approx(30 / 80) and "note" in c["gaia_source_environment"]["motion"]  # 0 rows: no share


def test_the_e_quantities_are_the_not_false_share_among_rows_that_have_a_motion_or_a_parallax():
    e = R.cross_table(_flag_frame())["E"]
    assert (e["E_pm_all"]["k"], e["E_pm_all"]["n"]) == (30, 80) and (e["E_pm_ordinary"]["k"], e["E_pm_ordinary"]["n"]) == (30, 80)
    assert (e["E_plx_all"]["k"], e["E_plx_all"]["n"]) == (30, 80)
    d = _flag_frame().assign(parallax_error=[0.1] * 90 + [0.0] * 10)  # an error of 0 gives no parallax evidence
    d.loc[0, "parallax_error"] = NAN
    d.loc[1, "parallax_error"] = 0.0  # a finite parallax with an error of exactly 0 gives no evidence either
    assert R.cross_table(d)["E"]["E_plx_all"]["n"] == 78  # 80 rows with a parallax, minus the NaN-error row and the zero-error row


def test_a_cross_table_cell_gives_its_share_from_30_rows_and_only_counts_under_30():
    def table(n):
        return R.cross_table(pd.DataFrame({"unreliable_astrometry": ["True"] * n, "pmra": np.ones(n), "parallax": np.ones(n), "parallax_error": 0.1, "astrometry_origin": ORD_}))["cells"]["all_origins"]["motion"]

    assert table(30)["share_not_false"] == 1.0 and "note" not in table(30)
    assert "share_not_false" not in table(29) and table(29)["note"] == "n<30" and table(29)["true"] == 29


def _env_frame():
    n_o, n_e = 20, 20
    return pd.DataFrame({"unreliable_astrometry": ["False"] * n_o + ["True"] * 10 + [""] * 10, "pmra": 1.0, "parallax": 1.0, "parallax_error": 0.1,
                         "astrometry_origin": [ORD_] * n_o + ["gaia_source_environment"] * n_e})


def test_the_ordinary_scope_of_e_and_of_the_region_row_leaves_out_the_environment_rows_that_have_motion():
    d = _env_frame()
    e = R.cross_table(d)["E"]
    assert (e["E_pm_all"]["k"], e["E_pm_all"]["n"]) == (20, 40) and (e["E_pm_ordinary"]["k"], e["E_pm_ordinary"]["n"]) == (0, 20)
    assert (e["E_plx_all"]["k"], e["E_plx_all"]["n"]) == (20, 40) and (e["E_plx_ordinary"]["k"], e["E_plx_ordinary"]["n"]) == (0, 20)
    r = R.region_row("env", d)
    assert (r["n_motion_flag_true"], r["n_motion_flag_null"]) == (10, 10) and (r["n_ord_motion_flag_true"], r["n_ord_motion_flag_null"]) == (0, 0)
    assert r["E_pm_all"] == 0.5 and r["E_pm_ordinary"] == 0.0 and r["n_ord_motion"] == 20 and r["n_motion"] == 40


def test_a_table_without_the_flag_column_gives_a_note_and_a_region_row_treats_the_flag_as_null():
    assert "note" in R.cross_table(pd.DataFrame({"pmra": [1.0]}))
    r = R.region_row("x", pd.DataFrame({"pmra": np.ones(4), "parallax": np.ones(4), "parallax_error": 0.1, "astrometry_origin": "all_source_astrometry"}))
    assert r["n_ord_motion_flag_null"] == 4 and r["n_ord_motion_flag_true"] == 0 and r["E_pm_ordinary"] == 1.0  # no flag column: never counted as reliable


def test_a_region_row_counts_ordinary_rows_with_motion_by_flag_state_and_gives_none_without_a_denominator():
    r = R.region_row("reg", _flag_frame())
    assert (r["n"], r["n_ordinary"], r["n_motion"], r["n_ord_motion"]) == (100, 90, 80, 80)
    assert (r["n_ord_motion_flag_true"], r["n_ord_motion_flag_false"], r["n_ord_motion_flag_null"]) == (20, 50, 10)
    assert (r["n_motion_flag_true"], r["n_motion_flag_false"], r["n_motion_flag_null"]) == (20, 50, 10) and r["E_pm_all"] == pytest.approx(30 / 80)
    empty = R.region_row("e", pd.DataFrame({"unreliable_astrometry": ["True"], "pmra": [NAN], "parallax": [NAN], "astrometry_origin": ["all_source_astrometry"]}))
    assert empty["E_pm_all"] is None and empty["E_plx_all"] is None


def test_the_regions_listed_are_those_with_the_most_ordinary_motion_rows_with_a_null_flag_ties_by_name():
    rows = pd.DataFrame({"region": ["b", "a", "c", "d"], "n_ord_motion_flag_null": [5, 5, 9, 1]})
    assert R.top_null_regions(rows, 3) == ["c", "a", "b"] and R.top_null_regions(rows, 10) == ["c", "a", "b", "d"]


# --- item 3: evidence rows and the truth-class table -------------------------------------------------------------------------------------------------------------------
def test_a_row_has_ast_gal_evidence_at_five_sigma_of_either_rule_inclusive_and_never_from_a_negative_parallax():
    d = pd.DataFrame({"parallax": [0.5, 0.499, -9.0, 0.1, NAN, 0.0, 0.0, 0.0], "parallax_error": [0.1, 0.1, 0.1, 0.0, 0.1, 0.1, 0.1, 0.1],
                      "pmra": [NAN, NAN, NAN, NAN, NAN, 3.0, 3.0, 3.5], "pmra_error": [1.0] * 5 + [1.0, 0.0, 1.0], "pmdec": [NAN, NAN, NAN, NAN, NAN, 4.0, 4.0, 3.5],
                      "pmdec_error": [1.0] * 5 + [1.0, 1.0, 1.0]})
    assert R.evidence_mask(d).tolist() == [True, False, False, False, False, True, False, False]  # (3.5, 3.5) is 4.95 sigma in quadrature, not 7  # 0.5/0.1 = 5 and sqrt(3^2 + 4^2) = 5 count; -9 sigma, error 0, NaN and error 0 on one axis do not


def _truth_frame():
    n = 60
    return pd.DataFrame({"unreliable_astrometry": ["True"] * 10 + ["False"] * 40 + [""] * 10, "pmra": np.r_[np.ones(55), np.full(5, NAN)], "pmra_error": 0.1, "pmdec": 1.0, "pmdec_error": 0.1,
                         "parallax": 0.0, "parallax_error": 0.1, "phot_g_mean_mag": np.r_[np.full(30, 16.0), np.full(30, 19.5)],
                         "astrometry_origin": ["all_source_astrometry"] * 50 + ["gaia_source_environment"] * 6 + ["nss_two_body_orbit"] * 4}).iloc[:n]


def test_the_truth_class_table_gives_the_not_false_share_overall_with_motion_with_evidence_by_origin_and_g():
    t = R.truthflag_table(_truth_frame())
    assert (t["all"]["n"], t["all"]["true"], t["all"]["false"], t["all"]["null"]) == (60, 10, 40, 10) and t["all"]["not_false"]["share"] == pytest.approx(20 / 60)
    assert t["pmra_finite"]["n"] == 55 and t["with_evidence"]["n"] == 55  # pm significance sqrt(2) / 0.1 = 14 sigma wherever pmra is finite
    assert sum(t["by_origin"][g]["n"] for g in (R.ORD, R.ENV, "other")) == 60 and t["by_origin"]["other"]["n"] == 4  # nss goes to 'other'
    assert t["by_g"]["<17"]["n"] == 30 and t["by_g"]["19-20"]["n"] == 30


def test_a_truth_class_table_without_the_flag_column_is_a_note():
    assert "note" in R.truthflag_table(pd.DataFrame({"pmra": [1.0]}))


# --- item 4: the qualification on stored tables ------------------------------------------------------------------------------------------------------------------------
def _tables(share_t2_star=0.01, n=300, share_dr3=0.005):
    """Stored-table structure of ``cstar5i.json`` for three classes and denominators A and B on a synthetic frame (``share_table`` itself builds it from flags)."""
    g = np.full(n, 12.25)
    out = {}
    for cls, share in (("STAR", share_t2_star), ("QSO", 0.01), ("GALAXY", 0.5)):
        f3 = np.zeros(n, dtype=bool)
        f3[: int(round(share_dr3 * n))] = True
        flags = {c: np.zeros(n, dtype=bool) for c in R.CAND_ALL}
        flags["T2"][: int(round(share * n))] = True
        sel = np.ones(n, dtype=bool)
        out[cls] = {"A": json.loads(json.dumps(R.share_table(flags, f3, sel, g))), "B": json.loads(json.dumps(R.share_table(flags, f3, sel, g)))}
    return out


def test_the_qualification_is_applied_to_every_listed_candidate_on_both_denominators_and_matches_qualify_itself():
    t = R.qualtest_tables(_tables(), ["T2", "T0"])
    assert set(t) == {"T2", "T0"} and set(t["T2"]["detail"]) == {"STAR_A", "STAR_B", "QSO_A", "QSO_B"}
    assert t["T2"]["detail"]["STAR_A"] == R.qualify(_tables()["STAR"]["A"], "T2") and t["T2"]["qualifies"] is True and t["T2"]["galaxy_share_denominator_A"] == pytest.approx(0.5)
    assert t["T0"]["qualifies"] is True  # T0 flags nothing in this synthetic table
    assert t["T2"]["n"]["GALAXY_A"] == 300


def test_one_failing_cell_fails_the_candidate_and_a_class_under_100_objects_does_not_qualify():
    bad = R.qualtest_tables(_tables(share_t2_star=0.05), ["T2"])["T2"]  # 5 % against DR3 0.5 % + 1 point
    assert bad["qualifies"] is False and bad["detail"]["STAR_A"]["qualifies"] is False and bad["detail"]["QSO_A"]["qualifies"] is True
    small = R.qualtest_tables(_tables(n=99), ["T2"])["T2"]
    assert small["qualifies"] is False and "not verifiable" in small["detail"]["STAR_A"]["reason"]


def test_the_qualtest_command_reads_only_the_candidates_that_were_run_and_adds_train_and_a_reference_selection(tmp_path):
    stored = {"candidates_run": {"in_selection": ["T0", "T2"], "dropped": ["T1", "T3", "T4"]}, "d1_train": {"info": {"n": 1}, "tables": _tables()}, "d1_test_report_only": {"info": {"n": 2}, "tables": _tables(share_t2_star=0.2)}}
    (tmp_path / "c.json").write_text(json.dumps(stored), encoding="utf-8")
    out = R.cmd_qualtest(type("A", (), {"cstar5i": tmp_path / "c.json"})())
    assert out["candidates"] == ["T0", "T2"] and set(out["test"]) == {"T0", "T2"} and set(out["train_for_comparison"]) == {"T0", "T2"}
    assert out["test"]["T2"]["qualifies"] is False and out["train_for_comparison"]["T2"]["qualifies"] is True
    assert out["predictions"]["P-5j-3_T2_qualifies_on_all_four_test_cells"]["right"] is False and out["selection_on_test_for_reference_only"]["selected"] in (None, "T0", "T2")


# --- item 5: the cone bootstrap ---------------------------------------------------------------------------------------------------------------------------------------
def _units(n_cones=6, per=400, seed=3, identical=False):
    rng = np.random.default_rng(seed)
    out = {}
    base = None
    for i in range(n_cones):
        g4, g3 = rng.uniform(12.0, 12.5, per), rng.uniform(12.0, 12.5, per)
        c4, c3 = rng.standard_normal(per) * F2(g4) * (1 + 0.3 * i), rng.standard_normal(per) * 0.004
        u = {"g4": g4, "c4": c4, "g3": g3, "c3": c3}
        base = base or u
        out[f"cone{i}"] = dict(base) if identical else u
    return out


def test_the_bootstrap_of_identical_cones_has_no_spread_and_equals_the_point_table():
    t = R.kboot_table(_units(identical=True), F2, _scatter3, n_boot=20, seed=1)
    b0 = t["bins"][int((12.0 - F.HOST5_EDGES[0]) / 0.5)]
    assert b0["judged_point"] and b0["k_p2_5"] == pytest.approx(b0["k_point"]) and b0["k_p97_5"] == pytest.approx(b0["k_point"]) and b0["share_draws_judged"] == 1.0


def test_the_bootstrap_is_reproducible_for_a_seed_changes_with_the_seed_and_has_the_requested_number_of_draws():
    u = _units()
    a, b = R.kboot_table(u, F2, _scatter3, n_boot=30, seed=7), R.kboot_table(u, F2, _scatter3, n_boot=30, seed=7)
    c = R.kboot_table(u, F2, _scatter3, n_boot=30, seed=8)
    assert a == b and a["n_draws"] == 30 and a["seed"] == 7 and a["n_cones"] == 6
    i = int((12.0 - F.HOST5_EDGES[0]) / 0.5)
    assert a["bins"][i]["k_p2_5"] != c["bins"][i]["k_p2_5"] and a["bins"][i]["n_draws_with_k"] > 0


def test_the_interval_of_a_bin_with_cone_to_cone_spread_is_wide_and_the_neighbours_overlap_flag_is_a_comparison_of_intervals():
    t = R.kboot_table(_units(), F2, _scatter3, n_boot=60, seed=2)
    i = int((12.0 - F.HOST5_EDGES[0]) / 0.5)
    b = t["bins"][i]
    assert b["k_p2_5"] < b["k_p97_5"] and b["k_p2_5"] <= b["k_p50"] <= b["k_p97_5"]
    nb = len(t["bins"])
    assert t["bins"][-1]["interval_overlaps_next"] is None and t["adjacent_pairs_judged"] <= nb - 1
    assert t["adjacent_pairs_overlapping"] == sum(1 for r in t["bins"] if r["interval_overlaps_next"])
    # bins that inherit their k from a judged neighbour share its point value: their intervals follow the neighbour
    inherited = [r for r in t["bins"] if not r["judged_point"] and r["k_point"] is not None]
    assert inherited and all(r["share_draws_judged"] < 1.0 for r in inherited)


def test_the_bootstrap_does_not_depend_on_the_order_the_cones_are_listed_in():
    u = _units()
    a = R.kboot_table(u, F2, _scatter3, n_boot=25, seed=5)
    b = R.kboot_table(dict(reversed(list(u.items()))), F2, _scatter3, n_boot=25, seed=5)
    assert a == b  # the cones are put in name order before the draws, so the same seed gives the same draws


def test_the_overlap_flag_is_true_for_touching_intervals_false_for_apart_ones_and_none_without_a_value(monkeypatch):
    nb = len(F.HOST5_EDGES) - 1
    ks = [1.0, 1.0, 2.0] + [None] * (nb - 3)
    monkeypatch.setattr(R, "t2_k_table", lambda *a, **k: [{"g_lo": float(F.HOST5_EDGES[j]), "g_hi": float(F.HOST5_EDGES[j + 1]), "n_dr4": 500, "n_dr3": 500, "judged": ks[j] is not None, "k": ks[j]} for j in range(nb)])
    t = R.kboot_table(_units(n_cones=3), F2, _scatter3, n_boot=5, seed=1)
    assert [r["interval_overlaps_next"] for r in t["bins"][:4]] == [True, False, None, None] and t["bins"][-1]["interval_overlaps_next"] is None
    assert t["adjacent_pairs_judged"] == 2 and t["adjacent_pairs_overlapping"] == 1 and t["bins"][3]["k_p2_5"] is None and t["bins"][3]["n_draws_with_k"] == 0


def test_every_draw_takes_as_many_cones_as_there_are_from_all_of_them_in_name_order_and_the_interval_is_the_95_percent_one(monkeypatch):
    calls = []

    def stub(g4, c4, predict4, g3, c3, scatter3, **kw):
        calls.append(np.asarray(g4, dtype=float).copy())
        return [{"g_lo": 8.0, "g_hi": 8.5, "n_dr4": 500, "n_dr3": 500, "judged": True, "k": float(len(calls) - 1), "first": float(g4[0])}]  # k = the index of the call (0 = the point table)

    monkeypatch.setattr(R, "t2_k_table", stub)
    m, n_cones, n_boot = 7, 6, 400
    units = {f"cone{i}": {"g4": np.full(m, 10.0 + i), "c4": np.zeros(m), "g3": np.full(m, 10.0 + i), "c3": np.zeros(m)} for i in range(n_cones)}
    t = R.kboot_table(units, F2, _scatter3, n_boot=n_boot, seed=11)
    assert len(calls) == n_boot + 1 and len(calls[0]) == m * n_cones  # the point table uses every cone once
    assert all(len(c) == m * n_cones for c in calls[1:])  # as many cones as there are in every draw
    drawn = {int(v) - 10 for c in calls[1:] for v in np.unique(c)}
    assert drawn == set(range(n_cones))  # every cone, the last one too, can be drawn; with replacement: some draws repeat a cone
    assert any(len(np.unique(c)) < n_cones for c in calls[1:])
    b = t["bins"][0]
    ref = np.arange(1, n_boot + 1, dtype=float)
    assert (b["k_p2_5"], b["k_p50"], b["k_p97_5"]) == pytest.approx(tuple(np.percentile(ref, [2.5, 50, 97.5]))) and b["k_mean"] == pytest.approx(ref.mean())
    # the same seed, the cones listed in another order: the same draws (the cones are put in name order first)
    calls.clear()
    first = R.kboot_table(units, F2, _scatter3, n_boot=20, seed=3)
    pooled_a = [c.copy() for c in calls]
    calls.clear()
    second = R.kboot_table(dict(reversed(list(units.items()))), F2, _scatter3, n_boot=20, seed=3)
    assert all(np.array_equal(x, y) for x, y in zip(pooled_a, calls)) and first == second


def test_the_kboot_command_defaults_are_the_pre_registered_1000_draws_and_seed_20261206():
    assert R.KBOOT_DRAWS == 1000 and R.KBOOT_SEED == 20261206


# --- item 6: the red end ----------------------------------------------------------------------------------------------------------------------------------------------
def _red_frame(n_per_bin=120):
    bins = [0.3, 0.65, 0.95, 1.3, 1.75, 2.5, 3.5]
    rows = []
    for j, bp in enumerate(bins):
        for i in range(n_per_bin):
            rows.append({"benchmark_id": f"s{j}_{i}", "truth_class": "STAR", "g4": 15.0, "c4": 0.0, "g3": 15.0, "c3": 0.0, "bp4": bp, "bp3": bp})
    rows.append({"benchmark_id": "q0", "truth_class": "QSO", "g4": 15.0, "c4": 9.0, "g3": 15.0, "c3": 9.0, "bp4": 3.5, "bp3": 3.5})
    return pd.DataFrame(rows)


def test_the_red_end_table_counts_the_flag_of_the_same_stars_per_colour_bin_for_dr3_and_dr4_t2_and_ignores_other_classes():
    f = _red_frame()
    huge = np.abs(F2(np.array([15.0]))[0]) * 100
    f.loc[(f["bp4"] == 3.5) & (f["truth_class"] == "STAR"), "c4"] = [huge] * 60 + [0.0] * 60  # half of the red stars flagged in DR4
    f.loc[(f["bp4"] == 3.5) & (f["truth_class"] == "STAR"), "c3"] = [_scatter3(15.0) * 100] * 12 + [0.0] * 108  # a tenth in DR3
    k_table = [{"g_lo": float(lo), "g_hi": float(lo + 0.5), "k": 5.0} for lo in F.HOST5_EDGES[:-1]]
    t = R.redend_tables(f, k_table, _scatter3, F2, {"dr4_colour": f["bp4"].to_numpy(), "dr3_colour": f["bp3"].to_numpy()})
    red = t["dr4_colour"]["A"][6]
    assert red["bprp"] == ">=3" and red["n"] == 120 and red["dr4_T2"]["k"] == 60 and red["dr3"]["k"] == 12 and red["ratio_dr4_over_dr3"] == pytest.approx(5.0) and red["dr4_minus_dr3"] == pytest.approx(0.4)
    assert all(r["dr3"]["k"] == 0 and r["dr4_T2"]["k"] == 0 for r in t["dr4_colour"]["A"][:6]) and t["dr4_colour"]["A"][6]["n"] == 120  # the QSO row is not counted
    assert [r["n"] for r in t["dr4_colour"]["A"]] == [120] * 7 + [0] and t["dr4_colour"]["A"][7]["bprp"] == "no colour"


def test_the_dr4_flag_is_t2_with_the_k_of_the_dr4_g_and_the_dr3_flag_reads_sigma_at_the_dr3_g():
    n = 120
    f = pd.DataFrame({"benchmark_id": [f"s{i}" for i in range(n)], "truth_class": "STAR", "g4": 19.0, "g3": 15.0, "bp4": 0.3, "bp3": 0.3})
    f["c4"] = 10.0 * F2(np.array([19.0]))[0]  # 10 sigma_F2: T0 (5 sigma) flags it, T2 with k = 20 does not
    f["c3"] = 6.0 * _scatter3(np.array([15.0]))[0]  # 6 sigma_Eq18 at the DR3 G of 15, but only 1.5 sigma at the DR4 G of 19
    k_table = [{"g_lo": float(lo), "g_hi": float(lo + 0.5), "k": 20.0} for lo in F.HOST5_EDGES[:-1]]
    row = R.redend_tables(f, k_table, _scatter3, F2, {"c": f["bp4"].to_numpy()})["c"]["A"][0]
    assert row["n"] == n and row["dr4_T2"]["k"] == 0 and row["dr3"]["k"] == n
    row_t2 = R.redend_tables(f, [{**r, "k": 5.0} for r in k_table], _scatter3, F2, {"c": f["bp4"].to_numpy()})["c"]["A"][0]
    assert row_t2["dr4_T2"]["k"] == n  # with k = 5 the same sources are flagged: the flag follows k, not a fixed 5


def test_the_two_denominators_and_the_two_colours_are_separate_and_a_small_cell_gives_counts_only():
    f2 = _red_frame(n_per_bin=100)
    f2.loc[f2["bp4"] == 0.3, "c3"] = np.nan  # B drops these stars, A keeps them
    k_table = [{"g_lo": float(lo), "g_hi": float(lo + 0.5), "k": 5.0} for lo in F.HOST5_EDGES[:-1]]
    t = R.redend_tables(f2, k_table, _scatter3, F2, {"dr4_colour": f2["bp4"].to_numpy(), "dr3_colour": np.where(f2["bp3"] == 0.65, np.nan, f2["bp3"])})
    assert t["dr4_colour"]["A"][0]["n"] == 100 and t["dr4_colour"]["B"][0]["n"] == 0  # denominator B needs a C* in both releases
    assert t["dr3_colour"]["A"][1]["n"] == 0 and t["dr3_colour"]["A"][7]["n"] == 100 and t["dr3_colour"]["A"][7]["bprp"] == "no colour"  # a missing DR3 colour: its own row
    small = R.redend_tables(_red_frame(n_per_bin=99), k_table, _scatter3, F2, {"dr4_colour": _red_frame(n_per_bin=99)["bp4"].to_numpy()})
    assert small["dr4_colour"]["A"][0]["dr3"]["share"] is None and small["dr4_colour"]["A"][0]["dr4_minus_dr3"] is None and small["dr4_colour"]["A"][0]["dr3"]["note"] == "n<100"


# --- the commands on synthetic folders ----------------------------------------------------------------------------------------------------------------------------------
def _state_entry(rows):
    return {"ra": 10.0, "dec": 20.0, "radius_arcmin": 5.0, "tag": "t", "group": "g", "DR3": {"release": "DR3", "attempts": 1, "ok": True, "rows": rows}, "DR4": {"release": "DR4", "attempts": 1, "ok": True, "rows": rows}}


def _write_d3(root, regions):
    state = {}
    for name, df in regions.items():
        d = root / name / "dr4"
        d.mkdir(parents=True, exist_ok=True)
        df.to_csv(d / "gaia_dr3_ra10.0_dec20.0.csv", index=False)
        state[name] = _state_entry(len(df))
    (root / "collection_state.json").write_text(json.dumps({"regions": state}), encoding="utf-8")


def _region(n, origin="all_source_astrometry", flag="False", motion=True, g=16.0):
    pm = np.ones(n) if motion else np.full(n, NAN)
    return pd.DataFrame({"astrometry_origin": origin, "unreliable_astrometry": flag, "pmra": pm, "pmdec": pm, "parallax": pm, "parallax_error": 0.1, "pmra_error": 0.1, "pmdec_error": 0.1,
                         "phot_g_mean_mag": g, "bp_rp": 1.0})


def test_denscomp2_picks_the_new_controls_by_the_rule_and_keeps_the_old_ones_with_their_crowded_field_rows(tmp_path):
    regs = {n: _region(40) for n in ("sb_m82", "sfr_onc", "sfr_m8", "sb_ngc253", "smc_wing", "ctl_low", "ctl_mid", "ctl_cf")}
    regs["lmc_bar"] = pd.concat([_region(30), _region(10, origin="crowded_field_source")], ignore_index=True)
    regs["smc_bar"] = pd.concat([_region(30), _region(10, origin="crowded_field_source")], ignore_index=True)
    regs["ctl_cf"] = pd.concat([_region(30), _region(10, origin="crowded_field_source")], ignore_index=True)
    regs["gc_omegacen"] = _region(40)
    _write_d3(tmp_path, regs)
    dens = pd.DataFrame({"name": ["sb_m82", "sfr_onc", "sfr_m8", "sb_ngc253", "smc_wing", "ctl_low", "ctl_mid", "ctl_cf", "lmc_bar", "smc_bar", "gc_omegacen"],
                         "rho3": [9e4] * 5 + [1.0e5, 1.5e5, 1.1e5, 1.3e6, 1.1e6, 1.0e6], "rho4": 1.0, "gaia_dr3_rows_stored_2026_10_24": 100, "is_gc": [False] * 10 + [True]})
    dens.to_csv(tmp_path / "density_regions.csv", index=False)
    out = R.cmd_denscomp2(type("A", (), {"d3": tmp_path, "density_regions": tmp_path / "density_regions.csv"})())
    assert out["new_controls"] == ["ctl_low", "ctl_mid"] and out["crowded_field_rows_of_candidates"]["ctl_cf"] == 10 and out["crowded_field_rows_of_candidates"]["lmc_bar"] == 10
    assert "gc_omegacen" not in out["crowded_field_rows_of_candidates"]
    kinds = {n: r["kind"] for n, r in out["regions"].items()}
    assert kinds["lmc_bar"] == kinds["smc_bar"] == "control_cf_mixed" and kinds["ctl_low"] == kinds["ctl_mid"] == "control_cf0" and kinds["sfr_onc"] == "new_crossing" and len(kinds) == 9
    assert out["regions"]["lmc_bar"]["origin_group"]["crowded_field_source"]["k"] == 10 and out["regions"]["ctl_low"]["proxy_params"]["all"]["5/6-param"]["k"] == 40


def test_flagcross_counts_a_synthetic_d1_to_d4_and_writes_the_per_region_csv_with_the_named_and_top_regions(tmp_path, monkeypatch):
    regs = {"quiet": _region(60), "nullish": _region(60, flag=""), "sfr_onc": pd.concat([_region(10), _region(50, flag="")], ignore_index=True), "ctl_a": _region(60), "ctl_b": _region(60)}
    d3 = tmp_path / "d3"
    d3.mkdir()
    _write_d3(d3, regs)
    d2 = tmp_path / "d2"
    d2.mkdir()
    _write_d3(d2, {"c0": _region(50), "c1": _region(50, flag="True")})
    pd.DataFrame({"name": list(regs)}).to_csv(tmp_path / "regions.csv", index=False)
    pd.DataFrame({"name": ["c0", "c1"]}).to_csv(tmp_path / "split.csv", index=False)
    pd.DataFrame({"name": ["sfr_onc", "ctl_a", "ctl_b"], "rho3": [9e4, 1.0e5, 1.1e5], "rho4": 1.0, "gaia_dr3_rows_stored_2026_10_24": 1, "is_gc": False}).to_csv(tmp_path / "density_regions.csv", index=False)
    _region(80, flag="True").to_csv(tmp_path / "d1.csv", index=False)
    monkeypatch.setattr(F, "read_final_d4", lambda p: (_region(70, motion=False, flag=""), {"stub": True}))
    out_dir = tmp_path / "out"
    out_dir.mkdir()
    a = type("A", (), {"d1": tmp_path / "d1.csv", "d2": d2, "split": tmp_path / "split.csv", "d3": d3, "regions": tmp_path / "regions.csv", "density_regions": tmp_path / "density_regions.csv",
                       "d4_tarball": tmp_path / "x.tar.gz", "out": out_dir})()
    out = R.cmd_flagcross(a)
    rows = pd.read_csv(out_dir / "flagcross_by_region.csv")
    assert len(rows) == 5 and rows.set_index("region").loc["nullish", "n_ord_motion_flag_null"] == 60
    assert out["d1"]["cells"]["all_origins"]["motion"]["true"] == 80 and out["d4"]["cells"]["all_origins"]["no_motion"]["null"] == 70 and out["d2"]["n_rows"] == 100
    assert out["d3"]["n_rows"] == 300 and set(out["d3_regions_named_and_top_null"]["named_regions"]) >= {"sfr_onc", "ctl_a", "ctl_b"}
    assert out["d3_regions_named_and_top_null"]["top_by_n_ord_motion_flag_null"][:2] == ["nullish", "sfr_onc"]
    listed = {r["region"] for r in out["d3_regions_named_and_top_null"]["rows"]}
    assert "nullish" in listed and "sfr_onc" in listed and "ctl_a" in listed  # a top region that is not named is listed too
    assert out["predictions"]["P-5j-1_majority_of_ordinary_null_flags_have_pmra"]["right"] is True


def test_redend_command_puts_each_releases_colour_on_the_right_star_by_benchmark_id(tmp_path, monkeypatch):
    monkeypatch.setattr(F, "_train_lookup", lambda: (lambda i: "train" if int(i[1:]) % 4 else "test"))
    d1, dr3 = _d1_for_redend()
    d1.to_csv(tmp_path / "d1.csv", index=False)
    dr3.rename(columns={"phot_bp_rp_excess_factor": "E(BP/RP)"}).sample(frac=1.0, random_state=1).to_csv(tmp_path / "d3.csv", index=False)  # a shuffled DR3 file: the match is by id, not by row
    (tmp_path / "sigma.json").write_text(json.dumps({"fit": {"shape": "F2", "params": {"a": 0.0039, "b": 0.0004, "c": 1.03}}}), encoding="utf-8")
    k_table = [{"g_lo": float(lo), "g_hi": float(lo + 0.5), "k": 5.0} for lo in F.HOST5_EDGES[:-1]]
    (tmp_path / "c.json").write_text(json.dumps({"t2_k_table": k_table}), encoding="utf-8")
    out = R.cmd_redend(type("A", (), {"d1": tmp_path / "d1.csv", "d1_dr3": tmp_path / "d3.csv", "sigma": tmp_path / "sigma.json", "cstar5i": tmp_path / "c.json"})())
    star = d1[(d1["truth_class"] == "STAR") & d1["benchmark_id"].map(lambda i: int(i[1:]) % 4 != 0)]
    edges = [0.5, 0.8, 1.1, 1.5, 2.0, 3.0]
    exp4 = np.bincount(np.digitize(star["bp_rp"].to_numpy(), edges), minlength=7)
    d3s = dr3.set_index("benchmark_id").loc[star["benchmark_id"], "bp_rp"].to_numpy()
    exp3 = np.bincount(np.digitize(d3s[np.isfinite(d3s)], edges), minlength=7)
    t = out["tables"]
    assert [r["n"] for r in t["dr4_colour"]["A"][:7]] == exp4.tolist() and t["dr4_colour"]["A"][7]["n"] == 0
    assert [r["n"] for r in t["dr3_colour"]["A"][:7]] == exp3.tolist() and t["dr3_colour"]["A"][7]["n"] == int((~np.isfinite(d3s)).sum()) == 1
    assert exp4.tolist() != exp3.tolist()  # the two colours really differ: a swapped alignment would show
    assert out["info"]["n_matched_both_3_classes"] > 0 and out["predictions"]["P-5j-5_red_end_dr4_T2_share_at_least_twice_dr3"]["bin"]["bprp"] == ">=3"


def _d1_for_redend(n=900):
    rng = np.random.default_rng(4)
    tc = np.array(["STAR", "QSO", "GALAXY"] * (n // 3))
    g = rng.uniform(15, 20.5, len(tc))
    cyc4 = np.array([0.3, 0.65, 0.95, 1.3, 1.75, 2.5, 3.5])
    ids = [f"B{i:05d}" for i in range(len(tc))]
    d1 = pd.DataFrame({"benchmark_id": ids, "truth_class": tc, "phot_g_mean_mag": g, "phot_bp_rp_excess_factor_corr": rng.standard_normal(len(tc)) * F2(g), "bp_rp": cyc4[np.arange(len(tc)) % 7],
                       "astrometry_origin": "all_source_astrometry"})
    bp3 = cyc4[(np.arange(len(tc)) * 3 + 1) % 7]  # another colour for the same object
    dr3 = pd.DataFrame({"benchmark_id": ids, "phot_g_mean_mag": g, "bp_rp": bp3, "phot_bp_rp_excess_factor": 1.2})
    dr3.loc[6, "bp_rp"] = np.nan  # a train STAR (id 6 = 3 * 2, 6 % 4 = 2) without a DR3 colour
    return d1, dr3


def test_the_new_commands_are_registered_with_a_note_and_a_help_text(capsys):
    new = {"denscomp2", "flagcross", "truthflag", "qualtest", "kboot", "redend"}
    assert new <= set(R.COMMANDS) and set(R.COMMANDS) == set(R.NOTES)
    for name in new:
        sys.argv = ["fix_dr4_reports.py", name, "--help"]
        with pytest.raises(SystemExit) as e:
            R.main()
        assert e.value.code == 0
    capsys.readouterr()
    assert "5j" in R.NOTES["flagcross"] and "ADDENDUM 5j" in R.NOTES["denscomp2"]
