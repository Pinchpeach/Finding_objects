"""The count of X-ray AGN readings in the stored independent fields (benchmark/cosmos_xray_agn/count_xray_independent.py)."""

import importlib.util
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

V2 = Path(__file__).resolve().parents[2]
_s = importlib.util.spec_from_file_location(
    "t_count_xray", V2 / "benchmark" / "cosmos_xray_agn" / "count_xray_independent.py"
)
C = importlib.util.module_from_spec(_s)
_s.loader.exec_module(C)


def test_the_field_list_is_that_of_the_report():
    f = C.fields()
    assert len(f) == 100 and "wigz_330p00" in f and not any(x.startswith(("gc_", "sfr_", "lmc_", "sth_")) for x in f)


def test_flux_needed_is_the_flux_at_which_the_rule_reaches_its_limit():
    fx = float(C.flux_needed(20.0))
    assert math.log10(fx) + 20.0 / 2.5 + 5.37 == pytest.approx(C.AH.XRAY_MIN_RATIO)  # the formula of XRAY-001
    assert C.flux_needed(21.0) < fx


def test_a_field_is_read_and_counted(tmp_path):
    d = tmp_path / "f_1"
    (d / "truth").mkdir(parents=True)
    row = lambda i, dec, r, cls="GALAXY", cat="LS|XMM 4XMM-DR13", parent=None: (i, 10.0, dec, cat, cls, parent, "", r)
    rows = [
        row("mark", 0.00, 21.0),
        row("weak", 0.01, 16.0),
        row("noflux", 0.02, 21.5),
        row("bright_noflux", 0.03, 15.0),
        row("faint", 0.04, 22.0),
        row("no_r", 0.05, np.nan),
        row("quasar", 0.06, 20.0, cls="QSO"),
        row("optical", 0.07, 20.0, cat="LS"),
        row("part", 0.08, 20.0, parent="mark"),
    ]
    pd.DataFrame(rows, columns=C.COLUMNS).to_csv(d / "objects_blind.csv.gz", index=False)
    ev = lambda v: json.dumps(
        [{"class": "FEATURE:xray_detected", "value": 1.0}, {"class": C.AH.XRAY_FEATURE, "value": v}]
    )
    pd.DataFrame({"object_id": ["mark", "weak"], "evidence_json": [ev(-1.0), ev(-2.0)]}).to_csv(
        d / "objects_blind_evidence.csv.gz", index=False
    )
    # LAMOST truth: a galaxy 1" from "mark"; a star 4" from "weak" is not its spectrum
    t = {
        "ra": [10.0, 10.0],
        "dec": [1 / 3600, 0.01 + 4 / 3600],
        "Class": ["GALAXY", "STAR"],
        "snrg": [9, 9],
        "snrr": [9, 9],
        "snri": [9, 9],
    }
    pd.DataFrame(t).assign(RAJ2000=t["ra"], DEJ2000=t["dec"], _RAJ2000=t["ra"], _DEJ2000=t["dec"]).to_csv(
        d / "truth" / "V_164_dr5.csv.gz", index=False
    )
    o = C.read_field(d)
    assert sorted(o.object_id) == ["bright_noflux", "faint", "mark", "no_r", "noflux", "weak"]
    assert o.set_index("object_id").truth.to_dict() == {k: "GALAXY" if k == "mark" else "" for k in o.object_id}
    c = C.count(o)
    assert (c["galaxies_with_xray"], c["of_these_r_below_22"], c["r_22_or_fainter"], c["no_ls_r"]) == (6, 4, 1, 1)
    assert (c["ratio_known"], c["marks_certain"], c["ratio_unknown"], c["marks_at_most"]) == (2, 1, 2, 3)
    assert c["unknown_marked_if_flux_at_least"] == {"5e-15": 1, "1e-14": 1, "5e-14": 1}
    assert c["with_truth"] == 1 and c["marks_with_truth"] == {"GALAXY": 1} and c["r_below_20"] == 2
