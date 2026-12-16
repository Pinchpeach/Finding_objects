#!/usr/bin/env python3
"""Print the test files of one shard of a tests folder (2.69.0).

    python .github/scripts/shard_tests.py --shard 0 --of 2 v2/Preprocess/tests

``test-preprocess.yml`` runs ``v2/Preprocess/tests`` as two jobs at once (a matrix over ``shard``).  A file belongs to shard ``sha256(its path inside the folder) % N``: no
table of measured times to keep up to date, a new test file is assigned by its name alone, and the assignment does not depend on the order of the directory listing.  (Local junit times of the
2.69.0 tree, 26.8 min in 168 files: a split by position in the sorted list gives 3.8 / 23.0 minutes (most of the time on one side) and this rule 12.8 / 14.0.  ``test_ci_shards.py`` checks
only what must hold, not the balance: every file in exactly one shard, no shard empty.)
The file is not called ``test_*.py`` on purpose: a ``pytest`` run from the repository root would collect it.

Exit status 1 with a message on stderr when the shard is empty, and 2 when the folder has no ``test_*.py`` at all.  The workflow reads the output into a variable first
(``files=$(...)``) so that this exit status stops the step: a failed ``$(...)`` inside the pytest command line would be ignored, pytest would get no file and would collect
everything under the working directory.
"""

from __future__ import annotations

import argparse
import hashlib
import sys
from pathlib import Path


def shard_of(name: str, n: int) -> int:
    """The shard (0 .. n-1) of one file name: the sha256 digest read as a big-endian integer, modulo n."""
    return int.from_bytes(hashlib.sha256(name.encode("utf-8")).digest(), "big") % n


def select(names: list[str], shard: int, n: int) -> list[str]:
    """The names of shard ``shard`` of ``n``, sorted."""
    return sorted(name for name in names if shard_of(name, n) == shard)


def list_test_files(folder: Path) -> list[str]:
    """Every ``test_*.py`` below ``folder`` as a posix path relative to it (what pytest would collect from the folder), without ``__pycache__``."""
    return sorted(p.relative_to(folder).as_posix() for p in folder.rglob("test_*.py") if "__pycache__" not in p.parts)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder", help="the tests folder, as the pytest command names it (for example v2/Preprocess/tests); the paths are printed with this prefix")
    ap.add_argument("--shard", type=int, required=True, help="this shard, 0 .. of-1")
    ap.add_argument("--of", type=int, required=True, dest="n", help="number of shards")
    a = ap.parse_args(argv)
    if a.n < 1 or not 0 <= a.shard < a.n:
        print(f"shard_tests: --shard {a.shard} --of {a.n} is not a shard", file=sys.stderr)
        return 2
    folder = Path(a.folder)
    names = list_test_files(folder)
    if not names:
        print(f"shard_tests: no test_*.py under {a.folder}", file=sys.stderr)
        return 2
    mine = select(names, a.shard, a.n)
    if not mine:
        print(f"shard_tests: shard {a.shard} of {a.n} of {a.folder} is empty ({len(names)} files)", file=sys.stderr)
        return 1
    prefix = a.folder.rstrip("/")
    print("\n".join(f"{prefix}/{name}" for name in mine))
    return 0


if __name__ == "__main__":
    sys.exit(main())
