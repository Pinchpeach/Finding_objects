"""VizieR's QUERY_STATUS = ERROR answer is a failure with the server's sentence, whatever the astroquery version (defect O1, 2026-12-12).

Nothing is requested: the answers are made up in the test (the layout is the one of astroquery's own test file ``no_server_error.xml``).  "0.4.11" is emulated by switching off
the check that 0.4.12 added (``_raise_error_on_server_error``), which is the only difference that matters here.
"""

from __future__ import annotations

import io
import sys
from pathlib import Path

import pandas as pd
import pytest

GET = Path(__file__).resolve().parents[2] / "Get_data"
sys.path.insert(0, str(GET))
import vizier_status as VS  # noqa: E402

NS_ERROR = """<?xml version="1.0" encoding="UTF-8"?>
<ns0:VOTABLE xmlns:ns0="http://www.ivoa.net/xml/VOTable/v1.3" version="1.4">
  <ns0:DESCRIPTION>VizieR Astronomical Server vizier.cds.unistra.fr</ns0:DESCRIPTION>
  <ns0:INFO ID="Error" name="Error" value="The database is not currently reachable." />
  <ns0:INFO name="Error" value=" " />
  <ns0:INFO name="Error" value=" -- no connection" />
  <ns0:INFO name="QUERY_STATUS" value="ERROR">

 -- no connection
 Report from: stdb_pg,     Status: STDB_ERR
Postgres connect error
</ns0:INFO>
  <ns0:RESOURCE>
</ns0:RESOURCE>
</ns0:VOTABLE>
"""

PLAIN_ERROR = '<?xml version="1.0"?><VOTABLE><RESOURCE type="results"><INFO name="QUERY_STATUS" value="ERROR">\n\n Catalog J/X/1 is not served here\nmore text</INFO></RESOURCE></VOTABLE>'


def votable(rows: int, status: str | None = "OK") -> bytes:
    """A VizieR-like answer: one table of ``rows`` rows, with (or without) a QUERY_STATUS INFO."""
    from astropy.io.votable import from_table, writeto
    from astropy.table import Table

    vot = from_table(Table({"Source": list(range(rows)), "Name": ["ERROR"] * rows}))  # a cell that says ERROR is data, not a status
    if status is not None:
        from astropy.io.votable.tree import Info

        vot.resources[0].infos.append(Info(name="QUERY_STATUS", value=status))
    buf = io.BytesIO()
    writeto(vot, buf)
    return buf.getvalue()


class Resp:
    def __init__(self, content):
        self.content = content if isinstance(content, bytes) else content.encode()
        self.status_code = 200


# ------------------------------------------------------------------------------------------------------------------------------ the status reader
def test_the_sentence_is_the_first_error_info_of_a_namespaced_answer():
    assert VS.server_error(NS_ERROR) == "The database is not currently reachable."
    assert VS.server_error(NS_ERROR.encode()) == "The database is not currently reachable."


def test_without_an_error_info_the_first_line_of_the_status_text_is_the_sentence():
    assert VS.server_error(PLAIN_ERROR) == "Catalog J/X/1 is not served here"


def test_a_status_error_without_any_message_is_still_an_error():
    got = VS.server_error('<VOTABLE><INFO name="QUERY_STATUS" value="ERROR"/></VOTABLE>')
    assert got is not None and "no message" in got


def test_the_status_value_is_read_in_any_case_and_the_sentence_is_cut_at_300_characters():
    assert VS.server_error('<VOTABLE><INFO name="Error" value="x"/><INFO name="QUERY_STATUS" value="error"/></VOTABLE>') == "x"
    long = "y" * 1000
    assert VS.server_error(f'<VOTABLE><INFO name="QUERY_STATUS" value="ERROR">{long}</INFO></VOTABLE>') == "y" * 300


def test_other_answers_are_not_errors():
    assert VS.server_error(votable(3)) is None  # QUERY_STATUS OK, and a cell that says ERROR
    assert VS.server_error(votable(0)) is None  # no row: an empty answer is not an error
    assert VS.server_error(votable(2, status=None)) is None
    assert VS.server_error('<VOTABLE><INFO name="QUERY_STATUS" value="OVERFLOW"/></VOTABLE>') is None  # only ERROR
    assert VS.server_error(b"") is None and VS.server_error(None) is None
    assert VS.server_error("<html><body>QUERY_STATUS ERROR: maintenance</body></html>") is None  # not a VOTable: astroquery's own handling decides
    # an Error INFO with another (or no) status is not a failure: the layout of such an answer is not known (module docstring)
    assert VS.server_error('<VOTABLE><INFO name="Error" value="something"/><INFO name="QUERY_STATUS" value="OK"/></VOTABLE>') is None
    assert VS.server_error('<VOTABLE><INFO name="Error" value="something"/></VOTABLE>') is None


def test_an_answer_cut_after_the_error_info_is_still_an_error_and_one_cut_before_it_is_not():
    cut = NS_ERROR[: NS_ERROR.index("<ns0:RESOURCE>")]
    assert VS.server_error(cut) == "The database is not currently reachable."
    assert VS.server_error(votable(5)[:200]) is None


def test_the_status_is_read_in_the_resource_too_and_a_long_table_is_not_a_problem():
    body = votable(2).decode()
    inside = body.replace("<TABLE", '<INFO name="QUERY_STATUS" value="ERROR">in the resource</INFO><TABLE', 1)
    assert VS.server_error(inside) == "in the resource"
    big = votable(20000)
    assert VS.server_error(big) is None  # QUERY_STATUS OK and 20000 cells that say ERROR: parsed once, found fine


def test_an_answer_that_does_not_mention_a_status_is_not_parsed_at_all(monkeypatch):
    # speed: a long table without a QUERY_STATUS is the common answer; reading it once for astroquery is enough
    def boom(*a, **k):
        raise AssertionError("parsed")

    monkeypatch.setattr(VS.ET, "iterparse", boom)
    assert VS.server_error(votable(50, status=None)) is None  # the cells say ERROR, there is no QUERY_STATUS
    assert VS.server_error(b'<VOTABLE><INFO name="QUERY_STATUS" value="OK"/></VOTABLE>') is None  # no word "error" at all


# ------------------------------------------------------------------------------------------------------------------------------ the client
def test_the_checking_client_raises_the_servers_sentence_and_hands_other_answers_to_astroquery():
    v = VS.new_vizier(columns=["**"], row_limit=-1)
    with pytest.raises(VS.VizierServerError, match="database is not currently reachable") as ei:
        v._parse_result(Resp(NS_ERROR))
    assert ei.value.sentence == "The database is not currently reachable."
    res = v._parse_result(Resp(votable(3)))
    assert len(res) == 1 and len(res[0]) == 3  # what astroquery returns, unchanged
    assert len(v._parse_result(Resp(votable(0)))) == 0  # an empty answer: no table, no error


def test_the_object_is_a_vizier_with_the_arguments_it_was_given_and_a_call_makes_another_checking_one():
    from astroquery.vizier import VizierClass

    v = VS.new_vizier(columns=["**"], row_limit=-1)
    assert isinstance(v, VizierClass) and v.ROW_LIMIT == -1 and v.columns == ["**"]
    assert isinstance(v(columns=["*"]), type(v))  # astroquery's own ``Vizier(...)`` copy keeps the class


def test_astroquery_0_4_11_read_the_error_as_no_rows_and_the_checking_client_does_not(monkeypatch):
    from astroquery.vizier import VizierClass

    monkeypatch.setattr(VizierClass, "_raise_error_on_server_error", lambda self, vo_tree: None, raising=False)  # 0.4.11 had no such check
    plain = VizierClass(columns=["**"], row_limit=-1)
    assert len(plain._parse_result(Resp(NS_ERROR))) == 0  # the silent failure: an error answer reads as "no rows"
    with pytest.raises(VS.VizierServerError, match="not currently reachable"):
        VS.new_vizier(columns=["**"], row_limit=-1)._parse_result(Resp(NS_ERROR))


def test_astroquery_0_4_12_with_cache_off_would_lose_the_sentence_and_the_checking_client_keeps_it(monkeypatch):
    # 0.4.12 deletes the cache file of the query before it raises; with cache=False there is none (the 2.60.0 call): the sentence is lost behind another error
    from astroquery.vizier import VizierClass

    if not hasattr(VizierClass, "_raise_error_on_server_error"):
        pytest.skip("this astroquery has no status check at all")
    plain = VizierClass(columns=["**"], row_limit=-1)
    with pytest.raises(Exception):  # 0.4.12 fails loudly: with the sentence or, with no cache file to delete, with another error (which one is not asserted: it depends on the version)
        plain._parse_result(Resp(NS_ERROR))
    with pytest.raises(VS.VizierServerError, match="not currently reachable"):
        VS.new_vizier(columns=["**"], row_limit=-1)._parse_result(Resp(NS_ERROR))


def test_a_test_double_in_place_of_vizier_is_returned_as_it_is(monkeypatch):
    import astroquery.vizier as av

    class Fake:
        def __init__(self, **kw):
            self.kw = kw

    monkeypatch.setattr(av, "Vizier", Fake)
    f = VS.new_vizier(columns=["a"])
    assert isinstance(f, Fake) and f.kw == {"columns": ["a"]}


def test_the_astroquery_version_is_a_string():
    v = VS.astroquery_version()
    assert isinstance(v, str) and v and v[0].isdigit()


# ------------------------------------------------------------------------------------------------------------------------------ the collectors that use it
def _patch_request(monkeypatch, content):
    from astroquery.vizier import VizierClass

    seen = []

    def request(self, *a, **k):
        seen.append(k.get("cache"))
        return Resp(content)

    monkeypatch.setattr(VizierClass, "_request", request)
    return seen


@pytest.fixture
def cu():
    import _catalog_utils

    return _catalog_utils


def test_a_cone_search_of_an_error_answer_raises_instead_of_returning_no_rows(monkeypatch, cu):
    seen = _patch_request(monkeypatch, NS_ERROR)
    with pytest.raises(VS.VizierServerError, match="not currently reachable"):
        cu.vizier_cone("II/246/out", 10.0, 20.0, 1.0)
    assert seen == [False]  # cache=False still reaches the request (2.60.0)


def test_a_cone_search_of_an_answer_with_rows_or_without_is_as_before(monkeypatch, cu):
    _patch_request(monkeypatch, votable(3))
    got = cu.vizier_cone("II/246/out", 10.0, 20.0, 1.0)
    assert isinstance(got, pd.DataFrame) and len(got) == 3
    _patch_request(monkeypatch, votable(0))
    assert cu.vizier_cone("II/246/out", 10.0, 20.0, 1.0) is None  # the service answered and had no row: empty, not a failure
    assert cu.id_cone("X", "II/246/out", ["Source"], ["RA"], ["DE"], 10.0, 20.0, 1.0).empty


def test_the_planetary_nebula_spectra_query_records_an_error_not_zero_spectra(monkeypatch):
    import pn_spectroscopy as pn

    main = pd.DataFrame({"PNG": ["001.0+01.0"], "RAJ2000": [10.0], "DEJ2000": [20.0]})
    monkeypatch.setattr(pn, "vizier_cone", lambda *a, **k: main)

    class Boom:
        def query_constraints(self, **k):
            raise VS.VizierServerError("the database is not currently reachable.")

    monkeypatch.setattr(VS, "new_vizier", lambda **k: Boom())
    out = pn.fetch(10.0, 20.0, 1.0)
    assert out["pn_query_status"].iloc[0] == "error:VizierServerError" and pd.isna(out["pn_spectra_count"].iloc[0])
