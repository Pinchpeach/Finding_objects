#!/usr/bin/env python3
"""D1 of the DR4 criteria data collection (``PREREG_DR4_CRITERIA_2026-12-06.md``): the Gaia DR4 features of the truth sample.

    python collect_dr4_truth_features.py --truth ../truth_data/ground_truth.csv --out DIR [--batch 100] [--limit N] [--tries 6] [--wait 90]

For every object of ``ground_truth.csv`` (9,999) the DR4 ``gaia_source`` rows within 15" of the truth position are asked (the radius of the DR3 truth collection, ``collect_catalog_truth.PM_SEARCH_ARCSEC``),
then each candidate is moved to the epoch of the truth position with its DR4 proper motion and the nearest one within 2" is the match -- the same rule as ``collect_catalog_truth.run_gaia`` (DR3),
with the Gaia epoch J2017.5 instead of J2016.0.  The ``source_id`` is NOT used to match: DR4 does not promise to keep the DR3 identifiers (LITERATURE_GAIA_DR4_2026-12-03.md, section 4).

Output (``DIR``): ``gaia_dr4_trd.csv.gz`` (one row per matched object: the meta columns of ``catalog_features/gaia_dr3_trd.csv.gz`` -- benchmark_id, truth_class, truth_source, catalog, catalog_object_id,
object_name, truth_ra, truth_dec, _sep_arcsec, match_threshold_arcsec -- and the collector's DR4 columns, i.e. what the classifier would receive from Gaia DR4), ``candidates.csv.gz`` (every DR4 row
within 15" of any truth position, with ``n_cand_15``/``n_within_2`` per object in ``match_report.csv``), ``unmatched.csv``, ``batches/*.csv.gz`` (one file per batch: a re-run skips the batches that exist),
``collection_state.json`` (per batch: rows, seconds, attempts, requests) and ``run_info.json``.

Why batches of OR'ed cones and not the table upload of a cross-match: the anonymous upload (``tap_upload``) answered HTTP 408 (synchronous) and 500 (asynchronous) on 2026-12-06 (LITERATURE_GAIA_DR4_2026-12-06.md
section 4); a query with 100 OR'ed ``CIRCLE`` conditions answered in 11.4 s.  The optional products of the DR4 map (C* UDF, DSC, GSP-Phot, ...) are merged ONCE over the union of the candidate ids,
not per batch (2,000 ids per request), so the request count is about 100 + 7 x (number of products), not 100 x (number of products).  The rows are those of ``Get_data/gaia_dr3.fetch`` for DR4
(``_label_rows``, ``_dr4_finish``): the pipeline reads them as it reads a cone.

Failure rule (fixed before the collection, PREREG section 2): a batch that fails after ``--tries`` is asked ONE more time in the same run (second pass; the batches that are done are not asked again);
one that fails again is recorded with its first-pass reason and makes the exit code 1.  There is no substitute for a failed batch.
The same rule holds for the optional products (``merge_products``): a product that is not ok after the first pass is asked once more in the same run with smaller requests; ``vari_summary`` is asked 500 ids per request
from the start (PREREG section 9, ADDENDUM 1: the first run's 2,000-id requests timed out for every row).

Exploratory file (PREREG 3.0, evaluation-session decision 7): ``matched_all_columns.csv.gz`` holds ``SELECT *`` of the matched sources (about 9,000 ids, 2,000 per request, columns the VOTable reader
cannot parse -- ``arraysize`` with an ``x`` -- left out and listed in the state).  The registered decisions do not read it; it is there so that an alternative to the point-source test (``ipd_frac_multi_peak``,
``ipd_gof_harmonic_amplitude`` ...) needs no second collection.  A failure there is recorded (``all_columns``) and does not change the exit code.

Nothing is fitted or decided here.  The collector refuses nothing silently: a batch that fails twice is recorded and makes the exit code 1; unmatched objects are listed.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
V2 = HERE.parents[1]
sys.path.insert(0, str(V2 / "Get_data"))
sys.path.insert(0, str(V2 / "benchmark"))
sys.path.insert(0, str(HERE))

SEARCH_ARCSEC = 15.0  # collect_catalog_truth.PM_SEARCH_ARCSEC (DR3 truth collection)
MATCH_ARCSEC = 2.0  # collect_catalog_truth.MATCH_ARCSEC["gaia_dr3"]
GAIA_EPOCH = 2017.5  # DR4 reference epoch (ESA DR4 content page; checked per row by gaia_dr3._check_epoch)
META = ["benchmark_id", "truth_class", "truth_source", "catalog", "catalog_object_id", "object_name", "truth_ra", "truth_dec"]


def sep_arcsec(ra1, dec1, ra2, dec2):
    """Great-circle separation in arcsec (haversine); the formula of ``collect_catalog_truth.sep_arcsec``."""
    r1, d1, r2, d2 = map(np.radians, (ra1, dec1, ra2, dec2))
    h = np.sin((d2 - d1) / 2) ** 2 + np.cos(d1) * np.cos(d2) * np.sin((r2 - r1) / 2) ** 2
    return np.degrees(2 * np.arcsin(np.sqrt(np.clip(h, 0, 1)))) * 3600.0


def truth_epoch(truth) -> "pd.Series":
    """Year of the truth position: the spectrum MJD (``mjd``) as in ``collect_catalog_truth._truth_epoch``; without it the Gaia epoch (no motion applied)."""
    import pandas as pd

    if "mjd" in truth.columns:
        mjd = pd.to_numeric(truth["mjd"], errors="coerce")
        return (2000.0 + (mjd - 51544.5) / 365.25).fillna(GAIA_EPOCH)
    return pd.Series(GAIA_EPOCH, index=truth.index)


def sky_order(truth) -> np.ndarray:
    """Row order that keeps neighbours on the sky together (2-degree declination strips, right ascension alternating up and down): a batch of 100 OR'ed cones then covers a small piece of sky and the
    archive's spatial index is used well.  Deterministic; ties by ``benchmark_id``."""
    dec_strip = np.floor((truth["dec"].to_numpy(float) + 90.0) / 2.0).astype(int)
    ra = truth["ra"].to_numpy(float)
    key_ra = np.where(dec_strip % 2 == 0, ra, -ra)
    return np.lexsort((truth["benchmark_id"].to_numpy(), key_ra, dec_strip))


def batch_conditions(rows) -> str:
    return " OR ".join(f"1=CONTAINS(POINT('ICRS',ra,dec),CIRCLE('ICRS',{float(r.ra):.8f},{float(r.dec):.8f},{SEARCH_ARCSEC / 3600.0:.10f}))" for r in rows.itertuples())


def match(truth, cand, radius: float = MATCH_ARCSEC):
    """(matched, report).  ``cand`` holds the DR4 rows within the search radius of any truth position (all of them, one row per source); each truth object takes the candidates within
    ``SEARCH_ARCSEC`` of its position (unmoved J2017.5 position), moves them to the truth epoch with the DR4 proper motion (a missing motion is zero: the position stays) and keeps the nearest
    one within ``radius``.  ``report`` has per object the number of candidates in the search radius and within ``radius`` after moving, and the separation before and after."""
    import pandas as pd

    ra_c = pd.to_numeric(cand["ra"], errors="coerce").to_numpy(float)
    dec_c = pd.to_numeric(cand["dec"], errors="coerce").to_numpy(float)
    pmra = pd.to_numeric(cand.get("pmra"), errors="coerce").fillna(0.0).to_numpy(float)
    pmdec = pd.to_numeric(cand.get("pmdec"), errors="coerce").fillna(0.0).to_numpy(float)
    epoch = truth_epoch(truth).to_numpy(float)
    best, rep = [], []
    for i, t in enumerate(truth.itertuples()):
        dt = epoch[i] - GAIA_EPOCH
        near = np.flatnonzero(np.abs(dec_c - t.dec) <= (SEARCH_ARCSEC + 1.0) / 3600.0)
        s0 = sep_arcsec(t.ra, t.dec, ra_c[near], dec_c[near])
        near, s0 = near[s0 <= SEARCH_ARCSEC], s0[s0 <= SEARCH_ARCSEC]
        dec_t = dec_c[near] + pmdec[near] * dt / 3.6e6
        ra_t = ra_c[near] + pmra[near] * dt / 3.6e6 / np.cos(np.radians(dec_c[near]))
        s1 = sep_arcsec(t.ra, t.dec, ra_t, dec_t)
        ok = np.flatnonzero(s1 <= radius)
        rep.append({"benchmark_id": t.benchmark_id, "n_cand_15": len(near), "n_within_2": len(ok), "sep_j2017_arcsec": float(s0[ok[np.argmin(s1[ok])]]) if len(ok) else np.nan,
                    "sep_arcsec": float(s1.min()) if len(s1) else np.nan})
        if len(ok):
            j = ok[np.argmin(s1[ok])]
            best.append((t.benchmark_id, near[j], float(s1[j])))
    report = pd.DataFrame(rep)
    if not best:
        return cand.iloc[0:0].assign(benchmark_id=pd.Series(dtype=str), _sep_arcsec=pd.Series(dtype=float)), report
    ids, rows, seps = zip(*best)
    matched = cand.iloc[list(rows)].reset_index(drop=True)
    matched.insert(0, "benchmark_id", list(ids))
    matched["_sep_arcsec"] = list(seps)
    return matched, report


def finish(truth, matched):
    """The output table: the meta columns of the DR3 truth features, then the Gaia columns (already in the collector's DR4 names)."""
    meta = truth[["benchmark_id", "truth_class", "truth_source", "ra", "dec"]].rename(columns={"ra": "truth_ra", "dec": "truth_dec"})
    out = meta.merge(matched, on="benchmark_id", how="inner")
    out["match_threshold_arcsec"] = MATCH_ARCSEC
    first = [c for c in META if c in out.columns] + ["_sep_arcsec", "match_threshold_arcsec"]
    return out[first + [c for c in out.columns if c not in first]].sort_values("benchmark_id").reset_index(drop=True)


def collect_batches(gaia, truth, batch: int, tries: int, wait: float, out: Path, state: dict, second_pass: bool = False):
    """The candidate rows of every batch (skipped when ``out/batches/b<k>.csv.gz`` exists).  Returns (rows, failed batch numbers).  ``second_pass``: the retry of the batches that failed in the first pass
    (their first-pass attempts and reason are kept in the record as ``first_pass``)."""
    import pandas as pd
    from collect_gaia_pair import ANON_ROW_LIMIT, _REQUESTS, fetch_in_pieces

    rel = gaia._release()
    base = rel.products["source"]
    order = sky_order(truth)
    (out / "batches").mkdir(parents=True, exist_ok=True)
    pieces, failed = [], []
    for k, start in enumerate(range(0, len(order), batch)):
        path = out / "batches" / f"b{k:04d}.csv.gz"
        if path.exists():
            pieces.append(pd.read_csv(path, low_memory=False))
            continue
        rows = truth.iloc[order[start : start + batch]]
        query = f"SELECT {','.join(base.columns)} FROM {gaia._table(rel, base.table)} WHERE ({batch_conditions(rows)})"
        rec = {"objects": len(rows), "attempts": 0, "ok": False, "rows": 0}
        first = state["batches"].get(str(k))
        if second_pass:
            rec["first_pass"] = {"attempts": first["attempts"], "reason": first.get("reason")} if first else {}
        t0, n0 = time.monotonic(), _REQUESTS["n"]
        for attempt in range(1, tries + 1):
            rec["attempts"] = attempt
            try:
                df = gaia._bounded(gaia._tap, 3 * gaia.BASE_TAP_BUDGET_S, query)
                if len(df) >= ANON_ROW_LIMIT:  # a full anonymous page may be cut without an error: ask this batch in G bands instead
                    df = fetch_in_pieces(lambda q: gaia._bounded(gaia._tap, 3 * gaia.BASE_TAP_BUDGET_S, q), query)
                gaia._check_epoch(rel, df)
                df.to_csv(path, index=False, compression="gzip")
                pieces.append(df)
                rec.update(ok=True, rows=int(len(df)))
                break
            except Exception as exc:  # a failed attempt, not a stop
                rec["reason"] = f"{type(exc).__name__}: {exc}"[:300]
                print(f"[collect_dr4_truth] batch {k} attempt {attempt}/{tries}: {rec['reason']}", flush=True)
                if attempt < tries:
                    time.sleep(wait)
        rec["seconds"], rec["requests"] = round(time.monotonic() - t0, 1), _REQUESTS["n"] - n0
        state["batches"][str(k)] = rec
        if not rec["ok"]:
            failed.append(k)
        print(f"[collect_dr4_truth] batch {k}: {rec['objects']} objects, {rec['rows']} rows, ok={rec['ok']}, {rec['seconds']} s", flush=True)
        (out / "collection_state.json").write_text(json.dumps(state, indent=1))
    cand = pd.concat(pieces, ignore_index=True) if pieces else pd.DataFrame()
    return cand.drop_duplicates("source_id", keep="last").reset_index(drop=True) if len(cand) else cand, failed


# The product stage.  The production fetch asks every product 2,000 ids per request with a budget of 80 s (``gaia_dr3.OPTIONAL_CHUNK``, ``OPTIONAL_TAP_BUDGET_S``).  The first D1 run (2026-12-06, run 47603245082)
# lost ``vari_summary`` for EVERY row to a TimeoutError: asked with ids of one field (an arbitrary sample, no truth values), the table needed 26 s for 200 ids, 48 s for 500 and 138 s for 2,000
# (~0.07 s per id, 321 rows back), so a 2,000-id request is over the 80 s budget every time -- a deterministic failure, which a repeat with the same settings cannot cure.  Hence (PREREG section 9, ADDENDUM 1):
PRODUCT_REQUEST = {"vari_summary": (500, 400.0)}  # first pass: ids per request, seconds per request (the archive's own job limit is ~456 s); the other products keep the production sizes
RETRY_REQUEST = (200, 440.0)  # the one more pass of a product that is not ok after the first pass (same run, same ids, no substitute)


def _group_products(rel) -> dict:
    """The products of the release's map by status column, in map order (DR4 delivers the ``ap_*`` columns from four tables under one status column)."""
    groups: dict = {}
    for key, prod in rel.products.items():
        if key != "source":
            groups.setdefault(prod.status_column, []).append((key, prod))
    return groups


def _merge_group(gaia, df, rel, group, deadline, request):
    """Merge the products of one status column with ``request`` = (ids per request, seconds per request) or None for the production sizes; the production constants are put back afterwards."""
    old = (gaia.OPTIONAL_CHUNK, gaia.OPTIONAL_TAP_BUDGET_S)
    if request:
        gaia.OPTIONAL_CHUNK, gaia.OPTIONAL_TAP_BUDGET_S = request
    try:
        for _key, prod in group:
            extra = {}
            if prod.rename:
                extra["renames"] = dict(prod.rename)
            if prod.where:
                extra["where"] = prod.where
            df = gaia._merge_optional(df, gaia._table(rel, prod.table), list(prod.columns), prod.status_column, deadline, **extra)
    finally:
        gaia.OPTIONAL_CHUNK, gaia.OPTIONAL_TAP_BUDGET_S = old
    return df


def merge_products(gaia, df, rel, deadline: float, state: dict):
    """The optional products over the union of the candidate ids: ``gaia_dr3._merge_products`` with its own request size per product (``PRODUCT_REQUEST``) and the failure rule: a status column that
    is not ok after the first pass gets ONE more pass in the same run (``RETRY_REQUEST``); the products of that status column are dropped first and asked again as a group.  Nothing replaces a product
    that fails twice: its status column says so, and ``state`` keeps the first-pass status of every product that needed the second pass."""
    first_not_ok, passes = {}, []
    for status_col, group in _group_products(rel).items():
        request = PRODUCT_REQUEST.get(group[0][0]) if len(group) == 1 else None
        t = time.monotonic()
        df = _merge_group(gaia, df, rel, group, deadline, request)
        status = str(df[status_col].iloc[0]) if len(df) else "empty"
        passes.append({"status_column": status_col, "products": [k for k, _ in group], "ids_per_request": request[0] if request else gaia.OPTIONAL_CHUNK, "seconds_per_request": request[1] if request else gaia.OPTIONAL_TAP_BUDGET_S,
                       "status": status, "seconds": round(time.monotonic() - t, 1), "second_pass": False})
        if status not in ("ok", "empty"):
            first_not_ok[status_col] = status
            print(f"[collect_dr4_truth] product {group[0][0]} ({status_col}): {status}; one more pass with {RETRY_REQUEST[0]} ids per request", flush=True)
            drop = [c for _k, prod in group for c in [dict(prod.rename or ()).get(x, x) for x in prod.columns]] + [status_col]
            df = df.drop(columns=[c for c in drop if c in df.columns])
            t = time.monotonic()
            df = _merge_group(gaia, df, rel, group, deadline, RETRY_REQUEST)
            passes.append({"status_column": status_col, "products": [k for k, _ in group], "ids_per_request": RETRY_REQUEST[0], "seconds_per_request": RETRY_REQUEST[1],
                           "status": str(df[status_col].iloc[0]) if len(df) else "empty", "seconds": round(time.monotonic() - t, 1), "second_pass": True})
    state["product_passes"] = passes
    state["product_first_pass_not_ok"] = first_not_ok
    return df


ALL_COLUMNS_CHUNK = 2000  # ids per request (the optional-product chunk of Get_data/gaia_dr3.OPTIONAL_CHUNK)


def collect_all_columns(gaia, ids, out: Path, tries: int, wait: float) -> dict:
    """``SELECT *`` of the DR4 ``gaia_source`` rows of ``ids`` (the matched sources), written to ``out/matched_all_columns.csv.gz``; returns the record for the state file.  Exploratory (PREREG 3.0):
    a failure is recorded, never raised.  Columns whose ``arraysize`` has an ``x`` are left out (``collect_gaia_pair.nss_columns``: astropy cannot read them) and listed."""
    import pandas as pd
    from collect_gaia_pair import nss_columns

    rec = {"ok": False, "ids": len(ids), "rows": 0, "chunks": 0, "failed_chunks": [], "columns": 0, "left_out": [], "reason": None}
    try:
        rel = gaia._release()
        table = gaia._table(rel, rel.products["source"].table)
        keep, left_out = nss_columns(gaia, table)  # the schema-qualified name, as collect_gaia_pair.collect_nss passes it (TAP_SCHEMA.columns.table_name)
        rec.update(columns=len(keep), left_out=list(left_out))
        pieces = []
        for k, start in enumerate(range(0, len(ids), ALL_COLUMNS_CHUNK)):
            chunk = [str(int(i)) for i in ids[start : start + ALL_COLUMNS_CHUNK]]
            query = f"SELECT {','.join(keep)} FROM {table} WHERE source_id IN ({','.join(chunk)})"
            rec["chunks"] += 1
            for attempt in range(1, tries + 1):
                try:
                    pieces.append(gaia._bounded(gaia._tap, 3 * gaia.BASE_TAP_BUDGET_S, query))
                    break
                except Exception as exc:  # a failed attempt, not a stop
                    rec["reason"] = f"{type(exc).__name__}: {exc}"[:300]
                    print(f"[collect_dr4_truth] all-columns chunk {k} attempt {attempt}/{tries}: {rec['reason']}", flush=True)
                    if attempt < tries:
                        time.sleep(wait)
            else:
                rec["failed_chunks"].append(k)
        if pieces:
            df = pd.concat(pieces, ignore_index=True).drop_duplicates("source_id", keep="last")
            df.to_csv(out / "matched_all_columns.csv.gz", index=False, compression="gzip")
            rec["rows"] = int(len(df))
        rec["ok"] = bool(pieces) and not rec["failed_chunks"]
    except Exception as exc:  # no table list, no ids ...: say so, do not stop the registered collection
        rec["reason"] = f"{type(exc).__name__}: {exc}"[:300]
    return rec


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--truth", type=Path, default=V2 / "benchmark" / "truth_data" / "ground_truth.csv")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--batch", type=int, default=100, help="truth objects (OR'ed cones) per base query")
    ap.add_argument("--limit", type=int, default=0, help="only the first N objects of the sky order (a dry run)")
    ap.add_argument("--tries", type=int, default=6)
    ap.add_argument("--wait", type=float, default=90.0)
    ap.add_argument("--no-all-columns", action="store_true", help="skip the exploratory SELECT * of the matched sources")
    a = ap.parse_args(argv)

    os.environ["V2_CACHE"] = "0"  # a measurement never reads an earlier answer
    os.environ["V2_GAIA_RELEASE"] = "DR4"
    os.environ.pop("V2_GAIA_SOURCE", None)
    import pandas as pd
    import run_info as RI
    from collect_gaia_pair import count_requests

    t0 = RI.start()
    import gaia_dr3 as gaia

    count_requests()
    truth = pd.read_csv(a.truth)
    if a.limit:
        truth = truth.iloc[sky_order(truth)[: a.limit]].reset_index(drop=True)
    a.out.mkdir(parents=True, exist_ok=True)
    state: dict = {"tool": "collect_dr4_truth_features.py", "objects": int(len(truth)), "batch": a.batch, "batches": {}}
    cand, failed = collect_batches(gaia, truth, a.batch, a.tries, a.wait, a.out, state)
    if failed:  # the failure rule: one more pass over the failed batches in the same run, no substitute
        print(f"[collect_dr4_truth] second pass over the failed batches {failed}", flush=True)
        state["second_pass_of"] = list(failed)
        cand, failed = collect_batches(gaia, truth, a.batch, a.tries, a.wait, a.out, state, second_pass=True)
    status = "ok"
    if failed:
        status = "failed"
    elif cand.empty:
        status = "failed"
        print("[collect_dr4_truth] no candidate rows at all", file=sys.stderr)
    else:
        rel = gaia._release()
        deadline = time.monotonic() + 6 * 3600.0  # the optional products are merged over the union of the ids, 2,000 ids per request
        cand = merge_products(gaia, cand, rel, deadline, state)
        cand = gaia._label_rows(cand, rel, SEARCH_ARCSEC / 60.0)
        cand = gaia._dr4_finish(cand)
        bad = {c: sorted(set(cand[c].astype(str))) for c in cand.columns if c.endswith("_query_status") and set(cand[c].astype(str)) - {"ok", "tap"}}
        state["product_status_not_ok"] = bad
        cand.to_csv(a.out / "candidates.csv.gz", index=False, compression="gzip")
        matched, report = match(truth, cand)
        report.to_csv(a.out / "match_report.csv", index=False)
        out = finish(truth, matched)
        out.to_csv(a.out / "gaia_dr4_trd.csv.gz", index=False, compression="gzip")
        truth.loc[~truth["benchmark_id"].isin(out["benchmark_id"]), ["benchmark_id", "truth_class", "ra", "dec"]].to_csv(a.out / "unmatched.csv", index=False)
        state.update(candidates=int(len(cand)), matched=int(len(out)), unmatched=int(len(truth) - len(out)))
        if not a.no_all_columns:
            (a.out / "collection_state.json").write_text(json.dumps(state, indent=1))  # the registered part is safe on disk before the exploratory request
            state["all_columns"] = collect_all_columns(gaia, sorted(pd.to_numeric(out["source_id"], errors="coerce").dropna().astype("int64").unique().tolist()), a.out, a.tries, a.wait)
        if bad:
            status = "failed"  # a product that did not answer is a hole in the features: say so in the exit code
    (a.out / "collection_state.json").write_text(json.dumps(state, indent=1))
    RI.write(a.out, inputs=[a.truth], t0=t0, note="Gaia DR4 features of the truth sample (D1 of PREREG_DR4_CRITERIA_2026-12-06), OR-batched cones, ESA archive only", status=status)
    print(f"[collect_dr4_truth] {len(truth)} objects, matched {state.get('matched')}, failed batches {failed}, status {status}")
    return 0 if status == "ok" else 1


if __name__ == "__main__":
    sys.exit(main())
