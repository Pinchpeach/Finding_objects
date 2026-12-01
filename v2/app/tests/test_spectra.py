"""Display-only spectra module (2.65.0): which spectra a row points to, the cache and the request pacing.  Offline: nothing here asks a service."""

import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # as test_app.py: the runner has no display
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import spectra  # noqa: E402


def _row(**kw):
    return pd.Series(kw, dtype=object)


def test_refs_for_row_lists_every_survey_the_row_has_an_identifier_of_in_the_order_they_are_tried():
    row = _row(
        sdss_dr18_spectroscopy__specobjid=3.1e18, sdss_dr18_spectroscopy__plate=2000, sdss_dr18_spectroscopy__mjd=53500, sdss_dr18_spectroscopy__fiberid=12,
        sdss_dr18_spectroscopy__z=0.1234, desi_dr1_spectroscopy__TargetID=39627000000001, desi_dr1_spectroscopy__Survey="main", desi_dr1_spectroscopy__Prog="dark",
        desi_dr1_spectroscopy__Healpix=26500, desi_dr1_spectroscopy__z=0.1236, lamost_dr_catalog__ObsID=123456789, gaia_dr3__source_id=4400000000000, gaia_dr3__phot_g_mean_mag=14.2,
    )
    refs = spectra.refs_for_row(row)
    assert [r.service for r in refs] == ["sdss", "desi", "lamost", "gaia_xp"]
    sdss = refs[0]
    assert sdss.p()["plate"] == 2000 and sdss.p()["mjd"] == 53500 and sdss.p()["fiberid"] == 12 and sdss.z == pytest.approx(0.1234)
    assert refs[1].p()["targetid"] == 39627000000001 and refs[1].p()["healpix"] == 26500 and refs[1].p()["survey"] == "main"
    assert refs[2].p()["obsid"] == 123456789
    assert refs[3].p()["source_id"] == 4400000000000


def test_a_row_without_identifiers_or_a_faint_gaia_source_has_no_spectra():
    assert spectra.refs_for_row(_row(designation="x", ra=1.0)) == []
    # Gaia XP sampled spectra exist for G < 15 only
    assert spectra.refs_for_row(_row(gaia_dr3__source_id=1, gaia_dr3__phot_g_mean_mag=15.2)) == []
    assert [r.service for r in spectra.refs_for_row(_row(gaia_dr3__source_id=1, gaia_dr3__phot_g_mean_mag=14.9))] == ["gaia_xp"]
    # missing values (NaN, empty text, pandas NA) are not identifiers
    nan = _row(desi_dr1_spectroscopy__TargetID=float("nan"), lamost_dr_catalog__ObsID=pd.NA, sdss_dr18_spectroscopy__plate="")
    assert spectra.refs_for_row(nan) == []


def _spec(n=50):
    w = np.linspace(4000, 9000, n)
    return spectra.Spectrum("sdss", "k-1", w, np.sin(w / 500.0) + 2, np.full(n, 4.0), np.arange(n) % 7 != 0, 0.5, "SDSS pipeline", "note", {})


def test_cache_round_trip_and_the_switch(tmp_path, monkeypatch):
    monkeypatch.setenv("V2_CACHE_DIR", str(tmp_path))
    monkeypatch.delenv("V2_CACHE", raising=False)
    sp = _spec()
    assert spectra.load_cache("sdss", "k-1") is None  # a miss
    spectra.save_cache(sp)
    assert spectra.cache_path("sdss", "k-1").parent == tmp_path / "spectra" / "sdss"
    back = spectra.load_cache("sdss", "k-1")
    assert np.array_equal(back.wave, sp.wave) and np.array_equal(back.good, sp.good) and back.z == pytest.approx(0.5) and back.z_source == "SDSS pipeline"
    # V2_CACHE=0: nothing is written and nothing is read
    monkeypatch.setenv("V2_CACHE", "0")
    spectra.save_cache(_spec())
    assert spectra.load_cache("sdss", "k-1") is None
    monkeypatch.delenv("V2_CACHE")
    # a damaged file is a miss
    spectra.cache_path("sdss", "k-1").write_bytes(b"not an npz")
    assert spectra.load_cache("sdss", "k-1") is None


def test_a_spectrum_without_a_redshift_round_trips_as_none(tmp_path, monkeypatch):
    monkeypatch.setenv("V2_CACHE_DIR", str(tmp_path))
    sp = _spec()
    sp.z = None
    spectra.save_cache(sp)
    assert spectra.load_cache("sdss", "k-1").z is None


def test_cache_keys_cannot_leave_the_cache_folder(tmp_path, monkeypatch):
    monkeypatch.setenv("V2_CACHE_DIR", str(tmp_path))
    p = spectra.cache_path("desi", "../../etc/passwd")
    assert p.parent == tmp_path / "spectra" / "desi"  # no separator survives in the file name: the file stays in its folder
    assert "/" not in p.name and "\\" not in p.name


def test_pacer_waits_the_interval_between_two_requests_to_one_service_only():
    t = [0.0]
    slept = []

    def sleep(s):
        slept.append(s)
        t[0] += s

    pc = spectra.Pacer(min_interval=3.0, clock=lambda: t[0], sleep=sleep)
    assert pc.wait("sdss") == 0.0  # the first request is not delayed
    pc.done("sdss")
    t[0] += 1.0
    assert pc.wait("sdss") == pytest.approx(2.0)  # asked again after 1 s: waits the other 2 s
    pc.done("sdss")
    assert pc.wait("desi") == 0.0  # another service is independent
    t[0] += 10.0
    assert pc.wait("sdss") == 0.0
    assert slept == [pytest.approx(2.0)]
