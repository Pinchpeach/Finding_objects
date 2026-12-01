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


def test_pi_qso_tables_split_the_bin_above_22_and_the_default_is_unchanged(monkeypatch):
    """Task "bo": ``V2_PI_QSO`` names a table of the QSO fraction per r bin; empty = the single bin r > 22 (0.0011)."""
    d = pd.DataFrame({"ls_r_mag": [21.5, 22.5, 23.5, 24.5, 25.5]})
    base = QO.magnitude_prior(d)
    assert base[1] == base[2] == base[3] == base[4]  # one bin above 22
    monkeypatch.setitem(QO.PI_QSO_TABLES, "t", ((-np.inf, 18.0, 20.0, 21.0, 22.0, 23.0, 24.0, 25.0, np.inf), (0.0007, 0.0037, 0.0056, 0.0077, 0.008, 0.004, 0.0011, 0.0003)))
    monkeypatch.setenv("V2_PI_QSO", "t")
    f = QO.magnitude_prior(d)
    assert f[0] == base[0]  # r <= 22 untouched
    assert f[1] > f[2] > f[3] > f[4] and f[1] > base[1] and f[4] < base[4]
    odds_ratio = lambda p: min((p / (1 - p)) / 0.5, 1.0)  # the factor on the QSO odds: odds of the bin over the odds of the training prior 1/3 (half=False)
    assert f[2] == pytest.approx(odds_ratio(0.004), rel=1e-9)
    assert QO.magnitude_prior(d, half=True)[2] == pytest.approx(odds_ratio(0.004) ** 0.5, rel=1e-9)  # the pipeline uses the square root (half=True)
    monkeypatch.setenv("V2_PI_QSO", "nope")
    with pytest.raises(ValueError, match="nope"):
        QO.magnitude_prior(d)
    # rsn_post follows the table in force: a deep S/N 2 object sits in the faintest bin
    monkeypatch.setenv("V2_PI_QSO", "t")
    monkeypatch.setenv("V2_LS_BANDS", "rsn_post")
    z = pd.DataFrame({P + "flux_r": [2 * SIGMA], P + "flux_ivar_r": [1 / SIGMA**2], P + "mw_transmission_r": 1.0})  # r ~ 24.5 + : 0.1 nmgy = 25.0 mag
    pi = QO.rsn_post_pi(z)[0]
    assert 0.0003 <= pi <= 0.0011  # mass in the two faint bins, none above 24


def test_the_cos_table_is_the_calibration_half_census():
    c = pd.read_csv(V2 / "benchmark" / "qso_prior_bins" / "results" / "census" / "census_pooled.csv")
    cal = c[(c.half == "cal") & (c.r_lo >= 22) & (c.r_lo <= 25)].sort_values("r_lo")
    edges, pis = QO.PI_QSO_TABLES["cos"]
    assert edges[:5] == QO.MAG_EDGES[:5] and pis[:4] == QO.PI_QSO[:4]  # up to r = 22 the default
    assert list(pis[4:]) == pytest.approx(list(cal.n_type1 / cal.n_objects), rel=1e-12)


def test_the_lit_table_is_pd16_table_7_over_the_census():
    edges, pis = QO.PI_QSO_TABLES["lit"]
    assert edges[:5] == QO.MAG_EDGES[:5] and pis[:4] == QO.PI_QSO[:4] and pis[6] == QO.PI_QSO[4]  # up to r = 22 and above 24 the default
    ple = (649595 + 841048, 1083262 + 1390804)  # Table 7 (PLE), the two 0.5 mag rows of 22-23 and of 23-24, per 10,000 deg^2
    lede = (600426 + 754956, 948101 + 1190284)
    assert pis[4] == pytest.approx((ple[0] + lede[0]) / 2e4 / 17395) and pis[5] == pytest.approx((ple[1] + lede[1]) / 2e4 / 41054)
    c = pd.read_csv(V2 / "benchmark" / "qso_prior_bins" / "results" / "census" / "census_pooled.csv")
    all26 = c[(c.half == "all") & c.r_lo.isin([22.0, 23.0])].sort_values("r_lo")
    assert list(all26.dens_objects_deg2) == [17395, 41054]


@pytest.mark.parametrize("table", ["cos", "lit"])
def test_every_table_leaves_r_le_22_exactly_as_the_default(monkeypatch, table):
    """Task "bo", rule A1 / set B: a table of ``V2_PI_QSO`` changes only the rows above r = 22 (the bin edges 18, 20, 21, 22 and a missing r included)."""
    r = [-1.0, 15.0, 18.0, 18.01, 20.0, 20.5, 21.0, 21.99, 22.0, np.nan]
    d = pd.DataFrame({"ls_r_mag": r})
    base = QO.magnitude_prior(d)
    monkeypatch.setenv("V2_PI_QSO", table)
    same = QO.magnitude_prior(d)
    assert np.array_equal(base, same, equal_nan=True)
    above = pd.DataFrame({"ls_r_mag": [22.01, 22.5, 23.5, 24.5, 26.5]})
    assert not np.array_equal(QO.magnitude_prior(above), np.full(5, QO.magnitude_prior(above)[0]))  # the faint rows are not all one value any more
