#!/usr/bin/env python3
"""The check that a table written by the stage-4 ``score_m2.py`` only ADDS columns at its right end (stage 4 of the M2 tool fixes, condition 2 of the evaluation session).

    python m2_prefix_check.py --old-dir results_2026-12-10_m2_scored --new-dir results_2026-12-12_m2_rescored_2          # the three tables that gained columns
    python m2_prefix_check.py --old FILE --new FILE [--old FILE --new FILE ...]

For every pair of tables: the same number of lines in the same order, and every line of the new table must start with the same line of the old table followed by a comma, and carry
exactly the number of fields the new header names.  A line-prefix test on the bytes is stronger than a column-by-column comparison: it also catches a changed number format, a reordered
row, a re-quoted field and a column inserted in the middle.  Nothing is written (no result folder): the verdict is the printed report and the exit code (0 = every pair passes).
It reads two CSV files and compares text; no scoring is repeated here.
"""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

TABLES = ("m2_rates.csv", "m2_paired.csv", "m2_tests.csv")  # the three tables that gained columns; the other four must be byte-identical (checked by the caller with SHA-256)


def check(old: Path, new: Path) -> tuple[list[str], dict]:
    """(problems, facts) for one pair; problems is empty when the new table is the old one plus new columns at the right end."""
    a = Path(old).read_bytes().split(b"\n")
    b = Path(new).read_bytes().split(b"\n")
    problems: list[str] = []
    if a and a[-1] == b"":
        a.pop()
    if b and b[-1] == b"":
        b.pop()
    facts = {"old_lines": len(a), "new_lines": len(b)}
    if len(a) != len(b):
        problems.append(f"line count differs: old {len(a)}, new {len(b)}")
    if not a or not b:
        problems.append("a table is empty")
        return problems, facts
    n_old = len(next(csv.reader([a[0].decode()])))
    n_new = len(next(csv.reader([b[0].decode()])))
    facts.update(old_columns=n_old, new_columns=n_new, added_columns=n_new - n_old, added_names=next(csv.reader([b[0].decode()]))[n_old:])
    if n_new <= n_old:
        problems.append(f"no column was added ({n_old} -> {n_new})")
    bad_prefix, bad_width = [], []
    for i, (x, y) in enumerate(zip(a, b)):
        if not y.startswith(x + b","):
            bad_prefix.append(i + 1)
        elif len(next(csv.reader([y.decode()]))) != n_new:
            bad_width.append(i + 1)
    if bad_prefix:
        problems.append(f"{len(bad_prefix)} line(s) do not start with the old line + ',' (first at line {bad_prefix[0]}; line 1 is the header)")
    if bad_width:
        problems.append(f"{len(bad_width)} line(s) do not have the {n_new} fields of the new header (first at line {bad_width[0]})")
    facts["lines_with_old_prefix"] = min(len(a), len(b)) - len(bad_prefix)
    return problems, facts


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--old-dir", type=Path)
    ap.add_argument("--new-dir", type=Path)
    ap.add_argument("--old", type=Path, action="append", default=[])
    ap.add_argument("--new", type=Path, action="append", default=[])
    a = ap.parse_args()
    pairs = list(zip(a.old, a.new))
    if len(a.old) != len(a.new):
        ap.error("--old and --new must come in pairs")
    if (a.old_dir is None) != (a.new_dir is None):
        ap.error("--old-dir and --new-dir go together")
    if a.old_dir is not None:
        pairs += [(a.old_dir / t, a.new_dir / t) for t in TABLES]
    if not pairs:
        ap.error("nothing to check")
    failed = 0
    for old, new in pairs:
        problems, f = check(old, new)
        status = "OK  " if not problems else "FAIL"
        print(f"{status} {new.name}: lines {f['old_lines']} -> {f['new_lines']}, columns {f.get('old_columns')} -> {f.get('new_columns')}, "
              f"{f.get('lines_with_old_prefix')} line(s) start with the old line; added: {', '.join(f.get('added_names', []))}")
        for p in problems:
            print(f"     - {p}")
        failed += bool(problems)
    print(f"{len(pairs) - failed} of {len(pairs)} table(s) pass")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
