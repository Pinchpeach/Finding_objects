"""e1_e3_lists.py: the matched operating point (E1) and the list completeness by LS r / z (E3).  Hand-calculated cases, a brute-force bootstrap with the same draws, and a synthetic end-to-end run."""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

V2 = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(V2 / "benchmark" / "lowlat_qso"))
sys.path.insert(0, str(V2 / "benchmark"))
import e1_e3_lists as E  # noqa: E402
import our_side_experiments as OS  # noqa: E402
import score_m2 as SM  # noqa: E402


def cv(score, truth):
    return E.curve_points(np.array(score, float), np.array(truth))


# --- curve ---------------------------------------------------------------------------------------------------------------------------------------------------------
def test_curve_by_hand():
    #            QSO  QSO  STAR STAR GAL  QSO
    score = [0.9, 0.7, 0.7, 0.2, 0.2, 0.4]
    truth = ["QSO", "QSO", "STAR", "STAR", "GALAXY", "QSO"]
    c = cv(score, truth)
    assert list(c["t"]) == [0.2, 0.4, 0.7, 0.9, np.inf]
    assert list(c["n_qso_hit"]) == [3, 3, 2, 1, 0]
    assert list(c["n_star_hit"]) == [2, 1, 1, 0, 0]
    assert list(c["n_gal_hit"]) == [1, 0, 0, 0, 0]


def test_curve_ties_enter_together_and_nan_is_never_a_hit():
    c = cv([0.5, 0.5, np.nan, 0.5], ["QSO", "STAR", "QSO", "QSO"])
    assert list(c["t"]) == [0.5, np.inf]
    assert list(c["n_qso_hit"]) == [2, 0] and list(c["n_star_hit"]) == [1, 0]  # the QSO with no score is not in the first point


def test_curve_all_missing_is_just_the_empty_point():
    c = cv([np.nan, np.nan], ["QSO", "STAR"])
    assert list(c["t"]) == [np.inf] and c.iloc[0][["n_qso_hit", "n_star_hit", "n_gal_hit"]].sum() == 0


def test_curve_is_monotone_on_random_data():
    rng = np.random.default_rng(0)
    c = cv(np.round(rng.random(300), 1), rng.choice(["QSO", "STAR", "GALAXY"], 300))
    for col in ("n_qso_hit", "n_star_hit", "n_gal_hit"):
        assert (np.diff(c[col].to_numpy()) <= 0).all()


def test_end_point_check_passes_and_catches_a_broken_curve():
    score, truth = np.array([0.9, 0.4, np.nan, 0.3]), np.array(["QSO", "STAR", "QSO", "GALAXY"])
    c = E.curve_points(score, truth)
    E.check_curve_end_points(c, truth, score)
    bad = c.copy()
    bad.loc[bad.index[-1], "n_qso_hit"] = 1
    with pytest.raises(RuntimeError, match="does not end"):
        E.check_curve_end_points(bad, truth, score)
    bad = c.copy()
    bad.loc[bad.index[0], "n_star_hit"] = 0
    with pytest.raises(RuntimeError, match="first curve point"):
        E.check_curve_end_points(bad, truth, score)


# --- matched points --------------------------------------------------------------------------------------------------------------------------------------------------
def test_same_fp_k0_is_the_loosest_threshold_with_no_star():
    # STAR scores 0.6 and 0.2; QSO scores 0.9, 0.8, 0.5, 0.1
    c = cv([0.6, 0.2, 0.9, 0.8, 0.5, 0.1], ["STAR", "STAR", "QSO", "QSO", "QSO", "QSO"])
    m = E.match_same_fp(c, 0)
    assert m == dict(n_qso=2, n_star=0, n_gal=0, t=0.8)  # t must be above the highest STAR (0.6): the loosest observed score above it is 0.8
    m1 = E.match_same_fp(c, 1)  # one STAR allowed: above the second STAR (0.2): t = 0.5 keeps the 0.6 STAR and three QSOs
    assert (m1["n_qso"], m1["n_star"], m1["t"]) == (3, 1, 0.5)
    assert E.match_same_fp(c, 2)["n_qso"] == 4  # both STARs allowed: every scored QSO


def test_same_fp_a_tie_with_a_star_goes_in_together_or_not_at_all():
    c = cv([0.7, 0.7, 0.7, 0.3], ["STAR", "QSO", "QSO", "QSO"])
    m = E.match_same_fp(c, 0)  # the two QSOs tied with the STAR enter with it at t = 0.7 (one STAR): not allowed at k = 0; below 0.7 the STAR is in as well
    assert (m["n_qso"], m["n_star"], m["t"]) == (0, 0, np.inf)
    m1 = E.match_same_fp(c, 1)
    assert (m1["n_qso"], m1["n_star"], m1["t"]) == (3, 1, 0.3)
    c2 = cv([0.9, 0.7, 0.7, 0.3], ["QSO", "STAR", "QSO", "QSO"])
    m2 = E.match_same_fp(c2, 0)  # a QSO above the tie is found with no STAR; the tied QSO is not
    assert (m2["n_qso"], m2["n_star"], m2["t"]) == (1, 0, 0.9)


def test_same_fp_with_no_star_scored_keeps_every_scored_qso():
    c = cv([np.nan, 0.4, 0.2], ["STAR", "QSO", "QSO"])
    assert E.match_same_fp(c, 0)["n_qso"] == 2


def test_closed_form_equals_the_curve_on_random_data_with_ties_and_missing():
    rng = np.random.default_rng(7)
    for trial in range(300):
        n = int(rng.integers(5, 60))
        score = np.round(rng.random(n), int(rng.integers(1, 3)))
        score[rng.random(n) < 0.15] = np.nan
        truth = rng.choice(["QSO", "STAR", "GALAXY"], n)
        if not ((truth == "QSO").any() and (truth == "STAR").any()):
            continue
        c = E.curve_points(score, truth)
        for k in range(0, 4):
            assert E.match_same_fp(c, k)["n_qso"] == E.closed_form_match(score[truth == "STAR"], score[truth == "QSO"], k), (trial, k)


def test_same_completeness_by_hand_and_unreachable():
    c = cv([0.6, 0.2, 0.9, 0.8, 0.5, 0.1, 0.55], ["STAR", "STAR", "QSO", "QSO", "QSO", "QSO", "GALAXY"])
    r = E.match_same_completeness(c, 3)  # three QSOs need t <= 0.5; the strictest such threshold is 0.5 itself
    assert r["reached"] and r["t"] == 0.5 and r["n_qso"] == 3 and r["n_star"] == 1 and r["n_gal"] == 1
    assert E.match_same_completeness(c, 0)["t"] == np.inf  # nothing asked: nothing flagged
    c2 = cv([0.6, np.nan, 0.9], ["STAR", "QSO", "QSO"])
    r2 = E.match_same_completeness(c2, 2)
    assert r2 == dict(reached=False, max_qso=1)  # a QSO without a score is never reachable


# --- bootstrap ---------------------------------------------------------------------------------------------------------------------------------------------------------------
def _cell_arrays(rng, nq=40, ns=25):
    qs = np.round(rng.random(nq) * 0.7 + 0.3, 2)
    ss = np.round(rng.random(ns) * 0.8, 2)
    qs[rng.random(nq) < 0.1] = -np.inf
    ss[rng.random(ns) < 0.1] = -np.inf
    ql = (rng.random(nq) < 0.4).astype(int)
    sl = (rng.random(ns) < 0.08).astype(int)
    return qs, ss, ql, sl


def test_bootstrap_equals_a_brute_force_replicate_loop_with_the_same_draws():
    qs, ss, ql, sl = _cell_arrays(np.random.default_rng(3))
    got = E.bootstrap_d({"a": (qs, ss)}, ql, sl, B=60, rng=np.random.default_rng(11), chunk=25)["a"]
    rng = np.random.default_rng(11)
    want = []
    done = 0
    while done < 60:
        b = min(25, 60 - done)
        iq = rng.integers(0, len(qs), size=(b, len(qs)))
        is_ = rng.integers(0, len(ss), size=(b, len(ss)))
        for r in range(b):
            q_s, s_s = qs[iq[r]], ss[is_[r]]
            k = int(sl[is_[r]].sum())
            cl = int(ql[iq[r]].sum())
            truth = np.array(["QSO"] * len(q_s) + ["STAR"] * len(s_s))
            sc = np.concatenate([np.where(np.isfinite(q_s), q_s, np.nan), np.where(np.isfinite(s_s), s_s, np.nan)])
            m = E.match_same_fp(E.curve_points(sc, truth), k)
            want.append(100.0 * (m["n_qso"] - cl) / len(qs))
        done += b
    assert np.allclose(got, want)


def test_bootstrap_is_reproducible_and_the_chunk_size_does_not_change_it():
    qs, ss, ql, sl = _cell_arrays(np.random.default_rng(4))
    a = E.bootstrap_d({"x": (qs, ss)}, ql, sl, 500, np.random.default_rng(E.SEED), chunk=500)["x"]
    b = E.bootstrap_d({"x": (qs, ss)}, ql, sl, 500, np.random.default_rng(E.SEED), chunk=500)["x"]
    c = E.bootstrap_d({"x": (qs, ss)}, ql, sl, 500, np.random.default_rng(E.SEED + 1), chunk=500)["x"]
    assert np.array_equal(a, b) and not np.array_equal(a, c)


def test_score_columns_share_the_replicates_a_pair():
    qs, ss, ql, sl = _cell_arrays(np.random.default_rng(5))
    out = E.bootstrap_d({"p": (qs, ss), "q": (qs.copy(), ss.copy())}, ql, sl, 200, np.random.default_rng(1))
    assert np.array_equal(out["p"], out["q"])  # the same draws and the same list flags: identical columns give identical D


def test_bootstrap_perfect_separation_has_no_spread():
    qs, ss = np.full(20, 0.9), np.full(15, 0.1)
    d = E.bootstrap_d({"x": (qs, ss)}, np.zeros(20, int), np.zeros(15, int), 100, np.random.default_rng(0))["x"]
    assert np.all(d == 100.0)  # the list finds nothing, we find everything with no STAR above: D = +100 pp in every replicate


def test_bootstrap_needs_both_classes():
    with pytest.raises(ValueError, match="without QSOs or without STARs"):
        E.bootstrap_d({"x": (np.array([]), np.array([0.1]))}, np.array([], int), np.array([0]), 5, np.random.default_rng(0))


# --- one cell ----------------------------------------------------------------------------------------------------------------------------------------------------------------
def _sub():
    truth = ["QSO"] * 40 + ["STAR"] * 35 + ["GALAXY"] * 32
    rng = np.random.default_rng(2)
    p = np.round(rng.random(len(truth)), 3)
    p[:40] = np.round(0.4 + 0.6 * rng.random(40), 3)  # QSOs score higher
    sub = pd.DataFrame({"truth_class": truth, "p_qso": p, "p_qso_training_prior": p, "likelihood_qso": np.where(p > 0.5, p, np.nan)})
    flag = np.zeros(len(truth), bool)
    flag[:16] = True  # the list finds 16 of 40 QSOs
    flag[40] = True  # and one STAR
    return sub, flag


def test_e1_cell_numbers_are_consistent_with_the_curve_and_the_list_point():
    sub, flag = _sub()
    curves, rows, info = E.e1_cell("T9", "catnorth", "20-20.5", sub, flag, E.SCORES, 200, np.random.SeedSequence(5))
    assert info == dict(cell="T9", list="catnorth", n_qso=40, n_star=35, n_gal=32, list_star_fp=1)
    assert len(rows) == 3 and set(rows["score"]) == {"post", "fusion", "lik"}
    r = rows[rows["score"] == "post"].iloc[0]
    assert (r["list_qso_n"], r["list_star_n"], r["list_gal_n"]) == (16, 1, 0) and r["C_L"] == 16 / 40 and r["match_k"] == 1
    c = curves[curves["score"] == "post"]
    assert c["cell"].eq("T9").all() and c.iloc[-1]["n_qso_hit"] == 0 and np.isinf(c.iloc[-1]["t"])
    assert r["match_F_star_n"] <= 1 and r["D_pp"] == pytest.approx(100 * (r["match_C_n"] - 16) / 40)
    assert r["ref_boot_D_lo"] <= r["ref_boot_D_hi"] and r["ref_boot_B"] == 200 and r["ref_boot_seed"] == E.SEED
    assert not [c for c in rows.columns if c.startswith("D_boot") or c in ("boot_B", "boot_seed")]  # the bootstrap is a reference value now: its columns say so
    # (b): the strictest threshold that still finds 16 QSOs, read at the curve
    full = c.drop(columns=["cell", "score"])
    assert r["rev_t"] == E.match_same_completeness(full, 16)["t"] and r["rev_F_star_n"] == E.match_same_completeness(full, 16)["n_star"]
    # a missing score column value counts as "not QSO" and is reported
    lik = rows[rows["score"] == "lik"].iloc[0]
    assert lik["n_score_missing_qso"] + lik["n_score_missing_star"] + lik["n_score_missing_gal"] == int(sub["likelihood_qso"].isna().sum())


def test_e1_cell_small_denominators_show_counts_only():
    sub, flag = _sub()
    small = pd.concat([sub[sub["truth_class"] == "QSO"].iloc[:12], sub[sub["truth_class"] == "STAR"].iloc[:10], sub[sub["truth_class"] == "GALAXY"].iloc[:8]])
    _, rows, _ = E.e1_cell("T9", "catnorth", "20-20.5", small, np.zeros(len(small), bool), E.SCORES, 50, np.random.SeedSequence(1))
    r = rows.iloc[0]
    assert np.isnan(r["C_L"]) and np.isnan(r["match_C"]) and np.isnan(r["match_C_lo"]) and r["match_C_n"] >= 0 and r["n_qso"] == 12  # counts stay, rates go


def test_e1_cell_rejects_a_truth_class_it_does_not_know():
    sub, flag = _sub()
    sub.loc[0, "truth_class"] = "UNKNOWN"
    with pytest.raises(ValueError, match="not QSO / STAR / GALAXY"):
        E.e1_cell("T9", "x", "g", sub, flag, E.SCORES, 10, np.random.SeedSequence(1))


def test_e1_cell_is_reproducible_from_its_seed_stream():
    sub, flag = _sub()
    a = E.e1_cell("T9", "x", "g", sub, flag, E.SCORES, 300, np.random.SeedSequence(9))[1]
    b = E.e1_cell("T9", "x", "g", sub, flag, E.SCORES, 300, np.random.SeedSequence(9))[1]
    pd.testing.assert_frame_equal(a, b)


# --- guards --------------------------------------------------------------------------------------------------------------------------------------------------------------------
def test_scores_must_be_probabilities():
    assert np.isnan(E.prepare_scores(["0.5", "x", None])[1])
    with pytest.raises(ValueError, match="infinite"):
        E.prepare_scores([0.1, np.inf])
    with pytest.raises(ValueError, match="not a probability"):
        E.prepare_scores([0.1, 1.5])
    with pytest.raises(ValueError, match="not a probability"):
        E.prepare_scores([-0.1, 0.5])


@pytest.mark.parametrize("col", ["p_QSO_mean", "prob_qso", "PQSO", "p_qso", "probability", "pQSO", "class_prob"])
def test_a_membership_table_with_a_probability_column_is_refused(col):
    with pytest.raises(ValueError, match="probability-like"):
        E.reject_list_probability_columns(["benchmark_id", "status", col], "catnorth")


def test_the_real_membership_columns_pass():
    E.reject_list_probability_columns(["benchmark_id", "status", "sep_arcsec", "n_within", "list_row", "list_id", "agreement"], "catnorth")


# --- default point and E3 on small frames -----------------------------------------------------------------------------------------------------------------------------
def _frame():
    rng = np.random.default_rng(21)
    n = 400
    f = pd.DataFrame({"benchmark_id": [f"X{i:04d}" for i in range(n)], "truth_class": rng.choice(["QSO", "STAR", "GALAXY"], n, p=[.5, .25, .25]), "gal_b": rng.choice([-50.0, 50.0, 10.0], n),
                      "dec": rng.uniform(-40, 60, n), "g": rng.uniform(19, 21.5, n)})
    f["g_bin"] = SM.g_bin(f["g"])
    f["r"] = rng.uniform(18.5, 24, n)
    f.loc[rng.random(n) < 0.08, "r"] = np.nan
    f["z"] = np.where(f["truth_class"] == "QSO", rng.uniform(0.1, 4.2, n), np.nan)
    f["r_fine"] = OS.bin_of(f["r"], OS.R_FINE)
    f["z_fine"] = OS.bin_of(f["z"], OS.Z_FINE)
    f["highb"] = OS.is_highb(f["gal_b"])
    return f


def _flags(f, seed=4):
    rng = np.random.default_rng(seed)
    ours = pd.Series(rng.random(len(f)) < np.where(f["truth_class"] == "QSO", 0.8, 0.05), index=f.index)
    member = {k: pd.Series(rng.random(len(f)) < np.where(f["truth_class"] == "QSO", p, 0.01), index=f.index) for k, p in (("catnorth", .5), ("quaia", .4), ("shu_c75", .3), ("gaia_dsc", .6))}
    covered = {"catnorth": f["dec"] > -30, "quaia": f["g"] < 20.5, "shu_c75": f["g"].notna(), "gaia_dsc": rng.random(len(f)) < 0.9}
    covered = {k: pd.Series(np.asarray(v), index=f.index) for k, v in covered.items()}
    member = {k: member[k] & covered[k] for k in member}  # a list lists only what it can see
    return ours, member, covered


def test_e3_denominators_a_and_b_and_the_outside_count():
    f = _frame()
    ours, member, covered = _flags(f)
    t = E.e3_rows(f, member, covered, ours)
    row = t[(t["scope"] == "all") & (t["axis"] == "all") & (t["list"] == "catnorth")]
    a, b = row[row["denominator"] == "a"].iloc[0], row[row["denominator"] == "b"].iloc[0]
    qso = f["truth_class"] == "QSO"
    assert b["n"] == qso.sum() and a["n"] == (qso & covered["catnorth"]).sum()
    assert a["k"] == b["k"] == (qso & member["catnorth"]).sum()  # members are inside the coverage
    assert a["n_outside_coverage"] == b["n_outside_coverage"] == (qso & ~covered["catnorth"]).sum()
    assert b["our_k"] == (qso & ours).sum() and a["our_k"] == (qso & covered["catnorth"] & ours).sum()
    assert a["rate"] == pytest.approx(a["k"] / a["n"]) and np.isnan(b["diff_pp"]) and not np.isnan(a["diff_pp"])
    lo, hi = SM.clopper_pearson(int(a["k"]), int(a["n"]))
    assert (a["lo"], a["hi"]) == pytest.approx((lo, hi))


def test_e3_paired_difference_is_ours_minus_the_list_on_the_same_objects():
    f = _frame()
    ours, member, covered = _flags(f)
    t = E.e3_rows(f, member, covered, ours, scopes=("all",))
    a = t[(t["axis"] == "all") & (t["list"] == "quaia") & (t["denominator"] == "a")].iloc[0]
    m = (f["truth_class"] == "QSO") & covered["quaia"]
    assert a["diff_pp"] == pytest.approx(100 * ((m & ours).sum() - (m & member["quaia"]).sum()) / m.sum())
    assert a["diff_lo"] < a["diff_pp"] < a["diff_hi"]


def test_e3_every_bin_is_listed_and_ge22_is_the_sum_of_the_two_upper_bins():
    f = _frame()
    ours, member, covered = _flags(f)
    t = E.e3_rows(f, member, covered, ours, scopes=("all",))
    one = t[(t["list"] == "catnorth") & (t["denominator"] == "b")]
    assert set(one[one["axis"] == "r_fine"]["bin"]) == set(OS.BIN_ORDER["r_fine"]) and set(one[one["axis"] == "z_fine"]["bin"]) == set(OS.BIN_ORDER["z_fine"])
    ge = one[one["axis"] == "r_ge22"].iloc[0]
    parts = one[(one["axis"] == "r_fine") & one["bin"].isin(E.R_GE22)]
    assert ge["n"] == parts["n"].sum() and ge["k"] == parts["k"].sum() and ge["our_k"] == parts["our_k"].sum()
    # the r bins and the "none" bin partition the QSOs
    assert one[one["axis"] == "r_fine"]["n"].sum() == one[one["axis"] == "all"]["n"].iloc[0]


def test_e3_small_cells_show_counts_only():
    f = _frame().iloc[:60]
    ours, member, covered = _flags(f)
    t = E.e3_rows(f, member, covered, ours, scopes=("all",))
    small = t[t["small_cell"]]
    assert len(small) > 0 and small["rate"].isna().all() and small["lo"].isna().all() and small["our_rate"].isna().all() and small["diff_pp"].isna().all()
    assert (small["n"] < SM.MIN_CELL).all() and (small["k"] >= 0).all()
    big = t[~t["small_cell"]]
    assert big["rate"].notna().all()


def test_e3_highb_scope_keeps_only_high_latitude_objects():
    f = _frame()
    ours, member, covered = _flags(f)
    t = E.e3_rows(f, member, covered, ours)
    h = t[(t["scope"] == "highb") & (t["axis"] == "all") & (t["list"] == "gaia_dsc") & (t["denominator"] == "b")].iloc[0]
    assert h["n"] == ((f["truth_class"] == "QSO") & f["highb"]).sum()


def test_default_point_rows_agree_and_a_difference_stops_the_run():
    f = _frame()
    ours, member, covered = _flags(f)
    st = SM.strata(f)
    mask = covered["catnorth"] & st[("20-20.5", "highb")]
    memb = member["catnorth"]
    o = {"our_fusion": ours, "our_fusion_argmax": ours}
    rows_p, rows_r = [], []
    for name in o:
        for cls in E.CLASSES:
            m = mask & (f["truth_class"] == cls)
            n, ko, kl = int(m.sum()), int((m & ours).sum()), int((m & memb).sum())
            both = int((m & ours & memb).sum())
            rows_p.append(dict(a=name, b="catnorth", denominator="a", class_group=cls, g_stratum="20-20.5", b_stratum="highb", both=both, a_only=ko - both, b_only=kl - both, neither=n - ko - kl + both))
    for cls in E.CLASSES:
        m = mask & (f["truth_class"] == cls)
        rows_r.append(dict(comparator="catnorth", denominator="a", class_group=cls, g_stratum="20-20.5", b_stratum="highb", n=int(m.sum()), k=int((m & memb).sum())))
    paired, rates = pd.DataFrame(rows_p), pd.DataFrame(rows_r)
    out = E.default_point_rows("T1", "catnorth", "20-20.5", mask, f, o, memb, paired, rates)
    assert len(out) == 6 and all(r["equal"] for r in out)
    bad = paired.copy()
    bad.loc[0, "a_only"] += 1
    with pytest.raises(RuntimeError, match="differ from M2"):
        E.default_point_rows("T1", "catnorth", "20-20.5", mask, f, o, memb, bad, rates)
    bad_r = rates.copy()
    bad_r.loc[1, "k"] += 1
    with pytest.raises(RuntimeError, match="differ from M2"):
        E.default_point_rows("T1", "catnorth", "20-20.5", mask, f, o, memb, paired, bad_r)
    with pytest.raises(RuntimeError, match="matching row"):
        E.default_point_rows("T1", "catnorth", "20-20.5", mask, f, o, memb, paired.iloc[1:], rates)


# --- end to end on a synthetic benchmark ----------------------------------------------------------------------------------------------------------------------------
def _world(tmp_path, n=1800, seed=0):
    """A small sky benchmark: files in the layout of ``sdss_sky``; the M2 tables are produced by score_m2's own functions from the same objects (so the self-checks have a record to compare with)."""
    rng = np.random.default_rng(seed)
    ids = [f"SKY{i:06d}" for i in range(n)]
    cls = rng.choice(["QSO", "STAR", "GALAXY"], n, p=[.4, .3, .3])
    g = rng.uniform(19.0, 21.5, n)
    g[rng.random(n) < 0.03] = np.nan
    truth = pd.DataFrame({"benchmark_id": ids, "truth_class": cls, "gal_b": rng.choice([-60.0, -45.0, 45.0, 60.0, 8.0], n), "dec": rng.uniform(-40, 60, n),
                          "z": np.where(cls == "QSO", rng.uniform(0.2, 4.5, n), np.nan)})
    split = np.array(["train"] * n)
    manifest = pd.DataFrame({"benchmark_id": ids, "split": split})
    root = tmp_path / "bench" / "catalog_features"
    root.mkdir(parents=True)
    dsc = rng.dirichlet([1, 1, 1], n)
    gaia = pd.DataFrame({"benchmark_id": ids, "phot_g_mean_mag": g, "PQSO": dsc[:, 0], "PGal": dsc[:, 1], "PSS": dsc[:, 2], "QSO": (rng.random(n) < 0.2).astype(int), "pmra": rng.normal(0, 5, n), "pmdec": rng.normal(0, 5, n)})
    gaia.to_csv(root / "gaia_dr3_trd.csv.gz", index=False)
    r = rng.uniform(18.5, 23.5, n)
    have = rng.random(n) < 0.9
    pd.DataFrame({"benchmark_id": np.array(ids)[have], "flux_r": (10 ** ((22.5 - r) / 2.5))[have], "nobs_r": 3, "type": "PSF", "_sep_arcsec": 0.1}).to_csv(root / "desi_legacy_trd.csv.gz", index=False)
    pd.DataFrame({"benchmark_id": ids, "W1mag": 16.0, "W2mag": 15.0, "_sep_arcsec": 0.2}).to_csv(root / "allwise_trd.csv.gz", index=False)
    for name in ("galex_trd", "panstarrs1_trd", "twomass_trd"):
        pd.DataFrame({"benchmark_id": ids[: n // 2]}).to_csv(root / f"{name}.csv.gz", index=False)
    truth.to_csv(tmp_path / "truth.csv", index=False)
    manifest.to_csv(tmp_path / "manifest.csv", index=False)
    # our label and probabilities
    qso = cls == "QSO"
    score = np.clip(np.where(qso, 0.35 + 0.55 * rng.random(n), 0.6 * rng.random(n)), 0, 1)
    score = np.round(score, 3)
    miss = rng.random(n) < 0.05
    post = np.where(miss, np.nan, score)
    label = pd.DataFrame({"benchmark_id": ids, "fusion_class": np.where(score > 0.55, "QSO", np.where(score > 0.3, "GALAXY", "STAR")), "fusion_argmax_class": np.where(score > 0.5, "QSO", "STAR")})
    label.to_csv(tmp_path / "our_label.csv", index=False)
    lab_sha = hashlib.sha256((tmp_path / "our_label.csv").read_bytes()).hexdigest()
    prob = pd.DataFrame({"benchmark_id": ids, "p_qso": post, "p_qso_training_prior": np.round(np.clip(score * 0.9, 0, 1), 3), "likelihood_qso": np.where(score > 0.2, score, np.nan)})
    prob.to_csv(tmp_path / "our_prob.csv", index=False)
    (tmp_path / "our_prob.sha256").write_text(hashlib.sha256((tmp_path / "our_prob.csv").read_bytes()).hexdigest() + "\n")
    (tmp_path / "derive_info.json").write_text(json.dumps({"label_sha256": lab_sha, "reproduction": {"rows": n, "differ_fusion_class": 0, "differ_fusion_status": 0}}))
    # lists
    cfg = {"catnorth": {"dec_gt": -30, "g_max": 21}, "quaia": {"g_max": 20.5}, "quaia_g20": {"g_max": 20.0}, "shu_c75": {"needs_gaia": True}}
    (tmp_path / "coverage.json").write_text(json.dumps(cfg))
    frame = SM.build_frame(manifest, truth, gaia)
    ours, _ = SM.our_flags(frame, label, {"fusion": "fusion_class", "fusion_argmax": "fusion_argmax_class"})
    member, covered = dict(ours), {k: pd.Series(True, index=frame.index) for k in ours}
    gm, gc = SM.gaia_flags(frame)
    member.update(gm)
    covered.update(gc)
    mem_args = []
    for name in ("catnorth", "quaia", "shu_c75"):
        cov = SM.coverage_mask(frame, cfg[name])
        # a list finds quasars and rarely a star, inside what it can see; the first 3 STARs of the sample are false positives for the cells to have a k > 0 somewhere
        p = np.where(frame["truth_class"] == "QSO", 0.55, 0.01)
        flag = pd.Series(rng.random(len(frame)) < p, index=frame.index) & cov
        member[name], covered[name] = flag, cov
        pd.DataFrame({"benchmark_id": frame["benchmark_id"], "status": np.where(flag, "member", "not_member"), "sep_arcsec": np.nan, "n_within": 0, "list_row": np.nan}).to_csv(tmp_path / f"membership_{name}.csv", index=False)
        mem_args += ["--membership", f"{name}={tmp_path / f'membership_{name}.csv'}"]
    SM.rate_table(frame, member, covered).to_csv(tmp_path / "m2_rates.csv", index=False, float_format="%.6f")
    paired = pd.concat([SM.paired_table(frame, o, b, member, covered) for o in ours for b in member if b != o and not b.startswith("our_")], ignore_index=True)
    paired.to_csv(tmp_path / "m2_paired.csv", index=False, float_format="%.6f")
    osf = OS.build(manifest, truth, root)
    OS.rates_table(osf.merge(label, on="benchmark_id"), "fusion", "fusion_class").to_csv(tmp_path / "rates_fusion.csv", index=False)
    return mem_args, lab_sha


def _run(tmp_path, mem_args, lab_sha, monkeypatch, out="res", boot=80, extra=()):
    monkeypatch.setattr(E.M, "require_lock", lambda c: "f" * 40)
    argv = ["--truth", str(tmp_path / "truth.csv"), "--manifest", str(tmp_path / "manifest.csv"), "--catalog-root", str(tmp_path / "bench" / "catalog_features"), "--our-label", str(tmp_path / "our_label.csv"),
            "--label-sha256", lab_sha, "--our-prob", str(tmp_path / "our_prob.csv"), "--coverage", str(tmp_path / "coverage.json"), *mem_args, "--m2-paired", str(tmp_path / "m2_paired.csv"),
            "--m2-rates", str(tmp_path / "m2_rates.csv"), "--ourside-rates", str(tmp_path / "rates_fusion.csv"), "--prereg-commit", "abc", "--boot", str(boot), "--out", str(tmp_path / out), *extra]
    return E.main(argv)


def test_end_to_end_on_a_synthetic_benchmark(tmp_path, monkeypatch):
    mem, sha = _world(tmp_path)
    assert _run(tmp_path, mem, sha, monkeypatch) == 0
    out = tmp_path / "res"
    for f in ("e1_curves.csv", "e1_matched.csv", "e1_fixed_thresholds.csv", "e1_default_point.csv", "e1_info.json", "e3_lists_rates.csv", "e3_checks.csv", "run_info.json"):
        assert (out / f).exists(), f
    m = pd.read_csv(out / "e1_matched.csv")
    assert len(m) == len(E.CELLS) * len(E.SCORES) and set(m["cell"]) == {c[0] for c in E.CELLS}
    d = pd.read_csv(out / "e1_default_point.csv")
    assert d["equal"].all() and len(d) == len(E.CELLS) * 2 * 3
    chk = pd.read_csv(out / "e3_checks.csv")
    assert chk["equal"].all() and set(chk["check"]) == {"e3_total_vs_m2_rates", "our_e3_vs_ourside_table"}
    info = json.loads((out / "e1_info.json").read_text())
    assert info["seed"] == E.SEED and info["boot"] == 80 and "upper bound" in info["limitation"] and info["prereg_commit"] == "f" * 40
    # the truth is read for scoring only: the curves hold no object-level column
    assert "benchmark_id" not in pd.read_csv(out / "e1_curves.csv").columns
    # an independent recomputation of one cell's matched point with plain numpy
    frame = SM.build_frame(pd.read_csv(tmp_path / "manifest.csv"), pd.read_csv(tmp_path / "truth.csv"), pd.read_csv(tmp_path / "bench" / "catalog_features" / "gaia_dr3_trd.csv.gz"))
    prob = pd.read_csv(tmp_path / "our_prob.csv").set_index("benchmark_id")
    mem_t = pd.read_csv(tmp_path / "membership_catnorth.csv").set_index("benchmark_id")["status"].eq("member")
    cfg = json.loads((tmp_path / "coverage.json").read_text())
    msk = SM.coverage_mask(frame, cfg["catnorth"]) & SM.strata(frame)[("20-20.5", "highb")]
    sub = frame[msk]
    s = prob["p_qso"].reindex(sub["benchmark_id"]).to_numpy()
    flag = mem_t.reindex(sub["benchmark_id"]).to_numpy()
    tc = sub["truth_class"].to_numpy()
    k = int(flag[tc == "STAR"].sum())
    star = np.where(np.isfinite(s[tc == "STAR"]), s[tc == "STAR"], -np.inf)
    srt = np.sort(star)[::-1]
    cut = srt[k] if k < len(srt) else -np.inf
    want = int((np.where(np.isfinite(s[tc == "QSO"]), s[tc == "QSO"], -np.inf) > cut).sum())
    row = m[(m["cell"] == "T1") & (m["score"] == "post")].iloc[0]
    assert row["match_C_n"] == want and row["list_star_n"] == k and row["list_qso_n"] == int(flag[tc == "QSO"].sum())


def test_end_to_end_is_reproducible(tmp_path, monkeypatch):
    mem, sha = _world(tmp_path)
    _run(tmp_path, mem, sha, monkeypatch, out="r1")
    _run(tmp_path, mem, sha, monkeypatch, out="r2")
    for f in ("e1_curves.csv", "e1_matched.csv", "e1_fixed_thresholds.csv", "e3_lists_rates.csv", "e1_default_point.csv"):
        assert (tmp_path / "r1" / f).read_bytes() == (tmp_path / "r2" / f).read_bytes()


def test_a_wrong_label_hash_or_a_tampered_probability_table_stops_before_any_output(tmp_path, monkeypatch):
    mem, sha = _world(tmp_path)
    with pytest.raises(RuntimeError, match="not the locked"):
        _run(tmp_path, mem, "0" * 64, monkeypatch)
    assert not (tmp_path / "res").exists()
    p = tmp_path / "our_prob.csv"
    p.write_text(p.read_text().replace("0.", "0.0", 1))
    with pytest.raises(ValueError, match="SHA-256"):
        _run(tmp_path, mem, sha, monkeypatch)
    assert not (tmp_path / "res").exists()


def test_a_probability_table_that_did_not_reproduce_l_is_refused(tmp_path, monkeypatch):
    mem, sha = _world(tmp_path)
    info = json.loads((tmp_path / "derive_info.json").read_text())
    info["reproduction"]["differ_fusion_class"] = 2
    (tmp_path / "derive_info.json").write_text(json.dumps(info))
    with pytest.raises(ValueError, match="does not reproduce L"):
        _run(tmp_path, mem, sha, monkeypatch)
    info["reproduction"]["differ_fusion_class"] = 0
    info["label_sha256"] = "1" * 64
    (tmp_path / "derive_info.json").write_text(json.dumps(info))
    with pytest.raises(ValueError, match="another label table"):
        _run(tmp_path, mem, sha, monkeypatch)


def test_a_list_membership_table_with_a_probability_column_is_refused_end_to_end(tmp_path, monkeypatch):
    mem, sha = _world(tmp_path)
    p = tmp_path / "membership_catnorth.csv"
    t = pd.read_csv(p)
    t["p_QSO_mean"] = 0.5
    t.to_csv(p, index=False)
    with pytest.raises(ValueError, match="probability-like"):
        _run(tmp_path, mem, sha, monkeypatch)


def test_a_record_that_disagrees_with_the_data_stops_the_run(tmp_path, monkeypatch):
    mem, sha = _world(tmp_path)
    r = pd.read_csv(tmp_path / "m2_rates.csv")
    i = r[(r["comparator"] == "catnorth") & (r["denominator"] == "a") & (r["class_group"] == "STAR") & (r["g_stratum"] == "20-20.5") & (r["b_stratum"] == "highb")].index[0]
    r.loc[i, "k"] += 1
    r.to_csv(tmp_path / "m2_rates.csv", index=False)
    with pytest.raises(RuntimeError, match="differ from M2"):
        _run(tmp_path, mem, sha, monkeypatch)
    # the our-side table of the evaluation is the second record
    mem, sha = _world(tmp_path / "second")
    (tmp_path / "second").mkdir(exist_ok=True)
    o = pd.read_csv(tmp_path / "second" / "rates_fusion.csv")
    j = o[(o["scope"] == "highb") & (o["truth_class"] == "QSO") & (o["axis"] == "r_fine") & (o["bin"] == "19-20")].index[0]
    o.loc[j, "k"] += 1
    o.to_csv(tmp_path / "second" / "rates_fusion.csv", index=False)
    with pytest.raises(RuntimeError, match="E3 check"):
        _run(tmp_path / "second", mem, sha, monkeypatch)


def test_e3_checks_pass_on_consistent_records_and_report_each_check():
    f = _frame()
    ours, member, covered = _flags(f)
    t = E.e3_rows(f, member, covered, ours)
    rates = pd.concat([pd.DataFrame(dict(comparator=name, denominator=den, class_group="QSO", g_stratum="all", b_stratum=sc, n=g["n"].iloc[0], k=g["k"].iloc[0]) for (name, den, sc), g in
                                    t[t["axis"] == "all"].groupby(["list", "denominator", "scope"]))], ignore_index=True)
    ours_rows = t[(t["list"] == "catnorth") & (t["denominator"] == "b") & (t["axis"].isin(["all", "r_fine", "z_fine"]))]
    ourside = pd.DataFrame(dict(label="fusion", scope=ours_rows["scope"], truth_class="QSO", axis=ours_rows["axis"], bin=ours_rows["bin"], n=ours_rows["n"], k=ours_rows["our_k"]))
    out = E.e3_checks(t, rates, ourside)
    assert out["equal"].all() and (out["check"] == "our_e3_vs_ourside_table").sum() == len(t[(t["list"] == "catnorth") & (t["denominator"] == "b")])
    bad = ourside.copy()
    bad.iloc[3, bad.columns.get_loc("k")] += 1
    with pytest.raises(RuntimeError, match="E3 check"):
        E.e3_checks(t, rates, bad)


# --- added after the mutation run of the tool: pieces the first tests did not pin down ---------------------------------------------------------------------------------
def test_e1_cell_interval_and_sd_are_the_percentiles_and_sd_of_the_same_replicates():
    sub, flag = _sub()
    seq = np.random.SeedSequence(77)
    _, rows, _ = E.e1_cell("T9", "x", "g", sub, flag, E.SCORES, 400, seq)
    truth = sub["truth_class"].to_numpy()
    q, s_ = truth == "QSO", truth == "STAR"
    arrays = {}
    for name, col in E.SCORES.items():
        v = E.prepare_scores(sub[col])
        v = np.where(np.isfinite(v), v, -np.inf)  # a missing score is "never above any threshold"
        arrays[name] = (v[q], v[s_])
    d = E.bootstrap_d(arrays, flag[q].astype(int), flag[s_].astype(int), 400, np.random.default_rng(seq))
    for name in E.SCORES:
        r = rows[rows["score"] == name].iloc[0]
        assert r["ref_boot_D_lo"] == pytest.approx(np.percentile(d[name], 2.5)) and r["ref_boot_D_hi"] == pytest.approx(np.percentile(d[name], 97.5))
        assert r["ref_boot_D_sd"] == pytest.approx(np.std(d[name], ddof=1))


def test_a_missing_score_is_counted_below_every_threshold_in_the_bootstrap_too():
    # the lik column of _sub() is missing for p <= 0.5: if NaN were left in, np.sort would put it first and the cut of a replicate would become NaN
    sub, flag = _sub()
    assert sub["likelihood_qso"].isna().sum() > 10
    _, rows, _ = E.e1_cell("T9", "x", "g", sub, flag, {"lik": "likelihood_qso"}, 300, np.random.SeedSequence(3))
    sub2 = sub.copy()
    sub2["likelihood_qso"] = sub2["likelihood_qso"].fillna(0.0)  # a score of 0 is below every positive threshold, as a missing one is
    _, rows2, _ = E.e1_cell("T9", "x", "g", sub2, flag, {"lik": "likelihood_qso"}, 300, np.random.SeedSequence(3))
    a, b = rows.iloc[0], rows2.iloc[0]
    assert (a["ref_boot_D_lo"], a["ref_boot_D_hi"], a["ref_boot_D_sd"]) == pytest.approx((b["ref_boot_D_lo"], b["ref_boot_D_hi"], b["ref_boot_D_sd"]))


def test_the_smallest_denominator_that_shows_a_rate_is_thirty():
    assert np.isnan(E._ci(5, SM.MIN_CELL - 1)[0])
    r, lo, hi = E._ci(5, SM.MIN_CELL)
    assert SM.MIN_CELL == 30 and r == 5 / SM.MIN_CELL and lo < r < hi


@pytest.mark.parametrize("col", ["qso_probs", "probmean", "PROB_QSO_mean", "p_qso", "prob", "Pqso"])
def test_substring_probability_names_are_refused_too(col):
    with pytest.raises(ValueError, match="probability-like"):
        E.reject_list_probability_columns(["benchmark_id", "status", col], "quaia")


def test_ge22_is_the_observed_r_at_or_above_22_counted_directly():
    f = _frame()
    ours, member, covered = _flags(f)
    t = E.e3_rows(f, member, covered, ours, scopes=("all",))
    ge = t[(t["axis"] == "r_ge22") & (t["list"] == "catnorth") & (t["denominator"] == "b")].iloc[0]
    q = f["truth_class"] == "QSO"
    direct = q & (f["r"] >= 22.0)  # NaN compares False: "no r" is not in the bin
    assert ge["bin"] == ">=22" and ge["n"] == direct.sum() and ge["k"] == (direct & member["catnorth"]).sum() and ge["our_k"] == (direct & ours).sum()
    assert direct.sum() > 20 and set(E.R_GE22) == {"22-23", ">=23"}


def test_reversed_point_reports_the_star_and_galaxy_counts_in_their_own_columns():
    # 6 QSOs, the list finds the 2 highest-scoring ones; the strictest threshold that still finds 2 QSOs is 0.8: it holds 2 STARs and no GALAXY
    sub = pd.DataFrame({"truth_class": ["QSO"] * 6 + ["STAR"] * 4 + ["GALAXY"] * 3,
                        "p_qso": [0.9, 0.8, 0.7, 0.6, 0.5, 0.4, 0.85, 0.82, 0.1, 0.1, 0.3, 0.2, 0.1]})
    sub["p_qso_training_prior"] = sub["likelihood_qso"] = sub["p_qso"]
    flag = np.zeros(len(sub), bool)
    flag[[0, 1]] = True
    _, rows, _ = E.e1_cell("T9", "x", "g", sub, flag, {"post": "p_qso"}, 20, np.random.SeedSequence(1))
    r = rows.iloc[0]
    assert r["reached"] and r["rev_t"] == 0.8 and r["rev_C_n"] == 2 and r["rev_F_star_n"] == 2 and r["rev_F_gal_n"] == 0
    # the matched point in the other direction: the list holds one STAR (flag it) -> the cut is the 2nd highest STAR score
    flag[6] = True
    _, rows, _ = E.e1_cell("T9", "x", "g", sub, flag, {"post": "p_qso"}, 20, np.random.SeedSequence(1))
    r = rows.iloc[0]
    assert r["match_k"] == 1 and r["match_F_star_n"] <= 1 and r["match_F_gal_n"] == 0


def test_default_point_rows_check_our_count_against_m2_even_when_n_and_the_list_count_agree():
    f = _frame()
    ours, member, covered = _flags(f)
    st = SM.strata(f)
    mask = covered["catnorth"] & st[("20-20.5", "highb")]
    memb = member["catnorth"]
    o = {"our_fusion": ours}
    rows_p, rows_r = [], []
    for cls in E.CLASSES:
        m = mask & (f["truth_class"] == cls)
        n, ko, kl = int(m.sum()), int((m & ours).sum()), int((m & memb).sum())
        both = int((m & ours & memb).sum())
        rows_p.append(dict(a="our_fusion", b="catnorth", denominator="a", class_group=cls, g_stratum="20-20.5", b_stratum="highb", both=both, a_only=ko - both, b_only=kl - both, neither=n - ko - kl + both))
        rows_r.append(dict(comparator="catnorth", denominator="a", class_group=cls, g_stratum="20-20.5", b_stratum="highb", n=n, k=kl))
    paired, rates = pd.DataFrame(rows_p), pd.DataFrame(rows_r)
    assert all(r["equal"] for r in E.default_point_rows("T1", "catnorth", "20-20.5", mask, f, o, memb, paired, rates))
    bad = paired.copy()
    i = int(bad.index[bad["neither"] > 0][0])
    bad.loc[i, "a_only"] += 1
    bad.loc[i, "neither"] -= 1  # M2's record says ours found one more object; n and the list count are unchanged
    with pytest.raises(RuntimeError, match="differ from M2"):
        E.default_point_rows("T1", "catnorth", "20-20.5", mask, f, o, memb, bad, rates)


def test_each_cell_gets_its_own_stream_of_the_locked_seed(tmp_path, monkeypatch):
    mem, sha = _world(tmp_path)
    seen = []
    real = E.e1_cell

    def spy(cell, lst, g, sub, flag, score_cols, B, seed_seq):
        seen.append((cell, seed_seq.entropy, seed_seq.spawn_key))
        return real(cell, lst, g, sub, flag, score_cols, B, seed_seq)

    monkeypatch.setattr(E, "e1_cell", spy)
    assert _run(tmp_path, mem, sha, monkeypatch, boot=30) == 0
    assert seen == [(c[0], E.SEED, (i,)) for i, c in enumerate(E.CELLS)] and E.SEED == 20261210


def _ids_frame_and_table(tmp_path, ids):
    frame = pd.DataFrame({"benchmark_id": ["a", "b", "c"], "x": [1, 2, 3]})
    t = pd.DataFrame({"benchmark_id": ids})
    for col in E.SCORES.values():
        t[col] = 0.5
    p = tmp_path / "p.csv"
    t.to_csv(p, index=False)
    return frame, p


def test_the_probability_table_must_hold_exactly_the_train_ids_once(tmp_path):
    frame, p = _ids_frame_and_table(tmp_path, ["a", "b", "c"])
    assert list(E.load_scores(frame, p)["p_qso"]) == [0.5, 0.5, 0.5]
    for ids in (["a", "b"], ["a", "b", "c", "d"], ["a", "b", "x"]):
        frame, p = _ids_frame_and_table(tmp_path, ids)
        with pytest.raises(ValueError, match="exactly the train ids"):
            E.load_scores(frame, p)
    frame, p = _ids_frame_and_table(tmp_path, ["a", "b", "b", "c"])
    with pytest.raises(ValueError, match="exactly the train ids"):
        E.load_scores(frame, p)
    frame, p = _ids_frame_and_table(tmp_path, ["a", "b", "c"])
    t = pd.read_csv(p).drop(columns=["likelihood_qso"])
    t.to_csv(p, index=False)
    with pytest.raises(ValueError, match="lacks"):
        E.load_scores(frame, p)


# --- the fixed-threshold table (specification section 7) ---------------------------------------------------------------------------------------------------------
def _fixed_cell(n_flag_star=1):
    """30 QSOs, 36 STARs, 32 GALAXYs with scores chosen so that every threshold is a hand calculation.
    STAR scores (descending): .95 .90 .50 .20 .10 .10 and 30 x .01; GALAXY: .92 .3 .3 .05 and 28 x .02;
    QSO: 6 x .99, 4 x .93, 5 x .91, 5 x .70, 4 x .40, 3 x .15, 3 missing.  The list finds 4/4/0/2/1/0 of those QSO groups + 1 of the missing = 12, and the first ``n_flag_star`` STARs."""
    q = [0.99] * 6 + [0.93] * 4 + [0.91] * 5 + [0.70] * 5 + [0.40] * 4 + [0.15] * 3 + [np.nan] * 3
    st = [0.95, 0.90, 0.50, 0.20, 0.10, 0.10] + [0.01] * 30
    ga = [0.92, 0.3, 0.3, 0.05] + [0.02] * 28
    sub = pd.DataFrame({"truth_class": ["QSO"] * len(q) + ["STAR"] * len(st) + ["GALAXY"] * len(ga), "p_qso": q + st + ga})
    sub["p_qso_training_prior"] = sub["p_qso"]
    flag = np.zeros(len(sub), bool)
    for lo, n in ((0, 4), (6, 4), (15, 2), (20, 1), (27, 1)):  # indices into the QSO block: 4 of the .99, 4 of the .93, 2 of the .70, 1 of the .40, 1 missing
        flag[lo:lo + n] = True
    flag[len(q):len(q) + n_flag_star] = True
    assert flag[:30].sum() == 12
    return sub, flag


def _fx(sub, flag, js=E.J_VALUES, cols=None):
    return E.fixed_threshold_rows("T9", "catnorth", "20-20.5", sub, flag, cols or {"post": "p_qso"}, js)


def test_fixed_thresholds_by_hand():
    sub, flag = _fixed_cell()
    f = _fx(sub, flag)
    assert list(f["j"]) == [0, 1, 2] and list(f["matched_k"]) == [False, True, False] and set(f["k"]) == {1}
    assert list(f["t"]) == [0.99, 0.91, 0.70]
    assert list(zip(f["both"], f["ours_only"], f["list_only"], f["neither"])) == [(4, 2, 8, 16), (8, 7, 4, 11), (10, 10, 2, 8)]
    assert list(f["ours_qso_n"]) == [6, 15, 20] and set(f["list_qso_n"]) == {12} and set(f["n_qso"]) == {30}
    assert list(f["ours_star_n"]) == [0, 1, 2] and list(f["ours_gal_n"]) == [0, 1, 1]
    assert list(f["diff_pp"].round(9)) == [round(100 * x, 9) for x in (-6 / 30, 3 / 30, 8 / 30)]
    for _, r in f.iterrows():
        d, lo, hi = SM.newcombe_paired(int(r["both"]), int(r["ours_only"]), int(r["list_only"]), int(r["neither"]))
        assert (r["diff_pp"], r["diff_lo_pp"], r["diff_hi_pp"]) == pytest.approx((100 * d, 100 * lo, 100 * hi))
        assert r["mcnemar_p"] == pytest.approx(SM.exact_mcnemar(int(r["ours_only"]), int(r["list_only"])))
        # our false positives against the denominators of the class, the list's own repeated on every row
        assert (r["ours_star_lo"], r["ours_star_hi"]) == pytest.approx(SM.clopper_pearson(int(r["ours_star_n"]), 36))
        assert (r["ours_gal_lo"], r["ours_gal_hi"]) == pytest.approx(SM.clopper_pearson(int(r["ours_gal_n"]), 32))
        assert (r["list_star_n"], r["list_gal_n"]) == (1, 0) and r["list_star_rate"] == pytest.approx(1 / 36) and (r["list_gal_lo"], r["list_gal_hi"]) == pytest.approx(SM.clopper_pearson(0, 32))
        assert r["C_ours"] == pytest.approx(r["ours_qso_n"] / 30) and r["C_list"] == pytest.approx(12 / 30)


def test_the_missing_score_of_a_qso_is_never_ours_even_when_the_list_found_it():
    sub, flag = _fixed_cell()
    f = _fx(sub, flag)
    assert (f["list_only"] >= 1).all()  # the flagged QSO without a score is "list only" at every threshold
    sub["p_qso"] = np.nan  # nothing scored at all: nobody is ours, the threshold falls back to +inf
    g = _fx(sub, flag)
    assert (g["ours_qso_n"] == 0).all() and (g["ours_star_n"] == 0).all() and np.isinf(g["t"]).all() and (g["list_only"] == 12).all()


def test_matched_k_is_read_from_the_list_side_counts_and_added_outside_the_three():
    sub, flag = _fixed_cell(n_flag_star=2)
    f = _fx(sub, flag)
    assert set(f["k"]) == {2} and list(f["matched_k"]) == [False, False, True]
    sub, flag = _fixed_cell(n_flag_star=0)
    f = _fx(sub, flag)
    assert set(f["k"]) == {0} and list(f["matched_k"]) == [True, False, False]
    sub, flag = _fixed_cell(n_flag_star=5)  # outside {0, 1, 2}: the row j = k = 5 is added
    f = _fx(sub, flag)
    assert list(f["j"]) == [0, 1, 2, 5] and list(f["matched_k"]) == [False, False, False, True]
    assert f.iloc[-1]["ours_star_n"] == 4  # .95 .90 .50 .20 are in; the two stars tied at .10 enter together (6 > 5), so the actual count stays below j = 5
    f2 = _fx(sub, flag, js=(1, 1, 0))  # a repeated j gives one row
    assert list(f2["j"]) == [0, 1, 5]


def test_a_tie_of_stars_enters_together_so_the_actual_count_can_be_below_j():
    qs = [0.99] * 5 + [0.60] * 20 + [0.30] * 5
    st = [0.90, 0.90, 0.20] + [0.01] * 30
    sub = pd.DataFrame({"truth_class": ["QSO"] * len(qs) + ["STAR"] * len(st), "p_qso": qs + st})
    flag = np.zeros(len(sub), bool)
    f = _fx(sub, flag, js=(0, 1, 2, 3))
    # j = 1 cannot split the two stars at .90: the loosest threshold with at most one star is the one above them (.99), 0 stars.
    # j = 3 would also allow the star at .20, but the QSOs are all found at .30 already: among equal completeness the highest threshold is taken, so the actual count stays at 2
    assert list(f["ours_star_n"]) == [0, 0, 2, 2] and list(f["ours_qso_n"]) == [5, 5, 30, 30] and list(f["t"]) == [0.99, 0.99, 0.30, 0.30]


def test_a_small_qso_denominator_keeps_the_counts_and_drops_the_statistics():
    sub, flag = _fixed_cell()
    keep = sub[(sub["truth_class"] != "QSO") | (np.arange(len(sub)) < 12)]
    f = _fx(keep, flag[keep.index.to_numpy()])
    assert (f["n_qso"] == 12).all() and f["diff_pp"].isna().all() and f["diff_lo_pp"].isna().all() and f["mcnemar_p"].isna().all() and f["C_ours"].isna().all()
    assert (f["ours_qso_n"] >= 0).all() and f["diff_pp_ge_m3"].isna().all()  # counts stay, and no verdict-like flag without a number


def test_the_q1_margin_flags_are_plain_comparisons_of_the_point_and_the_lower_end():
    sub, flag = _fixed_cell()
    f = _fx(sub, flag)
    for _, r in f.iterrows():
        assert r["diff_pp_ge_m3"] == (r["diff_pp"] >= E.Q1_MARGIN_PP - E.Q1_TOL) and r["diff_lo_ge_m3"] == (r["diff_lo_pp"] >= E.Q1_MARGIN_PP - E.Q1_TOL)
    assert E.Q1_MARGIN_PP == -3.0
    assert list(f["diff_pp_ge_m3"]) == [False, True, True]  # -20, +10, +26.7 %p
    assert list(f["diff_lo_ge_m3"]) == [False, False, True]  # lower ends -38.8, -11.8, +4.4 %p


def test_fixed_rows_refuse_an_unknown_truth_class():
    sub, flag = _fixed_cell()
    sub.loc[0, "truth_class"] = "UNKNOWN"
    with pytest.raises(ValueError, match="not QSO / STAR / GALAXY"):
        _fx(sub, flag)


def test_the_cells_of_the_auxiliary_list_are_called_x1_and_x2_not_the_e7b_strata():
    assert [c[0] for c in E.CELLS] == ["T1", "T2", "T3", "X1", "X2"] and E.J_VALUES == (0, 1, 2)


def _rates(k, lst="catnorth", g="20-20.5"):
    rows = [dict(comparator=lst, denominator="a", class_group=cls, g_stratum=g, b_stratum="highb", n=100, k=kk) for cls, kk in (("QSO", 50), ("STAR", k), ("GALAXY", 0))]
    # the same cell under the other denominator and the other |b| stratum: different counts that must never be read
    rows += [dict(comparator=lst, denominator="b", class_group="STAR", g_stratum=g, b_stratum="highb", n=200, k=k + 7), dict(comparator=lst, denominator="a", class_group="STAR", g_stratum=g, b_stratum="all", n=300, k=k + 9)]
    return pd.DataFrame(rows)


def test_the_list_star_count_must_equal_the_one_of_m2_rates():
    E.check_k_against_m2("T1", "catnorth", "20-20.5", 1, _rates(1))
    with pytest.raises(RuntimeError, match=r"\(1\) differ from m2_rates.csv \(0\)"):
        E.check_k_against_m2("T1", "catnorth", "20-20.5", 1, _rates(0))
    with pytest.raises(RuntimeError, match="0 STAR rows"):
        E.check_k_against_m2("T1", "catnorth", "20.5-21", 1, _rates(1))  # another G stratum: no row to compare with
    with pytest.raises(RuntimeError, match="0 STAR rows"):
        E.check_k_against_m2("T1", "quaia", "20-20.5", 1, _rates(1))
    dup = pd.concat([_rates(1), _rates(1)])
    with pytest.raises(RuntimeError, match="2 STAR rows"):
        E.check_k_against_m2("T1", "catnorth", "20-20.5", 1, dup)
    # the QSO and GALAXY rows of the same cell are not read as the STAR count
    mixed = _rates(1)
    mixed.loc[mixed["class_group"] == "QSO", "k"] = 99
    E.check_k_against_m2("T1", "catnorth", "20-20.5", 1, mixed)


def _checked_pair():
    sub, flag = _fixed_cell()
    cols = {"post": "p_qso", "fusion": "p_qso_training_prior"}
    _, matched, _ = E.e1_cell("T9", "catnorth", "20-20.5", sub, flag, cols, 20, np.random.SeedSequence(1))
    fixed = E.fixed_threshold_rows("T9", "catnorth", "20-20.5", sub, flag, cols)
    return fixed, matched


def test_the_fixed_table_agrees_with_the_matched_point_and_the_self_checks_pass():
    fixed, matched = _checked_pair()
    E.check_fixed_rows(fixed, matched)
    mk = fixed[fixed["matched_k"] & (fixed["score"] == "post")].iloc[0]
    m = matched[matched["score"] == "post"].iloc[0]
    assert (mk["ours_qso_n"], mk["ours_star_n"], mk["ours_gal_n"], mk["t"], mk["j"]) == (m["match_C_n"], m["match_F_star_n"], m["match_F_gal_n"], m["match_t"], m["match_k"])


def _break(fixed, matched, edit):
    f, m = fixed.copy(), matched.copy()
    edit(f, m)
    with pytest.raises(RuntimeError) as ei:
        E.check_fixed_rows(f, m)
    return str(ei.value)


def test_each_self_check_of_the_fixed_table_catches_its_own_failure():
    fixed, matched = _checked_pair()
    first = fixed.index[(fixed["score"] == "post") & fixed["matched_k"]][0]
    assert "differs from the matched point" in _break(fixed, matched, lambda f, m: m.__setitem__("match_C_n", m["match_C_n"] + 1))
    assert "differs from the matched point" in _break(fixed, matched, lambda f, m: m.__setitem__("match_F_star_n", m["match_F_star_n"] + 1))
    assert "differs from the matched point" in _break(fixed, matched, lambda f, m: m.__setitem__("match_F_gal_n", m["match_F_gal_n"] + 1))
    assert "differs from the matched point" in _break(fixed, matched, lambda f, m: m.__setitem__("match_t", m["match_t"] + 0.01))
    assert "differs from the matched point" in _break(fixed, matched, lambda f, m: m.__setitem__("match_k", m["match_k"] + 1))
    assert "0 matched_k rows" in _break(fixed, matched, lambda f, m: f.__setitem__("matched_k", False))
    assert "2 matched_k rows" in _break(fixed, matched, lambda f, m: f.__setitem__("matched_k", f["matched_k"] | ((f["score"] == "post") & (f["j"] == 0))))
    assert "e1_matched has 0 rows" in _break(fixed, matched, lambda f, m: m.__setitem__("cell", "T0"))
    assert "do not add up" in _break(fixed, matched, lambda f, m: f.__setitem__("neither", f["neither"] + (f.index == first)))
    assert "do not add up" in _break(fixed, matched, lambda f, m: f.__setitem__("list_qso_n", f["list_qso_n"] + (f.index == first)))
    assert "more STAR false positives than j" in _break(fixed, matched, lambda f, m: f.__setitem__("ours_star_n", f["ours_star_n"] + (f["j"] == 0)))  # the j = 0 row shows one STAR
    # a threshold that rises with j, and a count that falls with j
    def raise_t(f, m):
        idx = f.index[(f["score"] == "post") & (f["j"] == 2)][0]
        f.loc[idx, "t"] = 5.0
    assert "not monotone" in _break(fixed, matched, raise_t)

    def fall(f, m):
        idx = f.index[(f["score"] == "post") & (f["j"] == 2)][0]
        f.loc[idx, "ours_gal_n"] = -1
    assert "not monotone" in _break(fixed, matched, fall)


def test_end_to_end_writes_the_fixed_threshold_table_and_the_notes(tmp_path, monkeypatch):
    mem, sha = _world(tmp_path)
    assert _run(tmp_path, mem, sha, monkeypatch) == 0
    out = tmp_path / "res"
    fx = pd.read_csv(out / "e1_fixed_thresholds.csv")
    m = pd.read_csv(out / "e1_matched.csv")
    assert set(fx["cell"]) == {c[0] for c in E.CELLS} and set(fx["score"]) == set(E.SCORES)
    for (cell, name), g in fx.groupby(["cell", "score"]):
        assert g["matched_k"].sum() == 1 and set(g["j"]) >= set(E.J_VALUES) and set(g["k"]) == {int(m[(m["cell"] == cell) & (m["score"] == name)].iloc[0]["list_star_n"])}
    assert not [c for c in m.columns if c.startswith("D_boot")] and {"ref_boot_D_lo", "ref_boot_D_hi", "ref_boot_D_sd", "ref_boot_B", "ref_boot_seed"} <= set(m.columns)
    info = json.loads((out / "e1_info.json").read_text())
    assert "문턱은 이 표본에서 골랐고, 구간은 문턱을 고정한 조건부이다" in info["conditional_interval"] and "Bickel & Freedman 1981" in info["bootstrap_note"] and "upper bound" in info["limitation"]
    assert info["fixed_thresholds"] == {"j": [0, 1, 2], "q1_margin_pp": -3.0}


def test_end_to_end_stops_when_the_list_star_count_differs_from_m2_rates(tmp_path, monkeypatch):
    mem, sha = _world(tmp_path)
    rates = pd.read_csv(tmp_path / "m2_rates.csv")
    sel = (rates["comparator"] == "catnorth") & (rates["class_group"] == "STAR") & (rates["g_stratum"] == "20-20.5") & (rates["b_stratum"] == "highb") & (rates["denominator"] == "a")
    assert sel.sum() == 1
    rates.loc[sel, "k"] += 1
    rates.to_csv(tmp_path / "m2_rates.csv", index=False)
    with pytest.raises(RuntimeError):
        _run(tmp_path, mem, sha, monkeypatch)


def test_a_tie_cell_passes_the_self_checks_with_equal_thresholds_and_equal_counts():
    qs = [0.99] * 5 + [0.60] * 20 + [0.30] * 5
    st = [0.90, 0.90, 0.20] + [0.01] * 30
    sub = pd.DataFrame({"truth_class": ["QSO"] * len(qs) + ["STAR"] * len(st), "p_qso": qs + st})
    sub["p_qso_training_prior"] = sub["p_qso"]
    flag = np.zeros(len(sub), bool)
    flag[:3] = True
    cols = {"post": "p_qso"}
    _, matched, _ = E.e1_cell("T9", "x", "g", sub, flag, cols, 20, np.random.SeedSequence(1))
    fixed = E.fixed_threshold_rows("T9", "x", "g", sub, flag, cols, js=(0, 1, 2, 3))
    assert list(fixed["t"]) == [0.99, 0.99, 0.30, 0.30]  # equal neighbours are legitimate, not a monotonicity failure
    E.check_fixed_rows(fixed, matched)


def test_two_matched_rows_for_one_cell_are_refused():
    fixed, matched = _checked_pair()
    dup = pd.concat([matched, matched[matched["score"] == "post"]], ignore_index=True)
    with pytest.raises(RuntimeError, match="e1_matched has 2 rows"):
        E.check_fixed_rows(fixed, dup)


def test_a_difference_of_exactly_three_points_is_not_below_the_margin():
    # 100 QSOs, the list finds 43 and ours 40, all of ours inside the list's: -3 counts of 100 = -3 %p exactly (up to floating point)
    qs = [0.9] * 40 + [0.2] * 3 + [0.1] * 57
    st = [0.5] * 1 + [0.01] * 40
    sub = pd.DataFrame({"truth_class": ["QSO"] * 100 + ["STAR"] * len(st), "p_qso": qs + st})
    flag = np.zeros(len(sub), bool)
    flag[:43] = True  # the 40 of ours and 3 more
    f = _fx(sub, flag, js=(0,))
    assert f.iloc[0]["ours_qso_n"] == 40 and f.iloc[0]["list_qso_n"] == 43
    assert f.iloc[0]["diff_pp"] == pytest.approx(-3.0) and bool(f.iloc[0]["diff_pp_ge_m3"]) is True
    flag[40:44] = True  # one more QSO for the list: -4 %p
    g = _fx(sub, flag, js=(0,))
    assert g.iloc[0]["diff_pp"] == pytest.approx(-4.0) and bool(g.iloc[0]["diff_pp_ge_m3"]) is False


def test_main_runs_both_self_checks_for_every_cell(tmp_path, monkeypatch):
    mem, sha = _world(tmp_path)
    seen_k, seen_fx = [], []
    real_k, real_fx = E.check_k_against_m2, E.check_fixed_rows
    monkeypatch.setattr(E, "check_k_against_m2", lambda cell, lst, g, k, rates: (seen_k.append((cell, lst, g, k)), real_k(cell, lst, g, k, rates))[1])
    monkeypatch.setattr(E, "check_fixed_rows", lambda f, m: (seen_fx.append((len(f), len(m))), real_fx(f, m))[1])
    assert _run(tmp_path, mem, sha, monkeypatch, boot=20) == 0
    assert [(c, l, g) for c, l, g, _ in seen_k] == [(c[0], c[1], c[2]) for c in E.CELLS] and all(isinstance(k, int) for *_, k in seen_k)
    assert len(seen_fx) == 1 and seen_fx[0][1] == len(E.CELLS) * len(E.SCORES) and seen_fx[0][0] >= len(E.CELLS) * len(E.SCORES) * len(E.J_VALUES)


def test_a_difference_that_floats_just_below_minus_three_is_still_exactly_minus_three():
    # 300 QSOs, ours finds 10 and the list 19 (ours inside the list's): -9 counts of 300 = -3 %p exactly; in floating point the value is -3.0000000000000004,
    # so a margin compared without the tolerance would call it "below" (the case above, 40 and 43 of 100, floats to -2.9999999999999973 and cannot tell)
    qs = [0.9] * 10 + [0.2] * 9 + [0.1] * 281
    st = [0.5] * 1 + [0.01] * 40
    sub = pd.DataFrame({"truth_class": ["QSO"] * 300 + ["STAR"] * len(st), "p_qso": qs + st})
    flag = np.zeros(len(sub), bool)
    flag[:19] = True
    f = _fx(sub, flag, js=(0,))
    assert (f.iloc[0]["ours_qso_n"], f.iloc[0]["list_qso_n"]) == (10, 19)
    assert f.iloc[0]["diff_pp"] < -3.0  # the test really is in the floating-point sliver below the margin
    assert f.iloc[0]["diff_pp"] == pytest.approx(-3.0, abs=1e-9)
    assert bool(f.iloc[0]["diff_pp_ge_m3"]) is True
    flag[19] = True  # one more QSO for the list: -3.33 %p
    g = _fx(sub, flag, js=(0,))
    assert g.iloc[0]["diff_pp"] == pytest.approx(-100 * 10 / 300) and bool(g.iloc[0]["diff_pp_ge_m3"]) is False


@pytest.mark.parametrize("value, expected", [(-0.030000000000000027, True), (-0.03, True), (-0.0300001, False), (-0.02, True), (0.0, True)])
def test_both_margin_flags_use_the_same_tolerance_for_the_point_and_the_lower_end(monkeypatch, value, expected):
    # the lower end of the interval is a continuous quantity that never lands on the margin in a built case, so the boundary is set by a stand-in for the interval:
    # point and lower end at ``value`` (a fraction; x100 in %p), upper end 0
    monkeypatch.setattr(SM, "newcombe_paired", lambda a, b, c, d: (value, value, 0.0))
    qs = [0.9] * 40 + [0.2] * 3 + [0.1] * 57
    st = [0.5] * 1 + [0.01] * 40
    sub = pd.DataFrame({"truth_class": ["QSO"] * 100 + ["STAR"] * len(st), "p_qso": qs + st})
    flag = np.zeros(len(sub), bool)
    flag[:43] = True
    r = _fx(sub, flag, js=(0,)).iloc[0]
    assert bool(r["diff_pp_ge_m3"]) is expected and bool(r["diff_lo_ge_m3"]) is expected
