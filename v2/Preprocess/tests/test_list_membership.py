"""Position membership in a published quasar list (benchmark/lowlat_qso/list_membership.py, M2): the radius rule (inclusive, great circle), the sky geometry (RA wrap, the pole),
nearest / tie / multiple rows, objects without a position, independence of row order, the id reading (19-digit ids as text), the guards, the split guard of the command, FITS input.
Synthetic positions only: no list was opened."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

V2 = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(V2 / "benchmark" / "lowlat_qso"))
import list_membership as LM  # noqa: E402

ARC = 1.0 / 3600.0  # degrees in an arcsecond
TOOL = V2 / "benchmark" / "lowlat_qso" / "list_membership.py"


def _s(*rows, ids=None):
    d = pd.DataFrame(rows, columns=["ra", "dec"])
    d.insert(0, "benchmark_id", [f"S{i}" for i in range(len(rows))])
    if ids is not None:
        d["gid"] = pd.array(ids, dtype="string")
    return d


def _l(*rows, ids=None):
    d = pd.DataFrame(rows, columns=["RA", "DEC"])
    if ids is not None:
        d["GID"] = pd.array(ids, dtype="string")
    return d


def _m(sample, listing, **kw):
    return LM.match_membership(sample, listing, list_cols=("RA", "DEC"), **kw)


def test_the_radius_is_inclusive_and_measured_on_the_sphere():
    sample = _s((10.0, 20.0), (10.0, 20.0), (10.0, 20.0))
    listing = _l((10.0, 20.0 + 0.999 * ARC), (10.0, 20.0 + 1.001 * ARC), (10.0 + 0.5 * ARC / np.cos(np.radians(20.0)), 20.0))  # 0.999", 1.001", 0.5" on the sky
    t, _ = _m(sample.iloc[[0]], listing.iloc[[0]])
    assert t.status.tolist() == ["member"] and t.sep_arcsec.iat[0] == pytest.approx(0.999, abs=1e-6)
    t, _ = _m(sample.iloc[[0]], listing.iloc[[1]])
    assert t.status.tolist() == ["not_member"] and np.isnan(t.sep_arcsec.iat[0])
    t, _ = _m(sample.iloc[[0]], listing.iloc[[2]])  # an RA offset is shortened by cos(dec): 0.5" on the sky, not 0.5 / cos
    assert t.status.tolist() == ["member"] and t.sep_arcsec.iat[0] == pytest.approx(0.5, abs=1e-6)
    t, _ = _m(sample.iloc[[0]], _l((10.0, 20.0 + 1.0 * ARC)))  # exactly at the radius: member (separation <= radius; float64 rounding must not drop it)
    assert t.status.tolist() == ["member"]
    t, _ = _m(sample.iloc[[0]], _l((10.0, 20.0 + (1.0 + 1e-6) * ARC)))  # 1e-6 arcsec outside: not a member (the room for rounding is 1e-9 arcsec)
    assert t.status.tolist() == ["not_member"]
    t, _ = _m(sample.iloc[[0]], _l((10.0, 20.0 + 2.5 * ARC)), radius_arcsec=3.0)
    assert t.status.tolist() == ["member"]


def test_ra_wrap_and_the_pole():
    t, _ = _m(_s((0.0001, 0.0)), _l((359.9999, 0.0)))  # 0.0002 deg = 0.72" across RA = 0
    assert t.status.tolist() == ["member"] and t.sep_arcsec.iat[0] == pytest.approx(0.72, abs=1e-5)
    t, _ = _m(_s((0.0, 89.9999)), _l((180.0, 89.9999)))  # opposite RA, 0.0002 deg across the pole = 0.72"
    assert t.status.tolist() == ["member"] and t.sep_arcsec.iat[0] == pytest.approx(0.72, abs=1e-5)
    t, _ = _m(_s((0.0, 89.0)), _l((180.0, 89.0)))  # 2 deg apart on the sky although RA differs by 180
    assert t.status.tolist() == ["not_member"]


def test_nearest_ties_and_the_count_inside_the_radius():
    sample = _s((50.0, 10.0))
    listing = _l((50.0, 10.0 + 0.8 * ARC), (50.0, 10.0 - 0.8 * ARC), (50.0, 10.0 + 0.3 * ARC), (50.0, 12.0))
    t, _ = _m(sample, listing)
    assert t.list_row.iat[0] == 2 and t.n_within.iat[0] == 3 and t.sep_arcsec.iat[0] == pytest.approx(0.3, abs=1e-6)
    # two rows at EXACTLY the same position (the same separation to the last bit; an object listed twice): the smaller row number wins, whatever order the tree returns them in
    twin = _l((50.0, 10.0 + 0.5 * ARC), (50.0, 10.0 + 0.5 * ARC), (50.0, 10.0 + 0.9 * ARC), ids=["first", "second", "farther"])
    for order in ([0, 1, 2], [1, 0, 2], [2, 1, 0]):
        t, _ = _m(_s((50.0, 10.0), ids=["x"]), twin.iloc[order].reset_index(drop=True), sample_id_col="gid", list_id_col="GID")
        names = twin.GID.iloc[order].tolist()
        first_twin_row = min(i for i, g in enumerate(names) if g in ("first", "second"))  # the smaller row number of the two equal rows, as they stand in this ordering
        assert t.list_row.iat[0] == first_twin_row and t.list_id.iat[0] == names[first_twin_row] and t.n_within.iat[0] == 3


def test_an_object_without_a_position_is_not_counted_as_outside_the_list():
    sample = _s((10.0, 20.0), (np.nan, 20.0), (10.0, 95.0), (10.0, 20.0001))
    sample.loc[3, "dec"] = np.nan
    listing = _l((10.0, 20.0), (np.nan, 1.0), (30.0, 100.0))
    t, info = _m(sample, listing)
    assert t.status.tolist() == ["member", "no_position", "no_position", "no_position"]
    assert info["sample_no_position"] == 3 and info["list_rows_no_position"] == 2 and info["list_rows"] == 3


def test_the_answer_does_not_depend_on_the_order_of_the_rows():
    rng = np.random.default_rng(3)
    ra, dec = 150.0 + rng.uniform(-0.02, 0.02, 400), 2.0 + rng.uniform(-0.02, 0.02, 400)
    sample = _s(*zip(ra, dec))
    lra, ldec = 150.0 + rng.uniform(-0.02, 0.02, 500), 2.0 + rng.uniform(-0.02, 0.02, 500)
    listing = _l(*zip(lra, ldec), ids=[str(10**18 + i) for i in range(500)])
    base, _ = _m(sample, listing, sample_id_col=None, list_id_col=None)
    a, _ = _m(sample.sample(frac=1, random_state=1), listing.sample(frac=1, random_state=2), sample_id_col=None, list_id_col=None)
    a = a.set_index("benchmark_id").loc[base.benchmark_id]
    assert (a.status.to_numpy() == base.status.to_numpy()).all()
    assert np.allclose(a.sep_arcsec.to_numpy(float), base.sep_arcsec.to_numpy(float), equal_nan=True)
    assert (a.n_within.to_numpy() == base.n_within.to_numpy()).all()


def test_against_a_brute_force_search():
    rng = np.random.default_rng(11)
    sra, sdec = 30.0 + rng.uniform(-0.01, 0.01, 300), -5.0 + rng.uniform(-0.01, 0.01, 300)
    lra, ldec = 30.0 + rng.uniform(-0.01, 0.01, 500), -5.0 + rng.uniform(-0.01, 0.01, 500)
    for radius in (1.0, 7.5, 20.0):
        t, _ = _m(_s(*zip(sra, sdec)), _l(*zip(lra, ldec)), radius_arcsec=radius)
        d = LM.separation_arcsec(sra[:, None], sdec[:, None], lra[None, :], ldec[None, :])
        want_n = (d <= radius).sum(axis=1)
        want_row = np.where(want_n > 0, d.argmin(axis=1), -1)
        assert (t.n_within.to_numpy() == want_n).all() and want_n.max() >= 1
        assert (t.list_row.fillna(-1).to_numpy(int) == want_row).all()
        assert np.allclose(t.sep_arcsec.to_numpy(float)[want_n > 0], d.min(axis=1)[want_n > 0])


def test_the_id_reading_and_its_five_cases():
    # object 0: position and id; 1: position but another id; 2: only the id is in the list (far away, e.g. proper motion); 3: neither; 4: the object has no id
    sample = _s((10.0, 0.0), (11.0, 0.0), (12.0, 0.0), (13.0, 0.0), (14.0, 0.0), ids=["1000000000000000001", "1000000000000000002", "1000000000000000003", "1000000000000000004", None])
    listing = _l((10.0, 0.0 + 0.2 * ARC), (11.0, 0.0 + 0.2 * ARC), (12.0, 5.0), (14.0, 0.0 + 0.2 * ARC), ids=["1000000000000000001", "1000000000000000099", "1000000000000000003", "1000000000000000007"])
    t, _ = _m(sample, listing, sample_id_col="gid", list_id_col="GID")
    assert t.status.tolist() == ["member", "member", "not_member", "not_member", "member"]
    assert t.agreement.tolist() == ["position_and_id", "position_only_id_differs", "id_only", "neither", "no_id"]
    assert t.list_id.tolist()[:2] == ["1000000000000000001", "1000000000000000099"]
    c = LM.agreement_counts(t)
    assert c.n.sum() == 5 and set(c.agreement) == set(LM.AGREEMENTS) - set()


def test_nineteen_digit_ids_that_collide_in_float64_stay_different():
    a, b = "1234567890123456789", "1234567890123456788"
    assert float(a) == float(b)  # the premise: float64 cannot tell them apart
    t, _ = _m(_s((10.0, 0.0), ids=[a]), _l((10.0, 0.0), ids=[b]), sample_id_col="gid", list_id_col="GID")
    assert t.agreement.tolist() == ["position_only_id_differs"]
    with pytest.raises(ValueError, match="float"):
        s = _s((10.0, 0.0))
        s["gid"] = [float(a)]
        _m(s, _l((10.0, 0.0), ids=[b]), sample_id_col="gid", list_id_col="GID")


def test_the_placeholder_ids_of_the_archives_count_as_no_id():
    t, _ = _m(_s((10.0, 0.0), (11.0, 0.0), ids=["0", "-1"]), _l((10.0, 0.0), (11.0, 0.0), ids=["5", "6"]), sample_id_col="gid", list_id_col="GID")
    assert t.agreement.tolist() == ["no_id", "no_id"]


def test_guards():
    s, l = _s((1.0, 1.0)), _l((1.0, 1.0))
    for r in (0.0, -1.0, 60.5):
        with pytest.raises(ValueError, match="radius"):
            _m(s, l, radius_arcsec=r)
    with pytest.raises(ValueError, match="duplicate"):
        _m(pd.concat([s, s]), l)
    with pytest.raises(ValueError, match="no column"):
        LM.match_membership(s, l, list_cols=("ra", "dec"))  # the list's columns are RA / DEC
    with pytest.raises(ValueError, match="both"):
        _m(s, l, sample_id_col="gid")
    assert len(_m(s, l.iloc[0:0])[0]) == 1 and _m(s, l.iloc[0:0])[0].status.iat[0] == "not_member"  # an empty list: nothing is a member, nothing fails
    assert len(_m(s.iloc[0:0], l)[0]) == 0


def _run(*args, check=True):
    return subprocess.run([sys.executable, "-B", str(TOOL), *map(str, args)], capture_output=True, text=True, check=check)


def _files(tmp: Path):
    s = pd.DataFrame({"benchmark_id": ["A", "B", "C"], "ra": [10.0, 20.0, 30.0], "dec": [0.0, 0.0, 0.0], "gid": ["1000000000000000001", "1000000000000000002", "1000000000000000003"]})
    s.to_csv(tmp / "sample.csv", index=False)
    pd.DataFrame({"benchmark_id": ["A", "B", "C"], "split": ["train", "train", "test"]}).to_csv(tmp / "manifest.csv", index=False)
    pd.DataFrame({"RA": [10.0, 20.0 + 5 * ARC], "DEC": [0.0, 0.0], "GID": ["1000000000000000001", "1000000000000000002"]}).to_csv(tmp / "list.csv", index=False)
    return tmp / "sample.csv", tmp / "manifest.csv", tmp / "list.csv"


def test_the_command_refuses_a_sample_that_holds_a_test_id(tmp_path):
    s, m, l = _files(tmp_path)
    r = _run("--sample", s, "--manifest", m, "--list", l, "--list-cols", "RA", "DEC", "--list-name", "x", "--out", tmp_path / "o", check=False)
    assert r.returncode != 0 and "test" in (r.stderr + r.stdout) and not (tmp_path / "o" / "membership_x.csv.gz").exists()
    # the same sample without the test row is read
    sub = pd.read_csv(s, dtype=str).iloc[:2]
    sub.to_csv(tmp_path / "train_only.csv", index=False)
    r = _run("--sample", tmp_path / "train_only.csv", "--sample-id-col", "gid", "--manifest", m, "--list", l, "--list-cols", "RA", "DEC", "--list-id-col", "GID", "--list-name", "x", "--out", tmp_path / "o")
    out = pd.read_csv(tmp_path / "o" / "membership_x.csv.gz", dtype=str)
    assert out.status.tolist() == ["member", "not_member"] and out.agreement.tolist() == ["position_and_id", "id_only"]
    assert json.loads((tmp_path / "o" / "run_info.json").read_text())["status"] == "ok"
    assert (tmp_path / "o" / "membership_counts_x.csv").exists() and (tmp_path / "o" / "membership_info_x.csv").exists()


def test_the_command_needs_exactly_one_split_statement(tmp_path):
    s, m, l = _files(tmp_path)
    base = ["--sample", s, "--list", l, "--list-cols", "RA", "DEC", "--list-name", "x", "--out", tmp_path / "o"]
    assert _run(*base, check=False).returncode == 2  # neither
    assert _run(*base, "--manifest", m, "--sample-has-no-split", check=False).returncode == 2  # both
    assert _run(*base, "--sample-has-no-split").returncode == 0  # a sample of a list that has no split says so


def test_fits_input_keeps_int64_ids_as_text(tmp_path):
    astropy_table = pytest.importorskip("astropy.table")
    ids = np.array([1234567890123456789, 1234567890123456788], dtype=np.int64)
    astropy_table.Table({"ra": [10.0, 11.0], "dec": [0.0, 0.0], "source_id": ids}).write(str(tmp_path / "l.fits"))
    t = LM.read_table(tmp_path / "l.fits", ["ra", "dec", "source_id"], ["source_id"])
    assert t.source_id.tolist() == ["1234567890123456789", "1234567890123456788"]
    with pytest.raises(ValueError, match="no column"):
        LM.read_table(tmp_path / "l.fits", ["ra", "dec", "nope"], [])
