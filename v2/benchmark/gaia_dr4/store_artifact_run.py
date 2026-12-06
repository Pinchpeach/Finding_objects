#!/usr/bin/env python3
"""Move the artifact ``crit-d4`` of an earlier DR4 criteria run to its place on ``validation-data`` without changing a byte (PREREG_DR4_CRITERIA_2026-12-06 ADDENDUM 4, the ``store_from`` mode of the workflow).

Why: the ``store`` job of run 47617306867 (and of every earlier D4 run) died in its summary printer before the commit, so the raw files of a finished or cut D4 exist only as the run's artifact (kept 7 days).  This tool is the part that
can be tested offline; the workflow only fetches the zip with ``gh api`` and commits what this tool leaves in the destination folder.

    store_artifact_run.py --zip crit-d4.zip --digest sha256:<hex> --dest DIR --work DIR2 --run-id <this run> --from-run <the run of the artifact> --artifact-id N --commit SHA --conclusions JSON

Checks, in this order, all BEFORE anything is written to ``--dest`` (any failure stops with a message and leaves ``--dest`` untouched):

1. the zip's SHA-256 is the ``digest`` the API gives for the artifact (``upload-artifact@v4`` records it; ``download-artifact@v4`` only warns when it differs, which is why the zip is fetched directly); no digest is a failure (nothing to check against),
2. every file of the zip is listed with its SHA-256 (the record of what was received),
3. when both are present, ``d4.collection_state.json`` of the artifact is byte-identical to ``collection_state.json`` inside ``d4.tar.gz`` (the same file, copied after the tar was made),
4. ``--dest`` does not exist or is empty (an earlier store is never overwritten).

Then the files are copied unchanged, each copy is verified against the recorded SHA-256, and ``stored_by_run.txt`` (this run, the artifact, digest, time, commit, every file's SHA-256, the checks, and the conclusions of the original run and its jobs) is written beside them.
Nothing here reads a value of the data.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import shutil
import sys
import tarfile
import zipfile
from pathlib import Path


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def check_digest(zip_path: Path, digest: str | None) -> str:
    """The zip's SHA-256; stops unless it is the digest the API gave (``sha256:<hex>``)."""
    got = sha256_of(zip_path)
    if not digest:
        raise SystemExit("the artifact has no digest in the API answer: nothing to check the received zip against")
    algo, _, want = digest.partition(":")
    if algo != "sha256" or got != want.lower():
        raise SystemExit(f"the received zip differs from the artifact digest: got sha256:{got}, the API says {digest}")
    return got


def unpack(zip_path: Path, work: Path) -> dict[str, str]:
    """Unpack into ``work`` (only plain top-level files; anything else is refused) and return name -> SHA-256."""
    work.mkdir(parents=True, exist_ok=True)
    out = {}
    with zipfile.ZipFile(zip_path) as z:
        for info in z.infolist():
            name = info.filename
            if info.is_dir():
                continue
            if "/" in name or name.startswith(".") or "\\" in name:
                raise SystemExit(f"the artifact has a file that is not at its top level: {name}")
            (work / name).write_bytes(z.read(info))
            out[name] = sha256_of(work / name)
    return dict(sorted(out.items()))


def compare_states(work: Path) -> str:
    """Check 3: the artifact's state file against the one inside the tarball.  Returns a sentence for the record."""
    art, tb = work / "d4.collection_state.json", work / "d4.tar.gz"
    if not art.exists() or not tb.exists():
        return f"not compared: {'d4.collection_state.json' if not art.exists() else 'd4.tar.gz'} is not in the artifact"
    with tarfile.open(tb, "r:gz") as tar:
        names = {Path(m.name).as_posix().lstrip("./"): m for m in tar.getmembers()}
        member = names.get("collection_state.json")
        if member is None:
            return "not compared: d4.tar.gz has no collection_state.json"
        inner = tar.extractfile(member).read()
    if inner != art.read_bytes():
        raise SystemExit("d4.collection_state.json of the artifact differs from collection_state.json inside d4.tar.gz")
    return "d4.collection_state.json equals collection_state.json inside d4.tar.gz (byte for byte)"


def store(zip_path: Path, digest: str | None, dest: Path, work: Path, meta: dict) -> dict:
    zip_sha = check_digest(zip_path, digest)
    files = unpack(zip_path, work)
    if not files:
        raise SystemExit("the artifact holds no file")
    compared = compare_states(work)
    if dest.exists() and any(dest.iterdir()):
        raise SystemExit(f"{dest} already holds files: an earlier store is never overwritten")
    dest.mkdir(parents=True, exist_ok=True)
    for name, sha in files.items():
        shutil.copyfile(work / name, dest / name)
        if sha256_of(dest / name) != sha:
            raise SystemExit(f"{name} changed while it was copied")
    lines = [
        f"stored_by_run: {meta['run_id']}", f"stored_at: {dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}", f"stored_by_commit: {meta['commit']}",
        f"original_run: {meta['from_run']}", f"artifact: crit-d4 (id {meta['artifact_id']})", f"artifact_digest: {digest}", f"received_zip_sha256: {zip_sha}",
        f"digest_check: the received zip equals the digest of the API", f"state_check: {compared}", "files_unchanged: yes (each copy was compared with the SHA-256 of the unpacked file)",
    ]
    for key, value in sorted((meta.get("conclusions") or {}).items()):
        lines.append(f"original_{key}: {value}")
    lines += ["files:"] + [f"  {sha}  {name}" for name, sha in files.items()]
    (dest / "stored_by_run.txt").write_text("\n".join(lines) + "\n")
    return {"zip_sha256": zip_sha, "files": files, "state_check": compared}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--zip", type=Path, required=True)
    ap.add_argument("--digest", default=None)
    ap.add_argument("--dest", type=Path, required=True)
    ap.add_argument("--work", type=Path, required=True)
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--from-run", required=True)
    ap.add_argument("--artifact-id", required=True)
    ap.add_argument("--commit", required=True)
    ap.add_argument("--conclusions", type=Path, default=None, help="JSON: conclusions of the original run and of its jobs, as they are")
    a = ap.parse_args(argv)
    meta = {"run_id": a.run_id, "from_run": a.from_run, "artifact_id": a.artifact_id, "commit": a.commit, "conclusions": json.loads(a.conclusions.read_text()) if a.conclusions else {}}
    res = store(a.zip, a.digest, a.dest, a.work, meta)
    print(f"[store_artifact_run] {len(res['files'])} files stored to {a.dest}; {res['state_check']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
