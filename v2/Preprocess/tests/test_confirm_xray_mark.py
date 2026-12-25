"""The one-time check of the X-ray AGN mark (benchmark/cosmos_xray_agn/confirm_xray_mark.py)."""

import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

pytest.importorskip("astropy")
DIR = Path(__file__).resolve().parents[2] / "benchmark" / "cosmos_xray_agn"
_s = importlib.util.spec_from_file_location("confirm_xray_mark", DIR / "confirm_xray_mark.py")
C = importlib.util.module_from_spec(_s)
sys.modules["confirm_xray_mark"] = C
_s.loader.exec_module(C)


def test_judge_at_its_limits():
    assert C.judge(28, 34, 38) == {"V": True, "R": True, "verdict": "pass"}  # the development fields
    assert C.judge(27, 34, 38)["verdict"] == "fail"
    assert C.judge(20, 20, 25)["verdict"] == "pass" and C.judge(20, 20, 26)["verdict"] == "not judged"  # known share 80 %
    assert C.judge(19, 19, 19)["verdict"] == "not judged"  # fewer than 20
    assert C.judge(0, 0, 0) == {"V": False, "R": False, "verdict": "not judged"}


def objects():
    n = 9
    o = pd.DataFrame({"field": ["f1"] * 5 + ["f2"] * 4, "primary_class": ["GALAXY"] * 7 + ["QSO", "STAR"], "log_fx_fo": [-1.0, 0.5, 0.1, -1.01, -1.5, np.nan, 0.2, 0.3, 0.3],
                      "lx": [3e42, 2.9e42, np.nan, 1e44, 1e41, 5e43, 3.31e42, 1e45, 1e44], "secondary_class": ["QSO", None, None, None, "QSO", None, None, "GALAXY", "QSO"],
                      "xray": ["TYPE1", "TYPE2", "", "TYPE2", "", "", "TYPE1", "TYPE1", ""], "z": 0.5, "std_mag__ls_r": 21.0})
    o["A"] = o.xray.eq("TYPE1")
    o["B"] = o.A | (np.arange(n) == 1) | (np.arange(n) == 5)
    return o


def test_mark_is_a_galaxy_label_at_or_above_the_limit():
    assert list(objects().index[C.mark(objects())]) == [0, 1, 2, 6]


def test_metrics_counts():
    m = C.metrics(objects())
    d = m["descriptive"]
    kn = lambda r: (r["k"], r["n"])  # noqa: E731
    assert (m["objects"], m["galaxies"], m["marked"]) == (9, 7, 4) and kn(m["agn_luminosity"]) == (2, 3) and m["rules"]["verdict"] == "not judged"
    assert kn(d["unknown_counted_wrong"]) == (2, 4) and kn(d["agn_luminosity_0.5-8keV_limit"]) == (0, 3) and kn(d["ratio_below_limit"]) == (1, 2)
    assert d["wise_mark"]["marked"] == 2 and d["wise_mark"]["also_xray"] == 1 and kn(d["wise_mark"]["agn_luminosity"]) == (1, 2)
    r = d["recovered_among_galaxy_labels"]
    assert kn(r["A"]) == (2, 2) and kn(r["B"]) == (3, 4) and kn(r["broad line without X-ray type 1"]) == (1, 2)
    assert d["xray_types"] == {"TYPE1": 2, "TYPE2": 1, "none": 1} and d["by_field"] == {"f1": [1, 2, 3], "f2": [1, 1, 1]}


def test_marks_without_a_luminosity_count_against_the_validity_and_not_against_the_rate():
    o = pd.concat([objects()] * 10, ignore_index=True)
    assert C.metrics(o)["rules"] == {"V": False, "R": False, "verdict": "not judged"}  # 30 of 40 known
    o.loc[o.lx.isna() & (o.index >= 27), "lx"] = 1e44
    m = C.metrics(o)
    assert (m["agn_luminosity"]["k"], m["agn_luminosity"]["n"]) == (27, 37) and m["rules"] == {"V": True, "R": False, "verdict": "fail"}


def test_the_strict_luminosity_is_the_literature_limit_in_our_band():
    g = lambda e: e**0.2  # energy flux of a photon-index 1.8 power law up to a constant  # noqa: E731
    assert C.STRICT_LX == pytest.approx(3e42 * (g(10) - g(0.5)) / (g(8) - g(0.5)), rel=2e-3)


def test_confirmation_stays_closed(tmp_path):
    lock, out = tmp_path / "lock.json", tmp_path / "out"
    have = {"prereg": "1", "tool": "2"}
    assert C.closed(lock, have, [], "yes", out) == ["no lock file"]
    lock.write_text(json.dumps({"sha256": have}))
    assert C.closed(lock, have, [], "yes", out) == []
    assert C.closed(lock, have | {"tool": "3"}, [], "yes", out) == ["tool differs from the lock"]
    assert C.closed(lock, {"prereg": "1"}, [], "yes", out) == ["tool differs from the lock"]  # a locked file that is no longer checked
    assert C.closed(lock, have, ["a.py"], "yes", out) == ["a.py is not committed"]
    assert C.closed(lock, have, [], "  ", out) == ["no --approval note"]
    out.mkdir()
    assert C.closed(lock, have, [], "yes", out) == ["already scored"]


def test_the_confirmation_uses_the_seventeen_fields_that_were_not_used_in_development():
    c = C.B.field_centres("confirm")
    assert list(c) == [f"deep_cosmos_{i}" for i in range(10, 27)] and not set(c) & set(C.B.field_centres("dev"))
