#!/usr/bin/env python3
"""Run a checkout's ``evaluate_rule_baseline.py`` unchanged and keep a copy of the ``likelihood_*`` columns of its stage-5 table.

Why this exists (E1 step 1, found before any probability value was looked at): the evaluator of the commit that made L reads the stage-5 output
(``05_likelihood_vectors.py`` → a temporary ``likelihood.csv``) and keeps only ``p_star*``/``p_galaxy*``/``p_qso*``/``prior_*`` in its prediction table, so
``likelihood_qso`` (the spec's auxiliary score ``lik``) never reaches ``rule_baseline_test_predictions.csv``.  Editing the evaluator would change the code that made L
(and ``e1_derive_probs.py`` refuses a checkout that differs from it), so this driver imports the evaluator as it is, wraps ``pandas.read_csv`` for the single read of the
stage-5 table and writes ``benchmark_id`` + ``likelihood_*`` of that very frame to ``--capture``.  Nothing the evaluator computes or writes is changed.

    python -B e1_stage5_capture.py --pipeline-root CHECKOUT --capture OUT.csv -- <the evaluate_rule_baseline.py arguments>
"""

from __future__ import annotations

import argparse
import importlib.util
import sys
from pathlib import Path

import pandas as pd

STAGE5_FILE = "likelihood.csv"  # the name the evaluator gives the stage-5 output in its temporary directory (evaluate_rule_baseline.py, ``p5``)
NEEDED = "likelihood_qso"


def run(script: Path, capture: Path, eval_args: list[str]) -> int:
    seen: list[int] = []
    original = pd.read_csv

    def spy(path, *args, **kwargs):
        frame = original(path, *args, **kwargs)
        if Path(str(path)).name == STAGE5_FILE:
            lik = [c for c in frame.columns if c.startswith("likelihood_")]
            frame[["benchmark_id", *lik]].to_csv(capture, index=False)
            seen.append(len(lik))
        return frame

    spec = importlib.util.spec_from_file_location("evaluate_rule_baseline", script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    old_argv = sys.argv
    pd.read_csv = spy
    sys.argv = [str(script), *eval_args]
    try:
        module.main()
    finally:
        pd.read_csv = original
        sys.argv = old_argv
    if len(seen) != 1:
        print(f"e1_stage5_capture: the stage-5 table ({STAGE5_FILE}) was read {len(seen)} times, expected exactly once", file=sys.stderr)
        return 3
    if NEEDED not in pd.read_csv(capture, nrows=0).columns:
        print(f"e1_stage5_capture: the stage-5 table has no {NEEDED} column", file=sys.stderr)
        return 4
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--pipeline-root", type=Path, required=True, help="the checkout whose v2/benchmark/evaluate_rule_baseline.py is run")
    ap.add_argument("--capture", type=Path, required=True)
    ap.add_argument("eval_args", nargs=argparse.REMAINDER, help="after --: the arguments of evaluate_rule_baseline.py")
    a = ap.parse_args(argv)
    rest = a.eval_args[1:] if a.eval_args[:1] == ["--"] else a.eval_args
    return run(a.pipeline_root / "v2" / "benchmark" / "evaluate_rule_baseline.py", a.capture, rest)


if __name__ == "__main__":
    raise SystemExit(main())
