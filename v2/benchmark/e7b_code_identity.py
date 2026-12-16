#!/usr/bin/env python3
"""Is the code of this checkout the code C* of the E7b stage-4 pre-registration?  Exit status 0 only if it is; any difference is a failure, not a line to read.

    python v2/benchmark/e7b_code_identity.py --cstar <40 hex> [--expect-effective FILE.json] [--out-json FILE]

Run as a workflow step before a field is collected: a non-zero exit stops the job (``set -e`` / a step that fails), so a collection can never start from other code
than the one the pre-registration names.

What "the code" is.  Everything that decides a label or what is collected, and nothing that only measures or documents:
``v2/pipeline.py``, the top-level ``v2/*.py`` (pipeline.py imports its siblings), ``v2/Preprocess``, ``v2/Classifier``, ``v2/Get_data``, ``v2/reference_objects``, ``v2/rawdata``,
``v2/constraints.txt`` and the root ``pyproject.toml`` (the pinned dependencies), minus ``tests/`` and ``__pycache__``.  A git tree hash of those directories is not used: a test
file added next to the code would change it.  The checks are (1) ``git diff --name-only C* HEAD -- <pathspec>`` is empty (a commit after C* changed nothing there), (2)
``git status --porcelain --untracked-files=all -- <pathspec>`` is empty (no uncommitted or untracked file there), (3) C* is an ancestor of HEAD.

Also recorded (written to ``--out-json``): HEAD, the Python version, the SHA-256 of ``pip freeze`` (the installed versions that the pinned file does not fix), and the
``V2_*`` environment and the values the code reads from it (``run_info.effective_switches``).  With ``--expect-effective`` the values read must equal the expected ones
(a JSON object, or ``{"effective": {...}}``; only the keys it names are compared), so the switches of an arm are checked, not assumed.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import run_info as RI  # noqa: E402

PATHSPEC = [
    "v2/pipeline.py",
    ":(glob)v2/*.py",
    "v2/Preprocess",
    "v2/Classifier",
    "v2/Get_data",
    "v2/reference_objects",
    "v2/rawdata",
    "v2/constraints.txt",
    "pyproject.toml",
    ":(exclude)**/tests/**",
    ":(exclude)**/__pycache__/**",
]
HEX40 = re.compile(r"[0-9a-f]{40}")


def git(root: Path, *args: str, check: bool = True) -> str:
    r = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True)
    if check and r.returncode:
        raise RuntimeError(f"git {' '.join(args)}: {r.stderr.strip()}")
    return r.stdout


def toplevel(start: Path) -> Path:
    return Path(git(start, "rev-parse", "--show-toplevel").strip())


def check_identity(root: Path, cstar: str) -> dict:
    """``{"cstar", "head", "ancestor", "diff": [paths], "status": [lines]}``; the code is C* when ``ancestor`` and both lists are empty."""
    if not HEX40.fullmatch(cstar):
        raise ValueError(f"--cstar must be a full 40-hex commit id, got {cstar!r}")
    head = git(root, "rev-parse", "HEAD").strip()
    if git(root, "cat-file", "-t", cstar, check=False).strip() != "commit":
        raise ValueError(f"{cstar} is not a commit of this repository")
    ancestor = subprocess.run(["git", "-C", str(root), "merge-base", "--is-ancestor", cstar, "HEAD"]).returncode == 0
    diff = [x for x in git(root, "diff", "--name-only", cstar, "HEAD", "--", *PATHSPEC).splitlines() if x]
    status = [x for x in git(root, "status", "--porcelain", "--untracked-files=all", "--", *PATHSPEC).splitlines() if x]
    return dict(cstar=cstar, head=head, ancestor=ancestor, diff=diff, status=status)


def freeze_sha256(text: str | None = None) -> str:
    if text is None:
        text = subprocess.run([sys.executable, "-m", "pip", "freeze"], capture_output=True, text=True, check=True).stdout
    return hashlib.sha256(text.encode()).hexdigest()


def compare_effective(got: dict, expected: dict) -> list[str]:
    expected = expected.get("effective", expected)
    return [f"{k}: read {got.get(k, '<absent>')!r}, expected {v!r}" for k, v in expected.items() if got.get(k, object()) != v]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--cstar", required=True)
    ap.add_argument("--expect-effective", type=Path)
    ap.add_argument("--out-json", type=Path)
    ap.add_argument("--repo", type=Path, default=HERE)
    a = ap.parse_args(argv)
    try:
        res = check_identity(toplevel(a.repo), a.cstar)
    except (ValueError, RuntimeError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 2
    problems = []
    if not res["ancestor"]:
        problems.append(f"C* {a.cstar} is not an ancestor of HEAD {res['head']}")
    problems += [f"changed since C*: {p}" for p in res["diff"]]
    problems += [f"not committed / untracked: {s}" for s in res["status"]]
    effective = RI.effective_switches()
    if a.expect_effective:
        problems += ["effective " + m for m in compare_effective(effective, json.loads(a.expect_effective.read_text()))]
    record = dict(res, python=sys.version.split()[0], pip_freeze_sha256=freeze_sha256(), v2_env=RI.env_info(), effective=effective, problems=problems, identical=not problems)
    if a.out_json:
        a.out_json.parent.mkdir(parents=True, exist_ok=True)
        a.out_json.write_text(json.dumps(record, indent=1, sort_keys=True) + "\n")
    print(json.dumps({k: record[k] for k in ("cstar", "head", "python", "pip_freeze_sha256", "identical")}))
    for p in problems:
        print(f"FAIL: {p}", file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
