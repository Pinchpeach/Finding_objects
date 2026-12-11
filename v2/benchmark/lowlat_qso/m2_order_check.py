#!/usr/bin/env python3
"""M2: does ``score_m2.py`` depend on the ORDER OF THE ROWS of its input tables?  (a description requested after the scoring; it changes no number)

    python m2_order_check.py --command results_.../command.sh --reference results_... --out DIR [--root REPO] [--shuffles shuffle:1,shuffle:2,reverse:0]

What it does: it takes the scoring command that was run (``command.sh`` of the result folder, relative paths read from ``--root``), makes a copy of EVERY input table that carries rows
(manifest, truth, Gaia features, our label, the membership tables) with the data rows in another order (a seeded shuffle or the reverse order; the header stays, every row is kept
byte for byte), runs the same scorer on the copies and compares each output file with the committed one by SHA-256.  Only the files of the command are read: the tables are the
ones of the train objects that the scorer already used (the scorer itself refuses anything else), no test-split row is opened.

Why this design:
* The whole command is replayed, not a function of the scorer.  A unit test of ``build_frame`` shows that the frame does not depend on the order, but the output depends on every place where a table is
  joined to the frame (our label, each membership table, the Gaia features), and on every table the scorer writes.  Replaying the command covers all of them at once, with the real data.
* Whole text lines are shuffled, not a pandas round trip: the rows stay byte-identical (no float re-formatting).  A line shuffle is a row shuffle only when no field holds a line break; the tool
  checks that the number of lines equals the number of rows pandas reads and stops otherwise.
* POSITIVE CONTROLS.  "Identical after shuffling" says something only if the check could have failed.  The tool therefore also runs, on one shuffle, copies of the scorer in which one join is
  made positional instead of by id (``pos_membership``: the flags of a membership table are taken in table order; ``pos_label``: the label classes are taken in table order) and requires that
  the outputs DIFFER.  A third copy (``no_sort``: the ``sort_values("benchmark_id")`` of ``build_frame`` removed) is run too and is reported, not required: every join is by id, so the sort is
  a guard and this check cannot tell it from its absence.  (The copy is made by text replacement into a temporary directory; the scorer in the repository is never touched.)
* Exit code 0 only if every shuffled run is byte-identical to the reference AND every required control is detected.

Written to ``--out``: ``order_check.csv`` (one row per run x output file: identical or not), ``order_check.json`` (the verdicts of the runs and controls, the tables that were shuffled with their
row counts, the SHA-256 of the committed outputs), ``run_info.json``.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import io
import json
import os
import random
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import run_info as RI  # noqa: E402

SCORER = HERE / "score_m2.py"
SINGLE_TABLE_OPTIONS = ("--manifest", "--truth", "--gaia", "--our-label")
RESOLVED_OPTIONS = ("--coverage", "--tests")
NOT_COMPARED = {"run_info.json"}
DEFAULT_SHUFFLES = "shuffle:1,shuffle:2,reverse:0"
# (name, anchor text in score_m2.py, replacement, index of the occurrence to replace, must the outputs differ?)
CONTROLS = (
    ("pos_membership", 'return frame["benchmark_id"].map(pd.Series((table["status"] == "member").to_numpy(), index=ids)).astype(bool)',
     'return pd.Series((table["status"] == "member").to_numpy(), index=frame.index).astype(bool)', 0, True),
    ("pos_label", 'v = frame["benchmark_id"].map(o[col])\n        missing[', 'v = pd.Series(our[col].to_numpy()[: len(frame)], index=frame.index)\n        missing[', 0, True),
    ("no_sort", 'f = f.sort_values("benchmark_id").reset_index(drop=True)', 'f = f.reset_index(drop=True)', 0, False),
)


def sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def parse_command(text: str) -> list[str]:
    """The arguments of the scorer in a ``command.sh`` (``python .../score_m2.py ARGS``, with backslash line continuations)."""
    toks = shlex.split(text.replace("\\\n", " "))
    if len(toks) < 3 or not toks[1].endswith("score_m2.py"):
        raise ValueError(f"the command is not a score_m2.py call: {toks[:3]}")
    return toks[2:]


def shuffled_copy(src: Path, dst: Path, mode: str, seed: int = 0) -> int:
    """Write ``src`` (csv or csv.gz) to ``dst`` with the data rows in another order; return the number of rows.  ``mode``: ``shuffle`` (seeded) or ``reverse``."""
    raw = Path(src).read_bytes()
    gz = str(src).endswith(".gz")
    txt = gzip.decompress(raw) if gz else raw
    lines = txt.split(b"\n")
    trailing = lines[-1] == b""
    if trailing:
        lines = lines[:-1]
    head, body = lines[0], lines[1:]
    n_rows = len(pd.read_csv(io.BytesIO(txt), dtype=str, keep_default_na=False))
    if n_rows != len(body):
        raise ValueError(f"{src}: {len(body)} data lines but {n_rows} rows (a field holds a line break): a line shuffle is not a row shuffle")
    if mode == "reverse":
        body = body[::-1]
    elif mode == "shuffle":
        random.Random(seed).shuffle(body)
    else:
        raise ValueError(f"unknown mode {mode!r}")
    new = b"\n".join([head, *body]) + (b"\n" if trailing else b"")
    Path(dst).parent.mkdir(parents=True, exist_ok=True)
    Path(dst).write_bytes(gzip.compress(new, mtime=0) if gz else new)
    return len(body)


def rewrite_args(args: list[str], root: Path, work: Path, out: Path, mode: str, seed: int) -> tuple[list[str], dict[str, int]]:
    """The scorer arguments with every row table replaced by a reordered copy in ``work`` and ``--out`` replaced by ``out``."""
    new, counts, i, n_membership = [], {}, 0, 0
    while i < len(args):
        a = args[i]
        if a in SINGLE_TABLE_OPTIONS:
            src = root / args[i + 1]
            counts[a] = shuffled_copy(src, work / src.name, mode, seed)
            new += [a, str(work / src.name)]
            i += 2
        elif a == "--membership":
            name, path = args[i + 1].split("=", 1)
            src = root / path
            # the copy's file name: the list name made safe (a name with "/" or ".." must not leave ``work/membership``) behind a running number (two names that become the same text stay two files)
            n_membership += 1
            dst = work / "membership" / f"{n_membership:02d}_{re.sub(r'[^A-Za-z0-9_.-]', '_', name)}{'.csv.gz' if str(src).endswith('.gz') else '.csv'}"
            counts[f"membership:{name}"] = shuffled_copy(src, dst, mode, seed)
            new += [a, f"{name}={dst}"]
            i += 2
        elif a in RESOLVED_OPTIONS:
            new += [a, str(root / args[i + 1])]
            i += 2
        elif a == "--out":
            new += [a, str(out)]
            i += 2
        else:  # every other token (``--our-cols`` and its ``name=column`` pairs included) is passed on as it is
            new.append(a)
            i += 1
    return new, counts


def control_script(name: str, tmp: Path) -> Path:
    """A copy of ``score_m2.py`` with one join made positional (or the sort removed); ``HERE`` is pointed back to the real directory so its imports still resolve."""
    src = SCORER.read_text()
    (_, anchor, repl, nth, _) = next(c for c in CONTROLS if c[0] == name)
    if src.count(anchor) <= nth:
        raise ValueError(f"control {name}: the anchor text is not in score_m2.py any more (the control must be updated)")
    parts = src.split(anchor)
    mutated = anchor.join(parts[: nth + 1]) + repl + anchor.join(parts[nth + 1:])
    here = "HERE = Path(__file__).resolve().parent"
    if here not in mutated:
        raise ValueError("score_m2.py no longer defines HERE the way the control expects")
    mutated = mutated.replace(here, f"HERE = Path({str(HERE)!r})", 1)
    dst = tmp / f"score_m2_{name}.py"
    dst.write_text(mutated)
    return dst


def run_scorer(script: Path, args: list[str], cwd: Path) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-B", str(script), *args], cwd=str(cwd), capture_output=True, text=True)


def compare(out: Path, reference: Path) -> tuple[list[str], list[str], list[str]]:
    """(identical, different, missing_in_new) of the files of ``reference`` that are outputs (``m2_*``) and of the files ``out`` holds, run_info.json left out."""
    names_new = sorted(p.name for p in Path(out).iterdir() if p.name not in NOT_COMPARED)
    names_ref = sorted(p.name for p in Path(reference).iterdir() if p.name.startswith("m2_"))
    same, diff = [], []
    for n in names_new:
        r = Path(reference) / n
        (same if r.exists() and sha256(r) == sha256(Path(out) / n) else diff).append(n)
    return same, diff, [n for n in names_ref if n not in names_new]


def one_run(label: str, script: Path, args: list[str], root: Path, reference: Path, out: Path, mode: str, seed: int) -> dict:
    with tempfile.TemporaryDirectory() as td:
        work = Path(td)
        new_args, counts = rewrite_args(args, root, work / "in", work / "out", mode, seed)
        r = run_scorer(script, new_args, root)
        res = {"run": label, "mode": mode, "seed": seed, "returncode": r.returncode, "tables_shuffled": len(counts), "rows_shuffled": counts}
        if r.returncode:
            res.update(identical=[], different=[], missing=[], stderr_tail=r.stderr[-600:])
        else:
            same, diff, missing = compare(work / "out", reference)
            res.update(identical=same, different=diff, missing=missing)
        res["all_identical"] = bool(res["returncode"] == 0 and not res["different"] and not res["missing"])
    return res


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--command", type=Path, required=True, help="the command.sh of the scored result folder")
    ap.add_argument("--reference", type=Path, required=True, help="the committed result folder the shuffled runs are compared with")
    ap.add_argument("--root", type=Path, default=HERE.parents[2], help="the directory the relative paths of the command are read from (the repository root)")
    ap.add_argument("--shuffles", default=DEFAULT_SHUFFLES, help="comma separated MODE:SEED, MODE shuffle or reverse")
    ap.add_argument("--no-controls", action="store_true", help="skip the positive controls (the verdict then says nothing about the power of the check)")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    t0 = RI.start()
    args = parse_command(a.command.read_text())
    a.out.mkdir(parents=True, exist_ok=True)
    runs = []
    for item in a.shuffles.split(","):
        mode, seed = item.split(":")
        runs.append(one_run(item, SCORER, args, a.root, a.reference, a.out, mode, int(seed)))
        print(f"{item}: returncode {runs[-1]['returncode']}, identical {len(runs[-1]['identical'])}, different {runs[-1]['different']}, missing {runs[-1]['missing']}", flush=True)
    controls = []
    if not a.no_controls:
        with tempfile.TemporaryDirectory() as td:
            for (name, _, _, _, required) in CONTROLS:
                res = one_run(f"control:{name}", control_script(name, Path(td)), args, a.root, a.reference, a.out, "shuffle", 1)
                res.update(control=name, required=required, detected=bool(res["different"]))  # (``different`` is empty when the control's scorer failed: a crash is not a detection)
                controls.append(res)
                print(f"control {name}: returncode {res['returncode']}, differing outputs {res['different']}, detected {res['detected']} (required {required})", flush=True)
    ok_runs = all(r["all_identical"] for r in runs)
    ok_controls = (not controls and a.no_controls) or all(c["detected"] for c in controls if c["required"])
    verdict = {"order_independent_on_these_runs": ok_runs, "required_controls_detected": ok_controls if not a.no_controls else None}
    rows = [{"run": r["run"], "file": f, "identical": f in r["identical"]} for r in [*runs, *controls] for f in sorted([*r["identical"], *r["different"]])]
    with open(a.out / "order_check.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["run", "file", "identical"])
        w.writeheader()
        w.writerows(rows)
    reference_files = {p.name: sha256(p) for p in sorted(Path(a.reference).iterdir()) if p.name.startswith("m2_")}
    record = {"verdict": verdict, "runs": runs, "controls": controls, "reference_outputs_sha256": reference_files, "command_sha256": sha256(a.command),
              "note": "order of rows only; the tests file, the coverage file and the options are not reordered; the list-membership step itself (list_membership.py) is not part of this check"}
    (a.out / "order_check.json").write_text(json.dumps(record, indent=1, sort_keys=True))
    RI.write(a.out, inputs=[a.command, a.reference], t0=t0, note="m2_order_check: row-order dependence of score_m2.py (shuffled and reversed inputs, positional-join controls)",
             extra={"shuffles": a.shuffles, "verdict": verdict})
    return 0 if ok_runs and (ok_controls or a.no_controls) else 1


if __name__ == "__main__":
    raise SystemExit(main())
