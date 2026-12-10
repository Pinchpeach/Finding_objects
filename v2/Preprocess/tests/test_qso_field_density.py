"""E5 (post-M2 exploration): per-field cumulative surface density of our QSO labels.  Synthetic fields, one definition per test."""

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
import qso_field_density as Q  # noqa: E402


def make_field(root: Path, name: str, rows: list[dict], ra=150.0, dec=2.0, radius=12.0, columns=None) -> Path:
    folder = root / name
    folder.mkdir(parents=True)
    (folder / "field.json").write_text(json.dumps({"ra": ra, "dec": dec, "radius_arcmin": radius}))
    frame = pd.DataFrame(rows)
    if columns is not None:
        frame = frame.reindex(columns=columns)
    with gzip.open(folder / "objects_blind.csv.gz", "wt") as f:
        frame.to_csv(f, index=False)
    return folder


def obj(cls="QSO", g=19.5, r=20.5, parent=None):
    return {"parent_object_id": parent, "primary_class": cls, "gaia_dr3__phot_g_mean_mag": g, "std_mag__ls_r": r}


def test_cap_area_is_the_exact_cap_not_pi_r_squared():
    a = Q.cap_area_deg2(12.0)
    assert a == pytest.approx(math.pi * 0.2**2, rel=1e-4)  # 0.1257 deg^2: for a small field the cap and the flat disc agree to 1e-4
    assert a != math.pi * 0.2**2  # ... but it is the cap expression, not the flat formula
    # the cap of 90 degrees is half the sky, 2 pi sr = 10313.2 deg^2: the flat formula would give 25 000 deg^2
    assert Q.cap_area_deg2(90 * 60) == pytest.approx(4 * math.pi * (180 / math.pi) ** 2 / 2, rel=1e-9)


def test_counts_top_level_qso_only_and_lists_component_rows_apart(tmp_path):
    rows = [obj("QSO", 19.0, 20.0), obj("QSO", 20.2, 21.5), obj("STAR", 18.0, 17.0), obj("QSO", 19.0, 20.0, parent="a"), obj("QSO", 19.0, 20.0, parent="b")]
    row = Q.field_row(make_field(tmp_path, "f1", rows))
    assert row["n_qso"] == 2
    assert row["n_top_objects"] == 3
    assert row["n_component_rows"] == 2
    assert row["n_G_lt_20"] == 1 and row["n_G_lt_20.5"] == 2 and row["n_G_lt_21"] == 2
    assert row["n_r_lt_21"] == 1 and row["n_r_lt_22"] == 2 and row["n_r_lt_23"] == 2


def test_cumulative_cut_is_strictly_below_the_limit(tmp_path):
    rows = [obj("QSO", 20.0, 21.0), obj("QSO", 20.5, 22.0), obj("QSO", 21.0, 23.0)]
    row = Q.field_row(make_field(tmp_path, "f", rows))
    assert [row[f"n_G_lt_{x:g}"] for x in Q.G_CUTS] == [0, 1, 2]
    assert [row[f"n_r_lt_{x:g}"] for x in Q.R_CUTS] == [0, 1, 2]


def test_density_is_count_over_area(tmp_path):
    rows = [obj("QSO", 19.0, 20.0)] * 3 + [obj("STAR")] * 5
    row = Q.field_row(make_field(tmp_path, "f", rows, radius=6.0))
    assert row["n_qso_density"] == pytest.approx(3 / Q.cap_area_deg2(6.0))
    assert row["dens_G_lt_20"] == pytest.approx(3 / row["area_deg2"])


def test_a_field_without_gaia_magnitudes_has_no_g_density_not_zero(tmp_path):
    rows = [obj("QSO", np.nan, 20.0), obj("STAR", np.nan, 19.0)]
    row = Q.field_row(make_field(tmp_path, "nog", rows))
    assert row["has_gaia_mag"] is False
    assert row["n_G_lt_20"] is None and row["dens_G_lt_20"] is None
    assert row["n_r_lt_21"] == 1  # the Legacy Surveys side is unaffected
    assert row["n_qso_without_gaia_g"] == 1


def test_a_missing_g_column_is_treated_as_all_nan(tmp_path):
    rows = [obj("QSO", 19.0, 20.0)]
    cols = ["parent_object_id", "primary_class", "std_mag__ls_r"]  # no gaia column at all (as in bngp_207m05)
    row = Q.field_row(make_field(tmp_path, "nocol", rows, columns=cols))
    assert row["has_gaia_mag"] is False and row["dens_G_lt_20"] is None
    assert row["n_qso"] == 1


def test_legacy_surveys_density_needs_the_coverage_threshold(tmp_path):
    # 2 of 5 top-level objects have an r magnitude: coverage 0.4 < 0.6 -> no LS density, but the coverage is written
    rows = [obj("QSO", 19.0, 20.0), obj("QSO", 19.0, 20.0)] + [obj("STAR", 18.0, np.nan)] * 3
    row = Q.field_row(make_field(tmp_path, "part", rows))
    assert row["ls_r_fraction"] == pytest.approx(0.4)
    assert row["ls_covered"] is False and row["dens_r_lt_21"] is None and row["n_r_lt_21"] is None
    assert row["dens_G_lt_20"] is not None
    # lowering the threshold admits the field (the threshold is a parameter, not hidden)
    row2 = Q.field_row(tmp_path / "part", min_ls_coverage=0.3)
    assert row2["ls_covered"] is True and row2["n_r_lt_21"] == 2


def test_the_coverage_threshold_is_inclusive(tmp_path):
    rows = [obj("QSO", 19.0, 20.0)] * 3 + [obj("STAR", 18.0, np.nan)] * 2  # 3/5 = 0.6
    row = Q.field_row(make_field(tmp_path, "edge", rows))
    assert row["ls_r_fraction"] == pytest.approx(0.6) and row["ls_covered"] is True


def test_a_field_without_legacy_surveys_rows_has_zero_coverage(tmp_path):
    rows = [obj("QSO", 19.0, np.nan), obj("STAR", 18.0, np.nan)]
    row = Q.field_row(make_field(tmp_path, "nols", rows))
    assert row["ls_r_fraction"] == 0.0 and row["dens_r_lt_22"] is None


def test_rless_counts_objects_with_g_i_or_z_but_no_r_and_not_objects_without_any_ls_row(tmp_path):
    def row(cls, r, g=np.nan, i=np.nan, z=np.nan):
        d = obj(cls, 21.5, r)
        d.update({"std_mag__ls_g": g, "std_mag__ls_i": i, "std_mag__ls_z": z})
        return d

    rows = [row("QSO", np.nan, g=21.0), row("QSO", np.nan, z=20.0), row("QSO", np.nan),  # two r-less QSO and one QSO without any Legacy Surveys row
            row("QSO", 21.0, g=21.5, i=21.0), row("STAR", np.nan, i=19.0), row("STAR", 18.0, g=18.5)]
    t = Q.field_row(make_field(tmp_path, "rl", rows))
    assert t["n_qso"] == 4 and t["n_qso_ls_rless"] == 2
    assert t["ls_rless_fraction"] == pytest.approx(3 / 6)  # the two QSO and the star with an i magnitude
    assert t["ls_r_fraction"] == pytest.approx(2 / 6)
    # a table without the g/i/z columns gives zero, not an error
    t2 = Q.field_row(make_field(tmp_path, "nocols", [obj("QSO", 19.0, 20.0)]))
    assert t2["n_qso_ls_rless"] == 0 and t2["ls_rless_fraction"] == 0.0


def test_galactic_latitude_of_a_known_position():
    # the north galactic pole (RA 192.85948, Dec +27.12825) has b = +90
    assert Q.galactic_b(192.85948, 27.12825) == pytest.approx(90.0, abs=1e-3)
    assert Q.galactic_b(266.405, -28.936) == pytest.approx(0.0, abs=0.1)  # the galactic centre


def test_poisson_interval_matches_the_garwood_table():
    lo, hi = Q.poisson_interval(0)
    assert lo == 0.0 and hi == pytest.approx(1.841, abs=2e-3)  # 1 sigma upper limit of zero counts
    # an independent computation (root of the Poisson distribution function, no chi-square): the Garwood limits are the means for which the observed
    # count is the 15.87 % upper / lower tail
    from scipy.optimize import brentq
    from scipy.stats import poisson

    tail = (1 - Q.COVERAGE) / 2
    for n in (1, 10, 100):
        lo, hi = Q.poisson_interval(n)
        assert lo == pytest.approx(brentq(lambda m: poisson.sf(n - 1, m) - tail, 1e-6, 10 * n + 20), rel=1e-6)  # P(X >= n | lo) = tail
        assert hi == pytest.approx(brentq(lambda m: poisson.cdf(n, m) - tail, 1e-6, 10 * n + 20), rel=1e-6)  # P(X <= n | hi) = tail
    lo, hi = Q.poisson_interval(100)
    assert (hi - lo) / 2 == pytest.approx(10.0, rel=0.1)  # roughly sqrt(n)


def test_a_field_json_without_a_usable_radius_stops(tmp_path):
    folder = make_field(tmp_path, "bad", [obj()])
    (folder / "field.json").write_text(json.dumps({"ra": 1.0, "dec": 2.0, "radius_arcmin": 0}))
    with pytest.raises(ValueError, match="radius_arcmin"):
        Q.field_row(folder)
    (folder / "field.json").write_text(json.dumps({"ra": 1.0, "dec": 2.0}))
    with pytest.raises(ValueError, match="radius_arcmin"):
        Q.field_row(folder)


def test_a_missing_objects_file_stops(tmp_path):
    folder = make_field(tmp_path, "f", [obj()])
    (folder / "objects_blind.csv.gz").unlink()
    with pytest.raises(FileNotFoundError):
        Q.field_row(folder)


def test_a_table_without_a_class_stops(tmp_path):
    folder = make_field(tmp_path, "nocls", [{"parent_object_id": None, "gaia_dr3__phot_g_mean_mag": 19.0}])
    with pytest.raises(ValueError, match="primary_class"):
        Q.field_row(folder)


def _table(tmp_path):
    f = []
    f.append(make_field(tmp_path, "a", [obj("QSO", 19.0, 20.0)] * 4 + [obj("STAR")] * 6, ra=192.86, dec=27.13, radius=12.0))  # |b| = 90
    f.append(make_field(tmp_path, "b", [obj("QSO", 19.0, 20.0)] * 2 + [obj("STAR")] * 8, ra=192.86, dec=27.13 - 65, radius=12.0))  # 65 deg from the pole: b = 25
    f.append(make_field(tmp_path, "c", [obj("QSO", 19.0, 20.0)] * 9 + [obj("STAR")] * 1, ra=266.4, dec=-28.9, radius=6.0))  # |b| ~ 0
    f.append(make_field(tmp_path, "d", [obj("QSO", np.nan, np.nan)] + [obj("STAR", np.nan, np.nan)], ra=192.86, dec=40, radius=12.0))  # no Gaia, no LS
    return pd.DataFrame([Q.field_row(p) for p in f])


def test_summary_pooled_density_and_subsets(tmp_path):
    t = _table(tmp_path)
    s = Q.summarize(t).set_index(["subset", "cut"])
    allq = s.loc[("all fields", "all QSO labels")]
    assert allq["n_fields"] == 4 and allq["total_count"] == 16
    assert allq["pooled_density"] == pytest.approx(16 / t["area_deg2"].sum())
    assert allq["pooled_low_68"] < allq["pooled_density"] < allq["pooled_high_68"]
    # the field without Gaia magnitudes is not in the G rows, the field without LS coverage not in the r rows
    g = s.loc[("all fields", "G < 20")]
    assert g["n_fields"] == 3 and g["total_count"] == 15
    r = s.loc[("all fields", "LS r < 21")]
    assert r["n_fields"] == 3
    # the low-latitude field "c" leaves the |b| >= 20 subset
    hi = s.loc[("|b| >= 20 deg", "all QSO labels")]
    assert hi["n_fields"] == 3 and hi["total_count"] == 4 + 2 + 1
    vhi = s.loc[("|b| >= 30 deg", "all QSO labels")]  # field "b" (b = 25) leaves
    assert vhi["n_fields"] == 2 and vhi["total_count"] == 4 + 1


def test_a_subset_without_any_field_gives_a_row_with_zero_fields(tmp_path):
    f = make_field(tmp_path, "gc", [obj("QSO")], ra=266.4, dec=-28.9)
    s = Q.summarize(pd.DataFrame([Q.field_row(f)]))
    row = s[(s["subset"] == "|b| >= 30 deg") & (s["cut"] == "all QSO labels")].iloc[0]
    assert row["n_fields"] == 0 and pd.isna(row.get("pooled_density"))


def test_main_writes_tables_definitions_and_run_info(tmp_path, capsys):
    root = tmp_path / "fields"
    root.mkdir()
    make_field(root, "a", [obj("QSO", 19.0, 20.0)] * 3 + [obj("STAR")] * 3, ra=192.86, dec=27.13)
    make_field(root, "b", [obj("QSO", 20.7, 22.5)] + [obj("STAR")] * 2, ra=192.86, dec=40.0, radius=6.0)
    (root / "not_a_field").mkdir()  # a folder without field.json is skipped
    out = tmp_path / "out"
    assert Q.main(["--fields-root", str(root), "--out", str(out)]) == 0
    t = pd.read_csv(out / "field_qso_density.csv")
    assert list(t["field"]) == ["a", "b"]
    assert (out / "field_qso_density_summary.csv").exists()
    d = json.loads((out / "definitions.json").read_text())
    assert d["n_fields"] == 2 and d["min_ls_coverage"] == Q.MIN_LS_COVERAGE
    info = json.loads((out / "run_info.json").read_text())
    assert info["status"] == "ok" and info["extra"]["n_fields"] == 2
    assert len(info["inputs"]) == 4


def test_main_without_any_field_stops(tmp_path):
    (tmp_path / "empty").mkdir()
    with pytest.raises(SystemExit):
        Q.main(["--fields-root", str(tmp_path / "empty"), "--out", str(tmp_path / "out")])
