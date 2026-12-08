"""Gaia DR4 collection (3.0.0): the product map against the archive's own column record, the queries, and what a DR4 row looks like after the collector.  Offline.

The record ``benchmark/gaia_dr4/live_columns_2026-12-03.json`` was read from the archive's TAP metadata on the release day (no job); a name in the product map that is
not in it would make a real query fail, so the map is held to it here.  What DR4 lacks (``phot_bp_rp_excess_factor``, ``bp_g``/``g_rp`` in the source table, the DSC
white-dwarf and binary probabilities) is listed explicitly and is the only thing allowed to be missing.
"""

import json
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

V2 = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(V2 / "Get_data"))
import gaia_dr3 as g  # noqa: E402
import gaia_release as gr  # noqa: E402

LIVE = json.loads((V2 / "benchmark" / "gaia_dr4" / "live_columns_2026-12-03.json").read_text(encoding="utf-8"))["tables"]
DR4 = gr.RELEASES["DR4"]


def test_the_record_is_the_archives_gaiadr4_metadata_of_the_release_day():
    meta = json.loads((V2 / "benchmark" / "gaia_dr4" / "live_columns_2026-12-03.json").read_text(encoding="utf-8"))
    assert (meta["date"], meta["schema"]) == ("2026-12-03", "gaiadr4")
    assert {"gaia_source", "ap_class", "ap_xp", "ap_rvs", "ap_emission", "vari_summary", "vari_classifier_result"} <= set(LIVE)


def test_every_column_the_dr4_map_asks_exists_in_its_table():
    for key, prod in DR4.products.items():
        have = {c["name"] for c in LIVE[prod.table]}
        assert not [c for c in prod.columns if "(" not in c and c not in have], (key, prod.table)  # a computed column (the C* UDF) is checked by its own test
        assert "source_id" in have
    assert {c["name"] for c in LIVE["vari_classifier_result"]} >= {"classifier_name"}  # the 'Ovr' condition names a real column


def test_the_dr4_c_star_product_is_the_archive_udf_of_gaia_source_columns_delivered_under_one_collector_name():
    prod = DR4.products["cstar"]
    assert prod.table == "gaia_source" and prod.out_columns() == ("phot_bp_rp_excess_factor_corr",) and prod.status_column == "gaia_cstar_query_status"
    (expr,) = prod.columns
    assert expr == gr.CSTAR_UDF_DR4 and expr.startswith("GAIA_PHOT_BP_RP_EXCESS_FACTOR_CORR(") and expr.endswith(", 'DR4')")
    have = {c["name"] for c in LIVE["gaia_source"]}
    assert {"phot_g_mean_flux", "phot_bp_mean_flux", "phot_rp_mean_flux", "bp_rp"} <= have  # the UDF's inputs are columns of the table it is selected from
    assert "cstar" not in gr.RELEASES["DR3"].products and "phot_bp_rp_excess_factor" not in DR4.products["source"].columns  # DR3's map is untouched
    import importlib.util

    spec = importlib.util.spec_from_file_location("t_collect_pair_for_udf", V2 / "benchmark" / "gaia_dr4" / "collect_gaia_pair.py")
    C = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(V2 / "benchmark"))
    spec.loader.exec_module(C)
    assert C.CSTAR_UDF.format(rel="DR4") == expr  # the probe the decision was taken on is this expression


def test_dr4_delivers_every_dr3_name_except_the_documented_absences():
    source = set(DR4.products["source"].out_columns())
    assert set(gr.SOURCE) - source == {"bp_g", "g_rp", "phot_bp_rp_excess_factor"}  # bp_g / g_rp are computed afterwards, the excess factor does not exist
    optional = set()
    for key, prod in DR4.products.items():
        if key != "source":
            optional |= set(prod.out_columns())
    dr3_optional = set(gr.AP) | set(gr.SPEC_AP) | set(gr.VAR_SUMMARY) | {"best_class_name", "best_class_score"}
    assert dr3_optional - optional == {"classprob_dsc_combmod_whitedwarf", "classprob_dsc_combmod_binarystar"}  # DR4 has three DSC classes


def test_dr4_keeps_what_it_added_for_astrometry_and_reads_the_epoch_for_checking():
    source = set(DR4.products["source"].columns)
    assert {"tentative_parallax_bias", "astrometry_origin", "unreliable_astrometry", "astrometric_gof_al", "unreliable_g_photometry", "ref_epoch"} <= source
    assert "phot_bp_rp_excess_factor" not in source and "bp_g" not in source and "g_rp" not in source


def _fake_archive(monkeypatch, rows=3, epoch=2017.5, fail_table=None, bias=None):
    """A ``_bounded`` that answers each DR4 query with one frame whose columns are the names the SELECT asks for (``a AS b`` -> b)."""
    sent = []

    def bounded(fn, budget, q, *a, **k):
        sent.append(q)
        m = re.match(r"SELECT (.*?) FROM (\S+) WHERE", q)
        cols = [c.split(" AS ")[-1].strip() for c in m.group(1).split(",")]
        table = m.group(2)
        if fail_table and table.endswith(fail_table):
            raise RuntimeError("TAP error")
        n = rows
        data = {c: [np.nan] * n for c in cols}
        data["source_id"] = [1000 + i for i in range(n)]
        if table.endswith("gaia_source"):
            data.update(
                designation=[f"Gaia DR4 {1000 + i}" for i in range(n)],
                ra=[150.0 + i * 1e-3 for i in range(n)],
                dec=[2.0] * n,
                phot_g_mean_mag=[15.0, 16.0, 17.0][:n],
                phot_bp_mean_mag=[15.6, 16.9, 18.2][:n],
                phot_rp_mean_mag=[14.3, 15.2, 16.0][:n],
                ref_epoch=[epoch] * n,
                tentative_parallax_bias=[-0.04, np.nan, -0.03][:n] if bias is None else bias,
            )
        if table.endswith("ap_emission"):
            data["classlabel_espels_flag"] = ["0", "3", "x"][:n]  # the archive's text flag, already under the collector's name (SELECT ... AS)
        return pd.DataFrame({c: data[c] for c in cols if c in data})

    monkeypatch.setattr(g, "_bounded", bounded)
    monkeypatch.setattr(g, "_merge_fidelity", lambda df, deadline=None: df)
    monkeypatch.setenv("V2_GAIA_RELEASE", "DR4")
    monkeypatch.delenv("V2_GAIA_SOURCE", raising=False)
    return sent


def test_dr4_queries_use_its_tables_the_archives_names_and_the_ovr_row(monkeypatch):
    sent = _fake_archive(monkeypatch)
    g.fetch(150.0, 2.0, 3.0)
    assert sent[0].startswith("SELECT source_id,designation,ra,") and "FROM gaiadr4.gaia_source WHERE 1=CONTAINS" in sent[0]
    selected = sent[0].split(" FROM ")[0].split("SELECT ")[1].split(",")
    assert not {"phot_bp_rp_excess_factor", "bp_g", "g_rp"} & set(selected) and "tentative_parallax_bias" in selected and "ref_epoch" in selected
    by = {re.search(r"FROM gaiadr4\.(\w+)", q).group(1): q for q in sent}
    assert set(by) == {"gaia_source", "ap_class", "ap_xp", "ap_rvs", "ap_emission", "vari_classifier_result", "vari_summary"}
    assert "teff_gspspec_calib AS teff_gspspec" in by["ap_rvs"] and "flags_gspspec FROM" in by["ap_rvs"]  # the calibrated column under the DR3 name
    assert "flags_espels_classlabel AS classlabel_espels_flag" in by["ap_emission"]
    v = by["vari_classifier_result"]
    assert "classifier_best_class_name AS best_class_name" in v and v.endswith("AND classifier_name = 'Ovr'")
    assert "in_vari_classifier_result AS in_vari_classification_result" in by["vari_summary"]
    assert not any("gaiadr3" in q for q in sent)


def test_dr3_optional_queries_carry_no_alias_and_no_extra_condition(monkeypatch):
    sent = []
    monkeypatch.setattr(g, "_bounded", lambda fn, budget, q, *a, **k: (sent.append(q), pd.DataFrame({"source_id": [7], "best_class_name": ["x"], "best_class_score": [0.5]}))[1])
    base = pd.DataFrame({"source_id": [7]})
    out = g._merge_optional(base, "gaiadr3.vari_classifier_result", ["best_class_name", "best_class_score"], "gaia_vari_classifier_query_status")
    assert sent == ["SELECT source_id,best_class_name,best_class_score FROM gaiadr3.vari_classifier_result WHERE source_id IN (7)"]
    assert out["gaia_vari_classifier_query_status"].iloc[0] == "ok" and out["best_class_name"].iloc[0] == "x"


def test_a_failed_ap_table_keeps_the_error_status_although_a_later_ap_table_succeeds(monkeypatch):
    _fake_archive(monkeypatch, fail_table="ap_xp")
    out = g.fetch(150.0, 2.0, 3.0)
    assert set(out["gaia_ap_query_status"]) == {"error:RuntimeError"}  # four tables write this one column; the failure is not overwritten by the next success
    assert set(out["gaia_vari_summary_query_status"]) == {"ok"}


def test_a_dr4_row_after_the_collector_has_the_dr3_names_the_release_label_and_the_documented_gaps(monkeypatch):
    _fake_archive(monkeypatch)
    out = g.fetch(150.0, 2.0, 3.0)
    assert set(out["gaia_release"]) == {"DR4"} and set(out["ref_epoch"]) == {2017.5}
    assert out["object_name"].iloc[0] == "Gaia DR4 1000" and out["catalog_object_id"].iloc[0] == "1000"
    assert np.allclose(out["bp_g"], out["phot_bp_mean_mag"] - out["phot_g_mean_mag"]) and np.allclose(out["g_rp"], out["phot_g_mean_mag"] - out["phot_rp_mean_mag"])
    # the archive magnitudes (G 15, 16, 17; BP 15.6, 16.9, 18.2; RP 14.3, 15.2, 16.0) are brought to the official passband system v3.5: G +0.0036, BP +0.0060, RP +0
    assert np.allclose(out["phot_g_mean_mag"], [15.0036, 16.0036, 17.0036]) and np.allclose(out["phot_bp_mean_mag"], [15.606, 16.906, 18.206])
    assert np.allclose(out["phot_rp_mean_mag"], [14.3, 15.2, 16.0]) and set(out["gaia_mag_system"]) == {"DR4 passbands v3.5 (archive v3.4 + 0.0036 G, + 0.0060 BP)"}
    assert np.allclose(out["bp_g"], [0.6024, 0.9024, 1.2024]) and np.allclose(out["g_rp"], [0.7036, 0.8036, 1.0036])  # computed from the corrected magnitudes
    assert out["phot_bp_rp_excess_factor"].isna().all()  # no C*: the column does not exist in DR4
    assert out["classprob_dsc_combmod_whitedwarf"].isna().all() and out["classprob_dsc_combmod_binarystar"].isna().all()
    assert set(out["gspspec_calibrated"]) == {1} and (out[["gspspec_teff_ok", "gspspec_logg_ok", "gspspec_mh_ok"]] == 0).all().all()
    assert out["classlabel_espels_flag"].isna().tolist() == [False, False, True] and out["classlabel_espels_flag"].iloc[:2].tolist() == [0, 3]
    assert out["tentative_parallax_bias"].isna().tolist() == [False, True, False]  # a source without a bias stays without one (no value is made up)


def test_dr4_rows_with_another_reference_epoch_are_refused_and_the_dr3_copy_answers_labelled_dr3(monkeypatch, capsys):
    _fake_archive(monkeypatch, epoch=2016.0)
    copy = pd.DataFrame({c: [np.nan] for c in gr.SOURCE})
    copy["source_id"], copy["ra"], copy["dec"], copy["designation"] = [1], [150.0], [2.0], ["Gaia DR3 1"]
    copy["gaia_base_query_status"] = "vizier_fallback"
    monkeypatch.setattr(g, "_vizier_fallback", lambda ra, dec, r: copy.copy())
    out = g.fetch(150.0, 2.0, 3.0)
    assert set(out["gaia_release"]) == {"DR3"} and set(out["ref_epoch"]) == {2016.0}
    assert "differs from the release constant 2017.5" in capsys.readouterr().out


def test_the_dr3_path_does_not_ask_for_the_epoch_column(monkeypatch):
    assert "ref_epoch" not in gr.SOURCE and "ref_epoch" not in gr.RELEASES["DR3"].products["source"].columns


@pytest.mark.parametrize("raw,expected", [("0", 0), (" 3 ", 3), ("2 (gap)", 2), ("", None), (None, None), (np.nan, None), ("x", None)])
def test_the_espels_text_flag_is_read_as_its_leading_integer(raw, expected):
    r = g._leading_int(raw)
    assert (r is pd.NA) if expected is None else r == expected


# --------------------------------------------------------------------------------------------- classification side (gaia_assumptions, Stages 3 and 4, subclass)
import importlib.util  # noqa: E402


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


GA = _load(V2 / "Preprocess" / "gaia_assumptions.py", "t_gaia_assumptions_dr4")
S4 = _load(V2 / "Preprocess" / "04_build_evidence.py", "t_stage4_dr4")
RULES = pd.read_csv(V2 / "Preprocess" / "classification_rules.csv", keep_default_na=False)


def test_the_dr4_entry_changes_what_the_documentation_changes_and_names_what_it_only_carries_over():
    a = GA.for_release("DR4")
    d = GA.for_release("DR3")
    assert a.parallax_bias_column == "tentative_parallax_bias" and d.parallax_bias_column is None
    assert a.has_cstar is False and d.has_cstar is True
    assert a.cstar_column == "phot_bp_rp_excess_factor_corr" and d.cstar_column is None  # DR4 delivers C* itself; DR3 has the raw route
    assert a.cstar_scatter_coeffs is None and d.cstar_scatter_coeffs == (0.0059898, 8.817481e-12, 7.618399)  # the DR4 refit was rejected by its rule (ADDENDUM 2b): C* stays off
    assert (a.ext_max_parallax_error_mas, a.crf_error_scale, a.density_reference_deg2) == (0.3, 1.1, 5300.0)  # 0.3 carried over; 1.10 and 5,300 measured 2026-12-07 (PREREG_DR4_CRITERIA 3.4, 3.1)
    assert d.density_reference_deg2 == 5000.0 and d.crf_error_scale == 1.1  # DR3 untouched
    assert a.ruwe_binary == 1.158488 and d.ruwe_binary == 1.4  # DR4: candidate (b) chosen on the 36 ruwe_cal cones; DR3 keeps its number
    assert set(a.unvalidated) == {"ext_max_parallax_error_mas"}  # the others were measured on the DR4 criteria samples (2026-12-07); the RUWE threshold is calibrated, and its validation failed
    assert d.unvalidated == ()  # DR3's numbers are the validated ones
    with pytest.raises(LookupError):
        a.cstar_correction(1.0)
    with pytest.raises(LookupError):
        a.cstar_scatter(15.0)


def test_the_parallax_shift_is_the_dr3_constant_or_minus_the_dr4_bias_and_the_global_zero_point_where_the_bias_is_null():
    d, a = GA.for_release("DR3"), GA.for_release("DR4")
    assert d.parallax_shift() == 0.017 and d.parallax_shift(-0.04) == 0.017 and list(np.atleast_1d(d.parallax_shift([-0.04, np.nan]))) == [0.017]  # DR3 ignores a bias column
    assert a.parallax_shift(-0.04) == 0.04  # parallax - (-0.04): ESA "note the minus sign!"
    assert a.parallax_shift(0.02) == -0.02
    # null bias: the documentation gives no rule; the decided rule is the global zero point, the Gaia-CRF4 quasar median -46 microarcsec (astrometry chapter 4.6.3.1), added as +0.046
    assert a.parallax_shift(None) == 0.046 and a.parallax_shift(float("nan")) == 0.046
    assert list(a.parallax_shift(np.array([-0.04, np.nan, 0.01]))) == [0.04, 0.046, -0.01]


def test_the_sign_of_the_dr4_correction_on_the_documentations_own_numbers():
    """ESA: "The corrected parallax is given by parallax - tentative_parallax_bias (note the minus sign!)"; the chapter says the quasar parallax zero point is -46 microarcsec,
    i.e. a quasar (true parallax 0) is MEASURED at -0.046 mas and the correction must give it back 0: measured - (-0.046) = 0 = measured + 0.046."""
    a = GA.for_release("DR4")
    assert 1.000 + a.parallax_shift(-0.0389) == pytest.approx(1.0389)  # mean bias -0.0389 mas of gaia_source (documentation): the parallax grows
    assert -0.046 + a.parallax_shift(None) == pytest.approx(0.0)  # a null-bias quasar measured at the global zero point comes out at 0
    assert a.parallax_shift(-0.046) == a.parallax_shift(None) == 0.046  # the null rule is the same as a source whose own bias equals the global one
    assert GA.for_release("DR3").parallax_shift() == 0.017  # DR3: Lindegren+2021, global -0.017 mas, the same sign convention


def _ext(row, ns=frozenset({"gaia_dr3"})):
    rule = RULES[RULES.rule_id == "AST-EXT-001"].iloc[0]
    return S4.evaluate(rule, pd.Series(row), ns)


def _gaia_row(release, **kw):
    row = {"gaia_dr3__parallax": 0.0, "gaia_dr3__parallax_error": 0.1, "catalog_confidence_gaia_astrometry": 1.0, "association_confidence__gaia_dr3": 1.0}
    if release:
        row["gaia_dr3__gaia_release"] = release
    row.update({f"gaia_dr3__{k}": v for k, v in kw.items()})
    return row


def test_stage4_ast_ext_001_adds_the_dr3_constant_and_subtracts_the_dr4_bias_per_source():
    (dr3,) = _ext(_gaia_row("DR3", tentative_parallax_bias=-0.5))  # the constant, whatever else is in the row
    (none,) = _ext(_gaia_row(None))
    assert dr3["value"] == none["value"] and abs(dr3["value"] - 0.17) < 0.01  # |0 + 0.017| / 0.1
    (with_bias,) = _ext(_gaia_row("DR4", tentative_parallax_bias=-0.04))
    assert abs(with_bias["value"] - 0.4) < 0.01  # |0 - (-0.04)| / 0.1
    (null_bias,) = _ext(_gaia_row("DR4", tentative_parallax_bias=np.nan))
    assert abs(null_bias["value"] - 0.46) < 0.01  # no bias: the global zero point, |0 + 0.046| / 0.1
    (no_column,) = _ext(_gaia_row("DR4"))
    assert abs(no_column["value"] - 0.46) < 0.01


def test_stage3_normalized_corrected_parallax_follows_the_same_shift(tmp_path):
    S3 = _load(V2 / "Preprocess" / "03_extract_features.py", "t_stage3_dr4")
    objects = tmp_path / "objects.csv"
    pd.DataFrame(
        {
            "object_id": ["a", "b", "c", "d"],
            "gaia_dr3__parallax": [0.0, 0.0, 0.0, 0.0],
            "gaia_dr3__parallax_error": [0.1, 0.1, 0.1, 0.1],
            "gaia_dr3__tentative_parallax_bias": [np.nan, -0.04, np.nan, -0.04],
            "gaia_dr3__gaia_release": ["DR4", "DR4", "DR4", "DR4"],
        }
    ).iloc[:4].to_csv(objects, index=False)
    out = tmp_path / "f.csv"
    S3.run(objects, V2 / "Preprocess" / "classification_rules.csv", out)
    f = pd.read_csv(out)
    assert np.allclose(f["normalized_corrected_parallax"], [0.46, 0.4, 0.46, 0.4])
    dr3 = tmp_path / "objects3.csv"
    pd.DataFrame({"object_id": ["a"], "gaia_dr3__parallax": [0.0], "gaia_dr3__parallax_error": [0.1], "gaia_dr3__tentative_parallax_bias": [-0.04]}).to_csv(dr3, index=False)
    S3.run(dr3, V2 / "Preprocess" / "classification_rules.csv", tmp_path / "f3.csv")
    assert np.isclose(pd.read_csv(tmp_path / "f3.csv")["normalized_corrected_parallax"].iloc[0], 0.17)  # no release column: DR3, the constant


SUB = _load(V2 / "Classifier" / "subclass.py", "t_subclass_dr4")


def test_the_ruwe_threshold_copy_in_subclass_is_the_assumption_table_and_an_unknown_release_is_refused():
    for rel in ("DR3", "DR4"):
        assert SUB.RUWE_BINARY_BY_RELEASE[rel] == GA.for_release(rel).ruwe_binary
    assert SUB.ruwe_binary_for({"gaia_dr3__gaia_release": "DR4"}) == 1.158488 and SUB.ruwe_binary_for({}) == SUB.RUWE_BINARY == 1.4
    with pytest.raises(LookupError):
        SUB.ruwe_binary_for({"gaia_dr3__gaia_release": "DR5"})


def test_gspspec_values_marked_calibrated_do_not_get_the_dr3_polynomials_a_second_time():
    base = {"gaia_dr3__teff_gspspec": 5800.0, "gaia_dr3__logg_gspspec": 4.4, "gaia_dr3__mh_gspspec": -0.2, "gaia_dr3__gspspec_teff_ok": 1, "gaia_dr3__gspspec_logg_ok": 1, "gaia_dr3__gspspec_mh_ok": 1}
    dr3 = SUB.spectro_params(dict(base))
    assert dr3["logg"] == pytest.approx(SUB.gspspec_logg_calibrated(4.4)) and dr3["feh"] == pytest.approx(SUB.gspspec_mh_calibrated(-0.2, 4.4))
    done = SUB.spectro_params({**base, "gaia_dr3__gspspec_calibrated": 1})
    assert done["logg"] == 4.4 and done["feh"] == -0.2 and done["teff"] == 5800.0
    # what the collector gives for DR4 (flag layout unread): _ok = 0, so nothing from GSP-Spec is used at all
    assert SUB.spectro_params({**base, "gaia_dr3__gspspec_calibrated": 1, "gaia_dr3__gspspec_teff_ok": 0, "gaia_dr3__gspspec_logg_ok": 0, "gaia_dr3__gspspec_mh_ok": 0}) is None


def test_the_passband_offsets_are_the_documented_ones_and_are_not_applied_twice():
    assert dict(DR4.passband_offsets) == {"phot_g_mean_mag": 0.0036, "phot_bp_mean_mag": 0.0060, "bp_rp": 0.0060}  # ESA photometry chapter Table 5.2; RP has none
    assert gr.RELEASES["DR3"].passband_offsets == ()
    df = pd.DataFrame({"phot_g_mean_mag": [15.0], "phot_bp_mean_mag": [15.6], "phot_rp_mean_mag": [14.3], "bp_rp": [1.3]})
    once = g._dr4_finish(df.copy())
    assert once["phot_g_mean_mag"].iloc[0] == pytest.approx(15.0036) and once["bp_rp"].iloc[0] == pytest.approx(1.306)
    twice = g._dr4_finish(once.copy())  # a table that already says its system is not shifted again
    assert twice["phot_g_mean_mag"].iloc[0] == pytest.approx(15.0036) and twice["phot_bp_mean_mag"].iloc[0] == pytest.approx(15.606)


def test_the_dsc_class_prior_belongs_to_the_release_and_dr4_has_three_classes():
    d, a = GA.for_release("DR3").dsc_prior_map(), GA.for_release("DR4").dsc_prior_map()
    assert d == {"STAR": 0.988728 + 0.009887 + 0.000198, "GALAXY": 0.000198, "QSO": 0.000989}  # Delchambre+2023 Table 2 with star + binary + white dwarf as one family
    assert a == {"STAR": 0.998813, "GALAXY": 0.000198, "QSO": 0.000989}  # DR4 documentation Table 16.11 (1/1000 : 1/5000 : 1, normalised)
    assert sum(a.values()) == pytest.approx(1.0, abs=1e-6) and sum(d.values()) == pytest.approx(1.0, abs=1e-6)
    assert a["STAR"] == pytest.approx(d["STAR"], abs=1e-9)  # the numbers happen to agree; the entry is still the release's own, so a changed table is changed in one place


def _dsc(release, **probs):
    rule = RULES[RULES.rule_id == "DSC-001"].iloc[0]
    row = {"gaia_dr3__gaia_release": release, "catalog_confidence_gaia_dsc": 1.0, "association_confidence__gaia_dr3": 1.0}
    row.update({f"gaia_dr3__classprob_dsc_combmod_{k}": v for k, v in probs.items()})
    return {e["class"]: e["score"] for e in S4.evaluate(rule, pd.Series(row), frozenset({"gaia_dr3"}))}


def test_stage4_dsc_on_a_dr4_row_uses_the_three_classes_and_the_dr4_prior():
    dr4 = _dsc("DR4", quasar=0.2, galaxy=0.3, star=0.5)  # white dwarf / binary columns do not exist: nothing is invented for them
    dr3 = _dsc("DR3", quasar=0.2, galaxy=0.3, star=0.5, whitedwarf=0.0, binarystar=0.0)
    assert dr4 and dr4 == pytest.approx(dr3)  # same three probabilities, same prior numbers: the same evidence
    z = 0.2 / 0.000989 + 0.3 / 0.000198 + 0.5 / 0.998813
    assert dr4["QSO"] == pytest.approx((0.2 / 0.000989) / z)


def test_stage3_ruwe_weight_uses_the_threshold_of_the_release_of_the_rows(tmp_path):
    """The one RUWE decision of ADDENDUM 2b has two readers; this is the stage-3 one: min(1, threshold / RUWE) with the threshold of the release the Gaia columns come from
    (DR3 and a table without a release column keep 1.4, so the DR3 files do not change)."""
    S3 = _load(V2 / "Preprocess" / "03_extract_features.py", "t_stage3_ruwe")
    ruwe = [1.0, 1.3, 2.8]
    base = {"object_id": ["a", "b", "c"], "catalogs": ["Gaia DR3"] * 3, "gaia_dr3__ruwe": ruwe}
    rules = V2 / "Preprocess" / "classification_rules.csv"

    def weights(name, extra):
        path = tmp_path / f"{name}.csv"
        pd.DataFrame({**base, **extra}).to_csv(path, index=False)
        S3.run(path, rules, tmp_path / f"{name}_f.csv")
        return pd.read_csv(tmp_path / f"{name}_f.csv")["catalog_confidence_gaia_astrometry"].to_numpy()

    assert np.allclose(weights("dr4", {"gaia_dr3__gaia_release": ["DR4"] * 3}), [1.0, 1.158488 / 1.3, 1.158488 / 2.8])  # above the DR4 threshold from 1.158488 on
    assert np.allclose(weights("dr3", {"gaia_dr3__gaia_release": ["DR3"] * 3}), [1.0, 1.0, 0.5])
    assert np.allclose(weights("norel", {}), [1.0, 1.0, 0.5])  # no release column: DR3
