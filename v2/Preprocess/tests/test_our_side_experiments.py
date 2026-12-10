"""``benchmark/lowlat_qso/our_side_experiments.py`` (OURSIDE_SPEC_2026-12-08.md): the bins, "no r", the minimum cell size and the interval, the guards (no list material, the fixed label table,
nothing opened with ``--counts-only``), checked on small synthetic benchmark files whose answers are worked out by hand."""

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
import our_side_experiments as O  # noqa: E402


# ---- bins ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
def test_bins_are_closed_below_and_open_above_and_a_missing_value_is_none():
    r = pd.Series([18.99, 19.0, 19.5, 20.999, 21.0, 22.0, 22.999, 23.0, 30.0, np.nan])
    assert list(O.bin_of(r, O.R_FINE)) == ["<19", "19-20", "19-20", "20-21", "21-22", "22-23", "22-23", ">=23", ">=23", "none"]
    assert list(O.bin_of(r, O.R_COARSE)) == ["<21", "<21", "<21", "<21", "21-22", "22-23", "22-23", ">=23", ">=23", "none"]
    z = pd.Series([0.0, 0.999, 1.0, 2.199, 2.2, 3.499, 3.5, 5.0, np.nan])
    assert list(O.bin_of(z, O.Z_FINE)) == ["<1", "<1", "1-2.2", "1-2.2", "2.2-3.5", "2.2-3.5", ">=3.5", ">=3.5", "none"]
    assert list(O.bin_of(z, O.Z_COARSE)) == ["<1", "<1", "1-2.2", "1-2.2", ">=2.2", ">=2.2", ">=2.2", ">=2.2", "none"]


def test_the_coarse_bins_are_unions_of_the_fine_bins():
    """The message of the research session and the report name different bins; the fine ones contain both: every coarse bin is a union of fine bins."""
    r = pd.Series(np.linspace(15.0, 26.0, 441))
    fine, coarse = O.bin_of(r, O.R_FINE), O.bin_of(r, O.R_COARSE)
    union = {"<21": {"<19", "19-20", "20-21"}, "21-22": {"21-22"}, "22-23": {"22-23"}, ">=23": {">=23"}}
    for c, parts in union.items():
        assert set(fine[coarse == c]) == parts
    z = pd.Series(np.linspace(0.0, 5.0, 501))
    zf, zc = O.bin_of(z, O.Z_FINE), O.bin_of(z, O.Z_COARSE)
    assert set(zf[zc == ">=2.2"]) == {"2.2-3.5", ">=3.5"} and set(zf[zc == "<1"]) == {"<1"} and set(zf[zc == "1-2.2"]) == {"1-2.2"}


# ---- LS r and why there is none ------------------------------------------------------------------------------------------------------------------------------------------------------
def test_ls_r_is_the_observed_ab_magnitude_and_the_reason_when_there_is_none():
    ids = pd.Series(["a", "b", "c", "d", "e", "f"])
    ls = pd.DataFrame({"benchmark_id": ["a", "b", "c", "d", "e"], "flux_r": [10.0, 0.0, np.nan, -1.0, 100.0], "nobs_r": [3, 2, 0, 1, 0], "type": ["PSF", "REX", "DEV", "EXP", np.nan], "_sep_arcsec": [0.1, 0.1, 0.2, 0.1, 0.3]})
    out = O.ls_r(ls, ids).set_index("benchmark_id")
    assert out.loc["a", "r"] == pytest.approx(22.5 - 2.5 * np.log10(10.0)) and out.loc["a", "r_reason"] == "measured" and out.loc["a", "ls_type"] == "PSF"
    assert np.isnan(out.loc["b", "r"]) and out.loc["b", "r_reason"] == "flux_r_nonpositive"
    assert np.isnan(out.loc["c", "r"]) and out.loc["c", "r_reason"] == "nobs_r_0"  # flux missing and observed zero times
    assert out.loc["d", "r_reason"] == "flux_r_nonpositive"
    assert out.loc["e", "r_reason"] == "measured" and out.loc["e", "ls_type"] == ""  # a positive flux counts even when nobs says 0; a missing type is empty text, not "nan"
    assert out.loc["f", "r_reason"] == "no_ls_row" and np.isnan(out.loc["f", "r"])


def test_the_nearest_ls_row_is_taken_and_a_missing_separation_comes_last():
    ls = pd.DataFrame({"benchmark_id": ["a", "a", "a"], "flux_r": [1.0, 100.0, 10.0], "nobs_r": [1, 1, 1], "type": ["x", "y", "z"], "_sep_arcsec": [0.5, 0.2, np.nan]})
    out = O.ls_r(ls, pd.Series(["a"]))
    assert out.loc[0, "ls_type"] == "y" and out.loc[0, "r"] == pytest.approx(22.5 - 2.5 * 2)
    shuffled = O.ls_r(ls.iloc[[2, 0, 1]], pd.Series(["a"]))
    assert shuffled.loc[0, "ls_type"] == "y"  # the file order does not matter


# ---- the rates ---------------------------------------------------------------------------------------------------------------------------------------------------------------------
def _frame():
    """Qso: 40 in r 21-22 (30 labelled QSO, 6 STAR, 3 GALAXY, 1 UNKNOWN), 5 in r >=23 (2 QSO).  Star: 60 in r <19 (3 labelled QSO).  Galaxy: 10 (1 QSO).  G none: all of the r 21-22 quasars.
    Low |b| (highb False): 2 of the 6 G-none quasars labelled STAR, and 4 of the 60 stars."""
    rows = []
    for lab, n in (("QSO", 30), ("STAR", 4), ("GALAXY", 3), ("UNKNOWN", 1)):
        rows += [dict(truth_class="QSO", g_none=True, highb=True, r=21.5, z=1.5, lab=lab)] * n
    rows += [dict(truth_class="QSO", g_none=True, highb=False, r=21.5, z=1.5, lab="STAR")] * 2
    rows += [dict(truth_class="QSO", g_none=False, highb=True, r=23.5, z=np.nan, lab="QSO")] * 2 + [dict(truth_class="QSO", g_none=False, highb=True, r=23.5, z=0.5, lab="STAR")] * 3
    rows += [dict(truth_class="STAR", g_none=False, highb=True, r=18.0, z=0.0, lab="QSO")] * 3 + [dict(truth_class="STAR", g_none=False, highb=True, r=18.0, z=0.0, lab="STAR")] * 53 + [dict(truth_class="STAR", g_none=False, highb=False, r=18.0, z=0.0, lab="STAR")] * 4
    rows += [dict(truth_class="GALAXY", g_none=False, highb=True, r=np.nan, z=0.1, lab="QSO")] + [dict(truth_class="GALAXY", g_none=False, highb=True, r=np.nan, z=0.1, lab="GALAXY")] * 9
    f = pd.DataFrame(rows)
    for axis, (col, bins) in O.AXES.items():
        f[axis] = O.bin_of(f[col], bins)
    return f


def _row(t, **kw):
    q = t
    for k, v in kw.items():
        q = q[q[k] == v]
    assert len(q) == 1, kw
    return q.iloc[0]


def test_the_rates_are_counted_by_hand_with_the_exact_interval_and_the_minimum_cell_size():
    from scipy.stats import beta

    f = _frame()
    t = O.rates_table(f, "x", "lab")
    r = _row(t, scope="all", truth_class="QSO", axis="r_fine", bin="21-22")
    assert (r["n"], r["k"], r["n_STAR"], r["n_GALAXY"], r["n_UNKNOWN"]) == (40, 30, 6, 3, 1) and r["rate"] == pytest.approx(0.75) and r["status"] == "ok"
    assert r["ci_lo"] == pytest.approx(beta.ppf(0.025, 30, 11)) and r["ci_hi"] == pytest.approx(beta.ppf(0.975, 31, 10))
    small = _row(t, scope="all", truth_class="QSO", axis="r_fine", bin=">=23")  # 5 objects: counts only
    assert (small["n"], small["k"]) == (5, 2) and np.isnan(small["rate"]) and np.isnan(small["ci_lo"]) and small["status"].startswith("not judgeable")
    star = _row(t, scope="all", truth_class="STAR", axis="r_fine", bin="<19")
    assert (star["n"], star["k"]) == (60, 3) and star["rate"] == pytest.approx(0.05)
    assert _row(t, scope="all", truth_class="GALAXY", axis="all", bin="all")["status"].startswith("not judgeable")  # 10 galaxies
    assert _row(t, scope="g_none", truth_class="QSO", axis="all", bin="all")["n"] == 40 and _row(t, scope="g_none", truth_class="STAR", axis="all", bin="all")["n"] == 0
    assert t[(t["truth_class"] != "QSO") & t["axis"].str.startswith("z")].empty  # z is read for the quasars only


def test_the_four_scopes_are_counted_by_hand_and_the_low_latitude_rest_is_their_difference():
    """all = 40 + 5 quasars; highb drops the 2 low-|b| G-none quasars; g_none = the 40 r 21-22 quasars; g_none_highb = the 38 of them at |b| >= 20 (30 QSO, 4 STAR, 3 GALAXY, 1 UNKNOWN)."""
    f = _frame()
    t = O.rates_table(f, "x", "lab")
    n = {sc: _row(t, scope=sc, truth_class="QSO", axis="all", bin="all") for sc in O.SCOPES}
    assert [n[sc]["n"] for sc in O.SCOPES] == [45, 43, 40, 38]
    h = n["g_none_highb"]
    assert (h["k"], h["n_STAR"], h["n_GALAXY"], h["n_UNKNOWN"]) == (30, 4, 3, 1) and h["rate"] == pytest.approx(30 / 38)
    assert (n["g_none"]["k"], n["g_none"]["n_STAR"]) == (30, 6)  # the two low-|b| quasars are labelled STAR: only the all-|b| cell holds them
    assert _row(t, scope="highb", truth_class="STAR", axis="all", bin="all")["n"] == 56 and _row(t, scope="all", truth_class="STAR", axis="all", bin="all")["n"] == 60
    c = O.counts_table(f)
    assert _row(c, scope="g_none_highb", truth_class="QSO", axis="r_fine", bin="21-22")["n"] == 38 and _row(c, scope="highb", truth_class="QSO", axis="r_fine", bin="21-22")["n"] == 38


def test_the_high_latitude_flag_is_the_rule_of_score_m2_with_the_edge_at_twenty_degrees_and_a_missing_latitude_high():
    import score_m2 as SM  # noqa: PLC0415

    assert SM.LOWB_DEG == 20.0  # the stratum the research session counts (598/147/1,296)
    b = pd.Series([19.999, -19.999, 20.0, -20.0, 85.0, np.nan, "x"])
    assert list(O.is_highb(b)) == [False, False, True, True, True, True, True]
    sky = pd.DataFrame({"benchmark_id": ["a", "b", "c", "d"], "gal_b": [20.0, 19.999, np.nan, -20.0]})
    assert list(SM.strata(sky.assign(g_bin="none"))[("none", "highb")]) == list(O.is_highb(sky["gal_b"]))  # the same rule as the strata M2 scores with


def test_a_minimum_cell_size_of_exactly_thirty_is_judged_and_twenty_nine_is_not():
    f = pd.DataFrame(dict(truth_class=["QSO"] * 30, g_none=[False] * 30, highb=[True] * 30, r=[20.5] * 30, z=[1.5] * 30, lab=["QSO"] * 15 + ["STAR"] * 15))
    for axis, (col, bins) in O.AXES.items():
        f[axis] = O.bin_of(f[col], bins)
    assert _row(O.rates_table(f, "x", "lab"), scope="all", truth_class="QSO", axis="all", bin="all")["status"] == "ok"
    assert _row(O.rates_table(f.iloc[:29], "x", "lab"), scope="all", truth_class="QSO", axis="all", bin="all")["status"].startswith("not judgeable")


def test_every_bin_is_listed_also_an_empty_one_and_the_three_labels_share_their_denominators():
    f = _frame().assign(alt="STAR")
    a, b = O.rates_table(f, "x", "lab"), O.rates_table(f, "y", "alt")
    assert (a["n"].to_numpy() == b["n"].to_numpy()).all() and list(zip(a["scope"], a["truth_class"], a["axis"], a["bin"])) == list(zip(b["scope"], b["truth_class"], b["axis"], b["bin"]))
    assert _row(a, scope="all", truth_class="QSO", axis="r_fine", bin="<19")["n"] == 0  # an empty bin is a row with n = 0
    assert _row(b, scope="all", truth_class="QSO", axis="all", bin="all")["k"] == 0


def test_the_counts_table_holds_no_label_and_equals_the_n_of_the_rates():
    f = _frame()
    c = O.counts_table(f)
    assert "lab" not in c.columns and set(c.columns) == {"scope", "truth_class", "axis", "bin", "n"}
    r = O.rates_table(f, "x", "lab")
    m = c.merge(r, on=["scope", "truth_class", "axis", "bin"], suffixes=("_c", "_r"))
    assert len(m) == len(c) == len(r) and (m["n_c"] == m["n_r"]).all()


def test_a_missing_label_is_an_abstention_not_a_quasar():
    f = _frame()
    f.loc[f.index[:3], "lab"] = np.nan  # three of the thirty quasars that were labelled QSO have no label at all
    r = _row(O.rates_table(f, "x", "lab"), scope="all", truth_class="QSO", axis="r_fine", bin="21-22")
    assert (r["k"], r["n_UNKNOWN"]) == (27, 4) and r["rate"] == pytest.approx(27 / 40)


def test_the_missed_quasars_are_split_by_our_label_and_by_abstention():
    f = _frame()
    f["w1w2"] = np.where(f["truth_class"] == "QSO", 1.2, np.nan)
    f["ls_type"], f["r_reason"], f["n_surveys"] = "PSF", "measured", 3
    t = O.missed_features(f, "lab")
    assert set(t["scope"]) == {"g_none_highb", "g_none"}
    hb = t[t["scope"] == "g_none_highb"]
    assert hb[(hb["group"] == "missed") & (hb["feature"] == "our_label")].set_index("value")["count"].to_dict() == {"STAR": 4, "GALAXY": 3, "UNKNOWN": 1}  # the two low-|b| quasars are not in the high-|b| cell
    t = t[t["scope"] == "g_none"]
    miss = t[(t["group"] == "missed") & (t["feature"] == "our_label")].set_index("value")["count"].to_dict()
    assert miss == {"STAR": 6, "GALAXY": 3, "UNKNOWN": 1} and t[(t["group"] == "found") & (t["feature"] == "our_label")]["count"].tolist() == [30]
    assert t[(t["group"] == "missed") & (t["feature"] == "abstained") & (t["value"] == "True")]["count"].tolist() == [1]
    assert t[(t["group"] == "missed") & (t["feature"] == "w1w2") & (t["value"] == "p50")]["stat"].tolist() == ["1.200"]


# ---- the guards --------------------------------------------------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("path", ["m2_collect_48070237844/membership_sdss_train/membership_catnorth.csv.gz", "x/vizier_rows/catglobe_rows.csv.gz", "lists_info.csv", "quaia_G20.5.fits", "results/partial/x.csv", "x/membership_table.csv.gz"])  # the last one holds no other word of the list: each word is needed on its own
def test_a_path_that_names_m2_list_material_is_refused(path):
    with pytest.raises(ValueError, match="M2 list material"):
        O.refuse_list_paths(Path(path))


def test_the_benchmark_files_the_label_table_and_the_output_folder_are_not_refused():
    O.refuse_list_paths(Path("v2/benchmark/sdss_sky/truth.csv"), Path("v2/benchmark/sdss_sky/catalog_features"), Path("v2/benchmark/lowlat_qso/results_2026-12-08_m2_label/our_label.csv"),
                        Path("v2/benchmark/lowlat_qso/results_2026-12-08_ourside"), None)


def _label_files(tmp_path, ids, break_sha=False, drop=None):
    lab = pd.DataFrame({"benchmark_id": ids, "fusion_class": "STAR", "fusion_argmax_class": "STAR", "gbm_class": "STAR"})
    if drop:
        lab = lab.drop(columns=drop)
    p = tmp_path / "our_label.csv"
    lab.to_csv(p, index=False)
    sha = hashlib.sha256(p.read_bytes()).hexdigest()
    (tmp_path / "our_label.sha256").write_text(("0" * 64 if break_sha else sha) + "  our_label.csv\n")
    return p


def test_the_label_table_must_be_the_recorded_one_with_exactly_the_train_ids(tmp_path):
    frame = pd.DataFrame({"benchmark_id": ["a", "b", "c"]})
    lab, sha = O.load_label(_label_files(tmp_path, ["c", "b", "a"]), frame)
    assert len(lab) == 3 and len(sha) == 64
    (tmp_path / "x").mkdir()
    with pytest.raises(ValueError, match="is not the recorded"):
        O.load_label(_label_files(tmp_path / "x", ["a", "b", "c"], break_sha=True), frame)
    (tmp_path / "y").mkdir()
    with pytest.raises(ValueError, match="exactly the train ids"):
        O.load_label(_label_files(tmp_path / "y", ["a", "b"]), frame)
    (tmp_path / "w").mkdir()
    with pytest.raises(ValueError, match="no column gbm_class"):
        O.load_label(_label_files(tmp_path / "w", ["a", "b", "c"], drop=["gbm_class"]), frame)
    (tmp_path / "v").mkdir()
    p = _label_files(tmp_path / "v", ["a", "b", "c"])
    (tmp_path / "v" / "our_label.sha256").unlink()
    with pytest.raises(ValueError, match="our_label.sha256"):
        O.load_label(p, frame)


# ---- end to end on synthetic benchmark files ---------------------------------------------------------------------------------------------------------------------------------
def _benchmark(root: Path, n=70):
    """A sky benchmark of ``n`` train objects (+ 2 test ids that must never be read): 2/3 quasars (every second one without a Gaia row), 1/3 stars."""
    ids = [f"SKY{i:06d}" for i in range(n)]
    cls = ["QSO" if i % 3 else "STAR" for i in range(n)]
    sky = root / "sdss_sky"
    (sky / "catalog_features").mkdir(parents=True)
    pd.DataFrame({"benchmark_id": ids + ["SKY900000", "SKY900001"], "split": ["train"] * n + ["test"] * 2, "has_gaia_dr3": True, "has_allwise": True, "has_panstarrs1": True}).to_csv(sky / "manifest.csv", index=False)
    pd.DataFrame({"benchmark_id": ids + ["SKY900000", "SKY900001"], "truth_class": cls + ["QSO", "STAR"], "gal_b": [10.0 if i % 7 == 0 else (-15.0 if i == 8 else (20.0 if i == 9 else (19.999 if i == 10 else (np.nan if i == 11 else 50.0)))) for i in range(n)] + [50.0, 50.0], "dec": 10.0, "z": [1.5 if c == "QSO" else 0.0 for c in cls] + [1.5, 0.0]}).to_csv(sky / "truth.csv", index=False)
    g = [(i, 19.5 if i != 1 else np.nan) for i in range(n) if i % 2]  # object 1 has a Gaia row without a G: it is in the G-none cell too (no Gaia row is not the only way in)
    pd.DataFrame({"benchmark_id": [f"SKY{i:06d}" for i, _ in g], "phot_g_mean_mag": [m for _, m in g], "PQSO": 0.5, "PGal": 0.3, "PSS": 0.2, "QSO": 0, "pmra": 0.0, "pmdec": 0.0}).to_csv(sky / "catalog_features" / "gaia_dr3_trd.csv.gz", index=False)
    pd.DataFrame({"benchmark_id": ids, "flux_r": [10.0 if i % 4 else np.nan for i in range(n)], "nobs_r": 2, "type": "PSF", "_sep_arcsec": 0.1}).to_csv(sky / "catalog_features" / "desi_legacy_trd.csv.gz", index=False)
    pd.DataFrame({"benchmark_id": ids, "W1mag": 15.0, "W2mag": 14.0, "_sep_arcsec": 0.1}).to_csv(sky / "catalog_features" / "allwise_trd.csv.gz", index=False)
    for name in ("galex_trd", "panstarrs1_trd", "twomass_trd"):
        pd.DataFrame({"benchmark_id": ids[: n // 2]}).to_csv(sky / "catalog_features" / f"{name}.csv.gz", index=False)
    return sky


def test_counts_only_never_opens_the_label_and_a_full_run_checks_it(tmp_path):
    sky = _benchmark(tmp_path)
    out = tmp_path / "out"
    base = ["--truth", str(sky / "truth.csv"), "--manifest", str(sky / "manifest.csv"), "--catalog-root", str(sky / "catalog_features")]
    assert O.main([*base, "--counts-only", "--label", str(tmp_path / "does_not_exist.csv"), "--out", str(out)]) == 0
    info = json.loads((out / "ourside_info.json").read_text())
    assert info["n_train"] == 70 and info["counts_only"] is True and "label_sha256" not in info and not list(out.glob("rates_*"))
    counts = pd.read_csv(out / "counts_truth_bins.csv")
    assert counts[(counts["scope"] == "all") & (counts["truth_class"] == "QSO") & (counts["axis"] == "all")]["n"].tolist() == [46]  # 70 objects, 24 stars at i % 3 == 0, 46 quasars; the 2 test ids are not counted
    none = counts[(counts["scope"] == "g_none") & (counts["truth_class"] == "QSO") & (counts["axis"] == "all")]["n"].tolist()
    assert none == [int(sum(1 for i in range(70) if i % 3 and (i % 2 == 0 or i == 1)))]  # a quasar without a Gaia row, or with a row but no G, is in the G-none cell
    low = {i for i in range(70) if i % 7 == 0 or i in (8, 10)}  # |b| < 20: the objects at i % 7 == 0, object 8 and object 10 (19.999); object 9 is on the edge (20.0) and object 11 has no latitude: both are high
    hb = counts[(counts["scope"] == "highb") & (counts["truth_class"] == "QSO") & (counts["axis"] == "all")]["n"].tolist()
    assert hb == [sum(1 for i in range(70) if i % 3 and i not in low)] and info["n_highb_by_class"]["QSO"] == hb[0]
    nh = counts[(counts["scope"] == "g_none_highb") & (counts["truth_class"] == "QSO") & (counts["axis"] == "all")]["n"].tolist()
    assert nh == [sum(1 for i in range(70) if i % 3 and (i % 2 == 0 or i == 1) and i not in low)] and info["n_g_none_highb_by_class"]["QSO"] == nh[0]
    reasons = pd.read_csv(out / "counts_r_none_reasons.csv")
    assert reasons[(reasons["scope"] == "all") & (reasons["truth_class"] == "QSO")]["n"].sum() == 46
    ids = [f"SKY{i:06d}" for i in range(70)]
    label = _label_files(tmp_path, ids)
    assert O.main([*base, "--label", str(label), "--out", str(tmp_path / "full")]) == 0
    assert json.loads((tmp_path / "full" / "ourside_info.json").read_text())["label_sha256"] == hashlib.sha256(label.read_bytes()).hexdigest()
    for name in ("fusion", "fusion_argmax", "gbm"):
        assert (tmp_path / "full" / f"rates_{name}.csv").exists() and (tmp_path / "full" / f"e4_confusion_{name}.csv").exists() and (tmp_path / "full" / f"e4_missed_features_{name}.csv").exists()
    assert (tmp_path / "full" / "run_info.json").exists()
    conf = pd.read_csv(tmp_path / "full" / "e4_confusion_fusion.csv")
    assert conf[(conf["scope"] == "all") & (conf["truth_class"] == "QSO")][["n", "n_QSO", "n_STAR"]].values.tolist() == [[46, 0, 46]]  # the fixed test label says STAR for every object


def test_a_label_table_with_a_changed_sha_stops_the_run_before_any_table_is_written(tmp_path):
    sky = _benchmark(tmp_path)
    label = _label_files(tmp_path, [f"SKY{i:06d}" for i in range(70)], break_sha=True)
    with pytest.raises(ValueError, match="is not the recorded"):
        O.main(["--truth", str(sky / "truth.csv"), "--manifest", str(sky / "manifest.csv"), "--catalog-root", str(sky / "catalog_features"), "--label", str(label), "--out", str(tmp_path / "o")])
    assert not list((tmp_path / "o").glob("rates_*"))


def test_a_list_path_stops_the_run(tmp_path):
    sky = _benchmark(tmp_path)
    with pytest.raises(ValueError, match="M2 list material"):
        O.main(["--truth", str(sky / "truth.csv"), "--manifest", str(sky / "manifest.csv"), "--catalog-root", str(sky / "catalog_features"), "--label", str(tmp_path / "membership_catnorth.csv.gz"), "--out", str(tmp_path / "o")])
