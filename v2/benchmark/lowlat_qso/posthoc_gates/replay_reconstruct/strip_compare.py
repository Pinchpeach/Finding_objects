#!/usr/bin/env python3
"""Evidence for the ES condition 2 of 2026-12-11: are the field files of the new cache the same bytes as the old ones once the keys that the fix added are taken out?

Why this exists.  The fix of the tool (5ab0e55) made it write three counters (``ref.absent.ra``, ``ref.absent.dec``, ``ref.absent.gaia_dr3__phot_g_mean_mag``: 1 when the
stored table lacks the column) into every field file.  ``reconstruct.py compare-cache`` (same bytes, yes or no) therefore said "0 of 10" for the ten control fields that the
fixed tool computed again.  This script answers the next question in the same way for anyone to repeat: take the keys that begin with ``ref.absent.`` out of the NEW file,
write the rest again the way the tool writes a field file (``json.dumps`` with the default separators, no newline), and compare the bytes with the OLD file.  It also lists
the values of the keys that were taken out (all 0 for a field that has every column), and whether the old file had such keys (it must not: they did not exist yet).

It does not change any cache.  It reads two caches and writes a table: ``strip_compare_<version>.csv`` + ``run_info.json``.  Exit code 0 only when every compared file is the
same bytes after the strip.  It is not part of the code that computes a field (it is not in ``TOOL_FILES``); the code that does is what the sidecar records name.

    strip_compare.py --version era --old-cache DIR --new-cache DIR --input-blobs facts/input_blobs.csv [--only controls|TAG,TAG] [--prefix ref.absent.] --out DIR
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[2]))  # v2/benchmark: run_info
import recon_io as IO  # noqa: E402
import reconstruct as RC  # noqa: E402
import run_info as RI  # noqa: E402

DEFAULT_PREFIX = "ref.absent."


def strip_keys(obj, prefix: str, taken: dict):
    """``obj`` without the dict keys that start with ``prefix`` (at any depth); the removed items are put in ``taken`` as {path: value}."""
    def walk(o, path):
        if isinstance(o, dict):
            out = {}
            for k, v in o.items():
                if isinstance(k, str) and k.startswith(prefix):
                    taken[f"{path}/{k}"] = v
                else:
                    out[k] = walk(v, f"{path}/{k}")
            return out
        if isinstance(o, list):
            return [walk(v, f"{path}[{i}]") for i, v in enumerate(o)]
        return o
    return walk(obj, "")


def compare_one(old: Path, new: Path, prefix: str) -> dict:
    row = {"old_exists": old.exists(), "new_exists": new.exists()}
    row.update({"n_taken_out": "", "taken_out_values": "", "old_had_such_keys": "", "same_before_strip": False, "same_after_strip": False, "values_equal_after_strip": False,
                "sha256_old": "", "sha256_new": "", "sha256_new_stripped": ""})
    if not (row["old_exists"] and row["new_exists"]):
        return row
    b_old, b_new = old.read_bytes(), new.read_bytes()
    taken, taken_old = {}, {}
    new_obj, old_obj = json.loads(b_new), json.loads(b_old)
    stripped = strip_keys(new_obj, prefix, taken)
    strip_keys(old_obj, prefix, taken_old)
    b_stripped = json.dumps(stripped).encode()
    row.update({
        "n_taken_out": len(taken),
        "taken_out_values": ";".join(sorted({str(v) for v in taken.values()})),
        "old_had_such_keys": len(taken_old),
        "same_before_strip": b_old == b_new,
        "same_after_strip": b_old == b_stripped,
        "values_equal_after_strip": json.loads(b_old) == stripped,
        "sha256_old": hashlib.sha256(b_old).hexdigest(),
        "sha256_new": hashlib.sha256(b_new).hexdigest(),
        "sha256_new_stripped": hashlib.sha256(b_stripped).hexdigest(),
    })
    return row


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--version", required=True, choices=["era", "now"])
    p.add_argument("--old-cache", required=True)
    p.add_argument("--new-cache", required=True)
    p.add_argument("--input-blobs", required=True)
    p.add_argument("--only", default="", help="controls, or a comma list of field tags such as A__gc_m13; all fields when empty")
    p.add_argument("--prefix", default=DEFAULT_PREFIX)
    p.add_argument("--out", required=True)
    a = p.parse_args(argv)
    t0 = RI.start()
    blobs = IO.read_input_blobs(a.input_blobs)
    rows = []
    for key in RC.select_fields(blobs, a.only):
        tag = RC.field_tag(key)
        r = compare_one(RC.cache_path(a.old_cache, a.version, key), RC.cache_path(a.new_cache, a.version, key), a.prefix)
        rows.append({"version": a.version, "file": tag, **r})
    n_same = sum(bool(r["same_after_strip"]) for r in rows)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    RC.write_csv(out / f"strip_compare_{a.version}.csv", rows)
    RI.write(out, inputs=[a.input_blobs], t0=t0, note=f"byte comparison of two caches after the keys '{a.prefix}*' are taken out of the new files ({a.version})",
             extra={"version": a.version, "prefix": a.prefix, "n_compared": len(rows), "n_same_after_strip": n_same, "n_same_before_strip": sum(bool(r["same_before_strip"]) for r in rows),
                    "only": a.only or "all"})
    print(f"same bytes after the strip: {n_same} of {len(rows)} fields ({a.version})")
    return 0 if n_same == len(rows) else 2


if __name__ == "__main__":
    sys.exit(main())
