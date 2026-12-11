#!/usr/bin/env python3
"""Which stored columns does the reconstruction tool pick by NAME, and does every stored file of the 400 fields have them?

Why this exists: the first values run stopped at the 291st field because ``ref_tables`` picked ``gaia_dr3__phot_g_mean_mag`` from a stored table that has no
``gaia_dr3__*`` column (the field ``bngp_207m05``).  The evaluation session asked for every column of that kind to be listed before the run goes on: a column that
some stored file lacks must be read as NaN and counted, not raise.

Method (no stored value is opened): the candidates are every string constant of the five tool files that is the name of a column in the committed column
inventories (``replay_facts/*/columns_by_kind.csv``: per set and file kind, in how many files each column is), plus the names the tool builds from other names
(``P_COLS``, ``PT_COLS``) and the arm target columns it creates itself (``ARM_COLUMNS``; stored nowhere by design).  This is a superset (a constant that only looks like
a column name stays in the table, with ``used_at`` = file:line so that it can be read), never a subset.  ``in_every_file`` is true when, for every set and file kind that
has the column in at least one file, it is in all of them.

    picked_columns.py --replay-facts v2/benchmark/lowlat_qso/posthoc_gates/replay_facts --out DIR

writes ``DIR/picked_columns.csv`` and ``DIR/run_info.json``.
"""
from __future__ import annotations

import argparse
import ast
import csv
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[2]))  # v2/benchmark: run_info
import run_info as RI  # noqa: E402

TOOL_FILES = ("recon_lib.py", "recon_field.py", "recon_run.py", "recon_io.py", "reconstruct.py")
KINDS = ("objects_blind", "objects", "objects_blind_evidence", "objects_evidence", "qso_options_blind")
SETS = (("A", "independent_fields"), ("B", "independent_fields_b"))


def string_constants(tool_dir: Path) -> dict:
    """``{string: ["file:line", ...]}`` of every string constant in the tool files."""
    out: dict = {}
    for f in TOOL_FILES:
        for n in ast.walk(ast.parse((Path(tool_dir) / f).read_text(encoding="utf-8"))):
            if isinstance(n, ast.Constant) and isinstance(n.value, str):
                out.setdefault(n.value, []).append(f"{f}:{n.lineno}")
    return out


def read_inventory(replay_facts: Path) -> dict:
    """``{(set label, kind): {"files": n files of that kind, "cols": {column: n files that have it}}}`` from the committed ``columns_by_kind.csv`` files."""
    inv: dict = {}
    for lab, d in SETS:
        for r in csv.DictReader(open(Path(replay_facts) / d / "columns_by_kind.csv", newline="")):
            cell = inv.setdefault((lab, r["kind"]), {"files": 0, "cols": {}})
            cell["files"] = max(cell["files"], int(r["n_fields_with_file"]))
            cell["cols"][r["column"]] = int(r["n_fields_with_column"])
    return inv


def built_names(tool_dir: Path) -> dict:
    """Names the tool builds or creates: ``{name: why}`` (from the tool's own tuples, imported from ``tool_dir``)."""
    sys.path.insert(0, str(tool_dir))
    try:
        import importlib

        L = importlib.import_module("recon_lib")
        out = {c: "built: recon_lib.P_COLS" for c in L.P_COLS}
        out.update({c: "built: recon_lib.PT_COLS" for c in L.PT_COLS})
        for arm, pairs in L.ARM_COLUMNS.items():
            for tgt, _src in pairs:
                out.setdefault(tgt, f"made by the tool (arm {arm}), stored nowhere by design")
        return out
    finally:
        sys.path.remove(str(tool_dir))


def picked_rows(consts: dict, inv: dict, built: dict) -> list:
    all_cols = {c for cell in inv.values() for c in cell["cols"]}
    names = sorted((set(consts) & all_cols) | set(built))
    rows = []
    for c in names:
        row = {"column": c, "origin": built.get(c, "string constant of a tool file"), "used_at": ";".join(consts.get(c, [])) or "(built)"}
        every = True
        for lab, _ in SETS:
            for k in KINDS:
                cell = inv.get((lab, k))
                n = cell["cols"].get(c, 0) if cell else 0
                row[f"{lab}_{k}"] = f"{n}/{cell['files']}" if cell and n else ""
                if cell and 0 < n < cell["files"]:
                    every = False
        row["in_every_file"] = every
        rows.append(row)
    return rows


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--replay-facts", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    t0 = RI.start()
    rows = picked_rows(string_constants(HERE), read_inventory(a.replay_facts), built_names(HERE))
    a.out.mkdir(parents=True, exist_ok=True)
    with open(a.out / "picked_columns.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    not_all = [r["column"] for r in rows if not r["in_every_file"]]
    RI.write(a.out, inputs=[Path(a.replay_facts) / d / "columns_by_kind.csv" for _, d in SETS], t0=t0, note="columns the reconstruction tool picks by name vs the column inventories",
             extra={"n_columns": len(rows), "not_in_every_file": not_all})
    print(f"{len(rows)} picked columns; not in every stored file: {not_all}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
