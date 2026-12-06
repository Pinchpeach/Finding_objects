"""region_candidates.py: pool, overlap rule, SHA-256 order and the committed manifest (offline; synthetic bricks, no data)."""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

V2 = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(V2 / "benchmark" / "lowlat_qso"))
sys.path.insert(0, str(V2 / "benchmark"))
import region_candidates as R  # noqa: E402

DEC0 = 30.0  # |b| is about 60 deg around (150, 30)


def _bricks(n: int = 6, nexp_r: int = 2) -> pd.DataFrame:
    """A row of 15-arcmin bricks (centres 15 arcmin apart on the sky) around (150, 30)."""
    step = 0.25 / np.cos(np.radians(DEC0))
    ra = 150.0 + step * np.arange(n)
    return pd.DataFrame(dict(brickname=[f"{int(r * 10):04d}p{int(DEC0 * 10):03d}" for r in ra], ra=ra, dec=DEC0, nexp_g=1, nexp_r=nexp_r, nexp_i=1, nexp_z=1))


def _ex(rows) -> pd.DataFrame:
    return pd.DataFrame([dict(label=lab, name=f"{lab}_{k}", ra=ra, dec=dec, r_arcmin=r) for k, (lab, ra, dec, r) in enumerate(rows)], columns=["label", "name", "ra", "dec", "r_arcmin"])


EMPTY = _ex([])


def test_list_order_is_the_sha256_of_the_name_and_the_list_hash_is_defined():
    c, _, _ = R.candidates(_bricks(8), None, EMPTY)
    want = sorted(c.name, key=lambda n: (hashlib.sha256(n.encode()).hexdigest(), n))
    assert list(c.name) == want and list(c["rank"]) == list(range(1, 9))
    assert all(n.startswith("cq_") for n in c.name)
    assert R.list_sha256(["a", "b"]) == hashlib.sha256(b"a\nb\n").hexdigest()


def test_the_list_does_not_depend_on_the_row_order_of_bricks_or_old_regions():
    b = _bricks(12)
    ex = _ex([("x", 150.0, DEC0, 3.0), ("y", 150.7, DEC0, 12.0)])
    c1, _, _ = R.candidates(b, None, ex)
    c2, _, _ = R.candidates(b.sample(frac=1.0, random_state=3).reset_index(drop=True), None, ex.sample(frac=1.0, random_state=5).reset_index(drop=True))
    assert list(c1.name) == list(c2.name) and R.list_sha256(c1.name) == R.list_sha256(c2.name)


def test_pool_needs_all_four_bands_high_latitude_and_the_tile_footprint():
    assert len(R.candidates(_bricks(4), None, EMPTY)[0]) == 4
    assert len(R.candidates(_bricks(4, nexp_r=0), None, EMPTY)[0]) == 0  # no r: not a griz brick
    low = _bricks(3).assign(ra=100.0, dec=0.0, brickname=["a", "b", "c"])  # (100, 0) is at b of about -8 deg
    assert len(R.candidates(low, None, EMPTY)[0]) == 0
    tiles = pd.DataFrame(dict(ra=[150.0], dec=[DEC0]))
    b = _bricks(4).assign(ra=[150.0, 150.2, 153.0, 160.0])
    c, steps, _ = R.candidates(b, tiles, EMPTY)
    assert len(c) == 2 and steps.bricks.tolist()[-2:] == [2, 2]  # 1.6 deg from the tile centre; (153, 30) and (160, 30) are farther


def test_overlap_rule_removes_a_centre_not_farther_than_the_sum_and_keeps_a_farther_one():
    ra0 = 150.0
    for r_old in (3.0, 12.0):
        need = R.RADIUS_ARCMIN + r_old + R.MARGIN_ARCMIN  # arcmin
        near = _bricks(1).assign(dec=DEC0 + (need - 0.01) / 60.0)
        far = _bricks(1).assign(dec=DEC0 + (need + 0.01) / 60.0, brickname="far")
        near["brickname"] = "near"
        ex = _ex([("old", ra0, DEC0, r_old)])
        c, _, rem = R.candidates(pd.concat([near, far], ignore_index=True), None, ex)
        assert list(c.brickname) == ["far"]
        assert rem.removes_alone.iloc[0] == 1 and rem.removes_after_earlier_lists.iloc[0] == 1


def test_removal_table_attributes_first_and_alone_in_manifest_order():
    b = _bricks(3)
    ex = _ex([("first", b.ra.iloc[0], DEC0, 3.0), ("second", b.ra.iloc[0], DEC0, 3.0), ("far", 10.0, -60.0, 3.0)])
    _, _, rem = R.candidates(b, None, ex)
    d = rem.set_index("label")
    assert d.loc["first", "removes_alone"] == d.loc["second", "removes_alone"] == 1
    assert d.loc["first", "removes_after_earlier_lists"] == 1 and d.loc["second", "removes_after_earlier_lists"] == 0 and d.loc["far", "removes_alone"] == 0


def test_listed_centres_of_adjacent_bricks_keep_the_margin_and_the_check_reports_it():
    c, _, _ = R.candidates(_bricks(6), None, EMPTY)
    ex = _ex([("old", 150.0, DEC0 + 1.0, 3.0)])
    chk = R.check_selected(c, ex)
    assert chk["min_distance_between_listed_centres_arcmin"] > chk["required_distance_between_listed_centres_arcmin"]  # 15 arcmin apart > 2 * 4 + 6
    assert chk["min_gap_to_old_regions_arcmin"] > chk["required_gap_arcmin"] and chk["tightest_old_list"] == "old"


def test_duplicate_brickname_is_refused():
    b = _bricks(2).assign(brickname="same")
    with pytest.raises(ValueError):
        R.candidates(b, None, EMPTY)


def test_manifest_reader_refuses_duplicates_and_bad_radius(tmp_path):
    head = "label,path,format,name_col,ra_col,dec_col,radius_arcmin,radius_col,note\n"
    pd.DataFrame(dict(name=["a"], ra=[1.0], dec=[2.0], r=[0.0])).to_csv(tmp_path / "t.csv", index=False)
    (tmp_path / "m.csv").write_text(head + 't,t.csv,csv,name,ra,dec,,r,"x"\n')
    with pytest.raises(ValueError):
        R.read_exclusions(tmp_path / "m.csv", tmp_path)  # radius 0
    (tmp_path / "m2.csv").write_text(head + 't,t.csv,csv,name,ra,dec,3,,"x"\n' + 't,t.csv,csv,name,ra,dec,3,,"y"\n')
    with pytest.raises(ValueError):
        R.read_exclusions(tmp_path / "m2.csv", tmp_path)  # duplicate label


def test_committed_manifest_files_exist_and_row_counts_are_pinned():
    ex, inp = R.read_exclusions(R.HERE / "region_exclusions.csv")
    rows = dict(zip(inp.label, inp.rows))
    assert rows == dict(
        pair29=29, ruwe_cal36=36, dr4_d2_72=72, dr4_d3_200=200, ab76=76, set_c60=60, indep_a197=197, indep_b185=185, indep_missing18=18, lowlat_cal169=169, lowlat_conf140=140, lowlat_posconf130=130,
        m3_control120=120, third120=120, rless_confirm120=120, rless_density120=120, deep_cosmos26=26, deep_cosmos17=17, cosmos_gaps15=15, association26=26,
    )
    assert len(ex) == sum(rows.values()) and (ex.r_arcmin > 0).all() and ex.r_arcmin.max() == 12.0
    assert inp.sha256.str.len().eq(64).all()


def test_constants_follow_the_earlier_brick_selection_and_the_draft():
    import rless_confirm as RC  # noqa: E402

    assert R.TILE_RADIUS_DEG == RC.TILE_RADIUS_DEG and R.RADIUS_ARCMIN == RC.CONE_RADIUS_ARCMIN and R.MIN_ABSB == RC.MIN_ABSB
    assert (R.N_DEFAULT, R.MARGIN_ARCMIN) == (300, 6.0)


RES = V2 / "benchmark" / "lowlat_qso" / "results_2026-12-06_region_candidates"


@pytest.mark.parametrize("variant", ["footprint", "no_footprint"])
def test_committed_lists_match_their_hashes_order_and_the_old_region_files(variant):
    import json

    d = RES / variant
    sel = pd.read_csv(d / "selected.csv")
    summ = json.loads((d / "summary.json").read_text())
    assert len(sel) == 300 and sel.name.is_unique and list(sel["rank"]) == list(range(1, 301))
    assert R.list_sha256(sel.name) == (d / "list_sha256.txt").read_text().strip() == summ["list_sha256"]
    assert R.BM.sha256(d / "selected.csv") == summ["selected_csv_sha256"]
    assert [hashlib.sha256(n.encode()).hexdigest() for n in sel.name] == list(sel.sha256)
    assert list(sel.sha256) == sorted(sel.sha256)  # the order is the SHA-256 order (the list is the head of the full order)
    assert (sel.pattern == "griz").all() and (sel.b_deg.abs() > R.MIN_ABSB).all()
    ex, inp = R.read_exclusions(R.HERE / "region_exclusions.csv")
    rec = pd.read_csv(d / "exclusion_lists.csv").set_index("label")
    assert list(rec.index) == list(inp.label)
    assert (rec.sha256 == inp.set_index("label").sha256).all() and (rec.rows == inp.set_index("label").rows).all()  # the old region files are unchanged since the list was made
    chk = R.check_selected(sel, ex)
    assert chk["min_gap_to_old_regions_arcmin"] > R.MARGIN_ARCMIN and chk["min_distance_between_listed_centres_arcmin"] > 2 * R.RADIUS_ARCMIN + R.MARGIN_ARCMIN
    assert chk == summ["check"]
    info = json.loads((d / "run_info.json").read_text())
    assert info["status"] == "ok" and info["dirty"] is False


def test_the_default_list_lies_in_the_desi_footprint_and_the_comparison_list_is_the_unrestricted_one():
    a = pd.read_csv(RES / "footprint" / "selected.csv")
    b = pd.read_csv(RES / "no_footprint" / "selected.csv")
    assert (a.tile_sep_deg < R.TILE_RADIUS_DEG).all() and "tile_sep_deg" not in b.columns
    assert len(set(a.name) & set(b.name)) == 119  # 40 % of the unrestricted list is inside the footprint list (README section 2)


def _matrix_regions(workflow: str) -> list[dict]:
    import yaml

    d = yaml.safe_load((V2.parent / ".github" / "workflows" / workflow).read_text())
    return d["jobs"]["field"]["strategy"]["matrix"]["region"]


def _walk_regions(o):
    if isinstance(o, dict):
        if {"name", "ra", "dec"} <= set(o):
            yield o
        for v in o.values():
            yield from _walk_regions(v)
    elif isinstance(o, list):
        for v in o:
            yield from _walk_regions(v)


def test_every_region_of_the_independent_field_workflows_is_in_the_manifest():
    """The score tables hold 197 + 185 of the 200 + 200 regions; the other 18 are in region_exclusions_independent_missing18.csv with the workflow's position and radius (default 12 arcmin)."""
    import json

    extra = pd.read_csv(R.HERE / "region_exclusions_independent_missing18.csv")
    assert len(extra) == 18 and extra.name.is_unique
    for wf, score, which in (
        ("v2_independent_truth.yml", "independent_fields_scores", "A"),
        ("v2_independent_truth_b.yml", "independent_fields_b_scores", "B"),
    ):
        matrix = {r["name"]: r for r in _matrix_regions(wf)}
        scored = {x["field"] for x in json.loads((V2 / "benchmark" / score / "fields_blind.json").read_text())}
        mine = extra[extra.set == which]
        assert len(matrix) == 200 and scored <= set(matrix)
        assert set(mine.name) == set(matrix) - scored and not (set(mine.name) & scored)  # the two parts together are the whole matrix
        for r in mine.itertuples():
            m = matrix[r.name]
            assert (r.ra, r.dec) == (m["ra"], m["dec"]) and r.r_arcmin == float(m.get("r", 12))


def test_every_region_of_the_locked_set_c_workflow_is_a_manifest_region():
    import yaml

    d = yaml.safe_load((V2.parent / ".github" / "workflows" / "v2_locked_set_c.yml").read_text())
    regs = pd.DataFrame(list(_walk_regions(d)))
    c = pd.read_csv(V2 / "benchmark" / "fields_c.csv")
    assert len(regs) == 60 and set(regs.name) == set(c.name)
