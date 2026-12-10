"""``V2_C1B`` (diagnostic arm K of the E7b pre-registration): off turns the c1b factor of Stage 5 off and nothing else; the default output is unchanged byte for byte."""

import importlib.util
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

V2 = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(V2 / "Preprocess"))
import qso_options as Q  # noqa: E402


def _stage5():
    spec = importlib.util.spec_from_file_location("s5_c1b", V2 / "Preprocess" / "05_likelihood_vectors.py")
    s5 = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(s5)
    return s5


def _frame():
    """400 Gaia sources inside ~0.01 deg^2 near (150, 2) (c1b well below 1 there) and two far-away sources whose 10th neighbour is the cluster (a finite, tiny density)."""
    rng = np.random.default_rng(0)
    n = 400
    ra = np.r_[150 + rng.uniform(-0.05, 0.05, n), 80.9, 200.0]
    dec = np.r_[2 + rng.uniform(-0.05, 0.05, n), -69.75, 45.0]
    return pd.DataFrame({"ra": ra, "dec": dec, "gaia_dr3__phot_g_mean_mag": 19.0})


def _reference(s5, df):
    """The expression Stage 5 had before the switch existed (2.39.0 - 2.67.0)."""
    rho = Q.local_density(df)
    dens = Q.density_prior(df, rho)
    return np.where(np.isfinite(dens), dens, s5.latitude_factor(df) * s5.magellanic_factor(df))


@pytest.mark.parametrize("value,expected", [(None, True), ("", True), ("on", True), ("ON", True), (" 1 ", True), ("true", True), ("off", False), ("OFF", False), ("0", False), ("false", False), ("no", False)])
def test_c1b_enabled_reads_the_environment_and_defaults_to_on(monkeypatch, value, expected):
    if value is None:
        monkeypatch.delenv("V2_C1B", raising=False)
    else:
        monkeypatch.setenv("V2_C1B", value)
    assert Q.c1b_enabled() is expected


def test_a_typo_is_an_error_not_a_silent_default(monkeypatch):
    monkeypatch.setenv("V2_C1B", "of")
    with pytest.raises(ValueError, match="V2_C1B"):
        Q.c1b_enabled()
    assert Q.c1b_enabled({"V2_C1B": "off"}) is False  # an explicit mapping overrides the process environment


def test_default_position_prior_is_bitwise_the_old_expression(monkeypatch):
    s5, df = _stage5(), _frame()
    ref = _reference(s5, df)
    assert (ref < 0.999).any() and np.isfinite(ref).all()  # c1b applies on this frame (the NaN branch is tested with its own frame below)
    for value in (None, "on"):
        if value is None:
            monkeypatch.delenv("V2_C1B", raising=False)
        else:
            monkeypatch.setenv("V2_C1B", value)
        got = s5.position_prior(df, Q.local_density(df))
        assert got.dtype == ref.dtype and got.tobytes() == ref.tobytes()
        assert s5.position_prior(df).tobytes() == ref.tobytes()  # rho computed inside gives the same


def test_off_uses_the_latitude_and_magellanic_factors_alone(monkeypatch):
    s5, df = _stage5(), _frame()
    default = _reference(s5, df)
    monkeypatch.setenv("V2_C1B", "off")
    got = s5.position_prior(df)
    assert got.tobytes() == (s5.latitude_factor(df) * s5.magellanic_factor(df)).tobytes()
    crowd = np.arange(len(df)) < 400
    assert (got[crowd] != default[crowd]).any()  # the switch does something where c1b was applied
    # nothing where c1b cannot be measured (too few Gaia sources: the Large Magellanic Cloud position here keeps its Magellanic factor)
    few = pd.DataFrame({"ra": [80.89, 80.9], "dec": [-69.76, -69.75], "gaia_dr3__phot_g_mean_mag": [20.0, 20.5]})
    assert np.isnan(Q.density_prior(few)).all()
    off_few = s5.position_prior(few)
    monkeypatch.delenv("V2_C1B")
    assert off_few.tobytes() == s5.position_prior(few).tobytes() == (s5.latitude_factor(few) * s5.magellanic_factor(few)).tobytes()


def test_density_prior_itself_is_not_switched(monkeypatch):
    """``bgs_galaxy`` and ``sparse_priors`` read ``density_prior`` as a Gaia coverage test: ``V2_C1B=off`` must not change what they see."""
    df = _frame()
    monkeypatch.delenv("V2_C1B", raising=False)
    on = Q.density_prior(df)
    monkeypatch.setenv("V2_C1B", "off")
    off = Q.density_prior(df)
    assert on.tobytes() == off.tobytes()
