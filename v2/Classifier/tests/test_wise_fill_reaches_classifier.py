"""O3: the C10 fill (``V2_WISE_FILL=F1``) reaches the sub-class and phenomenon readers of W1 / W2 on the field path.

The fill (``Preprocess/wise_fill.py``) runs at the top of stage 3 and writes the AllWISE columns (``allwise__W1mag`` ...).  On the field path stage 2 has already made the
harmonised ``std_mag__wise_w1`` / ``w2`` from those columns, so a row the fill wrote carries an empty ``std_mag__wise_*`` next to a filled ``allwise__W?mag``.  The two
Classifier readers (``subclass._wise_vega``, ``phenomenon._vega``) read the harmonised column and, when it is present but empty, stop (the rule of ``subclass._mag``: "a missing
value stays missing"), so they never saw the filled magnitude.  The fix is one shared reader in ``Classifier/_rowutil.py`` used only for a row that the fill marked
(``wise_photometry_source == LS_FORCED_UNWISE_FILL``).  These tests pin: the marker is the one ``wise_fill`` writes; the readers return the filled Vega magnitude for a marked row
and exactly what they returned before for every other row; the filled value is the one ``wise_fill.apply`` wrote (a real ``F1`` run on a synthetic stage-2-like table).
"""

from __future__ import annotations

import importlib.util
import math
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

CLS = Path(__file__).resolve().parents[1]  # v2/Classifier
V2 = CLS.parent


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


SC = _load("o3_subclass", CLS / "subclass.py")
PH = _load("o3_phenomenon", CLS / "axes" / "phenomenon.py")
ROW = _load("o3_rowutil", CLS / "_rowutil.py")
WF = _load("o3_wise_fill", V2 / "Preprocess" / "wise_fill.py")

MARK = "LS_FORCED_UNWISE_FILL"
NAN = float("nan")


def stage2_like_row(w1=None, w2=None, *, marker=MARK, std_w1=NAN, std_w2=NAN, extra=None):
    """A field-path row after stages 2 and 3: the harmonised columns exist (here empty) and the AllWISE columns hold what the fill wrote."""
    row = {
        "std_mag__wise_w1": std_w1,
        "std_mag__wise_w2": std_w2,
        "std_mag__wise_w3": NAN,
        "std_mag__wise_w4": NAN,
        "allwise__W1mag": NAN if w1 is None else w1,
        "allwise__W2mag": NAN if w2 is None else w2,
        "allwise__W3mag": NAN,
        "allwise__W4mag": NAN,
    }
    if marker is not None:
        row["wise_photometry_source"] = marker
    row.update(extra or {})
    return row


# ---- the marker is what wise_fill writes -------------------------------------------------------------------------------------------------------------------------------
def test_the_marker_the_classifier_looks_for_is_the_one_wise_fill_writes():
    assert ROW.WISE_FILL_SOURCE_COLUMN == WF.SOURCE_COLUMN == "wise_photometry_source"
    assert ROW.WISE_FILL_SOURCE == WF.SOURCE_VALUE == MARK
    assert ROW.WISE_FILL_BANDS == (1, 2)  # the two bands the fill writes (W3 / W4 are never filled)


# ---- the shared reader ---------------------------------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("band", [1, 2, "1", "2", "w1", "w2", "W1", "W2", " w1 ", " W2"])
def test_a_marked_row_gives_the_filled_vega_magnitude_for_both_bands_in_every_spelling(band):
    row = stage2_like_row(w1=14.25, w2=13.5)
    want = 14.25 if str(band).strip().lower().lstrip("w") == "1" else 13.5
    assert ROW.filled_wise_vega(row, band) == want


def test_an_unmarked_row_gives_nothing_even_when_allwise_is_filled():
    for marker in (None, "", "nan", "AllWISE", "LS_FORCED_UNWISE_FILL_X", "ls_forced_unwise_fill"):
        assert ROW.filled_wise_vega(stage2_like_row(w1=14.0, w2=13.0, marker=marker), 1) is None, marker
    assert ROW.filled_wise_vega({"allwise__W1mag": 14.0}, 1) is None  # no marker column at all
    assert ROW.filled_wise_vega({}, 1) is None


def test_the_marker_is_read_like_every_other_text_cell_stripped_and_nan_is_missing():
    assert ROW.filled_wise_vega(stage2_like_row(w1=14.0, marker="  LS_FORCED_UNWISE_FILL \n"), 1) == 14.0
    assert ROW.filled_wise_vega(stage2_like_row(w1=14.0, marker=NAN), 1) is None
    assert ROW.filled_wise_vega(stage2_like_row(w1=14.0, marker=None), 1) is None


@pytest.mark.parametrize("bad", [NAN, 0.0, -1.0, 40.0, 99.0, 1e9, "text", None])
def test_a_filled_value_outside_the_magnitude_range_of_the_harmonised_column_is_missing(bad):
    row = stage2_like_row(w1=bad if bad is not None else None, w2=13.0)
    assert ROW.filled_wise_vega(row, 1) is None
    assert ROW.filled_wise_vega(row, 2) == 13.0


def test_only_the_two_bands_the_fill_writes_are_read_through_the_marker():
    row = stage2_like_row(w1=14.0, w2=13.0, extra={"allwise__W3mag": 11.0, "allwise__W4mag": 8.0})
    assert ROW.filled_wise_vega(row, 3) is None and ROW.filled_wise_vega(row, 4) is None and ROW.filled_wise_vega(row, "w3") is None
    assert ROW.filled_wise_vega(row, 0) is None and ROW.filled_wise_vega(row, "x") is None and ROW.filled_wise_vega(row, None) is None


def test_a_pandas_row_is_read_like_a_dict():
    s = pd.Series(stage2_like_row(w1=14.0, w2=13.0))
    assert ROW.filled_wise_vega(s, 1) == 14.0 and ROW.filled_wise_vega(s, 2) == 13.0
    assert SC._wise_vega(s, 1) == 14.0 and PH._vega(s, "w2") == 13.0


# ---- subclass._wise_vega ------------------------------------------------------------------------------------------------------------------------------------------------
def test_wise_vega_reads_the_filled_magnitude_of_a_marked_row_where_the_harmonised_column_is_empty():
    row = stage2_like_row(w1=14.0, w2=13.0)
    assert SC._wise_vega(row, 1) == 14.0 and SC._wise_vega(row, 2) == 13.0
    assert SC._wise_vega(row, 3) is None and SC._wise_vega(row, 4) is None


def test_wise_vega_is_what_it_was_for_every_row_the_fill_did_not_mark():
    ab = SC.WISE_AB
    # harmonised value: first, and as before (AB minus the AB-Vega offset)
    assert SC._wise_vega({"std_mag__wise_w1": 17.0, "allwise__W1mag": 99.0}, 1) == 17.0 - ab[1]
    assert SC._wise_vega(stage2_like_row(w1=14.0, marker=None, std_w1=17.0), 1) == 17.0 - ab[1]
    # empty harmonised column, AllWISE value present, no marker: a missing value stays missing (stage 2 discarded that value as out of range)
    assert SC._wise_vega(stage2_like_row(w1=14.0, marker=None), 1) is None
    assert SC._wise_vega(stage2_like_row(w1=14.0, marker="AllWISE"), 1) is None
    # no harmonised column at all (compact products): the AllWISE column, 0 < m < 40, as before
    assert SC._wise_vega({"allwise__W2mag": 13.0}, 2) == 13.0
    assert SC._wise_vega({"allwise__W2mag": 99.0}, 2) is None and SC._wise_vega({}, 2) is None


def test_a_harmonised_value_wins_over_the_filled_one_on_a_marked_row():
    """The fill never overwrites an AllWISE value, so both can only differ by a hand-made row; the harmonised column is the first source, as everywhere else."""
    row = stage2_like_row(w1=14.0, std_w1=17.0)
    assert SC._wise_vega(row, 1) == 17.0 - SC.WISE_AB[1]


def test_the_stern_wedge_sees_a_filled_source():
    """The reader reaches a rule: a GALAXY with W1 - W2 = 1.2 and W2 = 12.8 from the fill is an AGN by Stern et al. (2012) only when the fill is read."""
    extra = {"primary_class": "GALAXY", "allwise__snr1": 20.0, "allwise__snr2": 20.0}
    marked = stage2_like_row(w1=14.0, w2=12.8, extra=extra)
    assert SC.galaxy_activity(marked)[:2] == ("AGN", "WISE_STERN12")
    unmarked = stage2_like_row(w1=14.0, w2=12.8, marker=None, extra=extra)
    assert SC.galaxy_activity(unmarked)[:2] != ("AGN", "WISE_STERN12")  # what the rule gave before the fix, and still gives for a row that is not a filled one


# ---- phenomenon._vega ----------------------------------------------------------------------------------------------------------------------------------------------------
def test_vega_reads_the_filled_magnitude_of_a_marked_row_for_w1_and_w2_only():
    row = stage2_like_row(w1=14.0, w2=13.0, extra={"allwise__W3mag": 11.0})
    assert PH._vega(row, "w1") == 14.0 and PH._vega(row, "w2") == 13.0
    assert PH._vega(row, "w3") is None and PH._vega(row, "w4") is None


def test_vega_is_what_it_was_for_every_row_the_fill_did_not_mark_and_for_2mass():
    assert PH._vega({"std_mag__wise_w2": 16.339}, "w2") == pytest.approx(16.339 - 3.339)
    assert PH._vega(stage2_like_row(w2=13.0, marker=None), "w2") is None
    assert PH._vega({"allwise__W2mag": 13.0}, "w2") is None  # this reader never had the AllWISE fallback; only the marked row has it
    assert PH._vega({"std_mag__2mass_h": 15.39}, "h") == pytest.approx(15.39 - 1.39)
    assert PH._vega(stage2_like_row(w2=13.0, extra={"std_mag__2mass_h": NAN, "2mass_psc__Hmag": 14.0}), "h") is None  # 2MASS has no fill


def test_the_planetary_nebula_colour_tree_sees_a_filled_w2():
    """H - W2 = 3.0 >= 2.24 and J - H = 0.2 < 0.5 (model M2): only a W2 from the fill can complete this row, which has no AllWISE source."""
    extra = {"std_mag__2mass_j": 15.2 + 0.91, "std_mag__2mass_h": 15.0 + 1.39, "primary_class": "STAR"}
    marked = stage2_like_row(w2=12.0, extra=extra)
    got = PH.pn_ir_colours(marked)
    assert got is not None and got["model"] == "M2" and got["colour"] == "H-W2" and got["value"] == 3.0
    assert PH.pn_ir_colours(stage2_like_row(w2=12.0, marker=None, extra=extra)) is None


# ---- the value is the one wise_fill.apply wrote --------------------------------------------------------------------------------------------------------------------------
def stage2_like_table():
    """Four objects without an AllWISE row (catalogs without it, empty W1 / W2), the harmonised columns present and empty, and one with an AllWISE row."""
    n = 5
    ls = "desi_legacy_surveys_dr10__"
    flux1 = np.array([60.0, 60.0, 5.0, 60.0, 80.0])  # nanomaggies: S/N = flux * sqrt(ivar)
    ivar1 = np.array([1.0, 1.0, 1.0, 1.0, 1.0])
    flux2 = np.array([50.0, 1.0, 5.0, -3.0, 70.0])
    ivar2 = np.array([1.0, 1.0, 1.0, 1.0, 1.0])
    df = pd.DataFrame(
        {
            "catalogs": ["DESI Legacy Surveys DR10"] * 4 + ["DESI Legacy Surveys DR10|AllWISE"],
            ls + "flux_w1": flux1, ls + "flux_ivar_w1": ivar1, ls + "flux_w2": flux2, ls + "flux_ivar_w2": ivar2,
            ls + "maskbits": np.zeros(n),
            "allwise__W1mag": [NAN] * 4 + [15.0], "allwise__W2mag": [NAN] * 4 + [14.5],
            "std_mag__wise_w1": [NAN] * 4 + [15.0 + 2.699], "std_mag__wise_w2": [NAN] * 4 + [14.5 + 3.339],
            "ra": [150.0] * n, "dec": [2.0] * n,
        }
    )
    return df


def test_a_real_f1_run_gives_the_reader_the_magnitude_it_wrote_and_nothing_else():
    df = stage2_like_table()
    out, report = WF.apply(df.copy(), "F1")
    rows = out.to_dict("records")
    ab = {1: 2.699, 2: 3.339}
    mag = lambda flux, b: 22.5 - 2.5 * math.log10(flux) - ab[b]
    # row 0: both bands usable (S/N 60 and 50 >= 2, listing S/N >= 5): both magnitudes, and the readers return them
    assert report["filled"] == 4  # rows 0-3: no AllWISE row and S/N >= 5 in W1 or W2
    assert SC._wise_vega(rows[0], 1) == pytest.approx(mag(60.0, 1)) and SC._wise_vega(rows[0], 2) == pytest.approx(mag(50.0, 2))
    assert PH._vega(rows[0], "w1") == pytest.approx(mag(60.0, 1)) and PH._vega(rows[0], "w2") == pytest.approx(mag(50.0, 2))
    # row 1: W2 has S/N = 1 < 2 -> no magnitude (an upper limit is not read as a measurement); W1 is filled
    assert SC._wise_vega(rows[1], 1) == pytest.approx(mag(60.0, 1)) and SC._wise_vega(rows[1], 2) is None and PH._vega(rows[1], "w2") is None
    # row 2: S/N = 5 in both bands -> listed (>= 5), both bands >= 2 -> filled
    assert SC._wise_vega(rows[2], 1) == pytest.approx(mag(5.0, 1))
    # row 3: W2 flux negative -> W2 has no S/N magnitude; W1 filled
    assert SC._wise_vega(rows[3], 2) is None
    # row 4: has an AllWISE row: the harmonised column answers, the fill did not touch it
    assert SC._wise_vega(rows[4], 1) == pytest.approx(15.0) and pd.isna(rows[4].get("wise_photometry_source"))


def test_the_default_arm_gives_the_readers_what_they_gave_before():
    df = stage2_like_table()
    out, report = WF.apply(df.copy(), "D")
    assert report is None and out.equals(df)  # the default arm returns the table itself
    for r in out.to_dict("records")[:4]:
        assert SC._wise_vega(r, 1) is None and SC._wise_vega(r, 2) is None and PH._vega(r, "w1") is None
    assert "wise_photometry_source" not in out.columns
