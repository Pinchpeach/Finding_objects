"""The two aggregate Gaia DR4 queries (PREREG_DR4_CRITERIA_2026-12-06 ADDENDUM 5f item 4 (c)): ``collect_dr4_origin_counts.py`` and its workflow.

Nothing here reaches the archive: the archive is a function that answers by the shape of the query.  What is pinned: the query texts are the pre-registered ones, the cone is the D3 omega Cen
cone, the failure rule (one more try with the same text, then missing, nothing in its place, no third query), NULL as a word, a possibly cut answer fails, the sum check of Q2, and the files
the run leaves behind."""

from __future__ import annotations

import importlib.util
import json
import re
import sys
from pathlib import Path

import pandas as pd
import pytest

V2 = Path(__file__).resolve().parents[2]
G4 = V2 / "benchmark" / "gaia_dr4"
sys.path[:0] = [str(V2 / "Get_data"), str(V2 / "benchmark"), str(G4)]
REPO = V2.parent


def _load():
    spec = importlib.util.spec_from_file_location("collect_dr4_origin_counts", G4 / "collect_dr4_origin_counts.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


C = _load()
PREREG = " ".join((G4 / "PREREG_DR4_CRITERIA_2026-12-06.md").read_text(encoding="utf-8").split())


def _answer(rows):
    return pd.DataFrame(rows, columns=[*C.GROUP_COLUMNS, "n"])


Q1_ROWS = [("GAIA", "GAIA", "all_source_astrometry", 1700000), ("GAIA", None, "gaia_source_environment", 60000), (None, None, "nss_two_body_orbit", 1900)]


class FakeArchive:
    """Answers a query by its shape; ``fail`` = {query name: number of first attempts that raise}."""

    def __init__(self, q1_rows=None, q2_rows=None, fail=None, cut=False):
        self.calls, self.fail, self.cut = [], dict(fail or {}), cut
        self.rows = {"q1": q1_rows or Q1_ROWS, "q2": q2_rows or [("CF", "CF", "crowded_field_source", 362846), ("GAIA", "GAIA", "all_source_astrometry", 42345)]}

    def __call__(self, sql):
        name = "q2" if "CONTAINS" in sql else "q1"
        self.calls.append((name, sql))
        seen = sum(1 for n, _ in self.calls if n == name)
        if seen <= self.fail.get(name, 0):
            raise RuntimeError("HTTP 500 job failed")
        if self.cut:
            return _answer([("a", "b", f"v{i}", 1) for i in range(C.MAX_ROWS)])
        return _answer(self.rows[name])


def _direct(fn, budget, *args):  # no thread: the fake archive answers at once
    return fn(*args)


def _collect(tmp_path, archive, tries=2):
    return C.collect(tmp_path, archive, tries=tries, wait=0.0, run=_direct, sleep=lambda s: None)


def test_the_query_texts_are_the_pre_registered_ones():
    assert " ".join(C.Q1_SQL.split()) in PREREG
    where = "WHERE 1=CONTAINS(POINT('ICRS',ra,dec),CIRCLE('ICRS',201.697,-47.48,0.1))"
    assert where in PREREG and where in C.Q2_SQL
    # Q2 is Q1 with the sample condition replaced by the cone: same columns, table and grouping
    assert C.Q2_SQL.replace(where, "WHERE random_index < 2000000") == C.Q1_SQL
    assert C.Q1_SQL.startswith("SELECT g_photometry_origin, colour_origin, astrometry_origin, COUNT(*) AS n FROM gaiadr4.gaia_source")
    assert C.Q1_SQL.endswith("GROUP BY g_photometry_origin, colour_origin, astrometry_origin")
    assert "SELECT *" not in C.Q1_SQL and len(C.QUERIES) == 2


def test_the_cone_is_the_omega_cen_region_of_the_d3_list_and_405191_is_its_stored_dr4_row_count():
    d3 = pd.read_csv(G4 / "regions_criteria_d3.csv").set_index("name").loc["gc_omegacen"]
    assert C.CONE == (d3.ra, d3.dec, d3.r / 60.0)
    rows = pd.read_csv(G4 / "results_criteria_collection_2026-12-06" / "d3_rows_by_region.csv").set_index("name")
    assert C.D3_OMEGACEN_ROWS == int(rows.loc["gc_omegacen", "dr4_rows"]) == 405191


def test_both_queries_are_asked_once_and_the_counts_are_written_with_the_sum_check(tmp_path):
    arch = FakeArchive()
    state = _collect(tmp_path, arch)
    assert [n for n, _ in arch.calls] == ["q1", "q2"] and state["status"] == "ok"
    q1 = pd.read_csv(tmp_path / "q1_counts.csv", keep_default_na=False)
    assert list(q1.columns) == [*C.GROUP_COLUMNS, "n"] and q1.n.tolist() == [1700000, 60000, 1900]  # biggest first
    q2 = state["queries"]["q2"]
    assert q2["sum_n"] == 405191 and q2["matches_expected"] is True and q2["difference"] == 0 and q2["expected_sum"] == 405191
    assert state["queries"]["q1"]["sum_n"] == 1761900 and "expected_sum" not in state["queries"]["q1"]
    assert json.loads((tmp_path / "origin_counts.json").read_text())["status"] == "ok"


def test_a_missing_value_is_the_word_null_and_a_value_is_kept_as_written(tmp_path):
    _collect(tmp_path, FakeArchive())
    q1 = pd.read_csv(tmp_path / "q1_counts.csv", keep_default_na=False, dtype=str)
    assert set(q1.g_photometry_origin) == {"GAIA", "NULL"} and set(q1.colour_origin) == {"GAIA", "NULL"}
    assert q1[q1.astrometry_origin == "nss_two_body_orbit"].iloc[0].tolist() == ["NULL", "NULL", "nss_two_body_orbit", "1900"]
    assert _collect(tmp_path / "again", FakeArchive())["queries"]["q1"]["null_groups"] == 2


def test_a_sum_that_differs_from_the_stored_rows_is_reported_as_it_is(tmp_path):
    state = _collect(tmp_path, FakeArchive(q2_rows=[("GAIA", "GAIA", "all_source_astrometry", 405000)]))
    q2 = state["queries"]["q2"]
    assert state["status"] == "ok" and q2["matches_expected"] is False and q2["difference"] == -191  # no cause is guessed, nothing is changed


def test_a_failed_query_is_asked_one_more_time_with_the_same_text(tmp_path):
    arch = FakeArchive(fail={"q1": 1})
    state = _collect(tmp_path, arch)
    q1_texts = [sql for n, sql in arch.calls if n == "q1"]
    assert len(q1_texts) == 2 and q1_texts[0] == q1_texts[1] == C.Q1_SQL
    rec = state["queries"]["q1"]
    assert rec["status"] == "ok" and [a["error"] is None for a in rec["attempts"]] == [False, True]
    assert "HTTP 500" in rec["attempts"][0]["error"] and state["status"] == "ok"


def test_two_failures_make_the_query_missing_with_nothing_in_its_place(tmp_path):
    arch = FakeArchive(fail={"q2": 5})
    state = _collect(tmp_path, arch)
    assert len(arch.calls) == 3  # Q1 once, Q2 twice: no third try, no smaller cone, no other query
    assert {sql for n, sql in arch.calls if n == "q2"} == {C.Q2_SQL}
    assert state["queries"]["q2"]["status"] == "missing" and len(state["queries"]["q2"]["attempts"]) == 2
    assert not (tmp_path / "q2_counts.csv").exists() and (tmp_path / "q1_counts.csv").exists()  # what worked is kept
    assert state["status"] == "failed" and "sum_n" not in state["queries"]["q2"]


def test_an_answer_that_may_have_been_cut_counts_as_a_failure(tmp_path):
    arch = FakeArchive(cut=True)
    state = _collect(tmp_path, arch)
    assert state["status"] == "failed" and len(arch.calls) == 4
    assert "possibly cut" in state["queries"]["q1"]["attempts"][0]["error"]


def test_an_answer_without_the_asked_columns_is_a_failure(tmp_path):
    state = _collect(tmp_path, lambda sql: pd.DataFrame({"x": [1]}))
    assert state["status"] == "failed" and "lacks columns" in state["queries"]["q1"]["attempts"][0]["error"]


def test_the_time_budget_abandons_a_hanging_attempt():
    import threading

    gate = threading.Event()
    with pytest.raises(TimeoutError, match="exceeded"):
        C.bounded(lambda: gate.wait(5), 0.05)
    gate.set()
    assert C.bounded(lambda x: x + 1, 5, 1) == 2


def test_the_command_line_leaves_the_tables_the_state_and_a_run_info_and_exits_1_when_a_query_is_missing(tmp_path, monkeypatch):
    import throttle

    monkeypatch.setattr(C, "async_tap", FakeArchive(fail={"q2": 9}))
    monkeypatch.setattr(throttle, "install", lambda: None)
    monkeypatch.setattr(throttle, "_log", throttle._log)  # main() wraps it with the request counter: put the original back afterwards (another test counts requests itself)
    assert C.main(["--out", str(tmp_path), "--wait", "0"]) == 1
    assert sorted(p.name for p in tmp_path.iterdir()) == ["origin_counts.json", "q1_counts.csv", "run_info.json"]
    assert json.loads((tmp_path / "run_info.json").read_text())["status"] == "failed"


# ---------------------------------------------------------------------------------------------- the workflow
WF = (REPO / ".github" / "workflows" / "v2_gaia_dr4_origin_counts.yml").read_text(encoding="utf-8")


def test_the_workflow_is_manual_only_reads_the_repository_and_cannot_write_anywhere():
    assert "workflow_dispatch:" in WF
    assert not re.search(r"^\s+(push|pull_request|schedule):", WF, re.M)
    assert "contents: read" in WF and "contents: write" not in WF
    assert "git push" not in WF and "validation-data" not in WF.replace("never on validation-data", "")
    # one archive job at a time together with the criteria collection (the archive allows 5 concurrent jobs per user)
    assert "group: v2-gaia-dr4-criteria" in WF and "cancel-in-progress: false" in WF


def test_the_workflow_runs_the_collector_once_keeps_its_files_and_prints_the_tables():
    assert WF.count("collect_dr4_origin_counts.py") == 1
    assert "python -u v2/benchmark/gaia_dr4/collect_dr4_origin_counts.py --out /tmp/origin_counts" in WF
    assert "actions/upload-artifact@v4" in WF and "if: always()" in WF  # the files are kept when a query is missing
    assert "PIP_CONSTRAINT" in WF and "timeout-minutes:" in WF
