"""M2 test queries (benchmark/lowlat_qso/m2_test_queries.py): FITS header reading from the first bytes, the Range read, the Zenodo record and TAP answers, the pre-registered stop
conditions (1 % of the paper rows, missing columns, 1.5 GB, a header cut short), the request cap, a failed step that is recorded and not replaced, and that no object value reaches
the output.  Fake HTTP and a synthetic FITS file only: no archive was asked."""

from __future__ import annotations

import io
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

V2 = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(V2 / "benchmark" / "lowlat_qso"))
sys.path.insert(0, str(V2 / "benchmark"))
sys.path.insert(0, str(V2 / "Get_data"))
import m2_test_queries as TQ  # noqa: E402


# ---- synthetic FITS -----------------------------------------------------------------------------------------------------------------------------------------------------------------
def _fits_bytes(columns=("source_id", "ra", "dec", "redshift_quaia"), rows=10, units=None) -> bytes:
    from astropy.io import fits

    arrays = {"source_id": np.arange(rows, dtype="i8") + 4_000_000_000_000_000_000, "ra": np.linspace(0, 1, rows), "dec": np.linspace(-1, 0, rows), "redshift_quaia": np.full(rows, 1.5)}
    cols = [fits.Column(name=c, format="K" if c == "source_id" else "D", array=arrays.get(c, np.zeros(rows)), unit=(units or {}).get(c, "")) for c in columns]
    buf = io.BytesIO()
    fits.HDUList([fits.PrimaryHDU(), fits.BinTableHDU.from_columns(cols, name="DATA")]).writeto(buf)
    return buf.getvalue()


def test_parse_headers_rows_columns_and_units():
    data = _fits_bytes(rows=7, units={"ra": "deg", "dec": "deg"})
    hdus, status = TQ.parse_fits_headers(data[:20000])
    assert status == "ok" and len(hdus) == 2
    s = TQ.bintable_summary(hdus)
    assert s["rows"] == 7 and s["extname"] == "DATA"
    assert [c["name"] for c in s["columns"]] == ["source_id", "ra", "dec", "redshift_quaia"]
    assert {c["name"]: c["unit"] for c in s["columns"]}["ra"] == "deg"
    assert {c["name"]: c["form"] for c in s["columns"]}["source_id"] == "K"  # TFORM as the writer put it, not normalised


def test_parse_headers_cut_short_is_reported_not_guessed():
    data = _fits_bytes()
    hdus, status = TQ.parse_fits_headers(data[:2880])  # the primary header only
    assert status == "truncated" and TQ.bintable_summary(hdus) is None
    hdus, status = TQ.parse_fits_headers(data[: 2880 + 100])  # inside the extension header
    assert status == "truncated"


def test_parse_headers_skips_the_data_of_a_primary_image():
    from astropy.io import fits

    # the image data is one block that LOOKS like a header ending at its first card ("END"): read as header it would close the second header early, before the table's cards
    image = np.frombuffer(("END".ljust(80) * 36).encode(), dtype=np.uint8).reshape(48, 60)
    cols = [fits.Column(name="ra", format="D", array=np.zeros(3))]
    buf = io.BytesIO()
    fits.HDUList([fits.PrimaryHDU(image), fits.BinTableHDU.from_columns(cols)]).writeto(buf)
    data = buf.getvalue()
    hdus, status = TQ.parse_fits_headers(data[:60000])
    assert status == "ok" and TQ.bintable_summary(hdus)["rows"] == 3
    assert len(hdus) == 2 and hdus[0]["NAXIS"] == 2 and "XTENSION" not in hdus[0]
    assert TQ.parse_fits_headers(data[: 2880 + 1000])[1] == "truncated"  # cut inside the primary header's data: nothing is guessed about the table behind it
    assert TQ.parse_fits_headers(data[: 2 * 2880 + 1000])[1] == "truncated"  # cut inside the table header


def test_card_values():
    assert TQ._card_value("'BINTABLE'           / binary table") == "BINTABLE"
    assert TQ._card_value("'it''s'") == "it's"
    assert TQ._card_value("                  T / flag") is True
    assert TQ._card_value("            1295502 / rows") == 1295502
    assert TQ._card_value("          1.5D+3") == 1500.0


class _Resp:
    def __init__(self, body=b"", text=None, js=None, status=200, headers=None, chunks=None):
        self.body, self._text, self._js, self.status_code, self.headers = body, text, js, status, headers or {}
        self._chunks = chunks
        self.closed = False
        self.read = 0

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")

    def json(self):
        return self._js

    @property
    def text(self):
        return self._text

    def iter_content(self, chunk_size=1):
        data = self.body
        for i in range(0, len(data), chunk_size):
            self.read += min(chunk_size, len(data) - i)
            yield data[i : i + chunk_size]

    def close(self):
        self.closed = True


def test_read_head_cuts_a_server_that_ignores_range():
    body = bytes(range(256)) * 1000  # 256 kB "file"
    r = _Resp(body=body, status=200)
    got, code, crange, clen = TQ.read_head(lambda url, **kw: r, "http://x", 1000)
    assert len(got) <= 1000 and got == body[: len(got)] and code == 200 and r.closed
    assert r.read < len(body)  # not the whole file


def test_read_head_sends_the_range_header():
    seen = {}

    def get(url, **kw):
        seen.update(kw)
        return _Resp(body=b"x" * 10, status=206, headers={"Content-Range": "bytes 0-9/12345"})

    TQ.read_head(get, "http://x", 10)
    assert seen["headers"]["Range"] == "bytes=0-9" and seen["stream"] is True


# ---- a fake archive -----------------------------------------------------------------------------------------------------------------------------------------------------------------
QUAIA205, QUAIA20, SHU = 1_295_502, 755_850, 2_734_464


def _fits_with_rows(n, columns=("source_id", "ra", "dec")):
    """The headers of a table with ``n`` rows, written without the data (NAXIS2 is just a card): the real header bytes of a real table of n rows, whatever its size."""
    from astropy.io import fits

    cols = [fits.Column(name=c, format="K" if c == "source_id" else "D", array=np.zeros(2)) for c in columns]
    hdu = fits.BinTableHDU.from_columns(cols, name="DATA")
    buf = io.BytesIO()
    fits.HDUList([fits.PrimaryHDU(), hdu]).writeto(buf)
    raw = bytearray(buf.getvalue())
    old = f"NAXIS2  = {'2':>20}".encode()
    new = f"NAXIS2  = {str(n):>20}".encode()
    i = bytes(raw).find(old)
    assert i > 0
    raw[i : i + len(old)] = new
    return bytes(raw)


class FakeArchive:
    def __init__(self, quaia205=QUAIA205, quaia20=QUAIA20, shu=SHU, sizes=(300e6, 200e6, 716e6), columns=("source_id", "ra", "dec"), shu_columns=("source_id", "ra", "dec"),
                 north=1_545_514, south=1_000_000, globe=1_889_813, vcols=("Source", "RA_ICRS", "DE_ICRS", "pQSO"), fail=(), columns20=None, omit=(), links=True, extra_tables=None):
        self.calls, self.fail, self.omit, self.links = [], set(fail), set(omit), links
        self.heads = {"quaia_G20.5.fits": _fits_with_rows(quaia205, columns), "quaia_G20.0.fits": _fits_with_rows(quaia20, columns20 or columns), "Gaia_unWISE_AGNs.fits": _fits_with_rows(shu, shu_columns)}
        self.sizes = dict(zip(["quaia_G20.5.fits", "quaia_G20.0.fits", "Gaia_unWISE_AGNs.fits"], [int(s) for s in sizes]))
        self.counts = {**(extra_tables or {}), "J/ApJS/271/54/table1": north, "J/ApJS/279/54/table3": south, "J/ApJS/279/54/table4": globe}
        self.vcols = vcols

    def __call__(self, url, *, params=None, headers=None, stream=False, timeout=120):
        self.calls.append(url if params is None else (url, params.get("QUERY")))
        if "/files/" in url:  # a file's content (the record's link: .../api/records/<id>/files/<name>/content) before the record itself
            name = url.split("/files/")[1].split("/")[0]
            return _Resp(body=self.heads[name], status=206, headers={"Content-Range": f"bytes 0-{len(self.heads[name]) - 1}/{self.sizes[name]}"})
        if "zenodo.org/api/records/" in url:
            rid = url.rsplit("/", 1)[1]
            if "zenodo" in self.fail:
                raise ConnectionError("zenodo down")
            names = [n for n in (["quaia_G20.5.fits", "quaia_G20.0.fits", "README.md"] if rid == "10403370" else ["Gaia_unWISE_AGNs.fits"]) if n not in self.omit]
            files = [{"key": n, "size": self.sizes.get(n, 100), "checksum": "md5:abc", **({"links": {"self": f"https://zenodo.org/api/records/{rid}/files/{n}/content"}} if self.links else {})} for n in names]
            return _Resp(js={"files": files, "metadata": {"title": "t" + rid, "version": "v1.0.0"}, "doi": "10.5281/zenodo." + rid})
        if url == TQ.TAP_URL:
            q = params["QUERY"]
            if "vizier" in self.fail:
                raise ConnectionError("vizier down")
            if "FROM TAP_SCHEMA.tables" in q:
                return _Resp(text="table_name\n" + "\n".join(self.counts) + "\n")
            if "FROM TAP_SCHEMA.columns" in q and "I/355/gaiadr3" in q:
                return _Resp(text="table_name,column_name,datatype,unit,ucd,description\nI/355/gaiadr3,QSO,short,,meta.code,Source in the QSO candidates table\n")
            if "FROM TAP_SCHEMA.columns" in q:
                rows = ["table_name,column_name,datatype,unit,ucd,description"]
                for t in self.counts:
                    rows += [f"{t},{c},char,,,desc of {c}" for c in self.vcols]
                return _Resp(text="\n".join(rows) + "\n")
            if "COUNT(*)" in q:
                t = q.split('"')[1]
                return _Resp(text=f"n\n{self.counts[t]}\n")
        raise AssertionError(f"unexpected request {url} {params}")


def _cone(table, **kw):
    return {"table": table, "answered_tables": 1, "rows": 12, "columns": [{"name": "Source", "dtype": "int64"}, {"name": "_q", "dtype": "int32"}], "has_q": True}


def _collect(archive, **kw):
    counter = TQ.RequestCounter()
    kw.setdefault("cone", _cone)
    return TQ.collect(get=archive, counter=counter, **kw), counter


def test_a_clean_run_has_no_stop_condition():
    archive = FakeArchive()
    st, _ = _collect(archive)
    urls = [c for c in archive.calls if isinstance(c, str) and "/files/" in c]  # the record's own link is the one asked for the header bytes
    assert len(urls) == 3 and all(u.startswith("https://zenodo.org/api/records/") and u.endswith("/content") for u in urls)
    assert st["status"] == "ok" and st["stop"] is False and st["stop_reasons"] == [] and st["errors"] == {}
    assert st["zenodo"]["files"]["quaia_G20.5"]["summary"]["rows"] == QUAIA205
    assert st["vizier"]["counts"]["J/ApJS/279/54/table4"] == 1_889_813
    assert st["vizier"]["qso_flag"]["rows"][0]["column_name"] == "QSO"
    names = [c["name"] for c in st["checks"]]
    assert any("the three files together are at most 1.5 GB" in n for n in names)


def test_row_count_one_percent_rule_boundaries():
    # exactly 1 % off still passes, just over stops (PLAN section 10)
    ok, _ = _collect(FakeArchive(quaia205=int(QUAIA205 * 1.01)))
    assert ok["stop"] is False
    bad, _ = _collect(FakeArchive(quaia205=int(QUAIA205 * 1.011)))
    assert bad["stop"] is True and any("quaia_G20.5" in r and "1 %" in r for r in bad["stop_reasons"])
    low, _ = _collect(FakeArchive(shu=int(SHU * 0.98)))
    assert low["stop"] is True and any("shu_c75" in r for r in low["stop_reasons"])


def test_vizier_row_counts_are_checked_but_catsouth_is_only_recorded():
    st, _ = _collect(FakeArchive(north=1_600_000))
    assert st["stop"] is True and any(r.startswith("catnorth") for r in st["stop_reasons"])
    st, _ = _collect(FakeArchive(south=5))  # CatSouth has no paper value: recorded, not a stop
    assert st["stop"] is False
    assert any("catsouth" in c["name"] and c["ok"] for c in st["checks"])
    st, _ = _collect(FakeArchive(globe=1_700_000))
    assert st["stop"] is True and any(r.startswith("catglobe") for r in st["stop_reasons"])


def test_size_limit_is_decimal_gigabytes_and_inclusive():
    st, _ = _collect(FakeArchive(sizes=(400e6, 400e6, 700e6)))  # exactly 1.5e9
    assert st["stop"] is False
    st, _ = _collect(FakeArchive(sizes=(400e6, 400e6, 700e6 + 1)))
    assert st["stop"] is True and any("1.5 GB" in r for r in st["stop_reasons"])


def test_the_id_pattern_knows_the_names_the_vizier_tables_use():
    """The cone-route run of 2026-12-08 stopped because the tool did not know ``Gaia`` (CatNorth) and ``GaiaDR3`` (CatSouth, CatGlobe): the names are in columns.csv of run 48060050102."""
    for name in ("Gaia", "GaiaDR3", "gaiadr3", "source_id", "Source", "Gaia_sourceid", "gaia_dr3_source_id", "GaiaID", "gaia_id", "SOURCE_ID"):
        assert TQ.candidates([name], TQ.ID_PATTERN) == [name], name
    for name in ("GaiaFlag", "Gmag", "recno", "PS1", "unwise_objid", "Gaia_DR2", "gaia_g", "sourceidx"):
        assert TQ.candidates([name], TQ.ID_PATTERN) == [], name


def test_missing_id_column_stops_for_lists_read_by_id_but_not_for_shu():
    st, _ = _collect(FakeArchive(columns=("ra", "dec", "redshift_quaia")))
    assert st["stop"] is True and any("Gaia source_id column" in r and "quaia" in r for r in st["stop_reasons"])
    st, _ = _collect(FakeArchive(shu_columns=("ra", "dec", "PROB_RF")))  # Shu is position-only (DR2 id)
    assert st["stop"] is False
    st, _ = _collect(FakeArchive(vcols=("RA_ICRS", "DE_ICRS", "pQSO")))  # the VizieR tables are read by id as well
    assert st["stop"] is True and any("Gaia source_id column" in r for r in st["stop_reasons"])


def test_missing_position_columns_stop():
    st, _ = _collect(FakeArchive(shu_columns=("source_id", "x", "y")))
    assert st["stop"] is True and any("position columns" in r and "shu_c75" in r for r in st["stop_reasons"])
    st, _ = _collect(FakeArchive(vcols=("Source", "pQSO")))
    assert st["stop"] is True and any("position columns" in r for r in st["stop_reasons"])


def test_a_header_cut_short_stops_instead_of_guessing():
    st, _ = _collect(FakeArchive(), header_bytes=3000)  # the extension header does not fit
    assert st["stop"] is True and any("header read" in r for r in st["stop_reasons"])


def test_epoch_columns_are_reported_not_required():
    st, _ = _collect(FakeArchive(columns=("source_id", "ra", "dec", "ref_epoch")))
    c = next(c for c in st["checks"] if c["name"].startswith("quaia_G20.5: epoch column"))
    assert c["ok"] and "ref_epoch" in c["detail"]
    st, _ = _collect(FakeArchive())
    c = next(c for c in st["checks"] if c["name"].startswith("quaia_G20.5: epoch column"))
    assert c["ok"] and "[]" in c["detail"]


def test_failed_step_is_recorded_and_nothing_replaces_it():
    st, _ = _collect(FakeArchive(fail=("zenodo",)))
    assert st["status"] == "failed" and any(k.startswith("zenodo record") for k in st["errors"])
    assert any(r.startswith("step zenodo record") for r in st["stop_reasons"])  # a step that failed is a stop reason as well, not only a status
    assert st["zenodo"]["files"] == {}  # the files are not guessed from a failed record
    assert st["vizier"]["counts"]  # the VizieR half went on
    st, _ = _collect(FakeArchive(fail=("vizier",)))
    assert st["status"] == "failed" and "vizier TAP_SCHEMA" in st["errors"] and st["vizier"]["counts"] == {}
    assert st["zenodo"]["files"]  # the Zenodo half went on


def test_xml_error_from_tap_is_an_error_not_an_empty_table():
    class XmlArchive(FakeArchive):
        def __call__(self, url, **kw):
            if url == TQ.TAP_URL:
                return _Resp(text='<?xml version="1.0"?><VOTABLE><INFO name="QUERY_STATUS" value="ERROR">bad</INFO></VOTABLE>')
            return super().__call__(url, **kw)

    st, _ = _collect(XmlArchive())
    assert "vizier TAP_SCHEMA" in st["errors"] and "XML error" in st["errors"]["vizier TAP_SCHEMA"]


def test_request_cap_stops_before_the_next_request():
    class Counting(FakeArchive):
        def __init__(self, counter, **kw):
            super().__init__(**kw)
            self.counter = counter

        def __call__(self, *a, **kw):
            self.counter.n += 1  # what throttle._log does for a real request
            return super().__call__(*a, **kw)

    counter = TQ.RequestCounter()
    archive = Counting(counter)
    st = TQ.collect(get=archive, cone=_cone, counter=counter, cap=5)
    assert counter.n <= 5 + 0 and archive.calls and len(archive.calls) == 5
    assert st["status"] == "failed" and any("CapReached" in e for e in st["errors"].values())


def test_request_counter_counts_throttle_log_and_is_idempotent(monkeypatch):
    import throttle

    base = lambda host, outcome, started: None  # noqa: E731
    monkeypatch.setattr(throttle, "_log", base)
    c1 = TQ.RequestCounter().install()
    throttle._log("h", "200", 0.0)
    throttle._log("h", "200", 0.0)
    assert c1.n == 2
    c2 = TQ.RequestCounter().install()  # a second counter takes over the same hook, it does not wrap twice
    throttle._log("h", "200", 0.0)
    assert c2.n == 1 and c1.n == 2


def test_cone_without_the_tag_stops_but_an_empty_cone_does_not():
    no_tag = lambda table, **kw: {"table": table, "answered_tables": 1, "rows": 5, "columns": [{"name": "Source", "dtype": "int64"}], "has_q": False}  # noqa: E731
    st, _ = _collect(FakeArchive(), cone=no_tag)
    assert st["stop"] is True and any("cone test" in r for r in st["stop_reasons"])
    empty = lambda table, **kw: {"table": table, "answered_tables": 0, "rows": 0, "columns": None, "has_q": None}  # noqa: E731
    st, _ = _collect(FakeArchive(), cone=empty)
    assert st["stop"] is False


def test_no_object_value_reaches_the_output(tmp_path, capsys):
    secret = 4_123_456_789_012_345_678
    st, _ = _collect(FakeArchive(), cone=lambda table, **kw: {**_cone(table), "rows": 3})
    TQ.write_outputs(tmp_path, st)
    text = "".join(p.read_text() for p in tmp_path.iterdir()) + capsys.readouterr().out
    assert str(secret) not in text
    # the files carry names, counts and sizes only
    assert set(p.name for p in tmp_path.iterdir()) == {"test_queries.json", "columns.csv", "row_counts.csv", "file_sizes.csv"}
    cols = pd.read_csv(tmp_path / "columns.csv")
    assert {"zenodo", "vizier", "vizier_cone_answer"} <= set(cols["source"])
    sizes = pd.read_csv(tmp_path / "file_sizes.csv")
    assert sorted(sizes["file"]) == ["Gaia_unWISE_AGNs.fits", "quaia_G20.0.fits", "quaia_G20.5.fits"]
    rc = pd.read_csv(tmp_path / "row_counts.csv").set_index("list_or_table")
    assert rc.loc["quaia_G20.5", "rows"] == QUAIA205 and rc.loc["J/ApJS/271/54/table1", "paper_rows"] == 1_545_514
    js = json.loads((tmp_path / "test_queries.json").read_text())
    assert js["status"] == "ok" and js["request_cap"] == TQ.REQUEST_CAP


def test_cone_test_keeps_names_dtypes_and_a_row_count_only():
    from astropy.table import Table
    from astroquery.utils import TableList

    class FakeVizier:
        def query_region(self, coords, radius, catalog):
            assert len(coords) == 2 and radius.to("deg").value == pytest.approx(TQ.CONE_RADIUS_DEG) and catalog == "J/ApJS/271/54/table1"
            t = Table({"Source": np.array([4_000_000_000_000_000_001], dtype="i8"), "_q": [1], "RA_ICRS": [150.0]})
            return TableList({"J/ApJS/271/54/table1": t})

    c = TQ.cone_test("J/ApJS/271/54/table1", vizier=FakeVizier())
    assert c["rows"] == 1 and c["has_q"] is True and [x["name"] for x in c["columns"]] == ["Source", "_q", "RA_ICRS"]
    assert "4000000000000000001" not in json.dumps(c) and "150.0" not in json.dumps(c)
    assert not any("first" in col for col in c["columns"])

    class Empty:
        def query_region(self, *a, **k):
            return TableList({})

    assert TQ.cone_test("x", vizier=Empty())["answered_tables"] == 0


def test_fixed_pre_registered_constants():
    assert TQ.SIZE_LIMIT_BYTES == 1_500_000_000 and TQ.ROW_TOLERANCE == 0.01 and TQ.REQUEST_CAP == 200
    assert TQ.ZENODO_RECORDS == {"quaia": "10403370", "shu": "6837642"}
    assert {k: v[2] for k, v in TQ.ZENODO_FILES.items()} == {"quaia_G20.5": 1_295_502, "quaia_G20.0": 755_850, "shu_c75": 2_734_464}
    assert {k: v[1] for k, v in TQ.VIZIER_LISTS.items()} == {"catnorth": 1_545_514, "catsouth": None, "catglobe": 1_889_813}
    assert TQ.VIZIER_LISTS["catsouth"][0].endswith("table3") and TQ.VIZIER_LISTS["catglobe"][0].endswith("table4")
    assert TQ.QSO_FLAG_CATALOGUE == ("I/355/gaiadr3", "QSO")


def test_the_pre_registration_states_the_same_constants():
    """The values are not copied from memory: they are read back from the pre-registration text."""
    prereg = (V2 / "benchmark" / "lowlat_qso" / "PREREG_M2_SCORING_2026-12-07.md").read_text()
    plan = (V2 / "benchmark" / "lowlat_qso" / "PLAN_M2_PUBLISHED_QSO_LISTS_2026-12-06.md").read_text()
    for needle in ("1,545,514", "1,889,813", "1,295,502", "755,850", "2,734,464", "10403370", "6837642", "J/ApJS/271/54", "table3", "table4"):
        assert needle in prereg, needle
    assert "1.5 GB" in prereg and "1.5 GB" in plan and "200" in plan


# ---- the cases the first mutation round showed were not pinned --------------------------------------------------------------------------------------------------------------
def test_each_quaia_file_is_checked_for_its_own_id_column():
    st, _ = _collect(FakeArchive(columns=("source_id", "ra", "dec"), columns20=("ra", "dec")))
    assert st["stop"] is True and any(r.startswith("quaia_G20.0: Gaia source_id") for r in st["stop_reasons"]) and not any(r.startswith("quaia_G20.5: Gaia source_id") for r in st["stop_reasons"])
    st, _ = _collect(FakeArchive(columns=("ra", "dec"), columns20=("source_id", "ra", "dec")))
    assert st["stop"] is True and any(r.startswith("quaia_G20.5: Gaia source_id") for r in st["stop_reasons"]) and not any(r.startswith("quaia_G20.0: Gaia source_id") for r in st["stop_reasons"])


def test_one_missing_position_column_is_enough_to_stop():
    for cols in (("source_id", "ra", "x"), ("source_id", "x", "dec")):
        st, _ = _collect(FakeArchive(shu_columns=cols))
        assert st["stop"] is True and any(r.startswith("shu_c75: position columns") for r in st["stop_reasons"]), cols
        st, _ = _collect(FakeArchive(columns=cols))
        assert st["stop"] is True and any(r.startswith("quaia_G20.5: position columns") for r in st["stop_reasons"]), cols
    for vcols in (("Source", "RA_ICRS"), ("Source", "DE_ICRS")):
        st, _ = _collect(FakeArchive(vcols=vcols))
        assert st["stop"] is True and any("position columns" in r for r in st["stop_reasons"]), vcols


def test_a_record_without_file_links_falls_back_to_the_records_url():
    a = FakeArchive(links=False)
    st, _ = _collect(a)
    urls = [c for c in a.calls if isinstance(c, str) and "/files/" in c]
    assert len(urls) == 3 and all(u.startswith("https://zenodo.org/records/") for u in urls) and st["stop"] is False


def test_a_file_missing_from_the_record_stops():
    for omitted in ("quaia_G20.0.fits", "Gaia_unWISE_AGNs.fits"):
        st, _ = _collect(FakeArchive(omit=(omitted,)))
        assert st["stop"] is True and any("file in the Zenodo record" in r for r in st["stop_reasons"]), omitted


def test_the_table_closest_to_the_paper_count_is_the_one_judged():
    st, _ = _collect(FakeArchive(extra_tables={"J/ApJS/271/54/table0": 12_345}))  # sorts before table1; its count is far from the paper
    assert st["stop"] is False
    c = next(c for c in st["checks"] if c["name"].startswith("catnorth: rows"))
    assert c["detail"].startswith("J/ApJS/271/54/table1:") and "table0: 12345" in c["detail"]  # all tables are listed in the detail
    assert any(c["name"].startswith("catnorth: Gaia source_id column (J/ApJS/271/54/table1)") for c in st["checks"])


def test_row_difference_is_relative_to_the_paper_value_and_signed():
    for f in (0.99005, 1.00995):  # 0.995 % either side passes (relative to the paper value, not to the count)
        st, _ = _collect(FakeArchive(quaia205=round(QUAIA205 * f)))
        assert st["stop"] is False, f
    for f, sign in ((1.012, "+1.2"), (0.988, "-1.2")):
        st, _ = _collect(FakeArchive(quaia205=round(QUAIA205 * f)))
        c = next(c for c in st["checks"] if c["name"].startswith("quaia_G20.5: rows"))
        assert not c["ok"] and f"difference {sign}" in c["detail"], (f, c["detail"])


def test_main_exit_codes_and_run_info(tmp_path, monkeypatch):
    import throttle

    monkeypatch.setattr(throttle, "install", lambda: None)
    monkeypatch.setattr(throttle, "_log", lambda host, outcome, started: None)
    real = TQ.collect
    n = {"i": 0}

    def run(archive):
        monkeypatch.setattr(TQ, "collect", lambda **kw: real(get=archive, cone=_cone, **kw))
        n["i"] += 1
        out = tmp_path / f"o{n['i']}"
        return TQ.main(["--out", str(out)]), out

    code, out = run(FakeArchive())
    assert code == 0
    info = json.loads((out / "run_info.json").read_text())
    assert info["status"] == "ok" and info["extra"]["request_cap"] == 200 and info["extra"]["stop_reasons"] == []
    code, out = run(FakeArchive(north=1_000_000))
    assert code == 2 and json.loads((out / "run_info.json").read_text())["status"] == "stop"
    code, out = run(FakeArchive(fail=("zenodo",)))
    assert code == 1 and json.loads((out / "run_info.json").read_text())["status"] == "failed"


# ---- the TAP-free route (--via cone; a new version, 2026-12-08) -----------------------------------------------------------------------------------------------------------------------
class NoTap(FakeArchive):
    """The Zenodo half answers as usual; any request to the TAP host is a test failure (the cone route must never touch it)."""

    def __call__(self, url, **kw):
        assert "tapvizier" not in url and url != TQ.TAP_URL, f"the cone route asked TAP: {url}"
        return super().__call__(url, **kw)


def _meta(name, unit="", description=""):
    return {"name": name, "dtype": "float64", "unit": unit, "description": description}


CONE_COLUMNS = [_meta("Source", "", "Gaia DR3 source identifier"), _meta("RA_ICRS", "deg", "Right ascension (ICRS)"), _meta("DE_ICRS", "deg", "Declination (ICRS)"), _meta("_q", "", "query index")]


def _cone_route(tables=None, rows=12, has_q=True):
    """A fake ``cone`` for the cone route: the answered tables of a target (the catalogue J/ApJS/271/54 answers its table1)."""
    tables = tables if tables is not None else {"J/ApJS/271/54": {"J/ApJS/271/54/table1": CONE_COLUMNS}, "J/ApJS/279/54/table3": {"J/ApJS/279/54/table3": CONE_COLUMNS}, "J/ApJS/279/54/table4": {"J/ApJS/279/54/table4": CONE_COLUMNS}}

    def cone(target, **kw):
        answered = tables.get(target, {})
        return {"table": target, "answered_tables": len(answered), "rows": rows if answered else 0, "columns": CONE_COLUMNS if answered else None, "has_q": has_q if answered else None, "tables": answered}

    return cone


def _qso_fake():
    return {"catalogue": "I/355/gaiadr3", "column": "QSO", "route": "cone", "rows": [{"table_name": "I/355/gaiadr3", "column_name": "QSO", "datatype": "int16", "unit": "", "ucd": "", "description": "Source in the QSO candidates table"}]}


def _collect_cone(archive=None, cone=None, qso=_qso_fake, **kw):
    archive = archive or NoTap()
    counter = TQ.RequestCounter()
    return TQ.collect(get=archive, counter=counter, cone=cone or _cone_route(), via="cone", qso=qso, **kw), counter, archive


def test_the_cone_route_never_asks_tap_and_says_what_it_could_not_check():
    st, _, archive = _collect_cone()
    assert not any("tapvizier" in str(c) for c in archive.calls)
    assert st["via"] == "cone" and st["vizier"]["route"] == "cone" and st["errors"] == {}
    assert st["vizier"]["counts"] == {} and sorted(st["vizier"]["columns"]) == ["J/ApJS/271/54/table1", "J/ApJS/279/54/table3", "J/ApJS/279/54/table4"]
    assert st["stop"] is False and st["status"] == "unverified"  # nothing stopped, but the row counts were not got
    assert len(st["unverified"]) == 3 and all("not obtainable without TAP" in u for u in st["unverified"])
    assert sorted(u.split(":")[0] for u in st["unverified"]) == ["catglobe", "catnorth", "catsouth"]
    assert any("catnorth" in u and "(paper 1545514)" in u for u in st["unverified"]) and any("catsouth" in u and "recorded only" in u for u in st["unverified"])
    assert st["vizier"]["qso_flag"]["rows"][0]["description"] == "Source in the QSO candidates table"
    c = st["vizier"]["columns"]["J/ApJS/271/54/table1"][1]
    assert c["column_name"] == "RA_ICRS" and c["unit"] == "deg" and c["description"] == "Right ascension (ICRS)"


def test_the_tap_route_is_unchanged_and_has_nothing_unverified():
    st, _ = _collect(FakeArchive())
    assert st["via"] == "tap" and st["vizier"]["route"] == "tap" and st["unverified"] == [] and st["status"] == "ok"


def test_the_cone_route_has_the_same_zenodo_checks_and_stops_on_them():
    st, _, _ = _collect_cone(NoTap(quaia205=QUAIA205 * 2))
    assert st["status"] == "stop" and any("quaia_G20.5: rows within 1 %" in r for r in st["stop_reasons"])


def test_a_table_that_no_test_cone_answered_cannot_be_shown_to_exist_and_stops():
    only_north = {"J/ApJS/271/54": {"J/ApJS/271/54/table1": CONE_COLUMNS}, "J/ApJS/279/54/table4": {"J/ApJS/279/54/table4": CONE_COLUMNS}}
    st, _, _ = _collect_cone(cone=_cone_route(tables=only_north))
    assert st["status"] == "stop" and any(r.startswith("catsouth: table in VizieR") and "not verified" in r for r in st["stop_reasons"])


def test_the_cone_route_checks_the_columns_of_every_answered_table_of_a_target():
    two = {"J/ApJS/271/54": {"J/ApJS/271/54/table1": CONE_COLUMNS, "J/ApJS/271/54/table2": [_meta("RA_ICRS"), _meta("DE_ICRS")]},  # table2 has no Gaia id column
           "J/ApJS/279/54/table3": {"J/ApJS/279/54/table3": CONE_COLUMNS}, "J/ApJS/279/54/table4": {"J/ApJS/279/54/table4": CONE_COLUMNS}}
    st, _, _ = _collect_cone(cone=_cone_route(tables=two))
    assert st["status"] == "stop" and any("Gaia source_id column (J/ApJS/271/54/table2)" in r for r in st["stop_reasons"])
    assert not any("(J/ApJS/271/54/table1)" in r for r in st["stop_reasons"])


def test_the_cone_route_still_stops_on_a_missing_tag_and_a_failed_step_is_not_replaced():
    st, _, _ = _collect_cone(cone=_cone_route(has_q=False))
    assert st["status"] == "stop" and any("cone test" in r for r in st["stop_reasons"])

    def boom(target, **kw):
        raise ConnectionError("mirror down")

    st, _, _ = _collect_cone(cone=boom)
    assert st["status"] == "failed" and set(st["errors"]) == {f"vizier cone {t}" for t, _ in TQ.VIZIER_LISTS.values()}  # nothing replaces a failed cone
    st, _, _ = _collect_cone(qso=lambda: (_ for _ in ()).throw(ConnectionError("no")))
    assert st["status"] == "failed" and "vizier QSO flag description" in st["errors"]


def test_the_cone_route_counts_against_the_cap_before_each_request():
    st, _, _ = _collect_cone(cone=_cone_route(), cap=0)
    assert st["status"] == "failed" and all("CapReached" in e for e in st["errors"].values())  # the cap of 0 stops every step, Zenodo and cones alike
    assert {f"vizier cone {t}" for t, _ in TQ.VIZIER_LISTS.values()} | {"vizier QSO flag description"} <= set(st["errors"])  # the cone and QSO steps are among the refused ones


def test_the_cone_route_output_names_its_route_and_keeps_units_and_descriptions(tmp_path, capsys):
    st, _, _ = _collect_cone()
    TQ.write_outputs(tmp_path, st)
    out = capsys.readouterr().out
    assert "UNVERIFIED (cone route)" in out and "route cone" in out and "status unverified" in out
    cols = pd.read_csv(tmp_path / "columns.csv", keep_default_na=False)
    v = cols[cols["source"] == "vizier_cone_route"]
    assert set(v["list_or_table"]) == {"J/ApJS/271/54/table1", "J/ApJS/279/54/table3", "J/ApJS/279/54/table4"} and "vizier_cone_answer" not in set(cols["source"]) and "vizier" not in set(cols["source"])
    assert v[(v["list_or_table"] == "J/ApJS/279/54/table3") & (v["column"] == "DE_ICRS")]["description"].iloc[0] == "Declination (ICRS)"
    assert json.loads((tmp_path / "test_queries.json").read_text())["via"] == "cone"
    assert pd.read_csv(tmp_path / "row_counts.csv").set_index("list_or_table").index.tolist() == ["quaia_G20.5", "quaia_G20.0", "shu_c75"]  # no VizieR count exists


def test_via_must_be_a_known_route():
    with pytest.raises(ValueError, match="via must be"):
        TQ.collect(get=FakeArchive(), counter=TQ.RequestCounter(), cone=_cone, via="mirror")


def test_cone_test_records_units_and_descriptions_of_every_answered_table_and_no_value():
    from astropy.table import Column, Table
    from astroquery.utils import TableList

    class FakeVizier:
        def query_region(self, coords, radius, catalog):
            a = Table({"Source": Column(np.array([4_000_000_000_000_000_001], dtype="i8"), description="Gaia source id"), "_q": [1], "RA_ICRS": Column([150.123456], unit="deg", description="Right ascension")})
            b = Table({"DE_ICRS": Column([-45.5], unit="deg", description="Declination"), "_q": [1]})
            return TableList({"J/X/1/table1": a, "J/X/1/table2": b})

    c = TQ.cone_test("J/X/1", vizier=FakeVizier())
    assert set(c["tables"]) == {"J/X/1/table1", "J/X/1/table2"}
    ra = next(x for x in c["tables"]["J/X/1/table1"] if x["name"] == "RA_ICRS")
    assert ra == {"name": "RA_ICRS", "dtype": "float64", "unit": "deg", "description": "Right ascension"}
    assert next(x for x in c["tables"]["J/X/1/table1"] if x["name"] == "Source")["description"] == "Gaia source id"
    text = json.dumps(c)
    assert "4000000000000000001" not in text and "150.123456" not in text and "-45.5" not in text


def test_qso_flag_cone_keeps_the_description_and_drops_the_values():
    from astropy.table import Column, Table
    from astroquery.utils import TableList

    class FakeVizier:
        def query_region(self, coords, radius, catalog):
            assert catalog == "I/355/gaiadr3" and radius.to("deg").value == pytest.approx(TQ.CONE_RADIUS_DEG)
            assert (coords.ra.deg, coords.dec.deg) == pytest.approx(TQ.CONE_POSITIONS[0]) and TQ.CONE_POSITIONS[0] == (180.0, 30.0)  # the fixed northern position: high latitude, rows for sure
            return TableList({"I/355/gaiadr3": Table({"QSO": Column(np.array([1, 0, 0], dtype="i2"), description="Flag indicating the availability of additional information in the QSO candidates table")})})

    q = TQ.qso_flag_cone(vizier=FakeVizier())
    assert q["route"] == "cone" and q["rows"] == [{"table_name": "I/355/gaiadr3", "column_name": "QSO", "datatype": "int16", "unit": "", "ucd": "", "description": "Flag indicating the availability of additional information in the QSO candidates table"}]

    class Without:
        def query_region(self, *a, **k):
            return TableList({"I/355/gaiadr3": Table({"other": [1]})})

    assert TQ.qso_flag_cone(vizier=Without())["rows"] == []  # no QSO column in the answer: reported as empty, not invented


def test_main_via_cone_exit_code_3_and_run_info(tmp_path, monkeypatch):
    import throttle

    monkeypatch.setattr(throttle, "install", lambda: None)
    monkeypatch.setattr(throttle, "_log", lambda host, outcome, started: None)
    real = TQ.collect
    seen = {}

    def fake(**kw):
        seen.update(via=kw.get("via"))
        return real(get=NoTap(), cone=_cone_route(), qso=_qso_fake, **kw)

    monkeypatch.setattr(TQ, "collect", fake)
    assert TQ.main(["--out", str(tmp_path / "o"), "--via", "cone"]) == 3 and seen["via"] == "cone"
    info = json.loads((tmp_path / "o" / "run_info.json").read_text())
    assert info["status"] == "unverified" and info["extra"]["via"] == "cone" and len(info["extra"]["unverified"]) == 3
    with pytest.raises(SystemExit):
        TQ.main(["--out", str(tmp_path / "o2"), "--via", "mirror"])
    # the default route is TAP
    monkeypatch.setattr(TQ, "collect", lambda **kw: real(get=FakeArchive(), cone=_cone, **kw))
    assert TQ.main(["--out", str(tmp_path / "o3")]) == 0 and json.loads((tmp_path / "o3" / "run_info.json").read_text())["extra"]["via"] == "tap"
