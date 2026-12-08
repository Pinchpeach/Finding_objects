"""The DESI DR1 list x DR10 band-state counts (PREREG_DESI_DR1_BAND_COUNTS_2026-12-06.md) on a synthetic list: match rules, the three readings of "all four bands observed",
T1 / T2 / T3, the release groups, the brick groups and the command."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

V2 = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(V2 / "benchmark" / "lowlat_qso"))
import desi_dr1_band_counts as C  # noqa: E402


def _row(bid, release=10000, fl=(10.0, 10.0, 10.0, 10.0), iv=(1.0, 1.0, 1.0, 1.0), nobs=(2, 2, 2, 2), sep=0.1):
    d = dict(benchmark_id=bid, catalog="DESI Legacy Surveys DR10", release=release, brickid=1, type="PSF", maskbits=0, _sep_arcsec=sep, match_threshold_arcsec=2.0)
    for b, f, i, n in zip("griz", fl, iv, nobs):
        d.update({f"flux_{b}": f, f"flux_ivar_{b}": i, f"nobs_{b}": n})
    for b in ("g", "r", "i", "z", "w1", "w2"):
        d[f"mw_transmission_{b}"] = 1.0
    for b in ("w1", "w2"):
        d[f"flux_{b}"], d[f"flux_ivar_{b}"] = 5.0, 1.0
    return d


def _item(bid, cls, rbin, ra, dec):
    return dict(benchmark_id=bid, ra=ra, dec=dec, truth_class=cls, truth_subclass="", z=0.1, r_mag=20.0, r_bin=rbin, desi_targetid=hash(bid) % 10**9, desi_program="dark")


TRUTH = pd.DataFrame([
    _item("D1", "STAR", "18-20", 10.0, 5.0),  # all four detected
    _item("D2", "GALAXY", "20-21", 40.0, 5.0),  # g observed but S/N < 3, i and z detected -> T2
    _item("D3", "QSO", "22-23", 130.0, 50.0),  # north: no i
    _item("D4", "GALAXY", "21-22", 150.0, 5.0),  # no feature row
    _item("D5", "STAR", "20-21", 180.0, 5.0),  # g not observed (nobs 0, ivar 0) -> T3, not T2
    _item("D6", "QSO", "22-23", 205.0, 5.0),  # the only row is farther than the match threshold
    _item("D7", "GALAXY", "20-21", 230.0, 5.0),  # g with ivar 0 but nobs > 0: observed, not detected -> T2, not T2_strict
])
FEATS = pd.DataFrame([
    _row("D1"),
    _row("D1", sep=1.5),  # duplicate row: the nearest is kept
    _row("D2", fl=(1.0, 10.0, 10.0, 10.0)),
    _row("D3", release=9010, iv=(1.0, 1.0, 0.0, 1.0), nobs=(2, 2, 0, 2)),
    _row("D5", fl=(0.0, 10.0, 10.0, 10.0), iv=(0.0, 1.0, 1.0, 1.0), nobs=(0, 2, 2, 2)),
    _row("D6", sep=3.0),
    _row("D7", fl=(0.0, 10.0, 10.0, 10.0), iv=(0.0, 1.0, 1.0, 1.0), nobs=(2, 2, 2, 2)),
])


def _items():
    x, info = C.merge_items(TRUTH, FEATS)
    return C.prepare(x), info


def test_the_nearest_row_is_kept_and_a_row_beyond_the_match_threshold_is_no_row():
    x, info = _items()
    assert info == dict(n_items=7, n_feature_rows=7, n_duplicate_rows_dropped=1, n_items_with_row=5)
    h = x.set_index("benchmark_id").has_row
    assert h.to_dict() == {"D1": True, "D2": True, "D3": True, "D4": False, "D5": True, "D6": False, "D7": True}
    assert x.set_index("benchmark_id").loc["D1", "_sep_arcsec"] == pytest.approx(0.1)


def test_three_readings_of_all_four_observed_and_the_release_groups():
    x = _items()[0].set_index("benchmark_id")
    assert x.loc["D1", ["all4_nobs", "all4_ivar", "all4_det"]].tolist() == [True, True, True]
    assert x.loc["D2", ["all4_nobs", "all4_ivar", "all4_det"]].tolist() == [True, True, False]  # g has ivar > 0 but S/N 1
    assert x.loc["D3", ["all4_nobs", "all4_ivar", "all4_det"]].tolist() == [False, False, False]
    assert x.loc["D5", ["all4_nobs", "all4_ivar", "all4_det"]].tolist() == [False, False, False]
    assert x.loc["D7", ["all4_nobs", "all4_ivar", "all4_det"]].tolist() == [True, False, False]  # nobs > 0 but ivar 0: only the nobs reading counts it
    assert x.loc[["D4", "D6"], ["all4_nobs", "all4_ivar", "all4_det"]].to_numpy().sum() == 0  # no row: nothing is observed
    assert x.rel_group.to_dict() == {"D1": "south", "D2": "south", "D3": "north", "D4": "no_row", "D5": "south", "D6": "no_row", "D7": "south"}
    assert x.loc["D3", "nobs_pattern"] == "grz" and x.loc["D1", "nobs_pattern"] == "griz" and x.loc["D4", "nobs_pattern"] == "no_row"


def test_tiers_follow_the_entry_conditions_of_prior_gi():
    x = _items()[0].set_index("benchmark_id")
    assert x.tier.to_dict() == {"D1": "T1", "D2": "T2", "D3": "T3", "D4": "no_row", "D5": "T3", "D6": "no_row", "D7": "T2"}
    assert x.tier_strict.to_dict()["D7"] == "T3"  # g has nobs > 0 but ivar 0: the strict reading (both conditions) does not take it
    assert x.tier_strict.to_dict()["D2"] == "T2"


def test_tables_count_what_the_rules_say():
    x = _items()[0]
    b = C.band_counts(x).set_index(["truth_class", "r_bin"])
    a = b.loc[("ALL", "ALL")]
    assert (a.n_items, a.n_has_row, a.n_south, a.n_north, a.n_no_row) == (7, 5, 3 + 1, 1, 2)
    assert (a.n_all4_nobs, a.n_all4_ivar, a.n_all4_det) == (3, 2, 1)
    assert a.share_all4_nobs_of_rows == pytest.approx(3 / 5) and a.n_unobs_i == 1 and a.n_unobs_g == 1
    t = C.tier_counts(x).set_index(["truth_class", "r_bin", "subset"])
    r = t.loc[("ALL", "ALL", "has_row")]
    assert (r.n, r.n_T1, r.n_T2, r.n_T3, r.n_T2_strict) == (5, 1, 2, 2, 1)
    s = t.loc[("GALAXY", "ALL", "all4_nobs")]
    assert (s.n, s.n_T2) == (2, 2)
    p = C.nobs_pattern(x)
    assert p[(p.truth_class == "ALL") & (p.nobs_pattern == "griz")].n.iloc[0] == 3
    cells = C.cell_counts(x)
    assert cells.n_items.sum() == 7 and (cells.ra_window == "5-15").sum() == 1 and (cells.ra_window == "other").sum() == 0


def test_brick_groups_come_from_the_position_lookup(monkeypatch):
    def brick(ra, dec, pattern, region):
        return dict(ra=ra, dec=dec, ra1=ra - 0.1, ra2=ra + 0.1, dec1=dec - 0.1, dec2=dec + 0.1, pattern=pattern, region=region)

    # ``brick_of`` asks the tree for 8 neighbours, so the synthetic table needs at least 8 bricks: far away filler bricks (the real table has 366,912)
    filler = [brick(300 + 5 * k, -70, "griz", "south") for k in range(8)]
    south = pd.DataFrame([brick(10, 5, "griz", "south"), brick(40, 5, "grz", "south"), brick(180, 5, "z", "south"), *filler])
    north = pd.DataFrame([brick(130, 50, "grz", "north")])
    monkeypatch.setattr(C.BM, "load_bricks", lambda p: south)
    monkeypatch.setattr(C.BM, "load_north", lambda p: north)
    x = _items()[0]
    g = pd.Series(C.brick_group(x, Path("s"), Path("n")), index=x.benchmark_id)
    assert g["D1"] == "south_griz" and g["D2"] == "south_grz" and g["D3"] == "north" and g["D5"] == "south_other"
    assert g["D4"] == "outside" and g["D7"] == "outside"  # no brick of the synthetic table covers them
    x["brick_group"] = g.to_numpy()
    bt = C.brick_counts(x).set_index(["truth_class", "r_bin"]).loc[("ALL", "ALL")]
    assert (bt.n_south_griz, bt.n_south_grz, bt.n_south_other, bt.n_north, bt.n_outside) == (1, 1, 1, 1, 3)
    assert bt.n_south_griz_and_all4_nobs == 1 and bt.n_all4_nobs_not_south_griz == 2


def test_command_writes_the_tables_and_the_run_info(tmp_path, monkeypatch):
    TRUTH.to_csv(tmp_path / "truth.csv", index=False)
    FEATS.to_csv(tmp_path / "features.csv", index=False)
    out = tmp_path / "out"
    monkeypatch.setattr(sys, "argv", ["desi_dr1_band_counts.py", "--truth", str(tmp_path / "truth.csv"), "--features", str(tmp_path / "features.csv"), "--out", str(out)])
    assert C.main() == 0
    for f in ("desi_band_counts.csv", "desi_nobs_pattern.csv", "desi_tiers.csv", "desi_cells.csv", "desi_items.csv.gz", "merge_summary.csv", "run_info.json"):
        assert (out / f).exists(), f
    assert not (out / "desi_bricks.csv").exists()  # the brick step needs the brick tables
    it = pd.read_csv(out / "desi_items.csv.gz")
    assert len(it) == 7 and set(it.tier) == {"T1", "T2", "T3", "no_row"}
    assert pd.read_csv(out / "merge_summary.csv").n_duplicate_rows_dropped.iloc[0] == 1
