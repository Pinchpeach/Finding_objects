"""``benchmark/lowlat_qso/c10_forced_wise/c10_score_arms.py`` (PREREG_C10_LOCK_2026-12-10.md section 4): the scoring of the three C10 arms, against answers worked out by hand or with plain loops.

What is pinned: the six-row verdict table and its boundaries (b - c = 24 / 25 and 9 / 10 at n = 497, exactly +5.0 and +2.0 %p at n = 500, p just below / above 0.05, STAR 2 / 3, GALAXY 3 / 4), the paired
counts of every table, the n < 30 rule, H1, the fill counts, the maskbits columns, the ``fracflux_r`` distribution (quartiles from 30 finite values, a list below), the W1 < 16.0 depth column
(strict, flux <= 0 counted apart, bit-for-bit consistency with the filled frame), the refusals (population differs from the one counted before any value, fill counts differ from the run log, H2 failed),
and the reading of the stored files end to end on a small synthetic benchmark.  Nothing here reaches the network (socket guard).
"""

from __future__ import annotations

import errno
import hashlib
import json
import math
import socket
import sys
from fractions import Fraction
from math import comb
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

V2 = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(V2 / "benchmark" / "lowlat_qso" / "c10_forced_wise"))
sys.path.insert(0, str(V2 / "benchmark" / "lowlat_qso"))
sys.path.insert(0, str(V2 / "benchmark"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import c10_score_arms as S  # noqa: E402


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def refuse(*a, **k):
        raise ConnectionRefusedError(errno.ECONNREFUSED, "blocked by the test guard")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: (_ for _ in ()).throw(socket.gaierror("blocked by the test guard")))


def exact_p(b: int, c: int) -> float:
    """Two-sided exact McNemar (binomial, p = 1/2) by integer arithmetic: 2 * P(X <= min) = 2 * sum C(n, i) / 2^n."""
    n, k = b + c, min(b, c)
    return min(1.0, float(Fraction(2 * sum(comb(n, i) for i in range(k + 1)), 2**n)))


# ---- the verdict table (lock 4.3) -------------------------------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize(
    "b,c,n,p,word",
    [
        (25, 0, 497, 6e-8, "조건 충족"),  # 25 / 497 = +5.03 %p
        (24, 0, 497, 1.2e-7, "미결"),  # 24 / 497 = +4.83 %p: below +5, not below +2
        (9, 0, 497, 0.0039, "올리지 못한다"),  # 9 / 497 = +1.81 %p < +2
        (10, 0, 497, 0.0020, "미결"),  # 10 / 497 = +2.01 %p
        (0, 0, 497, 1.0, "올리지 못한다"),
        (0, 40, 497, 1e-9, "올리지 못한다"),  # a loss is not "미결"
        (125, 100, 497, 0.109, "미결"),  # the lock's own example: +5.03 %p, p = 0.109
        (25, 0, 497, 0.05, "미결"),  # p = 0.05 is not < 0.05
        (25, 0, 497, 0.0499, "조건 충족"),
        (25, 0, 500, 1e-9, "조건 충족"),  # exactly +5.0 %p: "≥ +5" (integer arithmetic, no float rounding)
        (24, 0, 500, 1e-9, "미결"),
        (10, 0, 500, 1e-9, "미결"),  # exactly +2.0 %p is not "< +2"
        (9, 0, 500, 1e-9, "올리지 못한다"),
    ],
)
def test_the_completeness_word_at_the_lock_boundaries(b, c, n, p, word):
    assert S.completeness_word(b, c, n, p) == word


def test_the_boundary_pairs_with_the_real_p_value_around_0_05():
    """Both pairs have a difference above 25; the exact p is 0.0500163 for (159, 125) and 0.0499832 for (150, 117): the first is "미결", the second "조건 충족"."""
    assert exact_p(159, 125) == pytest.approx(0.05001631891918677, abs=1e-12) and exact_p(150, 117) == pytest.approx(0.04998317639678605, abs=1e-12)
    for b, c, word in ((159, 125, "미결"), (150, 117, "조건 충족")):
        v = S.verdict(100, b, c, 497 - 100 - b - c, 0, 0)
        assert v["p"] == pytest.approx(exact_p(b, c), abs=1e-12) and v["completeness"] == word and v["n"] == 497


@pytest.mark.parametrize("star,gal,word", [(0, 0, "통과"), (2, 3, "통과"), (3, 3, "부작용 있음"), (2, 4, "부작용 있음"), (3, 4, "부작용 있음"), (2, 0, "통과"), (0, 3, "통과")])
def test_the_safety_word_limits_are_two_stars_and_three_galaxies(star, gal, word):
    assert S.safety_word(star, gal) == word


@pytest.mark.parametrize(
    "b,c,word",
    [(12, 3, "올리지 못한다"),  # net 9 = +1.81 %p < 2, p = 0.035: the loss c must be subtracted, or this reads "미결"
     (40, 20, "미결"),  # net 20 = +4.02 %p < 5, p = 0.0102: without c this reads "조건 충족"
     (40, 15, "조건 충족"),  # net 25 = +5.03 %p, p = 0.0007
     (20, 40, "올리지 못한다")],
)
def test_the_loss_c_is_subtracted_and_the_exact_p_is_used(b, c, word):
    n = 497
    v = S.verdict(n - b - c - 100, b, c, 100, 0, 0)
    assert v["n"] == n and v["p"] == pytest.approx(exact_p(b, c), abs=1e-12) and v["completeness"] == word


def test_the_thresholds_equal_exact_rational_arithmetic_for_every_net_difference_up_to_n_300():
    """100 * net >= 5 * n and 100 * net < 2 * n are the lock's +5 / +2 percentage points; checked against Fraction for every (n, net)."""
    for n in range(1, 301):
        for net in range(-n, n + 1):
            up = S.completeness_word(max(net, 0), max(-net, 0), n, 0.001) == "조건 충족"
            down = S.completeness_word(max(net, 0), max(-net, 0), n, 0.5) == "올리지 못한다"
            assert up == (Fraction(net, n) >= Fraction(5, 100)), (n, net)
            assert down == (Fraction(net, n) < Fraction(2, 100)), (n, net)


def test_the_head_verdict_is_the_six_row_table_of_the_lock():
    table = {("조건 충족", "통과"): "올린다", ("조건 충족", "부작용 있음"): "부작용 있음(완전도: 조건 충족)", ("올리지 못한다", "통과"): "올리지 못한다",
             ("올리지 못한다", "부작용 있음"): "부작용 있음(완전도: 올리지 못한다)", ("미결", "통과"): "미결", ("미결", "부작용 있음"): "부작용 있음(완전도: 미결)"}
    for (comp, safe), head in table.items():
        assert S.head_word(comp, safe) == head


def test_the_verdict_is_always_two_sentences_with_the_numbers_and_a_head():
    v = S.verdict(100, 125, 100, 172, 3, 1)  # n = 497, +5.03 %p, p = 0.109; STAR 3 new (over the limit), GALAXY 1
    assert (v["a"], v["b"], v["c"], v["d"], v["n"]) == (100, 125, 100, 172, 497)
    assert v["completeness"] == "미결" and v["safety"] == "부작용 있음" and v["head"] == "부작용 있음(완전도: 미결)"
    assert v["diff_pp"] == pytest.approx(100 * 25 / 497) and v["p"] == pytest.approx(exact_p(125, 100), abs=1e-12) and v["p"] == pytest.approx(0.109, abs=5e-4)
    lines = v["text"].split("\n")
    assert len(lines) == 3 and lines[0] == "머리 판정: 부작용 있음(완전도: 미결)"
    assert lines[1].startswith("① 완전도: 미결") and "b=125" in lines[1] and "c=100" in lines[1] and "n=497" in lines[1] and "p=0.1094" in lines[1]
    assert lines[2].startswith("② 안전: 부작용 있음") and "STAR 3개(상한 2)" in lines[2] and "GALAXY 1개(상한 3)" in lines[2]
    ok = S.verdict(100, 125, 100, 172, 2, 3)
    assert ok["safety"] == "통과" and ok["head"] == "미결" and ok["text"].split("\n")[2].startswith("② 안전: 통과")


def test_the_text_writes_the_difference_and_the_interval_with_explicit_signs():
    up = S.verdict(300, 60, 10, 127, 0, 0)
    down = S.verdict(300, 10, 60, 127, 0, 0)
    assert up["ci_lo_pp"] > 0 and down["ci_hi_pp"] < 0  # both ends carry the same sign, so a missing "+" would show
    line = up["text"].split("\n")[1]
    assert f"{up['diff_pp']:+.2f} %p" in line and f"[{up['ci_lo_pp']:+.2f}, {up['ci_hi_pp']:+.2f}]" in line and "+10.06 %p" in line
    line = down["text"].split("\n")[1]
    assert f"{down['diff_pp']:+.2f} %p" in line and f"[{down['ci_lo_pp']:+.2f}, {down['ci_hi_pp']:+.2f}]" in line and "-10.06 %p" in line


def test_the_interval_has_the_sign_of_f1_minus_d_and_flips_when_the_roles_do():
    up = S.verdict(300, 60, 10, 127, 0, 0)
    down = S.verdict(300, 10, 60, 127, 0, 0)
    assert up["diff_pp"] == pytest.approx(100 * 50 / 497) and down["diff_pp"] == pytest.approx(-100 * 50 / 497)
    assert up["ci_lo_pp"] < up["diff_pp"] < up["ci_hi_pp"]
    assert up["ci_lo_pp"] == pytest.approx(-down["ci_hi_pp"], abs=1e-9) and up["ci_hi_pp"] == pytest.approx(-down["ci_lo_pp"], abs=1e-9)
    assert up["p"] == pytest.approx(down["p"])


def test_an_empty_population_is_an_error_not_a_verdict():
    with pytest.raises(ValueError):
        S.completeness_word(0, 0, 0, 1.0)


# ---- counting helpers --------------------------------------------------------------------------------------------------------------------------------------------------------------
def test_only_the_exact_label_qso_counts_as_a_quasar():
    got = S.is_qso(["QSO", "STAR", "UNKNOWN", None, np.nan, "qso", "GALAXY", "QSO "])
    assert got.tolist() == [True, False, False, False, False, False, False, False]


def test_pair_counts_are_both_new_gone_neither():
    d = np.array([1, 1, 1, 0, 0, 0, 1, 0], bool)
    f = np.array([1, 0, 1, 1, 0, 1, 0, 0], bool)
    assert S.pair_counts(d, f) == (2, 2, 2, 2)  # a: positions 0, 2; b (F only): 3, 5; c (D only): 1, 6; d: 4, 7
    with pytest.raises(ValueError):
        S.pair_counts(d, f[:-1])
    with pytest.raises(ValueError):
        S.pair_counts(np.array([True]), np.array([True, False, True]))  # numpy would broadcast this one silently


def test_a_cell_below_30_shows_counts_only_and_one_of_30_shows_rates_and_the_test():
    small = S.paired_row(10, 5, 4, 10, scope="x")  # n = 29
    assert small["n"] == 29 and small["small"] is True and (small["a"], small["b"], small["c"], small["d"]) == (10, 5, 4, 10) and small["k_D"] == 14 and small["k_arm"] == 15
    assert all(math.isnan(small[k]) for k in ("rate_D", "rate_arm", "diff_pp", "ci_lo_pp", "ci_hi_pp", "p_mcnemar"))
    big = S.paired_row(10, 5, 4, 11, scope="x")  # n = 30
    assert big["small"] is False and big["rate_D"] == pytest.approx(14 / 30) and big["rate_arm"] == pytest.approx(15 / 30) and big["diff_pp"] == pytest.approx(100 / 30)
    assert big["p_mcnemar"] == pytest.approx(exact_p(5, 4), abs=1e-12)


# ---- a generated table and an oracle written with plain loops --------------------------------------------------------------------------------------------------------------------
N = 2400
ZB, RB = ["<1", "1-2.2", "2.2-3.5", ">=3.5", "none"], ["<21", "21-22", "22-23", ">=23", "none"]
LS_TYPES = ["PSF", "REX", "PSF", "SER", "none", "DUP", "PSF", "weird"]  # i % 8; nearest-row labels as ``ls_type_label`` gives them ("weird" is "other")
LS_TYPES[7] = "other"


def make_frame(seed=5, break_h1=False):  # seed 5: new != gone for both false classes and STAR new != GALAXY new (seed 0 had 8/8 and 9/9: a swap of new and gone could not be seen)
    rng = np.random.default_rng(seed)
    rows = []
    for i in range(N):
        cls = ("QSO", "QSO", "QSO", "STAR", "GALAXY")[i % 5]
        row = dict(benchmark_id=f"SKY{i:06d}", truth_class=cls, highb=(i % 7) != 3, g_none=(i % 2) == 0, ls_type_nearest=LS_TYPES[i % 8], z_fine=ZB[(i // 3) % 5], r_coarse=RB[(i // 5 + i) % 5])
        reason = "" if i % 3 else (S.WF.REASON_FILLED, S.WF.REASON_FILLED, S.WF.REASON_NO_PHOTOMETRY, S.WF.REASON_BELOW_LISTING)[(i // 3) % 4]
        row["F1__reason"] = reason
        row["F0__reason"] = reason if reason in ("", S.WF.REASON_NO_PHOTOMETRY) else (S.WF.REASON_FILLED if (i // 3) % 8 < 5 else S.WF.REASON_BAND_NOT_USABLE)
        row[S.COL_MASK] = int(rng.choice([0, 0, 0, 256, 512, 768, 1]))
        row[S.COL_FRACFLUX] = float(rng.uniform(0, 0.6)) if i % 9 else np.nan
        row[S.COL_FLUX_W1] = float(rng.choice([-3.0, 0.0, 4.0, 10.0, 33.0, 33.2, 100.0, 500.0])) if i % 11 else np.nan
        base = str(rng.choice(["QSO", "STAR", "GALAXY", "UNKNOWN"], p=[0.45, 0.3, 0.2, 0.05]))
        row["D__fusion_class"], row["D__fusion_argmax_class"], row["D__gbm_class"] = base, base if i % 13 else None, str(rng.choice(["QSO", "STAR", "GALAXY"]))
        row["D__fusion_status"], row["D__gbm_status"] = "CLASSIFIED" if base != "UNKNOWN" else "ABSTAIN", "CLASSIFIED"
        for arm in S.FILL_ARMS:  # an arm changes labels of its filled objects only (H1: nothing else moves)
            filled = row[f"{arm}__reason"] == S.WF.REASON_FILLED
            flip = filled and rng.random() < 0.5
            row[f"{arm}__fusion_class"] = ("QSO" if base != "QSO" else "STAR") if flip else base
            row[f"{arm}__fusion_argmax_class"] = row["D__fusion_argmax_class"] if not flip else "QSO"
            row[f"{arm}__gbm_class"] = row["D__gbm_class"] if not (filled and rng.random() < 0.3) else "QSO"
            row[f"{arm}__fusion_status"], row[f"{arm}__gbm_status"] = row["D__fusion_status"], row["D__gbm_status"]
        rows.append(row)
    df = pd.DataFrame(rows)
    flux = df[S.COL_FLUX_W1]
    on = (df["F1__reason"] == S.WF.REASON_FILLED) & (flux > 0) & (flux != 4.0)  # band on where the flux is positive, except 4.0 (a withheld band of a filled object)
    df["F1__w1mag"] = np.where(on, 22.5 - 2.5 * np.log10(flux.where(flux > 0)) - S.WF.AB_VEGA["1"], np.nan)
    df["F0__w1mag"] = df["F1__w1mag"]
    if break_h1:  # one object with stored AllWISE values changes its label in F1
        i = int(df.index[(df["F1__reason"] == "") & (df["D__fusion_class"] != "QSO")][0])
        df.loc[i, "F1__fusion_class"] = "QSO"
        df.loc[i, "F1__gbm_status"] = "ABSTAIN"
    return df


@pytest.fixture(scope="module")
def frame():
    return make_frame()


@pytest.fixture(scope="module")
def res(frame):
    return S.score(frame, {})


def loop_counts(df, scope_fn, cls, label, arm, extra=lambda r: True):
    a = b = c = d = 0
    for r in df.to_dict("records"):
        if r["truth_class"] != cls or not scope_fn(r) or not extra(r):
            continue
        dq, fq = r[f"D__{label}"] == "QSO", r[f"{arm}__{label}"] == "QSO"
        a, b, c, d = a + (dq and fq), b + (fq and not dq), c + (dq and not fq), d + (not dq and not fq)
    return a, b, c, d


SCOPE_FN = {"all": lambda r: True, "highb": lambda r: r["highb"], "main_cell": lambda r: r["highb"] and r["g_none"],
            "P": lambda r: r["highb"] and r["g_none"] and r["ls_type_nearest"] == "PSF" and r["truth_class"] == "QSO"}  # P is a population of quasars


def test_the_generated_table_cannot_hide_a_swap_of_new_and_gone_or_of_star_and_galaxy(res):
    m = res["main"]
    star, gal = m["false_labels_main_cell"]["STAR"], m["false_labels_main_cell"]["GALAXY"]
    assert star["new"] != star["gone"] and gal["new"] != gal["gone"] and star["new"] != gal["new"] and star["gone"] != gal["gone"]
    assert m["b"] != m["c"] and star["k_D"] != star["k_F1"] and gal["k_D"] != gal["k_F1"] and star["n"] != 0


def test_the_population_rule_and_the_scopes_follow_the_lock(frame, res):
    n_main_qso = sum(1 for r in frame.to_dict("records") if r["truth_class"] == "QSO" and SCOPE_FN["main_cell"](r))
    n_p = sum(1 for r in frame.to_dict("records") if r["truth_class"] == "QSO" and SCOPE_FN["P"](r))
    assert n_p >= 200 and res["population"]["population"] == "P" and res["population"]["n_P"] == n_p and res["population"]["n_qso_main_cell"] == n_main_qso


def test_the_main_question_counts_are_the_plain_loop_counts(frame, res):
    a, b, c, d = loop_counts(frame, SCOPE_FN["P"], "QSO", "fusion_class", "F1")
    m = res["main"]
    assert (m["a"], m["b"], m["c"], m["d"]) == (a, b, c, d) and m["n"] == res["population"]["n_P"]
    for cls in ("STAR", "GALAXY"):
        sa, sb, sc, sd = loop_counts(frame, SCOPE_FN["main_cell"], cls, "fusion_class", "F1")
        f = m["false_labels_main_cell"][cls]
        assert (f["new"], f["gone"], f["n"], f["k_D"], f["k_F1"]) == (sb, sc, sa + sb + sc + sd, sa + sc, sa + sb)
        assert f["rate_diff_pp"] == pytest.approx(100 * (sb - sc) / (sa + sb + sc + sd))
    assert m["star_new"] == m["false_labels_main_cell"]["STAR"]["new"] and m["galaxy_new"] == m["false_labels_main_cell"]["GALAXY"]["new"]
    assert m["head"] == S.head_word(S.completeness_word(b, c, a + b + c + d, exact_p(b, c)), S.safety_word(m["star_new"], m["galaxy_new"]))


def test_the_population_is_every_main_cell_quasar_when_n_p_is_below_200(frame):
    small = frame[frame.index < 700].copy()
    masks, pop = S.masks_of(small)
    n_psf = sum(1 for r in small.to_dict("records") if r["truth_class"] == "QSO" and SCOPE_FN["P"](r))
    assert n_psf < 200 and pop["population"] == "all" and int(masks["P"].sum()) == pop["n_qso_main_cell"] > n_psf


def test_every_row_of_the_paired_table_equals_the_plain_loop_count(frame, res):
    t = res["paired"]
    morph = {"PSF": "PSF", "none": "none"}
    n_rows = 0
    for _, r in t.iterrows():
        n_rows += 1
        if r["axis"] == "all":
            exp = loop_counts(frame, SCOPE_FN[r["scope"]], r["truth_class"], r["label"], r["arm"])
        else:
            def in_bin(x, axis=r["axis"], b=r["bin"]):
                v = x["z_fine"] if axis == "z_fine" else x["r_coarse"] if axis == "r_coarse" else morph.get(x["ls_type_nearest"], "extended")
                return v == b
            exp = loop_counts(frame, SCOPE_FN[r["scope"]], "QSO", r["label"], r["arm"], in_bin)
        assert (r["a"], r["b"], r["c"], r["d"]) == exp, dict(r)
        assert r["n"] == sum(exp) and r["small"] == (r["n"] < 30)
        assert (not r["small"]) == (not math.isnan(r["rate_D"]))
    per_label_arm = len(S.PAIR_GROUPS) + len(S.BIN_SCOPES) * (len(S.O.BIN_ORDER["z_fine"]) + len(S.O.BIN_ORDER["r_coarse"]) + len(S.MORPH_ORDER))
    assert n_rows == len(S.LABELS) * len(S.FILL_ARMS) * per_label_arm  # every bin is a row, an empty one too


def test_the_tables_have_the_groups_the_lock_names_and_no_others(frame, res):
    every = [(s, c) for s in ("all", "highb", "main_cell") for c in ("QSO", "STAR", "GALAXY")]
    t = res["paired"]
    allrows = t[t["axis"] == "all"]
    assert set(zip(allrows["scope"], allrows["truth_class"])) == set(every) | {("P", "QSO")} and len(allrows) == 10 * 3 * 2
    bins = t[t["axis"] != "all"]
    assert set(zip(bins["scope"], bins["truth_class"])) == {("main_cell", "QSO"), ("highb", "QSO")} and set(bins["axis"]) == {"z_fine", "r_coarse", "morph"}
    for scope in ("main_cell", "highb"):
        sel = bins[bins["scope"] == scope]
        assert set(sel[sel["axis"] == "z_fine"]["bin"]) == set(ZB) and set(sel[sel["axis"] == "r_coarse"]["bin"]) == set(RB) and set(sel[sel["axis"] == "morph"]["bin"]) == {"PSF", "extended", "none"}
    assert set(t["label"]) == {"fusion_class", "fusion_argmax_class", "gbm_class"} and set(t["arm"]) == {"F1", "F0"}
    fill = res["fill"]
    for arm in ("F1", "F0"):
        sel = fill[fill["arm"] == arm]
        assert set(zip(sel["scope"], sel["truth_class"])) == set(every) | {("P", "QSO")} and len(sel) == 10  # P is a population of quasars: no P x STAR row
    mb = res["maskbits"]
    new = {("P", "QSO"), ("main_cell", "QSO"), ("main_cell", "STAR"), ("main_cell", "GALAXY")}
    assert set(zip(mb["scope"], mb["truth_class"])) == new and len(mb) == 8 and set(mb["arm"]) == {"F1", "F0"}
    ff = res["fracflux"]
    assert sorted(ff[ff["arm"] == "F1"]["group"]) == ["new_GALAXY_main_cell", "new_QSO_P", "new_STAR_main_cell"] and sorted(ff[ff["arm"] == "F0"]["group"]) == sorted(ff[ff["arm"] == "F1"]["group"])
    assert sorted(ff[ff["arm"] == "none"]["group"]) == ["reference_GALAXY_main_cell", "reference_QSO_P", "reference_STAR_main_cell"] and len(ff) == 9
    h1 = res["h1"]
    assert set(h1["column"]) == {"fusion_class", "fusion_status", "gbm_class", "gbm_status"} and len(h1) == 2 * 3 * 4


def test_h1_counts_the_changes_by_the_state_of_the_object_and_finds_one_that_moved_without_a_fill(frame):
    h1 = S.h1_table(frame)
    assert set(h1["group"]) == {"stored_allwise_values", "no_row_not_filled", "filled"}
    assert h1[h1["group"] != "filled"]["n_changed"].sum() == 0 and h1[h1["group"] == "filled"]["n_changed"].sum() > 0
    for arm in S.FILL_ARMS:
        n = sum(1 for r in frame.to_dict("records") if r[f"{arm}__reason"] == "")
        assert int(h1[(h1["arm"] == arm) & (h1["group"] == "stored_allwise_values") & (h1["column"] == "fusion_class")]["n"].iloc[0]) == n
        filled = sum(1 for r in frame.to_dict("records") if r[f"{arm}__reason"] == S.WF.REASON_FILLED)
        nofill = sum(1 for r in frame.to_dict("records") if r[f"{arm}__reason"] not in ("", S.WF.REASON_FILLED))
        sizes = h1[(h1["arm"] == arm) & (h1["column"] == "fusion_class")].set_index("group")["n"].to_dict()
        assert sizes == {"stored_allwise_values": n, "no_row_not_filled": nofill, "filled": filled} and filled > 0 and nofill > 0 and n + filled + nofill == len(frame)
    bad = S.h1_table(make_frame(break_h1=True))
    row = bad[(bad["arm"] == "F1") & (bad["group"] == "stored_allwise_values")].set_index("column")["n_changed"]
    assert row.to_dict() == {"fusion_class": 1, "fusion_status": 0, "gbm_class": 0, "gbm_status": 1}


def test_a_missing_label_on_both_sides_is_not_a_change():
    df = make_frame().head(40).copy()
    df["D__fusion_argmax_class"] = None
    df["F1__fusion_class"] = df["D__fusion_class"]
    df["F0__fusion_class"] = df["D__fusion_class"]
    df.loc[:, ["D__fusion_status", "F1__fusion_status", "F0__fusion_status"]] = np.nan
    h1 = S.h1_table(df)
    assert h1[h1["column"] == "fusion_status"]["n_changed"].sum() == 0


def test_the_fill_table_counts_the_reasons_per_arm_scope_and_class(frame, res):
    t = res["fill"]
    for _, r in t.iterrows():
        rows = [x for x in frame.to_dict("records") if x["truth_class"] == r["truth_class"] and SCOPE_FN[r["scope"]](x)]
        reasons = [x[f"{r['arm']}__reason"] for x in rows]
        assert r["n"] == len(rows) and r["has_allwise_values"] == reasons.count("") and r["filled"] == reasons.count("filled") and r["no_allwise_row"] == len(rows) - reasons.count("")
        assert r["no_allwise_row"] == sum(r[k] for k in ("filled", S.WF.REASON_NO_PHOTOMETRY, S.WF.REASON_BELOW_LISTING, S.WF.REASON_BAND_NOT_USABLE))


def new_loop(frame, arm, scope, cls):
    return [r for r in frame.to_dict("records") if r["truth_class"] == cls and SCOPE_FN[scope](r) and r[f"{arm}__fusion_class"] == "QSO" and r["D__fusion_class"] != "QSO"]


def test_the_maskbits_columns_count_bit_8_bit_9_both_and_any_among_the_new_objects(frame, res):
    t = res["maskbits"].set_index(["arm", "scope", "truth_class"])
    for arm in S.FILL_ARMS:
        for scope, cls in S.NEW_GROUPS:
            new = new_loop(frame, arm, scope, cls)
            b8 = [bool(r[S.COL_MASK] & 256) for r in new]
            b9 = [bool(r[S.COL_MASK] & 512) for r in new]
            row = t.loc[(arm, scope, cls)]
            assert row["n_new"] == len(new) and row["bit8_only"] == sum(x and not y for x, y in zip(b8, b9)) and row["bit9_only"] == sum(y and not x for x, y in zip(b8, b9))
            assert row["both"] == sum(x and y for x, y in zip(b8, b9)) and row["any_bit"] == sum(x or y for x, y in zip(b8, b9))
            assert row["any_bit"] == row["bit8_only"] + row["bit9_only"] + row["both"]
    assert t["n_new"].sum() > 0 and t["any_bit"].sum() > 0  # the generated table does exercise it


def test_a_missing_maskbits_value_counts_as_no_bit(frame):
    df = frame.copy()
    df[S.COL_MASK] = np.nan
    masks, _ = S.masks_of(df)
    t = S.maskbits_table(df, masks)
    assert t["n_new"].sum() > 0 and int(t[["bit8_only", "bit9_only", "both", "any_bit"]].to_numpy().sum()) == 0


def test_infinite_and_missing_values_are_not_finite_values():
    d = S._dist(pd.Series([1.0, np.inf, -np.inf, np.nan, 2.0]))
    assert (d["n"], d["n_missing"], d["n_finite"]) == (5, 3, 2) and d["values"] == "1;2" and d["median"] == pytest.approx(1.5)


def manual_percentile(sorted_values, q):
    """numpy's default (linear interpolation) written out."""
    pos = (len(sorted_values) - 1) * q / 100.0
    lo = math.floor(pos)
    hi = min(lo + 1, len(sorted_values) - 1)
    return sorted_values[lo] + (sorted_values[hi] - sorted_values[lo]) * (pos - lo)


def test_fracflux_gives_quartiles_from_30_finite_values_and_lists_the_values_below(frame, res):
    t = res["fracflux"].set_index(["group", "arm"])
    ref = [r[S.COL_FRACFLUX] for r in frame.to_dict("records") if r["truth_class"] == "QSO" and SCOPE_FN["P"](r)]
    fin = sorted(x for x in ref if not math.isnan(x))
    row = t.loc[("reference_QSO_P", "none")]
    assert row["n"] == len(ref) and row["n_missing"] == len(ref) - len(fin) and row["n_finite"] == len(fin) >= 30
    assert row["median"] == pytest.approx(manual_percentile(fin, 50)) and row["q25"] == pytest.approx(manual_percentile(fin, 25)) and row["q75"] == pytest.approx(manual_percentile(fin, 75))
    assert (row["values"] if isinstance(row["values"], str) else "") == ""
    for arm in S.FILL_ARMS:
        new = [r[S.COL_FRACFLUX] for r in new_loop(frame, arm, "P", "QSO")]
        fin = sorted(x for x in new if not math.isnan(x))
        row = t.loc[("new_QSO_P", arm)]
        assert row["n"] == len(new) and row["n_missing"] == len(new) - len(fin)
        if len(fin) >= 30:
            assert row["q25"] == pytest.approx(manual_percentile(fin, 25)) and not (isinstance(row["values"], str) and row["values"])
        else:
            assert math.isnan(row["q25"]) and math.isnan(row["q75"]) and row["values"] == ";".join(f"{x:.6g}" for x in fin)


def test_a_group_of_30_objects_with_fewer_finite_values_is_listed_not_summarised():
    v = pd.Series([0.1 * k for k in range(1, 21)] + [np.nan] * 12)  # 32 objects, 20 finite
    d = S._dist(v)
    assert (d["n"], d["n_missing"], d["n_finite"]) == (32, 12, 20) and math.isnan(d["q25"]) and d["median"] == pytest.approx(1.05)
    assert d["values"].split(";")[0] == "0.1" and len(d["values"].split(";")) == 20
    d30 = S._dist(pd.Series(np.arange(1.0, 31.0)))  # 30 finite values: quartiles
    assert d30["q25"] == pytest.approx(8.25) and d30["q75"] == pytest.approx(22.75) and d30["values"] == ""  # numpy linear: positions 7.25 and 21.75 of 0..29


# ---- the depth column (lock 4.4 item 8) ----------------------------------------------------------------------------------------------------------------------------------------------
def depth_frame():
    """Ten F1-filled objects: flux_w1 = 100 (m1 14.801), 10 (17.301), 33.2 (15.998, below), 33.0 (16.005, not below), 0, -1, NaN, 500 (13.05), 33.2 (a second PSF), 4 (band withheld, 18.3)."""
    flux = [100.0, 10.0, 33.2, 33.0, 0.0, -1.0, np.nan, 500.0, 33.2, 4.0]
    cls = ["QSO", "QSO", "QSO", "STAR", "STAR", "GALAXY", "GALAXY", "QSO", "GALAXY", "QSO"]
    t = ["PSF", "PSF", "PSF", "REX", "none", "PSF", "SER", "PSF", "PSF", "PSF"]
    df = pd.DataFrame(dict(benchmark_id=[f"SKY{i:06d}" for i in range(10)], truth_class=cls, highb=True, g_none=True, ls_type_nearest=t, z_fine="none", r_coarse="none"))
    df[S.COL_FLUX_W1] = flux
    df["F1__reason"] = [S.WF.REASON_FILLED] * 9 + [S.WF.REASON_FILLED]
    df["F1__reason"] = df["F1__reason"].where(df.index != 6, S.WF.REASON_BELOW_LISTING)  # object 6 is not filled: not in any depth group
    f = pd.Series(flux)
    df["F1__w1mag"] = np.where((f > 0) & (f != 4.0), 22.5 - 2.5 * np.log10(f.where(f > 0)) - 2.699, np.nan)
    return df


def test_the_depth_column_is_strict_at_16_counts_nonpositive_flux_apart_and_splits_by_morphology():
    df = depth_frame()
    masks, _ = S.masks_of(df)
    table, check = S.depth_table(df, masks)
    t = table.set_index(["group", "truth_class"])
    # filled objects: 0-5 and 7-9 (object 6 is not filled).  m1 < 16: objects 0 (14.80), 2 (15.998), 7 (13.30), 8 (15.998); not: 1 (17.30), 3 (16.005), 9 (18.30); 4, 5 have flux <= 0 (apart).
    assert t.loc[("all_filled", "total")][["n_filled", "n_flux_w1_positive", "n_flux_w1_not_positive_or_missing", "n_w1_below_16"]].tolist() == [9, 7, 2, 4]
    assert t.loc[("all_filled", "QSO")][["n_filled", "n_w1_below_16"]].tolist() == [5, 3]  # 0, 1, 2, 7, 9 filled; below: 0, 2, 7
    assert t.loc[("all_filled", "STAR")][["n_filled", "n_flux_w1_not_positive_or_missing", "n_w1_below_16"]].tolist() == [2, 1, 0]  # 3 (16.005) and 4 (flux 0)
    assert t.loc[("all_filled", "GALAXY")][["n_filled", "n_flux_w1_not_positive_or_missing", "n_w1_below_16"]].tolist() == [2, 1, 1]  # 5 (-1), 8 (15.998); 6 is not filled
    assert t.loc[("all_filled_PSF", "total")][["n_filled", "n_w1_below_16"]].tolist() == [7, 4]  # PSF objects 0, 1, 2, 5, 7, 8, 9 (all filled); below: 0, 2, 7, 8
    assert t.loc[("all_filled_extended", "total")]["n_filled"] == 1 and t.loc[("all_filled_none", "total")]["n_filled"] == 1  # 3 is REX (6, SER, is not filled), 4 has no LS row
    # n_P < 200 here, so P is every main-cell quasar (the lock's rule): the quasars 0, 1, 2, 7, 9, all filled
    assert t.loc[("P_filled", "total")][["n_filled", "n_w1_below_16"]].tolist() == [5, 3] and t.loc[("P_filled", "QSO")]["n_filled"] == 5
    assert check["n_filled"] == 9 and check["n_w1_band_on"] == 6 and check["n_w1_band_withheld"] == 3 and check["bit_equal"] is True


def test_a_magnitude_exactly_at_the_threshold_is_not_below_it(monkeypatch):
    df = depth_frame()
    masks, _ = S.masks_of(df)
    monkeypatch.setattr(S, "DEPTH_W1_VEGA", float(S.w1_vega(pd.Series([100.0])).iloc[0]))  # the magnitude of object 0 (flux 100) is the threshold itself
    t = S.depth_table(df, masks)[0].set_index(["group", "truth_class"])
    assert t.loc[("all_filled", "total")]["n_w1_below_16"] == 1  # only object 7 (flux 500) is brighter; object 0 is at the threshold, not below it


def test_the_bit_for_bit_check_fails_on_a_difference_in_the_last_digits():
    df = depth_frame()
    masks, _ = S.masks_of(df)
    assert S.depth_table(df, masks)[1]["bit_equal"] is True
    df["F1__w1mag"] = df["F1__w1mag"] + 1e-12  # a NaN stays NaN
    check = S.depth_table(df, masks)[1]
    assert check["bit_equal"] is False and check["n_w1_band_on"] == 6 and check["n_bit_equal"] == 0


def test_the_morphology_groups_of_the_depth_table_add_up_to_all_filled():
    df = depth_frame()
    masks, _ = S.masks_of(df)
    t = S.depth_table(df, masks)[0].set_index(["group", "truth_class"])["n_filled"]
    assert t[("all_filled_PSF", "total")] + t[("all_filled_extended", "total")] + t[("all_filled_none", "total")] == t[("all_filled", "total")]


# ---- the refusal conditions, one by one -------------------------------------------------------------------------------------------------------------------------------------------------
def good_summary():
    def arm(a):
        return dict(wise_fill_arm=a, log_fill={"fusion": {"arm": a}, "gbm": {"arm": a}})
    return dict(status="complete", h2=dict(passed=True), arms={"D": dict(wise_fill_arm="D"), "F1": arm("F1"), "F0": arm("F0"), "D2": dict(wise_fill_arm="D")})


def test_the_summary_check_accepts_a_complete_run_and_names_each_refusal():
    S.check_summary(good_summary())
    cases = []
    for status in ("running", "failed", "stopped_h2", None):
        s = good_summary(); s["status"] = status; cases.append((s, "not complete"))
    s = good_summary(); del s["h2"]; cases.append((s, "H2 did not pass"))
    s = good_summary(); s["h2"] = dict(passed=False); cases.append((s, "H2 did not pass"))
    s = good_summary(); s["arms"]["F1"]["wise_fill_arm"] = "D"; cases.append((s, "read the arm as"))
    for arm in ("F1", "F0"):
        for model in ("fusion", "gbm"):
            s = good_summary(); s["arms"][arm]["log_fill"][model] = None; cases.append((s, f"no \\[wise_fill\\] line in the {model}"))
    s = good_summary(); del s["arms"]["D2"]; cases.append((s, "no D2"))
    for s, text in cases:
        with pytest.raises(S.ScoreRefused, match=text):
            S.check_summary(s)


COUNTED = dict(n_P=497, n_population=497, n_qso_main_cell=598, n_star_main_cell=147, n_galaxy_main_cell=1296, population="P")


def test_every_number_of_the_population_counted_before_the_values_is_compared():
    S.check_counted_population(dict(COUNTED), dict(COUNTED))
    for k, other in (("n_P", 496), ("n_population", 498), ("n_qso_main_cell", 599), ("n_star_main_cell", 148), ("n_galaxy_main_cell", 1295), ("population", "all")):
        with pytest.raises(S.ScoreRefused, match=k):
            S.check_counted_population(dict(COUNTED, **{k: other}), dict(COUNTED))


def test_every_field_of_the_fill_report_is_compared_with_the_run_log_line():
    rep = dict(arm="F1", rows=15, no_allwise_row=11, filled=8, reasons={"filled": 8, "x": 3}, artifact_masked=2, band_withheld={"W1": 1, "W2": 2})
    assert S.compare_report_to_log(rep, json.loads(json.dumps(rep))) == []
    for k, other in (("arm", "F0"), ("rows", 16), ("no_allwise_row", 10), ("filled", 7), ("reasons", {"filled": 8}), ("artifact_masked", 3), ("band_withheld", {"W1": 1, "W2": 3})):
        assert S.compare_report_to_log(rep, dict(rep, **{k: other})) == [k]
    assert S.compare_report_to_log(rep, {}) == ["arm", "rows", "no_allwise_row", "filled", "reasons", "artifact_masked", "band_withheld"]


# ---- the stored files end to end on a small synthetic benchmark ------------------------------------------------------------------------------------------------------------------------
from test_our_side_experiments import _benchmark  # noqa: E402

NS = 90
CLS6 = ["STAR", "QSO", "GALAXY", "STAR", "QSO", "QSO"]  # the galaxies sit at even i, so the main cell (no Gaia G) holds some
LS_T = ["PSF", "REX", "PSF", "SER", "PSF"]
PHOT = {  # i % 5 -> (flux_w1, ivar_w1, flux_w2, ivar_w2); S/N = flux * sqrt(ivar)
    0: (200.0, 0.04, 3.0, 1.0),  # S/N 40 and 3
    1: (1.0, 4.0, 0.6, 1.0),  # 2.0 and 0.6: below the listing threshold
    2: (5.0, 1.0, -1.0, 1.0),  # exactly 5.0 and -1: F1 fills W1 only; F0 refuses (a flux is not positive)
    3: (np.nan, np.nan, np.nan, np.nan),  # no forced photometry
    4: (100.0, 0.0001, 50.0, 1.0),  # S/N 1.0 and 50: F1 fills via W2, the W1 magnitude is withheld
}


def _cls(i):
    return CLS6[i % 6]


def _no_row(i):
    return i % 3 == 1


def _mask(i):
    return 256 if i % 10 == 0 else (512 if i % 10 == 5 else 0)


def _d_label(i):
    c = _cls(i)
    return "QSO" if (c == "QSO" and i % 4 != 0) else ("GALAXY" if c == "GALAXY" else "STAR")


def _fills(i, arm):
    """The plain-loop reading of lock 3.2 for the synthetic photometry: (reason, W1 band on, W2 band on)."""
    if not _no_row(i):
        return "", False, False
    f1, v1, f2, v2 = PHOT[i % 5]
    ok1, ok2 = v1 == v1 and f1 == f1 and v1 > 0, v2 == v2 and f2 == f2 and v2 > 0
    if not ok1 and not ok2:
        return S.WF.REASON_NO_PHOTOMETRY, False, False
    s1, s2 = (f1 * math.sqrt(v1) if ok1 else None), (f2 * math.sqrt(v2) if ok2 else None)
    if arm == "F1":
        if not ((s1 is not None and s1 >= 5) or (s2 is not None and s2 >= 5)):
            return S.WF.REASON_BELOW_LISTING, False, False
        return S.WF.REASON_FILLED, bool(s1 is not None and s1 >= 2), bool(s2 is not None and s2 >= 2)
    if ok1 and ok2 and f1 > 0 and f2 > 0:
        return S.WF.REASON_FILLED, True, True
    return S.WF.REASON_BAND_NOT_USABLE, False, False


def _arm_label(i, arm):
    d = _d_label(i)
    if arm == "D" or _fills(i, arm)[0] != S.WF.REASON_FILLED:
        return d
    if arm == "F1":
        return "QSO" if i % 2 == 0 else d
    return "QSO" if i % 3 != 0 else ("STAR" if d == "QSO" else d)


def _oracle_report(arm):
    rs = [_fills(i, arm) for i in range(NS)]
    no_row = [i for i in range(NS) if _no_row(i)]
    filled = [i for i in no_row if rs[i][0] == S.WF.REASON_FILLED]
    reasons = {}
    for i in no_row:
        reasons[rs[i][0]] = reasons.get(rs[i][0], 0) + 1
    return dict(arm=arm, rows=NS, no_allwise_row=len(no_row), filled=len(filled), reasons=reasons, artifact_masked=sum(1 for i in filled if _mask(i)),
                band_withheld={"W1": sum(1 for i in filled if not rs[i][1]), "W2": sum(1 for i in filled if not rs[i][2])})


def _write_label(folder: Path, arm: str) -> str:
    folder.mkdir(parents=True)
    ids = [f"SKY{i:06d}" for i in range(NS)]
    lab = [_arm_label(i, arm) for i in range(NS)]
    pd.DataFrame(dict(benchmark_id=ids, fusion_class=lab, fusion_status="CLASSIFIED", fusion_confidence=0.9, fusion_margin=0.5, prior_gaia_density=np.nan, fusion_argmax_class=lab, gbm_class=lab,
                      gbm_status="CLASSIFIED", gbm_confidence=0.9, gbm_margin=0.5)).to_csv(folder / "our_label.csv", index=False)
    sha = hashlib.sha256((folder / "our_label.csv").read_bytes()).hexdigest()
    (folder / "our_label.sha256").write_text(f"{sha}  our_label.csv\n")
    return sha


def _synthetic(tmp_path, tweak=lambda summary, counts: None):
    sky = _benchmark(tmp_path, n=NS)
    ids = [f"SKY{i:06d}" for i in range(NS)]
    t = pd.read_csv(sky / "truth.csv")
    t.loc[: NS - 1, "truth_class"] = [_cls(i) for i in range(NS)]
    t.to_csv(sky / "truth.csv", index=False)
    ls = pd.DataFrame(dict(benchmark_id=ids, flux_r=10.0, nobs_r=2, type=[LS_T[i % 5] for i in range(NS)], _sep_arcsec=0.1, flux_w1=[PHOT[i % 5][0] for i in range(NS)],
                           flux_ivar_w1=[PHOT[i % 5][1] for i in range(NS)], flux_w2=[PHOT[i % 5][2] for i in range(NS)], flux_ivar_w2=[PHOT[i % 5][3] for i in range(NS)],
                           maskbits=[_mask(i) for i in range(NS)], fracflux_r=[0.01 * i for i in range(NS)]))
    ls.to_csv(sky / "catalog_features" / "desi_legacy_trd.csv.gz", index=False)
    aw = pd.read_csv(sky / "catalog_features" / "allwise_trd.csv.gz")
    aw[~aw["benchmark_id"].isin([ids[i] for i in range(NS) if _no_row(i)])].to_csv(sky / "catalog_features" / "allwise_trd.csv.gz", index=False)
    arms = tmp_path / "arms"
    summary = dict(status="complete", prereg_commit="f" * 40, order=list(S.ARMS) + ["D2"], arms={}, h2=dict(passed=True, sha256_equal=True, rows_equal=NS, rows_total=NS), d2_same_as_d=True)
    for name, arm in (("D", "D"), ("F1", "F1"), ("F0", "F0"), ("D2", "D")):
        sha = _write_label(arms / f"arm_{name}", arm)
        rep = None if arm == "D" else _oracle_report(arm)
        summary["arms"][name] = dict(folder=f"arm_{name}", wise_fill_arm=arm, wall_s=1.5, label_sha256=sha, log_fill={"fusion": json.loads(json.dumps(rep)), "gbm": json.loads(json.dumps(rep))})  # two separate copies: a test changes one model's line only
    # g_none: no Gaia row (even i) or a row without G (object 1); not |b| < 20: i % 7 == 0 and objects 8, 10 (-15 and 19.999 degrees) are low
    main = [i for i in range(NS) if (i % 2 == 0 or i == 1) and i % 7 != 0 and i not in (8, 10)]
    n_psf = sum(1 for i in main if _cls(i) == "QSO" and LS_T[i % 5] == "PSF")
    n_q = sum(1 for i in main if _cls(i) == "QSO")
    counts = dict(main_population=dict(n_P=n_psf, n_population=n_q, n_qso_main_cell=n_q, n_star_main_cell=sum(1 for i in main if _cls(i) == "STAR"),
                                       n_galaxy_main_cell=sum(1 for i in main if _cls(i) == "GALAXY"), population="all"))  # n_P < 200: the question is asked on all main-cell quasars
    tweak(summary, counts)
    (arms / "c10_arms_run.json").write_text(json.dumps(summary))
    (tmp_path / "counts.json").write_text(json.dumps(counts))
    return sky, arms, tmp_path / "counts.json", main


def _run(tmp_path, **kw):
    sky, arms, counts, main = _synthetic(tmp_path, **kw)
    out = tmp_path / "scores"
    res = S.run(sky / "truth.csv", sky / "manifest.csv", sky / "catalog_features", arms, counts, out)
    return res, out, main


def test_the_stored_files_give_the_plain_loop_main_question_and_every_output_file(tmp_path):
    res, out, main = _run(tmp_path)
    p = [i for i in main if _cls(i) == "QSO"]
    a = sum(1 for i in p if _arm_label(i, "F1") == "QSO" and _d_label(i) == "QSO")
    b = sum(1 for i in p if _arm_label(i, "F1") == "QSO" and _d_label(i) != "QSO")
    c = sum(1 for i in p if _arm_label(i, "F1") != "QSO" and _d_label(i) == "QSO")
    assert (res["main"]["a"], res["main"]["b"], res["main"]["c"]) == (a, b, c) and res["main"]["n"] == len(p) and b > 0
    for cls in ("STAR", "GALAXY"):
        q = [i for i in main if _cls(i) == cls]
        assert res["main"]["false_labels_main_cell"][cls]["new"] == sum(1 for i in q if _arm_label(i, "F1") == "QSO" and _d_label(i) != "QSO")
        assert res["main"]["false_labels_main_cell"][cls]["n"] == len(q)
    for name in ("paired_counts.csv", "h1_label_changes.csv", "fill_counts.csv", "maskbits_new.csv", "fracflux_r.csv", "depth_w1.csv", "timing.csv", "main_question.json", "main_question.txt", "score_info.json",
                 "report.txt", "run_info.json"):
        assert (out / name).exists(), name
    assert (out / "arms" / "arm_F1" / "our_label.csv").exists() and (out / "arms" / "c10_arms_run.json").exists()  # the arms are copied next to the scores
    assert (out / "main_question.txt").read_text().startswith("머리 판정: ")
    info = json.loads((out / "score_info.json").read_text())
    assert info["prereg_commit"] == "f" * 40 and set(info["label_sha256"]) == {"D", "F1", "F0", "D2"} and info["depth_check"]["bit_equal"] is True


def test_the_fill_counts_the_tool_computes_equal_the_plain_loop_reading_of_the_lock(tmp_path):
    res, out, main = _run(tmp_path)  # S.run raises unless the pipeline's fill reports equal the oracle's (the run log stand-in)
    info = json.loads((out / "score_info.json").read_text())
    for arm in S.FILL_ARMS:
        assert info["reports"][arm]["filled"] == _oracle_report(arm)["filled"] > 0 and info["reports"][arm]["reasons"] == _oracle_report(arm)["reasons"]
        assert info["reports"][arm]["artifact_masked"] == _oracle_report(arm)["artifact_masked"] > 0
    f1 = info["reports"]["F1"]
    assert f1["band_withheld"]["W1"] > 0 and f1["band_withheld"]["W2"] > 0  # both kinds of withheld band occur


def test_the_depth_column_counts_by_flux_whatever_the_band_snr_on_the_stored_files(tmp_path):
    res, out, main = _run(tmp_path)
    filled = [i for i in range(NS) if _fills(i, "F1")[0] == S.WF.REASON_FILLED]
    below = [i for i in filled if PHOT[i % 5][0] > 0 and 22.5 - 2.5 * math.log10(PHOT[i % 5][0]) - 2.699 < 16.0]
    t = pd.read_csv(out / "depth_w1.csv", keep_default_na=False).set_index(["group", "truth_class"])
    assert int(t.loc[("all_filled", "total")]["n_filled"]) == len(filled) and int(t.loc[("all_filled", "total")]["n_w1_below_16"]) == len(below) > 0
    withheld = [i for i in filled if not _fills(i, "F1")[1]]
    assert withheld and any(i in below for i in withheld)  # a filled object whose W1 band is withheld (S/N 1.0, flux 100) still counts: m1 = 14.8
    assert res["depth_check"]["n_w1_band_withheld"] == len(withheld)


def test_h1_is_zero_outside_the_filled_objects_on_the_stored_files(tmp_path):
    res, out, main = _run(tmp_path)
    h1 = pd.read_csv(out / "h1_label_changes.csv", keep_default_na=False)
    assert h1[h1["group"] != "filled"]["n_changed"].sum() == 0 and h1[h1["group"] == "filled"]["n_changed"].sum() > 0


def test_the_maskbits_and_fracflux_files_equal_the_plain_loop_reading_of_the_stored_inputs(tmp_path):
    res, out, main = _run(tmp_path)
    p_set = [i for i in main if _cls(i) == "QSO"]  # n_P < 200 here: the population of the question is every main-cell quasar
    groups = {("P", "QSO"): p_set, **{("main_cell", c): [i for i in main if _cls(i) == c] for c in ("QSO", "STAR", "GALAXY")}}
    mb = pd.read_csv(out / "maskbits_new.csv", keep_default_na=False).set_index(["arm", "scope", "truth_class"])
    ff = pd.read_csv(out / "fracflux_r.csv", keep_default_na=False, dtype=str).set_index(["group", "arm"])
    seen_mask = seen_ff = 0
    for arm in ("F1", "F0"):
        for (scope, cls), members in groups.items():
            new = [i for i in members if _arm_label(i, arm) == "QSO" and _d_label(i) != "QSO"]
            b8 = [_mask(i) & 256 != 0 for i in new]
            b9 = [_mask(i) & 512 != 0 for i in new]
            row = mb.loc[(arm, scope, cls)]
            assert (row["n_new"], row["bit8_only"], row["bit9_only"], row["both"], row["any_bit"]) == (len(new), sum(x and not y for x, y in zip(b8, b9)), sum(y and not x for x, y in zip(b8, b9)),
                                                                                                        sum(x and y for x, y in zip(b8, b9)), sum(x or y for x, y in zip(b8, b9)))
            seen_mask += int(row["any_bit"])
            if (scope, cls) != ("main_cell", "QSO"):
                want = sorted(0.01 * i for i in new)
                row = ff.loc[(f"new_{cls}_{scope}", arm)]
                assert int(row["n"]) == len(new) and row["values"] == ";".join(f"{x:.6g}" for x in want) and row["q25"] in ("nan", "")  # fewer than 30: listed, no quartiles
                seen_ff += len(new)
    assert seen_mask > 0 and seen_ff > 0  # the synthetic benchmark does exercise both columns
    ref = ff.loc[("reference_QSO_P", "none")]
    assert ref["values"] == ";".join(f"{x:.6g}" for x in sorted(0.01 * i for i in p_set)) and int(ref["n"]) == len(p_set)


def test_the_timing_table_follows_the_order_of_the_run(tmp_path):
    res, out, main = _run(tmp_path)
    t = pd.read_csv(out / "timing.csv")
    assert t["run"].tolist() == ["D", "F1", "F0", "D2"] and t["wall_s"].tolist() == [1.5] * 4


def test_the_command_line_default_for_the_counts_is_the_file_made_before_any_value(monkeypatch):
    seen = {}

    def fake_run(*args):
        seen["args"] = args
        return {"main": {"text": "머리 판정: x"}}

    monkeypatch.setattr(S, "run", fake_run)
    assert S.main(["--truth", "t.csv", "--manifest", "m.csv", "--catalog-root", "root", "--arms-dir", "arms", "--out", "out"]) == 0
    counts = seen["args"][4]
    assert counts == S.HERE / "counts_before_values" / "c10_counts.json" and counts.exists()
    assert json.loads(counts.read_text())["main_population"]["n_P"] == 497


def _refused(tmp_path, tweak, text):
    with pytest.raises(S.ScoreRefused, match=text):
        _run(tmp_path, tweak=tweak)
    out = tmp_path / "scores"
    refused = json.loads((out / "score_refused.json").read_text())
    assert refused["refused"] and set(refused) == {"refused"}  # only the D2 refusal carries facts next to the message
    assert not (out / "paired_counts.csv").exists() and not (out / "main_question.txt").exists()  # no table, no verdict
    assert json.loads((out / "run_info.json").read_text())["status"] == "failed"


def test_a_failed_h2_stops_the_scoring_before_any_table(tmp_path):
    _refused(tmp_path, lambda s, c: s["h2"].update(passed=False), "H2 did not pass")


def test_an_incomplete_arm_run_is_not_scored(tmp_path):
    _refused(tmp_path, lambda s, c: s.update(status="stopped_h2"), "not complete")


def test_a_population_other_than_the_one_counted_before_any_value_is_refused(tmp_path):
    _refused(tmp_path, lambda s, c: c["main_population"].update(n_qso_main_cell=c["main_population"]["n_qso_main_cell"] + 1), "n_qso_main_cell")


def test_a_different_psf_count_n_p_is_refused_too(tmp_path):
    _refused(tmp_path, lambda s, c: c["main_population"].update(n_P=c["main_population"]["n_P"] - 1), "n_P")


def test_fill_counts_that_differ_from_the_run_log_are_not_used_for_a_verdict(tmp_path):
    def tweak(s, c):
        s["arms"]["F1"]["log_fill"]["gbm"]["filled"] += 1

    _refused(tmp_path, tweak, "differ from the gbm run log in \\['filled'\\]")


def test_the_code_must_have_read_the_arm_asked_for(tmp_path):
    _refused(tmp_path, lambda s, c: s["arms"]["F0"].update(wise_fill_arm="F1"), "the code read")


def test_a_run_log_without_the_wise_fill_line_is_refused(tmp_path):
    _refused(tmp_path, lambda s, c: s["arms"]["F1"]["log_fill"].update(fusion=None), "no \\[wise_fill\\] line")


def test_a_label_file_that_is_not_the_one_the_wrapper_hashed_is_refused(tmp_path):
    def tweak(s, c):
        s["arms"]["F1"]["label_sha256"] = "0" * 64

    _refused(tmp_path, tweak, "not the one the wrapper hashed")


def test_a_label_file_changed_after_its_sha_was_written_stops_the_run(tmp_path):
    sky, arms, counts, main = _synthetic(tmp_path)
    with open(arms / "arm_F1" / "our_label.csv", "a") as fh:
        fh.write("SKY999999,QSO,CLASSIFIED,0.9,0.5,,QSO,QSO,CLASSIFIED,0.9,0.5\n")
    with pytest.raises(ValueError, match="is not the recorded"):
        S.run(sky / "truth.csv", sky / "manifest.csv", sky / "catalog_features", arms, counts, tmp_path / "scores")
    assert not (tmp_path / "scores" / "paired_counts.csv").exists()


def test_the_command_line_runs_and_prints_the_two_sentences(tmp_path, capsys):
    sky, arms, counts, main = _synthetic(tmp_path)
    assert S.main(["--truth", str(sky / "truth.csv"), "--manifest", str(sky / "manifest.csv"), "--catalog-root", str(sky / "catalog_features"), "--arms-dir", str(arms), "--counts-json", str(counts),
                   "--out", str(tmp_path / "scores")]) == 0
    text = capsys.readouterr().out
    assert text.startswith("머리 판정: ") and "① 완전도: " in text and "② 안전: " in text


def test_the_run_record_names_the_arms_as_the_code_reads_them_and_the_lock(tmp_path):
    res, out, main = _run(tmp_path)
    r = json.loads((out / "run_info.json").read_text())
    assert r["extra"]["wise_fill_arm"] == {"F1": "F1", "F0": "F0"} and r["extra"]["prereg_commit"] == "f" * 40 and set(r["extra"]["label_sha256"]) == {"D", "F1", "F0", "D2"}
    assert r["extra"]["wise_fill_report"]["F1"]["filled"] == _oracle_report("F1")["filled"] and r["status"] == "ok"
    assert any(i for i in r["inputs"] if str(i.get("path", "")).endswith("arms")) or r["input_runs"] is not None


def test_a_list_path_is_refused_like_in_the_other_tools(tmp_path):
    sky, arms, counts, main = _synthetic(tmp_path)
    with pytest.raises(ValueError, match="M2 list material"):
        S.run(sky / "truth.csv", sky / "manifest.csv", sky / "catalog_features", arms, counts, tmp_path / "membership_out")


# ---- H1 failure is a refusal with the facts only (lock 4.5 and ADDENDUM 2) --------------------------------------------------------------------------------------------------------------
def test_the_h1_facts_of_a_clean_table_are_sixteen_zero_counts_and_no_objects(frame):
    facts = S.h1_refusal_facts(frame)
    assert set(facts) == {"by_column", "objects"} and facts["objects"] == [] and len(facts["by_column"]) == 2 * 2 * 4
    assert {(r["arm"], r["group"], r["column"]) for r in facts["by_column"]} == {(a, g, c) for a in S.FILL_ARMS for g in S.H1_ZERO_GROUPS for c in S.H1_COLUMNS}
    assert all(set(r) == {"arm", "group", "column", "n_changed"} and r["n_changed"] == 0 for r in facts["by_column"])  # no group size: it would give the number of filled objects
    S.check_h1(frame)  # nothing raised: label changes in the filled objects are expected, not failures


def test_the_h1_facts_name_the_changed_object_with_the_d_label_and_the_arm_label():
    df = make_frame(break_h1=True)
    i = int(df.index[(df["F1__reason"] == "") & (df["D__fusion_class"] != "QSO") & (df["F1__fusion_class"] == "QSO")][0])
    facts = S.h1_refusal_facts(df)
    assert {(r["arm"], r["group"], r["column"]): r["n_changed"] for r in facts["by_column"] if r["n_changed"]} == {("F1", "stored_allwise_values", "fusion_class"): 1, ("F1", "stored_allwise_values", "gbm_status"): 1}
    assert facts["objects"] == [dict(arm="F1", group="stored_allwise_values", column="fusion_class", benchmark_id=f"SKY{i:06d}", d_value=df.loc[i, "D__fusion_class"], arm_value="QSO"),
                                dict(arm="F1", group="stored_allwise_values", column="gbm_status", benchmark_id=f"SKY{i:06d}", d_value="CLASSIFIED", arm_value="ABSTAIN")]


def test_a_label_change_in_a_no_row_not_filled_object_of_the_other_arm_is_listed_in_its_own_group_and_arm():
    df = make_frame()
    i = int(df.index[df["F0__reason"] == S.WF.REASON_NO_PHOTOMETRY][0])
    df.loc[i, "F0__gbm_class"] = "QSO" if df.loc[i, "D__gbm_class"] != "QSO" else "STAR"
    facts = S.h1_refusal_facts(df)
    assert [(r["arm"], r["group"], r["column"], r["n_changed"]) for r in facts["by_column"] if r["n_changed"]] == [("F0", "no_row_not_filled", "gbm_class", 1)]
    assert [(o["arm"], o["group"], o["column"], o["benchmark_id"], o["d_value"]) for o in facts["objects"]] == [("F0", "no_row_not_filled", "gbm_class", f"SKY{i:06d}", df.loc[i, "D__gbm_class"])]
    assert facts["objects"][0]["arm_value"] == df.loc[i, "F0__gbm_class"] != df.loc[i, "D__gbm_class"]


def test_the_objects_of_the_h1_facts_are_sorted_by_id_and_a_missing_label_is_none_not_nan():
    df = make_frame()
    rows = list(df.index[df["F1__reason"] == ""][:3])[::-1]  # three stored-value objects, changed in reverse order of the table
    for i in rows:
        df.loc[i, "F1__fusion_class"] = "CHANGED"
    df.loc[rows[0], "D__fusion_class"] = None  # missing on the D side only: a change in F1 (F0 is made missing too, so that it is not a second change), shown as null
    df.loc[rows[0], "F0__fusion_class"] = None
    facts = S.h1_refusal_facts(df.iloc[::-1])  # the table itself in reverse order: only a sort of the ids makes the file independent of the row order
    ids = [o["benchmark_id"] for o in facts["objects"]]
    assert ids == sorted(ids) and len(ids) == 3 and {o["arm"] for o in facts["objects"]} == {"F1"}
    assert [o["d_value"] for o in facts["objects"]].count(None) == 1 and json.loads(json.dumps(facts, allow_nan=False)) == facts  # strict JSON: no NaN anywhere


def test_a_failed_h1_is_a_refusal_with_the_facts_and_never_a_verdict_or_a_table():
    with pytest.raises(S.ScoreRefused, match=r"H1 failed: .*F1 stored_allwise_values/fusion_class: 1; F1 stored_allwise_values/gbm_status: 1\)") as err:
        S.check_h1(make_frame(break_h1=True))
    assert set(err.value.facts) == {"h1"} and err.value.facts["h1"] == S.h1_refusal_facts(make_frame(break_h1=True))
    with pytest.raises(S.ScoreRefused, match="H1 failed"):  # score() itself refuses before it computes anything from the arms
        S.score(make_frame(break_h1=True), {})
    text = json.dumps(err.value.facts)
    for forbidden in ('"filled"', '"n"', '"a"', '"b"', '"c"', '"p"', "머리 판정", "완전도"):  # no filled-side number, no a/b/c/d/p, no sentence
        assert forbidden not in text and forbidden not in str(err.value)


def test_a_clean_table_is_scored_and_the_main_question_has_no_withholding_fields(frame):
    m = S.score(frame, {})["main"]
    assert m["head"] and m["sentence_1"] and m["sentence_2"] and m["text"].startswith("머리 판정: ")
    assert "verdict_withheld" not in m and "h1_failures" not in m  # the withholding path is gone: H1 failure is a refusal


def edit_label(tmp_path, summary, name, edit):
    """Change one arm's label file in a synthetic run and keep its recorded SHA-256 and the wrapper's summary consistent (the change is then a result, not a corrupted file)."""
    folder = tmp_path / "arms" / f"arm_{name}"
    lab = pd.read_csv(folder / "our_label.csv", dtype={"benchmark_id": str})
    edit(lab)
    lab.to_csv(folder / "our_label.csv", index=False)
    sha = hashlib.sha256((folder / "our_label.csv").read_bytes()).hexdigest()
    (folder / "our_label.sha256").write_text(f"{sha}  our_label.csv\n")
    summary["arms"][name]["label_sha256"] = sha


def _h1_refused(tmp_path, arm, col, text):
    """A synthetic run where ``arm`` moves object SKY000000 (stored AllWISE values, not filled) in column ``col``; returns the refusal and the output folder."""
    def tweak(s, c):
        edit_label(tmp_path, s, arm, lambda lab: lab.__setitem__(col, lab[col].where(lab["benchmark_id"] != "SKY000000", text)))

    with pytest.raises(S.ScoreRefused, match="H1 failed"):
        _run(tmp_path, tweak=tweak)
    out = tmp_path / "scores"
    return out, json.loads((out / "score_refused.json").read_text())


@pytest.mark.parametrize("arm, col", [("F1", "fusion_class"), ("F1", "gbm_class"), ("F0", "fusion_status"), ("F0", "gbm_status")])
def test_a_label_that_moves_without_a_fill_is_refused_with_the_facts_only_on_the_stored_files(tmp_path, arm, col):
    out, refused = _h1_refused(tmp_path, arm, col, "CHANGED")
    assert set(refused) == {"refused", "h1"} and "H1 failed" in refused["refused"] and f"{arm} stored_allwise_values/{col}: 1" in refused["refused"]
    d_value = pd.read_csv(tmp_path / "arms" / "arm_D" / "our_label.csv", dtype={"benchmark_id": str}).set_index("benchmark_id").loc["SKY000000", col]
    assert [(o["arm"], o["group"], o["column"], o["benchmark_id"], o["d_value"], o["arm_value"]) for o in refused["h1"]["objects"]] == [(arm, "stored_allwise_values", col, "SKY000000", d_value, "CHANGED")]
    assert sum(r["n_changed"] for r in refused["h1"]["by_column"]) == 1 and len(refused["h1"]["by_column"]) == 16
    assert sorted(p.name for p in out.iterdir()) == ["run_info.json", "score_refused.json"]  # no table, no verdict, no arms copy: nothing of the filled objects is written
    info = json.loads((out / "run_info.json").read_text())
    assert info["status"] == "failed" and "H1 failed" in info["note"]
    assert info["extra"]["h1"] == refused["h1"]  # the failed run record carries the same facts as the refusal file, and nothing of the filled objects
    facts = json.dumps(refused["h1"]).replace("no_row_not_filled", "")  # the facts, not the message (the message says that no number of the filled objects is written)
    for forbidden in ("filled", "paired", "머리 판정", "① 완전도", "main_question"):  # the filled group, the paired counts and the sentences are not in the facts
        assert forbidden not in facts, forbidden
    assert "머리 판정" not in refused["refused"] and "완전도" not in refused["refused"]


def test_an_h1_defect_in_a_no_row_not_filled_object_is_refused_too_on_the_stored_files(tmp_path):
    no_row_not_filled = next(i for i in range(NS) if _no_row(i) and _fills(i, "F1")[0] != S.WF.REASON_FILLED)  # an object F1 does not fill

    def tweak(s, c):
        edit_label(tmp_path, s, "F1", lambda lab: lab.__setitem__("fusion_class", lab["fusion_class"].where(lab["benchmark_id"] != f"SKY{no_row_not_filled:06d}", "CHANGED")))

    with pytest.raises(S.ScoreRefused, match="F1 no_row_not_filled/fusion_class: 1"):
        _run(tmp_path, tweak=tweak)
    refused = json.loads((tmp_path / "scores" / "score_refused.json").read_text())
    assert [(o["arm"], o["group"], o["benchmark_id"]) for o in refused["h1"]["objects"]] == [("F1", "no_row_not_filled", f"SKY{no_row_not_filled:06d}")]
    assert sorted(p.name for p in (tmp_path / "scores").iterdir()) == ["run_info.json", "score_refused.json"]


def test_the_command_line_raises_the_h1_refusal_and_prints_neither_sentence_nor_number(tmp_path, capsys):
    def tweak(s, c):
        edit_label(tmp_path, s, "F0", lambda lab: lab.__setitem__("gbm_class", lab["gbm_class"].where(lab["benchmark_id"] != "SKY000000", "QSO")))

    sky, arms, counts, main = _synthetic(tmp_path, tweak=tweak)
    with pytest.raises(S.ScoreRefused, match="F0 stored_allwise_values/gbm_class: 1"):
        S.main(["--truth", str(sky / "truth.csv"), "--manifest", str(sky / "manifest.csv"), "--catalog-root", str(sky / "catalog_features"), "--arms-dir", str(arms), "--counts-json", str(counts),
                "--out", str(tmp_path / "scores")])
    assert capsys.readouterr().out == "" and not (tmp_path / "scores" / "main_question.txt").exists()


def test_an_h1_defect_and_a_d2_difference_together_give_the_d2_refusal_first(tmp_path):
    def tweak(s, c):
        edit_label(tmp_path, s, "F1", lambda lab: lab.__setitem__("fusion_class", lab["fusion_class"].where(lab["benchmark_id"] != "SKY000000", "QSO")))
        edit_label(tmp_path, s, "D2", lambda lab: lab.__setitem__("gbm_class", lab["gbm_class"].where(lab["benchmark_id"] != "SKY000007", "CHANGED")))

    with pytest.raises(S.ScoreRefused, match="D2 .* differs from D in"):
        _run(tmp_path, tweak=tweak)
    assert set(json.loads((tmp_path / "scores" / "score_refused.json").read_text())) == {"refused", "d2_vs_d"}  # ADDENDUM 1 first: only the D - D2 facts are written


# ---- D2 against D (ADDENDUM 1 of the lock) -----------------------------------------------------------------------------------------------------------------------------------------------
def d2_frame(n=12):
    """D and D2 label columns only (no scope column: the comparison is over all train objects)."""
    rng = np.random.default_rng(3)
    df = pd.DataFrame(dict(benchmark_id=[f"SKY{i:06d}" for i in range(n)]))
    for k, col in enumerate(S.D2_DIFF_COLUMNS):
        vals = [("QSO", "STAR", "GALAXY", "UNKNOWN")[(i + k) % 4] for i in range(n)]
        df[f"D__{col}"], df[f"D2__{col}"] = vals, list(vals)
    for col in S.D2_NUMERIC_COLUMNS:
        v = rng.uniform(0.2, 0.9, n)
        df[f"D__{col}"], df[f"D2__{col}"] = v, v.copy()
    return df


def test_the_d2_columns_are_the_five_label_columns_and_the_four_numbers_of_the_addendum():
    assert set(S.D2_DIFF_COLUMNS) == {"fusion_class", "fusion_status", "fusion_argmax_class", "gbm_class", "gbm_status"} and len(S.D2_DIFF_COLUMNS) == 5
    assert set(S.D2_NUMERIC_COLUMNS) == {"fusion_confidence", "fusion_margin", "gbm_confidence", "gbm_margin"} and len(S.D2_NUMERIC_COLUMNS) == 4


def test_identical_d2_and_d_labels_are_not_different_and_every_maximum_is_zero():
    d2 = S.d2_vs_d(d2_frame())
    assert d2["different"] is False and d2["n_objects_different"] == 0 and d2["n"] == 12
    assert set(d2["n_different_by_column"]) == set(S.D2_DIFF_COLUMNS) and not any(d2["n_different_by_column"].values())
    assert d2["max_abs_diff"] == {c: 0.0 for c in S.D2_NUMERIC_COLUMNS} and d2["n_finite_mismatch"] == {c: 0 for c in S.D2_NUMERIC_COLUMNS}


@pytest.mark.parametrize("col", S.D2_DIFF_COLUMNS)
def test_one_object_with_one_of_the_five_columns_different_makes_d2_different(col):
    df = d2_frame()
    df.loc[7, f"D2__{col}"] = "CHANGED"
    d2 = S.d2_vs_d(df)
    assert d2["different"] is True and d2["n_objects_different"] == 1
    assert d2["n_different_by_column"] == {c: (1 if c == col else 0) for c in S.D2_DIFF_COLUMNS}


def test_the_objects_are_counted_once_and_every_object_of_the_table_counts_not_only_the_main_cell():
    df = d2_frame()
    df["highb"], df["g_none"] = False, False  # outside every scope: still compared (the addendum says "train 5,848 전부", not the main cell)
    df.loc[3, "D2__gbm_class"] = "X"
    df.loc[3, "D2__fusion_class"] = "X"
    df.loc[9, "D2__gbm_status"] = "X"
    d2 = S.d2_vs_d(df)
    assert d2["n_objects_different"] == 2 and d2["n_different_by_column"]["gbm_class"] == 1 and d2["n_different_by_column"]["fusion_class"] == 1 and d2["n_different_by_column"]["gbm_status"] == 1


def test_a_missing_value_on_both_sides_is_the_same_and_on_one_side_is_different():
    df = d2_frame()
    df["D__fusion_argmax_class"] = df["D2__fusion_argmax_class"] = None
    assert S.d2_vs_d(df)["different"] is False
    df.loc[4, "D2__fusion_argmax_class"] = "QSO"
    d2 = S.d2_vs_d(df)
    assert d2["different"] is True and d2["n_different_by_column"]["fusion_argmax_class"] == 1


def test_confidence_and_margin_differences_are_described_by_their_largest_absolute_value_and_never_make_d2_different():
    df = d2_frame()
    df.loc[2, "D2__fusion_confidence"] = df.loc[2, "D__fusion_confidence"] + 0.25
    df.loc[5, "D2__fusion_confidence"] = df.loc[5, "D__fusion_confidence"] - 0.4  # larger, negative: the absolute value counts
    df.loc[8, "D2__gbm_margin"] = df.loc[8, "D__gbm_margin"] + 1e-12
    d2 = S.d2_vs_d(df)
    assert d2["different"] is False and d2["n_objects_different"] == 0
    assert d2["max_abs_diff"]["fusion_confidence"] == pytest.approx(0.4, abs=1e-12) and d2["max_abs_diff"]["gbm_margin"] == pytest.approx(1e-12, abs=1e-15)
    assert d2["max_abs_diff"]["fusion_margin"] == 0.0 and d2["max_abs_diff"]["gbm_confidence"] == 0.0


def test_a_number_finite_on_one_side_only_is_counted_apart_and_not_in_the_maximum():
    df = d2_frame()
    df.loc[1, "D__gbm_confidence"] = np.nan
    d2 = S.d2_vs_d(df)
    assert d2["n_finite_mismatch"]["gbm_confidence"] == 1 and d2["max_abs_diff"]["gbm_confidence"] == 0.0 and d2["different"] is False
    df.loc[1, "D2__gbm_confidence"] = np.nan  # NaN on both sides: not a mismatch
    assert S.d2_vs_d(df)["n_finite_mismatch"]["gbm_confidence"] == 0


def test_d2_lists_the_objects_that_differ_by_column_with_the_d_and_d2_values_only():
    df = d2_frame()
    for arm in ("F1", "F0"):  # fill-arm columns exist in the real table; their values must never reach the D - D2 facts
        for col in S.D2_DIFF_COLUMNS:
            df[f"{arm}__{col}"] = f"{arm}-SECRET"
    df.loc[3, "D2__gbm_class"] = "X"
    df.loc[3, "D2__fusion_class"] = "Y"
    df.loc[9, "D2__gbm_class"] = None  # missing on one side: a difference, shown as null
    d2 = S.d2_vs_d(df)
    assert d2["different_objects"]["gbm_class"] == [dict(benchmark_id="SKY000003", D=df.loc[3, "D__gbm_class"], D2="X"), dict(benchmark_id="SKY000009", D=df.loc[9, "D__gbm_class"], D2=None)]
    assert d2["different_objects"]["fusion_class"] == [dict(benchmark_id="SKY000003", D=df.loc[3, "D__fusion_class"], D2="Y")]
    assert all(d2["different_objects"][c] == [] for c in ("fusion_status", "fusion_argmax_class", "gbm_status"))
    assert {c: len(v) for c, v in d2["different_objects"].items()} == d2["n_different_by_column"]  # the lists and the counts say the same
    assert "SECRET" not in json.dumps(d2, allow_nan=False)


def test_the_d2_object_lists_are_sorted_by_id_whatever_the_table_order():
    df = d2_frame()
    for i in (10, 2, 7):
        df.loc[i, "D2__fusion_class"] = "Z"
    ids = [o["benchmark_id"] for o in S.d2_vs_d(df.iloc[::-1].reset_index(drop=True))["different_objects"]["fusion_class"]]
    assert ids == ["SKY000002", "SKY000007", "SKY000010"]


def test_the_refusal_carries_facts_next_to_its_message_and_other_refusals_carry_none():
    assert S.ScoreRefused("x").facts == {} and S.ScoreRefused("x", facts={"a": 1}).facts == {"a": 1} and str(S.ScoreRefused("x", facts={"a": 1})) == "x"


def _d2_refused(tmp_path, edit):
    def tweak(s, c):
        edit_label(tmp_path, s, "D2", edit)

    with pytest.raises(S.ScoreRefused, match="D2 .* differs from D in"):
        _run(tmp_path, tweak=tweak)
    out = tmp_path / "scores"
    return out, json.loads((out / "score_refused.json").read_text())


@pytest.mark.parametrize("col", S.D2_DIFF_COLUMNS)
def test_a_d2_that_differs_in_one_object_outside_the_main_cell_is_refused_with_the_facts_only(tmp_path, col):
    out, refused = _d2_refused(tmp_path, lambda lab: lab.__setitem__(col, lab[col].where(lab["benchmark_id"] != "SKY000007", "CHANGED")))  # object 7 is not in the main cell
    assert set(refused) == {"refused", "d2_vs_d"} and "1 of 90 train objects" in refused["refused"]
    f = refused["d2_vs_d"]
    assert f["different"] is True and f["n_objects_different"] == 1 and f["n"] == NS and f["n_different_by_column"][col] == 1 and sum(f["n_different_by_column"].values()) == 1
    d_value = pd.read_csv(tmp_path / "arms" / "arm_D" / "our_label.csv", dtype={"benchmark_id": str}).set_index("benchmark_id").loc["SKY000007", col]
    assert f["different_objects"][col] == [dict(benchmark_id="SKY000007", D=d_value, D2="CHANGED")]  # the ids and the two default-arm values, per column
    assert all(v == [] for c, v in f["different_objects"].items() if c != col) and set(f["different_objects"]) == set(S.D2_DIFF_COLUMNS)
    assert sorted(p.name for p in out.iterdir()) == ["run_info.json", "score_refused.json"]  # no table, no verdict, no arms copy: nothing of F1 or F0 is written
    assert json.loads((out / "run_info.json").read_text())["status"] == "failed"


def test_a_d2_that_differs_in_the_confidence_only_is_scored_and_its_largest_difference_is_written(tmp_path):
    def tweak(s, c):
        def edit(lab):
            lab.loc[lab["benchmark_id"] == "SKY000003", "fusion_confidence"] = 0.7  # 0.9 -> 0.7
            lab.loc[lab["benchmark_id"] == "SKY000004", "fusion_confidence"] = 0.6  # 0.9 -> 0.6 (the larger one)
            lab.loc[lab["benchmark_id"] == "SKY000005", "gbm_margin"] = 0.4  # 0.5 -> 0.4

        edit_label(tmp_path, s, "D2", edit)

    res, out, main = _run(tmp_path, tweak=tweak)
    m = json.loads((out / "main_question.json").read_text())
    d2 = m["d2_vs_d"]
    assert d2["different"] is False and d2["sha256_equal"] is False and d2["n_objects_different"] == 0
    assert d2["max_abs_diff"]["fusion_confidence"] == pytest.approx(0.3) and d2["max_abs_diff"]["gbm_margin"] == pytest.approx(0.1)
    assert d2["max_abs_diff"]["fusion_margin"] == 0.0 and d2["max_abs_diff"]["gbm_confidence"] == 0.0
    assert (out / "main_question.txt").read_text().startswith("머리 판정: ")  # D2 = D in the five columns: the verdict goes ahead
    assert d2["different_objects"] == {c: [] for c in S.D2_DIFF_COLUMNS}  # nothing differs: the lists are empty
    report = (out / "report.txt").read_text()
    assert "D2 대 D" in report and "최대 절대 차이 fusion_confidence 0.3" in report and "파일 SHA-256 다름" in report and "모두 같음" in report


def test_only_d_and_d2_need_the_four_probability_columns_the_fill_arms_are_scored_without_them(tmp_path):
    def tweak(s, c):
        for arm in ("F1", "F0"):  # the fill arms are scored by label and status only; a table without the four numeric columns is still a complete arm
            edit_label(tmp_path, s, arm, lambda lab: lab.drop(columns=list(S.D2_NUMERIC_COLUMNS), inplace=True))

    res, out, main = _run(tmp_path, tweak=tweak)
    assert (out / "main_question.txt").read_text().startswith("머리 판정: ")
    with pytest.raises(S.ScoreRefused, match="no column"):  # but D and D2 do: the ADDENDUM 1 description is made from them
        _run(tmp_path / "again", tweak=lambda s, c: edit_label(tmp_path / "again", s, "D2", lambda lab: lab.drop(columns=["gbm_margin"], inplace=True)))


def test_a_byte_identical_d2_has_every_maximum_zero_and_the_same_sha(tmp_path):
    res, out, main = _run(tmp_path)
    d2 = json.loads((out / "main_question.json").read_text())["d2_vs_d"]
    assert d2["sha256_equal"] is True and d2["different"] is False and set(d2["max_abs_diff"].values()) == {0.0}
    assert res["d2_vs_d"] == d2 and "파일 SHA-256 같음" in (out / "report.txt").read_text()
    assert json.loads((out / "score_info.json").read_text())["d2_vs_d"] == d2


def test_a_summary_without_a_d2_is_refused_before_any_table(tmp_path):
    _refused(tmp_path, lambda s, c: s["arms"].pop("D2"), "no D2")


# ---- the depth column marked unused in the report ----------------------------------------------------------------------------------------------------------------------------------------
def test_the_report_marks_the_depth_column_unused_when_it_is_not_bit_for_bit_and_used_when_it_is(tmp_path, monkeypatch):
    res, out, main = _run(tmp_path / "ok")
    assert "깊이 열 사용함" in (out / "report.txt").read_text() and json.loads((out / "score_info.json").read_text())["depth_column_used"] is True
    original = S.w1_vega
    monkeypatch.setattr(S, "w1_vega", lambda flux: original(flux) + 1e-12)
    res, out, main = _run(tmp_path / "off")
    report = (out / "report.txt").read_text()
    assert "깊이 열 사용 안 함" in report and "깊이 열 사용함" not in report and json.loads((out / "score_info.json").read_text())["depth_column_used"] is False
    assert res["depth_check"]["bit_equal"] is False and (out / "main_question.txt").read_text().startswith("머리 판정: ")  # unrelated to the verdict
