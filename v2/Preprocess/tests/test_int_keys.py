"""64-bit integer keys never pass through float (2.62.21, benchmark/int_keys.py)."""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

V2 = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(V2 / "benchmark"))
import int_keys as K  # noqa: E402

GAIA = 2679476512239443328  # the source_id of the 2.62.20 paths probe
SPEC = 456082951227074560  # an SDSS specobjid of star_truth.csv


def test_integer_keys_pass_and_columns_that_are_not_keys_are_not_looked_at():
    f = pd.DataFrame({"source_id": [GAIA, GAIA + 1], "specobjid": [SPEC, SPEC + 1], "parallax": [1.5, np.nan], "name": ["a", "b"]})
    assert K.problems(f) == [] and K.check(f, "t") is f
    assert K.problems(f.assign(specobjid=pd.array([SPEC, None], dtype="Int64"))) == []  # pandas nullable integers are exact


def test_a_key_that_went_through_float_is_refused_with_where_it_was_read():
    f = pd.DataFrame({"Source": [float(GAIA)], "RA_ICRS": [10.0]})  # VizieR's name of the Gaia source_id, any case
    with pytest.raises(K.InexactKeyError, match=r"VizieR batch \(idia\): 64-bit integer keys are not exact.*Source: read as float"):
        K.check(f, "VizieR batch (idia)")
    assert isinstance(K.InexactKeyError("x"), ValueError)  # callers that catch ValueError still see it
    assert float(GAIA) != GAIA  # why: 2**53 < GAIA, and the float is another integer


def test_a_float_key_with_a_missing_value_passes_while_it_is_exact():
    """pandas reads an integer column with an empty cell as float: exact below 2**53 (LAMOST obsid, small ids), refused above it."""
    assert K.problems(pd.DataFrame({"objid": [156916186.0, np.nan]})) == []
    assert "above 2**53" in K.problems(pd.DataFrame({"targetid": [39637252686480580.0, np.nan]}))[0]  # a DESI targetid of the truth table
    assert "non-integer" in K.problems(pd.DataFrame({"specobjid": [1.5]}))[0]


@pytest.mark.parametrize("text", ["2.6794765122394435e+18", "456082951227074560.0", "4.56e17", "abc"])
def test_text_that_is_not_a_plain_integer_is_refused(text):
    assert K.problems(pd.DataFrame({"specobjid": [str(SPEC), text]}))


def test_plain_integer_text_and_empty_cells_pass():
    f = pd.DataFrame({"specobjid": [str(SPEC), "", None, " 12 "], "desi_targetid": ["39637252686480580", None, None, None]}, dtype=object)
    assert K.problems(f) == []


def test_a_column_of_another_type_under_a_key_name_is_refused():
    assert "boolean" in K.problems(pd.DataFrame({"source_id": [True, False]}))[0]
    assert "dtype" in K.problems(pd.DataFrame({"source_id": pd.to_datetime(["2026-11-30"])}))[0]


def test_the_frozen_split_keeps_its_rule_through_the_shared_check():
    """2.62.15: a key column read as float above 2**53 is refused; the wd_subtype key is a name and stays text."""
    sys.path.insert(0, str(V2 / "benchmark" / "split_key"))
    import frozen_split as FS

    with pytest.raises(ValueError, match="was read as float"):
        FS.key_strings(pd.Series([39637252686480580.0, 39637252686480581.0], name="desi_targetid"))
    assert list(FS.key_strings(pd.Series([156916186.0], name="external_id"))) == ["156916186"]
    assert list(FS.key_strings(pd.Series(["J000416.52+153146.9"], name="external_id"))) == ["J000416.52+153146.9"]
    with pytest.raises(ValueError, match="not plain integers"):
        FS.key_strings(pd.Series(["2.6794765122394435e+18"], name="specobjid"))


def test_every_committed_truth_and_crossmatch_table_has_exact_keys():
    """The tables the WD HR gates, the split and the crossmatch read: int64 keys, no float (2.62.21 baseline)."""
    files = ["Classifier/star_truth.csv", "Classifier/lamost_star_external_truth.csv", "Classifier/wd_subtype_truth.csv",
             "benchmark/truth_data/ground_truth.csv", "benchmark/desi_external/truth.csv", "benchmark/radio_xray_truth/ground_truth.csv",
             *[str(p.relative_to(V2)) for p in sorted((V2 / "Classifier" / "wd_hr_gates_gaia").glob("*.csv.gz"))]]  # fmt: skip
    for f in files:
        frame = pd.read_csv(V2 / f, low_memory=False)
        assert K.problems(frame) == [], f
    assert len(files) == 9
