"""e1_stage5_capture.py: the evaluator of a checkout runs unchanged and a copy of the ``likelihood_*`` columns of its stage-5 table is kept.  A fake evaluator stands in for the real one."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

V2 = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(V2 / "benchmark" / "lowlat_qso"))
import e1_stage5_capture as C  # noqa: E402

TOOL = V2 / "benchmark" / "lowlat_qso" / "e1_stage5_capture.py"

# A miniature evaluate_rule_baseline.py: like the real one it writes the stage-5 table to ``likelihood.csv`` in a temporary directory, reads it back with ``pd.read_csv`` and keeps only
# ids, the class column and ``p_*`` / ``prior_*`` in the table it writes.  ``READS`` / ``COLUMNS`` / ``FAIL`` pick the variant under test.
EVALUATOR = '''
import argparse, json, tempfile
from pathlib import Path
import pandas as pd

READS = {reads}
COLUMNS = {columns!r}
FAIL = {fail}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--split", default="test")
    a = p.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as td:
        p5 = Path(td) / "likelihood.csv"
        table = pd.DataFrame({{"benchmark_id": ["A", "B"], "primary_class": ["QSO", "STAR"], "p_qso": [0.9, 0.1], "prior_position": [1.0, 0.5], **{{c: [0.7, 0.2] for c in COLUMNS}}}})
        table.to_csv(p5, index=False)
        for _ in range(READS):
            pred = pd.read_csv(p5)
    if FAIL:
        raise RuntimeError("evaluator failed")
    keep = ["benchmark_id", "primary_class"] + [c for c in table.columns if c.startswith(("p_", "prior_"))]
    table[keep].to_csv(a.out / "predictions.csv", index=False)
    (a.out / "argv.json").write_text(json.dumps(__import__("sys").argv))
'''


def _checkout(tmp_path, reads=1, columns=("likelihood_star", "likelihood_qso"), fail=False) -> Path:
    root = tmp_path / "pipe"
    bench = root / "v2" / "benchmark"
    bench.mkdir(parents=True, exist_ok=True)
    (bench / "evaluate_rule_baseline.py").write_text(EVALUATOR.format(reads=reads, columns=tuple(columns), fail=fail))
    return root


def _run(root, tmp_path, *extra):
    return subprocess.run([sys.executable, "-B", str(TOOL), "--pipeline-root", str(root), "--capture", str(tmp_path / "cap.csv"), "--", "--out", str(tmp_path / "out"), *extra], capture_output=True, text=True)


def test_the_likelihood_columns_of_the_stage5_table_are_saved_and_nothing_else(tmp_path):
    root = _checkout(tmp_path)
    r = _run(root, tmp_path, "--split", "all")
    assert r.returncode == 0, r.stderr
    cap = pd.read_csv(tmp_path / "cap.csv")
    assert list(cap.columns) == ["benchmark_id", "likelihood_star", "likelihood_qso"]  # ids + likelihood_* only: no p_*, no class column
    assert cap["benchmark_id"].tolist() == ["A", "B"] and cap["likelihood_qso"].tolist() == [0.7, 0.2]


def test_the_evaluator_is_run_unchanged_same_output_and_same_arguments(tmp_path):
    root = _checkout(tmp_path)
    r = _run(root, tmp_path, "--split", "all")
    assert r.returncode == 0, r.stderr
    out = tmp_path / "out"
    assert (out / "predictions.csv").read_text() == "benchmark_id,primary_class,p_qso,prior_position\nA,QSO,0.9,1.0\nB,STAR,0.1,0.5\n"  # no likelihood column in the evaluator's own table
    argv = json.loads((out / "argv.json").read_text())
    assert argv[0].endswith("evaluate_rule_baseline.py") and argv[1:] == ["--out", str(out), "--split", "all"]


def test_the_stage5_table_must_be_read_exactly_once(tmp_path):
    for reads in (0, 2):
        r = _run(_checkout(tmp_path, reads=reads), tmp_path)
        assert r.returncode == 3 and f"read {reads} times" in r.stderr


def test_a_stage5_table_without_likelihood_qso_is_an_error(tmp_path):
    r = _run(_checkout(tmp_path, columns=("likelihood_star", "likelihood_galaxy")), tmp_path)
    assert r.returncode == 4 and "likelihood_qso" in r.stderr


def test_a_failing_evaluator_fails_the_tool(tmp_path):
    r = _run(_checkout(tmp_path, fail=True), tmp_path)
    assert r.returncode != 0 and "evaluator failed" in r.stderr


def test_read_csv_and_argv_are_restored_even_when_the_evaluator_fails(tmp_path):
    root = _checkout(tmp_path, fail=True)
    orig, argv = pd.read_csv, list(sys.argv)
    with pytest.raises(RuntimeError, match="evaluator failed"):
        C.run(root / "v2" / "benchmark" / "evaluate_rule_baseline.py", tmp_path / "cap.csv", ["--out", str(tmp_path / "out")])
    assert pd.read_csv is orig and sys.argv == argv


def test_only_the_stage5_file_is_captured_other_reads_pass_through(tmp_path):
    other = tmp_path / "other.csv"
    pd.DataFrame({"benchmark_id": ["Z"], "likelihood_qso": [1.0]}).to_csv(other, index=False)
    root = _checkout(tmp_path)
    ev = root / "v2" / "benchmark" / "evaluate_rule_baseline.py"
    ev.write_text(ev.read_text().replace("    if FAIL:", f"    pd.read_csv({str(other)!r})\n    if FAIL:"))
    r = _run(root, tmp_path)
    assert r.returncode == 0, r.stderr
    assert pd.read_csv(tmp_path / "cap.csv")["benchmark_id"].tolist() == ["A", "B"]
