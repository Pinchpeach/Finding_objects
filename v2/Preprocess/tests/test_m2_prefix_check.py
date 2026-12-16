"""benchmark/lowlat_qso/m2_prefix_check.py: the check that a new M2 table is the old table plus columns at its right end.  Synthetic text files; each way a table can differ from "old + new
columns" must fail (the check has teeth), and the plain case must pass."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

V2 = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(V2 / "benchmark" / "lowlat_qso"))
import m2_prefix_check as P  # noqa: E402

TOOL = V2 / "benchmark" / "lowlat_qso" / "m2_prefix_check.py"
OLD = ["a,b,c", "x,0.500000,", "y,1.000000,tail", "z,,0.250000"]  # a row with an empty last field and one with an empty middle field
NEW = ["a,b,c,n1,n2", "x,0.500000,,1,2", "y,1.000000,tail,3,", "z,,0.250000,,"]


def _write(tmp_path, name, lines, end="\n"):
    p = tmp_path / name
    p.write_bytes(("\n".join(lines) + end).encode())
    return p


def test_the_plain_case_passes(tmp_path):
    problems, facts = P.check(_write(tmp_path, "old.csv", OLD), _write(tmp_path, "new.csv", NEW))
    assert problems == [] and facts["added_columns"] == 2 and facts["added_names"] == ["n1", "n2"] and facts["lines_with_old_prefix"] == 4


@pytest.mark.parametrize("what, new", [
    ("a changed old value", [NEW[0], NEW[1].replace("0.500000", "0.500001"), *NEW[2:]]),
    ("a changed number format", [NEW[0], NEW[1].replace("0.500000", "0.5"), *NEW[2:]]),
    ("two rows swapped", [NEW[0], NEW[2], NEW[1], NEW[3]]),
    ("a row missing", NEW[:3]),
    ("a row added", [*NEW, "w,0.1,,5,6"]),
    ("a column inserted in the middle", ["a,n1,b,c,n2", "x,1,0.500000,,2", "y,3,1.000000,tail,", "z,,,0.250000,"]),
    ("a column in front", ["n1,a,b,c", "1,x,0.500000,", "3,y,1.000000,tail", ",z,,0.250000"]),
    ("no column added", OLD),
    ("a new column dropped from one row", [NEW[0], NEW[1], "y,1.000000,tail,3", NEW[3]]),
    ("an extra field in one row", [NEW[0], NEW[1], "y,1.000000,tail,3,,9", NEW[3]]),
    ("the old line is only a text prefix of the first new field", [NEW[0], "x,0.500000,,1,2", "y,1.000000,tail9,3,", NEW[3]]),
    ("a header of the old table renamed", ["a,b,cc,n1,n2", *NEW[1:]]),
])
def test_every_deviation_fails(tmp_path, what, new):
    problems, _ = P.check(_write(tmp_path, "old.csv", OLD), _write(tmp_path, "new.csv", new))
    assert problems, what


def test_the_problem_texts_name_the_deviation(tmp_path):
    old = _write(tmp_path, "old.csv", OLD)
    assert any("no column was added" in x for x in P.check(old, _write(tmp_path, "same.csv", OLD))[0])
    assert any("line count differs" in x for x in P.check(old, _write(tmp_path, "short.csv", NEW[:3]))[0])
    assert any("do not start with the old line" in x for x in P.check(old, _write(tmp_path, "swap.csv", [NEW[0], NEW[2], NEW[1], NEW[3]]))[0])
    assert any("fields of the new header" in x for x in P.check(old, _write(tmp_path, "wide.csv", [NEW[0], NEW[1], "y,1.000000,tail,3,,9", NEW[3]]))[0])


def test_an_empty_table_is_a_problem_not_a_crash(tmp_path):
    full = _write(tmp_path, "full.csv", OLD)
    empty = tmp_path / "empty.csv"
    empty.write_bytes(b"")
    assert any("empty" in x for x in P.check(full, empty)[0]) and any("empty" in x for x in P.check(empty, full)[0])


def test_the_command_exit_codes_and_the_three_tables_of_two_folders(tmp_path):
    for d, rows in (("old", OLD), ("new", NEW)):
        (tmp_path / d).mkdir()
        for t in P.TABLES:
            _write(tmp_path / d, t, rows)
    p = subprocess.run([sys.executable, "-B", str(TOOL), "--old-dir", str(tmp_path / "old"), "--new-dir", str(tmp_path / "new")], capture_output=True, text=True)
    assert p.returncode == 0 and "3 of 3 table(s) pass" in p.stdout and p.stdout.count("OK  ") == 3, p.stdout + p.stderr
    _write(tmp_path / "new", "m2_paired.csv", [NEW[0], NEW[2], NEW[1], NEW[3]])  # reorder one table
    p = subprocess.run([sys.executable, "-B", str(TOOL), "--old-dir", str(tmp_path / "old"), "--new-dir", str(tmp_path / "new")], capture_output=True, text=True)
    assert p.returncode == 1 and "FAIL" in p.stdout and "2 of 3 table(s) pass" in p.stdout
    p = subprocess.run([sys.executable, "-B", str(TOOL), "--old", str(tmp_path / "old" / "m2_rates.csv"), "--new", str(tmp_path / "new" / "m2_rates.csv")], capture_output=True, text=True)
    assert p.returncode == 0 and "1 of 1 table(s) pass" in p.stdout
    p = subprocess.run([sys.executable, "-B", str(TOOL)], capture_output=True, text=True)
    assert p.returncode == 2  # nothing to check is an error, not a pass
