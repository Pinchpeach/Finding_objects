"""``benchmark/lowlat_qso/rless_confirm.py`` (task "터"): the sampling, the matching and the statistics of the pre-registered check."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import numpy as np
import pandas as pd

V2 = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(V2 / "benchmark"))
_s = importlib.util.spec_from_file_location("rless_confirm_t", V2 / "benchmark" / "lowlat_qso" / "rless_confirm.py")
RC = importlib.util.module_from_spec(_s)
_s.loader.exec_module(RC)


def test_wilson_and_exact_mcnemar():
    lo, hi = RC.wilson(8, 10)
    assert 0.49 < lo < 0.50 and 0.94 < hi < 0.95  # Wilson 95 % for 8/10
    assert RC.mcnemar_exact(0, 0) == 1.0
    assert abs(RC.mcnemar_exact(0, 5) - 2 / 32) < 1e-12  # all 5 discordant pairs on one side: p = 2 * (1/2)^5
    assert RC.mcnemar_exact(3, 3) == 1.0


def test_sample_caps_arm_a_and_copies_the_class_counts_to_arm_b():
    rng = np.random.default_rng(0)
    rows = []
    for arm, counts in (("A_rless", {"STAR": 100, "GALAXY": 7, "QSO": 61}), ("B_control", {"STAR": 500, "GALAXY": 500, "QSO": 5})):
        for cls, n in counts.items():
            for i in range(n):
                rows.append(dict(arm=arm, region=f"r{i % 3}", object_id=f"{arm}{cls}{i}", truth=cls, ra=0.0, dec=0.0))
    S = RC.draw_sample(pd.DataFrame(rows))
    n = S.groupby(["arm", "truth"]).size()
    assert n[("A_rless", "STAR")] == 60 and n[("A_rless", "GALAXY")] == 7 and n[("A_rless", "QSO")] == 60  # the cap, and "all there are" below it
    assert n[("B_control", "STAR")] == 60 and n[("B_control", "GALAXY")] == 7 and n[("B_control", "QSO")] == 5  # the same counts, as far as the pool goes
    assert RC.draw_sample(pd.DataFrame(rows)).object_id.tolist() == S.object_id.tolist()  # fixed seed: the same objects


def test_nearest_picks_the_closest_row_within_flat_sky_arcseconds():
    i, sep = RC.nearest([10.0, 10.1], [0.0, 0.0], [10.0, 10.1 + 1.0 / 3600, 50.0], [0.0, 0.0, 0.0])
    assert i.tolist() == [0, 1] and abs(sep[1] - 1.0) < 1e-3


def test_metrics_count_unknown_as_wrong_and_use_class_weights():
    d = pd.DataFrame(dict(truth=["QSO", "QSO", "STAR", "STAR", "GALAXY"], lab=["QSO", "UNKNOWN", "QSO", "STAR", "GALAXY"]))
    m = RC.metrics(d, "lab", {"QSO": 1.0, "STAR": 10.0, "GALAXY": 1.0})
    assert m["accuracy"] == 3 / 5 and m["qso_labels"] == 2 and m["qso_true_labels"] == 1
    assert m["qso_precision"] == 0.5 and m["qso_recall"] == 0.5
    assert abs(m["qso_precision_natural"] - 1 / 11) < 1e-12  # the star among the QSO labels counts 10 times
