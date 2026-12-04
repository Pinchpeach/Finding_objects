#!/usr/bin/env python3
"""Collect the Gaia cone of every region of the paired comparison TWICE, from the ESA archive on the same day: Gaia DR3 and Gaia DR4 (protocol (b) of ``GAIA_DR4_READINESS_2026-11-25.md``;
pre-registration ``PREREG_DR4_PAIRED_2026-12-03.md``).

    python collect_gaia_pair.py --regions regions_pair.csv --out DIR [--names a,b] [--tries 6] [--wait 90] [--allow-empty]

Output ``DIR/<name>/dr3/gaia_dr3_<tag>.csv`` and ``DIR/<name>/dr4/gaia_dr3_<tag>.csv`` (the DR4 rows keep the file name of the DR3 ones: the pipeline reads ``gaia_dr3_*.csv``, and each row says its
release in ``gaia_release``), ``DIR/collection_state.json`` and ``DIR/run_info.json``.

Why both releases are collected here and the stored DR3 rows are not used: the raw catalogues of the real-use regions were collected on 2026-11-25..12-01 while the ESA archive was closed for DR4, so their
Gaia rows are the VizieR copy's (``gaia_base_query_status = vizier_fallback``, 24 columns missing); a pair against them would measure the copy, not the release.  The other archives' raw files are the stored
ones, identical for both variants.  Nothing is accepted from the VizieR copy: a row set whose ``gaia_release`` is not the asked release, whose base query was not ``tap``, or whose optional tables did not all
answer ``ok`` is retried (``--tries``, ``--wait`` s between, the anonymous TAP queue answers HTTP 429 on busy days) and, failing that, the region is recorded as incomplete and the exit code is 1.
Requests are paced by ``Get_data/throttle.py`` (3-5 s per host).

Three EXTRA files per region are collected for the DR4 answer (``--extras`` names the ones to take, default all three, empty none); none of them is read by the pipeline, and a failure of one is recorded in the state file
(``extras``) without failing the region, because the DR3/DR4 pair itself is complete without them:

* ``dr4/extras_b_rows_<tag>.csv`` -- arm B of the paired comparison: the sources of ``gaiadr4.all_source_astrometry`` in the cone that are NOT in ``gaia_source``
  (``in_gaia_source`` false), with the photometry of ``all_source_photometry``, the optional products of the DR4 map, and the collector's own columns, so that arm B = the arm A file
  + these rows (``paired_compare.build_arm_b``).  Each row keeps the archive's own ``ref_epoch`` (a few ``all_source_astrometry`` rows have another epoch than J2017.5);
* ``dr4/extras_nss_two_body_orbit_<tag>.csv`` -- the DR4 two-body orbit solutions of the cone (every column the VOTable reader can parse: ``original_solution_types`` is left out, see ``nss_columns``), the confirmed binaries the RUWE-threshold candidates are scored against (calibration fields only);
* ``dr4/extras_cstar_udf_<tag>.csv`` -- the archive's own corrected BP/RP excess ``GAIA_PHOT_BP_RP_EXCESS_FACTOR_CORR(G, BP, RP flux, bp_rp, release)`` of the DR4 sources, once with the
  argument 'DR4' (the ESA documentation's own DR4 example uses it) and once with 'DR3' on the same inputs: if the two differ the UDF holds DR4 coefficients (decision path (a) of C*).
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
V2 = HERE.parents[1]
sys.path.insert(0, str(V2 / "Get_data"))
sys.path.insert(0, str(V2 / "benchmark"))

def cone_tag(ra: float, dec: float, radius_arcmin: float) -> str:
    """The folder / file tag of a cone, the formula of ``Get_data/controller._tag`` (a test holds the two equal): the stored raw folders are named with it."""

    def clean(value: float) -> str:
        return f"{value:.6f}".rstrip("0").rstrip(".").replace("-", "m").replace(".", "p")

    return f"ra{clean(ra)}_dec{clean(dec)}_r{clean(radius_arcmin)}arcmin"


ANON_ROW_LIMIT = 50_000
STATUS_COLUMNS = ("gaia_base_query_status", "gaia_ap_query_status", "gaia_vari_classifier_query_status", "gaia_vari_summary_query_status")


def check(df, release: str, allow_empty: bool) -> str | None:
    """None when the row set is what was asked for, else the reason it is not."""
    if df.empty:
        return None if allow_empty else "no rows (an empty answer cannot be told from a failed one)"
    in_pieces = "gaia_base_pieces" in df.columns and int(df["gaia_base_pieces"].max()) > 1  # every piece was below the limit (``fetch_in_pieces``), the union may be longer
    if len(df) >= ANON_ROW_LIMIT and not in_pieces:  # the anonymous archive stops at 50,000 rows without an error (documentation "anonymous 50 000 rows"): a full page cannot be told from a complete answer
        return f"{len(df)} rows: possibly cut at the anonymous limit of {ANON_ROW_LIMIT}"
    got = sorted(set(df["gaia_release"].astype(str)))
    if got != [release]:
        return f"rows labelled {got}, asked {release}"
    bad = {c: sorted(set(df[c].astype(str))) for c in STATUS_COLUMNS if c in df.columns and set(df[c].astype(str)) - {"ok", "tap"}}
    if bad:
        return f"not all tables answered from the archive: {bad}"
    if set(df["gaia_base_query_status"].astype(str)) != {"tap"}:
        return "the base rows are not the archive's (TAP) rows"
    return None


_REQUESTS = {"n": 0}


def count_requests() -> None:
    """Count every archive request the throttle layer logs (``Get_data/throttle._log`` is called once per request, whether or not V2_HTTP_LOG prints it): the request number of a release's
    collection (protocol item 6) without parsing a log.  Idempotent."""
    import throttle

    if getattr(throttle._log, "_counting", False):
        return
    inner = throttle._log

    def counting(host, outcome, started):
        _REQUESTS["n"] += 1
        return inner(host, outcome, started)

    counting._counting = True
    throttle._log = counting


# --- the base cone in pieces (PREREG A1.13): a dense cone that does not answer in the base budget is asked in bands of G, every band below the anonymous row limit
SPLIT_EDGES = (14.0, 16.0, 17.0, 18.0, 19.0, 20.0, 21.0)
SPLIT_MIN_WIDTH = 0.25
SPLIT_MAX_DEPTH = 6


def _band_condition(lo, hi) -> str:
    if lo == "NULL":
        return "phot_g_mean_mag IS NULL"
    parts = ([f"phot_g_mean_mag >= {lo:g}"] if lo is not None else []) + ([f"phot_g_mean_mag < {hi:g}"] if hi is not None else [])
    return " AND ".join(parts)


def _first_bands():
    edges = [None, *SPLIT_EDGES, None]
    return [(edges[i], edges[i + 1], 0) for i in range(len(edges) - 1)] + [("NULL", None, 0)]  # [lo, hi) bands that cover every finite G, then the sources without G


def _split_band(lo, hi, depth):
    """Two bands that together are exactly the band, or None when it is not to be split further (the NULL band, the depth limit, a band narrower than ``SPLIT_MIN_WIDTH``)."""
    if lo == "NULL" or depth >= SPLIT_MAX_DEPTH:
        return None
    if lo is None:
        mid = hi - 2.0
    elif hi is None:
        mid = lo + 2.0
    elif hi - lo > SPLIT_MIN_WIDTH:
        mid = (lo + hi) / 2.0
    else:
        return None
    return [(lo, mid, depth + 1), (mid, hi, depth + 1)]


def fetch_in_pieces(run, query: str, limit: int = ANON_ROW_LIMIT):
    """The rows of ``query`` (a cone query without ORDER BY/TOP) asked band by band: ``run(q)`` is the bounded TAP call (raises ``TimeoutError`` when the budget is gone).  A band that times out or
    comes back with ``limit`` rows (the anonymous archive stops there without an error) is split again; a band that cannot be split raises.  The bands are disjoint and cover every row, so the
    union is the whole cone; every returned piece is below ``limit``, so nothing is silently cut."""
    import pandas as pd

    todo, out = _first_bands(), []
    while todo:
        lo, hi, depth = todo.pop(0)
        try:
            df = run(f"{query} AND {_band_condition(lo, hi)}")
            if len(df) >= limit:
                raise OverflowError(f"{len(df)} rows in one piece")
        except (TimeoutError, OverflowError) as exc:
            halves = _split_band(lo, hi, depth)
            if halves is None:
                raise RuntimeError(f"band G in [{lo}, {hi}) still fails when split as far as allowed: {exc}") from exc
            todo = halves + todo
            continue
        out.append(df)
    df = pd.concat([d for d in out if len(d)] or out[:1], ignore_index=True)
    df = df.drop_duplicates("source_id", keep="last").reset_index(drop=True)
    df["gaia_base_pieces"] = len(out)
    return df


@contextlib.contextmanager
def base_only_mode(gaia, on: bool):
    """With ``on``: ``gaia.fetch`` asks the release's base product (``gaia_source``) only, and asks a cone that does not answer in the base budget (or fills the anonymous page) in bands of G
    (``fetch_in_pieces``).  The optional tables (astrophysical parameters, variability, DR3 fidelity) are not merged, so
    their time-outs cannot fail a cone whose decision needs none of their columns (PREREG ADDENDUM 1, A1.13: the RUWE / sigma_C* calibration cones).  The merge functions are put back on exit."""
    if not on:
        yield
        return
    saved = (gaia._merge_products, gaia._merge_fidelity, gaia._bounded)
    inner = gaia._bounded

    def bounded(fn, budget_s, *args):
        same = getattr(fn, "__func__", fn) is getattr(gaia._tap, "__func__", gaia._tap)  # a module function, or the same method of a fake archive
        base_query = same and args and isinstance(args[0], str) and "CONTAINS(POINT" in args[0] and "source_id IN" not in args[0]
        if not base_query:
            return inner(fn, budget_s, *args)
        try:
            df = inner(fn, budget_s, *args)
            if len(df) < ANON_ROW_LIMIT:
                return df
        except TimeoutError:
            pass
        return fetch_in_pieces(lambda q: inner(fn, budget_s, q), args[0])  # the whole cone did not answer or filled the page: ask it in pieces

    gaia._merge_products = lambda df, rel, deadline: df
    gaia._merge_fidelity = lambda df, deadline=None: df
    gaia._bounded = bounded
    try:
        yield
    finally:
        gaia._merge_products, gaia._merge_fidelity, gaia._bounded = saved


def collect_one(gaia, release: str, ra: float, dec: float, r: float, tries: int, wait: float, allow_empty: bool, base_only: bool = False) -> tuple["object", dict]:
    """(rows, record).  The release is chosen through ``V2_GAIA_RELEASE`` (read at every call); ``V2_GAIA_SOURCE`` is left unset so the archive is asked first.
    ``base_only``: see ``base_only_mode``; the rows then carry ``gaia_base_only`` = 1 and must not be classified (they lack the optional columns)."""
    saved = {k: os.environ.get(k) for k in ("V2_GAIA_RELEASE", "V2_GAIA_SOURCE")}  # put back afterwards: this function is also called from tests in one process
    os.environ["V2_GAIA_RELEASE"] = release
    os.environ.pop("V2_GAIA_SOURCE", None)
    rec = {"release": release, "attempts": 0, "seconds": 0.0, "ok": False, "reason": None, "rows": 0, "last_attempt_seconds": 0.0, "last_attempt_requests": 0, "base_only": bool(base_only)}
    df = None
    t0 = time.monotonic()
    try:
        for k in range(1, tries + 1):
            rec["attempts"] = k
            t_attempt, n_attempt = time.monotonic(), _REQUESTS["n"]
            try:
                with base_only_mode(gaia, base_only):
                    df = gaia.fetch(ra, dec, r)
                if base_only and df is not None and not df.empty:
                    df["gaia_base_only"] = 1
                why = check(df, release, allow_empty)
            except Exception as exc:  # a collector error is a failed attempt, not a stop
                df, why = None, f"{type(exc).__name__}: {exc}"
            # the time and the requests of the attempt that was kept (or the last one): the waits between attempts are not collection time (protocol item 6)
            rec["last_attempt_seconds"], rec["last_attempt_requests"] = round(time.monotonic() - t_attempt, 1), _REQUESTS["n"] - n_attempt
            rec["reason"] = why
            if why is None:
                rec["ok"] = True
                break
            print(f"[collect_gaia_pair] {release} ({ra}, {dec}, r={r}) attempt {k}/{tries}: {why}", flush=True)
            if k < tries:
                time.sleep(wait)
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    rec["seconds"] = round(time.monotonic() - t0, 1)
    rec["rows"] = 0 if df is None else int(len(df))
    return df, rec


# columns of the extra rows, all in the archive's metadata record (``live_columns_2026-12-03.json``, held by a test)
B_ASTROMETRY = (
    "source_id,designation,ra,dec,ra_error,dec_error,parallax,parallax_error,pmra,pmra_error,pmdec,pmdec_error,pmra_pmdec_corr,ruwe,ref_epoch,tentative_parallax_bias,"
    "unreliable_astrometry,astrometric_gof_al,in_gaia_source,ipd_frac_multi_peak,ipd_gof_harmonic_amplitude,visibility_periods_used,astrometric_excess_noise,astrometric_n_good_obs_al"
).split(",")
B_PHOTOMETRY = (
    "phot_g_mean_mag,phot_bp_mean_mag,phot_rp_mean_mag,phot_g_mean_flux,phot_bp_mean_flux,phot_rp_mean_flux,bp_rp,bp_g,g_rp,phot_g_mean_flux_error,phot_bp_mean_flux_error,"
    "phot_rp_mean_flux_error,phot_g_n_obs"
).split(",")
CSTAR_UDF = "GAIA_PHOT_BP_RP_EXCESS_FACTOR_CORR(phot_g_mean_flux, phot_bp_mean_flux, phot_rp_mean_flux, bp_rp, '{rel}')"


def _cone(ra: float, dec: float, r: float, ra_col: str = "ra", dec_col: str = "dec") -> str:
    return f"1=CONTAINS(POINT('ICRS',{ra_col},{dec_col}),CIRCLE('ICRS',{float(ra):.10f},{float(dec):.10f},{float(r) / 60.0:.10f}))"


def not_in_gaia_source(values):
    """Boolean mask of the rows whose ``in_gaia_source`` is false, whatever the archive's text / number / boolean form of it (a missing value is not 'false': that row is kept out)."""
    import pandas as pd

    t = pd.Series(values).astype(str).str.strip().str.lower()
    return t.isin(("false", "f", "0", "0.0", "no")).to_numpy()


def collect_b_rows(gaia, ra: float, dec: float, r: float):
    """Arm B's extra rows (see the module docstring): DR4 sources that are in ``all_source_astrometry`` but not in ``gaia_source``."""
    import time

    import pandas as pd

    rel = gaia.RELEASES["DR4"]
    q = f"SELECT {','.join(B_ASTROMETRY)} FROM {gaia._table(rel, 'all_source_astrometry')} WHERE {_cone(ra, dec, r)}"
    df = gaia._bounded(gaia._tap, gaia.BASE_TAP_BUDGET_S, q)
    n_all = len(df)
    if n_all >= ANON_ROW_LIMIT:
        raise RuntimeError(f"all_source_astrometry cone: {n_all} rows, possibly cut at the anonymous limit of {ANON_ROW_LIMIT}")
    df = df[not_in_gaia_source(df["in_gaia_source"])].copy() if n_all else df
    if df.empty:
        return df, {"all_source_rows": int(n_all), "extra_rows": 0}
    df["gaia_base_query_status"] = "tap"
    deadline = time.monotonic() + gaia.OPTIONAL_TOTAL_BUDGET_S
    df = gaia._merge_optional(df, gaia._table(rel, "all_source_photometry"), list(B_PHOTOMETRY), "gaia_b_photometry_query_status", deadline)
    own_epoch = pd.to_numeric(df["ref_epoch"], errors="coerce")  # kept: the row's own epoch, the constant only where the archive has none
    df = gaia._merge_products(df, rel, deadline)
    df = gaia._label_rows(df, rel, r)
    df["ref_epoch"] = own_epoch.fillna(rel.ref_epoch).to_numpy()
    df["gaia_arm_b_extra"] = 1
    df = gaia._dr4_finish(df)
    df = df.drop_duplicates("catalog_object_id", keep="last").sort_values("source_id", kind="stable").reset_index(drop=True)
    return df, {"all_source_rows": int(n_all), "extra_rows": int(len(df)), "epochs": sorted({round(float(x), 4) for x in df["ref_epoch"].dropna()})[:5]}


NSS_ID_CHUNK = 300  # source ids per request: a cone of the calibration fields holds a few hundred sources at most; the POST body stays small and each lookup is by the table's source_id
_NSS_COLUMNS: dict = {}


def nss_columns(gaia, table: str):
    """(columns to select, columns left out) of an archive table, from ``TAP_SCHEMA.columns``.  A column whose ``arraysize`` has an ``x`` (``original_solution_types`` of the DR4 NSS tables is
    ``50x*``) is left out: the archive writes that size into the VOTable and astropy cannot read it (E01 "Invalid size specifier '50x' for a char field"), which made ``SELECT n.*`` fail on every
    request of 2026-12-04 (all nine finished pair regions, three attempts each, reported by the 50 s budget as a time-out).  The excluded names are recorded with the answer."""
    if table not in _NSS_COLUMNS:
        q = f"SELECT column_name, arraysize FROM TAP_SCHEMA.columns WHERE table_name='{table}'"
        cols = gaia._bounded(gaia._tap, gaia.BASE_TAP_BUDGET_S, q)
        names = [str(c) for c in cols["column_name"]]
        sizes = ["" if v is None or str(v) in ("<NA>", "nan") else str(v) for v in cols["arraysize"]]
        drop = [n for n, a in zip(names, sizes) if "x" in a]
        keep = [n for n in names if n not in drop]
        if "source_id" not in keep:
            raise RuntimeError(f"{table}: no source_id column in TAP_SCHEMA ({len(names)} columns listed)")
        _NSS_COLUMNS[table] = (sorted(keep), sorted(drop))
    return _NSS_COLUMNS[table]


def collect_nss(gaia, ra: float, dec: float, r: float):
    """The DR4 two-body orbit solutions (every column the VOTable reader can parse, see ``nss_columns``) of the sources in the cone.  Two steps: the ``source_id`` of the cone from
    ``all_source_astrometry`` (so a source outside ``gaia_source`` is not lost), then the NSS rows by ``source_id IN (...)``.  A join of the NSS table with the cone was the first form (2026-12-04)
    and is not used: the join was never the problem found, but a lookup by the key is the form that cannot scan the table."""
    import pandas as pd

    rel = gaia.RELEASES["DR4"]
    table = gaia._table(rel, "nss_two_body_orbit")
    ids_q = f"SELECT source_id FROM {gaia._table(rel, 'all_source_astrometry')} WHERE {_cone(ra, dec, r)}"
    ids = gaia._bounded(gaia._tap, gaia.BASE_TAP_BUDGET_S, ids_q)
    n_ids = len(ids)
    if n_ids >= ANON_ROW_LIMIT:
        raise RuntimeError(f"all_source_astrometry cone: {n_ids} rows, possibly cut at the anonymous limit of {ANON_ROW_LIMIT}")
    keep, drop = nss_columns(gaia, table)
    wanted = sorted({int(x) for x in ids["source_id"]})
    frames = []
    for i in range(0, len(wanted), NSS_ID_CHUNK):
        chunk = wanted[i : i + NSS_ID_CHUNK]
        q = f"SELECT {','.join('n.' + c for c in keep)} FROM {table} AS n WHERE n.source_id IN ({','.join(str(x) for x in chunk)})"
        frames.append(gaia._bounded(gaia._tap, gaia.BASE_TAP_BUDGET_S, q))
    df = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame({"source_id": pd.Series([], dtype="int64")})
    if len(df) and df["source_id"].duplicated().any():
        df = df.drop_duplicates("source_id", keep="first").reset_index(drop=True)
    return df, {"rows": int(len(df)), "cone_sources": int(len(wanted)), "chunks": len(frames), "excluded_columns": drop}


def collect_cstar_udf(gaia, ra: float, dec: float, r: float):
    """The archive's corrected excess factor of the DR4 sources of the cone computed with release argument 'DR4' and, on the same inputs, 'DR3'."""
    rel = gaia.RELEASES["DR4"]
    q = (
        f"SELECT source_id, {CSTAR_UDF.format(rel='DR4')} AS cstar_udf_dr4arg, {CSTAR_UDF.format(rel='DR3')} AS cstar_udf_dr3arg "
        f"FROM {gaia._table(rel, 'gaia_source')} WHERE {_cone(ra, dec, r)}"
    )
    df = gaia._bounded(gaia._tap, gaia.BASE_TAP_BUDGET_S, q)
    return df, {"rows": int(len(df))}


EXTRAS = {"b_rows": collect_b_rows, "nss_two_body_orbit": collect_nss, "cstar_udf": collect_cstar_udf}


def collect_extra(gaia, name: str, ra: float, dec: float, r: float, tries: int, wait: float):
    """(frame or None, record): one extra, retried like the pair itself; the record says how it went."""
    import time

    rec = {"attempts": 0, "ok": False, "reason": None, "seconds": 0.0}
    df = None
    t0 = time.monotonic()
    for k in range(1, tries + 1):
        rec["attempts"] = k
        try:
            df, info = EXTRAS[name](gaia, ra, dec, r)
            rec.update(info)
            rec["ok"], rec["reason"] = True, None
            break
        except Exception as exc:  # an unavailable function / table is an answer to record, not a stop
            df, rec["reason"] = None, f"{type(exc).__name__}: {exc}"[:300]
            print(f"[collect_gaia_pair] extra {name} ({ra}, {dec}, r={r}) attempt {k}/{tries}: {rec['reason']}", flush=True)
            if k < tries:
                time.sleep(wait)
    rec["seconds"] = round(time.monotonic() - t0, 1)
    return df, rec


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--regions", type=Path, default=HERE / "regions_pair.csv")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--names", default="")
    ap.add_argument("--tries", type=int, default=6)
    ap.add_argument("--wait", type=float, default=90.0)
    ap.add_argument("--allow-empty", action="store_true")
    ap.add_argument("--releases", default="DR3,DR4")
    ap.add_argument("--extras", default=",".join(EXTRAS), help=f"comma list of the extra files to collect for the DR4 answer ({', '.join(EXTRAS)}); empty: none")
    ap.add_argument("--extras-tries", type=int, default=3)
    ap.add_argument("--base-only", action="store_true", help="ask the release's base table (gaia_source) only, no optional tables: for the Gaia-only calibration cones (ADDENDUM 1, A1.13); the files are not for classification")
    a = ap.parse_args()

    os.environ["V2_CACHE"] = "0"  # a measurement never reads an earlier answer
    import pandas as pd
    import run_info as RI

    t0 = RI.start()
    import gaia_dr3 as gaia

    count_requests()

    regions = pd.read_csv(a.regions)
    if a.names:
        want = [x for x in a.names.replace(",", " ").split() if x]
        unknown = [n for n in want if n not in set(regions["name"])]
        if unknown:
            print("not in the region list:", unknown, file=sys.stderr)
            return 2
        regions = regions[regions["name"].isin(want)]
    wanted_extras = [x.strip() for x in a.extras.split(",") if x.strip()]
    unknown = [x for x in wanted_extras if x not in EXTRAS]
    if unknown:
        print("unknown extras:", unknown, file=sys.stderr)
        return 2
    a.out.mkdir(parents=True, exist_ok=True)
    state: dict = {"regions": {}, "tool": "collect_gaia_pair.py"}
    failed = 0
    for row in regions.itertuples(index=False):
        tag = cone_tag(float(row.ra), float(row.dec), float(row.r))
        entry = {"ra": float(row.ra), "dec": float(row.dec), "radius_arcmin": float(row.r), "tag": tag, "group": getattr(row, "group", "")}
        for release in [x.strip().upper() for x in a.releases.split(",") if x.strip()]:
            df, rec = collect_one(gaia, release, float(row.ra), float(row.dec), float(row.r), a.tries, a.wait, a.allow_empty, a.base_only)
            entry[release] = rec
            if df is not None and not df.empty:
                path = a.out / row.name / release.lower() / f"gaia_dr3_{tag}.csv"
                gaia.save(df, path)
            if not rec["ok"]:
                failed += 1
            print(f"[collect_gaia_pair] {row.name} {release}: {rec['rows']} rows, ok={rec['ok']}, {rec['seconds']} s", flush=True)
        if wanted_extras and entry.get("DR4", {}).get("ok"):
            entry["extras"] = {}
            for name in wanted_extras:
                df, rec = collect_extra(gaia, name, float(row.ra), float(row.dec), float(row.r), a.extras_tries, a.wait)
                entry["extras"][name] = rec
                if df is not None and not df.empty:
                    path = a.out / row.name / "dr4" / f"extras_{name}_{tag}.csv"
                    path.parent.mkdir(parents=True, exist_ok=True)
                    df.to_csv(path, index=False)
                print(f"[collect_gaia_pair] {row.name} extra {name}: ok={rec['ok']}, {rec.get('rows', rec.get('extra_rows'))} rows, {rec['seconds']} s", flush=True)
        state["regions"][row.name] = entry
        (a.out / "collection_state.json").write_text(json.dumps(state, indent=1))
    RI.write(a.out, inputs=[a.regions], t0=t0, note="Gaia DR3 and DR4 cones of the paired comparison, same day, ESA archive only", status="ok" if not failed else "failed")
    print(f"[collect_gaia_pair] {len(regions)} regions, {failed} incomplete release answers")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
