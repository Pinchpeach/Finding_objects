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
        assert not [c for c in prod.columns if c not in have], (key, prod.table)
        assert "source_id" in have
    assert {c["name"] for c in LIVE["vari_classifier_result"]} >= {"classifier_name"}  # the 'Ovr' condition names a real column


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
