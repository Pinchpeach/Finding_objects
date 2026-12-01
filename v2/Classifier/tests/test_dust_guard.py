"""``V2_DUST_GUARD`` (task "mo", 2026-12-01): protections of the SFD column of a star.  Empty = the behaviour before; the constants are the ones chosen on the calibration half
(``benchmark/dust_guard/results/cal/selected.json``)."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

V2 = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(V2 / "Classifier"))
sys.path.insert(0, str(V2))
_spec = importlib.util.spec_from_file_location("subclass_dg_t", V2 / "Classifier" / "subclass.py")
SC = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(SC)

PLANE = {"ra": 283.789, "dec": -2.112, "std_ebv": 2.1167, "gaia_dr3__bp_rp": 2.67}  # b ~ -2 deg, no parallax
NEAR = {**PLANE, "gaia_dr3__parallax": 2.0, "gaia_dr3__parallax_error": 0.1}  # 500 pc, S/N 20


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    monkeypatch.delenv("V2_DUST_GUARD", raising=False)


def test_empty_is_the_old_behaviour_and_a_typo_is_refused(monkeypatch):
    assert SC._sfd_ebv_in_front(PLANE) == PLANE["std_ebv"] * SC._dust_fraction(PLANE) == PLANE["std_ebv"]  # no parallax: the full column
    assert SC._bprp0(PLANE)[1] == "SFD E(B-V) x 1.339 (part in front of the star)"
    monkeypatch.setenv("V2_DUST_GUARD", "scale,cap,typo")
    with pytest.raises(ValueError, match="typo"):
        SC._sfd_ebv_in_front(PLANE)


def test_scale_and_cap(monkeypatch):
    monkeypatch.setenv("V2_DUST_GUARD", "scale")
    assert SC._sfd_ebv_in_front(PLANE) == pytest.approx(PLANE["std_ebv"] * SC.DUST_SCALE)
    monkeypatch.setenv("V2_DUST_GUARD", "cap")
    assert SC._sfd_ebv_in_front(PLANE) == SC.DUST_CAP  # 2.1167 > 2.0
    assert SC._sfd_ebv_in_front({**PLANE, "std_ebv": 0.5}) == 0.5
    monkeypatch.setenv("V2_DUST_GUARD", "scale,cap")
    assert SC._sfd_ebv_in_front({**PLANE, "std_ebv": 10.0}) == SC.DUST_CAP  # the cap acts on the scaled value
    near_default = SC._dust_fraction(NEAR)
    assert near_default < 1.0 and SC._sfd_ebv_in_front(NEAR) == pytest.approx(min(PLANE["std_ebv"] * near_default * SC.DUST_SCALE, SC.DUST_CAP))  # a star with a distance keeps the part in front


def test_nodist_lowb_leaves_a_star_with_a_distance_and_a_star_at_high_latitude(monkeypatch):
    monkeypatch.setenv("V2_DUST_GUARD", "nodist_lowb")
    assert SC._sfd_ebv_in_front(PLANE) is None and SC._bprp0(PLANE) == (2.67, "not dereddened")  # the giant-star guard of axes/physical.py reads exactly this string
    assert SC._sfd_ebv_in_front(NEAR) == pytest.approx(PLANE["std_ebv"] * SC._dust_fraction(NEAR))
    high = {"ra": 150.12, "dec": 2.21, "std_ebv": 0.02, "gaia_dr3__bp_rp": 1.0}  # COSMOS, b ~ 42 deg
    assert SC._sfd_ebv_in_front(high) == 0.02


def test_sequence_drops_a_correction_that_leaves_the_stellar_sequence(monkeypatch):
    monkeypatch.setenv("V2_DUST_GUARD", "sequence")
    off = SC._bprp0(PLANE)  # 2.67 - 1.339 * 2.1167 = -0.164: inside the sequence (-0.27), kept
    assert off[1].startswith("SFD")
    over = {**PLANE, "gaia_dr3__bp_rp": 1.0}  # 1.0 - 2.83 = -1.83: outside
    assert SC._bprp0(over) == (1.0, "not dereddened")
    monkeypatch.delenv("V2_DUST_GUARD")
    assert SC._bprp0(over)[0] == pytest.approx(1.0 - 1.339 * 2.1167)  # without the token it is applied as before


def test_the_constants_are_the_ones_chosen_on_the_calibration_half():
    sel = json.loads((V2 / "benchmark" / "dust_guard" / "results" / "cal" / "selected.json").read_text())
    assert SC.DUST_SCALE == sel["scale"] and SC.DUST_CAP == sel["cap"] and sel["b0"] == 0.0  # the drop of a star without a distance was not chosen (rule S3)


def test_sequence_drops_the_sfd_correction_for_the_magnitude_too(monkeypatch):
    """Codex review of 2.64.3: where ``sequence`` drops the SFD correction of the colour, ``_ag`` must drop it as well, or ``cmd_position`` pairs an uncorrected colour with
    a corrected absolute magnitude (the example of the review: 5 kpc star, BP-RP 1, std_ebv 10 -> 6.09 mag above the main sequence, class III, instead of 0.61, class V)."""
    far = {"ra": 283.789, "dec": -2.112, "std_ebv": 10.0, "gaia_dr3__bp_rp": 1.0, "gaia_dr3__phot_g_mean_mag": 18.5,
           "gaia_dr3__parallax": 0.2, "gaia_dr3__parallax_error": 0.01}  # fmt: skip
    assert SC._ag(far) > 5.0 and SC._bprp0(far)[1].startswith("SFD")  # empty: the old behaviour (colour and magnitude both corrected)
    monkeypatch.setenv("V2_DUST_GUARD", "scale,cap,sequence")
    assert SC._bprp0(far) == (1.0, "not dereddened")
    assert SC._ag(far) == 0.0
    mg, dm, bprp0 = SC.cmd_position(far)
    assert bprp0 == 1.0 and dm == pytest.approx(-0.61, abs=0.02)  # 0.61 mag above (brighter than) the dwarf sequence
    assert SC.star_luminosity_class(far)[0] == "V"
    # a colour from GSP-Phot is not the SFD colour: the guard does not touch the magnitude then
    gsp = {**far, "gaia_dr3__ebpminrp_gspphot": 0.3}
    assert SC._ag(gsp) > 0.0
    # where the corrected colour stays on the sequence, both keep the correction
    ok = {**far, "std_ebv": 0.2}
    assert SC._ag(ok) > 0.0 and SC._bprp0(ok)[1].startswith("SFD")
