"""Gaia: an empty answer after a failed ESA TAP is a failure, an empty answer from a working TAP is an empty sky (defect O4, 2026-12-12).

Before: the TAP raised, the VizieR copy answered with no table, ``fetch`` returned an empty frame and the controller wrote status ``empty`` (cached for a day, no failure in the coverage
record): set B ``bngp_207m05`` has no Gaia row although its neighbours have 400-900.  After: the three cases are told apart, each by a test that runs the real ``fetch`` (the services are
replaced by made-up answers; nothing is requested) and then the controller's status and ``failed_collectors``.
"""

from __future__ import annotations

import dataclasses
import sys
from pathlib import Path

import pandas as pd
import pytest

GET = Path(__file__).resolve().parents[2] / "Get_data"
sys.path.insert(0, str(GET))
import gaia_dr3 as g  # noqa: E402
import controller as C  # noqa: E402

RA, DEC, R = 207.78, -4.90, 2.0


def _src():
    return pd.DataFrame({"Source": [1, 2], "RA_ICRS": [RA, RA + 0.001], "DE_ICRS": [DEC, DEC + 0.001], "Plx": [1.0, 2.0], "Gmag": [15.0, 19.0]})


@pytest.fixture
def env(monkeypatch, tmp_path):
    monkeypatch.setenv("V2_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.delenv("V2_GAIA_SOURCE", raising=False)
    monkeypatch.delenv("V2_GAIA_RELEASE", raising=False)
    monkeypatch.setattr(g, "_merge_fidelity", lambda df, deadline=None: df.assign(gaia_fidelity_query_status="ok"))  # no request
    monkeypatch.setattr(C, "_load_collector", lambda name: g)  # the collector that is tested, not a second copy of the file
    return tmp_path


def _tap_answers(monkeypatch, df):
    def bounded(fn, budget, *a):
        return df.copy()

    monkeypatch.setattr(g, "_bounded", bounded)


def _tap_fails(monkeypatch, exc=None):
    def bounded(fn, budget, *a):
        raise exc or RuntimeError("Gaia TAP failed after retries; async=HTTPError('502'); sync=HTTPError('502')")

    monkeypatch.setattr(g, "_bounded", bounded)


def _copy(monkeypatch, src):
    calls = []

    def cone(cat, *a, **k):
        calls.append(cat)
        return src if cat == "I/355/gaiadr3" else None

    monkeypatch.setattr(g, "vizier_cone", cone)
    return calls


def _collect(tmp_path, ra=RA, dec=DEC, r=R):
    out = tmp_path / "raw"
    out.mkdir(exist_ok=True)
    res = C._collect_one("gaia_dr3", ra, dec, r, out, C._tag(ra, dec, r))
    pd.DataFrame([res]).to_csv(out / f"collection_summary_{C._tag(ra, dec, r)}.csv", index=False)
    return res, out


# ------------------------------------------------------------------------------------------------------------------------------ the three cases
def test_a_working_tap_with_no_row_is_an_empty_sky(monkeypatch, env):
    _tap_answers(monkeypatch, pd.DataFrame(columns=["source_id", "ra", "dec"]))
    monkeypatch.setattr(g, "_vizier_fallback", lambda *a: pytest.fail("the copy is not asked when the TAP answered"))
    res, out = _collect(env)
    assert res["status"] == "empty" and res["rows"] == 0 and res["error"] == ""
    assert C.failed_collectors(out) == [] and C.failed_collectors(out, "all") == []  # not a failure, not an alternative source


def test_a_failed_tap_and_a_copy_with_rows_is_an_alternative_source(monkeypatch, env):
    _tap_fails(monkeypatch)
    _copy(monkeypatch, _src())
    res, out = _collect(env)
    assert res["status"] == "ok" and res["rows"] == 2
    csv = pd.read_csv(next(out.glob("gaia_dr3_ra*.csv")), dtype=str)
    assert set(csv["gaia_base_query_status"]) == {"vizier_fallback"}
    assert C.failed_collectors(out) == ["gaia_dr3"]  # asked again by --retry-failed (the alternative-source path of catalog_coverage), as before


def test_a_failed_tap_and_a_copy_with_no_row_is_an_error_not_an_empty_sky(monkeypatch, env):
    _tap_fails(monkeypatch)
    calls = _copy(monkeypatch, None)
    res, out = _collect(env)
    assert calls and res["status"] == "error" and res["rows"] == 0 and not res["output_file"]
    assert "EmptyNotConfirmed" in res["error"] and "not confirmed empty" in res["error"] and "Gaia TAP failed" in res["error"]
    assert C.failed_collectors(out) == ["gaia_dr3"] and C.failed_collectors(out, "all") == ["gaia_dr3"]  # the new failure is picked up by the retry
    assert not list(out.glob("gaia_dr3_ra*.csv"))  # no file that Stage 1 would read as "no Gaia sources here"


def test_a_failed_tap_and_a_failed_copy_is_an_error_as_before(monkeypatch, env):
    _tap_fails(monkeypatch)
    monkeypatch.setattr(g, "vizier_cone", lambda *a, **k: (_ for _ in ()).throw(ConnectionError("all mirrors down")))
    res, out = _collect(env)
    assert res["status"] == "error" and "all mirrors down" in res["error"]
    assert C.failed_collectors(out) == ["gaia_dr3"]


def test_the_error_is_not_cached_so_the_next_search_asks_again(monkeypatch, env):
    _tap_fails(monkeypatch)
    _copy(monkeypatch, None)
    res, _ = _collect(env)
    assert res["status"] == "error"
    _tap_answers(monkeypatch, pd.DataFrame(columns=["source_id", "ra", "dec"]))  # the TAP is back: now the sky is known to be empty
    res2, _ = _collect(env)
    assert res2["cache"] == "miss" and res2["status"] == "empty"


# ------------------------------------------------------------------------------------------------------------------------------ the copy asked on purpose
def test_the_copy_chosen_by_the_user_may_answer_empty(monkeypatch, env):
    monkeypatch.setenv("V2_GAIA_SOURCE", "vizier")
    monkeypatch.setattr(g, "_bounded", lambda *a, **k: pytest.fail("ESA asked"))
    _copy(monkeypatch, None)
    res, out = _collect(env)
    assert res["status"] == "empty"  # nothing failed: the copy is the source the user chose, and it said no row


def test_a_release_without_a_product_map_uses_the_copy_on_purpose_and_its_empty_answer_stands(monkeypatch, env):
    monkeypatch.setattr(g, "_release", lambda: dataclasses.replace(g.RELEASES["DR3"], products=None))
    monkeypatch.setattr(g, "_bounded", lambda *a, **k: pytest.fail("ESA asked"))
    _copy(monkeypatch, None)
    res, _ = _collect(env)
    assert res["status"] == "empty"


def test_the_error_names_the_tap_failure_it_followed(monkeypatch, env):
    _tap_fails(monkeypatch, g.ArchiveDown("Gaia TAP is down: the archive answers with a maintenance page"))
    _copy(monkeypatch, None)
    with pytest.raises(g.EmptyNotConfirmed, match="maintenance page") as ei:
        g.fetch(RA, DEC, R)
    assert isinstance(ei.value.__cause__, g.ArchiveDown)  # the TAP failure that came first is the cause
