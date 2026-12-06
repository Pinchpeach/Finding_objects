#!/usr/bin/env python3
"""The check that stands between the restore and the collector of a D4 resume WITH ``resume_skip`` (``PREREG_DR4_CRITERIA_2026-12-06.md`` ADDENDUM 5c, evaluation-session request 16:53Z).

    check_resume_skip.py --tarball d4.tar.gz --sums SHA256SUMS --slabs-dir /tmp/d4/slabs --list /tmp/d4/resume_inputs.sha256 --skipped-dir /tmp/d4/skipped_inputs --skip main_s36.csv.gz [--skip ...]

The review session cannot cancel a running workflow, so the workflow must stop by itself BEFORE the first request to the archive if the restore did not do what the 3rd run is meant to do.  Nothing is read from a slab's rows; the tool looks at names, hashes and counts (it decompresses nothing).  It collects ALL problems and exits 1 (message on stderr) if there is one:

1. the tarball matches the stored ``SHA256SUMS`` (``restore_d4_slabs.check_tarball``) and the first line of the list records exactly that tarball hash as checked against it;
2. every ``--skip`` name was a slab file of the tarball, has a ``# skipped <name> <sha256>`` line with the hash of the member in the tarball, and there is no other ``# skipped`` line;
3. slab files taken over + skipped + dropped (incomplete gzip) = slab files in the tarball (the 3rd run: 71 + 1 + 0 = 72), and the three groups do not overlap and together are exactly the tarball's slab files;
4. the slab folder holds exactly the taken-over files, byte for byte as in the tarball (list hash = file hash = member hash), and NONE of the skipped names;
5. the skipped files are kept byte for byte in ``--skipped-dir`` (the record of the empty answer, ADDENDUM 5c rule 3), nothing else is there.

The slab-file rule (``slab_members``) is the one of ``restore_d4_slabs.restore``; a test keeps the two together.
"""

from __future__ import annotations

import argparse
import hashlib
import sys
import tarfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import restore_d4_slabs as R  # noqa: E402  (same folder)


def slab_members(tarball: Path) -> dict[str, str]:
    """Slab file name -> SHA-256 of the member, for the members ``restore_d4_slabs.restore`` treats as slab files: plain files ``slabs/<name>`` (an optional leading ``./``) with a name of the collector's pattern."""
    out: dict[str, str] = {}
    with tarfile.open(tarball, "r:gz") as tar:
        for member in tar.getmembers():
            parts = Path(member.name).parts
            if parts and parts[0] == ".":
                parts = parts[1:]
            if len(parts) != 2 or parts[0] != "slabs" or not member.isfile() or not R.SLAB_NAME.match(parts[1]):
                continue
            out[parts[1]] = hashlib.sha256(tar.extractfile(member).read()).hexdigest()
    return out


def parse_list(path: Path) -> tuple[str | None, dict[str, str], dict[str, str], list[str]]:
    """(the tarball line, taken {name: sha}, skipped {name: sha}, dropped names) of ``resume_inputs.sha256``."""
    head, taken, skipped, dropped = None, {}, {}, []
    for line in path.read_text().splitlines():
        if line.startswith("# tarball "):
            head = line
        elif line.startswith("# skipped "):
            parts = line.split()
            skipped[parts[2]] = parts[3] if len(parts) > 3 else ""
        elif line.startswith("# dropped "):
            dropped.append(line.split()[2].rstrip(":"))
        elif line and not line.startswith("#"):
            parts = line.split()
            if len(parts) == 2:
                taken[parts[1]] = parts[0]
    return head, taken, skipped, dropped


def check(tarball: Path, sums: Path | None, slabs_dir: Path, list_path: Path, skipped_dir: Path, skip: list[str]) -> tuple[list[str], str]:
    """(problems, one-line summary).  An empty problem list means the restore did what the skip asked."""
    problems: list[str] = []
    members = slab_members(tarball)
    # 1. the tarball against the stored sums, and what the restore recorded about it
    if sums is None or not sums.exists():
        problems.append("no SHA256SUMS of the stored run: a resume with --skip takes the stored copy only (the artifact has no sums)")
    else:
        try:
            R.check_tarball(tarball, sums)
        except SystemExit as exc:
            problems.append(f"tarball: {exc}")
    if not list_path.exists():
        return problems + [f"{list_path} does not exist"], "no list"
    head, taken, skipped, dropped = parse_list(list_path)
    tb_sha = R.sha256_of(tarball)
    if head is None or f"# tarball {tb_sha} " not in head + " " or "checked against SHA256SUMS" not in head:
        problems.append(f"the first line of the list does not record this tarball ({tb_sha[:12]}…) as checked against SHA256SUMS: {head!r}")
    # 2. the skip names
    for name in skip:
        if name not in members:
            problems.append(f"--skip {name} is not a slab file of the tarball")
        elif name not in skipped:
            problems.append(f"--skip {name} has no '# skipped' line in the list: it was not skipped")
        elif skipped[name] != members[name]:
            problems.append(f"{name}: the listed hash of the skipped file differs from the tarball member")
    extra = sorted(set(skipped) - set(skip))
    if extra:
        problems.append(f"'# skipped' lines for names that were not asked to be skipped: {extra}")
    # 3. the counts
    groups = [set(taken), set(skipped), set(dropped)]
    if sum(len(g) for g in groups) != len(members) or set().union(*groups) != set(members) or any(groups[i] & groups[j] for i in range(3) for j in range(i + 1, 3)):
        problems.append(f"taken {len(taken)} + skipped {len(skipped)} + dropped {len(dropped)} do not make exactly the {len(members)} slab files of the tarball")
    # 4. the slab folder
    on_disk = {p.name: R.sha256_of(p) for p in slabs_dir.glob("*")} if slabs_dir.exists() else {}
    if set(on_disk) != set(taken):
        problems.append(f"the slab folder holds {len(on_disk)} files, the list says {len(taken)} were taken over; differences: {sorted(set(on_disk) ^ set(taken))[:10]}")
    for name, sha in on_disk.items():
        if name in taken and (taken[name] != sha or members.get(name) != sha):
            problems.append(f"{name}: the file in the slab folder differs from the list or from the tarball member")
    for name in skip:
        if (slabs_dir / name).exists():
            problems.append(f"{name} is in the slab folder, so the collector would not ask it again")
    # 5. the skipped files are kept
    kept = {p.name: R.sha256_of(p) for p in skipped_dir.glob("*")} if skipped_dir.exists() else {}
    if set(kept) != set(skip) or any(kept.get(n) != members.get(n) for n in skip):
        problems.append(f"the skipped files are not kept byte for byte in {skipped_dir.name}: found {sorted(kept)}, wanted {sorted(skip)}")
    summary = f"tarball {tb_sha[:12]}… slab files {len(members)} = taken {len(taken)} + skipped {len(skipped)} + dropped {len(dropped)}; slab folder {len(on_disk)} files; skipped {sorted(skipped)} kept in {skipped_dir.name}"
    return problems, summary


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--tarball", type=Path, required=True)
    ap.add_argument("--sums", type=Path, default=None)
    ap.add_argument("--slabs-dir", type=Path, required=True)
    ap.add_argument("--list", type=Path, required=True)
    ap.add_argument("--skipped-dir", type=Path, required=True)
    ap.add_argument("--skip", action="append", default=[], required=True, metavar="SLAB_FILE")
    a = ap.parse_args(argv)
    problems, summary = check(a.tarball, a.sums, a.slabs_dir, a.list, a.skipped_dir, a.skip)
    print(f"[check_resume_skip] {summary}")
    if problems:
        for p in problems:
            print(f"[check_resume_skip] PROBLEM: {p}", file=sys.stderr)
        print("[check_resume_skip] the job stops here, before any request to the archive", file=sys.stderr)
        return 1
    print("[check_resume_skip] all five checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
