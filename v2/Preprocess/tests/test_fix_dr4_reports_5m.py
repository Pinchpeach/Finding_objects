"""ADDENDUM 5m (``nssmissing``, ``bgs``, ``bprpmap``) of ``fix_dr4_reports.py`` on synthetic data.

The definitions (committed in 2385d0c, before any value) are pinned to computations: the seven fixed code patterns and their hash, the folder rules of the code survey, the NSS counts per origin value and
axis, that the two releases are matched by ``source_id`` as TEXT (two 19-digit ids that are equal as floats are different objects), the BGS window on the DR3 G (with the DR4 G window beside it), the
30-object floor, the LS-type sensitivity row, the spectral letter taken from the FIRST character of the truth subclass, the pooled median that does not depend on the letters' spread, and P-5m-1 / P8.
No stored value is read here.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

V2 = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(V2 / "benchmark" / "gaia_dr4"))
import fix_dr4_reports as R  # noqa: E402

F = R.F
NAN = np.nan
NSS_A, NSS_B, NSS_V = "nss_acceleration_astro", "nss_two_body_orbit", "nss_vim_fl"
ORD = "all_source_astrometry"


@pytest.fixture(autouse=True)
def train_split(monkeypatch):
    """Ids ``b<n>`` with n a multiple of 4 are the test split (as in the 5i / 5j tests); everything else is train."""
    monkeypatch.setattr(F, "_train_lookup", lambda: (lambda i: "train" if int(i[1:]) % 4 else "test"))


# ---- the code survey -------------------------------------------------------------------------------------------------------------------------------------------------------------------

def test_the_seven_patterns_are_the_fixed_ones_and_their_hash_is_of_exactly_that_text():
    assert R.NSS_CODE_PATTERNS == (("P1", r"isfinite\(.*(parallax|pmra|pmdec)"), ("P2", r"(parallax|pmra|pmdec).*isfinite\("), ("P3", r"(isna|notna|isnull|notnull)\(.*(parallax|pmra|pmdec)"),
                                   ("P4", r"(parallax|pmra|pmdec).*\.(isna|notna|isnull|notnull)\("), ("P5", r"_good_parallax"), ("P6", r"full_solution"), ("P7", r"_decisive_motion"))
    assert R.NSS_CODE_DIRS == ("Preprocess", "Classifier", "app")
    text = "\n".join(f"{p}\t{r}" for p, r in R.NSS_CODE_PATTERNS)
    assert R.patterns_sha256() == hashlib.sha256(text.encode("utf-8")).hexdigest()
    changed = (("P1", r"isfinite\(.*(parallax|pmra)"),) + R.NSS_CODE_PATTERNS[1:]
    assert R.patterns_sha256(changed) != R.patterns_sha256()  # a changed pattern cannot go unnoticed in the output


def _tree(root: Path) -> Path:
    files = {
        "Preprocess/a.py": ["import numpy as np", "ok = np.isfinite(df.parallax)", "x = pmra + 1; y = np.isfinite(z)", "m = df.pmdec.isna()", "m = pd.notna(df.pmra)",
                            "if _good_parallax(row) and full_solution:", "_decisive_motion(row)  # isfinite(parallax) pmra", "nothing here"],
        "Preprocess/tests/t.py": ["assert np.isfinite(parallax)"],  # a tests folder is left out ...
        "Classifier/sub/tests/u.py": ["assert np.isfinite(parallax)"],  # ... at any depth
        "Classifier/c.py": ["x = df['parallax'].isnull()"],
        "app/d.py": ["# full_solution"],
        "app/sub/f.py": ["if not np.isfinite(pmra):  # a nested folder is searched"],
        "app/notes.txt": ["isfinite(parallax)"],  # not a *.py file
        "Other/e.py": ["isfinite(parallax)"],  # not one of the three folders
    }
    for rel, lines in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return root


def test_the_code_survey_lists_every_matching_line_with_all_its_patterns_and_counts_what_it_searched(tmp_path):
    out = R.scan_code(_tree(tmp_path))
    assert (out["n_files"], out["n_lines"], out["n_lines_matched"]) == (4, 11, 9)
    assert [(h["file"], h["line"], h["patterns"]) for h in out["hits"]] == [
        ("Classifier/c.py", 1, ["P4"]), ("Preprocess/a.py", 2, ["P1"]), ("Preprocess/a.py", 3, ["P2"]), ("Preprocess/a.py", 4, ["P4"]), ("Preprocess/a.py", 5, ["P3"]),
        ("Preprocess/a.py", 6, ["P5", "P6"]), ("Preprocess/a.py", 7, ["P1", "P7"]), ("app/d.py", 1, ["P6"]), ("app/sub/f.py", 1, ["P1"])]
    assert out["lines_per_pattern"] == {"P1": 3, "P2": 1, "P3": 1, "P4": 2, "P5": 1, "P6": 2, "P7": 1}
    assert out["hits"][5]["text"] == "if _good_parallax(row) and full_solution:" and out["patterns_sha256"] == R.patterns_sha256() and set(out["patterns"]) == {f"P{i}" for i in range(1, 8)}
    assert out["dirs"] == ["Preprocess", "Classifier", "app"]


def test_the_code_survey_of_a_tree_without_a_folder_or_a_match_is_empty_not_an_error(tmp_path):
    (tmp_path / "Preprocess").mkdir()
    (tmp_path / "Preprocess" / "x.py").write_text("a = 1\n", encoding="utf-8")
    out = R.scan_code(tmp_path)
    assert (out["n_files"], out["n_lines"], out["n_lines_matched"], out["hits"]) == (1, 1, 0, [])


# ---- the NSS counts ------------------------------------------------------------------------------------------------------------------------------------------------------------------

def _nss_frame():
    rows = [(NSS_A, 1.0, 1.0, 1.0)] * 3 + [(NSS_A, NAN, NAN, 1.0)] * 2 + [(NSS_A, NAN, NAN, NAN)] + [("  " + NSS_B.upper() + " ", NAN, 1.0, 1.0)] * 4 + [(NSS_B, 1.0, 1.0, NAN)] \
        + [(NSS_V, NAN, NAN, NAN)] * 5 + [(ORD, NAN, NAN, NAN)] * 7 + [(None, NAN, 1.0, 1.0)] * 2
    return pd.DataFrame(rows, columns=["astrometry_origin", "parallax", "pmra", "pmdec"])


def test_the_origin_table_counts_each_axis_any_and_all_per_raw_value_and_in_total_after_stripping_and_lowering():
    t = R.nss_origin_table(_nss_frame())
    assert t["n_rows"] == 25
    assert t["by_origin"][NSS_A] == {"n": 6, "missing_parallax": 3, "missing_pmra": 3, "missing_pmdec": 1, "missing_any": 3, "missing_all": 1}
    assert t["by_origin"][NSS_B] == {"n": 5, "missing_parallax": 4, "missing_pmra": 0, "missing_pmdec": 1, "missing_any": 5, "missing_all": 0}
    assert t["total"] == {"n": 11, "missing_parallax": 7, "missing_pmra": 3, "missing_pmdec": 2, "missing_any": 8, "missing_all": 1}
    assert t["other_nss_prefix"] == {NSS_V: 5}  # counted, not part of the two origins of the N1 query
    assert t["checked_against_nss_missing_counts"] == {"n_nss": 11, "n_nss_missing": 8}


def test_a_table_without_the_origin_column_gives_a_note_and_one_without_an_axis_column_gives_none_not_zero():
    assert "note" in R.nss_origin_table(pd.DataFrame({"parallax": [1.0]}))
    t = R.nss_origin_table(_nss_frame().drop(columns=["pmra"]))
    assert t["total"]["n"] == 11 and t["total"]["missing_pmra"] is None and t["total"]["missing_any"] is None and t["total"]["missing_all"] is None
    assert t["total"]["missing_parallax"] == 7 and "checked_against_nss_missing_counts" not in t
    e = R.nss_origin_table(_nss_frame().iloc[0:0])
    assert e["total"]["n"] == 0 and e["by_origin"][NSS_A]["missing_any"] == 0


def test_the_run_stops_when_the_table_counts_disagree_with_the_tested_function(monkeypatch):
    monkeypatch.setattr(F, "nss_missing_counts", lambda df: {"n_nss": 11, "n_nss_missing": 7})
    with pytest.raises(SystemExit):
        R.nss_origin_table(_nss_frame())
    monkeypatch.setattr(F, "nss_missing_counts", lambda df: {"n_nss": 12, "n_nss_missing": 8})
    with pytest.raises(SystemExit):
        R.nss_origin_table(_nss_frame())


def test_the_truth_classes_of_the_nss_rows_are_counted_for_the_two_origins_only():
    df = pd.DataFrame({"astrometry_origin": [NSS_A, NSS_A, NSS_B, NSS_V, ORD, " " + NSS_B], "truth_class": ["STAR", "STAR", "QSO", "GALAXY", "STAR", None]})
    assert R.nss_class_counts(df) == {"(none)": 1, "QSO": 1, "STAR": 2}
    assert "note" in R.nss_class_counts(df.drop(columns=["truth_class"]))


# ---- reading the stored tables: ids as text ------------------------------------------------------------------------------------------------------------------------------------

BIG_A, BIG_B = "4111111111111111111", "4111111111111111112"


def test_two_ids_that_are_equal_as_floats_stay_different_when_read_as_text(tmp_path):
    assert float(BIG_A) == float(BIG_B)  # the trap: a float column cannot tell them apart
    p = tmp_path / "t.csv"
    p.write_text(f"benchmark_id,source_id\nb1,{BIG_A}\nb2,{BIG_B}\nb3,\n", encoding="utf-8")
    assert pd.read_csv(p)["source_id"].iloc[0] == pd.read_csv(p)["source_id"].iloc[1]  # a missing id turns the default reading into floats
    t = R.read_exact_ids(p)
    assert t["source_id"].tolist()[:2] == [BIG_A, BIG_B] and pd.isna(t["source_id"].iloc[2])
    assert list(R.read_exact_ids(p, usecols=["source_id"]).columns) == ["source_id"]


def _d1_table(rows):
    return pd.DataFrame(rows, columns=["benchmark_id", "truth_class", "source_id", "phot_g_mean_mag", "bp_rp"]).astype({"source_id": "string"})


def _d3_table(rows):
    return pd.DataFrame(rows, columns=["benchmark_id", "source_id", "phot_g_mean_mag", "bp_rp"]).astype({"source_id": "string"})


def test_the_pairs_hold_the_train_objects_and_call_them_matched_only_when_both_releases_have_the_same_id():
    d1 = _d1_table([("b1", "STAR", BIG_A, 15.0, 1.0), ("b2", "STAR", BIG_A, 15.0, 1.0), ("b3", "QSO", "7", 18.0, NAN), ("b5", "STAR", "9", 16.0, 0.5),
                    ("b8", "STAR", BIG_A, 15.0, 1.0)])  # b8: the test split
    d3 = _d3_table([("b1", BIG_A, 15.1, 1.1), ("b2", BIG_B, 15.0, 1.0), ("b3", None, 18.1, 0.9), ("b8", BIG_A, 15.0, 1.0)])  # b5 has no DR3 row at all, b3 no id
    m, info = R.d1_release_pairs(d1, d3)
    assert m["benchmark_id"].tolist() == ["b1", "b2", "b3", "b5"]  # the test split is gone
    assert m["both"].tolist() == [True, True, False, False] and m["same"].tolist() == [True, False, False, False]  # b2: ids equal as floats, different as ids
    assert (info["n_rows_train"], info["n_both_releases"], info["n_same_source_id"], info["n_different_source_id"], info["n_without_dr3_row_or_id"]) == (4, 2, 1, 1, 2)
    assert m.loc[0, ["g3", "g4", "bp3", "bp4"]].tolist() == [15.1, 15.0, 1.1, 1.0] and m.loc[3, "truth_class"] == "STAR" and np.isnan(m.loc[3, "g3"])


def test_the_truth_objects_inside_an_evaluation_cone_are_not_in_the_pairs():
    d1 = _d1_table([("b1", "STAR", "1", 15.0, 1.0), ("b2", "STAR", "2", 15.0, 1.0)]).assign(truth_in_evaluation=["True", "False"])
    d3 = _d3_table([("b1", "1", 15.0, 1.0), ("b2", "2", 15.0, 1.0)])
    m, info = R.d1_release_pairs(d1, d3)
    assert m["benchmark_id"].tolist() == ["b2"] and info["n_train"] == 2 and info["n_train_without_evaluation_cones"] == 1


def test_a_float_id_column_or_a_repeated_benchmark_id_stops_the_run():
    d1 = _d1_table([("b1", "STAR", "1", 15.0, 1.0)])
    d3 = _d3_table([("b1", "1", 15.0, 1.0)])
    with pytest.raises(SystemExit):
        R.d1_release_pairs(d1.astype({"source_id": float}), d3)
    with pytest.raises(SystemExit):
        R.d1_release_pairs(d1, d3.astype({"source_id": float}))
    with pytest.raises(SystemExit):
        R.d1_release_pairs(_d1_table([("b1", "STAR", "1", 15.0, 1.0), ("b1", "STAR", "1", 15.0, 1.0)]), d3)
    with pytest.raises(SystemExit):
        R.d1_release_pairs(d1, _d3_table([("b1", "1", 15.0, 1.0), ("b1", "1", 15.0, 1.0)]))
    with pytest.raises(SystemExit):
        R.d1_release_pairs(d1.drop(columns=["source_id"]), d3)


# ---- bgs: the pure parts ---------------------------------------------------------------------------------------------------------------------------------------------------------------

def test_r_raw_is_the_extinction_free_ls_magnitude_where_the_flux_is_positive_and_nothing_elsewhere():
    r = R.r_raw_mag([100.0, 10.0, 0.0, -3.0, NAN, 1.0])
    assert r[0] == pytest.approx(17.5) and r[1] == pytest.approx(20.0) and r[5] == pytest.approx(22.5)
    assert np.isnan(r[2]) and np.isnan(r[3]) and np.isnan(r[4])
    import bgs_galaxy as BG  # the quantity of the classifier's own rule
    df = pd.DataFrame({f"{BG.LS}flux_r": [100.0, 10.0, 1.0]})
    assert np.allclose(R.r_raw_mag(df[f"{BG.LS}flux_r"]), BG._raw_mag(df, "r"))


def _cell_inputs(n, colour3, shift):
    g3 = np.full(n, 18.0)
    return g3, g3 + shift, g3 - colour3  # r_raw = G3 - colour3


def test_the_cell_windows_the_dr3_colour_and_reports_the_dr4_window_beside_it():
    n = 40
    g3 = np.full(n, 18.0)
    c3 = np.r_[np.linspace(0.31, 0.89, 34), [0.3, 0.9], [0.29, 0.91, NAN, 1.5]]  # 36 inside (both ends inclusive), 4 outside / without a colour
    r = g3 - np.nan_to_num(c3, nan=0.0)
    r[38] = NAN  # no r
    g4 = g3 + 0.02
    cell = R.bgs_cell(g3, g4, r)
    assert (cell["n_matched"], cell["n_flux_r_positive"], cell["n_in_window"]) == (40, 39, 36) and cell["judged"] is True and cell["main"]["n"] == 36
    # the DR4 colour is G4 - r = c3 + 0.02: the two ends at 0.9 and the top of the range fall out of the window, 0.29 / 0.3 get in or not
    assert cell["n_in_window_dr4_g"] == int(((c3 + 0.02 >= 0.3) & (c3 + 0.02 <= 0.9)).sum()) == cell["by_dr4_g"]["n"]
    assert cell["n_in_window_dr4_g"] != cell["n_in_window"]


def test_the_shift_moves_the_threshold_only_when_the_interval_excludes_zero_and_it_is_at_least_five_millimag():
    rng = np.random.default_rng(3)
    n = 60
    g3, _, r = _cell_inputs(n, 0.5, 0.0)
    moved = R.bgs_cell(g3, g3 + 0.02, r)["main"]
    assert moved["delta_G"] == pytest.approx(0.02) and moved["shift"] == pytest.approx(0.02) and moved["rule"].startswith("interval excludes 0")
    small = R.bgs_cell(g3, g3 + 0.003, r)["main"]  # excludes zero but is below 0.005 mag
    assert small["ci_lo"] > 0 and small["shift"] == 0.0 and small["rule"] == "keep 0.6"
    noisy = R.bgs_cell(g3, g3 + rng.normal(0.0, 0.05, n), r)["main"]  # the interval contains zero
    assert noisy["ci_lo"] < 0 < noisy["ci_hi"] and noisy["shift"] == 0.0
    down = R.bgs_cell(g3, g3 - 0.02, r)["main"]
    assert down["shift"] == pytest.approx(-0.02)


def test_a_cell_under_thirty_matched_objects_is_counted_and_not_judged():
    g3, g4, r = _cell_inputs(29, 0.5, 0.02)
    c29 = R.bgs_cell(g3, g4, r)
    assert c29["judged"] is False and "main" not in c29 and (c29["n_matched"], c29["n_in_window"], c29["n_flux_r_positive"]) == (29, 29, 29) and c29["note"] == "n<30: counts only"
    g3, g4, r = _cell_inputs(30, 0.5, 0.02)
    assert R.bgs_cell(g3, g4, r)["judged"] is True
    assert R.bgs_cell([], [], [])["judged"] is False
    g3, g4, r = _cell_inputs(35, 0.5, 0.02)
    r[:15] = g3[:15] - 1.5  # 15 of the 35 matched objects are outside the window: the floor is on the matched, so the cell is still judged
    cell = R.bgs_cell(g3, g4, r)
    assert (cell["n_matched"], cell["n_in_window"], cell["judged"], cell["main"]["n"]) == (35, 20, True, 20)


def test_the_window_counts_must_equal_the_tested_function_or_the_run_stops(monkeypatch):
    g3, g4, r = _cell_inputs(40, 0.5, 0.02)
    monkeypatch.setattr(F, "bgs_shift", lambda a, b, c: {"n": 39, "delta_G": 0.0, "ci_lo": 0.0, "ci_hi": 0.0, "shift": 0.0, "rule": "x"})
    with pytest.raises(SystemExit):
        R.bgs_cell(g3, g4, r)


def test_the_window_edges_are_inside_exactly_and_the_dr4_window_is_counted_on_the_dr4_g():
    g3 = np.array([0.3, 0.9, 0.2999, 0.9001, 0.6])  # r_raw = 0: the colour is the G itself, so the edges are exact floats
    cell = R.bgs_cell(g3, g3 + 0.0, np.zeros(5))
    assert cell["n_in_window"] == 3 and cell["n_in_window_dr4_g"] == 3 and cell["judged"] is False
    g4 = np.array([0.29, 0.91, 0.3, 0.9, 0.6])  # the DR4 colour decides the side row only
    both = R.bgs_cell(g3, g4, np.zeros(5))
    assert both["n_in_window"] == 3 and both["n_in_window_dr4_g"] == 3  # {0.3, 0.9, 0.6} on the DR3 G; {0.3 (third), 0.9 (fourth), 0.6} on the DR4 G


# ---- bprpmap: the pure parts ---------------------------------------------------------------------------------------------------------------------------------------------------------

def test_the_letter_is_the_first_character_of_the_stripped_subclass_and_empty_where_there_is_none():
    assert R.first_letters(["F5", " G2V", "K", "sdM", "WD", "", None, NAN, "A0V"]).tolist() == ["F", "G", "K", "s", "W", "", "", "", "A"]


def test_the_pooled_median_uses_the_judged_letters_only_whatever_the_spread_of_their_medians():
    L = np.array(["F"] * 40 + ["G"] * 40 + ["M"] * 10, dtype=object)
    bp3 = np.zeros(90)
    bp4 = np.r_[np.full(40, 0.00), np.full(40, 0.05), np.full(10, 0.40)]
    t = R.bprp_tables(L, bp3, bp4, np.full(90, 17.0))
    allx = t["scopes"]["all"]
    assert allx["judged_letters"] == ["F", "G"] and allx["letters"]["M"]["judged"] is False and allx["letters"]["M"]["n"] == 10
    assert allx["spread"] == pytest.approx(0.05) and allx["rule"] == "table per letter" and allx["single_shift"] is None  # spread 0.05 > 0.03: the table is the candidate
    assert allx["pooled_median_of_judged_letters"] == pytest.approx(0.025)  # the median of 40 zeros and 40 times 0.05 is their mean; the M stars are not in it
    close = R.bprp_tables(L, bp3, np.r_[np.full(40, 0.03), np.full(40, 0.04), np.full(10, 0.4)], np.full(90, 17.0))["scopes"]["all"]
    assert close["rule"] == "one shift" and close["single_shift"] == pytest.approx(close["pooled_median_of_judged_letters"]) == pytest.approx(0.035)


def test_the_seven_g_bands_split_the_stars_by_the_dr4_g_with_the_lower_edge_in_and_a_band_for_no_g():
    n = 60
    L = np.array(["K"] * n, dtype=object)
    g = np.r_[np.full(8, 16.99), np.full(7, 17.0), np.full(8, 17.99), np.full(8, 18.0), np.full(8, 19.5), np.full(7, 20.5), np.full(7, 21.0), np.full(7, NAN)]
    g = g[:n]
    t = R.bprp_tables(L, np.zeros(n), np.full(n, 0.03), g)
    assert list(t["g_bands"]) == ["<17", "17-18", "18-19", "19-20", "20-21", ">=21", "G none"]
    got = {k: v["letters"]["K"]["n"] for k, v in t["g_bands"].items()}
    assert got == {"<17": 8, "17-18": 15, "18-19": 8, "19-20": 8, "20-21": 7, ">=21": 7, "G none": 7}
    assert t["scopes"]["G<19"]["letters"]["K"]["n"] == 8 + 15 + 8  # G < 19 is a strict cut and a missing G is not below it


def test_the_g_below_19_scope_is_a_strict_cut_for_the_pooled_median_too():
    n = 35
    L = np.array(["F"] * (2 * n), dtype=object)
    g = np.r_[np.full(n, 18.0), np.full(n, 19.0)]
    t = R.bprp_tables(L, np.zeros(2 * n), np.r_[np.zeros(n), np.full(n, 0.1)], g)
    assert t["scopes"]["G<19"]["letters"]["F"]["n"] == n and t["scopes"]["G<19"]["pooled_median_of_judged_letters"] == pytest.approx(0.0)
    assert t["scopes"]["all"]["pooled_median_of_judged_letters"] == pytest.approx(0.05)


# ---- the commands on synthetic stored tables -----------------------------------------------------------------------------------------------------------------------------------

class Builder:
    """The stored tables of D1 (DR4 side, DR3 side, Legacy Surveys, truth) built object by object; ids are allocated so that they fall in the train or the test split of the fixture."""

    def __init__(self):
        self.n = 0
        self.objs = []

    def _id(self, split="train"):
        while True:
            self.n += 1
            if (self.n % 4 == 0) == (split == "test"):
                return f"b{self.n}"

    def add(self, cls, count=1, split="train", g3=18.0, g4=None, shift=0.02, flux=100.0, ltype="REX", bp3=1.0, bp4=None, bshift=0.0, subclass=None, dr3_row=True, same_id=True, origin=ORD, motion=(1.0, 1.0, 1.0),
            ls_row=True):
        for _ in range(count):
            self.objs.append({"id": self._id(split), "cls": cls, "g3": g3, "g4": (g3 + shift if g4 is None else g4), "flux": flux, "type": ltype, "bp3": bp3, "bp4": (bp3 + bshift if bp4 is None else bp4),
                              "subclass": subclass, "dr3_row": dr3_row, "ls_row": ls_row, "same_id": same_id, "sid": BIG_A[:-6] + f"{len(self.objs):06d}", "origin": origin, "motion": motion})

    def write(self, tmp):
        o = self.objs
        d1 = pd.DataFrame({"benchmark_id": [x["id"] for x in o], "truth_class": [x["cls"] for x in o], "source_id": [x["sid"] for x in o], "phot_g_mean_mag": [x["g4"] for x in o],
                           "bp_rp": [x["bp4"] for x in o], "astrometry_origin": [x["origin"] for x in o], "parallax": [x["motion"][0] for x in o], "pmra": [x["motion"][1] for x in o],
                           "pmdec": [x["motion"][2] for x in o]})
        d3 = pd.DataFrame({"benchmark_id": [x["id"] for x in o if x["dr3_row"]], "source_id": [x["sid"] if x["same_id"] else x["sid"][:-1] + ("0" if x["sid"][-1] != "0" else "1") for x in o if x["dr3_row"]],
                           "phot_g_mean_mag": [x["g3"] for x in o if x["dr3_row"]], "bp_rp": [x["bp3"] for x in o if x["dr3_row"]]})
        ls = pd.DataFrame({"benchmark_id": [x["id"] for x in o if x["ls_row"]], "flux_r": [x["flux"] for x in o if x["ls_row"]], "type": [x["type"] for x in o if x["ls_row"]]})
        truth = pd.DataFrame({"benchmark_id": [x["id"] for x in o], "subclass": [x["subclass"] for x in o], "truth_class": [x["cls"] for x in o]}).iloc[::-1]  # another row order than the D1 tables
        paths = {"d1": tmp / "gaia_dr4_trd.csv.gz", "d1_dr3": tmp / "gaia_dr3_trd.csv.gz", "ls": tmp / "desi_legacy_trd.csv.gz", "truth": tmp / "ground_truth.csv"}
        for k, df in (("d1", d1), ("d1_dr3", d3), ("ls", ls)):
            with gzip.open(paths[k], "wt") as f:
                df.to_csv(f, index=False)
        truth.to_csv(paths["truth"], index=False)
        return SimpleNamespace(**paths)


def _bgs_inputs(tmp, gal_shift=0.02):
    b = Builder()
    colour = lambda c: dict(g3=18.0, flux=10 ** ((22.5 - (18.0 - c)) / 2.5))  # noqa: E731  (r_raw = 18 - c)
    for i in range(40):  # the core: colours 0.40 ... 0.79 on the DR3 G; five of them are 'PSF' in the Legacy Surveys, five 'SER', two are written ' rex ' (the type is stripped and upper-cased)
        b.add("GALAXY", 1, shift=gal_shift, ltype="PSF" if i < 5 else ("SER" if i < 10 else (" rex " if i < 12 else "REX")), **colour(0.40 + 0.01 * i))
    b.add("GALAXY", 2, shift=gal_shift, ltype="REX", **colour(0.89))  # inside on the DR3 G (0.89), outside on the DR4 G (0.91 when the shift is 0.02)
    b.add("GALAXY", 4, shift=5.0, ltype="DEV", **colour(1.2))  # matched, outside the window
    b.add("GALAXY", 1, shift=5.0, ltype="EXP", g3=18.0, flux=0.0)  # matched, no flux
    b.add("GALAXY", 1, shift=5.0, ltype="EXP", g3=18.0, flux=-5.0)
    b.add("GALAXY", 3, shift=1.0, same_id=False, **colour(0.6))  # another source in DR3: not matched
    b.add("GALAXY", 1, dr3_row=False, **colour(0.6))  # no DR3 row
    b.add("GALAXY", 2, ls_row=False, **colour(0.6))  # matched, but the Legacy Surveys table has no row for them
    b.add("GALAXY", 2, split="test", shift=9.0, **colour(0.6))  # the test split is never read
    for i in range(30):  # STAR: shifts of +-0.01, exactly 30 matched
        b.add("STAR", 1, shift=0.01 if i % 2 else -0.01, **colour(0.5 + 0.01 * (i % 20)))
    b.add("STAR", 2, same_id=False, **colour(0.6))
    b.add("QSO", 5, shift=3.0, **colour(0.6))  # a class the command does not look at
    return b, b.write(tmp)


def test_bgs_counts_every_step_and_decides_on_the_galaxies(tmp_path):
    _, a = _bgs_inputs(tmp_path)
    out = R.cmd_bgs(a)
    g = out["classes"]["GALAXY"]
    assert (g["n_d1_train"], g["n_both_releases"], g["n_same_source_id"], g["n_with_ls_row"]) == (54, 53, 50, 48)
    cell = g["all_types"]
    assert (cell["n_matched"], cell["n_flux_r_positive"], cell["n_in_window"], cell["n_in_window_dr4_g"]) == (50, 46, 42, 40)
    assert cell["judged"] is True and cell["main"]["delta_G"] == pytest.approx(0.02) and cell["main"]["shift"] == pytest.approx(0.02) and cell["main"]["ci_lo"] > 0
    assert cell["by_dr4_g"]["n"] == 40 and cell["by_dr4_g"]["delta_G"] == pytest.approx(0.02)
    s = g["ls_types_rex_exp_dev_ser"]  # the five PSF objects are out of the sensitivity set, nothing else is
    assert (s["n_matched"], s["n_flux_r_positive"], s["n_in_window"]) == (43, 41, 37) and s["main"]["delta_G"] == pytest.approx(0.02)
    st = out["classes"]["STAR"]
    assert (st["n_d1_train"], st["n_both_releases"], st["n_same_source_id"]) == (32, 32, 30) and st["all_types"]["judged"] is True and st["all_types"]["main"]["delta_G"] == pytest.approx(0.0)
    assert st["all_types"]["main"]["shift"] == 0.0 and set(out["classes"]) == {"GALAXY", "STAR"}
    assert out["split_info"]["n_different_source_id"] == 5 and out["ls_type_column"] is True and out["window"] == [0.3, 0.9] and (out["boot"], out["seed"]) == (2000, 20261206)
    pr = out["predictions"]["P-5m-1_galaxy_delta_G_is_no_candidate_for_a_threshold_shift"]
    assert pr["right"] is False and pr["galaxy_main"]["shift"] == pytest.approx(0.02)  # the 0.02 mag shift of the synthetic galaxies IS a candidate
    json.dumps(F._strip(out), default=str)


def test_p_5m_1_is_right_when_the_galaxy_shift_is_below_five_millimag_and_not_judged_under_thirty(tmp_path):
    _, a = _bgs_inputs(tmp_path, gal_shift=0.003)
    pr = R.cmd_bgs(a)["predictions"]["P-5m-1_galaxy_delta_G_is_no_candidate_for_a_threshold_shift"]
    assert pr["right"] is True and pr["galaxy_main"]["delta_G"] == pytest.approx(0.003) and pr["galaxy_main"]["shift"] == 0.0
    b = Builder()
    b.add("GALAXY", 29, shift=0.02, flux=100.0)
    (tmp_path / "x").mkdir()
    out = R.cmd_bgs(b.write(tmp_path / "x"))
    cell = out["classes"]["GALAXY"]["all_types"]
    assert cell["judged"] is False and out["predictions"]["P-5m-1_galaxy_delta_G_is_no_candidate_for_a_threshold_shift"] == {"galaxy_main": None, "right": None}


def test_bgs_says_so_when_the_stored_ls_table_has_no_type_column(tmp_path):
    _, a = _bgs_inputs(tmp_path)
    ls = pd.read_csv(a.ls).drop(columns=["type"])
    with gzip.open(a.ls, "wt") as f:
        ls.to_csv(f, index=False)
    out = R.cmd_bgs(a)
    assert out["ls_type_column"] is False and out["classes"]["GALAXY"]["ls_types_rex_exp_dev_ser"] == {"note": "no type column in the stored table"}
    assert out["classes"]["GALAXY"]["all_types"]["judged"] is True


def test_bgs_stops_when_the_ls_table_has_no_flux_or_a_repeated_id(tmp_path):
    _, a = _bgs_inputs(tmp_path)
    ls = pd.read_csv(a.ls)
    with gzip.open(a.ls, "wt") as f:
        ls.drop(columns=["flux_r"]).to_csv(f, index=False)
    with pytest.raises(SystemExit):
        R.cmd_bgs(a)
    with gzip.open(a.ls, "wt") as f:
        pd.concat([ls, ls.iloc[:1]]).to_csv(f, index=False)
    with pytest.raises(SystemExit):
        R.cmd_bgs(a)


def _bprp_inputs(tmp):
    b = Builder()
    b.add("STAR", 4, split="test", g3=18.0, bshift=0.9, subclass="M0")  # the first rows of the tables are not in the train split
    shifts = {"F": (35, 0.03, 16.5), "G": (35, 0.04, 18.5), "K": (31, 0.035, 19.5), "M": (29, 0.02, 17.5)}
    for ch, (n, sh, g) in shifts.items():
        b.add("STAR", n, g3=g, shift=0.0, bshift=sh, subclass=f"{ch}5V")
    b.add("STAR", 3, g3=NAN, g4=NAN, shift=0.0, bshift=0.1, subclass="B2")  # not judged, no G
    b.add("STAR", 5, g3=18.0, bshift=0.5, subclass="WD")  # outside OBAFGKM
    b.add("STAR", 2, g3=18.0, bshift=0.5, subclass=None)
    b.add("STAR", 2, g3=18.0, bshift=0.5, subclass="sdM2")  # first character 's'
    b.add("STAR", 3, g3=16.5, bp3=NAN, bshift=0.0, bp4=1.0, subclass="F5V")  # no DR3 colour: matched but not a colour pair
    b.add("STAR", 2, g3=16.5, same_id=False, bshift=0.9, subclass="F5V")  # another source
    b.add("STAR", 4, g3=16.5, split="test", bshift=0.9, subclass="F5V")  # test split
    b.add("QSO", 40, g3=16.5, bshift=0.9, subclass="F5V")  # not a star
    return b.write(tmp)


def test_bprpmap_takes_the_first_letter_of_the_truth_subclass_and_judges_the_letters_with_thirty_matched_stars(tmp_path):
    out = R.cmd_bprpmap(_bprp_inputs(tmp_path))
    c = out["counts"]
    assert (c["n_star_train"], c["n_star_both_releases"], c["n_star_same_source_id"], c["n_star_colour_in_both"]) == (35 + 35 + 31 + 29 + 3 + 5 + 2 + 2 + 3 + 2, 35 + 35 + 31 + 29 + 3 + 5 + 2 + 2 + 3 + 2, 35 + 35 + 31 + 29 + 3 + 5 + 2 + 2 + 3, 35 + 35 + 31 + 29 + 3 + 5 + 2 + 2)
    assert c["first_letter_matched_with_colour"] == {"": 2, "B": 3, "F": 35, "G": 35, "K": 31, "M": 29, "W": 5, "s": 2}
    assert c["matched_with_colour_outside_OBAFGKM"] == 2 + 5 + 2
    letters = out["tables"]["scopes"]["all"]["letters"]
    assert {k: v["judged"] for k, v in letters.items()} == {"O": False, "B": False, "A": False, "F": True, "G": True, "K": True, "M": False}
    assert letters["F"]["median"] == pytest.approx(0.03) and letters["G"]["median"] == pytest.approx(0.04) and letters["K"]["median"] == pytest.approx(0.035) and letters["B"]["n"] == 3
    assert out["tables"]["scopes"]["all"]["rule"] == "one shift" and out["tables"]["scopes"]["all"]["single_shift"] == pytest.approx(0.035)
    g19 = out["tables"]["scopes"]["G<19"]  # G(DR4) < 19: F (16.5) and G (18.5) and M (17.5, 29 stars); K is at 19.5, B has no G
    assert g19["judged_letters"] == ["F", "G"] and g19["letters"]["K"]["n"] == 0 and g19["pooled_median_of_judged_letters"] == pytest.approx(0.035)
    bands = out["tables"]["g_bands"]
    assert bands["<17"]["letters"]["F"]["n"] == 35 and bands["18-19"]["letters"]["G"]["n"] == 35 and bands["19-20"]["letters"]["K"]["n"] == 31 and bands["G none"]["letters"]["B"]["n"] == 3
    p8 = out["predictions"]["P8_pooled_letter_shift_median_between_0.02_and_0.05"]
    assert p8["right"] is True and p8["scope_all"] == pytest.approx(0.035) and p8["range"] == [0.02, 0.05]
    json.dumps(F._strip(out), default=str)


def test_the_g_scope_and_the_bands_follow_the_dr4_g_not_the_dr3_g(tmp_path):
    b = Builder()
    b.add("STAR", 35, g3=17.0, g4=19.2, bshift=0.03, subclass="F5")  # DR3 G below 19, DR4 G above
    b.add("STAR", 35, g3=20.0, g4=17.5, bshift=0.05, subclass="G2")  # the other way round
    t = R.cmd_bprpmap(b.write(tmp_path))["tables"]
    assert t["scopes"]["G<19"]["letters"]["F"]["n"] == 0 and t["scopes"]["G<19"]["letters"]["G"]["n"] == 35
    assert t["g_bands"]["19-20"]["letters"]["F"]["n"] == 35 and t["g_bands"]["17-18"]["letters"]["G"]["n"] == 35 and t["g_bands"]["<17"]["letters"]["F"]["n"] == 0


def test_p8_is_decided_on_the_scope_all_and_the_g_below_19_value_stands_beside_it(tmp_path):
    b = Builder()
    b.add("STAR", 35, g3=18.0, shift=0.0, bshift=0.0, subclass="F5")  # G < 19, no shift
    b.add("STAR", 35, g3=19.5, shift=0.0, bshift=0.08, subclass="K0")  # G >= 19, shift 0.08: the pooled median of 'all' is their mean, 0.04
    out = R.cmd_bprpmap(b.write(tmp_path))["predictions"]["P8_pooled_letter_shift_median_between_0.02_and_0.05"]
    assert out["scope_all"] == pytest.approx(0.04) and out["scope_G_lt_19"] == pytest.approx(0.0) and out["right"] is True


def test_p8_is_wrong_when_the_pooled_shift_leaves_the_range_and_not_judged_when_no_letter_has_thirty(tmp_path):
    b = Builder()
    b.add("STAR", 40, bshift=0.08, subclass="G2V")
    out = R.cmd_bprpmap(b.write(tmp_path))["predictions"]["P8_pooled_letter_shift_median_between_0.02_and_0.05"]
    assert out["right"] is False and out["scope_all"] == pytest.approx(0.08)
    (tmp_path / "x").mkdir()
    b = Builder()
    b.add("STAR", 10, bshift=0.03, subclass="G2V")
    out = R.cmd_bprpmap(b.write(tmp_path / "x"))["predictions"]["P8_pooled_letter_shift_median_between_0.02_and_0.05"]
    assert out["right"] is None and out["scope_all"] is None


def test_bprpmap_stops_when_the_truth_table_has_a_repeated_benchmark_id(tmp_path):
    a = _bprp_inputs(tmp_path)
    t = pd.read_csv(a.truth)
    pd.concat([t, t.iloc[:1]]).to_csv(a.truth, index=False)
    with pytest.raises(SystemExit):
        R.cmd_bprpmap(a)


def _pair(root: Path, cones: dict, states=True) -> Path:
    state = {}
    for name, df in cones.items():
        d = root / name / "dr4"
        d.mkdir(parents=True, exist_ok=True)
        df.to_csv(d / "gaia_dr3_ra10.0_dec20.0.csv", index=False)
        state[name] = {"DR4": {"release": "DR4", "attempts": 1, "ok": True, "rows": len(df)}}
    if states:
        (root / "collection_state.json").write_text(json.dumps({"regions": state}), encoding="utf-8")
    return root


def _cone(rows):
    return pd.DataFrame(rows, columns=["astrometry_origin", "parallax", "pmra", "pmdec"])


def test_nssmissing_reads_d1_d2_d3_and_the_code_survey_in_one_result(tmp_path):
    b = Builder()
    b.add("STAR", 3, origin=NSS_A, motion=(NAN, NAN, 1.0))
    b.add("STAR", 2, origin=NSS_B, motion=(1.0, 1.0, 1.0))
    b.add("QSO", 1, origin=NSS_B, motion=(NAN, NAN, NAN))
    b.add("STAR", 2, origin=NSS_A, split="test", motion=(NAN, NAN, NAN))
    b.add("STAR", 4, origin=ORD)
    a = b.write(tmp_path)
    d2 = _pair(tmp_path / "d2", {"c1": _cone([(NSS_A, NAN, NAN, NAN)] * 2 + [(ORD, 1.0, 1.0, 1.0)] * 5), "c2": _cone([(NSS_B, 1.0, NAN, 1.0)] + [(NSS_V, NAN, NAN, NAN)])})
    d3 = _pair(tmp_path / "d3", {"r1": _cone([(NSS_A, 1.0, 1.0, 1.0)] * 4 + [(NSS_B, NAN, NAN, NAN)])})
    pd.DataFrame({"name": ["c1", "c2", "missing_cone"]}).to_csv(tmp_path / "split.csv", index=False)
    pd.DataFrame({"name": ["r1"]}).to_csv(tmp_path / "regions.csv", index=False)
    out = R.cmd_nssmissing(SimpleNamespace(d1=a.d1, d2=d2, d3=d3, split=tmp_path / "split.csv", regions=tmp_path / "regions.csv", code_root=_tree(tmp_path / "code")))
    d1 = out["d1"]
    assert d1["all"]["total"]["n"] == 8 and d1["train"]["total"]["n"] == 6  # the two test-split rows of NSS_A are in the table, not in train
    assert d1["train"]["by_origin"][NSS_A] == {"n": 3, "missing_parallax": 3, "missing_pmra": 3, "missing_pmdec": 0, "missing_any": 3, "missing_all": 0}
    assert d1["train"]["by_origin"][NSS_B]["missing_all"] == 1 and d1["all"]["by_origin"][NSS_A]["missing_all"] == 2
    assert d1["truth_class"] == {"all": {"QSO": 1, "STAR": 7}, "train": {"QSO": 1, "STAR": 5}}
    assert out["d2"]["n_cones"] == 2 and out["d2"]["dropped"] == {"missing_cone": "missing dr4 file"} and out["d2"]["n_rows"] == 9 and out["d2"]["base_rows_unchecked"] == []
    assert (out["d2"]["total"]["n"], out["d2"]["total"]["missing_all"], out["d2"]["other_nss_prefix"]) == (3, 2, {NSS_V: 1})
    assert (out["d3"]["total"]["n"], out["d3"]["by_origin"][NSS_B]["missing_all"], out["d3"]["n_cones"]) == (5, 1, 1)
    assert out["code"]["n_lines_matched"] == 9 and out["code"]["patterns_sha256"] == R.patterns_sha256() and out["nss_origins"] == [NSS_A, NSS_B]
    json.dumps(F._strip(out), default=str)


def test_nssmissing_stops_when_a_cone_file_has_another_row_count_than_its_state_record(tmp_path):
    b = Builder()
    b.add("STAR", 1, origin=NSS_A)
    a = b.write(tmp_path)
    d2 = _pair(tmp_path / "d2", {"c1": _cone([(NSS_A, 1.0, 1.0, 1.0)] * 3)})
    (d2 / "collection_state.json").write_text(json.dumps({"regions": {"c1": {"DR4": {"rows": 9}}}}), encoding="utf-8")
    d3 = _pair(tmp_path / "d3", {"r1": _cone([(ORD, 1.0, 1.0, 1.0)])})
    pd.DataFrame({"name": ["c1"]}).to_csv(tmp_path / "split.csv", index=False)
    pd.DataFrame({"name": ["r1"]}).to_csv(tmp_path / "regions.csv", index=False)
    with pytest.raises(SystemExit):
        R.cmd_nssmissing(SimpleNamespace(d1=a.d1, d2=d2, d3=d3, split=tmp_path / "split.csv", regions=tmp_path / "regions.csv", code_root=tmp_path))


# ---- the command line ----------------------------------------------------------------------------------------------------------------------------------------------------------------

def test_the_three_commands_are_registered_with_their_arguments_and_notes(capsys, monkeypatch):
    for name, fn in (("nssmissing", R.cmd_nssmissing), ("bgs", R.cmd_bgs), ("bprpmap", R.cmd_bprpmap)):
        assert R.COMMANDS[name] is fn and "ADDENDUM 5m" in R.NOTES[name]
    for argv, needs in ((["nssmissing", "--out", "x"], "--d1"), (["bgs", "--out", "x", "--d1", "a"], "--d1-dr3"), (["bprpmap", "--out", "x", "--d1", "a"], "--d1-dr3"), (["nssmissing", "--out", "x", "--d1", "a"], "--d2")):
        monkeypatch.setattr(sys, "argv", ["fix_dr4_reports.py", *argv])
        with pytest.raises(SystemExit) as e:
            R.main()
        assert e.value.code == 2
        assert needs in capsys.readouterr().err
    monkeypatch.setattr(sys, "argv", ["fix_dr4_reports.py", "bgs", "--help"])
    with pytest.raises(SystemExit):
        R.main()
    help_text = capsys.readouterr().out
    assert "--ls" in help_text and "desi_legacy_trd.csv.gz" in help_text
    monkeypatch.setattr(sys, "argv", ["fix_dr4_reports.py", "nssmissing", "--help"])
    with pytest.raises(SystemExit):
        R.main()
    assert "--code-root" in capsys.readouterr().out


def test_main_writes_the_result_and_records_the_legacy_surveys_table_as_an_input(tmp_path, monkeypatch):
    _, a = _bgs_inputs(tmp_path)
    out = tmp_path / "out"
    monkeypatch.setattr(sys, "argv", ["fix_dr4_reports.py", "bgs", "--d1", str(a.d1), "--d1-dr3", str(a.d1_dr3), "--ls", str(a.ls), "--out", str(out)])
    assert R.main() == 0
    res = json.loads((out / "bgs.json").read_text())
    assert res["classes"]["GALAXY"]["all_types"]["main"]["delta_G"] == pytest.approx(0.02)
    info = json.loads((out / "run_info.json").read_text())
    names = sorted(Path(i["path"]).name for i in info["inputs"])
    assert names == sorted(["gaia_dr4_trd.csv.gz", "gaia_dr3_trd.csv.gz", "desi_legacy_trd.csv.gz"]) and all(len(i["sha256"]) == 64 for i in info["inputs"])
    assert info["status"] == "ok" and info["note"] == R.NOTES["bgs"]


def test_the_code_survey_defaults_to_the_code_of_this_checkout(tmp_path, monkeypatch):
    b = Builder()
    b.add("STAR", 1, origin=NSS_A)
    a = b.write(tmp_path)
    d2 = _pair(tmp_path / "d2", {"c1": _cone([(NSS_A, 1.0, 1.0, 1.0)])})
    d3 = _pair(tmp_path / "d3", {"r1": _cone([(ORD, 1.0, 1.0, 1.0)])})
    pd.DataFrame({"name": ["c1"]}).to_csv(tmp_path / "split.csv", index=False)
    pd.DataFrame({"name": ["r1"]}).to_csv(tmp_path / "regions.csv", index=False)
    out = tmp_path / "out"
    monkeypatch.setattr(sys, "argv", ["fix_dr4_reports.py", "nssmissing", "--d1", str(a.d1), "--d2", str(d2), "--d3", str(d3), "--split", str(tmp_path / "split.csv"),
                                      "--regions", str(tmp_path / "regions.csv"), "--out", str(out)])
    assert R.main() == 0
    code = json.loads((out / "nssmissing.json").read_text())["code"]
    assert code["n_files"] >= 50 and code["dirs"] == ["Preprocess", "Classifier", "app"]
    assert any(h["file"] == "Classifier/subclass.py" and "P5" in h["patterns"] for h in code["hits"])  # _good_parallax lives there
    assert not any("/tests/" in h["file"] for h in code["hits"])


def test_the_defaults_of_the_new_arguments_are_the_stored_files_and_this_checkout():
    P = R.build_parser()
    ls = P.parse_args(["bgs", "--d1", "a", "--d1-dr3", "b", "--out", "o"]).ls
    assert ls == V2 / "benchmark" / "catalog_features" / "desi_legacy_trd.csv.gz" and ls.exists()
    tr = P.parse_args(["bprpmap", "--d1", "a", "--d1-dr3", "b", "--out", "o"]).truth
    assert tr == V2 / "benchmark" / "truth_data" / "ground_truth.csv" and tr.exists()
    n = P.parse_args(["nssmissing", "--d1", "a", "--d2", "b", "--d3", "c", "--out", "o"])
    assert n.code_root == V2 and n.split == R.HERE / "criteria_d2_split.csv" and n.regions == R.HERE / "regions_criteria_d3.csv" and n.split.exists() and n.regions.exists()
