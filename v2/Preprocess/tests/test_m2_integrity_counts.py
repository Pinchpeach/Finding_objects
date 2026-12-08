"""m2_integrity_counts.py: the descriptive CatNorth/CatGlobe consistency counts, on synthetic membership tables (no network, no truth, no label)."""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import pytest

V2 = Path(__file__).resolve().parents[2]
for sub in ("benchmark/lowlat_qso", "benchmark"):
    sys.path.insert(0, str(V2 / sub))
import m2_integrity_counts as IC  # noqa: E402

# id, dec, G, in CatNorth (table rows), in CatNorth (author definition), in CatGlobe
OBJECTS = [
    ("A", 10.0, 20.5, "member", "member", "member"),          # both
    ("B", 5.0, 20.9, "not_member", "not_member", "member"),   # CatGlobe only, north
    ("C", -10.0, 21.0, "member", "member", "member"),         # G = 21.0 is not < 21: not counted
    ("D", -10.0, 20.0, "member", "not_member", "not_member"),  # CatNorth rows only (the violation); by the definition: neither
    ("E", -40.0, 20.0, "not_member", "not_member", "member"),  # CatGlobe only, far south
    ("F", 20.0, None, "member", "member", "member"),          # no Gaia match: no G
    ("H", 0.0, 20.0, "not_member", "not_member", "member"),   # dec = 0 is in the middle band
    ("I", -30.0, 20.0, "not_member", "not_member", "member"),  # dec = -30 is in the southern band
    ("J", -10.0, 20.0, "no_position", "no_position", "member"),  # no usable position in the CatNorth reading: not "not in the list", not counted anywhere, only reported
    ("K", float("nan"), 20.0, "member", "member", "member"),  # no declination: no band, not counted, reported with J
]


def _write_membership(d: Path, name: str, ids, status):
    d.mkdir(parents=True, exist_ok=True)
    pd.DataFrame({"benchmark_id": ids, "status": status, "sep_arcsec": 0.0}).to_csv(d / f"membership_{name}.csv.gz", index=False)


def make_collect(tmp: Path, author_cut=True, desi=True):
    ids = [o[0] for o in OBJECTS]
    mdir = tmp / "collect" / "membership_sdss_train"
    _write_membership(mdir, "catnorth_allrows" if author_cut else "catnorth", ids, [o[3] for o in OBJECTS])
    if author_cut:
        _write_membership(mdir, "catnorth", ids, [o[4] for o in OBJECTS])
    _write_membership(mdir, "catglobe", ids, [o[5] for o in OBJECTS])
    dids = ["P", "Q"]
    ddir = tmp / "collect" / "membership_desi_external"
    if author_cut:
        _write_membership(ddir, "catnorth_allrows", dids, ["member", "not_member"])
    _write_membership(ddir, "catnorth", dids, ["member", "not_member"])
    _write_membership(ddir, "catglobe", dids, ["member", "member"])
    pos = pd.concat([pd.DataFrame({"benchmark_id": ids, "ra": 10.0, "dec": [o[1] for o in OBJECTS], "sample": "sdss_train"}),
                     pd.DataFrame({"benchmark_id": dids, "ra": 100.0, "dec": [10.0, -12.0], "sample": "desi_external"})])
    pos.to_csv(tmp / "collect" / "positions_queried.csv.gz", index=False)
    # the Gaia file holds objects of other splits too: they must not be read into the counts
    pd.DataFrame({"benchmark_id": ids + ["TESTOBJ"], "phot_g_mean_mag": [o[2] for o in OBJECTS] + [15.0]}).to_csv(tmp / "gaia_sdss.csv.gz", index=False)
    pd.DataFrame({"benchmark_id": dids, "phot_g_mean_mag": [19.0, 20.5]}).to_csv(tmp / "gaia_desi.csv.gz", index=False)
    return tmp / "collect"


def _rows(tmp, sample="sdss_train", **kw):
    collect = make_collect(tmp, **kw)
    positions = pd.read_csv(collect / "positions_queried.csv.gz", dtype={"benchmark_id": str})
    gaia = tmp / ("gaia_sdss.csv.gz" if sample == "sdss_train" else "gaia_desi.csv.gz")
    return pd.DataFrame(IC.counts_for(sample, collect, gaia, positions))


def _get(df, reading, band):
    r = df[(df["north_reading"] == reading) & (df["band"] == band)]
    assert len(r) == 1
    return r.iloc[0]


def test_counts_per_band_and_reading(tmp_path):
    df = _rows(tmp_path)
    n = _get(df, "table_rows", "dec>0")
    assert (n["objects"], n["no_gaia_g"], n["g_lt_21"], n["both"], n["north_only"], n["globe_only"], n["neither"]) == (3, 1, 2, 1, 0, 1, 0)
    m = _get(df, "table_rows", "-30<dec<=0")
    assert (m["objects"], m["g_lt_21"], m["both"], m["north_only"], m["globe_only"], m["neither"]) == (3, 2, 0, 1, 1, 0)  # C (G = 21.0) is left out, D is the violation, H sits on dec = 0
    s = _get(df, "table_rows", "dec<=-30")
    assert (s["objects"], s["g_lt_21"], s["north_only"], s["globe_only"]) == (2, 2, 0, 2)  # E and I (dec = -30 is in this band)
    d = _get(df, "author_definition", "-30<dec<=0")
    assert (d["north_only"], d["neither"], d["globe_only"]) == (0, 1, 1)  # by the authors' definition D is no CatNorth member any more
    assert len(df) == 6
    assert (df[df["band"] == "dec>0"]["unusable_position"] == 2).all()  # J (no position) and K (no declination) are reported once per reading, and are in no band count


def test_the_counts_add_up_and_the_test_split_object_is_never_read(tmp_path):
    df = _rows(tmp_path)
    for _, r in df.iterrows():
        assert r["both"] + r["north_only"] + r["globe_only"] + r["neither"] == r["g_lt_21"]
        assert r["g_lt_21"] + r["no_gaia_g"] <= r["objects"]
    assert df.groupby("north_reading")["objects"].sum().tolist() == [8, 8]  # the Gaia file held an id of another split: it is not in the sample, so it is not counted; J and K have no usable position


def test_without_an_author_definition_the_one_table_is_the_table_rows_reading(tmp_path):
    df = _rows(tmp_path, author_cut=False)
    assert set(df["north_reading"]) == {"table_rows"} and len(df) == 3
    assert _get(df, "table_rows", "-30<dec<=0")["north_only"] == 1  # catnorth.csv.gz here is the table-row reading


def test_the_other_sample_is_counted_by_itself(tmp_path):
    df = _rows(tmp_path, sample="desi_external")
    assert _get(df, "table_rows", "dec>0")["both"] == 1 and _get(df, "table_rows", "-30<dec<=0")["globe_only"] == 1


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
    assert set(t["sample"]) == {"sdss_train", "desi_external"} and len(t) == 12 and (out / "run_info.json").exists()
    with pytest.raises(SystemExit):
        IC.main(["--collect", str(collect), "--gaia", f"sdss_train={tmp_path / 'gaia_sdss.csv.gz'}", "--out", str(tmp_path / "res2")])
