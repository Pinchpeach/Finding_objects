#!/usr/bin/env python3
"""Bulk-crossmatch STAR-branch spectroscopy truth to Gaia DR3 via CDS XMatch (VizieR I/355/gaiadr3), else VizieR multi-target batches.

2.62.18: the crossmatch of the three WD HR-gates truth lists is committed (``Classifier/wd_hr_gates_gaia/``, ``wd_hr_gates_gaia.py``), so this
collector runs only when the table is rebuilt.  For that it can keep every finished VizieR block in a batch cache (``--batch-cache``: a
cancelled run keeps its progress), write only the columns the evaluation reads (``--slim``) and the provenance of the table (``--provenance``:
which service answered, the collector, the date, the radius, the SHA-256 of the truth list).  Every output row says which Gaia copy it came
from (``gaia_service``), and the stable keys of the truth lists (``specobjid``, ``desi_targetid``, ``external_id``; 2.62.15) are passed
through as text (a ``specobjid`` is larger than 2**53, so a float would round it).
"""

from __future__ import annotations
import argparse
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import numpy as np
import pandas as pd

import sys as _sys

_sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "benchmark"))
import int_keys  # noqa: E402  (2.62.21: 64-bit keys never through float)

GAIA_TABLE = "I/355/gaiadr3"  # Gaia DR3 at CDS (VizieR): the table both CDS XMatch and the VizieR fallback read
XMATCH_SERVICE = f"CDS XMatch vizier:{GAIA_TABLE}"
# The stable keys of the truth lists (benchmark/split_key, 2.62.15): carried through as text, never as numbers.
STABLE_KEYS = ("specobjid", "desi_targetid", "external_id")
META_COLUMNS = ("benchmark_id", "star_truth_class", "truth_source", "truth_quality", "origin_class")
# What evaluate_wd_hr_gates.py reads (branches/star.py ``_wd_hr_signal``, every gate of HR_GATES): the Gaia columns of the slim table.
# Kept with the identifiers, the Gaia source_id, the separation and the provenance column, nothing else (review condition of 2.62.18).
EVAL_INPUTS = ("parallax", "parallax_error", "pmra", "pmra_error", "pmdec", "pmdec_error", "ruwe", "phot_g_mean_mag", "phot_bp_mean_mag",
               "phot_rp_mean_mag", "bp_rp", "phot_bp_mean_flux", "phot_bp_mean_flux_error", "phot_rp_mean_flux", "phot_rp_mean_flux_error",
               "phot_bp_rp_excess_factor")  # fmt: skip
SLIM_GAIA = ("source_id", "_sep_arcsec", "gaia_service")
BLOCK_CACHE_VERSION = 1  # part of the key of a cached block: a change of the cached layout starts a new cache


VIZIER_RETRIES = 4  # attempts at a batch before its error is raised (a refused connection, an error status, a timeout: as before 2.61.6)
VIZIER_RETRIES_UNREADABLE = 2  # attempts whose answer could not be read before a batch larger than MIN_SPLIT is halved
RETRY_SLEEP_S = 15.0  # backoff after a failed attempt, on top of the 3-5 s pause before every request (throttle)
MIN_SPLIT = 50  # the batch is halved down to this many positions
# VizieR cones are centred on the catalogue's J2000 positions, which for
# Gaia DR3 are propagated from epoch 2016.0 by the proper motion; CDS XMatch
# matches the epoch-2016 RA_ICRS / DE_ICRS.  The fallback queries this much
# wider and measures the separation on RA_ICRS / DE_ICRS, so the 2" cut in
# run() keeps the XMatch meaning (a white dwarf moving 0.5"/yr is 8" apart
# between the two epochs; 59 of 290 LAMOST WD matches move > 1").
EPOCH_MARGIN_ARCSEC = 10.0
# CDS XMatch has no mirror and, when cdsxmatch.u-strasbg.fr does not accept connections, the operating system's connect timeout decided how long
# the query waited: 135 s in each of the three crossmatches of the WD HR-gates run of 2026-11-28 (46119429444; 07:03:59 -> 07:06:14, ConnectTimeout
# of the table-name request ``action=getVizieRTableNames``), 6.75 of its 90 minutes, before the VizieR fallback started.  astroquery sends that
# request without a timeout and the cross-match itself with conf.timeout (300 s, read), so the connect limit is set on its HTTP session for every
# request of the query: a healthy server connects in well under a second, as the VizieR mirrors (Get_data/throttle.py CONNECT_TIMEOUT_S, 2.44.0);
# the read timeout each request asked for is kept.  2.62.12.
XMATCH_CONNECT_S = 10.0


def _query_xmatch(xmatch, **kwargs):
    """``xmatch.query(**kwargs)`` with every HTTP request of the query limited to XMATCH_CONNECT_S for the connection (its read timeout kept)."""
    session = getattr(xmatch, "_session", None)
    if session is None:  # an astroquery without a session attribute: as before
        return xmatch.query(**kwargs)
    send, own = session.request, vars(session).get("request")

    def request(method, url, *a, timeout=None, **k):
        read = timeout[1] if isinstance(timeout, tuple) else timeout
        return send(method, url, *a, timeout=(XMATCH_CONNECT_S, read), **k)

    session.request = request
    try:
        return xmatch.query(**kwargs)
    finally:  # the session as it was: its class method, or an instance attribute it already had
        if own is None:
            del session.request
        else:
            session.request = own


def _unreadable_answer(e: Exception) -> bool:
    """The failure is about the answer, not about reaching a mirror: its body was cut off (a connection reset
    during the transfer, a VOTable that stops half way) or the parser rejected it.  A long answer is what a mirror
    cuts off, so a smaller batch is the remedy; a refused connection or an error status is not about the size."""
    import requests

    if isinstance(e, int_keys.InexactKeyError):  # keys that lost digits: no smaller batch brings them back (2.62.21)
        return False
    text = f"{type(e).__name__} {e}"
    return isinstance(e, (requests.exceptions.ChunkedEncodingError, requests.exceptions.ContentDecodingError, ValueError, SyntaxError)) or any(
        k in text for k in ("TableParseError", "no element found", "cut off", "ChunkedEncodingError", "IncompleteRead")
    )


def _batch_rows(v, chunk: pd.DataFrame, radius_arcsec: float, cct, throttle, halvable: bool) -> pd.DataFrame | None:
    """Gaia DR3 rows of the VizieR copy around the positions of ``chunk``, in the XMatch layout (None: no row).

    One attempt is one multi-target request, which ``throttle`` already sends to the VizieR mirrors in turn when one
    refuses, times out, answers an error status or cuts the VOTable off.  An attempt that still fails (the answer could
    not be read: ``TableParseError`` of a body that is complete but wrong, a failure of every mirror) marks the mirror
    of the last answer as failing (``throttle.distrust_last_mirror``), so the next attempt goes to another mirror, not
    to the one that just failed (until 2.61.6 a retry asked the same preferred mirror four times).  After
    ``VIZIER_RETRIES`` failures the last exception is raised; a ``halvable`` batch (larger than MIN_SPLIT) gives up
    after ``VIZIER_RETRIES_UNREADABLE`` unreadable answers, so that the caller halves it.  An outage (every mirror
    refuses, times out or answers an error status) keeps the four attempts of the code before 2.61.6: it says nothing
    about the size, and fewer attempts would only end the crossmatch sooner (2.61.6 review, CI run 46055319902)."""
    import time

    from astropy.coordinates import SkyCoord
    import astropy.units as u

    coords = SkyCoord(chunk.ra.to_numpy(float) * u.deg, chunk.dec.to_numpy(float) * u.deg)
    unreadable = 0
    for attempt in range(VIZIER_RETRIES):
        throttle.forget_last_host()  # after the query: the mirror of THIS query, or None for an answer from astroquery's cache
        try:
            # astroquery caches an answer before it parses it: a retry with the cache would read the same unreadable body
            # again and never reach ``throttle`` (Codex review of 2.61.6), so retries go to the network
            res = v.query_region(coords, radius=(radius_arcsec + EPOCH_MARGIN_ARCSEC) * u.arcsec, catalog=GAIA_TABLE, cache=attempt == 0)
            host = throttle.last_host()
            break
        except Exception as e:  # noqa: BLE001 - transient transfer / parse / server errors
            mirror = throttle.distrust_last_mirror()
            print(f"[collect_star_gaia] VizieR batch of {len(chunk)} (mirror {mirror}): {e!r}; attempt {attempt + 1}/{VIZIER_RETRIES}", flush=True)
            unreadable += _unreadable_answer(e)
            if attempt == VIZIER_RETRIES - 1 or (halvable and unreadable >= VIZIER_RETRIES_UNREADABLE):
                raise
            time.sleep(RETRY_SLEEP_S * (attempt + 1))
    if not len(res):
        return None
    part = cct.from_vizier_batch(res[0].to_pandas(), chunk)  # refuses an answer whose Gaia Source went through float (int_keys, 2.62.21)
    part["gaia_service"] = f"VizieR {GAIA_TABLE} {host or 'astroquery cache'}"
    if {"RA_ICRS", "DE_ICRS"} <= set(part.columns):  # epoch 2016.0, as CDS XMatch
        part["angDist"] = cct.sep_arcsec(
            part.truth_ra.to_numpy(float),
            part.truth_dec.to_numpy(float),
            pd.to_numeric(part.RA_ICRS, errors="coerce").to_numpy(),
            pd.to_numeric(part.DE_ICRS, errors="coerce").to_numpy(),
        )
    return part


def _block_key(block: pd.DataFrame, radius_arcsec: float) -> str:
    """The cache key of a block of truth positions: the table, the radius, the margin, the cache layout and every (id, ra, dec) of the block.
    The same positions asked again give the same key; any change of the list or the query gives another (no stale reuse)."""
    h = hashlib.sha256(f"v{BLOCK_CACHE_VERSION}|{GAIA_TABLE}|{radius_arcsec!r}|{EPOCH_MARGIN_ARCSEC!r}\n".encode())
    for b, ra, dec in block[["benchmark_id", "ra", "dec"]].itertuples(index=False):
        h.update(f"{b}|{float(ra)!r}|{float(dec)!r}\n".encode())
    return h.hexdigest()[:32]


class BlockCache:
    """Finished VizieR blocks on disk (``<key>.csv.gz`` + ``<key>.json``; the JSON is written last, so a block without it is not finished).

    The (가) part of the 2.62.18 decision: an IDIA answering 0.9 positions/s (2026-11-30) needs about four hours for the three lists, more than
    a job may run, so a cancelled run must leave its finished blocks for the next one (``actions/cache`` in the workflow).  A fresh block is
    written and read back, so a block gives the same frame whether it was just asked or taken from the cache."""

    def __init__(self, root: Path | None):
        self.root = Path(root) if root else None
        self.reused = self.asked = 0
        if self.root:
            self.root.mkdir(parents=True, exist_ok=True)

    def _paths(self, key: str) -> tuple[Path, Path]:
        return self.root / f"{key}.csv.gz", self.root / f"{key}.json"

    def get(self, key: str) -> tuple[pd.DataFrame, dict] | None:
        if not self.root:
            return None
        data, meta = self._paths(key)
        if not (data.exists() and meta.exists()):
            return None
        self.reused += 1
        return _read_block(data), json.loads(meta.read_text())

    def put(self, key: str, part: pd.DataFrame, meta: dict) -> pd.DataFrame:
        self.asked += 1
        if not self.root:
            return part
        data, mfile = self._paths(key)
        tmp = data.parent / (data.name + ".tmp.gz")
        write_csv(part, tmp)
        os.replace(tmp, data)
        mtmp = mfile.with_suffix(".tmp")
        mtmp.write_text(json.dumps(meta, sort_keys=True) + "\n")
        os.replace(mtmp, mfile)
        return _read_block(data)


def write_csv(d: pd.DataFrame, path: Path) -> None:
    """``d`` as CSV; a ``.gz`` path gets a gzip stream without the file name and time stamp pandas would put in its header, so the same rows give
    the same bytes whatever the file is called and whenever it is written (the committed tables are pinned by SHA-256)."""
    path = Path(path)
    if not str(path).endswith(".gz"):
        d.to_csv(path, index=False)
        return
    import gzip

    with open(path, "wb") as raw, gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0, compresslevel=9) as g:
        g.write(d.to_csv(index=False).encode())


def _read_block(path: Path) -> pd.DataFrame:
    d = pd.read_csv(path, low_memory=False, dtype={"benchmark_id": str, "gaia_service": str})
    return int_keys.check(d, f"batch cache block {Path(path).name}")


def _vizier_fallback(truth: pd.DataFrame, radius_arcsec: float, cache: BlockCache | None = None) -> pd.DataFrame:
    """The Gaia DR3 rows around the truth positions from the VizieR mirrors, in the XMatch layout (``_vizier_blocks`` without the block records)."""
    return _vizier_blocks(truth, radius_arcsec, cache)[0]


def _vizier_blocks(truth: pd.DataFrame, radius_arcsec: float, cache: BlockCache | None = None, block: int | None = None) -> tuple[pd.DataFrame, list[dict]]:
    """(rows in the XMatch layout, one record per block of ``block`` positions (default ``cct.VIZIER_BATCH``): positions, rows, services, time)."""
    import importlib.util
    import sys

    v2 = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(v2 / "Get_data"))
    import throttle  # VizieR mirror failover (CfA / NAOJ / IUCAA ...)

    throttle.install()
    spec = importlib.util.spec_from_file_location("v2_collect_catalog_truth", v2 / "benchmark" / "collect_catalog_truth.py")
    cct = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cct)
    from astroquery.vizier import Vizier

    # cct.vizier_multi's batches (500 positions, the XMatch layout through cct.from_vizier_batch), each retried over
    # the mirrors (_batch_rows).  An answer cut off in transfer (ChunkedEncodingError, 2026-11-14; a VOTable cut off,
    # CI run 2026-11-27, and a connection reset by CfA for every 500-position batch from this container) ended a
    # 30-minute crossmatch: when the answer cannot be read the batch is halved, and the smaller size is kept for the
    # rest (the result does not depend on how the positions are batched: each truth object keeps its nearest row).
    # 2.62.18: the positions go in fixed blocks of cct.VIZIER_BATCH, the unit of the batch cache; a halved batch is a part of its block, so the
    # key of a block does not depend on the size the halving reached.
    cache = cache or BlockCache(None)
    v = Vizier(columns=["**"], row_limit=-1)
    v.TIMEOUT = 300
    t = truth[["benchmark_id", "ra", "dec"]]
    parts, metas = [], []
    block = block or cct.VIZIER_BATCH
    size = block
    for b0 in range(0, len(t), block):
        blk = t.iloc[b0 : b0 + block]
        key = _block_key(blk, radius_arcsec)
        hit = cache.get(key)
        if hit is not None:
            part, meta = hit
            print(f"[collect_star_gaia] VizieR block {b0 + len(blk)}/{len(t)} from the batch cache ({meta.get('collected_utc')})", flush=True)
        else:
            bparts, i = [], 0
            while i < len(blk):
                chunk = blk.iloc[i : i + size]
                small = len(chunk) <= MIN_SPLIT
                try:
                    p = _batch_rows(v, chunk, radius_arcsec, cct, throttle, halvable=not small)
                except Exception as e:  # noqa: BLE001
                    if small or not _unreadable_answer(e):
                        raise
                    size = max(MIN_SPLIT, len(chunk) // 2)
                    print(f"[collect_star_gaia] VizieR answers of {len(chunk)} positions are unreadable: batches of {size} from here on", flush=True)
                    continue
                if p is not None and len(p):
                    bparts.append(p)
                i += len(chunk)
                print(f"[collect_star_gaia] VizieR batch {b0 + i}/{len(t)}", flush=True)
            part = pd.concat(bparts, ignore_index=True) if bparts else pd.DataFrame(columns=["benchmark_id", "angDist", "gaia_service"])
            services = part.gaia_service.value_counts().to_dict() if len(part) else {}
            meta = dict(key=key, positions=len(blk), rows=len(part), services={str(k): int(n) for k, n in services.items()}, first_id=str(blk.benchmark_id.iloc[0]),
                        last_id=str(blk.benchmark_id.iloc[-1]), collected_utc=dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))  # fmt: skip
            part = cache.put(key, part, meta)
        if len(part):
            parts.append(part)
        metas.append(meta)
    out = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(columns=["benchmark_id", "angDist", "gaia_service"])
    return out, metas


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def read_truth(path: Path) -> pd.DataFrame:
    """The truth list with its stable keys and ids as text (``specobjid`` > 2**53 would lose digits as a float)."""
    return int_keys.check(pd.read_csv(path, dtype={k: str for k in (*STABLE_KEYS, "benchmark_id")}, low_memory=False), f"truth list {Path(path).name}")


def run(truth_path: Path, out: Path, max_sep_arcsec: float = 2.0, min_matches: int = 500, batch_cache: Path | None = None, slim: bool = False,
        provenance: Path | None = None):
    """Crossmatch the truth list at ``truth_path`` to Gaia DR3 and write ``out`` (``.gz``: gzip without file name and time stamp, so the same rows
    give the same bytes).  ``batch_cache``: directory of finished VizieR blocks (kept between runs).  ``slim``: only the identifiers, the stable keys, the
    Gaia ``source_id``, the separation, ``gaia_service`` and the columns the WD HR gates read.  ``provenance``: a JSON file with where and how the
    table was made."""
    from astroquery.xmatch import XMatch
    from astropy.table import Table
    import astropy.units as u

    truth = read_truth(truth_path)
    req = {"benchmark_id", "ra", "dec", "star_truth_class"}
    if not req.issubset(truth.columns):
        raise KeyError(f"truth missing {sorted(req-set(truth.columns))}")
    upload = truth[["benchmark_id", "ra", "dec"]].rename(columns={"ra": "truth_ra", "dec": "truth_dec"})
    cache = BlockCache(batch_cache)
    blocks: list[dict] = []
    try:
        xm = _query_xmatch(
            XMatch,
            cat1=Table.from_pandas(upload),
            cat2=f"vizier:{GAIA_TABLE}",
            max_distance=max_sep_arcsec * u.arcsec,
            colRA1="truth_ra",
            colDec1="truth_dec",
        ).to_pandas()
        int_keys.check(xm, XMATCH_SERVICE)
        xm["gaia_service"] = XMATCH_SERVICE
        when = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        blocks = [dict(positions=len(truth), rows=len(xm), services={XMATCH_SERVICE: int(len(xm))}, collected_utc=when)]
    except Exception as e:  # noqa: BLE001
        # cdsxmatch.u-strasbg.fr refuses connections at times (2026-11-12,
        # 2026-11-13): the same Gaia table through VizieR multi-target
        # queries with mirror failover, as benchmark/collect_catalog_truth.py
        # does since 2.51.3 (angDist / truth_ra / truth_dec in the XMatch layout).
        print(f"[collect_star_gaia] CDS XMatch ERROR {e!r}; trying VizieR multi-target batches", flush=True)
        xm, blocks = _vizier_blocks(truth, max_sep_arcsec, cache)
    xm["benchmark_id"] = xm["benchmark_id"].astype(str)
    mp = {
        "Source": "source_id",
        "RA_ICRS": "ra",
        "DE_ICRS": "dec",
        "RAdeg": "ra",
        "DEdeg": "dec",
        "Plx": "parallax",
        "e_Plx": "parallax_error",
        "pmRA": "pmra",
        "e_pmRA": "pmra_error",
        "pmDE": "pmdec",
        "e_pmDE": "pmdec_error",
        "RUWE": "ruwe",
        "Gmag": "phot_g_mean_mag",
        "BPmag": "phot_bp_mean_mag",
        "RPmag": "phot_rp_mean_mag",
        "BP-RP": "bp_rp",
        "FG": "phot_g_mean_flux",
        "e_FG": "phot_g_mean_flux_error",
        "FBP": "phot_bp_mean_flux",
        "e_FBP": "phot_bp_mean_flux_error",
        "FRP": "phot_rp_mean_flux",
        "e_FRP": "phot_rp_mean_flux_error",
        "E(BP/RP)": "phot_bp_rp_excess_factor",
    }
    for old, new in mp.items():
        if old in xm.columns and new not in xm.columns:
            xm = xm.rename(columns={old: new})
    if "angDist" in xm.columns:
        xm["_sep_arcsec"] = pd.to_numeric(xm["angDist"], errors="coerce")
    else:

        def sep(ra1, dec1, ra2, dec2):
            r1, d1, r2, d2 = map(np.radians, [ra1, dec1, ra2, dec2])
            a = np.sin((d2 - d1) / 2) ** 2 + np.cos(d1) * np.cos(d2) * np.sin((r2 - r1) / 2) ** 2
            return np.degrees(2 * np.arcsin(np.sqrt(np.clip(a, 0, 1)))) * 3600

        xm["_sep_arcsec"] = sep(
            pd.to_numeric(xm.truth_ra, errors="coerce"),
            pd.to_numeric(xm.truth_dec, errors="coerce"),
            pd.to_numeric(xm.ra, errors="coerce"),
            pd.to_numeric(xm.dec, errors="coerce"),
        )
    xm = xm[pd.to_numeric(xm["_sep_arcsec"], errors="coerce") <= max_sep_arcsec]
    xm = xm.sort_values(["benchmark_id", "_sep_arcsec"], kind="mergesort").drop_duplicates("benchmark_id")
    # the identifiers of the truth list and its stable keys (as text, 2.62.15 follow-up); a key the Gaia answer also has keeps the truth list's
    meta = truth[[c for c in (*META_COLUMNS, *STABLE_KEYS) if c in truth.columns]]
    xm = xm.drop(columns=[c for c in meta.columns if c != "benchmark_id" and c in xm.columns])
    outdf = meta.merge(xm, on="benchmark_id", how="inner")
    if slim:
        missing = [c for c in (*SLIM_GAIA, *EVAL_INPUTS) if c not in outdf.columns]
        if missing:  # a slim table without an input of the gates would change the evaluation without saying so
            raise KeyError(f"Gaia answer without the evaluation columns {missing}")
        outdf = outdf[[c for c in meta.columns] + list(SLIM_GAIA) + list(EVAL_INPUTS)]
    out.parent.mkdir(parents=True, exist_ok=True)
    int_keys.check(outdf, f"Gaia crossmatch table {out.name}")  # never write a table whose keys lost digits
    write_csv(outdf, out)
    cov = len(outdf) / len(truth)
    print(f"[OK] truth={len(truth)} Gaia matched={len(outdf)} coverage={cov:.4f} -> {out}")
    print(outdf.star_truth_class.value_counts().to_string())
    if cache.root:
        print(f"[collect_star_gaia] batch cache {cache.root}: {cache.reused} block(s) reused, {cache.asked} asked", flush=True)
    if provenance:
        write_provenance(provenance, truth_path, truth, outdf, out, max_sep_arcsec, blocks, cache)
    if len(outdf) < min_matches:
        raise RuntimeError(f"Gaia coverage too low: {len(outdf)}/{len(truth)}; min_matches={min_matches}")
    return out


def _git_commit() -> str | None:
    if os.environ.get("GITHUB_SHA"):
        return os.environ["GITHUB_SHA"]
    import subprocess

    r = subprocess.run(["git", "rev-parse", "HEAD"], cwd=Path(__file__).resolve().parent, capture_output=True, text=True)
    return r.stdout.strip() or None


def write_provenance(path: Path, truth_path: Path, truth: pd.DataFrame, outdf: pd.DataFrame, out: Path, radius: float, blocks: list[dict],
                     cache: BlockCache) -> dict:
    """Where the rows of ``out`` come from (review condition 2 of 2.62.18): the Gaia copy and which service or mirror answered (counted over
    the rows of the table), the collector (file SHA-256, v2 version, commit), the dates of the blocks, the radius, the truth list (SHA-256)."""
    v2 = Path(__file__).resolve().parents[1]
    services = outdf.gaia_service.value_counts().to_dict() if "gaia_service" in outdf else {}
    dates = sorted(b["collected_utc"] for b in blocks if b.get("collected_utc"))
    vizier = any(not str(k).startswith("CDS XMatch") for k in services)
    rec = dict(
        gaia_release="Gaia DR3",
        gaia_table=GAIA_TABLE,
        services={str(k): int(n) for k, n in sorted(services.items())},
        match_radius_arcsec=radius,
        vizier_query_radius_arcsec=(radius + EPOCH_MARGIN_ARCSEC) if vizier else None,
        separation="from the truth position to RA_ICRS / DE_ICRS (epoch 2016.0), the position CDS XMatch matches",
        collector="Classifier/collect_star_gaia.py",
        collector_sha256=sha256_file(Path(__file__)),
        v2_version=(v2 / "VERSION").read_text().strip() if (v2 / "VERSION").exists() else None,
        git_commit=_git_commit(),
        collected_utc_first=dates[0] if dates else None,
        collected_utc_last=dates[-1] if dates else None,
        blocks=len(blocks),
        blocks_from_batch_cache=cache.reused,
        truth_file=str(truth_path),
        truth_sha256=sha256_file(Path(truth_path)),
        truth_rows=int(len(truth)),
        matched=int(len(outdf)),
        table=Path(out).name,
        table_sha256=sha256_file(Path(out)),
        columns=list(outdf.columns),
    )
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(rec, indent=1, sort_keys=True) + "\n")
    return rec


def main():
    p = argparse.ArgumentParser()
    root = Path(__file__).resolve().parent
    p.add_argument("--truth", type=Path, default=root / "star_truth.csv")
    p.add_argument("--out", type=Path, default=root / "star_gaia_features.csv")
    p.add_argument("--min-matches", type=int, default=500)
    p.add_argument("--batch-cache", type=Path, default=None, help="directory of finished VizieR blocks, reused by the next run (2.62.18)")
    p.add_argument("--slim", action="store_true", help="only the identifiers, stable keys, source_id, separation, gaia_service and the columns of the WD HR gates")
    p.add_argument("--provenance", type=Path, default=None, help="write where and how the table was made to this JSON file")
    a = p.parse_args()
    run(a.truth, a.out, min_matches=a.min_matches, batch_cache=a.batch_cache, slim=a.slim, provenance=a.provenance)


if __name__ == "__main__":
    main()
