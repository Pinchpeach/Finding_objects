#!/usr/bin/env python3
"""Audit of the committed ``run_info.json`` records of the tools that only READ the results of earlier pipeline runs (2026-12-01).

    python run_info_reader_audit.py --out DIR            # writes DIR/run_info_reader_audit.csv and DIR/run_info_errata.csv (verdict mismatch or multi_setting) and prints the counts

The problem (found in task 보, ``measure_rsn.stored_effective``): ``run_info.write`` records ``effective`` = what the code READS in the environment of the process that
writes the record.  For a tool that starts the pipeline itself (subprocess with its own environment) that is what the result was made with.  A tool that only reads
the output of a run made EARLIER (a classified-objects folder of a run with other settings) records the defaults of its own checkout, which says nothing about the
inputs: a reader that runs after a default change, or that compares a base run with a variant run, shows one ``effective`` for inputs of more than one setting.

What this does (static, no pipeline is run; it reads the committed records only):

1. ``readers``: the tools that call ``RI.write`` / ``RI.write_args`` / ``RI.RunInfo`` and pass neither ``effective=`` nor ``env=``, start no subprocess, and read a column of
   the classifier output (``primary_class`` ...).  Tools that pass ``effective=`` (``stored_effective``) are listed as ``handled``.
2. For every committed record (``*run_info.json``) written by a reader, the verdict from what the record itself shows:

   * ``mismatch``       the input paths / arguments name a non-default setting (``fixed_same_nearest``, ``sns2``, ``surveys2``, ``litkeep``, ``bundle_2_64``) but ``effective`` is the
                        legacy defaults and the record has no ``V2_*`` setting that could explain it
   * ``multi_setting``  inputs of more than one setting under one ``effective`` (base run + bundle run; ``legacy`` + ``fixed`` side by side)
   * ``no_evidence``    nothing in the record contradicts ``effective``; this does NOT prove it is right (the inputs' own records are mostly scratch folders that are not committed)

The words are those of the run folders of the studies; a switch that the probe of ``run_info`` does not read at all (``density``, ``typed_close``, ``lsbki``, tie order)
cannot be judged from ``effective`` and is not flagged either way.  The result tables of the studies are NOT affected (a reader only reads CSV): this is about the
provenance record.
"""

from __future__ import annotations

import argparse
import ast
import json
import re
import sys
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import run_info as RI  # noqa: E402

# Tools the static rule below calls readers because their source mentions a class column, but which read truth tables, reference tables or synthetic frames, NOT the output of an
# earlier pipeline run: ``input_runs`` has nothing to say about them (2.65.0; numbered 2.65.2 on the work branch; ``paint_cache`` 2.65.4: synthetic frames only).
NOT_RUN_READERS = frozenset({"measure_services", "paint_redraw", "paint_cache"})
CLASS_COLUMNS = re.compile(r"primary_class|secondary_class|p_qso|best_class|final_class")
NON_DEFAULT = re.compile(r"fixed_same_nearest|fixed_sn|sns2|surveys2|litkeep|bundle_2_64|run_fixed|same_nearest")


def tools() -> dict:
    """tool stem -> 'reader' | 'handled' | 'runner' for every tool of benchmark/ that writes run_info."""
    out = {}
    for p in sorted(HERE.rglob("*.py")):
        if "/tests/" in p.as_posix() or p.name == "run_info.py" or "__pycache__" in p.parts:
            continue
        t = p.read_text(errors="ignore")
        if "import run_info" not in t:
            continue
        try:
            tree = ast.parse(t)
        except SyntaxError:
            continue
        kws = []
        for n in ast.walk(tree):
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and isinstance(n.func.value, ast.Name) and n.func.value.id == "RI" and n.func.attr in ("write", "write_args", "RunInfo"):
                kws.append({k.arg for k in n.keywords if k.arg})
        if not kws:
            continue
        has_eff = any("effective" in k for k in kws)
        has_env = any("env" in k for k in kws)
        starts = bool(re.search(r"\bsubprocess\b|\bPopen\b|os\.system", t))
        if has_eff:
            kind = "handled"
        elif has_env or starts:
            kind = "runner"
        elif CLASS_COLUMNS.search(t):
            kind = "reader"
        else:
            continue  # reads no classifier output: not concerned
        out[p.stem] = kind
    return out


def verdict(rec: dict) -> str:
    text = " ".join(map(str, rec.get("argv") or [])) + " " + " ".join(i.get("path", "") for i in rec.get("inputs", []))
    eff = rec.get("effective") or {}
    legacy = eff.get("POSERR_UNITS") == "legacy" and not eff.get("AMBIG_FIX") and not eff.get("LOWLAT_QSO")
    bundle = eff.get("POSERR_UNITS") == "fixed" and bool(eff.get("AMBIG_FIX"))
    v2env = {k: v for k, v in (rec.get("env") or {}).items() if k.startswith("V2_") and k != "V2_CACHE"}
    if legacy and NON_DEFAULT.search(text) and not v2env:
        return "mismatch"
    if bundle and re.search(r"run_base|\bbase\b", text) and NON_DEFAULT.search(text):
        return "multi_setting"
    if re.search(r"/legacy\b", text) and re.search(r"/fixed\b", text):
        return "multi_setting"
    return "no_evidence"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True, help="result directory (the table and its run_info.json)")
    a = ap.parse_args()
    t0 = RI.start()
    kinds = tools()
    rows = []
    for p in sorted(HERE.parent.rglob("*run_info.json")):
        if ".git" in p.parts:
            continue
        try:
            rec = json.loads(p.read_text())
        except Exception:
            continue
        stem = Path((rec.get("argv") or [""])[0]).stem
        if kinds.get(stem) != "reader" or stem in NOT_RUN_READERS:
            continue
        eff = rec.get("effective") or {}
        rows.append(dict(record=p.relative_to(HERE.parent).as_posix(), tool=stem, commit=str(rec.get("commit"))[:7], dirty=rec.get("dirty"),
                         effective_posErr=eff.get("POSERR_UNITS"), effective_ambig=",".join(eff.get("AMBIG_FIX") or []), effective_lowlat=",".join(eff.get("LOWLAT_QSO") or []),
                         v2_env=";".join(f"{k}={v}" for k, v in sorted((rec.get("env") or {}).items()) if k.startswith("V2_")), verdict=verdict(rec)))  # fmt: skip
    df = pd.DataFrame(rows)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    df.to_csv(out / "run_info_reader_audit.csv", index=False)
    df[df.verdict != "no_evidence"].to_csv(out / "run_info_errata.csv", index=False)  # the records whose verdict is mismatch or multi_setting (the errata list of 2.65.0)
    summary = {k: sum(1 for n, v in kinds.items() if v == k and n not in NOT_RUN_READERS) for k in ("runner", "handled", "reader")}
    print("tools that write run_info and read classifier output or run pipelines:", summary)
    print("committed records written by readers:", len(df))
    print(df.verdict.value_counts().to_string() if len(df) else "none")
    RI.write(out, inputs=[], t0=t0, note="static audit of the committed run_info.json records of reader tools; reads no pipeline output", extra=dict(tools=summary, records=len(df)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
