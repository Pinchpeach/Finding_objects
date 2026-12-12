"""Task O2 (2026-12-12): the ``catalogs`` column of the benchmark path carries the collectors' catalog names, the names the readers compare with.

Before, ``evaluate_rule_baseline.wide`` wrote short names ("DESI Legacy", "Pan-STARRS1", "Chandra", "XMM", "eROSITA") while the readers compare exact long names
(``sparse_priors.OPTICAL``, ``ls_bands.LS_CATALOG``, the X-ray / radio tuples of ``Classifier``).  On the benchmark path ``V2_LS_BANDS=hold_rless_ls`` and ``zonly_independent`` therefore
had nothing to fire on, and the "no optical survey" half of ``sparse_priors.wise_only_galaxy`` saw Gaia only.  Every test below uses synthetic catalogue tables (no stored benchmark file).
"""

from __future__ import annotations

import ast
import importlib.util
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

V2 = Path(__file__).resolve().parents[2]
LSP = "desi_legacy_surveys_dr10__"


def _load(rel: str, name: str):
    s = importlib.util.spec_from_file_location(name, V2 / rel)
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


E = _load("benchmark/evaluate_rule_baseline.py", "erb_names_t")
E.pre = E.load_script("02_integrate_objects.py")
LB = _load("Preprocess/ls_bands.py", "ls_bands_names_t")
QO = _load("Preprocess/qso_options.py", "qso_options_names_t")
LL = _load("Preprocess/lowlat_qso.py", "lowlat_qso_names_t")
SP = _load("Preprocess/sparse_priors.py", "sparse_priors_names_t")

# the names the pre-O2 ``DISPLAY`` table wrote (short where the collector name is longer)
OLD_SHORT = {"Pan-STARRS1 DR2 MeanObject": "Pan-STARRS1", "DESI Legacy Surveys DR10": "DESI Legacy", "Chandra CSC 2.0": "Chandra", "XMM 4XMM-DR13": "XMM", "eROSITA eRASS1": "eROSITA"}
NOT_HELD_BY_THE_BENCHMARK = {"SDSS DR18 PhotoObj"}  # a name the readers know and the six-survey benchmark has no table for


def _assigned(path: str, name: str):
    """The literal value of a module-level ``name = ...`` of a source file (read with ``ast``: the module is not imported)."""
    tree = ast.parse((V2 / path).read_text())
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == name for t in node.targets):
            return ast.literal_eval(node.value)
    raise AssertionError(f"{path}: no module-level {name}")


def _old_names(raw: pd.DataFrame) -> pd.DataFrame:
    """The same table with the tags of the pre-O2 ``DISPLAY`` table (what the code did before the fix)."""
    return raw.assign(catalogs=raw["catalogs"].map(lambda s: "|".join(OLD_SHORT.get(t, t) for t in s.split("|"))))


def synthetic() -> tuple[pd.DataFrame, dict]:
    """Four objects.  A: Legacy Surveys z only (g, r, i not observed) + AllWISE.  B: Legacy Surveys with r + Pan-STARRS1 r.  C: Legacy Surveys with g, i, z but r not observed, nothing else.
    D: AllWISE only.  Returns (``wide`` table, the catalog frames)."""
    ids = ["A", "B", "C", "D"]
    ls = pd.DataFrame(
        {
            "benchmark_id": ["A", "B", "C"],
            "flux_g": [0.0, 3.0, 2.0], "flux_r": [0.0, 4.0, 0.0], "flux_i": [0.0, 4.5, 2.5], "flux_z": [1.0, 5.0, 3.0],
            "flux_ivar_g": [0.0, 90.0, 80.0], "flux_ivar_r": [0.0, 80.0, 0.0], "flux_ivar_i": [0.0, 70.0, 60.0], "flux_ivar_z": [50.0, 60.0, 50.0],
        }
    )  # fmt: skip
    allwise = pd.DataFrame({"benchmark_id": ["A", "D"], "W1mag": [14.0, 14.0], "W2mag": [12.0, 12.0], "W3mag": [8.0, 8.0], "snr3": [6.0, 6.0]})
    ps1 = pd.DataFrame({"benchmark_id": ["B"], "rMeanPSFMag": [20.0]})
    cats = {"desi_legacy": ls, "allwise": allwise, "panstarrs1": ps1}
    raw = E.wide(pd.DataFrame({"benchmark_id": ids}), cats)
    return raw, cats


def tags(raw: pd.DataFrame) -> dict:
    return dict(zip(raw["benchmark_id"], raw["catalogs"].map(lambda s: set(s.split("|")) if s else set())))


# ---- the names ------------------------------------------------------------------------------------------------------------------------------------------------------------------
def _collector_catalog(key: str) -> str:
    """The module-level ``CATALOG`` of ``Get_data/<key>.py`` (Gaia's is ``SLOT_CATALOG`` of ``gaia_release.py``: the slot keeps the name "Gaia DR3" for every release)."""
    path = f"Get_data/{key}.py"
    node = next(n.value for n in ast.parse((V2 / path).read_text()).body if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "CATALOG" for t in n.targets))
    return _assigned("Get_data/gaia_release.py", node.id) if isinstance(node, ast.Name) else ast.literal_eval(node)


def test_every_name_of_the_table_is_the_catalog_constant_of_its_collector():
    """The source of the names is ``Get_data/<key>.py``: its module-level ``CATALOG`` is the name the field run writes (a literal search over all collectors was too loose: ``"2MASS"`` is also a column name)."""
    for key, name in E.CATALOG_NAME.items():
        assert _collector_catalog(key) == name, key


def test_wide_writes_the_collector_names_not_short_names():
    keys = list(E.CATALOG_NAME)
    cats = {k: pd.DataFrame({"benchmark_id": [f"X_{k}"], "v": [1.0]}) for k in keys}
    raw = E.wide(pd.DataFrame({"benchmark_id": [f"X_{k}" for k in keys]}), cats)
    assert dict(zip(raw["benchmark_id"], raw["catalogs"])) == {f"X_{k}": E.CATALOG_NAME[k] for k in keys}
    assert not set(OLD_SHORT.values()) & set(raw["catalogs"])  # none of the five short names is written any more


def test_a_catalog_file_the_table_does_not_know_keeps_its_file_name_as_the_tag():
    raw = E.wide(pd.DataFrame({"benchmark_id": ["Z"]}), {"zz_new_catalog": pd.DataFrame({"benchmark_id": ["Z"], "v": [1.0]})})
    assert raw["catalogs"].tolist() == ["zz_new_catalog"]


def test_the_names_the_readers_compare_with_are_names_the_benchmark_writes():
    """The exact names read by sparse_priors, ls_bands (``hold_rless_ls``, ``zonly_independent``) and the Classifier tuples, read from their sources, are all among the table's values."""
    emitted = set(E.CATALOG_NAME.values())
    wanted = set(SP.OPTICAL) | {LB.LS_CATALOG}
    wanted |= set(_assigned("Classifier/branches/qso.py", "RADIO_CATALOGS")) | set(_assigned("Classifier/branches/qso.py", "XRAY_CATALOGS"))
    wanted |= set(_assigned("Classifier/subclass.py", "XRAY_CATALOGS")) | {_assigned("Classifier/solar_system.py", "PS1")}
    assert wanted - NOT_HELD_BY_THE_BENCHMARK <= emitted
    assert LB.LS_CATALOG == E.CATALOG_NAME["desi_legacy"] and "Pan-STARRS1 DR2 MeanObject" in SP.OPTICAL


# ---- the two optional rules fire on the benchmark table -----------------------------------------------------------------------------------------------------------------
def test_synthetic_table_has_the_cases_it_is_meant_to_have():
    raw, _ = synthetic()
    t = tags(raw)
    assert t == {"A": {"DESI Legacy Surveys DR10", "AllWISE"}, "B": {"DESI Legacy Surveys DR10", "Pan-STARRS1 DR2 MeanObject"}, "C": {"DESI Legacy Surveys DR10"}, "D": {"AllWISE"}}
    assert LB.z_only(raw).tolist() == [True, False, False, False]
    assert LB.observed(raw, "r").tolist() == [False, True, False, False]


def test_hold_rless_ls_fires_on_the_legacy_surveys_rows_without_r_and_on_no_other_row(monkeypatch):
    raw, _ = synthetic()
    monkeypatch.setenv("V2_LS_BANDS", "hold_rless_ls")
    held = [bool(w) for w in QO.rless_hold_details(raw)]
    assert held == [True, False, True, False]  # A and C: Legacy Surveys row, r not observed, no other r; B has r; D has no Legacy Surveys row
    monkeypatch.setenv("V2_LS_BANDS", "hold_rless")
    assert [bool(w) for w in QO.rless_hold_details(raw)] == [True, False, True, True]  # the switch for every object also holds D


def test_with_the_old_short_names_hold_rless_ls_found_nothing_to_fire_on(monkeypatch):
    raw, _ = synthetic()
    monkeypatch.setenv("V2_LS_BANDS", "hold_rless_ls")
    assert [bool(w) for w in QO.rless_hold_details(_old_names(raw))] == [False, False, False, False]


def test_zonly_independent_does_not_count_the_z_only_legacy_surveys_row_as_a_survey(monkeypatch):
    raw, _ = synthetic()
    monkeypatch.delenv("V2_LS_BANDS", raising=False)
    assert LL.n_surveys(raw["catalogs"], raw).tolist() == [2, 2, 1, 1]
    monkeypatch.setenv("V2_LS_BANDS", "zonly_independent")
    assert LL.n_surveys(raw["catalogs"], raw).tolist() == [1, 2, 1, 1]  # A loses the Legacy Surveys row; B (r observed), C (not z only) and D keep their count
    assert LL.n_surveys(_old_names(raw)["catalogs"], _old_names(raw)).tolist() == [2, 2, 1, 1]  # the old tags: the switch changed nothing


# ---- the default path does not read the names -------------------------------------------------------------------------------------------------------------------------------
def test_default_switches_give_the_same_answer_with_the_old_and_the_new_names(monkeypatch):
    raw, _ = synthetic()
    old = _old_names(raw)
    monkeypatch.delenv("V2_LS_BANDS", raising=False)
    monkeypatch.delenv("V2_LOWLAT_QSO", raising=False)
    assert LL.n_surveys(raw["catalogs"], raw).tolist() == LL.n_surveys(old["catalogs"], old).tolist()
    assert [bool(w) for w in QO.rless_hold_details(raw)] == [bool(w) for w in QO.rless_hold_details(old)] == [False] * 4
    assert SP.gaia_point_star(raw).tolist() == SP.gaia_point_star(old).tolist()
    assert SP.wise_only_galaxy(raw).tolist() == SP.wise_only_galaxy(old).tolist() == [False] * 4  # no ra / dec on the benchmark path: the rule has no position


def test_the_one_to_one_rename_leaves_the_low_latitude_hold_unchanged(monkeypatch):
    """``lowlat_qso.hold_details`` (``V2_LOWLAT_QSO=surveys2``) counts the surveys of a low-latitude row: none of the benchmark catalogs has a ``SURVEY_OF`` alias, so the counts, and the holds, are the same."""
    raw, _ = synthetic()
    low = raw.assign(ra=[10.0] * 4, dec=[60.0] * 4)  # b = -2.8 deg: inside the |b| < 20 deg guard
    monkeypatch.setenv("V2_LOWLAT_QSO", "surveys2")
    monkeypatch.delenv("V2_LS_BANDS", raising=False)
    new, old = LL.hold_details(low), LL.hold_details(_old_names(low))
    assert new == old
    assert [bool(w) for w in new] == [False, False, True, True]  # A and B have two surveys; C (Legacy Surveys only) and D (AllWISE only) have one


def test_wise_only_galaxy_needs_the_long_names_to_see_the_optical_surveys_on_a_field_table():
    """With a position (a field run) the "no optical survey" half of the rule reads ``sparse_priors.OPTICAL``: A (AllWISE + Legacy Surveys) is not mid-IR only, D (AllWISE only) is."""
    raw, _ = synthetic()
    pos = raw.assign(ra=[180.0] * 4, dec=[60.0] * 4)  # |b| = 56 deg (the rule wants |b| >= 20); (10, 60) would be b = -2.8 and switch the rule off for every row
    assert SP.wise_only_galaxy(pos).tolist() == [False, False, False, True]
    assert SP.wise_only_galaxy(_old_names(pos)).tolist() == [True, False, False, True]  # the old tag "DESI Legacy" was not an OPTICAL name: A counted as mid-IR only


def test_the_stage2_namespace_still_follows_the_same_table():
    """``CATALOG_NAME`` also builds the ``<catalog>__<field>`` namespace of stage 2: the Legacy Surveys columns are where the readers look."""
    raw, _ = synthetic()
    assert LSP + "flux_ivar_r" in raw.columns and "pan_starrs1_dr2_meanobject__rMeanPSFMag" in raw.columns
    assert not hasattr(E, "DISPLAY")


@pytest.mark.parametrize("opt", ["hold_rless", "hold_rless_ls", "zonly_independent"])
def test_the_switches_these_tests_set_exist_in_ls_bands(opt):
    """A renamed switch would make the tests above compare two default runs and pass for the wrong reason."""
    assert opt in LB.OPTIONS
