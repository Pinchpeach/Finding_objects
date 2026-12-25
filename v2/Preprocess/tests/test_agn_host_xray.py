"""The optional X-ray reading of a GALAXY label (V2_AGN_HOST=xray, agn_host.py)."""

import importlib.util
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

_s = importlib.util.spec_from_file_location("t_agn_host_xray", Path(__file__).resolve().parents[1] / "agn_host.py")
AH = importlib.util.module_from_spec(_s)
_s.loader.exec_module(AH)
WISE = {"rule_id": "WISE-AGN-001", "class": "EXTRAGALACTIC"}


def ratio(v):
    return {"rule_id": "XRAY-001", "class": "FEATURE:xray_log_fx_fo", "value": v}


def read(labels, r, items, types=None):
    df = pd.DataFrame({AH.LS_TYPE: types or ["SER"] * len(labels), AH.LS_R: r})
    return AH.secondary(df, labels, items)


@pytest.mark.parametrize("value", [None, "", " , "])
def test_off_by_default(monkeypatch, value):
    monkeypatch.delenv(AH.ENV, raising=False)
    if value is not None:
        monkeypatch.setenv(AH.ENV, value)
    assert read(["GALAXY"], [20.0], [[ratio(0.5)]]) == ([""], [""])


def test_a_typo_stops_the_run(monkeypatch):
    monkeypatch.setenv(AH.ENV, "x-ray")
    with pytest.raises(ValueError, match="x-ray"):
        read(["GALAXY"], [20.0], [[]])


def test_limits(monkeypatch):
    monkeypatch.setenv(AH.ENV, "xray")
    detected = {"rule_id": "XRAY-001", "class": "FEATURE:xray_detected", "value": 1.0}
    items = [[detected, ratio(-1.0)], [detected, ratio(-1.001)], [detected], [ratio(0.0)], [ratio(0.0)], [ratio(0.0)]]
    sec, why = read(["GALAXY"] * 6, [21.99, 20.0, 20.0, 22.0, np.nan, 20.0], items)
    assert sec == ["QSO", "", "", "", "", "QSO"] and why == [AH.GALAXY_XRAY_AGN if s else "" for s in sec]


def test_only_a_galaxy_label_gets_it_and_the_older_readings_stay(monkeypatch):
    labels, items = ["QSO", "QSO", "STAR", "UNKNOWN", "GALAXY"], [[ratio(0.0)]] * 4 + [[ratio(0.0), WISE]]
    types = ["SER", "PSF", "PSF", "SER", "SER"]
    before = read(labels, [20.0] * 5, items, types)
    monkeypatch.setenv(AH.ENV, "xray")
    assert read(labels, [20.0] * 5, items, types) == before == (["GALAXY", "", "", "", "QSO"], [AH.QSO_RESOLVED_HOST, "", "", "", AH.GALAXY_WISE_AGN])


def test_without_legacy_surveys_r_there_is_no_xray_reading(monkeypatch):
    monkeypatch.setenv(AH.ENV, "xray")
    assert AH.secondary(pd.DataFrame({"x": [1]}), ["GALAXY"], [[ratio(0.0)]]) == ([""], [""])
