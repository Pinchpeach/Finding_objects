"""Which redshifts count as spectroscopic (2.62.30, Preprocess/spec_z.py, switch V2_SPEC_Z).

NED's redshift flag is technique (1 character) + method (2) + quality (1) (About NED, database guide;
benchmark/ned_pin_compare/ned_redshift_flags_about_ned.txt).  Before 2.62.30 a flag counted as photometric only if it
contained PHOT or PZ, which no NED flag does: PUN (photometric) was spectroscopic.  The default keeps that behaviour
until the 2.63.0 approval; these tests pin both the default and the corrected rule, and that the three users of the
rule (units.std_z_spec, subclass.spectroscopic_z, host_groups._redshift) agree.
"""

import importlib.util
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

V2 = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(V2 / "Preprocess"))
sys.path.insert(0, str(V2))
import spec_z  # noqa: E402
import units  # noqa: E402
import host_groups as hg  # noqa: E402

_s = importlib.util.spec_from_file_location("v2_subclass_spec_z_t", V2 / "Classifier" / "subclass.py")
subclass = importlib.util.module_from_spec(_s)
_s.loader.exec_module(subclass)

# NED codes of the About NED table and of the practical fields (cosmos: PUN 722, S1L 127, SLS 111, SUN 68, SST 44, PSE 19,
# UUN 17, S1L? 5, SUN? 3, PST 1)
SPECTROSCOPIC = ("SLS", "S1L", "SUN", "SST", "SSN", "SLS ")
NOT_SPECTROSCOPIC = ("PUN", "PSE", "PST", "PML", "UUN", "MOD", "MUN", "LMU", "IUN", "S1L?", "SUN?", "SLS?", "", None)


def test_options_parse_tokens_and_aliases_and_refuse_typos():
    assert spec_z.options("") == frozenset() and spec_z.options("legacy") == frozenset()
    assert spec_z.options("secure") == frozenset(spec_z.TOKENS)
    assert spec_z.options(" NED , warnings") == {"ned", "warnings"}
    with pytest.raises(ValueError, match="unknown"):
        spec_z.options("nde")


def test_unset_is_ned_warnings_since_2_64_and_empty_or_legacy_is_the_old_reading(monkeypatch):
    """2.64.0 (approved bundle): an unset V2_SPEC_Z means ``ned,warnings``; ``simbad`` stays out (SIMBAD's redshift quality is
    unverified); an empty value or ``legacy`` keeps the reading before 2.62.30."""
    monkeypatch.delenv("V2_SPEC_Z", raising=False)
    assert spec_z.options() == {"ned", "warnings"} and spec_z.DEFAULT == "ned,warnings"
    assert not spec_z.ned_spectroscopic("PUN") and spec_z.ned_spectroscopic("SLS")
    assert spec_z.row_spec_z({"sdss_dr18_spectroscopy__z": 0.5}) == (None, None)  # no zwarning: not a secure survey redshift
    assert spec_z.row_spec_z({"sdss_dr18_spectroscopy__z": 0.5, "sdss_dr18_spectroscopy__zwarning": 0}) == (0.5, "SDSS")
    for old in ("", "legacy"):
        monkeypatch.setenv("V2_SPEC_Z", old)
        assert spec_z.options() == frozenset() and spec_z.ned_spectroscopic("PUN")
        assert spec_z.row_spec_z({"sdss_dr18_spectroscopy__z": 0.5}) == (0.5, "SDSS")


def test_legacy_keeps_the_old_reading_of_ned_flags():
    """Before 2.62.30 (2.64.0: ``legacy``): everything spectroscopic unless the flag contains PHOT or PZ (so PUN, UUN, S1L? all count)."""
    for f in SPECTROSCOPIC + NOT_SPECTROSCOPIC:
        assert spec_z.ned_spectroscopic(f, frozenset()), f
    assert not spec_z.ned_spectroscopic("PHOT", frozenset())


def test_ned_token_reads_the_technique_letter_and_the_quality():
    """Technique S = SPEC; P = PHOT "a photometric redshift estimate", M MOD, L MULT, I INFD, U UNK; quality "?" =
    "an uncertain (questionable, tentative, noisy) value" -> not a secure spectroscopic redshift."""
    opts = frozenset({"ned"})
    for f in SPECTROSCOPIC:
        assert spec_z.ned_spectroscopic(f, opts), f
    for f in NOT_SPECTROSCOPIC:
        assert not spec_z.ned_spectroscopic(f, opts), f
    s = pd.Series(list(SPECTROSCOPIC) + list(NOT_SPECTROSCOPIC))
    assert spec_z.ned_spectroscopic_mask(s, opts).tolist() == [True] * len(SPECTROSCOPIC) + [False] * len(NOT_SPECTROSCOPIC)
    assert spec_z.ned_photometric("PUN") and spec_z.ned_photometric("pse") and not spec_z.ned_photometric("SLS")


def _table():
    """One row per case, with the raw columns the three users read."""
    nan = np.nan
    rows = [
        # name,           sdss z, zwarning, desi z, ZWARN, delChi2, lamost z, ned z, ned flag
        ("sdss_ok", 0.10, 0, nan, nan, nan, nan, 0.11, "SLS"),
        ("sdss_warned", 0.20, 4, 0.21, 0, 100.0, nan, nan, ""),  # falls through to DESI with warnings
        ("desi_warned", nan, nan, 0.30, 4, 100.0, nan, 0.31, "PUN"),  # nothing secure with ned+warnings
        ("desi_low_dchi2", nan, nan, 0.40, 0, 9.0, 0.41, nan, ""),  # ZWARN = 0 is enough (no DELTACHI2 cut; see spec_z.py)
        ("ned_spec", nan, nan, nan, nan, nan, nan, 0.50, "S1L"),
        ("ned_phot", nan, nan, nan, nan, nan, nan, 0.60, "PUN"),
        ("ned_uncertain", nan, nan, nan, nan, nan, nan, 0.70, "SUN?"),
        ("ned_unknown", nan, nan, nan, nan, nan, nan, 0.80, "UUN"),
        ("none", nan, nan, nan, nan, nan, nan, nan, ""),
    ]
    cols = ["name", "sdss_dr18_spectroscopy__z", "sdss_dr18_spectroscopy__zwarning", "desi_dr1_spectroscopy__z",
            "desi_dr1_spectroscopy__ZWARN", "desi_dr1_spectroscopy__delChi2", "lamost_dr_catalog__z", "ned__Redshift",
            "ned__Redshift Flag"]  # fmt: skip
    return pd.DataFrame(rows, columns=cols).set_index("name")


EXPECTED = {
    "": {"sdss_ok": 0.10, "sdss_warned": 0.20, "desi_warned": 0.30, "desi_low_dchi2": 0.40, "ned_spec": 0.50,
         "ned_phot": 0.60, "ned_uncertain": 0.70, "ned_unknown": 0.80, "none": None},
    "ned": {"sdss_ok": 0.10, "sdss_warned": 0.20, "desi_warned": 0.30, "desi_low_dchi2": 0.40, "ned_spec": 0.50,
            "ned_phot": None, "ned_uncertain": None, "ned_unknown": None, "none": None},
    "secure": {"sdss_ok": 0.10, "sdss_warned": 0.21, "desi_warned": None, "desi_low_dchi2": 0.40, "ned_spec": 0.50,
               "ned_phot": None, "ned_uncertain": None, "ned_unknown": None, "none": None},
}  # fmt: skip


@pytest.mark.parametrize("mode", ["", "ned", "secure"])
def test_units_subclass_and_host_groups_agree(mode, monkeypatch):
    monkeypatch.setenv("V2_SPEC_Z", mode)
    df = _table()
    h = units.harmonize(df.copy())
    want = EXPECTED[mode]
    got_units = {k: (None if pd.isna(v) else round(float(v), 6)) for k, v in h["std_z_spec"].items()}
    assert got_units == want
    for name, row in df.iterrows():
        r = row.to_dict()
        r.update(std_z_spec=h.loc[name, "std_z_spec"])  # subclass sees the harmonised table
        z = subclass.spectroscopic_z(r)
        assert (None if z is None else round(z, 6)) == want[name], (mode, name, z)
        hz = hg._redshift(r)
        if mode == "secure":
            assert (None if hz is None else round(hz, 6)) == want[name], (mode, name, hz)
    # sources
    if mode == "secure":
        assert h.loc["sdss_warned", "std_z_spec_source"] == "DESI" and h.loc["desi_low_dchi2", "std_z_spec_source"] == "DESI"


def test_host_groups_default_is_unchanged_and_simbad_only_leaves_with_its_token(monkeypatch):
    row = {"ned__Redshift": 0.6, "ned__Redshift Flag": "PUN", "simbad__rvz_redshift": 0.9}
    monkeypatch.setenv("V2_SPEC_Z", "")
    assert hg._redshift(row) == 0.6  # before 2.62.30: the first value of Z_COLUMNS, whatever its method
    monkeypatch.setenv("V2_SPEC_Z", "ned")
    assert hg._redshift(row) == 0.9  # the photometric NED value is out; SIMBAD (method unknown) still in
    monkeypatch.setenv("V2_SPEC_Z", "secure")
    assert hg._redshift(row) is None
    assert hg._redshift({"simbad__rvz_redshift": 0.9}) is None


def test_the_run_record_names_the_switch(monkeypatch):
    sys.path.insert(0, str(V2 / "benchmark"))
    import run_info

    env = dict(__import__("os").environ, V2_SPEC_Z="ned,warnings")
    assert run_info.effective_switches(env)["SPEC_Z"] == ["ned", "warnings"]
    env["V2_SPEC_Z"] = ""
    assert run_info.effective_switches(env)["SPEC_Z"] == []


def test_an_inherited_survey_redshift_brings_its_warning_under_the_warnings_correction(monkeypatch):
    """host_groups._inherit gives a host the SDSS / DESI redshift of its nucleus or identity entry (before subclass runs).
    With ``warnings`` the redshift is judged by its warning columns, so they come from the same member row; without it
    nothing else is copied (the default output is unchanged)."""
    def table():
        return pd.DataFrame(
            {
                "object_id": ["H", "N1", "N2"],
                "parent_object_id": [None, "H", "H"],
                "component_role": ["host", "nucleus", "identity"],
                "sdss_dr18_spectroscopy__z": [np.nan, 0.05, 0.07],
                "sdss_dr18_spectroscopy__zwarning": [np.nan, 0.0, 4.0],
                "desi_dr1_spectroscopy__z": [np.nan, np.nan, 0.06],
                "desi_dr1_spectroscopy__ZWARN": [np.nan, np.nan, 0.0],
                "desi_dr1_spectroscopy__delChi2": [np.nan, np.nan, 300.0],
            }
        )

    monkeypatch.setenv("V2_SPEC_Z", "")
    out = table()
    hg._inherit(out)
    assert out.loc[0, "sdss_dr18_spectroscopy__z"] == 0.05 and pd.isna(out.loc[0, "sdss_dr18_spectroscopy__zwarning"])
    monkeypatch.setenv("V2_SPEC_Z", "warnings")
    out = table()
    hg._inherit(out)
    assert out.loc[0, "sdss_dr18_spectroscopy__z"] == 0.05 and out.loc[0, "sdss_dr18_spectroscopy__zwarning"] == 0.0
    assert out.loc[0, "desi_dr1_spectroscopy__ZWARN"] == 0.0
    assert spec_z.row_spec_z(out.loc[0].to_dict(), frozenset({"warnings"})) == (0.05, "SDSS")
