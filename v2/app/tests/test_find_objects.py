"""Find objects: the typed conditions, what is found, the order and the file (app/find_objects.py, 2.73.0)."""

from __future__ import annotations

import importlib.util
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

V2 = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(V2 / "app"))
import find_objects as fo  # noqa: E402


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _frame():
    """Six objects: a bright quasar, a faint one without r, a galaxy, a part of it, a star, a literature-only entry."""
    nan = np.nan
    return pd.DataFrame(
        {
            "object_id": [f"OBJ{i}" for i in range(6)],
            "designation": ["Q bright", "Q faint", "Gal", "Gal knot", "Star", "NED only"],
            "ra": [10.0, 10.1, 10.2, 10.2, 10.3, 10.4],
            "dec": [1.0, 1.1, 1.2, 1.2, 1.3, 1.4],
            "primary_class": ["QSO", "QSO", "GALAXY", "GALAXY", "STAR", "QSO"],
            "primary_confidence": [0.95, 0.6, 0.99, 0.9, 0.8, nan],
            "p_qso": [0.95, 0.6, 0.01, 0.05, 0.1, nan],
            "subclass": ["Radio-quiet quasar", nan, "Disc galaxy", nan, "DA white dwarf", nan],
            "subclass_tags": [nan, "X-ray source", nan, nan, nan, nan],
            "secondary_class": [nan, nan, "QSO", nan, nan, nan],
            "high_confidence": [True, False, True, False, False, False],
            "parent_object_id": [nan, nan, nan, "OBJ2", nan, nan],
            "catalogs": [
                "Gaia DR3|DESI Legacy Surveys DR10|AllWISE",
                "DESI Legacy Surveys DR10",
                "SDSS DR18 PhotoObj|AllWISE",
                "SDSS DR18 PhotoObj",
                "Gaia DR3",
                "NED",
            ],
            "std_mag__ls_r": [19.5, nan, nan, nan, nan, nan],
            "std_mag__ls_g": [19.8, 23.0, nan, nan, nan, nan],
            "std_mag__ps1_g": [nan, nan, 18.9, nan, nan, nan],
            "std_mag__sdss_r": [19.0, nan, 17.0, 20.0, 16.0, nan],
            "std_mag__sdss_g": [nan, nan, 17.9, 20.4, 16.4, nan],
            "std_mag_gaia__g": [19.4, nan, nan, nan, 15.9, nan],
            "std_z_spec": [1.2, nan, 0.02, nan, nan, 4.5],
            "std_z_spec_source": ["SDSS", nan, "SDSS", nan, nan, "NED"],
            "allwise__W1mag": [15.0, nan, 13.0, nan, nan, nan],
            "allwise__e_W1mag": [0.03, nan, 0.02, nan, nan, nan],
            "allwise__W2mag": [13.9, nan, 12.0, nan, nan, nan],
            "allwise__e_W2mag": [0.04, nan, nan, nan, nan, nan],  # the galaxy's W2 is an upper limit
            "gaia_dr3__source_id": ["3902903753300361600", nan, nan, nan, "3902903753300361601", nan],
        }
    )


def _names(text, df=None, **kw):
    df = _frame() if df is None else df
    return list(df.designation.iloc[fo.match(df, fo.parse(text, df.columns), **kw).rows])


# ------------------------------------------------------------------------------------------------ definitions


def test_datasets_are_the_catalogues_the_collectors_write():
    cov = _load("t_cov", V2 / "catalog_coverage.py")
    names = set()
    for collector in cov.IMPACT:
        text = (V2 / "Get_data" / f"{collector}.py").read_text(encoding="utf-8")
        if "CATALOG = SLOT_CATALOG" in text:  # Gaia: the name does not change with the release
            text = (V2 / "Get_data" / "gaia_release.py").read_text(encoding="utf-8")
        names.add(re.search(r'^(?:SLOT_)?CATALOG *= *"([^"]+)"', text, re.M)[1])
    assert names == set(fo.DATASETS) and len(fo.DATASETS) == len(set(fo.DATASETS))
    stage2 = _load("t_stage2", V2 / "Preprocess" / "02_integrate_objects.py")
    assert all(fo.prefix(c) == stage2.prefix(c) for c in fo.DATASETS)


def test_fields_name_columns_the_results_have():
    """A renamed column would make its field silently empty."""
    units = _load("t_units", V2 / "Preprocess" / "units.py")
    std = set(units.harmonize(pd.DataFrame({"object_id": ["a"]})).columns)
    summary = set(fo._summary().COLUMNS)
    fields = [*fo.FIELDS.values(), *fo.BANDS.values()]
    raw = {}
    for f in fields:
        for _, col, err in f.sources:
            if "__" in col and not col.startswith("std_"):
                raw.setdefault(col.split("__")[0], []).extend(c.split("__", 1)[1] for c in (col, err))
            else:
                assert col in std | summary, col
    assert fo.FIELDS["redshift"].companion in std
    assert set(raw) == {"2mass_psc", "allwise"}
    for name, collector in (("2mass_psc", "twomass"), ("allwise", "allwise")):
        files = list((V2 / "rawdata").glob(f"{collector}_*.csv"))
        assert files and set(raw[name]) <= set(pd.read_csv(files[0], nrows=0).columns)


@pytest.mark.parametrize(
    "text, meaning",
    [
        ("QSO, r < 21, P(QSO) > 0.9", "Class is QSO; r magnitude (AB) < 21; P(QSO) > 0.9"),
        ("quasars and rmag<=21; p_qso ≥ .9", "Class is QSO; r magnitude (AB) <= 21; P(QSO) >= 0.9"),
        ("star or Galaxy", "Class is STAR or GALAXY"),
        ("class = quasar|star", "Class is QSO or STAR"),
        ("white dwarf", "Sub-class or attributes contains white dwarf"),
        ("18 < r <= 21", "r magnitude (AB) > 18; r magnitude (AB) <= 21"),
        ("21 >= r > 18", "r magnitude (AB) <= 21; r magnitude (AB) > 18"),
        ("redshift 0.5 .. 1.5", "Spectroscopic redshift >= 0.5; Spectroscopic redshift <= 1.5"),
        ("Dec -5 .. -1.5", "Dec (deg) >= -5; Dec (deg) <= -1.5"),
        ("21 > r", "r magnitude (AB) < 21"),
        ("G < 15", "Gaia G magnitude < 15"),
        ("g < 15", "g magnitude (AB) < 15"),
        ("gaia g < 15", "Gaia G magnitude < 15"),
        ("zmag < 20", "z magnitude (AB) < 20"),
        ("Ks < 14", "K magnitude (Vega, 2MASS) < 14"),
        ("w1-w2 >= 0.8", "W1-W2 colour (Vega) >= 0.8"),
        ("r-z > 1", "r-z colour (AB) > 1"),
        ("sub-class contains disc", "Sub-class contains disc"),
        ("high confidence", "High confidence"),
        ("ned__Type = QSO", "ned__Type is QSO"),
        ("ruwe_x__a < 1.4", "ruwe_x__a < 1.4"),
        ("", "every object"),
        (" , ;\n", "every object"),
    ],
)
def test_what_the_text_means(text, meaning):
    assert fo.describe(fo.parse(text)) == meaning


@pytest.mark.parametrize(
    "text, says",
    [
        ("z > 4", "redshift or zmag"),
        ("rr < 3", 'no field "rr"'),
        ("redshfit > 2", "redshift"),
        ("r < bright", "needs a number"),
        ("r <", "needs a value"),
        ("P(QSO) > 90", "0 to 1"),
        ("class = quasr", "STAR, GALAXY, QSO or UNKNOWN"),
        ("class > 3", "is text"),
        ("r ~ 2", "is a number"),
        ("g-W1 > 2", "No survey has both"),
        ("r = 3 = 4", "18 < r < 21"),
        ("18 < r > 3", "18 < r < 21"),
        ("high confidence = no", "alone"),
        ("r < nan", "needs a number"),
        ("allwise__W1mga < 9", "allwise__W1mag"),
    ],
)
def test_what_cannot_be_used_is_said(text, says):
    with pytest.raises(fo.FindError, match=re.escape(says)):
        fo.parse(text, _frame().columns)


# --------------------------------------------------------------------------------------------------- finding


def test_finds_only_what_fulfils_every_condition():
    assert _names("QSO") == ["Q bright", "Q faint"]
    assert _names("QSO, r < 21") == ["Q bright"]
    assert _names("r < 19.5") == ["Gal", "Star"]  # Q bright: 19.5 in Legacy Surveys, which comes before SDSS (19.0)
    assert _names("r <= 19.5") == ["Q bright", "Gal", "Star"]
    assert _names("class != QSO") == ["Gal", "Star"]
    assert _names("G < 19") == ["Star"]
    assert _names("white dwarf") == ["Star"] and _names("x-ray") == ["Q faint"]
    assert _names("also = QSO") == ["Gal"] and _names("high confidence") == ["Q bright", "Gal"]
    assert _names("name contains bright") == ["Q bright"]
    assert _names("gaia_dr3__source_id = 3902903753300361601") == ["Star"]  # the last digit counts


def test_colours_come_from_one_survey():
    assert _names("g-r 0.29 .. 0.31") == ["Q bright"]  # Legacy Surveys 19.8 - 19.5, not Legacy - SDSS
    v, origin = fo.values(_frame(), fo.find_field("g-r"))
    assert v[2] == pytest.approx(0.9) and origin[2] == "SDSS"  # not Pan-STARRS1 g with SDSS r (1.9)
    assert _names("W1-W2 > 0.8") == ["Q bright"]  # the galaxy's W2 is an upper limit
    assert _names("W2 < 13") == [] and _names("allwise__W2mag < 13") == ["Gal"]  # the column itself has no such rule


def test_objects_without_the_value_are_counted_not_dropped_silently():
    df = _frame()
    m = fo.match(df, fo.parse("QSO, redshift > 1"))
    assert list(m.rows) == [0] and m.undecided == {"Spectroscopic redshift": 1} and m.n_undecided == 1
    m = fo.match(df, fo.parse("STAR, redshift > 1, W1 < 10"))
    assert m.n_undecided == 1 and m.undecided == {"Spectroscopic redshift": 1, "W1 magnitude (Vega, AllWISE)": 1}
    m = fo.match(df, fo.parse("QSO, r < 21, redshift > 3"))
    assert m.n_undecided == 1  # Q faint only: Q bright fails the redshift it has
    m = fo.match(df, fo.parse("sub-class = Disc galaxy"))  # no sub-class is an answer
    assert m.n_undecided == 0
    m = fo.match(df, fo.parse("vlass__Ftot > 1"))  # a catalogue these results do not have
    assert len(m.rows) == 0 and m.n_undecided == 4


def test_parts_and_literature_entries_are_left_out_and_counted():
    df = _frame()
    m = fo.match(df, fo.parse("GALAXY or QSO"))
    assert m.hidden == {"galaxy parts": 1, "literature-only": 1} and list(m.rows) == [0, 1, 2]
    assert _names("redshift > 4") == [] and _names("redshift > 4", literature=True) == ["NED only"]
    assert _names("GALAXY", parts=True) == ["Gal", "Gal knot"]
    assert fo.match(df, fo.parse("GALAXY"), parts=True).hidden == {}


def test_only_objects_seen_in_every_dataset():
    assert _names("", datasets=["AllWISE"]) == ["Q bright", "Gal"]
    assert _names("", datasets=["AllWISE", "Gaia DR3"]) == ["Q bright"]
    m = fo.match(_frame(), fo.parse("redshift > 1"), datasets=["Gaia DR3"])
    assert list(m.rows) == [0] and m.n_undecided == 1  # the star, not the objects outside the dataset
    assert list(fo.dataset_counts(_frame()).items())[:2] == [("Gaia DR3", 2), ("DESI Legacy Surveys DR10", 2)]


# ------------------------------------------------------------------------------------------------ order and file


def test_order():
    df = _frame()
    names = lambda key, down=False: list(fo.sort(df, fo.find_field(key), down).designation)
    assert names("r")[:4] == ["Star", "Gal", "Q bright", "Gal knot"]
    assert names("r", True)[:4] == ["Gal knot", "Q bright", "Gal", "Star"]
    assert names("r")[4:] == names("r", True)[4:] == ["Q faint", "NED only"]  # no value: last, in the previous order
    ties = pd.DataFrame(
        {"designation": range(200), "std_mag__ls_r": [20.0, 19.0] * 100}
    )  # equal values keep their order
    assert list(fo.sort(ties, fo.find_field("r")).designation) == [*range(1, 200, 2), *range(0, 200, 2)]
    assert names("name") == ["Gal", "Gal knot", "NED only", "Q bright", "Q faint", "Star"]
    assert names("sub-class")[:3] == ["Star", "Gal", "Q bright"] and names("sub-class")[3] == "Q faint"
    assert names("class") == ["Gal", "Gal knot", "Q bright", "Q faint", "NED only", "Star"]


def test_several_targets_in_one_table():
    df = _frame()
    found = fo.Finding(fo.parse("QSO or STAR, r < 30"))
    found.add("A", df.iloc[[0, 1, 2]])
    found.add("B", df.iloc[[]])
    found.add("C", df.iloc[[0, 1, 3, 4]])  # both quasars again
    out = found.rows()
    assert list(out.search_target) == ["A", "C"] and list(out.designation) == ["Q bright", "Star"]
    assert found.repeats == 1 and found.n_undecided == 1  # Q faint has no r: one object, not two
    assert "listed once: 1." in found.notes() and "1 more cannot be judged" in found.notes()
    assert "search_target" not in df
    twins = fo.Finding([])  # inside one search nothing is merged
    twins.add(None, pd.concat([df.iloc[[0]], df.iloc[[0]]]))
    assert len(twins.rows()) == 2 and "search_target" not in twins.rows() and twins.notes() == ""
    assert fo.Finding([]).rows().empty


def test_file(tmp_path):
    df = _frame()
    df["high_confidence_basis"] = "x"
    text = "QSO, W1-W2 > 0.5, redshift > 0"
    fields = [c.field for c in fo.parse(text)] + [fo.find_field("r")]
    rows = df.iloc[[0]].assign(search_target="M 31")
    tab = fo.table(rows, fields, ["AllWISE", "Gaia DR3", "FIRST"])
    assert list(tab)[:4] == ["search_target", "designation", "ra", "dec"]
    row = tab.iloc[0]
    assert row["W1-W2"] == pytest.approx(1.1) and row["W1-W2_from"] == "AllWISE"
    assert row["r"] == 19.5 and row["r_from"] == "Legacy Surveys"
    assert row["std_z_spec"] == 1.2 and row["std_z_spec_source"] == "SDSS"
    assert "allwise__W1mag" in tab and "gaia_dr3__source_id" in tab and "std_mag__ls_g" not in tab
    assert not tab.columns.duplicated().any()
    path = fo.save(tab, tmp_path / "new" / "folder", fo.file_stem("M 31", text))
    assert re.fullmatch(r"M_31_QSO_W1-W2_gt_0\.5_redshift_gt_0_\d{8}_\d{6}\.csv", path.name)
    back = pd.read_csv(path, dtype={"gaia_dr3__source_id": str})
    assert back["gaia_dr3__source_id"][0] == "3902903753300361600" and list(back) == list(tab)
    other = fo.save(tab, path.parent, path.stem[:-16])  # the same second: a second file, not a replaced one
    assert other != path and path.exists() and len(list(path.parent.iterdir())) == 2


def test_an_interrupted_write_leaves_no_file(tmp_path, monkeypatch):
    def broken(tab, path):
        Path(path).write_text("half")
        raise OSError("disk full")

    monkeypatch.setattr(fo._table_io(), "write_table", broken)
    with pytest.raises(OSError, match="disk full"):
        fo.save(pd.DataFrame({"a": [1]}), tmp_path, "x")
    assert list(tmp_path.iterdir()) == []


def test_file_names_are_safe():
    assert fo.file_stem("") == "all" and fo.file_stem("../../etc/passwd") == "etc_passwd"
    assert fo.file_stem('a:b*c?"<>|') == "a_b_c_lt_gt" and len(fo.file_stem("x" * 300)) == 80
    assert fo.file_stem("r >= 20") == "r_ge_20" and fo.file_stem("r > 20") == "r_gt_20"
