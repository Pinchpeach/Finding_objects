"""M2 main collection (benchmark/lowlat_qso/m2_collect_lists.py): the config (no defaults), the positions that may be sent (train + desi_external only, the exact approved count), blocks of positions,
the request cap, the one-more-time failure rule, the resume, exact 19-digit ids, the Zenodo checks (size, md5, integer id column), and the membership tables built with the real
``list_membership.py``.  Synthetic lists and fake HTTP only: no archive was asked."""

from __future__ import annotations

import hashlib
import io
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

V2 = Path(__file__).resolve().parents[2]
for sub in ("benchmark/lowlat_qso", "benchmark", "Get_data"):
    sys.path.insert(0, str(V2 / sub))
import m2_collect_lists as MC  # noqa: E402
import m2_test_queries as TQ  # noqa: E402

ARC = 1.0 / 3600.0
GID = 4_000_000_000_000_000_000  # a 19-digit Gaia-like id: it must stay exact
EXPECTED = {"sdss_train": 8, "desi_external": 6}


# ---- synthetic samples --------------------------------------------------------------------------------------------------------------------------------------------------------------
def _sky_positions():
    return [(10.0 + 3 * i, 20.0 + i) for i in range(12)]


def make_sample_dirs(tmp: Path):
    """sdss_sky-like: 12 objects (8 train, 2 calibration, 2 test); desi_external-like: 6 objects.  Object k has Gaia id GID + k."""
    sdss, desi = tmp / "sdss_sky", tmp / "desi_external"
    (sdss / "catalog_features").mkdir(parents=True)
    (desi / "catalog_features").mkdir(parents=True)
    pos = _sky_positions()
    truth = pd.DataFrame({"benchmark_id": [f"SKY{i:06d}" for i in range(12)], "ra": [p[0] for p in pos], "dec": [p[1] for p in pos]})
    truth.to_csv(sdss / "truth.csv", index=False)
    split = ["train"] * 8 + ["calibration"] * 2 + ["test"] * 2
    pd.DataFrame({"benchmark_id": truth["benchmark_id"], "split": split}).to_csv(sdss / "manifest.csv", index=False)
    # Gaia features: objects 0..9 have a Gaia match, 10 and 11 do not (they are test objects)
    pd.DataFrame({"benchmark_id": truth["benchmark_id"][:10], "source_id": [str(GID + k) for k in range(10)]}).to_csv(sdss / "catalog_features" / "gaia_dr3_trd.csv.gz", index=False)
    dpos = [(100.0 + 3 * i, -20.0 - i) for i in range(6)]
    dt = pd.DataFrame({"benchmark_id": [f"DESI{i:06d}" for i in range(6)], "ra": [p[0] for p in dpos], "dec": [p[1] for p in dpos]})
    dt.to_csv(desi / "truth.csv", index=False)
    pd.DataFrame({"benchmark_id": dt["benchmark_id"][:4], "source_id": [str(GID + 100 + k) for k in range(4)]}).to_csv(desi / "catalog_features" / "gaia_dr3_trd.csv.gz", index=False)
    return {"sdss_train": sdss, "desi_external": desi}


def _offset(ra, dec, d_arcsec):
    return ra + d_arcsec * ARC / np.cos(np.radians(dec)), dec


# the list rows: (id, ra, dec).  Object 0 sits 0.2" from a catnorth row with its own id; object 1 is 3" from a row that carries its id (id_only at 1" and 2");
# object 2 is 1.5" from a row (member only in the 2" variant); object 3 has no row; desi object 0 has a row at 0.4".
def _catalog_rows(name: str):
    pos, dpos = _sky_positions(), [(100.0 + 3 * i, -20.0 - i) for i in range(6)]
    rows = []
    if name in ("catnorth", "catglobe", "quaia", "quaia_g20"):
        rows.append((GID + 0, *_offset(*pos[0], 0.2)))
        rows.append((GID + 1, *_offset(*pos[1], 3.0)))
        rows.append((GID + 2, *_offset(*pos[2], 1.5)))
        rows.append((GID + 100, *_offset(*dpos[0], 0.4)))
        rows.append((GID + 900, 200.0, 50.0))  # a row far from every object
    if name == "catsouth":
        rows.append((GID + 5, *_offset(*pos[5], 0.1)))
    if name == "shu_c75":
        rows.append((77, *_offset(*pos[0], 0.3)))
        rows.append((78, *_offset(*pos[4], 5.5)))
    return rows


def _separation(ra1, dec1, ra2, dec2):
    import list_membership as LM

    return LM.separation_arcsec(ra1, dec1, ra2, dec2)


CONFIG = {
    "schema": 1,
    "query_radius_arcsec": 5.0,
    "batch_positions": 3,
    "request_cap": 200,
    "vizier": {
        "catnorth": {"table": "T/north", "id": "Gaia", "ra": "RA_ICRS", "dec": "DE_ICRS"},  # the id names of the real tables: CatNorth "Gaia", CatSouth and CatGlobe "GaiaDR3"
        "catsouth": {"table": "T/south", "id": "GaiaDR3", "ra": "RA_ICRS", "dec": "DE_ICRS"},
        "catglobe": {"table": "T/globe", "id": "GaiaDR3", "ra": "RA_ICRS", "dec": "DE_ICRS", "north_link_col": "North"},
    },
}
# author definition of CatNorth: p > 0.95 (strict) and f >= -4 (inclusive).  Row GID+0 passes; GID+1 sits on the f boundary and passes; GID+2 sits on the p boundary and fails; GID+100 has no f and fails.
PQ = {GID + 2: 0.95, GID + 100: 0.97}
LF = {GID + 1: -4.0, GID + 100: np.nan}
CUT = {"p_col": "pQSO", "p_op": ">", "p_min": 0.95, "f_col": "logfpm0", "f_op": ">=", "f_min": -4.0}
ID_COL = {"catnorth": "Gaia", "catsouth": "GaiaDR3", "catglobe": "GaiaDR3"}
TABLE_TO_LIST = {"T/north": "catnorth", "T/north2": "catnorth", "T/south": "catsouth", "T/globe": "catglobe"}


def _fits_bytes(rows, id_name="source_id", int_id=True):
    from astropy.io import fits

    cols = []
    if id_name:
        arr = np.array([r[0] for r in rows], dtype="i8") if int_id else np.array([float(r[0]) for r in rows])
        cols.append(fits.Column(name=id_name, format="K" if int_id else "D", array=arr))
    cols += [fits.Column(name="ra", format="D", array=np.array([r[1] for r in rows])), fits.Column(name="dec", format="D", array=np.array([r[2] for r in rows])),
             fits.Column(name="p", format="D", array=np.zeros(len(rows)))]
    buf = io.BytesIO()
    fits.HDUList([fits.PrimaryHDU(), fits.BinTableHDU.from_columns(cols)]).writeto(buf)
    return buf.getvalue()


class World:
    """The fake services and the request counter they feed (what ``throttle._log`` does for a real request)."""

    def __init__(self, tmp: Path, *, fail_blocks=None, bad_md5=(), wrong_size=(), float_id=(), shu_no_id=True, zenodo_down=False, dup_row=False, truncated=(), answer_edit=None, zfaults=None, block_requests=1):
        self.zfaults = {k: list(v) for k, v in (zfaults or {}).items()}  # "rec:<record id>" / "file:<file name>" -> the faults of its next requests, in order: an exception to raise, an HTTP status (int), "short" (the stream ends early without an error), "cut" (it breaks in the middle)
        self.block_requests = block_requests  # what one VizieR block counts for the throttle layer (every mirror attempt is a request)
        self.answer_edit = answer_edit  # a function (list name, answer frame) -> frame: a service that answers with something unexpected
        self.dup_row = dup_row  # every VizieR answer also holds the rows 5 and GID+900 (a row inside the cones of several blocks)
        self.counter = TQ.RequestCounter()
        self.block_calls, self.http_calls = [], []
        self.fail_blocks = dict(fail_blocks or {})  # (list, block index) -> number of attempts that fail
        self.attempts = {}
        self.zenodo_down = zenodo_down
        self.files = {"quaia_G20.5.fits": ("quaia", _fits_bytes(_catalog_rows("quaia"), int_id="quaia" not in float_id)), "quaia_G20.0.fits": ("quaia_g20", _fits_bytes(_catalog_rows("quaia_g20"))),
                      "Gaia_unWISE_AGNs.fits": ("shu_c75", _fits_bytes(_catalog_rows("shu_c75"), id_name=None if shu_no_id else "source_id"))}
        self.bad_md5, self.wrong_size, self.truncated = set(bad_md5), set(wrong_size), set(truncated)
        self.sample_dirs = make_sample_dirs(tmp)
        zen = {}
        for fname, (lst, data) in self.files.items():
            rec = "10403370" if lst.startswith("quaia") else "6837642"
            zen[lst] = {"record": rec, "file": fname, "id": None if lst == "shu_c75" and shu_no_id else "source_id", "ra": "ra", "dec": "dec", "size": len(data) + (1 if lst in self.wrong_size else 0),
                        "md5": ("0" * 32 if lst in self.bad_md5 else hashlib.md5(data).hexdigest())}  # noqa: S324
        self.config = {**CONFIG, "zenodo": zen}

    # VizieR block
    def block_fn(self, table, ra, dec, radius):
        self.counter.n += self.block_requests
        name = TABLE_TO_LIST[table]
        self.block_calls.append((name, [(float(a), float(d)) for a, d in zip(ra, dec)], radius))
        plan = self.fail_blocks.get(name)
        if plan is not None and plan[0](ra, dec):
            k = (name, float(ra[0]))
            if self.attempts.get(k, 0) < plan[1]:
                self.attempts[k] = self.attempts.get(k, 0) + 1
                raise ConnectionError("simulated outage")
        out = []
        for rid, lra, ldec in _catalog_rows(name):
            if (_separation(np.asarray(ra), np.asarray(dec), lra, ldec) <= radius).any():
                out.append(self._row(name, rid, lra, ldec, gmag=20.5 if rid != GID + 2 else np.nan,  # one empty value: it must read back the same from the cache
                                     pqso=PQ.get(rid, 0.99), logf=LF.get(rid, -3.0)))  # the two columns of the author definition (the cut tests name them)
        if self.dup_row:
            out += [self._row(name, GID + 900, 200.0, 50.0, gmag=20.0, pqso=0.5, logf=-3.0), self._row(name, 5, 201.0, 51.0, gmag=20.0, pqso=0.5, logf=-3.0)]
        if self.answer_edit is not None:
            return self.answer_edit(name, pd.DataFrame(out))
        return pd.DataFrame(out)

    @staticmethod
    def _row(name, rid, lra, ldec, gmag, pqso, logf):
        row = {ID_COL[name]: rid, "Alt": rid, "RA_ICRS": lra, "DE_ICRS": ldec, "Gmag": gmag, "pQSO": pqso, "logfpm0": logf}
        if name == "catglobe":  # the link to CatNorth: a value for the rows that CatNorth also has (here: the ids GID+0 and GID+1), empty for the others
            row.update(North=1 if rid in (GID + 0, GID + 1) else np.nan, South=np.nan)
        return row

    # Zenodo
    def get(self, url, *, params=None, headers=None, stream=False, timeout=120):
        self.counter.n += 1
        self.http_calls.append(url)
        if self.zenodo_down:
            raise ConnectionError("zenodo down")
        is_record = "/api/records/" in url and "/files/" not in url
        key = "rec:" + url.rsplit("/", 1)[1] if is_record else "file:" + url.split("/files/")[1].split("/")[0]
        fault = self.zfaults[key].pop(0) if self.zfaults.get(key) else None
        if isinstance(fault, BaseException):
            raise fault
        if isinstance(fault, int):
            return _Resp(status=fault)
        if is_record:
            rid = url.rsplit("/", 1)[1]
            names = ["quaia_G20.5.fits", "quaia_G20.0.fits"] if rid == "10403370" else ["Gaia_unWISE_AGNs.fits"]
            files = [{"key": n, "size": len(self.files[n][1]), "checksum": "md5:" + hashlib.md5(self.files[n][1]).hexdigest(), "links": {"self": f"https://zenodo.org/api/records/{rid}/files/{n}/content"}} for n in names]  # noqa: S324
            return _Resp(js={"files": files, "metadata": {"title": "t", "version": "v1"}, "doi": "d"})
        name = url.split("/files/")[1].split("/")[0]
        body = self.files[name][1]
        if fault == "cut":
            return _Resp(body=body, cut_after=len(body) // 2)
        if fault == "long":
            return _Resp(body=body + b"x" * 100)  # a stream that gives more than the record and the config say
        return _Resp(body=body[:-10] if fault == "short" or self.files[name][0] in self.truncated else body)  # a download that stops early: the record still says the full size


class _Resp:
    def __init__(self, body=b"", js=None, status=200, cut_after=None):
        self.body, self._js, self.status_code, self.headers, self.cut_after = body, js, status, {}, cut_after

    def raise_for_status(self):
        if self.status_code >= 400:
            import requests

            raise requests.exceptions.HTTPError(f"{self.status_code} Error", response=self)

    def json(self):
        return self._js

    def iter_content(self, chunk_size=1):
        if self.cut_after is not None:  # the connection breaks in the middle of the file: the first part arrives, then the error
            import requests

            yield self.body[: self.cut_after]
            raise requests.exceptions.ChunkedEncodingError("connection broken")
        for i in range(0, len(self.body), chunk_size):
            yield self.body[i : i + chunk_size]

    def close(self):
        pass


def inprocess_membership(sample_csv, sample_name, manifest, list_csv, name, has_id, radius, out):
    """The same command line as ``MC.run_membership``, run in this process: a process per call costs seconds (pandas, scipy) and there are about fifteen calls per run."""
    import list_membership as LM

    old = sys.argv
    sys.argv = ["list_membership.py", *MC.membership_argv(sample_csv, manifest, list_csv, name, has_id, radius, out)]
    try:
        code = LM.main()
    finally:
        sys.argv = old
    assert code == 0, f"list_membership returned {code}"


def _no_membership(*args):
    return None


def _run(world, tmp, membership=False, **kw):
    """Most tests are about the requests and the blocks, not the membership tables: they skip the (half-second) membership calls; the ones that read a table pass membership=True."""
    cfg = kw.pop("config", world.config)
    kw.setdefault("membership_fn", inprocess_membership if membership else _no_membership)
    kw.setdefault("block_margin", 0)  # the tests of the request cap count exact requests; the margin has tests of its own
    kw.setdefault("sleep", lambda s: None)
    kw.setdefault("wait", 0.0)
    return MC.run(cfg, tmp / "out", tmp / "work", get=world.get, block_fn=world.block_fn, sample_dirs=world.sample_dirs, expected=EXPECTED, counter=world.counter, **kw)


# ---- config -------------------------------------------------------------------------------------------------------------------------------------------------------------------------
def _write_config(path, cfg):
    path.write_text(json.dumps(cfg))
    return path


def test_config_accepts_a_complete_config(tmp_path):
    w = World(tmp_path)
    cfg = MC.load_config(_write_config(tmp_path / "c.json", w.config))
    assert cfg["query_radius_arcsec"] == 5.0 and set(cfg["vizier"]) == set(MC.VIZIER_LISTS) and set(cfg["zenodo"]) == set(MC.ZENODO_LISTS)


@pytest.mark.parametrize("edit,needle", [
    (lambda c: c.pop("query_radius_arcsec"), "query_radius_arcsec"),
    (lambda c: c.update(query_radius_arcsec=1.5), "below"),
    (lambda c: c.update(request_cap=201), "above the approved cap"),
    (lambda c: c.update(batch_positions=501), "batch_positions"),
    (lambda c: c.update(batch_positions=True), "batch_positions"),
    (lambda c: c.update(schema=2), "schema"),
    (lambda c: c["vizier"].pop("catsouth"), "vizier must hold exactly"),
    (lambda c: c["vizier"].update(extra={}), "vizier must hold exactly"),
    (lambda c: c["vizier"]["catnorth"].update(id=None), "id is missing"),
    (lambda c: c["vizier"]["catnorth"].pop("ra"), "catnorth.ra"),
    (lambda c: c["zenodo"]["quaia"].pop("md5"), "quaia.md5"),
    (lambda c: c["zenodo"]["quaia"].update(size=0), "quaia.size"),
    (lambda c: c["zenodo"]["shu_c75"].pop("id"), "shu_c75.id"),
])
def test_config_has_no_defaults_and_refuses_what_is_outside_the_scope(tmp_path, edit, needle):
    cfg = json.loads(json.dumps(World(tmp_path).config))
    edit(cfg)
    with pytest.raises(ValueError, match=needle):
        MC.load_config(_write_config(tmp_path / "c.json", cfg))


# ---- positions ----------------------------------------------------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("edit", [lambda c: c.update(query_radius_arcsec=2.0), lambda c: c.update(batch_positions=1), lambda c: c.update(batch_positions=500), lambda c: c.update(request_cap=1)])
def test_config_accepts_the_boundary_values(tmp_path, edit):
    cfg = json.loads(json.dumps(World(tmp_path).config))
    edit(cfg)
    MC.load_config(_write_config(tmp_path / "c.json", cfg))


@pytest.mark.parametrize("edit,needle", [
    (lambda c: c.update(batch_positions=0), "batch_positions"),
    (lambda c: c["zenodo"]["quaia"].update(size=1.5e9), "quaia.size"),
    (lambda c: c["zenodo"]["quaia"].update(size="700"), "quaia.size"),
    (lambda c: c["zenodo"]["quaia"].update(size=True), "quaia.size"),
    (lambda c: c["zenodo"]["quaia"].update(size=-5), "quaia.size"),
    (lambda c: c.update(query_radius_arcsec="5"), "query_radius_arcsec"),
    (lambda c: c.update(request_cap=None), "request_cap"),
])
def test_config_refuses_wrong_types_and_empty_ranges(tmp_path, edit, needle):
    cfg = json.loads(json.dumps(World(tmp_path).config))
    edit(cfg)
    with pytest.raises(ValueError, match=needle):
        MC.load_config(_write_config(tmp_path / "c.json", cfg))


def test_only_train_and_desi_external_positions_are_ever_built(tmp_path):
    dirs = make_sample_dirs(tmp_path)
    positions, samples = MC.build_samples(dirs, EXPECTED)
    assert len(positions) == 14 and set(positions["sample"]) == {"sdss_train", "desi_external"}
    assert not positions["benchmark_id"].isin(["SKY000008", "SKY000009", "SKY000010", "SKY000011"]).any()  # calibration and test
    assert positions["benchmark_id"].is_monotonic_increasing and not positions["benchmark_id"].duplicated().any()
    train = samples["sdss_train"]
    assert train["gaia_source_id"].tolist() == [str(GID + k) for k in range(8)]  # exact text, in id order
    assert samples["desi_external"]["gaia_source_id"].notna().sum() == 4


def test_a_blank_gaia_id_stays_blank_and_the_others_stay_exact(tmp_path):
    w = World(tmp_path)
    g = w.sample_dirs["sdss_train"] / "catalog_features" / "gaia_dr3_trd.csv.gz"
    df = pd.read_csv(g, dtype=str)
    df.loc[df["benchmark_id"] == "SKY000007", "source_id"] = np.nan  # a train object without a Gaia match: the column is blank in the feature file
    df.to_csv(g, index=False)
    _, samples = MC.build_samples(w.sample_dirs, EXPECTED)
    s = samples["sdss_train"].set_index("benchmark_id")["gaia_source_id"]
    assert pd.isna(s["SKY000007"]) and s["SKY000003"] == str(GID + 3) and s["SKY000000"] == str(GID)


def test_a_gaia_id_that_went_through_float_stops_the_run(tmp_path):
    w = World(tmp_path)
    g = w.sample_dirs["sdss_train"] / "catalog_features" / "gaia_dr3_trd.csv.gz"
    df = pd.read_csv(g, dtype=str)
    df.loc[df["benchmark_id"] == "SKY000002", "source_id"] = "4.000000000000000e+18"  # an id written from a float: its low digits are gone
    df.to_csv(g, index=False)
    with pytest.raises(ValueError, match="source_id"):
        MC.build_samples(w.sample_dirs, EXPECTED)


def test_a_repeated_benchmark_id_in_the_truth_file_stops_even_when_the_count_is_right(tmp_path):
    w = World(tmp_path)
    f = w.sample_dirs["sdss_train"] / "truth.csv"
    df = pd.read_csv(f)
    df.loc[df["benchmark_id"] == "SKY000003", "benchmark_id"] = "SKY000002"  # train objects stay 8: SKY000003 is relabelled, SKY000002 now appears twice
    df.to_csv(f, index=False)
    m = w.sample_dirs["sdss_train"] / "manifest.csv"
    mf = pd.read_csv(m)
    mf.loc[mf["benchmark_id"] == "SKY000003", "benchmark_id"] = "SKY000002"
    mf.to_csv(m, index=False)
    with pytest.raises(ValueError, match="duplicates 1|duplicate"):
        MC.build_samples(w.sample_dirs, EXPECTED)


def test_the_order_of_the_rows_in_the_truth_file_does_not_change_the_positions(tmp_path):
    w = World(tmp_path)
    a, sa = MC.build_samples(w.sample_dirs, EXPECTED)
    f = w.sample_dirs["sdss_train"] / "truth.csv"
    pd.read_csv(f).sample(frac=1.0, random_state=3).to_csv(f, index=False)
    b, sb = MC.build_samples(w.sample_dirs, EXPECTED)
    pd.testing.assert_frame_equal(a, b)
    assert a["benchmark_id"].tolist() == sorted(a["benchmark_id"])
    pd.testing.assert_frame_equal(sa["sdss_train"], sb["sdss_train"])  # the per-sample table (membership reads it) is in id order too
    assert sb["sdss_train"]["benchmark_id"].tolist() == sorted(sb["sdss_train"]["benchmark_id"])


def test_an_id_in_both_samples_stops(tmp_path):
    w = World(tmp_path)
    f = w.sample_dirs["desi_external"] / "truth.csv"
    df = pd.read_csv(f)
    df.loc[0, "benchmark_id"] = "SKY000000"  # a desi_external object that carries a train id: the counts are still right
    df.to_csv(f, index=False)
    with pytest.raises(ValueError, match="both samples"):
        MC.build_samples(w.sample_dirs, EXPECTED)


def test_without_a_gaia_feature_file_the_id_reading_is_off_and_the_position_reading_goes_on(tmp_path):
    w = World(tmp_path)
    (w.sample_dirs["sdss_train"] / "catalog_features" / "gaia_dr3_trd.csv.gz").unlink()
    st = _run(w, tmp_path, membership=True)
    assert st["status"] == "ok"
    m = pd.read_csv(tmp_path / "out" / "membership_sdss_train" / "membership_catnorth.csv.gz", dtype=str).set_index("benchmark_id")
    assert m.loc["SKY000000", "status"] == "member" and m.loc["SKY000001", "status"] == "not_member"  # object 1 was a member only through its id: with no id it is not


def test_a_different_number_of_positions_stops(tmp_path):
    dirs = make_sample_dirs(tmp_path)
    with pytest.raises(ValueError, match="approved scope"):
        MC.build_samples(dirs, {"sdss_train": 9, "desi_external": 6})
    with pytest.raises(ValueError, match="approved scope"):
        MC.build_samples(dirs, {"sdss_train": 8, "desi_external": 5})
    assert MC.EXPECTED_POSITIONS == {"sdss_train": 5848, "desi_external": 4795} and sum(MC.EXPECTED_POSITIONS.values()) == 10_643


def test_the_real_samples_have_the_approved_counts():
    """Reads the committed tables (positions only): the scope the evaluation session relayed is 5,848 train + 4,795 desi_external."""
    positions, samples = MC.build_samples()
    assert len(positions) == 10_643 and len(samples["sdss_train"]) == 5848 and len(samples["desi_external"]) == 4795
    manifest = pd.read_csv(V2 / "benchmark" / "sdss_sky" / "manifest.csv", dtype=str)
    train = set(manifest.loc[manifest["split"] == "train", "benchmark_id"])
    assert set(samples["sdss_train"]["benchmark_id"]) == train
    other = set(manifest.loc[manifest["split"] != "train", "benchmark_id"])
    assert not other & set(positions["benchmark_id"])  # not one test or calibration object is sent


# ---- the whole run ------------------------------------------------------------------------------------------------------------------------------------------------------------------
def test_end_to_end_membership_blocks_and_requests(tmp_path):
    w = World(tmp_path)
    st = _run(w, tmp_path, membership=True)
    assert st["status"] == "ok" and st["missing"] == []
    assert not list((tmp_path / "work").glob("*.fits")) and not list((tmp_path / "out").rglob("*.fits"))  # the original files are not kept (their SHA-256 and md5 are)
    out = tmp_path / "out"
    # blocks: 14 positions in blocks of 3 = 5 blocks per VizieR table, in sorted benchmark_id order, each position sent exactly once per table
    for name in MC.VIZIER_LISTS:
        calls = [c for c in w.block_calls if c[0] == name]
        assert len(calls) == 5 and [len(c[1]) for c in calls] == [3, 3, 3, 3, 2] and all(c[2] == 5.0 for c in calls)
        sent = [p for c in calls for p in c[1]]
        assert len(sent) == len(set(sent)) == 14
    sent_all = {p for c in w.block_calls for p in c[1]}
    assert not sent_all & {_sky_positions()[k] for k in (8, 9, 10, 11)}  # calibration / test positions never leave
    # requests: 15 blocks + 2 records + 3 files, all counted, none above the cap
    assert st["requests"] == 15 + 2 + 3 == w.counter.n and st["requests_total"] == st["requests"] and st["cap"] == 200
    # membership of the scored sample at 1", 0.5", 2"
    d = out / "membership_sdss_train"
    m1 = pd.read_csv(d / "membership_catnorth.csv.gz", dtype=str).set_index("benchmark_id")
    assert m1.loc["SKY000000", "status"] == "member" and m1.loc["SKY000000", "agreement"] == "position_and_id"
    assert m1.loc["SKY000001", "status"] == "not_member" and m1.loc["SKY000001", "agreement"] == "id_only"  # 3" away, own id in the list
    assert m1.loc["SKY000002", "status"] == "not_member"  # 1.5" is outside 1"
    m2 = pd.read_csv(d / "membership_catnorth@2.csv.gz", dtype=str).set_index("benchmark_id")
    assert m2.loc["SKY000002", "status"] == "member" and m2.loc["SKY000001", "status"] == "not_member"
    m05 = pd.read_csv(d / "membership_catnorth@0.5.csv.gz", dtype=str).set_index("benchmark_id")
    assert m05.loc["SKY000000", "status"] == "member" and m05.loc["SKY000002", "status"] == "not_member"
    assert len(m1) == 8 and m1.loc["SKY000003", "status"] == "not_member" and m1.loc["SKY000003", "agreement"] == "neither"
    assert pd.read_csv(d / "membership_catsouth.csv.gz", dtype=str).set_index("benchmark_id").loc["SKY000005", "status"] == "member"
    # Shu (DR2 id, positions only): no id reading
    shu = pd.read_csv(d / "membership_shu_c75.csv.gz", dtype=str)
    assert "agreement" not in shu.columns and shu.set_index("benchmark_id").loc["SKY000000", "status"] == "member"
    assert shu.set_index("benchmark_id").loc["SKY000004", "status"] == "not_member"  # 5.5" is outside every radius
    # the unscored sample: 1" only, the 6 desi objects
    dd = out / "membership_desi_external"
    assert sorted(p.name for p in dd.glob("membership_*.csv.gz")) == sorted(f"membership_{n}.csv.gz" for n in (*MC.VIZIER_LISTS, *MC.ZENODO_LISTS))
    md = pd.read_csv(dd / "membership_catnorth.csv.gz", dtype=str).set_index("benchmark_id")
    assert len(md) == 6 and md.loc["DESI000000", "status"] == "member"
    # every scored variant exists for every list
    names = sorted(p.name for p in d.glob("membership_*.csv.gz"))
    assert names == sorted(f"membership_{n}{t}.csv.gz" for n in (*MC.VIZIER_LISTS, *MC.ZENODO_LISTS) for t in ("", "@0.5", "@2"))
    # lists_info: rows, bytes, hashes
    info = pd.read_csv(out / "lists_info.csv", dtype={"md5": str}).set_index("list")
    assert set(info.index) == set(MC.VIZIER_LISTS) | set(MC.ZENODO_LISTS)
    assert info.loc["quaia", "rows"] == 5 and info.loc["quaia", "md5"] == hashlib.md5(w.files["quaia_G20.5.fits"][1]).hexdigest()  # noqa: S324
    assert info.loc["catnorth", "rows"] == 4  # the row far from every object is not in the cones
    # the original Zenodo files are not kept, only the slim copies in --work
    assert not list((tmp_path / "work").glob("*.fits")) and (tmp_path / "work" / "slim_shu_c75.csv").exists()
    assert not list(out.rglob("*.fits")) and not list(out.rglob("slim_*"))
    # the positions that were queried are written, sorted, with the sample name
    q = pd.read_csv(out / "positions_queried.csv.gz")
    assert len(q) == 14 and set(q["sample"]) == {"sdss_train", "desi_external"} and st["positions_sha256"] == MC.sha256_frame(MC.build_samples(w.sample_dirs, EXPECTED)[0])
    assert json.loads((out / "collect_info.json").read_text())["status"] == "ok"


def test_the_membership_tool_runs_as_its_own_process_with_the_same_command_line(tmp_path):
    """The default of ``run`` is a separate process of the locked tool.  One list, one radius: the process route gives the same table as the in-process route."""
    w = World(tmp_path)
    samples, _ = MC.build_samples(w.sample_dirs, EXPECTED)
    sample = samples[samples["sample"] == "sdss_train"][["benchmark_id", "ra", "dec"]].reset_index(drop=True)
    sample["gaia_source_id"] = pd.NA
    sample_csv = tmp_path / "sample.csv"
    sample.to_csv(sample_csv, index=False)
    lst = tmp_path / "list.csv"
    pd.DataFrame({"list_id": ["1"], "ra": [float(sample["ra"][0])], "dec": [float(sample["dec"][0])]}).to_csv(lst, index=False)
    manifest = w.sample_dirs["sdss_train"] / "manifest.csv"
    MC.run_membership(sample_csv, "sdss_train", manifest, lst, "x", False, 1.0, tmp_path / "proc")
    inprocess_membership(sample_csv, "sdss_train", manifest, lst, "x", False, 1.0, tmp_path / "inproc")
    a = pd.read_csv(tmp_path / "proc" / "membership_x.csv.gz", dtype=str)
    b = pd.read_csv(tmp_path / "inproc" / "membership_x.csv.gz", dtype=str)
    assert a.equals(b) and a["status"].tolist() == ["member"] + ["not_member"] * 7 and a["benchmark_id"].tolist() == sample["benchmark_id"].tolist()
    argv = MC.membership_argv(sample_csv, manifest, lst, "x", True, 0.5, tmp_path / "o")
    assert argv[argv.index("--allowed-splits") + 1] == "train" and "--sample-has-no-split" not in argv and argv[argv.index("--radius-arcsec") + 1] == "0.5"
    assert "--sample-has-no-split" in MC.membership_argv(sample_csv, None, lst, "x", False, 1.0, tmp_path / "o") and "--sample-id-col" not in MC.membership_argv(sample_csv, None, lst, "x", False, 1.0, tmp_path / "o")


def test_vizier_rows_keep_every_column_and_the_ids_as_exact_text(tmp_path):
    w = World(tmp_path)
    _run(w, tmp_path)
    rows = pd.read_csv(tmp_path / "out" / "vizier_rows" / "catnorth_rows.csv.gz", dtype=str)
    assert set(rows.columns) == {"Gaia", "Alt", "RA_ICRS", "DE_ICRS", "Gmag", "pQSO", "logfpm0"}  # every column of the answer, none dropped
    assert rows["Gaia"].tolist() == sorted(rows["Gaia"].tolist(), key=lambda s: (len(s), s)) and str(GID + 0) in set(rows["Gaia"])
    assert rows["Gaia"].is_unique
    globe = pd.read_csv(tmp_path / "out" / "vizier_rows" / "catglobe_rows.csv.gz", dtype=str, keep_default_na=False)
    assert {"GaiaDR3", "North", "South"} <= set(globe.columns)
    raw = pd.read_csv(tmp_path / "out" / "vizier_rows" / "catnorth_rows.csv.gz", dtype=str, keep_default_na=False)
    assert not (raw == "nan").any().any() and (raw["Gmag"] == "").sum() == 1  # an empty value is empty text, not the word "nan" (the cache gives the same on a resume)


def test_a_missing_value_is_empty_text_and_big_ids_stay_exact_whatever_the_pandas_version():
    df = pd.DataFrame({"id": np.array([4_000_000_000_000_000_001, 2], dtype=np.int64), "x": [1.5, np.nan], "s": ["a", None]})
    out = MC.blank_text(df)
    assert out["id"].tolist() == ["4000000000000000001", "2"] and out["x"].tolist() == ["1.5", ""] and out["s"].tolist() == ["a", ""]
    assert not out.isna().any().any()  # no missing cell left: the cache file and the table in memory read the same


# ---- CatNorth by its authors' definition ---------------------------------------------------------------------------------------------------------------------------------------
def _cut_config(world, **edit):
    cfg = json.loads(json.dumps(world.config))
    cfg["vizier"]["catnorth"]["author_cut"] = {**CUT, **edit}
    return cfg


def test_author_cut_mask_follows_the_definition_cell_by_cell():
    rows = pd.DataFrame({"pQSO": ["0.99", "0.95", "0.9500001", "", "abc", "0.99", "0.99", "0.99", "0.99", "0.99", "0.99"], "logfpm0": ["-3", "-3", "-3", "-3", "-3", "-4", "-4.0000001", "", "99", "-4.0001", "100"]})
    mask, info = MC.author_cut_mask(rows, CUT)
    # p strictly above 0.95 (0.95 is out, 0.9500001 is in); f at -4 is in, below it is out (-4.0001, -4.0000001); 99 is in and so is a value above 99 (no upper bound; only f == 99 is counted as such);
    # an empty or non-number cell is not a pass
    assert mask.tolist() == [True, False, True, False, False, True, False, False, True, False, True]
    assert info["rows"] == 11 and info["pass"] == 5 and info["fail"] == 6 and info["p_missing"] == 2 and info["f_missing"] == 1
    assert info["pass_p_only"] == 8 and info["pass_f_only"] == 8 and info["p_min"] == 0.95 and info["f_min"] == -4.0 and info["p_op"] == ">" and info["f_op"] == ">="
    assert (info["p_le_min"], info["p_eq_min"], info["f_lt_min"], info["f_eq_min"], info["f_eq_99"]) == (1, 1, 2, 1, 1)  # what the cut removed, in the numbers ADDENDUM 1 fixed


def test_the_author_cut_is_accepted_only_for_catnorth_with_the_pre_registered_thresholds_and_operators(tmp_path):
    w = World(tmp_path)
    assert MC.load_config(_write_config(tmp_path / "ok.json", _cut_config(w)))["vizier"]["catnorth"]["author_cut"] == CUT
    bad = [(lambda c: c["vizier"]["catsouth"].update(author_cut=CUT), "only catnorth has it"),
           (lambda c: c["vizier"]["catnorth"]["author_cut"].update(p_min=0.9), "p_min must be 0.95"),
           (lambda c: c["vizier"]["catnorth"]["author_cut"].update(f_min=-5), "f_min must be -4.0"),
           (lambda c: c["vizier"]["catnorth"]["author_cut"].update(f_min=True), "f_min must be"),
           (lambda c: c["vizier"]["catnorth"]["author_cut"].update(p_op=">="), "p_op must be '>'"),  # the strict operator is part of the definition
           (lambda c: c["vizier"]["catnorth"]["author_cut"].update(f_op=">"), "f_op must be '>='"),
           (lambda c: c["vizier"]["catnorth"]["author_cut"].update(f_op="\u2265"), "f_op must be '>='"),
           (lambda c: c["vizier"]["catnorth"]["author_cut"].pop("p_op"), "must hold exactly"),
           (lambda c: c["vizier"]["catnorth"]["author_cut"].pop("f_col"), "must hold exactly"),
           (lambda c: c["vizier"]["catnorth"]["author_cut"].update(extra=1), "must hold exactly"),
           (lambda c: c["vizier"]["catnorth"]["author_cut"].update(f_col="pQSO"), "same column"),
           (lambda c: c["vizier"]["catnorth"]["author_cut"].update(p_col=""), "p_col must be a column name"),
           (lambda c: c["vizier"]["catnorth"].update(author_cut=[1, 2]), "must hold exactly"),
           (lambda c: c["vizier"]["catnorth"].update(catnorth_cut_reading=CUT), "only catglobe has it"),
           (lambda c: c["vizier"]["catsouth"].update(north_link_col="North"), "only CatGlobe has the link"),
           (lambda c: c["vizier"]["catglobe"].update(north_link_col=""), "must be a column name"),
           (lambda c: c["vizier"]["catglobe"].update(catnorth_cut_reading={**CUT, "f_min": -3}), "catnorth_cut_reading.f_min must be -4.0")]
    for edit, needle in bad:
        cfg = _cut_config(w)
        edit(cfg)
        with pytest.raises(ValueError, match=needle):
            MC.load_config(_write_config(tmp_path / "bad.json", cfg))


def test_with_the_cut_catnorth_is_the_authors_definition_and_the_all_rows_reading_stays_beside_it(tmp_path):
    w = World(tmp_path)
    st = _run(w, tmp_path, membership=True, config=_cut_config(w))
    assert st["status"] == "ok"
    cut = st["lists"]["catnorth"]["author_cut"]
    assert (cut["rows"], cut["pass"], cut["fail"], cut["p_missing"], cut["f_missing"], cut["pass_p_only"], cut["pass_f_only"]) == (4, 2, 2, 0, 1, 3, 3)
    assert (cut["p_le_min"], cut["p_eq_min"], cut["f_lt_min"], cut["f_eq_min"], cut["f_eq_99"]) == (1, 1, 0, 1, 0)  # GID+2 sits on p = 0.95; GID+1 on f = -4; GID+100 has no f
    assert "author_cut" not in st["lists"]["catsouth"] and "author_cut" not in st["lists"]["catglobe"]
    out = tmp_path / "out"
    info = pd.read_csv(out / "lists_info.csv").set_index("list")
    assert info.loc["catnorth", "rows"] == 4 and info.loc["catnorth", "rows_used"] == 2 and "author definition" in info.loc["catnorth", "source"] and info.loc["catsouth", "rows_used"] == info.loc["catsouth", "rows"]
    assert (out / "vizier_rows" / "catnorth_rows.csv.gz").exists() and len(pd.read_csv(out / "vizier_rows" / "catnorth_rows.csv.gz")) == 4  # the file keeps every row
    train, desi = out / "membership_sdss_train", out / "membership_desi_external"
    cutm = pd.read_csv(train / "membership_catnorth@2.csv.gz", dtype=str).set_index("benchmark_id")
    allm = pd.read_csv(train / "membership_catnorth_allrows@2.csv.gz", dtype=str).set_index("benchmark_id")
    assert cutm.loc["SKY000000", "status"] == "member"
    assert cutm.loc["SKY000001", "agreement"] == "id_only" and allm.loc["SKY000001", "agreement"] == "id_only"  # its row (3 arcsec away, on the f boundary) passes the cut: the id reading still finds it
    assert cutm.loc["SKY000002", "status"] == "not_member" and cutm.loc["SKY000002", "agreement"] == "neither"  # the row 1.5 arcsec away is on the p boundary: in the table, not by the definition
    assert allm.loc["SKY000002", "status"] == "member" and allm.loc["SKY000002", "agreement"] == "position_and_id"
    assert pd.read_csv(desi / "membership_catnorth.csv.gz", dtype=str).set_index("benchmark_id").loc["DESI000000", "status"] == "not_member"  # its row has no f
    assert pd.read_csv(desi / "membership_catnorth_allrows.csv.gz", dtype=str).set_index("benchmark_id").loc["DESI000000", "status"] == "member"
    assert not list(out.rglob("membership_catsouth_allrows*")) and not list(out.rglob("membership_catglobe_allrows*"))


def test_without_the_cut_there_is_no_all_rows_table_and_catnorth_keeps_every_row(tmp_path):
    w = World(tmp_path)
    st = _run(w, tmp_path, membership=True)
    assert "author_cut" not in st["lists"]["catnorth"] and not list((tmp_path / "out").rglob("*_allrows*"))
    info = pd.read_csv(tmp_path / "out" / "lists_info.csv").set_index("list")
    assert (info["rows"] == info["rows_used"]).all()


def test_a_column_named_for_the_cut_that_the_answer_does_not_have_stops_the_run(tmp_path):
    w = World(tmp_path)
    with pytest.raises(ValueError, match="no column.*nope"):
        _run(w, tmp_path, config=_cut_config(w, p_col="nope"))
    assert len(w.block_calls) == 1  # it stops at the first answer: the other blocks are not asked on a config that cannot work


def test_a_cut_on_a_resumed_run_checks_the_cached_rows_too(tmp_path):
    w = World(tmp_path)
    _run(w, tmp_path)  # a first run without the cut fills the cache
    w2 = World(tmp_path / "w2")
    with pytest.raises(ValueError, match="no column.*nope"):
        _run(w2, tmp_path, config=_cut_config(w2, p_col="nope"), resume=True)
    st = _run(w2, tmp_path, config=_cut_config(w2), resume=True)
    assert st["lists"]["catnorth"]["author_cut"]["pass"] == 2  # the cached answer holds both columns


def test_a_cut_with_no_rows_at_all_gives_empty_counts_and_does_not_fail(tmp_path):
    w = World(tmp_path)
    w.block_fn_real = w.block_fn

    def empty(table, ra, dec, radius):
        w.counter.n += 1
        return pd.DataFrame()

    st = MC.run(_cut_config(w), tmp_path / "out", tmp_path / "work", get=w.get, block_fn=empty, sample_dirs=w.sample_dirs, expected=EXPECTED, counter=w.counter, sleep=lambda s: None, wait=0.0, membership_fn=_no_membership)
    cut = st["lists"]["catnorth"]["author_cut"]
    assert st["status"] == "ok" and (cut["rows"], cut["pass"], cut["fail"]) == (0, 0, 0)
    assert (cut["p_col"], cut["p_min"], cut["f_col"], cut["f_min"]) == ("pQSO", 0.95, "logfpm0", -4.0)  # the record says which definition was applied even when no row came back


# ---- what an answer may not be: an inexact id, an RA/Dec that is not a number, a missing link column -------------------------------------------------------------------------------
def _as_float_id(which):
    def edit(name, frame):
        if name == which and len(frame):
            frame[ID_COL[name]] = frame[ID_COL[name]].astype(float)  # the plain form of a multi-target request did this in 2.62.20: a 19-digit id comes back as 2.6794765122394435e+18
        return frame

    return edit


@pytest.mark.parametrize("which", ["catnorth", "catsouth", "catglobe"])
def test_an_id_column_that_came_as_float_fails_the_block_whatever_the_name_of_the_column(tmp_path, which):
    w = World(tmp_path, answer_edit=_as_float_id(which))
    st = _run(w, tmp_path, membership=True)
    assert st["status"] == "incomplete" and st["missing"] and st["missing"][0].startswith(which)  # that list is incomplete, nothing replaces it
    recs = [r for r in st["lists"][which]["block_records"] if r["status"] == "missing"]
    assert recs and all(len(r["attempts"]) == 2 and all(a["error"] and ID_COL[which] in a["error"] and "lost digits" in a["error"] for a in r["attempts"]) for r in recs)  # asked once more, then missing
    out = tmp_path / "out"
    assert not (out / "vizier_rows" / f"{which}_rows.csv.gz").exists() and not list(out.rglob(f"membership_{which}*"))
    for other in set(ID_COL) - {which}:  # the other lists are complete
        assert (out / "vizier_rows" / f"{other}_rows.csv.gz").exists()
    assert not list((out / "vizier_cache" / which).glob("*.json")) or all(json.loads(m.read_text())["rows"] == 0 for m in (out / "vizier_cache" / which).glob("*.json"))  # an answer that was refused is not cached


def test_an_id_that_is_float_text_in_a_cached_block_stops_a_resumed_run(tmp_path):
    w = World(tmp_path)
    _run(w, tmp_path)
    cache = next(p for p in sorted((tmp_path / "out" / "vizier_cache" / "catnorth").glob("*.csv.gz")))
    t = pd.read_csv(cache, dtype=str, keep_default_na=False)
    t.loc[0, "Gaia"] = "4e+18"  # what a float written as text looks like
    t.to_csv(cache, index=False)
    w2 = World(tmp_path / "w2")
    with pytest.raises(ValueError, match="Gaia.*not plain integers"):
        _run(w2, tmp_path, resume=True)


def test_an_ra_that_is_not_a_number_in_a_cached_block_stops_a_resumed_run(tmp_path):
    w = World(tmp_path)
    _run(w, tmp_path)
    cache = next(p for p in sorted((tmp_path / "out" / "vizier_cache" / "catnorth").glob("*.csv.gz")))
    t = pd.read_csv(cache, dtype=str, keep_default_na=False)
    t.loc[0, "RA_ICRS"] = "12:30:00"
    t.to_csv(cache, index=False)
    w2 = World(tmp_path / "w2")
    with pytest.raises(ValueError, match="RA_ICRS.*neither empty nor a number"):
        _run(w2, tmp_path, resume=True)


def _bad_position(which, column, value, row=0):
    def edit(name, frame):
        if name == which and len(frame):
            frame[column] = frame[column].astype(object)
            frame.loc[frame.index[row], column] = value
        return frame

    return edit


@pytest.mark.parametrize("column,value", [("RA_ICRS", "12:30:00"), ("DE_ICRS", "n/a"), ("RA_ICRS", "1,5")])
def test_an_ra_or_dec_that_is_not_a_number_fails_the_block_instead_of_becoming_a_silent_nan(tmp_path, column, value):
    w = World(tmp_path, answer_edit=_bad_position("catsouth", column, value))
    st = _run(w, tmp_path, membership=True)
    assert st["status"] == "incomplete" and any(m.startswith("catsouth") for m in st["missing"])
    errs = [a["error"] for r in st["lists"]["catsouth"]["block_records"] for a in r["attempts"] if a["error"]]
    assert errs and all(column in e and "neither empty nor a number" in e for e in errs)
    assert not (tmp_path / "out" / "vizier_rows" / "catsouth_rows.csv.gz").exists()


def test_an_empty_ra_or_dec_is_a_row_without_position_not_an_error(tmp_path):
    w = World(tmp_path, answer_edit=_bad_position("catsouth", "DE_ICRS", np.nan))
    st = _run(w, tmp_path, membership=True)
    assert st["status"] == "ok"
    rows = pd.read_csv(tmp_path / "out" / "vizier_rows" / "catsouth_rows.csv.gz", dtype=str, keep_default_na=False)
    assert (rows["DE_ICRS"] == "").sum() == 1  # kept as a row; it has no position and can match nobody


def test_check_list_ids_refuses_float_text_and_counts_the_rows_without_an_id():
    spec = {"id": "Gaia"}
    assert MC.check_list_ids(pd.DataFrame({"Gaia": ["4000000000000000001", "", "7", "-3"]}), spec, "t") == 1
    for bad in ("2.6794765122394435e+18", "456082951227074560.0", "12a", "nan", "1 2"):
        with pytest.raises(MC.int_keys.InexactKeyError, match="not plain integers"):
            MC.check_list_ids(pd.DataFrame({"Gaia": ["5", bad]}), spec, "t")


def test_a_row_without_an_id_stays_a_row_with_a_position_and_is_counted(tmp_path):
    def edit(name, frame):
        if name == "catnorth" and len(frame):
            frame["Gaia"] = frame["Gaia"].astype(object)
            frame.loc[frame.index[-1], "Gaia"] = None  # a row with a position and no id
        return frame

    w = World(tmp_path, answer_edit=edit)
    st = _run(w, tmp_path, membership=True)
    assert st["status"] == "ok" and st["lists"]["catnorth"]["rows_without_id"] >= 1 and st["lists"]["catsouth"]["rows_without_id"] == 0


def _blank_id_rows(extra_rows):
    """An answer edit that adds rows without an id (and with the given positions) to every CatNorth block."""
    def edit(name, frame):
        if name != "catnorth" or not len(frame):
            return frame
        frame = frame.copy()
        frame["Gaia"] = frame["Gaia"].astype(object)
        add = []
        for ra, dec in extra_rows:
            row = frame.iloc[[-1]].copy()
            row["Gaia"], row["RA_ICRS"], row["DE_ICRS"] = None, ra, dec
            add.append(row)
        return pd.concat([frame, *add], ignore_index=True)

    return edit


def test_rows_without_an_id_are_one_row_only_when_their_position_is_the_same(tmp_path):
    w = World(tmp_path, answer_edit=_blank_id_rows([(200.5, 50.5), (201.5, 51.5), (200.5, 50.5)]))  # the third repeats the first: one row inside the cones of several blocks
    st = _run(w, tmp_path, membership=True)
    assert st["status"] == "ok" and st["lists"]["catnorth"]["rows_without_id"] == 2  # not 1: two rows without an id are not one row because both have the empty id
    rows = pd.read_csv(tmp_path / "out" / "vizier_rows" / "catnorth_rows.csv.gz", dtype=str, keep_default_na=False)
    assert (rows["Gaia"] == "").sum() == 2 and sorted(rows.loc[rows["Gaia"] == "", "RA_ICRS"]) == ["200.5", "201.5"]
    assert rows["Gaia"][rows["Gaia"] != ""].is_unique


def test_the_order_of_the_rows_without_an_id_does_not_depend_on_the_order_they_came_in(tmp_path):
    a = _run(World(tmp_path / "a", answer_edit=_blank_id_rows([(200.5, 50.5), (201.5, 51.5)])), tmp_path / "ra", membership=True)
    b = _run(World(tmp_path / "b", answer_edit=_blank_id_rows([(201.5, 51.5), (200.5, 50.5)])), tmp_path / "rb", membership=True)
    assert a["status"] == b["status"] == "ok"
    ra = pd.read_csv(tmp_path / "ra" / "out" / "vizier_rows" / "catnorth_rows.csv.gz", dtype=str, keep_default_na=False)
    rb = pd.read_csv(tmp_path / "rb" / "out" / "vizier_rows" / "catnorth_rows.csv.gz", dtype=str, keep_default_na=False)
    assert ra.equals(rb)


def test_the_link_column_to_catnorth_must_be_in_the_catglobe_answer(tmp_path):
    w = World(tmp_path, answer_edit=lambda name, frame: frame.drop(columns=["North"]) if name == "catglobe" and len(frame) else frame)
    with pytest.raises(ValueError, match=r"no column\(s\) \['North'\]"):
        _run(w, tmp_path)


def test_the_catnorth_definition_read_on_the_catglobe_columns_is_a_separate_description_made_at_one_arcsecond(tmp_path):
    w = World(tmp_path)
    cfg = _cut_config(w)
    cfg["vizier"]["catglobe"]["catnorth_cut_reading"] = dict(CUT)
    st = _run(w, tmp_path, membership=True, config=cfg)
    assert st["status"] == "ok"
    rd = st["lists"]["catglobe"]["catnorth_cut_reading"]
    assert (rd["rows"], rd["pass"], rd["fail"], rd["f_missing"], rd["f_eq_min"], rd["p_eq_min"]) == (4, 2, 2, 1, 1, 1) and "author_cut" not in st["lists"]["catglobe"]
    out = tmp_path / "out"
    train, desi = out / "membership_sdss_train", out / "membership_desi_external"
    assert (train / "membership_catglobe_catnorthcut.csv.gz").exists() and (desi / "membership_catglobe_catnorthcut.csv.gz").exists()
    assert not list(out.rglob("membership_catglobe_catnorthcut@*"))  # one arcsec only: a description, not a scored list
    assert (train / "membership_catglobe@0.5.csv.gz").exists() and (train / "membership_catglobe@2.csv.gz").exists()  # CatGlobe itself ("row present") has its variants
    reading = pd.read_csv(train / "membership_catglobe_catnorthcut.csv.gz", dtype=str).set_index("benchmark_id")["status"]
    assert reading["SKY000000"] == "member"  # its row passes the definition on the CatGlobe columns
    presence = pd.read_csv(desi / "membership_catglobe.csv.gz", dtype=str).set_index("benchmark_id")["status"]
    cutread = pd.read_csv(desi / "membership_catglobe_catnorthcut.csv.gz", dtype=str).set_index("benchmark_id")["status"]
    assert presence["DESI000000"] == "member" and cutread["DESI000000"] == "not_member"  # the row has no f: present, but not by the definition
    assert not (out / "membership_sdss_train" / "membership_catsouth_catnorthcut.csv.gz").exists()


def test_the_cut_comes_first_a_nearer_row_that_failed_it_does_not_hide_a_row_that_passed(tmp_path):
    """Object 3 has two rows of CatNorth inside 1 arcsec: the nearer one (0.2 arcsec) fails the cut, the farther one (0.8 arcsec) passes."""
    pos = _sky_positions()[3]

    def edit(name, frame):
        if name != "catnorth":
            return frame
        near = World._row(name, GID + 501, *_offset(*pos, 0.2), gmag=20.0, pqso=0.5, logf=-3.0)
        far = World._row(name, GID + 502, *_offset(*pos, 0.8), gmag=20.0, pqso=0.99, logf=-3.0)
        return pd.concat([frame, pd.DataFrame([near, far])], ignore_index=True)

    w = World(tmp_path, answer_edit=edit)
    st = _run(w, tmp_path, membership=True, config=_cut_config(w))
    assert st["status"] == "ok"
    train = tmp_path / "out" / "membership_sdss_train"
    cutm = pd.read_csv(train / "membership_catnorth.csv.gz", dtype=str).set_index("benchmark_id")
    allm = pd.read_csv(train / "membership_catnorth_allrows.csv.gz", dtype=str).set_index("benchmark_id")
    assert cutm.loc["SKY000003", "status"] == "member" and float(cutm.loc["SKY000003", "sep_arcsec"]) == pytest.approx(0.8, abs=1e-3) and int(cutm.loc["SKY000003", "n_within"]) == 1  # the row that passed, 0.8 arcsec away, is the only one the list has
    assert allm.loc["SKY000003", "status"] == "member" and float(allm.loc["SKY000003", "sep_arcsec"]) == pytest.approx(0.2, abs=1e-3) and int(allm.loc["SKY000003", "n_within"]) == 2  # the table-rows reading finds the nearer row, both are inside


def test_the_committed_config_of_addendum_1_loads_and_holds_the_values_the_addendum_names():
    """``m2_list_columns_v1.json`` is what the collection is run with: a typo in it must fail here, not on the runner."""
    cfg = MC.load_config(Path(MC.HERE) / "m2_list_columns_v1.json")
    v, z = cfg["vizier"], cfg["zenodo"]
    assert (cfg["query_radius_arcsec"], cfg["batch_positions"], cfg["request_cap"]) == (5.0, 250, 200)
    assert (v["catnorth"]["table"], v["catnorth"]["id"]) == ("J/ApJS/271/54/table4", "Gaia")
    assert (v["catsouth"]["table"], v["catsouth"]["id"]) == ("J/ApJS/279/54/table3", "GaiaDR3")
    assert (v["catglobe"]["table"], v["catglobe"]["id"], v["catglobe"]["north_link_col"]) == ("J/ApJS/279/54/table4", "GaiaDR3", "North")
    assert all(v[n]["ra"] == "RA_ICRS" and v[n]["dec"] == "DE_ICRS" for n in v)
    pre = {"p_col": "pQSO", "p_op": ">", "p_min": 0.95, "f_col": "logfpm0", "f_op": ">=", "f_min": -4}
    assert v["catnorth"]["author_cut"] == pre and v["catglobe"]["catnorth_cut_reading"] == pre and "author_cut" not in v["catsouth"]  # the operators are written out as text
    assert (z["quaia"]["record"], z["quaia"]["file"], z["quaia"]["id"], z["quaia"]["size"]) == ("10403370", "quaia_G20.5.fits", "source_id", 171020160)
    assert (z["quaia_g20"]["file"], z["quaia_g20"]["size"]) == ("quaia_G20.0.fits", 99786240)
    assert (z["shu_c75"]["record"], z["shu_c75"]["id"], z["shu_c75"]["ra"], z["shu_c75"]["dec"], z["shu_c75"]["size"]) == ("6837642", None, "RA", "DEC", 716443200)  # DR2 ids are not compared with DR3
    assert sum(z[n]["size"] for n in z) == 987_249_600 < 1_500_000_000  # the total the ADDENDUM states, under the 1.5 GB limit
    assert [z[n]["md5"] for n in ("quaia", "quaia_g20", "shu_c75")] == ["98659ac4bd8a09da2c4ce653690d53df", "72531bc67bde1b08a69d5aeae03fb26e", "ce373f31c0400f7b916392c0345ea438"]


# ---- the failure rule, the cap, the resume -----------------------------------------------------------------------------------------------------------------------------------
def _fail_block_with(first_ra, times):
    return (lambda ra, dec: abs(float(ra[0]) - first_ra) < 1e-9, times)


def test_a_block_that_fails_once_is_asked_one_more_time(tmp_path):
    w = World(tmp_path, fail_blocks={"catsouth": _fail_block_with(_sky_positions()[0][0], 1)})  # attempt 1 of the block that starts at SKY000000's position fails
    st = _run(w, tmp_path)
    assert st["status"] == "ok"
    blk = st["lists"]["catsouth"]["block_records"][2]  # sorted ids: 6 DESI objects first, so block 2 starts at SKY000000
    assert [a["error"] is None for a in blk["attempts"]] == [False, True] and "simulated outage" in blk["attempts"][0]["error"]
    assert st["requests"] == 15 + 1 + 5  # one extra attempt


def test_a_block_that_fails_twice_is_missing_and_nothing_replaces_it(tmp_path):
    w = World(tmp_path, fail_blocks={"catsouth": _fail_block_with(_sky_positions()[0][0], 2)})
    st = _run(w, tmp_path, membership=True)
    assert st["status"] == "incomplete" and any(m.startswith("catsouth: blocks [2]") for m in st["missing"])
    assert st["lists"]["catsouth"]["missing_blocks"] == [2] and st["lists"]["catsouth"]["blocks_ok"] == 4
    out = tmp_path / "out"
    assert not (out / "vizier_rows" / "catsouth_rows.csv.gz").exists() and not list(out.rglob("membership_catsouth*"))  # an incomplete list gets no membership
    assert (out / "membership_sdss_train" / "membership_catnorth.csv.gz").exists() and (out / "membership_sdss_train" / "membership_quaia.csv.gz").exists()  # the others go on
    assert "catsouth" not in set(pd.read_csv(out / "lists_info.csv")["list"])


def test_the_wait_comes_between_the_two_attempts_and_nowhere_else(tmp_path):
    first = _sky_positions()[0][0]
    slept = []
    w = World(tmp_path / "a", fail_blocks={"catsouth": _fail_block_with(first, 1), "catglobe": _fail_block_with(first, 2)})
    _run(w, tmp_path / "a", sleep=slept.append, wait=7.0)
    assert slept == [7.0, 7.0]  # once after the first failed attempt of each of the two blocks; none after a second failure, none after a success
    slept2 = []
    w2 = World(tmp_path / "b", fail_blocks={"catnorth": (lambda ra, dec: True, 99)})
    cfg = json.loads(json.dumps(w2.config))
    cfg["request_cap"] = 1  # the first failed attempt uses the last request: nothing more is asked and nothing is waited for
    st = _run(w2, tmp_path / "b", config=cfg, sleep=slept2.append, wait=7.0)
    assert slept2 == [] and w2.counter.n == 1 and st["status"] == "incomplete"


@pytest.mark.parametrize("what", ["radius", "batch", "table", "id", "positions"])
def test_every_part_of_the_question_is_part_of_the_cache_key(tmp_path, what):
    w1 = World(tmp_path / "a")
    _run(w1, tmp_path / "a")
    cfg = json.loads(json.dumps(w1.config))
    w2 = World(tmp_path / "b")
    n_blocks = 5
    if what == "radius":
        cfg["query_radius_arcsec"] = 6.0
    elif what == "batch":
        cfg["batch_positions"] = 4
        n_blocks = 4
    elif what == "table":
        cfg["vizier"]["catnorth"]["table"] = "T/north2"
    elif what == "id":
        cfg["vizier"]["catnorth"]["id"] = "Alt"
    else:
        truth = pd.read_csv(w2.sample_dirs["sdss_train"] / "truth.csv")
        truth.loc[truth["benchmark_id"] == "SKY000003", "ra"] += 0.5  # another position, same count
        truth.to_csv(w2.sample_dirs["sdss_train"] / "truth.csv", index=False)
    # same output folder as the first run: its cached blocks are there
    MC.run(cfg, tmp_path / "a" / "out", tmp_path / "w2", get=w2.get, block_fn=w2.block_fn, sample_dirs=w2.sample_dirs, expected=EXPECTED, counter=w2.counter, sleep=lambda s: None, wait=0.0, membership_fn=_no_membership, resume=True)
    assert len([c for c in w2.block_calls if c[0] == "catnorth"]) == n_blocks  # nothing of the old answers was taken over for this list


def test_a_row_in_several_blocks_is_one_row_and_the_ids_are_in_numeric_order(tmp_path):
    w = World(tmp_path, dup_row=True)
    _run(w, tmp_path)
    ids = pd.read_csv(tmp_path / "out" / "vizier_rows" / "catnorth_rows.csv.gz", dtype=str)["Gaia"].tolist()
    assert ids == ["5"] + [str(GID + k) for k in (0, 1, 2, 100, 900)]  # five blocks all returned rows 5 and GID+900: one row each; numeric order of the text ids (short first)


def test_the_request_cap_stops_before_the_next_request(tmp_path):
    w = World(tmp_path)
    cfg = json.loads(json.dumps(w.config))
    cfg["request_cap"] = 7
    st = _run(w, tmp_path, membership=True, config=cfg)
    assert st["status"] == "incomplete" and w.counter.n == 7  # exactly the cap, never one more
    assert st["lists"]["catnorth"]["blocks_ok"] == 5  # five blocks of catnorth use five requests, two of catsouth the other two
    assert st["lists"]["catsouth"]["blocks_ok"] == 2 and st["lists"]["catsouth"]["missing_blocks"] == [2, 3, 4]
    assert any("request cap" in (a.get("error") or "") for rec in st["lists"]["catsouth"]["block_records"] for a in rec["attempts"])
    assert any(m.startswith("quaia") for m in st["missing"]) and not list((tmp_path / "out").rglob("membership_quaia.csv.gz"))
    assert (tmp_path / "out" / "membership_sdss_train" / "membership_catnorth.csv.gz").exists() and not list((tmp_path / "out").rglob("membership_catsouth*"))


def test_a_second_run_without_resume_asks_everything_again(tmp_path):
    w = World(tmp_path / "a")
    _run(w, tmp_path / "a")
    w2 = World(tmp_path / "b")
    MC.run(w.config, tmp_path / "a" / "out", tmp_path / "w2", get=w2.get, block_fn=w2.block_fn, sample_dirs=w2.sample_dirs, expected=EXPECTED, counter=w2.counter, sleep=lambda s: None, wait=0.0, membership_fn=_no_membership)
    assert len(w2.block_calls) == 15  # the cache is read only when asked for


def test_the_cap_can_be_reached_inside_the_zenodo_part(tmp_path):
    w = World(tmp_path)
    cfg = json.loads(json.dumps(w.config))
    cfg["request_cap"] = 16  # 15 VizieR blocks, then the Quaia record is the 16th request: the file downloads would be the 17th
    st = _run(w, tmp_path, config=cfg)
    assert w.counter.n == 16 and st["status"] == "incomplete"
    assert all("request cap" in st["lists"][n]["error"] for n in MC.ZENODO_LISTS) and not list((tmp_path / "work").glob("*.fits"))


def test_requests_used_before_count_against_the_cap(tmp_path):
    w = World(tmp_path)
    cfg = json.loads(json.dumps(w.config))
    cfg["request_cap"] = 30
    st = _run(w, tmp_path, config=cfg, requests_before=26)  # the test queries used 26: four requests are left
    assert w.counter.n == 4 and st["requests_total"] == 30 and st["status"] == "incomplete"


def test_nothing_is_asked_when_the_cap_is_already_used(tmp_path):
    w = World(tmp_path)
    st = _run(w, tmp_path, requests_before=200)
    assert w.counter.n == 0 and w.block_calls == [] and w.http_calls == [] and st["status"] == "incomplete" and len(st["missing"]) == 6


def test_a_resumed_run_takes_over_finished_blocks_and_asks_only_the_missing_one(tmp_path):
    w1 = World(tmp_path / "a", fail_blocks={"catsouth": _fail_block_with(_sky_positions()[0][0], 2)})
    cfg = w1.config
    st1 = MC.run(cfg, tmp_path / "out", tmp_path / "work1", get=w1.get, block_fn=w1.block_fn, sample_dirs=w1.sample_dirs, expected=EXPECTED, counter=w1.counter, sleep=lambda s: None, wait=0.0, membership_fn=_no_membership)
    assert st1["status"] == "incomplete"
    w2 = World(tmp_path / "b")
    st2 = MC.run(cfg, tmp_path / "out", tmp_path / "work2", get=w2.get, block_fn=w2.block_fn, sample_dirs=w2.sample_dirs, expected=EXPECTED, counter=w2.counter, sleep=lambda s: None, wait=0.0, membership_fn=inprocess_membership, resume=True)
    assert st2["status"] == "ok"
    assert [c[0] for c in w2.block_calls] == ["catsouth"] and len(w2.block_calls[0][1]) == 3  # only the missing block was asked again
    recs = st2["lists"]["catnorth"]["block_records"]
    assert all(r.get("reused") for r in recs)
    assert (tmp_path / "out" / "membership_sdss_train" / "membership_catsouth.csv.gz").exists()


def test_a_resume_with_other_positions_or_config_does_not_take_blocks_over(tmp_path):
    w = World(tmp_path / "a")
    MC.run(w.config, tmp_path / "out", tmp_path / "w1", get=w.get, block_fn=w.block_fn, sample_dirs=w.sample_dirs, expected=EXPECTED, counter=w.counter, sleep=lambda s: None, wait=0.0, membership_fn=_no_membership)
    cfg2 = json.loads(json.dumps(w.config))
    cfg2["query_radius_arcsec"] = 6.0  # another radius: the cached answers are not the answers to this question
    w2 = World(tmp_path / "b")
    MC.run(cfg2, tmp_path / "out", tmp_path / "w2", get=w2.get, block_fn=w2.block_fn, sample_dirs=w2.sample_dirs, expected=EXPECTED, counter=w2.counter, sleep=lambda s: None, wait=0.0, membership_fn=_no_membership, resume=True)
    assert len([c for c in w2.block_calls]) == 15 and all(c[2] == 6.0 for c in w2.block_calls)


def test_a_cached_block_with_rows_and_one_without_both_come_back(tmp_path):
    w = World(tmp_path / "a")
    st = MC.run(w.config, tmp_path / "out", tmp_path / "w1", get=w.get, block_fn=w.block_fn, sample_dirs=w.sample_dirs, expected=EXPECTED, counter=w.counter, sleep=lambda s: None, wait=0.0, membership_fn=_no_membership)
    rows_before = pd.read_csv(tmp_path / "out" / "vizier_rows" / "catnorth_rows.csv.gz", dtype=str)
    w2 = World(tmp_path / "b")
    MC.run(w.config, tmp_path / "out", tmp_path / "w2", get=w2.get, block_fn=w2.block_fn, sample_dirs=w2.sample_dirs, expected=EXPECTED, counter=w2.counter, sleep=lambda s: None, wait=0.0, membership_fn=_no_membership, resume=True)
    assert w2.block_calls == []  # everything was cached
    pd.testing.assert_frame_equal(rows_before, pd.read_csv(tmp_path / "out" / "vizier_rows" / "catnorth_rows.csv.gz", dtype=str))
    assert st["status"] == "ok"


# ---- Zenodo -------------------------------------------------------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("kw,needle", [({"bad_md5": ("quaia_g20",)}, "md5"), ({"wrong_size": ("shu_c75",)}, "changed since the test queries"), ({"float_id": ("quaia",)}, "not an integer"), ({"truncated": ("quaia",)}, "downloaded")])
def test_a_zenodo_file_that_does_not_match_is_missing_not_adapted(tmp_path, kw, needle):
    w = World(tmp_path, **kw)
    st = _run(w, tmp_path, membership=True)
    bad = {"bad_md5": "quaia_g20", "wrong_size": "shu_c75", "float_id": "quaia", "truncated": "quaia"}[next(iter(kw))]
    assert st["status"] == "incomplete" and st["lists"][bad]["status"] == "missing" and needle in st["lists"][bad]["error"]
    assert not list((tmp_path / "out").rglob(f"membership_{bad}.csv.gz")) and not list((tmp_path / "out").rglob(f"membership_{bad}@*.csv.gz"))  # exact names: quaia_g20 is another list
    assert (tmp_path / "out" / "membership_sdss_train" / "membership_catnorth.csv.gz").exists()


def test_the_md5_of_the_config_may_carry_the_prefix_the_test_queries_wrote(tmp_path):
    """The test-query result tables write the checksum as ``md5:<hex>`` (the Zenodo record's own form); the config is made from them, so both forms must be accepted -- and a wrong one must still stop."""
    w = World(tmp_path)
    cfg = json.loads(json.dumps(w.config))
    for spec in cfg["zenodo"].values():
        spec["md5"] = "md5:" + spec["md5"]
    st = _run(w, tmp_path, config=cfg)
    assert st["status"] == "ok" and all(st["lists"][n]["status"] == "ok" for n in MC.ZENODO_LISTS)
    cfg["zenodo"]["quaia"]["md5"] = "md5:" + "1" * 32
    st = _run(World(tmp_path / "again"), tmp_path / "again2", config=cfg)
    assert st["lists"]["quaia"]["status"] == "missing" and "md5" in st["lists"]["quaia"]["error"]


def test_a_zenodo_download_of_another_size_is_refused_even_when_its_md5_is_the_one_of_the_config(tmp_path):
    """Size and md5 are two checks.  Here the stream stops 10 bytes early and the md5 of the config is that of the short stream, so only the size can tell: the list is missing, with the byte count in the error.  (Found by the
    mutation pass: with the size comparison removed every other test still passed, because a short stream has another md5 as well.)"""
    w = World(tmp_path, truncated=("quaia",))
    short = w.files[F_Q][1][:-10]
    cfg = json.loads(json.dumps(w.config))
    cfg["zenodo"]["quaia"]["md5"] = hashlib.md5(short).hexdigest()  # noqa: S324
    st = _run(w, tmp_path, config=cfg)["lists"]["quaia"]
    assert st["status"] == "missing" and st["error"].startswith("DownloadMismatch: ") and f"downloaded {len(short)} bytes" in st["error"] and f"expected {len(short) + 10} bytes" in st["error"]
    assert not (tmp_path / "work" / F_Q).exists()  # no partial file is left either


def test_zenodo_down_leaves_the_vizier_half(tmp_path):
    w = World(tmp_path, zenodo_down=True)
    st = _run(w, tmp_path, membership=True)
    assert st["status"] == "incomplete" and {m.split(":")[0] for m in st["missing"]} == set(MC.ZENODO_LISTS)
    assert (tmp_path / "out" / "membership_sdss_train" / "membership_catglobe@2.csv.gz").exists()


def test_a_list_with_an_id_column_uses_the_id_reading_and_shu_without_one_does_not(tmp_path):
    w = World(tmp_path, shu_no_id=False)  # Shu with a (DR2) id column in the config: then the id reading is made for it too
    st = _run(w, tmp_path, membership=True)
    assert st["status"] == "ok"
    shu = pd.read_csv(tmp_path / "out" / "membership_sdss_train" / "membership_shu_c75.csv.gz", dtype=str)
    assert "agreement" in shu.columns


# ---- exact keys from VizieR ----------------------------------------------------------------------------------------------------------------------------------------------------------
def _fake_vizier(monkeypatch, table):
    import astroquery.vizier as av
    from astroquery.utils import TableList

    class FakeVizier:
        def __init__(self, **kw):
            pass

        def query_region(self, coords, radius, catalog):
            return TableList({catalog: table}) if table is not None else TableList({})

    monkeypatch.setattr(av, "Vizier", FakeVizier)


def test_vizier_block_keeps_19_digit_ids_exact(monkeypatch):
    from astropy.table import Table

    _fake_vizier(monkeypatch, Table({"Source": np.array([GID + 7], dtype="i8"), "RA_ICRS": [1.0], "DE_ICRS": [2.0]}))
    df = MC.vizier_block("T/x", [1.0, 2.0], [2.0, 3.0], 5.0)
    assert df["Source"].iloc[0] == GID + 7 and str(df["Source"].iloc[0]) == str(GID + 7)


def test_vizier_block_refuses_ids_that_went_through_float(monkeypatch):
    from astropy.table import Table

    _fake_vizier(monkeypatch, Table({"Source": np.array([float(GID + 7)]), "RA_ICRS": [1.0], "DE_ICRS": [2.0]}))
    with pytest.raises(ValueError, match="lost digits|float"):
        MC.vizier_block("T/x", [1.0], [2.0], 5.0)


def test_vizier_block_empty_answer(monkeypatch):
    _fake_vizier(monkeypatch, None)
    assert len(MC.vizier_block("T/x", [1.0], [2.0], 5.0)) == 0


def test_a_block_whose_answer_lacks_the_configured_columns_stops_the_run(tmp_path):
    w = World(tmp_path)
    cfg = json.loads(json.dumps(w.config))
    cfg["vizier"]["catnorth"]["ra"] = "RAJ2000"  # the config does not match the table
    with pytest.raises(ValueError, match=r"no column\(s\) \['RAJ2000'\]"):
        _run(w, tmp_path, config=cfg)


# ---- zero-row blocks and the status check (R6 / O1, 2026-12-12) ---------------------------------------------------------------------------------------------------------------------
def _collect_run(w, tmp, **kw):
    return MC.run(w.config, tmp / "out", tmp / "work", get=w.get, block_fn=w.block_fn, sample_dirs=w.sample_dirs, expected=EXPECTED, counter=w.counter, sleep=lambda s: None, wait=0.0, membership_fn=_no_membership, block_margin=0, **kw)


def test_the_collection_record_has_the_zero_row_blocks_of_every_list_and_the_astroquery_version(tmp_path):
    import vizier_status as VS

    st = _collect_run(World(tmp_path / "a"), tmp_path)
    assert st["astroquery_version"] == VS.astroquery_version()
    counted = 0
    for name, info in st["lists"].items():
        if "block_records" not in info:
            continue  # a Zenodo list
        zero = [r["block"] for r in info["block_records"] if r["status"] == "ok" and r["rows"] == 0]
        assert info["zero_row_blocks"] == zero and info["zero_row_block_count"] == len(zero) and st["zero_row_blocks"][name] == len(zero)
        counted += len(zero)
    assert counted > 0, "the synthetic sky must have a block without a row, or this test says nothing"
    assert set(st["zero_row_blocks"]) == {n for n, i in st["lists"].items() if "block_records" in i}


def test_a_block_that_came_back_with_no_row_is_not_a_failure_and_a_block_that_failed_is_not_a_zero_row_block(tmp_path):
    w = World(tmp_path / "a", fail_blocks={"catsouth": _fail_block_with(_sky_positions()[0][0], 2)})
    st = _collect_run(w, tmp_path)
    south = st["lists"]["catsouth"]
    assert south["missing_blocks"] and not set(south["missing_blocks"]) & set(south["zero_row_blocks"])  # a block that failed twice is missing, never "answered with no row"
    ok_empty = [r for r in st["lists"]["catnorth"]["block_records"] if r["status"] == "ok" and r["rows"] == 0]
    assert all(r["attempts"][-1]["error"] is None for r in ok_empty)  # answered, without an error: the empty answer of a service that said nothing was wrong


def test_the_block_files_say_that_the_answer_was_status_checked_and_with_which_astroquery(tmp_path):
    import vizier_status as VS

    _collect_run(World(tmp_path / "a"), tmp_path)
    metas = [json.loads(p.read_text()) for p in (tmp_path / "out" / "vizier_cache").rglob("*.json")]
    assert metas and all(m["status_check"] == MC.STATUS_CHECK and m["astroquery"] == VS.astroquery_version() for m in metas)


def test_a_resumed_run_asks_a_zero_row_block_of_the_older_code_again_and_keeps_every_other_block(tmp_path):
    st = _collect_run(World(tmp_path / "a"), tmp_path)
    zero = [(n, i["zero_row_blocks"][0]) for n, i in st["lists"].items() if i.get("zero_row_blocks")]
    assert zero
    name, b = zero[0]
    meta = tmp_path / "out" / "vizier_cache" / name / f"{b:04d}.json"
    old = json.loads(meta.read_text())
    old.pop("status_check")
    old.pop("astroquery")  # what the code before this change wrote
    meta.write_text(json.dumps(old))
    n_zero_checked = sum(len(i["zero_row_blocks"]) for i in st["lists"].values() if "zero_row_blocks" in i) - 1
    w2 = World(tmp_path / "b")
    st2 = MC.run(w2.config, tmp_path / "out", tmp_path / "work2", get=w2.get, block_fn=w2.block_fn, sample_dirs=w2.sample_dirs, expected=EXPECTED, counter=w2.counter, sleep=lambda s: None, wait=0.0, membership_fn=_no_membership, resume=True, block_margin=0)
    assert [c[0] for c in w2.block_calls] == [name] and len(w2.block_calls) == 1  # only that block was asked again
    assert st2["lists"][name]["zero_row_blocks"] == st["lists"][name]["zero_row_blocks"]  # still no row: the answer is the same, and it is now a checked one
    assert sum(len(i["zero_row_blocks"]) for i in st2["lists"].values() if "zero_row_blocks" in i) == n_zero_checked + 1
    again = json.loads(meta.read_text())
    assert again["status_check"] == MC.STATUS_CHECK
    w3 = World(tmp_path / "c")  # the third run finds everything checked
    MC.run(w3.config, tmp_path / "out", tmp_path / "work3", get=w3.get, block_fn=w3.block_fn, sample_dirs=w3.sample_dirs, expected=EXPECTED, counter=w3.counter, sleep=lambda s: None, wait=0.0, membership_fn=_no_membership, resume=True, block_margin=0)
    assert w3.block_calls == []


def test_a_zero_row_block_with_another_marker_than_the_present_one_is_asked_again(tmp_path):
    # the marker is a version: when the check changes, STATUS_CHECK changes and the zero-row blocks written under the earlier check are asked again
    st = _collect_run(World(tmp_path / "a"), tmp_path)
    zero = [(n, i["zero_row_blocks"][0]) for n, i in st["lists"].items() if i.get("zero_row_blocks")]
    name, b = zero[0]
    meta = tmp_path / "out" / "vizier_cache" / name / f"{b:04d}.json"
    old = json.loads(meta.read_text())
    old["status_check"] = "v0"
    meta.write_text(json.dumps(old))
    w2 = World(tmp_path / "b")
    MC.run(w2.config, tmp_path / "out", tmp_path / "work2", get=w2.get, block_fn=w2.block_fn, sample_dirs=w2.sample_dirs, expected=EXPECTED, counter=w2.counter, sleep=lambda s: None, wait=0.0, membership_fn=_no_membership, resume=True, block_margin=0)
    assert [c[0] for c in w2.block_calls] == [name] and len(w2.block_calls) == 1


def test_a_block_with_rows_of_the_older_code_is_taken_over_as_before(tmp_path):
    st = _collect_run(World(tmp_path / "a"), tmp_path)
    for p in (tmp_path / "out" / "vizier_cache").rglob("*.json"):
        m = json.loads(p.read_text())
        if m["rows"]:
            m.pop("status_check"), m.pop("astroquery")
            p.write_text(json.dumps(m))
    w2 = World(tmp_path / "b")
    MC.run(w2.config, tmp_path / "out", tmp_path / "work2", get=w2.get, block_fn=w2.block_fn, sample_dirs=w2.sample_dirs, expected=EXPECTED, counter=w2.counter, sleep=lambda s: None, wait=0.0, membership_fn=_no_membership, resume=True, block_margin=0)
    zero_blocks = sum(len(i["zero_row_blocks"]) for i in st["lists"].values() if "zero_row_blocks" in i)
    assert len(w2.block_calls) == 0 and zero_blocks > 0  # the blocks with rows are not asked again; the zero-row blocks were checked by this code


def test_an_error_answer_of_the_service_fails_the_block_with_the_servers_sentence_it_is_not_a_zero_row_block(tmp_path, monkeypatch):
    from astroquery.vizier import VizierClass

    err = '<?xml version="1.0"?><VOTABLE><INFO name="Error" value="The database is not currently reachable."/><INFO name="QUERY_STATUS" value="ERROR">x</INFO></VOTABLE>'
    monkeypatch.setattr(VizierClass, "_request", lambda self, *a, **k: type("R", (), {"content": err.encode(), "status_code": 200})())
    w = World(tmp_path / "a")
    positions, _ = MC.build_samples(w.sample_dirs, EXPECTED)
    counter = TQ.RequestCounter()
    rows, info = MC.collect_vizier_list("catnorth", w.config, positions, "sha", tmp_path / "cache", counter, 0, block_fn=MC.vizier_block, sleep=lambda s: None, wait=0.0)
    assert rows is None and info["blocks_ok"] == 0 and info["zero_row_block_count"] == 0 and len(info["missing_blocks"]) == info["blocks"]
    first = info["block_records"][0]["attempts"]
    assert len(first) == 2 and all("VizierServerError" in a["error"] and "not currently reachable" in a["error"] for a in first)  # asked twice, the sentence is kept


# ---- the command ----------------------------------------------------------------------------------------------------------------------------------------------------------------------
def test_main_exit_codes_and_run_info(tmp_path, monkeypatch):
    import throttle

    monkeypatch.setattr(throttle, "install", lambda: None)
    monkeypatch.setattr(throttle, "_log", lambda host, outcome, started: None)
    real_run = MC.run

    def patched(world):
        def run(cfg, out, work, **kw):
            return real_run(cfg, out, work, get=world.get, block_fn=world.block_fn, sample_dirs=world.sample_dirs, expected=EXPECTED, sleep=lambda s: None, membership_fn=_no_membership, **{**kw, "counter": world.counter})

        return run

    w = World(tmp_path / "ok")
    cfg_path = _write_config(tmp_path / "cfg.json", w.config)
    monkeypatch.setattr(MC, "run", patched(w))
    assert MC.main(["--config", str(cfg_path), "--out", str(tmp_path / "o1"), "--work", str(tmp_path / "k1"), "--requests-before", "0", "--wait", "0"]) == 0
    info = json.loads((tmp_path / "o1" / "run_info.json").read_text())
    assert info["status"] == "ok" and info["extra"]["requests_total"] == 20 and info["extra"]["cap"] == 200 and info["extra"]["missing"] == []
    import vizier_status as VS

    assert info["extra"]["astroquery_version"] == VS.astroquery_version() and set(info["extra"]["zero_row_blocks"]) == set(MC.VIZIER_LISTS)  # R6: the version and the zero-row blocks are in the run record
    w2 = World(tmp_path / "bad", zenodo_down=True)
    monkeypatch.setattr(MC, "run", patched(w2))
    assert MC.main(["--config", str(_write_config(tmp_path / "cfg2.json", w2.config)), "--out", str(tmp_path / "o2"), "--work", str(tmp_path / "k2"), "--wait", "0"]) == 1
    assert json.loads((tmp_path / "o2" / "run_info.json").read_text())["status"] == "incomplete"
    bad = json.loads(json.dumps(w.config))
    bad["query_radius_arcsec"] = 1.0
    with pytest.raises(ValueError, match="below"):
        MC.main(["--config", str(_write_config(tmp_path / "cfg3.json", bad)), "--out", str(tmp_path / "o3")])


def test_the_scope_constants_match_the_pre_registration():
    prereg = (V2 / "benchmark" / "lowlat_qso" / "PREREG_M2_SCORING_2026-12-07.md").read_text()
    assert "10,643" in prereg and "5,848" in prereg and "4,795" in prereg and "200건" in prereg
    assert MC.MIN_QUERY_RADIUS_ARCSEC == 2.0 and MC.RADII_SCORED == (1.0, 0.5, 2.0) and MC.VARIANT_TAG == {1.0: "", 0.5: "@0.5", 2.0: "@2"}
    assert set(MC.VIZIER_LISTS) | set(MC.ZENODO_LISTS) == {"catnorth", "catsouth", "catglobe", "quaia", "quaia_g20", "shu_c75"}
    assert MC.CONFIG_SCHEMA == 1 and TQ.REQUEST_CAP == 200


# ---- --only zenodo (ADDENDUM 2: the VizieR cap is used up, the Zenodo lists are still to be fetched) -----------------------------------------------------------------------------
ZEN_R1, ZEN_R2 = "10403370", "6837642"  # the two records: Quaia (two files) and Shu (one file); a clean run asks record 1, its two files, record 2, its file = five requests
F_Q, F_G, F_S = "quaia_G20.5.fits", "quaia_G20.0.fits", "Gaia_unWISE_AGNs.fits"


def _zrun(w, tmp, limit, **kw):
    return _run(w, tmp, only="zenodo", zenodo_limit=limit, **kw)


def test_only_zenodo_fetches_the_three_lists_with_no_vizier_request_and_makes_their_membership_tables(tmp_path):
    w = World(tmp_path)
    (tmp_path / "out" / "vizier_cache" / "catnorth").mkdir(parents=True)
    (tmp_path / "out" / "vizier_cache" / "catnorth" / "0000.json").write_text("this is not json")  # a cache that must not be read
    st = _zrun(w, tmp_path, 5, membership=True, requests_before=201)  # 201 > 200: the VizieR cap is used up and does not matter here
    out = tmp_path / "out"
    assert st["status"] == "ok" and st["only"] == "zenodo" and st["missing"] == [] and list(st["lists"]) == list(MC.ZENODO_LISTS)
    assert w.block_calls == [] and st["requests_before"] == 201 and st["vizier_requests"] == 0 and st["request_cap_override"] is None
    assert len(w.http_calls) == 5 == st["zenodo_requests"] and st["zenodo_limit"] == 5 and st["requests_cumulative"] == 201 + 5  # two records and three files; the world's counter also sees them, as the throttle layer would for a service that goes through it
    assert st["zenodo_retry_budget"] == 0 and st["zenodo_retries_used"] == 0 and [i["item"] for i in st["zenodo_items"]] == [f"record {ZEN_R1}", f"file {F_Q}", f"file {F_G}", f"record {ZEN_R2}", f"file {F_S}"]
    assert all(len(i["attempts"]) == 1 and i["attempts"][0]["error"] is None for i in st["zenodo_items"])
    assert not (out / "vizier_rows").exists() and (out / "vizier_cache" / "catnorth" / "0000.json").read_text() == "this is not json"  # no VizieR rows are written and the cache was not touched
    d = out / "membership_sdss_train"
    assert sorted(p.name for p in d.glob("membership_*.csv.gz")) == sorted(f"membership_{n}{t}.csv.gz" for n in MC.ZENODO_LISTS for t in ("", "@0.5", "@2"))
    assert sorted(p.name for p in (out / "membership_desi_external").glob("membership_*.csv.gz")) == sorted(f"membership_{n}.csv.gz" for n in MC.ZENODO_LISTS)
    info = pd.read_csv(out / "lists_info.csv", dtype={"md5": str}).set_index("list")
    assert list(info.index) == list(MC.ZENODO_LISTS) and info.loc["quaia", "md5"] == hashlib.md5(w.files["quaia_G20.5.fits"][1]).hexdigest()  # noqa: S324
    j = json.loads((out / "collect_info.json").read_text())
    assert j["only"] == "zenodo" and j["zenodo_requests"] == 5 and j["positions_sha256"] == st["positions_sha256"] == MC.sha256_frame(MC.build_samples(w.sample_dirs, EXPECTED)[0])  # the same positions as the VizieR collection


@pytest.mark.parametrize("limit", [5, 6, 7, 8])
def test_only_zenodo_persistent_failures_use_exactly_the_limit_and_the_retries_are_limit_minus_five(tmp_path, limit):
    """Every file stream stops early for ever (md5 mismatch): each file is tried once, then the budget (limit - 5 retries) is used in the order of the items, one retry per item."""
    w = World(tmp_path, zfaults={f"file:{f}": ["short"] * 5 for f in (F_Q, F_G, F_S)})
    st = _zrun(w, tmp_path, limit)
    assert st["status"] == "incomplete" and len(st["missing"]) == 3 and w.block_calls == []
    assert len(w.http_calls) == st["zenodo_requests"] == limit  # never more, and a failing run uses the whole limit
    assert st["zenodo_retries_used"] == limit - 5 == st["zenodo_retry_budget"]
    tries = {i["item"]: len(i["attempts"]) for i in st["zenodo_items"]}
    assert tries == {f"record {ZEN_R1}": 1, f"file {F_Q}": 2 if limit >= 6 else 1, f"file {F_G}": 2 if limit >= 7 else 1, f"record {ZEN_R2}": 1, f"file {F_S}": 2 if limit >= 8 else 1}  # the earliest items take the retries first, one each
    assert all("md5" in st["lists"][n]["error"] and "downloaded" in st["lists"][n]["error"] for n in MC.ZENODO_LISTS)
    assert not list((tmp_path / "work").glob("*.fits"))  # the partial file of a failed try is removed


def test_only_zenodo_with_the_smallest_limit_never_retries_so_the_five_requests_are_always_available(tmp_path):
    w = World(tmp_path, zfaults={f"rec:{ZEN_R1}": [503]})
    st = _zrun(w, tmp_path, 5)
    assert st["lists"]["quaia"]["status"] == st["lists"]["quaia_g20"]["status"] == "missing" and st["lists"]["shu_c75"]["status"] == "ok"
    assert len(w.http_calls) == 3 == st["zenodo_requests"]  # record 1 once (no retry), record 2, its file: the second list of record 1 does not ask again
    assert st["zenodo_retries_used"] == 0 and "503" in st["lists"]["quaia"]["error"] and st["lists"]["quaia"]["error"] == st["lists"]["quaia_g20"]["error"]
    assert [i["item"] for i in st["zenodo_items"]] == [f"record {ZEN_R1}", f"record {ZEN_R2}", f"file {F_S}"]


def test_only_zenodo_a_transient_record_failure_is_retried_once_when_the_limit_allows_and_the_run_is_complete(tmp_path):
    w = World(tmp_path, zfaults={f"rec:{ZEN_R1}": [503]})
    st = _zrun(w, tmp_path, 8)
    assert st["status"] == "ok" and len(w.http_calls) == st["zenodo_requests"] == 6 and st["zenodo_retries_used"] == 1 and st["zenodo_retry_budget"] == 3
    first = st["zenodo_items"][0]
    assert first["item"] == f"record {ZEN_R1}" and [a["error"] is None for a in first["attempts"]] == [False, True] and first["attempts"][0]["retried"] is True and "503" in first["attempts"][0]["error"]


def test_only_zenodo_a_record_failed_twice_is_asked_once_for_the_second_list_too(tmp_path):
    w = World(tmp_path, zfaults={f"rec:{ZEN_R1}": [ConnectionError("down")] * 5})
    st = _zrun(w, tmp_path, 8)
    assert len([u for u in w.http_calls if u.endswith(ZEN_R1)]) == 2  # the try and its one retry, not four requests for two lists
    assert st["lists"]["quaia"]["status"] == st["lists"]["quaia_g20"]["status"] == "missing" and st["lists"]["shu_c75"]["status"] == "ok" and st["zenodo_retries_used"] == 1


@pytest.mark.parametrize("code,retried", [(500, True), (502, True), (503, True), (429, True), (400, False), (403, False), (404, False)])
def test_only_zenodo_retries_a_5xx_or_429_but_not_another_4xx(tmp_path, code, retried):
    w = World(tmp_path, zfaults={f"file:{F_G}": [code]})
    st = _zrun(w, tmp_path, 8)
    assert (st["lists"]["quaia_g20"]["status"] == "ok") is retried and len(w.http_calls) == (6 if retried else 5) and st["zenodo_retries_used"] == (1 if retried else 0)


@pytest.mark.parametrize("fault,name", [(ConnectionError("reset"), "ConnectionError"), (TimeoutError("slow"), "TimeoutError"), ("cut", "ChunkedEncodingError"), ("short", "DownloadMismatch")])
def test_only_zenodo_retries_a_connection_failure_a_cut_stream_and_a_short_download(tmp_path, fault, name):
    w = World(tmp_path, zfaults={f"file:{F_Q}": [fault]})
    st = _zrun(w, tmp_path, 6)
    assert st["status"] == "ok" and len(w.http_calls) == 6 == st["zenodo_requests"]
    item = next(i for i in st["zenodo_items"] if i["item"] == f"file {F_Q}")
    assert item["attempts"][0]["error"].startswith(name) and item["attempts"][1]["error"] is None
    assert not list((tmp_path / "work").glob("*.fits"))
    assert st["lists"]["quaia"]["md5"] == hashlib.md5(w.files[F_Q][1]).hexdigest()  # noqa: S324 - the retried file is the complete one


def test_only_zenodo_a_cut_stream_leaves_no_partial_file_after_the_last_try(tmp_path):
    w = World(tmp_path, zfaults={f"file:{F_Q}": ["cut"] * 3})
    st = _zrun(w, tmp_path, 8)
    assert st["lists"]["quaia"]["status"] == "missing" and "ChunkedEncodingError" in st["lists"]["quaia"]["error"] and not (tmp_path / "work" / F_Q).exists()


def test_only_zenodo_a_file_that_changed_is_not_retried_and_asks_for_no_download(tmp_path):
    w = World(tmp_path, wrong_size=["quaia"])
    st = _zrun(w, tmp_path, 8)
    assert "changed since the test queries" in st["lists"]["quaia"]["error"] and st["lists"]["quaia"]["error"].startswith("FileChanged")
    assert not any(F_Q in u for u in w.http_calls) and len(w.http_calls) == 4 and st["zenodo_retries_used"] == 0  # record 1, file G20.0, record 2, file Shu


def test_only_zenodo_a_bad_md5_is_a_download_mismatch_retried_once_and_then_missing(tmp_path):
    w = World(tmp_path, bad_md5=["shu_c75"])
    st = _zrun(w, tmp_path, 6)
    assert st["lists"]["shu_c75"]["status"] == "missing" and "md5" in st["lists"]["shu_c75"]["error"] and len(w.http_calls) == 6 and st["zenodo_retries_used"] == 1


def test_only_zenodo_counts_a_request_that_failed(tmp_path):
    w = World(tmp_path, zenodo_down=True)
    st = _zrun(w, tmp_path, 5)
    assert st["status"] == "incomplete" and len(st["missing"]) == 3 and len(w.http_calls) == 2 == st["zenodo_requests"]  # each record asked once and failed, the second list of record 1 did not ask again
    assert w.block_calls == []


def test_only_zenodo_is_not_stopped_by_the_vizier_cap_but_the_default_still_is(tmp_path):
    w = World(tmp_path / "z")
    assert _zrun(w, tmp_path / "z", 5, requests_before=500)["status"] == "ok"  # far above 200
    w2 = World(tmp_path / "d")
    st = _run(w2, tmp_path / "d", requests_before=200)  # the default mode: nothing is asked, Zenodo included
    assert w2.http_calls == [] and w2.block_calls == [] and st["only"] is None and "zenodo_limit" not in st and len(st["missing"]) == 6


def test_the_default_mode_tries_each_zenodo_request_once(tmp_path):
    w = World(tmp_path, zfaults={f"file:{F_G}": [503]})
    st = _run(w, tmp_path)
    assert st["lists"]["quaia_g20"]["status"] == "missing" and len(w.http_calls) == 5 and "zenodo_retries_used" not in st
    assert st["lists"]["quaia_g20"]["error"].startswith("HTTPError") and "503" in st["lists"]["quaia_g20"]["error"]  # the failure itself, not a failure of the retry machinery


@pytest.mark.parametrize("bad", [None, 0, 4, 9, 100, True, 6.0, "6"])
def test_only_zenodo_needs_a_limit_from_five_to_eight_that_nobody_defaults(tmp_path, bad):
    w = World(tmp_path)
    with pytest.raises(ValueError, match="zenodo-limit"):
        _zrun(w, tmp_path, bad)
    assert w.http_calls == [] and w.block_calls == [] and not (tmp_path / "out").exists()  # refused before anything is written


def test_the_zenodo_limit_belongs_to_only_zenodo_and_the_request_cap_does_not(tmp_path):
    w = World(tmp_path)
    for kw, needle in (({"zenodo_limit": 5}, "zenodo-limit"), ({"only": "zenodo", "zenodo_limit": 5, "request_cap": 200}, "VizieR cap")):
        with pytest.raises(ValueError, match=needle):
            _run(w, tmp_path, **kw)
    assert w.http_calls == [] and w.block_calls == []


def test_only_zenodo_cannot_be_combined_with_resume_and_only_knows_zenodo(tmp_path):
    w = World(tmp_path)
    with pytest.raises(ValueError, match="resume"):
        _zrun(w, tmp_path, 5, resume=True)
    with pytest.raises(ValueError, match="only"):
        _run(w, tmp_path, only="vizier")
    assert w.http_calls == [] and w.block_calls == []
    with pytest.raises(SystemExit):
        MC.main(["--config", str(tmp_path / "c.json"), "--out", str(tmp_path / "o"), "--only", "zenodo", "--zenodo-limit", "5", "--resume"])


def test_the_limited_get_allows_exactly_its_limit_and_counts_before_the_call():
    calls = []

    def get(*a, **k):
        calls.append(a)
        raise ConnectionError("down")

    lg = MC.LimitedGet(get, 2)
    for _ in range(2):
        with pytest.raises(ConnectionError):
            lg("u")
    with pytest.raises(TQ.CapReached):
        lg("u")
    assert lg.n == 2 and len(calls) == 2


# ---- the byte limit of the Zenodo downloads (evaluation session, preparation item (a)) ----------------------------------------------------------------------------------------------------------
def test_the_byte_limit_stops_a_download_that_cannot_fit_before_any_request_is_made_for_it(tmp_path):
    w = World(tmp_path)
    s = len(w.files[F_Q][1])
    assert s == len(w.files[F_G][1]) == len(w.files[F_S][1])  # the three synthetic files are the same size (FITS blocks), which keeps the arithmetic below plain
    st = _zrun(w, tmp_path, 5, zenodo_byte_limit=2 * s + 5)  # two files fit, the third does not
    assert st["lists"]["quaia"]["status"] == st["lists"]["quaia_g20"]["status"] == "ok" and st["lists"]["shu_c75"]["status"] == "missing"
    assert st["lists"]["shu_c75"]["error"].startswith("ByteLimitReached") and len(w.http_calls) == 4 == st["zenodo_requests"]  # record 1, two files, record 2: no request for the third file
    assert st["zenodo_bytes_received"] == 2 * s and st["zenodo_byte_limit"] == 2 * s + 5


def test_the_byte_limit_allows_a_download_that_brings_the_total_exactly_to_the_limit_and_refuses_one_byte_more(tmp_path):
    w = World(tmp_path / "exact")
    s = len(w.files[F_Q][1])
    st = _zrun(w, tmp_path / "exact", 5, zenodo_byte_limit=3 * s)  # the third file ends exactly at the limit: allowed (the limit is passed only by more bytes than it)
    assert [st["lists"][n]["status"] for n in ("quaia", "quaia_g20", "shu_c75")] == ["ok"] * 3 and st["zenodo_bytes_received"] == 3 * s == st["zenodo_byte_limit"] and st["zenodo_requests"] == 5
    w = World(tmp_path / "less")
    st = _zrun(w, tmp_path / "less", 5, zenodo_byte_limit=3 * s - 1)  # one byte less: the third file is not started, and no request is made for it
    assert st["lists"]["shu_c75"]["status"] == "missing" and st["lists"]["shu_c75"]["error"].startswith("ByteLimitReached") and st["zenodo_requests"] == 4 == len(w.http_calls)
    assert st["zenodo_bytes_received"] == 2 * s


def test_the_byte_limit_counts_the_bytes_of_the_tries_that_failed_and_a_retry_that_cannot_fit_is_refused(tmp_path):
    w = World(tmp_path, zfaults={f"file:{F_Q}": ["short"] * 3})
    s = len(w.files[F_Q][1])
    st = _zrun(w, tmp_path, 8, zenodo_byte_limit=2 * s - 11)  # the first try received s - 10 bytes; another file of s bytes would pass the limit
    q = st["lists"]["quaia"]
    assert q["status"] == "missing" and q["error"].startswith("ByteLimitReached") and "the limit of" in q["error"]
    assert st["zenodo_bytes_received"] == s - 10  # what the failed try received is counted, and nothing more was received
    assert not any(F_Q in u for u in w.http_calls[2:])  # record 1, then ONE request for the file; no second request, no request for the other files either
    item = next(i for i in st["zenodo_items"] if i["item"] == f"file {F_Q}")
    assert [a["error"] is None for a in item["attempts"]] == [False, False] and item["attempts"][0]["error"].startswith("DownloadMismatch")


def test_a_stream_longer_than_the_config_says_is_cut_and_is_a_download_mismatch_that_is_retried_once(tmp_path):
    w = World(tmp_path, zfaults={f"file:{F_Q}": ["long", "long", "long"]})
    st = _zrun(w, tmp_path, 6)
    q = st["lists"]["quaia"]
    assert q["status"] == "missing" and q["error"].startswith("DownloadMismatch") and "more than the" in q["error"] and st["zenodo_retries_used"] == 1
    assert len([u for u in w.http_calls if F_Q in u]) == 2 and not list((tmp_path / "work").glob("*.fits"))


def test_download_cuts_the_stream_at_the_byte_limit_and_at_the_expected_size(tmp_path):
    class Stream:
        status_code = 200

        def raise_for_status(self):
            pass

        def iter_content(self, chunk_size=1):
            for i in range(0, 100, chunk_size):
                yield b"x" * min(chunk_size, 100 - i)

        def close(self):
            pass

    budget = MC.ByteBudget(25)
    with pytest.raises(MC.ByteLimitReached):
        MC.download(lambda *a, **k: Stream(), "u", tmp_path / "a", chunk=10, budget=budget)
    assert budget.used == 30  # the chunk that passed the limit is counted, and the stream is not read any further
    with pytest.raises(MC.DownloadMismatch, match="more than the 50 bytes"):
        MC.download(lambda *a, **k: Stream(), "u", tmp_path / "b", chunk=10, expected=50)
    assert MC.download(lambda *a, **k: Stream(), "u", tmp_path / "c", chunk=10, budget=MC.ByteBudget(100), expected=100)["bytes"] == 100  # exactly the size: fine, exactly the limit: fine


def test_the_byte_limit_is_not_retried_and_the_real_files_fit_in_it_once():
    assert not MC.retryable(MC.ByteLimitReached("x"))
    cfg = json.loads((V2 / "benchmark" / "lowlat_qso" / "m2_list_columns_v1.json").read_text())
    total = sum(int(v["size"]) for v in cfg["zenodo"].values())
    assert MC.ZENODO_BYTE_LIMIT == 1_500_000_000 and 0.9e9 < total < MC.ZENODO_BYTE_LIMIT  # the three files (0.987 GB) fit once; a whole second round of them does not


# ---- the retry rule on its own ---------------------------------------------------------------------------------------------------------------------------------------------------------
def test_retryable_is_true_only_for_failures_that_can_go_away():
    import http.client

    import requests

    def http_error(code):
        return requests.exceptions.HTTPError("x", response=_Resp(status=code))

    yes = [MC.DownloadMismatch("m"), http_error(500), http_error(503), http_error(429), ConnectionError(), TimeoutError(), requests.exceptions.ConnectionError(), requests.exceptions.Timeout(),
           requests.exceptions.ChunkedEncodingError(), http.client.IncompleteRead(b"")]
    no = [MC.FileChanged("c"), http_error(400), http_error(404), http_error(403), TQ.CapReached("c"), ValueError("not a table"), KeyError("k"), requests.exceptions.HTTPError("no response")]
    assert all(MC.retryable(e) for e in yes) and not any(MC.retryable(e) for e in no)


def test_run_item_tries_twice_at_most_records_every_try_and_cleans_up_after_each_failure():
    cleaned, items = [], []
    outcomes = iter([ConnectionError("a"), ConnectionError("b"), "never"])

    def fn():
        o = next(outcomes)
        if isinstance(o, Exception):
            raise o
        return o

    budget = MC.RetryBudget(8)
    with pytest.raises(ConnectionError, match="b"):
        MC.run_item(items, "x", fn, budget, cleanup=lambda: cleaned.append(1))
    assert len(cleaned) == 2 and [a["attempt"] for a in items[0]["attempts"]] == [1, 2] and budget.left == 2  # two tries, two clean-ups, one retry taken from the budget of three
    items2 = []
    assert MC.run_item(items2, "y", lambda: 7, None) == 7 and items2[0]["attempts"] == [{"attempt": 1, "error": None}]
    items3 = []
    with pytest.raises(ConnectionError):
        MC.run_item(items3, "z", lambda: (_ for _ in ()).throw(ConnectionError("c")), None)  # no budget object (the full collection): one try
    assert len(items3[0]["attempts"]) == 1


def test_the_retry_budget_is_the_limit_minus_the_five_items():
    assert [MC.RetryBudget(n).total for n in (5, 6, 7, 8)] == [0, 1, 2, 3] and MC.ZENODO_ITEMS == 5 and (MC.ZENODO_LIMIT_MIN, MC.ZENODO_LIMIT_MAX) == (5, 8)


# ---- the request cap given to a run and the block margin -----------------------------------------------------------------------------------------------------------------------------------
def test_a_request_cap_given_to_the_run_replaces_the_config_cap_and_is_recorded_beside_the_untouched_config(tmp_path):
    w = World(tmp_path)
    st = _run(w, tmp_path, request_cap=7)  # the config says 200
    assert w.counter.n == 7 and st["cap"] == 7 and st["cap_config"] == 200 and st["request_cap_override"] == 7 and st["config"]["request_cap"] == 200
    assert st["lists"]["catnorth"]["blocks_ok"] == 5 and st["lists"]["catsouth"]["blocks_ok"] == 2


@pytest.mark.parametrize("bad", [0, -1, 251, 1000, True, 12.5, "100"])
def test_the_request_cap_of_a_run_is_a_whole_number_from_one_to_250(tmp_path, bad):
    w = World(tmp_path)
    with pytest.raises(ValueError, match="request-cap"):
        _run(w, tmp_path, request_cap=bad)
    assert w.counter.n == 0 and not (tmp_path / "out").exists()


def test_a_cap_above_the_config_lets_a_run_go_on_where_the_config_cap_stopped_it_and_the_cache_takes_over(tmp_path):
    w1 = World(tmp_path / "a")
    st1 = _run(w1, tmp_path / "a", request_cap=7)  # 7 requests: 5 catnorth blocks and 2 catsouth blocks
    assert st1["status"] == "incomplete" and w1.counter.n == 7
    w2 = World(tmp_path / "b")
    st2 = MC.run(w2.config, tmp_path / "a" / "out", tmp_path / "w2", get=w2.get, block_fn=w2.block_fn, sample_dirs=w2.sample_dirs, expected=EXPECTED, counter=w2.counter, sleep=lambda s: None, wait=0.0,
                 membership_fn=_no_membership, resume=True, requests_before=7, request_cap=250, block_margin=0)  # the cache key does not contain the cap: the seven finished blocks are taken over
    assert [c[0] for c in w2.block_calls].count("catnorth") == 0 and [c[0] for c in w2.block_calls].count("catsouth") == 3 and st2["status"] == "ok" and st2["cap"] == 250 and st2["requests_before"] == 7


def test_a_block_is_not_started_when_fewer_requests_are_left_than_the_margin(tmp_path):
    w = World(tmp_path)
    st = _run(w, tmp_path, request_cap=12, block_margin=6)  # a block starts only while requests_used + 6 < 12, i.e. while at most 5 are used: five catnorth blocks (0-4 used), catsouth block 0 (5 used), then 6 are used: no more
    assert st["lists"]["catnorth"]["blocks_ok"] == 5 and st["lists"]["catsouth"]["blocks_ok"] == 1 and st["lists"]["catsouth"]["missing_blocks"] == [1, 2, 3, 4] and st["lists"]["catglobe"]["missing_blocks"] == [0, 1, 2, 3, 4]
    assert len(w.block_calls) == 6  # six blocks were asked, none after that
    not_started = [r for name in ("catsouth", "catglobe") for r in st["lists"][name]["block_records"] if r["status"] == "missing"]
    assert len(not_started) == 9 and all(r["requests"] == 0 and r["attempts"][0]["error"].startswith("block not started") and "cap 12" in r["attempts"][0]["error"] for r in not_started)
    assert [r["requests"] for r in st["lists"]["catnorth"]["block_records"]] == [1] * 5 and st["block_margin"] == 6 and st["cap"] == 12


def test_the_margin_keeps_a_block_that_counts_several_requests_inside_the_cap_and_without_it_the_cap_is_passed(tmp_path):
    cap = 20
    w0 = World(tmp_path / "no", block_requests=3)  # every block counts three requests (mirror attempts)
    _run(w0, tmp_path / "no", request_cap=cap, block_margin=0)
    assert w0.counter.n > cap  # the check before an attempt cannot stop the mirrors inside a block: 18 requests used, the next block starts and counts 3
    w1 = World(tmp_path / "yes", block_requests=3)
    st = _run(w1, tmp_path / "yes", request_cap=cap, block_margin=6)
    assert w1.counter.n <= cap and st["lists"]["catnorth"]["block_records"][0]["requests"] == 3  # the per-block count is recorded: it is what the margin has to cover


def test_a_failed_block_is_not_asked_again_when_fewer_requests_are_left_than_the_margin(tmp_path):
    """The retry of a block is an attempt like the first: it can count several requests (every mirror attempt is one), so the margin has to hold before it too.  Without that, a block that failed
    with 6 of 8 requests used asks again and counts 3 more: 9 of 8."""
    fail_every_block_once = {"catnorth": (lambda ra, dec: True, 1)}
    w0 = World(tmp_path / "no", block_requests=3, fail_blocks=fail_every_block_once)
    _run(w0, tmp_path / "no", request_cap=8, block_margin=0, requests_before=3)
    assert 3 + w0.counter.n > 8  # no margin: the retry starts at 6 used and counts 3, the cap is passed (the reason for the margin)
    slept = []
    w1 = World(tmp_path / "yes", block_requests=3, fail_blocks=fail_every_block_once)
    st = _run(w1, tmp_path / "yes", request_cap=8, block_margin=3, requests_before=3, sleep=slept.append, wait=30.0)
    assert 3 + w1.counter.n <= 8 and len(w1.block_calls) == 1  # one VizieR attempt (3 requests) was made; at 6 used with a margin of 3 the retry is not started (the Zenodo part then takes the last 2 of the 8)
    first = st["lists"]["catnorth"]["block_records"][0]
    assert first["status"] == "missing" and first["requests"] == 3 and len(first["attempts"]) == 2
    assert first["attempts"][0]["error"].startswith("ConnectionError") and first["attempts"][1]["error"].startswith("retry not started") and "cap 8" in first["attempts"][1]["error"]
    assert slept == []  # and the run does not wait 30 s for a retry that is refused


def _fake_list(tmp_path, per_attempt, fail_attempts, cap):
    """``collect_vizier_list`` with a service that counts ``per_attempt`` requests on EVERY attempt (the mirrors) and fails the first ``fail_attempts`` attempts of each block."""
    cfg = {"query_radius_arcsec": 5.0, "batch_positions": 1, "request_cap": cap, "vizier": {"catnorth": CONFIG["vizier"]["catnorth"]}}
    positions = pd.DataFrame({"ra": [10.0, 20.0, 30.0], "dec": [1.0, 2.0, 3.0]})
    counter, tried = TQ.RequestCounter(), {}

    def block_fn(table, ra, dec, radius):
        counter.n += per_attempt
        k = float(ra[0])
        tried[k] = tried.get(k, 0) + 1
        if tried[k] <= fail_attempts:
            raise ConnectionError("simulated outage on every mirror")
        return pd.DataFrame()

    return cfg, positions, counter, block_fn


def test_the_requests_never_pass_the_cap_whatever_the_mirrors_and_failures_do(tmp_path):
    """Every combination of cap, requests already used, margin, requests per attempt (up to the margin), and failures per block (none, one, both attempts): the total stays inside the cap, and
    nothing at all is asked when no whole attempt fits.  (The premise of the margin: one attempt counts at most ``margin`` requests.)"""
    n_runs = 0
    for cap in range(4, 13):
        for before in range(0, cap + 3):
            for margin in (1, 2, 3, 6):
                for per_attempt in range(1, margin + 1):
                    for fails in (0, 1, 2):
                        cfg, positions, counter, block_fn = _fake_list(tmp_path, per_attempt, fails, cap)
                        MC.collect_vizier_list("catnorth", cfg, positions, "sha", tmp_path / "cache", counter, before, block_fn=block_fn, sleep=lambda s: None, cap=cap, margin=margin)
                        n_runs += 1
                        if before + margin >= cap:
                            assert counter.n == 0, (cap, before, margin, per_attempt, fails)  # not even a first attempt fits
                        else:
                            assert before + counter.n <= cap, (cap, before, margin, per_attempt, fails, counter.n)
    assert n_runs > 3000


def test_the_default_margin_is_six_and_the_default_run_uses_it(tmp_path):
    import inspect

    assert MC.BLOCK_START_MARGIN == 6 and inspect.signature(MC.run).parameters["block_margin"].default == 6 and inspect.signature(MC.collect_vizier_list).parameters["margin"].default == 0  # the helper itself has none: the run passes it


# ---- main ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
def _main_world(tmp_path, monkeypatch):
    import throttle

    monkeypatch.setattr(throttle, "install", lambda: None)
    monkeypatch.setattr(throttle, "_log", lambda host, outcome, started: None)
    real_run = MC.run
    w = World(tmp_path / "w")
    seen = {}

    def run(cfg, out, work, **kw):
        seen.update({k: kw.get(k) for k in ("only", "resume", "requests_before", "zenodo_limit", "request_cap")})
        return real_run(cfg, out, work, get=w.get, block_fn=w.block_fn, sample_dirs=w.sample_dirs, expected=EXPECTED, sleep=lambda s: None, membership_fn=_no_membership, **{**kw, "counter": w.counter, "block_margin": 0})

    monkeypatch.setattr(MC, "run", run)
    return w, seen


def test_main_passes_only_zenodo_and_its_limit_to_the_run_and_records_them_in_run_info(tmp_path, monkeypatch):
    w, seen = _main_world(tmp_path, monkeypatch)
    code = MC.main(["--config", str(_write_config(tmp_path / "cfg.json", w.config)), "--out", str(tmp_path / "o"), "--work", str(tmp_path / "k"), "--requests-before", "201", "--only", "zenodo", "--zenodo-limit", "7", "--wait", "0"])
    assert code == 0 and seen == {"only": "zenodo", "resume": False, "requests_before": 201, "zenodo_limit": 7, "request_cap": None} and w.block_calls == []
    info = json.loads((tmp_path / "o" / "run_info.json").read_text())
    ex = info["extra"]
    assert info["status"] == "ok" and ex["only"] == "zenodo" and ex["zenodo_requests"] == 5 and ex["zenodo_limit"] == 7 and ex["zenodo_retries_used"] == 0 and ex["zenodo_retry_budget"] == 2 and ex["requests_cumulative"] == 206
    assert ex["zenodo_bytes_received"] == sum(len(w.files[f][1]) for f in (F_Q, F_G, F_S)) and ex["zenodo_byte_limit"] == 1_500_000_000
    assert not (tmp_path / "o" / "vizier_rows").exists()


def test_main_passes_the_request_cap_and_records_it_beside_the_config_cap(tmp_path, monkeypatch):
    w, seen = _main_world(tmp_path, monkeypatch)
    code = MC.main(["--config", str(_write_config(tmp_path / "cfg.json", w.config)), "--out", str(tmp_path / "o"), "--work", str(tmp_path / "k"), "--requests-before", "0", "--request-cap", "9", "--wait", "0"])
    assert code == 1 and seen["request_cap"] == 9 and seen["zenodo_limit"] is None  # the cap of 9 is too small for the whole collection: incomplete
    ex = json.loads((tmp_path / "o" / "run_info.json").read_text())["extra"]
    assert ex["cap"] == 9 and ex["cap_config"] == 200 and ex["request_cap_override"] == 9 and "zenodo_limit" not in ex
    assert json.loads((tmp_path / "o" / "collect_info.json").read_text())["config"]["request_cap"] == 200


@pytest.mark.parametrize("argv", [
    ["--only", "zenodo"],  # no limit
    ["--only", "zenodo", "--zenodo-limit", "4"], ["--only", "zenodo", "--zenodo-limit", "9"],
    ["--zenodo-limit", "5"],  # a limit without --only zenodo
    ["--only", "zenodo", "--zenodo-limit", "5", "--request-cap", "100"],
    ["--request-cap", "0"], ["--request-cap", "251"],
    ["--only", "zenodo", "--zenodo-limit", "5", "--resume"],
])
def test_main_refuses_a_wrong_combination_of_limits_before_it_reads_or_asks_anything(tmp_path, argv):
    with pytest.raises(SystemExit):
        MC.main(["--config", str(tmp_path / "no_such.json"), "--out", str(tmp_path / "o"), *argv])  # a config that does not exist: the refusal comes first
    assert not (tmp_path / "o").exists()
