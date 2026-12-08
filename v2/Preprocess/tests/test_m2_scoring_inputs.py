"""m2_scoring_inputs.py: the coverage file and the test file of the scoring command, by a rule from the collect_info.json files (ADDENDUM 2 of the M2 pre-registration, B4).  Synthetic data only; the
real scorer (score_m2.py) is run end to end on a synthetic world for the three cases the evaluation session named: everything succeeds / Quaia is missing / only quaia_g20 and shu_c75 are missing."""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

HERE = Path(__file__).resolve().parent
V2 = HERE.parents[0].parent
for sub in ("benchmark/lowlat_qso", "benchmark", "Get_data"):
    sys.path.insert(0, str(V2 / sub))
sys.path.insert(0, str(HERE))
import m2_scoring_inputs as SI  # noqa: E402
import score_m2 as S  # noqa: E402
import test_m2_collect_lists as T  # noqa: E402
import test_score_m2 as TS  # noqa: E402

LOWLAT = V2 / "benchmark" / "lowlat_qso"
LOCKED_COVERAGE, LOCKED_TESTS, NOGLOBE = LOWLAT / "m2_coverage_v1.json", LOWLAT / "m2_tests_v1.json", LOWLAT / "m2_coverage_v1_noglobe.json"
LOCKED_COVERAGE_SHA256 = "c4884204d3e3789d2fbb7e5cbbdb1b921dbee4f90a2fbb9527fcbf85cc373e14"  # the files of the lock commit L (fda5135)
LOCKED_TESTS_SHA256 = "cb776e047d5cd313b935c2b2b7fbeb3b7ca954a2feea5aaa37c4396c7ccf08aa"
SCORED = ("catnorth", "quaia", "quaia_g20", "shu_c75")  # the lists of the scoring command that have a coverage entry or a test


def _sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def test_the_locked_files_are_unchanged():
    assert _sha(LOCKED_COVERAGE) == LOCKED_COVERAGE_SHA256 and _sha(LOCKED_TESTS) == LOCKED_TESTS_SHA256


# ---------------------------------------------------------------- the inputs: the main collection as it ended (stripped to the keys the tool reads), and a real Zenodo run of the collector's fake world
def main_info(positions_sha256):
    """``collect_info.json`` of run 48070237844 (the same keys and values for ``blocks``, ``blocks_ok``, ``missing_blocks``, ``status``, ``error``; the per-block records are left out)."""
    vz = lambda n, ok, miss: {"list": n, "blocks": 43, "blocks_ok": ok, "missing_blocks": miss, "rows": 1}  # noqa: E731
    return {"status": "incomplete", "only": None, "positions_sha256": positions_sha256, "lists": {
        "catnorth": vz("catnorth", 43, []), "catsouth": vz("catsouth", 43, []), "catglobe": vz("catglobe", 24, list(range(24, 43))),
        **{n: {"list": n, "status": "missing", "error": "CapReached: request cap 200 reached"} for n in ("quaia", "quaia_g20", "shu_c75")}}}


def zenodo_info(tmp, faults=None):
    """A REAL collect_info.json of ``--only zenodo`` (the collector's fake world; ``faults``: what fails)."""
    w = T.World(tmp / "z", zfaults=faults or {})
    st = T._zrun(w, tmp / "z", 5)
    return tmp / "z" / "out" / "collect_info.json", st["positions_sha256"]


def write_main(tmp, positions_sha256, edit=None):
    d = main_info(positions_sha256)
    if edit:
        edit(d)
    p = tmp / "main_collect_info.json"
    p.write_text(json.dumps(d))
    return p


def make_inputs(tmp, faults=None, edit_main=None):
    z, pos = zenodo_info(tmp, faults)
    return [write_main(tmp, pos, edit_main), z]


def run_tool(infos):
    return SI.make(infos, LOCKED_COVERAGE, LOCKED_TESTS)


# ---------------------------------------------------------------- the rule
def test_when_everything_but_catglobe_succeeded_the_output_is_the_noglobe_file_and_the_locked_tests_byte_for_byte(tmp_path):
    res = run_tool(make_inputs(tmp_path))
    assert res["coverage_text"] == NOGLOBE.read_text() and res["tests_text"] == LOCKED_TESTS.read_text()
    rec = res["record"]
    assert list(rec["coverage_removed"]) == ["catglobe"] and rec["tests_removed"] == [] and rec["tests_kept"] == ["T1", "T2", "T3"]
    assert rec["available_lists"] == ["catnorth", "catsouth", "quaia", "quaia_g20", "shu_c75"]
    assert rec["locked"]["coverage"]["sha256"] == LOCKED_COVERAGE_SHA256 and rec["locked"]["tests"]["sha256"] == LOCKED_TESTS_SHA256


def test_without_quaia_only_t3_and_the_quaia_coverage_entry_go(tmp_path):
    res = run_tool(make_inputs(tmp_path, faults={f"file:{T.F_Q}": ["short"]}))  # the download is shorter than the config says: DownloadMismatch, status missing
    cov, tests = json.loads(res["coverage_text"]), json.loads(res["tests_text"])
    locked_cov, locked_tests = json.loads(LOCKED_COVERAGE.read_text()), json.loads(LOCKED_TESTS.read_text())
    assert set(cov) == set(locked_cov) - {"catglobe", "quaia"} and all(cov[k] == locked_cov[k] for k in cov)
    assert [t["id"] for t in tests] == ["T1", "T2"] and all(t in locked_tests for t in tests)  # the tests that stay are the locked ones, value for value
    rec = res["record"]
    assert set(rec["coverage_removed"]) == {"catglobe", "quaia"} and [r["id"] for r in rec["tests_removed"]] == ["T3"] and rec["tests_removed"][0]["lists"] == ["quaia"]
    assert "DownloadMismatch" in rec["coverage_removed"]["quaia"] and "CapReached" in rec["coverage_removed"]["quaia"]  # why: what each file said


def test_a_failed_record_takes_both_quaia_lists_with_it(tmp_path):
    res = run_tool(make_inputs(tmp_path, faults={f"rec:{T.ZEN_R1}": [503]}))  # N = 5: no retry; the record of both Quaia files is not read
    assert set(res["record"]["coverage_removed"]) == {"catglobe", "quaia", "quaia_g20"} and [t["id"] for t in json.loads(res["tests_text"])] == ["T1", "T2"]


def test_without_quaia_g20_and_shu_the_tests_are_the_locked_tests_and_two_coverage_entries_go(tmp_path):
    res = run_tool(make_inputs(tmp_path, faults={f"file:{T.F_G}": ["short"], f"file:{T.F_S}": ["short"]}))
    assert res["tests_text"] == LOCKED_TESTS.read_text() and res["record"]["tests_removed"] == []
    locked_cov = json.loads(LOCKED_COVERAGE.read_text())
    assert json.loads(res["coverage_text"]) == {k: v for k, v in locked_cov.items() if k in ("catnorth", "quaia")}
    assert set(res["record"]["coverage_removed"]) == {"catglobe", "quaia_g20", "shu_c75"}


def test_without_catnorth_t1_and_t2_go_and_t3_stays(tmp_path):
    def edit(d):
        d["lists"]["catnorth"]["blocks_ok"], d["lists"]["catnorth"]["missing_blocks"] = 42, [42]

    res = run_tool(make_inputs(tmp_path, edit_main=edit))
    assert [t["id"] for t in json.loads(res["tests_text"])] == ["T3"] and set(res["record"]["coverage_removed"]) == {"catglobe", "catnorth"}


def test_the_order_of_the_collect_info_files_does_not_matter(tmp_path):
    a, b = make_inputs(tmp_path, faults={f"file:{T.F_Q}": ["short"]})
    one, two = run_tool([a, b]), run_tool([b, a])
    assert one["coverage_text"] == two["coverage_text"] and one["tests_text"] == two["tests_text"] and one["record"]["available_lists"] == two["record"]["available_lists"]


def test_a_later_success_of_a_list_that_an_earlier_run_could_not_take_makes_it_available_and_a_complete_list_is_not_lost_to_a_later_failure(tmp_path):
    infos = make_inputs(tmp_path)  # main run (quaia: CapReached) + Zenodo run (quaia ok)
    assert "quaia" in run_tool(infos)["record"]["available_lists"]
    extra = tmp_path / "again.json"
    d = json.loads(infos[1].read_text())
    d["lists"]["quaia"] = {"list": "quaia", "status": "missing", "error": "a second, failed run"}
    extra.write_text(json.dumps(d))
    assert "quaia" in run_tool([*infos, extra])["record"]["available_lists"]  # a table made by one run is a table; the tool does not guess which run the caller scores from


@pytest.mark.parametrize("entry,complete", [
    ({"status": "ok"}, True), ({"status": "missing", "error": "x"}, False), ({"status": "weird"}, False),
    ({"blocks": 43, "blocks_ok": 43, "missing_blocks": []}, True), ({"blocks": 43, "blocks_ok": 42, "missing_blocks": [42]}, False),
    ({"blocks": 43, "blocks_ok": 43, "missing_blocks": [42]}, False), ({"blocks": 43, "blocks_ok": 43}, False),  # no missing_blocks key: not complete
    ({"blocks": 43, "blocks_ok": 42, "missing_blocks": []}, False),  # a record that contradicts itself is not complete either
    ({"blocks": 0, "blocks_ok": 0, "missing_blocks": []}, False), ({}, False)])
def test_list_state(entry, complete):
    assert SI.list_state(entry)[0] is complete


def test_the_output_keeps_the_order_and_the_one_line_layout_of_the_locked_files():
    assert SI.dump_entries({"b": {"x": 1, "y": True}, "a": {"z": 2.5}}) == '{\n  "b": {"x": 1, "y": true},\n  "a": {"z": 2.5}\n}\n'  # the order of the input, not sorted
    assert SI.dump_tests([{"id": "T2", "a": "our_fusion"}, {"id": "T1", "a": "our_fusion"}]) == '[\n  {"id": "T2", "a": "our_fusion"},\n  {"id": "T1", "a": "our_fusion"}\n]\n'


# ---------------------------------------------------------------- refusals
def test_a_list_that_no_collect_info_mentions_is_an_error_not_a_removal(tmp_path):
    z, pos = zenodo_info(tmp_path)
    with pytest.raises(ValueError, match="catnorth.*no collect_info.json reports"):
        run_tool([z])  # the main run is missing: catnorth would silently disappear from the scoring


def test_collect_infos_of_different_positions_are_refused(tmp_path):
    z, pos = zenodo_info(tmp_path)
    with pytest.raises(ValueError, match="different positions"):
        run_tool([write_main(tmp_path, "0" * 64), z])


def test_a_file_that_is_not_a_collect_info_is_refused(tmp_path):
    bad = tmp_path / "x.json"
    bad.write_text(json.dumps({"status": "ok"}))
    with pytest.raises(ValueError, match="not a collect_info.json"):
        run_tool([bad])


def test_when_no_test_can_be_scored_the_tool_stops_and_writes_nothing(tmp_path):
    def edit(d):
        d["lists"]["catnorth"]["blocks_ok"], d["lists"]["catnorth"]["missing_blocks"] = 42, [42]

    infos = make_inputs(tmp_path, edit_main=edit, faults={f"file:{T.F_Q}": ["short"]})  # catnorth and quaia both missing: T1, T2, T3 all go
    with pytest.raises(ValueError, match="no pre-registered test can be scored"):
        run_tool(infos)
    out = tmp_path / "out"
    with pytest.raises(SystemExit):
        SI.main(["--collect-info", *map(str, infos), "--coverage", str(LOCKED_COVERAGE), "--tests", str(LOCKED_TESTS), "--out", str(out)])
    assert not out.exists()


def test_the_command_line_writes_the_three_files_and_run_info_and_leaves_the_locked_files_alone(tmp_path):
    infos = make_inputs(tmp_path, faults={f"file:{T.F_Q}": ["short"]})
    out = tmp_path / "out"
    assert SI.main(["--collect-info", *map(str, infos), "--coverage", str(LOCKED_COVERAGE), "--tests", str(LOCKED_TESTS), "--out", str(out)]) == 0
    assert sorted(p.name for p in out.iterdir()) == ["m2_coverage_scoring.json", "m2_scoring_inputs.json", "m2_tests_scoring.json", "run_info.json"]
    rec = json.loads((out / "m2_scoring_inputs.json").read_text())
    assert rec["outputs"]["m2_tests_scoring.json"] == _sha(out / "m2_tests_scoring.json") and rec["tests_kept"] == ["T1", "T2"] and [f["sha256"] for f in rec["collect_info"]] == [_sha(p) for p in infos]
    assert json.loads((out / "run_info.json").read_text())["extra"]["tests_removed"] == ["T3"]
    assert _sha(LOCKED_COVERAGE) == LOCKED_COVERAGE_SHA256 and _sha(LOCKED_TESTS) == LOCKED_TESTS_SHA256


# ---------------------------------------------------------------- the scorer, end to end, on the files the tool made
def holm_by_hand(p):
    """Holm-adjusted p values, written out here so that the family size is checked against something that is not the scorer's own function."""
    m, order, adj, run = len(p), sorted(range(len(p)), key=lambda i: p[i]), [0.0] * len(p), 0.0
    for rank, i in enumerate(order):
        run = max(run, (m - rank) * p[i])
        adj[i] = min(1.0, run)
    return adj


def big_world():
    """Two G cells (20-20.5 and 20.5-21), high latitude, dec 10: 150 spectroscopic QSOs in each cell (>= 100: every test is in the Holm family), 60 STARs and 60 GALAXYs.  Our label finds more of the
    QSOs than the lists do (65 % against 55 / 50 %), so that the McNemar p values are of the order of 1e-3 to 0.5: not rounded to 0 by the 6 decimals of m2_tests.csv, and different for a Holm family
    of 2 and of 3 (the smallest p is multiplied by the family size)."""
    rng = np.random.default_rng(23)
    rows = []
    for cell, (lo, hi) in enumerate(((20.0, 20.499), (20.5, 20.999))):
        for cls, n in (("QSO", 150), ("STAR", 60), ("GALAXY", 60)):
            rows += [(f"{cls[0]}{cell}{i:04d}", cls, rng.uniform(lo, hi), "train") for i in range(n)]
    rows += [(f"TEST{i:04d}", "QSO", 20.2, "test") for i in range(20)]  # objects of the test split exist in the manifest and in no table
    ids = [r[0] for r in rows]
    manifest = pd.DataFrame({"benchmark_id": ids, "truth_class": [r[1] for r in rows], "ra": rng.uniform(0, 360, len(rows)), "dec": 10.0, "split": [r[3] for r in rows]})
    truth = manifest[["benchmark_id", "truth_class", "dec"]].assign(gal_b=45.0)
    n = len(rows)
    gaia = pd.DataFrame({"benchmark_id": ids, "phot_g_mean_mag": [r[2] for r in rows], "PQSO": rng.random(n) * 0.5, "PGal": rng.random(n) * 0.3, "PSS": 0.2, "QSO": rng.integers(0, 2, n),
                         "pmra": rng.normal(0, 30, n), "pmdec": rng.normal(0, 30, n)})
    q = np.array([r[1] == "QSO" for r in rows])
    ours = np.where(q, rng.random(n) < 0.65, rng.random(n) < 0.05)
    our = pd.DataFrame({"benchmark_id": ids, "fusion_class": np.where(ours, "QSO", "STAR"), "gbm_class": np.where(rng.random(n) < 0.5, "QSO", "STAR")})
    return manifest, truth, gaia, our


def membership_tables(manifest, truth, gaia, names):
    f = S.build_frame(manifest, truth, gaia)
    rng = np.random.default_rng(31)
    rate = {"catnorth": 0.55, "quaia": 0.5, "quaia_g20": 0.45, "shu_c75": 0.3}
    q = (f["truth_class"] == "QSO").to_numpy()
    return {n: TS._membership(f["benchmark_id"], rng, np.where(np.where(q, rng.random(len(f)) < rate[n], rng.random(len(f)) < 0.01), "member", "not_member")) for n in names}


def score(tmp, res, names=None, tests_text=None, coverage_text=None):
    """The real scorer on the tool's files, with a membership table for each scored list the tool says is available."""
    manifest, truth, gaia, our = big_world()
    names = [n for n in SCORED if n in res["record"]["available_lists"]] if names is None else names
    tests = tmp / "tests.json"
    tests.write_text(res["tests_text"] if tests_text is None else tests_text)
    cov = json.loads(res["coverage_text"] if coverage_text is None else coverage_text)
    p = TS._run(tmp, manifest, truth, gaia, our, membership_tables(manifest, truth, gaia, names), cov, extra=["--tests", str(tests)])
    return p, (pd.read_csv(tmp / "out" / "m2_tests.csv") if p.returncode == 0 else None)


def test_scoring_a_everything_succeeded_three_tests_and_a_holm_family_of_three(tmp_path):
    res = run_tool(make_inputs(tmp_path / "i"))
    (tmp_path / "s").mkdir()
    p, t = score(tmp_path / "s", res)
    assert p.returncode == 0, p.stderr
    assert t["id"].tolist() == ["T1", "T2", "T3"] and t["in_family"].all() and (t["n_qso"] >= 100).all()
    ps = t["mcnemar_p"].tolist()
    assert t["holm_p"].tolist() == pytest.approx(holm_by_hand(ps), abs=3e-6)  # m2_tests.csv has 6 decimals
    assert 1e-4 < min(ps) < 1e-2 and min(t["holm_p"]) == pytest.approx(3 * min(ps), abs=3e-6)  # the smallest p is multiplied by the family size: 3


def test_scoring_b_without_quaia_the_scorer_runs_to_the_end_on_t1_and_t2_and_the_family_is_two(tmp_path):
    res = run_tool(make_inputs(tmp_path / "i", faults={f"file:{T.F_Q}": ["short"]}))
    (tmp_path / "s").mkdir()
    p, t = score(tmp_path / "s", res)
    assert p.returncode == 0, p.stderr
    assert t["id"].tolist() == ["T1", "T2"] and t["in_family"].all()
    ps = t["mcnemar_p"].tolist()
    lo, hi = sorted(ps)
    assert t["holm_p"].tolist() == pytest.approx(holm_by_hand(ps), abs=3e-6)
    # B5: thresholds alpha/2 for the smaller p and alpha for the larger, i.e. adjusted values 2 * p_(1) and max(p_(2), 2 * p_(1))
    assert 1e-4 < lo < 1e-2 and sorted(t["holm_p"].tolist()) == pytest.approx([2 * lo, max(hi, 2 * lo)], abs=3e-6)


def test_scoring_c_without_quaia_g20_and_shu_the_tests_stay_t1_to_t3_and_the_family_is_three(tmp_path):
    res = run_tool(make_inputs(tmp_path / "i", faults={f"file:{T.F_G}": ["short"], f"file:{T.F_S}": ["short"]}))
    (tmp_path / "s").mkdir()
    p, t = score(tmp_path / "s", res)
    assert p.returncode == 0, p.stderr
    ps = t["mcnemar_p"].tolist()
    assert t["id"].tolist() == ["T1", "T2", "T3"] and t["in_family"].all() and t["holm_p"].tolist() == pytest.approx(holm_by_hand(ps), abs=3e-6) and min(t["holm_p"]) == pytest.approx(3 * min(ps), abs=3e-6)


def test_without_the_tool_the_scoring_command_does_not_start_when_quaia_is_missing(tmp_path):
    """The problem the tool solves (checked, not assumed): the files that suit 'everything succeeded' stop the scorer when Quaia has no table."""
    res = run_tool(make_inputs(tmp_path / "i", faults={f"file:{T.F_Q}": ["short"]}))
    ok_names = [n for n in SCORED if n in res["record"]["available_lists"]]
    (tmp_path / "a").mkdir()
    p, _ = score(tmp_path / "a", res, names=ok_names, coverage_text=NOGLOBE.read_text())  # the noglobe coverage file still names quaia
    assert p.returncode != 0 and "coverage entry 'quaia' names no comparator" in p.stderr
    (tmp_path / "b").mkdir()
    p, _ = score(tmp_path / "b", res, names=ok_names, tests_text=LOCKED_TESTS.read_text())  # the tool's coverage, the locked tests: T3 names a list without a table
    assert p.returncode != 0 and "rows of the paired table" in p.stderr
