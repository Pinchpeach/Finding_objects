"""E7c: prior bins of the r-less objects.  Synthetic fields, one definition per test."""

import gzip
import hashlib
import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "benchmark"))
import e7c_prior_bins as P  # noqa: E402

NAN = float("nan")
LS = P.LS
ARCSEC = 1.0 / 3600.0


def flux_for(zmag):
    return 10 ** ((22.5 - zmag) / 2.5)


def row(ra, dec, g=NAN, rless=True, z=21.0, cls="STAR", parent=None, r=None):
    """One object: Gaia G ``g``; r-less (g and z magnitudes, no r) or with r; z magnitude ``z`` (None: no z flux)."""
    return {"parent_object_id": parent, "primary_class": cls, "ra": ra, "dec": dec, "gaia_dr3__phot_g_mean_mag": g, "std_mag__ls_g": 20.0, "std_mag__ls_r": NAN if rless else 20.0 if r is None else r,
            "std_mag__ls_i": NAN, "std_mag__ls_z": 20.0 if z is not None else NAN, f"{LS}flux_z": flux_for(z) if z is not None else NAN, f"{LS}mw_transmission_z": 1.0}


def make_field(root: Path, name: str, rows: list[dict], labels=True, centre=(10.0, 0.0), radius=12.0):
    folder = root / name
    folder.mkdir(parents=True)
    df = pd.DataFrame(rows)
    if not labels:
        df = df.drop(columns=["primary_class"])
    with gzip.open(folder / P.OBJECTS_FILE, "wt") as f:
        df.to_csv(f, index=False)
    (folder / "field.json").write_text(json.dumps({"ra": centre[0], "dec": centre[1], "radius_arcmin": radius}))
    return folder


def ring(ra0, dec0, radius_arcsec, n=11):
    """n Gaia sources on a circle (small-angle) of the given radius around (ra0, dec0)."""
    ang = np.linspace(0, 2 * np.pi, n, endpoint=False)
    return [row(ra0 + radius_arcsec * ARCSEC * math.cos(a) / math.cos(math.radians(dec0)), dec0 + radius_arcsec * ARCSEC * math.sin(a), g=19.0, rless=False) for a in ang]


def scene(n_hi=0, n_mid=0, n_lo=0, labels_qso=()):
    """Gaia sources and r-less objects whose c1b prior falls in a chosen bin: high (isolated, far from every Gaia source), middle (centre of a 70 arcsec ring of 11 Gaia sources) and low (inside a
    tight clump of 11 Gaia sources).  Returns the rows."""
    rows = []
    rows += [row(11.0 + 0.0 * k, 0.3 * k, g=19.0, rless=False) for k in range(-6, 7)]  # a sparse line of Gaia sources, a degree away from the other groups
    mid_c = (10.0, 5.0)
    rows += ring(*mid_c, 70.0)  # eleven Gaia sources on a ring: the 11th neighbour of the centre (the density uses k = 10 + 1) is 70 arcsec away
    lo_c = (10.0, -5.0)
    rows += [row(lo_c[0] + 0.5 * ARCSEC * k, lo_c[1], g=19.0, rless=False) for k in range(11)]
    rows += [row(10.0 + 0.001 * k, 30.0, rless=True, z=21.0 + 0.001 * k) for k in range(n_hi)]  # isolated: far from everything
    rows += [row(mid_c[0] + 0.00001 * k, mid_c[1], rless=True, z=21.0) for k in range(n_mid)]
    rows += [row(lo_c[0] + 0.00001 * k, lo_c[1] + 0.00001, rless=True, z=21.0) for k in range(n_lo)]
    return rows


def test_prior_bin_edges_are_closed_below_and_open_above_with_nan_apart():
    b = P.prior_bin([1.0, 0.9, 0.8999999, 0.5, 0.4999999, 0.0001, np.nan, np.inf])
    assert list(b) == ["ge0.9", "ge0.9", "0.5to0.9", "0.5to0.9", "lt0.5", "lt0.5", "nan", "nan"]  # a value that is not finite has no measured prior


def test_the_prior_is_the_pipelines_own_c1b_function_of_position_and_gaia_g(tmp_path):
    folder = make_field(tmp_path, "f", scene(2, 2, 2))
    d = P.read_field(folder)
    import qso_options as Q

    t = pd.read_csv(folder / P.OBJECTS_FILE)
    direct = Q.density_prior(pd.DataFrame({"ra": t["ra"], "dec": t["dec"], "gaia_dr3__phot_g_mean_mag": t["gaia_dr3__phot_g_mean_mag"]}))
    assert np.allclose(d["prior"], direct, equal_nan=True)
    assert set(d["bin"][d["rless"]]) == {"ge0.9", "0.5to0.9", "lt0.5"}  # the scene puts one group into each bin
    assert d.loc[d["rless"] & (d["bin"] == "0.5to0.9"), "prior"].between(0.5, 0.9).all()


def test_component_rows_are_not_top_level_and_not_neighbours_of_the_density(tmp_path):
    rows = scene(1, 0, 0) + [row(10.0, 30.0, g=19.0, rless=False, parent="x") for _ in range(12)]  # twelve component rows with Gaia G on top of the isolated object
    d = P.read_field(make_field(tmp_path, "f", rows))
    assert len(d) == len(scene(1, 0, 0))
    assert d.loc[d["rless"], "bin"].iloc[0] == "ge0.9"  # the component rows are not in the Gaia tree: they would have turned this object into a dense one


def test_the_counts_stage_reads_no_label_column_and_works_without_it(tmp_path):
    folder = make_field(tmp_path, "f", scene(1, 1, 1), labels=False)
    assert "primary_class" not in pd.read_csv(folder / P.OBJECTS_FILE).columns
    assert "qso" not in P.read_field(folder, labels=False).columns
    row_ = P.count_row("f", "grid", "full", folder, 0.9, 1.0)
    assert not any("qso" in k for k in row_)  # no label-derived key in the counts row
    with pytest.raises(KeyError):
        P.read_field(folder, labels=True)  # the ratio stage asks for the label and fails loudly where it is missing


def test_the_label_column_is_requested_only_with_labels(monkeypatch, tmp_path):
    folder = make_field(tmp_path, "f", scene(1, 0, 0))
    seen = []
    real = pd.read_csv

    def spy(path, *a, usecols=None, **k):
        seen.append(usecols)
        return real(path, *a, usecols=usecols, **k)

    monkeypatch.setattr(pd, "read_csv", spy)
    P.read_field(folder, labels=False)
    P.read_field(folder, labels=True)
    probe = ["primary_class", "ra"]
    assert [bool(u(c)) for u in (seen[0],) for c in probe] == [False, True] and bool(seen[1]("primary_class"))


def test_bins_depth_and_z_median(tmp_path):
    rows = scene(3, 2, 1)
    rows += [row(10.0 + 0.01, 30.0, rless=True, z=22.7), row(10.02, 30.0, rless=True, z=23.5), row(10.03, 30.0, rless=True, z=None)]  # z = 22.7 is not below the limit; 23.5 too faint; no z flux
    rows += [row(10.04, 30.0, rless=False, z=21.0)]  # has r: not r-less
    c = P.count_row("f", "grid", "full", make_field(tmp_path, "f", rows), 0.9, 1.0)
    assert (c["n_z227_ge0.9"], c["n_z227_0.5to0.9"], c["n_z227_lt0.5"], c["n_z227_nan"]) == (3, 2, 1, 0)
    assert c["n_rless_z227"] == 6 and c["n_rless_z_undefined"] == 1 and c["n_rless"] == 9
    assert (c["n_allrless_ge0.9"], c["n_allrless_0.5to0.9"], c["n_allrless_lt0.5"]) == (6, 2, 1)  # all r-less: the three isolated ones that are too faint or have no z come along
    assert c["z_median_z227_ge0.9"] == pytest.approx(21.001) and c["z_median_z227_lt0.5"] == pytest.approx(21.0)
    assert c["prior_p10_all"] <= c["prior_median_all"] <= c["prior_p90_all"]


def test_end_bin_rule_is_at_least_thirty_in_both_end_bins(tmp_path):
    ok = P.count_row("a", "grid", "full", make_field(tmp_path, "a", scene(30, 5, 30)), 0.9, 1.0)
    assert ok["end_bins_ok_z227"] and ok["end_bins_ok_allrless"]
    for name, hi, lo in (("b", 29, 30), ("c", 30, 29)):
        c = P.count_row(name, "grid", "full", make_field(tmp_path, name, scene(hi, 0, lo)), 0.9, 1.0)
        assert not c["end_bins_ok_z227"], name  # 29 is not enough in either end bin


def test_the_prior_that_cannot_be_measured_is_its_own_bin(tmp_path):
    rows = [row(10.0 + 0.1 * k, 0.0, g=19.0, rless=False) for k in range(5)] + [row(10.0, 0.5, rless=True, z=21.0) for _ in range(4)]  # five Gaia sources: too few for a 10th neighbour
    c = P.count_row("f", "grid", "full", make_field(tmp_path, "f", rows), 0.9, 1.0)
    assert c["n_z227_nan"] == 4 and c["n_z227_ge0.9"] == c["n_z227_lt0.5"] == 0 and np.isnan(c["prior_median_all"])


def test_counts_summary_counts_grid_fields_only_and_needs_six():
    def f(name, group, ok):
        return {"field": name, "group": group, "end_bins_ok_z227": ok, "end_bins_ok_allrless": True}

    t = pd.DataFrame([f(f"g{i}", "grid", True) for i in range(5)] + [f("n1", "named", True), f("a1", "setA", True), f("g5", "grid", False)])
    s = P.counts_summary(t)
    assert s["n_grid_fields"] == 6 and s["n_grid_eligible_z227"] == 5 and s["judgement_possible"] is False
    assert s["n_grid_eligible_allrless_information_only"] == 6 and s["eligible_grid_fields_z227"] == [f"g{i}" for i in range(5)]
    t.loc[t["field"] == "g5", "end_bins_ok_z227"] = True
    assert P.counts_summary(t)["judgement_possible"] is True


def test_field_lists_follow_the_rules():
    bands = pd.DataFrame({"field": ["a_grid", "b_named", "c_edge", "d_low"], "ls_frac": [0.9] * 4, "rless_frac_of_ls": [1.0, 0.51, 0.5, 0.2]})
    pools = pd.DataFrame({"field": bands["field"], "pool": ["sgp", "special", "sgp", "sgp"]})
    rows = P.field_list(Path("."), bands, pools, False)
    assert [(r[0], r[1]) for r in rows] == [("a_grid", "grid"), ("b_named", "named")]  # rless == 0.5 is not above 0.5
    abands = pd.DataFrame({"field": ["sgp_a", "sgp_b", "sgp_c", "sgp_d", "ngp_x"], "ls_frac": 0.9, "rless_frac_of_ls": [1.0, 0.5, 0.1, 0.1001, 1.0]})
    arows = P.field_list(Path("."), abands, None, True)
    assert [(r[0], r[1], r[2]) for r in arows] == [("sgp_a", "setA", "full"), ("sgp_b", "setA", "partial"), ("sgp_d", "setA", "partial")]  # 0.5 is partial, 0.1 is out, ngp_ is not sgp_


def test_counts_command_writes_the_list_and_run_info(tmp_path):
    root = tmp_path / "b"
    make_field(root, "fa", scene(30, 3, 30), labels=False)
    make_field(root, "fb", scene(2, 2, 2), labels=False)
    pd.DataFrame({"field": ["fa", "fb"], "ls_frac": [0.9, 0.9], "rless_frac_of_ls": [1.0, 1.0]}).to_csv(tmp_path / "bands.csv", index=False)
    pd.DataFrame({"field": ["fa", "fb"], "pool": ["sgp", "special"]}).to_csv(tmp_path / "pools.csv", index=False)
    out = tmp_path / "out"
    assert P.main(["counts", "--fields-root", str(root), "--ls-bands", str(tmp_path / "bands.csv"), "--pools", str(tmp_path / "pools.csv"), "--out", str(out)]) == 0
    t = pd.read_csv(out / "prior_bin_counts.csv")
    assert list(t["group"]) == ["grid", "named"] and bool(t.loc[0, "end_bins_ok_z227"]) and not bool(t.loc[1, "end_bins_ok_z227"])
    assert not any("qso" in c.lower() for c in t.columns)
    assert json.loads((out / "run_info.json").read_text())["status"] == "ok"


def _ratio_fixture(tmp_path, qso_hi=0, qso_lo=0, n_hi=40, n_lo=40):
    rows = scene(n_hi, 0, n_lo)
    idx_hi = [i for i, r in enumerate(rows) if r["ra"] >= 10.0 and r["dec"] == 30.0]
    idx_lo = [i for i, r in enumerate(rows) if abs(r["dec"] - (-5.0 + 0.00001)) < 1e-9]
    for i in idx_hi[:qso_hi]:
        rows[i]["primary_class"] = "QSO"
    for i in idx_lo[:qso_lo]:
        rows[i]["primary_class"] = "QSO"
    return make_field(tmp_path, "f", rows)


def test_ratio_row_counts_the_qso_share_per_bin_with_wilson_interval(tmp_path):
    folder = _ratio_fixture(tmp_path, qso_hi=10, qso_lo=4)
    c = pd.Series(P.count_row("f", "grid", "full", folder, 0.9, 1.0))
    r = P.ratio_row(c, folder, None)
    assert (r["n_ge0.9"], r["n_qso_ge0.9"], r["n_lt0.5"], r["n_qso_lt0.5"]) == (40, 10, 40, 4)
    assert r["frac_ge0.9"] == pytest.approx(0.25) and r["frac_lt0.5"] == pytest.approx(0.1) and r["hi_above_lo"] is True
    assert r["frac_ge0.9_lo95"] < 0.25 < r["frac_ge0.9_hi95"]
    assert r["qso_share_of_rless_z227"] == pytest.approx(14 / 80) and r["rless_share_of_top"] == pytest.approx(80 / r["n_top"])


def test_hi_above_lo_is_strict_and_only_for_fields_that_pass_the_end_bin_rule(tmp_path):
    tie = pd.Series(P.count_row("f", "grid", "full", _ratio_fixture(tmp_path, 5, 5), 0.9, 1.0))
    assert P.ratio_row(tie, tmp_path / "f", None)["hi_above_lo"] is False  # equal shares are not "higher"
    small = tmp_path / "s"
    folder = _ratio_fixture(small, 5, 0, n_hi=10, n_lo=10)
    c = pd.Series(P.count_row("f", "grid", "full", folder, 0.9, 1.0))
    assert P.ratio_row(c, folder, None)["hi_above_lo"] is None


def test_border_band_is_the_outer_arcminute_of_the_field_and_only_for_passing_fields(tmp_path):
    # field centre (10, +30): the 'high prior' group of scene() lies within 2 arcmin of it (inner); the 'low prior' clump lies 35 degrees away (counted as band by the distance rule)
    def at(arcmin, cls="STAR"):
        return row(10.0, 30.0 + arcmin / 60.0, rless=True, z=21.0, cls=cls)

    extra = [at(11.5, "QSO") for _ in range(30)] + [at(5.0) for _ in range(30)] + [at(11.0 - 1e-4 * 60) for _ in range(2)] + [at(11.0 + 1e-4 * 60)]
    folder = make_field(tmp_path, "f", scene(30, 0, 30) + extra, centre=(10.0, 30.0), radius=12.0)
    c = pd.Series(P.count_row("f", "grid", "full", folder, 0.9, 1.0))
    assert bool(c["end_bins_ok_z227"])
    r = P.ratio_row(c, folder, json.loads((folder / "field.json").read_text()))
    # band = more than 11 arcmin from the centre: the 30 QSO at 11.5, the one just outside the edge and the 30 clump objects far away; inner = the 30 near the centre, the 30 at 5 arcmin, the 2 just inside
    assert (r["n_band"], r["n_qso_band"]) == (61, 30) and r["frac_band"] == pytest.approx(30 / 61)
    assert (r["n_inner"], r["n_qso_inner"]) == (62, 0) and r["frac_inner"] == 0.0
    failing = pd.Series(P.count_row("g", "grid", "full", make_field(tmp_path, "g", scene(5, 0, 5)), 0.9, 1.0))
    assert "n_band" not in P.ratio_row(failing, tmp_path / "g", {"ra": 10.0, "dec": 30.0, "radius_arcmin": 12.0})  # the band is only for fields that pass the end-bin rule


def test_ratio_stage_refuses_a_counts_list_that_changed(tmp_path):
    root = tmp_path / "b"
    _ratio_fixture(root)
    counts = pd.DataFrame([P.count_row("f", "grid", "full", root / "f", 0.9, 1.0)])
    cpath = tmp_path / "counts.csv"
    counts.to_csv(cpath, index=False)
    good = hashlib.sha256(cpath.read_bytes()).hexdigest()
    with pytest.raises(SystemExit):
        P.main(["ratios", "--fields-root", str(root), "--counts", str(cpath), "--counts-sha256", "0" * 64, "--out", str(tmp_path / "o1")])
    assert P.main(["ratios", "--fields-root", str(root), "--counts", str(cpath), "--counts-sha256", good.upper(), "--out", str(tmp_path / "o2")]) == 0
    j = json.loads((tmp_path / "o2" / "judgement.json").read_text())
    assert j["judgement"] == "not made" and j["n_eligible_grid_fields"] == 1


def _judge(passes, n, group="grid"):
    t = pd.DataFrame({"group": [group] * n, "end_bins_ok_z227": [True] * n, "hi_above_lo": [True] * passes + [False] * (n - passes)})
    return P.judgement(t)


def test_judgement_needs_six_grid_fields_and_a_fraction_strictly_above_two_thirds():
    assert _judge(5, 5)["judgement"] == "not made"  # five fields: not enough, whatever they show
    assert _judge(4, 6)["judgement"] == "prediction not met"  # 4/6 = 2/3 is not more than 2/3
    assert _judge(5, 6)["judgement"] == "prediction met" and _judge(5, 6)["fraction"] == pytest.approx(5 / 6)
    assert _judge(6, 6, group="named")["judgement"] == "not made"  # named fields do not count
    t = pd.DataFrame({"group": ["grid"] * 7, "end_bins_ok_z227": [True] * 6 + [False], "hi_above_lo": [True] * 6 + [True]})
    assert P.judgement(t)["n_eligible_grid_fields"] == 6  # a field that fails the end-bin rule is not eligible even if its flag says True


def test_wilson_interval():
    lo, hi = P.wilson(0, 0)
    assert np.isnan(lo) and np.isnan(hi)
    lo, hi = P.wilson(5, 10)
    assert lo == pytest.approx(0.2366, abs=1e-3) and hi == pytest.approx(0.7634, abs=1e-3)
    assert P.wilson(0, 10)[0] == pytest.approx(0.0, abs=1e-12) and P.wilson(10, 10)[1] == pytest.approx(1.0, abs=1e-12)


def test_bootstrap_is_seeded_monotone_data_give_minus_one_and_constant_resamples_are_counted():
    x = np.arange(10.0)
    a = P.bootstrap_rho(x, -x, b=200, seed=1)
    assert a["rho"] == pytest.approx(-1.0) and a["boot_lo95"] == pytest.approx(-1.0) and a["boot_hi95"] == pytest.approx(-1.0) and a["n_undefined"] == 0 and a["frac_below_minus_0.6"] == 1.0
    assert P.bootstrap_rho(x, -x, b=200, seed=1) == a  # same seed, same answer
    two = P.bootstrap_rho(np.array([0.0, 1.0]), np.array([1.0, 0.0]), b=400, seed=3)
    assert two["n_undefined"] > 0 and two["n_undefined"] < 400  # a resample that picks the same field twice has a constant column


def test_bootstrap_interval_contains_the_point_value_for_noisy_data():
    rng = np.random.default_rng(5)
    x = np.arange(19.0)
    y = -x + rng.normal(0, 4, 19)
    r = P.bootstrap_rho(x, y, b=2000, seed=7)
    assert r["boot_lo95"] < r["rho"] < r["boot_hi95"] and r["boot_lo95"] < r["boot_median"] < r["boot_hi95"] and r["n_boot"] == 2000


def test_bootstrap_table_uses_the_subsets_and_names_of_e7b():
    import e7b_rless_fields as F

    n = 12
    t = pd.DataFrame({"D_gaia": np.arange(n, 0, -1, dtype=float), "D_qso": np.arange(n, dtype=float), "D_qso_all": np.arange(n, dtype=float) * 2, "D_qso_rless_all": np.arange(n, dtype=float) * 3 + (np.arange(n) % 3),
                      "n_rless_deep": [0] * 4 + [5] * 8, "ls_frac": [0.9] * 8 + [0.5] * 4, "b_deg": [30.0] * 5 + [10.0] * 3 + [-20.0, 19.99, -25.0, 5.0]})
    b = P.bootstrap_table(t, b=50)
    assert (b["n_boot"] == 50).all()
    names = list(F.summary(t)["subset"]) + list(F.posthoc_summary(t)["subset"])
    assert list(b["subset"]) == names
    point = list(F.summary(t)["rho"]) + list(F.posthoc_summary(t)["rho"])
    assert np.allclose(b["rho"], point, equal_nan=True)
    assert list(b["status"]) == ["pre-registered"] * 4 + ["post hoc"] * 5


def test_bootstrap_interval_is_the_2_5_and_97_5_percentile_of_the_resample_rhos():
    from scipy.stats import spearmanr

    rng0 = np.random.default_rng(11)
    x = np.arange(12.0)
    y = -x + rng0.normal(0, 3, 12)
    b, seed = 300, 5
    rng = np.random.default_rng(seed)
    vals = []
    for _ in range(b):
        i = rng.integers(0, 12, 12)
        if np.ptp(x[i]) and np.ptp(y[i]):
            vals.append(spearmanr(x[i], y[i]).statistic)
    r = P.bootstrap_rho(x, y, b=b, seed=seed)
    assert r["boot_lo95"] == pytest.approx(np.percentile(vals, 2.5)) and r["boot_hi95"] == pytest.approx(np.percentile(vals, 97.5)) and r["boot_median"] == pytest.approx(np.median(vals))
    assert r["frac_below_minus_0.6"] == pytest.approx(np.mean(np.asarray(vals) < -0.6))


def test_a_resample_in_which_only_one_of_the_two_columns_is_constant_has_no_rho():
    x = np.array([0.0, 0.0, 0.0, 0.0, 1.0])  # a resample without the last field has a constant x and a varying y
    y = np.arange(5.0)
    r = P.bootstrap_rho(x, y, b=500, seed=2)
    assert r["n_undefined"] > 0 and np.isfinite(r["boot_lo95"]) and np.isfinite(r["boot_hi95"]) and np.isfinite(r["boot_median"])


def _no_z_fixture(tmp_path):
    """10 + 10 r-less objects with z flux (hi / lo prior) and 25 + 25 without z flux; 3 of the no-z objects in the high bin and 5 in the low bin are QSO."""
    rows = scene(10, 0, 10)
    for k in range(25):
        rows.append(row(10.0 + 0.002 * k, 30.0, rless=True, z=None, cls="QSO" if k < 3 else "STAR"))
        rows.append(row(10.0 + 0.00001 * k, -5.0 + 0.00001, rless=True, z=None, cls="QSO" if k < 5 else "STAR"))
    return make_field(tmp_path, "f", rows)


def test_the_information_table_counts_r_less_objects_without_z_flux_and_the_registered_one_does_not(tmp_path):
    folder = _no_z_fixture(tmp_path)
    c = pd.Series(P.count_row("f", "grid", "full", folder, 0.9, 1.0))
    assert not c["end_bins_ok_z227"] and c["end_bins_ok_allrless"]  # 10 per end bin with z, 35 without a depth cut
    reg, info = P.ratio_row(c, folder, None), P.ratio_row(c, folder, None, tag="allrless")
    assert (reg["n_ge0.9"], reg["n_lt0.5"], reg["n_rless_z227"]) == (10, 10, 20) and reg["hi_above_lo"] is None
    assert reg["n_qso_of_rless_z227"] == 0  # the eight QSO have no z flux: they are in the information table only
    assert (info["n_ge0.9"], info["n_qso_ge0.9"], info["n_lt0.5"], info["n_qso_lt0.5"], info["n_rless_allrless"], info["n_qso_of_rless_allrless"]) == (35, 3, 35, 5, 70, 8)
    assert info["frac_ge0.9"] == pytest.approx(3 / 35) and info["frac_lt0.5"] == pytest.approx(5 / 35) and info["hi_above_lo"] is False
    assert info["qso_share_of_rless_allrless"] == pytest.approx(8 / 70) and "n_rless_z227" not in info and "end_bins_ok_z227" not in info


def test_ratio_stage_writes_the_registered_table_and_the_information_table_and_judges_only_the_registered_one(tmp_path):
    root = tmp_path / "b"
    root.mkdir()
    _no_z_fixture(root)
    cpath = tmp_path / "counts.csv"
    pd.DataFrame([P.count_row("f", "grid", "full", root / "f", 0.9, 1.0)]).to_csv(cpath, index=False)
    assert P.main(["ratios", "--fields-root", str(root), "--counts", str(cpath), "--counts-sha256", hashlib.sha256(cpath.read_bytes()).hexdigest(), "--out", str(tmp_path / "o")]) == 0
    reg = pd.read_csv(tmp_path / "o" / "prior_bin_ratios.csv")
    info = pd.read_csv(tmp_path / "o" / "prior_bin_ratios_allrless_information_only.csv")
    assert "n_rless_z227" in reg.columns and "n_rless_allrless" in info.columns and info.loc[0, "n_ge0.9"] == 35 and reg.loc[0, "n_ge0.9"] == 10
    j = json.loads((tmp_path / "o" / "judgement.json").read_text())
    assert j["n_eligible_grid_fields"] == 0 and j["judgement"] == "not made"  # the field passes only the information rule


def test_wilson_interval_stays_inside_zero_and_one_at_the_ends():
    # n = 7 and 9 give -2.8e-17 for k = 0, and n = 20 and 32 give 1.0000000000000002 for k = n, before the clamp
    for n in (7, 9, 14):
        assert P.wilson(0, n)[0] == 0.0
    for n in (20, 32, 38):
        assert P.wilson(n, n)[1] == 1.0
    lo, hi = P.wilson(0, 30)
    assert 0.0 < hi < 0.2
    assert P.wilson(1, 30)[0] > 0.0 and P.wilson(29, 30)[1] < 1.0
