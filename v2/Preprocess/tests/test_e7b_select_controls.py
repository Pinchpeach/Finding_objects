"""E7b control pairing (rule v1): synthetic tables, one rule per test."""

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "benchmark"))
import e7b_select_controls as C  # noqa: E402

NAN = float("nan")


def tables(rows):
    """rows: (field, pool, b, ls_frac, rless_frac, radius) -> (bands, pools, e5)"""
    bands = pd.DataFrame({"field": [r[0] for r in rows], "ls_frac": [r[3] for r in rows], "rless_frac_of_ls": [r[4] for r in rows]})
    pools = pd.DataFrame({"field": [r[0] for r in rows], "pool": [r[1] for r in rows]})
    e5 = pd.DataFrame({"field": [r[0] for r in rows], "b_deg": [r[2] for r in rows], "radius_arcmin": [r[5] if len(r) > 5 else 12.0 for r in rows],
                       "n_qso": 1, "n_qso_density": 10.0, "n_top_objects": 100, "dens_r_lt_23": 5.0})
    return bands, pools, e5


def run(rows):
    return C.pair(C.universe(*tables(rows)))


def test_each_target_takes_the_control_of_its_pool_with_the_closest_absolute_latitude():
    out = run([("t1", "sgp", -60.0, 0.9, 1.0), ("a", "sgp", -50.0, 0.9, 0.0), ("b", "sgp", 62.0, 0.9, 0.0), ("c", "sgp", -90.0, 0.9, 0.0), ("o", "ngp", 60.0, 0.9, 0.0)])
    r = out.iloc[0]
    assert r["target"] == "t1" and r["control"] == "b" and r["delta_abs_b"] == pytest.approx(2.0)  # |62| is the closest to |-60|; the north-pool field is another pool
    assert r["control_abs_b"] == pytest.approx(62.0)


def test_targets_are_taken_in_name_order_and_a_control_is_used_only_once():
    out = run([("t2", "sgp", 60.0, 0.9, 1.0), ("t1", "sgp", 60.5, 0.9, 1.0), ("a", "sgp", 60.2, 0.9, 0.0), ("b", "sgp", 70.0, 0.9, 0.0)])
    assert list(out["target"]) == ["t1", "t2"]  # name order, not input order
    assert list(out["control"]) == ["a", "b"]  # t1 takes the closest one, t2 gets what is left


def test_ties_in_latitude_go_to_the_smaller_field_name():
    out = run([("t", "sgp", 60.0, 0.9, 1.0), ("zz", "sgp", 58.0, 0.9, 0.0), ("aa", "sgp", 62.0, 0.9, 0.0)])
    assert out.iloc[0]["control"] == "aa"


def test_a_target_without_a_candidate_in_its_pool_gets_an_empty_control():
    out = run([("t", "lam", 30.0, 0.9, 1.0), ("a", "sgp", 30.0, 0.9, 0.0)])
    assert out.iloc[0]["control"] == "" and np.isnan(out.iloc[0]["delta_abs_b"])


def test_target_rules_edges():
    rows = [("keep", "sgp", 20.0, 0.6, 0.51),  # |b| = 20, ls_frac = 0.6 and rless 0.51 > 0.5: all inside
            ("lowb", "sgp", 19.99, 0.9, 1.0), ("lowls", "sgp", 40.0, 0.59, 1.0), ("half", "sgp", 40.0, 0.9, 0.5), ("sp", "special", 40.0, 0.9, 1.0), ("r12", "sgp", 40.0, 0.9, 1.0, 6.0)]
    assert list(run(rows)["target"]) == ["keep"]  # rless == 0.5 is not above 0.5; the special pool and the 6 arcmin field are not targets


def test_candidate_rules_edges():
    t = ("t", "sgp", 50.0, 0.9, 1.0)
    out = run([t, ("ok", "sgp", 50.0, 0.6, 0.5)])  # ls_frac = 0.6 and rless == 0.5 are inside
    assert out.iloc[0]["control"] == "ok"
    for bad in [("c", "sgp", 50.0, 0.59, 0.0), ("c", "sgp", 19.99, 0.9, 0.0), ("c", "sgp", 50.0, 0.9, 0.51), ("c", "sgp", 50.0, 0.9, NAN), ("c", "sgp", 50.0, 0.9, 0.0, 6.0)]:
        assert run([t, bad]).iloc[0]["control"] == "", bad  # too little LS, too low |b|, too many r-less, no ratio (no LS rows), another radius


def test_the_special_pool_can_not_be_a_control_of_a_grid_target_in_another_pool_but_is_a_candidate_of_its_own_pool_only():
    out = run([("t", "sgp", 50.0, 0.9, 1.0), ("s", "special", 50.0, 0.9, 0.0)])
    assert out.iloc[0]["control"] == ""


def test_the_control_columns_carry_the_e5_densities():
    out = run([("t", "sgp", 50.0, 0.9, 1.0), ("c", "sgp", 51.0, 0.9, 0.0)])
    assert out.iloc[0]["control_n_qso_density"] == 10.0 and out.iloc[0]["target_dens_r_lt_23"] == 5.0


def test_main_writes_the_table_and_run_info(tmp_path):
    bands, pools, e5 = tables([("t", "sgp", 50.0, 0.9, 1.0), ("c", "sgp", 51.0, 0.9, 0.0)])
    for name, df in (("bands", bands), ("pools", pools), ("e5", e5)):
        df.to_csv(tmp_path / f"{name}.csv", index=False)
    out = tmp_path / "out"
    assert C.main(["--ls-bands", str(tmp_path / "bands.csv"), "--pools", str(tmp_path / "pools.csv"), "--e5", str(tmp_path / "e5.csv"), "--out", str(out)]) == 0
    t = pd.read_csv(out / "controls_v1.csv", keep_default_na=False)
    assert list(t["control"]) == ["c"]
    assert json.loads((out / "run_info.json").read_text())["status"] == "ok"
