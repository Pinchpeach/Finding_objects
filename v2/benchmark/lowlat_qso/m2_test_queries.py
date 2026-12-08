#!/usr/bin/env python3
"""M2 test queries (PREREG_M2_SCORING_2026-12-07.md section 10 step 3; PLAN_M2_PUBLISHED_QSO_LISTS_2026-12-06.md sections 7 and 10): column names, row counts and file sizes of the
published quasar lists, BEFORE the main collection.  No object value is kept or printed.

    python m2_test_queries.py --out DIR [--request-cap 200] [--header-bytes 262144] [--via tap|cone]

What it asks (about 20 requests, counted through ``Get_data/throttle._log``; the cap of 200 of the approved scope includes them):

* Zenodo record metadata (``/api/records/<id>``) of 10403370 (Quaia v1.0.0) and 6837642 (Shu+2019 C75): file names, byte sizes, checksums.  The sizes of the three files the
  collection needs (``quaia_G20.5.fits``, ``quaia_G20.0.fits``, ``Gaia_unWISE_AGNs.fits``) are added up and compared with the 1.5 GB limit of the approved scope (decimal GB: 1.5e9 bytes).
* The first ``--header-bytes`` of each of those three files (an HTTP ``Range`` request; the FITS headers only): row count (``NAXIS2``), column names, formats and units of the first BINTABLE.
  Nothing after the headers is read, and a server that ignores ``Range`` is cut off after the same number of bytes.
* VizieR TAP (``tapvizier.cds.unistra.fr``): the table names of ``J/ApJS/271/54`` (CatNorth) and ``J/ApJS/279/54`` (CatSouth ``table3``, CatGlobe ``table4``) and their column metadata
  (``TAP_SCHEMA``), ``SELECT COUNT(*)`` per table, and the description of the column ``QSO`` of ``I/355/gaiadr3`` (the meaning of the ``gaia_qsocand`` flag, PREREG section 3.3).
* One multi-position cone request per table through astroquery (two fixed positions, radius 0.3 deg) to see the columns of an answer and whether the multi-target tag ``_q`` comes back
  (the main collection reads rows by it).  Only the column names, the dtypes and the number of rows are kept; no row is written.

What it decides (PLAN section 10; the stop conditions are the pre-registered ones, nothing is adapted): ``stop`` is true when a row count is more than 1 % from the paper value
(CatNorth 1,545,514; CatGlobe 1,889,813; Quaia 1,295,502 and 755,850; Shu 2,734,464; CatSouth is only recorded), when a file or table is missing, when a list that is read by identifier
shows no candidate for the Gaia ``source_id`` column, when no right-ascension / declination candidate exists, when a header was not fully read, or when the three files together are
larger than 1.5 GB.  The tool still writes everything it got and exits with 2 on a stop condition, 1 when a step failed (nothing is substituted for a failed step) and 3 when nothing stopped
but something could not be checked (``unverified``, the cone route only).  Column
candidates are found by NAME PATTERNS only to decide the stop; the names the collection uses are the ones written into ADDENDUM 1 after a person has read ``columns.csv``.  An epoch
column is reported when one exists; a list without one is judged by hand against the paper (Gaia DR3 positions are at epoch 2016.0).

``--via cone`` (new version, 2026-12-08; run only by a separate decision, never as an automatic replacement of a failed TAP step, PREREG section 10): the VizieR part without TAP.  Tables, columns, units and
descriptions are read from the FIELDs of the answers of the same multi-position cones the main collection sends (astroquery asks ``-out.meta=huD``), the ``QSO`` description from a small cone on
``I/355/gaiadr3`` (its few rows are dropped unread).  The row counts of the VizieR tables cannot be got this way -- no TAP-free way is documented in anything read for this version (the CDS
documentation pages were unreachable on 2026-12-08) -- so the 1 % rule is NOT applied to them and ``unverified`` says so; a table whose cones returned no row cannot be shown to exist and is a stop.
The result carries ``via`` and the columns of this route are labelled ``vizier_cone_route`` in ``columns.csv``.

Output (``DIR``): ``test_queries.json`` (everything), ``columns.csv`` (list, table or file, column, format or datatype, unit, ucd, description), ``row_counts.csv``,
``file_sizes.csv``, ``run_info.json``.  The three small tables are also printed between ``=== <file> ===`` markers so that a job log carries them.
"""

from __future__ import annotations

import argparse
import io
import json
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
V2 = HERE.parents[1]
sys.path.insert(0, str(V2 / "Get_data"))
sys.path.insert(0, str(V2 / "benchmark"))

# the approved scope (relayed by the evaluation session) and the paper values (PREREG section 3.2; PLAN section 10)
SIZE_LIMIT_BYTES = 1_500_000_000
ROW_TOLERANCE = 0.01
REQUEST_CAP = 200
HEADER_BYTES = 262_144
ZENODO_RECORDS = {"quaia": "10403370", "shu": "6837642"}
ZENODO_FILES = {  # list name -> (record key, file name, paper rows, read by Gaia source_id)
    "quaia_G20.5": ("quaia", "quaia_G20.5.fits", 1_295_502, True),
    "quaia_G20.0": ("quaia", "quaia_G20.0.fits", 755_850, True),
    "shu_c75": ("shu", "Gaia_unWISE_AGNs.fits", 2_734_464, False),
}
VIZIER_CATALOGUES = {"catnorth": "J/ApJS/271/54", "catsouth_catglobe": "J/ApJS/279/54"}
VIZIER_LISTS = {  # list name -> (TAP table name or None = the table(s) of the catalogue, paper rows)
    "catnorth": ("J/ApJS/271/54", 1_545_514),
    "catsouth": ("J/ApJS/279/54/table3", None),  # no paper value: recorded only
    "catglobe": ("J/ApJS/279/54/table4", 1_889_813),
}
MAX_TABLES_PER_CATALOGUE = 6
QSO_FLAG_CATALOGUE = ("I/355/gaiadr3", "QSO")
TAP_URL = "https://tapvizier.cds.unistra.fr/TAPVizieR/tap/sync"
CONE_POSITIONS = ((180.0, 30.0), (0.0, -45.0))  # fixed, not sample objects: one in the north, one in the south, both at high latitude
CONE_RADIUS_DEG = 0.3
ID_PATTERN = re.compile(r"^(source_?id|source|gaia(_?dr3)?(_?source)?(_?id)?)$", re.I)  # includes "Gaia" (CatNorth) and "GaiaDR3" (CatSouth, CatGlobe): the cone-route run of 2026-12-08 stopped on these two names
RA_PATTERN = re.compile(r"^(ra|raj2000|ra_icrs|ra_deg|_raj2000|ra_?gaia)$", re.I)
DEC_PATTERN = re.compile(r"^(dec|dej2000|de_icrs|dec_icrs|dec_deg|_dej2000|de|dec_?gaia)$", re.I)
EPOCH_PATTERN = re.compile(r"epoch|^ep$|^ep[_0-9]|ref_epoch", re.I)
BLOCK = 2880


# --- the HTTP layer (injectable; the tests pass fakes) -------------------------------------------------------------------------------------------------------------------------------
def http_get(url, *, params=None, headers=None, stream=False, timeout=120):
    import requests

    return requests.get(url, params=params, headers=headers, stream=stream, timeout=timeout)


class RequestCounter:
    """Counts the requests the throttle layer logs (``Get_data/throttle._log`` is called once per request, mirrors included)."""

    def __init__(self):
        self.n = 0

    def install(self):
        """Hook ``throttle._log`` once; a later counter takes over the same hook (the wrapper reads the current counter, it is not wrapped twice)."""
        import throttle

        if getattr(throttle._log, "_m2_counting", None) is not None:
            throttle._log._m2_counting = self
            return self
        inner = throttle._log

        def counting(host, outcome, started):
            counting._m2_counting.n += 1
            return inner(host, outcome, started)

        counting._m2_counting = self
        throttle._log = counting
        return self


class CapReached(RuntimeError):
    pass


def check_cap(counter, cap):
    if counter is not None and counter.n >= cap:
        raise CapReached(f"request cap {cap} reached ({counter.n} requests); nothing more is asked")


# --- FITS headers (no astropy: the first bytes of a file only) ------------------------------------------------------------------------------------------------------------------------
def _card_value(text: str):
    text = text.strip()
    if text.startswith("'"):
        i, out = 1, []
        while i < len(text):
            if text[i] == "'":
                if i + 1 < len(text) and text[i + 1] == "'":
                    out.append("'")
                    i += 2
                    continue
                break
            out.append(text[i])
            i += 1
        return "".join(out).rstrip()
    value = text.split("/", 1)[0].strip()
    if value in ("T", "F"):
        return value == "T"
    for conv in (int, lambda v: float(v.replace("D", "E"))):
        try:
            return conv(value)
        except ValueError:
            continue
    return value


def parse_fits_headers(data: bytes, max_hdus: int = 2):
    """(list of header dicts, status).  Status ``ok`` when ``max_hdus`` headers were read, ``truncated`` when the bytes ended inside a header or before the next one starts."""
    pos, hdus = 0, []
    while len(hdus) < max_hdus:
        header, ended = {}, False
        while not ended:
            block = data[pos : pos + BLOCK]
            if len(block) < BLOCK:
                return hdus, "truncated"
            pos += BLOCK
            for i in range(0, BLOCK, 80):
                card = block[i : i + 80].decode("ascii", "replace")
                key = card[:8].strip()
                if key == "END":
                    ended = True
                    break
                if card[8:10] == "= ":
                    header[key] = _card_value(card[10:])
        hdus.append(header)
        naxis, size = int(header.get("NAXIS", 0) or 0), 0
        if naxis:
            n = 1
            for k in range(1, naxis + 1):
                n *= int(header.get(f"NAXIS{k}", 0) or 0)
            size = abs(int(header.get("BITPIX", 8))) // 8 * int(header.get("GCOUNT", 1)) * (n + int(header.get("PCOUNT", 0)))
        pos += -(-size // BLOCK) * BLOCK  # bytes past the end of ``data`` are caught by the short block of the next round
    return hdus, "ok"


def bintable_summary(hdus):
    """Rows and columns of the first BINTABLE among the headers: dict(rows, columns=[{name, form, unit}]) or None."""
    for h in hdus:
        if str(h.get("XTENSION", "")).strip().upper() == "BINTABLE":
            n = int(h.get("TFIELDS", 0))
            cols = [{"name": str(h.get(f"TTYPE{i}", "")), "form": str(h.get(f"TFORM{i}", "")), "unit": str(h.get(f"TUNIT{i}", ""))} for i in range(1, n + 1)]
            return {"rows": int(h.get("NAXIS2", -1)), "columns": cols, "extname": str(h.get("EXTNAME", ""))}
    return None


def read_head(get, url: str, nbytes: int):
    """The first ``nbytes`` of a file: (bytes, status code, Content-Range header, Content-Length header).  A server that ignores Range is closed after ``nbytes`` bytes."""
    r = get(url, headers={"Range": f"bytes=0-{nbytes - 1}"}, stream=True, timeout=120)
    try:
        r.raise_for_status()
        buf = bytearray()
        for chunk in r.iter_content(chunk_size=65536):
            buf += chunk
            if len(buf) >= nbytes:
                break
        return bytes(buf[:nbytes]), r.status_code, r.headers.get("Content-Range"), r.headers.get("Content-Length")
    finally:
        r.close()


# --- Zenodo -----------------------------------------------------------------------------------------------------------------------------------------------------------------------------
def zenodo_record(get, record_id: str) -> dict:
    r = get(f"https://zenodo.org/api/records/{record_id}", timeout=120)
    r.raise_for_status()
    js = r.json()
    files = []
    for f in js.get("files", []) or []:
        name = f.get("key") or f.get("filename") or f.get("id")
        link = (f.get("links") or {}).get("self") or f"https://zenodo.org/records/{record_id}/files/{name}"
        files.append({"name": name, "size": int(f.get("size", f.get("filesize", -1))), "checksum": f.get("checksum"), "url": link})
    meta = js.get("metadata", {}) or {}
    return {"record": record_id, "title": meta.get("title"), "version": meta.get("version"), "doi": js.get("doi") or meta.get("doi"), "files": files}


def zenodo_file_info(get, record: dict, name: str, header_bytes: int) -> dict:
    f = next((x for x in record["files"] if x["name"] == name), None)
    if f is None:
        return {"name": name, "present": False, "files_in_record": [x["name"] for x in record["files"]]}
    info = {"name": name, "present": True, "size": f["size"], "checksum": f["checksum"], "url": f["url"]}
    data, code, crange, clen = read_head(get, f["url"], header_bytes)
    hdus, status = parse_fits_headers(data)
    info.update(status_code=code, content_range=crange, content_length=clen, bytes_read=len(data), header_status=status, summary=bintable_summary(hdus))
    if crange and "/" in crange:
        try:
            info["size_from_range"] = int(crange.rsplit("/", 1)[1])
        except ValueError:
            pass
    return info


# --- VizieR TAP -------------------------------------------------------------------------------------------------------------------------------------------------------------------------
def tap_query(get, sql: str) -> pd.DataFrame:
    r = get(TAP_URL, params={"REQUEST": "doQuery", "LANG": "ADQL", "FORMAT": "csv", "QUERY": sql}, timeout=300)
    r.raise_for_status()
    text = r.text
    if "<VOTABLE" in text[:500] or "<?xml" in text[:100]:
        head = re.sub(r"\s+", " ", text[:300])
        raise RuntimeError(f"TAP answered an XML error, not CSV: {head}")
    return pd.read_csv(io.StringIO(text), dtype=str, keep_default_na=False)


def tap_tables_and_columns(get, counter, cap):
    like = " OR ".join(f"table_name LIKE '{c}%'" for c in VIZIER_CATALOGUES.values())
    check_cap(counter, cap)
    tables = tap_query(get, f"SELECT table_name FROM TAP_SCHEMA.tables WHERE {like}")
    check_cap(counter, cap)
    columns = tap_query(get, f"SELECT table_name, column_name, datatype, unit, ucd, description FROM TAP_SCHEMA.columns WHERE {like}")
    return tables, columns


def tap_count(get, table: str) -> int:
    df = tap_query(get, f'SELECT COUNT(*) AS n FROM "{table}"')
    return int(float(df["n"].iloc[0]))


def tap_qso_flag(get) -> dict:
    cat, col = QSO_FLAG_CATALOGUE
    df = tap_query(get, f"SELECT table_name, column_name, datatype, unit, ucd, description FROM TAP_SCHEMA.columns WHERE table_name = '{cat}' AND column_name = '{col}'")
    return {"catalogue": cat, "column": col, "rows": df.to_dict("records")}


def cone_test(table: str, positions=CONE_POSITIONS, radius_deg=CONE_RADIUS_DEG, vizier=None) -> dict:
    """One multi-position request (what the main collection sends).  Keeps column names, dtypes and the number of rows; the rows themselves are dropped."""
    from astropy.coordinates import SkyCoord
    import astropy.units as u

    if vizier is None:
        from astroquery.vizier import Vizier

        vizier = Vizier(columns=["**"], row_limit=-1)
        vizier.TIMEOUT = 300
    coords = SkyCoord([p[0] for p in positions] * u.deg, [p[1] for p in positions] * u.deg)
    res = vizier.query_region(coords, radius=radius_deg * u.deg, catalog=table)
    if not len(res):
        return {"table": table, "answered_tables": 0, "rows": 0, "columns": None, "has_q": None}
    t = res[0]
    return {"table": table, "answered_tables": len(res), "rows": int(len(t)), "columns": [{"name": c, "dtype": str(t[c].dtype)} for c in t.colnames], "has_q": "_q" in t.colnames,
            "tables": {name: [_column_meta(tb[c]) for c in tb.colnames] for name, tb in zip(res.keys(), res.values())}}  # TableList: keys() and values(), no items()


def _column_meta(col) -> dict:
    """Name, dtype, unit and description of a column of an answer (the FIELD of the VOTable: astroquery asks for ``-out.meta=huD``); never a value."""
    return {"name": col.name, "dtype": str(col.dtype), "unit": str(col.unit or ""), "description": str(getattr(col, "description", "") or "")}


def qso_flag_cone(vizier=None, position=CONE_POSITIONS[0], radius_deg=CONE_RADIUS_DEG) -> dict:
    """The description of the Gaia DR3 ``QSO`` column from the FIELD of a small data answer (the cone route has no TAP_SCHEMA).  The few rows that come back are dropped unread."""
    from astropy.coordinates import SkyCoord
    import astropy.units as u

    cat, col = QSO_FLAG_CATALOGUE
    if vizier is None:
        from astroquery.vizier import Vizier

        vizier = Vizier(columns=[col], row_limit=5)
        vizier.TIMEOUT = 300
    res = vizier.query_region(SkyCoord(position[0] * u.deg, position[1] * u.deg), radius=radius_deg * u.deg, catalog=cat)
    found = [(name, tb[col]) for name, tb in zip(res.keys(), res.values()) if col in tb.colnames]
    rows = [{"table_name": name, "column_name": col, "datatype": str(c.dtype), "unit": str(c.unit or ""), "ucd": "", "description": str(getattr(c, "description", "") or "")} for name, c in found]
    return {"catalogue": cat, "column": col, "rows": rows, "route": "cone"}


# --- the decision (pure) ----------------------------------------------------------------------------------------------------------------------------------------------------------------
def candidates(names, pattern) -> list[str]:
    return [n for n in names if pattern.match(str(n))]


def rel_diff(count, paper):
    return None if paper is None or count is None or paper <= 0 else (count - paper) / paper


def evaluate(state: dict) -> tuple[list[dict], list[str]]:
    """The pre-registered stop conditions (PLAN section 10) over the collected state.  Returns (checks, stop reasons); a check is {name, ok, detail}."""
    checks: list[dict] = []

    def add(name, ok, detail):
        checks.append({"name": name, "ok": bool(ok), "detail": detail})

    z = state.get("zenodo", {})
    total, needed_sizes = 0, True
    for name, (_, fname, paper, by_id) in ZENODO_FILES.items():
        info = z.get("files", {}).get(name)
        if info is None or not info.get("present"):
            add(f"{name}: file in the Zenodo record", False, "the file is not in the record" if info else "not collected")
            needed_sizes = False
            continue
        total += info["size"]
        add(f"{name}: file in the Zenodo record", True, f"{info['size']} bytes")
        s = info.get("summary")
        if info.get("header_status") != "ok" or s is None:
            add(f"{name}: header read", False, f"header status {info.get('header_status')}, BINTABLE found: {s is not None}")
            continue
        d = rel_diff(s["rows"], paper)
        add(f"{name}: rows within 1 % of the paper value", d is not None and abs(d) <= ROW_TOLERANCE, f"{s['rows']} rows, paper {paper}, difference {d:+.4%}")
        names = [c["name"] for c in s["columns"]]
        add(f"{name}: position columns", bool(candidates(names, RA_PATTERN)) and bool(candidates(names, DEC_PATTERN)), f"RA {candidates(names, RA_PATTERN)}, Dec {candidates(names, DEC_PATTERN)}")
        if by_id:
            add(f"{name}: Gaia source_id column", bool(candidates(names, ID_PATTERN)), f"candidates {candidates(names, ID_PATTERN)}")
        else:
            add(f"{name}: id column (not used for the verdict; DR2 id)", True, f"candidates {candidates(names, ID_PATTERN)}")
        add(f"{name}: epoch column (reported; none = judged by hand against the paper)", True, f"candidates {candidates(names, EPOCH_PATTERN)}")
    if needed_sizes and "files" in z:
        add("the three files together are at most 1.5 GB", total <= SIZE_LIMIT_BYTES, f"{total} bytes ({total / 1e9:.3f} GB); limit {SIZE_LIMIT_BYTES}")

    v = state.get("vizier", {})
    counts, cols = v.get("counts", {}), v.get("columns", {})
    cone_route = v.get("route") == "cone"  # the TAP-free route: tables are known from the answers of the test cones, there is no row count
    for lname, (target, paper) in VIZIER_LISTS.items():
        tables = [t for t in (cols if cone_route else counts) if t == target or t.startswith(target + "/")]
        if not tables:
            add(f"{lname}: table in VizieR", False, f"no table named {target}" + (" among the answers of the test cones (not verified)" if cone_route else ""))
            continue
        if cone_route:
            add(f"{lname}: table answered in the test cones (row count not obtainable without TAP)", True, tables)
            judged = tables  # no count to choose by: every table of the target is judged
        elif paper is None:
            add(f"{lname}: table in VizieR (row count recorded only)", True, {t: counts[t] for t in tables})
            judged = [tables[0]]
        else:
            best = min(tables, key=lambda t: abs(rel_diff(counts[t], paper)))
            d = rel_diff(counts[best], paper)
            add(f"{lname}: rows within 1 % of the paper value", abs(d) <= ROW_TOLERANCE, f"{best}: {counts[best]} rows, paper {paper}, difference {d:+.4%}; all tables {{{', '.join(f'{t}: {counts[t]}' for t in tables)}}}")
            judged = [best]
        for best in judged:
            names = [c["column_name"] for c in cols.get(best, [])]
            add(f"{lname}: position columns ({best})", bool(candidates(names, RA_PATTERN)) and bool(candidates(names, DEC_PATTERN)), f"RA {candidates(names, RA_PATTERN)}, Dec {candidates(names, DEC_PATTERN)}")
            add(f"{lname}: Gaia source_id column ({best})", bool(candidates(names, ID_PATTERN)), f"candidates {candidates(names, ID_PATTERN)}")
            add(f"{lname}: epoch column (reported; none = judged by hand against the paper)", True, f"candidates {candidates(names, EPOCH_PATTERN)}")
    for t, c in v.get("cone", {}).items():
        if c.get("rows"):  # an answer with rows must carry the tag the collection reads rows by
            add(f"cone test {t}: multi-target tag _q returned", c.get("has_q") is True, f"rows {c['rows']}, _q {c.get('has_q')}")
        else:  # no row came back: the tag could not be seen; reported, not a stop (the main collection raises on an answer without it)
            add(f"cone test {t}: no row in the two test cones (tag _q not testable)", True, f"answered tables {c.get('answered_tables')}")
    for step, err in state.get("errors", {}).items():
        add(f"step {step} completed", False, err)
    return checks, [c["name"] + ": " + str(c["detail"]) for c in checks if not c["ok"]]


def unverified_of(state: dict) -> list[str]:
    """What a route could not check.  The TAP route checks everything; the cone route has no row count of the VizieR tables (the 1 % rule of PLAN section 10 cannot be applied)."""
    if state.get("vizier", {}).get("route") != "cone":
        return []
    return [f"{lname}: row count of the table (paper {paper if paper is not None else 'none: recorded only'}) is not obtainable without TAP" for lname, (_, paper) in VIZIER_LISTS.items()]


# --- the run --------------------------------------------------------------------------------------------------------------------------------------------------------------------------
VIA_ROUTES = ("tap", "cone")


def collect(get=http_get, cone=cone_test, counter: RequestCounter | None = None, cap: int = REQUEST_CAP, header_bytes: int = HEADER_BYTES, sleep=time.sleep, via: str = "tap", qso=qso_flag_cone) -> dict:
    """All test queries; a failed step is recorded under ``errors`` and nothing replaces it.

    ``via`` is the route of the VizieR part and is recorded in the result.  "tap" (the pre-registered one): TAP_SCHEMA, COUNT(*), one cone per table, the QSO column description.  "cone" (a new version, a
    separate decision; it is never taken by itself when TAP fails): no TAP at all -- the columns, units and descriptions come from the FIELDs of the answers of the same multi-position cones the main collection
    sends, the QSO description from a small cone on I/355, and the row counts are NOT obtained (reported as unverified)."""
    if via not in VIA_ROUTES:
        raise ValueError(f"via must be one of {VIA_ROUTES}, got {via!r}")
    state: dict = {"started_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "request_cap": cap, "via": via, "zenodo": {"records": {}, "files": {}},
                   "vizier": {"route": via, "counts": {}, "columns": {}, "cone": {}}, "errors": {}}

    def step(name, fn):
        try:
            return fn()
        except CapReached as exc:
            state["errors"][name] = f"CapReached: {exc}"
        except Exception as exc:  # noqa: BLE001 - reported, nothing is substituted
            state["errors"][name] = f"{type(exc).__name__}: {exc}"[:400]
        return None

    for key, rid in ZENODO_RECORDS.items():
        def _record(key=key, rid=rid):
            check_cap(counter, cap)
            state["zenodo"]["records"][key] = zenodo_record(get, rid)

        step(f"zenodo record {rid}", _record)
    for name, (key, fname, _, _) in ZENODO_FILES.items():
        rec = state["zenodo"]["records"].get(key)
        if rec is None:
            continue

        def _file(name=name, fname=fname, rec=rec):
            check_cap(counter, cap)
            state["zenodo"]["files"][name] = zenodo_file_info(get, rec, fname, header_bytes)

        step(f"zenodo file {fname}", _file)

    if via == "cone":
        for lname, (target, _) in VIZIER_LISTS.items():
            def _cone_list(target=target):
                check_cap(counter, cap)
                c = cone(target)
                state["vizier"]["cone"][target] = c
                for tname, cs in (c.get("tables") or {}).items():
                    state["vizier"]["columns"][tname] = [{"table_name": tname, "column_name": x["name"], "datatype": x["dtype"], "unit": x.get("unit", ""), "ucd": "", "description": x.get("description", "")} for x in cs]

            step(f"vizier cone {target}", _cone_list)
        state["vizier"]["tables"] = sorted(state["vizier"]["columns"])

        def _qso_cone():
            check_cap(counter, cap)
            state["vizier"]["qso_flag"] = qso()

        step("vizier QSO flag description", _qso_cone)
        return _finish(state, counter)

    tables_df = columns_df = None

    def _schema():
        nonlocal tables_df, columns_df
        tables_df, columns_df = tap_tables_and_columns(get, counter, cap)

    step("vizier TAP_SCHEMA", _schema)
    if tables_df is not None:
        names = sorted(tables_df["table_name"].tolist())
        state["vizier"]["tables"] = names
        for t in names:
            sub = columns_df[columns_df["table_name"] == t]
            state["vizier"]["columns"][t] = sub.to_dict("records")
        wanted = [t for t in names if any(t == target or t.startswith(target + "/") for target, _ in VIZIER_LISTS.values())]
        if len(wanted) > 3 * MAX_TABLES_PER_CATALOGUE:
            state["errors"]["vizier tables"] = f"{len(wanted)} tables under the two catalogues; more than expected, nothing is counted"
            wanted = []
        for t in wanted:
            def _count(t=t):
                check_cap(counter, cap)
                state["vizier"]["counts"][t] = tap_count(get, t)

            step(f"vizier COUNT {t}", _count)
        for t in wanted:
            def _cone(t=t):
                check_cap(counter, cap)
                state["vizier"]["cone"][t] = cone(t)

            step(f"vizier cone {t}", _cone)

    def _qso():
        check_cap(counter, cap)
        state["vizier"]["qso_flag"] = tap_qso_flag(get)

    step("vizier QSO flag description", _qso)
    return _finish(state, counter)


def _finish(state: dict, counter) -> dict:
    state["requests"] = counter.n if counter is not None else None
    state["checks"], state["stop_reasons"] = evaluate(state)
    state["stop"] = bool(state["stop_reasons"])
    state["unverified"] = unverified_of(state)
    state["status"] = "failed" if state["errors"] else "stop" if state["stop"] else "unverified" if state["unverified"] else "ok"
    state["finished_utc"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return state


def tables_of(state: dict) -> dict[str, pd.DataFrame]:
    col_rows = []
    for lname, info in state["zenodo"].get("files", {}).items():
        for c in (info.get("summary") or {}).get("columns", []):
            col_rows.append({"source": "zenodo", "list_or_table": lname, "column": c["name"], "format": c["form"], "unit": c["unit"], "ucd": "", "description": ""})
    cone_route = state["vizier"].get("route") == "cone"
    for t, cs in state["vizier"].get("columns", {}).items():
        for c in cs:
            col_rows.append({"source": "vizier_cone_route" if cone_route else "vizier", "list_or_table": t, "column": c["column_name"], "format": c.get("datatype", ""), "unit": c.get("unit", ""), "ucd": c.get("ucd", ""), "description": c.get("description", "")})
    for t, c in ({} if cone_route else state["vizier"].get("cone", {})).items():  # in the cone route the answers ARE the column source (rows above)
        for cc in c.get("columns") or []:
            col_rows.append({"source": "vizier_cone_answer", "list_or_table": t, "column": cc["name"], "format": cc["dtype"], "unit": "", "ucd": "", "description": ""})
    count_rows = [{"list_or_table": t, "rows": n, "paper_rows": next((p for (tg, p) in VIZIER_LISTS.values() if t == tg or t.startswith(tg + "/")), None)} for t, n in state["vizier"].get("counts", {}).items()]
    count_rows += [{"list_or_table": k, "rows": (i.get("summary") or {}).get("rows"), "paper_rows": ZENODO_FILES[k][2]} for k, i in state["zenodo"].get("files", {}).items()]
    size_rows = [{"list": k, "file": i["name"], "bytes": i.get("size"), "bytes_in_range_total": i.get("size_from_range"), "checksum": i.get("checksum"), "status_code": i.get("status_code"), "bytes_read": i.get("bytes_read")}
                 for k, i in state["zenodo"].get("files", {}).items() if i.get("present")]
    return {"columns.csv": pd.DataFrame(col_rows), "row_counts.csv": pd.DataFrame(count_rows), "file_sizes.csv": pd.DataFrame(size_rows)}


def write_outputs(out: Path, state: dict) -> None:
    out.mkdir(parents=True, exist_ok=True)
    (out / "test_queries.json").write_text(json.dumps(state, indent=1, ensure_ascii=False, default=str) + "\n")
    for fname, df in tables_of(state).items():
        df.to_csv(out / fname, index=False)
        print(f"=== {fname} ===\n{df.to_csv(index=False)}=== end ===", flush=True)
    print("=== checks ===")
    for c in state["checks"]:
        print(f"{'OK  ' if c['ok'] else 'STOP'} {c['name']}: {c['detail']}")
    print("=== end ===")
    for u in state.get("unverified", []):
        print(f"UNVERIFIED ({state['via']} route) {u}")
    print(f"route {state['via']}, requests {state['requests']} (cap {state['request_cap']}), status {state['status']}", flush=True)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--request-cap", type=int, default=REQUEST_CAP)
    ap.add_argument("--header-bytes", type=int, default=HEADER_BYTES)
    ap.add_argument("--via", choices=VIA_ROUTES, default="tap", help="route of the VizieR part: tap (pre-registered) or cone (no TAP, no row counts; a new version that needs its own decision)")
    a = ap.parse_args(argv)
    import run_info as RI

    t0 = RI.start()
    import throttle

    throttle.install()  # 3-5 s before every archive request, mirror failover for VizieR
    counter = RequestCounter().install()
    state = collect(counter=counter, cap=a.request_cap, header_bytes=a.header_bytes, via=a.via)
    write_outputs(a.out, state)
    RI.write(a.out, inputs=[], t0=t0, note="M2 test queries: column names, row counts and file sizes of the published quasar lists (PREREG_M2_SCORING section 10 step 3); no list value kept",
             status=state["status"], extra={"request_cap": a.request_cap, "requests": state["requests"], "stop_reasons": state["stop_reasons"], "via": a.via, "unverified": state["unverified"]})
    return {"ok": 0, "failed": 1, "stop": 2, "unverified": 3}[state["status"]]


if __name__ == "__main__":
    sys.exit(main())
