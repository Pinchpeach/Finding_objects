"""``V2_DUST=irsa`` (task "노", 2.62.32): the IRSA dust collector, the optional-collector rule of the controller, Stage 1 skipping its file, ``std_ebv`` as the last source and ``std_ebv_source``.
Off by default: nothing is requested, no column is added, the output is the one of the version before."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

V2 = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(V2 / "Get_data"))
sys.path.insert(0, str(V2 / "Preprocess"))


def _load(rel: str, name: str):
    s = importlib.util.spec_from_file_location(name, V2 / rel)
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


ID = _load("Get_data/irsa_dust.py", "irsa_dust_t")
DUST = _load("Preprocess/dust.py", "dust_t")
UNITS = _load("Preprocess/units.py", "units_dust_t")
CTL = _load("Get_data/controller.py", "controller_dust_t")
S1 = _load("Preprocess/01_source_association.py", "s1_dust_t")

ANSWER = """<?xml version="1.0"?>
<results status="ok">
  <input><objname> 188.415500 9.175100 equ J2000 </objname><regSize> 2.0 deg </regSize></input>
  <result>
    <desc> E(B-V) Reddening </desc>
    <statistics>
      <refPixelValueSandF> 0.0178 (mag) </refPixelValueSandF>
      <refPixelValueSFD> 0.0207 (mag) </refPixelValueSFD>
      <meanValueSFD> 0.0206 (mag) </meanValueSFD>
      <stdSFD> 0.0003 (mag) </stdSFD>
    </statistics>
  </result>
  <result>
    <desc> 100 Micron Emission </desc>
    <statistics><refPixelValue> 0.9946 (MJy/sr) </refPixelValue></statistics>
  </result>
</results>"""


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    monkeypatch.delenv("V2_DUST", raising=False)
    monkeypatch.delenv("V2_SKIP_COLLECTORS", raising=False)


class _Reply:
    def __init__(self, text):
        self.text = text

    def raise_for_status(self):
        pass


def test_parse_reads_the_sfd_value_of_the_reference_pixel_and_refuses_an_error_answer():
    v = ID.parse(ANSWER)
    assert v == {"ebv_sfd": 0.0207, "ebv_sandf": 0.0178, "ebv_sfd_mean": 0.0206, "ebv_sfd_std": 0.0003}
    with pytest.raises(ValueError, match="Invalid image size"):
        ID.parse('<results status="error"><message>ERROR: Invalid image size [0.2]</message></results>')
    with pytest.raises(ValueError, match="no E\\(B-V\\) result"):
        ID.parse('<results status="ok"><result><desc>Dust Temperature</desc></result></results>')
    with pytest.raises(ValueError, match="refPixelValueSFD"):
        ID.parse('<results status="ok"><result><desc>E(B-V) Reddening</desc><statistics><meanValueSFD>0.02 (mag)</meanValueSFD></statistics></result></results>')


def test_one_request_per_cone_and_the_row_sits_at_the_query_centre(monkeypatch):
    calls = []
    monkeypatch.setattr(ID.requests, "get", lambda url, params, timeout: calls.append(params) or _Reply(ANSWER))
    df = ID.fetch(188.4155, 9.1751, 2.0)
    assert len(calls) == 1 and calls[0]["locstr"] == "188.415500 9.175100 equ j2000" and float(calls[0]["regSize"]) == ID.REG_SIZE_DEG >= 2.0  # the service's smallest box
    assert len(df) == 1 and list(df.columns[:5]) == ["catalog", "catalog_object_id", "object_name", "ra", "dec"]
    r = df.iloc[0]
    assert (r.ra, r.dec, r.ebv_sfd, r.ebv_sandf, r.cone_radius_arcmin) == (188.4155, 9.1751, 0.0207, 0.0178, 2.0)


def test_a_failed_request_raises_after_two_attempts_so_the_controller_remembers_it(monkeypatch):
    calls = []
    monkeypatch.setattr(ID.time, "sleep", lambda s: None)
    monkeypatch.setattr(ID.requests, "get", lambda url, params, timeout: calls.append(1) or _Reply('<results status="error"><message>down</message></results>'))
    with pytest.raises(RuntimeError, match="failed twice"):
        ID.fetch(10.0, 20.0, 2.0)
    assert len(calls) == 2


def test_the_switch_is_off_by_default_and_a_typo_is_refused(monkeypatch):
    assert DUST.options() == frozenset() and not DUST.irsa_on()
    assert CTL.optional_collectors() == [] and CTL.collectors_to_run() == list(CTL.COLLECTORS)  # the default list is untouched
    monkeypatch.setenv("V2_DUST", "irsa")
    assert DUST.irsa_on() and CTL.optional_collectors() == ["irsa_dust"]
    assert CTL.collectors_to_run() == [*CTL.COLLECTORS, "irsa_dust"]
    monkeypatch.setenv("V2_SKIP_COLLECTORS", "irsa_dust")  # skippable by name, like any collector
    assert "irsa_dust" not in CTL.collectors_to_run()
    monkeypatch.setenv("V2_SKIP_COLLECTORS", "blind")  # the dust value is no classification answer: the blind runs keep it
    assert "irsa_dust" in CTL.collectors_to_run() and "ned" not in CTL.collectors_to_run()
    monkeypatch.setenv("V2_DUST", "irsa,typo")
    with pytest.raises(ValueError, match="typo"):
        DUST.options()
    with pytest.raises(ValueError, match="typo"):
        CTL.optional_collectors()


def test_the_collector_has_the_interface_the_controller_loads():
    mod = CTL._load_collector("irsa_dust")  # fetch() and save() are checked by the loader
    assert mod.CATALOG == "IRSA DUST" and mod.BUDGET_S <= 60


def test_stage_1_does_not_read_the_dust_file_as_a_detection(tmp_path):
    pd.DataFrame([{"catalog": "AllWISE", "catalog_object_id": "w1", "ra": 10.0, "dec": 20.0}]).to_csv(tmp_path / "allwise_x.csv", index=False)
    pd.DataFrame([{"catalog": "IRSA DUST", "catalog_object_id": "d1", "ra": 10.0, "dec": 20.0, "ebv_sfd": 0.02}]).to_csv(tmp_path / "irsa_dust_x.csv", index=False)
    rows, skipped = S1.load(tmp_path)
    assert [r["catalog"] for r in rows] == ["AllWISE"] and skipped == 0


def test_cone_value_is_the_first_valid_number_and_nan_without_a_file(tmp_path):
    assert np.isnan(DUST.cone_value(tmp_path))
    (tmp_path / "irsa_dust_a.csv").write_text("catalog,ebv_sfd\nIRSA DUST,\n")  # no number
    assert np.isnan(DUST.cone_value(tmp_path))
    (tmp_path / "irsa_dust_b.csv").write_text("catalog,ebv_sfd\nIRSA DUST,0.0207\n")
    assert DUST.cone_value(tmp_path) == 0.0207
    (tmp_path / "irsa_dust_a.csv").write_text("catalog,ebv_sfd\nIRSA DUST,-1\n")  # a negative value is no reddening
    assert DUST.cone_value(tmp_path) == 0.0207


def _frame(with_dust):
    ls = "desi_legacy_surveys_dr10__mw_transmission_g"
    ex = {"galex_ais__E(B-V)": [np.nan, 0.07, np.nan, np.nan]}
    d = pd.DataFrame({ls: [10 ** (-0.4 * 3.214 * 0.04), np.nan, np.nan, 2.0], **ex})  # row 3: a transmission above 1 is not a measurement
    if with_dust:
        d["irsa_dust__ebv_sfd"] = 0.0207
    return d


def test_std_ebv_takes_the_dust_value_last_and_says_where_every_value_came_from():
    off = UNITS.harmonize(_frame(False))
    assert "std_ebv_source" not in off and off.std_ebv.round(4).tolist()[:2] == [0.04, 0.07] and off.std_ebv.isna().tolist() == [False, False, True, True]
    on = UNITS.harmonize(_frame(True))
    assert on.std_ebv.round(4).tolist() == [0.04, 0.07, 0.0207, 0.0207]  # the object's own LS / GALEX value first, the cone value last
    assert on.std_ebv_source.tolist() == ["LS mw_transmission_g (SFD98)", "GALEX E(B-V) (SFD98)", "IRSA DUST SFD98 at the cone centre", "IRSA DUST SFD98 at the cone centre"]
    # where the dust value is missing (the request failed), the objects without another source stay empty and say so
    d = _frame(True)
    d["irsa_dust__ebv_sfd"] = np.nan
    n = UNITS.harmonize(d)
    assert n.std_ebv.isna().tolist() == [False, False, True, True] and n.std_ebv_source.tolist()[2:] == ["", ""]
    # the values the objects had without the switch are unchanged
    assert on.std_ebv.iloc[:2].tolist() == off.std_ebv.iloc[:2].tolist()


def test_the_dust_value_is_reused_only_at_the_same_centre(tmp_path, monkeypatch):
    """Codex review of 2.62.32: the value is measured AT the cone centre, so a cached 10' cone must not answer a 1' cone 8' away (more than
    the 6.1' resolution of the SFD map) with its own centre's value; the same centre at another radius is fine.  ``CACHE_SAME_CENTRE``
    of the collector, read by the controller, asks ``archive_cache.get`` for that; other collectors keep the containing-cone rule."""
    AC = _load("Get_data/archive_cache.py", "archive_cache_dust_t")
    monkeypatch.setenv("V2_CACHE_DIR", str(tmp_path / "c"))
    monkeypatch.delenv("V2_CACHE", raising=False)
    src = V2 / "Get_data" / "irsa_dust.py"
    row = pd.DataFrame({"catalog": ["IRSA DUST"], "catalog_object_id": ["x"], "object_name": ["x"], "ra": [150.0], "dec": [2.0], "ebv_sfd": [0.02]})
    AC.put("irsa_dust", src, 150.0, 2.0, 10.0, row)
    offset = (150.0, 2.0 + 8.0 / 60.0, 1.0)
    assert AC.get("irsa_dust", src, *offset, same_centre=True) is None  # asked again
    # the containing-cone rule answers the offset cone either way: an empty table (no dust value) without a margin, the other centre's
    # value with the 1e4' margin the collector had: both wrong for a value measured at the centre
    assert len(AC.get("irsa_dust", src, *offset)) == 0
    assert len(AC.get("irsa_dust", src, *offset, 1.0e4)) == 1
    same = AC.get("irsa_dust", src, 150.0, 2.0, 2.0, same_centre=True)
    assert same is not None and float(same.ebv_sfd.iloc[0]) == 0.02
    assert ID.CACHE_SAME_CENTRE is True and not hasattr(ID, "CACHE_FILTER_MARGIN_ARCMIN")
    assert "same_centre=bool(getattr(module, \"CACHE_SAME_CENTRE\", False))" in (V2 / "Get_data" / "controller.py").read_text(encoding="utf-8")
