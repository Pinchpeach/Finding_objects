"""benchmark/lowlat_qso/mask_r_cosmos.py: what the r mask writes, and the counts of the comparison (small made-up tables, no archive)."""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "benchmark" / "lowlat_qso"))
import mask_r_cosmos as M  # noqa: E402

LS = {"ra": "150.1234567890123", "flux_g": "1.5", "flux_r": "2.5", "flux_ivar_r": "9.0", "nobs_r": "3", "fiberflux_r": "2.0", "fracflux_r": "0.1", "mw_transmission_r": "0.95", "shape_r": "0.4"}
PS1 = {**dict.fromkeys(M.PS1_MAGS, "20.5"), **dict.fromkeys(M.PS1_COUNTS, "7"), "gMeanPSFMag": "21.0", "raMean": "150.10"}
SDSS = {**dict.fromkeys(M.SDSS_R, "20.4"), "psfMag_g": "21.1", "rerun": "301"}


def raw(tmp_path):
    for name, row in (("desi_legacy", LS), ("panstarrs1", PS1), ("sdss_dr18", SDSS)):
        pd.DataFrame([row, row]).to_csv(tmp_path / f"{name}_ra1_dec1_r6arcmin.csv", index=False)
    return tmp_path


def read(d, name):
    return pd.read_csv(d / f"{name}_ra1_dec1_r6arcmin.csv", dtype=str, keep_default_na=False).iloc[1].to_dict()


def test_mask_m1_takes_only_the_legacy_r(tmp_path):
    d = raw(tmp_path)
    M.apply_mask(d, "m1")
    x = read(d, "desi_legacy")
    assert {k: x[k] for k in M.RMC.R_ONLY_MASK} == dict.fromkeys(M.RMC.R_ONLY_MASK, "0.0")
    assert {k: v for k, v in x.items() if k not in M.RMC.R_ONLY_MASK} == {k: v for k, v in LS.items() if k not in M.RMC.R_ONLY_MASK}  # digits kept as they were
    assert read(d, "panstarrs1") == PS1 and read(d, "sdss_dr18") == SDSS


def test_mask_m2_also_takes_the_r_of_the_other_surveys_with_their_missing_value_codes(tmp_path):
    d = raw(tmp_path)
    M.apply_mask(d, "m2")
    assert float(read(d, "desi_legacy")["flux_r"]) == 0
    p, s = read(d, "panstarrs1"), read(d, "sdss_dr18")
    assert {p[c] for c in M.PS1_MAGS} == {"-999.0"} and {p[c] for c in M.PS1_COUNTS} == {"0"} and p["gMeanPSFMag"] == "21.0" and p["raMean"] == "150.10"
    assert {s[c] for c in M.SDSS_R} == {""} and s["psfMag_g"] == "21.1" and s["rerun"] == "301"


def test_a_missing_column_or_file_stops_the_mask(tmp_path):
    d = raw(tmp_path)
    pd.DataFrame([{k: v for k, v in LS.items() if k != "nobs_r"}]).to_csv(d / "desi_legacy_ra1_dec1_r6arcmin.csv", index=False)
    with pytest.raises(ValueError, match="nobs_r"):
        M.apply_mask(d, "m1")
    (d / "desi_legacy_ra1_dec1_r6arcmin.csv").unlink()
    with pytest.raises(ValueError, match="0 files"):
        M.apply_mask(d, "m1")


def test_summary_counts():
    lab = ["original", "m1_default", "m1_pzr_rc", "m2_default", "m2_pzr_rc"]
    rows = [  # bin, truth, the five labels
        ("r<22", "TYPE1", "QSO", "QSO", "GALAXY", "QSO", "QSO"),
        ("r<22", "TYPE1", "GALAXY", "QSO", "QSO", "GALAXY", "QSO"),
        ("r<22", "", "GALAXY", "QSO", "GALAXY", "QSO", "GALAXY"),
        ("r<22", "DUP", "QSO", "QSO", "QSO", "QSO", "QSO"),
        ("22-23", "TYPE2", "QSO", "QSO", "GALAXY", "QSO", "QSO"),
    ]
    s = M.summary(pd.DataFrame([dict(r_bin=b, truth=t, **dict(zip(lab, x))) for b, t, *x in rows]))
    b = s["r<22"]
    assert b["type1"] == 2 and b["original"]["labels"] == 1 and b["m1_default"]["labels"] == 3 and b["m1_default"]["purity"]["k"] == 2
    assert (b["m1_pzr_rc"]["lost_type1"], b["m1_pzr_rc"]["gained_type1"], b["m1_pzr_rc"]["lost_goes_to"]) == (1, 1, {"GALAXY": 1})
    assert b["m1_pairs"]["type1"][:2] == [0, 1] and b["m1_pairs"]["not_type1"][:2] == [0, 1] and b["m2_pairs"]["type1"][:2] == [1, 0]
    assert s["all"]["m2_default"]["labels"] == 3 and s["all"]["type1"] == 2 and s["22-23"]["original"]["purity"]["k"] == 0


def test_runs_are_paired_by_position_and_labels_on_new_objects_are_counted():
    a = 1 / 3600
    o = pd.DataFrame({"ra": [150.0, 150.01, 150.02], "dec": 0.0})
    x = pd.DataFrame({"ra": [150.01 + 0.2 * a, 150.0 + 0.4 * a, 150.02 + 0.6 * a, 150.0 - 0.1 * a], "dec": 0.0, "primary_class": ["QSO", "STAR", "QSO", "GALAXY"]}, index=[5, 6, 7, 8])
    lab, new = M.labels_at(o, x)
    assert list(lab) == ["GALAXY", "QSO", ""] and new == 1


def test_an_archive_that_was_never_collected_is_skipped_but_two_files_are_not(tmp_path):
    d = raw(tmp_path)
    (d / "sdss_dr18_ra1_dec1_r6arcmin.csv").unlink()
    M.apply_mask(d, "m2")
    assert not list(d.glob("sdss_dr18*")) and read(d, "panstarrs1")["nr"] == "0" and float(read(d, "desi_legacy")["flux_r"]) == 0
    (d / "panstarrs1_ra2_dec1_r6arcmin.csv").write_text((d / "panstarrs1_ra1_dec1_r6arcmin.csv").read_text())
    with pytest.raises(ValueError, match="2 files"):
        M.apply_mask(d, "m2")
