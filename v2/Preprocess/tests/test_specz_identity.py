"""``benchmark/cosmos_xray_agn/specz_identity.py`` (PLAN_SPECZ_IDENTITY_2026-12-25.md): kinds, matching and the counts with the wider truth."""

import sys
from pathlib import Path

import pandas as pd
import pytest

V2 = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(V2 / "benchmark" / "cosmos_xray_agn"))
import specz_identity as I  # noqa: E402

DEIMOS, DESI = 31, 37


@pytest.mark.parametrize(
    "rows, want",
    [
        ([], "NONE"),
        ([(1.5, 14, DEIMOS)], "BROAD"),
        ([(1.5, 14, DESI)], "BROAD_AUTO"),
        ([(1.5, 14, DESI), (1.5, 12, DEIMOS)], "BROAD"),  # one line seen by a person is enough
        ([(1.5, 11, DEIMOS)], "WEAK"),  # tentative
        ([(1.5, 10, DEIMOS), (0.4, 3, DEIMOS)], "LOWZ"),  # "no measurement" is not a broad line
        ([(0.0001, 4, DEIMOS)], "STAR"),
        ([(-0.0019, 3, DESI)], "STAR"),
        ([(0.002, 3, DESI)], "LOWZ"),
        ([(0.999, 4, DEIMOS)], "LOWZ"),
        ([(1.0, 4, DEIMOS)], "HIGHZ"),
        ([(0.5, 2, DEIMOS), (0.5, 9, DEIMOS)], "WEAK"),
        ([(-99.0, -99, DEIMOS)], "WEAK"),
    ],
)
def test_kind(rows, want):
    assert I.kind(pd.DataFrame(rows, columns=["z", "flag", "survey"]).astype({"z": float, "flag": int, "survey": int})) == want


def test_a_measurement_belongs_to_its_nearest_object_only():
    o = pd.DataFrame({"ra": [150.0, 150.0], "dec": [2.0, 2.0 + 1.2 / 3600]}, index=[7, 3])
    s = pd.DataFrame({"ra": [150.0] * 3, "dec": [2.0 + x / 3600 for x in (0.5, 0.7, -1.1)], "z": 1.0, "flag": 4, "survey": DEIMOS})
    m = I.match(o, s)
    assert m.row.tolist() == [7, 3] and m.sep.round(2).tolist() == [0.5, 0.5]
    assert I.identify(o, s, {DEIMOS: "K/H"}).specz_rows.tolist() == ["K/H z=1.0000 flag=4"] * 2


@pytest.mark.parametrize("rows, want", [([(2.04, 14), (0.126, 4)], True), ([(2.04, 14), (0.126, 2)], False), ([(1.0, 14), (1.019, 4)], False), ([(1.0, 14), (1.021, 9)], True), ([(0.1, 4), (0.9, 4)], False), ([], False)])
def test_conflict(rows, want):
    assert I.conflict(pd.DataFrame(rows, columns=["z", "flag"]).astype({"z": float, "flag": int})) is want


def test_the_wider_truth_adds_what_we_missed_too():
    d = pd.DataFrame(
        [("TYPE1", True, True, "BROAD"), ("TYPE1", False, False, "NONE"), ("", True, False, "BROAD_AUTO"), ("TYPE2", True, True, "LOWZ"), ("", False, True, "BROAD"), ("DUP", True, True, "BROAD")],
        columns=["truth", "ours", "dsc", "specz_kind"],
    ).assign(assef=False, desi=False, z_conflict=[False, False, True, False, False, False])
    s = I.summary(d)
    assert s["kinds"]["wrong"] == dict.fromkeys(I.KINDS, 0) | {"BROAD_AUTO": 1, "LOWZ": 1}
    assert s["wrong_by_xray_type"] == {"no X-ray": {"BROAD_AUTO": 1}, "TYPE2": {"LOWZ": 1}}
    g, wide, line, agree = s["truth"].values()
    assert (g["objects"], g["ours"]["purity"]["k"], g["ours"]["purity"]["n"], g["ours"]["recall"]["k"]) == (2, 1, 3, 1)
    assert (wide["objects"], wide["ours"]["purity"]["k"], wide["ours"]["recall"]["k"], wide["dsc"]["only_ours"], wide["dsc"]["only_theirs"]) == (4, 2, 2, 1, 1)
    assert (line["objects"], line["ours"]["purity"]["k"], line["dsc"]["purity"]["k"]) == (3, 1, 2)
    assert (agree["objects"], agree["ours"]["purity"]["k"]) == (3, 1)
    assert s["broad_flag_among_type1"]["with automatic"]["k"] == 1


def test_the_committed_table_still_gives_the_g1_counts():
    o = pd.read_csv(I.OBJECTS, keep_default_na=False)
    d = o[o.r_bin.eq("r<22")].assign(specz_kind="NONE", z_conflict=False)
    r = I.summary(d)["truth"]["X-ray type 1 (G1)"]["ours"]
    assert (r["purity"]["k"], r["purity"]["n"], r["recall"]["n"]) == (59, 70, 77)
