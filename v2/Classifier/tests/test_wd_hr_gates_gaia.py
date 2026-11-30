"""The committed Gaia crossmatch of the WD HR-gates truth lists (2.62.18): slim tables, stable keys as text, provenance, the batch cache, the checks."""

from __future__ import annotations

import importlib.util
import json
import sys
import types
from pathlib import Path

import unittest

import numpy as np
import pandas as pd

try:
    import pytest
except ImportError:  # the cross-validation workflow runs ``unittest discover`` without pytest (2.61.7)
    raise unittest.SkipTest("these tests use pytest fixtures; run them with pytest")

V2 = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(V2 / "Get_data"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import throttle  # noqa: E402
from test_collect_star_gaia import FakeVizier, _truth  # noqa: E402  (the VizieR double of the fallback tests)


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


BIG = "2994749870283368448"  # a specobjid: more than 2**53, a float would change its last digits


def _gaia_columns(n: int, rng) -> dict:
    """The VizieR I/355 columns the collector renames, with values that reach every branch of the gates (good and bad parallaxes, motions, C*)."""
    plx = rng.uniform(-1, 30, n)
    return {"Source": np.arange(10**18, 10**18 + n), "RA_ICRS": np.zeros(n), "DE_ICRS": np.zeros(n), "Plx": plx, "e_Plx": rng.uniform(0.05, 3, n),
            "pmRA": rng.normal(0, 80, n), "e_pmRA": rng.uniform(0.05, 2, n), "pmDE": rng.normal(0, 80, n), "e_pmDE": rng.uniform(0.05, 2, n),
            "RUWE": rng.uniform(0.8, 2.0, n), "Gmag": rng.uniform(14, 20.5, n), "BPmag": rng.uniform(14, 21, n), "RPmag": rng.uniform(13, 20, n),
            "BP-RP": rng.uniform(-0.5, 2.5, n), "FG": rng.uniform(1e2, 1e5, n), "e_FG": rng.uniform(1, 50, n), "FBP": rng.uniform(1e2, 1e5, n),
            "e_FBP": rng.uniform(1, 80, n), "FRP": rng.uniform(1e2, 1e5, n), "e_FRP": rng.uniform(1, 80, n), "E(BP/RP)": rng.uniform(1.0, 1.6, n),
            "Teff": rng.uniform(4000, 9000, n), "logg": rng.uniform(1, 5, n), "Dup": np.zeros(n, int)}  # fmt: skip


class FakeXMatch:
    """CDS XMatch: every uploaded position gets one Gaia row at 0.1''; ``down`` makes it refuse (the VizieR fallback then answers)."""

    down = False
    asked: list = []

    @classmethod
    def query(cls, cat1=None, **kw):
        if cls.down:
            raise ConnectionError("cdsxmatch.u-strasbg.fr refused")
        u = cat1.to_pandas()
        cls.asked.append(len(u))
        rng = np.random.default_rng(7)
        d = pd.DataFrame({"angDist": 0.1, "benchmark_id": u.benchmark_id.astype(str), "truth_ra": u.truth_ra, "truth_dec": u.truth_dec, **_gaia_columns(len(u), rng)})
        d["specobjid"] = "999"  # a column of the same name in the answer must not replace the truth list's key
        return types.SimpleNamespace(to_pandas=lambda: d)


@pytest.fixture
def C(monkeypatch, tmp_path):
    monkeypatch.setenv("V2_CACHE_DIR", str(tmp_path / "v2cache"))
    monkeypatch.setattr(throttle, "pause", lambda: 0.0)
    monkeypatch.setattr(throttle, "install", lambda: None)
    throttle._preferred.update(host=None, until=0.0)
    throttle._unreachable.clear()
    FakeVizier.scenario, FakeVizier.calls, FakeVizier.cached = {}, [], {}
    FakeXMatch.down, FakeXMatch.asked = False, []
    pkg, vz, xm = types.ModuleType("astroquery"), types.ModuleType("astroquery.vizier"), types.ModuleType("astroquery.xmatch")
    vz.Vizier, xm.XMatch = FakeVizier, FakeXMatch
    monkeypatch.setitem(sys.modules, "astroquery", pkg)
    monkeypatch.setitem(sys.modules, "astroquery.vizier", vz)
    monkeypatch.setitem(sys.modules, "astroquery.xmatch", xm)
    m = _load("collect_star_gaia_wd", V2 / "Classifier" / "collect_star_gaia.py")
    monkeypatch.setattr(m, "RETRY_SLEEP_S", 0.0)
    return m


def _truth_file(tmp_path: Path, n: int = 6) -> Path:
    t = pd.DataFrame({"specobjid": [BIG] + [str(10**18 + i) for i in range(1, n)], "ra": [10.0 + i for i in range(n)], "dec": [20.0] * n,
                      "star_truth_class": ["WHITE_DWARF", "NON_WD"] * (n // 2), "benchmark_id": [f"B{i:04d}" for i in range(n)],
                      "truth_source": "SDSS", "truth_quality": "zwarning=0"})  # fmt: skip
    p = tmp_path / "truth.csv"
    t.to_csv(p, index=False)
    return p


def test_the_slim_table_has_the_identifiers_the_stable_keys_and_the_gate_inputs_only(C, tmp_path):
    out = tmp_path / "t.csv.gz"
    C.run(_truth_file(tmp_path), out, min_matches=1, slim=True)
    d = pd.read_csv(out, dtype={"specobjid": str})
    assert list(d.columns) == ["benchmark_id", "star_truth_class", "truth_source", "truth_quality", "specobjid", *C.SLIM_GAIA, *C.EVAL_INPUTS]
    assert d.specobjid.iloc[0] == BIG  # the truth list's key, as text, not the answer's column of the same name
    assert set(d.gaia_service) == {"CDS XMatch vizier:I/355/gaiadr3"}


def test_the_slim_table_gives_the_evaluation_of_the_full_table_for_every_gate(C, tmp_path):
    ev = _load("evaluate_wd_hr_gates_t", V2 / "Classifier" / "evaluate_wd_hr_gates.py")
    star = ev.load_star()
    t = _truth_file(tmp_path, 400)
    full, slim = tmp_path / "full.csv", tmp_path / "slim.csv"
    C.run(t, full, min_matches=1)
    C.run(t, slim, min_matches=1, slim=True)
    a, b = pd.read_csv(full), pd.read_csv(slim)
    assert len(b.columns) < len(a.columns)
    for gate in star.HR_GATES:
        assert ev.evaluate(a, star, gate) == ev.evaluate(b, star, gate), gate
    assert ev.evaluate(a, star, "plx4_or_pm10_p75")["flagged_wd"] > 0  # the sample reaches the flagged branch


def test_a_slim_table_without_a_gate_input_is_refused(C, tmp_path, monkeypatch):
    monkeypatch.setattr(C, "EVAL_INPUTS", (*C.EVAL_INPUTS, "phot_variable_flag"))
    with pytest.raises(KeyError, match="phot_variable_flag"):
        C.run(_truth_file(tmp_path), tmp_path / "t.csv.gz", min_matches=1, slim=True)


def test_the_gzip_table_is_the_same_bytes_when_made_again(C, tmp_path):
    t = _truth_file(tmp_path)
    C.run(t, tmp_path / "a.csv.gz", min_matches=1, slim=True)
    C.run(t, tmp_path / "b.csv.gz", min_matches=1, slim=True)
    assert (tmp_path / "a.csv.gz").read_bytes() == (tmp_path / "b.csv.gz").read_bytes()  # no time stamp in the gzip header


def test_the_provenance_names_the_service_the_radius_the_collector_and_the_truth_list(C, tmp_path):
    t, out, prov = _truth_file(tmp_path), tmp_path / "t.csv.gz", tmp_path / "t.provenance.json"
    C.run(t, out, min_matches=1, slim=True, provenance=prov)
    r = json.loads(prov.read_text())
    assert r["services"] == {"CDS XMatch vizier:I/355/gaiadr3": 6} and r["gaia_table"] == "I/355/gaiadr3" and r["gaia_release"] == "Gaia DR3"
    assert r["match_radius_arcsec"] == 2.0 and r["vizier_query_radius_arcsec"] is None
    assert r["truth_sha256"] == C.sha256_file(t) and r["table_sha256"] == C.sha256_file(out) and r["matched"] == 6
    assert r["collector_sha256"] == C.sha256_file(V2 / "Classifier" / "collect_star_gaia.py") and r["v2_version"]
    assert r["collected_utc_first"] and r["columns"][0] == "benchmark_id"


def test_the_vizier_rows_name_the_mirror_that_answered_and_the_query_radius(C, tmp_path):
    FakeXMatch.down = True
    prov = tmp_path / "p.json"
    C.run(_truth_file(tmp_path), tmp_path / "t.csv", min_matches=1, provenance=prov)
    r = json.loads(prov.read_text())
    assert r["services"] == {"VizieR I/355/gaiadr3 vizier.cds.unistra.fr": 6}
    assert r["vizier_query_radius_arcsec"] == 2.0 + C.EPOCH_MARGIN_ARCSEC


def test_an_answer_from_astroquerys_own_cache_is_not_given_the_mirror_of_the_batch_before(C):
    first = C._vizier_fallback(_truth(4), 2.0)
    again = C._vizier_fallback(_truth(4), 2.0)  # FakeVizier serves the same request from its cache, as astroquery does
    assert set(first.gaia_service) == {"VizieR I/355/gaiadr3 vizier.cds.unistra.fr"}
    assert set(again.gaia_service) == {"VizieR I/355/gaiadr3 astroquery cache"}


def test_a_finished_block_comes_from_the_batch_cache_and_gives_the_same_rows(C, tmp_path):
    cache = C.BlockCache(tmp_path / "blocks")
    a, ma = C._vizier_blocks(_truth(10), 2.0, cache, block=4)
    assert [n for n, _ in FakeVizier.calls] == [4, 4, 2] and cache.asked == 3 and len(ma) == 3
    FakeVizier.calls, FakeVizier.cached = [], {}
    cache2 = C.BlockCache(tmp_path / "blocks")
    b, mb = C._vizier_blocks(_truth(10), 2.0, cache2, block=4)
    assert FakeVizier.calls == [] and cache2.reused == 3  # nothing asked again
    pd.testing.assert_frame_equal(a, b)
    assert [m["collected_utc"] for m in ma] == [m["collected_utc"] for m in mb]  # the date is the block's, not the run's
    # a block whose record was not written (the run stopped between the two files) is asked again
    (tmp_path / "blocks" / f"{ma[1]['key']}.json").unlink()
    cache3 = C.BlockCache(tmp_path / "blocks")
    c, _ = C._vizier_blocks(_truth(10), 2.0, cache3, block=4)
    assert [n for n, _ in FakeVizier.calls] == [4] and cache3.reused == 2
    pd.testing.assert_frame_equal(a, c)


def test_the_block_key_follows_the_positions_and_the_radius():
    C = _load("collect_star_gaia_key", V2 / "Classifier" / "collect_star_gaia.py")
    t = _truth(4)
    k = C._block_key(t, 2.0)
    assert k == C._block_key(t.copy(), 2.0)
    assert k != C._block_key(t, 3.0)
    moved = t.copy()
    moved.loc[2, "ra"] += 1e-9
    assert k != C._block_key(moved, 2.0)
    renamed = t.copy()
    renamed.loc[0, "benchmark_id"] = "X"
    assert k != C._block_key(renamed, 2.0)


# -- the wrapper ------------------------------------------------------------------------------------------------------------------------------


@pytest.fixture
def W(C, monkeypatch, tmp_path):
    """wd_hr_gates_gaia.py over a v2 tree in tmp_path with three small truth lists."""
    w = _load("wd_hr_gates_gaia_t", V2 / "Classifier" / "wd_hr_gates_gaia.py")
    monkeypatch.setattr(w, "_collector", lambda: C)
    root = tmp_path / "v2"
    for name, s in w.SETS.items():
        p = root / s["truth"]
        p.parent.mkdir(parents=True, exist_ok=True)
        t = pd.read_csv(_truth_file(tmp_path), dtype=str)
        if s.get("mixed"):
            t = t.drop(columns=["star_truth_class"]).assign(**{"class": ["STAR", "STAR", "QSO", "GALAXY", "STAR", "STAR"], "subclass": ["WD", "K3", "", "", "WDhotter", None]})
        t.to_csv(p, index=False)
    monkeypatch.setattr(w, "SETS", {k: dict(v, min_matches=1) for k, v in w.SETS.items()})
    return w, root


def test_the_mixed_list_marks_wd_stars_and_keeps_the_spectroscopic_class(W):
    w, root = W
    m = w.mixed_truth(root / w.SETS["sdss_mixed"]["truth"])
    assert list(m.star_truth_class) == ["WHITE_DWARF", "NON_WD", "NON_WD", "NON_WD", "WHITE_DWARF", "NON_WD"]
    assert list(m.origin_class) == ["STAR", "STAR", "QSO", "GALAXY", "STAR", "STAR"] and m.specobjid.iloc[0] == BIG


def test_collected_tables_pass_the_check_until_a_truth_list_or_a_table_changes(W, tmp_path):
    w, root = W
    out = tmp_path / "new"
    done = w.collect(out, tmp_path / "cache", v2=root)
    assert sorted(done) == sorted(w.SETS) and w.check(out, v2=root) == []
    mixed = json.loads(w.provenance_path("sdss_mixed", out).read_text())
    assert mixed["truth_file"] == "benchmark/truth_data/ground_truth.csv" and mixed["derivation"] == w.MIXED_RULE
    assert mixed["truth_sha256"] == C_sha(root / "benchmark/truth_data/ground_truth.csv") != mixed["derived_truth_sha256"]
    assert w.features(out) == [f"{s['label']}={out / (n + '.csv.gz')}" for n, s in w.SETS.items()]
    lamost = root / w.SETS["lamost_star"]["truth"]
    lamost.write_text(lamost.read_text() + "B9999,1,2,NON_WD,B9999,LAMOST,ok\n")
    assert [p.split(":")[0] for p in w.check(out, v2=root)] == ["lamost_star"]
    t = w.table("sdss_star", out)
    pd.read_csv(t).iloc[:3].to_csv(t, index=False)
    problems = w.check(out, v2=root)
    assert any(p.startswith("sdss_star:") and "not the table its provenance describes" in p for p in problems)


def test_the_run_record_names_the_truth_lists_that_were_read(W):
    w, root = W
    assert w.truth_inputs(v2=root) == [root / s["truth"] for s in w.SETS.values()]
    assert w.truth_inputs(["lamost_star"], v2=root) == [root / "Classifier/lamost_star_external_truth.csv"]


def test_a_missing_table_is_reported_not_skipped(W, tmp_path):
    w, root = W
    problems = w.check(tmp_path / "nothing", v2=root)
    assert len(problems) == 3 and all("missing" in p for p in problems)


def test_compare_marks_the_gates_that_differ():
    w = _load("wd_hr_gates_gaia_c", V2 / "Classifier" / "wd_hr_gates_gaia.py")
    r = dict(rows=10, usable=8, flagged_wd=3, true_wd=4, tp=3, fp=0, wd_precision=1.0, wd_recall=0.75)
    old = {"sdss_star": {"broad": r, "plx4": r}}
    new = {"sdss_star": {"broad": r, "plx4": dict(r, fp=1, wd_precision=0.75)}}
    t = w.compare(old, new)
    assert list(t.same) == [True, False] and list(t.gate) == ["broad", "plx4"]


def C_sha(p: Path) -> str:
    import hashlib

    return hashlib.sha256(p.read_bytes()).hexdigest()
