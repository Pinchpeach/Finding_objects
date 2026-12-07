"""ADDENDUM 5k (``newtag``) of ``fix_dr4_reports.py`` on synthetic data, and the pins between the report tool and the classifier's CLOSE_COMPANION tag.

The definition (committed in e6df214, before any value) is pinned to a computation: which DR4 marks a source gets once the environment origin is a mark, the recovery of DR3-flagged sources
with and without it, the share of its sources that were not DR3-flagged, the overall shares, the identity with the stored ``ruwefate.json``, the whole-number arithmetic of the three
predictions, and that the shared cone reading (moved out of ``cmd_ruwefate``) still gives ``ruwefate`` what it gave.  No stored value is read here.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

V2 = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(V2 / "benchmark" / "gaia_dr4"))
import fix_dr4_reports as R  # noqa: E402
import fix_dr4_values as F  # noqa: E402

ORD, ENV, NSS, CF = "all_source_astrometry", "gaia_source_environment", "nss", "crowded_field_source"


def _rows(spec):
    """``spec`` = [(flag3, origin4, state, ruwe4, count), ...] -> a ruwefate_rows-like table (only the columns newtag reads, plus the ones ruwefate_summary reads)."""
    out = []
    for flag3, origin, state, ruwe4, n in spec:
        out += [{"flag3": flag3, "origin4": origin, "state": state, "ruwe4": ruwe4, "claimed_twice": False, "pm_offset_gt_0p25": False, "pm_known": state != "no_match"}] * n
    return pd.DataFrame(out)


# 20 sources, every kind in both DR3 groups, counts all different so that a swapped cell shows
SPEC = [
    (True, ENV, "none_ruwe_missing", np.nan, 3), (True, ENV, "ASTROMETRIC_BINARY", 2.0, 1), (True, ORD, "ASTROMETRIC_BINARY", 1.5, 2), (True, NSS, "NSS_BINARY", np.nan, 1),
    (True, ORD, "none", 1.0, 2), (True, "no_match", "no_match", np.nan, 1),
    (False, ENV, "none", 1.0, 1), (False, ENV, "none_ruwe_missing", np.nan, 4), (False, ORD, "none", 1.0, 2), (False, ORD, "ASTROMETRIC_BINARY", 1.3, 1),
    (False, CF, "none_ruwe_missing", np.nan, 1), (False, "no_match", "no_match", np.nan, 1),
]


def test_the_kind_of_each_source_follows_the_origin_and_the_state():
    rows = _rows([(True, ENV, "none_ruwe_missing", np.nan, 1), (True, ENV, "none", 1.0, 1), (True, ENV, "ASTROMETRIC_BINARY", 2.0, 1), (True, NSS, "NSS_BINARY", np.nan, 1),
                  (True, ORD, "ASTROMETRIC_BINARY", 2.0, 1), (True, CF, "ASTROMETRIC_BINARY", 2.0, 1), (True, ORD, "none", 1.0, 1), (True, ORD, "none_ruwe_missing", np.nan, 1),
                  (True, "other", "none_ruwe_missing", np.nan, 1), (True, "no_match", "no_match", np.nan, 1)])
    assert R.newtag_kind(rows).tolist() == ["env_only", "env_only", "env_and_ruwe_tag", "nss_only", "ruwe_tag_only", "ruwe_tag_only", "no_tag", "no_tag", "no_tag", "no_match"]
    assert set(R.NEWTAG_KINDS) == {"ruwe_tag_only", "nss_only", "env_only", "env_and_ruwe_tag", "no_tag", "no_match"} and set(R.NEWTAG_TAGGED) == set(R.NEWTAG_KINDS) - {"no_tag", "no_match"}
    assert R.ENV == "gaia_source_environment"


def test_the_summary_counts_the_recovery_the_new_tag_sources_and_the_overall_shares():
    s = R.newtag_summary(_rows(SPEC))
    assert s["n_dr3_g_le_18"] == 20 and s["n_flagged_dr3"] == 10 and s["n_new_tag_sources"] == 9  # 3 + 1 environment sources among the flagged, 1 + 4 among the others... plus the 1 flagged env with the RUWE tag
    a = s["a_recovery"]
    # flagged: old tags = 2 (ORD, RUWE tag) + 1 (ENV with RUWE tag) + 1 (NSS) = 4; with the new tag + the 3 environment sources without a RUWE = 7
    assert (a["without_new_tag"]["k"], a["without_new_tag"]["n"]) == (4, 10) and (a["with_new_tag"]["k"], a["with_new_tag"]["n"]) == (7, 10)
    assert {k: v["k"] for k, v in a["kinds_among_flagged"].items()} == {"ruwe_tag_only": 2, "nss_only": 1, "env_only": 3, "env_and_ruwe_tag": 1, "no_tag": 2, "no_match": 1}
    b = s["b_new_tag_sources"]  # the environment sources: 4 flagged (3 + 1), 5 not flagged
    assert (b["dr3_ruwe_le_1p4"]["k"], b["dr3_ruwe_le_1p4"]["n"]) == (5, 9) and (b["dr3_ruwe_gt_1p4"]["k"], b["dr3_ruwe_gt_1p4"]["n"]) == (4, 9)
    assert {k: v["k"] for k, v in b["kinds_among_unflagged"].items()} == {"ruwe_tag_only": 1, "nss_only": 0, "env_only": 5, "env_and_ruwe_tag": 0, "no_tag": 3, "no_match": 1}
    c = s["c_overall"]
    assert (c["dr3_flag_share_all"]["k"], c["dr3_flag_share_all"]["n"]) == (10, 20) and (c["dr3_flag_share_matched"]["k"], c["dr3_flag_share_matched"]["n"]) == (9, 18)
    assert [(c[k]["k"], c[k]["n"]) for k in ("dr4_old_tag_share_all", "dr4_old_tag_share_matched")] == [(5, 20), (5, 18)]  # 4 flagged + 1 not flagged carry an old tag; "all" counts the unmatched, "matched" not
    assert [(c[k]["k"], c[k]["n"]) for k in ("dr4_new_tag_share_all", "dr4_new_tag_share_matched")] == [(13, 20), (13, 18)]  # 7 flagged + the 5 environment and the 1 RUWE-tag source of the others
    assert c["cross_dr3_flag_by_dr4_kind"]["dr3_flagged"] == {"ruwe_tag_only": 2, "nss_only": 1, "env_only": 3, "env_and_ruwe_tag": 1, "no_tag": 2, "no_match": 1}
    assert c["cross_dr3_flag_by_dr4_kind"]["dr3_not_flagged"] == {"ruwe_tag_only": 1, "nss_only": 0, "env_only": 5, "env_and_ruwe_tag": 0, "no_tag": 3, "no_match": 1}
    assert all(v["share"] is None and v["note"] == "n<30" for v in (c["dr3_flag_share_all"], b["dr3_ruwe_le_1p4"]))  # 20 and 9 are below the printing limit; the counts above stand


def test_a_share_is_printed_with_its_wilson_interval_from_thirty_values_on():
    s = R.newtag_summary(_rows([(f, o, st, r, n * 10) for f, o, st, r, n in SPEC]))
    b = s["b_new_tag_sources"]["dr3_ruwe_le_1p4"]
    assert (b["k"], b["n"]) == (50, 90) and b["share"] == pytest.approx(50 / 90) and b["wilson95"][0] < b["share"] < b["wilson95"][1]
    assert s["a_recovery"]["with_new_tag"]["share"] == pytest.approx(0.7)
    small = R.newtag_summary(_rows([(True, ENV, "none_ruwe_missing", np.nan, 29), (False, ORD, "none", 1.0, 29)]))
    assert small["a_recovery"]["with_new_tag"]["share"] is None and small["a_recovery"]["with_new_tag"]["wilson95"] is None
    exactly = R.newtag_summary(_rows([(True, ENV, "none_ruwe_missing", np.nan, 30), (False, ORD, "none", 1.0, 3)]))
    assert exactly["a_recovery"]["with_new_tag"]["share"] == 1.0  # n = 30 is printed


def test_the_ruwe_of_environment_sources_is_counted_with_a_strict_limit():
    rows = _rows([(True, ENV, "none", 1.0, 2), (True, ENV, "none", R.F.RUWE_B, 3), (True, ENV, "ASTROMETRIC_BINARY", 1.2, 4), (True, ENV, "none_ruwe_missing", np.nan, 5), (True, ORD, "ASTROMETRIC_BINARY", 3.0, 6)])
    c = R.newtag_summary(rows)["check_environment_ruwe"]
    assert c == {"environment_sources": 14, "with_finite_dr4_ruwe": 9, "with_dr4_ruwe_above_limit": 4}  # 1.158488 itself is not above the limit; the ordinary source is not an environment one


def test_the_new_tag_changes_nothing_for_sources_that_are_not_environment_ones():
    base = _rows([(True, ORD, "ASTROMETRIC_BINARY", 2.0, 4), (True, NSS, "NSS_BINARY", np.nan, 3), (True, ORD, "none", 1.0, 2), (False, CF, "ASTROMETRIC_BINARY", 1.5, 5), (False, ORD, "none", 1.0, 6)])
    s = R.newtag_summary(base)
    assert s["a_recovery"]["without_new_tag"]["k"] == s["a_recovery"]["with_new_tag"]["k"] == 7 and s["n_new_tag_sources"] == 0
    assert s["c_overall"]["dr4_old_tag_share_all"]["k"] == s["c_overall"]["dr4_new_tag_share_all"]["k"] == 12
    assert s["b_new_tag_sources"]["dr3_ruwe_le_1p4"]["n"] == 0 and s["b_new_tag_sources"]["dr3_ruwe_le_1p4"]["share"] is None


def test_the_predictions_use_whole_number_arithmetic_at_their_boundaries():
    def summ(with_k, with_n, env_unflagged, env_n, k3, k4):
        c = R._wcell
        return {"a_recovery": {"with_new_tag": c(with_k, with_n)}, "b_new_tag_sources": {"dr3_ruwe_le_1p4": c(env_unflagged, env_n)},
                "c_overall": {"dr3_flag_share_matched": c(k3, 1000), "dr4_new_tag_share_matched": c(k4, 1000)}}

    p = R.predict_5k(summ(3799, 4332, 50, 100, 80, 120))
    assert p["P-5k-1_with_new_tag_is_3799_of_4332"]["right"] is True and p["P-5k-2_new_tag_sources_unflagged_share_at_least_half"]["right"] is True
    assert p["P-5k-3_dr4_share_with_new_tag_at_least_1p5_times_dr3"]["right"] is True  # 2 * 120 = 3 * 80: exactly 1.5 times counts
    assert [p["P-5k-3_dr4_share_with_new_tag_at_least_1p5_times_dr3"][k]["k"] for k in ("dr3", "dr4_with_new_tag")] == [80, 120] and p["P-5k-1_with_new_tag_is_3799_of_4332"]["cell"]["k"] == 3799
    q = R.predict_5k(summ(3798, 4332, 49, 100, 80, 119))
    assert q["P-5k-1_with_new_tag_is_3799_of_4332"]["right"] is False and q["P-5k-2_new_tag_sources_unflagged_share_at_least_half"]["right"] is False
    assert q["P-5k-3_dr4_share_with_new_tag_at_least_1p5_times_dr3"]["right"] is False
    assert R.predict_5k(summ(3799, 4333, 50, 100, 80, 120))["P-5k-1_with_new_tag_is_3799_of_4332"]["right"] is False  # the denominator counts too
    r = R.predict_5k(summ(0, 0, 0, 0, 0, 0))
    assert r["P-5k-2_new_tag_sources_unflagged_share_at_least_half"]["right"] is None and r["P-5k-3_dr4_share_with_new_tag_at_least_1p5_times_dr3"]["right"] is None
    assert R.P5K1_EXPECTED == (3799, 4332)


def test_the_identity_with_the_stored_ruwefate_stops_the_run_when_it_fails():
    s = R.newtag_summary(_rows(SPEC))
    stored = {"radius_0.5": {"all": {"b_recovery_any_tag": {"k": 4, "n": 10}, "n_dr3_g_le_18": 20}}}
    R.check_against_stored_ruwefate(s, stored, 0.5)  # equal: no output, no stop
    for k, n, tot in ((5, 10, 20), (4, 11, 20), (4, 10, 21)):
        bad = {"radius_0.5": {"all": {"b_recovery_any_tag": {"k": k, "n": n}, "n_dr3_g_le_18": tot}}}
        with pytest.raises(SystemExit, match="not those of ruwefate"):
            R.check_against_stored_ruwefate(s, bad, 0.5)
    with pytest.raises(KeyError):
        R.check_against_stored_ruwefate(s, stored, 1.0)  # a radius the stored file does not have is not silently accepted
    two = {"radius_0.5": {"all": {"b_recovery_any_tag": {"k": 9, "n": 10}, "n_dr3_g_le_18": 20}}, "radius_1": {"all": {"b_recovery_any_tag": {"k": 4, "n": 10}, "n_dr3_g_le_18": 20}}}
    R.check_against_stored_ruwefate(s, two, 1.0)  # each radius is compared with its own stored value
    with pytest.raises(SystemExit, match="not those of ruwefate"):
        R.check_against_stored_ruwefate(s, two, 0.5)


def test_ruwefate_rows_now_carries_the_dr4_ruwe_of_the_match_and_nothing_else_changes():
    ra3 = 10.0 + np.arange(4) * 20.0 / 3600
    d3 = pd.DataFrame({"ra": ra3, "dec": 0.0, "phot_g_mean_mag": 15.0, "ruwe": [2.0, 2.0, 2.0, 2.0]})
    d4 = pd.DataFrame({"ra": ra3[:3] + 0.1 / 3600, "dec": 0.0, "ruwe": [1.2, np.nan, 0.9], "astrometry_origin": [ORD, ENV, ORD], "pmra": 0.0, "pmdec": 0.0})
    r = R.ruwefate_rows(d3, d4, 0.5)
    assert r["ruwe4"].tolist()[:3] == [1.2, pytest.approx(np.nan, nan_ok=True), 0.9] and np.isnan(r["ruwe4"].iloc[3]) and np.isnan(r["ruwe4"].iloc[1])
    assert r["state"].tolist() == ["ASTROMETRIC_BINARY", "none_ruwe_missing", "none", "no_match"] and r["origin4"].tolist() == [ORD, ENV, ORD, "no_match"]


# --- the classifier and this tool count the same thing -----------------------------------------------------------------------------------------------------------------
def _classifier():
    spec = importlib.util.spec_from_file_location("v2_subclass_for_5k", V2 / "Classifier" / "subclass.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_the_report_tool_and_the_classifier_use_the_same_origin_and_the_same_rows_get_the_tag():
    sc = _classifier()
    assert sc.CLOSE_COMPANION_ORIGINS_BY_RELEASE["DR4"] == (R.ENV,) and R.orig_group([R.ENV])[0] == R.ENV
    # every origin group of the tool: the classifier tags exactly the environment group of a DR4 row (offline count and classifier agree on which rows these are)
    for origin, group in (("all_source_astrometry", ORD), ("gaia_source_environment", ENV), ("nss_two_body_orbit", NSS), ("crowded_field_source", CF), ("", "other"), ("something_new", "other")):
        assert R.orig_group([origin])[0] == group
        tagged = sc.close_companion_here({"gaia_dr3__gaia_release": "DR4", "gaia_dr3__astrometry_origin": origin})
        assert tagged == (group == ENV)


# --- the command on a synthetic D2 folder: the shared cone reading also still gives ruwefate its output ----------------------------------------------------------------
def _write_pair(root: Path, name: str, d3: pd.DataFrame, d4: pd.DataFrame, n3: int | None = None, n4: int | None = None):
    for sub, df in (("dr3", d3), ("dr4", d4)):
        d = root / name / sub
        d.mkdir(parents=True, exist_ok=True)
        df.to_csv(d / "gaia_dr3_ra10.0_dec20.0.csv", index=False)


def _cone(env_flagged: int, env_plain: int, ord_flagged: int, plain: int, far_env: int = 0):
    """One cone: DR3 sources 20 arcsec apart, each with a DR4 source 0.1 arcsec away; the first ``env_flagged`` are flagged (RUWE 2) with an environment match, the next ``env_plain`` are not flagged with an
    environment match, then ``ord_flagged`` flagged with an ordinary match and RUWE 3, and ``plain`` unflagged ordinary matches with RUWE 1.  ``far_env`` more flagged sources have an environment match
    0.8 arcsec away: found at the 1 arcsec radius only."""
    kinds = [(2.0, ENV, np.nan, 0.1)] * env_flagged + [(1.0, ENV, np.nan, 0.1)] * env_plain + [(2.0, ORD, 3.0, 0.1)] * ord_flagged + [(1.0, ORD, 1.0, 0.1)] * plain + [(2.0, ENV, np.nan, 0.8)] * far_env
    ra = 10.0 + np.arange(len(kinds)) * 20.0 / 3600
    d3 = pd.DataFrame({"ra": ra, "dec": 0.0, "phot_g_mean_mag": 15.0, "ruwe": [k[0] for k in kinds]})
    d4 = pd.DataFrame({"ra": ra + np.array([k[3] for k in kinds]) / 3600, "dec": 0.0, "ruwe": [k[2] for k in kinds], "astrometry_origin": [k[1] for k in kinds], "pmra": 0.0, "pmdec": 0.0})
    return d3, d4


def test_newtag_and_ruwefate_run_on_a_synthetic_d2_folder_and_agree_with_each_other(tmp_path):
    d2 = tmp_path / "d2"
    d2.mkdir()
    cones = {"c_a": _cone(40, 35, 30, 10), "c_b": _cone(0, 31, 5, 60, far_env=2)}
    for name, (d3, d4) in cones.items():
        _write_pair(d2, name, d3, d4)
    pd.DataFrame({"name": ["c_a", "c_b", "c_missing"], "stratum": ["bm05", "bp45", "bp45"], "split": ["A", "B", "B"]}).to_csv(tmp_path / "split.csv", index=False)
    a = type("A", (), {"d2": d2, "split": tmp_path / "split.csv", "ruwefate": tmp_path / "ruwefate.json"})()
    fate = R.cmd_ruwefate(a)
    assert fate["n_cones"] == 2 and fate["dropped"] == {"c_missing": "missing dr3 or dr4 file"} and fate["radius_0.5"]["all"]["n_flagged_dr3"] == 77  # 75 matched + the 2 that only the 1 arcsec radius matches
    assert fate["radius_0.5"]["all"]["b_recovery_any_tag"]["k"] == 35 and fate["radius_0.5"]["by_layer"].keys() == {"|b|=5", "|b|=45"}  # ordinary flagged with RUWE 3: 30 + 5 recover; environment ones do not
    (tmp_path / "ruwefate.json").write_text(json.dumps(fate), encoding="utf-8")
    out = R.cmd_newtag(a)
    s = out["radius_0.5"]["all"]
    assert s["n_new_tag_sources"] == 106 and (s["a_recovery"]["without_new_tag"]["k"], s["a_recovery"]["without_new_tag"]["n"]) == (35, 77)
    assert (s["a_recovery"]["with_new_tag"]["k"], s["a_recovery"]["with_new_tag"]["n"]) == (75, 77)  # every matched flagged source is tagged once the environment origin counts; 2 have no match at 0.5 arcsec
    assert (s["b_new_tag_sources"]["dr3_ruwe_le_1p4"]["k"], s["b_new_tag_sources"]["dr3_ruwe_le_1p4"]["n"]) == (66, 106)
    assert set(out["radius_0.5"]["by_split"]) == {"A", "B"} and out["radius_0.5"]["by_split"]["A"]["n_new_tag_sources"] == 75 and out["radius_1"]["all"]["n_new_tag_sources"] == 108
    assert (out["radius_1"]["all"]["a_recovery"]["with_new_tag"]["k"], out["radius_1"]["all"]["a_recovery"]["with_new_tag"]["n"]) == (77, 77)  # the second radius sees the 2 far sources
    assert out["predictions"]["P-5k-1_with_new_tag_is_3799_of_4332"]["right"] is False and out["predictions"]["P-5k-1_with_new_tag_is_3799_of_4332"]["cell"]["n"] == 77 and out["predictions"]["P-5k-1_with_new_tag_is_3799_of_4332"]["cell"]["k"] == 75  # read at the main radius (the second radius has k = 77)
    assert out["n_cones"] == 2 and out["dropped"] == fate["dropped"]
    # a stored ruwefate of other inputs stops the run
    other = json.loads(json.dumps(fate))
    other["radius_0.5"]["all"]["b_recovery_any_tag"]["k"] += 1
    (tmp_path / "ruwefate.json").write_text(json.dumps(other), encoding="utf-8")
    with pytest.raises(SystemExit, match="not those of ruwefate"):
        R.cmd_newtag(a)


def test_the_newtag_command_is_registered_with_a_note_a_help_text_and_a_run_info_input(capsys):
    assert "newtag" in R.COMMANDS and "ADDENDUM 5k" in R.NOTES["newtag"] and set(R.COMMANDS) == set(R.NOTES)
    sys.argv = ["fix_dr4_reports.py", "newtag", "--help"]
    with pytest.raises(SystemExit) as e:
        R.main()
    assert e.value.code == 0
    text = capsys.readouterr().out
    assert "--ruwefate" in text and "--d2" in text and "--out" in text
    sys.argv = ["fix_dr4_reports.py", "newtag", "--d2", "x", "--out", "y"]  # --ruwefate is required
    with pytest.raises(SystemExit) as e2:
        R.main()
    assert e2.value.code == 2
    capsys.readouterr()


def test_the_shared_cone_reader_still_stops_on_a_stored_base_file_that_disagrees_with_its_state_record(tmp_path):
    d2 = tmp_path / "d2"
    d2.mkdir()
    d3, d4 = _cone(3, 3, 3, 3)
    _write_pair(d2, "c_a", d3, d4)
    pd.DataFrame({"name": ["c_a"], "stratum": ["bm05"], "split": ["A"]}).to_csv(tmp_path / "split.csv", index=False)
    a = type("A", (), {"d2": d2, "split": tmp_path / "split.csv"})()
    cones, dropped, u3, u4 = R._fate_cones(a)  # no state file: nothing to compare with, all cones listed as unchecked
    assert [c[0] for c in cones] == ["c_a"] and dropped == {} and u3 == ["c_a"] and u4 == ["c_a"]
    (d2 / "collection_state.json").write_text(json.dumps({"regions": {"c_a": {"DR3": {"rows": len(d3)}, "DR4": {"rows": len(d4)}}}}), encoding="utf-8")
    cones, dropped, u3, u4 = R._fate_cones(a)  # the records agree with the files
    assert u3 == [] and u4 == []
    (d2 / "collection_state.json").write_text(json.dumps({"regions": {"c_a": {"DR3": {"rows": len(d3) + 1}, "DR4": {"rows": len(d4)}}}}), encoding="utf-8")
    with pytest.raises(SystemExit, match="stored base file and state record disagree"):
        R._fate_cones(a)
    pd.DataFrame({"name": ["gone"], "stratum": ["bm05"], "split": ["A"]}).to_csv(tmp_path / "split_none.csv", index=False)
    with pytest.raises(SystemExit, match="no cone has both files"):
        R._fate_cones(type("A", (), {"d2": d2, "split": tmp_path / "split_none.csv"})())
