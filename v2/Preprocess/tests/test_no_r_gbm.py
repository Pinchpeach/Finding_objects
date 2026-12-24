"""Tools of the r-free Legacy Surveys model (PLAN_GBM_NO_R_2026-12-24.md): features without r, the switch ``V2_LS_BANDS=gbm_no_r``, the counts of the scorer."""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

V2 = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(V2 / "benchmark" / "lowlat_qso"))
import no_r_runs as R  # noqa: E402
import no_r_score as S  # noqa: E402
import train_no_r as N  # noqa: E402

P = N.ls_gbm.P


def frame(**over):
    base = {f"flux_{b}": f for b, f in dict(g=2.0, r=5.0, z=10.0, w1=20.0, w2=15.0).items()} | {f"flux_ivar_{b}": 25.0 for b in ("g", "r", "z", "w1", "w2")}
    base |= {f"mw_transmission_{b}": t for b, t in dict(g=0.8, r=0.85, z=0.9, w1=1.0, w2=1.0).items()} | {"type": "PSF", "shape_r": 0.0, "sersic": 0.0, "shape_r_ivar": 0.0} | {f"dchisq_{i}": 100.0 * i for i in range(1, 6)}
    return pd.DataFrame([{P + k: v for k, v in (base | over).items()}])


def test_features_never_read_r():
    a = N.no_r_features(frame())
    b = N.no_r_features(frame(flux_r=-3.0, flux_ivar_r=0.0, mw_transmission_r=np.nan))
    np.testing.assert_array_equal(a, b)


def test_features_by_hand():
    v = dict(zip(N.NO_R, N.no_r_features(frame())[0]))
    g, z, w1 = (22.5 - 2.5 * np.log10(f) for f in (2.0 / 0.8, 10.0 / 0.9, 20.0))
    assert v["z_mag"] == pytest.approx(z) and v["g_z"] == pytest.approx(g - z) and v["g_w1"] == pytest.approx(g - w1) and v["z_w1"] == pytest.approx(z - w1)
    assert v["zw1_gz"] == pytest.approx((z - w1) - (0.4 * (g - z) - 0.6))
    assert len(N.NO_R) == N.no_r_features(frame()).shape[1]


def test_undetected_g_is_missing_not_a_number():
    v = dict(zip(N.NO_R, N.no_r_features(frame(flux_g=-1.0))[0]))
    assert np.isnan(v["g_z"]) and np.isnan(v["g_w1"]) and np.isnan(v["zw1_gz"]) and np.isfinite(v["z_mag"])


def rows():
    """r observed; r not observed; the same with g not observed; z not detected; r observed but not detected; no Legacy Surveys row."""
    no_r = dict(flux_r=0.0, flux_ivar_r=0.0)
    empty = {c[len(P):]: np.nan for c in frame().columns}
    return pd.concat([frame(), frame(**no_r), frame(**no_r, flux_g=0.0, flux_ivar_g=0.0), frame(**no_r, flux_z=-1.0), frame(flux_r=-1.0), frame(**empty)], ignore_index=True)


def test_switch_gives_evidence_only_where_r_was_not_observed(monkeypatch):
    d = rows()
    monkeypatch.delenv("V2_LS_BANDS", raising=False)
    off = N.ls_gbm.predict_proba(d)
    monkeypatch.setenv("V2_LS_BANDS", "prior_zr,rchain_clean")
    np.testing.assert_array_equal(off, N.ls_gbm.predict_proba(d))  # the other tokens do not touch this evidence
    monkeypatch.setenv("V2_LS_BANDS", "gbm_no_r")
    on = N.ls_gbm.predict_proba(d)
    assert np.isfinite(off).all(axis=1).tolist() == [True, False, False, False, False, False]
    assert np.isfinite(on).all(axis=1).tolist() == [True, True, False, False, False, False]
    np.testing.assert_array_equal(on[0], off[0])
    assert on[1].sum() == pytest.approx(1.0)


def test_switch_uses_the_model_and_features_of_the_training_tool(monkeypatch):
    monkeypatch.setenv("V2_LS_BANDS", "gbm_no_r")
    m = N.ls_gbm.load_model(str(N.ls_gbm.NO_R_MODEL_PATH))
    assert tuple(str(x) for x in m["features"]) == N.NO_R
    d = pd.concat([frame(flux_r=0.0, flux_ivar_r=0.0), frame(flux_r=0.0, flux_ivar_r=0.0, flux_g=-1.0, type="REX", shape_r=0.6, shape_r_ivar=50.0)], ignore_index=True)
    z = N.ls_gbm.raw_scores(N.no_r_features(d), m)  # features written independently in train_no_r.py
    want = np.exp(z) / np.exp(z).sum(axis=1, keepdims=True)
    np.testing.assert_allclose(N.ls_gbm.predict_proba(d), want, rtol=1e-12)
    assert N.ls_gbm.NO_R_MODEL_PATH.read_bytes() == (V2 / "benchmark/lowlat_qso/results_2026-12-24_no_r_gbm/training/ls_gbm_no_r_model.npz").read_bytes()


def test_switch_without_its_model_file_stops(monkeypatch, tmp_path):
    monkeypatch.setenv("V2_LS_BANDS", "gbm_no_r")
    monkeypatch.setattr(N.ls_gbm, "NO_R_MODEL_PATH", tmp_path / "missing.npz")
    N.ls_gbm.predict_proba(frame())  # nothing to do: r observed
    with pytest.raises(FileNotFoundError, match="gbm_no_r"):
        N.ls_gbm.predict_proba(rows())


def test_runners_use_the_same_known_tokens():
    known = set(N.ls_gbm.LS_BANDS.OPTIONS)
    for V in (R.VARIANTS, R.M.VARIANTS):
        assert all(set(e) <= {"V2_LS_BANDS"} and set(e.get("V2_LS_BANDS", "gbm_no_r").split(",")) <= known for e in V.values())
    assert {k: R.VARIANTS[k] for k in ("pzr_rc", "nor", "nor_pzr")} == {k: R.M.VARIANTS[k] for k in ("pzr_rc", "nor", "nor_pzr")}


def test_counts():
    T = pd.DataFrame(dict(truth=["QSO", "QSO", "QSO", "STAR", "GALAXY", "GALAXY"], none=["QSO", "QSO", "STAR", "STAR", "QSO", "GALAXY"], new=["QSO", "GALAXY", "QSO", "QSO", "GALAXY", "UNKNOWN"]))
    a, b = S.counts(T, ["none", "new"], "none")
    assert (a["qso_found"], a["lost"], a["gained"], a["galaxy_called_qso"], a["right"]) == (2, 0, 0, 1, 4)
    assert (b["qso_found"], b["reference_found"], b["lost"], b["gained"], b["star_called_qso"], b["galaxy_called_qso"], b["right"]) == (2, 2, 1, 1, 1, 0, 3)
    assert b["lost_goes_to"] == '{"GALAXY": 1}'


def test_import_leaves_the_shared_reader_alone():
    assert S.D.read_classified is not S.read_classified and S.D.read_classified.__module__ == S.D.__name__
