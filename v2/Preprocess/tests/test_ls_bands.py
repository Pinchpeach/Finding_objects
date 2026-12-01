"""``V2_LS_BANDS`` (2.62.22, task "커"): objects whose Legacy Surveys row has no optical bands.  Off by default; each token changes only what it says."""

from __future__ import annotations

import importlib.util
import json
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


LB = _load("Preprocess/ls_bands.py", "ls_bands_t")
KNN = _load("Preprocess/color_knn.py", "color_knn_t")
QO = _load("Preprocess/qso_options.py", "qso_options_t")
LL = _load("Preprocess/lowlat_qso.py", "lowlat_qso_t")
FCP = _load("Preprocess/faint_class_prior.py", "faint_class_prior_t")
DQ = _load("detection_quality.py", "detection_quality_t")


def ls_rows() -> pd.DataFrame:
    """row 0: g, r, i, z all there; row 1: z only (g, r, i flux = ivar = nobs = 0, as DR10 stores a band without imaging); row 2: r observed but not detected (z-only by the 2.55.0 definition)."""
    z = 22.5 - 2.5 * np.log10([2.0, 0.5, 0.4])  # nmgy -> mag, only the order matters
    return pd.DataFrame(
        {
            P + "flux_g": [3.0, 0.0, 0.1],
            P + "flux_r": [4.0, 0.0, -0.2],
            P + "flux_i": [4.5, 0.0, 0.1],
            P + "flux_z": [5.0, 0.5, 0.4],
            P + "flux_ivar_g": [100.0, 0.0, 50.0],
            P + "flux_ivar_r": [100.0, 0.0, 50.0],  # row 2: observed (ivar > 0), flux <= 0
            P + "flux_ivar_i": [100.0, 0.0, 50.0],
            P + "flux_ivar_z": [100.0, 100.0, 100.0],
            P + "mw_transmission_z": [0.9, 0.9, 0.9],
            "catalogs": ["DESI Legacy Surveys DR10|AllWISE", "DESI Legacy Surveys DR10|AllWISE", "DESI Legacy Surveys DR10"],
            "_z": z,
        }
    )


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    monkeypatch.delenv("V2_LS_BANDS", raising=False)


def test_off_by_default_and_a_typo_is_refused(monkeypatch):
    assert LB.options() == frozenset()
    monkeypatch.setenv("V2_LS_BANDS", "knn_optical,knn_imaged,prior_z,zonly_independent")
    assert LB.options() == frozenset({"knn_optical", "knn_imaged", "prior_z", "zonly_independent"})
    monkeypatch.setenv("V2_LS_BANDS", ",".join(LB.OPTIONS))
    assert LB.options() == frozenset(LB.OPTIONS)
    monkeypatch.setenv("V2_LS_BANDS", "knn_optic")
    with pytest.raises(ValueError, match="unknown"):
        LB.options()


def test_a_band_without_imaging_is_not_observed_and_z_only_means_g_r_i_all_missing():
    d = ls_rows()
    assert LB.observed(d, "g").tolist() == [True, False, True]
    assert LB.z_only(d).tolist() == [False, True, False]  # row 2 has g, r, i imaging (r undetected): not z only here


def test_knn_imaged_holds_back_only_the_row_with_no_optical_imaging(monkeypatch):
    d = pd.concat([ls_rows(), _colours(ls_rows())], axis=1)
    ref = _toy_reference()
    default = KNN.class_fractions(d, ref)
    monkeypatch.setenv("V2_LS_BANDS", "knn_imaged")
    on = KNN.class_fractions(d, ref)
    assert np.allclose(on[0], default[0]) and np.allclose(on[2], default[2])  # imaged rows (also the one with r undetected and no optical colour) are untouched
    assert np.isnan(on[1]).all()  # the z-only row: no imaging in g, r, i


def test_knn_robserved_holds_back_every_row_without_r_imaging_and_nothing_else(monkeypatch):
    d = pd.concat([ls_rows(), _colours(ls_rows())], axis=1)
    d.loc[2, P + "flux_ivar_r"] = 50.0  # row 2: r observed (but undetected) -> kept
    d = pd.concat([d, d.iloc[[0]].assign(**{P + "flux_ivar_r": 0.0, P + "flux_r": 0.0})], ignore_index=True)  # row 3: g, i, z imaged but no r
    ref = _toy_reference()
    default = KNN.class_fractions(d, ref)
    monkeypatch.setenv("V2_LS_BANDS", "knn_robserved")
    on = KNN.class_fractions(d, ref)
    assert np.allclose(on[0], default[0]) and np.allclose(on[2], default[2])
    assert np.isnan(on[1]).all() and np.isnan(on[3]).all()  # the z-only row and the g, i, z row


def _toy_reference(n=300, seed=1) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    ref = pd.DataFrame(
        {
            "ls_g_r_color": rng.normal(0.5, 0.4, n),
            "ls_r_z_color": rng.normal(0.8, 0.5, n),
            "ls_z_w1_color": rng.normal(1.0, 0.8, n),
            "ls_w1_w2_color": rng.normal(0.2, 0.3, n),
            "ls_r_mag_scaled": rng.normal(5.0, 0.5, n),
            "truth_class": rng.choice(["STAR", "GALAXY", "QSO"], n),
        }
    )
    return ref


def _colours(df):
    out = pd.DataFrame(index=df.index)
    out["ls_g_r_color"] = [0.4, np.nan, np.nan]
    out["ls_r_z_color"] = [0.7, np.nan, np.nan]
    out["ls_z_w1_color"] = [1.0, 1.1, 0.9]
    out["ls_w1_w2_color"] = [0.1, 0.9, 0.2]
    return out


def test_knn_optical_removes_the_two_infrared_colour_verdict_only(monkeypatch):
    d = pd.concat([ls_rows(), _colours(ls_rows())], axis=1)
    ref = _toy_reference()
    default = KNN.class_fractions(d, ref)
    assert np.isfinite(default).all()  # default: all three rows get evidence (the z-only ones from z-W1 and W1-W2 alone)
    monkeypatch.setenv("V2_LS_BANDS", "knn_optical")
    on = KNN.class_fractions(d, ref)
    assert np.isfinite(on[0]).all() and np.allclose(on[0], default[0])  # a row with optical colours is untouched
    assert np.isnan(on[1]).all() and np.isnan(on[2]).all()  # no optical colour: no evidence
    # the Pan-STARRS1 set has no infrared colours to hold back: unchanged
    ps1 = pd.DataFrame({c: [0.3, 0.4, 0.5] for c in KNN.PS1_COLORS})
    ref_p = pd.DataFrame({**{c: np.random.default_rng(2).normal(0.3, 0.3, 200) for c in KNN.PS1_COLORS}, "truth_class": ["STAR", "GALAXY"] * 100})
    a = KNN.class_fractions(ps1, ref_p, colors=KNN.PS1_COLORS)
    monkeypatch.delenv("V2_LS_BANDS")
    assert np.allclose(a, KNN.class_fractions(ps1, ref_p, colors=KNN.PS1_COLORS), equal_nan=True)


def test_prior_z_fills_only_an_r_that_no_survey_has(monkeypatch):
    d = ls_rows()
    d["ls_r_mag"] = [22.5 - 2.5 * math.log10(4.0 / 0.9), np.nan, np.nan]  # row 0 has r; rows 1 and 2 none
    r0 = QO.r_mag(d)
    assert np.isfinite(r0[0]) and np.isnan(r0[1]) and np.isnan(r0[2])  # default: the prior has nothing to read
    monkeypatch.setenv("V2_LS_BANDS", "prior_z")
    r1 = QO.r_mag(d)
    assert r1[0] == r0[0]  # a measured r is never replaced
    assert math.isclose(r1[1], 22.5 - 2.5 * math.log10(0.5 / 0.9), abs_tol=1e-9)  # dereddened AB z stands in
    # a Gaia / Pan-STARRS1 r already gives a value: the z stand-in is the last resort
    d["gaia_dr3__phot_g_mean_mag"] = [np.nan, 20.0, np.nan]
    assert QO.r_mag(d)[1] == 20.0
    # r observed but not detected (row 2: ivar_r > 0): the stand-in is for an r that was not OBSERVED only
    assert np.isnan(QO.r_mag(d)[2])
    monkeypatch.setenv("V2_LS_BANDS", "prior_z_sg")  # the post hoc split: the star/galaxy-prior part alone leaves the QSO prior's r alone
    assert np.isnan(QO.r_mag(d)[1]) or QO.r_mag(d)[1] == 20.0
    monkeypatch.setenv("V2_LS_BANDS", "prior_z_qso")
    assert QO.r_mag(d)[1] == 20.0
    monkeypatch.delenv("V2_LS_BANDS")
    # the magnitude prior is 1.0 (no suppression) without any r, and an r-bin value with the stand-in
    assert QO.magnitude_prior(d)[2] == 1.0
    monkeypatch.setenv("V2_LS_BANDS", "prior_z")
    assert QO.magnitude_prior(d)[1] <= 1.0


def test_zonly_independent_does_not_count_a_z_only_row_as_a_survey(monkeypatch):
    d = ls_rows()
    cats = d["catalogs"]
    assert LL.n_surveys(cats, d).tolist() == [2, 2, 1]  # default: LS and AllWISE count whatever the bands
    assert LL.n_surveys(cats).tolist() == [2, 2, 1]  # the old signature is unchanged
    monkeypatch.setenv("V2_LS_BANDS", "zonly_independent")
    assert LL.n_surveys(cats, d).tolist() == [2, 1, 1]  # row 1: z-only LS + AllWISE = AllWISE alone
    assert LL.n_surveys(cats).tolist() == [2, 2, 1]  # without the table there is nothing to look at


def test_zonly_gate_covers_a_row_whose_r_was_not_observed_only_with_the_switch(monkeypatch):
    d = ls_rows().drop(columns="_z")
    d["flux_ivar_r_dummy"] = 0
    d[P + "flux_z"] = [5.0, 0.5, 0.4]  # z mag: 22.5 - 2.5 log10(0.5) = 23.25 (>= 20) for rows 1, 2
    # row 2: r observed and undetected, only Legacy Surveys: the 2.55.0 gate already holds it
    base = DQ.flag_ls_z_only(d)
    assert base.tolist() == [False, False, True]
    monkeypatch.setenv("V2_LS_BANDS", "zonly_independent")
    on = DQ.flag_ls_z_only(d)
    assert on.tolist() == [False, True, True]  # row 1: not observed in g, r, i, only LS + AllWISE: now held; row 0 (all bands) never
    # a Gaia counterpart is an independent detection
    d2 = d.copy()
    d2["catalogs"] = ["DESI Legacy Surveys DR10|AllWISE", "DESI Legacy Surveys DR10|AllWISE|Gaia DR3", "DESI Legacy Surveys DR10"]
    assert DQ.flag_ls_z_only(d2).tolist() == [False, False, True]


def test_default_behaviour_of_every_changed_function_is_the_old_one():
    d = ls_rows()
    d["primary_class"], d["classification_status"] = "QSO", "CLASSIFIED"
    out = DQ.apply(d)
    assert out["primary_class"].tolist() == ["QSO", "QSO", "UNKNOWN"]  # only the 2.55.0 row (r observed, undetected) is held without the switch


def test_the_reason_of_a_held_z_only_row_is_the_2_55_0_text_unless_the_switch_is_on(monkeypatch):
    """Review of 2.62.22: the new reason text had reached the default output (56 COSMOS objects of the practical-use field); the default keeps
    the 2.55.0 text byte for byte, and only V2_LS_BANDS=zonly_independent, whose rule the new text describes, writes it."""
    d = ls_rows()
    d["primary_class"], d["classification_status"] = "QSO", "CLASSIFIED"
    monkeypatch.delenv("V2_LS_BANDS", raising=False)
    out = DQ.apply(d)
    assert out.loc[out.primary_class == "UNKNOWN", "unknown_reason"].tolist() == [
        "Legacy Surveys z only (r measured but not detected), no other survey: in COSMOS most such "
        "sources have no COSMOS2020 counterpart, likely noise or a piece of another object"
    ]
    monkeypatch.setenv("V2_LS_BANDS", "zonly_independent")
    on = DQ.apply(d)
    assert set(on.loc[on.primary_class == "UNKNOWN", "unknown_reason"]) == {DQ.Z_ONLY_REASON_INDEPENDENT}


def test_prior_z_in_the_faint_star_galaxy_prior_leaves_an_object_another_survey_measures(monkeypatch):
    """Codex review of 2.62.22: ``faint_class_prior.r_magnitude`` gave the z stand-in also to an object that Gaia, PS1 or SDSS measures; the switch
    is for an r that no survey has, so such an object keeps no r (a neutral faint prior), as without the switch."""
    d = ls_rows()
    d[FCP.R_COLUMN] = [22.5 - 2.5 * math.log10(4.0), np.nan, np.nan]
    monkeypatch.setenv("V2_LS_BANDS", "prior_z_sg")
    r = FCP.r_magnitude(d)
    assert math.isclose(r[1], 22.5 - 2.5 * math.log10(0.5), abs_tol=1e-9)  # row 1: r not observed, no other survey -> z stands in
    d[FCP.OTHER_BRIGHT[0]] = [np.nan, 20.0, np.nan]  # row 1 now has a Gaia G
    assert np.isnan(FCP.r_magnitude(d)[1])
    monkeypatch.delenv("V2_LS_BANDS")
    assert np.isnan(FCP.r_magnitude(d)[1])  # the same as without the switch


def test_the_variant_tables_count_the_independent_objects_only(tmp_path):
    """Codex review of 2.62.22: a component grouped under a parent keeps its row and its class in classified_objects.csv; the variant tables count
    the top-level objects, as dissect_ls_cones.top_level, score_lowlat_qso and faint_cost.py do."""
    import argparse
    import sys as _sys

    _sys.path.insert(0, str(V2 / "benchmark" / "lowlat_qso"))
    _sys.path.insert(0, str(V2 / "benchmark"))
    VAR = _load("benchmark/lowlat_qso/ls_bands_variants.py", "ls_bands_variants_t")
    pd.DataFrame({"name": ["c1"], "ra": [10.0], "dec": [-40.0]}).to_csv(tmp_path / "fields.csv", index=False)
    rows = {"none": ["QSO", "STAR", "QSO"], "knn_imaged": ["STAR", "STAR", "STAR"]}  # the third row is a component of the first
    for v, cls in rows.items():
        (tmp_path / "scr" / v / "c1").mkdir(parents=True)
        pd.DataFrame({"object_id": ["a", "b", "c"], "ra": [10.0, 10.001, 10.0001], "dec": [-40.0, -40.0, -40.0], "primary_class": cls,
                      "parent_object_id": [None, None, "a"]}).to_csv(tmp_path / "scr" / v / "c1" / "classified_objects.csv", index=False)  # fmt: skip
    a = argparse.Namespace(regions=tmp_path / "fields.csv", names=["c1"], scratch=tmp_path / "scr", variants=["none", "knn_imaged"], truth=None,
                           out=tmp_path / "out", tag="")  # fmt: skip
    VAR.tables(a)
    t = pd.read_csv(tmp_path / "out" / "variants_total.csv").set_index("variant")
    assert t.loc["none", "objects"] == 2 and t.loc["none", "qso_labels_not_sample"] == 1  # the QSO component is not an object
    assert t.loc["knn_imaged", "objects_changed_vs_no_switch"] == 1 and t.loc["knn_imaged", "qso_lost"] == 1


def test_rchain_clean_reads_the_chain_the_comment_describes(monkeypatch):
    """Task "do": the raw Pan-STARRS1 column's -999 is read as a magnitude and hides what is behind it; the SDSS column name matches no column."""
    d = pd.DataFrame(
        {
            "ls_r_mag": [np.nan] * 5,
            "pan_starrs1_dr2_meanobject__rMeanPSFMag": [-999.0, -999.0, 21.0, np.nan, 0.0],
            "std_mag__sdss_r": [np.nan, 19.0, np.nan, np.nan, np.nan],
            "gaia_dr3__phot_g_mean_mag": [20.5, 20.5, 20.5, np.nan, 20.5],
        }
    )
    default = QO.r_mag(d)
    assert np.isnan(default[0]) and np.isnan(default[1])  # -999 is "finite": nothing behind it is looked at, and SDSS never matches
    assert default[2] == 21.0 and np.isnan(default[3]) and np.isnan(default[4])
    assert QO.magnitude_prior(d)[0] == 1.0  # no magnitude, no prior
    monkeypatch.setenv("V2_LS_BANDS", "rchain_clean")
    clean = QO.r_mag(d)
    assert list(clean[:3]) == [20.5, 19.0, 21.0] and np.isnan(clean[3]) and clean[4] == 20.5
    assert QO.magnitude_prior(d)[0] < 1.0
    # prior_z behind a Pan-STARRS1 -999: the stand-in only works with the clean chain
    z = pd.DataFrame({"ls_r_mag": [np.nan], "pan_starrs1_dr2_meanobject__rMeanPSFMag": [-999.0], P + "flux_z": [2.0], P + "mw_transmission_z": [0.9], P + "flux_ivar_r": [0.0]})
    monkeypatch.setenv("V2_LS_BANDS", "prior_z")
    assert np.isnan(QO.r_mag(z)[0])
    monkeypatch.setenv("V2_LS_BANDS", "prior_z,rchain_clean")
    assert math.isclose(QO.r_mag(z)[0], 22.5 - 2.5 * math.log10(2.0 / 0.9), abs_tol=1e-9)


def _hold_frame():
    return pd.DataFrame(
        {
            "catalogs": ["DESI Legacy Surveys DR10|AllWISE", "DESI Legacy Surveys DR10|AllWISE", "AllWISE", "Gaia DR3", "DESI Legacy Surveys DR10", "DESI Legacy Surveys DR10"],
            "ls_r_mag": [20.0, np.nan, np.nan, np.nan, np.nan, np.nan],
            "gaia_dr3__phot_g_mean_mag": [np.nan, np.nan, np.nan, 20.0, np.nan, np.nan],
            P + "flux_ivar_r": [100.0, 0.0, np.nan, np.nan, 50.0, 0.0],  # row 4: r observed, not detected; row 1 and 5: r not observed
        }
    )


def test_hold_rless_needs_a_measured_or_observed_r_and_is_off_by_default(monkeypatch):
    d = _hold_frame()
    assert QO.rless_hold_details(d) == [""] * len(d) and not QO.rless_hold_on()
    monkeypatch.setenv("V2_LS_BANDS", "hold_rless")
    assert QO.rless_hold_on()
    held = [bool(x) for x in QO.rless_hold_details(d)]
    assert held == [False, True, True, False, False, True]  # r measured / none (LS row) / none (AllWISE only) / Gaia G / observed non-detection / none
    assert "no r-band measurement" in QO.rless_hold_details(d)[1]
    monkeypatch.setenv("V2_LS_BANDS", "hold_rless_ls")
    held = [bool(x) for x in QO.rless_hold_details(d)]
    assert held == [False, True, False, False, False, True]  # the row without a Legacy Surveys row (AllWISE only) is left alone
    # the z stand-in of prior_z is not a measurement
    monkeypatch.setenv("V2_LS_BANDS", "hold_rless,prior_z")
    assert [bool(x) for x in QO.rless_hold_details(d)][1] is True


def test_hold_rless_withholds_the_qso_label_in_stage_5_but_not_a_spectrum(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("s5_rless_hold", V2 / "Preprocess" / "05_likelihood_vectors.py")
    s5 = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(s5)
    qso = [
        {"rule_id": "LS-GBM-001", "class": "QSO", "score": 0.97, "raw_score": 0.97, "kind": "direct_probability"},
        {"rule_id": "WISE-AGN-001", "class": "EXTRAGALACTIC", "score": 0.95, "raw_score": 0.95, "kind": "binary_evidence"},
        {"rule_id": "DSC-001", "class": "QSO", "score": 0.95, "raw_score": 0.95, "kind": "direct_probability"},
    ]
    spectrum = qso + [{"rule_id": "SPC-SDSS-003", "class": "QSO", "score": 0.99, "raw_score": 0.99, "kind": "direct_probability"}]
    d = pd.DataFrame(
        {
            "object_id": ["HAS_R", "NO_R", "NO_R_SPEC"],
            "ra": [150.10, 150.11, 150.12],
            "dec": [2.20, 2.21, 2.22],
            "catalogs": ["DESI Legacy Surveys DR10|AllWISE"] * 3,
            "ls_r_mag": [np.nan, np.nan, np.nan],  # no magnitude column: the magnitude prior is 1 for all three, so only the hold differs
            P + "flux_ivar_r": [100.0, 0.0, 0.0],  # HAS_R: r observed (an observed non-detection is information)
            "evidence_json": [json.dumps(qso), json.dumps(qso), json.dumps(spectrum)],
        }
    )
    d.to_csv(tmp_path / "e.csv", index=False)
    monkeypatch.setenv("V2_LOWLAT_QSO_ABSB", "0")  # the low-latitude switches have nothing to do with this
    monkeypatch.setenv("V2_LOWLAT_QSO", "off")  # ... and are off (2.64.0: surveys2,lit_keep is the default and writes the hold column)
    s5.run(tmp_path / "e.csv", tmp_path / "off.csv")
    off = pd.read_csv(tmp_path / "off.csv", keep_default_na=False).set_index("object_id")
    assert off.primary_class.tolist() == ["QSO"] * 3 and "lowlat_qso_hold" not in off  # no label switch: nothing held, no column
    monkeypatch.setenv("V2_LS_BANDS", "hold_rless")
    s5.run(tmp_path / "e.csv", tmp_path / "on.csv")
    on = pd.read_csv(tmp_path / "on.csv", keep_default_na=False).set_index("object_id")
    assert on.loc["HAS_R", "primary_class"] == "QSO" and on.loc["HAS_R", "lowlat_qso_hold"] == ""
    r = on.loc["NO_R"]
    assert (r.primary_class, r.classification_status, r.best_candidate_class) == ("UNKNOWN", "LOW_CONFIDENCE", "QSO")
    assert (r.secondary_class, r.secondary_class_reason) == ("QSO", LL.HELD_REASON) and "no r-band measurement" in r.lowlat_qso_hold
    assert on.loc["NO_R_SPEC", "primary_class"] == "QSO"  # a spectral class is a measurement of the class itself
    # ... but the class WITHOUT the catalogue labels judges the measurements alone: the exemption the spectrum bought does not apply there,
    # so the QSO stays catalogue-dependent (provenance CATALOG, not INFERRED; Codex review of 2.62.31)
    assert on.loc["NO_R_SPEC", "primary_without_catalog"] == "UNKNOWN"
    assert off.loc["NO_R_SPEC", "primary_without_catalog"] == "QSO"  # default: unchanged


def test_prior_zr_stand_in_uses_the_first_detected_band_and_the_control_brick_colour(monkeypatch):
    """Task "do": r = band + the median (r - band) of the control bricks, by Legacy Surveys type group; a measured r, an observed r and a survey's magnitude are never replaced."""
    d = pd.DataFrame(
        {
            P + "type": ["REX", "PSF", "DUP", "REX", "REX", "REX"],
            P + "flux_z": [2.0, 2.0, 2.0, 0.0, 0.0, 2.0],
            P + "flux_i": [0.0, 0.0, 0.0, 3.0, 0.0, 0.0],
            P + "flux_g": [0.0, 0.0, 0.0, 0.0, 1.0, 0.0],
            P + "mw_transmission_z": [0.9] * 6,
            P + "mw_transmission_i": [0.9] * 6,
            P + "mw_transmission_g": [0.9] * 6,
            P + "flux_ivar_r": [0.0, 0.0, 0.0, 0.0, 0.0, 50.0],  # row 5: r observed
            "gaia_dr3__phot_g_mean_mag": [np.nan] * 6,
        }
    )
    z, i, g = (22.5 - 2.5 * math.log10(f / 0.9) for f in (2.0, 3.0, 1.0))
    s = LB.stand_in_r(d)
    assert np.allclose(s[:5], [z + 0.839, z + 1.208, z + 0.928, i + 0.509, g - 0.712]) and np.isfinite(s[5])  # z first, then i, then g
    assert np.isnan(LB.stand_in_r(d.iloc[[0]].assign(**{P + "flux_z": [0.0]}))[0])  # no detected band: nothing
    assert np.isnan(QO.r_mag(d)).all()  # off by default
    monkeypatch.setenv("V2_LS_BANDS", "prior_zr")
    r = QO.r_mag(d)
    assert np.allclose(r[:5], s[:5]) and np.isnan(r[5])  # row 5: r observed (not detected), left alone
    d["gaia_dr3__phot_g_mean_mag"] = [np.nan, 19.5, np.nan, np.nan, np.nan, np.nan]
    assert QO.r_mag(d)[1] == 19.5  # a survey's magnitude comes first
    monkeypatch.setenv("V2_LS_BANDS", "prior_z")  # the older switch is unchanged: r = z
    assert math.isclose(QO.r_mag(d.assign(**{"gaia_dr3__phot_g_mean_mag": np.nan}))[0], z, abs_tol=1e-9)
    # the faint star / galaxy prior reads the same stand-in
    monkeypatch.setenv("V2_LS_BANDS", "prior_zr")
    d2 = d.assign(**{"gaia_dr3__phot_g_mean_mag": np.nan, "std_mag__ls_r": np.nan, "std_mag__ps1_r": np.nan, "std_mag__sdss_r": np.nan})
    fr = FCP.r_magnitude(d2)
    assert np.allclose(fr[:5], s[:5]) and np.isnan(fr[5])
    # the stand-in is dereddened; the faint prior was built on the OBSERVED std_mag__ls_r, so it gets the r-band extinction back
    # (A_r = -2.5 log10 mw_transmission_r), while the QSO magnitude prior keeps the dereddened value (Codex review of 2.62.31)
    d3 = d2.assign(**{P + "mw_transmission_r": [0.8] * 6})
    assert np.allclose(FCP.r_magnitude(d3)[:5], s[:5] - 2.5 * math.log10(0.8)) and np.allclose(QO.r_mag(d3)[:5], s[:5])
