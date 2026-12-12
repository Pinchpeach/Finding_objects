"""M2 scoring (benchmark/lowlat_qso/score_m2.py): the interval and test formulas, the G bins, the Gaia comparators, the coverage window, the hand-counted rate and paired tables, the
split guards, independence of row order, and the command end to end.  Synthetic objects only: no list and no label of the sky benchmark was opened."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

V2 = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(V2 / "benchmark" / "lowlat_qso"))
import score_m2 as S  # noqa: E402

TOOL = V2 / "benchmark" / "lowlat_qso" / "score_m2.py"
NAN = float("nan")


# ---------------------------------------------------------------- formulas
def test_wilson_known_values():
    lo, hi = S.wilson(50, 100)
    assert (round(lo, 3), round(hi, 3)) == (0.404, 0.596)
    assert S.wilson(0, 10)[0] == pytest.approx(0.0, abs=1e-12) and S.wilson(10, 10)[1] == pytest.approx(1.0, abs=1e-12)  # the bound at p = 0 / 1 is exact on paper, float64 is within 1e-15
    assert 0.0 <= S.wilson(0, 10)[0] and S.wilson(10, 10)[1] <= 1.0  # and never leaves [0, 1]
    assert all(np.isnan(S.wilson(0, 0)))


def test_exact_mcnemar():
    assert S.exact_mcnemar(0, 0) == 1.0
    assert S.exact_mcnemar(5, 5) == 1.0
    assert S.exact_mcnemar(10, 0) == pytest.approx(2 * 0.5**10)
    assert S.exact_mcnemar(3, 7) == pytest.approx(0.34375)  # 2 * P(X <= 3 | n = 10)
    assert S.exact_mcnemar(3, 7) == S.exact_mcnemar(7, 3)


def test_newcombe_properties():
    d, lo, hi = S.newcombe_paired(40, 20, 10, 30)
    assert d == pytest.approx(0.1) and lo < d < hi
    d2, lo2, hi2 = S.newcombe_paired(40, 10, 20, 30)  # swapped roles: the interval mirrors
    assert (d2, lo2, hi2) == pytest.approx((-d, -hi, -lo))
    d0, lo0, hi0 = S.newcombe_paired(30, 0, 0, 70)  # no discordant pair: centred on zero
    assert d0 == 0 and lo0 == pytest.approx(-hi0) and hi0 > 0
    assert S.newcombe_paired(0, 10, 0, 0)[0] == 1.0 and S.newcombe_paired(0, 10, 0, 0)[2] <= 1.0
    assert all(np.isnan(S.newcombe_paired(0, 0, 0, 0)))


@pytest.mark.parametrize("cells", [(0.40, 0.20, 0.10, 0.30), (0.10, 0.40, 0.40, 0.10), (0.05, 0.10, 0.02, 0.83)])
def test_newcombe_coverage_by_simulation(cells):
    """The coverage of the interval of the true difference, over simulated paired data, is close to 95 % (the check does not depend on a quotation of the formula)."""
    rng = np.random.default_rng(20261207)
    true = cells[1] - cells[2]
    n, hit, sims = 150, 0, 3000
    for row in rng.multinomial(n, cells, size=sims):
        d, lo, hi = S.newcombe_paired(*[int(v) for v in row])
        hit += lo <= true <= hi
    assert 0.925 <= hit / sims <= 0.98, hit / sims


def test_pm_limit_is_one_arcsec_over_sixteen_years():
    assert S.PM_FAST_MAS == pytest.approx(1000.0 / 16.0)


# ---------------------------------------------------------------- bins, flags, coverage
def test_g_bin_edges():
    g = pd.Series([18.999, 19.0, 19.999, 20.0, 20.4999, 20.5, 20.9999, 21.0, 22.0, np.nan, -1.0])
    assert S.g_bin(g).tolist() == ["<19", "19-20", "19-20", "20-20.5", "20-20.5", "20.5-21", "20.5-21", ">=21", ">=21", "none", "<19"]


def test_gaia_flags():
    g = pd.DataFrame({"PQSO": [0.6, 0.45, 0.4, NAN, 0.5, 0.2], "PGal": [0.3, 0.30, 0.4, NAN, 0.3, 0.7], "PSS": [0.1, 0.25, 0.2, NAN, 0.2, 0.1],
                      "QSO": [1, 0, 1, 1, 0, 1], "has_gaia_row": [True, True, True, True, True, False]})
    m, c = S.gaia_flags(g)
    assert m["gaia_dsc"].tolist() == [True, True, False, False, True, False]  # a tie is not a quasar; a missing probability is not a quasar
    assert m["gaia_dsc_p50"].tolist() == [True, False, False, False, True, False]
    assert m["gaia_qsocand"].tolist() == [True, False, True, True, False, False]  # the flag only counts where a Gaia row exists
    assert c["gaia_dsc"].tolist() == [True, True, True, False, True, True] and c["gaia_qsocand"].tolist() == [True, True, True, True, True, False]


def _cov_frame():
    return pd.DataFrame({"dec": [-40.0, -10.0, 10.0, 60.0], "gal_b": [-5.0, 30.0, -45.0, 70.0], "g": [19.0, 20.4, np.nan, 20.6]})


def test_coverage_mask():
    f = _cov_frame()
    assert S.coverage_mask(f, {}).tolist() == [True] * 4
    assert S.coverage_mask(f, {"dec_min": -30}).tolist() == [False, True, True, True]
    assert S.coverage_mask(f, {"dec_min": -30, "dec_max": 30}).tolist() == [False, True, True, False]
    assert S.coverage_mask(f, {"abs_b_min": 10}).tolist() == [False, True, True, True]
    assert S.coverage_mask(f, {"needs_gaia": True}).tolist() == [True, True, False, True]
    assert S.coverage_mask(f, {"g_max": 20.5}).tolist() == [True, True, False, False]  # below the limit, and a Gaia G is needed
    assert S.coverage_mask(f, {"g_max": 20.5, "abs_b_min": 10}).tolist() == [False, True, False, False]
    with pytest.raises(ValueError, match="unknown coverage key"):
        S.coverage_mask(f, {"dec_minimum": 0})


def test_coverage_boundaries():
    """The window edges belong to the list (``>=`` / ``<=``); the magnitude limit is exclusive (``G < g_max``)."""
    f = pd.DataFrame({"dec": [-30.0, 30.0, -30.0001, 30.0001], "gal_b": [10.0, -10.0, 9.9999, -9.9999], "g": [20.5, 20.4999, 20.5001, 19.0]})
    assert S.coverage_mask(f, {"dec_min": -30}).tolist() == [True, True, False, True]
    assert S.coverage_mask(f, {"dec_max": 30}).tolist() == [True, True, True, False]
    assert S.coverage_mask(f, {"abs_b_min": 10}).tolist() == [True, True, False, False]
    assert S.coverage_mask(f, {"g_max": 20.5}).tolist() == [False, True, False, True]
    assert S.coverage_mask(f.assign(g=np.nan), {"g_max": 20.5}).tolist() == [False] * 4  # no Gaia G is not "bright enough"


def test_strata_boundaries_and_merged_strata():
    f = pd.DataFrame({"benchmark_id": list("abcdefg"), "gal_b": [19.99, 20.0, -20.0, -19.99, 50.0, 50.0, 50.0], "g": [18.0, 19.5, 20.2, 20.7, 21.0, 21.3, np.nan]})
    f["g_bin"] = S.g_bin(f["g"])
    st = S.strata(f)
    assert st[("all", "lowb")].tolist() == [True, False, False, True, False, False, False]  # |b| < 20 is low, exactly 20 is high
    assert st[("all", "highb")].tolist() == [False, True, True, False, True, True, True]
    assert st[("<20", "all")].tolist() == [True, True, False, False, False, False, False]
    assert st[("20-21", "all")].tolist() == [False, False, True, True, False, False, False]  # G >= 21 is in no merged stratum but "all"
    assert st[(">=21", "all")].tolist() == [False, False, False, False, True, True, False]
    assert st[("none", "all")].tolist() == [False] * 6 + [True]
    assert st[("all", "all")].all()
    # every object is in exactly one of the six bins
    assert sum(st[(g, "all")].astype(int) for g in S.G_LABELS).eq(1).all()


# ---------------------------------------------------------------- the tables, counted by hand
def _frame():
    """12 objects: 6 QSO, 3 STAR, 3 GALAXY.  G bins: QSO g = 18.5, 18.6, 19.5, 20.2, 20.7, none."""
    rows = [("Q0", "QSO", 50.0, 18.5), ("Q1", "QSO", 50.0, 18.6), ("Q2", "QSO", 10.0, 19.5), ("Q3", "QSO", 50.0, 20.2), ("Q4", "QSO", -10.0, 20.7), ("Q5", "QSO", 50.0, np.nan),
            ("S0", "STAR", 50.0, 18.0), ("S1", "STAR", 10.0, 20.1), ("S2", "STAR", 50.0, 20.8),
            ("G0", "GALAXY", 50.0, 19.5), ("G1", "GALAXY", 10.0, 20.3), ("G2", "GALAXY", 50.0, np.nan)]
    f = pd.DataFrame(rows, columns=["benchmark_id", "truth_class", "gal_b", "g"])
    f["dec"] = 0.0
    f["g_bin"] = S.g_bin(f["g"])
    return f


def _flags(f, ids):
    return f["benchmark_id"].isin(ids)


def _row(t, **kw):
    q = t
    for k, v in kw.items():
        q = q[q[k] == v]
    assert len(q) == 1, (kw, len(q))
    return q.iloc[0]


def test_rate_table_hand_counted(monkeypatch):
    monkeypatch.setattr(S, "MIN_CELL", 1)  # the cells of this 12-object frame are tiny: the arithmetic is read with the limit lowered (the masking has its own test)
    f = _frame()
    ours = _flags(f, {"Q0", "Q1", "Q3", "Q4", "S1", "G2"})  # 4 of 6 QSO; 1 of 3 STAR; 1 of 3 GALAXY
    lst = _flags(f, {"Q0", "Q2", "Q3", "S2"})
    cov_all = pd.Series(True, index=f.index)
    cov_list = f["g"].notna() & (f["g"] < 20.5)  # the list sees G < 20.5 only: Q4 (20.7), Q5 (none), S2 (20.8), G2 (none) are outside
    t = S.rate_table(f, {"our_x": ours, "lst": lst}, {"our_x": cov_all, "lst": cov_list})
    r = _row(t, comparator="our_x", denominator="b", class_group="QSO", g_stratum="all", b_stratum="all")
    assert (r.n, r.k, r.rate, r.metric) == (6, 4, pytest.approx(4 / 6), "completeness") and not r.small_cell
    r = _row(t, comparator="lst", denominator="b", class_group="QSO", g_stratum="all", b_stratum="all")
    assert (r.n, r.k) == (6, 3)  # (b): every QSO is the denominator; Q4 and Q5 lie outside the list's window and are not members here, so they are missed.  A MEMBER outside the window is counted as a member: see test_a_member_outside_the_window_counts_as_a_member_in_denominator_b
    r = _row(t, comparator="lst", denominator="a", class_group="QSO", g_stratum="all", b_stratum="all")
    assert (r.n, r.k) == (4, 3)  # (a): Q0 Q1 Q2 Q3 are in the window
    r = _row(t, comparator="lst", denominator="a", class_group="QSO", g_stratum="20-21", b_stratum="all")
    assert (r.n, r.k) == (1, 1)  # Q3 only (Q4 is outside the window)
    r = _row(t, comparator="lst", denominator="b", class_group="QSO", g_stratum="20-21", b_stratum="all")
    assert (r.n, r.k) == (2, 1)  # Q3, Q4
    r = _row(t, comparator="our_x", denominator="b", class_group="QSO", g_stratum="<20", b_stratum="lowb")
    assert (r.n, r.k) == (1, 0)  # Q2 has |b| = 10 (< 20): our label misses it
    r = _row(t, comparator="our_x", denominator="b", class_group="QSO", g_stratum="none", b_stratum="all")
    assert (r.n, r.k) == (1, 0)
    r = _row(t, comparator="our_x", denominator="b", class_group="NONQSO", g_stratum="all", b_stratum="all")
    assert (r.n, r.k, r.metric) == (6, 2, "false_positive")
    r = _row(t, comparator="lst", denominator="b", class_group="STAR", g_stratum="20.5-21", b_stratum="highb")
    assert (r.n, r.k) == (1, 1)  # S2
    assert not _row(t, comparator="lst", denominator="a", class_group="QSO", g_stratum="all", b_stratum="all").lo > _row(t, comparator="lst", denominator="a", class_group="QSO", g_stratum="all", b_stratum="all").rate
    # merged strata add up: <19 + 19-20 = <20
    a, b, c = (_row(t, comparator="our_x", denominator="b", class_group="NONQSO", g_stratum=g, b_stratum="all").n for g in ("<19", "19-20", "<20"))
    assert a + b == c


def test_rate_table_without_coverage_has_no_denominator_a():
    f = _frame()
    t = S.rate_table(f, {"lst": _flags(f, {"Q0"})}, {})
    assert set(t["denominator"]) == {"b"}


def test_paired_table_hand_counted(monkeypatch):
    monkeypatch.setattr(S, "MIN_CELL", 1)
    f = _frame()
    ours = _flags(f, {"Q0", "Q1", "Q3", "Q4", "S1", "G2"})
    lst = _flags(f, {"Q0", "Q2", "Q3", "S2"})
    cov_list = f["g"].notna() & (f["g"] < 20.5)
    t = S.paired_table(f, "our_x", "lst", {"our_x": ours, "lst": lst}, {"lst": cov_list})
    r = _row(t, denominator="b", class_group="QSO", g_stratum="all", b_stratum="all")
    # QSO: Q0 both, Q1 ours only, Q2 list only, Q3 both, Q4 ours only, Q5 neither
    assert (r.both, r.a_only, r.b_only, r.neither, r.n) == (2, 2, 1, 1, 6)
    assert r.rate_a == pytest.approx(4 / 6) and r.rate_b == pytest.approx(3 / 6) and r["diff"] == pytest.approx(1 / 6)
    assert r.mcnemar_p == S.exact_mcnemar(2, 1) and r.diff_lo < r["diff"] < r.diff_hi
    assert r.disc_share_a == pytest.approx(2 / 3) and (r.disc_lo, r.disc_hi) == pytest.approx(S.clopper_pearson(2, 3))  # the share of the discordant pairs that favour ours
    r = _row(t, denominator="a", class_group="QSO", g_stratum="all", b_stratum="all")
    assert (r.both, r.a_only, r.b_only, r.neither) == (2, 1, 1, 0)  # Q4 and Q5 are outside the list's window
    r = _row(t, denominator="b", class_group="NONQSO", g_stratum="all", b_stratum="all")
    assert (r.both, r.a_only, r.b_only, r.neither) == (0, 2, 1, 3)  # S1, G2 ours only; S2 list only
    assert (t.groupby(["denominator", "class_group", "g_stratum", "b_stratum"]).size() == 1).all()


def test_a_member_outside_the_window_counts_as_a_member_in_denominator_b(monkeypatch):
    """The reading the scorer implements (and the stored M2 tables carry): in denominator ``b`` the membership is NOT multiplied by the coverage window, so a list member that lies outside the window
    is a member there; in denominator ``a`` it is not in the cell at all.  The pre-registration sentence "outside = missed" and this reading differ only for such a member.  This test pins the reading
    (the rate and the paired tables are unchanged by the stage that wrote it); a change of the reading must change this test and say so."""
    monkeypatch.setattr(S, "MIN_CELL", 1)
    f = _frame()
    cov_list = f["g"].notna() & (f["g"] < 20.5)  # Q4 (G 20.7), Q5 (no G), S2 (20.8), G2 (no G) lie outside the window
    lst = _flags(f, {"Q0", "Q4", "S2"})  # Q4 is a QSO outside the window, S2 a STAR outside the window
    ours = _flags(f, {"Q0", "Q1", "Q3", "Q4", "S1", "G2"})
    t = S.rate_table(f, {"our_x": ours, "lst": lst}, {"our_x": pd.Series(True, index=f.index), "lst": cov_list})
    r = _row(t, comparator="lst", denominator="b", class_group="QSO", g_stratum="all", b_stratum="all")
    assert (r.n, r.k) == (6, 2)  # Q0 and Q4: the member outside the window counts
    r = _row(t, comparator="lst", denominator="a", class_group="QSO", g_stratum="all", b_stratum="all")
    assert (r.n, r.k) == (4, 1)  # Q0 only: Q4 is not in the cell of (a) (Q0 Q1 Q2 Q3 are in the window)
    r = _row(t, comparator="lst", denominator="b", class_group="QSO", g_stratum="20-21", b_stratum="all")
    assert (r.n, r.k) == (2, 1)  # Q3, Q4: Q4 is the member
    r = _row(t, comparator="lst", denominator="a", class_group="QSO", g_stratum="20-21", b_stratum="all")
    assert (r.n, r.k) == (1, 0)  # Q3 only
    r = _row(t, comparator="lst", denominator="b", class_group="QSO", g_stratum="20.5-21", b_stratum="lowb")
    assert (r.n, r.k) == (1, 1)  # Q4 alone in its cell, and a member
    r = _row(t, comparator="lst", denominator="a", class_group="QSO", g_stratum="20.5-21", b_stratum="lowb")
    assert (r.n, r.k) == (0, 0)  # (a) holds nothing of the cell: it lies outside the window
    # (a) is a sub-count of (b) in every cell: the window only removes objects from the denominator, it never removes a member from (b)
    sub = t[t["comparator"] == "lst"].pivot_table(index=["class_group", "g_stratum", "b_stratum"], columns="denominator", values=["n", "k"], aggfunc="sum")
    assert (sub["n"]["a"] <= sub["n"]["b"]).all() and (sub["k"]["a"] <= sub["k"]["b"]).all()
    assert sub.loc[("QSO", "all", "all"), ("k", "b")] - sub.loc[("QSO", "all", "all"), ("k", "a")] == 1  # exactly the one member outside the window
    p = S.paired_table(f, "our_x", "lst", {"our_x": ours, "lst": lst}, {"lst": cov_list})
    r = _row(p, denominator="b", class_group="QSO", g_stratum="all", b_stratum="all")
    assert (r.both, r.a_only, r.b_only, r.neither) == (2, 2, 0, 2)  # Q0 and Q4 both; Q1, Q3 ours only; Q2, Q5 neither
    r = _row(p, denominator="a", class_group="QSO", g_stratum="all", b_stratum="all")
    assert (r.both, r.a_only, r.b_only, r.neither) == (1, 2, 0, 1)  # Q4 and Q5 are outside the window


# ---------------------------------------------------------------- inputs and guards
def _world(n=12):
    """A tiny sky benchmark: manifest (train/calibration/test), truth, Gaia features, our label."""
    rng = np.random.default_rng(7)
    ids = [f"SKY{i:06d}" for i in range(3 * n)]
    cls = ["STAR", "GALAXY", "QSO"] * n
    split = (["train"] * 4 + ["calibration"] + ["test"]) * (3 * n // 6)
    manifest = pd.DataFrame({"benchmark_id": ids, "truth_class": cls, "ra": rng.uniform(0, 360, 3 * n), "dec": rng.uniform(-60, 60, 3 * n), "split": split})
    truth = manifest[["benchmark_id", "truth_class", "dec"]].assign(gal_b=rng.uniform(-80, 80, 3 * n))
    has = rng.random(3 * n) < 0.7
    gaia = pd.DataFrame({"benchmark_id": np.array(ids)[has], "phot_g_mean_mag": rng.uniform(17, 21.5, int(has.sum())), "PQSO": rng.random(int(has.sum())) * 0.5,
                         "PGal": rng.random(int(has.sum())) * 0.3, "PSS": 0.2, "QSO": rng.integers(0, 2, int(has.sum())), "pmra": rng.normal(0, 30, int(has.sum())), "pmdec": rng.normal(0, 30, int(has.sum()))})
    our = pd.DataFrame({"benchmark_id": ids, "fusion_class": rng.choice(["STAR", "GALAXY", "QSO"], 3 * n), "gbm_class": rng.choice(["STAR", "GALAXY", "QSO"], 3 * n)})
    return manifest, truth, gaia, our


def _membership(frame_ids, rng, status=None):
    st = status if status is not None else rng.choice(["member", "not_member"], len(frame_ids))
    return pd.DataFrame({"benchmark_id": list(frame_ids), "status": st, "sep_arcsec": np.nan, "n_within": 0, "list_row": -1})


def test_build_frame_reads_train_only_and_is_order_free():
    manifest, truth, gaia, _ = _world()
    f = S.build_frame(manifest, truth, gaia)
    assert set(f["benchmark_id"]) == set(manifest[manifest["split"] == "train"]["benchmark_id"])
    rng = np.random.default_rng(1)
    f2 = S.build_frame(manifest.sample(frac=1, random_state=3), truth.sample(frac=1, random_state=4), gaia.sample(frac=1, random_state=5))
    pd.testing.assert_frame_equal(f, f2)
    with pytest.raises(ValueError, match="lacks"):
        S.build_frame(manifest, truth.iloc[:-30], gaia)
    assert rng is not None


def test_list_flags_guards_and_order_independence():
    manifest, truth, gaia, _ = _world()
    f = S.build_frame(manifest, truth, gaia)
    rng = np.random.default_rng(2)
    tab = _membership(f["benchmark_id"], rng)
    ok = S.list_flags(f, "l", tab, manifest)
    assert ok.tolist() == (tab["status"] == "member").tolist()
    pd.testing.assert_series_equal(ok, S.list_flags(f, "l", tab.sample(frac=1, random_state=9), manifest))
    test_id = manifest[manifest["split"] == "test"]["benchmark_id"].iloc[0]
    with pytest.raises(ValueError, match="forbidden split"):
        S.list_flags(f, "l", pd.concat([tab, _membership([test_id], rng, ["member"])]), manifest)
    with pytest.raises(ValueError, match="does not hold exactly"):
        S.list_flags(f, "l", tab.iloc[1:], manifest)
    with pytest.raises(ValueError, match="twice"):
        S.list_flags(f, "l", pd.concat([tab, tab.iloc[:1]]), manifest)
    with pytest.raises(ValueError, match="no position"):
        S.list_flags(f, "l", tab.assign(status=["no_position"] + list(tab["status"][1:])), manifest)
    with pytest.raises(ValueError, match="unknown status"):
        S.list_flags(f, "l", tab.assign(status=["maybe"] + list(tab["status"][1:])), manifest)


def test_our_flags_counts_missing_as_not_qso():
    manifest, truth, gaia, our = _world()
    f = S.build_frame(manifest, truth, gaia)
    our = our[~our["benchmark_id"].isin(f["benchmark_id"].iloc[:3])]
    our.loc[our.index[5], "fusion_class"] = np.nan
    m, miss = S.our_flags(f, our, {"fusion": "fusion_class"})
    assert miss["our_fusion_missing"] == 4 and not m["our_fusion"].iloc[:3].any()
    with pytest.raises(ValueError, match="not in the table"):
        S.our_flags(f, our, {"x": "nope"})


# ---- R4: an id that occurs twice among the rows the scorer reads stops the run (the earlier versions kept the first row without a word)
def _again(df, ids, **changes):
    """``df`` plus a second row for each id in ``ids`` (a copy; ``changes`` makes the copy disagree with the first row)."""
    return pd.concat([df, df[df["benchmark_id"].isin(ids)].assign(**changes)], ignore_index=True)


def test_a_duplicate_train_id_stops_build_frame_in_every_table():
    manifest, truth, gaia, _ = _world()
    train = manifest[manifest["split"] == "train"]["benchmark_id"].tolist()
    in_gaia = gaia[gaia["benchmark_id"].isin(train)]["benchmark_id"].iloc[0]
    with pytest.raises(ValueError, match=r"truth\.csv: 1 id\(s\) occur more than once \(2 rows\), for example \['%s'\]" % train[0]):
        S.build_frame(manifest, _again(truth, [train[0]]), gaia)
    with pytest.raises(ValueError, match=r"truth\.csv"):  # a copy that DISAGREES: the old code silently took the first row
        S.build_frame(manifest, _again(truth, [train[1]], truth_class="QSO"), gaia)
    with pytest.raises(ValueError, match="the Gaia feature table"):
        S.build_frame(manifest, truth, _again(gaia, [in_gaia]))
    with pytest.raises(ValueError, match="the Gaia feature table"):
        S.build_frame(manifest, truth, _again(gaia, [in_gaia], PQSO=0.99))
    with pytest.raises(ValueError, match=r"manifest\.csv"):  # a train row twice would double the object in the frame
        S.build_frame(_again(manifest, [train[2]]), truth, gaia)
    with pytest.raises(ValueError, match=r"manifest\.csv"):  # the same id as a train row and as a test row
        S.build_frame(_again(manifest, [train[3]], split="test"), truth, gaia)


def test_a_duplicate_of_an_object_that_is_not_scored_is_not_looked_at():
    """Only the rows of the train objects are read; a duplicate elsewhere cannot change the answer, so it does not stop the run."""
    manifest, truth, gaia, our = _world()
    base = S.build_frame(manifest, truth, gaia)
    train = set(base["benchmark_id"])
    other = [i for i in manifest["benchmark_id"] if i not in train][0]
    other_gaia = [i for i in gaia["benchmark_id"] if i not in train]
    assert other_gaia  # the fixture has Gaia rows of non-train objects
    pd.testing.assert_frame_equal(S.build_frame(manifest, _again(truth, [other], truth_class="QSO"), gaia), base)
    pd.testing.assert_frame_equal(S.build_frame(manifest, truth, _again(gaia, [other_gaia[0]], PQSO=0.99)), base)
    pd.testing.assert_frame_equal(S.build_frame(_again(manifest, [other]), truth, gaia), base)
    cols = {"fusion": "fusion_class"}
    twice = _again(our, [other], fusion_class="QSO")
    m1, i1 = S.our_flags(base, our, cols)
    m2, i2 = S.our_flags(base, twice, cols)
    pd.testing.assert_series_equal(m1["our_fusion"], m2["our_fusion"])
    assert i1 == i2
    pd.testing.assert_frame_equal(S.abstain_table(base, our, cols), S.abstain_table(base, twice, cols))


def test_a_duplicate_id_in_our_label_stops_our_flags_and_abstain_table():
    manifest, truth, gaia, our = _world()
    f = S.build_frame(manifest, truth, gaia)
    one = f["benchmark_id"].iloc[0]
    for dup in (_again(our, [one]), _again(our, [one], fusion_class="QSO")):  # a copy that agrees, and one that disagrees
        with pytest.raises(ValueError, match=r"our-label table: 1 id\(s\) occur more than once"):
            S.our_flags(f, dup, {"fusion": "fusion_class"})
        with pytest.raises(ValueError, match="our-label table"):
            S.abstain_table(f, dup, {"fusion": "fusion_class"})


def test_a_duplicate_id_stops_the_command_and_writes_no_table(tmp_path):
    manifest, truth, gaia, our = _world()
    f = S.build_frame(manifest, truth, gaia)
    rng = np.random.default_rng(6)
    tables = {"quaia": _membership(f["benchmark_id"], rng)}
    one = f["benchmark_id"].iloc[0]
    p = _run(tmp_path, manifest, _again(truth, [one]), gaia, our, tables, {})
    assert p.returncode != 0 and "truth.csv" in p.stderr and "occur more than once" in p.stderr
    assert not (tmp_path / "out").exists()  # nothing was made: the frame is built before the output folder
    p = _run(tmp_path, manifest, truth, gaia, _again(our, [one]), tables, {})
    assert p.returncode != 0 and "our-label table" in p.stderr and "occur more than once" in p.stderr
    assert not list((tmp_path / "out").glob("m2_*"))  # the folder exists, but no table was written


# ---------------------------------------------------------------- the command
def _run(tmp, manifest, truth, gaia, our, tables, coverage, extra=(), our_cols=("fusion=fusion_class", "gbm=gbm_class")):
    d = Path(tmp)
    manifest.to_csv(d / "manifest.csv", index=False)
    truth.to_csv(d / "truth.csv", index=False)
    gaia.to_csv(d / "gaia.csv.gz", index=False)
    our.to_csv(d / "our.csv", index=False)
    (d / "coverage.json").write_text(json.dumps(coverage))
    args = []
    for name, t in tables.items():
        t.to_csv(d / f"m_{name}.csv.gz", index=False)
        args += ["--membership", f"{name}={d / f'm_{name}.csv.gz'}"]
    return subprocess.run([sys.executable, "-B", str(TOOL), "--manifest", str(d / "manifest.csv"), "--truth", str(d / "truth.csv"), "--gaia", str(d / "gaia.csv.gz"), "--our-label", str(d / "our.csv"),
                           "--our-cols", *our_cols, "--coverage", str(d / "coverage.json"), "--out", str(d / "out"), *args, *extra], capture_output=True, text=True)


def test_command_end_to_end(tmp_path):
    manifest, truth, gaia, our = _world()
    f = S.build_frame(manifest, truth, gaia)
    rng = np.random.default_rng(3)
    tables = {"quaia": _membership(f["benchmark_id"], rng), "catnorth": _membership(f["benchmark_id"], rng)}
    tests = [{"id": "T1", "a": "our_fusion", "b": "quaia", "g": "20-20.5", "b_stratum": "highb", "denominator": "a"}]
    (tmp_path / "tests.json").write_text(json.dumps(tests))
    p = _run(tmp_path, manifest, truth, gaia, our, tables, {"quaia": {"g_max": 20.5, "dec_min": -30}}, extra=["--tests", str(tmp_path / "tests.json")])
    assert p.returncode == 0, p.stderr
    out = tmp_path / "out"
    for name in ("m2_rates.csv", "m2_paired.csv", "m2_tests.csv", "m2_agreement.csv", "m2_abstain.csv", "m2_missed_inputs.csv", "m2_class_counts.csv", "m2_info.json", "run_info.json"):
        assert (out / name).exists(), name
    tt = pd.read_csv(out / "m2_tests.csv")
    assert tt["id"].tolist() == ["T1"] and not tt["in_family"].iloc[0] and np.isnan(tt["holm_p"].iloc[0])  # a 12-object world holds far fewer than 100 spectroscopic QSOs: descriptive
    rates, paired = pd.read_csv(out / "m2_rates.csv"), pd.read_csv(out / "m2_paired.csv")
    assert {"our_fusion", "our_gbm", "gaia_dsc", "gaia_dsc_p50", "gaia_qsocand", "quaia", "catnorth"} == set(rates["comparator"])
    assert set(rates[rates["comparator"] == "catnorth"]["denominator"]) == {"b"}  # no coverage entry: no denominator (a)
    assert set(rates[rates["comparator"] == "quaia"]["denominator"]) == {"a", "b"}
    assert set(paired["a"]) == {"our_fusion", "our_gbm"} and not paired["b"].str.startswith("our_").any()
    info = json.loads((out / "m2_info.json").read_text())
    assert info["n_objects"] == int((manifest["split"] == "train").sum()) and "our_fusion_missing" in info
    assert (out / "run_info.json").exists()
    assert (rates[(rates.class_group == "QSO") & (rates.g_stratum == "all") & (rates.b_stratum == "all") & (rates.denominator == "b")].set_index("comparator")["n"] == info["n_by_class"]["QSO"]).all()


def test_command_refuses_a_test_id_and_writes_nothing(tmp_path):
    manifest, truth, gaia, our = _world()
    f = S.build_frame(manifest, truth, gaia)
    rng = np.random.default_rng(4)
    bad = pd.concat([_membership(f["benchmark_id"], rng), _membership([manifest[manifest["split"] == "test"]["benchmark_id"].iloc[0]], rng, ["member"])])
    p = _run(tmp_path, manifest, truth, gaia, our, {"quaia": bad}, {})
    assert p.returncode != 0 and "forbidden split" in p.stderr
    assert not (tmp_path / "out" / "m2_rates.csv").exists()


def test_command_refuses_a_coverage_entry_without_a_comparator(tmp_path):
    manifest, truth, gaia, our = _world()
    f = S.build_frame(manifest, truth, gaia)
    p = _run(tmp_path, manifest, truth, gaia, our, {"quaia": _membership(f["benchmark_id"], np.random.default_rng(5))}, {"quaia": {}, "nope": {}})
    assert p.returncode != 0 and "names no comparator" in p.stderr


# ---------------------------------------------------------------- interval, masking, Holm, the new tables
def test_clopper_pearson_known_values():
    lo, hi = S.clopper_pearson(5, 10)
    assert (round(lo, 4), round(hi, 4)) == (0.1871, 0.8129)
    assert S.clopper_pearson(0, 30) == pytest.approx((0.0, 1 - 0.025 ** (1 / 30)))  # the "rule of three" end: closed form
    assert S.clopper_pearson(30, 30) == pytest.approx((0.025 ** (1 / 30), 1.0))
    lo, hi = S.clopper_pearson(7, 50)
    assert lo < 7 / 50 < hi and S.clopper_pearson(7, 50)[0] < S.wilson(7, 50)[0]  # the exact interval is wider than the score interval
    assert all(np.isnan(S.clopper_pearson(0, 0)))


def test_holm_adjust():
    assert S.holm_adjust([0.01, 0.04, 0.03]) == pytest.approx([0.03, 0.06, 0.06])
    assert S.holm_adjust([0.5]) == [0.5]
    assert S.holm_adjust([0.4, 0.4]) == pytest.approx([0.8, 0.8])
    assert S.holm_adjust([0.9, 0.9, 0.9]) == [1.0, 1.0, 1.0]  # capped at 1
    assert S.holm_adjust([]) == []


def test_small_cells_show_counts_only():
    f = _frame()  # 12 objects: every cell is below the limit of 30
    member = {"our_x": _flags(f, {"Q0", "Q1", "S1"}), "lst": _flags(f, {"Q0", "Q2"})}
    r = S.rate_table(f, member, {"our_x": pd.Series(True, index=f.index)})
    assert (r["n"] >= 0).all() and r["small_cell"].all()
    assert r[["rate", "lo", "hi"]].isna().all().all() and (r.loc[r["comparator"] == "our_x", "k"] > 0).any()  # counts are there
    p = S.paired_table(f, "our_x", "lst", member, {})
    assert p["small_cell"].all() and p[["rate_a", "rate_b", "diff", "diff_lo", "diff_hi", "disc_share_a", "mcnemar_p"]].isna().all().all()
    assert (p["a_only"] + p["b_only"] + p["both"] + p["neither"] == p["n"]).all()


def _big_world(n_qso=220, n_each=60, n_star=None):
    """A synthetic frame large enough for the limit of 30 / 100: G 20.0-20.5 in the high-latitude stratum, our label better than a list on the QSOs."""
    rng = np.random.default_rng(11)
    rows = [(f"Q{i:04d}", "QSO") for i in range(n_qso)] + [(f"S{i:04d}", "STAR") for i in range(n_star or n_each)] + [(f"G{i:04d}", "GALAXY") for i in range(n_each)]
    f = pd.DataFrame(rows, columns=["benchmark_id", "truth_class"])
    f["gal_b"] = 45.0
    f["dec"] = 10.0
    f["g"] = rng.uniform(20.0, 20.499, len(f))
    f["g_bin"] = S.g_bin(f["g"])
    q = (f["truth_class"] == "QSO").to_numpy()
    star = (f["truth_class"] == "STAR").to_numpy()
    # STAR and GALAXY get different false-positive rates, so that a swap of the two in a table cannot go unseen
    ours = pd.Series(np.where(q, rng.random(len(f)) < 0.9, np.where(star, rng.random(len(f)) < 0.25, rng.random(len(f)) < 0.02)), index=f.index)
    lst = pd.Series(np.where(q, rng.random(len(f)) < 0.7, rng.random(len(f)) < 0.01), index=f.index)
    return f, {"our_x": ours, "lst": lst}


def test_tests_table_numbers_and_holm():
    f, member = _big_world(n_star=70)  # 70 STARs, 60 GALAXYs: the two classes differ in size, rate and discordant pairs, so no swap of one for the other goes unseen
    cov = {"our_x": pd.Series(True, index=f.index), "lst": pd.Series(True, index=f.index)}
    paired = S.paired_table(f, "our_x", "lst", member, cov)
    tests = [{"id": "T1", "a": "our_x", "b": "lst", "g": "20-20.5", "b_stratum": "highb", "denominator": "a"},
             {"id": "T2", "a": "our_x", "b": "lst", "g": "20-20.5", "b_stratum": "lowb", "denominator": "a"},  # no object at low latitude: an empty cell
             {"id": "T3", "a": "our_x", "b": "lst", "g": "20-21", "b_stratum": "highb", "denominator": "b"}]
    t = S.tests_table(paired, tests).set_index("id")
    assert t.loc["T1", "n_qso"] == 220 and t.loc["T1", "in_family"] and t.loc["T3", "in_family"] and not t.loc["T2", "in_family"]
    assert t.loc["T1", "diff"] == pytest.approx(t.loc["T1", "rate_a"] - t.loc["T1", "rate_b"]) and t.loc["T1", "diff"] > 0.1
    # T1 and T3 are the same objects here: the same p, and the Holm family is the two tests that hold >= 100 QSOs
    assert t.loc["T1", "mcnemar_p"] == t.loc["T3", "mcnemar_p"]
    assert t.loc["T1", "holm_p"] == pytest.approx(min(1.0, 2 * t.loc["T1", "mcnemar_p"])) and np.isnan(t.loc["T2", "holm_p"])
    # the false-positive differences of the same cell
    q = paired[(paired.denominator == "a") & (paired.g_stratum == "20-20.5") & (paired.b_stratum == "highb")].set_index("class_group")
    assert t.loc["T1", "star_diff"] == pytest.approx(q.loc["STAR", "diff"]) and t.loc["T1", "galaxy_n"] == q.loc["GALAXY", "n"] == 60
    assert t.loc["T1", "galaxy_diff"] == pytest.approx(q.loc["GALAXY", "diff"]) and q.loc["STAR", "diff"] != q.loc["GALAXY", "diff"]
    # the discordant pairs of the false-positive differences and the size of one object (the "<= +2 pp" line is crossed by one or two objects)
    assert (t.loc["T1", "star_a_only"], t.loc["T1", "star_b_only"]) == (q.loc["STAR", "a_only"], q.loc["STAR", "b_only"])
    assert (t.loc["T1", "galaxy_a_only"], t.loc["T1", "galaxy_b_only"]) == (q.loc["GALAXY", "a_only"], q.loc["GALAXY", "b_only"])
    assert q.loc["STAR", "a_only"] != q.loc["GALAXY", "a_only"] and q.loc["STAR", "b_only"] != q.loc["GALAXY", "b_only"]  # so a swap of the two classes would show, in either column
    assert q.loc["STAR", "n"] == 70 and t.loc["T1", "star_unit_pp"] == pytest.approx(100.0 / 70) and t.loc["T1", "galaxy_unit_pp"] == pytest.approx(100.0 / 60)
    assert t.loc["T2", "star_n"] == 0 and np.isnan(t.loc["T2", "star_unit_pp"]) and np.isnan(t.loc["T2", "galaxy_unit_pp"])  # an empty cell: no size
    assert "verdict" not in t.columns  # the numbers only
    with pytest.raises(ValueError, match="rows of the paired table"):
        S.tests_table(paired, [{"id": "X", "a": "our_x", "b": "nope", "g": "20-20.5", "b_stratum": "highb", "denominator": "a"}])


def test_tests_table_min_count_boundary():
    f, member = _big_world(n_qso=99)
    paired = S.paired_table(f, "our_x", "lst", member, {})
    t = S.tests_table(paired, [{"id": "T", "a": "our_x", "b": "lst", "g": "all", "b_stratum": "all", "denominator": "b"}])
    assert not t["in_family"].iloc[0]  # 99 < 100
    f, member = _big_world(n_qso=100)
    paired = S.paired_table(f, "our_x", "lst", member, {})
    assert S.tests_table(paired, [{"id": "T", "a": "our_x", "b": "lst", "g": "all", "b_stratum": "all", "denominator": "b"}])["in_family"].iloc[0]  # exactly 100


def test_counts_table_uses_truth_and_coverage_only():
    f = _frame()
    f["dec"] = [10, 10, -40, 10, 10, 10, 10, 10, 10, 10, 10, 10]
    cov = {"north": S.coverage_mask(f, {"dec_gt": -30})}
    c = S.counts_table(f, cov)
    a = c[(c.coverage == "all") & (c.g_stratum == "all") & (c.b_stratum == "all")].set_index("truth_class")["n"]
    assert a.to_dict() == {"QSO": 6, "STAR": 3, "GALAXY": 3}
    n = c[(c.coverage == "north") & (c.g_stratum == "all") & (c.b_stratum == "all")].set_index("truth_class")["n"]
    assert n.to_dict() == {"QSO": 5, "STAR": 3, "GALAXY": 3}  # Q2 sits at dec -40
    assert S.coverage_mask(pd.DataFrame({"dec": [-30.0, -29.999]}), {"dec_gt": -30}).tolist() == [False, True]  # the edge is outside ("dec > -30")
    assert S.coverage_mask(pd.DataFrame({"dec": [-30.0, -29.999]}), {"dec_min": -30}).tolist() == [True, True]


def test_abstain_agreement_and_missed_tables():
    f = _frame()
    our = pd.DataFrame({"benchmark_id": f["benchmark_id"].iloc[:-1], "x": ["QSO", "UNKNOWN", "STAR", "QSO", "QSO", "UNKNOWN", "STAR", "STAR", "GALAXY", "GALAXY", "UNKNOWN"]})  # G2 has no row
    a = S.abstain_table(f, our, {"x": "x"})
    t = a[(a.g_stratum == "all") & (a.b_stratum == "all")].groupby(["truth_class", "state"])["n"].sum()
    assert t.loc[("QSO", "unknown")] == 2 and t.loc[("GALAXY", "missing")] == 1 and t.loc[("STAR", "classified")] == 3
    mem = {"L": pd.DataFrame({"benchmark_id": f["benchmark_id"], "status": "not_member", "agreement": ["position_and_id"] * 6 + ["neither"] * 6}).assign(
        status=lambda d: np.where(d.benchmark_id.isin(["Q0", "Q1", "S0"]), "member", "not_member"))}
    ag = S.agreement_table(f, mem)
    assert ag.groupby("truth_class")["n"].sum().to_dict() == {"GALAXY": 3, "QSO": 6, "STAR": 3} and set(ag["list"]) == {"L"}
    assert ag[ag["status"] == "member"].groupby("truth_class")["n"].sum().to_dict() == {"QSO": 2, "STAR": 1}  # Q0, Q1, S0 are the members
    assert set(ag["status"]) == {"member", "not_member"} and set(ag["agreement"]) == {"position_and_id", "neither"}
    assert S.agreement_table(f, {"M": mem["L"].drop(columns="agreement")}).empty  # no id reading: no rows
    f["has_gaia_dr3"] = [True, True, False, False, True, False] + [True] * 6
    member = {"L": f["benchmark_id"].isin(["Q0", "Q1"])}
    mi = S.missed_inputs_table(f, member, ["L"]).set_index("group")
    assert (mi.loc["all QSO", "n"], mi.loc["all QSO", "n_missed"]) == (6, 4)
    assert (mi.loc["has_gaia_dr3=False", "n"], mi.loc["has_gaia_dr3=False", "n_missed"]) == (3, 3)
    assert (mi.loc["has_gaia_dr3=True", "n"], mi.loc["has_gaia_dr3=True", "n_missed"]) == (3, 1)


def test_coverage_variants_share_the_entry_of_their_list():
    assert S._coverage_for("catnorth@r0.5", {"catnorth": {"g_max": 21}}) == {"g_max": 21}
    assert S._coverage_for("catnorth", {"catnorth": {"g_max": 21}}) == {"g_max": 21}
    assert S._coverage_for("quaia", {"catnorth": {}}) is None
    assert S._coverage_for("catnorth@r0.5", {"catnorth": {"g_max": 21}, "catnorth@r0.5": {"g_max": 20}}) == {"g_max": 20}  # an entry of its own wins


def test_command_counts_only_and_variant_membership(tmp_path):
    manifest, truth, gaia, our = _world()
    f = S.build_frame(manifest, truth, gaia)
    rng = np.random.default_rng(6)
    p = _run(tmp_path, manifest, truth, gaia, our, {}, {"north": {"dec_gt": -30, "g_max": 21}}, extra=["--counts-only"])
    # --counts-only needs no label and no membership table, but _run passes --our-label/--our-cols: they are accepted and unused
    assert p.returncode == 0, p.stderr
    c = pd.read_csv(tmp_path / "out" / "m2_class_counts.csv")
    assert set(c["coverage"]) == {"all", "north"} and "m2_rates.csv" not in [x.name for x in (tmp_path / "out").iterdir()]
    assert c[(c.coverage == "all") & (c.g_stratum == "all") & (c.b_stratum == "all")]["n"].sum() == len(f)
    tables = {"catnorth": _membership(f["benchmark_id"], rng), "catnorth@r0.5": _membership(f["benchmark_id"], rng)}
    p = _run(tmp_path / "v", manifest, truth, gaia, our, tables, {"catnorth": {"g_max": 21}}) if (tmp_path / "v").mkdir() is None else None
    assert p.returncode == 0, p.stderr
    r = pd.read_csv(tmp_path / "v" / "out" / "m2_rates.csv")
    assert set(r[r.comparator == "catnorth@r0.5"]["denominator"]) == {"a", "b"}  # the variant used the entry of catnorth


def test_min_cell_boundary():
    """A cell of 29 objects shows counts only, a cell of 30 shows its rate and interval (rate_table and paired_table)."""
    for n, small in ((29, True), (30, False)):
        f, member = _big_world(n_qso=n, n_each=60)
        r = S.rate_table(f, member, {})
        c = r[(r.comparator == "our_x") & (r.class_group == "QSO") & (r.g_stratum == "all") & (r.b_stratum == "all")].iloc[0]
        assert c.n == n and bool(c.small_cell) is small and bool(np.isnan(c.rate)) is small and bool(np.isnan(c.lo)) is small
        p = S.paired_table(f, "our_x", "lst", member, {})
        q = p[(p.class_group == "QSO") & (p.g_stratum == "all") & (p.b_stratum == "all")].iloc[0]
        assert bool(q.small_cell) is small and bool(np.isnan(q["diff"])) is small and bool(np.isnan(q.mcnemar_p)) is small


def test_command_scores_the_fusion_stage_label_as_a_third_comparator(tmp_path):
    """make_our_label.py writes ``fusion_argmax_class`` (fusion stage only, auxiliary); the scorer takes it as the comparator ``our_fusion_argmax`` with the same cells, a missing class counts as not QSO."""
    manifest, truth, gaia, our = _world()
    our = our.assign(fusion_argmax_class=our["fusion_class"].replace("UNKNOWN", "STAR"))
    our.loc[our.index[[2, 7]], "fusion_argmax_class"] = np.nan
    f = S.build_frame(manifest, truth, gaia)
    tables = {"quaia": _membership(f["benchmark_id"], np.random.default_rng(5))}
    p = _run(tmp_path, manifest, truth, gaia, our, tables, {"quaia": {"g_max": 20.5}}, our_cols=("fusion=fusion_class", "gbm=gbm_class", "fusion_argmax=fusion_argmax_class"))
    assert p.returncode == 0, p.stderr
    out = tmp_path / "out"
    rates, paired, abstain = pd.read_csv(out / "m2_rates.csv"), pd.read_csv(out / "m2_paired.csv"), pd.read_csv(out / "m2_abstain.csv")
    assert {"our_fusion", "our_gbm", "our_fusion_argmax"} <= set(rates["comparator"]) and "our_fusion_argmax" in set(paired["a"]) and "our_fusion_argmax" in set(abstain["label"])
    info = json.loads((out / "m2_info.json").read_text())
    assert info["our_fusion_argmax_missing"] == 2 and info["our_fusion_missing"] == 0
    whole = abstain[(abstain["label"] == "our_fusion_argmax") & (abstain["g_stratum"] == "all") & (abstain["b_stratum"] == "all")]  # the strata overlap: the whole sample is the one that adds up
    assert whole[whole["state"] == "missing"]["n"].sum() == 2 and whole[whole["state"] == "unknown"]["n"].sum() == 0  # no abstention in the fusion-stage label
