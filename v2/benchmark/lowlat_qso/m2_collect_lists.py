#!/usr/bin/env python3
"""M2 main collection (PREREG_M2_SCORING_2026-12-07.md section 10 steps 4-5; PLAN_M2_PUBLISHED_QSO_LISTS_2026-12-06.md section 10): the published quasar lists, matched to the benchmark objects.

    python m2_collect_lists.py --config m2_list_columns_v1.json --out DIR [--work DIR] [--requests-before N]

Nothing is decided here.  The tool asks the services for the three VizieR tables and the three Zenodo files, builds the membership tables with ``list_membership.py`` (position within 1 arcsec, the
0.5 and 2 arcsec variants for the scored sample, the Gaia ``source_id`` second reading) and writes what it did.  It does NOT run before the test queries of ``m2_test_queries.py`` are in ADDENDUM 1:
the column names, the query radius and the file checksums it needs come from the machine-readable companion of ADDENDUM 1 (``--config``), and a config that is missing or incomplete stops the run
(no default for any of them).

What is queried (the approved scope relayed by the evaluation session; a different number of positions stops the run): the positions of the 5,848 TRAIN objects of ``sdss_sky`` and of the 4,795
``desi_external`` objects = 10,643 positions, the test and calibration positions are never sent (``cv_folds.reject_split_ids``), the three VizieR tables (CatNorth, CatSouth, CatGlobe) in blocks of
``batch_positions`` positions (a multi-target request: about 43 requests per table for 250), each position with the cone radius of the config; the three Zenodo files
(``quaia_G20.5.fits``, ``quaia_G20.0.fits``, ``Gaia_unWISE_AGNs.fits``) once each, with size and md5 checked against the record and the config.  The request cap (200, test queries included) is checked
before every request: ``--requests-before`` is what the test queries and any earlier part of the collection already used.

CatNorth by its authors' definition (ADDENDUM 1, the PREREG 3.2 exception rule, trigger widened to "row count unknown" because the VizieR row counts could not be read): when the config names the two
columns (``vizier.catnorth.author_cut``: the columns, the operators written out as text and the pre-registered numbers), ``membership_catnorth`` is built from the rows with ``p_QSO_mean > 0.95`` (strict)
AND ``log f_PM0 >= -4`` (inclusive; a missing value does not satisfy it) -- the cut is applied first and the nearest-position / ``source_id`` readings look only at the rows that passed (a closer row that
failed the cut does not hide a row that passed) -- and ``membership_catnorth_allrows`` (the "row is in the table" reading, not scored) from all rows.  ``collect_info.json`` carries how many rows each reading has
and what the cut removed (``p_le_min``, ``p_eq_min``, ``f_lt_min``, ``f_eq_min``, ``f_eq_99``, the empty cells).  The thresholds and operators are the pre-registered ones; the config cannot change them.
``vizier.catglobe.catnorth_cut_reading`` is the same definition read on the CatGlobe columns: a description of CatGlobe for the table-integrity counts (``membership_catglobe_catnorthcut``, 1 arcsec, never scored).
``vizier.catglobe.north_link_col`` names the column that links a CatGlobe row to CatNorth (the integrity count 3); the answer must have it.

Failure rule (fixed before the run, as for the DR4 collections): a block that fails is asked ONE more time; when it fails again it is reported as missing and NOTHING replaces it; a list with a missing
block is incomplete and gets no membership table; the files are written whatever happened and the exit code is 1 when anything is missing, so the job fails AFTER the files are kept.  A block that
worked is kept in ``vizier_cache`` (the artifact of the run) and a resumed run (``--resume``) takes it over instead of asking again, if it was made for the same positions and the same config.

Exact keys: Gaia ``source_id`` is read and kept as TEXT; the id column that the CONFIG names (``Gaia``, ``GaiaDR3``: the list of key names of ``int_keys`` does not know them) must arrive as an exact integer: a column
that came as float (a 19-digit key does not survive float64) fails the block, and so does an RA/Dec cell that is not empty and not a number (no silent NaN); the id of every row of a finished list is checked
to be plain integer text (a failed block is asked once more, then it is reported as missing and the list is incomplete).

Output (``DIR``): ``positions_queried.csv.gz``; ``vizier_rows/<list>_rows.csv.gz`` (the table rows inside the cones: every column, ids as text, one row per ``source_id``); ``lists_info.csv`` (per list: source, rows,
bytes, SHA-256, md5); ``membership_sdss_train/`` and ``membership_desi_external/`` (``membership_<name>[@r].csv.gz``, counts, info of ``list_membership.py``); ``collect_info.json`` (requests, seconds,
blocks, failures, the config); ``run_info.json``.  The 2.7 million-row slim copies of the Zenodo lists stay in ``--work`` (not committed).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
V2 = HERE.parents[1]
sys.path.insert(0, str(V2 / "Get_data"))
sys.path.insert(0, str(V2 / "benchmark"))
sys.path.insert(0, str(HERE))
import cv_folds  # noqa: E402
import vizier_status as VS  # noqa: E402
import int_keys  # noqa: E402
import m2_test_queries as TQ  # noqa: E402

LIST_MEMBERSHIP = HERE / "list_membership.py"
SAMPLE_DIRS = {"sdss_train": V2 / "benchmark" / "sdss_sky", "desi_external": V2 / "benchmark" / "desi_external"}
EXPECTED_POSITIONS = {"sdss_train": 5848, "desi_external": 4795}  # the approved scope: 10,643 positions in all
VIZIER_LISTS = ("catnorth", "catsouth", "catglobe")
ZENODO_LISTS = ("quaia", "quaia_g20", "shu_c75")
RADII_SCORED = (1.0, 0.5, 2.0)  # the list name carries "@0.5" / "@2" for the variants (PREREG 3.4)
VARIANT_TAG = {1.0: "", 0.5: "@0.5", 2.0: "@2"}
MIN_QUERY_RADIUS_ARCSEC = 2.0  # the 2 arcsec sensitivity needs cones of at least this size
CONFIG_SCHEMA = 1
AUTHOR_CUT = {"p_min": 0.95, "f_min": -4.0, "p_op": ">", "f_op": ">="}  # CatNorth as its authors define it: p_QSO_mean > 0.95 (strict) AND log f_PM0 >= -4 (inclusive); PREREG 3.2, the exception rule; ADDENDUM 1 widens its trigger to "row count unknown"
CUT_KEYS = {"p_col", "p_op", "p_min", "f_col", "f_op", "f_min"}
CUT_READINGS = {"catnorth": "author_cut", "catglobe": "catnorth_cut_reading"}  # list -> the config key: CatNorth's own definition, and the same definition read on CatGlobe's columns (descriptive, never scored)
RADII_DESCRIPTIVE = (1.0,)  # the CatGlobe reading of the CatNorth definition is made at 1 arcsec only
NORTH_LINK_KEY = "north_link_col"  # CatGlobe only: the column that links a row to CatNorth (the table-integrity count 3)


class TableMismatch(ValueError):
    """The answer does not have the column the config names: a config/table mismatch, not an outage.  Not asked again; stops the run."""


# --- config ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------
def _cut_problems(where: str, cut) -> list[str]:
    """The checks of one cut block (``author_cut`` or ``catnorth_cut_reading``): exactly the six keys, string columns, the pre-registered numbers and the operators written out as text (">" for p, ">=" for f)."""
    if not isinstance(cut, dict) or set(cut) != CUT_KEYS:
        return [f"{where} must hold exactly {', '.join(sorted(CUT_KEYS))}"]
    out = []
    for k in ("p_col", "f_col"):
        if not isinstance(cut[k], str) or not cut[k]:
            out.append(f"{where}.{k} must be a column name")
    if cut["p_col"] == cut["f_col"]:
        out.append(f"{where}: p_col and f_col are the same column")
    for k, want in (("p_min", AUTHOR_CUT["p_min"]), ("f_min", AUTHOR_CUT["f_min"])):
        if isinstance(cut[k], bool) or not isinstance(cut[k], (int, float)) or cut[k] != want:
            out.append(f"{where}.{k} must be {want} (the pre-registered value), got {cut[k]!r}")
    for k in ("p_op", "f_op"):
        if cut[k] != AUTHOR_CUT[k]:
            out.append(f"{where}.{k} must be {AUTHOR_CUT[k]!r} (the pre-registered operator, written as text), got {cut[k]!r}")
    return out


def load_config(path: Path) -> dict:
    """The machine-readable companion of ADDENDUM 1.  Every key is required; nothing has a default."""
    cfg = json.loads(Path(path).read_text())
    problems = []
    if cfg.get("schema") != CONFIG_SCHEMA:
        problems.append(f"schema must be {CONFIG_SCHEMA}")
    for key in ("query_radius_arcsec", "batch_positions", "request_cap"):
        if not isinstance(cfg.get(key), (int, float)) or isinstance(cfg.get(key), bool):
            problems.append(f"{key} is missing or not a number")
    if isinstance(cfg.get("query_radius_arcsec"), (int, float)) and cfg["query_radius_arcsec"] < MIN_QUERY_RADIUS_ARCSEC:
        problems.append(f"query_radius_arcsec {cfg['query_radius_arcsec']} is below {MIN_QUERY_RADIUS_ARCSEC} (the 2 arcsec variant needs it)")
    if isinstance(cfg.get("batch_positions"), (int, float)) and not 1 <= cfg["batch_positions"] <= 500:
        problems.append("batch_positions must be between 1 and 500")
    if isinstance(cfg.get("request_cap"), (int, float)) and cfg["request_cap"] > TQ.REQUEST_CAP:
        problems.append(f"request_cap {cfg['request_cap']} is above the approved cap {TQ.REQUEST_CAP}")
    for group, names, need in (("vizier", VIZIER_LISTS, ("table", "id", "ra", "dec")), ("zenodo", ZENODO_LISTS, ("record", "file", "ra", "dec", "size", "md5", "id"))):
        block = cfg.get(group)
        if not isinstance(block, dict) or set(block) != set(names):
            problems.append(f"{group} must hold exactly {list(names)}")
            continue
        for name in names:
            for k in need:
                if k not in block[name] or (k != "id" and block[name][k] in (None, "")):
                    problems.append(f"{group}.{name}.{k} is missing")
            if group == "vizier" and not block[name].get("id"):
                problems.append(f"{group}.{name}.id is missing (the VizieR lists are read by Gaia source_id too)")
            if group == "zenodo" and "size" in block[name]:
                size = block[name]["size"]
                if isinstance(size, bool) or not isinstance(size, int) or size <= 0:
                    problems.append(f"{group}.{name}.size must be a positive integer (bytes), got {size!r}")
    if isinstance(cfg.get("vizier"), dict):
        for name, spec in cfg["vizier"].items():
            if not isinstance(spec, dict):
                continue
            for lst, key in CUT_READINGS.items():
                if key in spec and name != lst:
                    problems.append(f"vizier.{name}.{key}: only {lst} has it ({'CatNorth is the only list with an author definition' if lst == 'catnorth' else 'the CatNorth definition read on the CatGlobe columns is a description of CatGlobe only'})")
                elif key in spec:
                    problems += _cut_problems(f"vizier.{name}.{key}", spec[key])
            if NORTH_LINK_KEY in spec:
                if name != "catglobe":
                    problems.append(f"vizier.{name}.{NORTH_LINK_KEY}: only CatGlobe has the link to CatNorth")
                elif not isinstance(spec[NORTH_LINK_KEY], str) or not spec[NORTH_LINK_KEY]:
                    problems.append(f"vizier.catglobe.{NORTH_LINK_KEY} must be a column name")
    if problems:
        raise ValueError("config " + str(path) + ": " + "; ".join(problems))
    return cfg


# --- the positions ------------------------------------------------------------------------------------------------------------------------------------------------------------------
def build_samples(sample_dirs=None, expected=None):
    """(positions to query, one sample table per scored/unscored sample).  The TRAIN split of sdss_sky and all of desi_external; any other count stops the run.

    A sample table has benchmark_id, ra, dec, gaia_source_id (text; blank when the object has no Gaia match in its feature file)."""
    dirs = sample_dirs or SAMPLE_DIRS
    expected = expected or EXPECTED_POSITIONS
    samples = {}
    for name, d in dirs.items():
        d = Path(d)
        truth = pd.read_csv(d / "truth.csv", usecols=["benchmark_id", "ra", "dec"], dtype={"benchmark_id": str})
        if name == "sdss_train":
            manifest = pd.read_csv(d / "manifest.csv", dtype={"benchmark_id": str})
            train = manifest.loc[manifest["split"].astype(str) == "train", "benchmark_id"]
            truth = truth[truth["benchmark_id"].isin(set(train))]
            cv_folds.reject_split_ids(truth["benchmark_id"].astype(str), manifest, allowed=("train",))  # nothing of another split goes out
        truth = truth.sort_values("benchmark_id", kind="stable").reset_index(drop=True)
        if len(truth) != expected[name] or truth["benchmark_id"].duplicated().any():
            raise ValueError(f"{name}: {len(truth)} positions (expected {expected[name]}; duplicates {int(truth['benchmark_id'].duplicated().sum())}): the approved scope is {sum(expected.values())} positions")
        gaia = d / "catalog_features" / "gaia_dr3_trd.csv.gz"
        ids = pd.Series(pd.NA, index=truth.index, dtype="string")
        if gaia.exists():
            g = pd.read_csv(gaia, usecols=["benchmark_id", "source_id"], dtype={"benchmark_id": str, "source_id": str})
            if g["benchmark_id"].duplicated().any():
                raise ValueError(f"{gaia}: duplicate benchmark_id")
            int_keys.check(g, f"{gaia}")
            ids = truth["benchmark_id"].map(g.set_index("benchmark_id")["source_id"]).astype("string")
        truth["gaia_source_id"] = ids
        samples[name] = truth
    positions = pd.concat([s.assign(sample=n)[["benchmark_id", "ra", "dec", "sample"]] for n, s in samples.items()], ignore_index=True)
    if positions["benchmark_id"].duplicated().any():
        raise ValueError("a benchmark_id is in both samples")
    positions = positions.sort_values("benchmark_id", kind="stable").reset_index(drop=True)
    return positions, samples


def sha256_frame(df: pd.DataFrame) -> str:
    return hashlib.sha256(df.to_csv(index=False, float_format="%.9f", lineterminator="\n").encode()).hexdigest()


def sha256_file(path: Path, md5=False):
    h, m = hashlib.sha256(), hashlib.md5()  # noqa: S324 - the Zenodo record carries md5
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
            m.update(chunk)
    return (h.hexdigest(), m.hexdigest()) if md5 else h.hexdigest()


# --- VizieR ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------
def vizier_block(table: str, ra, dec, radius_arcsec: float) -> pd.DataFrame:
    """ONE multi-target request: all rows of ``table`` within the radius of any of the positions (every column).  The ids are checked to be exact."""
    from vizier_status import new_vizier  # Get_data/: QUERY_STATUS=ERROR raises with the server's sentence whatever the astroquery version (O1)
    from astropy.coordinates import SkyCoord
    import astropy.units as u

    v = new_vizier(columns=["**"], row_limit=-1)
    v.TIMEOUT = 300
    res = v.query_region(SkyCoord(np.asarray(ra, float) * u.deg, np.asarray(dec, float) * u.deg), radius=radius_arcsec * u.arcsec, catalog=table)
    if not len(res):
        return pd.DataFrame()
    df = res[0].to_pandas()
    return int_keys.check(df, f"VizieR {table}")


def blank_text(df: pd.DataFrame) -> pd.DataFrame:
    """Every cell as text: ids exactly as they are (nothing goes through float) and a missing value is the empty text.  Written out explicitly because ``astype(str)`` turns NaN into
    the word "nan" in pandas 2 and leaves it missing in pandas 3 -- the cache file and the in-memory table must read the same either way."""
    return df.astype(object).where(df.notna(), "").astype(str)


def dedupe_rows(rows: pd.DataFrame, spec: dict) -> pd.DataFrame:
    """A row inside the cones of two objects (or two blocks) is one list row.  A row WITH an id is the same row when the id is the same; rows without an id are not one row because they share the empty id:
    they are the same row only when their (RA, Dec) text is the same, so that ``rows_without_id`` counts the rows the table has."""
    has_id = rows[spec["id"]].astype(str).str.strip() != ""
    with_id = rows[has_id].drop_duplicates(subset=[spec["id"]], keep="first")
    without_id = rows[~has_id].drop_duplicates(subset=[spec["ra"], spec["dec"]], keep="first")
    return pd.concat([with_id, without_id], ignore_index=True)


def cut_blocks(spec: dict) -> list[dict]:
    """The cut blocks of a list's config (CatNorth: ``author_cut``; CatGlobe: ``catnorth_cut_reading``), if any."""
    return [spec[k] for k in CUT_READINGS.values() if spec.get(k)]


def required_columns(spec: dict) -> list[str]:
    """The columns a non-empty answer must have: id, RA, Dec, the columns of the cut blocks and the CatNorth link column.  A config that names a column the table does not have is refused at the first answer."""
    cols = [spec["id"], spec["ra"], spec["dec"]]
    for cut in cut_blocks(spec):
        cols += [cut["p_col"], cut["f_col"]]
    if spec.get(NORTH_LINK_KEY):
        cols.append(spec[NORTH_LINK_KEY])
    return list(dict.fromkeys(cols))


def author_cut_mask(rows: pd.DataFrame, cut: dict) -> tuple[pd.Series, dict]:
    """Rows that satisfy the authors' definition: p > p_min (strict) AND f >= f_min.  A cell that is empty or not a number does not satisfy it (the definition cannot be met by a missing value).

    The counts (all rows given, i.e. the rows inside the cones) say what the cut removed: ``p_le_min`` (p at or below 0.95, of them ``p_eq_min`` exactly 0.95), ``f_lt_min`` (f below -4), ``f_eq_min``
    (f exactly -4: the cell the cut keeps and a floor value could sit in) and ``f_eq_99`` (the value 99 of the HCT definition, kept as the rule is written); empty cells are ``p_missing`` / ``f_missing``."""
    p = pd.to_numeric(rows[cut["p_col"]], errors="coerce")
    f = pd.to_numeric(rows[cut["f_col"]], errors="coerce")
    mask = (p > cut["p_min"]) & (f >= cut["f_min"])
    return mask, {"rows": int(len(rows)), "pass": int(mask.sum()), "fail": int((~mask).sum()), "p_missing": int(p.isna().sum()), "f_missing": int(f.isna().sum()),
                  "pass_p_only": int((p > cut["p_min"]).sum()), "pass_f_only": int((f >= cut["f_min"]).sum()),
                  "p_le_min": int((p <= cut["p_min"]).sum()), "p_eq_min": int((p == cut["p_min"]).sum()), "f_lt_min": int((f < cut["f_min"]).sum()), "f_eq_min": int((f == cut["f_min"]).sum()), "f_eq_99": int((f == 99).sum()),
                  "p_col": cut["p_col"], "p_op": cut["p_op"], "p_min": cut["p_min"], "f_col": cut["f_col"], "f_op": cut["f_op"], "f_min": cut["f_min"]}


def empty_cut_info(cut: dict) -> dict:
    """The counts of a cut when no row came back at all (the record still says which definition was applied)."""
    return {"rows": 0, "pass": 0, "fail": 0, "p_missing": 0, "f_missing": 0, "pass_p_only": 0, "pass_f_only": 0, "p_le_min": 0, "p_eq_min": 0, "f_lt_min": 0, "f_eq_min": 0, "f_eq_99": 0, **cut}


def answer_problems(rows: pd.DataFrame, spec: dict) -> list[str]:
    """What is wrong with the values of an answer (as read from the service, before the cells become text): an id column that is not an exact integer (the configured column, whatever its name: the
    list of 64-bit key names does not know ``Gaia`` or ``GaiaDR3``) and an RA or Dec that is not empty and does not read as a number (``to_numeric(errors="coerce")`` would turn it into a silent NaN)."""
    out = []
    for line in int_keys.problems(rows, keys=(spec["id"],)):
        out.append(line)
    for role in ("ra", "dec"):
        col = rows[spec[role]]
        text = col.astype(object).where(col.notna(), "").astype(str).str.strip()
        bad = text[(text != "") & pd.to_numeric(text, errors="coerce").isna()]
        if len(bad):
            out.append(f"{spec[role]}: {len(bad)} value(s) that are neither empty nor a number (e.g. {bad.iloc[0]!r})")
    return out


def check_list_ids(frame: pd.DataFrame, spec: dict, where: str) -> int:
    """The id column of the rows of a finished list must be plain integer text (a float written as text, ``2.6794765122394435e+18``, would make the ``source_id`` reading fail without a message).  Returns the
    number of rows without an id (empty cell: the row still has a position)."""
    ids = frame[spec["id"]].astype(str).str.strip()
    bad = ids[(ids != "") & ~ids.str.fullmatch(r"-?[0-9]+")]
    if len(bad):
        raise int_keys.InexactKeyError(f"{where}: {len(bad)} id value(s) in '{spec['id']}' are not plain integers (e.g. {bad.iloc[0]!r}): the key went through float")
    return int((ids == "").sum())


STATUS_CHECK = "v1"  # the marker of a block answer that went through the QUERY_STATUS check of vizier_status.new_vizier (a block written by the older code has none)


def _cache_key(positions_sha: str, cfg: dict, name: str) -> str:
    v = cfg["vizier"][name]
    return hashlib.sha256(json.dumps([positions_sha, v["table"], v["id"], cfg["query_radius_arcsec"], cfg["batch_positions"]]).encode()).hexdigest()[:16]


def collect_vizier_list(name, cfg, positions, positions_sha, cache_dir: Path, counter, requests_before, block_fn=vizier_block, sleep=time.sleep, wait=30.0, resume=False, cap=None, margin=0):
    """All blocks of one list.  Returns (rows DataFrame or None when incomplete, record).  ``cap``: the request cap of this run (default: the config's); ``margin``: a block is not started, and a
    failed block is not asked a second time, when ``margin`` or fewer requests are left (an attempt can count several requests: every mirror attempt is one).  So, as long as one attempt counts at most
    ``margin`` requests, the requests used never pass ``cap`` whatever the services do."""
    spec, radius, bsz = cfg["vizier"][name], float(cfg["query_radius_arcsec"]), int(cfg["batch_positions"])
    cap = int(cfg["request_cap"]) if cap is None else int(cap)
    d = cache_dir / name
    d.mkdir(parents=True, exist_ok=True)
    key = _cache_key(positions_sha, cfg, name)
    blocks, parts, missing = [], [], []
    n_blocks = -(-len(positions) // bsz)
    for b in range(n_blocks):
        meta_path, rows_path = d / f"{b:04d}.json", d / f"{b:04d}.csv.gz"
        chunk = positions.iloc[b * bsz : (b + 1) * bsz]
        rec = {"block": b, "positions": int(len(chunk))}
        if resume and meta_path.exists():
            old = json.loads(meta_path.read_text())
            # a block with rows proves itself; a block with NO row is taken over only if its answer was status-checked (STATUS_CHECK): an older zero-row block may be a server error that was read as "no rows" (O1/R6)
            if old.get("key") == key and old.get("status") == "ok" and (old.get("rows") or old.get("status_check") == STATUS_CHECK):
                rec.update(status="ok", rows=old["rows"], attempts=old.get("attempts", []), reused=True)
                if old["rows"]:
                    parts.append(pd.read_csv(rows_path, dtype=str, keep_default_na=False))
                blocks.append(rec)
                continue
        rec["attempts"] = []
        got = None
        n_before = counter.n
        if margin and requests_before + counter.n + margin >= cap:  # no room for a whole block: do not start one (the check before an attempt cannot stop the mirrors inside it)
            rec["attempts"].append({"attempt": 1, "error": f"block not started: {cap - requests_before - counter.n} request(s) left of the cap {cap}, a block may count up to {margin}"})
            rec.update(status="missing", requests=0)
            missing.append(b)
            blocks.append(rec)
            continue
        for attempt in (1, 2):
            used = requests_before + counter.n
            if used >= cap:
                rec["attempts"].append({"attempt": attempt, "error": f"request cap {cap} reached ({used} requests used): nothing more is asked"})
                break
            if attempt > 1 and margin and used + margin >= cap:  # the margin holds before EVERY attempt, not only the first: the retry of a block can count several requests too (every mirror attempt is one)
                rec["attempts"].append({"attempt": attempt, "error": f"retry not started: {cap - used} request(s) left of the cap {cap}, an attempt may count up to {margin}"})
                break
            t0 = time.monotonic()
            try:
                got = block_fn(spec["table"], chunk["ra"].to_numpy(), chunk["dec"].to_numpy(), radius)
                if len(got):
                    absent = [c for c in required_columns(spec) if c not in got.columns]
                    if absent:
                        raise TableMismatch(f"{name}: the answer of block {b} has no column(s) {absent} (has {list(got.columns)[:12]}): the config does not match the table")
                    wrong = answer_problems(got, spec)
                    if wrong:  # an id that went through float, an RA/Dec that is not a number: this answer is not used (the block fails, is asked once more, then it is missing)
                        raise ValueError("answer not usable: " + "; ".join(wrong))
                rec["attempts"].append({"attempt": attempt, "seconds": round(time.monotonic() - t0, 1), "error": None})
                break
            except TableMismatch:
                raise
            except Exception as exc:  # noqa: BLE001 - reported; nothing replaces the block
                got = None  # an answer that was refused is not an answer
                rec["attempts"].append({"attempt": attempt, "seconds": round(time.monotonic() - t0, 1), "error": f"{type(exc).__name__}: {exc}"[:300]})
                print(f"[m2_collect] {name} block {b} attempt {attempt} failed: {rec['attempts'][-1]['error']}", flush=True)
                if attempt == 1 and requests_before + counter.n < cap and not (margin and requests_before + counter.n + margin >= cap):  # no waiting for a retry that the loop will refuse
                    sleep(wait)
        if got is None:
            rec["status"] = "missing"
            missing.append(b)
        else:
            if len(got):
                got = blank_text(got)
                got.to_csv(rows_path, index=False)
                parts.append(got)
            meta_path.write_text(json.dumps({"key": key, "status": "ok", "rows": int(len(got)), "attempts": rec["attempts"], "status_check": STATUS_CHECK, "astroquery": VS.astroquery_version()}))
            rec.update(status="ok", rows=int(len(got)))
        rec["requests"] = counter.n - n_before  # what the counter saw for this block (the largest of a run is what ``margin`` has to cover)
        blocks.append(rec)
        print(f"[m2_collect] {name} block {b + 1}/{n_blocks} {rec['status']} (requests so far {requests_before + counter.n})", flush=True)
    zero = [r["block"] for r in blocks if r["status"] == "ok" and r.get("rows") == 0]  # answered, status not ERROR, no row (criterion: WORK_REPORT_2026-12-12_m2_tool_fixes.md section 2)
    info = {"list": name, "table": spec["table"], "blocks": n_blocks, "blocks_ok": sum(r["status"] == "ok" for r in blocks), "missing_blocks": missing, "zero_row_blocks": zero, "zero_row_block_count": len(zero),
            "block_records": blocks}
    if missing:
        return None, info
    rows = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(columns=[spec["id"], spec["ra"], spec["dec"]])
    rows = dedupe_rows(rows, spec)
    rows = rows.assign(_len=rows[spec["id"]].astype(str).str.len()).sort_values(["_len", spec["id"], spec["ra"], spec["dec"]], kind="stable").drop(columns="_len").reset_index(drop=True)  # numeric order of the ids, as text
    info["rows"] = int(len(rows))
    return rows, info


# --- Zenodo ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------
ZENODO_ITEMS = 5  # ``--only zenodo``: the two records and the three files, one request each when nothing fails
ZENODO_LIMIT_MIN, ZENODO_LIMIT_MAX = ZENODO_ITEMS, 8  # the limit is given by the caller (the number the user approved), not defaulted; 8 = the five items and one more try for three of them
ZENODO_BYTE_LIMIT = 1_500_000_000  # the bytes received over ALL Zenodo tries of a run (evaluation session, preparation item (a)): the three files are 0.987 GB, so one more try of a file still fits, three do not
BLOCK_START_MARGIN = 6  # a block is not started when fewer than this many requests are left to the cap (a block counted 6 requests once, 1-2 usually: mirrors count one request each)
REQUEST_CAP_OVERRIDE_MAX = 250  # ``--request-cap N`` (the locked config stays 200): the largest cap that was put to the user


class FileChanged(ValueError):
    """The record says another size than the config: the file changed since the test queries.  A new request cannot change that: not retried."""


class DownloadMismatch(ValueError):
    """The bytes or md5 of what was downloaded are not the ones of the config (a stream that stopped early, a damaged copy): retried once when the budget allows."""


class ByteLimitReached(RuntimeError):
    """The Zenodo downloads of this run would pass (or passed) the byte limit: nothing more is downloaded; not retried."""


class ByteBudget:
    def __init__(self, limit: int):
        self.limit, self.used = int(limit), 0


class LimitedGet:
    """``get`` that refuses the request after the last one allowed (``--only zenodo``: the VizieR cap does not apply, Zenodo has its own).  A request that was made and failed still counts."""

    def __init__(self, get, limit: int):
        self.get, self.limit, self.n = get, int(limit), 0

    def __call__(self, *args, **kwargs):
        if self.n >= self.limit:
            raise TQ.CapReached(f"Zenodo request limit {self.limit} reached")
        self.n += 1
        return self.get(*args, **kwargs)


def retryable(exc: BaseException) -> bool:
    """A failure of a Zenodo request that can go away by itself: no connection, a timeout, a stream cut in the middle, HTTP 5xx or 429, or a download that does not match size and md5.  Not: a changed file
    (``FileChanged``), another 4xx (the file or record is not there or not allowed), a refused request (``CapReached``), a file that cannot be read as a table."""
    import http.client

    import requests

    if isinstance(exc, DownloadMismatch):
        return True
    if isinstance(exc, requests.exceptions.HTTPError):
        code = getattr(getattr(exc, "response", None), "status_code", None)
        return isinstance(code, int) and (code >= 500 or code == 429)
    return isinstance(exc, (ConnectionError, TimeoutError, requests.exceptions.ConnectionError, requests.exceptions.Timeout, requests.exceptions.ChunkedEncodingError, http.client.IncompleteRead))


class RetryBudget:
    """The tries after the first of the ``--only zenodo`` run: ``limit - 5`` in all, so that the five requests of a run in which nothing fails are never taken by the retry of an earlier item.  At most one retry per item."""

    def __init__(self, limit: int):
        self.total = self.left = int(limit) - ZENODO_ITEMS


def run_item(items: list, label: str, fn, budget: RetryBudget | None, cleanup=None):
    """``fn()`` once; again once if it failed for a reason that can go away and the budget has a retry left (``budget`` None: one try only).  ``items`` gets the record of the tries, also when the item fails."""
    rec = {"item": label, "attempts": []}
    items.append(rec)
    for attempt in (1, 2):
        try:
            value = fn()
        except Exception as exc:  # noqa: BLE001 - recorded; the caller decides what a failed item means
            rec["attempts"].append({"attempt": attempt, "error": f"{type(exc).__name__}: {exc}"[:300]})
            if cleanup is not None:
                cleanup()
            if attempt == 2 or budget is None or budget.left <= 0 or not retryable(exc):
                raise
            budget.left -= 1
            rec["attempts"][-1]["retried"] = True
            continue
        rec["attempts"].append({"attempt": attempt, "error": None})
        return value
    raise AssertionError("unreachable")  # pragma: no cover


def download(get, url: str, dest: Path, chunk=1 << 20, budget: ByteBudget | None = None, expected: int | None = None) -> dict:
    """Streams ``url`` to ``dest``.  ``budget``: every received byte is counted and the stream is cut as soon as the run-wide byte limit is passed (``ByteLimitReached``); ``expected``: a stream that gives more
    than the size the config says is cut too (``DownloadMismatch``), so that a wrong answer cannot fill the disk or the limit."""
    t0 = time.monotonic()
    r = get(url, stream=True, timeout=600)
    got = 0
    try:
        r.raise_for_status()
        dest.parent.mkdir(parents=True, exist_ok=True)
        with open(dest, "wb") as f:
            for part in r.iter_content(chunk_size=chunk):
                got += len(part)
                if budget is not None:
                    budget.used += len(part)
                    if budget.used > budget.limit:
                        raise ByteLimitReached(f"{budget.used} bytes received in all by this run, the limit is {budget.limit}")
                if expected is not None and got > expected:
                    raise DownloadMismatch(f"downloaded more than the {expected} bytes the config says")
                f.write(part)
    finally:
        r.close()
    return {"seconds": round(time.monotonic() - t0, 1), "bytes": dest.stat().st_size}


def slim_fits(path: Path, id_col: str | None, ra_col: str, dec_col: str, out: Path) -> dict:
    """The id (as exact text), RA and Dec of the first BINTABLE, as a small CSV for ``list_membership.py``."""
    from astropy.io import fits

    with fits.open(path, memmap=True) as hdul:
        table = next((h for h in hdul if h.header.get("XTENSION", "").strip().upper() == "BINTABLE"), None)
        if table is None:
            raise ValueError(f"{path.name}: no BINTABLE")
        names = table.columns.names
        need = [c for c in (id_col, ra_col, dec_col) if c]
        missing = [c for c in need if c not in names]
        if missing:
            raise ValueError(f"{path.name}: no column(s) {missing}; it has {names}")
        data = table.data
        out_df = {"ra": np.array(data[ra_col], dtype=float), "dec": np.array(data[dec_col], dtype=float)}  # copies: nothing refers to the memory map after the file is closed
        if id_col:
            arr = np.asarray(data[id_col])
            if arr.dtype.kind not in "iu":
                raise ValueError(f"{path.name}: id column '{id_col}' is {arr.dtype}, not an integer: a 19-digit id does not survive float64")
            out_df = {"list_id": arr.astype(np.int64).astype(str), **out_df}
        n = len(out_df["ra"])
        pd.DataFrame(out_df).to_csv(out, index=False, float_format="%.9f")
    return {"rows": int(n), "columns": names}


# --- membership ----------------------------------------------------------------------------------------------------------------------------------------------------------------------
def membership_argv(sample_csv: Path, manifest: Path | None, list_csv: Path, name: str, has_id: bool, radius: float, out: Path) -> list[str]:
    """The command line of ``list_membership.py`` (the locked tool; its code is not touched).  A sample with a split goes through the manifest and only 'train'."""
    argv = ["--sample", str(sample_csv), "--sample-cols", "ra", "dec", "--key", "benchmark_id", "--list", str(list_csv), "--list-format", "csv",
            "--list-cols", "ra", "dec", "--list-name", name, "--radius-arcsec", str(radius), "--out", str(out)]
    if has_id:
        argv += ["--sample-id-col", "gaia_source_id", "--list-id-col", "list_id"]
    return argv + (["--manifest", str(manifest), "--allowed-splits", "train"] if manifest is not None else ["--sample-has-no-split"])


def run_membership(sample_csv: Path, sample_name: str, manifest: Path | None, list_csv: Path, name: str, has_id: bool, radius: float, out: Path) -> None:
    """One call of the tool as its own process (the way it is run by hand); ``run`` can be given another function with the same signature (the tests run it in-process)."""
    subprocess.run([sys.executable, "-B", str(LIST_MEMBERSHIP), *membership_argv(sample_csv, manifest, list_csv, name, has_id, radius, out)], check=True, stdout=subprocess.DEVNULL)


# --- the run --------------------------------------------------------------------------------------------------------------------------------------------------------------------------
def _plain_int(x) -> bool:
    return isinstance(x, int) and not isinstance(x, bool)


def check_limits(only, resume, zenodo_limit, request_cap, block_margin) -> None:
    """The limits a run is given by its caller (the numbers the user approved), checked before anything is written: ValueError with the reason."""
    if only not in (None, "zenodo"):
        raise ValueError(f"only={only!r}: the only partial run is 'zenodo'")
    if not _plain_int(block_margin) or block_margin < 0:
        raise ValueError(f"block_margin={block_margin!r}: a whole number, 0 or more")
    if only == "zenodo":
        if resume:
            raise ValueError("--only zenodo does not read the VizieR cache: it cannot be combined with --resume")
        if not _plain_int(zenodo_limit) or not ZENODO_LIMIT_MIN <= zenodo_limit <= ZENODO_LIMIT_MAX:
            raise ValueError(f"--only zenodo needs --zenodo-limit N, a whole number from {ZENODO_LIMIT_MIN} to {ZENODO_LIMIT_MAX} (the number the user approved; nothing is assumed): got {zenodo_limit!r}")
        if request_cap is not None:
            raise ValueError("--request-cap is the VizieR cap: it does not apply to --only zenodo")
        return
    if zenodo_limit is not None:
        raise ValueError("--zenodo-limit belongs to --only zenodo")
    if request_cap is not None and (not _plain_int(request_cap) or not 1 <= request_cap <= REQUEST_CAP_OVERRIDE_MAX):
        raise ValueError(f"--request-cap N: a whole number from 1 to {REQUEST_CAP_OVERRIDE_MAX} (the locked config stays at 200); got {request_cap!r}")


def run(cfg: dict, out: Path, work: Path, *, requests_before: int = 0, resume: bool = False, get=TQ.http_get, block_fn=vizier_block, sample_dirs=None, expected=None, counter=None,
        sleep=time.sleep, wait: float = 30.0, membership_fn=None, only: str | None = None, zenodo_limit: int | None = None, request_cap: int | None = None, block_margin: int = BLOCK_START_MARGIN,
        zenodo_byte_limit: int = ZENODO_BYTE_LIMIT) -> dict:
    """``only="zenodo"``: the three Zenodo lists and their membership tables, nothing from VizieR (no request, the cache is not read), under a request limit of its own (``zenodo_limit``, 5 to 8, always given by the
    caller); the first five requests are one per item (two records, three files), the rest is the budget of the retries (``limit - 5``, one retry per item at most); ``requests_before`` is only recorded.
    ``only=None``: the whole collection under the VizieR cap (the config's, or ``request_cap`` if given: up to 250), a block is not started within ``block_margin`` requests of the cap; Zenodo tries once."""
    check_limits(only, resume, zenodo_limit, request_cap, block_margin)
    cap = int(cfg["request_cap"]) if request_cap is None else int(request_cap)
    out.mkdir(parents=True, exist_ok=True)
    work.mkdir(parents=True, exist_ok=True)
    counter = counter or TQ.RequestCounter()
    started = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    positions, samples = build_samples(sample_dirs, expected)
    positions_sha = sha256_frame(positions)
    positions.to_csv(out / "positions_queried.csv.gz", index=False, float_format="%.9f")
    state: dict = {"started_utc": started, "only": only, "config": cfg, "requests_before": requests_before, "positions": int(len(positions)), "positions_sha256": positions_sha, "lists": {}, "missing": [],
                   "cap_config": int(cfg["request_cap"]), "request_cap_override": request_cap, "block_margin": block_margin if only is None else None}  # "config" stays the locked file; what this run was given on top is recorded beside it
    sample_csv = {}
    for name, s in samples.items():
        sample_csv[name] = work / f"sample_{name}.csv"
        s.to_csv(sample_csv[name], index=False, float_format="%.9f")
    list_files, list_has_id, lists_info, descriptive = {}, {}, [], set()  # descriptive: membership tables that are made at 1 arcsec only and never scored

    # VizieR lists
    rows_dir = out / "vizier_rows"
    if only is None:
        rows_dir.mkdir(exist_ok=True)
    for name in (VIZIER_LISTS if only is None else ()):
        rows, info = collect_vizier_list(name, cfg, positions, positions_sha, out / "vizier_cache", counter, requests_before, block_fn=block_fn, sleep=sleep, wait=wait, resume=resume, cap=cap, margin=block_margin)
        state["lists"][name] = info
        if rows is None:
            state["missing"].append(f"{name}: blocks {info['missing_blocks']}")
            continue
        spec = cfg["vizier"][name]
        if len(rows):  # the rows of a resumed run come from the cache: the same checks as for a fresh answer
            absent = [c for c in required_columns(spec) if c not in rows.columns]
            if absent:
                raise TableMismatch(f"{name}: the rows have no column(s) {absent} named in the config (they have {list(rows.columns)[:12]}): the config does not match the table")
            wrong = answer_problems(rows, spec)
            if wrong:
                raise ValueError(f"{name}: " + "; ".join(wrong))
            state["lists"][name]["rows_without_id"] = check_list_ids(rows, spec, name)
        rows.to_csv(rows_dir / f"{name}_rows.csv.gz", index=False)

        def slim_of(frame, file, spec=spec):  # frame is the rows checked above or a part of them (their ids are plain integer text)
            pd.DataFrame({"list_id": frame[spec["id"]].astype(str), "ra": pd.to_numeric(frame[spec["ra"]], errors="coerce"), "dec": pd.to_numeric(frame[spec["dec"]], errors="coerce")}).to_csv(file, index=False, float_format="%.9f")
            return file

        used = rows
        cut = spec.get("author_cut")
        if cut:
            mask, cut_info = author_cut_mask(rows, cut) if len(rows) else (None, empty_cut_info(cut))
            used = rows[mask] if len(rows) else rows
            cut_info["all_rows_and_cut_differ_by"] = cut_info["rows"] - cut_info["pass"]
            state["lists"][name]["author_cut"] = cut_info
            list_files[name + "_allrows"], list_has_id[name + "_allrows"] = slim_of(rows, work / f"slim_{name}_allrows.csv"), True  # the "row is in the table" reading, kept beside it and not scored
        reading = spec.get("catnorth_cut_reading")
        if reading:  # the CatNorth definition applied to the CatGlobe columns: a description of CatGlobe (the table-integrity counts), never scored
            rmask, r_info = author_cut_mask(rows, reading) if len(rows) else (None, empty_cut_info(reading))
            state["lists"][name]["catnorth_cut_reading"] = r_info
            list_files[name + "_catnorthcut"], list_has_id[name + "_catnorthcut"] = slim_of(rows[rmask] if len(rows) else rows, work / f"slim_{name}_catnorthcut.csv"), True
            descriptive.add(name + "_catnorthcut")
        list_files[name], list_has_id[name] = slim_of(used, work / f"slim_{name}.csv"), True
        lists_info.append({"list": name, "source": f"VizieR {spec['table']}" + (" (author definition applied)" if cut else ""), "rows": len(rows), "rows_used": len(used), "bytes": (rows_dir / f"{name}_rows.csv.gz").stat().st_size,
                           "sha256": sha256_file(rows_dir / f"{name}_rows.csv.gz"), "md5": ""})

    # Zenodo lists
    zget = LimitedGet(get, zenodo_limit) if only == "zenodo" else get  # in the partial run Zenodo has its own limit and the VizieR cap is not looked at
    budget = RetryBudget(zenodo_limit) if only == "zenodo" else None  # the full collection tries each Zenodo request once, as before
    nbytes = ByteBudget(zenodo_byte_limit)
    items, records, record_failed = [], {}, {}

    def cap_check():
        if only is None and requests_before + counter.n >= cap:
            raise TQ.CapReached(f"request cap {cap} reached")

    def record_of(rid):
        if rid in record_failed:  # the first list of this record failed after its tries: the second one does not ask again
            raise record_failed[rid]
        if rid not in records:
            def fetch(rid=rid):
                cap_check()
                return TQ.zenodo_record(zget, rid)

            try:
                records[rid] = run_item(items, f"record {rid}", fetch, budget)
            except Exception as exc:  # noqa: BLE001 - kept for the other lists of the record
                record_failed[rid] = exc
                raise
        return records[rid]

    for name in ZENODO_LISTS:
        spec = cfg["zenodo"][name]
        dest = work / spec["file"]
        try:
            record = record_of(spec["record"])
            f = next((x for x in record["files"] if x["name"] == spec["file"]), None)
            if f is None:
                raise ValueError(f"file {spec['file']} is not in record {spec['record']}")
            if f["size"] != int(spec["size"]):
                raise FileChanged(f"the record says {f['size']} bytes, the config {spec['size']}: the file changed since the test queries")

            def fetch_file(f=f, spec=spec, dest=dest):
                if nbytes.used + int(spec["size"]) > nbytes.limit:  # a download that cannot fit is not started (no request is made for it)
                    raise ByteLimitReached(f"{nbytes.used} bytes received so far and this file is {spec['size']}: the limit of {nbytes.limit} would be passed")
                cap_check()
                dl = download(zget, f["url"], dest, budget=nbytes, expected=int(spec["size"]))
                sha, md5 = sha256_file(dest, md5=True)
                if dl["bytes"] != int(spec["size"]) or md5 != str(spec["md5"]).replace("md5:", ""):
                    raise DownloadMismatch(f"downloaded {dl['bytes']} bytes, md5 {md5}; expected {spec['size']} bytes, md5 {spec['md5']}")
                return dl, sha, md5

            dl, sha, md5 = run_item(items, f"file {spec['file']}", fetch_file, budget, cleanup=lambda dest=dest: dest.unlink(missing_ok=True))  # a failed try leaves no partial file
            slim = work / f"slim_{name}.csv"
            sl = slim_fits(dest, spec["id"], spec["ra"], spec["dec"], slim)
            dest.unlink()  # the original is not kept (700 MB); its SHA-256 and md5 are
        except Exception as exc:  # noqa: BLE001 - reported; nothing replaces the list
            state["lists"][name] = {"list": name, "status": "missing", "error": f"{type(exc).__name__}: {exc}"[:400]}
            state["missing"].append(f"{name}: {state['lists'][name]['error']}")
            continue
        state["lists"][name] = {"list": name, "status": "ok", **dl, "sha256": sha, "md5": md5, **sl}
        list_files[name], list_has_id[name] = slim, bool(spec["id"])
        lists_info.append({"list": name, "source": f"Zenodo {spec['record']}/{spec['file']}", "rows": sl["rows"], "rows_used": sl["rows"], "bytes": dl["bytes"], "sha256": sha, "md5": md5})
    state["zenodo_items"] = items  # every request item with the tries it took, also the failed ones
    state["zenodo_bytes_received"], state["zenodo_byte_limit"] = nbytes.used, nbytes.limit
    pd.DataFrame(lists_info).to_csv(out / "lists_info.csv", index=False)

    # membership tables (only for complete lists)
    for name, slim in list_files.items():
        for sname, sdir in (("sdss_train", out / "membership_sdss_train"), ("desi_external", out / "membership_desi_external")):
            manifest = (sample_dirs or SAMPLE_DIRS)[sname] / "manifest.csv" if sname == "sdss_train" else None
            use_id = list_has_id[name] and samples[sname]["gaia_source_id"].notna().any()
            for radius in (RADII_SCORED if sname == "sdss_train" else (1.0,)) if name not in descriptive else RADII_DESCRIPTIVE:
                (membership_fn or run_membership)(sample_csv[sname], sname, manifest, slim, name + VARIANT_TAG[radius], use_id, radius, sdir)
    state["astroquery_version"] = VS.astroquery_version()  # the version decides how a server error used to read (0.4.11: as no rows); recorded for every run (R6/O1)
    state["zero_row_blocks"] = {n: i["zero_row_block_count"] for n, i in state["lists"].items() if "zero_row_block_count" in i}
    state["requests"] = counter.n
    state["requests_total"] = requests_before + counter.n
    state["cap"] = cap
    if only == "zenodo":
        state.update(zenodo_limit=zenodo_limit, zenodo_requests=zget.n, zenodo_retry_budget=budget.total, zenodo_retries_used=budget.total - budget.left, vizier_requests=0, requests_cumulative=requests_before + zget.n)  # no VizieR loop runs in this mode (so 0 by construction; the tests make block_fn fail if it is called); the Zenodo requests are counted by LimitedGet, not by the throttle counter
    state["status"] = "ok" if not state["missing"] else "incomplete"
    state["finished_utc"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    (out / "collect_info.json").write_text(json.dumps(state, indent=1, ensure_ascii=False, default=str) + "\n")
    return state


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--config", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--work", type=Path, default=Path("/tmp/m2_work"))
    ap.add_argument("--requests-before", type=int, default=0, help="requests already used (the test queries and any earlier part of the collection); counted against the cap")
    ap.add_argument("--resume", action="store_true", help="take over the blocks of an earlier run found in OUT/vizier_cache (same positions and config)")
    ap.add_argument("--only", choices=["zenodo"], help="the Zenodo lists only: no VizieR request, no cache, a request limit of its own (--zenodo-limit); --requests-before is recorded and not compared with the cap")
    ap.add_argument("--zenodo-limit", type=int, help=f"with --only zenodo (required there): the most Zenodo requests, {ZENODO_LIMIT_MIN} to {ZENODO_LIMIT_MAX}; the first {ZENODO_ITEMS} are the items, the rest is the budget of the retries")
    ap.add_argument("--request-cap", type=int, help=f"the full collection only: the VizieR request cap of this run instead of the config's 200 (1 to {REQUEST_CAP_OVERRIDE_MAX}); the number is recorded, the config file is not changed")
    ap.add_argument("--wait", type=float, default=30.0)
    a = ap.parse_args(argv)
    try:
        check_limits(a.only, a.resume, a.zenodo_limit, a.request_cap, BLOCK_START_MARGIN)
    except ValueError as exc:
        ap.error(str(exc))
    import run_info as RI

    t0 = RI.start()
    cfg = load_config(a.config)
    import throttle

    throttle.install()
    counter = TQ.RequestCounter().install()
    state = run(cfg, a.out, a.work, requests_before=a.requests_before, resume=a.resume, counter=counter, wait=a.wait, only=a.only, zenodo_limit=a.zenodo_limit, request_cap=a.request_cap)
    zen = ("zenodo_limit", "zenodo_requests", "zenodo_retries_used", "requests_cumulative") if a.only else ()
    zen_all = ("zenodo_bytes_received", "zenodo_byte_limit")
    print(json.dumps({k: state[k] for k in ("status", "only", "requests", "requests_total", "cap", "request_cap_override", "missing", "positions", *zen, *zen_all)}, indent=1), flush=True)
    RI.write(a.out, inputs=[a.config, V2 / "benchmark" / "sdss_sky" / "truth.csv", V2 / "benchmark" / "sdss_sky" / "manifest.csv", V2 / "benchmark" / "desi_external" / "truth.csv"], t0=t0, status=state["status"],
             note="M2 main collection: the published quasar lists matched to the benchmark objects (PREREG_M2_SCORING section 10 steps 4-5)",
             extra={"only": state["only"], "requests": state["requests"], "requests_total": state["requests_total"], "cap": state["cap"], "cap_config": state["cap_config"], "request_cap_override": state["request_cap_override"],
                    "block_margin": state["block_margin"], "positions_sha256": state["positions_sha256"], "missing": state["missing"], "astroquery_version": state["astroquery_version"], "zero_row_blocks": state["zero_row_blocks"], **{k: state[k] for k in zen_all}, **{k: state[k] for k in (*zen, "zenodo_retry_budget", "vizier_requests") if a.only}})
    return 0 if state["status"] == "ok" else 1


if __name__ == "__main__":
    sys.exit(main())
