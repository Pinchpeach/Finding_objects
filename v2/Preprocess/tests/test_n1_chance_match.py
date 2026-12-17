"""Tests of the N1 chance-match tool (``benchmark/n1_n3/n1_chance_lib.py``, ``n1_chance_match.py``, ``_child_stage1.py``): every count against a hand-made answer, on synthetic tables.

The tool runs the real stage 1 on stored raw data; nothing here does (the checks that need the real stage-1 code are the identity checks of the tool itself, ``n1_chance_match.py check``, run on
real cones before any value is read).  One test starts ``_child_stage1.py`` on a one-row raw folder to see the request-counter record.
"""

from __future__ import annotations

import json
import math
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

V2 = Path(__file__).resolve().parents[2]
TOOL = V2 / "benchmark" / "n1_n3"
sys.path.insert(0, str(TOOL))
sys.path.insert(0, str(V2 / "benchmark"))
import n1_chance_lib as C  # noqa: E402
import n1_chance_match as CM  # noqa: E402
import n1n3_lib as L  # noqa: E402

THR = {"AllWISE": 1.75, "2MASS PSC": 2.5}
LS, SDSS, PS1 = "DESI Legacy Surveys DR10", "SDSS DR18 PhotoObj", "Pan-STARRS1 DR2 MeanObject"
RA0, DEC0 = 10.0, 0.0


# ---- the sky ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
def test_offset_north_and_south_move_dec_by_the_arcseconds():
    ra, dec = C.offset_positions([10.0], [20.0], 60.0, 0.0)
    assert dec[0] == pytest.approx(20.0 + 1.0 / 60.0, abs=1e-12) and ra[0] == pytest.approx(10.0, abs=1e-12)
    ra, dec = C.offset_positions([10.0], [20.0], 60.0, 180.0)
    assert dec[0] == pytest.approx(20.0 - 1.0 / 60.0, abs=1e-12)


def test_offset_east_and_west_are_a_true_arc_length_and_east_is_larger_ra():
    for dec0 in (0.0, 60.0, -75.0):
        for arcsec, pa in ((60.0, 90.0), (120.0, 270.0), (60.0, 33.0)):
            ra, dec = C.offset_positions([10.0], [dec0], arcsec, pa)
            assert C.sep_arcsec(10.0, dec0, ra[0], dec[0]) == pytest.approx(arcsec, abs=1e-6)
    ra_e, _ = C.offset_positions([10.0], [60.0], 60.0, 90.0)
    ra_w, _ = C.offset_positions([10.0], [60.0], 60.0, 270.0)
    assert ra_e[0] > 10.0 > ra_w[0]
    assert (ra_e[0] - 10.0) == pytest.approx((60.0 / 3600.0) / math.cos(math.radians(60.0)), rel=1e-3)  # RA grows as 1/cos(dec)


def test_offset_north_then_south_cancel_and_ra_wraps():
    ra, dec = C.offset_positions([359.9999], [10.0], 120.0, 90.0)
    assert 0.0 <= ra[0] < 1.0  # wrapped through 360 (a great-circle move east: the way back is not 'west' at the new place, so only the meridian pair is tested for cancelling)
    n_ra, n_dec = C.offset_positions([123.0], [-33.0], 90.0, 0.0)
    s_ra, s_dec = C.offset_positions(n_ra, n_dec, 90.0, 180.0)
    assert s_ra[0] == pytest.approx(123.0, abs=1e-9) and s_dec[0] == pytest.approx(-33.0, abs=1e-9)


def test_offset_zero_is_the_identity_exactly():
    ra, dec = C.offset_positions([0.123456789012345, 359.5], [-12.5, 45.0], 0.0, 90.0)
    assert list(ra) == [0.123456789012345, 359.5] and list(dec) == [-12.5, 45.0]


def test_sep_arcsec_known_values():
    assert C.sep_arcsec(10.0, 0.0, 10.0, 1.0 / 60.0) == pytest.approx(60.0, abs=1e-6)
    assert C.sep_arcsec(0.0, 60.0, 1.0, 60.0) == pytest.approx(1800.0, rel=1e-3)  # 1 degree of RA at dec 60 is half a degree on the sky
    assert C.sep_arcsec(359.999, 0.0, 0.001, 0.0) == pytest.approx(7.2, abs=1e-6)  # across RA 0


# ---- the shifted raw folder -----------------------------------------------------------------------------------------------------------------------------------------------------------------
def write_raw(folder: Path) -> None:
    folder.mkdir(parents=True)
    pd.DataFrame({"catalog": ["AllWISE", "AllWISE", "AllWISE"], "catalog_object_id": ["w1", "w2", "w3"], "ra": ["10.0", "10.1", ""], "dec": ["20.0", "20.1", ""], "RAJ2000": ["10.0", "10.1", ""], "DEJ2000": ["20.0", "20.1", ""],
                  "W1mag": ["12.50", "13.0", "14.0"], "RA_pm": ["10.0", "10.1", ""], "DE_pm": ["20.0", "20.1", ""]}).to_csv(folder / "allwise_x.csv", index=False)  # fmt: skip
    pd.DataFrame({"catalog": ["2MASS PSC"], "catalog_object_id": ["t1"], "ra": ["10.0"], "dec": ["20.0"], "RAJ2000": ["10.0"], "DEJ2000": ["20.0"], "Jmag": ["15.100"]}).to_csv(folder / "twomass_x.csv", index=False)
    pd.DataFrame({"catalog": [LS], "catalog_object_id": ["l1"], "ra": ["10.0"], "dec": ["20.0"], "type": ["PSF"], "flux_r": ["3.2"]}).to_csv(folder / "desi_legacy_x.csv", index=False)
    (folder / "search.json").write_text('{"ra": 10.0, "dec": 20.0, "radius_arcmin": 4.0}')
    (folder / "notes.txt").write_text("catalog,ra,dec\nAllWISE,10.0,20.0\n")  # not a table of the raw folder (not .csv): must stay what it is even if its text looks like one
    (folder / "blob.fits").write_bytes(b"\xff\xfe\x00 not text")


def test_shift_raw_folder_moves_the_two_catalogues_opposite_and_links_the_rest(tmp_path):
    src, dst = tmp_path / "src", tmp_path / "dst"
    write_raw(src)
    info = C.shift_raw_folder(src, dst, 1.0, 0.0, 180.0)  # AllWISE north, 2MASS south
    aw = pd.read_csv(dst / "allwise_x.csv", dtype=str, keep_default_na=False)
    tm = pd.read_csv(dst / "twomass_x.csv", dtype=str, keep_default_na=False)
    assert float(aw.dec[0]) == pytest.approx(20.0 + 1.0 / 60.0, abs=1e-9) and float(aw.dec[1]) == pytest.approx(20.1 + 1.0 / 60.0, abs=1e-9)
    assert float(tm.dec[0]) == pytest.approx(20.0 - 1.0 / 60.0, abs=1e-9)  # the OPPOSITE way
    for c, d in (("RAJ2000", "DEJ2000"), ("RA_pm", "DE_pm")):  # the native copies move with ra / dec
        if c in aw.columns:
            assert float(aw[d][0]) == pytest.approx(float(aw.dec[0]), abs=1e-12) and float(aw[c][0]) == pytest.approx(float(aw.ra[0]), abs=1e-12)
    assert float(tm.DEJ2000[0]) == pytest.approx(float(tm.dec[0]), abs=1e-12)
    assert aw.ra[2] == "" and aw.dec[2] == "" and aw.RA_pm[2] == ""  # a row without a position is left as it is
    assert aw.W1mag.tolist() == ["12.50", "13.0", "14.0"] and tm.Jmag[0] == "15.100"  # other cells keep their text
    assert info["n_moved"] == {"AllWISE": 2, "2MASS PSC": 1} and info["n_unmoved"] == 1
    for name in ("desi_legacy_x.csv", "search.json", "notes.txt", "blob.fits"):  # optical, Gaia and the rest are NOT moved: links to the originals
        assert (dst / name).is_symlink() and (dst / name).resolve() == (src / name).resolve()
    assert sorted(info["files"]) == ["allwise_x.csv", "twomass_x.csv"]
    assert (dst / "notes.txt").read_text() == (src / "notes.txt").read_text() and (dst / "blob.fits").read_bytes() == (src / "blob.fits").read_bytes()


def test_shift_raw_folder_east_west_and_zero(tmp_path):
    src = tmp_path / "src"
    write_raw(src)
    C.shift_raw_folder(src, tmp_path / "e", 2.0, 90.0, 270.0)  # AllWISE east 2', 2MASS west 2'
    aw, tm = pd.read_csv(tmp_path / "e" / "allwise_x.csv"), pd.read_csv(tmp_path / "e" / "twomass_x.csv")
    assert C.sep_arcsec(10.0, 20.0, aw.ra[0], aw.dec[0]) == pytest.approx(120.0, abs=1e-5) and aw.ra[0] > 10.0
    assert C.sep_arcsec(10.0, 20.0, tm.ra[0], tm.dec[0]) == pytest.approx(120.0, abs=1e-5) and tm.ra[0] < 10.0
    C.shift_raw_folder(src, tmp_path / "z", 0.0, 0.0, 180.0)  # a zero shift moves nothing: every position column is numerically the same
    for n in ("allwise_x.csv", "twomass_x.csv"):
        a, b = pd.read_csv(src / n, dtype=str, keep_default_na=False), pd.read_csv(tmp_path / "z" / n, dtype=str, keep_default_na=False)
        assert list(a.columns) == list(b.columns)
        for c in ("ra", "dec", "RAJ2000", "DEJ2000", "RA_pm", "DE_pm"):
            if c in a.columns:
                assert pd.to_numeric(a[c], errors="coerce").equals(pd.to_numeric(b[c], errors="coerce")), c


def test_shift_raw_folder_refuses_a_table_without_ra_dec(tmp_path):
    (tmp_path / "src").mkdir()
    pd.DataFrame({"catalog": ["AllWISE"], "RAJ2000": ["1.0"], "DEJ2000": ["2.0"]}).to_csv(tmp_path / "src" / "allwise_x.csv", index=False)
    with pytest.raises(ValueError, match="without 'ra' / 'dec'"):
        C.shift_raw_folder(tmp_path / "src", tmp_path / "dst", 1.0, 0.0, 180.0)


def test_run_table_is_four_opposite_directions_of_1_arcmin_and_one_of_2():
    assert set(C.MAIN_RUNS) == {"sh1_aw_N_tm_S", "sh1_aw_S_tm_N", "sh1_aw_E_tm_W", "sh1_aw_W_tm_E"} and C.SENS_RUN == "sh2_aw_N_tm_S"
    for name, (arcmin, pa_aw, pa_tm) in C.RUNS.items():
        assert (pa_aw - pa_tm) % 360.0 == 180.0, name  # opposite directions
        assert arcmin == (2.0 if name == C.SENS_RUN else 1.0)
    assert {C.RUNS[r][1] for r in C.MAIN_RUNS} == {0.0, 90.0, 180.0, 270.0}  # N, E, S, W for AllWISE


# ---- strata -----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
def test_ls_type_groups():
    assert [C.ls_type_group(t) for t in ("PSF", "psf", "REX", "EXP", "DEV", "SER", "DUP", "", None, float("nan"))] == [C.PSF_GROUP] * 3 + [C.EXT_GROUP] * 3 + [C.OTHER_GROUP] * 4


def test_ls_r_strata_follow_units_py():
    assert [C.ls_r_stratum(f) for f in ("10", "6.3", "1.0", "0.5", "0", "-2", "", "x", None, float("nan"))] == ["r<22", "r<22", "r>=22", "r>=22", "none", "none", "none", "none", "none", "none"]
    assert C.ls_r_stratum(10 ** ((22.5 - 21.999) / 2.5)) == "r<22" and C.ls_r_stratum(10 ** ((22.5 - 22.001) / 2.5)) == "r>=22"


def test_read_ls_info_takes_type_and_flux_and_drops_duplicate_ids(tmp_path):
    pd.DataFrame({"catalog_object_id": ["1", "1", "2"], "type": ["PSF", "EXP", "REX"], "flux_r": ["3", "4", "5"], "other": ["a", "b", "c"]}).to_csv(tmp_path / "desi_legacy_a.csv", index=False)
    t = C.read_ls_info(tmp_path)
    assert t.catalog_object_id.tolist() == ["1", "2"] and t.ls_type.tolist() == ["PSF", "REX"] and t.ls_flux_r.tolist() == ["3", "5"]
    assert list(t.columns) == ["catalog_object_id", "ls_type", "ls_flux_r"]
    assert len(C.read_ls_info(tmp_path / "empty_does_not_exist")) == 0


def test_read_ls_info_of_a_header_only_ls_file_is_empty_and_pairs_without_ls_rows_still_get_strata(tmp_path):
    """152 of the 169 ``lowlat_cal`` cones have an LS file of five header columns and no row (LS DR10 returned nothing): no ``type`` / ``flux_r`` column, no LS row, and SDSS / PS1 pairs are 'not LS'."""
    (tmp_path / "desi_legacy_a.csv").write_text("catalog,catalog_object_id,object_name,ra,dec\n")
    ls = C.read_ls_info(tmp_path)
    assert len(ls) == 0 and list(ls.columns) == ["catalog_object_id", "ls_type", "ls_flux_r"]
    assoc = assoc_table()
    pairs = C.pair_frame(assoc[assoc.catalog != LS], THR, ls)
    assert len(pairs) == 2 and set(pairs.type_group) == {C.NOT_LS} and set(pairs.r_stratum) == {C.NOT_LS} and set(pairs.opt_catalog) == {"SDSS", "PS1"} and set(pairs.ls_type) == {""}


# ---- anchors and pairs of a stage-1 table ----------------------------------------------------------------------------------------------------------------------------------
def at(arcsec: float, pa: float):
    ra, dec = C.offset_positions([RA0], [DEC0], arcsec, pa)
    return float(ra[0]), float(dec[0])


def assoc_table():
    """Stage-1 table of six objects around (RA0, DEC0), cone radius 4' (edge limit 210'').  OBJ1: AllWISE anchor 100'' N (in the edge) + LS L1 (PSF, r<22, nsep 1.0 in) + SDSS S1 (nsep 2.0 out);
    OBJ2: AllWISE anchor 215'' N (outside the edge) + LS L2 (nsep 3.0 out); OBJ3: 2MASS anchor 50'' E + LS L3 (EXP, r>=22, nsep 2.4 in) + PS1 P3 (nsep 2.6 out) + a GALEX row; OBJ4: LS anchor + AllWISE
    matched (nsep 5, not G_A); OBJ5: AllWISE anchor 30'' N, no pairs; OBJ6: AllWISE anchor 20'' N + LS L6 (PSF, no r, nsep 0.5 in) + LS L6b (REX, r<22, nsep 2.2 out)."""
    rows = []

    def add(oid, det, cat, cid, status, nsep, anchor, apos):
        rows.append(dict(object_id=oid, detection_id=det, catalog=cat, catalog_object_id=cid, ra=apos[0], dec=apos[1], association_status=status, normalized_separation=nsep,
                         match_separation_arcsec=None if nsep is None else nsep * 0.4, object_anchor_catalog=anchor, object_ra=apos[0], object_dec=apos[1]))  # fmt: skip

    p1, p2, p3, p5, p6 = at(100, 0), at(215, 0), at(50, 90), at(30, 0), at(20, 0)
    add("OBJ1", "a1", "AllWISE", "w1", "new", None, "AllWISE", p1); add("OBJ1", "d_l1", LS, "L1", "matched", 1.0, "AllWISE", p1); add("OBJ1", "d_s1", SDSS, "S1", "matched", 2.0, "AllWISE", p1)  # noqa: E702
    add("OBJ2", "a2", "AllWISE", "w2", "new", None, "AllWISE", p2); add("OBJ2", "d_l2", LS, "L2", "matched", 3.0, "AllWISE", p2)  # noqa: E702
    add("OBJ3", "t3", "2MASS PSC", "t3", "new", None, "2MASS PSC", p3); add("OBJ3", "d_l3", LS, "L3", "matched", 2.4, "2MASS PSC", p3); add("OBJ3", "d_p3", PS1, "P3", "matched", 2.6, "2MASS PSC", p3); add("OBJ3", "g3", "GALEX", "g3", "matched", 9.9, "2MASS PSC", p3)  # noqa: E702
    add("OBJ4", "d_l4", LS, "L4", "new", None, LS, p5); add("OBJ4", "a4", "AllWISE", "w4", "matched", 5.0, LS, p5)  # noqa: E702
    add("OBJ5", "a5", "AllWISE", "w5", "new", None, "AllWISE", p5)
    add("OBJ6", "a6", "AllWISE", "w6", "new", None, "AllWISE", p6); add("OBJ6", "d_l6", LS, "L6", "matched", 0.5, "AllWISE", p6); add("OBJ6", "d_l6b", LS, "L6b", "matched", 2.2, "AllWISE", p6)  # noqa: E702
    return pd.DataFrame(rows)


def ls_table():
    return pd.DataFrame({"catalog_object_id": ["L1", "L2", "L3", "L4", "L6", "L6b"], "ls_type": ["PSF", "EXP", "EXP", "PSF", "PSF", "REX"], "ls_flux_r": ["10", "5", "1.0", "5", "0", "6"]})


def run_tables(assoc=None, cone="c1"):
    assoc = assoc_table() if assoc is None else assoc
    anchors = C.anchor_frame(assoc, RA0, DEC0, 4.0)
    pairs = C.pair_frame(assoc, THR, ls_table())
    return C.per_anchor(anchors, pairs).assign(cone=cone, run="real"), pairs.assign(cone=cone, run="real")


def base(d: dict) -> dict:
    """The four base counts of a ``cell_counts`` dict (the per-catalogue slot columns have their own tests)."""
    return {k: d[k] for k in C.CELL_COLS}


def cells(A, S_in, S_out, A_with_out, out_c=None, with_out_c=None, free=None, multi=0, rows=0) -> list:
    """One cone's cell counts in ``C.ALL_COLS`` order.  Without the per-catalogue arguments every out pair is an LS pair, every anchor with an out pair has it in LS and every slot of every catalogue is free
    (``free`` = ``{catalogue: free slots}``, the rest are all A).  ``multi`` / ``rows`` are the reported-only ``A_out_multi`` / ``slot_multi_rows``."""
    d = dict(A=A, S_in=S_in, S_out=S_out, A_with_out=A_with_out, A_out_multi=multi, slot_multi_rows=rows)
    for c in C.OPT_CATALOGS:
        d[f"S_out_{c}"] = (out_c or {"LS": S_out}).get(c, 0)
        d[f"A_with_out_{c}"] = (with_out_c or {"LS": A_with_out}).get(c, 0)
        d[f"A_free_{c}"] = (free or {}).get(c, A)
    return [d[c] for c in C.ALL_COLS]


def test_anchor_frame_only_allwise_and_2mass_anchors_and_the_edge_rule():
    a = C.anchor_frame(assoc_table(), RA0, DEC0, 4.0).set_index("object_id")
    assert sorted(a.index) == ["OBJ1", "OBJ2", "OBJ3", "OBJ5", "OBJ6"]  # OBJ4 has an LS anchor
    assert a.in_edge.to_dict() == {"OBJ1": True, "OBJ2": False, "OBJ3": True, "OBJ5": True, "OBJ6": True}  # 215'' > 240'' - 30'' = 210''
    assert a.sep_centre_arcsec["OBJ1"] == pytest.approx(100.0, abs=1e-4) and a.anchor["OBJ3"] == "2MASS PSC"
    b = C.anchor_frame(assoc_table(), RA0, DEC0, 3.0)  # a smaller cone: the limit is 150''
    assert b.set_index("object_id").in_edge.to_dict() == {"OBJ1": True, "OBJ2": False, "OBJ3": True, "OBJ5": True, "OBJ6": True}
    c = C.anchor_frame(assoc_table(), RA0, DEC0, 2.0)  # limit 90'': OBJ1 at 100'' is out
    assert c.set_index("object_id").in_edge["OBJ1"] == False and c.set_index("object_id").in_edge["OBJ3"] == True  # noqa: E712


def test_the_edge_is_judged_at_the_position_the_run_made():
    moved = assoc_table()  # the same table with every anchor position moved 120'' north: what a shifted run's table looks like
    new = [C.offset_positions([r], [d], 120.0, 0.0) for r, d in zip(moved.object_ra, moved.object_dec)]
    moved["object_ra"], moved["object_dec"] = [float(x[0][0]) for x in new], [float(x[1][0]) for x in new]
    a = C.anchor_frame(moved, RA0, DEC0, 4.0).set_index("object_id")
    assert a.in_edge["OBJ1"] == False and a.in_edge["OBJ5"] == True  # 100'' + 120'' = 220'' is out, 30'' + 120'' = 150'' is in  # noqa: E712


def test_pair_frame_is_the_n1_pairs_with_strata():
    pairs = C.pair_frame(assoc_table(), THR, ls_table()).set_index("catalog_object_id")
    assert sorted(pairs.index) == ["L1", "L2", "L3", "L6", "L6b", "P3", "S1"]  # GALEX, Gaia and the AllWISE row of OBJ4 are not pairs
    assert pairs.out.to_dict() == {"L1": False, "S1": True, "L2": True, "L3": False, "P3": True, "L6": False, "L6b": True}  # strict >, per the ANCHOR's threshold (AllWISE 1.75, 2MASS 2.5)
    assert pairs.opt_catalog.to_dict() == {"L1": "LS", "S1": "SDSS", "L2": "LS", "L3": "LS", "P3": "PS1", "L6": "LS", "L6b": "LS"}
    assert pairs.type_group.to_dict() == {"L1": C.PSF_GROUP, "S1": C.NOT_LS, "L2": C.EXT_GROUP, "L3": C.EXT_GROUP, "P3": C.NOT_LS, "L6": C.PSF_GROUP, "L6b": C.PSF_GROUP}
    assert pairs.r_stratum.to_dict() == {"L1": "r<22", "S1": C.NOT_LS, "L2": "r<22", "L3": "r>=22", "P3": C.NOT_LS, "L6": "none", "L6b": "r<22"}
    assert pairs.ls_type.to_dict() == {"L1": "PSF", "S1": "", "L2": "EXP", "L3": "EXP", "P3": "", "L6": "PSF", "L6b": "REX"}


def test_pair_at_the_threshold_is_not_out():
    a = assoc_table()
    a.loc[a.detection_id == "d_l1", "normalized_separation"] = 1.75
    a.loc[a.detection_id == "d_l3", "normalized_separation"] = 2.5
    pr = C.pair_frame(a, THR, ls_table()).set_index("detection_id")
    assert not pr.out["d_l1"] and not pr.out["d_l3"]


def test_per_anchor_counts_and_the_psf_in_flag():
    anchors, _ = run_tables()
    a = anchors.set_index("object_id")
    assert a.n_pairs.to_dict() == {"OBJ1": 2, "OBJ2": 1, "OBJ3": 2, "OBJ5": 0, "OBJ6": 2}
    assert a.n_out.to_dict() == {"OBJ1": 1, "OBJ2": 1, "OBJ3": 1, "OBJ5": 0, "OBJ6": 1}
    assert a.has_psf_in.to_dict() == {"OBJ1": True, "OBJ2": False, "OBJ3": False, "OBJ5": False, "OBJ6": True}  # a PSF LS row inside the cut; an out PSF row does not count


def test_psf_in_flag_ignores_psf_rows_outside_the_cut_and_non_psf_rows():
    a = assoc_table()
    a.loc[a.detection_id == "d_l1", "normalized_separation"] = 1.8  # the PSF row of OBJ1 is now out
    anchors, _ = run_tables(a)
    assert anchors.set_index("object_id").has_psf_in["OBJ1"] == False  # noqa: E712


# ---- the counts and the ratios ---------------------------------------------------------------------------------------------------------------------------------------------------------
def test_cell_counts_all_scopes():
    anchors, pairs = run_tables()
    assert base(C.cell_counts(anchors, pairs, {})) == dict(A=4, S_in=3, S_out=3, A_with_out=3)  # OBJ2 is outside the edge: its pair is not counted
    assert base(C.cell_counts(anchors, pairs, {"anchor": "2MASS PSC"})) == dict(A=1, S_in=1, S_out=1, A_with_out=1)
    assert base(C.cell_counts(anchors, pairs, {"anchor": "AllWISE"})) == dict(A=3, S_in=2, S_out=2, A_with_out=2)
    assert base(C.cell_counts(anchors, pairs, {"type_group": C.PSF_GROUP})) == dict(A=4, S_in=2, S_out=1, A_with_out=1)  # A stays the whole anchor count
    assert base(C.cell_counts(anchors, pairs, {"type_group": C.EXT_GROUP})) == dict(A=4, S_in=1, S_out=0, A_with_out=0)  # L2 (EXP, out) is outside the edge
    assert base(C.cell_counts(anchors, pairs, {"r_stratum": "r>=22"})) == dict(A=4, S_in=1, S_out=0, A_with_out=0)
    assert base(C.cell_counts(anchors, pairs, {"opt_catalog": "PS1"})) == dict(A=4, S_in=0, S_out=1, A_with_out=1)
    assert base(C.cell_counts(anchors, pairs, {"opt_catalog": "SDSS"})) == dict(A=4, S_in=0, S_out=1, A_with_out=1)


def test_cell_counts_without_psf_in_anchors():
    anchors, pairs = run_tables()
    assert base(C.cell_counts(anchors, pairs, {}, drop_psf_in_anchors=True)) == dict(A=2, S_in=1, S_out=1, A_with_out=1)  # OBJ1 and OBJ6 dropped with their pairs
    assert base(C.cell_counts(anchors, pairs, {"anchor": "AllWISE"}, drop_psf_in_anchors=True)) == dict(A=1, S_in=0, S_out=0, A_with_out=0)


def test_cell_table_per_cone_and_sum_equals_cell_counts():
    a1, p1 = run_tables(cone="c1")
    a2, p2 = run_tables(cone="c2")
    a2 = a2[a2.object_id != "OBJ3"]
    p2 = p2[p2.object_id != "OBJ3"]
    anchors, pairs = pd.concat([a1, a2]), pd.concat([p1, p2])
    t = C.cell_table(anchors, pairs, {})
    t4 = t[list(C.CELL_COLS)]
    assert t4.loc["c1"].tolist() == [4, 3, 3, 3] and t4.loc["c2"].tolist() == [3, 2, 2, 2]
    assert list(t.columns) == list(C.ALL_COLS)
    assert base(C.cell_counts(anchors, pairs, {})) == dict(A=7, S_in=5, S_out=5, A_with_out=5)
    assert {k: int(t[k].sum()) for k in C.ALL_COLS} == C.cell_counts(anchors, pairs, {})  # cell_counts is the column sums of cell_table, slot columns included
    one = C.cell_table(anchors, pairs.iloc[0:0], {})
    assert one.loc["c1"][list(C.CELL_COLS)].tolist() == [4, 0, 0, 0]  # no pairs at all: the anchors are still counted
    assert one.loc["c1"][[f"A_free_{c}" for c in C.OPT_CATALOGS]].tolist() == [4, 4, 4]  # ... and every slot is free


def test_cell_table_does_not_mix_object_ids_of_different_cones():
    a1, p1 = run_tables(cone="c1")
    a2, p2 = run_tables(cone="c2")
    a2 = a2.assign(in_edge=False)  # in cone c2 no anchor is inside the edge: its pairs must not be counted through c1's OBJ ids
    t = C.cell_table(pd.concat([a1, a2]), pd.concat([p1, p2]), {})
    assert t.loc["c2"].tolist() == [0] * len(C.ALL_COLS) and t.loc["c1"][list(C.CELL_COLS)].tolist() == [4, 3, 3, 3]  # c2: no anchor, so no pair and no free slot (its in-cut rows are not held against c1's anchors either)
    assert t.loc["c1"][[f"A_free_{c}" for c in C.OPT_CATALOGS]].tolist() == [1, 4, 4]


def test_ratio_is_the_per_anchor_ratio_and_is_not_clipped():
    assert C.ratio(10, 100, 5, 25) == pytest.approx(0.5)  # (10/100) / (5/25)
    assert C.ratio(60, 100, 5, 25) == pytest.approx(3.0)  # above 1 stays above 1
    for args in ((1, 0, 1, 1), (1, 1, 0, 1), (1, 1, 1, 0)):
        assert math.isnan(C.ratio(*args))
    assert C.ratio(0, 100, 5, 25) == 0.0


def test_f_values_use_the_right_columns():
    shift = dict(zip(C.ALL_COLS, cells(100, 20, 10, 8)))
    real = dict(zip(C.ALL_COLS, cells(25, 10, 5, 4)))
    f = C.f_values(shift, real)
    assert f["f_in"] == pytest.approx((20 / 100) / (10 / 25)) and f["f_out"] == pytest.approx((10 / 100) / (5 / 25)) and f["f_out_anchor"] == pytest.approx((8 / 100) / (4 / 25))
    assert list(f) == list(C.ESTIMATORS) and "f_in_star" not in f  # no slot-corrected f_in: A_free is defined by the absence of an in-cut row


def test_cell_table_free_slots_and_the_per_catalogue_counts():
    """The slot columns by hand on the fixture.  Anchors inside the edge: OBJ1, OBJ3, OBJ5, OBJ6.  In-cut rows: LS L1 (OBJ1), L3 (OBJ3), L6 (OBJ6).  Out-of-cut rows: SDSS S1 (OBJ1), PS1 P3 (OBJ3),
    LS L6b (OBJ6); L2 of OBJ2 is outside the edge.  A slot is free when the anchor has no IN-cut row of that catalogue (an out-of-cut row does not hold it)."""
    anchors, pairs = run_tables()
    names = lambda k: [f"{k}_{c}" for c in C.OPT_CATALOGS]  # noqa: E731

    def row(scope, **kw):
        t = C.cell_counts(anchors, pairs, scope, **kw)
        assert sum(t[k] for k in names("S_out")) == t["S_out"]  # every out pair is a pair of one of the three catalogues
        return [t[k] for k in names("A_free")], [t[k] for k in names("S_out")], [t[k] for k in names("A_with_out")]

    assert row({}) == ([1, 4, 4], [1, 1, 1], [1, 1, 1])  # LS: OBJ1, OBJ3, OBJ6 hold it, OBJ5 is free; SDSS and PS1 slots are held by no one (their rows are out of the cut)
    # a stratum restricts the out pairs that are counted, not the slots: a slot is held by an in-cut row of ANY stratum (L3, an EXP row, holds the LS slot of OBJ3 whatever stratum is asked for)
    assert row({"type_group": C.PSF_GROUP}) == ([1, 4, 4], [1, 0, 0], [1, 0, 0])
    assert row({"type_group": C.EXT_GROUP}) == ([1, 4, 4], [0, 0, 0], [0, 0, 0])
    assert row({"r_stratum": "r>=22"}) == ([1, 4, 4], [0, 0, 0], [0, 0, 0])
    assert row({"opt_catalog": "SDSS"}) == ([1, 4, 4], [0, 1, 0], [0, 1, 0])
    # the anchor catalogue restricts the anchors, so the slots are counted over those anchors only
    assert row({"anchor": "2MASS PSC"}) == ([0, 1, 1], [0, 0, 1], [0, 0, 1])
    assert row({"anchor": "AllWISE"}) == ([1, 3, 3], [1, 1, 0], [1, 1, 0])
    # the sensitivity leaves OBJ1 and OBJ6 out with their rows: OBJ3 still holds the LS slot, OBJ5 is free
    assert row({}, drop_psf_in_anchors=True) == ([1, 2, 2], [0, 0, 1], [0, 0, 1])
    # per cone: a second cone with OBJ3 removed has its own slots
    a2, p2 = run_tables(cone="c2")
    a2, p2 = a2[a2.object_id != "OBJ3"], p2[p2.object_id != "OBJ3"]
    a1, p1 = run_tables(cone="c1")
    t = C.cell_table(pd.concat([a1, a2]), pd.concat([p1, p2]), {})
    assert t.loc["c1", names("A_free")].tolist() == [1, 4, 4] and t.loc["c2", names("A_free")].tolist() == [1, 3, 3]


def test_cell_table_refuses_a_pair_of_a_catalogue_outside_the_three():
    anchors, pairs = run_tables()
    for other in ("GALEX", None):  # a name that is not LS / SDSS / PS1, and a missing one
        bad = pairs.assign(opt_catalog=pairs.opt_catalog.where(pairs.detection_id != "d_s1", other))
        with pytest.raises(ValueError, match="outside"):
            C.cell_table(anchors, bad, {})
    C.cell_table(anchors, pairs.iloc[0:0], {})  # no pair at all is fine


def test_slot_ratio_sums_the_catalogues_one_by_one_and_is_nan_without_a_denominator():
    shift = dict(zip(C.ALL_COLS, cells(100, 20, 14, 12, out_c={"LS": 10, "SDSS": 4}, with_out_c={"LS": 8, "SDSS": 3})))
    real = dict(zip(C.ALL_COLS, cells(25, 10, 5, 4, free={"LS": 5, "SDSS": 20, "PS1": 25})))
    assert C.slot_expected(shift, real) == pytest.approx(10 / 100 * 5 + 4 / 100 * 20 + 0 / 100 * 25) and C.slot_expected(shift, real) == pytest.approx(1.3)
    assert C.slot_expected(shift, real, "A_with_out") == pytest.approx(8 / 100 * 5 + 3 / 100 * 20)
    f = C.f_values(shift, real)
    assert f["f_out_star"] == pytest.approx(1.3 / 5) and f["f_out_anchor_star"] == pytest.approx(1.0 / 4)  # over the real M_out and the real number of anchors with an out pair
    assert C.slot_ratio(shift, real) == f["f_out_star"] and C.slot_ratio(shift, real, "A_with_out") == f["f_out_anchor_star"]
    # every slot free (no in-cut row anywhere in the real run): the correction changes nothing, f_out_star == f_out
    free = dict(zip(C.ALL_COLS, cells(25, 10, 5, 4)))
    g = C.f_values(shift, free)
    assert g["f_out_star"] == pytest.approx(g["f_out"]) and g["f_out_star"] == pytest.approx(0.7)
    # not clipped at 1, and zero when the shifted runs have no out pair at all
    big = dict(zip(C.ALL_COLS, cells(100, 20, 60, 12)))
    assert C.f_values(big, free)["f_out_star"] == pytest.approx(60 / 100 * 25 / 5) and C.f_values(dict(zip(C.ALL_COLS, cells(100, 0, 0, 0))), real)["f_out_star"] == 0.0
    # a shifted run without anchors, or a real run without out pairs: undefined
    assert math.isnan(C.f_values(dict(zip(C.ALL_COLS, cells(0, 0, 0, 0))), real)["f_out_star"]) and math.isnan(C.slot_expected(dict(zip(C.ALL_COLS, cells(0, 0, 0, 0))), real))
    none_out = dict(zip(C.ALL_COLS, cells(25, 10, 0, 0)))
    assert math.isnan(C.f_values(shift, none_out)["f_out_star"]) and math.isnan(C.f_values(shift, none_out)["f_out_anchor_star"])


def test_slot_expected_divides_by_the_free_slots_of_the_shifted_run():
    """9th edition: E = sum over c of S_out,c / A_shift_free,c * A_real_free,c.  A shifted anchor whose slot of c holds an in-cut row cannot take an out-of-cut row of c, so it is not in the denominator."""
    shift = dict(zip(C.ALL_COLS, cells(100, 20, 14, 12, out_c={"LS": 10, "SDSS": 4}, with_out_c={"LS": 8, "SDSS": 3}, free={"LS": 60, "SDSS": 80})))  # PS1: all 100 free
    real = dict(zip(C.ALL_COLS, cells(25, 10, 5, 4, free={"LS": 5, "SDSS": 20, "PS1": 25})))
    assert C.slot_expected(shift, real) == pytest.approx(10 / 60 * 5 + 4 / 80 * 20 + 0 / 100 * 25) and C.slot_expected(shift, real) == pytest.approx(11 / 6)
    assert C.slot_expected(shift, real, "A_with_out") == pytest.approx(8 / 60 * 5 + 3 / 80 * 20) and C.slot_expected(shift, real, "A_with_out") == pytest.approx(17 / 12)
    f = C.f_values(shift, real)
    assert f["f_out_star"] == pytest.approx(11 / 6 / 5) and f["f_out_anchor_star"] == pytest.approx(17 / 12 / 4)
    # against the A_shift denominator the LS term is larger by 1 / (1 - q_LS) = 100 / 60, the SDSS term by 100 / 80, the PS1 term (q = 0) is the same
    q = {c: C.in_cut_share(shift, c) for c in C.OPT_CATALOGS}
    assert q == pytest.approx({"LS": 0.4, "SDSS": 0.2, "PS1": 0.0})
    assert 10 / 60 * 5 == pytest.approx(10 / 100 * 5 / (1 - q["LS"])) and 4 / 80 * 20 == pytest.approx(4 / 100 * 20 / (1 - q["SDSS"]))
    # a catalogue without a free slot in the shifted run has no rate: undefined (not zero), even without out pairs; f_out, which divides by all anchors, stays defined
    dead = dict(zip(C.ALL_COLS, cells(100, 20, 0, 0, free={"SDSS": 0})))
    assert math.isnan(C.slot_expected(dead, real)) and math.isnan(C.slot_expected(dead, real, "A_with_out")) and math.isnan(C.f_values(dead, real)["f_out_star"]) and C.f_values(dead, real)["f_out"] == 0.0


def test_in_cut_share_is_one_minus_the_free_share():
    c = dict(zip(C.ALL_COLS, cells(100, 0, 0, 0, free={"LS": 70, "SDSS": 100, "PS1": 90})))
    assert [C.in_cut_share(c, k) for k in C.OPT_CATALOGS] == pytest.approx([0.3, 0.0, 0.1])
    assert all(math.isnan(C.in_cut_share(dict(zip(C.ALL_COLS, cells(0, 0, 0, 0))), k)) for k in C.OPT_CATALOGS)  # no anchor


def test_cell_table_reports_anchors_with_out_pairs_of_several_catalogues_and_rows_per_slot():
    """Reported-only counts.  ``A_out_multi``: anchors (in the edge and the anchor scope) with out pairs of two or more catalogues, counted once however many; ``slot_multi_rows``: (anchor, catalogue)
    cases with two or more matched rows (in or out of the cut, any stratum), counted once however many rows."""
    anchors, pairs = run_tables()

    def counts(extra=(), scope=None):
        p = pd.concat([pairs, *extra]) if extra else pairs
        t = C.cell_counts(anchors, p, scope or {})
        return t["A_out_multi"], t["slot_multi_rows"]

    def clone(det, oid, new_det, **kw):
        return pairs[pairs.detection_id == det].assign(object_id=oid, detection_id=new_det, **kw)

    assert counts() == (0, 1)  # OBJ6 has L6 (in) and L6b (out): two LS rows; no anchor has out pairs of two catalogues
    s6 = clone("d_s1", "OBJ6", "d_s6")  # OBJ6 gets an out pair of SDSS beside its LS out pair
    assert counts([s6]) == (1, 1)
    p6 = clone("d_p3", "OBJ6", "d_p6", anchor="AllWISE")  # the clone of OBJ3's PS1 row sits on an AllWISE anchor
    assert counts([s6, p6]) == (1, 1)  # three catalogues: still one anchor
    p1 = clone("d_p3", "OBJ1", "d_p1", anchor="AllWISE")  # OBJ1: SDSS out (S1) + PS1 out
    assert counts([s6, p6, p1]) == (2, 1)
    assert counts([clone("d_l1", "OBJ1", "d_l1b"), clone("d_l1", "OBJ1", "d_l1c")]) == (0, 2)  # three LS rows of OBJ1: one case, plus the one of OBJ6
    assert counts([clone("d_s1", "OBJ2", "d_s2"), clone("d_l2", "OBJ2", "d_l2b")]) == (0, 1)  # OBJ2 is outside the edge: not counted
    assert counts([clone("d_s1", "OBJ1", "d_s1b")]) == (0, 2)  # two out pairs of the SAME catalogue make no multi-catalogue anchor, but a second row in the slot
    assert counts([], {"type_group": C.EXT_GROUP}) == (0, 1)  # the stratum of extended types holds L3 only, and the rows per slot are counted over all rows of the anchors
    assert counts([s6, p6, p1], {"type_group": C.PSF_GROUP}) == (0, 1)  # the SDSS and PS1 pairs are not LS: the stratum has OBJ6's L6b only; the rows per slot do not depend on the stratum
    assert counts([s6, p6, p1], {"anchor": "2MASS PSC"}) == (0, 0) and counts([s6, p6, p1], {"anchor": "AllWISE"}) == (2, 1)


def test_quantiles():
    q = C.quantiles([1, 2, 3, 4, 5])
    assert q["q0"] == 1 and q["q50"] == 3 and q["q100"] == 5 and q["q25"] == 2
    assert all(math.isnan(v) for v in C.quantiles([]).values()) and C.quantiles(["a", None, 2.0])["q50"] == 2.0
    r = C.quantiles(list(range(101)))  # the quantiles of the definition: 0, 5, 25, 50, 75, 95, 100 per cent
    assert list(r) == ["q0", "q5", "q25", "q50", "q75", "q95", "q100"] and [r[k] for k in r] == [0, 5, 25, 50, 75, 95, 100]


def test_a_scope_on_a_column_that_does_not_exist_is_empty():
    df = pd.DataFrame({"a": [1, 2]})
    assert C.scope_mask(df, {"missing": 1}).sum() == 0 and C.scope_mask(df, {"a": 1, "missing": 1}).sum() == 0 and C.scope_mask(df, {}).sum() == 2 and C.scope_mask(df, {"a": 2}).tolist() == [False, True]


def random_cells(rs, n, a, s_in, s_out, awo) -> np.ndarray:
    """``n`` cones of random cell counts (integer ranges ``[lo, hi)`` for the anchors, the in-cut and out-of-cut pairs and the anchors with an out pair); the out pairs are split at random between LS, SDSS and
    PS1, the free slots of each catalogue are the anchors minus 0-2.  ``rs``: a numpy Generator or RandomState."""
    draw = (lambda r: rs.integers(*r, n)) if hasattr(rs, "integers") else (lambda r: rs.randint(*r, n))
    A, S_in, S_out, AWO = draw(a), draw(s_in), draw(s_out), draw(awo)
    sd, p1 = np.minimum(S_out, draw((0, 2))), np.minimum(S_out, draw((0, 2)))
    cols = dict(A=A, S_in=S_in, S_out=S_out, A_with_out=AWO, S_out_SDSS=sd, S_out_PS1=np.minimum(S_out - sd, p1), A_free_LS=A - draw((0, 3)), A_free_SDSS=A - draw((0, 3)), A_free_PS1=A - draw((0, 3)))
    cols["S_out_LS"] = S_out - cols["S_out_SDSS"] - cols["S_out_PS1"]
    cols["A_out_multi"], cols["slot_multi_rows"] = np.zeros(n), np.zeros(n)
    for c in C.OPT_CATALOGS:
        cols[f"A_with_out_{c}"] = np.minimum(cols[f"S_out_{c}"], AWO)
    return np.column_stack([cols[c] for c in C.ALL_COLS]).astype(float)


def test_bootstrap_ci_is_a_point_when_every_cone_is_alike_and_nan_for_no_cones():
    real = np.array([cells(10, 5, 2, 2, free={"LS": 6, "SDSS": 10, "PS1": 8})] * 6, dtype=float)
    shift = np.array([cells(20, 4, 4, 3, out_c={"LS": 3, "SDSS": 1}, with_out_c={"LS": 2, "SDSS": 1}, free={"LS": 15, "PS1": 10})] * 6, dtype=float)  # A_shift_free = (15, 20, 10)
    ci = C.bootstrap_ci(real, [shift, shift], n_boot=200)
    f_out = (4 / 20) / (2 / 10)
    assert ci["f_out"]["lo"] == pytest.approx(f_out) and ci["f_out"]["hi"] == pytest.approx(f_out) and ci["f_out"]["n_nan"] == 0
    assert ci["f_in"]["lo"] == pytest.approx((4 / 20) / (5 / 10))  # f_in and f_out keep A_shift
    star = (3 / 15 * 6 + 1 / 20 * 10 + 0 / 10 * 8) / 2  # sum over the catalogues of (S_c / A_shift_free_c) * A_real_free_c, over M_out
    star_anchor = (2 / 15 * 6 + 1 / 20 * 10 + 0 / 10 * 8) / 2
    assert star == pytest.approx(0.85) and star != pytest.approx((3 / 20 * 6 + 1 / 20 * 10) / 2)  # not the value with the A_shift denominator (0.8)
    assert ci["f_out_star"]["lo"] == pytest.approx(star) and ci["f_out_star"]["hi"] == pytest.approx(star) and ci["f_out_star"]["n_nan"] == 0
    assert ci["f_out_anchor_star"]["lo"] == pytest.approx(star_anchor) and ci["f_out_anchor_star"]["hi"] == pytest.approx(star_anchor)
    assert set(ci) == set(C.ESTIMATORS)
    dead = shift.copy()
    dead[:, list(C.ALL_COLS).index("A_free_LS")] = 0  # no shifted anchor with a free LS slot: the rate of LS is undefined, so is f_out_star; f_out (all anchors) is not affected
    cd = C.bootstrap_ci(real, [dead], n_boot=30)
    assert cd["f_out_star"]["n_nan"] == 30 and math.isnan(cd["f_out_star"]["lo"]) and cd["f_out_anchor_star"]["n_nan"] == 30 and cd["f_out"]["n_nan"] == 0
    e = C.bootstrap_ci(np.zeros((0, len(C.ALL_COLS))), [np.zeros((0, len(C.ALL_COLS)))], n_boot=10)
    assert set(e) == set(C.ESTIMATORS) and all(math.isnan(e[k]["lo"]) and e[k]["n_nan"] == 10 for k in C.ESTIMATORS)
    with pytest.raises(ValueError, match="columns"):
        C.bootstrap_ci(np.zeros((3, 4)), [np.zeros((3, 4))], n_boot=10)  # the four base columns alone are not enough any more


def test_bootstrap_ci_brackets_the_estimate_and_is_reproducible():
    rng = np.random.default_rng(1)
    real, shift = random_cells(rng, 40, (8, 12), (3, 7), (1, 4), (1, 3)), random_cells(rng, 40, (18, 22), (2, 6), (2, 6), (1, 4))
    ci1, ci2 = C.bootstrap_ci(real, [shift], n_boot=500), C.bootstrap_ci(real, [shift], n_boot=500)
    assert ci1 == ci2
    ix = {c: i for i, c in enumerate(C.ALL_COLS)}
    est = (shift[:, ix["S_out"]].sum() / shift[:, 0].sum()) / (real[:, ix["S_out"]].sum() / real[:, 0].sum())
    assert ci1["f_out"]["lo"] <= est <= ci1["f_out"]["hi"] and ci1["f_out"]["lo"] < ci1["f_out"]["hi"]
    est_star = sum(shift[:, ix[f"S_out_{c}"]].sum() / shift[:, ix[f"A_free_{c}"]].sum() * real[:, ix[f"A_free_{c}"]].sum() for c in C.OPT_CATALOGS) / real[:, ix["S_out"]].sum()
    assert ci1["f_out_star"]["lo"] <= est_star <= ci1["f_out_star"]["hi"] and ci1["f_out_star"]["lo"] < ci1["f_out_star"]["hi"]
    assert C.bootstrap_ci(real, [shift], n_boot=500, seed=1)["f_out"] != ci1["f_out"]  # the seed is used


def test_bootstrap_ci_resamples_cones_not_rows_of_different_cones():
    real = np.array([cells(10, 5, 2, 2), cells(10, 5, 2, 2)], dtype=float)
    shift = np.array([cells(10, 2, 0, 0), cells(10, 2, 10, 5)], dtype=float)  # one cone has all the out pairs
    ci = C.bootstrap_ci(real, [shift], n_boot=400)
    assert ci["f_out"]["lo"] == 0.0 and ci["f_out"]["hi"] > (10 / 20) / (4 / 20) * 1.5  # a resample of two copies of the second cone, or of the first twice
    assert ci["f_out_star"]["lo"] == 0.0 and ci["f_out_star"]["hi"] > (10 / 20) / (4 / 20) * 1.5  # the same for the slot-corrected one (every slot is free here, so it equals f_out)


# ---- the report -----------------------------------------------------------------------------------------------------------------------------------------------------------------------------
def report_inputs(factors=None):
    """Two arms (tA_, tB_), one cone each.  The real run of every cone is the table above; the shifted runs: the same table but with the pairs multiplied in cone tA (``factors``: run -> times, default 2), so f differs by arm."""
    anchors, pairs, cones, objects = [], [], [], []
    for cone in ("tA_x", "tB_y"):
        for run in CM.ALL_RUNS:
            a, p = run_tables(cone=cone)
            if run != "real" and cone == "tA_x":
                p = pd.concat([p] * (factors or {}).get(run, 2))
            anchors.append(a.assign(run=run))
            pairs.append(p.assign(run=run))
        cones.append(dict(cone=cone, ra=150.0, dec=2.2, n_ls_rows=5, has_ls_rows=True))
        objects.append(pd.DataFrame(dict(cone=cone, object_id=["O1", "O2", "O3"], primary_class=["QSO", "STAR", "QSO"], ls_r_missing=[True, False, False], ls_type=["PSF", "PSF", "EXP"], anchor=["AllWISE", "AllWISE", "2MASS PSC"], in_ga=True, has_m_out=[True, False, True])))
    return pd.concat(anchors, ignore_index=True), pd.concat(pairs, ignore_index=True), pd.DataFrame(cones), pd.concat(objects, ignore_index=True)


def test_build_report_per_arm_values():
    anchors, pairs, cones, objects = report_inputs()
    rep = CM.build_report(anchors, pairs, cones, objects, "rless_third", n_boot=50)
    s = rep["summary"].set_index(["arm", "scope"])
    # arm B: shifted == real, so S/A_shift equals M/A_real: f = 1 for all counts; arm A: the pairs are doubled: f_in = f_out = 2, the number of anchors with an out pair is not doubled
    assert s.loc[("arm B", "all"), "f_out_mean"] == pytest.approx(1.0) and s.loc[("arm B", "all"), "f_in_mean"] == pytest.approx(1.0)
    assert s.loc[("arm A", "all"), "f_out_mean"] == pytest.approx(2.0) and s.loc[("arm A", "all"), "f_in_mean"] == pytest.approx(2.0)
    assert s.loc[("arm A", "all"), "f_out_anchor_mean"] == pytest.approx(1.0)  # doubled rows sit on the same anchors
    assert s.loc[("arm A", "all"), ["A_real", "M_in", "M_out", "A_with_out_real"]].tolist() == [4, 3, 3, 3]
    assert s.loc[("arm A", "all"), "f_out_2arcmin"] == pytest.approx(2.0) and s.loc[("arm A", "all"), "f_out_min"] == s.loc[("arm A", "all"), "f_out_max"]
    assert s.loc[("arm A", "anchor=2MASS PSC"), "A_real"] == 1 and s.loc[("arm A", "type_group=PSF/REX"), "A_real"] == 4
    # the sensitivity drops the two anchors with a PSF LS row inside the cut: A 4 -> 2, S_out 3 -> 1 (doubled 2) and M_out stays the real run's 3
    assert s.loc[("arm A", "all"), "A_shift_mean_main_no_psf_in"] == 2 and s.loc[("arm A", "all"), "A_shift_mean_main"] == 4
    assert s.loc[("arm A", "all"), "f_out_mean_no_psf_in_anchors"] == pytest.approx((2 / 2) / (3 / 4))
    assert set(rep["summary"].arm) == {"arm A", "arm B"} and len(rep["summary"]) == 2 * len(CM.SCOPES)
    c = rep["counts"]
    assert len(c) == 2 * len(CM.SCOPES) * len(CM.ALL_RUNS) and set(c.run) == set(CM.ALL_RUNS)
    e = rep["edge"].set_index(["arm", "run"])
    assert e.loc[("arm A", "real"), "n_anchors_all"] == 5 and e.loc[("arm A", "real"), "n_anchors_in_edge"] == 4  # OBJ2 is outside the edge
    q = rep["quantiles"]
    assert set(q.rows) == {"real (M_out)", "shifted 1' runs pooled (S_out)", "shifted 2' (S_out)"} and q[(q.arm == "arm B") & (q.scope == "all") & (q.rows == "real (M_out)")].n.iloc[0] == 3
    b = rep["baseline_classes"]
    assert b[(b.arm == "arm A") & (b.which == "all independent objects")].n_objects.sum() == 3
    assert b[(b.arm == "arm A") & (b.which != "all independent objects")].n_objects.sum() == 2  # the two objects holding an M_out pair


def test_build_report_slot_corrected_columns():
    """By hand.  In the real runs the PS1 row of OBJ3 (P3, nsep 2.6 > 2.5, out) is moved inside the cut (2.4): OBJ3 now holds its PS1 slot, A_free is (LS, SDSS, PS1) = (1, 4, 3) and the real M_out is 2 (S1, L6b),
    the anchors with an out pair 2 (OBJ1, OBJ6).  The shifted runs keep the old table: 3 out pairs (one per catalogue) on 4 anchors, A_shift_free = (1, 4, 4); in arm A their pairs are doubled on the same anchors.
    (The fixture's OBJ6 holds two LS rows, L6 in and L6b out, against the premise of one row per catalogue and group: ``slot_multi_rows`` counts it.)"""
    anchors, pairs, cones, objects = report_inputs({"sh2_aw_N_tm_S": 5})
    is_p3 = (pairs.run == "real") & (pairs.detection_id == "d_p3")
    pairs.loc[is_p3, "normalized_separation"] = 2.4
    pairs.loc[is_p3, "out"] = False
    rep = CM.build_report(anchors, pairs, cones, objects, "rless_third", n_boot=50)
    s = rep["summary"].set_index(["arm", "scope"])
    a, b = s.loc[("arm A", "all")], s.loc[("arm B", "all")]
    assert [b.A_free_LS_real, b.A_free_SDSS_real, b.A_free_PS1_real] == [1, 4, 3] and b.M_out == 2 and b.A_with_out_real == 2
    # arm B: E_out = (1/1)*1 + (1/4)*4 + (1/4)*3 = 2.75 (rate per FREE shifted slot times the free real slots), f_out* = 2.75 / 2 = 1.375; without the correction f_out = (3/4) / (2/4) = 1.5
    assert b.E_out_star_mean_main == pytest.approx(2.75) and b.f_out_star_mean == pytest.approx(1.375) and b.f_out_mean == pytest.approx(1.5)
    assert b.f_out_star_min == pytest.approx(1.375) and b.f_out_star_max == pytest.approx(1.375) and b.f_out_anchor_star_mean == pytest.approx(1.375) and b.f_out_anchor_mean == pytest.approx(1.5)  # (3/4) / (2/4)
    # arm A: the main runs' pairs are doubled: E_out = 5.5, f_out* = 2.75, f_out = 3; the 2' run has them five-fold: f_out* = 6.875 (a column of its own, not in the mean); the anchors with an out pair are the same
    # anchors (one per catalogue): E_anchor = 2.75, f_out_anchor* = 1.375 in every run
    assert a.E_out_star_mean_main == pytest.approx(5.5) and a.f_out_star_mean == pytest.approx(2.75) and a.f_out_mean == pytest.approx(3.0) and a.f_out_anchor_star_mean == pytest.approx(1.375)
    assert a.f_out_star_2arcmin == pytest.approx(6.875) and a.f_out_anchor_star_2arcmin == pytest.approx(1.375) and a.f_out_2arcmin == pytest.approx(7.5)
    # the sensitivity (OBJ1 and OBJ6 out of the shifted runs): the anchors OBJ3, OBJ5 are left, only P3 is an out pair: A_shift_free = (1, 2, 2), E_out = (1/2) * 3 = 1.5 (arm A 3.0), f_out* = 0.75 (1.5);
    # the uncorrected f_out = (1/2) / (2/4) = 1 (2)
    assert b.f_out_star_mean_no_psf_in_anchors == pytest.approx(0.75) and b.f_out_mean_no_psf_in_anchors == pytest.approx(1.0)
    assert a.f_out_star_mean_no_psf_in_anchors == pytest.approx(1.5) and a.f_out_mean_no_psf_in_anchors == pytest.approx(2.0)
    # strata keep the free slots of all anchors (the shifted ones too): the PSF/REX stratum has the LS out pair L6b only (the SDSS and PS1 pairs are 'not LS'): E_out = (1/1) * A_real_free_LS(1) = 1 over
    # M_out(stratum) = 1; the SDSS line: E_out = (1/4) * 4 = 1 over its 1 real out pair
    t = s.loc[("arm B", "type_group=PSF/REX")]
    assert t.A_free_LS_real == 1 and t.M_out == 1 and t.E_out_star_mean_main == pytest.approx(1.0) and t.f_out_star_mean == pytest.approx(1.0) and t.f_out_mean == pytest.approx(1.0)
    d = s.loc[("arm B", "opt_catalog=SDSS")]
    assert d.M_out == 1 and d.E_out_star_mean_main == pytest.approx(1.0) and d.f_out_star_mean == pytest.approx(1.0)
    m = s.loc[("arm B", "anchor=2MASS PSC")]  # the 2MASS anchor OBJ3 alone: A = 1, LS and PS1 slots held (L3 in the cut, P3 now in the cut), SDSS free; it has no out pair in the real run
    assert [m.A_real, m.A_free_LS_real, m.A_free_SDSS_real, m.A_free_PS1_real, m.M_out] == [1, 0, 1, 0, 0] and math.isnan(m.f_out_star_mean)
    assert {f"{k}_ci_lo" for k in C.ESTIMATORS} <= set(rep["summary"].columns) and {f"{k}_boot_n_undefined" for k in C.ESTIMATORS} <= set(rep["summary"].columns)
    assert len(rep["counts"].columns.intersection(C.SLOT_COLS)) == len(C.SLOT_COLS)  # the counts table carries the per-catalogue columns of every run
    assert len(rep["counts"].columns.intersection(C.EXTRA_COLS)) == len(C.EXTRA_COLS)  # ... and the reported-only ones
    # q_c = share of the anchors whose slot of c holds an in-cut row: shifted runs (LS: 3 of 4), real run (LS 3 of 4, PS1 1 of 4 after the move)
    assert [b.q_LS_shift_mean_main, b.q_SDSS_shift_mean_main, b.q_PS1_shift_mean_main] == pytest.approx([0.75, 0.0, 0.0]) and [b.q_LS_real, b.q_SDSS_real, b.q_PS1_real] == pytest.approx([0.75, 0.0, 0.25])
    # the sizes of the anchor-unit double count and of the premise check: no anchor has out pairs of two catalogues; OBJ6 has two LS rows in the real run (1 case) and in the arm B shifted runs; the doubled
    # rows of arm A make five (anchor, catalogue) cases (OBJ1: LS, SDSS; OBJ3: LS, PS1; OBJ6: LS), in the 2' run too
    assert b.A_with_out_shift_mean_main == 3 and b.A_out_multi_real == 0 and b.A_out_multi_shift_mean_main == 0
    assert (b.slot_multi_rows_real, b.slot_multi_rows_shift_max, a.slot_multi_rows_real, a.slot_multi_rows_shift_max) == (1, 1, 1, 5)


def test_the_reported_shifted_columns_follow_the_runs_they_say():
    """q_c, ``A_with_out`` and ``A_out_multi`` are means over the four MAIN shifted runs (the 2' run is reported apart); the premise check ``slot_multi_rows_shift_max`` is the maximum over ALL shifted
    runs, the 2' run included.  Only the 2' run of arm B is changed: L1 of OBJ1 is out of the cut (OBJ1 now has out pairs of LS and SDSS and a free LS slot) and OBJ3 gets a second LS row."""
    anchors, pairs, cones, objects = report_inputs()
    sens = pairs.run == C.SENS_RUN
    is_l1 = sens & (pairs.detection_id == "d_l1") & pairs.cone.str.startswith("tB")
    pairs.loc[is_l1, "normalized_separation"] = 2.0
    pairs.loc[is_l1, "out"] = True
    extra = pairs[sens & (pairs.detection_id == "d_l3") & pairs.cone.str.startswith("tB")].assign(detection_id="d_l3b", catalog_object_id="L3b")
    rep = CM.build_report(anchors, pd.concat([pairs, extra], ignore_index=True), cones, objects, "rless_third", n_boot=20)
    b = rep["summary"].set_index(["arm", "scope"]).loc[("arm B", "all")]
    c = rep["counts"]
    c2 = c[(c.arm == "arm B") & (c.scope == "all") & (c.run == C.SENS_RUN)].iloc[0]
    assert (c2.A_free_LS, c2.A_out_multi, c2.A_with_out, c2.slot_multi_rows) == (2, 1, 3, 2)  # what the 2' run itself has: LS free at OBJ1 and OBJ5, OBJ1 with out pairs of two catalogues, three anchors with an out pair (OBJ1, OBJ3, OBJ6), two cases with two rows (OBJ3, OBJ6)
    assert b.q_LS_shift_mean_main == pytest.approx(0.75) and b.A_out_multi_shift_mean_main == 0 and b.A_with_out_shift_mean_main == 3  # the main runs only
    assert b.slot_multi_rows_real == 1 and b.slot_multi_rows_shift_max == 2  # the largest of all shifted runs, 1' and 2'


def test_the_estimate_is_the_mean_over_the_four_main_runs_and_the_2_arcmin_run_is_reported_apart():
    anchors, pairs, cones, objects = report_inputs({"sh1_aw_N_tm_S": 2, "sh1_aw_S_tm_N": 2, "sh1_aw_E_tm_W": 3, "sh1_aw_W_tm_E": 2, "sh2_aw_N_tm_S": 5})
    anchors = anchors[~((anchors.cone == "tA_x") & (anchors.run == "sh2_aw_N_tm_S") & (anchors.object_id == "OBJ5"))]  # the 2' run has one anchor fewer (one without pairs): 3 instead of 4
    row = CM.build_report(anchors, pairs, cones, objects, "rless_third", n_boot=50)["summary"].set_index(["arm", "scope"]).loc[("arm A", "all")]
    assert row.f_out_mean == pytest.approx((2 + 2 + 3 + 2) / 4) and row.f_out_min == pytest.approx(2.0) and row.f_out_max == pytest.approx(3.0)
    assert row.f_out_2arcmin == pytest.approx(5.0 * 4 / 3) and row.f_in_2arcmin == pytest.approx(5.0 * 4 / 3)  # the 2' run is its own column and stays out of the mean, the range and the interval
    assert row.A_shift_mean_main == 4 and row.f_out_ci_hi < 5.0 and row.f_out_ci_lo >= 2.0 - 1e-9


def test_build_report_passes_n_boot_and_the_main_runs_to_the_bootstrap(monkeypatch):
    """The interval of the report is the one ``bootstrap_ci`` gives for that arm's cones, the number of resamples asked for and the four main runs."""
    anchors, pairs, cones, objects = report_inputs()
    calls = []
    real_ci = C.bootstrap_ci

    def spy(real, shifted, **kw):
        calls.append((len(shifted), kw))
        return real_ci(real, shifted, **kw)

    monkeypatch.setattr(C, "bootstrap_ci", spy)
    rep = CM.build_report(anchors, pairs, cones, objects, "rless_third", n_boot=37)
    assert calls and all(n == len(C.MAIN_RUNS) == 4 and kw == {"n_boot": 37} for n, kw in calls)  # the number asked for (the resamples of a tiny table may all look alike, so the value alone cannot show it) and the four main runs
    s = rep["summary"].set_index(["arm", "scope"])
    a_arm, p_arm = anchors[anchors.cone.isin(cones.cone[cones.cone.str.startswith("tA_")])], pairs[pairs.cone.isin(cones.cone[cones.cone.str.startswith("tA_")])]
    names = sorted(cones.cone[cones.cone.str.startswith("tA_")])
    tabs = {run: C.cell_table(a_arm[a_arm.run == run], p_arm[p_arm.run == run], {}) for run in CM.ALL_RUNS}
    want = C.bootstrap_ci(CM.run_vec(tabs["real"], names), [CM.run_vec(tabs[r], names) for r in C.MAIN_RUNS], n_boot=37)
    row = s.loc[("arm A", "all")]
    for k in C.ESTIMATORS:
        assert row[f"{k}_boot_n_undefined"] == want[k]["n_nan"]
        for end in ("lo", "hi"):
            got, exp = row[f"{k}_ci_{end}"], want[k][end]
            assert (math.isnan(got) and math.isnan(exp)) or got == pytest.approx(exp, rel=1e-12), (k, end)


def test_build_report_set_without_arm_prefix_has_an_arm_with_every_cone():
    anchors, pairs, cones, objects = report_inputs()
    for t in (anchors, pairs, cones, objects):
        t["cone"] = t.cone.str.replace("tA_x", "lc_000").str.replace("tB_y", "lc_001")
    rep = CM.build_report(anchors, pairs, cones, objects, "lowlat_cal", n_boot=20)
    allc = rep["summary"][rep["summary"].arm == "all cones"].set_index("scope")
    assert allc.loc["all", "n_cones"] == 2  # the arm "all cones" has every cone of the set, whatever the LS-row column says (the split arms are the next test)


def test_arm_of():
    assert CM.arm_of("rless_third", "tA_0006m167") == "arm A" and CM.arm_of("rless_third", "tB_0019m157") == "arm B" and CM.arm_of("lowlat_cal", "lc_000") == "all cones"
    with pytest.raises(ValueError):
        CM.arm_of("rless_third", "lc_000")


def lowlat_cones(flags):
    """A cones table of a set with the LS-row split: cone name -> has_ls_rows."""
    return pd.DataFrame([dict(cone=n, ra=150.0, dec=2.2, n_ls_rows=3 if f else 0, has_ls_rows=f) for n, f in flags.items()])


def test_arm_cones_split_lowlat_by_ls_rows_and_leave_rless_third_alone():
    cones = lowlat_cones({"lc_000": True, "lq001": False, "lq002": False, "lq003": True})
    arms = dict(CM.arm_cones("lowlat_cal", cones))
    assert list(arms) == ["all cones", "cones with LS rows", "cones without LS rows"]
    assert arms["all cones"] == ["lc_000", "lq001", "lq002", "lq003"] and arms["cones with LS rows"] == ["lc_000", "lq003"] and arms["cones without LS rows"] == ["lq001", "lq002"]
    rl = dict(CM.arm_cones("rless_third", pd.DataFrame(dict(cone=["tA_a", "tB_b", "tA_c"], has_ls_rows=[True, True, False]))))
    assert rl == {"arm A": ["tA_a", "tA_c"], "arm B": ["tB_b"]}  # no split for this set, whatever the column says
    with pytest.raises(ValueError, match="has_ls_rows"):
        CM.arm_cones("lowlat_cal", cones.drop(columns="has_ls_rows"))
    assert dict(CM.arm_cones("lowlat_cal", lowlat_cones({"lc_000": True})))["cones without LS rows"] == []  # an empty arm is an empty list, not an error


def test_build_report_lowlat_reports_all_cones_with_ls_rows_and_without_apart():
    anchors, pairs, cones, objects = report_inputs()
    for t in (anchors, pairs, cones, objects):
        t["cone"] = t.cone.str.replace("tA_x", "lc_000").str.replace("tB_y", "lc_001")
    cones["has_ls_rows"] = [True, False]  # lc_000 has LS rows (its pairs are doubled in the shifted runs), lc_001 has none
    cones["ra"], cones["dec"] = [192.85948, 266.405], [27.12825, -28.9362]  # the north Galactic pole and the Galactic centre: |b| 90 and 0
    rep = CM.build_report(anchors, pairs, cones, objects, "lowlat_cal", n_boot=20)
    s = rep["summary"].set_index(["arm", "scope"])
    assert set(rep["summary"].arm) == {"all cones", "cones with LS rows", "cones without LS rows"}
    assert s.loc[("all cones", "all"), "n_cones"] == 2 and s.loc[("cones with LS rows", "all"), "n_cones"] == 1 and s.loc[("cones without LS rows", "all"), "n_cones"] == 1
    # one cone in each subset: the subset's real counts are that cone's, and the two add up to the whole set's
    assert s.loc[("cones with LS rows", "all"), "A_real"] + s.loc[("cones without LS rows", "all"), "A_real"] == s.loc[("all cones", "all"), "A_real"] == 8
    assert s.loc[("cones with LS rows", "all"), "f_out_mean"] == pytest.approx(2.0) and s.loc[("cones without LS rows", "all"), "f_out_mean"] == pytest.approx(1.0)  # the doubled cone alone; the plain cone alone
    assert set(rep["edge"].arm) == {"all cones", "cones with LS rows", "cones without LS rows"} and set(rep["quantiles"].arm) == set(rep["edge"].arm)
    b = rep["baseline_classes"]
    n_all = b[(b.arm == "all cones") & (b.which == "all independent objects")].n_objects.sum()
    n_with = b[(b.arm == "cones with LS rows") & (b.which == "all independent objects")].n_objects.sum()
    n_without = b[(b.arm == "cones without LS rows") & (b.which == "all independent objects")].n_objects.sum()
    assert (n_all, n_with, n_without) == (6, 3, 3)  # three independent objects per cone in the fixture
    lat = rep["latitude"].set_index("arm")
    assert lat.loc["all cones", "n_cones"] == 2 and lat.loc["cones with LS rows", "n_cones"] == 1
    assert lat.loc["cones with LS rows", "abs_b_deg_q50"] == pytest.approx(90.0, abs=1e-3) and lat.loc["cones without LS rows", "abs_b_deg_q50"] == pytest.approx(0.0, abs=0.01)
    assert lat.loc["all cones", "abs_b_deg_q0"] == pytest.approx(0.0, abs=0.01) and lat.loc["all cones", "abs_b_deg_q100"] == pytest.approx(90.0, abs=1e-3)


def test_build_report_latitude_of_the_arms_of_rless_third():
    anchors, pairs, cones, objects = report_inputs()
    cones["ra"], cones["dec"] = [192.85948, 12.85948], [27.12825, -27.12825]  # the north and the south Galactic pole: |b| = 90 for both
    lat = CM.build_report(anchors, pairs, cones, objects, "rless_third", n_boot=20)["latitude"].set_index("arm")
    assert list(lat.index) == ["arm A", "arm B"] and (lat.n_cones == 1).all() and lat.abs_b_deg_q50.tolist() == pytest.approx([90.0, 90.0], abs=1e-3)  # the sign of b is dropped


def test_galactic_latitude_known_positions():
    ra = np.array([C.NGP_RA_DEG, C.NGP_RA_DEG + 180.0, 266.40499, 86.40499, 10.6847])
    dec = np.array([C.NGP_DEC_DEG, -C.NGP_DEC_DEG, -28.93617, 28.93617, 41.2688])
    b = C.galactic_latitude(ra, dec)
    assert b[0] == pytest.approx(90.0, abs=1e-6) and b[1] == pytest.approx(-90.0, abs=1e-6)  # the poles
    assert b[2] == pytest.approx(0.0, abs=1e-3) and b[3] == pytest.approx(0.0, abs=1e-3)  # the Galactic centre and anticentre
    assert b[4] == pytest.approx(-21.57, abs=0.01)  # M 31 (l = 121.17, b = -21.57)
    assert C.galactic_latitude(10.0, 20.0) == pytest.approx(-C.galactic_latitude(190.0, -20.0))  # the antipode has the opposite latitude
    assert C.galactic_latitude(np.array([150.0]), np.array([2.2])).shape == (1,) and float(C.galactic_latitude(0.0, 90.0)) == pytest.approx(27.12825, abs=1e-4)  # the north celestial pole lies at b = dec of the north Galactic pole (sin b = sin(90 deg) sin(dec_NGP))


def test_measure_cone_with_an_empty_ls_table_has_no_ls_rows(tmp_path, monkeypatch):
    raw = tiny_cone(tmp_path)
    ls_file = raw / "desi_legacy_x.csv"
    ls_file.write_text(",".join(pd.read_csv(ls_file, nrows=0).columns) + "\n")  # the header only, as 152 of the 169 lowlat_cal LS tables
    stand_in_pipeline(monkeypatch)
    c = CM.measure_cone(job_for(tmp_path))["cone"]
    assert c["n_ls_rows"] == 0 and c["has_ls_rows"] is False


def test_identity_against_earlier():
    cols = ["n_objects", "n_ga", "n_m", "n_m_out", "n_objects_with_m_out"]
    a = pd.DataFrame(dict(cone=["c1", "c2"], n_objects=[10, 20], n_ga=[1, 2], n_m=[3, 4], n_m_out=[1, 0], n_objects_with_m_out=[1, 0]))
    assert CM.identity_against_earlier(a, a.copy())["identical"] is True
    b = a.copy()
    b.loc[1, "n_m_out"] = 5
    r = CM.identity_against_earlier(a, b)
    assert r["identical"] is False and r["n_cones_differing_by_column"]["n_m_out"] == 1 and r["n_cones_differing_by_column"]["n_objects"] == 0
    r = CM.identity_against_earlier(a, a.iloc[:1])
    assert r["identical"] is False and r["n_only_this"] == 1 and r["n_only_earlier"] == 0 and all(c in r["n_cones_differing_by_column"] for c in cols)


# ---- the offline proof of a stage-1 run -----------------------------------------------------------------------------------------------------------------------------------------
def fake_child(tmp_path: Path, body: str) -> Path:
    p = tmp_path / "fake_child.py"
    p.write_text("import os, sys, json\nfrom pathlib import Path\nout = Path(sys.argv[3]); out.write_text('a,b\\n1,2\\n')\ncap = os.environ['V2_HTTP_CAP_FILE']\n" + body)
    return p


def test_run_stage1_accepts_exactly_one_clean_record(tmp_path, monkeypatch):
    monkeypatch.setattr(CM, "CHILD_STAGE1", fake_child(tmp_path, "open(cap, 'a').write(json.dumps({'cap': 1, 'sent': 0, 'stopped': False}) + '\\n')\n"))
    t = CM.run_stage1(V2, tmp_path / "raw", tmp_path / "w", tmp_path / "cap.jsonl")
    assert t >= 0 and (tmp_path / "w" / "source_association.csv").exists()


def test_run_stage1_refuses_a_missing_two_or_dirty_record(tmp_path, monkeypatch):
    for body, why in (("pass\n", "0 request-cap records"), ("[open(cap, 'a').write(json.dumps({'cap': 1, 'sent': 0}) + '\\n') for _ in range(2)]\n", "2 request-cap records"),
                      ("open(cap, 'a').write(json.dumps({'cap': 1, 'sent': 3}) + '\\n')\n", "sent=3"), ("open(cap, 'a').write(json.dumps({'cap': 9, 'sent': 0}) + '\\n')\n", "cap=9"),
                      ("open(cap, 'a').write(json.dumps({'cap': 1, 'sent': 0, 'stopped': True}) + '\\n')\n", "stopped=True")):
        monkeypatch.setattr(CM, "CHILD_STAGE1", fake_child(tmp_path, body))
        with pytest.raises(CM.M.RunStopped, match=why.replace("(", r"\(")):
            CM.run_stage1(V2, tmp_path / "raw", tmp_path / f"w_{abs(hash(why))}", tmp_path / f"cap_{abs(hash(why))}.jsonl")


def test_run_stage1_reports_a_failed_child(tmp_path, monkeypatch):
    monkeypatch.setattr(CM, "CHILD_STAGE1", fake_child(tmp_path, "sys.exit(3)\n"))
    with pytest.raises(RuntimeError, match="exit 3"):
        CM.run_stage1(V2, tmp_path / "raw", tmp_path / "w", tmp_path / "cap.jsonl")


def test_the_real_child_leaves_one_clean_record_and_the_stage_1_table(tmp_path):
    raw = tmp_path / "raw"
    raw.mkdir()
    pd.DataFrame({"catalog": ["AllWISE"], "catalog_object_id": ["J1"], "object_name": ["AllWISE J1"], "ra": [10.0], "dec": [20.0], "eeMaj": [0.5], "eeMin": [0.4], "eePA": [10.0], "W1mag": [14.0]}).to_csv(raw / "allwise_x.csv", index=False)
    cap = tmp_path / "cap.jsonl"
    env = {k: v for k, v in os.environ.items() if not k.startswith("V2_")} | {"V2_HTTP_CAP": "1", "V2_HTTP_CAP_FILE": str(cap), "PYTHONDONTWRITEBYTECODE": "1"}
    r = subprocess.run([sys.executable, str(TOOL / "_child_stage1.py"), str(V2), str(raw), str(tmp_path / "out" / "source_association.csv")], env=env, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-800:]
    lines = [json.loads(x) for x in cap.read_text().splitlines() if x.strip()]
    assert len(lines) == 1 and lines[0]["cap"] == 1 and lines[0]["sent"] == 0 and not lines[0].get("stopped")
    t = pd.read_csv(tmp_path / "out" / "source_association.csv")
    assert len(t) == 1 and t.catalog[0] == "AllWISE" and t.object_anchor_catalog[0] == "AllWISE"


# ---- the cone worker and the three commands on a tiny raw folder, through the REAL stage 1 --------------------------------------------------------------------------------------------
# The full pipeline (stages 1-7) is replaced by a stand-in that runs the real stage 1 and writes a minimal final table; the five shifted runs are the real ``_child_stage1.py`` on really shifted raw copies.
CONE_RA, CONE_DEC, CONE_R = 10.0, 0.0, 4.0


def tiny_cone(root: Path, name: str = "tA_test"):
    """Two AllWISE sources north of the cone centre and two LS rows.  W1 20'' north, with an LS REX row 8'' west of it (r = 22.5: the faint stratum): stage 1 pairs them with a normalised separation of
    about 2.1 (> 1.75, an out pair) in the real run.  W2 100'' north, with an LS PSF row 0.5'' east of it (r = 20): an in pair.  A 1' shift of the AllWISE rows (the LS rows stay) separates them all."""
    raw = root / name / "raw"
    raw.mkdir(parents=True)
    wra, wdec = C.offset_positions([CONE_RA, CONE_RA], [CONE_DEC, CONE_DEC], 20.0, 0.0)
    w2ra, w2dec = C.offset_positions([CONE_RA], [CONE_DEC], 100.0, 0.0)
    lra, ldec = C.offset_positions([float(wra[0])], [float(wdec[0])], 8.0, 270.0)
    l3ra, l3dec = C.offset_positions([float(w2ra[0])], [float(w2dec[0])], 0.5, 90.0)
    pd.DataFrame({"catalog": ["AllWISE", "AllWISE"], "catalog_object_id": ["J1", "J2"], "object_name": ["AllWISE J1", "AllWISE J2"], "ra": [float(wra[0]), float(w2ra[0])], "dec": [float(wdec[0]), float(w2dec[0])],
                  "eeMaj": [0.5, 0.5], "eeMin": [0.4, 0.4], "eePA": [10.0, 10.0], "W1mag": [14.0, 14.0]}).to_csv(raw / "allwise_x.csv", index=False)  # fmt: skip
    pd.DataFrame({"catalog": [LS, LS], "catalog_object_id": ["L2", "L3"], "object_name": ["LS L2", "LS L3"], "ra": [float(lra[0]), float(l3ra[0])], "dec": [float(ldec[0]), float(l3dec[0])], "type": ["REX", "PSF"],
                  "flux_r": [1.0, 10.0], "ra_ivar": [1e6, 1e6], "dec_ivar": [1e6, 1e6]}).to_csv(raw / "desi_legacy_x.csv", index=False)  # fmt: skip
    (raw / "search.json").write_text(json.dumps(dict(ra=CONE_RA, dec=CONE_DEC, radius_arcmin=CONE_R)))
    return raw


def stand_in_pipeline(monkeypatch):
    def run(v2_root, raw_dir, ra, dec, radius, work, cap_file):
        t = CM.run_stage1(v2_root, raw_dir, work, cap_file)
        ids = sorted(set(pd.read_csv(work / "source_association.csv").object_id))
        pd.DataFrame(dict(object_id=ids, parent_object_id="", primary_class="QSO", std_mag__ls_r="", desi_legacy_surveys_dr10__type="REX")).to_csv(work / "classified_objects.csv", index=False)
        return t

    monkeypatch.setattr(CM.M, "run_pipeline", run)


def job_for(tmp_path, name="tA_test", **kw):
    return dict(set="rless_third", name=name, ra=CONE_RA, dec=CONE_DEC, radius=CONE_R, raw=str(tmp_path / name), scratch=str(tmp_path / "scr"), v2=str(V2)) | kw


def test_measure_cone_counts_the_real_run_and_the_five_shifted_runs(tmp_path, monkeypatch):
    raw = tiny_cone(tmp_path)
    before = (raw / "allwise_x.csv").read_bytes()
    stand_in_pipeline(monkeypatch)
    res = CM.measure_cone(job_for(tmp_path))
    a, p, c, o = res["anchors"], res["pairs"], res["cone"], res["objects"]
    assert set(a.run) == set(CM.ALL_RUNS) and set(a.cone) == {"tA_test"} and len(a) == 12  # two AllWISE anchors in each of the six runs
    sep = {run: sorted(g.sep_centre_arcsec) for run, g in a.groupby("run")}  # W1 is 20'' and W2 100'' north of the centre; a shift moves them along the sky, the table says where they were put
    hy = math.hypot
    for run, want in (("real", [20.0, 100.0]), ("sh1_aw_N_tm_S", [80.0, 160.0]), ("sh1_aw_S_tm_N", [40.0, 40.0]), ("sh1_aw_E_tm_W", [hy(20, 60), hy(100, 60)]), ("sh1_aw_W_tm_E", [hy(20, 60), hy(100, 60)]), ("sh2_aw_N_tm_S", [140.0, 220.0])):
        assert sep[run] == pytest.approx(want, abs=0.2), run
    edge = {run: sorted(g.in_edge) for run, g in a.groupby("run")}
    assert edge["sh2_aw_N_tm_S"] == [False, True] and all(all(v) for r, v in edge.items() if r != "sh2_aw_N_tm_S")  # 220'' > 210'' = 240'' - 30'': judged where the run put the anchor
    real_p = p[p.run == "real"].sort_values("normalized_separation")
    assert len(real_p) == 2 and real_p.out.tolist() == [False, True] and real_p.type_group.tolist() == [C.PSF_GROUP, C.PSF_GROUP] and real_p.r_stratum.tolist() == [C.R_BRIGHT, C.R_FAINT]
    assert real_p.ls_type.tolist() == ["PSF", "REX"] and set(real_p.opt_catalog) == {"LS"} and set(real_p.anchor) == {"AllWISE"}
    assert p[p.run != "real"].empty  # the moved AllWISE rows find no LS row
    ra = a[a.run == "real"].sort_values("sep_centre_arcsec")  # W1 (20'') then W2 (100'')
    assert ra.n_pairs.tolist() == [1, 1] and ra.n_out.tolist() == [1, 0] and ra.has_psf_in.tolist() == [False, True]
    assert c["n_ls_rows"] == 2 and c["has_ls_rows"] is True  # the tiny cone's LS table has two rows
    assert c["arm"] == "arm A" and c["n_ga"] == 2 and c["n_m"] == 2 and c["n_m_out"] == 1 and c["n_objects_with_m_out"] == 1
    assert all(c[f"n_moved_allwise_{r}"] == 2 and c[f"n_moved_2mass_{r}"] == 0 and c[f"n_unmoved_{r}"] == 0 for r in C.RUNS)
    assert all(c[f"seconds_{r}"] >= 0 for r in C.RUNS) and c["seconds_real_pipeline"] >= 0
    assert set(o[o.has_m_out].object_id) == set(real_p[real_p.out].object_id) and set(o[~o.has_m_out].object_id) == set(real_p[~real_p.out].object_id)  # the flag sits on the object that holds the out pair, not on the other one
    assert len(o) == 2 and o.has_m_out.sum() == 1 and o.in_ga.all() and set(o.anchor) == {"AllWISE"} and o.ls_r_missing.all() and set(o.primary_class) == {"QSO"}
    assert len(res["caps"]) == 6 and all(x["sent"] == 0 and x["cap"] == 1 for x in res["caps"])
    assert not (tmp_path / "scr" / "tA_test").exists()  # the cone's work folder is gone
    assert (raw / "allwise_x.csv").read_bytes() == before  # the stored raw folder is read-only for the tool


def test_measure_cone_stops_when_the_cone_list_and_search_json_disagree(tmp_path, monkeypatch):
    tiny_cone(tmp_path)
    stand_in_pipeline(monkeypatch)
    for kw in (dict(ra=CONE_RA + 0.01), dict(dec=CONE_DEC + 0.01), dict(radius=3.0)):
        with pytest.raises(CM.M.RunStopped, match="disagree"):
            CM.measure_cone(job_for(tmp_path, **kw))


def run_args(tmp_path, **kw):
    import argparse

    regions = tmp_path / "regions.csv"
    pd.DataFrame(dict(name=["tA_test"], ra=[CONE_RA], dec=[CONE_DEC], r=[CONE_R])).to_csv(regions, index=False)
    ns = dict(set="rless_third", raw_root=tmp_path, regions=regions, out=tmp_path / "out", scratch=tmp_path / "scratch", jobs=1, radius=None, only=None, selection="a test sample", raw_tar=None)
    return argparse.Namespace(**(ns | kw))


def isolate(monkeypatch):
    import concurrent.futures as cf

    monkeypatch.setattr(CM.M, "require_isolated_network", lambda read=None: ["lo"])
    monkeypatch.setattr(CM.cf, "ProcessPoolExecutor", cf.ThreadPoolExecutor)  # the stand-in pipeline is a monkeypatch: keep the workers in this process


def test_cmd_run_writes_the_small_tables_the_proof_and_the_selection_header(tmp_path, monkeypatch):
    tiny_cone(tmp_path)
    stand_in_pipeline(monkeypatch)
    isolate(monkeypatch)
    a = run_args(tmp_path)
    assert CM.cmd_run(a) == 0
    out = tmp_path / "out"
    for f in ("cones.csv", "anchors.csv.gz", "pairs.csv.gz", "objects_baseline.csv.gz", "offline_proof.json", "selection_header.txt", "run_info.json"):
        assert (out / f).exists(), f
    proof = json.loads((out / "offline_proof.json").read_text())
    assert proof["sent_total"] == 0 and proof["n_cap_records"] == 6 == proof["n_runs_expected"] and proof["cap_values"] == [1] and proof["any_stopped"] is False
    head = (out / "selection_header.txt").read_text()
    assert head.startswith("rless_third: a test sample | cones 1, radius 4 arcmin") and head.endswith("\n")
    assert len(pd.read_csv(out / "cones.csv")) == 1 and set(pd.read_csv(out / "anchors.csv.gz").run) == set(CM.ALL_RUNS)
    info = json.loads((out / "run_info.json").read_text())
    assert info["extra"]["n_cones"] == 1 and info["extra"]["sent_total"] == 0 and set(info["extra"]["tool_sha256"]) == {"n1_chance_lib.py", "n1_chance_match.py", "_child_stage1.py"}
    assert not (tmp_path / "scratch" / "cones" / "tA_test").exists()


def test_cmd_run_only_takes_the_named_cones_and_refuses_to_start_with_a_network(tmp_path, monkeypatch):
    tiny_cone(tmp_path)
    stand_in_pipeline(monkeypatch)
    isolate(monkeypatch)
    assert CM.cmd_run(run_args(tmp_path, only=["tA_test", "no_such_cone"])) == 0 and len(pd.read_csv(tmp_path / "out" / "cones.csv")) == 1
    out2 = tmp_path / "out2"
    with pytest.raises(CM.M.RunStopped, match="no cone to measure"):  # a name list that matches nothing is a mistake, not an empty result
        CM.cmd_run(run_args(tmp_path, only=["no_such_cone"], out=out2))
    assert not out2.exists()
    monkeypatch.setattr(CM.M, "require_isolated_network", lambda read=None: (_ for _ in ()).throw(CM.M.RunStopped("network interfaces ['eth0'] exist")))
    with pytest.raises(CM.M.RunStopped, match="eth0"):
        CM.cmd_run(run_args(tmp_path, out=tmp_path / "out3"))
    assert not (tmp_path / "out3").exists()


def test_cmd_run_fails_when_the_proof_does_not_add_up(tmp_path, monkeypatch):
    """The proof is a count of records and of requests: a cone whose records are not all there, or one that sent a request, makes the command fail (exit 1) although it wrote its tables."""
    tiny_cone(tmp_path)
    stand_in_pipeline(monkeypatch)
    isolate(monkeypatch)
    real = CM.measure_cone

    def one_record_short(job):
        r = real(job)
        r["caps"] = r["caps"][:-1]
        return r

    def one_request_sent(job):
        r = real(job)
        r["caps"][0]["sent"] = 3
        return r

    for name, fake in (("short", one_record_short), ("sent", one_request_sent)):
        monkeypatch.setattr(CM, "measure_cone", fake)
        assert CM.cmd_run(run_args(tmp_path, out=tmp_path / f"out_{name}")) == 1
    short = json.loads((tmp_path / "out_short" / "offline_proof.json").read_text())
    sent = json.loads((tmp_path / "out_sent" / "offline_proof.json").read_text())
    assert short["n_cap_records"] == 5 and short["n_runs_expected"] == 6 and short["sent_total"] == 0
    assert sent["n_cap_records"] == 6 and sent["sent_total"] == 3


def test_cmd_report_writes_the_tables_with_the_counts_of_the_run(tmp_path, monkeypatch):
    tiny_cone(tmp_path)
    stand_in_pipeline(monkeypatch)
    isolate(monkeypatch)
    CM.cmd_run(run_args(tmp_path))
    import argparse

    out = tmp_path / "out"
    earlier = tmp_path / "earlier.csv"
    pd.read_csv(out / "cones.csv").to_csv(earlier, index=False)
    assert CM.cmd_report(argparse.Namespace(set="rless_third", out=out, n_boot=50, earlier_cones=earlier)) == 0
    rep = out / "report"
    for f in ("chance_summary.csv", "chance_counts.csv", "chance_quantiles.csv", "chance_edge.csv", "chance_baseline_classes.csv", "chance_baseline_identity_vs_earlier.json", "run_info.json"):
        assert (rep / f).exists(), f
    s = pd.read_csv(rep / "chance_summary.csv").set_index(["arm", "scope"])
    row = s.loc[("arm A", "all")]
    assert row.A_real == 2 and row.M_in == 1 and row.M_out == 1 and row.A_with_out_real == 1 and row.n_cones == 1
    assert row.f_out_mean == 0.0 and row.f_out_anchor_mean == 0.0  # the shifted runs have no out pair at all
    assert row.f_out_star_mean == 0.0 and row.E_out_star_mean_main == 0.0 and (row.A_free_LS_real, row.A_free_SDSS_real, row.A_free_PS1_real) == (1, 2, 2)  # W2 holds the LS slot with its in-cut LS row, W1 has only an out-of-cut one
    assert s.loc[("arm A", "type_group=PSF/REX")].M_out == 1 and s.loc[("arm A", "r_stratum=r>=22")].M_out == 1 and s.loc[("arm A", "opt_catalog=LS")].M_out == 1 and s.loc[("arm A", "anchor=AllWISE")].M_out == 1
    assert s.loc[("arm A", "r_stratum=r<22")].M_in == 1 and s.loc[("arm A", "r_stratum=r<22")].M_out == 0 and s.loc[("arm A", "r_stratum=r<22")].A_real == 2  # the analysis of a stratum keeps the whole anchor count
    assert s.loc[("arm A", "anchor=2MASS PSC")].M_out == 0 and s.loc[("arm A", "type_group=EXP/DEV/SER")].M_out == 0
    assert not (rep / "chance_summary.csv").read_text().count("arm B")  # the empty arm is not reported
    assert json.loads((rep / "chance_baseline_identity_vs_earlier.json").read_text())["identical"] is True
    assert json.loads((out / "offline_proof.json").read_text())["sent_total"] == 0  # the report does not touch the proof of the run


def test_cmd_check_passes_when_the_pipeline_stage_1_is_the_stage_1_alone(tmp_path, monkeypatch):
    tiny_cone(tmp_path)
    stand_in_pipeline(monkeypatch)
    isolate(monkeypatch)
    import argparse

    regions = run_args(tmp_path).regions
    a = argparse.Namespace(raw_root=tmp_path, regions=regions, radius=None, cones=["tA_test"], out=tmp_path / "chk", scratch=tmp_path / "chk_scratch")
    assert CM.cmd_check(a) == 0
    res = json.loads((tmp_path / "chk" / "identity_check.json").read_text())
    r = res["cones"][0]
    assert res["all_ok"] and res["sent_total"] == 0 and res["n_cap_records"] == 4  # the pipeline run + stage 1 alone + again + the zero-shift copy
    assert r["n_moved_by_1arcmin"] == r["n_rows_in_raw"] == {"AllWISE": 2, "2MASS PSC": 0}
    assert r["pipeline_vs_stage1"]["identical"] and r["stage1_twice"]["identical"] and r["stage1_vs_zero_shift_copy"]["identical"]
    assert not (tmp_path / "chk_scratch" / "tA_test").exists()


def test_cmd_check_fails_when_the_pipeline_stage_1_differs_from_the_stage_1_alone(tmp_path, monkeypatch):
    tiny_cone(tmp_path)
    isolate(monkeypatch)

    def run(v2_root, raw_dir, ra, dec, radius, work, cap_file):
        t = CM.run_stage1(v2_root, raw_dir, work, cap_file)
        s = pd.read_csv(work / "source_association.csv", dtype=str, keep_default_na=False)
        s.loc[0, "object_ra"] = "99.0"  # one cell different
        s.to_csv(work / "source_association.csv", index=False)
        return t

    monkeypatch.setattr(CM.M, "run_pipeline", run)
    import argparse

    a = argparse.Namespace(raw_root=tmp_path, regions=run_args(tmp_path).regions, radius=None, cones=["tA_test"], out=tmp_path / "chk", scratch=tmp_path / "chk_scratch")
    assert CM.cmd_check(a) == 1
    assert json.loads((tmp_path / "chk" / "identity_check.json").read_text())["all_ok"] is False


def test_bootstrap_ci_equals_an_independent_construction_of_the_definition():
    """Cones drawn with replacement (n of n, the same draw for the real run and every shifted run), the five f's per run from the summed counts, the mean over the runs, the 2.5 / 97.5 percentiles."""
    rs = np.random.RandomState(3)
    n = 15
    real = random_cells(rs, n, (3, 9), (1, 5), (1, 5), (1, 4))
    shifts = [random_cells(rs, n, (5, 20), (0, 6), (1, 6), (1, 4)) for _ in range(4)]

    def independent(n_boot, seed):
        w = np.random.default_rng(seed).multinomial(n, np.full(n, 1.0 / n), size=n_boot).astype(float)
        rt = w @ real
        ix = {c: i for i, c in enumerate(C.ALL_COLS)}
        out = {}
        for name, col in (("f_in", "S_in"), ("f_out", "S_out"), ("f_out_anchor", "A_with_out")):
            per_run = [((w @ s)[:, ix[col]] / (w @ s)[:, 0]) / (rt[:, ix[col]] / rt[:, 0]) for s in shifts]
            m = np.mean(per_run, axis=0)
            out[name] = (np.percentile(m, 2.5), np.percentile(m, 97.5))
        for name, num in (("f_out_star", "S_out"), ("f_out_anchor_star", "A_with_out")):  # the slot-corrected ones: catalogue by catalogue (S_c / A_shift_free_c) * A_real_free_c, over the real count
            per_run = []
            for s in shifts:
                ws = w @ s
                per_run.append(sum(ws[:, ix[f"{num}_{c}"]] / ws[:, ix[f"A_free_{c}"]] * rt[:, ix[f"A_free_{c}"]] for c in ("LS", "SDSS", "PS1")) / rt[:, ix[num]])
            m = np.mean(per_run, axis=0)
            out[name] = (np.percentile(m, 2.5), np.percentile(m, 97.5))
        return out

    for kw, (n_boot, seed) in (({"n_boot": 500, "seed": 7}, (500, 7)), ({}, (2000, 20261217))):  # explicit arguments, then the definition's defaults
        ci = C.bootstrap_ci(real, shifts, **kw)
        for name, (lo, hi) in independent(n_boot, seed).items():
            assert ci[name]["lo"] == pytest.approx(lo, rel=1e-12) and ci[name]["hi"] == pytest.approx(hi, rel=1e-12) and ci[name]["n_nan"] == 0, (name, kw)
    c90 = C.bootstrap_ci(real, shifts, n_boot=500, seed=7, level=90.0)["f_out"]
    c95 = C.bootstrap_ci(real, shifts, n_boot=500, seed=7)["f_out"]
    assert c95["lo"] < c90["lo"] < c90["hi"] < c95["hi"]  # a higher level is a wider interval


def test_the_bootstrap_defaults_and_the_edge_are_the_definitions():
    import inspect

    sig = inspect.signature(C.bootstrap_ci).parameters
    assert sig["n_boot"].default == 2000 and sig["seed"].default == 20261217 and sig["level"].default == 95.0
    assert C.EDGE_ARCSEC == 30.0 and inspect.signature(C.anchor_frame).parameters["edge_arcsec"].default == 30.0
    assert CM.build_report.__defaults__ == (2000,) and CM.cmd_report.__code__ is not None


def test_the_stage_1_child_installs_the_counter_before_stage_1_runs_and_writes_its_line_after(tmp_path):
    """On a stand-in checkout (a ``throttle`` and a stage 1 that only leave marks): the request counter is installed FIRST (a counter installed after the stage ran, or never, proves nothing about
    requests), stage 1 is called with the raw folder and the output path as paths, and the cap line is written explicitly at the end."""
    fake = tmp_path / "fake_v2"
    (fake / "Get_data").mkdir(parents=True)
    (fake / "Preprocess").mkdir()
    (fake / "Get_data" / "throttle.py").write_text("import os\n\ndef _mark(x):\n    open(os.environ['MARK'], 'a').write(x + '\\n')\n\ndef install():\n    _mark('install')\n\ndef _cap_write_summary():\n    _mark('summary')\n")
    (fake / "Preprocess" / "01_source_association.py").write_text("import os\n\ndef run(raw, out):\n    open(os.environ['MARK'], 'a').write(f'run {type(raw).__name__} {type(out).__name__} {raw.name} {out.name}\\n')\n")
    mark = tmp_path / "mark.txt"
    env = {k: v for k, v in os.environ.items() if not k.startswith("V2_")} | {"MARK": str(mark), "PYTHONDONTWRITEBYTECODE": "1"}
    r = subprocess.run([sys.executable, str(TOOL / "_child_stage1.py"), str(fake), str(tmp_path / "rawdir"), str(tmp_path / "out.csv")], env=env, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-800:]
    assert mark.read_text().splitlines() == ["install", "run PosixPath PosixPath rawdir out.csv", "summary"]
