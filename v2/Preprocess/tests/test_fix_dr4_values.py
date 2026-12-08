"""The value-fixing rules of PREREG_DR4_CRITERIA_2026-12-06.md on synthetic data (no collected value has been read).

Each test pins one rule of sections 3.1-3.5 / 3.7 or of ADDENDUM 3 to a computation, so that the rule cannot change after the data are seen without a visible change of this file.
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
import fix_dr4_values as F  # noqa: E402

RNG = np.random.default_rng(7)


# --- 3.1 ---------------------------------------------------------------------------------------------------------------------------------------------------------
def test_density_value_keeps_the_base_when_the_interval_contains_one_and_rounds_otherwise():
    rho3 = RNG.uniform(3000, 6000, 104)
    same = F.density_ratio(rho3, rho3 * RNG.normal(1.0, 0.05, 104))
    v = F.density_value(same)
    assert same["ci_lo"] <= 1.0 <= same["ci_hi"] and v["value"] == 5000.0 and "kept" in v["rule"]
    shifted = F.density_ratio(rho3, rho3 * RNG.normal(1.12, 0.02, 104))
    v2 = F.density_value(shifted)
    assert shifted["ci_lo"] > 1.0 and v2["value"] == round(5000 * shifted["R"] / 100) * 100 and v2["value"] % 100 == 0


def test_density_ratio_is_reproducible_and_lists_unusable_regions():
    r3 = np.array([100.0, 200.0, np.nan, 0.0, 400.0])
    r4 = np.array([110.0, 220.0, 5.0, 5.0, np.nan])
    a, b = F.density_ratio(r3, r4), F.density_ratio(r3, r4)
    assert a == b and a["n"] == 2 and a["n_dropped"] == 3 and a["R"] == pytest.approx(1.1)


def test_populations_drop_magellanic_names_low_latitude_and_the_criterion3_fields():
    reg = pd.DataFrame({"name": ["des_a", "lmc_1", "smc_x", "mag_z", "des_b", "des_c"]})
    b = [50.0, 60.0, 60.0, 60.0, 20.0, -70.0]
    p = F.density_population(reg, b, criterion3={"des_c"})
    assert p["p130"].tolist() == [True, False, False, False, False, True]
    assert p["p104"].tolist() == [True, False, False, False, False, False]


def test_density_breakdown_flags_density_dependence_by_the_quartile_spread():
    rho3 = np.linspace(1000, 8000, 80)
    flat = F.density_breakdown(rho3, rho3 * 1.1, np.full(80, 50.0))
    assert flat["density_dependent"] is False and flat["quartile_spread"] == pytest.approx(0.0, abs=1e-9)
    tilt = F.density_breakdown(rho3, rho3 * np.linspace(1.0, 1.4, 80), np.full(80, 50.0))
    assert tilt["density_dependent"] is True and tilt["quartile_spread"] > 0.05
    assert set(flat["by_b"]) == {"30-45", "45-60", "60-90"} and flat["by_b"]["45-60"]["n"] == 80


def test_density_control_caveat_beyond_two_percent():
    assert F.density_control([100, 102, 98], [100, 100, 100])["caveat"] is False
    assert F.density_control([110, 112, 108], [100, 100, 100])["caveat"] is True


# --- ADDENDUM 5e: report-only sensitivity without the gc_* fields ---------------------------------------------------------------------------------------------
def test_gc_names_are_dropped_by_prefix_only_in_the_two_sensitivity_populations():
    reg = pd.DataFrame({"name": ["des_a", "gc_m3", "GC_M5", "lam_gc_x", "gcl_1", "gc_m2"]})
    b = np.full(6, 60.0)
    p = F.density_population(reg, b, criterion3={"gc_m2"})
    assert p["p130"].tolist() == [True] * 6                      # the decision populations are what they were
    assert p["p104"].tolist() == [True, True, True, True, True, False]
    assert p["p130_no_gc"].tolist() == [True, False, False, True, True, False]   # prefix "gc_" only, any case; "lam_gc_x" and "gcl_1" stay
    assert p["p104_no_gc"].tolist() == [True, False, False, True, True, False]


def test_rank_quantile_is_the_mid_rank_share_and_handles_ties_outside_values_and_nothing_to_compare():
    d = [1.0, 2.0, 3.0, 4.0]
    assert F.rank_quantile(2.5, d) == pytest.approx(0.5)
    assert F.rank_quantile(2.0, d) == pytest.approx((1 + 0.5) / 4)     # a member: the tie counts half
    assert F.rank_quantile(0.0, d) == 0.0 and F.rank_quantile(9.0, d) == 1.0
    assert F.rank_quantile(2.0, [2.0, 2.0, 2.0]) == pytest.approx(0.5)
    assert F.rank_quantile(2.0, [1.0, np.nan, 3.0]) == pytest.approx(0.5)  # non-finite entries are ignored
    assert np.isnan(F.rank_quantile(2.0, [])) and np.isnan(F.rank_quantile(np.nan, d))


def test_rank_quantile_agrees_with_scipys_mean_percentile_of_score_when_scipy_is_there():
    stats = pytest.importorskip("scipy.stats")  # scipy is an app dependency, not a dependency of this tool: the check runs where it exists
    d = [1.0, 1.05, 1.1, 1.2, 1.2, 1.3, 3.0]
    for x in (0.5, 1.0, 1.2, 1.25, 3.0, 9.0):
        assert F.rank_quantile(x, d) == pytest.approx(stats.percentileofscore(d, x, kind="mean") / 100.0)


def test_the_sensitivity_row_is_report_only_and_says_whether_the_interval_holds_one():
    r_in = {"n": 5, "R": 1.02, "ci_lo": 0.97, "ci_hi": 1.08, "n_dropped": 0}
    r_out = {"n": 5, "R": 1.12, "ci_lo": 1.05, "ci_hi": 1.2, "n_dropped": 0}
    a, b = F.density_report_only(r_in), F.density_report_only(r_out)
    assert a["report_only"] is True and a["ci_contains_1"] is True and b["ci_contains_1"] is False
    assert "value" not in a and "rule" not in a and "value" not in b and "rule" not in b
    nan = F.density_report_only({"n": 0, "R": float("nan"), "ci_lo": float("nan"), "ci_hi": float("nan"), "n_dropped": 3})
    assert nan["ci_contains_1"] is False and nan["report_only"] is True


def _density_inputs(tmp_path, monkeypatch, dups=None, dups3=None, state="merged"):
    """A synthetic D3 pair folder where rho = number of rows (``local_density_s2`` is replaced), so that every ratio is set by hand: ratio = rows4 / rows3.
    Sources sit 3.6 arcsec apart along RA (no close pair); ``dups`` / ``dups3`` map a region to the base rows that get a partner 50 mas away (a larger ``source_id``) in the DR4 / DR3 table, so the
    number of pairs and S2 without them (rows - pairs) are set by hand too."""
    monkeypatch.setattr(F, "local_density_s2", lambda ra, dec, g: float(len(ra)))
    dups, dups3 = dups or {}, dups3 or {}
    spec = [  # name, ra, dec, rows3, rows4, criterion3
        ("des_1", 190.0, 40.0, 100, 110, False), ("des_2", 191.0, 40.0, 100, 120, False), ("des_3", 192.0, 40.0, 100, 100, False),
        ("des_4", 193.0, 40.0, 200, 210, False), ("des_5", 194.0, 40.0, 50, 60, False),
        ("gc_a", 195.0, 40.0, 100, 300, False), ("gc_b", 196.0, 40.0, 100, 130, False),          # inside p104
        ("gc_c", 197.0, 40.0, 100, 500, True), ("des_c3", 198.0, 40.0, 100, 150, True),          # criterion-3 fields: p130 only
        ("gc_out", 266.4, -28.9, 100, 1200, False),                                               # |b| < 30: outside both
        ("lmc_x", 199.0, 40.0, 100, 700, False),                                                  # Magellanic: outside both
        ("sgp_wrap", 0.0, 40.0, 100, 110, False),                                                 # |b| < 30 (outside both); its cone crosses RA = 0 / 360
        ("gc_nofile", 200.0, 40.0, 0, 0, False)]
    pair = tmp_path / "d3"
    for name, ra, dec, n3, n4, _ in spec:
        if name == "gc_nofile":
            continue
        for rel, n, dd in (("dr3", n3, dups3.get(name, [])), ("dr4", n4, dups.get(name, []))):
            nb = n - len(dd)
            k = np.arange(nb)
            ras = (ra + 0.001 * (k - nb // 2)) % 360.0
            decs = np.full(nb, dec)
            ids = 10_000 + k
            if dd:  # a partner 50 mas to the west of each listed row, with a larger source_id
                ras = np.concatenate([ras, (ras[dd] - 0.05 / 3600.0 / np.cos(np.radians(dec))) % 360.0])
                decs = np.concatenate([decs, decs[dd]])
                ids = np.concatenate([ids, 10_000_000 + np.asarray(dd)])
            d = pair / name / rel
            d.mkdir(parents=True)
            pd.DataFrame({"source_id": ids, "ra": ras, "dec": decs, "phot_g_mean_mag": np.full(n, 15.0)}).to_csv(d / "gaia_dr3_ra1.csv", index=False)
    regions = pd.DataFrame([{"name": n, "ra": ra, "dec": dec, "r": 6.0} for n, ra, dec, *_ in spec])
    stored = pd.DataFrame([{"name": n, "r_arcmin": 6.0, "gaia_dr3_rows_stored_2026_10_24": n3, "magellanic": n.startswith("lmc"), "criterion3_field": c3} for n, _, _, n3, _, c3 in spec])
    regions.to_csv(tmp_path / "regions.csv", index=False)
    stored.to_csv(tmp_path / "stored.csv", index=False)
    out = tmp_path / "out"
    out.mkdir()
    import argparse
    args = argparse.Namespace(d3=pair, regions=tmp_path / "regions.csv", stored=tmp_path / "stored.csv", out=out)
    if state:  # ADDENDUM 5e supplement 4: density needs the state of the cones (as the real d3 store has it); state=None leaves it out for the test of that stop
        _density_state(args, split_in_chunks=(state == "chunks"))
    return args, out


def test_density_command_keeps_the_decision_and_adds_the_report_only_rows_and_the_gc_quantiles(tmp_path, monkeypatch):
    args, out = _density_inputs(tmp_path, monkeypatch)
    res = F.cmd_density(args)
    pops = res["populations"]
    # (1) the decision populations carry a value and a rule as before; the sensitivity ones do not
    assert set(pops) == {"p130", "p104", "p130_no_gc", "p104_no_gc"}
    for k in ("p104", "p130"):
        assert "value" in pops[k] and "rule" in pops[k] and "breakdown" in pops[k]
    for k in ("p104_no_gc", "p130_no_gc"):
        assert pops[k]["report_only"] is True and "value" not in pops[k] and "rule" not in pops[k]
    # (2) R by hand: p104 ratios 1.0 1.05 1.1 1.2 1.2 1.3 3.0 -> 1.2; without gc_a, gc_b -> 1.1; p130 adds 1.5 and 5.0 -> 1.2; without the three gc_* -> (1.1 + 1.2) / 2
    assert (pops["p104"]["n"], pops["p104"]["R"]) == (7, pytest.approx(1.2))
    assert (pops["p104_no_gc"]["n"], pops["p104_no_gc"]["R"]) == (5, pytest.approx(1.1))
    assert (pops["p130"]["n"], pops["p130"]["R"]) == (9, pytest.approx(1.2))
    assert (pops["p130_no_gc"]["n"], pops["p130_no_gc"]["R"]) == (6, pytest.approx(1.15))
    # (3) the decision rows are exactly what density_ratio + density_value give on the p104 regions (nothing of 5e leaks into them)
    t = pd.read_csv(out / "density_regions.csv")
    s = t[t["in_p104"] & t["rho3"].notna() & t["rho4"].notna()]   # the command filters regions without both densities before it counts
    r = F.density_ratio(s["rho3"], s["rho4"])
    assert {k: pops["p104"][k] for k in r} == r and pops["p104"]["value"] == F.density_value(r)["value"]
    # (4) the gc_* quantiles: members are compared with the distribution as it is (gc_* included); gc_out is outside and only compared
    gc = {g["name"]: g for g in res["gc_regions"]}
    assert set(gc) == {"gc_a", "gc_b", "gc_c", "gc_out", "gc_nofile"}
    assert (gc["gc_a"]["in_p104"], gc["gc_a"]["in_p130"], gc["gc_c"]["in_p104"], gc["gc_c"]["in_p130"], gc["gc_out"]["in_p130"]) == (True, True, False, True, False)
    assert gc["gc_a"]["q_p104"] == pytest.approx(6.5 / 7) and gc["gc_b"]["q_p104"] == pytest.approx(5.5 / 7)   # members tie with themselves: half a rank
    assert gc["gc_a"]["q_p130"] == pytest.approx(7.5 / 9) and gc["gc_b"]["q_p130"] == pytest.approx(5.5 / 9) and gc["gc_c"]["q_p130"] == pytest.approx(8.5 / 9)
    assert gc["gc_c"]["q_p104"] == 1.0 and gc["gc_out"]["q_p104"] == 1.0 and gc["gc_out"]["ratio"] == pytest.approx(12.0)
    # (5) a region without a file is listed with its reason, never guessed
    assert gc["gc_nofile"]["ratio"] is None and gc["gc_nofile"]["q_p104"] is None and "missing" in gc["gc_nofile"]["dropped"]
    sm = res["gc_summary"]
    assert (sm["n_gc"], sm["n_in_p130"], sm["n_in_p104"], sm["n_without_ratio"]) == (5, 4, 3, 1)   # membership is by coordinates: gc_nofile is in both populations but has no ratio, and is counted as such
    assert sm["median_q_p104_of_gc_in_p104"] == pytest.approx(6 / 7)
    # (6) every region has its ratio and quantile in the table; the non-gc regions are there too
    assert {"ratio", "is_gc", "in_p104", "in_p130", "q_p104", "q_p130"} <= set(t.columns) and int(t["is_gc"].sum()) == 5


# --- ADDENDUM 5e supplement 2: N4 (120 mas pairs) read by `density` -------------------------------------------------------------------------------------------------
def test_close_pairs_are_found_across_ra_zero_and_by_the_chord_not_a_projection_around_the_mean_ra():
    ra = np.array([359.999995, 0.000005, 0.5])  # 20 mas apart across the wrap, the third source far away
    dec = np.array([0.0, 0.0, 0.0])
    assert F.close_pairs(ra, dec).tolist() == [[0, 1]]
    assert F.duplicate_pair_ids(ra, dec, np.array([7, 5, 9])).tolist() == [7]       # the larger id of the pair across the wrap
    assert F.close_pairs(np.array([10.0, 10.0 + 0.2 / 3600]), np.array([0.0, 0.0])).tolist() == []   # 200 mas: not a pair
    assert len(F.close_pairs(np.array([1.0]), np.array([1.0]))) == 0


def test_duplicate_summary_counts_each_pair_once_and_recomputes_s2_without_the_larger_id(monkeypatch):
    monkeypatch.setattr(F, "local_density_s2", lambda ra, dec, g: float(len(ra)))
    ra = np.array([10.0, 10.0 + 0.05 / 3600, 10.0 + 0.10 / 3600, 20.0, 20.0 + 1.0 / 3600])  # a chain of three (0-1, 1-2; 0-2 is 100 mas: also a pair) and one wide pair
    df = pd.DataFrame({"source_id": [5, 3, 4, 8, 9], "ra": ra, "dec": 0.0, "phot_g_mean_mag": 15.0})
    r = F.duplicate_summary(df)
    assert r["pairs"] == 3 and r["n_unusable"] == 0 and r["reason"] is None          # (0,1), (1,2), (0,2); the 1 arcsec pair is beyond 120 mas
    assert r["s2_without"] == 3.0                                                       # ids 5 and 4 are the larger ones of their pairs: 5 sources - 2 dropped
    assert F.duplicate_summary(df, s2_without=False)["s2_without"] is None
    lone = F.duplicate_summary(df.iloc[[3, 4]])
    assert lone["pairs"] == 0 and lone["s2_without"] is None                            # nothing to drop: no second S2
    bad = F.duplicate_summary(df.drop(columns=["source_id"]))
    assert bad["pairs"] is None and "source_id" in bad["reason"]                         # a missing column is said, never guessed
    holes = df.copy()
    holes.loc[1, "ra"] = np.nan
    assert F.duplicate_summary(holes)["n_unusable"] == 1


def test_density_command_reports_the_duplicate_pairs_the_s2_ratio_and_the_label_per_region_and_population(tmp_path, monkeypatch):
    dups = {"des_1": [0, 1, 2], "des_2": [0, 1, 2], "des_4": [0, 1, 2, 3, 4], "des_5": [0, 1], "gc_a": [0, 1, 2], "gc_c": [0], "sgp_wrap": [54]}
    args, out = _density_inputs(tmp_path, monkeypatch, dups=dups, dups3={"des_1": [0]})
    res = F.cmd_density(args)
    t = pd.read_csv(out / "density_regions.csv").set_index("name")
    # per region, by hand: pairs = listed rows; S2 without = rows - pairs; ratio = rows / (rows - pairs); the wrap region's pair straddles RA = 0
    assert t.loc["des_1", "dup_pairs_dr4"] == 3 and t.loc["des_1", "dup_ratio"] == pytest.approx(110 / 107)
    assert t.loc["des_4", "dup_pairs_dr4"] == 5 and t.loc["des_4", "dup_ratio"] == pytest.approx(210 / 205)
    assert t.loc["sgp_wrap", "dup_pairs_dr4"] == 1 and t.loc["sgp_wrap", "dup_ratio"] == pytest.approx(110 / 109)
    assert t.loc["des_3", "dup_pairs_dr4"] == 0 and t.loc["des_3", "dup_ratio"] == pytest.approx(1.0)
    assert t.loc["des_1", "dup_pairs_dr3"] == 1 and t.loc["des_2", "dup_pairs_dr3"] == 0          # the DR3 count is a reference, and it is its own table
    assert np.isnan(t.loc["gc_nofile", "dup_pairs_dr4"]) and np.isnan(t.loc["gc_nofile", "dup_ratio"])
    # populations: the label is the median of the region ratios, 1 % from one
    d = res["duplicates"]["populations"]
    r104 = sorted([110 / 107, 120 / 117, 1.0, 210 / 205, 60 / 58, 300 / 297, 1.0])               # p104 = des_1..5, gc_a, gc_b
    assert d["p104"]["median_ratio"] == pytest.approx(r104[3]) and d["p104"]["duplicate_influence"] is True and d["p104"]["n"] == 7
    assert d["p104"]["pairs_dr4_total"] == 16 and d["p104"]["pairs_dr4_median"] == 3.0 and d["p104"]["pairs_dr3_total"] == 1
    assert d["p104_no_gc"]["median_ratio"] == pytest.approx(sorted([110 / 107, 120 / 117, 1.0, 210 / 205, 60 / 58])[2]) and d["p104_no_gc"]["pairs_dr4_total"] == 13
    r130 = sorted(r104 + [500 / 499, 1.0])                                                          # p130 adds gc_c and des_c3
    assert d["p130"]["median_ratio"] == pytest.approx(r130[4]) and d["p130"]["n"] == 9
    assert all(v["report_only"] is True for v in d.values()) and "120 mas" in res["duplicates"]["note"]
    # the same table as the gc_* flag: the gc_* regions carry their pairs and ratio
    gc = {g["name"]: g for g in res["gc_regions"]}
    assert gc["gc_a"]["dup_pairs_dr4"] == 3 and gc["gc_a"]["dup_ratio"] == pytest.approx(300 / 297) and gc["gc_b"]["dup_pairs_dr4"] == 0
    assert gc["gc_nofile"]["dup_pairs_dr4"] is None and gc["gc_nofile"]["dup_ratio"] is None
    # nothing of N4 touches the decision rows: the values are those of the run without any duplicate
    args0, _ = _density_inputs(tmp_path / "again", monkeypatch)
    res0 = F.cmd_density(args0)
    for k in ("p104", "p130"):
        assert {x: res["populations"][k][x] for x in ("n", "R", "ci_lo", "ci_hi", "value", "rule")} == {x: res0["populations"][k][x] for x in ("n", "R", "ci_lo", "ci_hi", "value", "rule")}


def test_density_command_without_any_pair_says_no_duplicate_influence(tmp_path, monkeypatch):
    args, out = _density_inputs(tmp_path, monkeypatch)
    res = F.cmd_density(args)
    d = res["duplicates"]["populations"]
    assert d["p104"]["median_ratio"] == pytest.approx(1.0) and d["p104"]["duplicate_influence"] is False and d["p104"]["pairs_dr4_total"] == 0
    assert d["p130_no_gc"]["duplicate_influence"] is False


# --- ADDENDUM 5e supplement 3: `density` compares the rows of every DR3 / DR4 base file with the state record (as sigma and ruwe do) ------------------------------------------
def _density_state(args, split_in_chunks=False):
    """The state record of every cone of the synthetic D3 folder as ``collect_gaia_pair.py`` writes it: rows = the rows of the file that is there (so every record agrees with its file)."""
    st = {}
    for d in sorted(args.d3.iterdir()):
        r3, r4 = len(pd.read_csv(d / "dr3" / "gaia_dr3_ra1.csv")), len(pd.read_csv(d / "dr4" / "gaia_dr3_ra1.csv"))
        e = _state_entry(r4)
        e["DR3"]["rows"] = r3
        st[d.name] = e
    if split_in_chunks:
        names = sorted(st)
        _write_state(args.d3, {n: st[n] for n in names[:6]}, "d3-00.collection_state.json")
        _write_state(args.d3, {n: st[n] for n in names[6:]}, "d3-01.collection_state.json")
    else:
        _write_state(args.d3, st)
    return st


def _rewrite_state(args, name, edit):
    for f in F.pair_state_files(args.d3):
        doc = json.loads(f.read_text())
        if name in doc["regions"]:
            edit(doc["regions"][name])
            f.write_text(json.dumps(doc))
            return
    raise AssertionError(name)


def test_density_counts_the_base_rows_it_checked_and_lists_the_cones_whose_state_has_no_row_count(tmp_path, monkeypatch):
    args, out = _density_inputs(tmp_path, monkeypatch, state="chunks")  # the per-chunk files of the workflow, not one merged file
    plain = F.cmd_density(args)
    b = plain["base_rows_5d"]
    assert b["state_files"] == ["d3-00.collection_state.json", "d3-01.collection_state.json"]
    assert b["base_rows_checked"] == {"DR3": 12, "DR4": 12} and b["base_rows_unchecked"] == {"DR3": [], "DR4": []}   # gc_nofile has no file: it is in neither count, it is in `dropped`
    def no_dr4_rows(e):
        del e["DR4"]["rows"]
    def no_dr3_rows(e):
        e["DR3"]["rows"] = None
    _rewrite_state(args, "des_2", no_dr4_rows)
    _rewrite_state(args, "des_4", no_dr3_rows)
    r = F.cmd_density(args)["base_rows_5d"]
    assert r["base_rows_unchecked"] == {"DR3": ["des_4"], "DR4": ["des_2"]} and r["base_rows_checked"] == {"DR3": 11, "DR4": 11}
    # the check changes no value: the decision rows are those of the run before it
    assert {k: F.cmd_density(args)["populations"][k]["R"] for k in ("p104", "p130")} == {k: plain["populations"][k]["R"] for k in ("p104", "p130")}


def test_density_stops_on_any_base_row_mismatch_listing_all_of_them_and_computes_nothing_for_a_damaged_cone(tmp_path, monkeypatch):
    args, out = _density_inputs(tmp_path, monkeypatch)
    _shorten(args.d3 / "des_1" / "dr4" / "gaia_dr3_ra1.csv")             # one DR4 row lost
    _shorten(args.d3 / "gc_a" / "dr3" / "gaia_dr3_ra1.csv", drop=-1)     # one DR3 row too many
    seen = []
    monkeypatch.setattr(F, "local_density_s2", lambda ra, dec, g: seen.append(round(float(np.asarray(ra)[0]))) or float(len(ra)))
    with pytest.raises(SystemExit) as ei:
        F.cmd_density(args)
    msg = str(ei.value)
    assert "des_1 DR4: the file has 109 rows, the state says 110" in msg and "gc_a DR3: the file has 101 rows, the state says 100" in msg and "no value is computed" in msg
    assert not (out / "density_regions.csv").exists()                     # nothing is written
    assert 190 not in seen and 195 not in seen and 191 in seen            # no S2 on a damaged cone (RA 190 = des_1, 195 = gc_a); the others were read as usual


def test_density_without_any_state_file_stops_before_reading_anything(tmp_path, monkeypatch):
    """ADDENDUM 5e supplement 4 (evaluation session 00:05Z): d3 carries the C11 decision and its store has the per-chunk state files, so no state file at all is a wrong input, not something to pass quietly."""
    args, out = _density_inputs(tmp_path, monkeypatch, state=None)
    seen = []
    monkeypatch.setattr(F, "local_density_s2", lambda ra, dec, g: seen.append(1) or float(len(ra)))
    with pytest.raises(SystemExit, match="collection_state.json"):
        F.cmd_density(args)
    assert seen == [] and not (out / "density_regions.csv").exists()      # nothing was read or computed
    _density_state(args)                                                    # the same folder with its state runs
    assert F.cmd_density(args)["base_rows_5d"]["base_rows_checked"] == {"DR3": 12, "DR4": 12}


# --- 3.2 ---------------------------------------------------------------------------------------------------------------------------------------------------------
def _cstar_cones(rng, n_cones=12, per_cone=900, shape="flat_then_rise", names=None):
    """Isolated clean stars per cone whose C* scatter follows a chosen sigma(G); C* ~ N(0.02, sigma(G))."""
    def sigma(g):
        if shape == "flat_then_rise":
            return 0.006 + 0.0000025 * np.exp(0.9 * (g - 11.0))
        return 0.02 + 0.001 * g
    out = {}
    for i in range(n_cones):
        g = rng.uniform(11.0, 20.4, per_cone)
        out[(names or [f"c{j}" for j in range(n_cones)])[i]] = pd.DataFrame({"G": g, "cstar": 0.02 + rng.normal(0, 1, per_cone) * sigma(g)})
    return out


def test_every_candidate_shape_fits_and_predicts_positive_sigma():
    cones = _cstar_cones(np.random.default_rng(1))
    bins = F.DG.scatter_bins(pd.concat(cones.values(), ignore_index=True))
    for shape in F.SHAPES:
        fit = F.fit_shape(bins, shape)
        pred = fit["predict"](np.array([11.0, 15.0, 19.0, 25.0, 5.0]))
        assert np.all(np.isfinite(pred)) and np.all(pred > 0)
    f3 = F.fit_shape(bins, "F3")
    t = bins[bins.counted]
    assert f3["predict"](np.array([5.0, 30.0])) == pytest.approx([float(t.sigma.iloc[0]), float(t.sigma.iloc[-1])])  # held at the end values outside the fit range


def test_cv_selection_prefers_the_simpler_shape_within_tolerance_and_is_order_free():
    cones = _cstar_cones(np.random.default_rng(2))
    r1 = F.cv_select(cones)
    shuffled = dict(reversed(list(cones.items())))
    r2 = F.cv_select(shuffled)
    assert r1["chosen"] == r2["chosen"] and r1["chosen"] in ("F1", "F2", "F3")
    t = r1["table"].set_index("shape")
    near = t[t.cv_rms < t.cv_rms.min() + F.CV_TIE]
    if r1["chosen"] == "F3":  # F3 has the most parameters: it can win only when it is the sole candidate within the tolerance
        assert list(near.index) == ["F3"]
    assert t.loc["F1", "n_params"] == 3 and t.loc["F2", "n_params"] == 3 and t.loc["F3", "n_params"] > 3


def test_cone_folds_do_not_depend_on_the_order_and_cover_all_folds():
    names = [f"cone_{i}" for i in range(12)]
    a, b = F.cone_folds(names), F.cone_folds(list(reversed(names)))
    assert a == b and set(a.values()) == set(range(6)) and all(list(a.values()).count(k) == 2 for k in range(6))


def test_adoption_passes_a_good_fit_and_rejects_a_wrong_scatter_model():
    rng = np.random.default_rng(3)
    a_cones = _cstar_cones(rng, 12)
    b_stars = pd.concat(_cstar_cones(rng, 12).values(), ignore_index=True)
    fit = F.fit_shape(F.DG.scatter_bins(pd.concat(a_cones.values(), ignore_index=True)), "F2")
    good = F.adopt_sigma(fit, b_stars, dr3_reference=0.98)
    assert good["a_ok"] and good["share_1sigma"] == pytest.approx(0.68, abs=0.05) and good["share_3sigma"] > 0.98
    wide = {**fit, "predict": lambda g: 5.0 * np.asarray(fit["predict"](g), dtype=float)}  # five times too wide
    bad = F.adopt_sigma(wide, b_stars, dr3_reference=0.98)
    assert bad["adopted"] is False and bad["a_ok"] is False and "DR4 C* stays off" in bad["reason"]


def test_adoption_rejects_a_three_sigma_share_below_the_dr3_reference():
    """3 % of the B stars sit far out: the 1-sigma share stays in its band but the 3-sigma share (0.97) is more than 0.01 below the DR3 reference."""
    rng = np.random.default_rng(4)
    stars = pd.concat(_cstar_cones(rng, 12).values(), ignore_index=True)
    fit = F.fit_shape(F.DG.scatter_bins(stars), "F2")
    out = stars.copy()
    out.loc[rng.random(len(out)) < 0.03, "cstar"] += 0.5
    r = F.adopt_sigma(fit, out, dr3_reference=0.9999)
    assert r["share_3sigma"] < 0.9999 - F.ADOPT_3SIGMA_MARGIN and F.ADOPT_1SIGMA[0] <= r["share_1sigma"] <= F.ADOPT_1SIGMA[1]
    assert r["b_ok"] is False and r["adopted"] is False and "share rule fails" in r["reason"]


def test_dr3_reference_uses_the_riello_locus_and_eq18():
    rng = np.random.default_rng(5)
    frames = []
    for i in range(8):
        n = 600
        g = rng.uniform(11.0, 20.4, n)
        bprp = rng.uniform(0.6, 2.5, n)
        import gaia_assumptions as GA
        ga = GA.for_release("DR3")
        locus = np.array([ga.cstar_correction(x) for x in bprp])
        c = rng.normal(0, 1, n) * ga.cstar_scatter(g)
        frames.append(pd.DataFrame({"ra": 10 + rng.uniform(0, 0.1, n) + i, "dec": 10 + rng.uniform(0, 0.1, n), "phot_g_mean_mag": g, "ruwe": 1.0,
                                    "astrometry_origin": "", "bp_rp": bprp, "phot_bp_rp_excess_factor": locus + c}))
    r = F.dr3_reference_share(frames)
    assert r["share_1sigma"] == pytest.approx(0.68, abs=0.05) and r["share_3sigma"] > 0.98 and r["n_stars"] > 1000


# --- 3.3 ---------------------------------------------------------------------------------------------------------------------------------------------------------
def _ruwe_cone(rng, p3, p4, n=2000):
    d3 = pd.DataFrame({"phot_g_mean_mag": rng.uniform(12, 18, n), "ruwe": np.where(rng.random(n) < p3, 2.0, 1.0)})
    d4 = pd.DataFrame({"phot_g_mean_mag": rng.uniform(12, 18, n), "ruwe": np.where(rng.random(n) < p4, 1.3, 1.0)})
    return d3, d4


def test_ruwe_check_passes_when_the_shares_agree_and_fails_when_they_differ():
    rng = np.random.default_rng(6)
    ok = F.ruwe_share_difference([_ruwe_cone(rng, 0.08, 0.08) for _ in range(30)])
    assert ok["passes"] and abs(ok["difference"]) < 0.01
    off = F.ruwe_share_difference([_ruwe_cone(rng, 0.08, 0.12) for _ in range(30)])
    assert off["passes"] is False and off["difference"] == pytest.approx(0.04, abs=0.01)


def test_ruwe_only_counts_g_le_18_sources_with_a_ruwe_and_uses_the_two_thresholds():
    d3 = pd.DataFrame({"phot_g_mean_mag": [15.0, 15.0, 19.0, 15.0], "ruwe": [1.5, 1.3, 9.0, np.nan]})
    d4 = pd.DataFrame({"phot_g_mean_mag": [15.0, 15.0, 19.0, 15.0], "ruwe": [1.2, 1.1, 9.0, np.nan]})
    r = F.ruwe_share_difference([(d3, d4)], n_boot=10)
    assert r["share_dr3"] == pytest.approx(0.5) and r["share_dr4"] == pytest.approx(0.5)  # 1.5 > 1.4 ; 1.2 > 1.158488


def test_ruwe_nss_positives_below_thirty_are_insufficient():
    df = pd.DataFrame({"phot_g_mean_mag": [15.0] * 10, "ruwe": [1.3] * 10, "astrometry_origin": ["nss_two_body_orbit"] * 10})
    r = F.ruwe_nss_positives(df)
    assert r["n_positives_with_ruwe"] == 10 and r["insufficient"] is True and r["share_above"] == 1.0


def test_ruwe_nss_positives_without_any_ruwe_are_zero_not_the_number_of_nss_rows():
    """The 2026-12-07 finding: every NSS-origin source of the DR4 file has a null RUWE; the filter kept nothing and pandas returned one row per NSS source (994 'positives')."""
    df = pd.DataFrame({"phot_g_mean_mag": [15.0] * 40 + [15.0] * 5, "ruwe": [np.nan] * 40 + [1.0] * 5, "astrometry_origin": ["nss_two_body_orbit"] * 40 + ["all_source_astrometry"] * 5})
    r = F.ruwe_nss_positives(df)
    assert r["n_positives_with_ruwe"] == 0 and r["insufficient"] is True and np.isnan(r["share_above"])
    assert r["filter_rows"] == {"nss_origin_rows_in": 40, "with_g_le_18": 40, "kept_by_filter": 0, "kept_by_mask": 0}
    some = df.copy()
    some.loc[:3, "ruwe"] = 1.3  # four NSS sources do have a RUWE
    r = F.ruwe_nss_positives(some)
    assert r["n_positives_with_ruwe"] == 4 and r["filter_rows"]["kept_by_filter"] == r["filter_rows"]["kept_by_mask"] == 4 and r["share_above"] == 1.0


def test_ruwe_share_difference_reports_the_rows_in_and_kept_and_a_cone_with_no_kept_row_changes_nothing():
    d3 = pd.DataFrame({"phot_g_mean_mag": [15.0, 15.0, 15.0], "ruwe": [1.5, 1.0, 1.0]})
    d4 = pd.DataFrame({"phot_g_mean_mag": [15.0, 15.0, 15.0], "ruwe": [1.2, 1.0, 1.0]})
    dead3 = pd.DataFrame({"phot_g_mean_mag": [15.0, 16.0], "ruwe": [np.nan, np.nan]})  # a cone whose DR3 side has no RUWE at all
    dead4 = pd.DataFrame({"phot_g_mean_mag": [15.0, 16.0, 17.0], "ruwe": [np.nan] * 3})
    alone = F.ruwe_share_difference([(d3, d4)], n_boot=10)
    both = F.ruwe_share_difference([(d3, d4), (dead3, dead4)], n_boot=10)
    for k in ("share_dr3", "share_dr4", "difference"):
        assert both[k] == alone[k]  # the dead cone adds no source to any share
    f = both["filter_rows"]
    assert f == {"dr3_rows_in": 5, "dr3_kept_by_filter": 3, "dr3_kept_by_mask": 3, "dr4_rows_in": 6, "dr4_kept_by_filter": 3, "dr4_kept_by_mask": 3,
                 "n_cones_without_a_kept_row": {"dr3": 1, "dr4": 1}}


# --- 3.4 ---------------------------------------------------------------------------------------------------------------------------------------------------------
def _crf(rng, n, w=1.25, g=None):
    g = rng.uniform(15.0, 20.9, n) if g is None else g
    err = rng.uniform(0.05, 0.3, n)
    return pd.DataFrame({"phot_g_mean_mag": g, "pmra": rng.normal(0, w, n) * err, "pmra_error": err, "pmdec": rng.normal(0, w, n) * err, "pmdec_error": err})


def test_crf_error_scale_rounds_to_0p05_with_a_floor_of_one():
    rng = np.random.default_rng(8)
    r = F.crf_error_scale(_crf(rng, 6000, w=1.23))
    assert r["value"] in (1.2, 1.25) and not r["grade_dependent"]
    lowv = F.crf_error_scale(_crf(rng, 6000, w=0.9))
    assert lowv["value"] == 1.0  # the floor
    assert np.isfinite(r["w_pmra"]) and r["n"] == 6000


def test_crf_error_scale_gives_no_value_below_200_objects_and_flags_grade_dependence():
    rng = np.random.default_rng(9)
    assert F.crf_error_scale(_crf(rng, 150))["value"] is None
    a, b = _crf(rng, 4000, w=1.1, g=rng.uniform(15, 18, 4000)), _crf(rng, 4000, w=1.6, g=rng.uniform(19, 20.9, 4000))
    r = F.crf_error_scale(pd.concat([a, b], ignore_index=True))
    assert r["grade_dependent"] is True and "evaluation session" in r["reason"]
    assert any(v["n"] < F.CRF_MIN_N and not v["judged"] for v in F.crf_error_scale(_crf(rng, 300, g=np.full(300, 16.0)))["bins"].values())


def test_crf_error_scale_sums_only_the_objects_with_g_below_21_and_counts_the_rest():
    """Reading R5 (evaluation-session ruling): PREREG 3.4 'sum w' is the sum for G < 21, every origin; G >= 21 (21.0 itself too) and a missing G are counted, not used."""
    rng = np.random.default_rng(10)
    a = _crf(rng, 5000, w=1.2)
    b = _crf(rng, 3000, w=3.0, g=rng.uniform(21.0, 21.9, 3000))
    b.loc[0, "phot_g_mean_mag"] = 21.0
    c = _crf(rng, 400, w=3.0)
    c["phot_g_mean_mag"] = np.nan
    r = F.crf_error_scale(pd.concat([a, b, c], ignore_index=True))
    assert r["n"] == 5000 and r["n_g_ge_21"] == 3000 and r["n_g_missing"] == 400 and r["n_rows"] == 8400 and r["n_pm_not_finite"] == 0
    assert r["value"] in (1.2, 1.25) and not r["grade_dependent"]  # the width-3 objects beyond G = 21 do not enter
    assert F.crf_error_scale(a.drop(columns="phot_g_mean_mag"))["value"] is None  # no G column: nothing counts, nothing is guessed


def test_width_is_half_the_16_84_range():
    x = np.concatenate([np.full(84, 0.0), np.full(8, -1.0), np.full(8, 1.0)])
    assert F.width_p16_p84(np.random.default_rng(1).normal(0, 2.0, 200000)) == pytest.approx(2.0, abs=0.03)
    assert F.width_p16_p84(x) >= 0.0 and np.isnan(F.width_p16_p84([np.nan]))


def _c8_frames(n_zero=1000, n_star=300, dr3_spur=20, dr4_spur=20, spur_pm=1.5, spur_flag_dr4=False, star_pm=5.0, star_flag_dr4_true=0, err=0.1):
    """Aligned DR4 / DR3 frames of the SAME objects: ``n_zero`` zero-motion QSOs of which the first ``spur`` carry a spurious proper motion of ``spur_pm`` mas/yr in pmra, then ``n_star`` stars with a true motion of ``star_pm``.
    Everything is deterministic (no noise): a spurious motion is spur_pm/err sigma at k = 1; ``star_flag_dr4_true`` stars (the first ones) are flagged unreliable in DR4 only."""
    def frame(spur, flag_true):
        pmra = np.zeros(n_zero + n_star)
        pmra[:spur] = spur_pm
        pmra[n_zero:] = star_pm
        flag = np.array(["False"] * (n_zero + n_star), dtype=object)
        if spur_flag_dr4 and flag_true is not None:
            flag[:spur] = "True"
        if star_flag_dr4_true and flag_true is not None:
            flag[n_zero:n_zero + star_flag_dr4_true] = "True"
        return pd.DataFrame({"pmra": pmra, "pmra_error": err, "pmdec": 0.0, "pmdec_error": err, "parallax": 0.0, "parallax_error": 1.0, "unreliable_astrometry": flag,
                             "phot_g_mean_mag": 18.0})
    tc = np.array(["QSO"] * n_zero + ["STAR"] * n_star)
    return frame(dr4_spur, True), frame(dr3_spur, None), tc


def test_choose_c8_takes_the_gate_alone_when_both_conditions_hold():
    d4, d3, tc = _c8_frames(dr4_spur=40, spur_flag_dr4=True)  # the DR4 spurious motions are all flagged; DR3 has 20 of them
    r = F.choose_c8(d4, d3, tc, k=2.0, shift4=0.0, shift3=0.0)
    first = r["table"].iloc[0]
    assert r["chosen"] == "0: gate" and r["floor"] == 0.0 and first["f4"] == 0.0 and first["retention"] == pytest.approx(1.0)
    assert r["f3"] == pytest.approx(0.02) and r["n_f3_triggers"] == 20 and r["n_dr3_star_triggers"] == 300


def test_choose_c8_goes_to_gate_plus_k_when_the_gate_alone_leaves_f4_too_high():
    d4, d3, tc = _c8_frames(dr4_spur=40, dr3_spur=20, spur_pm=1.5)  # 40 unflagged spurious motions of 15 sigma in DR4, 20 in DR3
    r = F.choose_c8(d4, d3, tc, k=2.0, shift4=0.0, shift3=0.0)
    t = r["table"].set_index("candidate")
    assert t.loc["0: gate", "f4"] == pytest.approx(0.04) and not t.loc["0: gate", "meets_f4"] and t.loc["0: gate", "meets_retention"]
    assert r["chosen"] == "0+1: gate + k" and t.loc["0+1: gate + k", "f4"] == 0.0 and t.loc["0+1: gate + k", "retention"] == pytest.approx(1.0)


def test_choose_c8_walks_the_floors_from_small_to_large_and_stops_at_the_first_that_meets_both():
    d4, d3, tc = _c8_frames(dr4_spur=40, dr3_spur=20, spur_pm=3.0)  # 30 sigma at k = 1, 20 sigma at k = 1.5: only a floor of 0.3 mas/yr brings them under 10 sigma
    r = F.choose_c8(d4, d3, tc, k=1.5, shift4=0.0, shift3=0.0)
    t = r["table"]
    gate_floor = t[t.candidate.str.startswith("0+1+floor")]
    assert gate_floor["floor"].tolist() == list(F.PM_FLOORS) and gate_floor["floor"].is_monotonic_increasing
    assert r["chosen"] == "0+1+floor 0.3: gate + k + floor" and r["floor"] == 0.3
    assert not gate_floor[gate_floor.floor < 0.3]["meets_both"].any()  # nothing smaller meets
    assert t.candidate.tolist().index("0+1: gate + k") < t.candidate.tolist().index(r["chosen"]) < t.candidate.tolist().index("1: k")  # the stated order


def test_choose_c8_retention_is_measured_against_dr3_triggers_of_the_same_stars():
    """Half of the stars are flagged unreliable in DR4 only: every gated candidate keeps 50 % of the DR3 star triggers and fails; the first ungated candidate (k alone) wins."""
    d4, d3, tc = _c8_frames(dr4_spur=20, dr3_spur=20, spur_pm=1.5, star_flag_dr4_true=150)
    r = F.choose_c8(d4, d3, tc, k=2.0, shift4=0.0, shift3=0.0)
    t = r["table"].set_index("candidate")
    assert t.loc["0: gate", "retention"] == pytest.approx(0.5) and t.loc["0: gate", "meets_f4"] and not t.loc["0: gate", "meets_both"]
    assert r["chosen"] == "1: k" and t.loc["1: k", "retention"] == pytest.approx(1.0)
    assert not t[t.index.str.startswith("0")]["meets_both"].any()


def test_choose_c8_reports_no_candidate_with_the_whole_f4_retention_table():
    """Stars with a weak motion (15 sigma) lose their trigger as soon as k = 2 tames the spurious motions (also 15 sigma): no candidate meets both."""
    d4, d3, tc = _c8_frames(dr4_spur=40, dr3_spur=20, spur_pm=1.5, star_pm=1.5)
    r = F.choose_c8(d4, d3, tc, k=2.0, shift4=0.0, shift3=0.0)
    assert r["chosen"] is None and r["floor"] is None and "no candidate" in r["reason"]
    assert {"candidate", "f4", "retention", "meets_f4", "meets_retention"} <= set(r["table"].columns) and len(r["table"]) == 2 + 2 * len(F.PM_FLOORS) + 1
    assert not r["table"]["meets_both"].any()


def test_choose_c8_with_few_dr3_triggers_reports_the_exact_interval_and_tries_no_floor():
    d4, d3, tc = _c8_frames(dr4_spur=30, dr3_spur=5, spur_pm=1.5)  # 5 DR3 triggers < 10
    r = F.choose_c8(d4, d3, tc, k=1.0, shift4=0.0, shift3=0.0)
    assert r["n_f3_triggers"] == 5 and len(r["f3_exact_interval"]) == 2 and r["f3_exact_interval"][0] < 0.005 < r["f3_exact_interval"][1]
    assert not r["table"].candidate.str.contains("floor").any() and len(r["table"]) == 3  # 0, 0+1, 1
    assert r["chosen"] is None and "no floor candidate" in r["note"]


def test_c8_supplement_splits_the_significance_condition_into_proper_motion_parallax_10_and_parallax_15():
    """Reading R6 supplementary report: the same candidates and objects, the condition split three ways; the main table is untouched and the supplement judges nothing."""
    d4, d3, tc = _c8_frames(dr4_spur=0, dr3_spur=0)
    d4.loc[0:9, "parallax"] = 12.0  # 12 sigma: parallax >= 10 yes, >= 15 no
    d4.loc[10:14, "parallax"] = 20.0  # both
    d4.loc[15:17, "pmra"] = 1.5  # 15 sigma of proper motion at k = 1
    r = F.choose_c8(d4, d3, tc, k=1.0, shift4=0.0, shift3=0.0)
    s = F.c8_supplement(d4, d3, tc, r["table"], shift4=0.0, shift3=0.0)
    assert r["table"].iloc[0]["n_trigger"] == 18  # the main reading: proper motion OR parallax >= 10 sigma
    row = lambda v: s[(s.variant == v) & (s.candidate == "0: gate")].iloc[0]
    assert row("a_pm_10").n_trigger == 3 and row("b_plx_10").n_trigger == 15 and row("c_plx_15").n_trigger == 5
    assert row("a_pm_10").star_triggers == 300 and row("a_pm_10").retention == pytest.approx(1.0)  # the stars move by 50 sigma
    assert row("b_plx_10").star_triggers_dr3 == 0 and np.isnan(row("b_plx_10").retention)  # no parallax among the stars: no ratio
    assert set(s.variant) == {"a_pm_10", "b_plx_10", "c_plx_15"} and len(s) == 3 * len(r["table"])
    assert not any(c.startswith("meets") for c in s.columns) and row("a_pm_10").f3 == 0.0


# --- 3.5 ---------------------------------------------------------------------------------------------------------------------------------------------------------
def _plx(rng, n, bias_mean=-0.04, resid=0.0, null_frac=0.0):
    err = rng.uniform(0.05, 0.4, n)
    bias = np.full(n, bias_mean)
    plx = -bias + resid + rng.normal(0, 1, n) * err  # the corrected parallax (parallax - bias) has mean `resid`; true parallax 0 -> observed = bias + noise ... see test
    plx = bias + resid + rng.normal(0, 1, n) * err
    bias = np.where(rng.random(n) < null_frac, np.nan, bias)
    return pd.DataFrame({"parallax": plx, "parallax_error": err, "tentative_parallax_bias": bias, "phot_g_mean_mag": rng.uniform(15, 20.9, n)})


def test_parallax_zero_point_passes_when_the_bias_is_removed_and_fails_on_a_residual():
    rng = np.random.default_rng(13)
    ok = F.parallax_zero_point(_plx(rng, 30000, resid=0.0), n_boot=50)
    assert abs(ok["total"]["mean"]) < 0.005 and ok["passes"] is True
    bad = F.parallax_zero_point(_plx(rng, 30000, resid=0.03), n_boot=50)
    assert bad["checks"]["total"] is False and bad["passes"] is False and "no new zero point" in bad["note"]


def test_null_bias_rows_get_the_global_shift_and_bins_under_5000_are_not_judged():
    rng = np.random.default_rng(14)
    df = _plx(rng, 12000, bias_mean=-0.046, resid=0.0, null_frac=0.5)
    r = F.parallax_zero_point(df, n_boot=50)
    assert r["null_bias"]["n"] > 5000 and abs(r["null_bias"]["mean"]) < 0.01  # observed -0.046 + 0.046
    small = _plx(rng, 3000)
    assert all(v["judged"] is False for v in F.parallax_zero_point(small, n_boot=50)["bins"].values())


def test_d1_is_inconsistent_only_when_the_interval_excludes_d4_and_the_difference_exceeds_0p02():
    assert F.d1_consistency(0.0, (0.01, 0.03), 0.02)["inconsistent"] is False  # excludes D4 but only 0.02
    assert F.d1_consistency(0.0, (0.02, 0.06), 0.04)["inconsistent"] is True
    assert F.d1_consistency(0.0, (-0.1, 0.1), 0.05)["inconsistent"] is False  # the interval contains D4


# --- 3.7 ---------------------------------------------------------------------------------------------------------------------------------------------------------
def test_bgs_shift_moves_the_threshold_only_for_a_significant_shift_of_at_least_0p005_mag():
    rng = np.random.default_rng(15)
    n = 3000
    g3 = rng.uniform(17, 20, n)
    col = rng.uniform(0.0, 1.2, n)
    sig = F.bgs_shift(g3, g3 + 0.0036 + rng.normal(0, 0.02, n), col, n_boot=300)
    assert sig["shift"] == 0.0 and sig["rule"] == "keep 0.6"  # 0.0036 < 0.005
    big = F.bgs_shift(g3, g3 + 0.012 + rng.normal(0, 0.02, n), col, n_boot=300)
    assert big["shift"] == pytest.approx(big["delta_G"]) and 0.009 < big["shift"] < 0.015 and big["ci_lo"] > 0
    null = F.bgs_shift(g3, g3 + rng.normal(0, 0.05, n), col, n_boot=300)
    assert null["shift"] == 0.0
    assert F.bgs_shift([], [], [], n_boot=3)["n"] == 0


def test_bgs_shift_uses_only_objects_in_the_colour_window():
    g3 = np.array([18.0, 18.0, 18.0])
    g4 = np.array([18.5, 18.5, 18.02])
    col = np.array([0.1, 1.5, 0.6])  # only the third is inside [0.3, 0.9]
    r = F.bgs_shift(g3, g4, col, n_boot=20)
    assert r["n"] == 1 and r["delta_G"] == pytest.approx(0.02)


def test_bprp_map_gives_one_shift_when_the_letters_agree_and_a_table_when_they_do_not():
    rng = np.random.default_rng(16)
    letters, b3, b4, g = [], [], [], []
    for ch in "BAFGKM":
        n = 80
        shift = 0.02 + rng.normal(0, 0.003)
        x = rng.uniform(0.0, 3.0, n)
        letters += [ch] * n
        b3 += list(x)
        b4 += list(x + shift)
        g += list(rng.uniform(14, 21, n))
    one = F.bprp_map(letters, b3, b4, g)
    assert one["scopes"]["all"]["rule"] == "one shift" and one["scopes"]["all"]["single_shift"] == pytest.approx(0.02, abs=0.01)
    assert one["scopes"]["all"]["letters"]["O"]["judged"] is False and one["scopes"]["G<19"]["letters"]["B"]["n"] < 80
    b4_split = [v + (0.08 if ch == "M" else 0.0) for v, ch in zip(b4, letters)]
    many = F.bprp_map(letters, b3, b4_split, g)
    assert many["scopes"]["all"]["rule"] == "table per letter" and many["scopes"]["all"]["single_shift"] is None and many["scopes"]["all"]["spread"] > 0.03


# --- ADDENDUM 3 --------------------------------------------------------------------------------------------------------------------------------------------------
def test_nss_missing_counts_only_the_two_named_origins():
    df = pd.DataFrame({"astrometry_origin": ["nss_acceleration_astro", "nss_two_body_orbit", "nss_vim_fl", "gaia_source", "nss_two_body_orbit"],
                       "parallax": [np.nan, 1.0, np.nan, np.nan, np.nan], "pmra": [np.nan, 1.0, np.nan, np.nan, 2.0], "pmdec": [np.nan, 1.0, np.nan, np.nan, 2.0]})
    r = F.nss_missing_counts(df)
    assert r == {"n_nss": 3, "n_nss_missing": 2}


def test_duplicate_pairs_drop_the_larger_id_of_each_pair_and_ignore_pairs_beyond_120_mas():
    ra = np.array([10.0, 10.0 + 0.05 / 3600, 10.0 + 5.0 / 3600, 10.0 + 5.2 / 3600])
    dec = np.full(4, 20.0)
    sid = np.array([100, 200, 300, 400])
    assert F.duplicate_pair_ids(ra, dec, sid).tolist() == [200]  # the pair (100, 200) is 50 mas apart; (300, 400) are 200 mas apart
    assert len(F.duplicate_pair_ids(ra[:1], dec[:1], sid[:1])) == 0
    assert F.density_duplicate_check([100, 100.5], [100, 100])["duplicate_influence"] is False
    assert F.density_duplicate_check([100, 103], [100, 100])["duplicate_influence"] is True


def test_the_rulings_of_2026_12_06T0839_are_written_into_the_readings():
    assert "G < 21" in F.READINGS["R5"] and "G >= 21" in F.READINGS["R5"]
    assert "conservative" in F.READINGS["R6"] and "15 sigma" in F.READINGS["R6"] and "NOT a ruling" in F.READINGS["R6"]
    assert "ZWARNING" in F.READINGS["R13"] and "truth_quality" in F.READINGS["R13"] and "not stopped" in F.READINGS["R13"]


def test_every_open_reading_is_listed_for_the_evaluation_session():
    assert set(F.READINGS) == {f"R{i}" for i in range(1, 16)}  # R15 (ADDENDUM 5c supplement 7: the D4 input) was added by the evaluation session on 2026-12-06 21:22Z
    doc = (Path(F.__file__).read_text(encoding="utf-8"))
    for key in F.READINGS:
        assert f"[reading {key}]" in doc, key


# --- the command line on synthetic folders (no collected file is read) --------------------------------------------------------------------------------------------
def _write_cone(root, name, dr3=None, dr4=None, udf=None):
    for sub, df, fn in (("dr3", dr3, "gaia_dr3_ra10.0_dec20.0.csv"), ("dr4", dr4, "gaia_dr3_ra10.0_dec20.0.csv"), ("dr4", udf, "extras_cstar_udf_1.csv")):
        if df is not None:
            d = root / name / sub
            d.mkdir(parents=True, exist_ok=True)
            df.to_csv(d / fn, index=False)


def _grid(n):
    k = int(np.ceil(np.sqrt(n)))
    i = np.arange(n)
    return 10.0 + (i % k) * 10.0 / 3600.0, 20.0 + (i // k) * 10.0 / 3600.0  # 10 arcsec apart: every star is isolated (the limit is a few arcsec)


def _d2_tree(tmp_path, n_a=12, n_b=6, per=500, seed=21):
    import gaia_assumptions as GA

    rng = np.random.default_rng(seed)
    ga3 = GA.for_release("DR3")
    names = [f"a{i}" for i in range(n_a)] + [f"b{i}" for i in range(n_b)]
    split = pd.DataFrame({"name": names, "stratum": "s", "split": ["A"] * n_a + ["B"] * n_b, "hash": "x"})
    split.to_csv(tmp_path / "split.csv", index=False)
    cones = _cstar_cones(rng, len(names), per_cone=per, names=names)
    for n, c in cones.items():
        ra, dec = _grid(per)
        sid = np.arange(per) + 1000 * (hash(n) % 1000)
        base = pd.DataFrame({"source_id": sid, "ra": ra, "dec": dec, "phot_g_mean_mag": c["G"].to_numpy(), "ruwe": 1.0, "astrometry_origin": ""})
        udf = pd.DataFrame({"source_id": sid, "cstar_udf_dr4arg": c["cstar"].to_numpy()})
        sig3 = np.asarray(ga3.cstar_scatter(c["G"].to_numpy()), dtype=float)
        dr3 = base.assign(bp_rp=1.0, phot_bp_rp_excess_factor=ga3.cstar_correction(1.0) + rng.normal(0, 1, per) * sig3)
        dr4 = base.assign(ruwe=rng.lognormal(0.0, 0.12, per))
        _write_cone(tmp_path, n, dr3=dr3, dr4=dr4, udf=udf)
    _write_state(tmp_path, {n: _state_entry(per) for n in names})  # a complete record of every cone (ADDENDUM 5d); the tests of 5d change single entries
    return split


def _state_entry(base_rows, cstar=None, nss=None, b_rows=None):
    """One cone of ``collection_state.json`` as ``collect_gaia_pair.py`` writes it; ``cstar``/``nss``/``b_rows`` = the record of that extra (default: ok with the base row count / 0 rows)."""
    ok = lambda rows: {"attempts": 1, "ok": True, "reason": None, "seconds": 1.0, "rows": rows}  # noqa: E731
    return {"ra": 10.0, "dec": 20.0, "radius_arcmin": 5.0, "tag": "t", "group": "g",
            "DR3": {"release": "DR3", "attempts": 1, "ok": True, "rows": base_rows}, "DR4": {"release": "DR4", "attempts": 1, "ok": True, "rows": base_rows},
            "extras": {"b_rows": b_rows or {"attempts": 1, "ok": True, "reason": None, "seconds": 1.0, "all_source_rows": 5, "extra_rows": 0},
                       "nss_two_body_orbit": nss or ok(3), "cstar_udf": cstar or ok(base_rows)}}


def _write_state(folder, regions, name="collection_state.json"):
    (Path(folder) / name).write_text(json.dumps({"regions": regions, "tool": "collect_gaia_pair.py"}), encoding="utf-8")


def test_sigma_command_selects_a_shape_on_a_and_judges_it_on_b(tmp_path):
    _d2_tree(tmp_path)
    a = type("A", (), {"d2": tmp_path, "split": tmp_path / "split.csv"})()
    r = F.cmd_sigma(a)
    assert r["cv"]["chosen"] in F.SHAPES and len(r["cones_A"]["used"]) == 12 and len(r["cones_B"]["used"]) == 6
    assert "predict" not in json.dumps(F._strip(r), default=str) and set(r["adoption"]) >= {"a_ok", "b_ok", "adopted", "reason"}
    assert r["dr3_reference"]["n_stars"] > 0 and 0.0 <= r["dr3_reference"]["share_3sigma"] <= 1.0


# --- ADDENDUM 5e supplement 3: N4 (ii), the pair members the 5 arcsec isolation keeps out of the 3.2 sample (report only) ---------------------------------------------------
def _pair_frame():
    """Ten isolated clean stars 10 arcsec apart (the sample) and four pairs, all on dec 0 so that the offsets are plain arcseconds:
    P/Q   50 mas, both clean, P has the smaller id          -> dropping Q leaves P isolated and clean: +1
    R/S   80 mas, both fine for position, S fails RUWE; R has the LARGER id -> dropping R leaves S, which fails the cuts: +0 (dropping the smaller one would give +1)
    V/W   60 mas, both clean, and U sits 3 arcsec from them -> dropping W leaves V with U inside 5 arcsec: +0, and U was never isolated
    X/Y   70 mas, astrometry from an NSS solution           -> members, but they fail the other cuts: +0"""
    rows = [(10.0 + k * 10.0 / 3600.0, 100 + k, 1.0, "") for k in range(10)]
    def at(base, off_mas):
        return base + off_mas / 1000.0 / 3600.0
    rows += [(11.0, 500, 1.0, ""), (at(11.0, 50), 600, 1.0, ""),                    # P, Q
             (12.0, 800, 1.0, ""), (at(12.0, 80), 700, 3.0, ""),                    # R (larger id), S (RUWE 3)
             (13.0, 900, 1.0, ""), (at(13.0, 60), 950, 1.0, ""), (at(13.0, 3000), 960, 1.0, ""),   # V, W, U (3 arcsec away)
             (14.0, 1000, 1.0, "nss_two_body_orbit"), (at(14.0, 70), 1100, 1.0, "nss_two_body_orbit")]  # X, Y
    ra, sid, ruwe, org = map(list, zip(*rows))
    return pd.DataFrame({"source_id": sid, "ra": ra, "dec": 0.0, "phot_g_mean_mag": 16.0, "ruwe": ruwe, "astrometry_origin": org, "cstar_udf_dr4arg": 0.1})


def test_sigma_pair_members_counts_the_stars_the_pair_keeps_out_and_the_stars_a_duplicate_drop_would_give_back():
    r = F.sigma_pair_members(_pair_frame())
    assert r["n_pairs"] == 4 and r["n_members"] == 8 and r["reason"] is None and r["n_unusable_rows"] == 0
    assert r["n_members_pass_other_cuts"] == 5      # P, Q, R, V, W; S fails RUWE, X and Y are NSS
    assert r["n_sample"] == 10                      # the ten grid stars: every pair member and U are within 5 arcsec of another source
    assert r["n_sample_without_larger_id"] == 11 and r["n_regained"] == 1     # only P comes back (see _pair_frame)
    # the sample is the one function that defines it
    assert r["n_sample"] == len(F.DG.scatter_sample([_pair_frame()]))
    # no pair: nothing to count and nothing regained
    lone = F.sigma_pair_members(_pair_frame().iloc[:10])
    assert (lone["n_pairs"], lone["n_members"], lone["n_members_pass_other_cuts"], lone["n_regained"], lone["n_sample"]) == (0, 0, 0, 0, 10)
    # a missing column is said, never guessed
    bad = F.sigma_pair_members(_pair_frame().drop(columns=["ruwe"]))
    assert bad["n_pairs"] is None and "ruwe" in bad["reason"]
    summed = F.sigma_pair_summary(["c1", "c2", "c3"], [_pair_frame(), _pair_frame().iloc[:10], _pair_frame().drop(columns=["ruwe"])])
    assert summed["n_cones"] == 2 and summed["n_pairs"] == 4 and summed["n_regained"] == 1 and summed["n_sample"] == 20 and list(summed["cones_without_usable_table"]) == ["c3"]
    assert [x["name"] for x in summed["by_cone"]] == ["c1", "c2"]


def test_sigma_pair_members_finds_the_pairs_the_same_way_as_density_does(monkeypatch):
    monkeypatch.setattr(F, "local_density_s2", lambda ra, dec, g: float(len(ra)))
    df = _pair_frame()
    d = F.duplicate_summary(df)
    n = F.sigma_pair_members(df)
    assert d["pairs"] == n["n_pairs"] and d["s2_without"] == len(df) - 4        # one source dropped per pair: the same larger-id rule as the S2 sensitivity of density


def test_sigma_command_reports_the_pairs_of_each_split_and_leaves_the_decision_alone(tmp_path):
    _d2_tree(tmp_path)
    before = _sigma(tmp_path)
    assert before["n4_pairs_in_3_2"]["report_only"] is True and before["n4_pairs_in_3_2"]["A"]["n_pairs"] == 0 and before["n4_pairs_in_3_2"]["B"]["n_members"] == 0
    def make_pair(cone):                                    # the same row count: row 1 moves to 50 mas from row 0 (a larger source_id), so the pair is made and nothing is added
        f = _base_file(tmp_path, cone, "dr4")
        df = pd.read_csv(f)
        df.loc[1, ["ra", "dec"]] = [df.loc[0, "ra"] + 0.05 / 3600.0, df.loc[0, "dec"]]
        df.loc[[0, 1], "ruwe"] = 1.0
        df.to_csv(f, index=False)
    make_pair("a1")
    r = _sigma(tmp_path)["n4_pairs_in_3_2"]
    assert (r["A"]["n_cones"], r["A"]["n_pairs"], r["A"]["n_members"], r["A"]["n_members_pass_other_cuts"], r["A"]["n_regained"]) == (12, 1, 2, 2, 1)
    assert r["B"]["n_pairs"] == 0 and r["B"]["n_regained"] == 0
    assert r["primary_figure"] == "n_regained" and r["auxiliary_figures"] == ["n_members_pass_other_cuts"]      # evaluation session 00:05Z: (b) is the figure of the pre-registered sentence
    assert r["A_plus_B"]["n_regained"] == 1 and r["A_plus_B"]["n_members_pass_other_cuts"] == 2 and r["A_plus_B"]["n_pairs"] == 1 and "sigma" in r["note"]
    make_pair("b3")                                         # a pair in a B cone too: the totals are the sum of the two splits, and B has its own row
    r = _sigma(tmp_path)["n4_pairs_in_3_2"]
    assert (r["B"]["n_pairs"], r["B"]["n_regained"], r["B"]["n_members_pass_other_cuts"]) == (1, 1, 2) and [x["name"] for x in r["B"]["by_cone"] if x["n_pairs"]] == ["b3"]
    assert (r["A_plus_B"]["n_pairs"], r["A_plus_B"]["n_regained"], r["A_plus_B"]["n_members_pass_other_cuts"]) == (2, 2, 4)
    assert r["A_plus_B"]["n_sample"] == r["A"]["n_sample"] + r["B"]["n_sample"]
    assert [x["name"] for x in r["A"]["by_cone"] if x["n_pairs"]] == ["a1"]
    frames, _ = F.DG.read_scatter_sample(tmp_path, [f"a{i}" for i in range(12)])
    assert r["A"]["n_sample"] == sum(len(F.DG.scatter_sample([x])) for x in frames)
    assert "predict" not in json.dumps(F._strip(_sigma(tmp_path)), default=str)


def test_sigma_command_lists_a_cone_without_the_probe_file_and_never_drops_it_silently(tmp_path):
    _d2_tree(tmp_path)
    (tmp_path / "a0" / "dr4" / "extras_cstar_udf_1.csv").unlink()
    r = F.cmd_sigma(type("A", (), {"d2": tmp_path, "split": tmp_path / "split.csv"})())
    assert "a0" in r["cones_A"]["dropped"] and "a0" not in r["cones_A"]["used"]


# --- ADDENDUM 5d: a cone whose extras are incomplete leaves 3.2 (cstar_udf) or the NSS items, and the list is printed -----------------------------------------------------
def _sigma(tmp_path):
    return F.cmd_sigma(type("A", (), {"d2": tmp_path, "split": tmp_path / "split.csv"})())


def _edit_state(tmp_path, edits):
    """edits: {cone: function(entry) -> entry or None (None removes the cone)}"""
    f = tmp_path / "collection_state.json"
    st = json.loads(f.read_text())
    for n, fn in edits.items():
        e = fn(st["regions"][n])
        if e is None:
            del st["regions"][n]
        else:
            st["regions"][n] = e
    f.write_text(json.dumps(st))


def _bad_cstar(rec):
    def fn(e):
        e["extras"]["cstar_udf"] = rec
        return e
    return fn


def test_a_complete_state_removes_no_cone(tmp_path, capsys):
    _d2_tree(tmp_path)
    r = _sigma(tmp_path)
    assert r["extras_5d"]["removed"] == [] and r["extras_5d"]["n_kept"] == {"A": 12, "B": 6} and "ADDENDUM 5d" not in capsys.readouterr().out


def test_ok_false_cstar_removes_the_cone_from_a_and_prints_name_split_stratum_and_reason(tmp_path, capsys):
    _d2_tree(tmp_path)
    _edit_state(tmp_path, {"a3": _bad_cstar({"attempts": 3, "ok": False, "reason": "RuntimeError: boom", "seconds": 5.0})})
    (tmp_path / "a3" / "dr4" / "extras_cstar_udf_1.csv").write_text("not a table: it must not be read")  # a removed cone is not read at all (no partial rows)
    r = _sigma(tmp_path)
    (rem,) = r["extras_5d"]["removed"]
    assert rem["name"] == "a3" and rem["split"] == "A" and rem["stratum"] == "s" and rem["extra"] == "cstar_udf" and "ok=False" in rem["reasons"][0] and "boom" in rem["reasons"][0]
    assert "a3" not in r["cones_A"]["used"] and "a3" not in r["cones_A"]["dropped"] and len(r["cones_A"]["used"]) == 11 and r["extras_5d"]["n_kept"] == {"A": 11, "B": 6}
    out = capsys.readouterr().out
    assert "ADDENDUM 5d" in out and "a3 (split A, stratum s)" in out and "boom" in out


def test_exactly_50000_cstar_rows_removes_the_cone_even_when_it_is_recorded_ok(tmp_path):
    _d2_tree(tmp_path)
    ok50k = {"attempts": 1, "ok": True, "reason": None, "seconds": 9.0, "rows": 50_000}
    _edit_state(tmp_path, {"a1": _bad_cstar(ok50k)})  # DR4 base rows 500: the count differs too (rule 1 c)
    r = _sigma(tmp_path)
    (rem,) = r["extras_5d"]["removed"]
    assert rem["name"] == "a1" and any("50000 >= 50000" in x for x in rem["reasons"]) and any("!= DR4 base rows 500" in x for x in rem["reasons"])


def test_the_50000_rule_alone_when_the_base_has_the_same_row_count(tmp_path):
    entry = _state_entry(50_000, cstar={"attempts": 1, "ok": True, "reason": None, "seconds": 9.0, "rows": 50_000})
    assert F.extras_reasons(entry, "cstar_udf") == ["rows 50000 >= 50000"]
    assert F.extras_reasons(_state_entry(49_999, cstar={"ok": True, "rows": 49_999}), "cstar_udf") == []  # one row below the limit and equal to the base: complete


def test_cstar_rows_different_from_the_dr4_base_rows_remove_the_cone_from_b_and_its_dr3_pair(tmp_path):
    _d2_tree(tmp_path)
    _edit_state(tmp_path, {"b2": _bad_cstar({"attempts": 1, "ok": True, "reason": None, "seconds": 1.0, "rows": 499})})
    r = _sigma(tmp_path)
    (rem,) = r["extras_5d"]["removed"]
    assert rem["name"] == "b2" and rem["split"] == "B" and rem["reasons"] == ["rows 499 != DR4 base rows 500"]
    assert "b2" not in r["cones_B"]["used"] and r["extras_5d"]["n_removed"] == {"A": 0, "B": 1}
    assert r["dr3_cones_B"]["used"] == r["cones_B"]["used"] and "b2" not in r["dr3_cones_B"]["used"]  # the DR3 file of the cone is not in the reference either


def test_a_missing_record_counts_as_incomplete_a_cone_a_cstar_entry_and_the_extras_block(tmp_path):
    _d2_tree(tmp_path)
    def no_cstar(e):
        del e["extras"]["cstar_udf"]
        return e
    def no_extras(e):
        del e["extras"]
        return e
    _edit_state(tmp_path, {"a0": lambda e: None, "a1": no_cstar, "b0": no_extras})
    r = _sigma(tmp_path)
    got = {x["name"]: x["reasons"] for x in r["extras_5d"]["removed"]}
    assert set(got) == {"a0", "a1", "b0"} and got["a0"] == ["no record of the cone in the state files"] and got["a1"] == ["no record of cstar_udf"] and got["b0"] == ["no record of cstar_udf"]
    assert len(r["cones_A"]["used"]) == 10 and len(r["cones_B"]["used"]) == 5


def test_no_cone_leaves_silently_used_removed_and_dropped_make_up_the_whole_split(tmp_path):
    _d2_tree(tmp_path)
    _edit_state(tmp_path, {"a2": _bad_cstar({"attempts": 3, "ok": False, "reason": "x", "seconds": 1.0}), "b1": _bad_cstar({"attempts": 1, "ok": True, "reason": None, "seconds": 1.0, "rows": 7})})
    (tmp_path / "a5" / "dr4" / "extras_cstar_udf_1.csv").unlink()  # a different loss: the file is missing (listed by the reader as before)
    r = _sigma(tmp_path)
    allnames = {f"a{i}" for i in range(12)} | {f"b{i}" for i in range(6)}
    listed = set(r["cones_A"]["used"]) | set(r["cones_B"]["used"]) | set(r["cones_A"]["dropped"]) | set(r["cones_B"]["dropped"]) | {x["name"] for x in r["extras_5d"]["removed"]}
    assert listed == allnames and {x["name"] for x in r["extras_5d"]["removed"]} == {"a2", "b1"} and set(r["cones_A"]["dropped"]) == {"a5"}


def test_an_incomplete_nss_table_does_not_remove_a_cone_from_sigma_or_ruwe_but_is_listed(tmp_path):
    _d2_tree(tmp_path)
    def bad_nss(e):
        e["extras"]["nss_two_body_orbit"] = {"attempts": 3, "ok": False, "reason": "RuntimeError: all_source_astrometry cone: 50000 rows, possibly cut at the anonymous limit of 50000", "seconds": 280.0}
        return e
    _edit_state(tmp_path, {"a4": bad_nss})
    assert _sigma(tmp_path)["extras_5d"]["removed"] == [] and len(_sigma(tmp_path)["cones_A"]["used"]) == 12
    r = F.cmd_ruwe(type("A", (), {"d2": tmp_path, "split": tmp_path / "split.csv"})())
    assert r["n_cones"] == 18 and r["extras_5d"]["removed_here"] == []  # 5d rule 2: RUWE (b) counts every cone with a complete base answer
    (nss,) = r["extras_5d"]["incomplete_extras"]["nss_two_body_orbit"]
    assert nss["name"] == "a4" and "50000 rows" in nss["reasons"][0] and r["extras_5d"]["incomplete_extras"]["cstar_udf"] == []


def test_rule_4_removes_a_cone_from_a_reader_of_the_nss_table_only(tmp_path):
    _d2_tree(tmp_path)
    def bad_nss(e):
        e["extras"]["nss_two_body_orbit"]["rows"] = 50_000
        return e
    _edit_state(tmp_path, {"a4": bad_nss})
    regions = F.read_pair_state(tmp_path)
    split = pd.read_csv(tmp_path / "split.csv")
    names = list(split["name"])
    kept, removed = F.without_incomplete(regions, names, "nss_two_body_orbit", split)
    assert [x["name"] for x in removed] == ["a4"] and "a4" not in kept and len(kept) == 17
    kept2, removed2 = F.without_incomplete(regions, names, "cstar_udf", split)
    assert kept2 == names and removed2 == []


def test_a_b_rows_problem_is_reported_but_removes_nothing(tmp_path):
    _d2_tree(tmp_path)
    def bad_b(e):
        e["extras"]["b_rows"] = {"attempts": 3, "ok": False, "reason": "RuntimeError: x", "seconds": 3.0}
        return e
    _edit_state(tmp_path, {"b4": bad_b})
    assert _sigma(tmp_path)["extras_5d"]["removed"] == []
    r = F.cmd_ruwe(type("A", (), {"d2": tmp_path, "split": tmp_path / "split.csv"})())
    assert [x["name"] for x in r["extras_5d"]["incomplete_extras"]["b_rows"]] == ["b4"]


def _drop_b_rows(e):
    del e["extras"]["b_rows"]
    return e


def test_b_rows_absent_in_every_cone_is_not_requested_not_incomplete(tmp_path):
    """The d2 run asks for nss_two_body_orbit and cstar_udf only (workflow plan step): no cone has a b_rows record (evaluation-session ruling 2026-12-06T18:18Z)."""
    _d2_tree(tmp_path)
    _edit_state(tmp_path, {n: _drop_b_rows for n in [f"a{i}" for i in range(12)] + [f"b{i}" for i in range(6)]})
    r = F.cmd_ruwe(type("A", (), {"d2": tmp_path, "split": tmp_path / "split.csv"})())
    assert r["extras_5d"]["not_requested"] == ["b_rows"] and r["extras_5d"]["incomplete_extras"]["b_rows"] == []
    assert _sigma(tmp_path)["extras_5d"]["removed"] == []
    # a missing b_rows record in ONE cone while the others have it is a gap (the extra was asked for), reported as such
    (tmp_path / "x").mkdir()
    _d2_tree(tmp_path / "x")
    _edit_state(tmp_path / "x", {"b4": _drop_b_rows})
    r2 = F.cmd_ruwe(type("A", (), {"d2": tmp_path / "x", "split": tmp_path / "x" / "split.csv"})())
    assert r2["extras_5d"]["not_requested"] == [] and [c["name"] for c in r2["extras_5d"]["incomplete_extras"]["b_rows"]] == ["b4"]


def test_the_two_extras_with_a_rule_are_never_not_requested(tmp_path):
    """cstar_udf missing in EVERY cone must not read as 'not requested': every cone is incomplete and sigma stops instead of computing from nothing."""
    _d2_tree(tmp_path)
    def no_cstar(e):
        del e["extras"]["cstar_udf"]
        return e
    _edit_state(tmp_path, {n: no_cstar for n in [f"a{i}" for i in range(12)] + [f"b{i}" for i in range(6)]})
    inc, not_requested = F.extras_report(F.read_pair_state(tmp_path), pd.read_csv(tmp_path / "split.csv"))
    assert len(inc["cstar_udf"]) == 18 and "cstar_udf" not in not_requested
    with pytest.raises(SystemExit):
        _sigma(tmp_path)


def test_a_cstar_file_with_another_row_count_than_its_state_stops_the_run_and_names_the_cone(tmp_path):
    _d2_tree(tmp_path)
    f = tmp_path / "a6" / "dr4" / "extras_cstar_udf_1.csv"
    df = pd.read_csv(f)
    df.iloc[:-1].to_csv(f, index=False)  # one row lost in storage: 499 rows, the state says 500
    with pytest.raises(SystemExit) as ei:
        _sigma(tmp_path)
    msg = str(ei.value)
    assert "a6" in msg and "has 499 rows, the state says 500" in msg and "a5" not in msg
    # a removed cone is not checked (it is not read): the same damage in a cone that 5d removes does not stop the run
    _edit_state(tmp_path, {"a6": _bad_cstar({"attempts": 3, "ok": False, "reason": "x", "seconds": 1.0})})
    assert [x["name"] for x in _sigma(tmp_path)["extras_5d"]["removed"]] == ["a6"]


def _base_file(tmp_path, cone, release):
    return tmp_path / cone / release.lower() / "gaia_dr3_ra10.0_dec20.0.csv"


def _shorten(path, drop=1):
    df = pd.read_csv(path)
    (df.iloc[:-drop] if drop > 0 else pd.concat([df, df.iloc[:1]])).to_csv(path, index=False)


def test_sigma_counts_the_base_rows_it_checked_and_stops_on_any_mismatch_listing_all(tmp_path):
    _d2_tree(tmp_path)
    r = _sigma(tmp_path)
    assert r["extras_5d"]["base_rows_checked"] == {"DR4": 18, "DR3": 6} and r["extras_5d"]["base_rows_unchecked"] == {"DR4": [], "DR3": []}
    _shorten(_base_file(tmp_path, "a2", "dr4"))  # a DR4 file of an A cone with one row lost
    _shorten(_base_file(tmp_path, "b1", "dr3"), drop=-1)  # a DR3 file of a B cone with one row too many
    with pytest.raises(SystemExit) as ei:
        _sigma(tmp_path)
    msg = str(ei.value)
    assert "a2 DR4: the file has 499 rows, the state says 500" in msg and "b1 DR3: the file has 501 rows, the state says 500" in msg and "no value is computed" in msg


def test_a_removed_cone_is_not_checked_for_its_base_rows_and_a_state_without_a_row_count_is_listed_not_assumed(tmp_path):
    _d2_tree(tmp_path)
    _shorten(_base_file(tmp_path, "a3", "dr4"))
    _edit_state(tmp_path, {"a3": _bad_cstar({"attempts": 3, "ok": False, "reason": "x", "seconds": 1.0})})  # a3 leaves 3.2 first: its files are not read
    def no_dr3_rows(e):
        del e["DR3"]["rows"]
        return e
    _edit_state(tmp_path, {"b2": no_dr3_rows})
    r = _sigma(tmp_path)
    assert [x["name"] for x in r["extras_5d"]["removed"]] == ["a3"] and r["extras_5d"]["base_rows_unchecked"] == {"DR4": [], "DR3": ["b2"]}
    assert r["extras_5d"]["base_rows_checked"] == {"DR4": 17, "DR3": 5}


def test_ruwe_compares_the_base_rows_of_all_cones_and_says_when_it_has_no_state(tmp_path):
    _d2_tree(tmp_path)
    ok = F.cmd_ruwe(type("A", (), {"d2": tmp_path, "split": tmp_path / "split.csv"})())
    assert ok["extras_5d"]["base_rows_checked"] == {"DR3": 18, "DR4": 18} and ok["extras_5d"]["base_rows_unchecked"] == {"DR3": [], "DR4": []}
    _shorten(_base_file(tmp_path, "b4", "dr4"))
    with pytest.raises(SystemExit, match="b4 DR4: the file has 499 rows, the state says 500"):
        F.cmd_ruwe(type("A", (), {"d2": tmp_path, "split": tmp_path / "split.csv"})())
    (tmp_path / "collection_state.json").unlink()  # no state: nothing to compare, and the output says so instead of passing silently
    r = F.cmd_ruwe(type("A", (), {"d2": tmp_path, "split": tmp_path / "split.csv"})())
    assert r["extras_5d"]["base_rows_checked"] == {"DR3": 0, "DR4": 0} and len(r["extras_5d"]["base_rows_unchecked"]["DR4"]) == 18


def test_a_timeout_reason_is_copied_verbatim_and_removes_the_cone_from_the_nss_list_only(tmp_path, monkeypatch, capsys):
    """d2 20:31Z: crit_l320_bm05 nss_two_body_orbit ok=False, 'TimeoutError: Gaia TAP exceeded 50 s' x3, 2849.0 s, no rows; its cstar_udf is complete (same rows as the DR4 base).
    The reason string of the record reaches the lists unchanged, so a non-deterministic timeout can be told from the deterministic 50,000-row failure by reading it."""
    _d2_tree(tmp_path)
    def timeout_nss(e):
        e["extras"]["nss_two_body_orbit"] = {"attempts": 3, "ok": False, "reason": "TimeoutError: Gaia TAP exceeded 50 s", "seconds": 2849.0}
        return e
    def row_limit_nss(e):
        e["extras"]["nss_two_body_orbit"] = {"attempts": 3, "ok": False, "seconds": 276.7,
                                             "reason": "RuntimeError: all_source_astrometry cone: 50000 rows, possibly cut at the anonymous limit of 50000"}
        return e
    _edit_state(tmp_path, {"b3": timeout_nss, "a0": row_limit_nss})
    out = tmp_path / "out"
    monkeypatch.setattr(sys, "argv", ["fix_dr4_values.py", "extras", "--d2", str(tmp_path), "--split", str(tmp_path / "split.csv"), "--out", str(out)])
    assert F.main() == 0
    got = json.loads((out / "extras.json").read_text())
    assert got["removed_from_3_2"] == []  # the cstar_udf of both cones is complete: they stay in 3.2
    why = {x["name"]: x["reasons"] for x in got["removed_from_nss_items"]}
    assert why == {"a0": ["ok=False (RuntimeError: all_source_astrometry cone: 50000 rows, possibly cut at the anonymous limit of 50000)"],
                   "b3": ["ok=False (TimeoutError: Gaia TAP exceeded 50 s)"]}
    assert "TimeoutError: Gaia TAP exceeded 50 s" in capsys.readouterr().out
    assert _sigma(tmp_path)["extras_5d"]["removed"] == []


def test_extras_command_reads_the_state_files_only_and_lists_the_removals(tmp_path, monkeypatch, capsys):
    _d2_tree(tmp_path)
    def bad_nss(e):
        e["extras"]["nss_two_body_orbit"] = {"attempts": 3, "ok": False, "reason": "RuntimeError: cut", "seconds": 280.0}
        return e
    _edit_state(tmp_path, {"a4": bad_nss, "b2": _bad_cstar({"attempts": 1, "ok": True, "reason": None, "seconds": 9.0, "rows": 50_000}), "a1": bad_nss})
    for n in ("a4", "b2"):
        (tmp_path / n / "dr4" / "extras_cstar_udf_1.csv").write_text("not a table: the extras command must not open it")
        (tmp_path / n / "dr4" / "gaia_dr3_ra10.0_dec20.0.csv").write_text("not a table either")
    out = tmp_path / "out"
    monkeypatch.setattr(sys, "argv", ["fix_dr4_values.py", "extras", "--d2", str(tmp_path), "--split", str(tmp_path / "split.csv"), "--out", str(out)])
    assert F.main() == 0
    got = json.loads((out / "extras.json").read_text())
    assert [x["name"] for x in got["removed_from_3_2"]] == ["b2"] and [x["name"] for x in got["removed_from_nss_items"]] == ["a1", "a4"]
    assert got["removed_from_3_2"][0]["split"] == "B" and got["summary"]["cstar_udf"] == {"n_cones": 18, "n_incomplete": 1, "n_complete": 17}
    assert got["summary"]["nss_two_body_orbit"]["n_incomplete"] == 2 and got["not_requested"] == [] and got["cones_in_state_not_in_split"] == []
    text = capsys.readouterr().out
    assert "cstar_udf incomplete: b2 (split B, stratum s)" in text and "nss_two_body_orbit incomplete: a4" in text
    assert set(got) == {"state_files", "n_cones_in_split", "cones_in_state_not_in_split", "summary", "removed_from_3_2", "removed_from_nss_items", "report_only", "not_requested"}  # state strings and counts only


def test_without_any_state_file_sigma_stops_and_ruwe_says_so(tmp_path):
    _d2_tree(tmp_path)
    (tmp_path / "collection_state.json").unlink()
    with pytest.raises(SystemExit, match="collection_state.json"):
        _sigma(tmp_path)
    r = F.cmd_ruwe(type("A", (), {"d2": tmp_path, "split": tmp_path / "split.csv"})())
    assert r["n_cones"] == 18 and r["extras_5d"]["incomplete_extras"] == "no state file: not reported" and r["extras_5d"]["state_files"] == []


def test_chunk_state_files_are_merged_and_a_conflicting_duplicate_stops_the_run(tmp_path):
    _d2_tree(tmp_path)
    st = json.loads((tmp_path / "collection_state.json").read_text())["regions"]
    (tmp_path / "collection_state.json").unlink()
    _write_state(tmp_path, {n: e for n, e in st.items() if n.startswith("a")}, "d2-00.collection_state.json")
    _write_state(tmp_path, {n: e for n, e in st.items() if n.startswith("b")}, "d2-01.collection_state.json")
    _write_state(tmp_path, {n: e for n, e in st.items() if n == "a0"}, "collection_state.json")  # the one that stays when the chunk tarballs are unpacked into one folder: same entry
    assert set(F.read_pair_state(tmp_path)) == set(st) and [x.name for x in F.pair_state_files(tmp_path)] == ["collection_state.json", "d2-00.collection_state.json", "d2-01.collection_state.json"]
    assert _sigma(tmp_path)["extras_5d"]["removed"] == []
    other = dict(st["a0"], group="changed")
    _write_state(tmp_path, {"a0": other}, "collection_state.json")
    with pytest.raises(SystemExit, match="two different state entries"):
        F.read_pair_state(tmp_path)


def test_the_command_line_writes_the_removed_list_to_sigma_json_and_the_state_files_to_run_info(tmp_path, monkeypatch):
    _d2_tree(tmp_path)
    _edit_state(tmp_path, {"a3": _bad_cstar({"attempts": 3, "ok": False, "reason": "boom", "seconds": 1.0})})
    out = tmp_path / "out"
    monkeypatch.setattr(sys, "argv", ["fix_dr4_values.py", "sigma", "--d2", str(tmp_path), "--split", str(tmp_path / "split.csv"), "--out", str(out)])
    assert F.main() == 0
    got = json.loads((out / "sigma.json").read_text())
    assert [x["name"] for x in got["extras_5d"]["removed"]] == ["a3"] and got["extras_5d"]["removed"][0]["stratum"] == "s"
    inputs = [Path(x["path"]).name for x in json.loads((out / "run_info.json").read_text())["inputs"]]
    assert inputs == ["split.csv", "collection_state.json"]  # the state is an input of the value: its SHA-256 is in the record


def test_the_row_limit_of_5d_is_the_anonymous_limit_of_the_collector():
    import collect_gaia_pair as CG

    assert F.EXTRAS_ROW_LIMIT == CG.ANON_ROW_LIMIT == 50_000 and set(F.EXTRAS_SEEN) == set(CG.EXTRAS)


def test_the_state_records_of_the_collector_have_the_keys_the_5d_check_reads():
    import inspect
    import collect_gaia_pair as CG

    src = inspect.getsource(CG.collect_extra) + inspect.getsource(CG.collect_cstar_udf) + inspect.getsource(CG.collect_one)
    for key in ('"ok"', '"reason"', '"rows"', '"attempts"'):
        assert key in src, key
    assert 'entry["extras"][name] = rec' in inspect.getsource(CG.main) and "entry[release] = rec" in inspect.getsource(CG.main)


def test_ruwe_command_pools_all_cones_and_reports_the_groups(tmp_path):
    _d2_tree(tmp_path)
    r = F.cmd_ruwe(type("A", (), {"d2": tmp_path, "split": tmp_path / "split.csv"})())
    assert r["n_cones"] == 18 and not r["dropped"] and {"difference", "by_group", "nss_positives"} <= set(r)
    assert set(r["by_group"]["group"]) == {"A", "B"} if "group" in r["by_group"] else True


def _d1_frames(n=2400, seed=31, scale4=1.0):
    """Synthetic D1: the first ``n`` real benchmark ids (so that the frozen split is looked up as it will be), classes QSO, QSO, GALAXY, STAR in turn."""
    ids = pd.read_csv(F.V2 / "benchmark" / "truth_data" / "ground_truth.csv", usecols=["benchmark_id"])["benchmark_id"].iloc[:n].to_numpy()
    rng = np.random.default_rng(seed)
    cls = np.array(["QSO", "QSO", "GALAXY", "STAR"])[np.arange(n) % 4]
    err = rng.uniform(0.05, 0.4, n)
    g = rng.uniform(15, 20.9, n)
    star = cls == "STAR"
    def frame(scale):
        pm = np.where(star, 8.0 * err, 1.0) * rng.normal(0, 1, n) * err * np.where(star, 1.0, scale)
        pm = np.where(star, 12.0 * err, pm)  # a true motion of 12 sigma for the stars: a decisive trigger
        return pd.DataFrame({"benchmark_id": ids, "truth_class": cls, "pmra": pm, "pmra_error": err, "pmdec": rng.normal(0, 1, n) * err * np.where(star, 0.0, scale),
                             "pmdec_error": err, "parallax": rng.normal(0, 1, n) * err * np.where(star, 0.0, scale), "parallax_error": err, "phot_g_mean_mag": g})
    d4 = frame(scale4).assign(unreliable_astrometry="False", tentative_parallax_bias=-0.03)
    return d4, frame(1.0)


def _d4_tar(tmp_path, monkeypatch, frame, state_rows="auto", name="d4.tar.gz", members=("table", "state"), pin=True, table_bytes=None):
    """A stored-run style ``d4.tar.gz`` (members as in the real one: ``./gaia_dr4_crf4.csv.gz``, ``./collection_state.json``); its SHA-256 becomes the pinned one unless ``pin`` is False."""
    import gzip
    import io
    import tarfile

    path = tmp_path / name
    data = {"table": ("./gaia_dr4_crf4.csv.gz", table_bytes if table_bytes is not None else gzip.compress(frame.to_csv(index=False).encode())),
            "state": ("./collection_state.json", json.dumps({} if state_rows == "absent" else {"rows": len(frame) if state_rows == "auto" else state_rows}).encode())}
    with tarfile.open(path, "w:gz") as t:
        for key in members:
            member, blob = data[key]
            info = tarfile.TarInfo(member)
            info.size = len(blob)
            t.addfile(info, io.BytesIO(blob))
    if pin:
        monkeypatch.setattr(F, "D4_FINAL_TARBALL_SHA256", F.sha256_file(path))
    return path


def _crf_via_tarball(tmp_path, monkeypatch):
    """``cmd_crf`` on the D4 table the test wrote to ``d4.csv.gz``, put into a pinned stored-run style tarball (ADDENDUM 5c supplement 7)."""
    tar = _d4_tar(tmp_path, monkeypatch, pd.read_csv(tmp_path / "d4.csv.gz"))
    return F.cmd_crf(type("A", (), {"d4_tarball": tar, "d1": tmp_path / "d1.csv.gz", "d1_dr3": tmp_path / "d1_dr3.csv.gz"})())


def test_crf_command_gives_a_value_for_d4_and_d1_and_the_c8_table(tmp_path, monkeypatch):
    d1, d1_dr3 = _d1_frames()
    d1.to_csv(tmp_path / "d1.csv.gz", index=False)
    d1_dr3.to_csv(tmp_path / "d1_dr3.csv.gz", index=False)
    rng = np.random.default_rng(32)
    n = 1500
    err = rng.uniform(0.05, 0.4, n)
    pd.DataFrame({"pmra": rng.normal(0, 1, n) * err * 1.2, "pmra_error": err, "pmdec": rng.normal(0, 1, n) * err * 1.2, "pmdec_error": err,
                  "parallax": -0.03 + rng.normal(0, 1, n) * err, "parallax_error": err, "tentative_parallax_bias": -0.03, "phot_g_mean_mag": rng.uniform(15, 20.9, n)}).to_csv(tmp_path / "d4.csv.gz", index=False)
    r = _crf_via_tarball(tmp_path, monkeypatch)
    assert r["d4"]["crf_error_scale"]["value"] == 1.2 and r["d1_train_qso"]["crf_error_scale"]["value"] is not None
    assert r["d1_train_qso"]["split_info"]["n_train"] > 1000 and r["c8"]["n_matched_both"] == r["d1_train_qso"]["split_info"]["n_train"]
    assert "table" in r["c8"] and {"f4", "retention"} <= set(r["c8"]["table"].columns) and r["c8"]["n_dr3_star_triggers"] > 0
    assert r["total_width_difference_d4_minus_d1"] is not None
    assert len(r["c8"]["supplement_r6"]) == 3 * len(r["c8"]["table"]) and r["d4"]["crf_error_scale"]["n_g_ge_21"] == 0 and r["d1_train_qso"]["split_info"]["truth_quality_column"] is False


def test_d1_train_counts_truth_quality_other_than_the_construction_value_and_does_not_stop():
    """Reading R13: ground_truth.csv holds only ZWARNING = 0 and sciencePrimary by construction; a column with another value is counted and reported, the run goes on."""
    d1, _ = _d1_frames(n=600)
    tr, info = F._d1_train(d1)
    assert info["truth_quality_column"] is False and F.TRUTH_QUALITY in info["truth_quality_note"]
    d1 = d1.assign(truth_quality=F.TRUTH_QUALITY)
    d1.loc[d1.index[:30], "truth_quality"] = "OTHER"
    tr, info = F._d1_train(d1)
    assert info["truth_quality_column"] is True and info["n_d1_truth_quality_other"] == 30 and 0 <= info["n_train_truth_quality_other"] <= 30
    assert len(tr) == info["n_train_without_evaluation_cones"]


def test_one_sided_triggers_count_the_objects_matched_in_one_release_only_by_class_and_candidate():
    d4, d3, tc = _c8_frames(dr4_spur=40, dr3_spur=20, spur_pm=1.5)
    r = F.choose_c8(d4, d3, tc, k=2.0, shift4=0.0, shift3=0.0)
    only4, _, t4 = _c8_frames(n_zero=100, n_star=50, dr4_spur=10, spur_pm=1.5, star_pm=5.0)  # 10 spurious zero-motion objects (15 sigma), 50 stars (50 sigma)
    _, only3, t3 = _c8_frames(n_zero=60, n_star=30, dr3_spur=6, spur_pm=1.5, star_pm=5.0)
    o = F.one_sided_triggers(r["table"], only4, only3, t4, t3, 0.0, shift3=0.0)
    by = o["dr4_only_by_candidate"].set_index("candidate")
    assert o["n_dr4_only"] == 150 and o["n_dr3_only"] == 90
    assert by.loc["0: gate", "zero_motion_n"] == 100 and by.loc["0: gate", "zero_motion_triggers"] == 10 and by.loc["0: gate", "star_triggers"] == 50
    assert by.loc["0+1: gate + k", "zero_motion_triggers"] == 0 and by.loc["0+1: gate + k", "star_triggers"] == 50  # k = 2 tames the 15-sigma spurious motion, keeps the 50-sigma stars
    assert o["dr3_only"] == {"star_n": 30, "star_triggers": 30, "zero_motion_n": 60, "zero_motion_triggers": 6}


def test_crf_command_reports_the_one_sided_objects_separately(tmp_path, monkeypatch):
    d1, d1_dr3 = _d1_frames()
    d1_dr3 = d1_dr3.drop(index=range(0, 40))  # these 40 are matched in DR4 only
    d1 = d1.drop(index=range(40, 100))  # these 60 are matched in DR3 only (the frozen train split takes about 60 % of each)
    d1.to_csv(tmp_path / "d1.csv.gz", index=False)
    d1_dr3.to_csv(tmp_path / "d1_dr3.csv.gz", index=False)
    rng = np.random.default_rng(33)
    n = 1500
    err = rng.uniform(0.05, 0.4, n)
    pd.DataFrame({"pmra": rng.normal(0, 1, n) * err * 1.2, "pmra_error": err, "pmdec": rng.normal(0, 1, n) * err * 1.2, "pmdec_error": err,
                  "parallax": -0.03 + rng.normal(0, 1, n) * err, "parallax_error": err, "tentative_parallax_bias": -0.03, "phot_g_mean_mag": rng.uniform(15, 20.9, n)}).to_csv(tmp_path / "d4.csv.gz", index=False)
    r = _crf_via_tarball(tmp_path, monkeypatch)
    c8 = r["c8"]
    assert 10 < c8["n_matched_dr4_only"] <= 40 and 10 < c8["n_matched_dr3_only"] <= 60
    assert c8["one_sided"]["n_dr4_only"] == c8["n_matched_dr4_only"] and c8["one_sided"]["n_dr3_only"] == c8["n_matched_dr3_only"]
    assert len(c8["one_sided"]["dr4_only_by_candidate"]) == len(c8["table"])


def test_crf_command_stops_at_the_value_when_d4_is_too_small(tmp_path, monkeypatch):
    d1, d1_dr3 = _d1_frames(n=400)
    d1.to_csv(tmp_path / "d1.csv.gz", index=False)
    d1_dr3.to_csv(tmp_path / "d1_dr3.csv.gz", index=False)
    d1.head(100).to_csv(tmp_path / "d4.csv.gz", index=False)  # 100 objects: no value
    r = _crf_via_tarball(tmp_path, monkeypatch)
    assert r["d4"]["crf_error_scale"]["value"] is None and "no single" in r["c8"]["note"] and "table" not in r["c8"]


# ---- ADDENDUM 5c supplement 7: D4 = the final run's stored tarball, SHA-256 pinned ---------------------------------------------------------------------------------------


def test_a_d4_tarball_with_another_sha256_stops_before_anything_is_read(tmp_path, monkeypatch):
    final = _d4_tar(tmp_path, monkeypatch, pd.DataFrame({"x": range(5)}), name="final.tar.gz")  # pins this one
    earlier = _d4_tar(tmp_path, monkeypatch, pd.DataFrame({"x": range(3)}), name="earlier.tar.gz", pin=False, table_bytes=b"not a gzip at all")  # a table that cannot even be parsed
    with pytest.raises(SystemExit) as e:
        F.read_final_d4(earlier)
    msg = str(e.value)
    assert F.sha256_file(earlier) in msg and F.D4_FINAL_TARBALL_SHA256 in msg and "not used" in msg and "nothing is read" in msg  # the hash message, not a parse error of the garbage member
    d4, info = F.read_final_d4(final)
    assert len(d4) == 5 and info["sha256_matches"] is True and info["tarball_sha256"] == info["expected_sha256"] == F.D4_FINAL_TARBALL_SHA256
    assert info["rows_in_table"] == info["rows_in_state"] == 5 and info["run"] == F.D4_FINAL_RUN


def test_the_pinned_d4_run_and_hash_are_the_final_run_and_the_prereg_says_the_same():
    assert F.D4_FINAL_RUN == 47702620476 and F.D4_FINAL_TARBALL_SHA256 == "33ee75a81dfc5514da4de8ac6c12ff5fbc8a903788b153c0086653aac5036bff"
    text = (F.HERE / "PREREG_DR4_CRITERIA_2026-12-06.md").read_text()
    assert F.D4_FINAL_TARBALL_SHA256 in text and str(F.D4_FINAL_RUN) in text  # code and the pre-registration cannot drift apart silently


def test_a_d4_table_with_another_row_count_than_its_own_state_stops(tmp_path, monkeypatch):
    tar = _d4_tar(tmp_path, monkeypatch, pd.DataFrame({"x": range(7)}), state_rows=9)
    with pytest.raises(SystemExit) as e:
        F.read_final_d4(tar)
    assert "7 data rows" in str(e.value) and "9" in str(e.value) and "no value is computed" in str(e.value)
    for name, rows in (("null_rows.tar.gz", None), ("no_rows_key.tar.gz", "absent")):
        tar = _d4_tar(tmp_path, monkeypatch, pd.DataFrame({"x": range(7)}), state_rows=rows, name=name)
        with pytest.raises(SystemExit):
            F.read_final_d4(tar)  # a state without a row count (null or no key) is no basis for the check


def test_a_d4_tarball_without_the_table_or_the_state_member_stops(tmp_path, monkeypatch):
    for members in (("state",), ("table",)):
        tar = _d4_tar(tmp_path, monkeypatch, pd.DataFrame({"x": range(4)}), members=members, name="m_" + "_".join(members) + ".tar.gz")
        with pytest.raises(SystemExit) as e:
            F.read_final_d4(tar)
        assert "lacks" in str(e.value) and "nothing is read" in str(e.value)


def test_the_crf_command_line_takes_the_tarball_records_its_sha256_and_refuses_the_old_d4_option(tmp_path, monkeypatch):
    d1, d1_dr3 = _d1_frames(n=400)
    d1.to_csv(tmp_path / "d1.csv.gz", index=False)
    d1_dr3.to_csv(tmp_path / "d1_dr3.csv.gz", index=False)
    tar = _d4_tar(tmp_path, monkeypatch, d1.head(100))  # 100 objects: no value, the command still runs to the end
    out = tmp_path / "out"
    base = ["fix_dr4_values.py", "crf", "--d1", str(tmp_path / "d1.csv.gz"), "--d1-dr3", str(tmp_path / "d1_dr3.csv.gz"), "--out", str(out)]
    monkeypatch.setattr(sys, "argv", [*base, "--d4-tarball", str(tar)])
    assert F.main() == 0
    got = json.loads((out / "crf.json").read_text())
    assert got["d4_input"]["sha256_matches"] is True and got["d4_input"]["tarball_sha256"] == F.D4_FINAL_TARBALL_SHA256 and got["d4_input"]["rows_in_table"] == 100
    inputs = {Path(x["path"]).name: x["sha256"] for x in json.loads((out / "run_info.json").read_text())["inputs"]}
    assert inputs["d4.tar.gz"] == F.D4_FINAL_TARBALL_SHA256  # the input hash of the record is the pinned one
    for old in ("--d4", "--d4-tar"):  # the old option (a CSV) and an abbreviation of the new one fail loudly (argparse: exit code 2), nothing is read
        monkeypatch.setattr(sys, "argv", [*base, old, str(tar)])
        with pytest.raises(SystemExit) as e:
            F.main()
        assert e.value.code == 2


# --- ADDENDUM 5f (a): the D2-B validation of sigma_C* by |b| layer, and the adoption rule without the densest layer (report only) ----------------------------------------------------
def _layer_stars(rng, offsets):
    """Four B 'cones' (two per layer) of isolated stars: layer |b|=5 carries ``offsets[0]`` in C*, layer |b|=45 ``offsets[1]``."""
    cones = _cstar_cones(rng, 4, per_cone=1500, names=["b0", "b1", "b2", "b3"])
    cones["b0"]["cstar"] += offsets[0]
    cones["b1"]["cstar"] += offsets[0]
    cones["b2"]["cstar"] += offsets[1]
    cones["b3"]["cstar"] += offsets[1]
    return cones, {"b0": "bm05", "b1": "bp05", "b2": "bm45", "b3": "bp45"}


def test_the_stratum_label_gives_the_absolute_latitude():
    assert (F.abs_b_of_stratum("bm05"), F.abs_b_of_stratum("bp45"), F.abs_b_of_stratum("bp11")) == (5, 45, 11)
    assert F.abs_b_of_stratum("s") is None and F.abs_b_of_stratum("") is None and F.abs_b_of_stratum("bx05") is None


def test_share_within_is_the_brute_force_share_of_its_own_bins():
    rng = np.random.default_rng(5)
    stars = pd.concat(_cstar_cones(rng, 3).values(), ignore_index=True)
    fit = F.fit_shape(F.DG.scatter_bins(stars), "F2")
    got = F.share_within(stars, fit["predict"])
    bins = F.DG.scatter_bins(stars)
    edges = np.asarray(F.DG.SCATTER_BIN_EDGES)
    idx = np.digitize(stars["G"].to_numpy(float), edges) - 1
    hits1, hits3, n = 0, 0, 0
    for g, c, i in zip(stars["G"], stars["cstar"], idx):
        if 0 <= i < len(edges) - 1 and bool(bins.loc[i, "counted"]):
            s, d = float(fit["predict"](np.array([g]))[0]), abs(c - bins.loc[i, "cstar_median"])
            n, hits1, hits3 = n + 1, hits1 + (d < s), hits3 + (d < 3 * s)
    assert got["n"] == n and got["share_1sigma"] == pytest.approx(hits1 / n) and got["share_3sigma"] == pytest.approx(hits3 / n)
    assert F.share_within(stars.iloc[0:0], fit["predict"])["n"] == 0


def test_b_layer_residuals_pool_to_the_adoption_shares_and_show_the_offset_of_a_layer():
    rng = np.random.default_rng(8)
    cones, strata = _layer_stars(rng, offsets=(0.0, 0.0))
    stars = pd.concat(cones.values(), ignore_index=True)
    bins = F.DG.scatter_bins(stars)
    fit = F.fit_shape(bins, "F2")
    layer_of = {n: f"|b|={F.abs_b_of_stratum(s)}" for n, s in strata.items()}
    lay = F.b_layer_residuals(cones, layer_of, bins, fit["predict"])
    assert set(lay) == {"|b|=5", "|b|=45"} and lay["|b|=5"]["n_cones"] == 2
    whole = F.share_within(stars, fit["predict"])
    assert sum(v["n_stars"] for v in lay.values()) == whole["n"]                       # the layers are a partition of the adoption's stars
    for k in ("share_1sigma", "share_3sigma"):
        assert sum(v["n_stars"] * v[k] for v in lay.values()) / whole["n"] == pytest.approx(whole[k])
    assert abs(lay["|b|=5"]["median_z"]) < 0.15 and 0.8 < lay["|b|=5"]["halfwidth_z"] < 1.2
    shifted, _ = _layer_stars(np.random.default_rng(8), offsets=(0.0, 0.0))
    shifted["b0"]["cstar"] += 0.02
    shifted["b1"]["cstar"] += 0.02                                                      # one layer sits 0.02 above the B-wide medians (many sigma at the bright end)
    all_shifted = pd.concat(shifted.values(), ignore_index=True)
    lay2 = F.b_layer_residuals(shifted, layer_of, F.DG.scatter_bins(all_shifted), fit["predict"])
    assert lay2["|b|=5"]["median_z"] > 0.5 > -lay2["|b|=45"]["median_z"] + 0.0 or lay2["|b|=5"]["median_z"] > lay2["|b|=45"]["median_z"] + 0.5
    assert lay2["|b|=5"]["share_3sigma"] < lay["|b|=5"]["share_3sigma"]


def test_a_layer_without_stars_gives_nan_and_no_error():
    stars = pd.concat(_cstar_cones(np.random.default_rng(2), 2).values(), ignore_index=True)
    bins = F.DG.scatter_bins(stars)
    fit = F.fit_shape(bins, "F2")
    lay = F.b_layer_residuals({"x": stars.iloc[0:0]}, {"x": "|b|=5"}, bins, fit["predict"])
    assert lay["|b|=5"]["n_stars"] == 0 and np.isnan(lay["|b|=5"]["median_z"]) and np.isnan(lay["|b|=5"]["share_3sigma"])


def _sigma_with_strata(tmp_path, monkeypatch, rows):
    """The D2 test tree with the B cones b0..b5 in the strata bm05 bp05 bm11 bp11 bm25 bp45; ``rows`` = the DR4 base rows the state records (a count) per B cone."""
    split = _d2_tree(tmp_path)
    strata = {"b0": "bm05", "b1": "bp05", "b2": "bm11", "b3": "bp11", "b4": "bm25", "b5": "bp45"}
    split["stratum"] = [strata.get(n, "bm05") for n in split["name"]]
    split.to_csv(tmp_path / "split.csv", index=False)
    monkeypatch.setattr(F, "_dr4_rows", lambda regions, name: rows.get(name))
    return strata


def test_sigma_command_reports_the_b_layers_and_the_adoption_without_the_densest_one(tmp_path, monkeypatch):
    rows = {"b0": 900, "b1": 800, "b2": 100, "b3": 100, "b4": 100, "b5": 100}
    _sigma_with_strata(tmp_path, monkeypatch, rows)
    r = _sigma(tmp_path)
    lay = r["b_by_layer_5f"]
    assert lay["report_only"] is True and set(lay["layers"]) == {"|b|=5", "|b|=11", "|b|=25", "|b|=45"} and lay["densest_layer"] == "|b|=5"
    assert lay["dr4_base_rows_by_layer"]["|b|=5"] == 1700 and lay["dr4_base_rows_by_layer"]["|b|=11"] == 200
    assert lay["layers"]["|b|=5"]["n_cones"] == 2 and lay["strata"]["bm05"]["n_cones"] == 1 and set(lay["strata"]) == {"bm05", "bp05", "bm11", "bp11", "bm25", "bp45"}
    assert sum(v["n_stars"] for v in lay["layers"].values()) == r["adoption"]["n_stars"]            # a partition of the stars the adoption uses
    wo = lay["without_densest_layer"]
    assert wo["removed_layer"] == "|b|=5" and wo["n_cones"] == 4 and set(wo["adoption"]) >= {"a_ok", "b_ok", "adopted", "reason"} and wo["dr3_reference"]["n_stars"] > 0
    assert wo["adoption"]["n_stars"] < r["adoption"]["n_stars"] and lay["cones_without_row_count"] == [] and lay["cones_unknown_layer"] == []
    assert set(r["adoption"]) >= {"a_ok", "b_ok", "adopted", "reason"} and "predict" not in json.dumps(F._strip(r), default=str)


def test_the_densest_layer_comes_from_the_state_counts_and_a_cone_without_a_count_is_listed(tmp_path, monkeypatch):
    rows = {"b0": 10, "b1": 10, "b2": 10, "b3": 10, "b4": 5000, "b5": None}
    _sigma_with_strata(tmp_path, monkeypatch, rows)
    lay = _sigma(tmp_path)["b_by_layer_5f"]
    assert lay["densest_layer"] == "|b|=25" and lay["cones_without_row_count"] == ["b5"] and lay["without_densest_layer"]["n_cones"] == 5


def test_a_stratum_label_that_is_not_a_latitude_layer_is_listed_and_never_the_densest(tmp_path, monkeypatch):
    rows = {n: 100 for n in ("b0", "b1", "b2", "b3", "b4", "b5")}
    _sigma_with_strata(tmp_path, monkeypatch, rows)
    split = pd.read_csv(tmp_path / "split.csv")
    split.loc[split["name"] == "b5", "stratum"] = "weird"
    split.to_csv(tmp_path / "split.csv", index=False)
    rows["b5"] = 10**6
    lay = _sigma(tmp_path)["b_by_layer_5f"]
    assert lay["cones_unknown_layer"] == ["b5"] and lay["densest_layer"] != "unknown" and "unknown" in lay["layers"]


# --- ADDENDUM 5f (b): the DR4 base rows per value of astrometry_origin, per region (D3) and per cone (D2) -----------------------------------------------------------------------------
def test_origin_counts_keep_the_values_as_written_and_count_every_row_once():
    df = pd.DataFrame({"astrometry_origin": ["gaia_dr4 ", "gaia_dr4", "nss_two_body_orbit", None, "", "  ", "cf_x"]})
    r = F.origin_counts(df)
    assert r == {"n_rows": 7, "column_present": True, "counts": {"<missing>": 3, "cf_x": 1, "gaia_dr4": 2, "nss_two_body_orbit": 1}}
    assert sum(r["counts"].values()) == r["n_rows"]
    assert F.origin_counts(pd.DataFrame({"x": [1, 2]})) == {"n_rows": 2, "column_present": False, "counts": {}}
    assert F.origin_counts(df.iloc[0:0]) == {"n_rows": 0, "column_present": True, "counts": {}}


def test_origin_table_has_a_line_per_cone_and_value_and_says_when_there_is_no_column_or_no_row():
    per = {"a": F.origin_counts(pd.DataFrame({"astrometry_origin": ["x", "x", "y"]})), "b": F.origin_counts(pd.DataFrame({"z": [1]})), "c": F.origin_counts(pd.DataFrame({"astrometry_origin": []}))}
    t = F.origin_table(per, {"a": {"split": "A"}, "b": {"split": "B"}, "c": {"split": "B"}})
    assert list(t["name"]) == ["a", "a", "b", "c"] and list(t["value"]) == ["x", "y", "<no column>", "<no rows>"] and list(t["n"]) == [2, 1, 1, 0] and list(t["split"]) == ["A", "A", "B", "B"]
    tot = F.origin_totals(per)
    assert tot == {"n_cones": 3, "n_rows": 4, "counts": {"x": 2, "y": 1}, "n_cones_without_the_column": 1}


def test_density_reports_the_origins_of_every_region_it_computed_and_leaves_the_decision_alone(tmp_path, monkeypatch):
    args, out = _density_inputs(tmp_path, monkeypatch)
    before = F.cmd_density(args)
    f = args.d3 / "des_1" / "dr4" / "gaia_dr3_ra1.csv"
    df = pd.read_csv(f)
    df["astrometry_origin"] = ["gaia_dr4"] * (len(df) - 7) + ["nss_two_body_orbit"] * 4 + [None] * 3
    df.to_csv(f, index=False)
    r = F.cmd_density(args)
    o = r["astrometry_origin_dr4"]
    dirs = [d for d in args.d3.iterdir() if d.is_dir()]
    n_regions = len(dirs)
    assert o["report_only"] is True and o["n_cones"] == n_regions and o["n_cones_without_the_column"] == n_regions - 1
    assert o["counts"] == {"<missing>": 3, "gaia_dr4": len(df) - 7, "nss_two_body_orbit": 4}
    assert o["n_rows"] == sum(len(pd.read_csv(d / "dr4" / "gaia_dr3_ra1.csv")) for d in dirs)
    t = pd.read_csv(out / "astrometry_origin_dr4_d3.csv")
    assert set(t["name"]) == {d.name for d in dirs} and t.loc[t["name"] == "des_1", "n"].sum() == len(df)
    assert json.dumps(F._strip(r["populations"]), sort_keys=True, default=str) == json.dumps(F._strip(before["populations"]), sort_keys=True, default=str)      # no population value moves (NaN compares by its text)


def test_ruwe_reports_the_origins_of_every_cone_by_split_and_writes_the_table(tmp_path):
    _d2_tree(tmp_path)
    f = tmp_path / "a0" / "dr4" / "gaia_dr3_ra10.0_dec20.0.csv"
    df = pd.read_csv(f)
    df["astrometry_origin"] = ["nss_acceleration_astro"] * 5 + ["gaia_dr4"] * (len(df) - 5)
    df.to_csv(f, index=False)
    out = tmp_path / "out"
    out.mkdir()
    r = F.cmd_ruwe(type("A", (), {"d2": tmp_path, "split": tmp_path / "split.csv", "out": out})())
    o = r["astrometry_origin_dr4"]
    assert o["n_cones"] == 18 and o["counts"]["nss_acceleration_astro"] == 5 and o["counts"]["gaia_dr4"] == len(df) - 5 and o["counts"]["<missing>"] == 17 * len(df)
    assert o["by_split"]["A"]["n_cones"] == 12 and o["by_split"]["B"]["n_cones"] == 6 and o["by_split"]["A"]["counts"]["nss_acceleration_astro"] == 5 and "nss_acceleration_astro" not in o["by_split"]["B"]["counts"]
    t = pd.read_csv(out / "astrometry_origin_dr4_d2.csv")
    assert {"name", "split", "stratum", "n_rows", "value", "n"} <= set(t.columns) and set(t.loc[t["name"] == "a0", "split"]) == {"A"}


# --- ADDENDUM 5f (d): the composition of the D1 truth objects without a DR4 match -------------------------------------------------------------------------------------------------------
def _d1_unmatched_dir(tmp_path, state_unmatched=None, sub="d1"):
    rep = pd.DataFrame([
        {"benchmark_id": "m1", "n_cand_15": 2, "n_within_2": 1, "sep_arcsec": 0.4},          # matched
        {"benchmark_id": "u1", "n_cand_15": 0, "n_within_2": 0, "sep_arcsec": np.nan},       # nothing within 15 arcsec
        {"benchmark_id": "u2", "n_cand_15": 0, "n_within_2": 0, "sep_arcsec": np.nan},
        {"benchmark_id": "u3", "n_cand_15": 1, "n_within_2": 0, "sep_arcsec": 2.5},          # nearest 2-3
        {"benchmark_id": "u4", "n_cand_15": 3, "n_within_2": 0, "sep_arcsec": 4.0},          # 3-5
        {"benchmark_id": "u5", "n_cand_15": 1, "n_within_2": 0, "sep_arcsec": 3.0},          # exactly 3: the bin (2, 3]
        {"benchmark_id": "u6", "n_cand_15": 1, "n_within_2": 0, "sep_arcsec": 9.0},          # 5-15
        {"benchmark_id": "u7", "n_cand_15": 2, "n_within_2": 0, "sep_arcsec": 17.0}])        # moved beyond 15
    un = pd.DataFrame({"benchmark_id": ["u1", "u2", "u3", "u4", "u5", "u6", "u7"], "truth_class": ["QSO", "STAR", "QSO", "GALAXY", "STAR", "QSO", "QSO"], "ra": 1.0, "dec": 2.0})
    d = tmp_path / sub
    d.mkdir()
    rep.to_csv(d / "match_report.csv", index=False)
    un.to_csv(d / "unmatched.csv", index=False)
    (d / "collection_state.json").write_text(json.dumps({"candidates": 99, "matched": 1, "unmatched": 7 if state_unmatched is None else state_unmatched}), encoding="utf-8")
    return d


def test_d1_unmatched_counts_the_reasons_by_class_and_puts_every_object_in_one_reason(tmp_path):
    d = _d1_unmatched_dir(tmp_path)
    r = F.cmd_d1unmatched(type("A", (), {"d1_dir": d})())
    assert r["n_unmatched"] == 7 and sum(r["by_reason"].values()) == 7 and r["inconsistent"] == [] and r["state"] == {"candidates": 99, "matched": 1, "unmatched": 7}
    br = r["by_reason"]
    assert br["no DR4 source within 15 arcsec"] == 2
    key = "sources within 15 arcsec, none within 2 arcsec after the motion: nearest "
    assert (br[key + "2-3 arcsec after the move"], br[key + "3-5 arcsec after the move"], br[key + "5-15 arcsec after the move"], br[key + "beyond 15 arcsec after the move"]) == (2, 1, 1, 1)
    cell = {(x["reason"], x["truth_class"]): x["n"] for x in r["table"]}
    assert cell[("no DR4 source within 15 arcsec", "QSO")] == 1 and cell[("no DR4 source within 15 arcsec", "STAR")] == 1 and sum(cell.values()) == 7


def test_d1_unmatched_names_an_object_the_report_matches_or_does_not_list_and_stops_on_a_wrong_state(tmp_path):
    d = _d1_unmatched_dir(tmp_path)
    un = pd.read_csv(d / "unmatched.csv")
    un = pd.concat([un, pd.DataFrame({"benchmark_id": ["m1", "ghost"], "truth_class": ["STAR", "STAR"], "ra": 1.0, "dec": 2.0})], ignore_index=True)
    un.to_csv(d / "unmatched.csv", index=False)
    (d / "collection_state.json").write_text(json.dumps({"candidates": 99, "matched": 1, "unmatched": 9}), encoding="utf-8")
    r = F.cmd_d1unmatched(type("A", (), {"d1_dir": d})())
    assert sorted(r["inconsistent"]) == ["ghost", "m1"] and r["n_unmatched"] == 9 and sum(r["by_reason"].values()) == 9
    assert r["by_reason"]["inconsistent: the report has a match"] == 1 and r["by_reason"]["inconsistent: not in match_report.csv"] == 1
    d2 = _d1_unmatched_dir(tmp_path, state_unmatched=1066, sub="d1_wrong_state")
    with pytest.raises(SystemExit, match="state says"):
        F.cmd_d1unmatched(type("A", (), {"d1_dir": d2})())
    (d2 / "unmatched.csv").unlink()
    with pytest.raises(SystemExit, match="unmatched.csv"):
        F.cmd_d1unmatched(type("A", (), {"d1_dir": d2})())


def test_d1_unmatched_command_line_writes_the_table_json_and_the_run_info_inputs(tmp_path, monkeypatch):
    d = _d1_unmatched_dir(tmp_path)
    out = tmp_path / "out"
    monkeypatch.setattr(sys, "argv", ["fix_dr4_values.py", "d1unmatched", "--d1-dir", str(d), "--out", str(out)])
    assert F.main() == 0
    assert json.loads((out / "d1unmatched.json").read_text())["n_unmatched"] == 7 and (out / "d1_unmatched_by_reason.csv").is_file()
    inputs = sorted(Path(x["path"]).name for x in json.loads((out / "run_info.json").read_text())["inputs"])
    assert inputs == ["collection_state.json", "match_report.csv", "unmatched.csv"]


# --- ADDENDUM 5h: the late-implemented checks (PREREG 3.2 doors (i) (ii), 3.3 (iii)) -----------------------------------------------------------------------------------------
def _fit_bins(f):
    g = np.arange(11.25, 20.5, 0.5)
    sig = f(g)
    return pd.DataFrame({"counted": True, "g_median": g, "sigma": sig, "se": 0.1 * sig})


@pytest.mark.parametrize("shape", F.SHAPES)
def test_a_stored_fit_gives_back_the_same_sigma_as_the_fit_it_was_written_from(shape):
    fit = F.fit_shape(_fit_bins(lambda g: 0.004 + 0.0004 * np.exp(1.03 * (g - 15.0))), shape)
    back = F.predict_from_fit(json.loads(json.dumps(F._strip(fit))))  # through JSON, as sigma.json is read
    g = np.array([9.0, 12.3, 15.0, 18.7, 20.5, 21.5])
    assert np.allclose(back(g), fit["predict"](g), rtol=1e-12, atol=0.0)


def test_host5_counts_flags_only_what_is_strictly_beyond_five_sigma_and_ignores_what_has_no_value():
    sigma = lambda g: np.full(len(g), 0.01)  # noqa: E731
    g = np.array([12.1, 12.2, 12.3, 12.4, 12.45, 30.0, 12.2, np.nan, 12.2])  # bin 12.0-12.5; 30.0 is outside every bin
    c = np.array([0.0501, -0.0501, 0.05, 0.0, 0.1, 0.2, np.nan, 0.2, -0.2])  # |C*| / 0.01: 5.01 5.01 5.0 0 10 20 nan 20 20
    t = F.host5_counts(g, c, sigma)
    row = t[(t.g_lo == 12.0)].iloc[0]
    assert (row.n, row.k) == (6, 4)  # counted: 12.1, 12.2, 12.3, 12.4, 12.45 and the last 12.2 (the one without C* and the one without G are out); flagged: 5.01 twice, 10 and 20 (exactly 5.0 is not beyond 5)
    assert t.loc[t.g_lo != 12.0, ["n", "k"]].to_numpy().sum() == 0  # the source at G 30 and the one without G are in no bin
    assert F.host5_counts(g, c, lambda x: np.zeros(len(x)))["n"].sum() == 0  # sigma = 0: no source has a usable sigma, nothing is invented


def _tab(n3, k3, n4, k4, lo=12.0):
    mk = lambda n, k: pd.DataFrame({"g_lo": [lo + 0.5 * i for i in range(len(n))], "g_hi": [lo + 0.5 * (i + 1) for i in range(len(n))], "n": n, "k": k})  # noqa: E731
    return mk(n4, k4), mk(n3, k3)


def test_the_flag_share_ratio_must_lie_in_half_to_two_in_every_bin_with_a_hundred_sources_in_both_releases():
    t4, t3 = _tab([1000, 1000, 1000], [50, 50, 50], [1000, 1000, 1000], [50, 100, 25])  # ratios 1, 2, 0.5: the edges are inside
    r = F.host5_compare(t4, t3)
    assert r["all_bins"]["passes"] is True and r["all_bins"]["n_bins_evaluated"] == 3
    t4, t3 = _tab([1000, 1000, 1000], [50, 50, 50], [1000, 1000, 1000], [50, 101, 25])  # 2.02 is outside
    r = F.host5_compare(t4, t3)
    assert r["all_bins"]["passes"] is False and [b["g_lo"] for b in r["all_bins"]["failing_bins"]] == [12.5]
    t4, t3 = _tab([1000, 1000], [50, 50], [1000, 1000], [50, 24])  # 0.48
    assert F.host5_compare(t4, t3)["all_bins"]["passes"] is False


def test_a_bin_with_fewer_than_a_hundred_sources_in_either_release_is_listed_and_not_judged():
    t4, t3 = _tab([1000, 99, 1000], [50, 5, 50], [1000, 1000, 99], [50, 500, 50])  # the wild ratios sit in bins with 99 sources in one release
    r = F.host5_compare(t4, t3)
    assert r["all_bins"]["n_bins_evaluated"] == 1 and r["all_bins"]["passes"] is True
    assert [bool(b["evaluated"]) for b in r["bins"]] == [True, False, False] and len(r["bins"]) == 3
    t4, t3 = _tab([50, 99], [5, 5], [1000, 1000], [50, 50])
    assert F.host5_compare(t4, t3)["all_bins"]["passes"] is None  # no bin with enough sources: not verified, neither passed nor failed


def test_the_ratio_of_two_empty_flag_shares_is_one_and_a_new_flag_where_dr3_has_none_is_out_of_range():
    t4, t3 = _tab([1000, 1000], [0, 0], [1000, 1000], [0, 0])
    assert F.host5_compare(t4, t3)["all_bins"]["passes"] is True
    t4, t3 = _tab([1000, 1000], [0, 0], [1000, 1000], [0, 1])
    r = F.host5_compare(t4, t3)
    assert r["all_bins"]["passes"] is False and r["all_bins"]["failing_bins"][0]["g_lo"] == 12.5
    t4, t3 = _tab([1000], [10], [1000], [0])  # DR4 flags nothing where DR3 flags some: ratio 0
    assert F.host5_compare(t4, t3)["all_bins"]["passes"] is False


def test_the_verdict_is_given_for_the_sigma_fit_range_too_and_the_pooled_ratio_is_beside_it():
    t4, t3 = _tab([1000] * 4, [50] * 4, [1000] * 4, [50, 50, 50, 500], lo=19.0)  # the last bin (20.5-21) is beyond the fit range 11-20.5
    r = F.host5_compare(t4, t3, fit_range=(11.0, 20.5))
    assert r["all_bins"]["passes"] is False and r["inside_sigma_fit_range"]["passes"] is True and r["inside_sigma_fit_range"]["n_bins_evaluated"] == 3
    assert r["pooled_evaluated_bins"]["n_dr3"] == 4000 and r["pooled_evaluated_bins"]["k_dr4"] == 650


def test_the_dr3_cstar_is_the_excess_factor_minus_the_colour_term():
    import gaia_assumptions as GA

    ga = GA.for_release("DR3")
    df = pd.DataFrame({"bp_rp": [1.0, np.nan, 0.2], "phot_bp_rp_excess_factor": [ga.cstar_correction(1.0) + 0.3, 1.2, np.nan]})
    c = F.cstar_dr3(df)
    assert c[0] == pytest.approx(0.3) and np.isnan(c[1]) and np.isnan(c[2])


def test_the_truth_groups_are_the_white_dwarf_and_the_hot_subdwarf_subclasses_and_nothing_else():
    g = F.truth_group(["WD", "CarbonWD", "sdB", "sdO", "sdOB", "sdM", "K5", "CV", "", None, "A0"])
    assert g.tolist() == ["WD", "WD", "HS", "HS", "HS", "", "", "", "", "", ""]


def _gate(n_wd=40, n_hs=0, p3=0.9, p4=0.9, seed=3):
    rng = np.random.default_rng(seed)
    n = n_wd + n_hs
    grp = np.array(["WD"] * n_wd + ["HS"] * n_hs, dtype=object)
    def cs(p):
        ok = rng.random(n) < p
        return np.where(ok, 0.3, 1.5)
    return cs(p3), cs(p4), grp


def test_the_gate_pass_rate_of_dr4_must_be_within_two_points_of_dr3_over_the_same_objects():
    c3 = np.r_[np.full(90, 0.2), np.full(10, 1.0)]  # 90 % pass in DR3
    grp = np.array(["WD"] * 100, dtype=object)
    ok = F.gate_pass_rates(c3, np.r_[np.full(88, 0.2), np.full(12, 1.0)], grp)  # 88 %: exactly 2 points lower
    assert ok["verdict"]["passes"] is True and ok["union"]["difference"] == pytest.approx(-0.02)
    bad = F.gate_pass_rates(c3, np.r_[np.full(87, 0.2), np.full(13, 1.0)], grp)
    assert bad["verdict"]["passes"] is False
    up = F.gate_pass_rates(c3, np.full(100, 0.1), grp)
    assert up["verdict"]["passes"] is True and up["union"]["pairs"] == {"both": 90, "dr3_only": 0, "dr4_only": 10, "neither": 0}


def test_the_cstar_cut_of_the_gate_is_the_one_the_classifier_uses_and_a_value_on_the_cut_does_not_pass():
    import importlib.util

    spec = importlib.util.spec_from_file_location("physical_axis", F.V2 / "Classifier" / "axes" / "physical.py")
    src = Path(spec.origin).read_text(encoding="utf-8")
    assert f"HSD_MAX_ABS_CSTAR = {F.GATE_ABS_CSTAR}" in src  # the hot-subdwarf evidence (Culpan+2022 Table 1) is where the 0.6 comes from; a change there must come here
    grp = np.array(["WD"] * 40, dtype=object)
    r = F.gate_pass_rates(np.r_[np.full(20, 0.59), np.full(20, 0.6)], np.r_[np.full(20, -0.59), np.full(20, -0.6)], grp)
    assert r["union"]["pass_dr3"] == 20 and r["union"]["pass_dr4"] == 20  # |C*| < 0.6, not <=; the sign does not matter


def test_fewer_than_thirty_matched_objects_are_not_verified_and_a_missing_cstar_is_no_pass():
    c3, c4, grp = _gate(n_wd=29)
    r = F.gate_pass_rates(c3, c4, grp)
    assert r["verdict"]["passes"] is None and "not verified" in r["verdict"]["reason"]
    c3 = np.full(40, 0.2)
    c4 = np.r_[np.full(30, 0.2), np.full(10, np.nan)]  # ten objects without a DR4 C*: the gate gives them no evidence
    grp = np.array(["WD"] * 40, dtype=object)
    r = F.gate_pass_rates(c3, c4, grp)
    assert r["union"]["rate_dr4"] == pytest.approx(0.75) and r["union"]["n_without_cstar_dr4"] == 10 and r["verdict"]["passes"] is False
    assert r["union"]["with_cstar_in_both"] == {"n": 30, "rate_dr3": 1.0, "rate_dr4": 1.0}  # beside it, over the objects with a value in both: no loss of the value itself


def test_the_gate_verdict_counts_white_dwarfs_and_hot_subdwarfs_together_and_splits_them_beside_it():
    c3, c4, grp = _gate(n_wd=20, n_hs=15)
    r = F.gate_pass_rates(c3, c4, grp)
    assert r["union"]["n_matched_both"] == 35 and r["WD"]["n_matched_both"] == 20 and r["HS"]["n_matched_both"] == 15 and r["verdict"]["passes"] is not None
    stars_only = F.gate_pass_rates(np.full(50, 0.2), np.full(50, 0.2), np.array([""] * 50, dtype=object))
    assert stars_only["union"]["n_matched_both"] == 0 and stars_only["verdict"]["passes"] is None  # other stars are in neither group


def test_ruwe_layers_gives_the_difference_and_the_source_counts_per_stratum_per_abs_b_and_per_sign():
    rng = np.random.default_rng(8)
    strata = ["bm05", "bm05", "bp05", "bp05", "bm45", "bp45"]
    cones = [_ruwe_cone(rng, 0.08, 0.08 + 0.01 * i) for i in range(6)]
    rows = F.ruwe_layers(cones, strata)
    by = {(r["kind"], r["layer"]): r for r in rows}
    assert {r["kind"] for r in rows} == {"stratum", "abs_b", "sign"}
    assert by[("stratum", "bm05")]["n_cones"] == 2 and by[("abs_b", "5")]["n_cones"] == 4 and by[("sign", "north")]["n_cones"] == 3 and by[("sign", "south")]["n_cones"] == 3
    assert by[("abs_b", "5")]["n_dr4"] == by[("stratum", "bm05")]["n_dr4"] + by[("stratum", "bp05")]["n_dr4"]
    pooled = F.ruwe_share_difference(cones, n_boot=1)
    total = sum(r["n_dr4"] for r in rows if r["kind"] == "sign")
    assert total == pooled["filter_rows"]["dr4_kept_by_filter"] and by[("stratum", "bm45")]["difference"] == pytest.approx(
        F.ruwe_share_difference([cones[4]], n_boot=1)["difference"])


def test_the_door_commands_run_on_synthetic_folders_and_leave_run_info(tmp_path, monkeypatch):
    split = _d2_tree(tmp_path)
    out = tmp_path / "out"
    monkeypatch.setattr(sys, "argv", ["fix_dr4_values.py", "sigma", "--d2", str(tmp_path), "--split", str(tmp_path / "split.csv"), "--out", str(out)])
    assert F.main() == 0
    sigma = json.loads((out / "sigma.json").read_text())
    out5 = tmp_path / "out5"
    monkeypatch.setattr(sys, "argv", ["fix_dr4_values.py", "door5", "--d2", str(tmp_path), "--sigma", str(out / "sigma.json"), "--out", str(out5)])
    assert F.main() == 0
    d5 = json.loads((out5 / "door5.json").read_text())
    assert d5["cones"]["used"] == sigma["cones_B"]["used"] and d5["sigma_adopted"] == sigma["adoption"]["adopted"] and d5["sigma_fit"] == sigma["fit"]
    assert d5["all_bins"]["passes"] in (True, False, None) and len(d5["bins"]) == len(F.HOST5_EDGES) - 1 and d5["n_sources"]["dr4_with_cstar_in_bins"] > 0
    assert {Path(x["path"]).name for x in json.loads((out5 / "run_info.json").read_text())["inputs"]} >= {"sigma.json", "collection_state.json"}
    # ruwelayers: strata written into the split file
    strata = ["bm05", "bm11", "bp05", "bp11"] * 5
    split.assign(stratum=strata[: len(split)]).to_csv(tmp_path / "split.csv", index=False)
    outl = tmp_path / "outl"
    monkeypatch.setattr(sys, "argv", ["fix_dr4_values.py", "ruwelayers", "--d2", str(tmp_path), "--split", str(tmp_path / "split.csv"), "--out", str(outl)])
    assert F.main() == 0
    rl = json.loads((outl / "ruwelayers.json").read_text())
    assert rl["n_cones"] == 18 and {r["layer"] for r in rl["layers"] if r["kind"] == "stratum"} == {"bm05", "bm11", "bp05", "bp11"} and (outl / "run_info.json").exists()


def test_the_wd_door_command_reads_only_the_train_objects_matched_in_both_releases(tmp_path, monkeypatch):
    ids = [f"TRD{i:06d}" for i in range(300)]
    subclass = ["WD"] * 60 + ["sdB"] * 5 + ["K5"] * 100 + ["WD"] * 10 + ["F5"] * 125
    truth = pd.DataFrame({"benchmark_id": ids, "truth_class": "STAR", "subclass": subclass})
    truth.to_csv(tmp_path / "truth.csv", index=False)
    rng = np.random.default_rng(5)
    import gaia_assumptions as GA

    ga3 = GA.for_release("DR3")
    d3 = pd.DataFrame({"benchmark_id": ids[:290], "bp_rp": 0.0, "E(BP/RP)": ga3.cstar_correction(0.0) + np.where(rng.random(290) < 0.9, 0.2, 1.4)})  # 10 ids with no DR3 match
    d4 = pd.DataFrame({"benchmark_id": ids, "phot_bp_rp_excess_factor_corr": np.where(rng.random(300) < 0.9, 0.2, 1.4), "truth_class": "STAR"})
    d3.to_csv(tmp_path / "d3.csv.gz", index=False)
    d4.to_csv(tmp_path / "d4.csv.gz", index=False)
    monkeypatch.setattr(F, "_train_lookup", lambda: {i: ("train" if k < 280 else "test") for k, i in enumerate(ids)})  # the last 20 objects are test objects: never read
    out = tmp_path / "out"
    monkeypatch.setattr(sys, "argv", ["fix_dr4_values.py", "doorwd", "--d1", str(tmp_path / "d4.csv.gz"), "--d1-dr3", str(tmp_path / "d3.csv.gz"), "--truth", str(tmp_path / "truth.csv"), "--out", str(out)])
    assert F.main() == 0
    r = json.loads((out / "doorwd.json").read_text())
    assert r["union"]["n_matched_both"] == 60 + 5 + 10 - 0 - 0  # 75 white dwarfs and hot subdwarfs, all inside the train rows 0-279 and the DR3 rows 0-289 (the 10 WD at 165-174 included)
    assert r["WD"]["n_matched_both"] == 70 and r["HS"]["n_matched_both"] == 5 and r["verdict"]["passes"] in (True, False)
    assert r["d1_split_info"]["n_train"] == 280 and (out / "run_info.json").exists()
