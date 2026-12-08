"""m2_integrity_counts.py: the descriptive CatNorth/CatGlobe consistency counts, on synthetic membership tables (no network, no truth, no label)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd
import pytest

V2 = Path(__file__).resolve().parents[2]
for sub in ("benchmark/lowlat_qso", "benchmark"):
    sys.path.insert(0, str(V2 / sub))
import m2_integrity_counts as IC  # noqa: E402

# id, dec, G, CatNorth table rows, CatNorth author definition, CatGlobe table rows, CatNorth definition on the CatGlobe columns
OBJECTS = [
    ("A", 40.0, 20.5, "member", "member", "member", "member"),          # both (dec > 30)
    ("B", 5.0, 20.9, "not_member", "not_member", "member", "member"),   # CatGlobe only, 0 < dec <= 30 (CatSouth may reach +29 deg)
    ("C", -10.0, 21.0, "member", "member", "member", "member"),         # G = 21.0 is not < 21: not counted
    ("D", -10.0, 20.0, "member", "not_member", "not_member", "not_member"),  # CatNorth rows only (the violation); by the definition: neither
    ("E", -40.0, 20.0, "not_member", "not_member", "member", "not_member"),  # CatGlobe only, far south; its CatGlobe row does not satisfy the definition
    ("F", 20.0, None, "member", "member", "member", "member"),          # no Gaia match: no G
    ("H", 0.0, 20.0, "not_member", "not_member", "member", "member"),   # dec = 0 is in the -30..0 band
    ("I", -30.0, 20.0, "not_member", "not_member", "member", "member"),  # dec = -30 is in the southern band
    ("J", -10.0, 20.0, "no_position", "no_position", "member", "member"),  # no usable position in the CatNorth reading: not "not in the list", not counted anywhere, only reported
    ("K", float("nan"), 20.0, "member", "member", "member", "member"),  # no declination: no band, not counted, reported with J
    ("L", 30.0, 20.0, "not_member", "not_member", "member", "member"),  # dec = 30 is in the 0..30 band (CatSouth can reach it)
    ("M", 30.0001, 20.0, "member", "member", "member", "member"),       # just above 30: the band where "CatGlobe and not CatNorth" would mean a subset
]
READ = {"table": ("table_rows", "table_rows"), "cut": ("author_definition", "table_rows"), "both_cut": ("author_definition", "catnorth_definition")}


def _write_membership(d: Path, name: str, ids, status):
    d.mkdir(parents=True, exist_ok=True)
    pd.DataFrame({"benchmark_id": ids, "status": status, "sep_arcsec": 0.0}).to_csv(d / f"membership_{name}.csv.gz", index=False)


def make_collect(tmp: Path, author_cut=True, globe_cut=True):
    ids = [o[0] for o in OBJECTS]
    mdir = tmp / "collect" / "membership_sdss_train"
    _write_membership(mdir, "catnorth_allrows" if author_cut else "catnorth", ids, [o[3] for o in OBJECTS])
    if author_cut:
        _write_membership(mdir, "catnorth", ids, [o[4] for o in OBJECTS])
    _write_membership(mdir, "catglobe", ids, [o[5] for o in OBJECTS])
    if author_cut and globe_cut:
        _write_membership(mdir, "catglobe_catnorthcut", ids, [o[6] for o in OBJECTS])
    dids = ["P", "Q"]
    ddir = tmp / "collect" / "membership_desi_external"
    if author_cut:
        _write_membership(ddir, "catnorth_allrows", dids, ["member", "not_member"])
    _write_membership(ddir, "catnorth", dids, ["member", "not_member"])
    _write_membership(ddir, "catglobe", dids, ["member", "member"])
    if author_cut and globe_cut:
        _write_membership(ddir, "catglobe_catnorthcut", dids, ["member", "not_member"])
    pos = pd.concat([pd.DataFrame({"benchmark_id": ids, "ra": 10.0, "dec": [o[1] for o in OBJECTS], "sample": "sdss_train"}),
                     pd.DataFrame({"benchmark_id": dids, "ra": 100.0, "dec": [10.0, -12.0], "sample": "desi_external"})])
    pos.to_csv(tmp / "collect" / "positions_queried.csv.gz", index=False)
    # the Gaia file holds objects of other splits too: they must not be read into the counts
    pd.DataFrame({"benchmark_id": ids + ["TESTOBJ"], "phot_g_mean_mag": [o[2] for o in OBJECTS] + [15.0]}).to_csv(tmp / "gaia_sdss.csv.gz", index=False)
    pd.DataFrame({"benchmark_id": dids, "phot_g_mean_mag": [19.0, 20.5]}).to_csv(tmp / "gaia_desi.csv.gz", index=False)
    # the VizieR rows of count 3 and the config the collection wrote
    rows = tmp / "collect" / "vizier_rows"
    rows.mkdir(parents=True, exist_ok=True)
    pd.DataFrame({"GaiaDR3": ["1", "2", "3", "4", "5", ""], "North": ["1", "", "", "7", "", ""], "South": ["", "", "", "", "", ""]}).to_csv(rows / "catglobe_rows.csv.gz", index=False)
    pd.DataFrame({"Gaia": ["1", "3", ""], "pQSO": ["0.99", "0.99", "0.99"]}).to_csv(rows / "catnorth_rows.csv.gz", index=False)
    (tmp / "collect" / "collect_info.json").write_text(json.dumps({"config": {"vizier": {"catnorth": {"id": "Gaia"}, "catglobe": {"id": "GaiaDR3", "north_link_col": "North"}}}}))
    return tmp / "collect"


def _rows(tmp, sample="sdss_train", **kw):
    collect = make_collect(tmp, **kw)
    positions = pd.read_csv(collect / "positions_queried.csv.gz", dtype={"benchmark_id": str})
    gaia = tmp / ("gaia_sdss.csv.gz" if sample == "sdss_train" else "gaia_desi.csv.gz")
    return pd.DataFrame(IC.counts_for(sample, collect, gaia, positions))


def _get(df, reading, band):
    north_r, globe_r = READ[reading]
    r = df[(df["north_reading"] == north_r) & (df["globe_reading"] == globe_r) & (df["band"] == band)]
    assert len(r) == 1
    return r.iloc[0]


def _vals(r, *cols):
    return tuple(int(r[c]) for c in cols)


COLS = ("objects", "no_gaia_g", "g_lt_21", "both", "north_only", "globe_only", "neither")


def test_the_bands_are_the_four_the_review_asked_for_and_the_edges_belong_to_the_lower_one():
    assert [b for b, _ in IC.BANDS] == ["dec>30", "0<dec<=30", "-30<dec<=0", "dec<=-30"]
    import numpy as np

    d = np.array([30.0001, 30.0, 0.0001, 0.0, -29.9999, -30.0, -30.0001])
    got = [[bool(sel(np.array([x]))[0]) for _, sel in IC.BANDS] for x in d]
    assert [row.index(True) for row in got] == [0, 1, 1, 2, 2, 3, 3] and all(sum(row) == 1 for row in got)  # each declination is in exactly one band


def test_counts_per_band_and_reading(tmp_path):
    df = _rows(tmp_path)
    assert len(df) == 12  # 3 readings x 4 bands
    # reading 1: table rows against table rows
    assert _vals(_get(df, "table", "dec>30"), *COLS) == (2, 0, 2, 2, 0, 0, 0)  # A and M (30.0001)
    assert _vals(_get(df, "table", "0<dec<=30"), *COLS) == (3, 1, 2, 0, 0, 2, 0)  # B and L (dec = 30) are CatGlobe-only (CatSouth may reach +29 deg); F has no G
    assert _vals(_get(df, "table", "-30<dec<=0"), *COLS) == (3, 0, 2, 0, 1, 1, 0)  # C (G = 21.0) is left out, D is the violation, H sits on dec = 0
    assert _vals(_get(df, "table", "dec<=-30"), *COLS) == (2, 0, 2, 0, 0, 2, 0)  # E and I (dec = -30 is in this band)
    # reading 2: CatNorth by its authors' definition (the list that is scored), CatGlobe by presence: the violation is gone, D is in neither list
    assert _vals(_get(df, "cut", "-30<dec<=0"), "north_only", "neither", "globe_only") == (0, 1, 1)
    assert _vals(_get(df, "cut", "dec>30"), *COLS) == (2, 0, 2, 2, 0, 0, 0)
    # reading 3: the same two conditions on both lists; E's CatGlobe row does not satisfy them
    assert _vals(_get(df, "both_cut", "dec<=-30"), "north_only", "neither", "globe_only") == (0, 1, 1)
    assert _vals(_get(df, "both_cut", "-30<dec<=0"), "north_only", "neither", "globe_only") == (0, 1, 1)
    assert (df[df["band"] == "dec>30"]["unusable_position"] == 2).all()  # J (no position) and K (no declination) are reported once per reading, and are in no band count
    assert (df[df["band"] != "dec>30"]["unusable_position"] == "").all()  # the number stands once per reading, on the first band row


def test_the_counts_add_up_and_the_test_split_object_is_never_read(tmp_path):
    df = _rows(tmp_path)
    for _, r in df.iterrows():
        assert r["both"] + r["north_only"] + r["globe_only"] + r["neither"] == r["g_lt_21"]
        assert r["g_lt_21"] + r["no_gaia_g"] <= r["objects"]
    assert df.groupby(["north_reading", "globe_reading"])["objects"].sum().tolist() == [10, 10, 10]  # the Gaia file held an id of another split: it is not in the sample, so it is not counted; J and K have no usable position


def test_without_an_author_definition_the_one_table_is_the_table_rows_reading(tmp_path):
    df = _rows(tmp_path, author_cut=False)
    assert set(df["north_reading"]) == {"table_rows"} and set(df["globe_reading"]) == {"table_rows"} and len(df) == 4
    assert _get(df, "table", "-30<dec<=0")["north_only"] == 1  # catnorth.csv.gz here is the table-row reading


def test_without_the_catglobe_reading_the_third_reading_is_not_made(tmp_path):
    df = _rows(tmp_path, globe_cut=False)
    assert len(df) == 8 and set(df["globe_reading"]) == {"table_rows"}


def test_the_other_sample_is_counted_by_itself(tmp_path):
    df = _rows(tmp_path, sample="desi_external")
    assert _get(df, "table", "0<dec<=30")["both"] == 1 and _get(df, "table", "-30<dec<=0")["globe_only"] == 1
    assert _get(df, "both_cut", "-30<dec<=0")["neither"] == 1 and _get(df, "both_cut", "-30<dec<=0")["globe_only"] == 0  # Q's CatGlobe row fails the definition


def test_the_north_link_table_counts_catglobe_rows_by_link_and_by_catnorth_row(tmp_path):
    t = IC.north_link_table(make_collect(tmp_path)).set_index(["north_link", "catnorth_row"])["catglobe_rows"]
    assert t[("link_present", "in_catnorth_rows")] == 1 and t[("link_present", "not_in_catnorth_rows")] == 1  # row 1; row 4 (CatNorth lacks it)
    assert t[("link_absent", "in_catnorth_rows")] == 1 and t[("link_absent", "not_in_catnorth_rows")] == 2  # row 3 (CatNorth has it, CatGlobe does not link it); rows 2 and 5
    assert t[("no_id", "")] == 1 and t.sum() == 6  # every row is in one cell; the CatGlobe row without an id is not 'in CatNorth' even though CatNorth has a row without one too


def _write_globe(collect, north, ids=("1", "2", "3", "4", "5", "")):
    pd.DataFrame({"GaiaDR3": list(ids), "North": north, "South": [""] * len(ids)}).to_csv(collect / "vizier_rows" / "catglobe_rows.csv.gz", index=False)


def test_a_north_link_of_zero_is_an_absent_link_not_a_present_one(tmp_path):
    collect = make_collect(tmp_path)
    _write_globe(collect, ["1", "0", "0", "7", "", ""])  # rows 2 and 3 carry 0: int16 columns can write a missing link as 0
    t = IC.north_link_table(collect).set_index(["north_link", "catnorth_row"])["catglobe_rows"]
    assert t[("link_present", "in_catnorth_rows")] == 1 and t[("link_present", "not_in_catnorth_rows")] == 1  # rows 1 and 4, as before
    assert t[("link_absent", "in_catnorth_rows")] == 1 and t[("link_absent", "not_in_catnorth_rows")] == 2  # row 3; rows 2 and 5: the zeros did not become links
    assert t.sum() == 6


def test_the_north_values_summary_counts_empty_zero_and_other_values(tmp_path):
    collect = make_collect(tmp_path)
    _write_globe(collect, ["12", "0", " 0 ", "12", "7", ""])
    v = IC.north_value_summary(collect).iloc[0]
    assert v["column"] == "North" and v["rows"] == 6 and v["empty"] == 1 and v["zero_text"] == 2 and v["other_values"] == 3 and v["distinct_other_values"] == 2  # 12, 12, 7: two different ones; " 0 " is a zero


def test_rows_without_an_id_may_repeat_the_empty_id(tmp_path):
    collect = make_collect(tmp_path)
    _write_globe(collect, ["1", "", "", "7", "", "", ""], ids=("1", "2", "3", "4", "5", "", ""))  # two rows without an id (they differ in position in the table; the integrity tool does not read positions)
    t = IC.north_link_table(collect).set_index(["north_link", "catnorth_row"])["catglobe_rows"]
    assert t[("no_id", "")] == 2 and t.sum() == 7


def test_the_north_link_table_needs_the_link_column_in_the_config_and_unique_rows(tmp_path):
    collect = make_collect(tmp_path)
    info = json.loads((collect / "collect_info.json").read_text())
    del info["config"]["vizier"]["catglobe"]["north_link_col"]
    (collect / "collect_info.json").write_text(json.dumps(info))
    with pytest.raises(ValueError, match="north_link_col"):
        IC.north_link_table(collect)
    collect = make_collect(tmp_path / "again")
    p = collect / "vizier_rows" / "catglobe_rows.csv.gz"
    t = pd.read_csv(p, dtype=str, keep_default_na=False)
    pd.concat([t, t.iloc[:1]]).to_csv(p, index=False)
    with pytest.raises(ValueError, match="repeated id"):
        IC.north_link_table(collect)


def test_a_membership_table_with_other_objects_than_the_queried_positions_stops(tmp_path):
    collect = make_collect(tmp_path)
    positions = pd.read_csv(collect / "positions_queried.csv.gz", dtype={"benchmark_id": str})
    positions = positions[positions["benchmark_id"] != "A"]
    with pytest.raises(ValueError, match="do not hold the same objects"):
        IC.counts_for("sdss_train", collect, tmp_path / "gaia_sdss.csv.gz", positions)


def test_a_north_table_that_misses_an_object_stops(tmp_path):
    collect = make_collect(tmp_path)
    p = collect / "membership_sdss_train" / "membership_catnorth.csv.gz"
    t = pd.read_csv(p, dtype=str)
    t[t["benchmark_id"] != "B"].to_csv(p, index=False)
    positions = pd.read_csv(collect / "positions_queried.csv.gz", dtype={"benchmark_id": str})
    with pytest.raises(ValueError, match="not every object"):
        IC.counts_for("sdss_train", collect, tmp_path / "gaia_sdss.csv.gz", positions)


def test_main_writes_the_table_and_run_info(tmp_path):
    collect = make_collect(tmp_path)
    out = tmp_path / "res"
    assert IC.main(["--collect", str(collect), "--gaia", f"sdss_train={tmp_path / 'gaia_sdss.csv.gz'}", f"desi_external={tmp_path / 'gaia_desi.csv.gz'}", "--out", str(out)]) == 0
    t = pd.read_csv(out / "m2_integrity_counts.csv")
    assert set(t["sample"]) == {"sdss_train", "desi_external"} and len(t) == 24 and (out / "run_info.json").exists()
    values = pd.read_csv(out / "m2_integrity_north_values.csv", keep_default_na=False)
    assert values.iloc[0]["rows"] == 6 and values.iloc[0]["empty"] == 4 and values.iloc[0]["other_values"] == 2  # the fixture's North column: "1", "", "", "7", "", ""
    link = pd.read_csv(out / "m2_integrity_north_link.csv", keep_default_na=False)
    assert link["catglobe_rows"].sum() == 6 and set(link["north_link"]) == {"link_present", "link_absent", "no_id"}
    with pytest.raises(SystemExit):
        IC.main(["--collect", str(collect), "--gaia", f"sdss_train={tmp_path / 'gaia_sdss.csv.gz'}", "--out", str(tmp_path / "res2")])
