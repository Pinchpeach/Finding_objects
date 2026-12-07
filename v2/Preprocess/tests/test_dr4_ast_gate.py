"""Gaia DR4 path, evaluation-session list item 3 (2026-12-07): the ``unreliable_astrometry`` gate also takes the AST-GAL evidence away (Stage 4), the DR4 parallax of an
environment-origin source without a RUWE is not "good" (subclass), and the assumption table says which constants failed their validation.

DR3 must not change at all.  Every test that names DR4 has a DR3 twin that is the same row with the release left out.
"""

import importlib.util
import math
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

V2 = Path(__file__).resolve().parents[2]


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


GA = _load(V2 / "Preprocess" / "gaia_assumptions.py", "t_ga_gate")
S4 = _load(V2 / "Preprocess" / "04_build_evidence.py", "t_s4_gate")
S5 = _load(V2 / "Preprocess" / "05_likelihood_vectors.py", "t_s5_gate")
SUB = _load(V2 / "Classifier" / "subclass.py", "t_sub_gate")
RULES = pd.read_csv(V2 / "Preprocess" / "classification_rules.csv", keep_default_na=False)
NS = frozenset({"gaia_dr3"})
FLAG = "gaia_dr3__unreliable_astrometry"
ABSENT = object()


def _row(release=None, flag=ABSENT, **kw):
    row = {
        "gaia_dr3__parallax": 2.0, "gaia_dr3__parallax_error": 0.1,
        "gaia_dr3__pmra": 5.0, "gaia_dr3__pmra_error": 0.1, "gaia_dr3__pmdec": 5.0, "gaia_dr3__pmdec_error": 0.1,
        "catalog_confidence_gaia_astrometry": 1.0, "association_confidence__gaia_dr3": 1.0,
    }
    if release is not None:
        row["gaia_dr3__gaia_release"] = release
    if flag is not ABSENT:
        row[FLAG] = flag
    row.update(kw)
    return row


def _evaluate(rid, row, ns=NS):
    return S4.evaluate(RULES[RULES.rule_id == rid].iloc[0], pd.Series(row), ns)


def _stars(rid, row, ns=NS):
    return [e for e in _evaluate(rid, row, ns) if e["class"] == "STAR"]


# --------------------------------------------------------------------------------------------- the assumption table


def test_the_gate_extension_and_the_origin_rule_exist_only_on_dr4_and_dr3_has_neither():
    a, d = GA.for_release("DR4"), GA.for_release("DR3")
    assert a.ast_gal_requires_reliable_astrometry is True and a.decisive_motion_requires_reliable_astrometry is True
    assert d.ast_gal_requires_reliable_astrometry is False and d.decisive_motion_requires_reliable_astrometry is False
    assert a.parallax_needs_ruwe_origins == ("gaia_source_environment",) and d.parallax_needs_ruwe_origins == ()


def test_validation_failed_names_the_ruwe_threshold_and_is_kept_apart_from_unvalidated():
    a, d = GA.for_release("DR4"), GA.for_release("DR3")
    assert a.validation_failed == ("ruwe_binary",) and d.validation_failed == ()
    fields = set(GA.GaiaAssumptions.__dataclass_fields__)
    for rel in ("DR3", "DR4"):
        ga = GA.for_release(rel)
        assert set(ga.validation_failed) <= fields and set(ga.unvalidated) <= fields  # a misspelt constant name would silently label nothing
        assert not set(ga.validation_failed) & set(ga.unvalidated)  # carried over without validation vs validated and failed: one or the other


def test_the_subclass_copy_of_the_origin_table_is_the_assumption_table():
    for rel in ("DR3", "DR4"):
        assert SUB.RUWE_REQUIRED_ORIGINS_BY_RELEASE[rel] == GA.for_release(rel).parallax_needs_ruwe_origins


# --------------------------------------------------------------------------------------------- one reading of "the flag is False"

FLAG_VALUES = [False, True, None, float("nan"), pd.NA, "false", "False", " F ", "f", "0", "0.0", 0, 0.0, 1, 1.0, "true", "True", "", "nan", "none", np.bool_(False), np.bool_(True)]


def test_stage4_and_stage5_read_the_flag_the_same_way_on_every_kind_of_value():
    s5 = S5.decisive_gate(pd.DataFrame({"gaia_dr3__gaia_release": "DR4", FLAG: pd.Series(FLAG_VALUES, dtype=object)}))
    s4 = [GA.astrometry_flag_is_false(v) for v in FLAG_VALUES]
    assert s5.tolist() == s4
    # the absolute truth table, not only the agreement of two readings of one set: what reads as False, value by value (False, True, None, NaN, <NA>, "false", "False", " F ", "f", "0", "0.0",
    # 0, 0.0, 1, 1.0, "true", "True", "", "nan", "none", np.bool_(False), np.bool_(True))
    expected = [True, False, False, False, False, True, True, True, True, True, True, True, True, False, False, False, False, False, False, False, True, False]
    assert len(FLAG_VALUES) == len(expected) and s4 == expected
    assert S5._NOT_UNRELIABLE == GA.NOT_UNRELIABLE  # each stage loads gaia_assumptions.py by path, so the objects differ but the source is one
    assert 'frozenset({"false"' not in (V2 / "Preprocess" / "05_likelihood_vectors.py").read_text()  # and Stage 5 holds no literal copy of its own


# --------------------------------------------------------------------------------------------- Stage 4


@pytest.mark.parametrize("rid", ["AST-GAL-001", "AST-GAL-002"])
def test_dr4_astrometric_star_evidence_needs_the_flag_to_be_false(rid):
    assert len(_stars(rid, _row("DR4", False))) == 1  # reliable: the evidence stays
    assert len(_stars(rid, _row("DR4", "false"))) == 1  # a text column reads the same
    assert not _stars(rid, _row("DR4", True))  # flagged: withheld
    assert not _stars(rid, _row("DR4", None)) and not _stars(rid, _row("DR4", float("nan"))) and not _stars(rid, _row("DR4", pd.NA))  # null does not pass either


@pytest.mark.parametrize("rid", ["AST-GAL-001", "AST-GAL-002"])
def test_a_dr4_table_without_the_flag_column_passes_like_stage_5_does(rid):
    assert len(_stars(rid, _row("DR4"))) == 1  # the column cannot be read: it is not guessed (the same reading as decisive_gate and the measurement tool)


@pytest.mark.parametrize("rid", ["AST-GAL-001", "AST-GAL-002"])
def test_dr3_rows_give_the_same_evidence_with_any_flag_or_none(rid):
    base = _evaluate(rid, _row("DR3"))
    assert base  # the row does produce evidence
    for flag in (True, False, None, float("nan"), "true"):
        assert _evaluate(rid, _row("DR3", flag)) == base  # a stray flag column on a DR3 row changes nothing
    assert _evaluate(rid, _row(None, True)) == base  # no release column at all is DR3


@pytest.mark.parametrize("rid", ["AST-GAL-001", "AST-GAL-002"])
def test_a_gated_row_differs_from_an_ungated_row_by_the_evidence_only(rid):
    on, off = _evaluate(rid, _row("DR4", False)), _evaluate(rid, _row("DR4", True))
    assert on and not off  # not an empty-versus-empty comparison


def test_the_extragalactic_astrometry_rule_is_not_gated():
    assert _evaluate("AST-EXT-001", _row("DR4", True, gaia_dr3__parallax=0.0)) == _evaluate("AST-EXT-001", _row("DR4", False, gaia_dr3__parallax=0.0))
    assert _evaluate("AST-EXT-001", _row("DR4", True, gaia_dr3__parallax=0.0))  # and it does fire on a parallax consistent with zero


def test_bare_column_names_without_a_catalog_prefix_are_gated_too():
    bare = {"gaia_release": "DR4", "parallax": 2.0, "parallax_error": 0.1, "unreliable_astrometry": True, "catalog_confidence_gaia_astrometry": 1.0, "association_confidence__gaia_dr3": 1.0}
    assert not _stars("AST-GAL-001", bare, frozenset())
    assert len(_stars("AST-GAL-001", {**bare, "unreliable_astrometry": False}, frozenset())) == 1


def test_the_flag_column_survives_the_column_filter_so_the_rule_can_read_it():
    cols = S4._rule_columns(["object_id", FLAG, "gaia_dr3__gaia_release", "gaia_dr3__phot_g_mean_mag", "some_other_column"])
    assert FLAG in cols and "gaia_dr3__gaia_release" in cols
    assert "unreliable_astrometry" in S4.RAW_FIELDS


# --------------------------------------------------------------------------------------------- subclass._good_parallax


def _plx_row(release=None, origin=None, ruwe=None, plx=5.0, err=0.2):
    row = {"gaia_dr3__parallax": plx, "gaia_dr3__parallax_error": err}
    if release is not None:
        row["gaia_dr3__gaia_release"] = release
    if origin is not None:
        row["gaia_dr3__astrometry_origin"] = origin
    if ruwe is not None:
        row["gaia_dr3__ruwe"] = ruwe
    return row


def test_a_dr4_environment_solution_without_a_ruwe_has_no_good_parallax():
    assert SUB._good_parallax(_plx_row("DR4", "gaia_source_environment")) is None
    assert SUB._good_parallax(_plx_row("DR4", " Gaia_Source_Environment ")) is None  # spelling and white space do not matter
    assert SUB._good_parallax(_plx_row("DR4", "gaia_source_environment", ruwe=float("nan"))) is None  # a NaN RUWE is a missing RUWE


def test_with_a_ruwe_the_usual_threshold_decides_whatever_the_origin():
    assert SUB._good_parallax(_plx_row("DR4", "gaia_source_environment", ruwe=1.0)) == 5.0
    assert SUB._good_parallax(_plx_row("DR4", "gaia_source_environment", ruwe=1.2)) is None  # >= 1.158488
    assert SUB._good_parallax(_plx_row("DR4", "all_source_astrometry", ruwe=1.2)) is None
    assert SUB._good_parallax(_plx_row("DR4", "all_source_astrometry", ruwe=1.1)) == 5.0


def test_the_origin_rule_does_not_touch_other_origins_other_releases_or_a_missing_column():
    assert SUB._good_parallax(_plx_row("DR4", "all_source_astrometry")) == 5.0  # ordinary origin without RUWE: unchanged
    assert SUB._good_parallax(_plx_row("DR4", "nss_two_body_orbit")) == 5.0  # NSS origins have their own binary tag; only the environment origin is named by the rule
    assert SUB._good_parallax(_plx_row("DR4", "crowded_field_source")) == 5.0
    assert SUB._good_parallax(_plx_row("DR4")) == 5.0  # no origin column
    assert SUB._good_parallax(_plx_row("DR3", "gaia_source_environment")) == 5.0  # DR3 has no such origin: a stray column is not read
    assert SUB._good_parallax(_plx_row(None, "gaia_source_environment")) == 5.0


def test_the_parallax_test_itself_is_unchanged():
    assert SUB._good_parallax(_plx_row("DR4", "all_source_astrometry", plx=0.5, err=0.2)) is None  # S/N 2.5 < 5
    assert SUB._good_parallax(_plx_row("DR4", "all_source_astrometry", plx=-5.0)) is None


def test_the_absolute_magnitudes_that_need_a_good_parallax_vanish_with_it():
    row = {**_plx_row("DR4", "gaia_source_environment"), "2mass_psc__Kmag": 10.0, "gaia_dr3__phot_g_mean_mag": 12.0}
    assert SUB.abs_mags(row) is None
    ok = SUB.abs_mags({**row, "gaia_dr3__astrometry_origin": "all_source_astrometry"})
    assert ok is not None and math.isfinite(ok[0]) and math.isfinite(ok[1])
