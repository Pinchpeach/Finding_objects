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
