"""The tools of the residual-QSO-label dissection (task "어", 2.62.16): small synthetic cases with known answers, and the committed results held to the numbers the README states."""

import importlib.util
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

V2 = Path(__file__).resolve().parents[2]
D = V2 / "benchmark" / "lowlat_qso"
RES = D / "results_2026-11-30_ls_residual"
sys.path.insert(0, str(D))
sys.path.insert(0, str(V2 / "benchmark"))


def load(name):
    spec = importlib.util.spec_from_file_location(name, D / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


DS = load("dissect_ls_cones")
SKY = load("ls_band_coverage_sky")
MASK = load("mask_ls_bands")


def frame(**cols):
    n = len(next(iter(cols.values())))
    base = dict(catalogs=["AllWISE|DESI Legacy Surveys DR10"] * n)
    base.update(cols)
    return pd.DataFrame(base)


def test_the_bands_of_a_legacy_surveys_row_are_the_ones_with_a_flux():
    c = frame(
        desi_legacy_surveys_dr10__flux_g=[0.0, 1.2, 0.0, 0.0],
        desi_legacy_surveys_dr10__flux_r=[0.0, 2.2, 0.0, 0.0],
        desi_legacy_surveys_dr10__flux_i=[0.0, -9999.0, 0.0, 0.0],
        desi_legacy_surveys_dr10__flux_z=[3.0, 4.0, 0.0, 5.0],
    )
    c.loc[3, "catalogs"] = "AllWISE"  # no Legacy Surveys row at all
    out = DS.ls_bands(c)
    assert list(out) == ["z", "griz", "no optical band", "none"]  # -9999 is a value (the viewer's missing marker is a non-zero number): it counts as a band, as in the real data


def test_the_z_magnitude_uses_the_milky_way_transmission_and_needs_a_positive_flux():
    c = frame(desi_legacy_surveys_dr10__flux_z=[10.0, -1.0, 0.0], desi_legacy_surveys_dr10__mw_transmission_z=[1.0, 0.9, 0.9])
    z = DS.ls_z_mag(c)
    assert z.iloc[0] == pytest.approx(20.0) and np.isnan(z.iloc[1]) and np.isnan(z.iloc[2])
    c2 = frame(desi_legacy_surveys_dr10__flux_z=[10.0], desi_legacy_surveys_dr10__mw_transmission_z=[0.5])
    assert DS.ls_z_mag(c2).iloc[0] == pytest.approx(22.5 - 2.5 * np.log10(10.0 / 0.5))  # flux / transmission: 19.247


def test_the_r_bins_are_those_of_faint_cost():
    r = pd.Series([19.0, 20.0, 20.5, 22.99, 23.0, 30.0, np.nan])
    assert list(DS.rlabel(r)[:6]) == ["<20", "20-21", "20-21", "22-23", "23-24", ">=24"] and pd.isna(DS.rlabel(r).iloc[6])


def test_the_observable_reading_takes_the_first_rule_that_applies():
    row = dict(has_gaia=True, parallax_snr=5.0, log10_fpm0=-1.0, spec_class="QSO", ls_type="REX", w12=1.2)
    assert DS.reading(pd.Series(row)).startswith("star-like")
    row.update(parallax_snr=0.5)
    assert DS.reading(pd.Series(row)) == "spectrum: QSO"  # a spectrum decides before the morphology
    row.update(spec_class="")
    assert DS.reading(pd.Series(row)).startswith("galaxy-like (LS REX")
    row.update(ls_type="PSF")
    assert DS.reading(pd.Series(row)).startswith("AGN colour")
    row.update(w12=0.3)
    assert DS.reading(pd.Series(row)) == "point-like undetermined"
    row.update(has_gaia=True, parallax_snr=0.5, log10_fpm0=-5.0, w12=1.5)
    assert DS.reading(pd.Series(row)).startswith("star-like")  # a proper motion that fails the zero-motion density cut


def test_by_r_counts_objects_with_an_r_and_the_labels_among_them():
    allr = pd.DataFrame(dict(ls_r=[19.5, 20.5, 20.7, 22.5, np.nan], base_qso=[False, True, False, True, True], s2_qso=[False, True, False, False, True]))
    t = DS.by_r(allr, area=0.1, prefix="cones")
    assert list(t.objects) == [1, 2, 0, 1, 0, 0] and list(t.base_labels) == [0, 1, 0, 1, 0, 0] and list(t.surveys2_labels) == [0, 1, 0, 0, 0, 0]
    assert t.loc["20-21", "objects_per_deg2"] == pytest.approx(20.0) and t.loc["20-21", "surveys2_rate_per_1000_objects"] == pytest.approx(500.0)  # the NaN-r object is in no bin


def test_the_cosmos_side_is_the_decision_table_input_over_the_26_fields_of_6_arcmin():
    t = DS.cosmos_tables(D / "results_2026-11-30" / "inputs")
    assert DS.COSMOS_AREA_DEG2 == pytest.approx(26 * np.pi * 36 / 3600.0)
    assert int(t.loc["20-21", "objects"]) == 3000 and int(t.loc["20-21", "surveys2_labels"]) == 48 and t.loc["20-21", "surveys2_rate_per_1000_objects"] == pytest.approx(16.0)


def test_galactic_latitude_and_the_random_points_of_the_sky_tool():
    assert SKY.gal_b(192.85948, 27.12825) == pytest.approx(90.0, abs=1e-6)  # the north Galactic pole
    assert abs(SKY.gal_b(266.405, -28.936)) < 0.1  # the Galactic centre
    p = SKY.draw(12, seed=1, min_abs_b=45.0)
    assert p == SKY.draw(12, seed=1, min_abs_b=45.0) and p != SKY.draw(12, seed=2, min_abs_b=45.0)
    assert all(abs(SKY.gal_b(ra, dec)) > 45 and -60 <= dec <= 30 for ra, dec in p)


def test_the_sky_tool_tallies_the_bands_of_every_row(tmp_path):
    d = tmp_path / "p00"
    d.mkdir()
    pd.DataFrame(dict(flux_g=[0, 1, 0], flux_r=[0, 1, 0], flux_i=[0, 0, 0], flux_z=[2, 3, 0], release=10000)).to_csv(d / "desi_legacy_ra1_dec2_r3arcmin.csv", index=False)
    t = SKY.tally(tmp_path, [(1.0, 2.0)])
    assert dict(zip(t.bands, t.ls_rows)) == {"z": 1, "grz": 1, "none": 1}


def test_the_mask_zeroes_exactly_the_g_r_i_columns_and_never_the_z_ones():
    assert not any(c.endswith("_z") for c in MASK.ZERO) and not any(c.startswith("mw_transmission") for c in MASK.ZERO)
    assert {"flux_g", "flux_r", "flux_i", "nobs_g", "nobs_r", "nobs_i"} <= set(MASK.ZERO)


# ---- the committed results are what the README says -----------------------------------------------------------------------------------------------------------------------------------------


def test_the_recollected_cones_reproduce_the_committed_labels_region_by_region():
    r = pd.read_csv(RES / "cones" / "reproduction.csv")
    assert len(r) == 14 and (r.base_not_sample == r.committed_base).all() and (r.surveys2_not_sample == r.committed_surveys2).all()
    assert int(r.base_not_sample.sum()) == 99 and int(r.surveys2_not_sample.sum()) == 46


def test_the_survivors_are_mostly_z_only_rows_and_the_rows_say_so():
    o = pd.read_csv(RES / "cones" / "objects.csv")
    s = o[o.survivor]
    assert len(o) == 99 and len(s) == 46 and int((s.ls_bands == "z").sum()) == 31
    cov = pd.read_csv(RES / "cones" / "by_band_coverage.csv").set_index("ls_bands")
    assert int(cov.loc["z", "ls_rows"]) == 2989 and int(cov.loc["z", "surveys2_labels"]) == 31 and int(cov.ls_rows.sum()) == 11667
    full = cov.loc[["griz", "grz"]]
    assert full.surveys2_labels.sum() / full.ls_rows.sum() < cov.loc["z", "surveys2_labels"] / cov.loc["z", "ls_rows"] / 4  # z-only rows: more than 4 times the label rate of the g, r, z rows
    assert int((s.prior_qso_magnitude >= 0.9999).sum()) == 33 and int(s.qso_voter_ids.fillna("").str.contains("LS-CKNN-001").sum()) == 45


def test_the_mask_test_and_the_sky_tally_hold_the_numbers_of_the_readme():
    m = pd.read_csv(RES / "mask_test" / "mask_test.csv").set_index("region").loc["all"]
    assert (m.original_base, m.original_surveys2, m.masked_base, m.masked_surveys2, m.masked_surveys2_without_magnitude_prior) == (15, 10, 165, 57, 55)
    sky = pd.read_csv(RES / "sky_coverage" / "coverage_total.csv").set_index("bands")
    assert int(sky.ls_rows.sum()) == 25363 and "z" not in sky.index  # no z-only row at |b| > 45 deg in the 24 random cones


def test_the_sky_tally_does_not_count_a_missing_flux_as_a_band():
    """2.62.16 review: ``NaN != 0`` is true; the sky tally counted an empty flux cell as a detection, unlike ``dissect_ls_cones.ls_bands`` (which fills it with 0)."""
    row = pd.Series({"flux_g": np.nan, "flux_r": np.nan, "flux_i": np.nan, "flux_z": 12.0})
    assert SKY.bands(row) == "z"
    assert SKY.bands(pd.Series({"flux_g": 0.0, "flux_r": 3.0, "flux_z": 4.0})) == "rz" and SKY.bands(pd.Series({"flux_g": np.nan})) == "none"


def test_a_sky_point_whose_legacy_surveys_request_failed_stays_retryable_and_is_reported(tmp_path):
    """Codex review of 2.62.16: the controller returns 0 also when a collector failed; ``done`` was written anyway and ``tally`` dropped the point without a word."""
    ok, bad, empty = tmp_path / "p00", tmp_path / "p01", tmp_path / "p02"
    for d, status in ((ok, "ok"), (bad, "timeout"), (empty, "empty")):
        d.mkdir()
        pd.DataFrame({"collector": ["desi_legacy"], "status": [status]}).to_csv(d / "collection_summary_x.csv", index=False)
    assert SKY.ls_status(ok) == "ok" and SKY.ls_status(bad) == "timeout" and SKY.ls_status(tmp_path) is None
    pd.DataFrame({"flux_g": [1.0], "flux_r": [1.0], "flux_z": [1.0], "release": [10000]}).to_csv(ok / "desi_legacy_x.csv", index=False)
    (ok / "done").write_text("ok")
    (empty / "done").write_text("empty")  # p01 (timeout) is not marked done
    t = SKY.tally(tmp_path, [(10.0, -50.0), (20.0, -50.0), (30.0, -50.0)]).set_index("point")
    assert t.loc[0, "bands"] == "grz" and t.loc[1, "bands"] == "not collected" and t.loc[2, "bands"] == "no LS row"


def test_the_dissection_reads_ls_ids_exactly_and_counts_only_top_level_objects(tmp_path):
    """Codex review of 2.62.16: an ls_id column with empty cells was read as float (DR10 ids are above 2**53); fragment children were counted as independent objects."""
    ids = ["10995116277760001", "10995116277760003", ""]
    pd.DataFrame({"object_id": ["O1", "O2", "O3"], "ls_id": ids, "parent_object_id": ["", "", "O1"], "primary_class": ["QSO", "STAR", "GALAXY"]}).to_csv(tmp_path / "classified_objects.csv", index=False)
    c = DS.read_classified(tmp_path)
    assert list(c.ls_id[:2]) == ids[:2]  # exact, not 1.0995116277760002e+16
    assert list(DS.top_level(c).object_id) == ["O1", "O2"]


def test_a_sky_point_with_a_header_only_catalogue_is_kept_with_zero_rows(tmp_path):
    """Codex review of 2.62.16: a successful empty query writes a header-only CSV; the point disappeared from the tally (and an all-empty sample had no ``bands`` column)."""
    d = tmp_path / "p00"
    d.mkdir()
    pd.DataFrame(columns=["flux_g", "flux_r", "flux_z", "release"]).to_csv(d / "desi_legacy_x.csv", index=False)
    (d / "done").write_text("empty")
    t = SKY.tally(tmp_path, [(10.0, -50.0)])
    assert list(t.bands) == ["no LS row"] and list(t.ls_rows) == [0]
