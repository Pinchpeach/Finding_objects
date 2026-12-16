#!/usr/bin/env python3
"""Reading the stored files of ``validation-data`` for the reconstruction test: git blobs in a ``--filter=blob:none`` bare clone, a disk guard, stored-table
readers.  No GitHub REST call is made here (blobs travel by the git protocol; the REST ledger is kept by the driver for the calls it does make).

Why this shape (PREREG 12): the blobs of one field are fetched together, read, and their packs deleted before the next field, so the clone never holds more than a
field (<= 11 MB); ``git archive`` is never used (in a partial clone it ignores the path and downloads the whole tree: 1.3 GB, the accident of PREREG section 0).  The
disk rule of the RS (15.3): when the disk would not hold the next field the run STOPS (``DiskStop``); it never narrows the field set, and the driver reports a table
only for all 400 fields."""
from __future__ import annotations

import csv
import errno
import os
import shutil
import subprocess
from pathlib import Path

import pandas as pd

import recon_field as F
import recon_lib as L

KINDS = ("objects_blind", "objects", "objects_blind_evidence", "objects_evidence", "qso_options_blind")
MARGIN_BYTES = 300 * 2**20


class DiskStop(RuntimeError):
    """The disk cannot hold the next field: stop, report which field was last finished, report no value."""


def read_input_blobs(path) -> dict:
    """``facts/input_blobs.csv`` -> {(set, field): {kind: (oid, size)}}."""
    out = {}
    with open(path, newline="") as f:
        for r in csv.DictReader(f):
            kind = r["file"].replace(".csv.gz", "")
            out.setdefault((r["set"], r["field"]), {})[kind] = (r["blob_oid"], int(r["size_bytes"]))
    return out


class BlobStore:
    """Blobs of a bare partial clone: fetch -> write to a file -> delete the packs this field created."""

    def __init__(self, git_dir, scratch, margin=MARGIN_BYTES, remote="origin"):
        self.git_dir, self.scratch, self.margin, self.remote = Path(git_dir), Path(scratch), margin, remote
        self.scratch.mkdir(parents=True, exist_ok=True)
        self._base = self._packs()

    def _git(self, *a, **k):
        return subprocess.run(["git", "--git-dir", str(self.git_dir), *a], check=True, **k)

    def _packs(self) -> set:
        d = self.git_dir / "objects" / "pack"
        return {p.name for p in d.iterdir()} if d.is_dir() else set()

    def free_bytes(self) -> int:
        return shutil.disk_usage(self.scratch).free

    def check_disk(self, sizes) -> None:
        need = 3 * sum(sizes) + self.margin
        free = self.free_bytes()
        if free < need:
            raise DiskStop(f"free {free} B < needed {need} B for the next field")

    def fetch(self, oids) -> None:
        """One ``git fetch`` of the blob ids (protocol v2 ``want``); falls back to one lazy read per blob."""
        oids = list(oids)
        if not oids:
            return
        r = subprocess.run(["git", "--git-dir", str(self.git_dir), "fetch", "--no-tags", "--no-write-fetch-head", "--quiet", self.remote, *oids],
                           capture_output=True, text=True)
        if r.returncode != 0:
            for o in oids:  # lazy fetch by ``cat-file`` (one round trip each)
                self._git("cat-file", "blob", o, stdout=subprocess.DEVNULL)

    def cat(self, oid, dest) -> Path:
        dest = Path(dest)
        try:
            with open(dest, "wb") as f:
                self._git("cat-file", "blob", oid, stdout=f)
        except OSError as e:
            if e.errno == errno.ENOSPC:
                raise DiskStop("no space left while writing a blob") from e
            raise
        return dest

    def cleanup(self) -> list:
        """Delete the packs created since the clone state at construction time (and nothing else); returns their names."""
        d = self.git_dir / "objects" / "pack"
        gone = []
        for p in sorted(d.iterdir()) if d.is_dir() else []:
            if p.name not in self._base:
                p.unlink()
                gone.append(p.name)
        return gone

    def packs_unchanged(self) -> bool:
        return self._packs() == self._base


# ------------------------------------------------------------------------------------------------------------- readers
def read_stored(version, path, **kw):
    """The version's own ``TABLE_IO.read_table`` (identifier columns as text), floats parsed exactly (``L.exact_float_kwargs``, measured): the stored text means one real number."""
    return version.s5.TABLE_IO.read_table(path, **{**L.exact_float_kwargs(), **kw})


def read_blind(version, path, ids=None, chunk=50_000):
    """``objects_blind``: (rows, light).  ``ids`` None: every row with every column (rows is the whole table).  Else a single chunked pass keeps the rows of
    ``ids`` (all columns) and the light columns of every row."""
    if ids is None:
        df = read_stored(version, path)
        return df, df[[c for c in F.LIGHT_COLS if c in df.columns]].copy()
    ids = set(ids)
    rows, light = [], []
    for ch in read_stored(version, path, chunksize=chunk):
        light.append(ch[[c for c in F.LIGHT_COLS if c in ch.columns]])
        rows.append(ch[ch["object_id"].isin(ids)])
    return pd.concat(rows, ignore_index=True), pd.concat(light, ignore_index=True)


def read_qopt(version, path):
    return read_stored(version, path, usecols=lambda c: c in ("object_id", "ra", "dec", "r", "base_class"))


def read_field(version, files: dict, *, fast=True):
    """FieldInputs of a field from local files (``files[kind]`` = path or absent)."""
    import recon_run as R

    ev_b = read_stored(version, files["objects_blind_evidence"]) if files.get("objects_blind_evidence") else None
    ev_f = read_stored(version, files["objects_evidence"]) if files.get("objects_evidence") else None
    ids = set(ev_b["object_id"]) if (fast and ev_b is not None) else (set() if fast else None)
    rows, light = read_blind(version, files["objects_blind"], ids)
    objects = read_stored(version, files["objects"]) if files.get("objects") else None
    qopt = read_qopt(version, files["qso_options_blind"]) if files.get("qso_options_blind") else None
    return R.FieldInputs(blind_rows=rows, blind_light=light, objects=objects, ev_blind=ev_b, ev_full=ev_f, qopt=qopt)
