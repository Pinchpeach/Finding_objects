"""E7 value-free checks: LS r-less fractions, stored evidence rows, sdss_sky train r-less counts.  Synthetic tables, one definition per test."""

import gzip
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "benchmark"))
import e7_value_free_checks as E  # noqa: E402

NAN = float("nan")


def ls(g=NAN, r=NAN, i=NAN, z=NAN, parent=None, oid=None, cls="STAR"):
    return {"object_id": oid, "parent_object_id": parent, "primary_class": cls, "std_mag__ls_g": g, "std_mag__ls_r": r, "std_mag__ls_i": i, "std_mag__ls_z": z}


def write_field(root: Path, name: str, rows: list[dict], evidence_ids=None) -> Path:
    folder = root / name
    folder.mkdir(parents=True)
    with gzip.open(folder / E.OBJECTS_FILE, "wt") as f:
        pd.DataFrame(rows).to_csv(f, index=False)
    if evidence_ids is not None:
        with gzip.open(folder / E.EVIDENCE_FILE, "wt") as f:
            pd.DataFrame({"object_id": evidence_ids, "evidence_json": "[]"}).to_csv(f, index=False)
    return folder


def test_each_count_follows_its_definition():
    top = pd.DataFrame([
        ls(g=20, r=19, i=19, z=19),  # complete
        ls(g=20, z=19),  # g and z, no r: r-less, and a g-z one
        ls(i=19),  # only i: r-less, but not g AND z
        ls(g=20, r=19),  # r and g: not r-less
        ls(),  # no LS magnitude at all: not an LS row, not r-less
    ])
    row = E.ls_band_row(top)
    assert (row["n_top"], row["n_ls"], row["n_r"], row["n_rless"], row["n_gz_no_r"]) == (5, 4, 2, 2, 1)
    assert row["ls_frac"] == pytest.approx(4 / 5)
    assert row["r_frac_of_ls"] == pytest.approx(2 / 4)
    assert row["rless_frac_of_ls"] == pytest.approx(2 / 4)


def test_a_field_without_any_ls_magnitude_has_nan_fractions_not_zero_division():
    row = E.ls_band_row(pd.DataFrame([ls(), ls()]))
    assert row["n_ls"] == 0 and row["n_rless"] == 0
    assert np.isnan(row["r_frac_of_ls"]) and np.isnan(row["rless_frac_of_ls"]) and row["ls_frac"] == 0


def test_a_missing_ls_column_counts_as_no_magnitude():
    # a field table without the r column at all (as a field outside the footprint can be stored): g present, r column absent -> r-less
    top = pd.DataFrame({"std_mag__ls_g": [20.0, 21.0]})
    row = E.ls_band_row(top)
    assert (row["n_ls"], row["n_r"], row["n_rless"]) == (2, 0, 2)


def test_component_rows_are_not_counted_and_blank_parents_are_top_level(tmp_path):
    rows = [ls(g=20, z=19, oid="a"), ls(g=20, r=19, oid="b"), ls(g=20, z=19, parent="a", oid="a.1"), ls(g=20, z=19, parent="a", oid="a.2"), ls(g=20, z=19, parent="  ", oid="c")]
    write_field(tmp_path, "f1", rows)
    t = E.field_ls_table(tmp_path)
    assert t.loc[0, "n_top"] == 3  # a, b and the blank-parent row c; the two components of a are left out
    assert t.loc[0, "n_rless"] == 2 and t.loc[0, "n_r"] == 1


def test_only_parent_and_ls_columns_are_read(tmp_path):
    poison = [dict(ls(g=20, z=19, oid="a"), spectroscopic_class="POISON", truth_class="POISON")]
    folder = write_field(tmp_path, "f1", poison)
    frame = E.read_ls_columns(folder / E.OBJECTS_FILE)
    assert set(frame.columns) == {"parent_object_id", "std_mag__ls_g", "std_mag__ls_r", "std_mag__ls_i", "std_mag__ls_z"}


def test_a_folder_without_fields_stops(tmp_path):
    with pytest.raises(SystemExit):
        E.field_ls_table(tmp_path)


def test_evidence_storage_counts_stored_rows_and_our_qso_labels(tmp_path):
    rows = [
        ls(g=20, z=19, oid="q1", cls="QSO"),  # r-less QSO with evidence
        ls(g=20, z=19, oid="q2", cls="QSO"),  # r-less QSO without evidence
        ls(g=20, r=19, oid="q3", cls="QSO"),  # QSO with r, with evidence
        ls(g=20, z=19, oid="s1", cls="STAR"),  # not a QSO
        ls(g=20, z=19, parent="q1", oid="q1.1", cls="QSO"),  # component of q1: not counted
    ]
    row = E.evidence_storage_row(pd.DataFrame(rows), pd.Series(["q1", "q3", "s1", "zzz"]))
    assert row == {"n_obj": 5, "n_top": 4, "n_evidence_rows": 4, "n_qso": 3, "n_qso_with_evidence": 2, "n_qso_rless": 2, "n_qso_rless_with_evidence": 1}


def test_evidence_rows_are_counted_as_stored_not_as_distinct_ids():
    row = E.evidence_storage_row(pd.DataFrame([ls(g=20, z=19, oid="q1", cls="QSO")]), pd.Series(["q1", "q1", "other"]))
    assert row["n_evidence_rows"] == 3 and row["n_qso_with_evidence"] == 1


def test_evidence_storage_table_handles_a_missing_evidence_file(tmp_path):
    write_field(tmp_path, "with", [ls(g=20, z=19, oid="q1", cls="QSO")], evidence_ids=["q1"])
    write_field(tmp_path, "without", [ls(g=20, z=19, oid="q9", cls="QSO")])
    t = E.evidence_storage_table(tmp_path).set_index("field")
    assert bool(t.loc["with", "has_evidence_file"]) and not bool(t.loc["without", "has_evidence_file"])
    assert t.loc["with", "n_qso_rless_with_evidence"] == 1 and t.loc["without", "n_evidence_rows"] == 0 and t.loc["without", "n_qso_rless_with_evidence"] == 0


@pytest.mark.parametrize("name,pool", [("bsgp_354m25", "sgp"), ("bngp_150m02", "ngp"), ("bs82_059m01", "s82"), ("bsth_302m32", "sth"), ("blam_263p09", "lam"), ("gc_m10", "special"), ("sfr_chaii", "special"), ("lmc_outer_nw", "special")])
def test_the_pool_comes_from_the_field_name(name, pool):
    assert E.pool_of(name) == pool


def sky_frames():
    manifest = pd.DataFrame({
        "benchmark_id": ["a", "b", "c", "d", "e", "f", "g"],
        "split": ["train", "train", "train", "train", "train", "test", "calibration"],
        "has_gaia_dr3": [True, True, False, True, True, True, True],
    })
    gal_b = pd.DataFrame({"benchmark_id": list("abcdefg"), "gal_b": [30.0, -20.0, 19.99, -45.0, 60.0, 5.0, 5.0]})
    ls = pd.DataFrame({  # a: g,z no r | b: g,i,z no r | c: i only | d: complete | e: no LS row | f,g: other splits
        "benchmark_id": ["a", "b", "c", "d", "f", "g"],
        "flux_ivar_g": [1.0, 2.0, 0.0, 1.0, 1.0, 1.0],
        "flux_ivar_r": [0.0, NAN, 0.0, 1.0, 0.0, 0.0],
        "flux_ivar_i": [0.0, 1.0, 1.0, 1.0, 0.0, 0.0],
        "flux_ivar_z": [1.0, 1.0, 0.0, 1.0, 1.0, 1.0],
    })
    return manifest, gal_b, ls


def cell(t, lat, gaia, col):
    return int(t[(t.lat_bin == lat) & (t.has_gaia_dr3 == gaia)][col].iloc[0])


def test_sdss_sky_counts_per_latitude_bin_and_gaia_presence_with_the_boundary_in_the_high_bin():
    t = E.sdss_sky_train_table(*sky_frames())
    # train rows: a (|b| 30, Gaia), b (|b| 20 exactly, Gaia), c (|b| 19.99, no Gaia), d (|b| 45, Gaia), e (|b| 60, Gaia, no LS row)
    assert cell(t, "|b|>=20", True, "n") == 4 and cell(t, "|b|<20", False, "n") == 1
    assert cell(t, "|b|>=20", True, "n_ls") == 3  # e has no LS row
    assert cell(t, "|b|>=20", True, "n_rless_gz") == 2  # a and b (|b| = 20 is high latitude)
    assert cell(t, "|b|<20", False, "n_rless_gz") == 0 and cell(t, "|b|<20", False, "n_rless_any") == 1  # c: i only
    tot = t[t.lat_bin == "all"].iloc[0]
    assert (tot.n, tot.n_ls, tot.n_rless_gz, tot.n_rless_any) == (5, 4, 2, 3)


def test_other_splits_are_never_counted():
    m, b, ls_ = sky_frames()
    t = E.sdss_sky_train_table(m, b, ls_, split="train")
    assert int(t[t.lat_bin == "all"]["n"].iloc[0]) == 5  # f (test) and g (calibration) are out although they have LS rows
    t2 = E.sdss_sky_train_table(m, b, ls_, split="test")
    assert int(t2[t2.lat_bin == "all"]["n"].iloc[0]) == 1


def test_a_zero_or_missing_ivar_is_not_an_observed_band():
    m, b, ls_ = sky_frames()
    ls_.loc[ls_.benchmark_id == "a", "flux_ivar_z"] = NAN  # a: z not observed any more -> no longer g AND z
    t = E.sdss_sky_train_table(m, b, ls_)
    assert int(t[t.lat_bin == "all"]["n_rless_gz"].iloc[0]) == 1 and int(t[t.lat_bin == "all"]["n_rless_any"].iloc[0]) == 3


def test_an_ls_row_without_any_observed_band_is_not_an_r_less_object():
    m, b, ls_ = sky_frames()
    m = pd.concat([m, pd.DataFrame({"benchmark_id": ["h"], "split": ["train"], "has_gaia_dr3": [True]})])
    b = pd.concat([b, pd.DataFrame({"benchmark_id": ["h"], "gal_b": [50.0]})])
    ls_ = pd.concat([ls_, pd.DataFrame({"benchmark_id": ["h"], "flux_ivar_g": [0.0], "flux_ivar_r": [0.0], "flux_ivar_i": [0.0], "flux_ivar_z": [0.0]})])
    tot = E.sdss_sky_train_table(m, b, ls_).query("lat_bin == 'all'").iloc[0]
    assert (tot.n, tot.n_ls, tot.n_rless_gz, tot.n_rless_any) == (6, 5, 2, 3)  # h has an LS row (n_ls counts it) but no band was observed: not r-less


def test_two_ls_rows_of_one_object_stop_the_tool():
    m, b, ls_ = sky_frames()
    with pytest.raises(ValueError, match="more than one LS row"):
        E.sdss_sky_train_table(m, b, pd.concat([ls_, ls_.iloc[[0]]]))


def test_a_train_row_without_gal_b_stops_the_tool():
    m, b, ls_ = sky_frames()
    with pytest.raises(ValueError, match="no gal_b"):
        E.sdss_sky_train_table(m, b[b.benchmark_id != "a"], ls_)


def test_main_writes_the_tables_and_run_info_and_reads_no_truth_class(tmp_path):
    a, b, sky = tmp_path / "a", tmp_path / "b", tmp_path / "sky"
    write_field(a, "sgp_1", [ls(g=20, z=19, oid="x1", cls="QSO"), ls(g=20, r=19, oid="x2")])
    write_field(b, "bsgp_1", [ls(g=20, z=19, oid="q1", cls="QSO"), ls(g=20, z=19, oid="q2", cls="QSO")], evidence_ids=["q1"])
    write_field(b, "gc_m10", [ls(g=20, r=19, oid="s1")], evidence_ids=[])
    (sky / "catalog_features").mkdir(parents=True)
    m, gb, lf = sky_frames()
    m.assign(truth_class="POISON").to_csv(sky / "manifest.csv", index=False)
    gb.assign(truth_class="POISON").to_csv(sky / "truth.csv", index=False)
    with gzip.open(sky / "catalog_features" / "desi_legacy_trd.csv.gz", "wt") as f:
        lf.assign(flux_r="POISON").to_csv(f, index=False)
    out = tmp_path / "out"
    assert E.main(["--set-a", str(a), "--set-b", str(b), "--sdss-sky", str(sky), "--out", str(out)]) == 0
    for name in ("set_a_ls_bands.csv", "set_b_ls_bands.csv", "set_b_evidence_storage.csv", "set_b_field_pools.csv", "sdss_sky_train_rless.csv", "definitions.json", "run_info.json"):
        assert (out / name).exists(), name
    store = pd.read_csv(out / "set_b_evidence_storage.csv").set_index("field")
    assert store.loc["bsgp_1", "n_qso_rless"] == 2 and store.loc["bsgp_1", "n_qso_rless_with_evidence"] == 1
    pools = pd.read_csv(out / "set_b_field_pools.csv").set_index("field")["pool"].to_dict()
    assert pools == {"bsgp_1": "sgp", "gc_m10": "special"}
    sky_out = pd.read_csv(out / "sdss_sky_train_rless.csv")
    assert "POISON" not in sky_out.to_csv() and int(sky_out[sky_out.lat_bin == "all"]["n_rless_gz"].iloc[0]) == 2
    assert json.loads((out / "run_info.json").read_text())["status"] == "ok"
