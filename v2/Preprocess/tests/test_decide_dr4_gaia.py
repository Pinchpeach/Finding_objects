"""The Gaia-only decisions (RUWE threshold, C* path) of the DR4 paired comparison, on synthetic Gaia files.

The rules are those of PREREG_DR4_PAIRED_2026-12-03.md section 7.2/7.3 and A1.3; ``decide_dr4_gaia.py`` is pushed before the first DR4 row is read, so these tests
are what pins the choice to a computation: a rule that is wrong here cannot be 'fixed' after the data are seen without a visible change of this file.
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
import decide_dr4_gaia as D  # noqa: E402


def _frame(ruwe, g=None, ids=None, **cols):
    n = len(ruwe)
    return pd.DataFrame({
        "source_id": ids if ids is not None else np.arange(1, n + 1),
        "phot_g_mean_mag": g if g is not None else np.full(n, 15.0),
        "ruwe": ruwe, **cols,
    })


def test_candidate_b_flags_the_dr3_share_by_construction():
    rng = np.random.default_rng(1)
    dr3 = _frame(np.where(rng.random(5000) < 0.08, 2.0, 1.0))  # 8 % above 1.4
    dr4 = _frame(rng.lognormal(0.3, 0.35, 5000), ids=np.arange(10_000, 15_000))  # a renormalised distribution
    t = D.ruwe_candidates(dr3, dr4, nss_ids=[]).set_index("candidate")
    assert t.loc["b", "share"] == pytest.approx(t.loc["b", "dr3_share"], abs=2e-3)
    assert t.loc["a", "threshold"] == 1.4 and t.loc["b", "threshold"] > 0
    assert t.loc["a", "n_dr3"] == 5000 and t["n_positives"].eq(0).all()


def test_only_bright_sources_with_a_ruwe_count():
    dr4 = _frame([2.0, 2.0, 2.0, 2.0], g=[17.9, 18.4, 12.0, 15.0])
    dr4.loc[3, "ruwe"] = np.nan  # a 2-parameter solution: no RUWE
    dr3 = _frame([1.0, 1.0])
    t = D.ruwe_candidates(dr3, dr4, nss_ids=[]).set_index("candidate")
    assert t.loc["a", "n_dr4"] == 2 and t.loc["a", "n_flagged"] == 2  # only G <= 18 with a RUWE


def test_candidate_c_uses_the_flag_or_a_bad_gof_and_a_null_flag_is_not_a_flag():
    df = pd.DataFrame({"unreliable_astrometry": ["True", "False", "", "false", "True"], "astrometric_gof_al": [0.0, 5.0, np.nan, 3.0, np.nan]})
    assert D.flag_c(df).tolist() == [True, True, False, False, True]  # gof must EXCEED 3
    only_flag = pd.DataFrame({"unreliable_astrometry": [True, False]})  # a missing ingredient is absent, not invented
    assert D.flag_c(only_flag).tolist() == [True, False]
    assert D.flag_c(pd.DataFrame({"x": [1, 2]})).tolist() == [False, False]


def _table(**rec):
    """A selection table built from per-candidate (share, recall) pairs; DR3 share 0.05, 60 positives."""
    rows = []
    for k in D.ORDER:
        mentioned = k in rec
        share, recall = rec.get(k, (0.0, 0.0))  # a candidate the test does not mention is not part of the table: unavailable, not eligible
        rows.append({"candidate": k, "threshold": 1.4, "n_dr4": 1000, "n_flagged": int(share * 1000), "share": share, "dr3_share": 0.05, "n_dr3": 1000,
                     "n_positives": rec.get("n_pos", 60), "n_positives_flagged": int(recall * rec.get("n_pos", 60)), "recall": recall,
                     "recall_lo68": 0.0, "recall_hi68": 1.0, "n_positives_all": rec.get("n_pos", 60) + rec.get("n_null", 0), "n_positives_null_ruwe": rec.get("n_null", 0),
                     "null_ruwe_fraction": rec.get("n_null", 0) / (rec.get("n_pos", 60) + rec.get("n_null", 0)), "available": mentioned,
                     "eligible": mentioned and share <= 0.05 + D.SHARE_MARGIN + 1e-12})
    return pd.DataFrame(rows)


def test_rule_keeps_a_without_thirty_positives():
    r = D.choose_ruwe(_table(a=(0.05, 0.3), b=(0.05, 0.9), c=(0.05, 0.9), n_pos=29))
    assert r["choice"] == "a" and r["conclusive"] is False and "29 positives" in r["reason"]


def test_rule_takes_the_simplest_within_three_points_of_the_best_recall():
    r = D.choose_ruwe(_table(a=(0.05, 0.50), b=(0.05, 0.52), c=(0.05, 0.53)))
    assert r["choice"] == "a" and r["conclusive"] is True  # 0.53 - 0.50 = 0.03: still a tie, the simplest wins
    r = D.choose_ruwe(_table(a=(0.05, 0.50), b=(0.05, 0.60), c=(0.05, 0.62)))
    assert r["choice"] == "b"  # a is more than 3 points behind; b is within 3 points of c and simpler


def test_rule_never_takes_a_candidate_above_the_share_limit():
    r = D.choose_ruwe(_table(a=(0.05, 0.50), b=(0.05, 0.55), c=(0.30, 0.95)))  # c flags 30 % of the sources: not eligible however good its recall
    assert r["choice"] == "b" and "0.95" not in r["reason"].split("best eligible recall")[1].split(";")[0]
    edge = D.choose_ruwe(_table(a=(0.0701, 0.9), b=(0.05, 0.1), c=(0.0701, 0.2)))  # 7.01 % > 5 % + 2 points
    assert edge["choice"] == "b"
    assert D.choose_ruwe(_table(a=(0.40, 0.9), b=(0.40, 0.9), c=(0.40, 0.9)))["conclusive"] is False  # nothing eligible: (a) is kept, no conclusion


def test_the_full_chain_on_synthetic_binaries():
    rng = np.random.default_rng(7)
    n = 20000
    dr3 = _frame(np.where(rng.random(n) < 0.06, 2.2, 1.0))
    ruwe4 = rng.normal(1.0, 0.1, n)
    binary = rng.random(n) < 0.01  # 200 'confirmed' binaries
    ruwe4[binary] = rng.normal(1.45, 0.2, binary.sum())  # a binary has an elevated RUWE
    ids = np.arange(1_000_000, 1_000_000 + n)
    dr4 = _frame(ruwe4, ids=ids)
    table = D.ruwe_candidates(dr3, dr4, nss_ids=ids[binary])
    assert int(table["n_positives"].iloc[0]) == int(binary.sum())
    res = D.choose_ruwe(table)
    assert res["conclusive"] is True and res["choice"] in D.ORDER


def test_cstar_path_a_needs_a_real_difference_in_more_than_one_percent_of_the_rows():
    n = 1000
    same = pd.DataFrame({"cstar_udf_dr4arg": np.linspace(-0.1, 0.1, n), "cstar_udf_dr3arg": np.linspace(-0.1, 0.1, n)})
    r = D.cstar_path_a(same)
    assert r["path"] == "not_a" and r["fraction_differing"] == 0.0
    diff = same.copy()
    diff.loc[:49, "cstar_udf_dr4arg"] += 1e-3  # 5 % of the rows differ
    assert D.cstar_path_a(diff)["path"] == "a"
    tiny = same.copy()
    tiny.loc[:4, "cstar_udf_dr4arg"] += 1e-3  # 0.5 %: not more than 1 %
    assert D.cstar_path_a(tiny)["path"] == "not_a"
    below_tolerance = same.copy()
    below_tolerance["cstar_udf_dr4arg"] += 1e-9  # every row, but below 1e-6
    assert D.cstar_path_a(below_tolerance)["path"] == "not_a"
    nan = same.copy()
    nan.loc[:, "cstar_udf_dr4arg"] = np.nan  # the 'DR4' argument not accepted: no value at all
    assert D.cstar_path_a(nan)["path"] == "not_decidable"
    assert D.cstar_path_a(same.head(50))["path"] == "not_decidable"  # too few rows


def test_the_reader_lists_the_regions_it_could_not_use_and_the_cli_writes_run_info(tmp_path, monkeypatch, capsys):
    rng = np.random.default_rng(3)
    pair = tmp_path / "pair"
    names = ["r1", "r2", "r3"]
    for k, n in enumerate(names):
        (pair / n / "dr3").mkdir(parents=True)
        (pair / n / "dr4").mkdir(parents=True)
        m = 4000
        _frame(np.where(rng.random(m) < 0.05, 2.0, 1.0)).to_csv(pair / n / "dr3" / "gaia_dr3_ra1p0_dec2p0_r8arcmin.csv", index=False)
        ids = np.arange(10_000_000 * (k + 1), 10_000_000 * (k + 1) + m)
        ruwe4 = rng.normal(1.0, 0.1, m)
        binary = rng.random(m) < 0.02
        ruwe4[binary] = rng.normal(1.6, 0.2, binary.sum())
        _frame(ruwe4, ids=ids, unreliable_astrometry=rng.random(m) < 0.1, astrometric_gof_al=rng.normal(0, 1, m)).to_csv(pair / n / "dr4" / "gaia_dr3_ra1p0_dec2p0_r8arcmin.csv", index=False)
        if n != "r3":  # r3's NSS extra failed: the region is listed as dropped, not silently used
            pd.DataFrame({"source_id": ids[binary], "period": 100.0}).to_csv(pair / n / "dr4" / "extras_nss_two_body_orbit_ra1p0_dec2p0_r8arcmin.csv", index=False)
    regions = tmp_path / "regions.csv"
    pd.DataFrame({"name": names}).to_csv(regions, index=False)
    d3, d4, ids, info = D.read_ruwe_sample(pair, names)
    assert info["used"] == ["r1", "r2"] and info["dropped"] == {"r3": "missing nss"}
    assert set(d3["region"]) == {"r1", "r2"} and len(ids) > 0

    out = tmp_path / "out"
    monkeypatch.setattr(sys, "argv", ["decide_dr4_gaia.py", "ruwe", "--pair", str(pair), "--regions", str(regions), "--out", str(out)])
    assert D.main() == 0
    capsys.readouterr()
    choice = json.loads((out / "ruwe_choice.json").read_text())
    assert choice["choice"] in D.ORDER and choice["regions"]["dropped"] == {"r3": "missing nss"}
    assert (out / "ruwe_candidates.csv").exists() and (out / "run_info.json").exists()


def test_the_cstar_cli_reports_missing_probe_files(tmp_path, monkeypatch, capsys):
    pair = tmp_path / "pair"
    (pair / "p1" / "dr4").mkdir(parents=True)
    n = 500
    pd.DataFrame({"source_id": np.arange(n), "cstar_udf_dr4arg": np.linspace(0, 1, n), "cstar_udf_dr3arg": np.linspace(0, 1, n) + 0.01}).to_csv(
        pair / "p1" / "dr4" / "extras_cstar_udf_ra1p0_dec2p0_r6arcmin.csv", index=False)
    (pair / "p2" / "dr4").mkdir(parents=True)  # no probe file
    regions = tmp_path / "regions.csv"
    pd.DataFrame({"name": ["p1", "p2"]}).to_csv(regions, index=False)
    out = tmp_path / "out"
    monkeypatch.setattr(sys, "argv", ["decide_dr4_gaia.py", "cstar", "--pair", str(pair), "--regions", str(regions), "--out", str(out)])
    assert D.main() == 0
    res = json.loads((out / "cstar_path_a.json").read_text())
    assert res["path"] == "a" and res["regions"]["dropped"] == {"p2": "no extras_cstar_udf file"}
    capsys.readouterr()


def test_candidate_d_is_the_nss_origin_of_the_astrometry_and_never_invented():
    df = pd.DataFrame({"astrometry_origin": ["all_source_astrometry", "nss_two_body_orbit", "NSS_acceleration_astro", " nss_vim_fl", "crowded_field_source", "gaia_source_environment", "nss_multiple_orbits", ""]})
    assert D.flag_d(df).tolist() == [False, True, True, True, False, False, True, False]
    assert D.flag_d(pd.DataFrame({"x": [1, 2]})).tolist() == [False, False]  # no column: no flag, and the table says the candidate is unavailable (next test)


def _binaries_without_a_ruwe(n_good=6000, n_binary=300, n_null=200, seed=11):
    """DR4 rows: single stars with a RUWE, 'binaries' with a RUWE (elevated) and 'binaries' whose astrometry comes from an NSS solution (RUWE null by the data model)."""
    rng = np.random.default_rng(seed)
    n = n_good + n_binary + n_null
    ids = np.arange(5_000_000, 5_000_000 + n)
    ruwe = np.concatenate([rng.normal(1.0, 0.1, n_good), rng.normal(1.8, 0.3, n_binary), np.full(n_null, np.nan)])
    origin = np.array(["all_source_astrometry"] * (n_good + n_binary) + ["nss_two_body_orbit"] * n_null)
    dr4 = _frame(ruwe, ids=ids, astrometry_origin=origin)
    dr3 = _frame(np.where(rng.random(8000) < 0.05, 2.0, 1.0))
    nss = ids[n_good:]  # every binary, with and without a RUWE, has an orbit solution
    return dr3, dr4, nss


def test_positives_without_a_ruwe_are_counted_before_anything_is_chosen_and_recall_uses_those_with_one():
    dr3, dr4, nss = _binaries_without_a_ruwe()
    t = D.ruwe_candidates(dr3, dr4, nss).set_index("candidate")
    assert t["n_positives_all"].eq(500).all() and t["n_positives_null_ruwe"].eq(200).all() and t["n_positives"].eq(300).all()
    assert t["null_ruwe_fraction"].iloc[0] == pytest.approx(0.4)
    # the recall of a RUWE threshold is judged on the 300 positives a RUWE exists for; the all-positives view is beside it, never instead of it
    assert t.loc["a", "recall"] > 0.9 and t.loc["a", "recall_all"] == pytest.approx(t.loc["a", "n_positives_flagged"] / 500)
    assert t.loc["a", "recall_all"] < t.loc["a", "recall"]  # null-RUWE positives are not flagged by a threshold
    # (d): the NSS-origin rows have no RUWE, so they sit outside the share denominator and the RUWE-present recall; over all positives (d) is high by construction
    assert t.loc["d", "recall"] == 0.0 and t.loc["d", "share"] == 0.0
    assert t.loc["d", "recall_all"] == pytest.approx(200 / 500) and t.loc["d", "share_all"] > t.loc["d", "share"]
    res = D.choose_ruwe(t.reset_index())
    assert res["n_positives_null_ruwe"] == 200 and res["null_ruwe_fraction"] == pytest.approx(0.4) and res["n_positives_with_ruwe"] == 300
    assert res["conclusive"] is True and res["choice"] in ("a", "b")  # (d) cannot win on the RUWE-present positives


def test_candidate_d_wins_only_when_it_is_eligible_and_clearly_better_and_loses_ties_to_the_simpler_ones():
    assert D.choose_ruwe(_table(a=(0.05, 0.50), b=(0.05, 0.50), c=(0.05, 0.50), d=(0.01, 0.52)))["choice"] == "a"  # within 3 points: the simplest
    r = D.choose_ruwe(_table(a=(0.05, 0.30), b=(0.05, 0.32), c=(0.05, 0.31), d=(0.01, 0.70)))
    assert r["choice"] == "d" and r["conclusive"] is True
    r = D.choose_ruwe(_table(a=(0.05, 0.30), b=(0.05, 0.32), c=(0.05, 0.31), d=(0.30, 0.99)))  # the same eligibility rule: share <= DR3 + 2 points
    assert r["choice"] in ("a", "b", "c")
    assert D.ORDER == ("a", "b", "c", "d")


def test_candidate_d_is_unavailable_and_not_eligible_without_the_astrometry_origin_column():
    dr3, dr4, nss = _binaries_without_a_ruwe()
    t = D.ruwe_candidates(dr3, dr4.drop(columns="astrometry_origin"), nss).set_index("candidate")
    assert bool(t.loc["d", "available"]) is False and bool(t.loc["d", "eligible"]) is False
    assert t.loc[["a", "b", "c"], "available"].all()


# ------------------------------------------------------------ C* scatter refit (path a, PREREG ADDENDUM 2)
def _cone(a=0.006, b=9e-12, n_per_bin=60, seed=3, offset=0.0, extra=None):
    """One synthetic cone: stars on a wide grid (so none is within 5 arcsec of another) whose C* scatters as a + b G^7.618399."""
    rng = np.random.default_rng(seed)
    g = np.repeat(np.arange(11.25, 20.5, 0.5), n_per_bin)
    n = len(g)
    side = int(np.ceil(np.sqrt(n)))
    ra = 150.0 + (np.arange(n) % side) * 0.003  # 10.8 arcsec apart
    dec = 2.0 + (np.arange(n) // side) * 0.003
    sig = a + b * g**D.SCATTER_EXPONENT
    df = pd.DataFrame({"source_id": np.arange(n), "ra": ra, "dec": dec, "phot_g_mean_mag": g, "ruwe": 1.0, "astrometry_origin": "all_source_astrometry",
                       "cstar_udf_dr4arg": offset + rng.normal(0.0, sig)})
    return df if extra is None else pd.concat([df, extra], ignore_index=True)


def test_the_scatter_refit_recovers_the_coefficients_of_the_form_it_was_generated_with():
    stars = D.scatter_sample([_cone(seed=1), _cone(seed=2)])
    res = D.fit_scatter(D.scatter_bins(stars))
    assert res["accepted"] is True and res["n_bins_counted"] == 19
    assert res["a"] == pytest.approx(0.006, rel=0.15) and res["b"] == pytest.approx(9e-12, rel=0.15)
    assert res["weighted_rms_relative_residual"] < 0.1 and res["exponent"] == D.SCATTER_EXPONENT


def test_neighbours_within_five_arcsec_blends_and_binaries_are_not_in_the_sample():
    base = _cone(n_per_bin=20)
    n0 = len(base)
    pair = base.iloc[[0, 1]].copy()  # a companion 2 arcsec from source 0 and from source 1 (the originals are no longer isolated)
    pair["source_id"] += 10_000
    pair["dec"] += 2.0 / 3600
    blend = base.iloc[[5]].copy().assign(source_id=20_000, ruwe=2.5, ra=151.5, dec=3.5)  # alone on the sky but RUWE > 1.4
    nss = base.iloc[[6]].copy().assign(source_id=30_000, ruwe=np.nan, astrometry_origin="nss_two_body_orbit", ra=152.5, dec=3.5)
    nan_ruwe = base.iloc[[7]].copy().assign(source_id=40_000, ruwe=np.nan, ra=153.5, dec=3.5)  # a 2-parameter solution: kept, it has no RUWE to fail
    kept = D.scatter_sample([pd.concat([base, pair, blend, nss, nan_ruwe], ignore_index=True)])
    assert len(kept) == n0 - 2 + 1  # minus the two with a companion, plus the one without a RUWE; the companions, the RUWE > 1.4 source and the NSS source are out


def test_a_cone_is_judged_on_its_own_sky_and_rows_without_a_finite_value_are_dropped():
    a = _cone(n_per_bin=10, seed=4)
    b = a.copy()
    b["cstar_udf_dr4arg"] = np.nan  # the probe returned nothing for this cone
    b.loc[0, "cstar_udf_dr4arg"] = 0.1
    assert len(D.scatter_sample([a, b])) == len(a) + 1


def test_the_refit_is_refused_with_too_few_bins_or_without_a_bright_and_a_faint_end_and_says_why():
    few = D.scatter_bins(D.scatter_sample([_cone(n_per_bin=10)]))  # 10 stars per bin: no bin counts
    r = D.fit_scatter(few)
    assert r["accepted"] is False and "a" not in r and "bins" in r["reason"]
    cone = _cone(n_per_bin=60)
    faint_only = cone[cone.phot_g_mean_mag >= 15.0]
    r = D.fit_scatter(D.scatter_bins(D.scatter_sample([faint_only])))
    assert r["accepted"] is False and "stays off" in r["reason"] and r["n_bins_counted"] >= D.SCATTER_MIN_BINS
    bright_only = cone[cone.phot_g_mean_mag < 17.0]
    assert D.fit_scatter(D.scatter_bins(D.scatter_sample([bright_only])))["accepted"] is False


def test_a_scatter_that_the_form_cannot_follow_is_rejected_and_the_centring_is_reported_not_judged():
    cone = _cone(n_per_bin=80, seed=5)
    g = cone.phot_g_mean_mag.to_numpy()
    rng = np.random.default_rng(6)
    cone["cstar_udf_dr4arg"] = rng.normal(0.0, np.where(g < 16, 0.05, 0.004))  # bright stars noisier than faint ones: the opposite of the form
    r = D.fit_scatter(D.scatter_bins(D.scatter_sample([cone])))
    assert r["accepted"] is False and r["weighted_rms_relative_residual"] > D.SCATTER_MAX_RMS and "stays off" in r["reason"]
    shifted = D.fit_scatter(D.scatter_bins(D.scatter_sample([_cone(n_per_bin=80, offset=0.05, seed=7)])))
    assert shifted["accepted"] is True and shifted["median_over_sigma_max"] > 1.0  # an offset C* is reported, the rule does not reject on it


def test_the_scatter_command_reads_the_dr4_file_and_the_probe_file_and_writes_the_coefficients_and_run_info(tmp_path, monkeypatch):
    pair = tmp_path / "pair"
    names = []
    for i in range(2):
        cone = _cone(seed=10 + i)
        name = f"cone{i}"
        names.append(name)
        d = pair / name / "dr4"
        d.mkdir(parents=True)
        cone.drop(columns="cstar_udf_dr4arg").to_csv(d / "gaia_dr3_ra150_dec2_r8arcmin.csv", index=False)
        cone[["source_id", "cstar_udf_dr4arg"]].assign(cstar_udf_dr3arg=0.0).to_csv(d / "extras_cstar_udf_ra150_dec2_r8arcmin.csv", index=False)
    (pair / "nofile" / "dr4").mkdir(parents=True)
    regions = tmp_path / "regions.csv"
    pd.DataFrame({"name": names + ["nofile"]}).to_csv(regions, index=False)
    out = tmp_path / "out"
    monkeypatch.setattr(sys, "argv", ["decide_dr4_gaia.py", "cstar-scatter", "--pair", str(pair), "--regions", str(regions), "--out", str(out)])
    assert D.main() == 0
    res = json.loads((out / "cstar_scatter.json").read_text())
    assert res["accepted"] is True and res["regions"]["dropped"] == {"nofile": "missing dr4+cstar_udf"} and res["regions"]["used"] == names
    assert (out / "cstar_scatter_bins.csv").exists() and (out / "run_info.json").exists()


# --- ADDENDUM 5g: a filter that keeps nothing keeps nothing -------------------------------------------------------------------------------------------------------------------
def test_bright_returns_no_row_when_the_filter_keeps_none_and_the_counts_agree_with_the_masks():
    """pandas aligned the full-length ``ruwe`` series on the index of an EMPTY filtered frame and gave rows back; 0 rows must stay 0 rows."""
    df = _frame([np.nan, np.nan, np.nan, np.nan], g=[15.0, 16.0, 17.0, 17.5], ids=[10, 11, 12, 13])  # all four are 2-parameter solutions
    out = D.bright(df)
    assert len(out) == 0 and list(out.columns) == list(df.columns) and out["ruwe"].dtype.kind == "f"
    c = D.bright_counts(df)
    assert c == {"n_rows": 4, "n_g_le_max": 4, "n_kept": 0} and len(out) == c["n_kept"]
    faint = _frame([1.0, 1.1], g=[19.0, 20.0])  # nothing is bright
    assert len(D.bright(faint)) == 0 and D.bright_counts(faint) == {"n_rows": 2, "n_g_le_max": 0, "n_kept": 0}


def test_bright_keeps_the_numeric_ruwe_of_the_rows_it_keeps_and_nothing_else():
    df = _frame(["1.5", "x", 2.0, np.nan, 3.0], g=[15.0, 15.0, 19.0, 15.0, 17.0], ids=[1, 2, 3, 4, 5])
    out = D.bright(df)
    assert out["source_id"].tolist() == [1, 5] and out["ruwe"].tolist() == [1.5, 3.0]  # text parsed; the text 'x' and the null have no RUWE; G 19 is too faint
    assert D.bright_counts(df) == {"n_rows": 5, "n_g_le_max": 4, "n_kept": 2}
    assert df["ruwe"].tolist()[0] == "1.5"  # the caller's frame is not changed


def test_the_candidate_table_carries_the_rows_in_and_the_rows_the_masks_keep_beside_the_rows_the_filter_returned():
    dr4 = _frame([np.nan, np.nan, 2.0], g=[15.0, 16.0, 17.0], ids=[1, 2, 3])
    dr3 = _frame([np.nan, np.nan], g=[15.0, 16.0], ids=[7, 8])  # an empty DR3 side: the share is undefined, not a share of two invented rows
    t = D.ruwe_candidates(dr3, dr4, nss_ids=[1]).set_index("candidate")
    assert t["n_dr3_rows_in"].eq(2).all() and t["n_dr4_rows_in"].eq(3).all()
    assert t["n_dr3"].eq(0).all() and t["n_dr3_kept_by_mask"].eq(0).all() and t["n_dr4"].eq(1).all() and t["n_dr4_kept_by_mask"].eq(1).all()
    assert np.isnan(t.loc["a", "dr3_share"])
