#!/usr/bin/env python3
"""M2: the CatGlobe membership tables of an INCOMPLETE main collection, for the positions of its finished blocks, from the block cache of that run.  OFFLINE: no request is made.

    python m2_partial_catglobe.py --collect DIR --config m2_list_columns_v1.json --expect-blocks 24 --out DIR [--work DIR]

Why (ADDENDUM 2 of ``PREREG_M2_SCORING_2026-12-07.md``, B3): run 48070237844 stopped at the request cap with 24 of 43 CatGlobe blocks.  ``m2_collect_lists.py`` makes a membership table only for a
COMPLETE list, so CatGlobe has none.  The blocks that did finish are in ``vizier_cache/catglobe/`` (the artifact of that run).  A position's 1 arcsec match needs only the 5 arcsec cone of its own
block (one block = one request for the union of the cones of its positions, ``row_limit=-1``), so the membership of the positions of the finished blocks does not depend on the blocks that were not
asked.  What changes is how many objects the table covers: the first ``K * batch_positions`` positions of ``positions_queried.csv.gz`` (sorted by ``benchmark_id`` as text, which puts ``DESI...``
before ``SKY...``: the table is NOT a random part of the sample; ``partial_info.json`` says how many objects of each sample it holds).

What it does, in this order, and what it refuses
* the config must be the config of the collection (``collect_info.json``); the positions are rebuilt from the repository's sample files with the collector's own ``build_samples`` and their SHA-256 must
  be the one of the run (so the cache belongs to exactly these positions); the cached blocks must be the finished blocks 0..K-1 of the list (``--expect-blocks K`` is given by the caller, not guessed),
  each with the cache key of the run and as many rows as it says.  A collection with a complete CatGlobe is refused (then ``m2_collect_lists.py`` has made the tables).
* the rows of the blocks are put together the way ``m2_collect_lists.collect_vizier_list`` does it (``dedupe_rows`` by id, the same order), checked with the collector's checks, and written.  The CatNorth
  rows of the SAME blocks are written too (the North-link count compares the CatGlobe rows with the CatNorth rows of the same cones, not of all 43 blocks).
* the locked tool ``list_membership.py`` makes the tables (``catglobe_partial`` and ``catglobe_partial_catnorthcut``, both at 1 arcsec only: the partial table is descriptive and is never scored), for
  the positions of the finished blocks only.  The names carry ``partial`` on purpose, so that a table of 24 of 43 blocks is never mistaken for the table of the whole list.  ``score_m2.py`` reads only the tables it is given as
  ``--membership NAME=PATH`` and its ``list_flags`` refuses a table that does not hold exactly the train objects; the partial tables are not given to it.

Nothing here reads a label, a class, a prediction or a score.  Written: ``membership_<sample>/``, ``vizier_rows_partial/``, ``positions_partial.csv.gz``, ``partial_info.json``, ``lists_info_partial.csv``,
``run_info.json``.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
for sub in (HERE, HERE.parent, HERE.parents[1] / "Get_data"):
    sys.path.insert(0, str(sub))
import m2_collect_lists as MC  # noqa: E402

LISTS = ("catglobe", "catnorth")  # the list that is made partial, and the one whose rows of the same cones the North-link count needs
PARTIAL_NAME = {"catglobe": "catglobe_partial", "catglobe_catnorthcut": "catglobe_partial_catnorthcut"}  # the names of the membership tables (and of the lists in them): never the names of the complete lists


def coverage_label(k: int, n_blocks: int, n: int, total: int, per_sample: dict) -> str:
    """The sentence that goes beside every number made from the partial tables."""
    parts = ", ".join(f"{s} {v['covered']}/{v['total']}" for s, v in per_sample.items())
    return f"partial: {k}/{n_blocks} CatGlobe blocks, {n}/{total} positions ({100 * n / total:.0f} %), the first positions in benchmark_id text order: {parts}"


def finished_prefix(info: dict, name: str, expect: int) -> int:
    """K: the number of finished blocks of the list, which must be the blocks 0..K-1 and the number the caller expects."""
    lst = info["lists"].get(name)
    if not lst or "block_records" not in lst:
        raise ValueError(f"collect_info.json has no block records for {name}")
    ok = sorted(r["block"] for r in lst["block_records"] if r.get("status") == "ok")
    k = len(ok)
    if ok != list(range(k)):
        raise ValueError(f"{name}: the finished blocks are not 0..{k - 1} (they are {ok[:8]}...): the positions they cover are not the first ones")
    if k != expect:
        raise ValueError(f"{name}: {k} finished blocks, {expect} expected (--expect-blocks)")
    if k == int(lst["blocks"]):
        raise ValueError(f"{name}: all {k} blocks are finished: the collection has its own membership tables (m2_collect_lists.py), this tool is for an incomplete list")
    return k


def read_cached_blocks(cache_dir: Path, name: str, key: str, k: int) -> tuple[pd.DataFrame, list[dict]]:
    """The rows of the cached blocks 0..K-1 as text, with the block records.  Nothing is asked: a block that is not in the cache, or was made for another run, stops the tool."""
    parts, recs = [], []
    for b in range(k):
        meta_path, rows_path = cache_dir / name / f"{b:04d}.json", cache_dir / name / f"{b:04d}.csv.gz"
        if not meta_path.exists():
            raise FileNotFoundError(f"{meta_path}: block {b} of {name} is not in the cache")
        meta = json.loads(meta_path.read_text())
        if meta.get("key") != key or meta.get("status") != "ok":
            raise ValueError(f"{meta_path}: key {meta.get('key')!r} / status {meta.get('status')!r}; the run has key {key!r} and only finished blocks may be used")
        n = int(meta["rows"])
        if n:
            frame = pd.read_csv(rows_path, dtype=str, keep_default_na=False)
            if len(frame) != n:
                raise ValueError(f"{rows_path}: {len(frame)} rows, the block record says {n}")
            parts.append(frame)
        recs.append({"block": b, "rows": n})
    return (pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()), recs


def put_together(rows: pd.DataFrame, spec: dict, name: str) -> pd.DataFrame:
    """The end of ``collect_vizier_list`` for the rows of the blocks (same functions, same order), and the checks of ``run`` for a list that comes from the cache."""
    if not len(rows):
        return pd.DataFrame(columns=[spec["id"], spec["ra"], spec["dec"]])
    absent = [c for c in MC.required_columns(spec) if c not in rows.columns]
    if absent:
        raise MC.TableMismatch(f"{name}: the cached rows have no column(s) {absent}: the config does not match the table")
    wrong = MC.answer_problems(rows, spec)
    if wrong:
        raise ValueError(f"{name}: " + "; ".join(wrong))
    rows = MC.dedupe_rows(rows, spec)
    rows = rows.assign(_len=rows[spec["id"]].astype(str).str.len()).sort_values(["_len", spec["id"], spec["ra"], spec["dec"]], kind="stable").drop(columns="_len").reset_index(drop=True)
    MC.check_list_ids(rows, spec, name)
    return rows


def build(collect: Path, config: Path, out: Path, work: Path, *, expect_blocks: int, sample_dirs=None, expected=None, membership_fn=None) -> dict:
    cfg = MC.load_config(config)
    info = json.loads((collect / "collect_info.json").read_text())
    if cfg != info["config"]:
        raise ValueError("the config is not the one of the collection (collect_info.json['config'])")
    positions, samples = MC.build_samples(sample_dirs, expected)
    sha = MC.sha256_frame(positions)
    if sha != info["positions_sha256"]:
        raise ValueError(f"the positions of the repository's sample files hash to {sha}, the collection queried {info['positions_sha256']}")
    queried = pd.read_csv(collect / "positions_queried.csv.gz", dtype={"benchmark_id": str}, usecols=["benchmark_id"])["benchmark_id"]
    if not queried.equals(positions["benchmark_id"].astype(str)):
        raise ValueError("positions_queried.csv.gz does not list the same objects in the same order as the rebuilt positions")
    batch = int(cfg["batch_positions"])
    k = finished_prefix(info, "catglobe", expect_blocks)
    n = min(k * batch, len(positions))
    if int(info["lists"]["catnorth"].get("blocks_ok", 0)) < k:
        raise ValueError(f"catnorth has {info['lists']['catnorth'].get('blocks_ok')} finished blocks, fewer than the {k} of catglobe")
    covered = positions.iloc[:n].copy()
    cover_ids = set(covered["benchmark_id"])
    per_sample = {s: {"covered": int(f["benchmark_id"].isin(cover_ids).sum()), "total": int(len(f))} for s, f in samples.items()}
    out.mkdir(parents=True, exist_ok=True)
    work.mkdir(parents=True, exist_ok=True)
    covered.to_csv(out / "positions_partial.csv.gz", index=False, float_format="%.9f")
    rows_dir = out / "vizier_rows_partial"
    rows_dir.mkdir(exist_ok=True)
    cache = collect / "vizier_cache"
    made, list_files, lists_info, block_info, used_files = {}, {}, [], {}, []
    for name in LISTS:
        spec = cfg["vizier"][name]
        key = MC._cache_key(sha, cfg, name)
        raw, recs = read_cached_blocks(cache, name, key, k)
        rows = put_together(raw, spec, name)
        block_info[name] = {"blocks": k, "rows_in_blocks": int(sum(r["rows"] for r in recs)), "rows": int(len(rows)), "cache_key": key}
        used_files += [cache / name / f"{b:04d}.json" for b in range(k)] + [p for b in range(k) if (p := cache / name / f"{b:04d}.csv.gz").exists()]
        path = rows_dir / f"{name}_rows_blocks0-{k - 1}.csv.gz"
        rows.to_csv(path, index=False)
        made[name] = rows
        lists_info.append({"list": name, "source": f"VizieR {spec['table']} (cache blocks 0-{k - 1})", "rows": int(len(rows)), "rows_in_blocks": block_info[name]["rows_in_blocks"], "bytes": path.stat().st_size, "sha256": MC.sha256_file(path)})
    spec = cfg["vizier"]["catglobe"]
    rows = made["catglobe"]

    def slim_of(frame, file):
        pd.DataFrame({"list_id": frame[spec["id"]].astype(str), "ra": pd.to_numeric(frame[spec["ra"]], errors="coerce"), "dec": pd.to_numeric(frame[spec["dec"]], errors="coerce")}).to_csv(file, index=False, float_format="%.9f")
        return file

    list_files[PARTIAL_NAME["catglobe"]] = slim_of(rows, work / "slim_catglobe_partial.csv")
    reading = spec.get("catnorth_cut_reading")
    if reading:
        mask, r_info = MC.author_cut_mask(rows, reading) if len(rows) else (None, MC.empty_cut_info(reading))
        block_info["catglobe"]["catnorth_cut_reading"] = r_info
        list_files[PARTIAL_NAME["catglobe_catnorthcut"]] = slim_of(rows[mask] if len(rows) else rows, work / "slim_catglobe_partial_catnorthcut.csv")
    sample_csv = {}
    for sname, s in samples.items():
        sub = s[s["benchmark_id"].isin(cover_ids)]
        sample_csv[sname] = work / f"sample_{sname}_partial.csv"
        sub.to_csv(sample_csv[sname], index=False, float_format="%.9f")
        per_sample[sname]["with_gaia_source_id"] = int(sub["gaia_source_id"].notna().sum())
    for name, slim in list_files.items():
        for sname, sdir in (("sdss_train", out / "membership_sdss_train"), ("desi_external", out / "membership_desi_external")):
            manifest = (sample_dirs or MC.SAMPLE_DIRS)[sname] / "manifest.csv" if sname == "sdss_train" else None
            sub = samples[sname][samples[sname]["benchmark_id"].isin(cover_ids)]
            if not len(sub):
                continue
            use_id = bool(sub["gaia_source_id"].notna().any())
            for radius in MC.RADII_DESCRIPTIVE:  # 1 arcsec only: nothing of the partial table is scored, so no variants are made
                (membership_fn or MC.run_membership)(sample_csv[sname], sname, manifest, slim, name + MC.VARIANT_TAG[radius], use_id, radius, sdir)
    pd.DataFrame(lists_info).to_csv(out / "lists_info_partial.csv", index=False)
    res = {"offline": True, "requests": 0, "coverage": coverage_label(k, int(info["lists"]["catglobe"]["blocks"]), n, len(positions), per_sample), "finished_blocks": k, "batch_positions": batch, "positions_covered": n, "positions_total": int(len(positions)),
           "per_sample": per_sample, "positions_sha256": sha, "sorted_by": "benchmark_id (text)", "lists": block_info, "source_run_started_utc": info.get("started_utc"), "source_status": info.get("status"),
           "membership_tool": "list_membership.py (locked; not edited)"}
    (out / "partial_info.json").write_text(json.dumps(res, indent=1, ensure_ascii=False) + "\n")
    res["_inputs"] = [collect / "collect_info.json", collect / "positions_queried.csv.gz", config, *used_files]
    return res


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--collect", type=Path, required=True, help="the output directory of the incomplete run (collect_info.json, positions_queried.csv.gz, vizier_cache/)")
    ap.add_argument("--config", type=Path, required=True, help="m2_list_columns_v1.json (must be the config of that run)")
    ap.add_argument("--expect-blocks", type=int, required=True, help="the number of finished CatGlobe blocks the caller expects (24 for run 48070237844): no default")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--work", type=Path, default=None, help="scratch for the slim lists and sample files (default: <out>/_work, deleted at the end)")
    a = ap.parse_args(argv)
    import run_info as RI

    t0 = RI.start()
    work = a.work or (a.out / "_work")
    res = build(a.collect, a.config, a.out, work, expect_blocks=a.expect_blocks)
    if a.work is None:
        import shutil

        shutil.rmtree(work, ignore_errors=True)
    print(json.dumps({k: v for k, v in res.items() if k != "_inputs"}, indent=1, ensure_ascii=False))
    RI.write(a.out, inputs=res["_inputs"], t0=t0, status="ok", note="M2 partial CatGlobe membership tables from the cache of an incomplete collection (offline; ADDENDUM 2 B3)",
             extra={"coverage": res["coverage"], "requests": 0, "finished_blocks": res["finished_blocks"]})
    return 0


if __name__ == "__main__":
    sys.exit(main())
