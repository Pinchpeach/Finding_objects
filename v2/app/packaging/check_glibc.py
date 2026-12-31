#!/usr/bin/env python3
"""The newest glibc a frozen Linux build needs, and an error when that is newer than allowed (2.73.1).

    python v2/app/packaging/check_glibc.py dist/FindingObjects --max 2.35

A Linux program runs on systems with the same or a newer glibc than its libraries were linked to, not on older ones, and PyInstaller does not bundle
glibc itself: https://pyinstaller.org/en/stable/usage.html ("Making GNU/Linux Apps Forward-Compatible": build on the oldest version you want to support).
The build of 2.73.0 on ``ubuntu-latest`` (26.04) carried libraries that need glibc 2.43, so no window opened on Ubuntu 24.04, and nothing told.
The PySide6 wheels themselves need 2.34 (manylinux_2_34), so AlmaLinux 9 (2.34) is the oldest useful build system.  Its libgcc_s, which is bundled, names one
symbol of 2.35 (_dl_find_object, which AlmaLinux / RHEL 9 carry in their 2.34): hence 2.35, which is Ubuntu 22.04, Debian 12, RHEL 9 or newer.

The version names are read from the bytes of each ELF file (``GLIBC_2.NN``); that can only overstate the need.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

_NAME = re.compile(rb"GLIBC_(\d+)\.(\d+)(?:\.\d+)?\0")


def needed(path: Path) -> tuple[int, int] | None:
    """(major, minor) of the newest glibc symbol version named in an ELF file; None for another file or no such name."""
    with open(path, "rb") as f:
        if f.read(4) != b"\x7fELF":
            return None
        found = {(int(a), int(b)) for a, b in _NAME.findall(f.read())}
    return max(found, default=None)


def scan(folder: Path) -> list[tuple[tuple[int, int], Path]]:
    """Every ELF file below ``folder`` with the glibc it needs, newest first."""
    out = [(v, p) for p in sorted(folder.rglob("*")) if p.is_file() and not p.is_symlink() and (v := needed(p))]
    return sorted(out, key=lambda x: x[0], reverse=True)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder", type=Path)
    ap.add_argument("--max", required=True, help="newest glibc allowed, for example 2.35")
    a = ap.parse_args(argv)
    limit = tuple(int(x) for x in a.max.split("."))
    files = scan(a.folder)
    if not files:
        print(f"check_glibc: no ELF file that names glibc under {a.folder}", file=sys.stderr)
        return 2
    print(f"{len(files)} ELF files; the build needs glibc {files[0][0][0]}.{files[0][0][1]} (allowed: {a.max})")
    bad = [(v, p) for v, p in files if v > limit]
    for v, p in bad[:20]:
        print(f"  needs glibc {v[0]}.{v[1]}: {p.relative_to(a.folder)}", file=sys.stderr)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
