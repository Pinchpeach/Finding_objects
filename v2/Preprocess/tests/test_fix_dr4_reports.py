"""The ten post-hoc report-only analyses of ADDENDUM 5g supplement (``fix_dr4_reports.py``) on synthetic data.

Each test pins one rule of the definitions (committed before any value was computed) to a computation: the matching radius, the missing proper-motion correction, the standardised
ratio, the 'n<30' rule, the [lo, hi) bands, the zero-versus-NULL colour count, the star retention that adds up to the C8 number.  No stored value is read here.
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

RNG = np.random.default_rng(11)


# --- small helpers -------------------------------------------------------------------------------------------------------------------------------------------------
def test_band_edges_are_lower_inclusive_and_open_ended_and_nan_is_its_own_label():
    g = np.array([16.999, 17.0, 17.999, 18.0, 20.999, 21.0, 25.0, np.nan])
    got = R.band_labels(g, R.FILL_G_BINS).tolist()
    assert got == ["<17", "17-18", "17-18", "18-19", "20-21", ">=21", ">=21", "G none"]
    assert R.band_names(R.FILL_G_BINS) == ["<17", "17-18", "18-19", "19-20", "20-21", ">=21"]


def test_a_share_on_fewer_than_30_is_not_printed_but_keeps_its_counts():
    a, b = R.share_cell(3, 29), R.share_cell(3, 30)
    assert a == {"k": 3, "n": 29, "share": None, "note": "n<30"}
    assert b["share"] == pytest.approx(0.1) and b["note"] == ""


def test_origin_groups_put_empty_and_unknown_values_in_other_and_all_nss_products_together():
    o = pd.Series(["all_source_astrometry", "gaia_source_environment", "nss_two_body_orbit", "nss_acceleration_astro", "crowded_field_source", None, "", "something_new"])
    assert R.orig_group(o).tolist() == ["all_source_astrometry", "gaia_source_environment", "nss", "nss", "crowded_field_source", "other", "other", "other"]


# --- 3. matching and the environment-source comparison -----------------------------------------------------------------------------------------------------------------
def test_matching_takes_the_nearest_inside_the_radius_and_nothing_outside_it():
    ra2, dec2 = np.array([10.0, 10.0 + 0.4 / 3600, 10.0 + 0.9 / 3600]), np.zeros(3)
    j = R.match_nearest([10.0 + 0.45 / 3600, 10.0 + 5 / 3600], [0.0, 0.0], ra2, dec2, 0.5)
    assert j.tolist() == [1, -1]  # 0.05 arcsec from source 1, nothing within 0.5 arcsec of the second
    assert R.match_nearest([10.0 + 0.45 / 3600], [0.0], ra2, dec2, 1.0).tolist() == [1]  # the 1 arcsec sensitivity radius gives the same nearest one


def test_matching_works_across_ra_zero_and_ignores_nan_positions():
    j = R.match_nearest([359.99999, np.nan], [0.0, 0.0], [0.00001, 5.0], [0.0, 0.0], 0.5)
    assert j.tolist() == [0, -1]  # 0.00002 deg = 0.07 arcsec apart across the RA wrap; the NaN source has no match
    assert R.match_nearest([1.0], [1.0], [], [], 1.0).tolist() == [-1]


def test_no_proper_motion_correction_is_made_and_the_offset_count_says_how_far_that_can_matter():
    # a DR4 source that moved 1 arcsec/yr * 1.5 yr from its DR3 position matches at 1.5 arcsec only if the radius allows; it does not at 1.0 arcsec
    d3 = pd.DataFrame({"ra": [10.0], "dec": [0.0], "ruwe": [2.0]})
    d4 = pd.DataFrame({"ra": [10.0 + 1.5 / 3600], "dec": [0.0], "phot_g_mean_mag": [15.0], "astrometry_origin": [R.ENV], "pmra": [1000.0], "pmdec": [0.0]})
    assert (R.env_cone_rows(d3, d4, 1.0)["d3_row"] == -1).all()
    r = R.env_cone_rows(d3, d4, 2.0)
    assert r["d3_row"].tolist() == [0] and r["pm_offset_arcsec"].iloc[0] == pytest.approx(1.5)  # 1000 mas/yr x 1.5 yr = 1.5 arcsec


def _cone(n_env=40, n_ctrl=60, env_above=20, ctrl_above=10, unmatched_env=5, g=15.0):
    """One synthetic cone: DR3 sources on a grid (RUWE above 1.4 for the first ``*_above`` of each group), DR4 environment and ordinary sources sitting on them, some environment sources without a DR3 partner."""
    n3 = n_env + n_ctrl
    ra3 = 10.0 + np.arange(n3) * (20.0 / 3600.0)  # 20 arcsec apart
    ruwe = np.full(n3, 1.0)
    ruwe[:env_above] = 2.0
    ruwe[n_env:n_env + ctrl_above] = 2.0
    d3 = pd.DataFrame({"ra": ra3, "dec": 0.0, "ruwe": ruwe})
    d4 = pd.DataFrame({"ra": np.r_[ra3[:n_env], ra3[n_env:], 11.0 + np.arange(unmatched_env) * (20.0 / 3600.0)], "dec": 0.0,
                       "phot_g_mean_mag": g, "astrometry_origin": [R.ENV] * n_env + [R.ORD] * n_ctrl + [R.ENV] * unmatched_env, "pmra": 0.0, "pmdec": 0.0})
    return d3, d4


def test_unmatched_sources_are_counted_apart_and_the_denominator_is_the_matched_ones_with_a_ruwe():
    d3, d4 = _cone()
    rows = R.env_cone_rows(d3, d4, 0.5)
    s = R.env_ruwe_summary(rows)
    e = s["env"]
    assert (e["n_sources"], e["n_matched"], e["n_unmatched"]) == (45, 40, 5)
    assert e["ruwe_exceed"]["k"] == 20 and e["ruwe_exceed"]["n"] == 40 and e["ruwe_exceed"]["share"] == pytest.approx(0.5)
    assert s["ctrl"]["ruwe_exceed"]["share"] == pytest.approx(10 / 60)


def test_the_standardised_ratio_is_the_environment_share_over_the_control_share_in_the_same_g_bins():
    d3, d4 = _cone()
    s = R.env_ruwe_summary(R.env_cone_rows(d3, d4, 0.5))["standardised"]
    assert s["ratio"] == pytest.approx(0.5 / (10 / 60)) and s["note"] == ""
    # a control with fewer than 30 sources in the only bin used leaves the bin out: no ratio
    d3b, d4b = _cone(n_ctrl=25, ctrl_above=5)
    sb = R.env_ruwe_summary(R.env_cone_rows(d3b, d4b, 0.5))["standardised"]
    assert sb["ratio"] is None and sb["bins_used"] == [] and "14-16" in sb["bins_left_out"]  # the empty G bins are left out as well
    # an environment with fewer than 30 matched sources: 'n<30'
    d3c, d4c = _cone(n_env=20, env_above=10, unmatched_env=0)
    assert R.env_ruwe_summary(R.env_cone_rows(d3c, d4c, 0.5))["standardised"]["note"] == "n<30"


def test_standardisation_removes_the_effect_of_a_different_g_distribution():
    # control: RUWE above 1.4 for 10 % at G < 14 and 50 % at G 14-16; environment: all faint (G 14-16) with 50 % above -> ratio 1, not 50/30
    rows = pd.DataFrame({"cls": ["ctrl"] * 100 + ["ctrl"] * 100 + ["env"] * 40, "g": [13.0] * 100 + [15.0] * 100 + [15.0] * 40, "d3_row": 0,
                         "ruwe3": [2.0] * 10 + [1.0] * 90 + [2.0] * 50 + [1.0] * 50 + [2.0] * 20 + [1.0] * 20, "pm_offset_arcsec": np.nan})
    st = R.env_ruwe_summary(rows)["standardised"]
    assert st["ratio"] == pytest.approx(1.0) and st["bins_used"] == ["14-16"]


def test_predictions_are_scored_from_the_ratios_with_the_pre_registered_comparisons():
    cones = []
    for layer, env_above in (("|b|=5", 20), ("|b|=11", 20), ("|b|=25", 30), ("|b|=45", 30)):
        d3, d4 = _cone(env_above=env_above)
        cones.append((f"c{layer}", "A", layer, d3, d4))
    rep = R.env_ruwe_report(cones, 0.5)
    pr = rep["predictions"]
    assert pr["ratio_high"] > pr["ratio_low"] and pr["P-env2_high_gt_low"] is True
    assert pr["P-env1_ratio_ge_2"] is (pr["ratio_all"] >= 2.0)
    assert set(rep["by_layer"]) == {"|b|=5", "|b|=11", "|b|=25", "|b|=45"} and set(rep["by_split"]) == {"A"}


# --- 1. layer drop -------------------------------------------------------------------------------------------------------------------------------------------------
def _stars(n_per_bin, scale, offset=0.0):
    g = np.repeat(np.arange(11.25, 20.5, 0.5), n_per_bin)
    sig = (0.004 + 0.0004 * np.exp(1.03 * (g - 15.0))) * scale
    return pd.DataFrame({"G": g, "cstar": RNG.normal(offset, 1.0, len(g)) * sig})


def test_dropping_a_layer_removes_exactly_its_cones_and_the_variants_differ_as_defined(monkeypatch):
    monkeypatch.setattr(F, "dr3_reference_share", lambda frames: {"share_3sigma": 0.96, "share_1sigma": 0.7, "n": 1, "n_stars": 1})  # the DR3 reference is not what this test is about
    layers = {"a5": "|b|=5", "a11": "|b|=11", "a25": "|b|=25", "b5": "|b|=5", "b11": "|b|=11", "b25": "|b|=25"}
    cones = {n: _stars(20, 3.0 if layer == "|b|=5" else 1.0) for n, layer in layers.items()}  # the |b| = 5 layer is three times as wide
    ca, cb = {n: cones[n] for n in ("a5", "a11", "a25")}, {n: cones[n] for n in ("b5", "b11", "b25")}
    fit = F.fit_shape(DG_bins(pd.concat(ca.values(), ignore_index=True)), "F2")
    out = R.layer_drop(ca, cb, {n: layers[n] for n in ca}, {n: layers[n] for n in cb}, {}, fit)
    assert out["layers"] == ["|b|=5", "|b|=11", "|b|=25"] and out["report_only"]
    v = out["variants"]["|b|=5"]
    assert (v["n_cones_a"], v["n_cones_b"], v["n_cones_a_removed"], v["n_cones_b_removed"]) == (2, 2, 1, 1)
    assert v["V1_fit_unchanged"]["fit_params"] == fit["params"]  # the fit of V1 is the given one
    assert v["V2_refit_without_layer"]["fit_params"] != fit["params"]  # V2 refits on A without the wide layer
    assert "adopted" not in v["V1_fit_unchanged"] and "reason" not in v["V2_refit_without_layer"]  # nothing is adopted here
    # without the wide layer the fit of V2 describes the remaining stars: sigma_bin / sigma_fit near 1 in the well-filled bins
    ratios = [b["ratio"] for b in v["V2_refit_without_layer"]["per_bin"] if b["counted"]]
    assert np.nanmedian(ratios) == pytest.approx(1.0, abs=0.15)
    assert v["V2_refit_without_layer"]["median_z_of_remaining_layers"].keys() == {"|b|=11", "|b|=25"}


def DG_bins(stars):  # noqa: N802  (a test shorthand)
    import decide_dr4_gaia as DG

    return DG.scatter_bins(stars)


# --- 2. D1 parallax ------------------------------------------------------------------------------------------------------------------------------------------------
def _qso(n=300):
    g = RNG.uniform(15.5, 20.5, n)
    err = 0.02 + 0.01 * (g - 15.0)
    return pd.DataFrame({"benchmark_id": np.arange(n), "phot_g_mean_mag": g, "parallax": RNG.normal(0.0, 1.0, n) * err, "parallax_error": err,
                         "tentative_parallax_bias": np.where(RNG.random(n) < 0.6, RNG.normal(-0.02, 0.01, n), np.nan), "astrometry_origin": "all_source_astrometry",
                         "subclass": "BROADLINE"})


def test_d1_parallax_is_split_by_the_presence_of_the_tentative_bias_and_the_top_weights_are_those_of_the_17_18_bin():
    q = _qso()
    out = R.d1_parallax_descriptive(q)
    x, e = R.corrected_parallax(q)
    has = np.isfinite(q["tentative_parallax_bias"].to_numpy(float))
    w = 1.0 / e**2
    assert out["weighted_mean"]["all"]["mean"] == pytest.approx(np.sum(w * x) / w.sum())
    assert out["weighted_mean"]["with_tentative_bias"]["mean"] == pytest.approx(np.sum(w[has] * x[has]) / w[has].sum())
    assert out["weighted_mean"]["without_tentative_bias"]["n"] == int((~has).sum())
    sel = (q["phot_g_mean_mag"] >= 17) & (q["phot_g_mean_mag"] < 18)
    top = out["bin_17_18"]["top_weights"]
    assert len(top) == 10 and out["bin_17_18"]["n"] == int(sel.sum())
    expect = q[sel].assign(w=w[sel.to_numpy()]).sort_values("w", ascending=False).head(10)["benchmark_id"].tolist()
    assert [t["benchmark_id"] for t in top] == expect
    assert out["bin_17_18"]["top_weight_share_sum"] == pytest.approx(sum(t["weight_share"] for t in top))
    rest = sel.to_numpy() & ~q["benchmark_id"].isin(expect).to_numpy()
    assert out["bin_17_18"]["weighted_mean_without_top"]["mean"] == pytest.approx(np.sum(w[rest] * x[rest]) / w[rest].sum())
    assert out["unweighted_median"]["all"]["median"] == pytest.approx(np.median(x))
    assert set(out["unweighted_median"]["by_g_bin"]) == {"<17", "17-18", "18-19", "19-20", "20-21"}


def test_the_null_bias_objects_get_the_null_shift_of_section_3_5():
    q = pd.DataFrame({"parallax": [0.0, 0.0], "parallax_error": [0.1, 0.1], "tentative_parallax_bias": [-0.02, np.nan]})
    x, _ = R.corrected_parallax(q)
    assert x[0] == pytest.approx(0.02) and x[1] == pytest.approx(0.046)


# --- 4. secondary-source motion ------------------------------------------------------------------------------------------------------------------------------------
def _crf(n_env, n_ord, env_scale=1.0):
    n = n_env + n_ord
    return pd.DataFrame({"astrometry_origin": [R.ENV] * n_env + [R.ORD] * n_ord, "phot_g_mean_mag": 18.5, "pmra_error": 0.1, "pmdec_error": 0.1, "parallax_error": 0.1,
                         "pmra": RNG.normal(0, 1, n) * 0.1 * np.r_[np.full(n_env, env_scale), np.ones(n_ord)], "pmdec": RNG.normal(0, 1, n) * 0.1 * np.r_[np.full(n_env, env_scale), np.ones(n_ord)],
                         "parallax": RNG.normal(0, 1, n) * 0.1, "tentative_parallax_bias": np.nan})


def test_environment_quasars_are_compared_only_when_there_are_30_and_in_the_same_g_bin():
    few = R.secondary_motion_d4(_crf(29, 500))
    assert few["computed"] is False and few["note"].startswith("n<30") and few["counts_by_origin_group"][R.ENV] == 29
    d = _crf(60, 800, env_scale=2.0)
    out = R.secondary_motion_d4(d)
    assert out["computed"] and out["all_g"]["env"]["w_pmra"] > 1.6 * out["all_g"]["ordinary"]["w_pmra"]  # twice as wide residuals are seen
    cell = out["by_g_bin"]["18-19"]
    assert cell["env_n"] == 60 and cell["ordinary_n"] == 800 and "w_pmra" in cell["env"]
    assert out["by_g_bin"]["<17"]["env"] == {"note": "n<30"}


def test_the_significance_summary_counts_the_share_above_10_sigma():
    df = pd.DataFrame({"pmra": [0.0] * 40 + [5.0] * 10, "pmdec": 0.0, "pmra_error": 0.1, "pmdec_error": 0.1, "parallax": 0.0, "parallax_error": 0.1})
    s = R.significance_summary(df)
    assert s["pm"]["share_gt_10"]["k"] == 10 and s["pm"]["n"] == 50 and s["pm"]["median"] == pytest.approx(0.0)
    assert R.significance_summary(df.head(20))["note"] == "n<30"


# --- 5. fill ratios and colour missing -----------------------------------------------------------------------------------------------------------------------------
def test_fill_ratios_tell_a_zero_colour_from_a_missing_one_and_report_which_columns_exist_at_all():
    n = 100
    df = pd.DataFrame({"astrometry_origin": [R.ORD] * 60 + [R.ENV] * 30 + [None] * 10, "ruwe": [1.0] * 60 + [np.nan] * 30 + [np.nan] * 10, "astrometric_gof_al": 1.0,
                       "bp_rp": [0.5] * 60 + [np.nan] * 20 + [0.0] * 10 + [np.nan] * 10, "phot_bp_mean_mag": 18.0, "phot_rp_mean_mag": 17.0, "phot_g_mean_mag": 17.5})
    out = R.fill_ratios(df)
    assert out["columns_present"]["ruwe"] and not out["columns_present"]["ipd_frac_multi_peak"] and not out["columns_present"]["colour_origin"]
    env = out["by_origin"][R.ENV]
    assert env["n"] == 30 and env["ruwe"]["k"] == 0 and env["bp_rp"]["k"] == 10 and env["bp_rp_exactly_zero"] == 10  # 10 zeros are filled values, 20 are missing
    assert out["by_origin"]["(none)"]["n"] == 10 and out["by_origin"]["(none)"]["bp_rp"]["note"] == "n<30"
    assert out["by_origin"][R.ORD]["ruwe"]["share"] == 1.0


def test_colour_missing_by_origin_and_g_uses_the_half_open_bands_and_marks_small_cells():
    g = np.r_[np.full(40, 16.5), np.full(40, 17.0), np.full(10, 21.0), np.full(5, np.nan)]
    df = pd.DataFrame({"astrometry_origin": R.ORD, "phot_g_mean_mag": g, "bp_rp": np.r_[np.full(40, 0.4), np.full(40, np.nan), np.full(10, np.nan), np.full(5, np.nan)]})
    t = R.colour_missing_table(df)[R.ORD]
    assert t["<17"]["k"] == 0 and t["<17"]["n"] == 40 and t["<17"]["share"] == 0.0
    assert t["17-18"]["k"] == 40 and t["17-18"]["n"] == 40  # exactly 17.0 belongs to 17-18, not to <17
    assert t[">=21"] == {"k": 10, "n": 10, "share": None, "note": "n<30"} and t["G none"]["n"] == 5 and t["18-19"]["n"] == 0


# --- 7-9. widths by origin, matched GALAXY, retention --------------------------------------------------------------------------------------------------------------
def test_widths_by_origin_need_200_objects_and_use_the_g_below_21_sample():
    n = 400
    df = pd.DataFrame({"astrometry_origin": [R.ORD] * 300 + [R.ENV] * 60 + ["crowded_field_source"] * 40, "phot_g_mean_mag": 19.0, "pmra": RNG.normal(0, 1.1, n), "pmra_error": 1.0,
                       "pmdec": RNG.normal(0, 1.1, n), "pmdec_error": 1.0})
    out = R.width_by_group(df)
    assert out[R.ORD]["n_g_lt_21"] == 300 and out[R.ORD]["mean_width"] == pytest.approx(1.1, abs=0.15)
    assert out[R.ENV] == {"n_rows": 60, "n_g_lt_21": 60, "note": "n<200"} and out["nss"]["n_rows"] == 0 and out["crowded_field_source"]["note"] == "n<200"


def _matched(n=600):
    tc = RNG.choice(["STAR", "GALAXY", "QSO"], n, p=[0.5, 0.25, 0.25])
    g = RNG.uniform(15, 22, n)
    mov = (tc == "STAR") & (RNG.random(n) < 0.7)
    pm = np.where(mov, RNG.uniform(1, 30, n), RNG.normal(0, 0.1, n))
    base = {"phot_g_mean_mag": g, "pmra": pm, "pmdec": 0.0, "pmra_error": 0.2, "pmdec_error": 0.2, "parallax": RNG.normal(0, 0.1, n), "parallax_error": 0.1}
    d4 = pd.DataFrame({**base, "benchmark_id": np.arange(n), "truth_class": tc, "unreliable_astrometry": RNG.choice(["True", "False"], n, p=[0.2, 0.8]), "tentative_parallax_bias": np.nan})
    d3 = pd.DataFrame({**base, "benchmark_id": np.arange(n), "pmra": pm * RNG.normal(1.0, 0.05, n), "phot_g_mean_mag": g + RNG.normal(0, 0.1, n)})
    return d4, d3


def test_the_star_retention_per_band_adds_up_to_the_c8_number_of_the_chosen_candidate():
    d4, d3 = _matched()
    k = 1.1
    shift4 = np.full(len(d4), 0.046)
    c8 = F.choose_c8(d4, d3, d4["truth_class"].to_numpy(), k=k, shift4=shift4)
    out = R.retention_by_band(d4, d3, k, shift4)
    for cand in ("0: gate", "0+1: gate + k"):
        row = c8["table"][c8["table"]["candidate"] == cand].iloc[0]
        assert out[cand]["total"]["dr4_triggers"] == row["star_triggers"] and out[cand]["total"]["dr3_triggers"] == row["star_triggers_dr3"]
        assert out[cand]["total"]["retention"] == pytest.approx(row["retention"])
        assert sum(b["dr4_triggers"] for b in out[cand]["bands"].values()) == row["star_triggers"]


def test_the_dr3_side_of_the_retention_uses_the_dr3_zero_point_and_the_dr4_side_its_own_shift():
    one = pd.DataFrame({"truth_class": ["STAR"], "phot_g_mean_mag": [18.5], "pmra": [0.0], "pmdec": [0.0], "pmra_error": [0.2], "pmdec_error": [0.2], "parallax": [0.99], "parallax_error": [0.1],
                        "unreliable_astrometry": ["False"], "tentative_parallax_bias": [np.nan]})
    out = R.retention_by_band(one, one, 1.1, np.array([0.0]))["0: gate"]["bands"]["18-19"]
    assert out["dr3_triggers"] == 1 and out["dr4_triggers"] == 0  # (0.99 + 0.017) / 0.1 = 10.07 sigma in DR3, 0.99 / 0.1 = 9.9 sigma in DR4 without a shift


def test_a_band_with_fewer_than_30_dr3_triggers_gives_the_counts_and_no_ratio():
    d4, d3 = _matched(120)
    out = R.retention_by_band(d4, d3, 1.1, np.full(len(d4), 0.046))
    for b in out["0: gate"]["bands"].values():
        assert (b["retention"] is None) == (b["dr3_triggers"] < 30) and (b["note"] == "n<30") == (b["dr3_triggers"] < 30)


def test_matched_galaxy_counts_by_the_dr4_g_and_keeps_the_dr3_g_for_reference():
    d4 = pd.DataFrame({"truth_class": ["GALAXY"] * 6 + ["STAR"], "phot_g_mean_mag": [19.9, 20.0, 20.5, 21.0, 22.0, np.nan, 20.5]})
    d3 = pd.DataFrame({"phot_g_mean_mag": [20.1, 19.9, 20.4, 21.5, 21.9, 20.2, 20.5]})
    out = R.galaxy_g20(d4, d3)
    assert out["n_matched_galaxy"] == 6 and out["dr4_g_ge_20"] == 4 and out["dr4_g_20_to_21"] == 2 and out["dr4_g_ge_21"] == 2 and out["dr4_g_missing"] == 1
    assert out["dr3_g_ge_20"] == 5 and out["both_g_ge_20"] == 3


# --- 6. the density ratio and the command line ---------------------------------------------------------------------------------------------------------------------
def test_every_command_has_a_help_text_and_a_note_for_run_info(capsys):
    assert set(R.COMMANDS) == set(R.NOTES) and len(R.COMMANDS) == 26  # 9 of supplement 1, cstar5i of ADDENDUM 5i, 5 of supplement 2, 6 of ADDENDUM 5j, newtag of ADDENDUM 5k, paramscheck of ADDENDUM 5l, nssmissing + bgs + bprpmap of ADDENDUM 5m
    for name in R.COMMANDS:
        sys.argv = ["fix_dr4_reports.py", name, "--help"]
        with pytest.raises(SystemExit) as e:
            R.main()
        assert e.value.code == 0
    capsys.readouterr()


def test_the_json_writer_accepts_the_result_dicts(tmp_path):
    R._write_all(tmp_path, "x.json", {"a": np.float64(1.5), "b": [np.int64(2)], "c": float("nan")})
    assert json.loads((tmp_path / "x.json").read_text())["b"] == [2]
