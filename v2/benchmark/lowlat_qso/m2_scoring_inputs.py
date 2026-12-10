#!/usr/bin/env python3
"""M2: the coverage file and the test file of the scoring command, made by a rule from what the collection delivered (ADDENDUM 2 of ``PREREG_M2_SCORING_2026-12-07.md``, B4).

    python m2_scoring_inputs.py --collect-info main/collect_info.json zenodo/collect_info.json --coverage m2_coverage_v1.json --tests m2_tests_v1.json --out DIR

Why: ``score_m2.py`` stops when a coverage entry names a list that has no membership table ("names no comparator"), and when a pre-registered test names a list that has none ("rows of the paired table").
After the main collection (run 48070237844) CatGlobe has no complete table, and Quaia / Shu C75 have one only if the Zenodo run succeeds.  Picking the files by hand after the Zenodo result is known
would be a choice made after the fact.  This tool makes the choice by a rule that reads nothing but the ``collect_info.json`` files (status of the lists) and the two LOCKED files:

* a list is AVAILABLE when at least one ``collect_info.json`` reports it complete: a VizieR list with every block done (``blocks_ok == blocks``, no ``missing_blocks``), a Zenodo list with ``status ok``
  (the collector gives ``status missing`` for a download that failed, a size or md5 that differs from the config, or a file that cannot be read as a table).  The order of the files does not matter.
* the coverage file is the locked one WITHOUT the entries of the lists that are not available (CatGlobe always; the Zenodo lists that failed).  Nothing else in it changes.
* the test file is the locked one WITHOUT the tests whose comparator list is not available (``b``; ``a`` is our label).  Nothing else in it changes.  When every test is removed the tool stops and writes
  nothing (no pre-registered test can be scored).
* a list that the two locked files name and that NO ``collect_info.json`` mentions is an error (wrong input), not a removal; ``collect_info.json`` files of different positions are an error.
* the output is written the way the locked files are written (one entry or test per line), so that, when everything but CatGlobe succeeded, it is byte-for-byte ``m2_coverage_v1_noglobe.json`` and the
  locked test file (a test pins both).

Written: ``m2_coverage_scoring.json``, ``m2_tests_scoring.json``, ``m2_scoring_inputs.json`` (what was removed and why; SHA-256 of every input), ``run_info.json``.  Nothing here reads a membership table, a
label, a class, a prediction or a score.  Which tests are in the Holm family is NOT decided here: it is the scorer's count of spectroscopic QSOs in the cell (>= 100), after the lists were removed.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))  # run_info

COVERAGE_OUT, TESTS_OUT, RECORD_OUT = "m2_coverage_scoring.json", "m2_tests_scoring.json", "m2_scoring_inputs.json"


def sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def stem(name: str) -> str:
    """``NAME@TAG`` shares the coverage entry (and the availability) of ``NAME``."""
    return str(name).split("@")[0]


def list_state(entry: dict) -> tuple[bool, str]:
    """(complete, why) of one list in one ``collect_info.json``."""
    if "status" in entry:  # a Zenodo list (or a list the collector could not take at all)
        why = f"status {entry['status']}" + (f": {entry['error']}" if entry.get("error") else "")
        return entry["status"] == "ok", why
    blocks, ok, missing = entry.get("blocks"), entry.get("blocks_ok"), entry.get("missing_blocks")
    complete = isinstance(blocks, int) and blocks > 0 and ok == blocks and missing == []
    return complete, f"{ok}/{blocks} blocks" + ("" if complete else f", missing blocks {missing}")


def read_infos(paths: list[Path]) -> tuple[dict, list[dict]]:
    """{list: [(path, complete, why), ...]} over all files, and a record of the files; the files must be of the same positions."""
    reports: dict[str, list] = {}
    files, positions = [], set()
    for p in paths:
        info = json.loads(Path(p).read_text())
        if not isinstance(info.get("lists"), dict) or "positions_sha256" not in info:
            raise ValueError(f"{p}: not a collect_info.json of m2_collect_lists.py (no 'lists' / 'positions_sha256')")
        positions.add(info["positions_sha256"])
        files.append({"path": str(p), "sha256": sha256(p), "status": info.get("status"), "only": info.get("only"), "positions_sha256": info["positions_sha256"]})
        for name, entry in info["lists"].items():
            complete, why = list_state(entry)
            reports.setdefault(name, []).append({"file": str(p), "complete": complete, "why": why})
    if len(positions) != 1:
        raise ValueError(f"the collect_info.json files are of different positions: {sorted(positions)}")
    return reports, files


def dump_entries(obj: dict) -> str:
    """One entry per line, the way the locked ``m2_coverage_v1.json`` is written."""
    return "{\n" + ",\n".join(f"  {json.dumps(k)}: {json.dumps(v)}" for k, v in obj.items()) + "\n}\n"


def dump_tests(items: list) -> str:
    """One test per line, the way the locked ``m2_tests_v1.json`` is written."""
    return "[\n" + ",\n".join(f"  {json.dumps(x)}" for x in items) + "\n]\n"


def make(info_paths: list[Path], coverage_path: Path, tests_path: Path) -> dict:
    """The outputs and the record (nothing is written)."""
    reports, files = read_infos(list(info_paths))
    coverage = json.loads(Path(coverage_path).read_text())
    tests = json.loads(Path(tests_path).read_text())
    named = set(coverage) | {stem(t[k]) for t in tests for k in ("a", "b") if not str(t[k]).startswith("our_")}
    unknown = sorted(n for n in named if n not in reports)
    if unknown:
        raise ValueError(f"the locked files name the lists {unknown} that no collect_info.json reports: wrong inputs (a list that failed is reported as missing, it is not absent)")
    available = {n: any(r["complete"] for r in rs) for n, rs in reports.items()}
    why = {n: "; ".join(f"{Path(r['file']).parent.name or r['file']}: {r['why']}" for r in rs) for n, rs in reports.items()}
    cov_removed = {k: why[k] for k in coverage if not available[k]}
    tests_removed = []
    for t in tests:
        lists = [stem(t[k]) for k in ("a", "b") if not str(t[k]).startswith("our_")]
        gone = [n for n in lists if not available[n]]
        if gone:
            tests_removed.append({"id": t["id"], "lists": gone, "reason": "; ".join(f"{n}: {why[n]}" for n in gone)})
    gone_ids = {r["id"] for r in tests_removed}
    kept_tests = [t for t in tests if t["id"] not in gone_ids]
    if not kept_tests:
        raise ValueError("no pre-registered test can be scored: every test names a list without a membership table (" + "; ".join(f"{r['id']}: {r['reason']}" for r in tests_removed) + ")")
    kept_cov = {k: v for k, v in coverage.items() if available[k]}
    record = {
        "rule": "available = some collect_info.json reports the list complete; coverage and tests of the locked files lose the entries / tests of the lists that are not available; nothing else changes",
        "locked": {"coverage": {"path": str(coverage_path), "sha256": sha256(coverage_path)}, "tests": {"path": str(tests_path), "sha256": sha256(tests_path)}},
        "collect_info": files,
        "lists": {n: {"available": available[n], "reports": reports[n]} for n in sorted(reports)},
        "available_lists": sorted(n for n, ok in available.items() if ok),
        "coverage_removed": cov_removed, "coverage_kept": list(kept_cov),
        "tests_removed": tests_removed, "tests_kept": [t["id"] for t in kept_tests], "n_tests_locked": len(tests),
        "holm_family": "not decided here: the scorer counts the tests whose cell holds >= 100 spectroscopic QSOs among tests_kept",
    }
    return {"coverage_text": dump_entries(kept_cov), "tests_text": dump_tests(kept_tests), "record": record}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--collect-info", type=Path, nargs="+", required=True, help="the collect_info.json of the main collection and of the Zenodo run (any order)")
    ap.add_argument("--coverage", type=Path, required=True, help="the LOCKED m2_coverage_v1.json")
    ap.add_argument("--tests", type=Path, required=True, help="the LOCKED m2_tests_v1.json")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    import run_info as RI

    t0 = RI.start()
    try:
        res = make(a.collect_info, a.coverage, a.tests)
    except ValueError as exc:  # wrong inputs, or nothing left to score: nothing is written
        ap.error(str(exc))
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / COVERAGE_OUT).write_text(res["coverage_text"])
    (a.out / TESTS_OUT).write_text(res["tests_text"])
    rec = res["record"]
    rec["outputs"] = {COVERAGE_OUT: hashlib.sha256(res["coverage_text"].encode()).hexdigest(), TESTS_OUT: hashlib.sha256(res["tests_text"].encode()).hexdigest()}
    (a.out / RECORD_OUT).write_text(json.dumps(rec, indent=1, ensure_ascii=False) + "\n")
    print(json.dumps({k: rec[k] for k in ("available_lists", "coverage_removed", "tests_removed", "tests_kept")}, indent=1, ensure_ascii=False))
    RI.write(a.out, inputs=[a.coverage, a.tests, *a.collect_info], t0=t0, status="ok", note="M2 scoring inputs by rule from the collect_info files (ADDENDUM 2 B4): locked coverage and tests minus the lists without a membership table",
             extra={"available_lists": rec["available_lists"], "coverage_removed": list(rec["coverage_removed"]), "tests_kept": rec["tests_kept"], "tests_removed": [r["id"] for r in rec["tests_removed"]]})
    return 0


if __name__ == "__main__":
    sys.exit(main())
