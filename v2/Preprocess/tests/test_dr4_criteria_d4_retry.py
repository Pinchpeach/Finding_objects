"""D4 (Gaia-CRF4 quasars), the exploratory ``SELECT *`` of D1, the second pass of failed batches and cones (PREREG_DR4_CRITERIA_2026-12-06, evaluation-session decisions of 2026-12-06).

Everything runs against a synthetic archive: ``gaia_dr3._tap`` is replaced by a function that answers by the shape of the query, so the real merge / finish code of the collector is exercised."""

from __future__ import annotations

import importlib.util
import os
import json
import re
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

V2 = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(V2 / "Get_data"))
sys.path.insert(0, str(V2 / "benchmark"))
G4 = V2 / "benchmark" / "gaia_dr4"
sys.path.insert(0, str(G4))


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


D4 = _load(G4 / "collect_dr4_crf4.py", "t_collect_dr4_crf4")
D1 = _load(G4 / "collect_dr4_truth_features.py", "t_collect_dr4_truth_d1")
RT = _load(G4 / "retry_failed_once.py", "t_retry_failed_once")
import gaia_dr3 as G  # noqa: E402
import throttle  # noqa: E402


@pytest.fixture(autouse=True)
def _leave_no_global_state_behind():
    """``main()`` of the collectors calls ``count_requests()``, which wraps ``throttle._log`` for good, and sets ``V2_CACHE``, ``V2_GAIA_RELEASE`` and ``V2_GAIA_SOURCE`` in ``os.environ``.  Put everything back,
    so that a test that loads its own copy of ``collect_gaia_pair`` (``test_gaia_pair_collection.py``), a test of the default release (``test_compact_pulsar.py``) and the tests of the result cache
    (``test_incomplete_run_and_retry.py``) see what they saw before."""
    before_log = throttle._log
    before_env = dict(os.environ)
    yield
    throttle._log = before_log
    os.environ.clear()
    os.environ.update(before_env)


# ------------------------------------------------------------------ a synthetic archive
SIZES = (200, 500, 800, 1200, 1300)  # members per stratum of the synthetic Gaia-CRF4 table


class Archive:
    """Answers the queries of D4 by their shape.  The synthetic ``gaia_crf4`` has ``sum(SIZES)`` members spread over the identifier range, unique ``random_index`` labels out of 0 ... M, and a G in the
    stratum they belong to.  ``crf`` False: no ``gaia_crf4`` in the schema.  ``down``: every request fails.  ``fail_slab``: {slab: number of requests that fail}."""

    M = 200_000

    def __init__(self, crf=True, down=False, only_form="c.in_crf4 = 'true'", fail_slab=None, sizes=SIZES):
        self.crf, self.down, self.only_form = crf, down, only_form
        self.fail_slab = dict(fail_slab or {})
        self.queries = []
        rng = np.random.default_rng(7)
        n = int(sum(sizes))
        edges = [(14.0, 17.0), (17.0, 18.0), (18.0, 19.0), (19.0, 20.0), (20.0, 21.0)]
        g = np.concatenate([rng.uniform(lo, hi - 1e-6, m) for (lo, hi), m in zip(edges, sizes)])
        cols = list(G.RELEASES["DR4"].products["source"].columns) + ["random_index"]
        d = {c: np.zeros(n) for c in cols}
        d.update(source_id=np.sort(rng.integers(1, D4.ID_SPAN, n)).astype("int64"), phot_g_mean_mag=g, phot_bp_mean_mag=g + 0.5, phot_rp_mean_mag=g - 0.5, bp_rp=np.full(n, 1.0), ref_epoch=np.full(n, 2017.5),
                 random_index=rng.choice(self.M + 1, n, replace=False).astype("int64"))
        self.members = pd.DataFrame(d)
        self.members["source_id"] = self.members.source_id.where(~self.members.source_id.duplicated(), self.members.source_id + 1)
        for c in D4.CRF_COLUMNS:
            self.members[c] = 1

    def truth_cap(self, k, cap):
        """The ``cap`` smallest random_index of stratum ``k`` of the whole synthetic table: what the collector must return."""
        s = self.members[[D4.stratum_of(x) == k for x in self.members.phot_g_mean_mag]]
        return s.sort_values("random_index").head(cap)

    def slab_queries(self):
        return [q for q in self.queries if "c.source_id >=" in q]

    def tap(self, q, retries=4, deadline=None):
        self.queries.append(q)
        if self.down:
            raise RuntimeError("archive down")
        if "TAP_SCHEMA.columns" in q:
            if not self.crf:
                return pd.DataFrame({"column_name": [], "datatype": [], "arraysize": []})
            names = ["source_id", *D4.CRF_COLUMNS]
            return pd.DataFrame({"column_name": names, "datatype": ["long"] + ["boolean"] * len(D4.CRF_COLUMNS), "arraysize": [None] * len(names)})
        if "TAP_SCHEMA.tables" in q:
            return pd.DataFrame({"table_name": ["gaiadr4.gaia_source", "gaiadr4.qso_candidates"] + (["gaiadr4.gaia_crf4"] if self.crf else [])})
        if "TOP 1 c.source_id" in q:
            form = re.search(r"WHERE (.*)$", q).group(1)
            if form != self.only_form:
                raise RuntimeError(f"syntax error near {form}")
            return pd.DataFrame({"source_id": [1]})
        if "MAX(random_index)" in q:
            return pd.DataFrame({"n": [self.M]})
        if "COUNT(*)" in q:
            return pd.DataFrame({"n": [len(self.members)]})
        if "c.source_id >=" in q:
            id_lo, id_hi = (int(x) for x in re.search(r"c\.source_id >= (\d+) AND c\.source_id < (\d+)", q).groups())
            slab = id_lo // D4.SLAB_WIDTH
            if self.fail_slab.get(slab, 0) > 0:
                self.fail_slab[slab] -= 1
                raise RuntimeError("archive busy")
            groups = re.findall(r"\((?:g\.phot_g_mean_mag >= ([\d.]+) AND )?g\.phot_g_mean_mag < ([\d.]+)(?: AND g\.random_index >= (\d+))? AND g\.random_index < (\d+)\)", q)
            assert len(groups) >= 1
            m = self.members
            keep = np.zeros(len(m), bool)
            for glo, ghi, tlo, thi in groups:
                sel = (m.phot_g_mean_mag < float(ghi)) & (m.random_index < int(thi))
                if glo:
                    sel &= m.phot_g_mean_mag >= float(glo)
                if tlo:
                    sel &= m.random_index >= int(tlo)
                keep |= sel.to_numpy()
            keep &= ((m.source_id >= id_lo) & (m.source_id < id_hi)).to_numpy()
            return m[keep].sample(frac=1.0, random_state=3).reset_index(drop=True)  # not sorted: the collector sorts
        raise AssertionError("unexpected query: " + q[:200])


@pytest.fixture
def archive(monkeypatch):
    def install(**kw):
        a = Archive(**kw)
        monkeypatch.setattr(G, "_tap", a.tap)
        return a

    monkeypatch.setenv("V2_CACHE", "0")
    return install


def _run(tmp_path, *extra):
    return D4.main(["--out", str(tmp_path), "--tries", "1", "--wait", "0", *extra])


def _state(tmp_path):
    return json.loads((tmp_path / "collection_state.json").read_text())


# ------------------------------------------------------------------ D4
def test_the_slabs_cover_the_whole_identifier_range_without_gaps_and_the_last_one_is_open():
    bounds = [D4.slab_bounds(k) for k in range(D4.N_SLABS)]
    assert bounds[0][0] == 0 and bounds[-1][1] == 2**63 and all(bounds[i][1] == bounds[i + 1][0] for i in range(D4.N_SLABS - 1))
    assert bounds[-1][0] < D4.ID_SPAN <= bounds[-1][1]  # the identifier scheme of DR3 (12 x 4^12 pixels x 2^35) ends inside the last slab
    assert D4.PILOT_STEP == 8 and len(range(0, D4.N_SLABS, D4.PILOT_STEP)) == 8 and D4.PILOT_FRACTION == 0.125


def test_the_slab_query_is_a_join_below_a_threshold_per_stratum_with_no_sort_and_the_top_up_asks_only_the_new_range():
    q = D4.slab_query("gaiadr4.gaia_source", "gaiadr4.gaia_crf4", "c.in_crf4 = 'true'", ["source_id", "random_index"], 100, 200, [(0, 0, 5000), (2, 700, 900)])
    assert q.startswith("SELECT g.source_id,g.random_index,c.in_crf4") and "ORDER BY" not in q and "TOP" not in q and "MOD(" not in q
    assert "FROM gaiadr4.gaia_source AS g JOIN gaiadr4.gaia_crf4 AS c ON c.source_id = g.source_id" in q
    assert "c.in_crf4 = 'true' AND c.source_id >= 100 AND c.source_id < 200" in q
    assert "(g.phot_g_mean_mag < 17 AND g.random_index < 5000) OR (g.phot_g_mean_mag >= 18 AND g.phot_g_mean_mag < 19 AND g.random_index >= 700 AND g.random_index < 900)" in q


def test_the_first_threshold_asks_for_one_and_a_half_times_the_cap_or_everything():
    assert D4.first_threshold(8000, 80, 50) == 7501  # (M + 1) * 1.5 * 50 / 80 = 7500.94, rounded up
    assert D4.first_threshold(8000, 40, 50) == 8001  # fewer members than the cap: every label 0 ... M
    assert D4.first_threshold(8000, 0, 50) == 8001  # no pilot row: everything
    assert D4.first_threshold(2_000_000_000, 5_000_000, 20000) == 12_000_001  # (M + 1) = 2,000,000,001 x 0.006


def test_the_five_strata_are_disjoint_cover_g_below_21_and_the_cap_is_20000():
    assert D4.CAP == 20000 and len(D4.STRATA) == 5
    edges = list(D4.STRATA)
    assert edges[0][0] is None and edges[-1][1] == 21.0 and all(edges[i][1] == edges[i + 1][0] for i in range(4))
    assert [D4.stratum_name(*e) for e in edges] == ["G<17", "17-18", "18-19", "19-20", "20-21"]
    assert [D4.stratum_of(g) for g in (10.0, 16.99, 17.0, 18.5, 20.99, 21.0, float("nan"))] == [0, 0, 1, 2, 4, -1, -1]


def test_an_archive_without_gaia_crf4_is_recorded_as_absent_and_is_not_a_failure(archive, tmp_path):
    archive(crf=False)
    assert _run(tmp_path) == 0
    st = _state(tmp_path)
    assert st["crf4_present"] is False and st["tables_like_qso_crf"] == ["gaiadr4.qso_candidates"]
    assert json.loads((tmp_path / "schema_gaia_crf4.json").read_text())["present"] is False
    assert not (tmp_path / "gaia_dr4_crf4.csv.gz").exists() and (tmp_path / "run_info.json").exists()


def test_an_archive_that_does_not_answer_is_a_failure_not_an_absent_table(archive, tmp_path):
    archive(down=True)
    assert _run(tmp_path) == 1
    st = _state(tmp_path)
    assert st["crf4_present"] is None and "archive down" in st["schema_error"]


def test_the_sample_is_exactly_the_cap_smallest_random_index_of_every_stratum(archive, tmp_path):
    a = archive(only_form="c.in_crf4 = 1")
    assert _run(tmp_path, "--cap", "100") == 0
    df = pd.read_csv(tmp_path / "gaia_dr4_crf4.csv.gz", low_memory=False)
    assert len(df) == 500 and (df.groupby("stratum").size() == 100).all()
    for k, (lo, hi) in enumerate(D4.STRATA):
        want = a.truth_cap(k, 100)
        got = df[df.stratum == D4.stratum_name(lo, hi)]
        assert sorted(got.source_id) == sorted(want.source_id)  # not "about": exactly the 100 smallest labels, whatever the thresholds were
    st = _state(tmp_path)
    assert st["true_form"]["used"] == "c.in_crf4 = 1" and len(st["true_form"]["tried"]) == 3  # 'true' and 'True' refused by this archive, 1 accepted
    assert np.allclose(df.phot_g_mean_mag - df.phot_g_mean_mag_archive, 0.0036)  # the strata are defined on the archive G, the rows carry the v3.5 magnitude
    assert st["max_random_index"] == a.M and st["members_total"] == sum(SIZES)
    strata = pd.read_csv(tmp_path / "strata.csv")
    assert strata.cap_reached.all() and (strata.rows_below_threshold >= 100).all() and strata.complete_below_threshold.all()
    assert abs(strata.members_est_main.sum() / sum(SIZES) - 1) < 0.35  # the estimate of the members per stratum from the sample itself
    n_slab = len(a.slab_queries())
    assert n_slab == 8 + 64 + len(st.get("topups", [])) * 64  # the pilot, the main pass, and the top-ups if the pilot estimate was low


def test_a_stratum_with_fewer_members_than_the_cap_keeps_all_of_them(archive, tmp_path):
    a = archive()
    assert _run(tmp_path, "--cap", "250") == 0  # stratum 0 has 200 members
    df = pd.read_csv(tmp_path / "gaia_dr4_crf4.csv.gz", low_memory=False)
    s0 = df[df.stratum == "G<17"]
    assert len(s0) == 200 and sorted(s0.source_id) == sorted(a.members[[D4.stratum_of(x) == 0 for x in a.members.phot_g_mean_mag]].source_id)
    strata = pd.read_csv(tmp_path / "strata.csv")
    assert not strata.cap_reached[0] and strata.cap_reached[1:].all()


def test_a_stratum_that_the_pilot_underestimated_is_topped_up_with_the_new_random_index_range_only(archive, tmp_path, monkeypatch):
    a = archive()
    monkeypatch.setattr(D4, "OVERSHOOT", 0.15)  # the first thresholds are far too low
    monkeypatch.setattr(D4, "MAX_TOPUPS", 8)
    assert _run(tmp_path, "--cap", "100") == 0
    st = _state(tmp_path)
    assert st["topups"], "the low thresholds must have caused a top-up"
    assert st["thresholds_final"] != st["thresholds_first"]
    df = pd.read_csv(tmp_path / "gaia_dr4_crf4.csv.gz", low_memory=False)
    for k, (lo, hi) in enumerate(D4.STRATA):
        assert sorted(df[df.stratum == D4.stratum_name(lo, hi)].source_id) == sorted(a.truth_cap(k, 100).source_id)  # still exactly the smallest labels
    top = [q for q in a.slab_queries() if "g.random_index >=" in q]
    assert top and all("random_index >= 0" not in q for q in top)  # a top-up asks [T_old, T_new), never from 0 again


def test_a_stratum_still_below_the_cap_when_the_top_ups_run_out_is_a_failure_not_a_quiet_short_sample(archive, tmp_path, monkeypatch):
    archive()
    monkeypatch.setattr(D4, "OVERSHOOT", 0.15)
    monkeypatch.setattr(D4, "MAX_TOPUPS", 0)
    assert _run(tmp_path, "--cap", "100") == 1
    st = _state(tmp_path)
    assert st["short_strata"] and json.loads((tmp_path / "run_info.json").read_text())["status"] == "failed"


def test_a_slab_whose_answer_reaches_the_anonymous_limit_is_halved_and_the_sample_does_not_change(archive, tmp_path, monkeypatch):
    a = archive()
    monkeypatch.setattr(D4, "ANON_ROW_LIMIT", 12)  # an answer of 12 rows is "possibly cut"
    assert _run(tmp_path, "--cap", "100") == 0
    df = pd.read_csv(tmp_path / "gaia_dr4_crf4.csv.gz", low_memory=False)
    for k, (lo, hi) in enumerate(D4.STRATA):
        assert sorted(df[df.stratum == D4.stratum_name(lo, hi)].source_id) == sorted(a.truth_cap(k, 100).source_id)
    assert len(a.slab_queries()) > 8 + 64  # the halves were asked as well


def test_a_slab_that_fails_in_the_first_pass_is_asked_once_more_in_the_same_run(archive, tmp_path):
    a = archive(fail_slab={5: 1})
    assert _run(tmp_path, "--cap", "100") == 0
    st = _state(tmp_path)
    assert st["second_pass_of"] == {"main": [5]} and st["passes"]["main"]["5"]["ok"] and "archive busy" in st["passes"]["main"]["5"]["first_pass"]["reason"]
    main = [q for q in a.slab_queries() if "g.random_index >=" not in q]  # the pilot and the main pass (a top-up asks the slabs again, for other labels)
    assert sum(f"c.source_id >= {D4.slab_bounds(5)[0]} " in q for q in main) == 2  # the failed request, then its retry


def test_a_slab_that_fails_twice_is_reported_and_is_not_replaced_and_a_rerun_asks_only_that_slab(archive, tmp_path):
    a = archive(fail_slab={5: 99})
    assert _run(tmp_path, "--cap", "100") == 1
    st = _state(tmp_path)
    assert st["failed_slabs"] == {"main": [5]} and json.loads((tmp_path / "run_info.json").read_text())["status"] == "failed"
    df = pd.read_csv(tmp_path / "gaia_dr4_crf4.csv.gz", low_memory=False)
    lo, hi = D4.slab_bounds(5)
    assert not ((df.source_id >= lo) & (df.source_id < hi)).any()  # the hole is a hole: no other slab stands in for it
    assert not pd.read_csv(tmp_path / "strata.csv").complete_below_threshold.any()
    a.fail_slab.clear()  # the archive recovers; the same directory is run again
    before = len([q for q in a.slab_queries() if "g.random_index >=" not in q])
    assert _run(tmp_path, "--cap", "100") == 0
    assert len([q for q in a.slab_queries() if "g.random_index >=" not in q]) - before == 1  # only the missing slab is asked: the pilot and the other 63 main slabs are on disk
    df = pd.read_csv(tmp_path / "gaia_dr4_crf4.csv.gz", low_memory=False)
    for k, (lo_g, hi_g) in enumerate(D4.STRATA):
        assert sorted(df[df.stratum == D4.stratum_name(lo_g, hi_g)].source_id) == sorted(a.truth_cap(k, 100).source_id)


def test_a_failing_pilot_stops_the_collection_before_the_main_pass(archive, tmp_path):
    a = archive(fail_slab={8: 99})  # slab 8 is a pilot slab
    assert _run(tmp_path) == 1
    st = _state(tmp_path)
    assert st["failed_slabs"] == {"pilot": [8]} and "main" not in st["passes"] and not (tmp_path / "gaia_dr4_crf4.csv.gz").exists()
    assert not any("random_index <" in q and "g.random_index < 200001" in q for q in a.slab_queries())


# ------------------------------------------------------------------ D1: second pass and SELECT *
class Flaky:
    """Fake of the gaia module for D1 batches: the first ``fail_first`` requests fail."""

    BASE_TAP_BUDGET_S = 50.0

    def __init__(self, sky, fail_first=0):
        self.sky, self.fail_first, self.calls = sky, fail_first, 0

    def _release(self):
        from types import SimpleNamespace

        return SimpleNamespace(name="DR4", ref_epoch=2017.5, products={"source": SimpleNamespace(columns=("source_id", "ra", "dec", "pmra", "pmdec"), table="gaia_source")})

    def _table(self, rel, table):
        return f"gaiadr4.{table}"

    def _check_epoch(self, rel, df):
        return None

    def _bounded(self, fn, budget, *args):
        return fn(*args)

    def _tap(self, q):
        self.calls += 1
        if self.calls <= self.fail_first:
            raise RuntimeError("archive busy")
        if "TAP_SCHEMA.columns" in q:
            return pd.DataFrame({"column_name": ["source_id", "ra", "dec", "original_solution_types", "phot_g_mean_mag"], "arraysize": [None, None, None, "50x*", None]})
        if "source_id IN (" in q:  # the exploratory SELECT * of the matched ids
            ids = [int(x) for x in re.search(r"IN \(([\d,]+)\)", q).group(1).split(",")]
            return pd.DataFrame({"source_id": ids, "ra": 1.0, "dec": 2.0, "phot_g_mean_mag": 18.0})
        centres = [(float(a), float(b)) for a, b in re.findall(r"CIRCLE\('ICRS',([-\d.]+),([-\d.]+),", q)]
        keep = np.zeros(len(self.sky), bool)
        for ra, dec in centres:
            keep |= D1.sep_arcsec(ra, dec, self.sky.ra.to_numpy(), self.sky.dec.to_numpy()) <= 15.0
        return self.sky[keep].reset_index(drop=True)


def _truth5():
    return pd.DataFrame({"benchmark_id": [f"t{i}" for i in range(5)], "ra": np.linspace(150, 150.5, 5), "dec": np.linspace(2, 2.5, 5), "truth_class": "QSO", "truth_source": "x"})


def test_a_failed_batch_is_asked_once_more_and_keeps_its_first_pass_reason(tmp_path):
    t = _truth5()
    sky = pd.DataFrame({"source_id": np.arange(5), "ra": t.ra + 1.0 / 3600, "dec": t.dec, "pmra": 0.0, "pmdec": 0.0})
    g = Flaky(sky, fail_first=1)  # the very first request fails, one try per batch
    state = {"batches": {}}
    cand, failed = D1.collect_batches(g, t, 2, 1, 0.0, tmp_path, state)
    assert failed == [0]  # batch 0 failed, batches 1 and 2 were done
    cand, failed = D1.collect_batches(g, t, 2, 1, 0.0, tmp_path, state, second_pass=True)
    assert failed == [] and len(cand) == 5
    rec = state["batches"]["0"]
    assert rec["ok"] and rec["first_pass"]["attempts"] == 1 and "archive busy" in rec["first_pass"]["reason"]
    assert g.calls == 4  # 3 batches + 1 retry: the batches that were done are not asked again


def test_the_exploratory_select_star_leaves_out_unreadable_columns_asks_2000_ids_per_request_and_never_raises(tmp_path, monkeypatch):
    import collect_gaia_pair as P

    monkeypatch.setattr(P, "_NSS_COLUMNS", {})
    g = Flaky(pd.DataFrame({"source_id": [], "ra": [], "dec": [], "pmra": [], "pmdec": []}))
    rec = D1.collect_all_columns(g, list(range(1, 4501)), tmp_path, 1, 0.0)
    assert rec["ok"] and rec["chunks"] == 3 and rec["rows"] == 4500 and rec["left_out"] == ["original_solution_types"]
    assert len(pd.read_csv(tmp_path / "matched_all_columns.csv.gz")) == 4500
    monkeypatch.setattr(P, "_NSS_COLUMNS", {})
    bad = D1.collect_all_columns(Flaky(pd.DataFrame(), fail_first=99), list(range(1, 10)), tmp_path / "x", 1, 0.0)
    assert bad["ok"] is False and bad["reason"]  # recorded, not raised


# ------------------------------------------------------------------ D1: the product stage (run 47603245082 lost vari_summary to a 2,000-id request of 138 s against a budget of 80 s)
def _split_top(text):
    parts, depth, cur = [], 0, ""
    for ch in text:
        depth += ch == "("
        depth -= ch == ")"
        if ch == "," and depth == 0:
            parts.append(cur)
            cur = ""
        else:
            cur += ch
    return parts + [cur]


class Products:
    """Answers the product queries of ``gaia_dr3._merge_optional``: one row per asked id with every selected column; ``fail`` = {table: number of requests that fail} (None: always)."""

    def __init__(self, monkeypatch, fail=None):
        self.calls, self.budgets, self.fail = [], [], dict(fail or {})
        monkeypatch.setattr(G, "_tap", self.tap)
        monkeypatch.setattr(G, "_bounded", self.bounded)

    def bounded(self, fn, budget, *args):
        self.budgets.append(budget)
        return fn(*args)

    def tap(self, q, retries=4, deadline=None):
        m = re.match(r"SELECT (.*?) FROM (\S+) WHERE source_id IN \(([\d,]+)\)", q)
        cols, table, ids = m.group(1), m.group(2), [int(x) for x in m.group(3).split(",")]
        self.calls.append((table.split(".")[-1], len(ids)))
        name = table.split(".")[-1]
        if name in self.fail:
            if self.fail[name] is None or self.fail[name] > 0:
                if self.fail[name] is not None:
                    self.fail[name] -= 1
                raise TimeoutError("budget")
        out = {"source_id": ids}
        for c in _split_top(cols)[1:]:
            out[re.split(r" AS ", c.strip())[-1].strip()] = 1.0
        return pd.DataFrame(out)

    def n(self, table):
        return [n for t, n in self.calls if t == table]


def _cands(n=1200):
    return pd.DataFrame({"source_id": np.arange(1, n + 1, dtype="int64"), "ra": 1.0})


def test_the_variability_summary_is_asked_500_ids_per_request_and_the_other_products_keep_the_production_size(monkeypatch):
    a = Products(monkeypatch)
    rel, state = G.RELEASES["DR4"], {}
    df = D1.merge_products(G, _cands(), rel, time.monotonic() + 3600, state)
    assert a.n("vari_summary") == [500, 500, 200]
    assert a.n("ap_class") == [1200] and a.n("vari_classifier_result") == [1200]  # one request of 1,200 ids: the production chunk is 2,000
    assert max(a.budgets) == 400.0 and min(a.budgets) == G.OPTIONAL_TAP_BUDGET_S  # 400 s only for the variability summary
    assert (G.OPTIONAL_CHUNK, G.OPTIONAL_TAP_BUDGET_S) == (2000, 80.0)  # the production sizes are put back
    assert state["product_first_pass_not_ok"] == {} and all(p["status"] == "ok" and not p["second_pass"] for p in state["product_passes"])
    assert df["gaia_vari_summary_query_status"].eq("ok").all() and df["in_vari_agn"].eq(1.0).all()


def test_a_product_that_is_not_ok_in_the_first_pass_is_asked_once_more_with_200_ids_and_its_columns_are_not_doubled(monkeypatch):
    a = Products(monkeypatch, fail={"vari_summary": 1})  # the first request of the first pass times out
    state = {}
    df = D1.merge_products(G, _cands(), G.RELEASES["DR4"], time.monotonic() + 3600, state)
    assert a.n("vari_summary") == [500] + [200] * 6  # one failed request of the first pass (it stops there), then 6 x 200 ids
    assert state["product_first_pass_not_ok"] == {"gaia_vari_summary_query_status": "error:TimeoutError"}
    second = [p for p in state["product_passes"] if p["second_pass"]]
    assert len(second) == 1 and second[0]["ids_per_request"] == 200 and second[0]["status"] == "ok"
    assert df["gaia_vari_summary_query_status"].eq("ok").all() and df["in_vari_agn"].eq(1.0).all()
    assert not [c for c in df.columns if c.endswith(("_x", "_y"))] and df.columns.is_unique


def test_a_product_that_is_not_ok_twice_is_reported_and_asked_only_twice(monkeypatch):
    a = Products(monkeypatch, fail={"ap_class": None})  # always times out
    state = {}
    df = D1.merge_products(G, _cands(), G.RELEASES["DR4"], time.monotonic() + 3600, state)
    assert a.n("ap_class") == [1200] + [200]  # the first pass stops at its first failing request, the second pass too: two asks, no third
    assert df["gaia_ap_query_status"].iloc[0] == "error:TimeoutError"  # reported, not replaced
    assert state["product_first_pass_not_ok"] == {"gaia_ap_query_status": "error:TimeoutError"}
    cls = [dict(G.RELEASES["DR4"].products["ap_class"].rename or ()).get(c, c) for c in G.RELEASES["DR4"].products["ap_class"].columns]
    xp = [dict(G.RELEASES["DR4"].products["ap_xp"].rename or ()).get(c, c) for c in G.RELEASES["DR4"].products["ap_xp"].columns]
    assert df[cls].isna().all().all() and df[xp].eq(1.0).all().all()  # the failed table is empty, its sibling under the same status column was asked again and is filled
    assert df["gaia_vari_summary_query_status"].eq("ok").all()  # the other products are untouched by the failure


# ------------------------------------------------------------------ D1 supplement: vari_summary for the candidate ids of the first run, merged by source_id (ADDENDUM 2)
VS = _load(G4 / "collect_dr4_vari_supplement.py", "t_collect_dr4_vari_supplement")


class VariArchive:
    """``vari_summary`` of a synthetic sky: only the sources with ``source_id % 7 == 0`` are listed.  A request with more than ``fail_over`` ids times out; a request that holds an id of ``bad`` always fails."""

    def __init__(self, monkeypatch, fail_over=None, bad=()):
        self.sizes, self.budgets, self.fail_over, self.bad = [], [], fail_over, set(bad)
        monkeypatch.setattr(G, "_tap", self.tap)
        monkeypatch.setattr(G, "_bounded", self.bounded)

    def bounded(self, fn, budget, *args):
        self.budgets.append(budget)
        return fn(*args)

    def tap(self, q, retries=4, deadline=None):
        m = re.match(r"SELECT (.*?) FROM (\S+) WHERE source_id IN \(([\d,]+)\)", q)
        ids = [int(x) for x in m.group(3).split(",")]
        self.sizes.append(len(ids))
        if (self.fail_over is not None and len(ids) > self.fail_over) or self.bad & set(ids):
            raise TimeoutError("budget")
        listed = [i for i in ids if i % 7 == 0]
        out = {"source_id": listed}
        for c in _split_top(m.group(1))[1:]:
            out[re.split(r" AS ", c.strip())[-1].strip()] = [True] * len(listed)
        return pd.DataFrame(out)


def _first_run(tmp_path, n=1200):
    """The files of a first D1 run as the collector wrote them: the variability columns empty and the status an error, rows in an order of their own."""
    rel = G.RELEASES["DR4"]
    prod = rel.products["vari_summary"]
    cols = [dict(prod.rename or ()).get(c, c) for c in prod.columns]
    rng = np.random.default_rng(3)
    ids = rng.permutation(np.arange(1, n + 1, dtype="int64"))
    cand = pd.DataFrame({"catalog": "Gaia DR3", "source_id": ids, "ra": rng.uniform(0, 360, n), "gaia_vari_classifier_query_status": "ok"})
    for c in cols:
        cand[c] = np.nan
    cand["gaia_vari_summary_query_status"] = "error:TimeoutError"
    trd = cand.iloc[rng.permutation(n)[: n // 2]].reset_index(drop=True)
    trd.insert(0, "benchmark_id", [f"b{i}" for i in range(len(trd))])
    d = tmp_path / "first"
    d.mkdir()
    cand.to_csv(d / "candidates.csv.gz", index=False, compression="gzip")
    trd.to_csv(d / "gaia_dr4_trd.csv.gz", index=False, compression="gzip")
    return d, VS.ids_sha256(ids), cols


def _supplement(tmp_path, first, lock, *extra):
    return VS.main(["--first", str(first), "--out", str(tmp_path / "out"), "--ids-sha256", lock, "--tries", "1", "--wait", "0", *extra])


def test_the_supplement_asks_500_ids_per_request_merges_by_source_id_and_leaves_the_first_run_untouched(tmp_path, monkeypatch):
    a = VariArchive(monkeypatch)
    first, lock, cols = _first_run(tmp_path)
    before = {f.name: f.read_bytes() for f in first.iterdir()}
    assert _supplement(tmp_path, first, lock) == 0
    assert a.sizes == [500, 500, 200] and set(a.budgets) == {400.0}
    assert {f.name: f.read_bytes() for f in first.iterdir()} == before  # the first run's files are only read
    for name in ("candidates", "gaia_dr4_trd"):
        old = pd.read_csv(first / f"{name}.csv.gz", float_precision="round_trip")
        new = pd.read_csv(tmp_path / "out" / f"{name}_with_vari.csv.gz", float_precision="round_trip")
        assert list(new.columns) == list(old.columns) and len(new) == len(old)  # same rows, same row order, same column order
        assert new["source_id"].tolist() == old["source_id"].tolist() and new["ra"].tolist() == old["ra"].tolist()
        assert new["gaia_vari_summary_query_status"].eq("ok").all()
        listed = new["source_id"] % 7 == 0
        assert new.loc[listed, "in_vari_agn"].astype(bool).all() and new.loc[~listed, "in_vari_agn"].isna().all()
    state = json.loads((tmp_path / "out" / "supplement_state.json").read_text())
    assert state["status"] == "ok" and state["ids"] == 1200 and state["failed_ids"] == 0 and state["supplement_rows"] == 1200 // 7


def test_a_request_that_times_out_is_asked_once_more_in_200_id_pieces_and_a_piece_that_fails_again_is_reported_not_replaced(tmp_path, monkeypatch):
    a = VariArchive(monkeypatch, fail_over=300, bad={1})  # every 500-id request times out; the piece with the id 1 never answers
    first, lock, cols = _first_run(tmp_path)
    assert _supplement(tmp_path, first, lock) == 1
    assert a.sizes == [500, 200, 200, 100, 500, 200, 200, 100, 200]  # two 500-id requests time out and are asked once more in pieces; the last chunk (200 ids) answers at once; nothing is asked a third time
    assert set(a.budgets) == {400.0, 440.0}
    new = pd.read_csv(tmp_path / "out" / "candidates_with_vari.csv.gz")
    failed = new["gaia_vari_summary_query_status"] != "ok"
    assert set(new.loc[failed, "gaia_vari_summary_query_status"]) == {"error:TimeoutError"} and failed.sum() == 200  # exactly the ids of the piece 1 ... 200 (sorted ids)
    assert new.loc[failed, "source_id"].between(1, 200).all()
    assert new.loc[~failed & (new["source_id"] % 7 == 0), "in_vari_agn"].astype(bool).all()  # the other pieces answered
    trd = pd.read_csv(tmp_path / "out" / "gaia_dr4_trd_with_vari.csv.gz")
    assert (trd["gaia_vari_summary_query_status"] != "ok").sum() == trd["source_id"].between(1, 200).sum()  # a matched object carries the status of its source
    state = json.loads((tmp_path / "out" / "supplement_state.json").read_text())
    assert state["status"] == "failed" and state["failed_ids"] == 200 and state["chunks"]["0"]["first_pass"]["reason"].startswith("TimeoutError")


def test_an_id_list_that_is_not_the_locked_one_is_refused_before_any_request(tmp_path, monkeypatch):
    a = VariArchive(monkeypatch)
    first, lock, cols = _first_run(tmp_path)
    assert _supplement(tmp_path, first, "0" * 64) == 2
    assert a.sizes == [] and not (tmp_path / "out" / "candidates_with_vari.csv.gz").exists()
    assert "locked" in json.loads((tmp_path / "out" / "supplement_state.json").read_text())["status"]


def test_the_locked_id_list_hash_is_the_sha256_of_the_sorted_decimal_ids_one_per_line():
    import hashlib

    assert VS.ids_sha256([3, 1, 2, 2]) == hashlib.sha256(b"1\n2\n3\n").hexdigest()


# ------------------------------------------------------------------ the cones: failed ones are asked once more, never replaced
def _entry(ok3=True, ok4=True):
    return {"DR3": {"ok": ok3, "attempts": 8, "reason": None if ok3 else "busy", "rows": 10}, "DR4": {"ok": ok4, "attempts": 3, "reason": None if ok4 else "busy", "rows": 9}}


def test_a_cone_is_failed_when_a_release_is_not_ok_or_when_it_is_missing_from_the_state():
    state = {"regions": {"a": _entry(), "b": _entry(ok4=False), "c": _entry(ok3=False)}}
    assert RT.failed_names(state, ["a", "b", "c", "d"]) == ["b", "c", "d"]
    assert RT.failed_names({"regions": {}}, ["a"]) == ["a"]


def test_the_retried_cone_replaces_the_files_and_keeps_the_first_pass_answer(tmp_path):
    first, retry = tmp_path / "first", tmp_path / "retry"
    for d, ok in ((first, False), (retry, True)):
        (d / "b" / "dr4").mkdir(parents=True)
        (d / "b" / "dr4" / "f.csv").write_text("old" if not ok else "new")
        (d / "collection_state.json").write_text(json.dumps({"regions": {"b": _entry(ok4=ok)}}))
    (first / "a").mkdir()
    (first / "collection_state.json").write_text(json.dumps({"regions": {"a": _entry(), "b": _entry(ok4=False)}}))
    assert RT.merge_retry(first, retry) == ["b"]
    st = json.loads((first / "collection_state.json").read_text())
    assert st["regions"]["b"]["retried"] and st["regions"]["b"]["first_pass"]["DR4"]["ok"] is False and st["regions"]["b"]["DR4"]["ok"] is True
    assert (first / "b" / "dr4" / "f.csv").read_text() == "new" and (first / "a").exists() and "retried" not in st["regions"]["a"]
    assert st["second_pass_of"] == ["b"] and RT.failed_names(st, ["a", "b"]) == []


def test_a_cone_that_fails_again_is_reported_by_the_check_step_and_nothing_else_replaces_it(tmp_path, capsys):
    (tmp_path / "collection_state.json").write_text(json.dumps({"regions": {"a": _entry(), "b": _entry(ok4=False)}}))
    assert RT.main(["check", "--dir", str(tmp_path), "--names", "a,b"]) == 1
    assert "b" in capsys.readouterr().err
    assert RT.main(["failed", "--dir", str(tmp_path), "--names", "a,b"]) == 0 and capsys.readouterr().out.strip() == "b"
    assert RT.main(["check", "--dir", str(tmp_path), "--names", "a"]) == 0


def test_a_retry_directory_with_a_path_in_a_cone_name_is_refused(tmp_path):
    (tmp_path / "d").mkdir()
    (tmp_path / "r").mkdir()
    (tmp_path / "d" / "collection_state.json").write_text(json.dumps({"regions": {}}))
    (tmp_path / "r" / "collection_state.json").write_text(json.dumps({"regions": {"../x": _entry()}}))
    with pytest.raises(ValueError):
        RT.merge_retry(tmp_path / "d", tmp_path / "r")
