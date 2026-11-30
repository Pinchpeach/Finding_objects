"""The tools of the Gaia-excluded check of V2_OBJECT_POSITION=best (task "저", 2.62.17): synthetic cases with known answers, and the committed results held to the README's numbers."""

import importlib.util
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

V2 = Path(__file__).resolve().parents[2]
D = V2 / "benchmark" / "object_position"
RES = D / "results_2026-11-30_gaia_check"
sys.path.insert(0, str(V2))
sys.path.insert(0, str(V2 / "benchmark"))


def load(name):
    spec = importlib.util.spec_from_file_location(name, D / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


VG = load("validate_against_gaia")
ARC = 1.0 / 3600.0


def row(det, cat, oid, ra, dec, poserr, epoch=None, psf=None, pm=(None, None), cid=None):
    return dict(detection_id=det, catalog=cat, object_id=oid, catalog_object_id=cid or det, ra=ra, dec=dec, poserr_arcsec=poserr, psf_fwhm_arcsec=psf, ref_epoch=epoch,
                pmra=pm[0], pmdec=pm[1], object_ra=ra, object_dec=dec, object_anchor_catalog=cat)  # fmt: skip


def scene():
    """One object O1 = {Gaia (truth), PS1 (0.02'' off, tiny scatter), 2MASS (0.2'' off, psf/6 = 0.42'')}; O2 = {Gaia, Gaia} (two Gaia rows: not evaluable); O3 = {PS1} (no Gaia)."""
    return pd.DataFrame([
        row("g1", "Gaia DR3", "O1", 10.0, 2.0, 0.0005, 2016.0, 0.1, (0.0, 0.0)),
        row("p1", "Pan-STARRS1 DR2 MeanObject", "O1", 10.0 + 0.02 * ARC, 2.0, 0.003, 2012.0, 1.2),
        row("t1", "2MASS PSC", "O1", 10.0 + 0.2 * ARC, 2.0, 0.11, 2000.0, 2.5),
        row("g2", "Gaia DR3", "O2", 11.0, 2.0, 0.0005, 2016.0, 0.1, (0.0, 0.0)),
        row("g3", "Gaia DR3", "O2", 11.0 + 0.1 * ARC, 2.0, 0.0005, 2016.0, 0.1, (0.0, 0.0)),
        row("p3", "Pan-STARRS1 DR2 MeanObject", "O3", 12.0, 2.0, 0.003, 2012.0, 1.2),
    ])  # fmt: skip


def test_only_objects_with_exactly_one_gaia_row_and_another_member_are_evaluated():
    g, o = VG.evaluable(scene())
    assert list(g.index) == ["O1"] and set(o.object_id) == {"O1"} and set(o.catalog) == {"Pan-STARRS1 DR2 MeanObject", "2MASS PSC"}


def test_the_anchor_without_gaia_follows_the_association_order_rows_with_a_motion_first_then_the_error():
    a = scene()
    _, o = VG.evaluable(a)
    assert VG.anchor_without_gaia(o).loc["O1", "catalog"] == "Pan-STARRS1 DR2 MeanObject"  # 0.003'' before 0.11''
    o = o.copy()
    o.loc[o.catalog == "2MASS PSC", ["pmra", "pmdec"]] = 5.0  # a row with a proper motion goes first (the order key of Stage 1)
    assert VG.anchor_without_gaia(o).loc["O1", "catalog"] == "2MASS PSC"


def test_gaia_is_moved_to_the_epoch_of_the_compared_row_and_not_moved_without_a_motion():
    g = pd.DataFrame(dict(ra=[10.0, 10.0], dec=[0.0, 0.0], pmra=[1000.0, np.nan], pmdec=[0.0, 0.0], ref_epoch=[2016.0, 2016.0]), index=["a", "b"])
    ra, dec, moved = VG.gaia_at(g, ["a", "b"], [2006.0, 2006.0])
    assert moved.tolist() == [True, False]
    assert (ra[0] - 10.0) * 3600 == pytest.approx(-10.0)  # 1000 mas/yr over -10 yr = -10''
    assert ra[1] == 10.0 and dec[0] == 0.0


def test_the_flat_ps1_floor_sends_a_precise_bright_star_to_2mass_and_the_other_rules_do_not():
    """The finding of the check: the error of PS1 is lifted to 0.6'' by the floor, 2MASS has 0.42'', so 2MASS wins; without the floor, with a step in the PS1 magnitude or with a magnitude model PS1 stays."""
    _, o = VG.evaluable(scene())
    mag = pd.DataFrame(dict(i=[19.0], d=[0.0]), index=["p1"])
    src = lambda v: VG.Variant("x", "best", **v).choose(o, mag).loc["O1", "source"]  # noqa: E731
    assert src(dict(floor=0.6)) == "2MASS PSC" and src(dict(floor=0.3)) == "Pan-STARRS1 DR2 MeanObject" and src(dict(floor=0.0)) == "Pan-STARRS1 DR2 MeanObject"
    assert src(dict(step_ic=21.0)) == "Pan-STARRS1 DR2 MeanObject"
    assert src(dict(mag_A=0.015)) == "Pan-STARRS1 DR2 MeanObject"
    faint = pd.DataFrame(dict(i=[23.0], d=[0.0]), index=["p1"])
    assert VG.Variant("x", "best", step_ic=21.0).choose(o, faint).loc["O1", "source"] == "2MASS PSC"  # fainter than i_c: bounded at 0.6''
    assert VG.Variant("x", "best", step_ic=21.0).choose(o, None).loc["O1", "source"] == "2MASS PSC"  # no magnitude: bounded
    ext = pd.DataFrame(dict(i=[19.0], d=[0.5]), index=["p1"])
    assert VG.Variant("x", "best", ext_delta=0.1).choose(o, ext).loc["O1", "source"] == "2MASS PSC"  # extended: bounded


def test_a_bound_acts_on_the_measured_error_of_the_tie_key_too():
    """The first run of the post hoc variants bounded only the effective error, so the unbounded measured error of PS1 won every tie with Legacy Surveys (0.6'' / 0.6''); the bound now goes through poserr_arcsec."""
    a = pd.DataFrame([
        row("g1", "Gaia DR3", "O1", 10.0, 2.0, 0.0005, 2016.0, 0.1, (0.0, 0.0)),
        row("p1", "Pan-STARRS1 DR2 MeanObject", "O1", 10.0 + 0.5 * ARC, 2.0, 0.003, 2012.0, 1.2),
        row("l1", "DESI Legacy Surveys DR10", "O1", 10.0 + 0.01 * ARC, 2.0, 0.6, 2015.5, 1.2),
    ])  # fmt: skip
    _, o = VG.evaluable(a)
    mag = pd.DataFrame(dict(i=[23.0], d=[0.0]), index=["p1"])
    assert VG.Variant("x", "best", step_ic=21.0).choose(o, mag).loc["O1", "source"] == "DESI Legacy Surveys DR10"
    assert VG.Variant("x", "best", floor=0.0).choose(o, mag).loc["O1", "source"] == "Pan-STARRS1 DR2 MeanObject"  # no bound: the scatter statistic wins


def test_the_residual_uses_the_gaia_position_at_the_epoch_of_the_chosen_row():
    a = scene()
    g, o = VG.evaluable(a)
    ch = VG.Variant("a", "anchor").choose(o, None)
    r = VG.residuals(g, ch)
    assert r.loc[0, "residual"] == pytest.approx(0.02, abs=1e-4) and bool(r.loc[0, "moved"])  # Gaia has a zero motion here: moved, by nothing
    assert VG.paired_bootstrap(pd.concat([r.assign(variant="anchor", region="r1"), r.assign(variant="v", region="r1")]), "v", "anchor", n=20)[0] == 0.0


# ---- the committed results are what the README says -----------------------------------------------------------------------------------------------------------------------------------------


def test_the_committed_gaia_results_hold_the_numbers_of_the_readme():
    cal = pd.read_csv(RES / "gaia" / "summary_cal.csv").set_index("variant")
    conf = pd.read_csv(RES / "gaia" / "summary_conf.csv").set_index("variant")
    assert int(cal.loc["anchor", "objects"]) == 62321 and int(conf.loc["anchor", "objects"]) == 44934
    assert cal.loc["anchor", "M_gt_0p3_pct"] == pytest.approx(1.099, abs=1e-3) and cal.loc["best_floor_0.6", "M_gt_0p3_pct"] == pytest.approx(6.760, abs=1e-3)
    assert conf.loc["best_floor_0.3", "M_gt_0p3_pct"] < 1.0 and conf.loc["best_floor_0.6", "M_gt_0p3_pct"] > 6.0 and conf.loc["best_step_i21", "M_gt_0p3_pct"] == pytest.approx(0.937, abs=1e-3)
    f = pd.read_csv(RES / "gaia" / "floors.csv").set_index("variant")
    assert not bool(f.loc["best_floor_0.3", "ci_includes_0"]) and f.loc["best_floor_0.3", "diff_vs_floor_0p6_pp"] < -5
    assert pd.read_csv(RES / "gaia" / "anchor_check.csv").share.iloc[0] == 1.0
    w = pd.read_csv(RES / "gaia" / "worse_than_anchor_cal.csv").set_index("variant")
    assert w.loc["best_floor_0.6", "worse_by_gt_0p1_pct"] > 16 and w.loc["best_step_i21", "worse_by_gt_0p1_pct"] < 0.05


def test_the_committed_cosmos2020_and_display_tables_hold_the_numbers_of_the_readme():
    t = pd.read_csv(RES / "cosmos2020" / "cosmos2020_by_variant.csv")
    all_ = t[t.slice == "all"].set_index("variant")
    assert int(all_.loc["anchor", "objects"]) == 136820 and all_.loc["anchor", "gt_0p5_pct"] == pytest.approx(4.51) and all_.loc["best_floor_0.6", "gt_0p5_pct"] == pytest.approx(1.35)
    assert all_.loc["best_floor_0", "gt_0p5_pct"] > 3.0 and all_.loc["best_step_i21", "gt_0p5_pct"] == pytest.approx(1.44)
    d = pd.read_csv(RES / "gaia" / "display_shift.csv")
    assert int(d.objects.sum()) == 293144 and int(d.crosses_radius.sum()) == 0 and int(d.shifted_gt_0p1.sum()) == 3094
    m = pd.read_csv(RES / "stage1_manifest.csv")
    assert len(m) == 335 and m.sha256.str.len().eq(64).all() and set(m.set) == {"cal", "conf", "cosmos"}
