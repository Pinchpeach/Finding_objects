"""m2_partial_catglobe.py: the CatGlobe membership tables of an incomplete collection, from its block cache, offline (ADDENDUM 2 of the M2 pre-registration, B3).  Synthetic lists and fake HTTP only."""

from __future__ import annotations

import hashlib
import inspect
import json
import shutil
import socket
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

HERE = Path(__file__).resolve().parent
V2 = HERE.parents[0].parent
for sub in ("benchmark/lowlat_qso", "benchmark", "Get_data"):
    sys.path.insert(0, str(V2 / sub))
sys.path.insert(0, str(HERE))
import m2_collect_lists as MC  # noqa: E402
import m2_integrity_counts as IC  # noqa: E402
import m2_partial_catglobe as PC  # noqa: E402
import test_m2_collect_lists as T  # noqa: E402
import test_score_m2 as TS  # noqa: E402

# batch_positions = 3; the positions are sorted by benchmark_id as text: DESI000000-5 (blocks 0 and 1), SKY000000-2 (block 2), SKY000003-5 (block 3), SKY000006-7 (block 4).  The SKY objects have ra 10..31, the DESI objects ra 100..115.
# CatGlobe fails (twice) for the blocks whose first ra is between 17 and 50: blocks 3 and 4.  So 3 blocks are finished: all 6 DESI objects and SKY000000-2 (3 of the 8 train objects).
FAIL_GLOBE_FROM_BLOCK_3 = {"catglobe": (lambda ra, dec: 17 < ra[0] < 50, 2)}


def with_cuts(w):
    """The config of the real collection: CatNorth's own definition and the same definition read on the CatGlobe columns."""
    w.config["vizier"]["catnorth"]["author_cut"] = dict(T.CUT)
    w.config["vizier"]["catglobe"]["catnorth_cut_reading"] = dict(T.CUT)
    return w


def incomplete(tmp: Path, membership: bool = False):
    w = with_cuts(T.World(tmp / "inc", fail_blocks=FAIL_GLOBE_FROM_BLOCK_3))
    state = T._run(w, tmp / "inc", membership=membership)
    assert state["status"] == "incomplete" and state["lists"]["catglobe"]["blocks_ok"] == 3
    cfg = T._write_config(tmp / "inc" / "cfg.json", w.config)
    return w, tmp / "inc" / "out", cfg


def build(w, out_dir, cfg, tmp, name="part", **kw):
    kw.setdefault("expect_blocks", 3)
    kw.setdefault("membership_fn", T.inprocess_membership)
    return PC.build(out_dir, cfg, tmp / name, tmp / (name + "_work"), sample_dirs=w.sample_dirs, expected=T.EXPECTED, **kw)


def table(d: Path, sample: str, name: str) -> pd.DataFrame:
    return pd.read_csv(d / f"membership_{sample}" / f"membership_{name}.csv.gz", dtype=str, keep_default_na=False).sort_values("benchmark_id").reset_index(drop=True)


def test_the_partial_membership_of_a_position_is_the_one_of_the_complete_collection(tmp_path):
    """The claim of B3: a position's membership needs only its own block's cone, so the blocks that were never asked change nothing for the positions of the finished ones."""
    w, collect, cfg = incomplete(tmp_path)
    res = build(w, collect, cfg, tmp_path)
    full = with_cuts(T.World(tmp_path / "full"))
    T._run(full, tmp_path / "full", membership=True)
    fdir, pdir = tmp_path / "full" / "out", tmp_path / "part"
    covered = set(pd.read_csv(pdir / "positions_partial.csv.gz", dtype={"benchmark_id": str})["benchmark_id"])
    assert len(covered) == 9 and res["positions_covered"] == 9
    for sample in ("sdss_train", "desi_external"):
        for full_name, part_name in (("catglobe", "catglobe_partial"), ("catglobe_catnorthcut", "catglobe_partial_catnorthcut")):  # the complete list's table at 1 arcsec, and the partial table under its own name
            want = table(fdir, sample, full_name)
            want = want[want["benchmark_id"].isin(covered)].reset_index(drop=True)
            got = table(pdir, sample, part_name)
            assert len(got) == len(want) > 0, (sample, part_name)
            pd.testing.assert_frame_equal(got, want)
    tab = table(pdir, "sdss_train", "catglobe_partial").set_index("benchmark_id")
    assert tab.loc["SKY000000", "status"] == "member"  # a row 0.2" away
    assert (tab.loc["SKY000001", "status"], tab.loc["SKY000001", "agreement"]) == ("not_member", "id_only")  # a row 3" away that carries the object's own id: not a position member, found by the id reading
    assert tab.loc["SKY000002", "status"] == "not_member"  # a row 1.5" away: a member only in the 2" variant


def test_the_partial_tables_have_their_own_names_at_one_arcsec_only_and_nothing_under_the_names_of_the_complete_list(tmp_path):
    """``score_m2.py`` reads ``membership_catglobe*`` of the collection directory by name; a table of 3 of 5 blocks must never be found under those names (and it is not scored: no 0.5 / 2 arcsec variants)."""
    w, collect, cfg = incomplete(tmp_path)
    build(w, collect, cfg, tmp_path)
    for sample in ("sdss_train", "desi_external"):
        assert sorted(f.name for f in (tmp_path / "part" / f"membership_{sample}").glob("membership_*.csv.gz")) == ["membership_catglobe_partial.csv.gz", "membership_catglobe_partial_catnorthcut.csv.gz"]
    assert not list((tmp_path / "part").rglob("membership_catglobe.csv.gz")) and not list((tmp_path / "part").rglob("membership_catglobe@*")) and not list((tmp_path / "part").rglob("membership_catglobe_catnorthcut*"))
    assert PC.PARTIAL_NAME == {"catglobe": "catglobe_partial", "catglobe_catnorthcut": "catglobe_partial_catnorthcut"}


def test_the_coverage_label_names_the_blocks_the_positions_and_the_order_of_the_positions():
    got = PC.coverage_label(24, 43, 6000, 10643, {"desi_external": {"covered": 4795, "total": 4795}, "sdss_train": {"covered": 1205, "total": 5848}})
    assert got == "partial: 24/43 CatGlobe blocks, 6000/10643 positions (56 %), the first positions in benchmark_id text order: desi_external 4795/4795, sdss_train 1205/5848"


def test_the_tables_hold_only_the_covered_objects(tmp_path):
    w, collect, cfg = incomplete(tmp_path)
    build(w, collect, cfg, tmp_path)
    assert set(table(tmp_path / "part", "sdss_train", "catglobe_partial")["benchmark_id"]) == {"SKY000000", "SKY000001", "SKY000002"}
    assert set(table(tmp_path / "part", "desi_external", "catglobe_partial")["benchmark_id"]) == {f"DESI{i:06d}" for i in range(6)}


def test_the_rows_are_those_of_the_finished_blocks_and_catnorth_rows_are_those_of_the_same_cones(tmp_path):
    w, collect, cfg = incomplete(tmp_path)
    build(w, collect, cfg, tmp_path)
    pos = pd.read_csv(tmp_path / "part" / "positions_partial.csv.gz")
    for name, idc in (("catglobe", "GaiaDR3"), ("catnorth", "Gaia")):
        got = pd.read_csv(tmp_path / "part" / "vizier_rows_partial" / f"{name}_rows_blocks0-2.csv.gz", dtype=str, keep_default_na=False)
        want = {str(r[0]) for r in T._catalog_rows(name) if (T._separation(pos["ra"].to_numpy(), pos["dec"].to_numpy(), r[1], r[2]) <= 5.0).any()}
        assert set(got[idc]) == want and len(got) == len(want) > 0
    # catnorth has all its blocks in the run: its rows of ALL blocks differ from the rows of the three blocks only if a row sits near a position of the later blocks (the row of SKY000003..)
    all_rows = pd.read_csv(collect / "vizier_rows" / "catnorth_rows.csv.gz", dtype=str, keep_default_na=False)
    part = pd.read_csv(tmp_path / "part" / "vizier_rows_partial" / "catnorth_rows_blocks0-2.csv.gz", dtype=str, keep_default_na=False)
    assert set(part["Gaia"]) <= set(all_rows["Gaia"])


def test_nothing_is_asked_and_the_function_has_no_way_to_ask(tmp_path, monkeypatch):
    w, collect, cfg = incomplete(tmp_path)
    assert not {"get", "block_fn", "counter", "requests_before", "sleep"} & set(inspect.signature(PC.build).parameters)

    def refuse(*a, **k):
        raise AssertionError("a connection was opened")

    monkeypatch.setattr(socket, "create_connection", refuse)
    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(MC, "vizier_block", refuse)
    monkeypatch.setattr(MC.TQ, "http_get", refuse)
    res = build(w, collect, cfg, tmp_path)
    assert res["requests"] == 0 and res["offline"] is True


def test_partial_info_says_what_the_table_covers(tmp_path):
    w, collect, cfg = incomplete(tmp_path)
    build(w, collect, cfg, tmp_path)
    info = json.loads((tmp_path / "part" / "partial_info.json").read_text())
    assert info["positions_covered"] == 9 and info["positions_total"] == 14 and info["finished_blocks"] == 3 and info["batch_positions"] == 3
    assert info["per_sample"]["desi_external"]["covered"] == 6 and info["per_sample"]["desi_external"]["total"] == 6
    assert info["per_sample"]["sdss_train"]["covered"] == 3 and info["per_sample"]["sdss_train"]["total"] == 8
    assert info["coverage"] in ("partial: 3/5 CatGlobe blocks, 9/14 positions (64 %), the first positions in benchmark_id text order: sdss_train 3/8, desi_external 6/6",
                                "partial: 3/5 CatGlobe blocks, 9/14 positions (64 %), the first positions in benchmark_id text order: desi_external 6/6, sdss_train 3/8")
    assert info["requests"] == 0 and info["sorted_by"].startswith("benchmark_id") and info["source_status"] == "incomplete"
    assert info["lists"]["catglobe"]["blocks"] == 3 and info["lists"]["catnorth"]["blocks"] == 3 and "catnorth_cut_reading" in info["lists"]["catglobe"]
    assert (tmp_path / "part" / "lists_info_partial.csv").exists()


def test_a_wrong_number_of_expected_blocks_is_refused(tmp_path):
    w, collect, cfg = incomplete(tmp_path)
    for k in (2, 4):
        with pytest.raises(ValueError, match="finished blocks, .* expected"):
            build(w, collect, cfg, tmp_path, expect_blocks=k)


def test_a_complete_collection_is_refused(tmp_path):
    w = with_cuts(T.World(tmp_path / "c"))
    T._run(w, tmp_path / "c")
    cfg = T._write_config(tmp_path / "c" / "cfg.json", w.config)
    with pytest.raises(ValueError, match="all 5 blocks are finished"):
        build(w, tmp_path / "c" / "out", cfg, tmp_path, expect_blocks=5)


def test_finished_blocks_that_are_not_the_first_ones_are_refused(tmp_path):
    w, collect, cfg = incomplete(tmp_path)
    info = json.loads((collect / "collect_info.json").read_text())
    info["lists"]["catglobe"]["block_records"][1]["status"] = "missing"
    info["lists"]["catglobe"]["block_records"][4]["status"] = "ok"
    (collect / "collect_info.json").write_text(json.dumps(info))
    with pytest.raises(ValueError, match="not 0..2"):
        build(w, collect, cfg, tmp_path)


def _edit_meta(**change):
    def edit(cache):
        meta = cache / "catglobe" / "0001.json"
        meta.write_text(json.dumps({**json.loads(meta.read_text()), **change}))
    return edit


def _cut_rows(cache):
    f = sorted((cache / "catglobe").glob("*.csv.gz"))[0]
    pd.read_csv(f, dtype=str, keep_default_na=False).iloc[:-1].to_csv(f, index=False)


@pytest.mark.parametrize("edit,error,needle", [
    (_edit_meta(key="0" * 16), ValueError, "key"),
    (_edit_meta(status="missing"), ValueError, "status"),
    (_cut_rows, ValueError, "block record says"),
    (lambda cache: sorted((cache / "catglobe").glob("*.csv.gz"))[0].unlink(), FileNotFoundError, "csv.gz"),
    (lambda cache: (cache / "catglobe" / "0001.json").unlink(), FileNotFoundError, "not in the cache"),
    (lambda cache: (cache / "catnorth" / "0002.json").unlink(), FileNotFoundError, "not in the cache"),  # the CatNorth rows of the same cones are needed too
])
def test_a_cache_block_of_another_run_or_a_missing_or_a_cut_one_is_refused(tmp_path, edit, error, needle):
    w, collect, cfg = incomplete(tmp_path)
    edit(collect / "vizier_cache")
    with pytest.raises(error, match=needle):
        build(w, collect, cfg, tmp_path)


def test_positions_of_other_sample_files_and_another_config_are_refused(tmp_path):
    w, collect, cfg = incomplete(tmp_path)
    truth = w.sample_dirs["desi_external"] / "truth.csv"
    df = pd.read_csv(truth)
    df.loc[0, "dec"] += 0.001
    df.to_csv(truth, index=False)
    with pytest.raises(ValueError, match="hash to"):
        build(w, collect, cfg, tmp_path)
    w2, collect2, cfg2 = incomplete(tmp_path / "two")
    other = json.loads(cfg2.read_text())
    other["query_radius_arcsec"] = 6.0
    cfg2.write_text(json.dumps(other))
    with pytest.raises(ValueError, match="not the one of the collection"):
        build(w2, collect2, cfg2, tmp_path / "two")


def test_the_command_line_writes_run_info_and_removes_its_scratch(tmp_path, monkeypatch):
    w, collect, cfg = incomplete(tmp_path)
    monkeypatch.setattr(MC, "SAMPLE_DIRS", w.sample_dirs)
    monkeypatch.setattr(MC, "EXPECTED_POSITIONS", T.EXPECTED)
    monkeypatch.setattr(MC, "run_membership", T.inprocess_membership)
    out = tmp_path / "cli"
    assert PC.main(["--collect", str(collect), "--config", str(cfg), "--expect-blocks", "3", "--out", str(out)]) == 0
    ri = json.loads((out / "run_info.json").read_text())
    assert ri["status"] == "ok" and ri["extra"]["requests"] == 0 and ri["extra"]["finished_blocks"] == 3 and ri["extra"]["coverage"].startswith("partial: 3/5 CatGlobe blocks, 9/14 positions")
    assert not (out / "_work").exists() and (out / "membership_sdss_train" / "membership_catglobe_partial.csv.gz").exists() and not (out / "membership_sdss_train" / "membership_catglobe.csv.gz").exists()
    with pytest.raises(SystemExit):
        PC.main(["--collect", str(collect), "--config", str(cfg), "--out", str(out)])  # --expect-blocks has no default


def test_a_row_in_the_cones_of_several_blocks_is_one_row_and_the_rows_come_in_the_order_of_the_collector(tmp_path):
    """``dup_row``: every block answer also holds two rows (one is in no cone of an object): the rows of the three blocks hold them three times, the list once; and the order is the collector's (numeric order of the ids as text)."""
    w = with_cuts(T.World(tmp_path / "inc", fail_blocks=FAIL_GLOBE_FROM_BLOCK_3, dup_row=True))
    T._run(w, tmp_path / "inc")
    cfg = T._write_config(tmp_path / "inc" / "cfg.json", w.config)
    res = build(w, tmp_path / "inc" / "out", cfg, tmp_path)
    g = res["lists"]["catglobe"]
    got = pd.read_csv(tmp_path / "part" / "vizier_rows_partial" / "catglobe_rows_blocks0-2.csv.gz", dtype=str, keep_default_na=False)
    assert g["rows"] == len(got) == len(set(got["GaiaDR3"])) and g["rows_in_blocks"] == g["rows"] + 4  # the two extra rows come with each of the three blocks: 6 copies of 2 rows
    ids = list(got["GaiaDR3"])
    assert ids == sorted(ids, key=lambda s: (len(s), s))


def test_a_sample_with_no_covered_object_has_no_table_and_the_other_is_complete(tmp_path):
    """Two finished blocks hold the six DESI objects only: sdss_train gets no table (an empty sample file would make the locked tool fail), desi_external its tables."""
    w = with_cuts(T.World(tmp_path / "inc", fail_blocks={"catglobe": (lambda ra, dec: ra[0] < 50, 2)}))
    T._run(w, tmp_path / "inc")
    cfg = T._write_config(tmp_path / "inc" / "cfg.json", w.config)
    res = build(w, tmp_path / "inc" / "out", cfg, tmp_path, expect_blocks=2)
    assert res["positions_covered"] == 6 and res["per_sample"]["sdss_train"]["covered"] == 0 and res["per_sample"]["desi_external"]["covered"] == 6
    assert not (tmp_path / "part" / "membership_sdss_train").exists()
    assert len(table(tmp_path / "part", "desi_external", "catglobe_partial")) == 6


# ---- the integrity counts of a partial CatGlobe (m2_integrity_counts.py --partial) --------------------------------------------------------------------------------------------------------------------
def gaia_files(w, tmp: Path) -> dict:
    """A Gaia file with a G for every object (the fixtures' own files have only the id): G = 20.5 for all, so every object is counted at G < 21."""
    out = {}
    for sample, d in w.sample_dirs.items():
        ids = pd.read_csv(d / "truth.csv", usecols=["benchmark_id"], dtype=str)["benchmark_id"]
        f = tmp / f"gaia_{sample}.csv.gz"
        pd.DataFrame({"benchmark_id": ids, "phot_g_mean_mag": 20.5}).to_csv(f, index=False)
        out[sample] = f
    return out


def test_partial_counts_are_the_counts_of_the_complete_collection_for_the_covered_objects(tmp_path):
    w, collect, cfg = incomplete(tmp_path, membership=True)
    build(w, collect, cfg, tmp_path)
    full = with_cuts(T.World(tmp_path / "full"))
    T._run(full, tmp_path / "full", membership=True)
    part, pinfo = IC.partial_positions(collect, tmp_path / "part")
    covered = set(part["benchmark_id"])
    restricted = tmp_path / "restricted"  # the complete collection's membership tables, cut down to the covered objects
    for sample in ("sdss_train", "desi_external"):
        (restricted / f"membership_{sample}").mkdir(parents=True)
        for f in (tmp_path / "full" / "out" / f"membership_{sample}").glob("membership_*.csv.gz"):
            if "@" in f.name:
                continue
            tab = pd.read_csv(f, dtype=str, keep_default_na=False)
            tab[tab["benchmark_id"].isin(covered)].to_csv(restricted / f"membership_{sample}" / f.name, index=False)
    gaia = gaia_files(w, tmp_path)
    for sample in ("sdss_train", "desi_external"):
        want = pd.DataFrame(IC.counts_for(sample, restricted, gaia[sample], part))
        got = pd.DataFrame(IC.counts_for(sample, collect, gaia[sample], part, partial=tmp_path / "part"))
        assert len(got) == len(want) > 0
        pd.testing.assert_frame_equal(got, want)
        assert got["objects"].sum() > 0
    assert pinfo["coverage"].startswith("partial: 3/5 CatGlobe blocks, 9/14 positions")


def test_the_north_link_count_uses_the_rows_of_the_same_blocks(tmp_path):
    w, collect, cfg = incomplete(tmp_path)
    build(w, collect, cfg, tmp_path)
    rows = tmp_path / "part" / "vizier_rows_partial"
    link = IC.north_link_table(collect, rows / "catglobe_rows_blocks0-2.csv.gz", rows / "catnorth_rows_blocks0-2.csv.gz").set_index(["north_link", "catnorth_row"])["catglobe_rows"]
    # the rows of the cones of the covered positions: ids GID+0, GID+1 (North link), GID+2, GID+100 (no link); CatNorth has the same four rows there
    assert link[("link_present", "in_catnorth_rows")] == 2 and link[("link_absent", "in_catnorth_rows")] == 2
    assert link[("link_present", "not_in_catnorth_rows")] == 0 and link[("link_absent", "not_in_catnorth_rows")] == 0
    # a CatNorth row file that lacks one of them (as the rows of other blocks would) moves the count: the argument is read, not the default
    north = pd.read_csv(rows / "catnorth_rows_blocks0-2.csv.gz", dtype=str, keep_default_na=False)
    north[north["Gaia"] != str(T.GID + 1)].to_csv(tmp_path / "north_less.csv.gz", index=False)
    less = IC.north_link_table(collect, rows / "catglobe_rows_blocks0-2.csv.gz", tmp_path / "north_less.csv.gz").set_index(["north_link", "catnorth_row"])["catglobe_rows"]
    assert less[("link_present", "in_catnorth_rows")] == 1 and less[("link_present", "not_in_catnorth_rows")] == 1


def test_the_command_line_with_partial_writes_partial_files_with_the_coverage(tmp_path):
    w, collect, cfg = incomplete(tmp_path, membership=True)
    build(w, collect, cfg, tmp_path)
    gaia = gaia_files(w, tmp_path)
    out = tmp_path / "ic"
    assert IC.main(["--collect", str(collect), "--gaia", f"sdss_train={gaia['sdss_train']}", f"desi_external={gaia['desi_external']}", "--partial", str(tmp_path / "part"), "--out", str(out)]) == 0
    names = sorted(f.name for f in out.iterdir())
    assert names == ["m2_integrity_counts_partial.csv", "m2_integrity_counts_partial.json", "m2_integrity_north_link_partial.csv", "m2_integrity_north_values_partial.csv", "run_info.json"]
    cov = json.loads((tmp_path / "part" / "partial_info.json").read_text())["coverage"]
    for f in ("m2_integrity_counts_partial.csv", "m2_integrity_north_link_partial.csv", "m2_integrity_north_values_partial.csv"):
        assert set(pd.read_csv(out / f)["coverage"]) == {cov}
    meta = json.loads((out / "m2_integrity_counts_partial.json").read_text())
    assert meta["partial"] is True and meta["coverage"] == cov and meta["per_sample"]["sdss_train"]["covered"] == 3
    ri = json.loads((out / "run_info.json").read_text())
    assert "PARTIAL" in ri["note"] and ri["extra"]["partial"] is True
    counts = pd.read_csv(out / "m2_integrity_counts_partial.csv")
    assert set(counts["sample"]) == {"sdss_train", "desi_external"} and counts.groupby("sample")["objects"].sum().to_dict()["desi_external"] > 0


def test_the_command_line_without_partial_still_needs_the_collection_to_be_complete_and_writes_its_old_names(tmp_path):
    w = with_cuts(T.World(tmp_path / "c"))
    T._run(w, tmp_path / "c", membership=True)
    gaia = gaia_files(w, tmp_path)
    out = tmp_path / "ic"
    assert IC.main(["--collect", str(tmp_path / "c" / "out"), "--gaia", f"sdss_train={gaia['sdss_train']}", f"desi_external={gaia['desi_external']}", "--out", str(out)]) == 0
    assert sorted(f.name for f in out.iterdir()) == ["m2_integrity_counts.csv", "m2_integrity_counts.json", "m2_integrity_north_link.csv", "m2_integrity_north_values.csv", "run_info.json"]
    assert "coverage" not in pd.read_csv(out / "m2_integrity_counts.csv").columns


def test_a_partial_directory_of_other_positions_or_not_the_first_ones_is_refused(tmp_path):
    w, collect, cfg = incomplete(tmp_path)
    build(w, collect, cfg, tmp_path)
    part = tmp_path / "part"
    info = json.loads((part / "partial_info.json").read_text())
    (part / "partial_info.json").write_text(json.dumps({**info, "positions_sha256": "0" * 64}))
    with pytest.raises(ValueError, match="other positions"):
        IC.partial_positions(collect, part)
    (part / "partial_info.json").write_text(json.dumps(info))
    pos = pd.read_csv(part / "positions_partial.csv.gz", dtype={"benchmark_id": str})
    pos.iloc[::-1].to_csv(part / "positions_partial.csv.gz", index=False)
    with pytest.raises(ValueError, match="not the first positions"):
        IC.partial_positions(collect, part)
    pos.iloc[:-1].to_csv(part / "positions_partial.csv.gz", index=False)
    with pytest.raises(ValueError, match="not the first positions"):
        IC.partial_positions(collect, part)


# ---------------------------------------------------------------- the coverage file for a scoring without CatGlobe (ADDENDUM 2, B4)
LOCKED_COVERAGE = V2 / "benchmark" / "lowlat_qso" / "m2_coverage_v1.json"
NOGLOBE_COVERAGE = V2 / "benchmark" / "lowlat_qso" / "m2_coverage_v1_noglobe.json"
LOCKED_COVERAGE_SHA256 = "c4884204d3e3789d2fbb7e5cbbdb1b921dbee4f90a2fbb9527fcbf85cc373e14"  # the file of the lock commit L (fda5135)
SCORED_LISTS = ("quaia", "quaia_g20", "shu_c75", "catnorth")  # the lists the scoring command is given (CatGlobe has no complete table)


def test_the_noglobe_coverage_file_is_the_locked_file_without_the_catglobe_entry_and_the_locked_file_is_unchanged():
    assert hashlib.sha256(LOCKED_COVERAGE.read_bytes()).hexdigest() == LOCKED_COVERAGE_SHA256  # the locked file is not edited
    locked, noglobe = json.loads(LOCKED_COVERAGE.read_text()), json.loads(NOGLOBE_COVERAGE.read_text())
    assert "catglobe" in locked and "catglobe" not in noglobe
    assert noglobe == {k: v for k, v in locked.items() if k != "catglobe"}  # every other rule is the same, value by value
    assert set(noglobe) == set(SCORED_LISTS)


def _score_with(tmp_path, coverage_path):
    manifest, truth, gaia, our = TS._world()
    f = TS.S.build_frame(manifest, truth, gaia)
    rng = np.random.default_rng(11)
    tables = {name: TS._membership(f["benchmark_id"], rng) for name in SCORED_LISTS}  # no catglobe table: the partial one cannot stand in (it holds only some train ids)
    return TS._run(tmp_path, manifest, truth, gaia, our, tables, json.loads(Path(coverage_path).read_text()))


def test_the_scorer_accepts_the_noglobe_file_and_refuses_the_locked_one_when_there_is_no_catglobe_table(tmp_path):
    ok = _score_with(tmp_path / "a", NOGLOBE_COVERAGE) if (tmp_path / "a").mkdir() is None else None
    assert ok.returncode == 0, ok.stderr
    refused = _score_with(tmp_path / "b", LOCKED_COVERAGE) if (tmp_path / "b").mkdir() is None else None
    assert refused.returncode != 0 and "coverage entry 'catglobe' names no comparator" in refused.stderr
    assert not (tmp_path / "b" / "out" / "m2_rates.csv").exists()
