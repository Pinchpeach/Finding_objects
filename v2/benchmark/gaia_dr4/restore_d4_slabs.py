#!/usr/bin/env python3
"""The one resume of a cut D4 run (``PREREG_DR4_CRITERIA_2026-12-06.md`` ADDENDUM 4): put the slab files of an earlier d4 run into the slab folder of this run.

    restore_d4_slabs.py --tarball d4.tar.gz [--sums SHA256SUMS] --slabs-dir /tmp/d4/slabs --list /tmp/d4/resume_inputs.sha256 --prev-state /tmp/d4/resume_prev_state.json [--skip main_s36.csv.gz ... [--skipped-dir /tmp/d4/skipped_inputs]]

The collector (``collect_dr4_crf4.py``) does not ask a slab again when ``slabs/<label>_s<kk>.csv.gz`` exists, and the sample rule (the ``cap`` smallest ``random_index`` of a stratum) does not depend on which run
asked which slab, so a resumed run is the same sample, not a replacement.  This tool takes over NOTHING but those files (and the earlier run's ``collection_state.json``, kept apart as ``--prev-state`` because the collector writes a new state file and the attempt records of the earlier slabs would be lost), and only after three checks:

1. the tarball's SHA-256 is the one in ``SHA256SUMS`` of the stored run (a different or damaged tarball stops the run before any request); the artifact path of the workflow has no ``SHA256SUMS`` (the store job makes it), so there the tarball's SHA-256 is only RECORDED, before the run, and the list says so,
2. a member is taken only if it is ``slabs/<label>_s<kk>.csv.gz`` with a label the collector writes (pilot, main, topup<r>) -- no other path, link or file leaves the tarball,
3. a member that is not a complete gzip file (a run cut while a slab was written) is dropped and listed; the collector then asks that slab again.

``--list`` receives ``# tarball <sha256>  <name> (checked against SHA256SUMS | only recorded: no SHA256SUMS given)``, then ``<sha256>  <file name>`` for every slab taken over (the record of what was resumed; the collector's own state does not list slabs it did not ask), then ``# dropped <name>: <reason>`` lines.
``--skip <slab file name>`` (repeatable; PREREG ADDENDUM 5c) leaves a slab file of the tarball OUT, so that the collector asks that slab again: for a slab that was recorded ``ok`` with 0 rows.  A skipped file is not deleted anywhere (the stored copy of the earlier run is untouched) and, with ``--skipped-dir``, is also written there byte for byte (outside ``slabs/``, so that a later resume never reads it as a slab); the list says ``# skipped <name> <SHA-256 of the member> (not taken over: asked again)``.  A name that is not a slab name, or not in the tarball, stops the run before anything is taken over.
Nothing here reads a value of a slab.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import re
import sys
import tarfile
from pathlib import Path

SLAB_NAME = re.compile(r"^(pilot|main|topup[1-9][0-9]?)_s[0-9]{2}\.csv\.gz$")  # the labels and the two-digit slab number of ``collect_dr4_crf4.run_pass``


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def check_tarball(tarball: Path, sums: Path) -> None:
    """Stop (``SystemExit``) unless ``SHA256SUMS`` has a line for the tarball's file name and it matches."""
    want = {}
    for line in sums.read_text().splitlines():
        parts = line.split()
        if len(parts) == 2:
            want[parts[1].lstrip("*")] = parts[0]
    if tarball.name not in want:
        raise SystemExit(f"{tarball.name} is not listed in {sums}")
    if sha256_of(tarball) != want[tarball.name]:
        raise SystemExit(f"{tarball.name} differs from {sums}")


def restore(tarball: Path, slabs_dir: Path, prev_state: Path | None = None, skip: tuple[str, ...] = (), skipped_dir: Path | None = None) -> tuple[list[str], list[str]]:
    """Copy the slab files of ``tarball`` into ``slabs_dir`` and its ``collection_state.json`` to ``prev_state``.  Returns (taken names, dropped lines); the lines of the slabs left out by ``skip`` (``# skipped ...``) are in the second list too."""
    slabs_dir.mkdir(parents=True, exist_ok=True)
    taken, dropped = [], []
    with tarfile.open(tarball, "r:gz") as tar:
        present = {Path(m.name).parts[-1] for m in tar.getmembers() if m.isfile() and len(Path(m.name).parts) >= 2 and Path(m.name).parts[-2] == "slabs"}
        missing = sorted(set(skip) - present)
        if missing:
            raise SystemExit(f"--skip names that are not slab files of {tarball.name}: {missing}")  # before anything is taken over
        for member in tar.getmembers():
            parts = Path(member.name).parts
            if parts and parts[0] == ".":
                parts = parts[1:]
            if prev_state is not None and parts == ("collection_state.json",) and member.isfile():
                prev_state.write_bytes(tar.extractfile(member).read())
                continue
            if len(parts) != 2 or parts[0] != "slabs" or not member.isfile() or not SLAB_NAME.match(parts[1]):
                continue
            data = tar.extractfile(member).read()
            if parts[1] in skip:
                dropped.append(f"# skipped {parts[1]} {hashlib.sha256(data).hexdigest()} (not taken over: asked again)")
                if skipped_dir is not None:
                    skipped_dir.mkdir(parents=True, exist_ok=True)
                    (skipped_dir / parts[1]).write_bytes(data)  # the record of the empty answer, kept apart from the slabs
                continue
            try:
                gzip.decompress(data)  # a complete gzip stream, or an exception
            except Exception as exc:  # a run cut while the file was written
                dropped.append(f"# dropped {parts[1]}: {type(exc).__name__}")
                continue
            (slabs_dir / parts[1]).write_bytes(data)
            taken.append(parts[1])
    return sorted(taken), dropped


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--tarball", type=Path, required=True)
    ap.add_argument("--sums", type=Path, default=None, help="SHA256SUMS of the stored run; without it the tarball's SHA-256 is only recorded")
    ap.add_argument("--slabs-dir", type=Path, required=True)
    ap.add_argument("--list", type=Path, required=True)
    ap.add_argument("--prev-state", type=Path, default=None, help="where the earlier run's collection_state.json is kept")
    ap.add_argument("--skip", action="append", default=[], metavar="SLAB_FILE", help="a slab file of the tarball that is NOT taken over, so that the collector asks it again (repeatable; PREREG ADDENDUM 5c)")
    ap.add_argument("--skipped-dir", type=Path, default=None, help="where the skipped slab files are kept byte for byte (outside the slab folder)")
    a = ap.parse_args(argv)
    for name in a.skip:
        if not SLAB_NAME.match(name):
            raise SystemExit(f"--skip {name!r} is not a slab file name of the collector")
    if a.sums is not None:
        check_tarball(a.tarball, a.sums)
    head = f"# tarball {sha256_of(a.tarball)}  {a.tarball.name} ({'checked against SHA256SUMS' if a.sums is not None else 'only recorded: no SHA256SUMS given'})"
    taken, dropped = restore(a.tarball, a.slabs_dir, a.prev_state, tuple(a.skip), a.skipped_dir)
    lines = [head] + [f"{sha256_of(a.slabs_dir / n)}  {n}" for n in taken] + dropped
    if a.prev_state is not None and a.prev_state.exists():
        lines.insert(1, f"# state {sha256_of(a.prev_state)}  {a.prev_state.name}")
    a.list.parent.mkdir(parents=True, exist_ok=True)
    a.list.write_text("\n".join(lines) + ("\n" if lines else ""))
    n_skipped = sum(1 for d in dropped if d.startswith("# skipped "))
    print(f"[restore_d4_slabs] took over {len(taken)} slab files, dropped {len(dropped) - n_skipped}, skipped {n_skipped}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
