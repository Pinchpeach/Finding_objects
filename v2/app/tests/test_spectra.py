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


def test_a_gaia_dr4_row_is_not_offered_a_dr3_xp_spectrum_because_its_source_id_is_not_a_dr3_id():
    """3.0.0: Gaia source_id values are independent between releases; the sampled-XP query reads the DR3 tables, so a DR4 id could return another star's spectrum."""
    dr3 = _row(gaia_dr3__source_id=4400000000000, gaia_dr3__phot_g_mean_mag=14.2, gaia_dr3__gaia_release="DR3")
    assert [r.service for r in spectra.refs_for_row(dr3)] == ["gaia_xp"]
    assert [r.service for r in spectra.refs_for_row(_row(gaia_dr3__source_id=4400000000000, gaia_dr3__phot_g_mean_mag=14.2))] == ["gaia_xp"]  # no release column: DR3
    assert spectra.refs_for_row(_row(gaia_dr3__source_id=4400000000000, gaia_dr3__phot_g_mean_mag=14.2, gaia_dr3__gaia_release="DR4")) == []
    assert spectra.refs_for_row(_row(source_id=4400000000000, phot_g_mean_mag=14.2, gaia_release="dr4")) == []
    # the other surveys of a DR4 row are still offered
    row = _row(lamost_dr_catalog__ObsID=123456789, gaia_dr3__source_id=1, gaia_dr3__phot_g_mean_mag=12.0, gaia_dr3__gaia_release="DR4")
    assert [r.service for r in spectra.refs_for_row(row)] == ["lamost"]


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


def _xp_answer(flag=None, with_flux=True, sid="4044444444444444444"):
    """What the ARI TAP returns for the click query (CSV; the arrays in {...})."""
    import csv
    import io

    cols = ["source_id", "phot_g_mean_mag", "ra", "dec"] + (["has_xp_sampled"] if flag is not None else []) + ["flux", "flux_error"]
    flux = "{" + ",".join(["1.5e-17"] * len(spectra.XP_WAVE_NM)) + "}" if with_flux else ""
    err = "{" + ",".join(["1.0e-19"] * len(spectra.XP_WAVE_NM)) + "}" if with_flux else ""
    row = [sid, "12.5", "10.0", "-5.0"] + ([flag] if flag is not None else []) + [flux, err]
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(cols)
    w.writerow(row)
    return out.getvalue()


_XP_REF = spectra.SpectrumRef("gaia_xp", "4044444444444444444", (("source_id", 4044444444444444444),), None, "", "Gaia DR3 4044444444444444444 (G = 12.50)")


def test_gaia_xp_failure_messages_come_from_what_the_archive_says_at_the_click():
    sp = spectra.parse_gaia_xp_csv(_xp_answer("1"), _XP_REF)
    assert len(sp.wave) == len(spectra.XP_WAVE_NM) == 343
    with pytest.raises(spectra.SpectrumError, match=r"did not publish an XP spectrum .*has_xp_sampled = false"):
        spectra.parse_gaia_xp_csv(_xp_answer("0", with_flux=False), _XP_REF)  # the flag says there is none
    with pytest.raises(spectra.SpectrumError, match=r"has_xp_sampled = true\) but its spectrum table returned none"):
        spectra.parse_gaia_xp_csv(_xp_answer("1", with_flux=False), _XP_REF)  # the archive contradicts itself
    with pytest.raises(spectra.SpectrumError, match="was not found in this archive"):
        spectra.parse_gaia_xp_csv("source_id,phot_g_mean_mag,ra,dec,has_xp_sampled,flux,flux_error\n", _XP_REF)  # no such source
    with pytest.raises(spectra.SpectrumError, match="the reason is not known") as e:
        spectra.parse_gaia_xp_csv(_xp_answer(None, with_flux=False), _XP_REF)  # an answer without the flag: nothing is claimed about the cause
    assert "has_xp_sampled = false" not in str(e.value)


def test_gaia_xp_is_marked_experimental_and_can_be_hidden(monkeypatch):
    assert "experimental" in spectra.SERVICE_LABEL["gaia_xp"]
    row = _row(gaia_dr3__source_id=4400000000000, gaia_dr3__phot_g_mean_mag=14.2)
    assert [r.service for r in spectra.refs_for_row(row)] == ["gaia_xp"]
    monkeypatch.setattr(spectra, "HIDDEN_SERVICES", frozenset({"gaia_xp"}))  # the ADDENDUM 2 fallback: one line
    assert spectra.refs_for_row(row) == []


def test_a_cache_that_cannot_be_written_does_not_throw_away_the_fetched_spectrum(tmp_path, monkeypatch):
    """A full disk or an unwritable cache folder: the spectrum that was fetched is still returned (merge review of 2.65.0)."""
    import spectra

    sp = spectra.Spectrum("sdss", "k1", np.linspace(4000, 5000, 10), np.ones(10), np.ones(10), np.ones(10, bool), 0.1, "SDSS pipeline", "a note")
    monkeypatch.setenv("V2_CACHE_DIR", str(tmp_path))
    monkeypatch.setitem(spectra.__dict__, "_fetch_sdss", lambda ref, session, pacer: sp)

    def full(_sp):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(spectra, "save_cache", full)
    ref = spectra.SpectrumRef("sdss", "k1", (("fiberid", 1), ("mjd", 2), ("plate", 3), ("specobjid", None)))
    got = spectra.fetch(ref, session=object(), pacer=spectra.Pacer(min_interval=0.0), use_cache=False)
    assert got is sp and "not cached (OSError)" in got.note


def test_the_line_position_tool_records_a_run_with_no_measured_candidate(tmp_path, monkeypatch):
    """M4 tool (``benchmark/display_colour/measure_services.py line-positions``): with no candidate measured (here none tried) it writes a zero-measurement summary and its
    run record instead of stopping on the missing column (merge review of 2.65.0).  No request is made."""
    import importlib.util
    from types import SimpleNamespace

    import spectra

    p = Path(__file__).resolve().parents[2] / "benchmark" / "display_colour" / "measure_services.py"
    spec = importlib.util.spec_from_file_location("measure_services_t", p)
    ms = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ms)
    out = tmp_path / "m4"
    assert ms.run_lines(SimpleNamespace(out=out, dev=False, max_candidates=0, target=100), spectra) == 0
    s = pd.read_csv(out / "line_positions_summary.csv")
    assert int(s.candidates[0]) == 0 and int(s.measured[0]) == 0 and int(s.within_2_px[0]) == 0 and (out / "run_info.json").is_file()


def test_the_speed_tool_keeps_the_prefixed_legacy_surveys_transmissions_of_a_real_frame(tmp_path):
    """M2 tool: a results table names the LS dust transmissions ``desi_legacy_surveys_dr10__mw_transmission_*``; dropping them timed the uncorrected path as
    "eye+extinction" (merge review of 2.65.0)."""
    import importlib.util

    p = Path(__file__).resolve().parents[2] / "benchmark" / "display_colour" / "speed_colour.py"
    spec = importlib.util.spec_from_file_location("speed_colour_t", p)
    sc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sc)
    cols = {"std_mag__ls_g": [18.0], "std_magerr__ls_g": [0.02], "desi_legacy_surveys_dr10__mw_transmission_g": [0.8], "desi_legacy_surveys_dr10__ra": [1.0]}
    pd.DataFrame(cols).to_csv(tmp_path / "classified_objects.csv", index=False)
    df = sc.real_frame(str(tmp_path / "*.csv"))
    assert "desi_legacy_surveys_dr10__mw_transmission_g" in df.columns and "desi_legacy_surveys_dr10__ra" not in df.columns


def test_the_colour_tool_records_a_run_with_no_colour_comparison(tmp_path):
    """M1 tool (``benchmark/display_colour/measure_real_spectra.py``): a run where no comparison succeeds writes its summary and run record (here an empty sample, so
    no request is made) instead of stopping on the missing Delta E columns (merge review of 2.65.0)."""
    import subprocess
    import sys

    p = Path(__file__).resolve().parents[2] / "benchmark" / "display_colour" / "measure_real_spectra.py"
    out = tmp_path / "m1"
    q = subprocess.run([sys.executable, str(p), "--out", str(out), "--cache", str(tmp_path / "c"), "--n-star", "0", "--n-gal", "0", "--n-qso", "0"], capture_output=True, text=True, timeout=300)
    assert q.returncode == 0, q.stderr[-2000:]
    s = pd.read_csv(out / "summary.csv")
    assert (s.n == 0).all() and (out / "run_info.json").is_file() and (out / "by_spectral_type.csv").is_file()
