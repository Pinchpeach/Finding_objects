"""ADDENDUM 5i (``cstar5i``) and ADDENDUM 5g supplement 2 (``ext_plx``, ``unrel``, ``denscomp``, ``plxtail``, ``ruwefate``) of ``fix_dr4_reports.py`` on synthetic data.

Each test pins one rule of the definitions (committed in 76e2ab3, before any value was computed) to a computation: the five candidate thresholds and the set inclusion T3 in T0 and T1, the
sigma_sys of section 27.6 of the research-direction session and its A/B control, the quantile of T2, the two denominators, the pooled and per-bin qualification rules and the tie order of the
selection, the BP-RP bands of R1, the machine-chosen control regions, the strict 0.3 mas and 1.158488 limits, the state precedence of the RUWE fate table.  No stored value is read here.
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
import decide_dr4_gaia as DG  # noqa: E402
import fix_dr4_reports as R  # noqa: E402
import fix_dr4_values as F  # noqa: E402

RNG = np.random.default_rng(5)


def _scatter3(x):
    import gaia_assumptions as GA

    return GA.for_release("DR3").cstar_scatter(np.asarray(x, dtype=float))


F2 = F.predict_from_fit({"shape": "F2", "params": {"a": 0.0039, "b": 0.0004, "c": 1.03}})


# --- sigma_sys (T4) and its control ---------------------------------------------------------------------------------------------------------------------------------
def _stars(per_bin: dict[float, int], med: dict[float, float]) -> pd.DataFrame:
    rows = []
    for g0, n in per_bin.items():
        rows.append(pd.DataFrame({"G": np.full(n, g0 + 0.25), "cstar": np.full(n, med[g0])}))
    return pd.concat(rows, ignore_index=True)


def test_sigma_sys_is_the_rms_about_zero_of_the_bin_medians_of_bins_with_200_stars_each_bin_the_same_weight():
    s = _stars({12.0: 300, 13.0: 199, 14.0: 250, 15.0: 5000}, {12.0: 0.003, 13.0: 9.0, 14.0: -0.004, 15.0: 0.001})
    r = R.sigma_sys(s)
    assert r["n_bins_used"] == 3  # 199 stars is not enough; 5,000 stars weigh as much as 250
    assert r["value"] == pytest.approx(np.sqrt((0.003**2 + 0.004**2 + 0.001**2) / 3))
    shares = [b["share_of_sum_squares"] for b in r["bins"] if b["used"]]
    assert sum(shares) == pytest.approx(1.0) and shares[1] == pytest.approx(0.004**2 / (0.003**2 + 0.004**2 + 0.001**2))
    assert all(b["share_of_sum_squares"] is None for b in r["bins"] if not b["used"])


def test_sigma_sys_has_no_value_without_a_bin_of_200_and_the_median_is_not_subtracted():
    assert R.sigma_sys(_stars({12.0: 100}, {12.0: 0.01}))["value"] is None
    r = R.sigma_sys(_stars({12.0: 300, 13.0: 300}, {12.0: 0.01, 13.0: 0.01}))
    assert r["value"] == pytest.approx(0.01)  # a constant offset stays: the value is the rms about 0, not the scatter


def test_the_a_b_control_drops_t4_above_a_factor_of_two_and_when_one_half_has_no_value():
    mk = lambda v: {"value": v}  # noqa: E731
    assert R.sigma_sys_check(mk(0.004), mk(0.008))["t4_candidate"] is True  # exactly 2: kept
    assert R.sigma_sys_check(mk(0.004), mk(0.00801))["t4_candidate"] is False
    assert R.sigma_sys_check(mk(0.008), mk(0.003))["t4_candidate"] is False  # the order of A and B does not matter
    assert R.sigma_sys_check(mk(0.004), mk(None))["t4_candidate"] is False and R.sigma_sys_check(mk(0.0), mk(0.004))["t4_candidate"] is False


# --- the five candidate thresholds ------------------------------------------------------------------------------------------------------------------------------------
def _sky(n=4000, seed=3):
    rng = np.random.default_rng(seed)
    g = rng.uniform(11, 21, n)
    f2, e18 = F2(g), _scatter3(g)
    c = rng.standard_normal(n) * np.maximum(f2, e18) * 3.0
    return g, c, f2, e18


def test_t3_is_inside_t0_and_t1_and_t4_inside_t0_and_the_flags_follow_their_formulas():
    g, c, f2, e18 = _sky()
    fl = R.candidate_flags(g, c, f2, e18, 0.006, np.full(len(g), 3.0))
    assert not (fl["T3"] & ~(fl["T0"] & fl["T1"])).any() and (fl["T3"] == (fl["T0"] & fl["T1"])).all()  # max(a, b) < |C*| exactly when both a and b are
    assert not (fl["T4"] & ~fl["T0"]).any()  # sqrt(f2^2 + s^2) >= f2
    assert (fl["T0"] == (np.abs(c) / f2 > 5)).all() and (fl["T1"] == (np.abs(c) > 5 * e18)).all()
    assert (fl["T4"] == (np.abs(c) > 5 * np.sqrt(f2**2 + 0.006**2))).all() and (fl["T2"] == (np.abs(c) / f2 > 3.0)).all()
    assert fl["T0"].any() and fl["T1"].any() and fl["T3"].any()


def test_t4_with_sigma_sys_zero_is_t0_and_the_exact_5_sigma_is_not_a_flag_and_nothing_is_subtracted():
    g = np.full(4, 15.0)
    f2, e18 = np.full(4, 0.25), np.full(4, 0.25)  # exact binary fractions: 1.25 / 0.25 is exactly 5
    c = np.array([1.25, 1.2500001, -1.2500001, 0.0])
    fl = R.candidate_flags(g, c, f2, e18, 0.0)
    assert fl["T0"].tolist() == [False, True, True, False] and fl["T1"].tolist() == fl["T0"].tolist() and fl["T3"].tolist() == fl["T0"].tolist() and fl["T4"].tolist() == fl["T0"].tolist()
    shifted = R.candidate_flags(g, c - 1.25, f2, e18, 0.0)  # subtracting a constant changes the flags: no median or offset is removed inside the function
    assert shifted["T0"].tolist() != fl["T0"].tolist()
    assert R.candidate_flags(g, c, f2, e18, 0.25)["T4"].tolist() == [False, False, False, False]  # sqrt(0.25^2 + 0.25^2) * 5 = 1.77


def test_a_source_without_g_cstar_or_a_positive_sigma_is_never_flagged_and_unrun_candidates_are_all_false():
    g = np.array([np.nan, 15.0, 15.0, 15.0])
    f2, e18 = np.array([0.01, 0.01, np.nan, 0.0]), np.full(4, 0.01)
    c = np.array([1.0, np.nan, 1.0, 1.0])
    fl = R.candidate_flags(g, c, f2, e18, None, None)
    assert not any(v.any() for v in fl.values())


def test_dr3_flag_reads_sigma_eq18_at_the_dr3_g_and_needs_a_cstar():
    g3 = np.array([15.0, 15.0, np.nan, 15.0])
    s = float(_scatter3([15.0])[0])
    c3 = np.array([5.01 * s, 5.0 * s * 0.999, 9.0, np.nan])
    assert R.dr3_flag(g3, c3, _scatter3).tolist() == [True, False, False, False]


# --- T2: k(G) -------------------------------------------------------------------------------------------------------------------------------------------------------
def test_t2_k_is_the_one_minus_dr3_share_quantile_of_the_dr4_ratio_in_judged_bins_and_the_nearest_judged_bin_elsewhere():
    rng = np.random.default_rng(1)
    g4 = np.concatenate([rng.uniform(14.0, 14.5, 500), rng.uniform(15.0, 15.5, 500), rng.uniform(16.5, 17.0, 50)])
    c4 = rng.standard_normal(len(g4)) * F2(g4)
    g3 = np.concatenate([rng.uniform(14.0, 14.5, 500), rng.uniform(15.0, 15.5, 500), rng.uniform(16.5, 17.0, 500)])
    s3 = _scatter3(g3)
    c3 = rng.standard_normal(len(g3)) * s3 * 1.6  # a visible DR3 flag share
    t = R.t2_k_table(g4, c4, F2, g3, c3, _scatter3)
    row = {r["g_lo"]: r for r in t}
    share14 = float((np.abs(c3[(g3 >= 14.0) & (g3 < 14.5)]) > 5 * _scatter3(g3[(g3 >= 14.0) & (g3 < 14.5)])).mean())
    sel = (g4 >= 14.0) & (g4 < 14.5)
    assert row[14.0]["judged"] and row[14.0]["k"] == pytest.approx(np.quantile(np.abs(c4[sel]) / F2(g4[sel]), 1.0 - share14))
    assert not row[16.5]["judged"] and row[16.5]["k"] == row[15.0]["k"] and row[16.5]["k_from_bin"] == 15.0  # 50 DR4 sources: the nearest judged bin (15.0-15.5) is used
    assert not row[8.0]["judged"] and row[8.0]["k"] == row[14.0]["k"]  # the brightest bin takes the nearest judged one, not the faintest
    mid = row[14.5]  # equally far from 14.0-14.5 and 15.0-15.5 (centres 14.25 and 15.25 are 0.5 and 0.5 away): the brighter one
    assert not mid["judged"] and mid["k_from_bin"] == 14.0


def test_t2_has_no_k_when_no_bin_is_judged_and_k_of_g_clamps_to_the_ends():
    t = R.t2_k_table(np.array([15.0] * 10), np.zeros(10), F2, np.array([15.0] * 10), np.zeros(10), _scatter3)
    assert all(r["k"] is None for r in t)
    tab = [{"g_lo": 8.0 + 0.5 * i, "g_hi": 8.5 + 0.5 * i, "k": float(i)} for i in range(26)]
    got = R.k_of_g(tab, [7.0, 8.0, 8.49, 8.5, 20.99, 30.0, np.nan])
    assert got[:6].tolist() == [0.0, 0.0, 0.0, 1.0, 25.0, 25.0] and np.isnan(got[6])


# --- shares, qualification, selection ------------------------------------------------------------------------------------------------------------------------------
def _flags(n, k_by_cand: dict[str, int]):
    return {c: np.arange(n) < k_by_cand.get(c, 0) for c in R.CAND_ALL}


def _table(n, k3, k_by_cand, g=None):
    g = np.full(n, 15.2) if g is None else g
    f3 = np.arange(n) < k3
    return R.share_table(_flags(n, k_by_cand), f3, np.ones(n, dtype=bool), g)


def test_the_pooled_rule_is_dr3_share_plus_one_point_inclusive():
    t = _table(1000, 100, {"T0": 110, "T1": 111})  # DR3 10.0 %: 11.0 % is exactly +1 point, 11.1 % is not
    assert R.qualify(t, "T0")["pooled_ok"] is True and R.qualify(t, "T1")["pooled_ok"] is False


def test_the_bin_rule_is_the_larger_of_twice_dr3_and_dr3_plus_two_points_and_bins_under_100_are_not_judged():
    t = _table(1000, 10, {"T0": 20, "T1": 12})  # DR3 1 %: the limit is max(2 %, 3 %) = 3 %; the pooled limit is 2 %: T0 (2.0 %) passes both, T1 passes both
    assert R.qualify(t, "T0")["qualifies"] and R.qualify(t, "T1")["qualifies"]
    t = _table(1000, 50, {"T0": 60, "T1": 90})  # DR3 5 %: bin limit max(10 %, 7 %) = 10 %: T1 9 % passes the bin but fails the pooled +1 point (6 %)
    assert R.qualify(t, "T0")["qualifies"] and not R.qualify(t, "T1")["qualifies"]
    g = np.concatenate([np.full(120, 15.2), np.full(880, 16.2)])  # 120 objects in the first bin, all flagged by T0; the second bin is the rest
    f = {c: np.zeros(1000, dtype=bool) for c in R.CAND_ALL}
    f["T0"][:60] = True  # 50 % of the 120 in the first bin, 6 % overall
    tab = R.share_table(f, np.zeros(1000, dtype=bool), np.ones(1000, dtype=bool), g)
    q = R.qualify(tab, "T0")
    assert not q["bins_ok"] and q["bins_failing"][0]["g_lo"] == 15.0 and q["judged_bins"] == 2
    g2 = np.concatenate([np.full(60, 15.2), np.full(940, 16.2)])  # the bad bin has only 60 objects: it is counted but not judged
    tab = R.share_table(f, np.zeros(1000, dtype=bool), np.ones(1000, dtype=bool), g2)
    assert R.qualify(tab, "T0")["judged_bins"] == 1


def test_a_class_under_100_objects_or_without_any_judged_bin_does_not_qualify():
    assert R.qualify(_table(99, 0, {}), "T0")["qualifies"] is False and "not verifiable" in R.qualify(_table(99, 0, {}), "T0")["reason"]
    g = np.linspace(8, 20.9, 300)  # spread so that no 0.5 mag bin holds 100 objects
    t = R.share_table(_flags(300, {}), np.zeros(300, dtype=bool), np.ones(300, dtype=bool), g)
    q = R.qualify(t, "T0")
    assert q["judged_bins"] == 0 and q["qualifies"] is False and "no bin" in q["reason"]  # reading chosen before any value: uncertain = not passed


def _results(star, qso, gal, star_b=None, qso_b=None):
    return {"STAR": {"A": star, "B": star_b or star}, "QSO": {"A": qso, "B": qso_b or qso}, "GALAXY": {"A": gal, "B": gal}}


def test_selection_needs_both_denominators_takes_the_largest_galaxy_share_and_breaks_a_one_point_tie_in_the_fixed_order():
    ok = _table(1000, 50, {"T0": 52, "T1": 52, "T3": 52, "T4": 52, "T2": 52})
    bad = _table(1000, 50, {"T0": 200, "T1": 52, "T3": 52, "T4": 52, "T2": 52})  # T0 fails the pooled rule in the B denominator only
    gal = _table(1000, 50, {"T0": 700, "T1": 300, "T3": 295, "T4": 290, "T2": 500})
    sel = R.select_candidate(_results(ok, ok, gal, star_b=bad), R.CAND_ALL)
    assert "T0" not in sel["qualified"] and set(sel["qualified"]) == {"T1", "T2", "T3", "T4"}
    assert sel["selected"] == "T2"  # largest GALAXY share (50 %) among the qualified; T3/T1/T4 are 20+ points lower
    gal2 = _table(1000, 50, {"T0": 300, "T1": 305, "T3": 300, "T4": 305, "T2": 100})
    sel2 = R.select_candidate(_results(ok, ok, gal2), R.CAND_ALL)
    assert sel2["within_1pp_of_best"] == ["T0", "T1", "T3", "T4"] and sel2["selected"] == "T3"  # T3 -> T1 -> T0 -> T4 -> T2
    sel3 = R.select_candidate(_results(ok, ok, gal2), ("T0", "T4"))
    assert sel3["selected"] == "T0"


def test_no_qualified_candidate_leaves_dr4_cstar_off():
    bad = _table(1000, 50, {c: 300 for c in R.CAND_ALL})
    sel = R.select_candidate(_results(bad, bad, bad), R.CAND_ALL)
    assert sel["selected"] is None and sel["qualified"] == [] and "stays off" in sel["reason"]


def test_the_wilson_interval_and_the_outside_bin_count_are_reported():
    t = _table(1000, 50, {"T0": 52}, g=np.concatenate([np.full(900, 15.2), np.full(100, 25.0)]))
    assert t["n_outside_bins"] == 100 and t["candidates"]["T0"]["wilson95"][0] < 0.052 < t["candidates"]["T0"]["wilson95"][1]


# --- R1: C* median per BP-RP bin, R2: the column check --------------------------------------------------------------------------------------------------------------
def test_bprp_bands_are_lower_inclusive_cells_under_100_stars_give_no_median_and_the_g_11_18_column_is_separate():
    n = 120
    bprp = np.array([0.49, 0.5, 0.79, 0.8, 2.99, 3.0, 5.0, np.nan] * 15)
    stars = pd.DataFrame({"G": np.where(np.arange(len(bprp)) % 2 == 0, 12.0, 19.0), "cstar": np.arange(len(bprp)) * 0.001, "bp_rp": bprp})
    t = {r["bprp"]: r for r in R.bprp_table(stars, min_n=10)}
    assert [r for r in t] == ["<0.5", "0.5-0.8", "0.8-1.1", "1.1-1.5", "1.5-2", "2-3", ">=3", "no colour"]
    assert t["<0.5"]["all_g"]["n"] == 15 and t["0.5-0.8"]["all_g"]["n"] == 30 and t[">=3"]["all_g"]["n"] == 30 and t["no colour"]["all_g"]["n"] == 15  # 0.5 and 3.0 sit in the upper band
    assert t["1.1-1.5"]["all_g"]["n"] == 0 and t["1.1-1.5"]["all_g"]["median"] is None
    t100 = {r["bprp"]: r for r in R.bprp_table(stars)}  # default minimum 100: every cell here is under it
    assert all(r["all_g"]["median"] is None and r["all_g"]["note"] == "n<100" for r in t100.values()) and n == 120


def test_r1_difference_is_the_reddest_minus_the_bluest_bin_with_enough_stars():
    rows = [{"bprp": "<0.5", "all_g": {"median": None}}, {"bprp": "0.5-0.8", "all_g": {"median": 0.001}}, {"bprp": "0.8-1.1", "all_g": {"median": 0.004}},
            {"bprp": "1.1-1.5", "all_g": {"median": -0.012}}, {"bprp": ">=3", "all_g": {"median": None}}, {"bprp": "no colour", "all_g": {"median": 5.0}}]
    d = R.r1_difference(rows)
    assert d["bluest"] == "0.5-0.8" and d["reddest"] == "1.1-1.5" and d["difference"] == pytest.approx(-0.013) and d["abs_gt_0p01"] is True
    assert R.r1_difference(rows[:2])["difference"] is None


def test_the_isolated_clean_sample_of_r1_has_the_same_g_and_cstar_rows_as_the_fit_sample_and_adds_the_colour():
    rng = np.random.default_rng(2)
    n = 300
    ra = 10.0 + (np.arange(n) % 20) * 10.0 / 3600
    dec = 20.0 + (np.arange(n) // 20) * 10.0 / 3600
    df = pd.DataFrame({"ra": ra, "dec": dec, "phot_g_mean_mag": rng.uniform(12, 20, n), "ruwe": rng.uniform(0.9, 1.6, n), "astrometry_origin": rng.choice(["", "nss_two_body_orbit", "all_source_astrometry"], n),
                       "cstar_udf_dr4arg": rng.normal(0, 0.01, n), "bp_rp": rng.uniform(0, 3, n)})
    df.loc[5, "ra"] = df.loc[4, "ra"] + 1.0 / 3600  # a close pair: neither is isolated
    mine = R.clean_isolated(df, df["cstar_udf_dr4arg"].to_numpy())
    ref = DG.scatter_sample([df])
    assert len(mine) == len(ref) > 100 and np.array_equal(mine["G"].to_numpy(), ref["G"].to_numpy()) and np.array_equal(mine["cstar"].to_numpy(), ref["cstar"].to_numpy())
    assert mine["bp_rp"].notna().all() and set(mine.columns) == {"G", "cstar", "bp_rp"}


def test_the_column_check_reports_the_missing_blended_transits_column_as_no_data(tmp_path):
    (tmp_path / "dr4.csv").write_text("source_id,phot_bp_n_obs\n1,10\n")
    (tmp_path / "dr3.csv").write_text("benchmark_id,o_BPmag,NBPblend\n1,10,2\n")
    r = R.column_check(tmp_path / "dr4.csv", tmp_path / "dr3.csv")
    assert r["dr4_select_star"]["phot_bp_n_obs"] is True and r["dr4_select_star"]["phot_bp_n_blended_transits"] is False and r["dr3_features"]["NBPblend"] is True
    assert r["result"].startswith("no data")
    (tmp_path / "dr4b.csv").write_text("source_id,phot_bp_n_obs,phot_bp_n_blended_transits\n1,10,1\n")
    assert "NOT computed" in R.column_check(tmp_path / "dr4b.csv", tmp_path / "dr3.csv")["result"]
    assert R.column_check(None, None)["dr4_select_star"]["file"] is None


# --- the D1 frame, the denominators, V2 -----------------------------------------------------------------------------------------------------------------------------------
def _d1(n=900, seed=8):
    rng = np.random.default_rng(seed)
    tc = np.array(["STAR", "QSO", "GALAXY"] * (n // 3))
    g = rng.uniform(15, 20.5, len(tc))
    c4 = rng.standard_normal(len(tc)) * F2(g) * 2.0
    d1 = pd.DataFrame({"benchmark_id": [f"B{i:05d}" for i in range(len(tc))], "truth_class": tc, "phot_g_mean_mag": g, "phot_bp_rp_excess_factor_corr": c4,
                       "astrometry_origin": rng.choice(["all_source_astrometry", "gaia_source_environment", "crowded_field_source"], len(tc), p=[0.8, 0.15, 0.05])})
    d1.loc[3, "phot_bp_rp_excess_factor_corr"] = np.nan  # a train STAR without DR4 C*: not a flag, outside denominator B
    dr3 = pd.DataFrame({"benchmark_id": d1["benchmark_id"], "phot_g_mean_mag": g + rng.normal(0, 0.05, len(tc)), "bp_rp": 1.0,
                        "phot_bp_rp_excess_factor": 1.2 + rng.standard_normal(len(tc)) * 0.02})
    dr3.loc[6, "bp_rp"] = np.nan  # a train STAR without DR3 C*
    return d1, dr3


@pytest.fixture
def train_all(monkeypatch):
    # ``d1["benchmark_id"].map(_train_lookup())`` maps element-wise: ids whose number is a multiple of 4 are the test split
    monkeypatch.setattr(F, "_train_lookup", lambda: (lambda i: "train" if int(i[1:]) % 4 else "test"))


def test_the_d1_frame_pairs_the_two_releases_by_benchmark_id_with_dr3_cstar_from_the_excess_factor(train_all):
    d1, dr3 = _d1()
    frame, info = R.d1_cstar_frame(d1, dr3, "train")
    assert info["n_matched_both_3_classes"] == len(frame) and set(frame["truth_class"]) == {"STAR", "QSO", "GALAXY"}
    row = frame[frame["benchmark_id"] == "B00002"].iloc[0]
    d3row = dr3[dr3["benchmark_id"] == "B00002"].iloc[0]
    assert row["c3"] == pytest.approx(F.cstar_dr3(pd.DataFrame({"bp_rp": [1.0], "phot_bp_rp_excess_factor": [d3row["phot_bp_rp_excess_factor"]]}))[0])
    assert row["g3"] == pytest.approx(d3row["phot_g_mean_mag"]) and row["g4"] == pytest.approx(d1[d1["benchmark_id"] == "B00002"].iloc[0]["phot_g_mean_mag"])
    test_frame, _ = R.d1_cstar_frame(d1, dr3, "test")
    assert set(test_frame["benchmark_id"]).isdisjoint(set(frame["benchmark_id"])) and len(test_frame) + len(frame) == len(d1)  # the splits do not overlap and together are all of D1
    assert all(int(i[1:]) % 4 for i in frame["benchmark_id"]) and not any(int(i[1:]) % 4 for i in test_frame["benchmark_id"])


def test_denominator_a_counts_a_missing_cstar_as_not_flagged_and_b_leaves_the_object_out(train_all):
    d1, dr3 = _d1()
    frame, _ = R.d1_cstar_frame(d1, dr3, "train")
    t = R.d1_candidate_tables(frame, F2, _scatter3, 0.006, None)
    star = t["tables"]["STAR"]
    n_star = int((frame["truth_class"] == "STAR").sum())
    assert star["A"]["n"] == n_star
    both = (np.isfinite(frame["c3"]) & np.isfinite(frame["c4"]) & (frame["truth_class"] == "STAR")).sum()
    assert star["B"]["n"] == both == n_star - 2 and star["n_missing_cstar"]["either"] == 2 and star["n_missing_cstar"]["dr4"] == 1 and star["n_missing_cstar"]["dr3"] == 1
    assert star["A"]["candidates"]["T0"]["k"] >= star["B"]["candidates"]["T0"]["k"] - 0  # a missing C* adds no flags: A and B have the same flags, A only has more objects
    assert star["A"]["candidates"]["T0"]["k"] == star["B"]["candidates"]["T0"]["k"]
    assert t["flags"]["T2"].sum() == 0 and t["flags"]["T4"].sum() > 0  # T2 without a k table is not run
    og = star["by_origin_denominator_A"]
    assert sum(og[g]["n"] for g in og) == n_star  # the three groups add up to the class
    n_other = int(((frame["truth_class"] == "STAR") & ~frame["origin"].isin([R.ORD, R.ENV])).sum())
    assert n_other > 0 and og["other"]["n"] == n_other  # crowded_field_source and nss rows are in 'other', not lost


def test_the_class_tables_hold_only_the_three_truth_classes(train_all):
    d1, dr3 = _d1()
    d1.loc[2, "truth_class"] = "OTHER"
    frame, _ = R.d1_cstar_frame(d1, dr3, "train")
    assert set(frame["truth_class"]) <= set(R.CLASSES_5I)


def test_v2_pooled_shares_and_the_prediction_scoring_are_computed_from_the_flags(train_all):
    d1, dr3 = _d1()
    frame, _ = R.d1_cstar_frame(d1, dr3, "train")
    g = frame["g4"].to_numpy(float)
    f2, e18 = F2(g), _scatter3(g)
    flags = R.candidate_flags(g, frame["c4"].to_numpy(float), f2, e18, 0.006)
    ps = R.pooled_share(frame, flags)
    assert ps["pooled"]["n"] == len(frame) and ps["pooled"]["T3"] <= min(ps["pooled"]["T0"], ps["pooled"]["T1"] if "T1" in ps["pooled"] else 1.0)
    assert ps["STAR"]["n"] + ps["QSO"]["n"] + ps["GALAXY"]["n"] == len(frame)


def test_predictions_are_scored_with_the_pre_registered_comparisons():
    ok = _table(1000, 50, {"T0": 200, "T1": 52, "T3": 52, "T4": 90, "T2": 52}, g=np.concatenate([np.full(500, 15.2), np.full(500, 20.2)]))
    res = _results(ok, ok, ok)
    sel = R.select_candidate(res, R.CAND_ALL)
    r1 = {h: {"dr4": {"abs_gt_0p01": True, "difference": 0.02}} for h in ("A", "B")}
    v = {"V1": {"pooled": {"T0": 0.20, "T3": 0.05, "T4": 0.09}}, "V2": {"pooled": {"T0": 0.30, "T3": 0.06, "T4": 0.10}}}
    p = R.predictions_5i(res, sel, {"A": {"value": 0.005}}, {"t4_candidate": True}, r1, v)
    assert p["P-5i-1_T3_qualifies_STAR_QSO"] is True and p["P-5i-2_T0_does_not_qualify"] is True
    assert p["P-5i-3_STAR_G_gt_20_T1_share_gt_T3_share"]["right"] is False  # T1 and T3 have the same counts here
    assert p["P-5i-4_sigma_sys_0p003_to_0p010"]["right"] is True and p["P-5i-4_T4_between_T3_and_T0_pooled_share"]["right"] is True
    assert p["P-5i-5_R1_red_minus_blue_gt_0p01"]["right"] == "both" and p["P-5i-6_V2_change_smaller_in_T3_than_T0"]["right"] is True
    r1["B"]["dr4"]["abs_gt_0p01"] = False
    assert R.predictions_5i(res, sel, {"A": {"value": 0.02}}, {"t4_candidate": False}, r1, v)["P-5i-5_R1_red_minus_blue_gt_0p01"]["right"] == "half"


# --- boundaries pinned after the mutation check (a changed constant or a flipped comparison must fail a test) --------------------------------------------------------------
def test_the_bin_limit_is_dr3_plus_exactly_two_points_inclusive_and_never_below_twice_dr3():
    one = np.full(1000, 15.2)
    f = lambda k: {c: (np.arange(1000) < k if c == "T0" else np.zeros(1000, dtype=bool)) for c in R.CAND_ALL}  # noqa: E731
    z = np.zeros(1000, dtype=bool)
    assert R.qualify(R.share_table(f(20), z, np.ones(1000, dtype=bool), one), "T0")["bins_ok"] is True  # DR3 0 %, DR4 2.0 %: on the limit
    assert R.qualify(R.share_table(f(25), z, np.ones(1000, dtype=bool), one), "T0")["bins_ok"] is False  # 2.5 % is above DR3 + 2 points
    f3 = np.arange(1000) < 100  # DR3 10 %: the limit is max(20 %, 12 %) = 20 %, so 15 % passes the bin rule (the pooled rule is a different test)
    assert R.qualify(R.share_table(f(150), f3, np.ones(1000, dtype=bool), one), "T0")["bins_ok"] is True
    assert R.qualify(R.share_table(f(201), f3, np.ones(1000, dtype=bool), one), "T0")["bins_ok"] is False


def test_a_bin_with_exactly_100_objects_is_judged():
    g = np.concatenate([np.full(100, 15.2), np.full(900, 16.2)])
    f = {c: np.zeros(1000, dtype=bool) for c in R.CAND_ALL}
    f["T0"][:50] = True  # half of the 100 objects of the first bin
    q = R.qualify(R.share_table(f, np.zeros(1000, dtype=bool), np.ones(1000, dtype=bool), g), "T0")
    assert q["judged_bins"] == 2 and q["bins_ok"] is False


def test_the_galaxy_share_of_denominator_a_chooses_and_a_candidate_must_pass_every_class_and_denominator():
    ok = _table(1000, 50, {"T0": 52, "T1": 52, "T3": 52, "T4": 52, "T2": 52})
    bad = _table(1000, 50, {"T0": 200, "T1": 52, "T3": 52, "T4": 52, "T2": 52})  # T0 fails the pooled rule
    gal_a = _table(1000, 50, {"T0": 100, "T1": 400, "T3": 100, "T4": 100, "T2": 100})
    gal_b = _table(1000, 50, {"T0": 100, "T1": 100, "T3": 400, "T4": 100, "T2": 100})
    res = {"STAR": {"A": ok, "B": ok}, "QSO": {"A": ok, "B": ok}, "GALAXY": {"A": gal_a, "B": gal_b}}
    assert R.select_candidate(res, R.CAND_ALL)["selected"] == "T1"  # the GALAXY share counts under A, not under B
    for star_a, star_b, qso_a, qso_b in ((bad, ok, ok, ok), (ok, bad, ok, ok), (ok, ok, bad, ok), (ok, ok, ok, bad)):
        r = {"STAR": {"A": star_a, "B": star_b}, "QSO": {"A": qso_a, "B": qso_b}, "GALAXY": {"A": gal_a, "B": gal_b}}
        assert "T0" not in R.select_candidate(r, R.CAND_ALL)["qualified"]


def test_the_tie_window_is_one_point_and_the_order_is_t3_t1_t0_t4_t2():
    ok = _table(1000, 50, {"T0": 52, "T1": 52, "T3": 52, "T4": 52, "T2": 52})
    apart = _table(1000, 50, {"T0": 100, "T1": 315, "T3": 300, "T4": 100, "T2": 100})  # T1 is 1.5 points above T3: no tie, T1 wins
    assert R.select_candidate(_results(ok, ok, apart), R.CAND_ALL)["selected"] == "T1"
    close = _table(1000, 50, {"T0": 100, "T1": 309, "T3": 300, "T4": 100, "T2": 100})  # 0.9 points: a tie, T3 first
    assert R.select_candidate(_results(ok, ok, close), R.CAND_ALL)["selected"] == "T3"
    same = _table(1000, 50, {c: 200 for c in R.CAND_ALL})
    assert R.select_candidate(_results(ok, ok, same), ("T0", "T1"))["selected"] == "T1" and R.select_candidate(_results(ok, ok, same), ("T4", "T2"))["selected"] == "T4"
    assert R.select_candidate(_results(ok, ok, same), ("T2", "T0"))["selected"] == "T0"


def test_t2_flags_only_a_ratio_strictly_above_k_and_the_dr3_flag_needs_a_positive_sigma():
    g = np.full(1, 15.0)
    fl = R.candidate_flags(g, np.array([1.25]), np.array([0.25]), np.array([0.25]), None, np.array([5.0]))  # exact binary fractions: |C*| / sigma_F2 = 5.0 = k
    assert not fl["T2"][0]
    assert R.candidate_flags(g, np.array([1.2501]), np.array([0.25]), np.array([0.25]), None, np.array([5.0]))["T2"][0]
    zero = lambda x: np.zeros_like(np.asarray(x, dtype=float))  # noqa: E731
    assert R.dr3_flag(np.array([15.0]), np.array([0.001]), zero).tolist() == [False]


def test_the_dr3_flag_of_the_d1_tables_reads_sigma_at_the_dr3_g_not_the_dr4_g(train_all):
    s12, s19 = float(_scatter3([12.0])[0]), float(_scatter3([19.0])[0])
    assert s12 < s19
    frame = pd.DataFrame({"benchmark_id": ["B00001"], "truth_class": ["STAR"], "g4": [19.0], "c4": [0.0], "g3": [12.0], "c3": [5.5 * s12], "origin": [R.ORD]})
    t = R.d1_candidate_tables(frame, F2, _scatter3, 0.006, None)
    assert t["tables"]["STAR"]["A"]["dr3"]["k"] == 1  # 5.5 sigma at G = 12 (DR3); at the DR4 G of 19 it would be under 5 sigma


def test_r1_g_column_includes_g_11_and_leaves_out_g_18():
    stars = pd.DataFrame({"G": [11.0, 17.99, 18.0, 18.5], "cstar": [0.0, 0.0, 0.0, 0.0], "bp_rp": [1.0] * 4})
    row = {r["bprp"]: r for r in R.bprp_table(stars, min_n=1)}["0.8-1.1"]
    assert row["all_g"]["n"] == 4 and row["g_11_18"]["n"] == 2


def test_the_sigma_sys_prediction_is_inclusive_at_both_ends_and_p_5i_3_follows_the_t1_t3_order():
    ok = _table(1000, 50, {"T0": 200, "T1": 52, "T3": 52, "T4": 90, "T2": 52}, g=np.concatenate([np.full(500, 15.2), np.full(500, 20.2)]))
    res = _results(ok, ok, ok)
    sel = R.select_candidate(res, R.CAND_ALL)
    r1 = {h: {"dr4": {"abs_gt_0p01": True, "difference": 0.02}} for h in ("A", "B")}
    v = {"V1": {"pooled": {"T0": 0.20, "T3": 0.05, "T4": 0.09}}, "V2": {"pooled": {"T0": 0.30, "T3": 0.06, "T4": 0.10}}}
    for val, right in ((0.003, True), (0.010, True), (0.0029, False), (0.0101, False)):
        assert R.predictions_5i(res, sel, {"A": {"value": val}}, {"t4_candidate": True}, r1, v)["P-5i-4_sigma_sys_0p003_to_0p010"]["right"] is right
    t1_high = _table(1000, 50, {"T0": 200, "T1": 120, "T3": 60, "T4": 90, "T2": 52}, g=np.concatenate([np.full(500, 20.2), np.full(500, 15.2)]))  # the flagged rows (the first ones) are the faint ones
    res2 = _results(t1_high, t1_high, t1_high)
    sel2 = R.select_candidate(res2, R.CAND_ALL)
    assert R.predictions_5i(res2, sel2, {"A": {"value": 0.005}}, {"t4_candidate": True}, r1, v)["P-5i-3_STAR_G_gt_20_T1_share_gt_T3_share"]["right"] is True


# --- supplement 2 item 1: ext_plx ----------------------------------------------------------------------------------------------------------------------------------------
def test_the_parallax_error_limit_is_strict_and_each_release_counts_only_its_finite_values_with_the_pair_table():
    p3 = np.array([0.3, 0.31, 0.2, np.nan, 0.5, 0.1])
    p4 = np.array([0.3, 0.2, 0.31, 0.4, np.nan, 0.1])
    c = R.exceed_cells(p3, p4, np.array(["<17"] * 6, dtype=object), ["<17", "17-18"])
    a = c["<17"]
    assert a["dr3"]["k"] == 2 and a["dr3"]["n"] == 5 and a["dr4"]["k"] == 2 and a["dr4"]["n"] == 5  # exactly 0.3 is not above
    assert a["pairs_both_finite"] == {"n": 4, "both_above": 0, "dr3_only": 1, "dr4_only": 1, "neither": 2}
    assert a["dr3"]["share"] is None and a["dr3"]["note"] == "n<30" and c["17-18"]["n_objects"] == 0 and c["all"]["n_objects"] == 6


# --- supplement 2 item 2: unrel -------------------------------------------------------------------------------------------------------------------------------------------
def test_flag_state_reads_true_false_and_everything_else_as_null():
    s = pd.Series([True, False, "True", "false", 1, 0, np.nan, None, "", "x"], dtype=object)
    assert R.flag_state(s).tolist() == ["true", "false", "true", "false", "true", "false", "null", "null", "null", "null"]


def test_unrel_table_counts_true_false_null_by_origin_and_g_band_and_hides_shares_under_30():
    n = 100
    df = pd.DataFrame({"astrometry_origin": ["all_source_astrometry"] * 60 + ["gaia_source_environment"] * 40,
                       "phot_g_mean_mag": [15.0] * 40 + [17.5] * 20 + [np.nan] * 40,
                       "unreliable_astrometry": [True] * 10 + [False] * 20 + [None] * 10 + [True] * 5 + [False] * 15 + [None] * 40})
    t = R.unrel_table(df)
    ordc = t["by_origin"]["all_source_astrometry"]
    assert t["all"]["n"] == n and ordc["all_g"] == {"n": 60, "true": 15, "false": 35, "null": 10, "share_true": 0.25, "share_false": pytest.approx(35 / 60), "share_null": pytest.approx(1 / 6)}
    assert ordc["<17"]["n"] == 40 and ordc["<17"]["true"] == 10 and ordc["17-18"]["null"] == 0 and ordc["17-18"]["n"] == 20 and "note" in ordc["17-18"]  # 20 rows: no shares
    env = t["by_origin"]["gaia_source_environment"]
    assert env["G none"]["n"] == 40 and env["G none"]["null"] == 40 and env["G none"]["share_null"] == 1.0
    assert R.unrel_table(df.drop(columns="unreliable_astrometry"))["note"].startswith("no unreliable_astrometry")


def test_environment_quasars_report_flags_the_gate_closing_share_the_parent_split_and_the_offline_class_check():
    n = 60
    rng = np.random.default_rng(4)
    d4 = pd.DataFrame({"astrometry_origin": ["gaia_source_environment"] * n + ["all_source_astrometry"] * 10, "unreliable_astrometry": [True] * 20 + [False] * 10 + [None] * 30 + [False] * 10,
                       "pmra": rng.normal(0, 1, n + 10), "pmdec": rng.normal(0, 1, n + 10), "pmra_error": 1.0, "pmdec_error": 1.0, "parallax": 0.0, "parallax_error": 1.0, "phot_g_mean_mag": 19.0})
    r = R.env_quasar_report(d4)
    assert r["n_env_quasars"] == n and r["flag"] == {"true": 20, "false": 10, "null": 30} and r["share_closing_gate"] == pytest.approx(50 / 60)
    assert r["parent_like_columns"] == [] and r["pm_width_by_parent_column"] == "no column" and r["final_class_offline"]["feasible"] is False and "phot_g_mean_mag" in r["final_class_offline"]["d4_columns"]
    d4["matched_to_parent"] = ["yes"] * 40 + ["no"] * 20 + [""] * 10
    r2 = R.env_quasar_report(d4)
    assert r2["parent_like_columns"] == ["matched_to_parent"] and set(r2["pm_width_by_parent_column"]["matched_to_parent"]) == {"yes", "no"}
    assert r2["pm_width_by_parent_column"]["matched_to_parent"]["yes"]["n"] == 40 and r2["pm_width_by_parent_column"]["matched_to_parent"]["no"]["n"] == 20


# --- supplement 2 item 3: denscomp ------------------------------------------------------------------------------------------------------------------------------------------
def _dens():
    return pd.DataFrame({"name": ["gc_a", "lmc_bar", "smc_bar", "oc_x", "lmc_low", "sb_m82"], "rho3": [2e6, 1.33e6, 1.08e6, 7e5, 5e4, 10.0], "is_gc": [True, False, False, False, False, False]})


def test_the_control_regions_are_the_two_non_cluster_regions_above_the_threshold_with_the_largest_dr3_density():
    assert R.control_regions(_dens()) == ["lmc_bar", "smc_bar"] == list(R.CONTROL_REGIONS)
    d = _dens()
    d.loc[d["name"] == "lmc_bar", "rho3"] = 9.99e4  # below the threshold: no longer a control
    assert R.control_regions(d) == ["smc_bar", "oc_x"]
    assert R.control_regions(_dens(), n=1) == ["lmc_bar"]


def test_the_command_stops_when_the_density_table_no_longer_gives_the_fixed_control_regions(tmp_path):
    d = _dens()
    d.loc[d["name"] == "oc_x", "rho3"] = 1.5e6
    d["gaia_dr3_rows_stored_2026_10_24"] = 1
    d["rho4"] = 1.0
    d.to_csv(tmp_path / "density_regions.csv", index=False)
    a = type("A", (), {"d3": tmp_path, "density_regions": tmp_path / "density_regions.csv"})()
    with pytest.raises(SystemExit, match="fixed the control regions"):
        R.cmd_denscomp(a)
    assert R.NEW_CROSSERS == ("sb_m82", "sfr_onc", "sfr_m8", "sb_ngc253", "smc_wing")


def test_composition_splits_origin_g_band_colour_missing_zero_and_the_missing_solution_column():
    n = 100
    df = pd.DataFrame({"astrometry_origin": ["all_source_astrometry"] * 50 + ["gaia_source_environment"] * 30 + ["nss_two_body_orbit"] * 20, "phot_g_mean_mag": [15.0] * 60 + [19.5] * 30 + [np.nan] * 10,
                       "bp_rp": [1.0] * 50 + [0.0] * 10 + [np.nan] * 40})
    c = R.composition(df)
    assert c["n_rows"] == n and c["origin_group"]["gaia_source_environment"]["k"] == 30 and c["origin_group"]["nss"]["k"] == 20 and c["astrometry_origin_raw"]["nss_two_body_orbit"] == 20
    assert c["g_band"]["<17"]["k"] == 60 and c["g_band"]["19-20"]["k"] == 30 and c["g_band"]["G none"]["k"] == 10
    assert c["bp_rp"]["missing"]["k"] == 40 and c["bp_rp"]["exactly_zero"]["k"] == 10 and c["bp_rp"]["other"]["k"] == 50  # zero is not missing
    assert c["astrometric_params_solved"] == "no column"
    df["astrometric_params_solved"] = [31] * 70 + [95] * 30
    assert R.composition(df)["astrometric_params_solved"]["31"]["k"] == 70


# --- supplement 2 item 4: plxtail -----------------------------------------------------------------------------------------------------------------------------------------
def test_the_parallax_tail_lists_signed_ratios_above_3_in_the_17_18_band_with_origin_and_flag_distributions():
    q = pd.DataFrame({"benchmark_id": list("abcdefgh"), "phot_g_mean_mag": [16.99, 17.0, 17.5, 17.99, 18.0, 17.5, 17.5, 17.5],
                      "parallax": [10.0, 1.0, 1.0, 0.5, 10.0, -1.0, 0.0, 0.0], "parallax_error": [0.1, 0.1, 0.1, 0.1, 0.1, 0.1, 0.1, 0.1],
                      "tentative_parallax_bias": [0.0, 0.0, np.nan, 0.0, 0.0, 0.0, 0.0, 0.0], "astrometry_origin": ["all_source_astrometry"] * 4 + ["x"] * 4,
                      "unreliable_astrometry": [True, False, True, None, False, False, False, False], "ruwe": 1.0})
    t = R.tail_rows(q, pd.DataFrame({"benchmark_id": ["b", "c"], "subclass": ["BROADLINE", "STARBURST"]}))
    assert t["n_qso_g17_18"] == 6
    ids = [r["benchmark_id"] for r in t["rows"]]
    assert set(ids) == {"b", "c", "d"}  # a (G 16.99) and e (G 18.0) are outside [17, 18); f is -10 sigma: a negative ratio is not "> 3" (only the absolute count sees it)
    assert t["n_ratio_gt_3"] == 3 and t["n_abs_ratio_gt_3"] == 4 and t["origin_group"]["all_g17_18"] == {"all_source_astrometry": 3, "other": 3}
    assert t["rows"][0]["ratio"] >= t["rows"][-1]["ratio"] and {r["benchmark_id"]: r.get("subclass") for r in t["rows"]}["b"] == "BROADLINE"
    assert t["unreliable_astrometry"]["ratio_gt_3"] == {"false": 1, "true": 1, "null": 1}


# --- supplement 2 item 5: ruwefate ----------------------------------------------------------------------------------------------------------------------------------------
def _fate_cone():
    # 7 DR3 sources 20 arcsec apart; DR4 sources placed 0.1 arcsec from the first six, none near the seventh (no match)
    ra3 = 10.0 + np.arange(8) * 20.0 / 3600
    d3 = pd.DataFrame({"ra": ra3, "dec": 0.0, "phot_g_mean_mag": [15.0, 15.0, 15.0, 15.0, 15.0, 15.0, 15.0, 18.5], "ruwe": [2.0, 2.0, 2.0, 2.0, 2.0, 1.4, 2.0, 2.0]})
    d4 = pd.DataFrame({"ra": ra3[:6] + 0.1 / 3600, "dec": 0.0, "ruwe": [1.158488, 1.2, np.nan, np.nan, 3.0, 1.0],
                       "astrometry_origin": ["all_source_astrometry", "all_source_astrometry", "nss_two_body_orbit", "gaia_source_environment", "crowded_field_source", "all_source_astrometry"],
                       "pmra": 0.0, "pmdec": 0.0})
    return d3, d4


def test_the_fate_table_applies_the_state_precedence_the_strict_limits_and_the_g_cut():
    d3, d4 = _fate_cone()
    r = R.ruwefate_rows(d3, d4, 0.5)
    assert len(r) == 7  # the G = 18.5 source is cut (G <= 18); the one with RUWE exactly 1.4 stays but is not flagged
    assert r["flag3"].tolist() == [True, True, True, True, True, False, True]
    assert r["origin4"].tolist() == ["all_source_astrometry", "all_source_astrometry", "nss", "gaia_source_environment", "crowded_field_source", "all_source_astrometry", "no_match"]
    assert r["state"].tolist() == ["none", "ASTROMETRIC_BINARY", "NSS_BINARY", "none_ruwe_missing", "ASTROMETRIC_BINARY", "none", "no_match"]  # 1.158488 itself is not above the limit


def test_the_fate_summary_gives_the_recovery_the_new_tags_on_unflagged_sources_and_both_overall_shares():
    d3, d4 = _fate_cone()
    s = R.ruwefate_summary(R.ruwefate_rows(d3, d4, 0.5))
    assert s["n_dr3_g_le_18"] == 7 and s["n_flagged_dr3"] == 6
    assert s["b_recovery_any_tag"]["k"] == 3 and s["b_recovery_any_tag"]["n"] == 6  # NSS + two ASTROMETRIC of the six flagged sources
    assert s["b_flagged_by_dr4_state"]["no_match"]["k"] == 1 and s["b_flagged_by_dr4_state"]["none_ruwe_missing"]["k"] == 1 and s["a_flagged_by_dr4_origin"]["gaia_source_environment"]["k"] == 1
    assert s["c_unflagged_new_tag"]["k"] == 0 and s["c_unflagged_by_dr4_state"]["none"]["k"] == 1
    assert s["d_overall"]["dr3_flag_share_all"]["k"] == 6 and s["d_overall"]["dr4_tag_share_all"]["k"] == 3 and s["d_overall"]["dr4_tag_share_matched"]["n"] == 6


def test_two_dr3_sources_with_the_same_dr4_neighbour_are_both_counted_and_listed():
    d3 = pd.DataFrame({"ra": [10.0, 10.0 + 0.2 / 3600], "dec": 0.0, "phot_g_mean_mag": 15.0, "ruwe": [2.0, 2.0]})
    d4 = pd.DataFrame({"ra": [10.0 + 0.05 / 3600], "dec": 0.0, "ruwe": [2.0], "astrometry_origin": ["all_source_astrometry"], "pmra": [1000.0], "pmdec": [0.0]})
    r = R.ruwefate_rows(d3, d4, 0.5)
    assert r["claimed_twice"].tolist() == [True, True] and R.ruwefate_summary(r)["n_claimed_twice"] == 2
    assert r["pm_offset_gt_0p25"].tolist() == [True, True] and r["state"].tolist() == ["ASTROMETRIC_BINARY"] * 2


# --- boundaries pinned after the mutation check, supplement 2 ---------------------------------------------------------------------------------------------------------
def test_the_pair_table_separates_both_above_dr3_only_dr4_only_and_neither():
    p3 = np.array([0.5, 0.5, 0.1, 0.1, 0.4])
    p4 = np.array([0.5, 0.1, 0.5, 0.1, 0.4])
    c = R.exceed_cells(p3, p4, np.array(["a"] * 5, dtype=object), ["a"])["a"]["pairs_both_finite"]
    assert c == {"n": 5, "both_above": 2, "dr3_only": 1, "dr4_only": 1, "neither": 1}


def test_a_region_exactly_at_the_density_threshold_is_a_candidate_control():
    d = pd.DataFrame({"name": ["a", "b"], "rho3": [1.0e5, 9.0e4], "is_gc": [False, False]})
    assert R.control_regions(d) == ["a"]


def test_flag_state_also_reads_the_single_letter_forms():
    assert R.flag_state(pd.Series(["t", "T", "f", "F"], dtype=object)).tolist() == ["true", "true", "false", "false"]


def test_a_parent_column_with_many_values_is_not_split_and_a_small_group_has_no_widths():
    n = 80
    d4 = pd.DataFrame({"astrometry_origin": ["gaia_source_environment"] * n, "unreliable_astrometry": [None] * n, "parent_id": [f"p{i}" for i in range(n)]})
    assert "not split" in R.env_quasar_report(d4)["pm_width_by_parent_column"]["parent_id"]
    d4["parent_id"] = ["yes"] * 60 + ["no"] * 20
    rng = np.random.default_rng(1)
    for c in ("pmra", "pmdec"):
        d4[c], d4[c + "_error"] = rng.normal(0, 1, n), 1.0
    d4["parallax"], d4["parallax_error"], d4["phot_g_mean_mag"] = 0.0, 1.0, 19.0
    r = R.env_quasar_report(d4)["pm_width_by_parent_column"]["parent_id"]
    assert r["no"] == {"n": 20, "note": "n<30"} and "w_pmra" in r["yes"]


def test_a_tail_ratio_of_exactly_3_is_not_in_the_tail():
    import gaia_assumptions as GA

    shift = float(GA.for_release("DR4").parallax_shift(np.array([0.0]))[0])
    p = 3.0 - shift
    for cand in (p, np.nextafter(p, 10), np.nextafter(p, -10), np.nextafter(np.nextafter(p, 10), 10), np.nextafter(np.nextafter(p, -10), -10)):
        if cand + shift == 3.0:
            p = cand
            break
    assert p + shift == 3.0
    q = pd.DataFrame({"benchmark_id": ["x", "y"], "phot_g_mean_mag": [17.5, 17.5], "parallax": [p, np.nextafter(p, 10) + 1e-6], "parallax_error": [1.0, 1.0], "tentative_parallax_bias": [0.0, 0.0],
                      "astrometry_origin": "all_source_astrometry", "unreliable_astrometry": False, "ruwe": 1.0})
    assert [r["benchmark_id"] for r in R.tail_rows(q, None)["rows"]] == ["y"]


def test_the_fate_table_cuts_at_g_18_inclusive_and_drops_sources_without_ruwe_and_nss_wins_over_a_high_ruwe():
    ra3 = 10.0 + np.arange(5) * 20.0 / 3600
    d3 = pd.DataFrame({"ra": ra3, "dec": 0.0, "phot_g_mean_mag": [18.0, 18.01, 15.0, 15.0, 15.0], "ruwe": [2.0, 2.0, np.nan, 2.0, 2.0]})
    d4 = pd.DataFrame({"ra": ra3 + 0.1 / 3600, "dec": 0.0, "ruwe": [1.0, 1.0, 1.0, 3.0, 1.0], "astrometry_origin": ["all_source_astrometry"] * 3 + ["nss_two_body_orbit", "all_source_astrometry"], "pmra": 0.0, "pmdec": 0.0})
    r = R.ruwefate_rows(d3, d4, 0.5)
    assert len(r) == 3 and r["state"].tolist() == ["none", "NSS_BINARY", "none"]  # G = 18.0 stays; G = 18.01 and the source without RUWE go; NSS origin stays NSS_BINARY at RUWE 3


def test_the_proper_motion_offset_is_the_motion_over_1_5_years_against_0_25_arcsec():
    d3 = pd.DataFrame({"ra": [10.0, 10.0 + 20.0 / 3600], "dec": 0.0, "phot_g_mean_mag": 15.0, "ruwe": 2.0})
    d4 = pd.DataFrame({"ra": d3["ra"] + 0.1 / 3600, "dec": 0.0, "ruwe": 2.0, "astrometry_origin": "all_source_astrometry", "pmra": [200.0, 160.0], "pmdec": 0.0})  # 0.30 and 0.24 arcsec in 1.5 yr
    assert R.ruwefate_rows(d3, d4, 0.5)["pm_offset_gt_0p25"].tolist() == [True, False]


def test_the_no_tag_share_prediction_is_inclusive_at_30_and_60_percent():
    mk = lambda k, n: {"k": k, "n": n, "share": k / n}  # noqa: E731
    assert R.predict_s2_2(mk(7, 10))["right"] is True and R.predict_s2_2(mk(4, 10))["right"] is True  # no tag 30 % and 60 %
    assert R.predict_s2_2(mk(8, 10))["right"] is False and R.predict_s2_2(mk(3, 10))["right"] is False
    assert R.predict_s2_2({"k": 0, "n": 0, "share": None})["right"] is None


# --- the command line and a synthetic end to end -----------------------------------------------------------------------------------------------------------------------
def test_the_new_commands_are_registered_with_a_note_and_a_help_text(capsys):
    new = {"cstar5i", "ext_plx", "unrel", "denscomp", "plxtail", "ruwefate"}
    assert new <= set(R.COMMANDS) and set(R.COMMANDS) == set(R.NOTES)
    for name in new:
        sys.argv = ["fix_dr4_reports.py", name, "--help"]
        with pytest.raises(SystemExit) as e:
            R.main()
        assert e.value.code == 0
    capsys.readouterr()
    assert "ADDENDUM 5i" in R.NOTES["cstar5i"] and "supplement 2" in R.NOTES["ruwefate"]


def _write_cone(root, name, dr3, dr4, udf):
    for sub, df, fn in (("dr3", dr3, "gaia_dr3_ra10.0_dec20.0.csv"), ("dr4", dr4, "gaia_dr3_ra10.0_dec20.0.csv"), ("dr4", udf, "extras_cstar_udf_1.csv")):
        d = root / name / sub
        d.mkdir(parents=True, exist_ok=True)
        df.to_csv(d / fn, index=False)


def _state_entry(rows):
    ok = lambda r: {"attempts": 1, "ok": True, "reason": None, "seconds": 1.0, "rows": r}  # noqa: E731
    return {"ra": 10.0, "dec": 20.0, "radius_arcmin": 5.0, "tag": "t", "group": "g", "DR3": {"release": "DR3", "attempts": 1, "ok": True, "rows": rows}, "DR4": {"release": "DR4", "attempts": 1, "ok": True, "rows": rows},
            "extras": {"b_rows": {"attempts": 1, "ok": True, "reason": None, "seconds": 1.0, "all_source_rows": 5, "extra_rows": 0}, "nss_two_body_orbit": ok(3), "cstar_udf": ok(rows)}}


def test_cstar5i_runs_end_to_end_on_synthetic_folders_and_writes_every_section(tmp_path, monkeypatch):
    import gaia_assumptions as GA

    rng = np.random.default_rng(12)
    ga3 = GA.for_release("DR3")
    names = [f"a{i}" for i in range(6)] + [f"b{i}" for i in range(4)]
    split = pd.DataFrame({"name": names, "stratum": ["bm05", "bp05", "bm11", "bp11", "bm25", "bp25", "bm45", "bp45", "bm05", "bp05"], "split": ["A"] * 6 + ["B"] * 4, "hash": "x"})
    split.to_csv(tmp_path / "split.csv", index=False)
    per = 400
    state = {}
    for n in names:
        g = rng.uniform(12, 20, per)
        i = np.arange(per)
        ra, dec = 10.0 + (i % 20) * 10.0 / 3600, 20.0 + (i // 20) * 10.0 / 3600
        sid = i + 10000 * (names.index(n) + 1)
        bprp = rng.uniform(0.2, 3.4, per)
        base = pd.DataFrame({"source_id": sid, "ra": ra, "dec": dec, "phot_g_mean_mag": g, "ruwe": 1.0, "astrometry_origin": "", "bp_rp": bprp})
        udf = pd.DataFrame({"source_id": sid, "cstar_udf_dr4arg": rng.standard_normal(per) * F2(g) + 0.002})
        sig3 = np.asarray(ga3.cstar_scatter(g), dtype=float)
        exc = np.array([ga3.cstar_correction(x) for x in bprp]) + rng.standard_normal(per) * sig3
        _write_cone(tmp_path, n, base.assign(phot_bp_rp_excess_factor=exc), base, udf)
        state[n] = _state_entry(per)
    (tmp_path / "collection_state.json").write_text(json.dumps({"regions": state}), encoding="utf-8")
    sigma = {"fit": {"shape": "F2", "params": {"a": 0.0039, "b": 0.0004, "c": 1.03}}, "cones_A": {"used": names[:6]}, "cones_B": {"used": names[6:]}}
    (tmp_path / "sigma.json").write_text(json.dumps(sigma), encoding="utf-8")
    ld = {"variants": {"|b|=5": {"V2_refit_without_layer": {"fit_params": {"a": 0.0031, "b": 0.0004, "c": 1.01}}}}}
    (tmp_path / "layerdrop.json").write_text(json.dumps(ld), encoding="utf-8")
    d1, dr3 = _d1()
    d1.to_csv(tmp_path / "d1.csv", index=False)
    dr3.rename(columns={"phot_bp_rp_excess_factor": "E(BP/RP)"}).to_csv(tmp_path / "dr3.csv", index=False)  # the stored DR3 features call the excess factor E(BP/RP)
    monkeypatch.setattr(F, "_train_lookup", lambda: (lambda i: "train" if int(i[1:]) % 4 else "test"))
    a = type("A", (), {"d1": tmp_path / "d1.csv", "d1_dr3": tmp_path / "dr3.csv", "d1_all_columns": None, "d2": tmp_path, "split": tmp_path / "split.csv", "sigma": tmp_path / "sigma.json",
                       "layerdrop": tmp_path / "layerdrop.json"})()
    out = R.cmd_cstar5i(a)
    s = json.loads(json.dumps(F._strip(out), default=str))
    assert set(s) >= {"sigma_sys", "t2_k_table", "candidates_run", "d1_train", "d1_test_report_only", "selection", "v2_sensitivity", "r1", "r2_column_check", "predictions"}
    assert s["sigma_sys"]["A"]["min_stars"] == 200 and s["sigma_sys"]["A_without_b5_for_V2"]["n_stars"] < s["sigma_sys"]["A"]["n_stars"]  # the |b| = 5 cones (a0, a1) are left out of the V2 value
    assert set(s["r1"]) == {"A", "B"} and [r["bprp"] for r in s["r1"]["A"]["dr4"]["table"]][0] == "<0.5" and s["r1"]["A"]["n_stars_dr4"] > 0 and s["r1"]["A"]["n_stars_dr3"] > 0
    assert s["selection"]["selected"] is None or s["selection"]["selected"] in R.CAND_ALL
    assert s["v2_sensitivity"]["V1"]["pooled"]["n"] == s["v2_sensitivity"]["V2"]["pooled"]["n"] and set(s["predictions"]) >= {"P-5i-1_T3_qualifies_STAR_QSO", "P-5i-6_V2_change_smaller_in_T3_than_T0"}
    assert set(s["d1_train"]["tables"]) == {"STAR", "QSO", "GALAXY"}


def test_cstar5i_stops_when_a_base_file_has_a_different_row_count_than_its_state_record(tmp_path):
    d = tmp_path
    names = ["a0", "b0"]
    pd.DataFrame({"name": names, "stratum": ["bm05", "bp05"], "split": ["A", "B"], "hash": "x"}).to_csv(d / "split.csv", index=False)
    per = 50
    for n in names:
        i = np.arange(per)
        base = pd.DataFrame({"source_id": i, "ra": 10.0 + i * 10.0 / 3600, "dec": 20.0, "phot_g_mean_mag": 15.0, "ruwe": 1.0, "astrometry_origin": "", "bp_rp": 1.0})
        _write_cone(d, n, base.assign(phot_bp_rp_excess_factor=1.2), base, pd.DataFrame({"source_id": i, "cstar_udf_dr4arg": 0.0}))
    (d / "collection_state.json").write_text(json.dumps({"regions": {n: _state_entry(per + 7) for n in names}}), encoding="utf-8")
    (d / "sigma.json").write_text(json.dumps({"fit": {"shape": "F2", "params": {"a": 0.004, "b": 0.0004, "c": 1.0}}, "cones_A": {"used": ["a0"]}, "cones_B": {"used": ["b0"]}}), encoding="utf-8")
    (d / "layerdrop.json").write_text(json.dumps({"variants": {"|b|=5": {"V2_refit_without_layer": {"fit_params": {"a": 0.003, "b": 0.0004, "c": 1.0}}}}}), encoding="utf-8")
    a = type("A", (), {"d1": d / "x.csv", "d1_dr3": d / "y.csv", "d1_all_columns": None, "d2": d, "split": d / "split.csv", "sigma": d / "sigma.json", "layerdrop": d / "layerdrop.json"})()
    with pytest.raises(SystemExit):
        R.cmd_cstar5i(a)
