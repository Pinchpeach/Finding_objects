"""``benchmark/lowlat_qso/our_side_wise_counts.py`` (OURSIDE_SPEC_2026-12-08.md, "추가 1"): the counts of the AllWISE rows and of the Legacy Surveys forced W1/W2 photometry, the S/N distribution of the objects
without an AllWISE row, the "counts only below 30" rule, the nearest-LS-row rule, and the guards (no label, no list material) -- all against answers worked out by hand."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

V2 = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(V2 / "benchmark" / "lowlat_qso"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import our_side_wise_counts as W  # noqa: E402
from test_our_side_experiments import _benchmark  # noqa: E402


def _row(t, **kw):
    q = t
    for k, v in kw.items():
        q = q[q[k] == v]
    assert len(q) == 1, kw
    return q.iloc[0]


# ---- the flags and the counts of one cell, by hand --------------------------------------------------------------------------------------------------------------------------------
def _cell_frame():
    """QSO, r 21-22, G none, high |b| (23 objects):  10 with an AllWISE row and both magnitudes, both bands with ivar and flux > 0;  4 with a row but no W1 magnitude (same LS values);
    6 without a row: W1 usable, W2 with ivar but flux <= 0;  3 without a row and without any ivar.   Plus 2 objects at low |b| that must stay out of both scopes."""
    rows = []

    def add(n, aw_row, aw_finite, f1, iv1, f2, iv2, highb=True):
        rows.extend([dict(truth_class="QSO", g_none=True, highb=highb, r_fine="21-22", aw_row=aw_row, aw_finite=aw_finite, flux_w1=f1, flux_ivar_w1=iv1, flux_w2=f2, flux_ivar_w2=iv2)] * n)

    add(10, True, True, 5.0, 4.0, 3.0, 1.0)
    add(4, True, False, 5.0, 4.0, 3.0, 1.0)
    add(6, False, False, 5.0, 4.0, -1.0, 1.0)
    add(3, False, False, np.nan, np.nan, 0.0, 0.0)
    add(2, False, False, 5.0, 4.0, 5.0, 4.0, highb=False)
    return W.add_wise_flags(pd.DataFrame(rows))


def test_the_flags_follow_ls_forced_wise_a_flux_and_an_ivar_that_are_finite_with_ivar_and_flux_above_zero():
    f = W.add_wise_flags(pd.DataFrame(dict(flux_w1=[5.0, -1.0, 0.0, np.nan, 5.0, 5.0, np.inf], flux_ivar_w1=[4.0, 4.0, 4.0, 4.0, 0.0, -1.0, 4.0], flux_w2=1.0, flux_ivar_w2=1.0)))
    assert list(f["has_ivar_w1"]) == [True, True, True, False, False, False, False]  # ivar > 0 and both finite; the sign of the flux does not matter here
    assert list(f["usable_w1"]) == [True, False, False, False, False, False, False]  # flux > 0 as well
    assert f["snr_w1"].iloc[0] == pytest.approx(10.0) and f["snr_w1"].iloc[1] == pytest.approx(-2.0) and np.isnan(f["snr_w1"].iloc[3]) and np.isnan(f["snr_w1"].iloc[4])


def test_the_counts_of_a_cell_are_the_hand_counted_ones_also_for_the_objects_without_an_allwise_row():
    t = W.counts_table(_cell_frame())
    c = _row(t, scope="g_none_highb", truth_class="QSO", r_bin="21-22")
    assert (c["n"], c["allwise_row"], c["allwise_w1w2_finite"]) == (23, 14, 10)
    assert (c["ivar_w1"], c["ivar_w2"], c["ivar_both"]) == (20, 20, 20) and (c["usable_w1"], c["usable_w2"], c["usable_both"]) == (20, 14, 14)
    assert (c["noaw_n"], c["noaw_ivar_w1"], c["noaw_ivar_w2"], c["noaw_ivar_both"]) == (9, 6, 6, 6)
    assert (c["noaw_usable_w1"], c["noaw_usable_w2"], c["noaw_usable_both"]) == (6, 0, 0)
    a = _row(t, scope="g_none_highb", truth_class="QSO", r_bin="all")
    assert (a["n"], a["noaw_n"]) == (23, 9)  # the cell as a whole holds the same objects as its only filled bin
    assert _row(t, scope="highb", truth_class="QSO", r_bin="21-22")["n"] == 23 and _row(t, scope="highb", truth_class="QSO", r_bin="<19")["n"] == 0  # an empty bin is a row of zeros
    assert (t[t["truth_class"] != "QSO"]["n"] == 0).all()
    assert list(t.columns) == ["scope", "truth_class", "r_bin", "n", "allwise_row", "allwise_w1w2_finite", "ivar_w1", "ivar_w2", "ivar_both", "usable_w1", "usable_w2", "usable_both",
                               "noaw_n", "noaw_ivar_w1", "noaw_ivar_w2", "noaw_ivar_both", "noaw_usable_w1", "noaw_usable_w2", "noaw_usable_both"]  # exactly the columns of the specification: no colour, no magnitude


def test_the_low_latitude_objects_are_in_neither_scope():
    f = _cell_frame()
    t = W.counts_table(f)
    assert _row(t, scope="highb", truth_class="QSO", r_bin="all")["n"] == 23 and len(f) == 25


def test_the_nearest_row_wins_and_a_row_without_a_separation_comes_last():
    d = pd.DataFrame({"benchmark_id": ["a", "a", "a", "b", "b"], "flux_w1": [1.0, 2.0, 3.0, 4.0, 5.0], "_sep_arcsec": [np.nan, 0.5, 0.9, np.nan, np.nan]})
    n = W.nearest_rows(d).set_index("benchmark_id")
    assert n.loc["a", "flux_w1"] == 2.0  # 0.5 before 0.9, and the missing one after both
    assert n.loc["b", "flux_w1"] == 4.0  # no separation at all: the first row in file order (stable sort)


# ---- the S/N distribution ----------------------------------------------------------------------------------------------------------------------------------------------------------------
def _snr_frame(n, with_row=0, with_row_no_w1=0):
    """``n`` objects without an AllWISE row with W1 flux 0.5 * k (k = -5, -4, ...), ivar 4, i.e. S/N = 2 * flux = k; ``with_row`` more that have a row (they must not count)."""
    k = np.arange(-5, -5 + n)
    rows = [dict(truth_class="QSO", g_none=True, highb=True, r_fine="21-22", aw_row=False, aw_finite=False, flux_w1=0.5 * kk, flux_ivar_w1=4.0, flux_w2=np.nan, flux_ivar_w2=np.nan) for kk in k]
    rows += [dict(truth_class="QSO", g_none=True, highb=True, r_fine="21-22", aw_row=True, aw_finite=True, flux_w1=100.0, flux_ivar_w1=4.0, flux_w2=np.nan, flux_ivar_w2=np.nan)] * with_row
    rows += [dict(truth_class="QSO", g_none=True, highb=True, r_fine="21-22", aw_row=True, aw_finite=False, flux_w1=100.0, flux_ivar_w1=4.0, flux_w2=np.nan, flux_ivar_w2=np.nan)] * with_row_no_w1  # a row without W1mag is still a row
    rows += [dict(truth_class="QSO", g_none=True, highb=True, r_fine="21-22", aw_row=False, aw_finite=False, flux_w1=7.0, flux_ivar_w1=0.0, flux_w2=np.nan, flux_ivar_w2=np.nan)] * 3  # no ivar: not in the distribution
    return W.add_wise_flags(pd.DataFrame(rows))


def test_the_snr_distribution_is_counted_by_hand_for_forty_objects_without_a_row():
    t = W.snr_table(_snr_frame(40, with_row=5, with_row_no_w1=4))
    s = _row(t, scope="g_none_highb", truth_class="QSO", r_bin="21-22", band="w1")
    assert s["n"] == 40 and s["status"] == "ok"  # the 5 with a row, the 4 with a row but no W1mag and the 3 without an ivar are not in it
    assert (s["p10"], s["p50"], s["p90"]) == pytest.approx((-1.1, 14.5, 30.1))  # np.percentile of -5 .. 34
    assert (s["share_gt2"], s["share_gt3"], s["share_gt5"], s["share_flux_le0"]) == pytest.approx((32 / 40, 31 / 40, 29 / 40, 6 / 40))  # S/N 3..34, 4..34, 6..34; flux <= 0 for k = -5..0
    w2 = _row(t, scope="g_none_highb", truth_class="QSO", r_bin="21-22", band="w2")
    assert w2["n"] == 0 and w2["status"].startswith("not judgeable") and np.isnan(w2["p50"])


def test_a_cell_of_thirty_is_judged_and_one_of_twenty_nine_gives_counts_only():
    ok = _row(W.snr_table(_snr_frame(30)), scope="highb", truth_class="QSO", r_bin="21-22", band="w1")
    assert ok["n"] == 30 and ok["status"] == "ok" and not np.isnan(ok["p50"])
    small = _row(W.snr_table(_snr_frame(29)), scope="highb", truth_class="QSO", r_bin="21-22", band="w1")
    assert small["n"] == 29 and small["status"].startswith("not judgeable") and all(np.isnan(small[c]) for c in ("p10", "p50", "p90", "share_gt2", "share_gt3", "share_gt5", "share_flux_le0"))


# ---- end to end on synthetic benchmark files ---------------------------------------------------------------------------------------------------------------------------------------
def _wise_files(sky: Path, n=70, drop_ls_wise=False):
    """AllWISE rows for every id but those with i % 5 == 0 (and no W1mag at i % 10 == 3); LS: flux_r 100 (r = 17.5) except NaN at i % 4 == 0, W1 flux 5 / ivar 4 for even i and ivar 0 for odd i, W2 flux -1 / ivar 1;
    object 2 has a second, farther LS row with other values (the nearest row must win); object 13 has no LS row; the AllWISE row of object 7 is 0.7" away."""
    ids = [f"SKY{i:06d}" for i in range(n)]
    aw = [i for i in range(n) if i % 5]
    pd.DataFrame({"benchmark_id": [ids[i] for i in aw], "W1mag": [np.nan if i % 10 == 3 else 15.0 for i in aw], "W2mag": 14.0, "_sep_arcsec": [0.7 if i == 7 else 0.2 for i in aw]}).to_csv(sky / "catalog_features" / "allwise_trd.csv.gz", index=False)
    ls = pd.DataFrame({"benchmark_id": ids, "flux_r": [100.0 if i % 4 else np.nan for i in range(n)], "nobs_r": 2, "type": "PSF", "_sep_arcsec": 0.1,
                       "flux_w1": 5.0, "flux_ivar_w1": [4.0 if i % 2 == 0 else 0.0 for i in range(n)], "flux_w2": -1.0, "flux_ivar_w2": 1.0})
    ls = ls[ls["benchmark_id"] != ids[13]]  # object 13 has no LS row at all
    extra = ls[ls["benchmark_id"] == ids[2]].assign(_sep_arcsec=0.9, flux_r=1.0, flux_w1=-9.0, flux_ivar_w1=9.0, flux_w2=9.0, flux_ivar_w2=9.0)
    ls = pd.concat([ls, extra], ignore_index=True)
    if drop_ls_wise:
        ls = ls.drop(columns=["flux_w1", "flux_w2", "flux_ivar_w1", "flux_ivar_w2"])
    ls.to_csv(sky / "catalog_features" / "desi_legacy_trd.csv.gz", index=False)


def _expected(n=70):
    """The same counts with plain loops over the objects."""
    exp = {}
    for i in range(n):
        cls = "QSO" if i % 3 else "STAR"
        gnone = i % 2 == 0 or i == 1
        low = i % 7 == 0 or i in (8, 10)
        has_ls = i != 13
        r = "none" if i % 4 == 0 or not has_ls else "<19"
        aw_row, aw_fin = i % 5 != 0, i % 5 != 0 and i % 10 != 3
        iv1, us1 = has_ls and i % 2 == 0, has_ls and i % 2 == 0
        iv2, us2 = has_ls, False
        for scope, inside in (("highb", not low), ("g_none_highb", gnone and not low)):
            if not inside:
                continue
            for rb in (r, "all"):
                d = exp.setdefault((scope, cls, rb), dict.fromkeys(["n", "allwise_row", "allwise_w1w2_finite", "ivar_w1", "ivar_w2", "ivar_both", "usable_w1", "usable_w2", "usable_both",
                                                                     "noaw_n", "noaw_ivar_w1", "noaw_ivar_w2", "noaw_ivar_both", "noaw_usable_w1", "noaw_usable_w2", "noaw_usable_both"], 0))
                d["n"] += 1
                d["allwise_row"] += aw_row
                d["allwise_w1w2_finite"] += aw_fin
                d["ivar_w1"] += iv1
                d["ivar_w2"] += iv2
                d["ivar_both"] += iv1 and iv2
                d["usable_w1"] += us1
                d["usable_w2"] += us2
                d["usable_both"] += us1 and us2
                if not aw_row:
                    d["noaw_n"] += 1
                    d["noaw_ivar_w1"] += iv1
                    d["noaw_ivar_w2"] += iv2
                    d["noaw_ivar_both"] += iv1 and iv2
                    d["noaw_usable_w1"] += us1
                    d["noaw_usable_w2"] += us2
                    d["noaw_usable_both"] += us1 and us2
    return exp


def _run(tmp_path, **kw):
    sky = _benchmark(tmp_path)
    _wise_files(sky, **kw)
    out = tmp_path / "out"
    assert W.main(["--truth", str(sky / "truth.csv"), "--manifest", str(sky / "manifest.csv"), "--catalog-root", str(sky / "catalog_features"), "--out", str(out)]) == 0
    return out


def test_every_cell_of_the_counts_equals_the_plain_loop_count_with_the_nearest_ls_row_and_the_edge_latitudes(tmp_path):
    out = _run(tmp_path)
    t = pd.read_csv(out / "wise_counts.csv")
    exp = _expected()
    assert len(t) == 2 * 3 * 8  # scopes x classes x (7 r bins + all): every cell is a row, an empty one too
    for (scope, cls, rb), d in exp.items():
        r = _row(t, scope=scope, truth_class=cls, r_bin=rb)
        assert {k: int(r[k]) for k in d} == d, (scope, cls, rb)
    empty = t[~t.set_index(["scope", "truth_class", "r_bin"]).index.isin(list(exp))]
    assert (empty[["n", "allwise_row", "ivar_w1", "noaw_n"]] == 0).all().all()
    # object 2's nearest LS row has W1 flux 5 / ivar 4 and W2 flux -1; the farther row (W1 -9, W2 +9) is not read: the W2 of the object stays unusable
    assert _row(t, scope="highb", truth_class="QSO", r_bin="all")["usable_w2"] == 0


def test_the_columns_table_says_whether_the_ls_columns_are_in_the_stored_table_and_a_table_without_them_gives_zeros(tmp_path):
    out = _run(tmp_path)
    c = pd.read_csv(out / "wise_columns.csv").set_index("column")
    assert set(c.index) == set(W.LS_COLUMNS) and c["present_in_stored_table"].all() and (c["n_train_with_ls_row"] == 69).all()
    assert c.loc["flux_ivar_w1", "n_finite"] == 69 and c.loc["flux_ivar_w1", "n_gt0"] == 35 and c.loc["flux_w2", "n_gt0"] == 0
    out2 = _run(tmp_path / "bare", drop_ls_wise=True) if (tmp_path / "bare").mkdir() is None else None
    c2 = pd.read_csv(out2 / "wise_columns.csv").set_index("column")
    assert not c2["present_in_stored_table"].any() and (c2["n_finite"] == 0).all()
    t2 = pd.read_csv(out2 / "wise_counts.csv")
    assert (t2[["ivar_w1", "ivar_w2", "usable_w1", "noaw_ivar_w1"]] == 0).all().all() and t2["n"].sum() > 0
    assert _row(t2, scope="highb", truth_class="QSO", r_bin="all")["allwise_row"] > 0  # the AllWISE side still counts


def test_the_info_file_gives_the_nearest_allwise_separation_and_run_info_is_written(tmp_path):
    out = _run(tmp_path)
    info = json.loads((out / "wise_info.json").read_text())
    assert info["n_train"] == 70 and info["n_with_stored_allwise_row"] == sum(1 for i in range(70) if i % 5) and info["allwise_nearest_row_sep_arcsec"]["max"] == pytest.approx(0.7) and info["allwise_nearest_row_sep_arcsec"]["p50"] == pytest.approx(0.2)
    assert (out / "run_info.json").exists() and (out / "wise_snr.csv").exists()


# ---- the guards --------------------------------------------------------------------------------------------------------------------------------------------------------------------------
def test_the_tool_takes_no_label_table_and_refuses_list_material(tmp_path):
    sky = _benchmark(tmp_path)
    _wise_files(sky)
    base = ["--truth", str(sky / "truth.csv"), "--manifest", str(sky / "manifest.csv"), "--catalog-root", str(sky / "catalog_features")]
    with pytest.raises(SystemExit):
        W.main([*base, "--label", str(tmp_path / "our_label.csv"), "--out", str(tmp_path / "o")])  # there is no such argument
    with pytest.raises(ValueError, match="M2 list material"):
        W.main([*base, "--out", str(tmp_path / "membership_o")])
    assert not (tmp_path / "o").exists()
