"""C10: W1 / W2 for an object without an AllWISE row, from the Legacy Surveys unWISE forced photometry (``wise_fill.py``, ``V2_WISE_FILL``; step 2, tests on synthetic tables).

Everything here is a small hand-made table: no label, no stored sky table, no request.  The off-state test pins the stage-3 output of the default arm byte for byte
(SHA-256 of the file written by ``03_extract_features.run``): the value was made with the code BEFORE the fill existed (commit 6424351).
"""

from __future__ import annotations

import hashlib
import importlib.util
import math
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

PRE = Path(__file__).resolve().parents[1]
RULES = PRE / "classification_rules.csv"
LS = "desi_legacy_surveys_dr10__"


def _load(name, file):
    spec = importlib.util.spec_from_file_location(name, PRE / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


S3 = _load("wise_fill_s3", "03_extract_features.py")
S4 = _load("wise_fill_s4", "04_build_evidence.py")

ALLWISE = {"allwise__W1mag": 14.0, "allwise__e_W1mag": 0.03, "allwise__W2mag": 12.9, "allwise__e_W2mag": 0.04, "allwise__snr1": 30.0, "allwise__snr2": 25.0, "allwise__nb": 1.0,
           "allwise__ccf": "0000"}
NAN = float("nan")


def _obj(name, catalogs, f1=NAN, f2=NAN, iv1=1.0, iv2=1.0, maskbits=0.0, allwise=None, ra=150.0, dec=2.0):
    row = {"name": name, "catalogs": catalogs, "ra": ra, "dec": dec, LS + "type": "PSF", LS + "maskbits": maskbits, LS + "flux_w1": f1, LS + "flux_w2": f2, LS + "flux_ivar_w1": iv1,
           LS + "flux_ivar_w2": iv2, LS + "flux_r": 20.0, LS + "flux_ivar_r": 1.0}
    row.update(allwise or {})
    return row


STRONG = dict(f1=120.0, f2=200.0, iv1=0.0625, iv2=0.0625)  # S/N 30 and 50: AB 17.30 / 16.74
NO_ROW = "DESI Legacy"
SYNTHETIC = [
    _obj("has_row", "AllWISE|DESI Legacy", f1=400.0, f2=600.0, allwise=ALLWISE),
    _obj("has_row_flagged", "AllWISE|DESI Legacy", f1=400.0, f2=600.0, allwise={**ALLWISE, "allwise__ccf": "D000"}),
    _obj("strong", NO_ROW, **STRONG),
    _obj("weak_both", NO_ROW, f1=8.0, f2=10.0),  # S/N 8 and 10
    _obj("one_band", NO_ROW, f1=6.0, f2=1.0),  # S/N 6 and 1
    _obj("faint", NO_ROW, f1=3.0, f2=4.0),  # S/N 3 and 4: below the listing threshold
    _obj("negative_w2", NO_ROW, f1=20.0, f2=-2.0),
    _obj("masked_w1", NO_ROW, maskbits=256.0, **STRONG),  # bit 8
    _obj("masked_w2", NO_ROW, maskbits=512.0, **STRONG),  # bit 9
    _obj("other_bits", NO_ROW, maskbits=1155.0, **STRONG),  # bits 0, 1, 7, 10: not bit 8 or 9
    _obj("ivar_missing", NO_ROW, f1=50.0, f2=50.0, iv1=NAN, iv2=NAN),
    _obj("no_photometry", NO_ROW),
    _obj("ivar_zero_w1", NO_ROW, f1=50.0, f2=50.0, iv1=0.0, iv2=1.0),
    _obj("values_without_catalog", NO_ROW, allwise=ALLWISE, **STRONG),
    _obj("listed_without_values", "AllWISE|DESI Legacy", **STRONG),
]
NAMES = [r["name"] for r in SYNTHETIC]


def synthetic_frame() -> pd.DataFrame:
    df = pd.DataFrame(SYNTHETIC)
    for c in [c for c in df.columns if c.startswith("allwise__") and c != "allwise__ccf"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    return df


def stage3(tmp_path: Path, df: pd.DataFrame, name: str = "f") -> Path:
    objects, features = tmp_path / f"{name}_objects.csv", tmp_path / f"{name}_features.csv"
    df.to_csv(objects, index=False)
    S3.run(objects, RULES, features)
    return features


# SHA-256 of the stage-3 file of the synthetic table in the default arm, made with the code before the fill existed (6424351).
OFF_STATE_SHA256 = "2d776adae34cc24e0af81374206aa2c599c1026d18e00a885f1acb92e1eb7b79"


def test_the_default_arm_leaves_the_stage_3_output_byte_identical(tmp_path, monkeypatch):
    monkeypatch.delenv("V2_WISE_FILL", raising=False)
    got = hashlib.sha256(stage3(tmp_path, synthetic_frame()).read_bytes()).hexdigest()
    assert got == OFF_STATE_SHA256


WF = S3.WF
S2 = _load("wise_fill_s2", "02_integrate_objects.py")
BY_NAME = {n: i for i, n in enumerate(NAMES)}
ORIGINAL_COLUMNS = list(synthetic_frame().columns)
UNTOUCHED = ["has_row", "has_row_flagged", "values_without_catalog", "listed_without_values"]  # an AllWISE row, or a value in W1 / W2


def fill(arm, df=None):
    out, report = WF.apply(synthetic_frame() if df is None else df, arm)
    return out.set_index("name"), report


def run_stage3(tmp_path, monkeypatch, arm, df=None):
    monkeypatch.setenv("V2_WISE_FILL", arm)
    return pd.read_csv(stage3(tmp_path, synthetic_frame() if df is None else df, name=arm)).set_index("name")


def rule(features, rule_id, name):
    rules = {r["rule_id"]: r for r in pd.read_csv(RULES, keep_default_na=False).to_dict("records")}
    namespaced = frozenset(c.split("__", 1)[0] for c in features.columns if "__" in c)
    row = features.reset_index()[S4._rule_columns(features.reset_index().columns)].to_dict("records")[BY_NAME[name]]
    row[S4.NIR_POINT] = False
    return S4.evaluate(rules[rule_id], row, namespaced)


# ---- the switch --------------------------------------------------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("value, want", [(None, "D"), ("", "D"), ("  ", "D"), ("d", "D"), ("D", "D"), ("F1", "F1"), (" f1 ", "F1"), ("f0", "F0")])
def test_the_switch_names_an_arm_and_unset_is_the_default(value, want):
    assert WF.arm({} if value is None else {"V2_WISE_FILL": value}) == want


@pytest.mark.parametrize("value", ["1", "on", "F2", "F", "yes"])
def test_a_value_that_is_not_an_arm_stops_the_run(value):
    with pytest.raises(ValueError, match="V2_WISE_FILL"):
        WF.arm({"V2_WISE_FILL": value})


def test_the_default_arm_returns_the_frame_it_was_given_and_reports_nothing():
    df = synthetic_frame()
    out, report = WF.apply(df, "D")
    assert out is df and report is None
    assert WF.filled_rows(df).sum() == 0


def test_stage_3_stops_on_an_unknown_arm(tmp_path, monkeypatch):
    monkeypatch.setenv("V2_WISE_FILL", "F7")
    with pytest.raises(ValueError, match="V2_WISE_FILL"):
        stage3(tmp_path, synthetic_frame())


def test_the_constants_are_the_ones_the_pipeline_already_uses():
    assert WF.AB_VEGA == S2._WISE_AB_VEGA == {"1": 2.699, "2": 3.339}
    qo, sp = _load("wise_fill_qo", "qso_options.py"), _load("wise_fill_sp", "sparse_priors.py")
    assert (qo.W1_AB_VEGA, qo.W2_AB_VEGA) == (2.699, 3.339) and sp.WISE_AB_VEGA["w2"] == 3.339
    assert (WF.LIST_SNR, WF.BAND_SNR, WF.MASK_BITS) == (5.0, 2.0, (8, 9))


# ---- F1: what is filled ------------------------------------------------------------------------------------------------------------------------------------------------

def test_f1_fills_the_bands_with_snr_2_for_objects_listed_at_snr_5():
    out, report = fill("F1")
    have = {n: (not math.isnan(r["allwise__W1mag"]), not math.isnan(r["allwise__W2mag"])) for n, r in out.iterrows() if n not in UNTOUCHED}
    assert have == {
        "strong": (True, True), "weak_both": (True, True),
        "one_band": (True, False),  # S/N 6 and 1: W1 only
        "faint": (False, False),  # S/N 3 and 4: below the listing threshold, nothing
        "negative_w2": (True, False),  # S/N 20 and -2
        "masked_w1": (True, True), "masked_w2": (True, True), "other_bits": (True, True),
        "ivar_missing": (False, False), "no_photometry": (False, False),
        "ivar_zero_w1": (False, True),  # W1 has no S/N at all, W2 is 50
    }
    assert report["filled"] == 8 and report["no_allwise_row"] == 11


def test_f1_values_are_the_ones_ls_forced_wise_gives_an_object_that_has_both_rows():
    out, _ = fill("F1")
    for name in ("strong", "weak_both", "one_band", "negative_w2"):
        src = SYNTHETIC[BY_NAME[name]]
        rec = {"allwise__W1mag": 1.0, "allwise__W2mag": 1.0, "allwise__snr1": 1.0, "allwise__snr2": 1.0}
        rec.update({k: v for k, v in src.items() if k.startswith(LS)})
        S2.ls_forced_wise(rec)  # the existing function: only the bands with flux > 0 and ivar > 0
        for b in "12":
            snr = src[LS + f"flux_w{b}"] * math.sqrt(src[LS + f"flux_ivar_w{b}"])
            if snr >= 2:  # F1 gives a band a value from S/N 2 on; the existing function gives it to every band with positive flux
                assert out.loc[name, f"allwise__W{b}mag"] == pytest.approx(rec[f"allwise__W{b}mag"], abs=1e-9), (name, b)
                assert out.loc[name, f"allwise__e_W{b}mag"] == pytest.approx(rec[f"allwise__e_W{b}mag"], abs=1e-12), (name, b)
                assert out.loc[name, f"allwise__snr{b}"] == pytest.approx(rec[f"allwise__snr{b}"], abs=1e-12), (name, b)


def test_f1_hand_computed_values_of_one_object():
    out, _ = fill("F1")
    r = out.loc["strong"]  # 120 nanomaggies at S/N 30, 200 at S/N 50
    assert r["allwise__W1mag"] == pytest.approx(22.5 - 2.5 * math.log10(120.0) - 2.699)
    assert r["allwise__W2mag"] == pytest.approx(22.5 - 2.5 * math.log10(200.0) - 3.339)
    assert r["allwise__e_W1mag"] == pytest.approx(1.0857 / 30.0) and r["allwise__e_W2mag"] == pytest.approx(1.0857 / 50.0)
    assert (r["allwise__snr1"], r["allwise__snr2"]) == (pytest.approx(30.0), pytest.approx(50.0))
    assert r["wise_photometry_source"] == "LS_FORCED_UNWISE_FILL" and r["wise_fill_reason"] == "filled"


def test_f1_keeps_the_measured_snr_of_a_band_it_gives_no_magnitude():
    out, _ = fill("F1")
    assert math.isnan(out.loc["one_band", "allwise__W2mag"]) and out.loc["one_band", "allwise__snr2"] == pytest.approx(1.0)
    assert math.isnan(out.loc["negative_w2", "allwise__W2mag"]) and out.loc["negative_w2", "allwise__snr2"] == pytest.approx(-2.0)
    assert math.isnan(out.loc["ivar_zero_w1", "allwise__snr1"])  # a band without a defined S/N has none


def test_f1_reasons_and_report_counts():
    out, report = fill("F1")
    assert out.loc["faint", "wise_fill_reason"] == "snr_below_listing_threshold"
    assert out.loc["ivar_missing", "wise_fill_reason"] == out.loc["no_photometry", "wise_fill_reason"] == "no_ls_forced_photometry"
    assert all(out.loc[n, "wise_fill_reason"] == "" for n in UNTOUCHED)
    assert report["reasons"] == {"filled": 8, "no_ls_forced_photometry": 2, "snr_below_listing_threshold": 1}
    assert report["artifact_masked"] == 2 and report["band_withheld"] == {"W1": 1, "W2": 2}


# ---- F0: the descriptive arm -------------------------------------------------------------------------------------------------------------------------------------------

def test_f0_has_no_snr_condition_but_needs_positive_flux_and_ivar_in_both_bands():
    out, report = fill("F0")
    filled = {n for n in out.index if out.loc[n, "wise_fill_reason"] == "filled"}
    assert filled == {"strong", "weak_both", "one_band", "faint", "masked_w1", "masked_w2", "other_bits"}
    assert not math.isnan(out.loc["faint", "allwise__W1mag"]) and not math.isnan(out.loc["one_band", "allwise__W2mag"])  # S/N 3 / 1 still get a magnitude
    for n in ("negative_w2", "ivar_zero_w1"):
        assert out.loc[n, "wise_fill_reason"] == "a_band_has_no_positive_flux_or_ivar" and math.isnan(out.loc[n, "allwise__W1mag"])
    assert report["filled"] == 7 and report["band_withheld"] == {"W1": 0, "W2": 0}


def test_f0_and_f1_agree_on_the_objects_both_fill_with_both_bands():
    f1, _ = fill("F1")
    f0, _ = fill("F0")
    for n in ("strong", "weak_both", "masked_w1", "other_bits"):
        for c in ("allwise__W1mag", "allwise__W2mag", "allwise__e_W1mag", "allwise__snr2", "wise_fill_artifact"):
            assert f1.loc[n, c] == pytest.approx(f0.loc[n, c]), (n, c)


# ---- what is never touched ---------------------------------------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("arm", ["F1", "F0"])
def test_an_object_with_an_allwise_row_or_value_is_not_changed_in_any_column(arm):
    df = synthetic_frame()
    out, _ = WF.apply(df, arm)
    keep = df["name"].isin(UNTOUCHED)
    pd.testing.assert_frame_equal(out.loc[keep, ORIGINAL_COLUMNS].reset_index(drop=True), df.loc[keep].reset_index(drop=True))
    assert out.loc[keep, "wise_photometry_source"].isna().all() and out.loc[keep, "wise_fill_artifact"].isna().all()


@pytest.mark.parametrize("arm", ["F1", "F0"])
def test_the_fill_never_changes_the_catalogs_column_or_the_input_frame(arm):
    df = synthetic_frame()
    before = df.copy(deep=True)
    out, _ = WF.apply(df, arm)
    assert out is not df
    pd.testing.assert_frame_equal(df, before)  # the input frame is not modified
    assert out["catalogs"].tolist() == df["catalogs"].tolist()
    assert not out["catalogs"].str.contains("AllWISE").loc[~df["catalogs"].str.contains("AllWISE")].any()


@pytest.mark.parametrize("arm", ["F1", "F0"])
def test_columns_other_than_the_allwise_ones_and_the_fill_markers_are_not_changed(arm):
    df = synthetic_frame()
    out, _ = WF.apply(df, arm)
    other = [c for c in ORIGINAL_COLUMNS if not c.startswith("allwise__")]
    pd.testing.assert_frame_equal(out[other], df[other])


def test_the_result_does_not_depend_on_the_row_order():
    df = synthetic_frame()
    out, _ = WF.apply(df, "F1")
    shuffled, _ = WF.apply(df.sample(frac=1.0, random_state=3).reset_index(drop=True), "F1")
    cols = ["allwise__W1mag", "allwise__W2mag", "allwise__snr1", "allwise__snr2", "wise_fill_artifact", "wise_fill_reason"]
    pd.testing.assert_frame_equal(out.set_index("name")[cols].sort_index(), shuffled.set_index("name")[cols].sort_index())


# ---- the position, the artefact gate ------------------------------------------------------------------------------------------------------------------------------------

def test_the_position_of_a_filled_object_is_its_own_and_is_not_invented_without_one():
    out, _ = fill("F1")
    assert out.loc["strong", "allwise__RAJ2000"] == 150.0 and out.loc["strong", "allwise__DEJ2000"] == 2.0
    assert math.isnan(out.loc["faint", "allwise__RAJ2000"])  # not filled: no position
    no_pos, _ = WF.apply(synthetic_frame().drop(columns=["ra", "dec"]), "F1")
    assert "allwise__RAJ2000" not in no_pos.columns


def test_the_artefact_flag_is_bit_8_or_bit_9_of_maskbits_on_a_filled_row_only():
    out, report = fill("F1")
    assert {n: out.loc[n, "wise_fill_artifact"] for n in ("strong", "masked_w1", "masked_w2", "other_bits")} == {"strong": 0.0, "masked_w1": 1.0, "masked_w2": 1.0, "other_bits": 0.0}
    assert out.loc[UNTOUCHED, "wise_fill_artifact"].isna().all() and out.loc["faint", "wise_fill_artifact"] != out.loc["faint", "wise_fill_artifact"]
    assert report["artifact_masked"] == 2
    nan_mask = pd.DataFrame([_obj("nan_mask", NO_ROW, maskbits=NAN, **STRONG), _obj("both_bits", NO_ROW, maskbits=768.0, **STRONG), _obj("bit_7_and_10", NO_ROW, maskbits=1152.0, **STRONG)])
    got, _ = WF.apply(nan_mask, "F1")
    assert got["wise_fill_artifact"].tolist() == [0.0, 1.0, 0.0]  # an unknown mask is "not blocked", as an unknown cc_flags is for an AllWISE row


# ---- through stage 3 and the rules -------------------------------------------------------------------------------------------------------------------------------------

def test_stage_3_gives_a_filled_row_the_confidence_index_of_an_allwise_row_and_0_at_a_wise_mask(tmp_path, monkeypatch):
    f = run_stage3(tmp_path, monkeypatch, "F1")
    q = f["catalog_confidence_allwise"]
    want = {"has_row": 1.0, "has_row_flagged": 0.0,
            "strong": 1.0, "weak_both": 0.8, "one_band": 0.1, "negative_w2": 0.0, "masked_w1": 0.0, "masked_w2": 0.0, "other_bits": 1.0}
    for n, v in want.items():
        assert q[n] == pytest.approx(v), n
    for n in ("faint", "ivar_missing", "no_photometry", "ivar_zero_w1", "values_without_catalog", "listed_without_values"):
        assert math.isnan(q[n]), n  # nothing filled, or the S/N of a band is undefined (the rules read a missing confidence as 0)


def test_the_agn_rules_see_a_filled_row_like_an_allwise_row_and_not_at_a_wise_mask(tmp_path, monkeypatch):
    f = run_stage3(tmp_path, monkeypatch, "F1")
    for rid in ("WISE-AGN-001", "WISE-AGN-R90-001"):
        fires = {n: bool(rule(f, rid, n)) for n in NAMES}
        assert fires["strong"] and fires["other_bits"] and fires["has_row"], rid
        assert not any(fires[n] for n in ("masked_w1", "masked_w2", "has_row_flagged", "weak_both", "one_band", "negative_w2", "faint", "ivar_zero_w1", "values_without_catalog")), rid
    assert rule(f, "WISE-AGN-001", "strong")[0]["score"] == pytest.approx(0.95)


def test_the_artefact_gate_does_not_reach_the_fused_colour(tmp_path, monkeypatch):
    f = run_stage3(tmp_path, monkeypatch, "F1")
    for n in ("strong", "masked_w1", "masked_w2"):  # same flux, the last two touch a WISE mask
        colour = {e["class"]: e for e in rule(f, "WISE-COLOR-001", n)}
        assert colour["FEATURE:wise_w1_w2"]["value"] == pytest.approx((22.5 - 2.5 * math.log10(120.0) - 2.699) - (22.5 - 2.5 * math.log10(200.0) - 3.339)), n
    assert f.loc["one_band", "wise_w1_w2_color"] != f.loc["one_band", "wise_w1_w2_color"]  # a band without a magnitude gives no colour


def test_the_fill_markers_reach_the_stage_4_output_and_no_rule_reads_them(tmp_path, monkeypatch):
    """``04_build_evidence`` copies every stage-3 column to its output and hands the ``wise_``-prefixed ones (``DERIVED_PREFIXES``) to the rules by name; a rule reads a column by its own name.
    So the three marker columns travel to the evidence table, and the evidence of every object is the same with and without them."""
    monkeypatch.setenv("V2_WISE_FILL", "F1")
    features = stage3(tmp_path, synthetic_frame(), name="s4")
    markers = [WF.SOURCE_COLUMN, WF.ARTIFACT_COLUMN, WF.REASON_COLUMN]
    f = pd.read_csv(features)
    assert all(m in f.columns for m in markers) and f[WF.SOURCE_COLUMN].eq(WF.SOURCE_VALUE).sum() == 8
    with_markers, without = tmp_path / "ev_with.csv", tmp_path / "ev_without.csv"
    S4.run(features, RULES, with_markers)
    f.drop(columns=markers).to_csv(tmp_path / "features_without.csv", index=False)
    S4.run(tmp_path / "features_without.csv", RULES, without)
    a, b = pd.read_csv(with_markers), pd.read_csv(without)
    assert all(m in a.columns for m in markers) and not any(m in b.columns for m in markers)  # the markers are carried to the stage-4 table
    assert a["evidence_json"].tolist() == b["evidence_json"].tolist()  # ... and change no evidence
    assert a["evidence_count"].tolist() == b["evidence_count"].tolist() and a["evidence_conflict"].tolist() == b["evidence_conflict"].tolist()
    assert a[markers].fillna("").astype(str).equals(f[markers].fillna("").astype(str))


def test_in_the_default_arm_a_stage_3_run_prints_nothing_about_the_fill(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("V2_WISE_FILL", raising=False)
    stage3(tmp_path, synthetic_frame())
    assert "wise_fill" not in capsys.readouterr().out
    monkeypatch.setenv("V2_WISE_FILL", "F1")
    stage3(tmp_path, synthetic_frame(), name="on")
    assert "[wise_fill] arm=F1 rows=15 no_allwise_row=11 filled=8" in capsys.readouterr().out


# ---- tables the fill cannot use ----------------------------------------------------------------------------------------------------------------------------------------

def test_a_table_without_catalogs_stops_the_fill_because_nobody_can_tell_who_has_an_allwise_row():
    with pytest.raises(ValueError, match="catalogs"):
        WF.apply(synthetic_frame().drop(columns=["catalogs"]), "F1")


def test_a_table_without_forced_photometry_is_returned_as_it_is_with_a_note():
    df = synthetic_frame().drop(columns=[LS + "flux_ivar_w1"])
    out, report = WF.apply(df, "F1")
    assert out is df and "no Legacy Surveys forced-photometry columns" in report["note"] and report["filled"] == 0


def test_a_table_with_no_allwise_columns_at_all_gets_them_made():
    df = synthetic_frame()[["name", "catalogs", "ra", "dec", LS + "maskbits", LS + "flux_w1", LS + "flux_w2", LS + "flux_ivar_w1", LS + "flux_ivar_w2"]]
    out, report = WF.apply(df, "F1")
    # 8 as before, plus "values_without_catalog": without its AllWISE values it has no row, and its forced photometry is strong; "listed_without_values" names AllWISE in catalogs, so it stays as it is
    assert report["filled"] == 9 and {"allwise__W1mag", "allwise__W2mag", "allwise__e_W1mag", "allwise__snr2"} <= set(out.columns)
    assert out.loc[out["name"] == "listed_without_values", "wise_fill_reason"].iloc[0] == ""


# ---- boundaries, reasons, nothing written to an unfilled row --------------------------------------------------------------------------------------------------------------

def test_the_thresholds_are_inclusive_and_exact():
    df = pd.DataFrame([
        _obj("at_5", NO_ROW, f1=5.0, f2=0.5),  # S/N 5.0 and 0.5: listed; W2 below the band threshold
        _obj("below_5", NO_ROW, f1=4.999999, f2=0.5),  # not listed
        _obj("band_at_2", NO_ROW, f1=5.0, f2=2.0),  # W2 at S/N 2.0: gets a magnitude
        _obj("band_below_2", NO_ROW, f1=5.0, f2=1.999999),
        _obj("listed_by_w2", NO_ROW, f1=0.5, f2=5.0),  # W2 alone lists the object
        _obj("zero_flux_w1", NO_ROW, f1=0.0, f2=10.0),  # S/N 0 in W1: no magnitude, the object is listed by W2
    ])
    out, _ = WF.apply(df, "F1")
    out = out.set_index("name")
    assert out["wise_fill_reason"].to_dict() == {"at_5": "filled", "below_5": "snr_below_listing_threshold", "band_at_2": "filled", "band_below_2": "filled", "listed_by_w2": "filled",
                                                  "zero_flux_w1": "filled"}
    mags = out[["allwise__W1mag", "allwise__W2mag"]].notna()
    assert mags.loc["at_5"].tolist() == [True, False] and mags.loc["below_5"].tolist() == [False, False]
    assert mags.loc["band_at_2"].tolist() == [True, True] and mags.loc["band_below_2"].tolist() == [True, False]
    assert mags.loc["listed_by_w2"].tolist() == [False, True] and mags.loc["zero_flux_w1"].tolist() == [False, True]
    assert out.loc["zero_flux_w1", "allwise__snr1"] == 0.0
    out0, _ = WF.apply(df, "F0")  # F0: positive flux and ivar in both bands
    assert out0.set_index("name")["wise_fill_reason"].to_dict()["zero_flux_w1"] == "a_band_has_no_positive_flux_or_ivar"


def test_the_reason_of_an_unfilled_object_says_whether_a_band_had_photometry():
    df = pd.DataFrame([_obj("w2_only_faint", NO_ROW, f1=NAN, f2=4.0), _obj("w1_only_faint", NO_ROW, f1=4.0, f2=NAN), _obj("nothing", NO_ROW), _obj("has_row", "AllWISE|DESI Legacy", allwise=ALLWISE)])
    out, report = WF.apply(df, "F1")
    assert out["wise_fill_reason"].tolist() == ["snr_below_listing_threshold", "snr_below_listing_threshold", "no_ls_forced_photometry", ""]
    assert report["reasons"] == {"snr_below_listing_threshold": 2, "no_ls_forced_photometry": 1}
    out0, report0 = WF.apply(df, "F0")
    assert out0["wise_fill_reason"].tolist() == ["a_band_has_no_positive_flux_or_ivar", "a_band_has_no_positive_flux_or_ivar", "no_ls_forced_photometry", ""]
    assert report0["filled"] == 0


@pytest.mark.parametrize("arm", ["F1", "F0"])
def test_nothing_is_written_to_an_object_that_is_not_filled(arm):
    out, _ = fill(arm)
    unfilled = [n for n in out.index if out.loc[n, "wise_fill_reason"] != "filled" and n not in UNTOUCHED]
    assert unfilled  # the table holds some
    cols = [c for c in out.columns if c.startswith("allwise__")]
    assert out.loc[unfilled, cols].isna().all().all() and out.loc[unfilled, "wise_photometry_source"].isna().all()
    assert out.loc[unfilled, "wise_fill_artifact"].isna().all()


# ---- written after the first mutation run: what only a more pointed table can show ---------------------------------------------------------------------------------------

@pytest.mark.parametrize("arm", ["F1", "F0"])
@pytest.mark.parametrize("band", ["1", "2"])
def test_a_value_in_one_band_alone_is_an_existing_value_and_is_never_overwritten(arm, band):
    other = "2" if band == "1" else "1"
    df = pd.DataFrame([_obj("one_value", NO_ROW, **STRONG), _obj("control", NO_ROW, **STRONG)])
    df[f"allwise__W{band}mag"] = [15.5, NAN]
    df[f"allwise__W{other}mag"] = NAN
    out, report = WF.apply(df, arm)
    out = out.set_index("name")
    assert out.loc["one_value", f"allwise__W{band}mag"] == 15.5 and math.isnan(out.loc["one_value", f"allwise__W{other}mag"])
    assert out.loc["one_value", "wise_fill_reason"] == "" and pd.isna(out.loc["one_value", "wise_photometry_source"])
    assert out.loc["control", "wise_fill_reason"] == "filled" and report["filled"] == 1 and report["no_allwise_row"] == 1


def test_apply_refuses_an_arm_name_that_is_not_one():
    with pytest.raises(ValueError):
        WF.apply(synthetic_frame(), "F2")


@pytest.mark.parametrize("missing", [LS + "flux_w1", LS + "flux_w2", LS + "flux_ivar_w1", LS + "flux_ivar_w2"])
@pytest.mark.parametrize("arm", ["F1", "F0"])
def test_a_table_without_one_of_the_four_forced_photometry_columns_is_returned_as_it_is(arm, missing):
    df = synthetic_frame().drop(columns=[missing])
    out, report = WF.apply(df, arm)
    assert out is df and report["filled"] == 0 and "forced-photometry" in report["note"]


def test_the_artifact_gate_needs_the_filled_mark_as_well_as_the_bit():
    df = pd.DataFrame({WF.SOURCE_COLUMN: [WF.SOURCE_VALUE, WF.SOURCE_VALUE, "SOMETHING_ELSE", np.nan], WF.ARTIFACT_COLUMN: [1.0, 0.0, 1.0, 1.0]})
    q = pd.Series([0.7, 0.7, 0.7, 0.7])
    assert WF.gate_artifacts(q, df).tolist() == [0.0, 0.7, 0.7, 0.7]  # only the filled row with the bit set
    assert WF.filled_rows(df).tolist() == [True, True, False, False]  # another source label is not this fill's
    assert WF.gate_artifacts(q, df.drop(columns=[WF.ARTIFACT_COLUMN])).tolist() == q.tolist()
    assert WF.filled_rows(df.drop(columns=[WF.SOURCE_COLUMN])).tolist() == [False] * 4


@pytest.mark.parametrize("arm", ["F1", "F0"])
def test_the_report_counts_the_artifact_bits_of_filled_rows_only(arm):
    df = pd.DataFrame([_obj("has_row_masked", "AllWISE|DESI Legacy", allwise=ALLWISE, maskbits=256.0, **STRONG), _obj("no_photometry_masked", NO_ROW, maskbits=512.0),
                       _obj("filled_masked", NO_ROW, maskbits=256.0, **STRONG), _obj("filled_clean", NO_ROW, **STRONG)])
    out, report = WF.apply(df, arm)
    assert report["filled"] == 2 and report["artifact_masked"] == 1  # the two masked rows that are not filled are not counted
    got = out.set_index("name")["wise_fill_artifact"]
    assert got["filled_masked"] == 1.0 and got["filled_clean"] == 0.0 and got[["has_row_masked", "no_photometry_masked"]].isna().all()


def test_a_withheld_band_has_neither_magnitude_nor_error_but_keeps_its_measured_snr():
    out, _ = fill("F1")
    row = out.loc["one_band"]  # S/N 6 and 1: W2 is below the band threshold
    assert row["allwise__W2mag"] != row["allwise__W2mag"] and row["allwise__e_W2mag"] != row["allwise__e_W2mag"]  # both NaN
    assert row["allwise__snr2"] == pytest.approx(1.0) and row["allwise__e_W1mag"] == pytest.approx(1.0857 / 6.0)
    out0, _ = fill("F0")  # F0 has no threshold: the same band is filled with its (poor) error
    assert out0.loc["one_band", "allwise__e_W2mag"] == pytest.approx(1.0857 / 1.0)


@pytest.mark.parametrize("arm", ["F1", "F0"])
def test_numbers_stored_as_text_are_read_as_numbers(arm):
    """An object-dtype column (numeric strings, empty strings) must give the result of the numeric one."""
    df = synthetic_frame()
    text = df.copy()
    for c in [LS + "flux_w1", LS + "flux_w2", LS + "flux_ivar_w1", LS + "flux_ivar_w2", LS + "maskbits"]:
        text[c] = [("" if (isinstance(v, float) and math.isnan(v)) else repr(v)) for v in df[c]]
    a, ra = WF.apply(df, arm)
    b, rb = WF.apply(text, arm)
    assert ra == rb
    cols = [c for c in a.columns if c.startswith("allwise__") or c.startswith("wise_")]
    pd.testing.assert_frame_equal(a[cols], b[cols], check_dtype=False)
