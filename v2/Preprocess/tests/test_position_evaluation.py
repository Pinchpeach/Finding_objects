"""The evaluation tool of the output-position study (task "퍼", 2026-12-01): the faint side on a synthetic field, the region bootstrap, and the pre-registered selection of A1.3.  Offline."""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

V2 = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(V2))
sys.path.insert(0, str(V2 / "benchmark" / "object_position"))
import evaluate_position_rules as E  # noqa: E402
import position_rules as R  # noqa: E402

NAMES = ["anchor", "best_current"] + [E.candidate_name(k, m) for k, m in R.CANDIDATES]


def tables(m: dict, f: dict):
    """bright / faint summaries with the given M and F per variant (variants not given: the anchor's value)."""
    b = pd.DataFrame(dict(variant=NAMES, M_gt_0p3_pct=[m.get(n, m["anchor"]) for n in NAMES]))
    t = pd.DataFrame(dict(variant=NAMES, F_gt_0p5_pct=[f.get(n, f["anchor"]) for n in NAMES]))
    return b, t


def test_the_selection_takes_the_eligible_with_the_smallest_f_and_breaks_a_tie_by_simplicity():
    # all four eligible; F within 0.1 pp of the best -> the simplest (D before P, then the smaller sigma_mu) = D0
    b, t = tables(dict(anchor=1.10, D0=1.12, D10=1.13, P0=1.12, P10=1.14), dict(anchor=4.77, D0=1.258, D10=1.260, P0=1.264, P10=1.256))
    table, choice = E.select(b, t)
    assert list(table[table.eligible].candidate) == ["D0", "D10", "P0", "P10"]
    assert choice["candidate"] == "D0" and choice["tie_set"] == ["D0", "D10", "P0", "P10"]
    # a clear winner (more than 0.1 pp better) is not overruled by simplicity
    b, t = tables(dict(anchor=1.10, D0=1.12, P10=1.14), dict(anchor=4.77, D0=2.0, P10=1.5))
    assert E.select(b, t)[1]["candidate"] == "P10"


def test_a_candidate_that_costs_the_bright_side_more_than_005_pp_is_not_eligible_however_good_its_faint_side():
    b, t = tables(dict(anchor=1.10, D0=1.20, P0=1.16), dict(anchor=4.77, D0=0.5, P0=1.0))
    table, choice = E.select(b, t)
    by = table.set_index("candidate")
    assert not by.loc["D0", "bright_ok"] and not by.loc["P0", "bright_ok"]  # D0 costs +0.10 pp, P0 +0.06 pp: both over the line of +0.05
    assert by.loc["D0", "faint_ok"] and by.loc["P0", "faint_ok"] and choice is None


def test_a_candidate_that_gains_less_than_one_point_on_the_faint_side_is_not_eligible_and_nothing_eligible_stops_the_study():
    b, t = tables(dict(anchor=1.10, D0=1.10, P10=1.10), dict(anchor=4.77, D0=3.9, P10=3.8))  # gains 0.87 and 0.97 pp
    table, choice = E.select(b, t)
    assert choice is None and not table.eligible.any()
    # exactly at the lines (+0.05 / -1.0) is eligible
    b, t = tables(dict(anchor=1.10, D10=1.15), dict(anchor=4.70, D10=3.70))
    assert E.select(b, t)[1]["candidate"] == "D10"


def _members(object_id, rows):
    base = dict(object_id=object_id, detection_id="", poserr_arcsec=0.05, psf_fwhm_arcsec=1.2, ref_epoch=2015.0, mag=19.0, mag_band="r", snr=50.0, ls_sigma_arcsec=np.nan)
    return [dict(base, **r, detection_id=f"{object_id}{i}") for i, r in enumerate(rows)]


def test_the_faint_side_counts_the_share_of_clean_objects_beyond_half_an_arcsecond_for_the_whole_object():
    ra0, dec0, ra1, dec1 = 150.0, 2.0, 150.01, 2.0
    off = 0.8 / 3600.0  # the Pan-STARRS1 row of object A is 0.8'' off: beyond the identification radius 0.6'' of the truth, so only the Legacy Surveys row reaches the source
    rows = _members("A", [dict(catalog=R.LS, ra=ra0, dec=dec0), dict(catalog=R.PS1, ra=ra0, dec=dec0 + off)])
    rows += _members("B", [dict(catalog=R.LS, ra=ra1, dec=dec1), dict(catalog=R.PS1, ra=ra1, dec=dec1)])
    a = pd.DataFrame(rows)
    # the anchor of Stage 1: the Pan-STARRS1 position for A (the wrong one), the Legacy Surveys position for B
    a["object_ra"] = np.where(a.object_id == "A", ra0, ra1)
    a["object_dec"] = np.where(a.object_id == "A", dec0 + off, dec1)
    a["object_anchor_catalog"] = R.PS1
    truth = pd.DataFrame(dict(ra=[ra0, ra1], dec=[dec0, dec1], HSCimagAuto=[21.0, 21.0]))
    d = E.faint_residuals(a, truth, "synthetic")
    s = E.faint_summary(d).set_index("variant")
    assert s.loc["anchor", "objects"] == 2 and np.isclose(s.loc["anchor", "F_gt_0p5_pct"], 50.0)  # A: 0.8'' (beyond), B: 0
    for n in ("D0", "D10", "P0", "P10"):
        assert s.loc[n, "F_gt_0p5_pct"] == 0.0, n  # the documented floor of Legacy Surveys (0.02'') is under that of Pan-STARRS1 (0.022''): LS is printed for A
    by = E.faint_by_imag(d)
    assert set(by.imag_bin) == {"20-22"}


def test_the_region_bootstrap_of_a_variant_that_equals_the_anchor_is_exactly_zero_and_one_that_always_gains_is_negative():
    rng = np.random.default_rng(1)
    rows = []
    for region in range(6):
        for i in range(200):
            far = rng.random() < 0.2
            rows.append(dict(region=f"r{region}", variant="anchor", object_id=i, residual=0.8 if far else 0.1))
            rows.append(dict(region=f"r{region}", variant="same", object_id=i, residual=0.8 if far else 0.1))
            rows.append(dict(region=f"r{region}", variant="better", object_id=i, residual=0.1))
    p = E.pair_vs_anchor(pd.DataFrame(rows), 0.5).set_index("variant")
    assert p.loc["same"].abs().max() == 0.0
    assert p.loc["better", "hi95"] < 0 and p.loc["better", "diff_vs_anchor_pp"] < -10


def test_the_selection_can_be_made_on_the_epoch_metric_u_and_the_two_metrics_may_disagree():
    """Review 2026-12-01 08:47: U compares the chosen row's coordinates with the UNMOVED Gaia J2016.0 position, so an old-epoch row costs what its proper motion x dt costs; the selection rule is the same."""
    names = NAMES
    m = dict(anchor=1.10, D0=1.12, D10=1.13, P0=1.12, P10=1.14)
    u = dict(anchor=2.00, D0=2.10, D10=1.50, P0=2.10, P10=1.45)  # an epoch term pays off on U only
    b = pd.DataFrame(dict(variant=names, M_gt_0p3_pct=[m.get(n, 1.10) for n in names], MU_gt_0p3_pct=[u.get(n, 2.00) for n in names]))
    f = pd.DataFrame(dict(variant=names, F_gt_0p5_pct=[{"anchor": 4.77}.get(n, 1.26) for n in names]))
    assert E.select(b, f, "M")[1]["candidate"] == "D0"  # F ties: the simplest
    choice_u = E.select(b, f, "U")[1]
    assert choice_u["candidate"] in ("D0", "D10", "P0", "P10")
    assert set(E.select(b, f, "U")[0].dM_vs_anchor_pp.round(2)) != set(E.select(b, f, "M")[0].dM_vs_anchor_pp.round(2))  # the bright column really differs


def test_the_pair_table_can_compare_a_variant_with_another_variant_and_on_another_residual_column():
    rows = []
    for region in range(5):
        for i in range(100):
            far = i < 10
            rows.append(dict(region=f"r{region}", variant="D0", object_id=i, residual=0.1, residual_nopm=0.5 if far else 0.1, pm_mas_yr=60.0 if far else 1.0))
            rows.append(dict(region=f"r{region}", variant="P10", object_id=i, residual=0.1, residual_nopm=0.1, pm_mas_yr=60.0 if far else 1.0))
    d = pd.DataFrame(rows)
    on_m = E.pair_vs_anchor(d, 0.3, "residual", "D0").set_index("variant")
    on_u = E.pair_vs_anchor(d, 0.3, "residual_nopm", "D0").set_index("variant")
    assert on_m.loc["P10", "diff_vs_D0_pp"] == 0.0 and on_u.loc["P10", "diff_vs_D0_pp"] == -10.0 and on_u.loc["P10", "hi95"] == -10.0
    pm = E.by_pm(d)
    assert pm[(pm.variant == "D0") & (pm.pm_bin == ">=50")].MU_gt_0p3_pct.iloc[0] == 100.0
    assert pm[(pm.variant == "P10") & (pm.pm_bin == ">=50")].MU_gt_0p3_pct.iloc[0] == 0.0


def _pair(rule_point, lo, hi):
    return pd.DataFrame(dict(variant=["anchor", "D0"], diff_vs_anchor_pp=[0.0, rule_point], lo95=[0.0, lo], hi95=[0.0, hi]))


def test_the_adoption_conditions_of_addendum_2_are_on_the_upper_bounds_and_all_three_must_hold():
    ok = E.adoption(_pair(0.014, -0.005, 0.035), _pair(0.005, -0.015, 0.026), _pair(-3.5, -3.9, -3.1))
    assert ok["adoption_candidate"] and all(ok[k]["passed"] for k in ("B-M", "B-U", "F"))
    # the point estimate is fine but the interval crosses the line: not a candidate
    assert not E.adoption(_pair(0.02, -0.01, 0.051), _pair(0.005, -0.015, 0.026), _pair(-3.5, -3.9, -3.1))["B-M"]["passed"]
    assert not E.adoption(_pair(0.014, -0.005, 0.035), _pair(0.03, 0.0, 0.0501), _pair(-3.5, -3.9, -3.1))["B-U"]["passed"]
    # the faint side needs a real improvement: an interval that only excludes zero is not enough
    weak = E.adoption(_pair(0.014, -0.005, 0.035), _pair(0.005, -0.015, 0.026), _pair(-0.8, -1.2, -0.4))
    assert not weak["F"]["passed"] and not weak["adoption_candidate"]
    # exactly on the line passes
    assert E.adoption(_pair(0.0, -0.1, 0.05), _pair(0.0, -0.1, 0.05), _pair(-2.0, -3.0, -1.0))["adoption_candidate"]
