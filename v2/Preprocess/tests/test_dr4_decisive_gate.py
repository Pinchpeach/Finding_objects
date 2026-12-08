"""Stage 5 decisive-motion gate on Gaia DR4 (PREREG_DR4_CRITERIA 3.4 / ADDENDUM 3b candidate 0, chosen 2026-12-07).

On DR4 the rule "a Gaia proper motion or parallax at >= 10 sigma settles a STAR" fires only where ``unreliable_astrometry`` is False; True and null do not pass.
DR3 has no such flag and must not change at all: a DR3 table gives the same Stage 5 output whether or not an ``unreliable_astrometry`` column is in it.
"""

import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

V2 = Path(__file__).resolve().parents[2]
P = V2 / "Preprocess"


def _stage5(name="s5_gate"):
    spec = importlib.util.spec_from_file_location(name, P / "05_likelihood_vectors.py")
    s5 = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(s5)
    return s5


S5 = _stage5()
FLAG = "gaia_dr3__unreliable_astrometry"
RELEASE = "gaia_dr3__gaia_release"
# a 30-sigma point-like proper motion (decisive) against strong galaxy morphology: without the decisive flag the row is a conflict
EVIDENCE = [
    {"rule_id": "AST-GAL-002", "class": "STAR", "score": 0.9, "raw_score": 0.9, "value": 30.0, "reliability": 1.0, "association_reliability": 1.0, "kind": "astrometry"},
    {"rule_id": "PS1-MORPH-001", "class": "GALAXY", "score": 0.9, "raw_score": 0.9, "kind": "morphology"},
]
DECISION = ["primary_class", "classification_status", "primary_confidence", "classification_basis", "p_star", "p_galaxy", "p_qso"]


def _table(n, release=None, flags=None):
    d = pd.DataFrame({"object_id": [f"o{i}" for i in range(n)], "ra": 150.0 + 0.1 * np.arange(n), "dec": 2.0, "evidence_json": [json.dumps(EVIDENCE)] * n, "catalogs": "Gaia DR3|Pan-STARRS1"})
    if release is not None:
        d[RELEASE] = release
    if flags is not None:
        d[FLAG] = pd.Series(flags, dtype=object)
    return d


def _run(tmp_path, d, name):
    src = tmp_path / f"{name}.csv"
    d.to_csv(src, index=False)
    S5.run(src, tmp_path / f"{name}_out.csv")
    return pd.read_csv(tmp_path / f"{name}_out.csv")


def test_dr3_has_no_gate_even_when_a_flag_column_is_present():
    d = _table(3, release="DR3", flags=[True, False, None])
    assert S5.decisive_gate(d).tolist() == [True, True, True]
    assert S5.decisive_gate(_table(3)).tolist() == [True, True, True]  # no release column: DR3


def test_dr4_passes_only_where_the_flag_is_false_and_a_missing_or_true_flag_does_not_pass():
    flags = [False, True, None, np.nan, "False", "false", " False ", "True", 0, 1, "0", "f"]
    got = S5.decisive_gate(_table(len(flags), release="DR4", flags=flags)).tolist()
    assert got == [True, False, False, False, True, True, True, False, True, False, True, True]


def test_dr4_without_the_column_cannot_be_gated_and_passes_unchanged():
    assert S5.decisive_gate(_table(2, release="DR4")).tolist() == [True, True]  # the same reading as the measurement tool (fix_dr4_values.gate_zero)


def test_the_stage5_gate_reads_the_flag_like_the_measurement_tool_that_chose_it():
    sys.path.insert(0, str(V2 / "benchmark" / "gaia_dr4"))
    import fix_dr4_values as F

    flags = [False, True, None, "False", "false", "True", 0, 1, "0", "f", "F"]
    tool = F.gate_zero(pd.DataFrame({"unreliable_astrometry": pd.Series(flags, dtype=object)})).tolist()
    stage = S5.decisive_gate(_table(len(flags), release="DR4", flags=flags)).tolist()
    assert stage == tool


def test_a_dr3_table_gives_the_same_stage5_output_with_and_without_a_flag_column(tmp_path):
    without = _run(tmp_path, _table(3, release="DR3"), "dr3_without")
    flagged = _run(tmp_path, _table(3, release="DR3", flags=[True, True, None]), "dr3_flagged")
    pd.testing.assert_frame_equal(without[DECISION], flagged[DECISION], check_exact=True)
    assert (without.primary_class == "STAR").all()  # the decisive motion settled all three


def test_on_dr4_a_flagged_or_unflagged_solution_no_longer_settles_the_class_alone(tmp_path):
    out = _run(tmp_path, _table(3, release="DR4", flags=[False, True, None]), "dr4")
    assert out.primary_class.tolist() == ["STAR", "UNKNOWN", "UNKNOWN"]
    assert out.classification_status.tolist() == ["CLASSIFIED", "CONFLICT", "CONFLICT"]
    plain = _run(tmp_path, _table(3, release="DR4"), "dr4_plain")  # no column: nothing is gated
    assert plain.primary_class.tolist() == ["STAR"] * 3


def test_a_mixed_release_data_set_is_refused_as_everywhere_else():
    d = _table(2, release="DR3")
    d.loc[1, RELEASE] = "DR4"
    with pytest.raises(ValueError):
        S5.decisive_gate(d)
