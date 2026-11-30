"""Archive requests: pacing and coordinate text (2.33.0)."""

import sys
from pathlib import Path

import pytest

GET_DATA = Path(__file__).resolve().parents[2] / "Get_data"
sys.path.insert(0, str(GET_DATA))
import throttle  # noqa: E402


def test_every_request_pauses_once(monkeypatch):
    requests = pytest.importorskip("requests")
    slept = []
    monkeypatch.setattr(throttle.time, "sleep", slept.append)
    throttle.install()
    throttle.install()  # idempotent: one wrapper, one pause per request

    class Offline(requests.adapters.BaseAdapter):
        def send(self, request, **kw):
            r = requests.Response()
            r.status_code, r.url, r._content = 200, request.url, b"ok"
            return r

        def close(self):
            pass

    s = requests.Session()
    s.mount("https://", Offline())
    assert s.get("https://a.example/x").text == "ok" and s.get("https://b.example/y").text == "ok"
    assert len(slept) == 2 and all(throttle.MIN_PAUSE_S <= x <= throttle.MAX_PAUSE_S for x in slept)


def test_nested_layers_pause_once(monkeypatch):
    slept = []
    monkeypatch.setattr(throttle.time, "sleep", slept.append)
    inner = throttle._paced(lambda: "sent")
    outer = throttle._paced(lambda: inner())
    assert outer() == "sent"
    assert len(slept) == 1


def _load(name):
    import importlib.util

    spec = importlib.util.spec_from_file_location(f"t_{name}", GET_DATA / f"{name}.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


@pytest.mark.parametrize(
    "ra,dec,ra_hours,dec_deg",
    [(20.0, 0.0, 1.3333, 0.0), (0.0, 10.0, 0.0, 10.0), (245.0, 43.0, 16.3333, 43.0)],
)
def test_ned_centre_is_fixed_point(monkeypatch, ra, dec, ra_hours, dec_deg):
    pytest.importorskip("astroquery")
    from astroquery.query import BaseQuery
    import astropy.units as u
    from astropy.coordinates import SkyCoord

    seen = {}

    def fake(self, method, url, params=None, **kw):
        seen.update(params)
        raise RuntimeError("no network")

    monkeypatch.setattr(BaseQuery, "_request", fake)
    with pytest.raises(RuntimeError):
        _load("ned")._ned().query_region(SkyCoord(ra * u.deg, dec * u.deg), radius=2 * u.arcmin)
    # Field RA 20, Dec 0 was sent as lat=4.847e-07, which NED read as Dec +4.85.  astroquery <= 0.4.11 sends lon / lat
    # (hours, degrees); 0.4.12 (NED N36.1 API) sends LON / LAT with a unit letter (1.33333376h, 4.8e-07d).
    lon, lat = (seen["lon"], seen["lat"]) if "lon" in seen else (seen["LON"], seen["LAT"])
    assert "e" not in lon.lower() and "e" not in lat.lower()
    assert float(lon.rstrip("h")) == pytest.approx(ra_hours, abs=1e-4)
    assert float(lat.rstrip("d")) == pytest.approx(dec_deg, abs=1e-4)


def test_ned_fixed_point_keeps_the_unit_letter():
    ned = _load("ned")
    assert ned._fixed_point("4.8e-07d", 8) == "0.00000048d" and ned._fixed_point("1.33333376h", 9) == "1.333333760h"
    assert ned._fixed_point(4.847e-07, 8) == "0.00000048" and ned._fixed_point("-1e-06", 8) == "-0.00000100"


def test_sdss_rectangle_keeps_full_precision():
    pytest.importorskip("astroquery")
    import _catalog_utils as cu

    sql = cu._sdss()._rectangle_sql(245.0667, 43.0, 0.18, height=0.13)
    assert "244.97670000" in sql and "245.15670000" in sql  # astroquery wrote 244.977 / 245.157
    wrapped = cu._sdss()._rectangle_sql(359.95, -0.0667, 0.2, height=0.1333)
    assert "(p.ra >= 359.85000000) OR (p.ra <= 0.05000000)" in wrapped
    assert "-0.00005000" in wrapped and "e-" not in wrapped



def test_ned_n36_columns_get_the_legacy_names():
    """astroquery 0.4.12 (NED N36.1 API) answers with Dec, Phys Type, Redshift (z), z flag, cz and a count column named Redshift."""
    import pandas as pd

    ned = _load("ned")
    new = pd.DataFrame({"No.": [1], "Object Name": ["NGC 4522"], "RA": [188.4153], "Dec": [9.1744], "Redshift (z)": [0.00778], "cz": [2332.0],
                        "z flag": [""], "Phys Type": ["G"], "Reference": [120], "Redshift": [14], "EM Region": ["Radio"]})  # fmt: skip
    old = ned.legacy_columns(new)
    assert {"DEC", "Type", "Redshift", "Redshift Flag", "Velocity", "References", "Redshift Points", "EM Region"} <= set(old.columns)
    assert old.loc[0, "Redshift"] == 0.00778 and old.loc[0, "Redshift Points"] == 14 and old.loc[0, "Type"] == "G"
    legacy = pd.DataFrame({"Object Name": ["x"], "RA": [1.0], "DEC": [2.0], "Redshift": [0.1]})
    assert ned.legacy_columns(legacy) is legacy


def test_ned_n36_band_only_detections_get_the_legacy_band_type():
    """Probe round 3: an empty N36.1 Phys Type with EM Region "IR" was legacy "IrS"; "IR,Vis" was "VisS"; a physical type is kept."""
    import pandas as pd

    ned = _load("ned")
    new = pd.DataFrame({"Object Name": list("abcdef"), "RA": [1.0] * 6, "Dec": [2.0] * 6, "Phys Type": ["", None, "", "G", "", ""],
                        "EM Region": ["IR", "IR,Vis", "IR,UV", "IR,Vis", "X-ray", ""]})  # fmt: skip
    out = ned.legacy_columns(new)
    assert out["Type"].tolist() == ["IrS", "VisS", "UvS", "G", "XrayS", ""]
    raw = out["Phys Type"].tolist()  # N36.1's own value kept beside the rebuilt one
    assert raw[0] == "" and pd.isna(raw[1]) and raw[2:] == ["", "G", "", ""]
