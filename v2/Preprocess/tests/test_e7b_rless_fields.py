"""E7b: stored default-arm labels in the fields without LS r.  Synthetic fields, one definition per test."""

import gzip
import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "benchmark"))
import e7b_rless_fields as F  # noqa: E402

NAN = float("nan")
LS = F.LS


def flux_for(zmag):
    """nanomaggies of an AB magnitude: m = 22.5 - 2.5 log10 f"""
    return 10 ** ((22.5 - zmag) / 2.5)


def obj(cls="STAR", z=21.0, t=1.0, ltype="PSF", g=19.0, r=NAN, ra=10.0, dec=-30.0, parent=None, lsg=20.0, lsz=20.0):
    return {"parent_object_id": parent, "primary_class": cls, "ra": ra, "dec": dec, "gaia_dr3__phot_g_mean_mag": g, "std_mag__ls_g": lsg, "std_mag__ls_r": r, "std_mag__ls_i": NAN, "std_mag__ls_z": lsz,
            f"{LS}flux_z": flux_for(z) if z is not None else NAN, f"{LS}mw_transmission_z": t, f"{LS}type": ltype}


def make_field(root: Path, name: str, rows: list[dict], radius=12.0, ra=150.0, dec=2.0):
    folder = root / name
    folder.mkdir(parents=True)
    (folder / "field.json").write_text(json.dumps({"ra": ra, "dec": dec, "radius_arcmin": radius}))
    with gzip.open(folder / F.OBJECTS_FILE, "wt") as f:
        pd.DataFrame(rows).to_csv(f, index=False)
    return folder


def test_z_ab_follows_the_definition_and_guards_the_transmission():
    z = F.z_ab(pd.Series([1.0, 10.0, 0.0, -3.0, NAN, 1.0, 1.0, 1.0]), pd.Series([1.0, 1.0, 1.0, 1.0, 1.0, 0.5, 0.0, 1.3]))
    assert z[0] == pytest.approx(22.5) and z[1] == pytest.approx(20.0)
    assert np.isnan(z[2]) and np.isnan(z[3]) and np.isnan(z[4])  # a flux that is not positive has no magnitude
    assert z[5] == pytest.approx(22.5 - 2.5 * math.log10(2.0))  # dereddened flux = flux / t: brighter than the observed one
    assert z[6] == pytest.approx(22.5) and z[7] == pytest.approx(22.5)  # t = 0 and t = 1.3 are outside (0, 1.2]: counted as 1


def test_transmission_at_the_edges_of_the_allowed_range():
    z = F.z_ab(pd.Series([1.0, 1.0]), pd.Series([1.2, 1e-9]))
    assert z[0] == pytest.approx(22.5 - 2.5 * math.log10(1 / 1.2)) and z[1] == pytest.approx(22.5 - 2.5 * math.log10(1e9))


def test_the_densities_use_the_whole_cap_the_depth_limit_and_top_level_objects_only(tmp_path):
    rows = [
        obj("QSO", z=22.0), obj("QSO", z=22.69), obj("QSO", z=22.7), obj("QSO", z=23.5),  # 22.7 itself is NOT below the limit
        obj("QSO", z=22.0, r=20.0),  # has r: counted in D_qso, not in D_qso_rless
        obj("QSO", z=22.0, parent="x"),  # component row: ignored
        obj("STAR", z=21.0, g=NAN),
    ]
    row = F.field_row(make_field(tmp_path, "f", rows), 0.9, 0.99)
    area = F.Q.cap_area_deg2(12.0)
    assert (row["n_top"], row["n_qso_all"], row["n_qso_deep"], row["n_qso_rless_deep"]) == (6, 5, 3, 2)
    assert row["D_qso"] == pytest.approx(3 / area) and row["D_qso_rless"] == pytest.approx(2 / area)
    assert (row["n_gaia"], row["D_gaia"]) == (5, pytest.approx(5 / area))  # the STAR without G and the component are not counted
    assert row["n_rless_deep"] == 3  # the two QSO labels below 22.7 and the STAR (no r, z 21): the object with r, the 22.7 and 23.5 ones and the component are not


def test_r_less_counts_only_objects_with_g_i_or_z_and_no_r(tmp_path):
    rows = [obj("QSO", z=21.0, lsg=NAN, lsz=NAN),  # no LS magnitude at all: not r-less
            obj("QSO", z=21.0), obj("QSO", z=21.0, r=20.0)]
    row = F.field_row(make_field(tmp_path, "f", rows), 1.0, 1.0)
    assert row["n_qso_rless_all"] == 1 and row["n_rless_deep"] == 1 and row["n_qso_deep"] == 3


def test_types_are_counted_per_group_with_other_for_everything_else(tmp_path):
    rows = [obj("QSO", ltype="PSF"), obj("QSO", ltype=" rex "), obj("QSO", ltype="DUP"), obj("QSO", ltype=None), obj("QSO", ltype="SER", r=20.0),
            obj("GALAXY", ltype="EXP"), obj("STAR", ltype="PSF")]
    row = F.field_row(make_field(tmp_path, "f", rows), 1.0, 1.0)
    assert (row["qso_deep_type_psf"], row["qso_deep_type_rex"], row["qso_deep_type_ser"], row["qso_deep_type_other"]) == (1, 1, 1, 2)
    assert (row["qso_rless_deep_type_psf"], row["qso_rless_deep_type_rex"], row["qso_rless_deep_type_ser"], row["qso_rless_deep_type_other"]) == (1, 1, 0, 2)  # SER has an r: not r-less
    assert (row["rless_deep_type_exp"], row["rless_deep_type_psf"]) == (1, 2)  # the reference group holds every r-less object at the depth


def test_neighbours_within_one_arcsec_count_objects_and_pairs():
    off = lambda arcsec: arcsec / 3600.0  # noqa: E731
    ra = [10.0, 10.0 + off(0.5), 10.0 + off(5.0), 20.0, 20.0 + off(1.5)]
    dec = [0.0] * 5
    n_obj, n_pair = F.neighbour_counts(ra, dec, [True, True, True, True, True])
    assert (n_obj, n_pair) == (2, 1)  # objects 0 and 1 are a pair; 2 (5 arcsec) and the 1.5 arcsec pair at ra 20 are not
    n_obj, n_pair = F.neighbour_counts(ra, dec, [True, False, False, False, False])
    assert (n_obj, n_pair) == (1, 1)  # the unflagged neighbour makes the flagged object count; the pair is counted once
    assert F.neighbour_counts(ra, dec, [False] * 5) == (0, 0)
    assert F.neighbour_counts(ra, dec, [False, False, True, True, True]) == (0, 0)


def test_the_separation_is_a_great_circle_distance_at_high_declination_and_across_ra_zero():
    # 0.9 arcsec on the sky at dec 80: a difference of ra of 0.9/cos(80 deg) arcsec; a flat |d ra| < 1 arcsec test would miss it
    dra = 0.9 / 3600.0 / math.cos(math.radians(80.0))
    assert F.neighbour_counts([30.0, 30.0 + dra], [80.0, 80.0], [True, True]) == (2, 1)
    assert F.neighbour_counts([30.0, 30.0 + 2.5 * dra], [80.0, 80.0], [True, True]) == (0, 0)  # 2.25 arcsec
    assert F.neighbour_counts([359.9999, 0.0000], [0.0, 0.0], [True, True]) == (2, 1)  # 0.36 arcsec across ra = 0
    assert F.neighbour_counts([10.0, 10.0], [0.0, 0.0], [True, True]) == (2, 1)  # identical positions are a pair


def test_one_object_with_two_neighbours_counts_once_but_two_pairs():
    off = 0.4 / 3600.0
    assert F.neighbour_counts([10.0, 10.0 + off, 10.0 - off], [0.0] * 3, [True, False, False]) == (1, 2)


def test_the_depth_limited_neighbour_count_keeps_all_objects_as_neighbours(tmp_path):
    off = 0.5 / 3600.0
    rows = [obj("QSO", z=22.0, ra=10.0), obj("STAR", z=24.0, ra=10.0 + off),  # the neighbour is far below the depth limit but is still a neighbour
            obj("QSO", z=23.5, ra=40.0), obj("STAR", z=21.0, ra=40.0 + off)]  # a QSO below the limit: counted only without the depth limit
    row = F.field_row(make_field(tmp_path, "f", rows), 1.0, 1.0)
    assert (row["qso_rless_all_with_neighbour_1as"], row["qso_rless_all_pairs_1as"]) == (2, 2)
    assert (row["qso_rless_deep_with_neighbour_1as"], row["qso_rless_deep_pairs_1as"]) == (1, 1)


def test_a_component_row_is_not_a_neighbour(tmp_path):
    off = 0.3 / 3600.0
    rows = [obj("QSO", ra=10.0), obj("QSO", ra=10.0 + off, parent="x")]
    row = F.field_row(make_field(tmp_path, "f", rows), 1.0, 1.0)
    assert row["qso_rless_all_with_neighbour_1as"] == 0


def test_z_bins_have_closed_lower_and_open_upper_edges_and_count_the_qso_share(tmp_path):
    rows = [obj("QSO", z=19.0), obj("STAR", z=19.99), obj("QSO", z=20.0), obj("STAR", z=20.5), obj("QSO", z=21.0), obj("QSO", z=21.49), obj("STAR", z=21.5),
            obj("QSO", z=22.69), obj("QSO", z=22.7), obj("QSO", z=None), obj("QSO", z=20.5, r=20.0)]  # no z; r observed
    row = F.field_row(make_field(tmp_path, "f", rows), 1.0, 1.0)
    assert (row["n_rless_z_lt20"], row["n_qso_of_rless_z_lt20"]) == (2, 1)
    assert (row["n_rless_z_20_21"], row["n_qso_of_rless_z_20_21"]) == (2, 1)  # 20.0 is in, 21.0 is not
    assert (row["n_rless_z_21_21.5"], row["n_qso_of_rless_z_21_21.5"]) == (2, 2)  # 21.0 in; 21.5 is not
    assert (row["n_rless_z_21.5_22.7"], row["n_qso_of_rless_z_21.5_22.7"]) == (2, 1)  # 21.5 in; 22.7 is not


def test_prior_columns_are_reported_when_the_table_has_them_and_absent_when_not(tmp_path):
    rows = [dict(obj("QSO"), prior_c1b=0.2), dict(obj("QSO"), prior_c1b=0.4), dict(obj("QSO"), prior_c1b=0.9)]
    row = F.field_row(make_field(tmp_path, "with", rows), 1.0, 1.0)
    assert row["prior_columns_stored"] == "prior_c1b" and row["median_prior_c1b"] == pytest.approx(0.4)
    row2 = F.field_row(make_field(tmp_path, "without", [obj("QSO")]), 1.0, 1.0)
    assert row2["prior_columns_stored"] == ""


def test_spearman_is_a_rank_correlation_with_leave_one_out_and_a_judgeable_flag():
    t = pd.DataFrame({"D_qso": [100, 90, 80, 70, 60, 50, 40, 30, 20, 10], "D_gaia": [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]})
    s = F.spearman(t)
    assert s["rho"] == pytest.approx(-1.0) and s["n_fields"] == 10 and s["judgeable"] is True and s["loo_min"] == pytest.approx(-1.0) and s["loo_max"] == pytest.approx(-1.0)
    t["D_qso"] = [1, 5, 2, 4, 3, 10, 6, 9, 7, 8]  # an arbitrary order: rho from the ranks, not from the values
    ref = pd.Series(t["D_qso"]).rank().corr(pd.Series(t["D_gaia"]).rank())
    assert F.spearman(t)["rho"] == pytest.approx(ref)
    small = F.spearman(t.head(7))
    assert small["n_fields"] == 7 and small["judgeable"] is False and not math.isnan(small["rho"])
    assert math.isnan(F.spearman(pd.DataFrame({"D_qso": [1, 1, 1, 1], "D_gaia": [1, 2, 3, 4]}))["rho"])  # no variation: no rho


def test_the_judgeable_flag_switches_at_exactly_eight_fields():
    t = pd.DataFrame({"D_qso": [5, 3, 4, 1, 2, 8, 7, 6], "D_gaia": range(8)})
    assert F.spearman(t)["judgeable"] is True and F.spearman(t.head(7))["judgeable"] is False


def test_leave_one_out_range_is_computed_without_each_field_in_turn():
    from scipy.stats import spearmanr

    t = pd.DataFrame({"D_qso": [1, 5, 2, 4, 3, 10, 6, 9, 7, 8], "D_gaia": [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]})
    expect = [spearmanr(t["D_qso"].drop(i), t["D_gaia"].drop(i)).statistic for i in range(10)]
    s = F.spearman(t)
    assert s["loo_min"] == pytest.approx(min(expect)) and s["loo_max"] == pytest.approx(max(expect))
    assert s["loo_min"] != s["loo_max"] and s["loo_min"] != pytest.approx(s["rho"])


def test_a_monotone_but_nonlinear_relation_gives_rho_minus_one_where_pearson_would_not():
    t = pd.DataFrame({"D_qso": [3000.0, 2000.0, 1000.0, 5.0, 4.0, 3.0, 2.0, 1.0], "D_gaia": [100, 200, 300, 4000, 5000, 6000, 7000, 8000]})
    assert F.spearman(t)["rho"] == pytest.approx(-1.0)
    assert np.corrcoef(t["D_qso"], t["D_gaia"])[0, 1] > -0.99


def test_ties_get_average_ranks():
    t = pd.DataFrame({"D_qso": [0.0, 0.0, 0.0, 10.0], "D_gaia": [4, 3, 2, 1]})
    ranks_x = pd.Series(t["D_qso"]).rank()  # 2, 2, 2, 4
    assert F.spearman(t)["rho"] == pytest.approx(ranks_x.corr(pd.Series(t["D_gaia"]).rank()))


def test_summary_subsets_follow_their_rules():
    t = pd.DataFrame({"D_qso": range(10), "D_gaia": range(10, 0, -1), "ls_frac": [0.9] * 5 + [0.5] * 5, "b_deg": [30, -30, 20.0, -20.0, 10, 5, -19.99, 0, 60, -60]})
    s = F.summary(t).set_index("subset")
    assert s.loc["all fields", "n_fields"] == 10 and s.loc["ls_frac >= 0.6", "n_fields"] == 5
    assert s.loc["|b| >= 20 deg", "n_fields"] == 6 and s.loc["|b| < 20 deg", "n_fields"] == 4  # |b| = 20 is high latitude, 19.99 is not
    t.loc[9, "ls_frac"] = 0.6  # exactly the limit is in (>=)
    assert F.summary(t).set_index("subset").loc["ls_frac >= 0.6", "n_fields"] == 6
    assert bool(s.loc["|b| < 20 deg", "judgeable"]) is False and bool(s.loc["all fields", "judgeable"]) is True


def test_a_field_without_any_z_flux_has_no_depth_and_is_counted_separately(tmp_path):
    rows = [obj("QSO", z=None), obj("QSO", z=None), obj("STAR", z=None), obj("QSO", z=21.0, r=20.0), obj("QSO", z=None, r=20.0)]  # three r-less objects without z flux, two objects with r
    row = F.field_row(make_field(tmp_path, "f", rows), 0.9, 1.0)
    area = F.Q.cap_area_deg2(12.0)
    assert (row["n_rless"], row["n_rless_z_defined"], row["n_rless_deep"], row["n_qso_rless_z_undefined"]) == (3, 0, 0, 2)
    assert row["D_qso_rless"] == 0.0 and row["D_qso_rless_all"] == pytest.approx(2 / area)  # the depth limit says 0, the same objects without a limit are 2
    assert row["D_qso_all"] == pytest.approx(4 / area) and row["D_qso"] == pytest.approx(1 / area)  # D_qso_all counts the QSO with r as well; D_qso only the one that is below the limit
    assert row["n_qso_rless_z_undefined"] == 2  # the QSO with r and without z is not r-less: not counted


def test_the_z_defined_flag_counts_a_non_positive_flux_as_undefined(tmp_path):
    rows = [obj("QSO", z=21.0), obj("QSO", z=None)]
    rows[1][f"{LS}flux_z"] = 0.0  # a flux of exactly 0 has no magnitude
    row = F.field_row(make_field(tmp_path, "f", rows), 1.0, 1.0)
    assert (row["n_rless"], row["n_rless_z_defined"], row["n_qso_rless_z_undefined"]) == (2, 1, 1)


def test_posthoc_summary_subsets_and_the_post_hoc_label():
    n = 12
    t = pd.DataFrame({"D_gaia": np.arange(n, 0, -1, dtype=float), "D_qso": np.arange(n, dtype=float), "D_qso_all": np.arange(n, dtype=float) * 2, "D_qso_rless_all": np.arange(n, 0, -1, dtype=float) * 3,
                      "n_rless_deep": [0] * 4 + [5] * 8, "b_deg": [30.0] * 5 + [10.0] * 3 + [-20.0, 19.99, -25.0, 5.0]})
    s = F.posthoc_summary(t).set_index("subset")
    assert set(s["status"]) == {"post hoc"}
    assert s.loc["z_AB defined (n_rless_deep > 0): D_qso", "n_fields"] == 8 and s.loc["all fields: D_qso_all (no depth limit)", "n_fields"] == 12
    assert s.loc["|b| >= 20 deg: D_qso_all", "n_fields"] == 7 and s.loc["|b| < 20 deg: D_qso_all", "n_fields"] == 5  # |b| = 20 counts as high latitude, 19.99 does not
    assert s.loc["all fields: D_qso_all (no depth limit)", "rho"] == pytest.approx(-1.0) and s.loc["all fields: D_qso_rless_all (no depth limit)", "rho"] == pytest.approx(1.0)  # each row uses its own column
    assert s.loc["z_AB defined (n_rless_deep > 0): D_qso", "x"] == "D_qso" and s.loc["all fields: D_qso_rless_all (no depth limit)", "x"] == "D_qso_rless_all"
    assert bool(s.loc["|b| < 20 deg: D_qso_all", "judgeable"]) is False and bool(s.loc["z_AB defined (n_rless_deep > 0): D_qso", "judgeable"]) is True


def test_main_selects_the_fields_without_r_and_writes_the_tables_and_run_info(tmp_path):
    root = tmp_path / "b"
    for name in ("fa", "fb", "fc", "fd"):
        make_field(root, name, [obj("QSO", z=21.0), obj("STAR", z=22.0)], ra=100.0 + 40 * "abcd".index(name[1]))
    bands = pd.DataFrame({"field": ["fa", "fb", "fc", "fd"], "ls_frac": [0.9, 0.8, 0.9, 0.7], "rless_frac_of_ls": [1.0, 0.6, 0.5, 0.02]})  # 0.5 is not > 0.5
    bands.to_csv(tmp_path / "bands.csv", index=False)
    out = tmp_path / "out"
    assert F.main(["--fields-root", str(root), "--ls-bands", str(tmp_path / "bands.csv"), "--out", str(out)]) == 0
    t = pd.read_csv(out / "rless_fields_default_arm.csv")
    assert list(t["field"]) == ["fa", "fb"]
    assert (out / "spearman_dqso_dgaia.csv").exists() and (out / "definitions.json").exists() and (out / "spearman_posthoc.csv").exists()
    assert json.loads((out / "run_info.json").read_text())["status"] == "ok"
