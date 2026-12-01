"""``V2_LS_BANDS=rsn_flux|rsn_limit|rsn_post`` (task "ro", 2026-12-01): the QSO magnitude prior of an object whose Legacy Surveys r was observed with S/N < 3.
Off by default: ``ls_r_mag`` exists for S/N >= 3 only, so such an object had no prior (factor 1); a switch changes that object and no other."""

from __future__ import annotations

import importlib.util
import math
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

V2 = Path(__file__).resolve().parents[2]
P = "desi_legacy_surveys_dr10__"


def _load(rel: str, name: str):
    s = importlib.util.spec_from_file_location(name, V2 / rel)
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


QO = _load("Preprocess/qso_options.py", "qso_options_rsn_t")
LB = _load("Preprocess/ls_bands.py", "ls_bands_rsn_t")

SIGMA = 0.05  # nmgy: a deep field (5 sigma at r = 24)
SHALLOW = 5.0  # nmgy: a very shallow row


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    monkeypatch.delenv("V2_LS_BANDS", raising=False)


def frame() -> pd.DataFrame:
    """0 S/N 10 (ls_r_mag), 1 S/N 2 positive flux, 2 flux <= 0 observed, 3 r not observed, 4 S/N 2 but Pan-STARRS1 r, 5 S/N 2 in a very shallow row, 6 S/N exactly 3."""
    flux = [10 * SIGMA, 2 * SIGMA, -0.5 * SIGMA, 0.0, 2 * SIGMA, 0.5, 3 * SIGMA]
    sig = [SIGMA, SIGMA, SIGMA, SIGMA, SIGMA, SHALLOW, SIGMA]
    ivar = [1 / s**2 for s in sig]
    ivar[3] = 0.0
    d = pd.DataFrame({P + "flux_r": flux, P + "flux_ivar_r": ivar, P + "mw_transmission_r": [0.95] * 7})
    d["ls_r_mag"] = [22.5 - 2.5 * math.log10(10 * SIGMA / 0.95)] + [np.nan] * 5 + [22.5 - 2.5 * math.log10(3 * SIGMA / 0.95)]  # what ls_mag gives: S/N >= 3 only
    d["pan_starrs1_dr2_meanobject__rMeanPSFMag"] = [np.nan, np.nan, np.nan, np.nan, 21.0, np.nan, np.nan]
    return d


def test_off_by_default_nothing_changes_and_two_tokens_are_refused(monkeypatch):
    d = frame()
    assert QO.rsn_mode() == ""
    r = QO.r_mag(d)
    assert np.isfinite(r[[0, 4, 6]]).all() and np.isnan(r[[1, 2, 3, 5]]).all()
    f = QO.magnitude_prior(d)
    assert (f[[1, 2, 3, 5]] == 1.0).all() and (f[[0, 4]] < 1.0).all()
    monkeypatch.setenv("V2_LS_BANDS", "rsn_flux,rsn_post")
    with pytest.raises(ValueError, match="at most one"):
        QO.rsn_mode()
    assert set(("rsn_flux", "rsn_limit", "rsn_post")) <= set(LB.OPTIONS)


@pytest.mark.parametrize("token", ["rsn_flux", "rsn_limit", "rsn_post"])
def test_a_switch_changes_only_the_objects_of_s_n_below_3_without_another_magnitude(monkeypatch, token):
    d = frame()
    base = QO.magnitude_prior(d)
    monkeypatch.setenv("V2_LS_BANDS", token)
    on = QO.magnitude_prior(d)
    same = [0, 3, 4, 6]  # S/N >= 3, no r observed, another survey's r: byte for byte what they were
    assert (on[same] == base[same]).all()
    assert (on[[1, 5]] < 1.0).all()  # S/N 2 and 0.1: now a prior
    if token == "rsn_flux":
        assert on[2] == 1.0  # a flux <= 0 has no magnitude: no prior (Hogg & Turner; the reason of the other two tokens)
    else:
        assert on[2] < 1.0


def test_flux_and_limit_magnitudes_and_their_faint_bin(monkeypatch):
    d = frame()
    monkeypatch.setenv("V2_LS_BANDS", "rsn_flux")
    r = QO.r_mag(d)
    assert math.isclose(r[1], 22.5 - 2.5 * math.log10(2 * SIGMA / 0.95), abs_tol=1e-9) and r[1] > 22  # dereddened by the transmission
    monkeypatch.setenv("V2_LS_BANDS", "rsn_limit")
    r = QO.r_mag(d)
    assert math.isclose(r[1], 22.5 - 2.5 * math.log10(3 * SIGMA / 0.95), abs_tol=1e-9) and math.isclose(r[2], r[1], abs_tol=1e-9)  # the limit depends on sigma only
    assert r[5] < r[1]  # a shallow row has a brighter limit
    assert math.isclose(QO.magnitude_prior(d)[1], QO.magnitude_prior(d)[2])
    # the bin of r > 22: the same factor as an object of r = 25 that has a measured r
    far = pd.DataFrame({"ls_r_mag": [25.0]})
    assert math.isclose(QO.magnitude_prior(d)[1], QO.magnitude_prior(far)[0])


def test_rsn_post_averages_the_prior_over_the_flux_posterior(monkeypatch):
    d = frame()
    monkeypatch.setenv("V2_LS_BANDS", "rsn_post")
    pi = QO.rsn_post_pi(d)
    assert np.isnan(pi[[0, 3, 6]]).all()  # S/N >= 3 and not observed are not this switch's objects
    assert np.isfinite(pi[4])  # S/N 2 by its Legacy Surveys r, but magnitude_prior lets the Pan-STARRS1 r of the chain win (checked below)
    assert math.isclose(pi[1], QO.PI_QSO[-1], rel_tol=1e-9) and math.isclose(pi[2], QO.PI_QSO[-1], rel_tol=1e-9)  # deep row: the whole posterior is fainter than r = 22
    assert pi[5] > QO.PI_QSO[-1]  # a very shallow row: part of the posterior is brighter than r = 22, where the QSO fraction is higher
    assert pi[5] < max(QO.PI_QSO)
    f = QO.magnitude_prior(d)
    far = pd.DataFrame({"ls_r_mag": [25.0]})
    assert math.isclose(f[1], QO.magnitude_prior(far)[0]) and f[5] > f[1] and f[5] < 1.0
    monkeypatch.delenv("V2_LS_BANDS")
    assert f[4] == QO.magnitude_prior(d)[4]  # object 4 keeps the prior of its Pan-STARRS1 r


def test_the_switch_does_not_touch_the_candidate_range_or_the_other_readers_of_r_mag(monkeypatch):
    """Only objects without any r magnitude change; an object with r of the chain keeps its value in every mode."""
    d = frame()
    r0 = QO.r_mag(d)
    for token in ("rsn_flux", "rsn_limit", "rsn_post"):
        monkeypatch.setenv("V2_LS_BANDS", token)
        r = QO.r_mag(d)
        keep = np.isfinite(r0)
        assert (r[keep] == r0[keep]).all()


def test_rsn_post_is_stable_for_a_very_negative_flux(monkeypatch):
    """A measured flux of -10 sigma or less underflowed the plain cdf form (1 - cdf(10) = 0 in double precision) and gave the prior fraction 0, i.e. no QSO at all; the true flux of such an object is just as faint as any."""
    monkeypatch.setenv("V2_LS_BANDS", "rsn_post")
    fl = np.array([-70, -12, -8, -5, -1, 0, 1, 2.9]) * SIGMA
    d = pd.DataFrame({P + "flux_r": fl, P + "flux_ivar_r": 1 / SIGMA**2, P + "mw_transmission_r": 1.0})
    pi = QO.rsn_post_pi(d)
    assert np.isfinite(pi).all() and np.allclose(pi, QO.PI_QSO[-1], rtol=1e-9)
    assert (QO.magnitude_prior(d) > 0).all()
    # a very shallow row with a very negative flux: the posterior is broad, the fraction lies between the faintest and the brightest bin
    sh = pd.DataFrame({P + "flux_r": [-30.0], P + "flux_ivar_r": [1 / 25.0], P + "mw_transmission_r": 1.0})
    assert QO.PI_QSO[-1] < QO.rsn_post_pi(sh)[0] < max(QO.PI_QSO)


def test_rsn_flux_and_limit_fill_past_the_pan_starrs1_missing_value_code(monkeypatch):
    """Codex review of 2.64.2: the default r chain keeps Pan-STARRS1's -999 (no r detection) as a finite value; it is no measurement, so it must not keep an S/N < 3
    object from the token's magnitude (``rsn_post`` already covered it at the prior).  An object without the token's magnitude keeps its chain value as before."""
    d = frame()
    d.loc[1, "pan_starrs1_dr2_meanobject__rMeanPSFMag"] = -999.0  # S/N 2, positive flux, PS1 row without r
    d.loc[3, "pan_starrs1_dr2_meanobject__rMeanPSFMag"] = -999.0  # r not observed: no token magnitude
    assert np.isnan(QO.r_mag(d)[[1, 3]]).all()  # off: no prior, as before
    for mode in ("rsn_flux", "rsn_limit"):
        monkeypatch.setenv("V2_LS_BANDS", mode)
        r = QO.r_mag(d)
        assert np.isfinite(r[1]) and r[1] == pytest.approx(QO.rsn_mag(d, mode)[1])
        assert np.isnan(r[3])
        assert r[4] == 21.0 and r[0] == pytest.approx(d.ls_r_mag[0])  # measured magnitudes untouched


def test_rule_a2_leaves_type2_out_of_the_type2_excluded_row():
    """Codex review of 2.64.2: the row ``type2_is_galaxy=False`` is the value with TYPE2 left out (pre-registration section 3), not TYPE2 counted as wrong."""
    mr = _load("benchmark/rsn_prior/measure_rsn.py", "measure_rsn_a2_t")
    e = pd.DataFrame({"set": ["cal"] * 4, "truth": ["GALAXY", "TYPE2", "TYPE2", "TYPE1"],
                      "lab_none": ["GALAXY", "GALAXY", "QSO", "QSO"], "lab_probe24": ["QSO", "GALAXY", "QSO", "QSO"]})  # fmt: skip
    t = mr.rule_a2(e).set_index(["set", "type2_is_galaxy"])
    assert t.loc[("cal", True), "graded"] == 4 and t.loc[("cal", True), "acc_prior_on"] == pytest.approx(0.75)
    assert t.loc[("cal", False), "graded"] == 2 and t.loc[("cal", False), "acc_prior_on"] == pytest.approx(1.0)
    assert t.loc[("cal", False), "acc_prior_off"] == pytest.approx(0.5) and t.loc[("cal", False), "fixes_by_prior"] == 1
