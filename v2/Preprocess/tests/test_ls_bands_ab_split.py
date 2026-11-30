"""The set B A/B split of V2_LS_BANDS by Legacy Surveys imaging (2.62.23 follow-up, lowlat_qso/ls_bands_ab_split.py)."""

import importlib.util
import sys
from pathlib import Path

import numpy as np
import pandas as pd

V2 = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(V2 / "benchmark"))
_s = importlib.util.spec_from_file_location("ls_bands_ab_split_t", V2 / "benchmark" / "lowlat_qso" / "ls_bands_ab_split.py")
AB = importlib.util.module_from_spec(_s)
_s.loader.exec_module(AB)
P = "desi_legacy_surveys_dr10__flux_ivar_"


def _probs(ours):
    """Four matched truth objects: r observed; LS row without r (g i z); z only; no LS row."""
    return pd.DataFrame({"field": ["f"] * 4, "t_ra": [1.0, 2.0, 3.0, 4.0], "t_dec": [0.0] * 4, "t_truth": ["QSO", "GALAXY", "STAR", "QSO"], "ours": ours,
                         P + "g": [10.0, 10.0, 0.0, np.nan], P + "r": [10.0, 0.0, 0.0, np.nan], P + "i": [10.0, 10.0, 0.0, np.nan],
                         P + "z": [10.0, 10.0, 10.0, np.nan]})  # fmt: skip


def test_the_groups_follow_the_imaging_of_the_legacy_surveys_row():
    assert AB.groups(_probs(["QSO"] * 4)).tolist() == ["r_observed", "no_r_imaging", "no_r_imaging_z_only", "no_ls_row"]


def test_the_split_counts_labels_changed_and_qso_precision_per_group():
    base = _probs(["QSO", "QSO", "QSO", "QSO"])
    var = _probs(["QSO", "GALAXY", "STAR", "QSO"])  # the variant fixes the two rows without r
    t = AB.split(base, var, "lsbki_pzq").set_index(["group", "variant"])
    assert t.loc[("r_observed", "lsbki_pzq"), "labels_changed"] == 0 and t.loc[("no_ls_row", "lsbki_pzq"), "labels_changed"] == 0
    no_r = "no_r_imaging (incl. z_only)"
    assert t.loc[(no_r, "lsbki_pzq"), "labels_changed"] == 2 and t.loc[(no_r, "lsbki_pzq"), "only_variant_right"] == 2
    assert t.loc[(no_r, "base"), "acc"] == 0.0 and t.loc[(no_r, "lsbki_pzq"), "acc"] == 100.0
    assert t.loc[("all", "base"), "qso_precision"] == 50.0 and t.loc[("all", "lsbki_pzq"), "qso_precision"] == 100.0
    assert t.loc[("all", "lsbki_pzq"), "qso_recall"] == 100.0


def test_the_split_counts_the_objects_the_switch_acted_on_even_when_no_label_moved():
    """Post hoc (2.62.24): "no label changed" is told apart from "nothing to act on" by the probabilities and the QSO magnitude prior."""
    base = _probs(["QSO", "GALAXY", "STAR", "QSO"]).assign(p_star=0.1, p_galaxy=0.2, p_qso=0.7, prior_qso_magnitude=1.0)
    var = base.copy()
    var.loc[2, "p_star"] += 1e-5  # the z-only row: a small move, no label change
    var.loc[1, "prior_qso_magnitude"] = 0.5  # the row without r: its QSO prior moved
    t = AB.split(base, var, "v").set_index(["group", "variant"])
    no_r = "no_r_imaging (incl. z_only)"
    assert t.loc[(no_r, "v"), "labels_changed"] == 0
    assert t.loc[(no_r, "v"), "probs_changed"] == 1 and t.loc[("no_r_imaging_z_only", "v"), "probs_changed"] == 1
    assert t.loc[(no_r, "v"), "qso_prior_changed"] == 1 and t.loc[("no_r_imaging_z_only", "v"), "qso_prior_changed"] == 0
    assert t.loc[("r_observed", "v"), "probs_changed"] == 0 and t.loc[("all", "v"), "probs_changed"] == 1
