"""``benchmark/lowlat_qso/c13_upper_limits/c13_score_arms.py`` (PREREG_C13_LOCK_2026-12-11.md sections 4.2-4.4): the scoring of the arms D and U, against answers worked out by hand or with plain loops.

What is pinned: that the tool cannot make a judgement (no word of a verdict in any string of the module or in any file it writes; no threshold), the firing counts (first line of the report), the crosstab of the
input-changed objects (every 4 x 4 cell is a row), the list of the changed objects, the four-way QSO decision counts (b = only U, c = only D; UNKNOWN and a missing label are no quasar), the accuracy description
(UNKNOWN is wrong; exact McNemar), the colour table, the upper bound, H1 on the five columns of the objects whose input did not change (a defect is a refusal that carries per-column counts and the changed objects
and nothing about the input-changed ones), the refusals (wrong run summary, label file other than the one hashed, counts that differ from those made before any label), and the reading of the stored files end to end on
the real benchmark tables with the stored label L as arm D and a hand-made table as arm U (the real U is never made here).  Nothing here reaches the network (socket guard).
"""

from __future__ import annotations

import ast
import errno
import hashlib
import json
import shutil
import socket
import sys
from fractions import Fraction
from math import comb
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

V2 = Path(__file__).resolve().parents[2]
C13 = V2 / "benchmark" / "lowlat_qso" / "c13_upper_limits"
sys.path.insert(0, str(C13))
sys.path.insert(0, str(V2 / "benchmark" / "lowlat_qso" / "c10_forced_wise"))
sys.path.insert(0, str(V2 / "benchmark" / "lowlat_qso"))
sys.path.insert(0, str(V2 / "benchmark"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import c13_score_arms as S  # noqa: E402

SCORE_FILE = C13 / "c13_score_arms.py"
SKY = V2 / "benchmark" / "sdss_sky"
STORED_LABEL = V2 / "benchmark" / "lowlat_qso" / "results_2026-12-08_m2_label" / "our_label.csv"
ROWS_FILE = C13 / "variant_table_record" / "upper_limit_rows.csv"
STATES = ("QSO", "STAR", "GALAXY", "UNKNOWN")
BANNED = ("올린다", "올리지 못한다", "미결", "조건 충족", "통과", "부작용", "결함", "영향 없", "영향이 없", "채택", "기각", "verdict", "adopt", "no effect", "harmless")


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
    return 1.0 if n == 0 else min(1.0, float(Fraction(2 * sum(comb(n, i) for i in range(k + 1)), 2**n)))


# ---- a synthetic table -------------------------------------------------------------------------------------------------------------------------------------------------------------------
H1_COLS = S.H1_COLUMNS


def synthetic(n: int = 420, seed: int = 7) -> pd.DataFrame:
    """A table with every column ``score`` reads: scopes, bands, D colour, the five label / status columns of D and U.  U differs from D only in input-changed objects (so H1 holds)."""
    rng = np.random.default_rng(seed)
    truth = rng.choice(["QSO", "STAR", "GALAXY"], n, p=[0.4, 0.3, 0.3])
    frame = pd.DataFrame(dict(benchmark_id=[f"SKY{i:06d}" for i in range(n)], truth_class=truth, highb=rng.random(n) < 0.9, g_none=rng.random(n) < 0.55,
                              ls_type_nearest=rng.choice(["PSF", "REX", "none"], n, p=[0.5, 0.3, 0.2])))
    u = rng.random(n)
    frame["u_w1"] = u < 0.03
    frame["u_w2"] = (u >= 0.03) & (u < 0.2)
    frame.loc[(u >= 0.2) & (u < 0.23), ["u_w1", "u_w2"]] = True  # both bands
    colour = rng.normal(0.5, 0.5, n)
    colour[rng.random(n) < 0.08] = np.nan
    colour[5] = 0.8  # exactly the threshold
    frame["d_colour"] = colour
    d_cls = np.where(rng.random(n) < 0.8, truth, rng.choice(STATES, n)).astype(object)
    g_cls = np.where(rng.random(n) < 0.8, truth, rng.choice(STATES, n)).astype(object)
    argmax = d_cls.copy()
    argmax[rng.random(n) < 0.03] = None  # a missing value in a column that is only compared (H1), never tabulated
    for col, base in (("fusion_class", d_cls), ("fusion_argmax_class", argmax), ("gbm_class", g_cls)):
        frame[f"D__{col}"] = base
    frame["D__fusion_status"] = np.where(pd.isna(argmax), "NOT_CLASSIFIED", "CLASSIFIED")
    frame["D__gbm_status"] = "CLASSIFIED"
    for col in H1_COLS:
        frame[f"U__{col}"] = frame[f"D__{col}"]
    ic = (frame["u_w1"] | frame["u_w2"]).to_numpy()
    flip = ic & (rng.random(n) < 0.35)  # some input-changed objects change their labels in the two label columns
    for col in ("fusion_class", "gbm_class"):
        new = rng.choice(STATES, n)
        frame.loc[flip, f"U__{col}"] = new[flip]
    frame.loc[flip & (rng.random(n) < 0.5), "U__fusion_status"] = "OTHER"
    frame.loc[ic & (rng.random(n) < 0.1), "U__fusion_argmax_class"] = "UNKNOWN"
    return frame


def in_scope(row, scope: str) -> bool:
    if scope == "all":
        return True
    if scope == "highb":
        return bool(row.highb)
    if scope == "g_none_highb":
        return bool(row.g_none and row.highb)
    return bool(row.g_none and row.highb and row.truth_class == "QSO" and row.ls_type_nearest == "PSF")  # P


def is_changed(a, b) -> bool:
    if pd.isna(a) and pd.isna(b):
        return False
    return a != b or pd.isna(a) != pd.isna(b)


@pytest.fixture(scope="module")
def frame():
    return synthetic()


@pytest.fixture(scope="module")
def firing(frame):
    rows = pd.DataFrame(dict(benchmark_id=["SKY1", "SKY2", "SKY3", "SKY4"], band=["W1", "W2", "W2", "W2"], stored_mag=["15.1", "16.2", "", "17.3"], stored_e_mag=["", "", "", "0.1"]))
    return S.firing_counts(rows, frame)


@pytest.fixture(scope="module")
def res(frame, firing):
    return S.score(frame, firing)


# ---- the definitions ---------------------------------------------------------------------------------------------------------------------------------------------------------------
def test_the_firing_counts_are_the_non_empty_cells_of_the_rows_and_the_input_changed_train_objects(frame, firing):
    assert firing["cells_by_column"] == {"W1mag": 1, "W2mag": 2, "e_W1mag": 0, "e_W2mag": 1}  # an empty stored cell is not a changed cell; an error that is not empty is one
    assert firing["cells_changed"] == 4 and firing["n_rows_in_file"] == 4 and firing["n_rows_in_file_by_band"] == {"W1": 1, "W2": 3}
    ic = frame["u_w1"] | frame["u_w2"]
    assert firing["input_changed_train"] == int(ic.sum())
    for scope in S.SCOPES:
        for cls in S.SCOPE_CLASSES[scope]:
            assert firing["by_scope_and_class"][scope][cls] == sum(1 for r in frame.itertuples() if in_scope(r, scope) and r.truth_class == cls and (r.u_w1 or r.u_w2))


def test_the_firing_line_is_the_first_line_of_the_report_and_has_the_two_numbers_of_the_lock(firing):
    line = S.firing_line(firing)
    assert line.startswith("U 팔의 발동 수: 바뀐 칸 4 (W1 1, W2 3), 입력이 바뀐 train 천체 ") and "잠금 §4.3-10" in line and "\n" not in line


def test_the_firing_numbers_of_the_lock_are_the_ones_of_the_pre_value_record():
    u = pd.read_csv(C13 / "counts_before_values" / "u_counts.csv")
    allc = u[u["scope"] == "all"]
    assert int(allc["n_u_either"].sum()) == S.FIRING["input_changed_train"] == 167
    assert {r.truth_class: int(r.n_u_either) for r in allc.itertuples()} == S.FIRING["by_class"]
    assert int(u[(u["scope"] == "g_none_highb")]["n_u_either"].sum()) == S.FIRING["main_cell"] == 43 and int(u[u["scope"] == "P"]["n_u_either"].sum()) == S.FIRING["P"] == 11
    cells = json.loads((C13 / "counts_before_values" / "c13_counts.json").read_text())["h4_table"]["cells_changed_per_column"]
    assert cells == S.FIRING["cells_by_column"] and sum(cells.values()) == S.FIRING["cells_changed"] == 293
    rows = pd.read_csv(ROWS_FILE, dtype=str, keep_default_na=False)
    live = S.firing_counts(rows, pd.DataFrame(dict(benchmark_id=rows["benchmark_id"], u_w1=False, u_w2=False, truth_class="QSO", highb=True, g_none=True, ls_type_nearest="PSF")))
    assert live["cells_by_column"] == S.FIRING["cells_by_column"] and live["cells_changed"] == 293  # the rows file of the lock gives the 293 cells


def test_input_changed_is_a_band_in_w1_or_w2_and_the_group_names_the_bands():
    f = pd.DataFrame(dict(u_w1=[True, False, True, False], u_w2=[False, True, True, False]))
    assert S.input_changed(f).tolist() == [True, True, True, False]
    assert S.u_group(f).tolist() == ["w1_only", "w2_only", "both", ""]


def test_the_colour_bins_are_the_threshold_of_wise_agn_001_with_exactly_0_8_in_the_upper_bin_and_missing_apart():
    c = pd.Series([0.8, 0.7999, 0.8001, np.nan, -1.0, 3.0])
    assert S.colour_bin(c).tolist() == ["colour_ge_0.8", "colour_lt_0.8", "colour_ge_0.8", "colour_none", "colour_lt_0.8", "colour_ge_0.8"]
    assert S.colour_bin(pd.Series(["0.9", "x"])).tolist() == ["colour_ge_0.8", "colour_none"]  # text is read as a number, junk is "no colour"


def test_only_the_exact_label_qso_counts_as_a_quasar():
    assert S.is_qso(["QSO", "UNKNOWN", "STAR", None, np.nan, "qso", "QSO "]).tolist() == [True, False, False, False, False, False, False]


def test_pair_counts_are_both_only_u_only_d_neither_in_that_order():
    a, b, c, d = S.pair_counts([1, 1, 0, 0, 1], [1, 0, 1, 0, 1])
    assert (a, b, c, d) == (2, 1, 1, 1)  # b = only U (new), c = only D (gone)
    with pytest.raises(ValueError):
        S.pair_counts([1, 0], [1])


def test_a_cell_below_30_shows_counts_only_and_one_of_30_shows_rates_and_the_test():
    small = S.paired_row(10, 3, 1, 15, stats=True, k="v")  # n = 29
    assert small["small"] and np.isnan(small["rate_D"]) and np.isnan(small["p_mcnemar"]) and small["k"] == "v" and small["k_D"] == 11 and small["k_U"] == 13
    big = S.paired_row(10, 3, 1, 16, stats=True)  # n = 30
    assert not big["small"] and big["rate_D"] == 11 / 30 and big["rate_U"] == 13 / 30 and big["p_mcnemar"] == pytest.approx(exact_p(3, 1))
    assert big["diff_pp"] == pytest.approx(100 * 2 / 30) and big["ci_lo_pp"] < big["diff_pp"] < big["ci_hi_pp"]
    assert np.isnan(S.paired_row(10, 3, 1, 16, stats=False)["rate_D"])  # among the input-changed objects only counts are written


def test_scope_and_class_pairs_follow_the_lock_and_p_is_a_population_of_quasars(frame):
    pairs = [(s, c) for s, c, _ in S.scope_class_masks(frame)]
    assert pairs == [("all", "QSO"), ("all", "STAR"), ("all", "GALAXY"), ("highb", "QSO"), ("highb", "STAR"), ("highb", "GALAXY"), ("g_none_highb", "QSO"), ("g_none_highb", "STAR"), ("g_none_highb", "GALAXY"), ("P", "QSO")]
    for scope, cls, m in S.scope_class_masks(frame):
        assert m.tolist() == [in_scope(r, scope) and r.truth_class == cls for r in frame.itertuples()]


# ---- the tables against plain loops ------------------------------------------------------------------------------------------------------------------------------------------------
def test_the_crosstab_has_every_cell_and_counts_the_input_changed_objects_by_d_row_and_u_column(frame, res):
    t = res["crosstab"]
    assert len(t) == 2 * 10 * 16 and set(t["label"]) == set(S.LABELS)
    for label in S.LABELS:
        for scope, cls, m in S.scope_class_masks(frame):
            sub = t[(t["label"] == label) & (t["scope"] == scope) & (t["truth_class"] == cls)]
            assert len(sub) == 16 and sub["n"].sum() == int((m & (frame["u_w1"] | frame["u_w2"]).to_numpy()).sum())
            for ds in STATES:
                for us in STATES:
                    want = sum(1 for r, ok in zip(frame.itertuples(), m) if ok and (r.u_w1 or r.u_w2) and getattr(r, f"D__{label}") == ds and getattr(r, f"U__{label}") == us)
                    assert int(sub[(sub["d_label"] == ds) & (sub["u_label"] == us)]["n"].iloc[0]) == want, (label, scope, cls, ds, us)


def test_the_crosstab_refuses_a_label_outside_the_four_states_instead_of_losing_the_object(frame):
    f = frame.copy()
    k = f.index[f["u_w1"] | f["u_w2"]][0]
    f.loc[k, "U__fusion_class"] = "AGN"
    with pytest.raises(ValueError, match="four states"):
        S.crosstab(f)
    f.loc[k, "U__fusion_class"] = np.nan
    with pytest.raises(ValueError, match="four states"):
        S.crosstab(f)


def test_the_changed_object_list_holds_the_input_changed_objects_whose_label_changed_with_the_lock_columns(frame, res):
    for label in S.LABELS:
        got = res["changed"][label]
        want = [r for r in frame.itertuples() if (r.u_w1 or r.u_w2) and is_changed(getattr(r, f"D__{label}"), getattr(r, f"U__{label}"))]
        assert list(got.columns) == ["benchmark_id", "truth_class", "d_label", "u_label", "u_band", "d_colour_bin", "highb", "g_none_highb", "P"]
        assert got["benchmark_id"].tolist() == sorted(r.benchmark_id for r in want) and got["benchmark_id"].is_monotonic_increasing
        by_id = {r.benchmark_id: r for r in want}
        for g in got.itertuples():
            r = by_id[g.benchmark_id]
            assert g.truth_class == r.truth_class and g.d_label == (None if pd.isna(getattr(r, f"D__{label}")) else getattr(r, f"D__{label}")) and g.u_label == getattr(r, f"U__{label}")
            assert g.u_band == ("both" if r.u_w1 and r.u_w2 else "w1_only" if r.u_w1 else "w2_only")
            assert g.d_colour_bin == ("colour_none" if np.isnan(r.d_colour) else "colour_ge_0.8" if r.d_colour >= 0.8 else "colour_lt_0.8")
            assert g.highb == in_scope(r, "highb") and g.g_none_highb == in_scope(r, "g_none_highb") and g.P == in_scope(r, "P")
    assert len(res["changed"]["fusion_class"]) > 0 and len(res["changed"]["gbm_class"]) > 0  # the synthetic table does exercise the list


def test_the_changed_object_list_leaves_out_a_label_change_of_an_object_whose_input_did_not_change(frame):
    f = frame.copy()
    k = first_unchanged(f)[0]
    f.loc[k, "U__fusion_class"] = "UNKNOWN" if f.loc[k, "D__fusion_class"] != "UNKNOWN" else "STAR"
    got = S.changed_objects(f, "fusion_class")
    assert f.loc[k, "benchmark_id"] not in set(got["benchmark_id"])  # such a change is an H1 defect, not an entry of the list of input-changed objects
    assert len(got) == len(S.changed_objects(frame, "fusion_class"))


def test_the_qso_decision_table_is_the_plain_loop_count_for_both_populations(frame, res):
    t = res["qso"]
    assert len(t) == 2 * 10 * 2
    for label in S.LABELS:
        for scope, cls, m in S.scope_class_masks(frame):
            for population in S.POPULATIONS:
                r = t[(t["label"] == label) & (t["scope"] == scope) & (t["truth_class"] == cls) & (t["population"] == population)].iloc[0]
                a = b = c = d = 0
                for row, ok in zip(frame.itertuples(), m):
                    if not ok or (population == "input_changed" and not (row.u_w1 or row.u_w2)):
                        continue
                    dq, uq = getattr(row, f"D__{label}") == "QSO", getattr(row, f"U__{label}") == "QSO"
                    a, b, c, d = a + (dq and uq), b + (uq and not dq), c + (dq and not uq), d + (not dq and not uq)
                assert (r.a, r.b, r.c, r.d) == (a, b, c, d), (label, scope, cls, population)
                assert r.k_D == a + c and r.k_U == a + b and r.n == a + b + c + d
                if population == "input_changed":
                    assert np.isnan(r.rate_D) and np.isnan(r.p_mcnemar)  # counts only
                elif r.n >= 30:
                    assert r.p_mcnemar == pytest.approx(exact_p(b, c)) and r.diff_pp == pytest.approx(100 * (b - c) / r.n)


def test_the_direction_of_b_and_c_is_u_only_and_d_only_on_a_tiny_hand_made_table():
    f = pd.DataFrame(dict(benchmark_id=["A", "B", "C", "D"], truth_class="QSO", highb=True, g_none=True, ls_type_nearest="PSF", u_w1=False, u_w2=True, d_colour=0.5))
    for arm, labels in (("D", ["QSO", "QSO", "STAR", "STAR"]), ("U", ["QSO", "STAR", "QSO", "UNKNOWN"])):
        for col in H1_COLS:
            f[f"{arm}__{col}"] = labels if col in ("fusion_class", "gbm_class", "fusion_argmax_class") else "CLASSIFIED"
    t = S.qso_decision_table(f)
    r = t[(t["label"] == "fusion_class") & (t["scope"] == "P") & (t["population"] == "input_changed")].iloc[0]
    assert (r.a, r.b, r.c, r.d) == (1, 1, 1, 1)  # A both, C only U (b), B only D (c), D neither (UNKNOWN is no quasar)
    acc = S.accuracy_table(f)
    r = acc[(acc["label"] == "fusion_class") & (acc["scope"] == "P") & (acc["truth_class"] == "QSO") & (acc["population"] == "input_changed")].iloc[0]
    assert (r.n, r.n_correct_D, r.n_correct_U, r.b_only_U_correct, r.c_only_D_correct) == (4, 2, 2, 1, 1) and r.p_mcnemar == 1.0


def test_the_accuracy_table_counts_unknown_as_wrong_and_uses_the_exact_mcnemar_on_the_discordant_pairs(frame, res):
    t = res["accuracy"]
    for label in S.LABELS:
        for scope in S.SCOPES:
            for cls in ("all", *S.SCOPE_CLASSES[scope]):
                for population in S.POPULATIONS:
                    r = t[(t["label"] == label) & (t["scope"] == scope) & (t["truth_class"] == cls) & (t["population"] == population)].iloc[0]
                    rows = [x for x in frame.itertuples() if in_scope(x, scope) and (cls == "all" or x.truth_class == cls) and (population == "scope_all" or x.u_w1 or x.u_w2)]
                    dok = [getattr(x, f"D__{label}") == x.truth_class for x in rows]
                    uok = [getattr(x, f"U__{label}") == x.truth_class for x in rows]
                    b, c = sum(u and not d for d, u in zip(dok, uok)), sum(d and not u for d, u in zip(dok, uok))
                    assert (r.n, r.n_correct_D, r.n_correct_U, r.b_only_U_correct, r.c_only_D_correct) == (len(rows), sum(dok), sum(uok), b, c)
                    assert r.p_mcnemar == pytest.approx(exact_p(b, c))
                    if rows:
                        assert r.acc_D == pytest.approx(sum(dok) / len(rows)) and r.acc_U == pytest.approx(sum(uok) / len(rows))


def test_the_colour_table_splits_the_input_changed_objects_and_its_cells_add_up(frame, res):
    t = res["colour"]
    assert len(t) == 10 * 3 * 3 and set(t["u_group"]) == set(S.U_GROUPS) and set(t["colour_bin"]) == set(S.COLOUR_BINS)  # every cell is a row, an empty one too
    for scope, cls, m in S.scope_class_masks(frame):
        sub = t[(t["scope"] == scope) & (t["truth_class"] == cls)]
        assert int(sub["n_input_changed"].sum()) == sum(1 for r, ok in zip(frame.itertuples(), m) if ok and (r.u_w1 or r.u_w2))
        for label in S.LABELS:
            n_changed = sum(1 for r, ok in zip(frame.itertuples(), m) if ok and (r.u_w1 or r.u_w2) and is_changed(getattr(r, f"D__{label}"), getattr(r, f"U__{label}")))
            assert int(sub[f"n_label_changed_{label}"].sum()) == n_changed
    assert (t["n_label_changed_fusion_class"] <= t["n_input_changed"]).all() and (t["n_label_changed_gbm_class"] <= t["n_input_changed"]).all()
    cell = t[(t["scope"] == "all") & (t["truth_class"] == "QSO") & (t["u_group"] == "both") & (t["colour_bin"] == "colour_ge_0.8")].iloc[0]
    want = sum(1 for r in frame.itertuples() if r.truth_class == "QSO" and r.u_w1 and r.u_w2 and r.d_colour >= 0.8)
    assert int(cell["n_input_changed"]) == want


def test_the_upper_bound_is_the_share_of_input_changed_objects_in_p(frame, res):
    b = res["bound"]
    p = [r for r in frame.itertuples() if in_scope(r, "P")]
    n_in = sum(1 for r in p if r.u_w1 or r.u_w2)
    assert b["all_ok"] is True and b["P"]["n"] == len(p) and b["P"]["n_input_changed"] == n_in and b["P"]["max_completeness_difference_pp"] == pytest.approx(100 * n_in / len(p))
    assert all(c["n_label_changed"] <= c["n_input_changed"] for c in b["cells"]) and len(b["cells"]) == 20


def test_the_bound_is_written_as_false_when_more_labels_changed_than_inputs_did(frame):
    """Lock 4.3 item 9: n_label_changed <= n_input_changed in every cell.  An unchanged-input object that changed (an H1 defect, which ``score`` refuses first) is what could break it; here the function is called on its own."""
    f = frame[~(frame["u_w1"] | frame["u_w2"])].head(60).copy()  # no input-changed object at all
    assert S.bound_check(f)["all_ok"] is True
    k = f.index[0]
    f.loc[k, "U__fusion_class"] = "UNKNOWN" if f.loc[k, "D__fusion_class"] != "UNKNOWN" else "STAR"
    b = S.bound_check(f)
    assert b["all_ok"] is False and any(c["n_label_changed"] > c["n_input_changed"] for c in b["cells"])


def test_an_empty_p_gives_no_number_instead_of_nan(frame):
    f = frame[frame["truth_class"] != "QSO"].copy()
    b = S.bound_check(f)
    assert b["P"] == dict(n=0, n_input_changed=0, max_completeness_difference_pp=None)
    json.dumps(b, allow_nan=False)


def test_the_tables_do_not_depend_on_the_row_order_of_the_input(frame, res, firing):
    shuffled = frame.sample(frac=1, random_state=3).reset_index(drop=True)
    other = S.score(shuffled, firing)
    for key in ("crosstab", "qso", "accuracy", "colour"):
        pd.testing.assert_frame_equal(res[key], other[key])
    for label in S.LABELS:
        pd.testing.assert_frame_equal(res["changed"][label], other["changed"][label])
    assert res["bound"] == other["bound"]


# ---- H1 --------------------------------------------------------------------------------------------------------------------------------------------------------------------------
def first_unchanged(frame):
    return frame.index[~(frame["u_w1"] | frame["u_w2"])]


@pytest.mark.parametrize("col", H1_COLS)
def test_a_change_in_any_of_the_five_columns_of_an_unchanged_input_object_is_refused_with_per_column_counts_and_the_object(frame, col):
    f = frame.copy()
    k = first_unchanged(f)[3]
    f.loc[k, f"U__{col}"] = "ZZ"
    with pytest.raises(S.ScoreRefused, match="H1 failed") as e:
        S.score(f, {})
    h1 = e.value.facts["h1"]
    assert [r["column"] for r in h1["by_column"]] == list(H1_COLS)  # all five columns, zeros included
    assert {r["column"]: r["n_changed"] for r in h1["by_column"]} == {c: int(c == col) for c in H1_COLS}
    assert h1["objects"] == [dict(column=col, benchmark_id=f.loc[k, "benchmark_id"], d_value=None if pd.isna(f.loc[k, f"D__{col}"]) else str(f.loc[k, f"D__{col}"]), u_value="ZZ")]
    assert set(e.value.facts) == {"h1"}


def test_a_defect_is_refused_before_any_table_is_computed(frame, monkeypatch):
    f = frame.copy()
    f.loc[first_unchanged(f)[0], "U__gbm_status"] = "X"
    for name in ("crosstab", "changed_objects", "qso_decision_table", "accuracy_table", "colour_table", "bound_check"):
        monkeypatch.setattr(S, name, lambda *a, **k: pytest.fail("a table was computed although H1 failed"))
    with pytest.raises(S.ScoreRefused):
        S.score(f, {})


def test_the_refusal_says_nothing_about_the_input_changed_objects(frame):
    f = frame.copy()
    f.loc[first_unchanged(f)[0], "U__fusion_class"] = "UNKNOWN" if f.loc[first_unchanged(f)[0], "D__fusion_class"] != "UNKNOWN" else "STAR"
    ic_ids = set(f.loc[f["u_w1"] | f["u_w2"], "benchmark_id"])
    with pytest.raises(S.ScoreRefused) as e:
        S.score(f, {})
    text = json.dumps({"refused": str(e.value), **e.value.facts}, ensure_ascii=False)
    assert not [i for i in ic_ids if i in text]  # no id of an input-changed object
    assert "crosstab" not in text and "p_mcnemar" not in text and "completeness" not in text
    assert set(e.value.facts["h1"]) == {"by_column", "objects"} and all(set(r) == {"column", "n_changed"} for r in e.value.facts["h1"]["by_column"])  # no group size next to the counts


def test_changes_inside_the_input_changed_objects_are_not_a_defect_and_the_record_counts_the_others(frame, firing):
    rec = S.check_h1(frame)  # the synthetic table has label changes among the input-changed objects only
    ic = frame["u_w1"] | frame["u_w2"]
    assert rec == dict(passed=True, n_objects_compared=int((~ic).sum()), columns=list(H1_COLS), n_changed={c: 0 for c in H1_COLS})
    assert any(is_changed(a, b) for a, b in zip(frame["D__fusion_class"], frame["U__fusion_class"]))


def test_a_missing_label_on_both_sides_is_not_a_change_and_on_one_side_it_is(frame):
    f = frame.copy()
    k = first_unchanged(f)[0]
    f.loc[k, ["D__gbm_class", "U__gbm_class"]] = np.nan
    S.check_h1(f)
    f.loc[k, "U__gbm_class"] = "STAR"
    with pytest.raises(S.ScoreRefused) as e:
        S.check_h1(f)
    assert e.value.facts["h1"]["objects"] == [dict(column="gbm_class", benchmark_id=f.loc[k, "benchmark_id"], d_value=None, u_value="STAR")]


def test_the_defect_objects_are_sorted_by_id_per_column_and_a_missing_value_is_null(frame):
    f = frame.copy().iloc[::-1].reset_index(drop=True)  # the table is in reverse id order
    ks = list(first_unchanged(f)[:4])
    for k, new_id in zip(ks, ("SKY9A", "SKY8B", "SKY7C", "SKY6D")):  # plain order and the order of the reversed strings differ for these four
        f.loc[k, "benchmark_id"] = new_id
    for k in ks:
        f.loc[k, "U__gbm_class"] = "ZZ"
    f.loc[ks[0], "U__fusion_status"] = np.nan
    f.loc[ks[0], "D__fusion_status"] = "CLASSIFIED"
    with pytest.raises(S.ScoreRefused) as e:
        S.check_h1(f)
    objs = e.value.facts["h1"]["objects"]
    for col in ("fusion_status", "gbm_class"):
        ids = [o["benchmark_id"] for o in objs if o["column"] == col]
        assert ids == sorted(ids) and ids
    assert [o["benchmark_id"] for o in objs if o["column"] == "gbm_class"] == ["SKY6D", "SKY7C", "SKY8B", "SKY9A"]
    assert [o for o in objs if o["column"] == "fusion_status"][0]["u_value"] is None
    json.dumps(e.value.facts, allow_nan=False)  # strict JSON: no NaN


# ---- the run summary and the counts made before any label ------------------------------------------------------------------------------------------------------------------------
def good_summary():
    return dict(status="complete", prereg_commit=S.R.LOCK_COMMIT, h2=dict(passed=True, sha256_equal=True, rows_equal=5848, rows_total=5848), arms=dict(D=dict(label_sha256="d" * 64), U=dict(label_sha256="u" * 64)),
                tables=dict(source_sha256={n: v[0] for n, v in S.R.TABLE_HASHES.items()}, variant_sha256={n: v[1] for n, v in S.R.TABLE_HASHES.items()}, upper_limit_rows_sha256=S.R.UPPER_LIMIT_ROWS_SHA256))


def test_the_summary_check_accepts_a_complete_run_and_names_each_refusal():
    S.check_summary(good_summary())

    def bad(**kw):
        s = good_summary()
        s.update(kw)
        return s

    cases = [(bad(status="stopped_h2"), "not complete"), (bad(status="failed"), "not complete"), (bad(prereg_commit="1" * 40), "lock commit"), (bad(h2=dict(passed=False)), "H2 did not pass"),
             (bad(arms=dict(D=dict())), "no arm U"), (bad(arms=dict(U=dict())), "no arm D"), (bad(tables=None), "SHA-256"),
             (bad(tables={**good_summary()["tables"], "upper_limit_rows_sha256": "0" * 64}), "upper_limit_rows.csv"),
             (bad(tables={**good_summary()["tables"], "variant_sha256": {**good_summary()["tables"]["variant_sha256"], "galex_trd.csv.gz": "0" * 64}}), "SHA-256"),
             (bad(tables={**good_summary()["tables"], "source_sha256": {**good_summary()["tables"]["source_sha256"], "allwise_trd.csv.gz": "0" * 64}}), "SHA-256")]  # the stored tables of arm D count too
    for s, match in cases:
        with pytest.raises(S.ScoreRefused, match=match):
            S.check_summary(s)


def counts_dir_from(frame, tmp_path):
    """The two files the lock fixed before any label, made from the synthetic table itself (so that the comparison has something to agree with)."""
    u1, u2 = frame["u_w1"].astype(bool), frame["u_w2"].astype(bool)
    vec = {"n_u_w1": u1, "n_u_w2": u2, "n_u_either": u1 | u2, "n_u_both": u1 & u2}
    long = S.CC.count_rows(frame, vec)
    wide = long.pivot_table(index=["scope", "truth_class"], columns="quantity", values="n", aggfunc="sum").reset_index()
    wide.columns.name = None
    d = tmp_path / "counts"
    d.mkdir(exist_ok=True)
    wide[["scope", "truth_class", "n_objects", *vec]].to_csv(d / "u_counts.csv", index=False)
    S.CC.colour_split(frame, u1, u2, frame["d_colour"]).to_csv(d / "u_colour_split.csv", index=False)
    return d


def test_counts_that_agree_with_the_record_made_before_any_label_pass_and_each_difference_is_a_refusal(frame, tmp_path, monkeypatch):
    f = frame
    ic = f["u_w1"] | f["u_w2"]
    rows = pd.DataFrame(dict(benchmark_id=["x"] * 5, band=["W1"] + ["W2"] * 4, stored_mag=["1"] * 5, stored_e_mag=[""] * 5))
    firing = S.firing_counts(rows, f)
    monkeypatch.setattr(S, "FIRING", dict(S.FIRING, cells_changed=5, cells_by_column=dict(W1mag=1, W2mag=4, e_W1mag=0, e_W2mag=0), input_changed_train=int(ic.sum())))
    d = counts_dir_from(f, tmp_path)
    ok = S.check_counted_inputs(f, firing, d)
    assert ok["equal"] and ok["u_counts_cells_compared"] == 10 * 5 and ok["colour_split_cells_compared"] == 10 * 3 * 3
    u = pd.read_csv(d / "u_counts.csv")
    u.loc[2, "n_u_w2"] += 1  # a count that differs from the one made before any label
    u.to_csv(d / "u_counts.csv", index=False)
    with pytest.raises(S.ScoreRefused, match="u_counts.csv") as e:
        S.check_counted_inputs(f, firing, d)
    assert e.value.facts["counts"]["u_counts_differing_cells"] and "h1" not in e.value.facts
    d2 = counts_dir_from(f, tmp_path)
    cs = pd.read_csv(d2 / "u_colour_split.csv")
    cs.loc[cs.index[cs["n"] > 0][0], "n"] += 1  # a colour cell that differs from the one made before any label
    cs.to_csv(d2 / "u_colour_split.csv", index=False)
    with pytest.raises(S.ScoreRefused, match="u_colour_split.csv"):
        S.check_counted_inputs(f, firing, d2)
    d3 = counts_dir_from(f, tmp_path)
    bad = dict(firing, cells_by_column=dict(firing["cells_by_column"], W2mag=3), cells_changed=4)
    with pytest.raises(S.ScoreRefused, match="changed cells"):
        S.check_counted_inputs(f, bad, d3)
    monkeypatch.setattr(S, "FIRING", dict(S.FIRING, input_changed_train=int(ic.sum()) + 1))
    with pytest.raises(S.ScoreRefused, match="input-changed train objects"):
        S.check_counted_inputs(f, firing, d3)


def test_a_cell_missing_on_either_side_is_a_difference_and_the_refusal_carries_counts_only(frame, tmp_path, monkeypatch):
    f = frame
    ic = f["u_w1"] | f["u_w2"]
    rows = pd.DataFrame(dict(benchmark_id=["x"] * 5, band=["W1"] + ["W2"] * 4, stored_mag=["1"] * 5, stored_e_mag=[""] * 5))
    firing = S.firing_counts(rows, f)
    monkeypatch.setattr(S, "FIRING", dict(S.FIRING, cells_changed=5, cells_by_column=dict(W1mag=1, W2mag=4, e_W1mag=0, e_W2mag=0), input_changed_train=int(ic.sum())))
    for name in ("u_counts.csv", "u_colour_split.csv"):
        for how in ("record_lacks_a_cell", "record_has_a_cell_too_many"):
            base = tmp_path / how / name
            base.mkdir(parents=True)
            d = counts_dir_from(f, base)
            t = pd.read_csv(d / name)
            if how == "record_lacks_a_cell":
                t = t.drop(index=3)
            else:
                extra = t.iloc[[0]].copy()
                extra["scope"] = "nowhere"
                t = pd.concat([t, extra], ignore_index=True)
            t.to_csv(d / name, index=False)
            with pytest.raises(S.ScoreRefused, match=name) as e:
                S.check_counted_inputs(f, firing, d)
            facts = e.value.facts
            assert set(facts) == {"counts"} and set(facts["counts"]) == {"u_counts_differing_cells", "colour_split_differing_cells", "firing"}  # input counts only
            assert set(facts["counts"]["firing"]) == {"cells_changed", "cells_by_column", "input_changed_train"}
            json.dumps(facts, allow_nan=False)


# ---- the tool cannot make a judgement ------------------------------------------------------------------------------------------------------------------------------------------
def string_constants(path: Path):
    tree = ast.parse(path.read_text())
    doc_ids = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.ClassDef, ast.AsyncFunctionDef)) and node.body and isinstance(node.body[0], ast.Expr) and isinstance(getattr(node.body[0], "value", None), ast.Constant):
            doc_ids.add(id(node.body[0].value))
    return [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in doc_ids]


def test_no_string_of_the_module_outside_the_documentation_names_an_outcome():
    strings = string_constants(SCORE_FILE)
    assert len(strings) > 50  # the scan did read the module
    hits = [(w, s) for s in strings for w in BANNED if w in s.lower()]
    assert not hits, hits


def test_the_module_has_no_threshold_no_verdict_function_and_no_comparison_of_a_count_with_a_limit():
    tree = ast.parse(SCORE_FILE.read_text())
    funcs = {n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}
    assert not [f for f in funcs if any(w in f.lower() for w in ("verdict", "word", "decide", "adopt", "pass_", "threshold"))]
    consts = {t.id for n in tree.body if isinstance(n, ast.Assign) for t in n.targets if isinstance(t, ast.Name)}
    assert not [c for c in consts if any(w in c.lower() for w in ("alpha", "_pp", "limit", "threshold", "max_new", "min_ok"))]
    assert {"MIN_CELL"} <= consts  # the only count rule is the lock's "n < 30: counts only"


def test_the_report_text_has_only_numbers_and_the_firing_line_first(frame, res):
    text = S.render_report(res, dict(D="d" * 64, U="u" * 64), dict(h2=dict(sha256_equal=True, rows_equal=5848, rows_total=5848)))
    lines = text.splitlines()
    assert lines[0] == S.firing_line(res["firing"]) and lines[1] == ""
    assert not [w for w in BANNED if w in text.lower()]
    assert "H1: 입력이 같은" in text and "상한 확인" in text and "[fusion_class]" in text and "[gbm_class]" in text
    for label in S.LABELS:
        for scope in S.SCOPES:
            assert f"  {scope:13s} " in text


def test_the_report_lines_carry_the_numbers_of_the_tables_per_label_scope_and_class(frame, res):
    shas = dict(D="d" * 64, U="u" * 64)
    text = S.render_report(res, shas, dict(h2=dict(sha256_equal=False, rows_equal=5847, rows_total=5848)))
    assert "SHA-256 ≠ L (5847/5848행 같음)" in text and "SHA-256 = L" not in text
    assert f"label SHA-256: D {'d' * 64}, U {'u' * 64}" in text.splitlines()[-1]
    q, cells = res["qso"], pd.DataFrame(res["bound"]["cells"])
    for label in S.LABELS:
        block = text.split(f"[{label}]")[1].split("\n\n")[0]
        for scope in S.SCOPES:
            for cls in S.SCOPE_CLASSES[scope]:
                r = q[(q["label"] == label) & (q["scope"] == scope) & (q["truth_class"] == cls) & (q["population"] == "input_changed")].iloc[0]
                n_ch = int(cells[(cells["label"] == label) & (cells["scope"] == scope) & (cells["truth_class"] == cls)].iloc[0]["n_label_changed"])
                assert f"  {scope:13s} {cls:7s} 입력 {int(r['n']):4d}  라벨 {n_ch:3d}  c {int(r['c']):3d}  b {int(r['b']):3d}  a {int(r['a']):3d}  d {int(r['d']):3d}" in block
    ch = [int(cells[cells["label"] == label]["n_label_changed"].sum()) for label in S.LABELS]
    assert ch[0] != ch[1]  # the two label columns differ in the synthetic table, so a line read from the wrong column shows


# ---- reading the stored files end to end -------------------------------------------------------------------------------------------------------------------------------------------
def write_arm(arms: Path, name: str, df: pd.DataFrame) -> str:
    d = arms / f"arm_{name}"
    d.mkdir(parents=True, exist_ok=True)
    df.to_csv(d / "our_label.csv", index=False)
    sha = hashlib.sha256((d / "our_label.csv").read_bytes()).hexdigest()
    (d / "our_label.sha256").write_text(f"{sha}  our_label.csv\n")
    return sha


def make_arms(arms: Path, d: pd.DataFrame, u: pd.DataFrame, **summary_kw) -> dict:
    arms.mkdir(parents=True, exist_ok=True)
    sd, su = write_arm(arms, "D", d), write_arm(arms, "U", u)
    (arms / "variant").mkdir(exist_ok=True)
    shutil.copy(ROWS_FILE, arms / "variant" / "upper_limit_rows.csv")
    (arms / "variant" / "catalog_features").mkdir(exist_ok=True)
    (arms / "variant" / "catalog_features" / "allwise_trd.csv.gz").write_bytes(b"a variant table that must not be copied")
    (arms / "logs").mkdir(exist_ok=True)
    (arms / "logs" / "make_our_label_D.log").write_text("log\n")
    summary = good_summary()
    summary["arms"] = dict(D=dict(label_sha256=sd), U=dict(label_sha256=su))
    summary["h2"] = dict(passed=True, sha256_equal=True, rows_equal=len(d), rows_total=len(d))
    summary.update(summary_kw)
    (arms / "c13_arms_run.json").write_text(json.dumps(summary))
    return summary


@pytest.fixture(scope="module")
def real_inputs():
    if not SKY.is_dir() or not STORED_LABEL.exists():
        pytest.skip("stored benchmark files not present")
    lab = pd.read_csv(STORED_LABEL, dtype={"benchmark_id": str})
    rows = pd.read_csv(ROWS_FILE, dtype=str, keep_default_na=False)
    return lab, rows


@pytest.fixture(scope="module")
def colour_cache():
    """The real stage-3 colour of the stored tables, read once for all end-to-end tests (it takes some seconds)."""
    truth = pd.read_csv(SKY / "truth.csv", dtype={"benchmark_id": str})
    ids = set(pd.read_csv(SKY / "manifest.csv", dtype={"benchmark_id": str})["benchmark_id"])
    colour = S.stage3_colour(truth, ids, SKY / "catalog_features")
    return lambda truth_full, train_ids, root: colour


def arm_u(lab: pd.DataFrame, rows: pd.DataFrame, n_changed: int = 3):
    """A hand-made arm U: the stored label with ``n_changed`` input-changed train objects moved to another label (never the real U)."""
    ids = [i for i in rows["benchmark_id"].drop_duplicates() if i in set(lab["benchmark_id"])]
    u = lab.copy()
    moved = []
    for i in ids[:n_changed]:
        k = u["benchmark_id"] == i
        u.loc[k, "fusion_class"] = "UNKNOWN" if u.loc[k, "fusion_class"].iloc[0] != "UNKNOWN" else "STAR"
        moved.append(i)
    return u, moved


def run_real(tmp_path, lab, u, colour_cache, name="a", **kw):
    arms = tmp_path / f"arms_{name}"
    make_arms(arms, lab, u, **kw)
    out = tmp_path / f"out_{name}"
    res = S.run(SKY / "truth.csv", SKY / "manifest.csv", SKY / "catalog_features", arms, C13 / "counts_before_values", out, colour_reader=colour_cache)
    return res, out, arms


@pytest.fixture(scope="module")
def ok_run(tmp_path_factory, real_inputs, colour_cache):
    lab, rows = real_inputs
    u, moved = arm_u(lab, rows)
    tmp = tmp_path_factory.mktemp("c13_ok")
    res, out, arms = run_real(tmp, lab, u, colour_cache)
    return dict(res=res, out=out, arms=arms, moved=moved, lab=lab, u=u, tmp=tmp)


def test_the_real_tables_agree_with_the_counts_made_before_any_label_and_the_run_writes_the_lock_tables(ok_run):
    out = ok_run["out"]
    names = sorted(p.name for p in out.iterdir())
    assert names == sorted(["accuracy_description.csv", "arms", "bound_check.json", "changed_objects_fusion_class.csv", "changed_objects_gbm_class.csv", "colour_band_table.csv", "crosstab_input_changed.csv",
                            "firing_counts.json", "h1_check.json", "qso_decision_counts.csv", "report.txt", "run_info.json", "score_info.json"])
    assert json.loads((out / "score_info.json").read_text())["counted_inputs"]["equal"] is True
    firing = json.loads((out / "firing_counts.json").read_text())
    assert firing["cells_changed"] == 293 and firing["cells_by_column"] == S.FIRING["cells_by_column"] and firing["input_changed_train"] == 167
    assert firing["by_scope_and_class"]["all"] == S.FIRING["by_class"] and sum(firing["by_scope_and_class"]["g_none_highb"].values()) == 43 and firing["by_scope_and_class"]["P"] == {"QSO": 11}
    assert (out / "report.txt").read_text().splitlines()[0] == "U 팔의 발동 수: 바뀐 칸 293 (W1 1, W2 292), 입력이 바뀐 train 천체 167. 라벨 변화는 이 수와 함께 읽는다(잠금 §4.3-10)."
    h1 = json.loads((out / "h1_check.json").read_text())
    assert h1["passed"] is True and h1["n_objects_compared"] == 5848 - 167 == 5681 and set(h1["n_changed"].values()) == {0}
    extra = json.loads((out / "run_info.json").read_text())["extra"]  # what the run record carries for the evaluation session
    assert extra["firing_counts"] == {"cells_changed": 293, "cells_by_column": S.FIRING["cells_by_column"], "input_changed_train": 167} and extra["prereg_commit"] == S.R.LOCK_COMMIT
    assert set(extra["label_sha256"]) == {"D", "U"} and all(len(v) == 64 for v in extra["label_sha256"].values())


def test_the_hand_made_u_changes_exactly_the_objects_that_were_moved_and_the_lists_name_them(ok_run):
    out = ok_run["out"]
    lst = pd.read_csv(out / "changed_objects_fusion_class.csv", dtype={"benchmark_id": str})
    assert lst["benchmark_id"].tolist() == sorted(ok_run["moved"]) and len(pd.read_csv(out / "changed_objects_gbm_class.csv")) == 0
    lab, u = ok_run["lab"].set_index("benchmark_id"), ok_run["u"].set_index("benchmark_id")
    for r in lst.itertuples():
        assert r.d_label == lab.loc[r.benchmark_id, "fusion_class"] and r.u_label == u.loc[r.benchmark_id, "fusion_class"]
    t = pd.read_csv(out / "qso_decision_counts.csv")
    inp = t[(t["label"] == "fusion_class") & (t["scope"] == "all") & (t["population"] == "input_changed")]
    assert int(inp["n"].sum()) == 167 and int(inp["c"].sum()) == sum(1 for i in ok_run["moved"] if lab.loc[i, "fusion_class"] == "QSO")
    allp = t[(t["label"] == "gbm_class")]
    assert int(allp["b"].sum()) == 0 and int(allp["c"].sum()) == 0  # the other label column did not move


def test_the_outputs_contain_no_word_of_a_verdict_and_the_arms_copy_has_labels_but_no_variant_tables(ok_run):
    out = ok_run["out"]
    for p in sorted(out.rglob("*")):
        if p.is_file() and p.suffix in (".csv", ".json", ".txt") and "arms" not in p.relative_to(out).parts:
            text = p.read_text().lower()
            assert not [w for w in BANNED if w in text], (p.name, [w for w in BANNED if w in text])
    assert (out / "arms" / "arm_D" / "our_label.csv").exists() and (out / "arms" / "arm_U" / "our_label.sha256").exists() and (out / "arms" / "c13_arms_run.json").exists()
    assert (out / "arms" / "variant" / "upper_limit_rows.csv").exists() and (out / "arms" / "logs").is_dir()
    assert not (out / "arms" / "variant" / "catalog_features").exists()  # the variant tables are data, not a result


def test_the_run_is_deterministic_and_does_not_depend_on_the_row_order_of_the_label_files(ok_run, real_inputs, colour_cache):
    lab, rows = real_inputs
    tmp = ok_run["tmp"]
    res, out, _ = run_real(tmp, lab.sample(frac=1, random_state=1).reset_index(drop=True), ok_run["u"].sample(frac=1, random_state=2).reset_index(drop=True), colour_cache, name="shuffled")
    for name in ("crosstab_input_changed.csv", "changed_objects_fusion_class.csv", "changed_objects_gbm_class.csv", "qso_decision_counts.csv", "accuracy_description.csv", "colour_band_table.csv",
                 "firing_counts.json", "bound_check.json", "h1_check.json"):
        assert (out / name).read_bytes() == (ok_run["out"] / name).read_bytes(), name


def test_two_identical_arms_give_zero_changes_and_the_firing_line_still_leads(tmp_path, real_inputs, colour_cache):
    lab, rows = real_inputs
    res, out, _ = run_real(tmp_path, lab, lab.copy(), colour_cache)
    text = (out / "report.txt").read_text()
    assert text.splitlines()[0].startswith("U 팔의 발동 수: 바뀐 칸 293") and "입력이 바뀐 train 천체 167" in text.splitlines()[0]
    for label in S.LABELS:
        assert len(pd.read_csv(out / f"changed_objects_{label}.csv")) == 0
    assert not [w for w in BANNED if w in text.lower()]  # zero changes: no sentence about what it means
    t = pd.read_csv(out / "colour_band_table.csv")
    assert int(t["n_label_changed_fusion_class"].sum()) == 0 and int(t["n_input_changed"].sum()) > 0


def test_an_h1_defect_in_the_real_tables_writes_the_refusal_and_the_run_record_and_nothing_else(tmp_path, real_inputs, colour_cache):
    lab, rows = real_inputs
    u, moved = arm_u(lab, rows)
    unchanged = [i for i in lab["benchmark_id"] if i not in set(rows["benchmark_id"])]
    other = unchanged[10]
    u.loc[u["benchmark_id"] == other, "gbm_status"] = "X"
    arms = tmp_path / "arms"
    make_arms(arms, lab, u)
    out = tmp_path / "out"
    with pytest.raises(S.ScoreRefused, match="H1 failed"):
        S.run(SKY / "truth.csv", SKY / "manifest.csv", SKY / "catalog_features", arms, C13 / "counts_before_values", out, colour_reader=colour_cache)
    assert sorted(p.name for p in out.iterdir()) == ["run_info.json", "score_refused.json"]  # no table, no arms copy
    refused = json.loads((out / "score_refused.json").read_text())
    assert {r["column"]: r["n_changed"] for r in refused["h1"]["by_column"]} == {"fusion_class": 0, "fusion_status": 0, "fusion_argmax_class": 0, "gbm_class": 0, "gbm_status": 1}
    assert refused["h1"]["objects"] == [dict(column="gbm_status", benchmark_id=other, d_value="CLASSIFIED", u_value="X")]
    info = json.loads((out / "run_info.json").read_text())
    assert info["status"] == "failed" and info["extra"]["h1"] == refused["h1"]
    text = json.dumps(refused, ensure_ascii=False) + json.dumps(info["extra"], ensure_ascii=False)  # what the refusal writes (the record's hashes and times are not facts about the objects)
    for i in moved:  # the objects whose label I moved are input-changed objects: they are not in the refusal
        assert i not in text
    for word in ("167", "293", "5681", "5,681", "crosstab", "p_mcnemar", "firing"):
        assert word not in text, word


REFUSAL_WORDS = dict(status="not complete", h2="H2 did not pass", lock="lock commit", label_hash="not the one the runner hashed", rows_hash="arm folder", missing_column="no column",
                     odd_label_both="no label state", missing_label_both="no label state")


@pytest.mark.parametrize("what", ["status", "h2", "lock", "label_hash", "rows_hash", "missing_column", "odd_label_both", "missing_label_both"])
def test_the_run_refuses_when_the_arm_run_or_a_label_file_is_not_what_the_lock_describes(tmp_path, real_inputs, colour_cache, what):
    lab, rows = real_inputs
    u, _ = arm_u(lab, rows)
    kw = {}
    if what == "status":
        kw = dict(status="stopped_h2")
    elif what == "h2":
        kw = dict(h2=dict(passed=False))
    elif what == "lock":
        kw = dict(prereg_commit="1" * 40)
    elif what == "missing_column":
        u = u.drop(columns=["gbm_status"])
    elif what == "odd_label_both":  # the same odd value in D and U: H1 sees no change, the label check is what refuses (the object is not an input-changed one, so the tables would not even look at it)
        lab = lab.copy()
        lab.loc[0, "fusion_class"] = u.loc[0, "fusion_class"] = "AGN"
    elif what == "missing_label_both":
        lab = lab.copy()
        lab.loc[0, "gbm_class"] = u.loc[0, "gbm_class"] = np.nan
    arms = tmp_path / "arms"
    make_arms(arms, lab, u, **kw)
    if what == "label_hash":
        s = json.loads((arms / "c13_arms_run.json").read_text())
        s["arms"]["U"]["label_sha256"] = "0" * 64
        (arms / "c13_arms_run.json").write_text(json.dumps(s))
    if what == "rows_hash":
        (arms / "variant" / "upper_limit_rows.csv").write_text((arms / "variant" / "upper_limit_rows.csv").read_text() + "SKY999999,W2,UUUU,1,,0.1\n")
    out = tmp_path / "out"
    with pytest.raises(S.ScoreRefused, match=REFUSAL_WORDS[what]):
        S.run(SKY / "truth.csv", SKY / "manifest.csv", SKY / "catalog_features", arms, C13 / "counts_before_values", out, colour_reader=colour_cache)
    assert sorted(p.name for p in out.iterdir()) == ["run_info.json", "score_refused.json"]
    refused = json.loads((out / "score_refused.json").read_text())
    assert refused["refused"] and set(refused) <= {"refused", "counts", "h1"}


@pytest.mark.parametrize("word", ["membership", "quaia", "catglobe", "shu_c75"])
def test_a_path_that_names_the_m2_list_material_is_refused_before_anything_is_read(tmp_path, word):
    with pytest.raises(ValueError, match="M2 list material"):
        S.run(SKY / "truth.csv", SKY / "manifest.csv", SKY / "catalog_features", tmp_path / "arms", C13 / "counts_before_values", tmp_path / f"out_{word}")
    assert not (tmp_path / f"out_{word}").exists()


def test_a_rows_file_that_gives_other_counts_than_those_made_before_any_label_is_refused_with_the_counts(tmp_path, real_inputs, colour_cache, monkeypatch):
    lab, rows = real_inputs
    u, _ = arm_u(lab, rows)
    arms = tmp_path / "arms"
    make_arms(arms, lab, u)
    f = arms / "variant" / "upper_limit_rows.csv"
    text = f.read_text().splitlines()
    f.write_text("\n".join(text[:-1]) + "\n")  # one (object, band) pair removed
    sha = hashlib.sha256(f.read_bytes()).hexdigest()
    monkeypatch.setattr(S.R, "UPPER_LIMIT_ROWS_SHA256", sha)  # as if the lock had pinned this file: the counts still disagree
    s = json.loads((arms / "c13_arms_run.json").read_text())
    s["tables"]["upper_limit_rows_sha256"] = sha
    (arms / "c13_arms_run.json").write_text(json.dumps(s))
    out = tmp_path / "out"
    with pytest.raises(S.ScoreRefused, match="not those counted before"):
        S.run(SKY / "truth.csv", SKY / "manifest.csv", SKY / "catalog_features", arms, C13 / "counts_before_values", out, colour_reader=colour_cache)
    refused = json.loads((out / "score_refused.json").read_text())
    assert refused["counts"]["firing"]["cells_changed"] == 292 and refused["counts"]["firing"]["cells_by_column"]["W2mag"] + refused["counts"]["firing"]["cells_by_column"]["W1mag"] == 292
    assert sorted(p.name for p in out.iterdir()) == ["run_info.json", "score_refused.json"]


def test_the_main_function_prints_the_report_and_takes_the_arms_folder_from_the_command_line(tmp_path, monkeypatch, capsys):
    captured = {}

    def fake_run(truth, manifest, root, arms, counts, out, colour_reader=None):
        captured.update(truth=truth, manifest=manifest, root=root, arms=arms, counts=counts, out=out)
        return dict(report_text="REPORT\n")

    monkeypatch.setattr(S, "run", fake_run)
    assert S.main(["--truth", "t.csv", "--manifest", "m.csv", "--catalog-root", "root", "--arms-dir", "arms", "--out", str(tmp_path / "o")]) == 0
    assert capsys.readouterr().out == "REPORT\n" and captured["counts"] == C13 / "counts_before_values" and captured["arms"] == Path("arms")
    # the tool has no argument for anything but the stored files, the run folder, the pre-label counts and the output
    src = ast.parse(SCORE_FILE.read_text())
    flags = [n.args[0].value for n in ast.walk(src) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "add_argument" and isinstance(n.args[0], ast.Constant)]
    assert sorted(flags) == ["--arms-dir", "--catalog-root", "--counts-dir", "--manifest", "--out", "--truth"]
