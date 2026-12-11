#!/usr/bin/env python3
"""Offline reconstruction test (PREREG_RECONSTRUCTION_2026-12-11.md): driver and tables.  0 astronomy requests, 0 GitHub REST calls.

    reconstruct.py controls  --version era --pre-dir DIR --git-dir vd.git --input-blobs facts/input_blobs.csv --code-versions facts/code_versions.csv --scratch DIR --cache DIR
    reconstruct.py controls  --version now --pre-dir DIR --now-commit <40-hex> ...   (the current version = v2/Preprocess of origin/main AT THE TIME OF THE RUN; see below)
    reconstruct.py fields    (same arguments; needs the controls of that version to have passed, or --full-path)
    reconstruct.py aggregate --version era --cache DIR --input-blobs ... --code-versions ... --out DIR
    reconstruct.py fields ... --dump-p DIR           (D3: also keep the step-1 P of arm N, per field, in DIR; once per environment, empty cache)
    reconstruct.py compare-env --version era --dump-a DIR --dump-b DIR --input-blobs ... --out DIR
    reconstruct.py fields ... --only controls        (re-run only the ten control fields, or a list of tags such as A__gc_m13,B__blam_002p44; use a new cache directory)
    reconstruct.py compare-cache --version era --old-cache DIR --new-cache DIR --input-blobs ... --only controls --out DIR   (are the field files of two caches the same bytes?)

``controls``: the ten registered control fields, speed path against full-table path, bitwise.  ``fields``: all 400 fields, one at a time (fetch the blobs of a
field, read, run, cache the counters, delete the files and the packs).  ``aggregate``: tables from the cache -- only when all 400 fields of the version are in it
(an incomplete run reports nothing; the disk rule of the RS).  Counters are summed over fields per cell (set A / B x evidence kind); nothing at object level is
written.  The reading words are attached by ``recon_field.words`` and only to the file-era version.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import platform
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[2]))  # v2/benchmark: run_info
import recon_field as F  # noqa: E402
import recon_io as IO  # noqa: E402
import recon_lib as L  # noqa: E402
import recon_run as R  # noqa: E402
import run_info as RI  # noqa: E402

SET_LABEL = {"independent_fields": "A", "independent_fields_b": "B"}
CONTROL_FIELDS = {
    "independent_fields": ("des_060m45", "gc_47tuc", "gc_m13", "gc_m15", "gc_m2"),
    "independent_fields_b": ("blam_002p44", "blam_003p18", "blam_003p23", "blam_006p41", "blam_008p05"),
}
FILES_NEEDED = ("objects_blind", "objects", "objects_blind_evidence", "objects_evidence", "qso_options_blind")
EXPECTED_COPIES = {"era": 3}  # section 9: three qso_options copies; the current code is checked and written to run_info


def control_list(blobs: dict) -> list:
    """The ten fields: the first five of each set by Python ``sorted`` of the folder names (fixed in PREREG section 5 before any value was seen)."""
    out = []
    for s in ("independent_fields", "independent_fields_b"):
        names = sorted(f for (ss, f) in blobs if ss == s)
        out += [(s, f) for f in names[:5]]
    return out


def cache_path(cache: Path, version: str, key) -> Path:
    return Path(cache) / version / f"{SET_LABEL[key[0]]}__{key[1]}.json"


TOOL_FILES = ("recon_lib.py", "recon_field.py", "recon_run.py", "recon_io.py", "reconstruct.py")
SIDECAR_DIR = "tool"


def tool_identity(here: Path | None = None) -> dict:
    """Which tool code this process computes with (asked once, at the start of ``fields``): the commit of the repository the tool lives in, whether the five tool
    files differ from it (or are not tracked), and the SHA-256 of each file's bytes.  Outside a git repository (a copy of the tool) commit and dirty are None."""
    here = Path(here) if here else HERE
    files = {f: hashlib.sha256((here / f).read_bytes()).hexdigest() for f in TOOL_FILES}
    commit = dirty = None
    try:
        g = ["git", "-C", str(here)]
        commit = subprocess.run([*g, "rev-parse", "--verify", "HEAD^{commit}"], check=True, capture_output=True, text=True).stdout.strip()
        st = subprocess.run([*g, "status", "--porcelain", "--untracked-files=all", "--", *TOOL_FILES], check=True, capture_output=True, text=True).stdout
        dirty = bool(st.strip())
    except (OSError, subprocess.CalledProcessError):
        commit = dirty = None
    return {"commit": commit, "dirty": dirty, "files_sha256": files}


def sidecar_path(cp: Path) -> Path:
    """For a field file ``<cache>/<version>/A__x.json``: ``<cache>/<version>/tool/A__x.json`` (which tool code computed it).  A separate file because the field file's
    bytes must not depend on it, and a folder of its own so that nothing that lists the field files sees it."""
    return cp.parent / SIDECAR_DIR / cp.name


def acc_json(a: F.Acc) -> dict:
    return {"c": dict(a.c), "m": dict(a.m)}


def acc_from(d: dict) -> F.Acc:
    a = F.Acc()
    a.c.update(d["c"])
    a.m.update(d["m"])
    return a


def env_record(version: str) -> dict:
    """The packages that decide the arithmetic of a run (D3 compares two such records)."""
    import pandas
    import scipy

    return {"version": version, "python": platform.python_version(), "numpy": np.__version__, "pandas": pandas.__version__, "scipy": scipy.__version__}


def field_tag(key) -> str:
    return f"{SET_LABEL[key[0]]}__{key[1]}"


def fetch_field(store: IO.BlobStore, kinds: dict, dest: Path) -> dict:
    """Blobs of one field -> files in ``dest``; the disk is checked first (``DiskStop`` stops the whole run)."""
    store.check_disk([s for _, s in kinds.values()])
    store.fetch([o for o, _ in kinds.values()])
    files = {}
    dest.mkdir(parents=True, exist_ok=True)
    for kind, (oid, _) in kinds.items():
        files[kind] = store.cat(oid, dest / f"{kind}.csv.gz")
    return files


def done_field(store, dest: Path):
    shutil.rmtree(dest, ignore_errors=True)
    store.cleanup()


def code_identity(a):
    """``now``: which code is run, proven from the bytes of ``--pre-dir`` (its git tree id must be the ``v2/Preprocess`` of ``--now-commit``) and written to
    ``<cache>/now/code_identity.json`` (a cache that already holds another identity is refused: counters of two code trees must not be summed).  ``era``: nothing
    here -- its trees come per field from ``code_versions.csv`` -- and ``--now-commit`` is refused."""
    if a.version == "era":
        if a.now_commit:
            raise L.ReconError("--now-commit is for --version now only")
        return None
    if not a.now_commit:
        raise L.ReconError("--version now needs --now-commit: the full commit id of origin/main at the time of the run (`git fetch origin main; git rev-parse origin/main`)")
    ident = L.verify_code_identity(a.pre_dir, a.now_commit, a.repo)
    path = Path(a.cache) / a.version / "code_identity.json"
    if path.exists() and json.loads(path.read_text()) != ident:
        raise L.ReconError(f"{path} holds another code identity ({json.loads(path.read_text())}); use an empty cache for this commit")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(ident, indent=1) + "\n")
    return ident


# ------------------------------------------------------------------------------------------------------------ controls
def cmd_controls(a):
    L.assert_clean_env()
    code_identity(a)
    version = L.Version(a.version, a.pre_dir)
    blobs = IO.read_input_blobs(a.input_blobs)
    store = IO.BlobStore(a.git_dir, a.scratch)
    total = F.Acc()
    per_field = {}
    out = Path(a.cache) / a.version
    out.mkdir(parents=True, exist_ok=True)
    (out / "speed_path_ok.txt").unlink(missing_ok=True)  # a run that stops half way must not leave the verdict of an earlier run behind
    for key in control_list(blobs):
        dest = Path(a.scratch) / "field"
        try:
            files = fetch_field(store, blobs[key], dest)
            inp = IO.read_field(version, files, fast=False)  # every row of objects_blind
            acc = R.control_compare(version, inp, Path(a.scratch) / "work", expected_copies=EXPECTED_COPIES.get(a.version))
        finally:
            done_field(store, dest)
        per_field[key] = acc
        total.merge(acc)
        print(f"control {SET_LABEL[key[0]]} {key[1]}: rows {acc.c['control.n_rows']}, rows with any difference {acc.c['control.rows_any_diff']}", flush=True)
    ok = total.c["control.rows_any_diff"] == 0 and total.c["control.n_rows"] > 0
    rows = [{"set": SET_LABEL[k[0]], "field": k[1], "key": kk, "value": v} for k, acc in per_field.items() for kk, v in sorted(acc.c.items())]
    with open(out / "control.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["set", "field", "key", "value"])
        w.writeheader()
        w.writerows(rows)
    (out / "speed_path_ok.txt").write_text("1\n" if ok else "0\n")
    print("speed path equal to the full-table path on the 10 control fields:", ok)
    return 0 if ok else 2


# --------------------------------------------------------------------------------------------------------------- fields
def cmd_fields(a):
    L.assert_clean_env()
    ident = code_identity(a)
    version = L.Version(a.version, a.pre_dir)
    blobs = IO.read_input_blobs(a.input_blobs)
    cv = {(r["set"], r["field"]): r for r in csv.DictReader(open(a.code_versions))}
    cdir = Path(a.cache) / a.version
    ok_file = cdir / "speed_path_ok.txt"
    fast = not a.full_path
    if fast and not (ok_file.exists() and ok_file.read_text().strip() == "1"):
        raise L.ReconError("the control fields have not passed for this version: run `controls` first (or --full-path)")
    store = IO.BlobStore(a.git_dir, a.scratch)
    keys = select_fields(blobs, a.only)
    tool = tool_identity()
    last = None
    mode = {"arms": a.arms, "fast": fast}
    dump_dir = None
    if a.dump_p:  # D3: keep the step-1 P of arm N per field (local files, never committed) to compare two environments later
        if "N" not in a.arms.split(","):
            raise L.ReconError("--dump-p needs arm N")
        dump_dir = Path(a.dump_p) / a.version
        dump_dir.mkdir(parents=True, exist_ok=True)
        rec = env_record(a.version)
        if (dump_dir / "env.json").exists() and json.loads((dump_dir / "env.json").read_text()) != rec:
            raise L.ReconError("the dump directory was made by another environment")
        (dump_dir / "env.json").write_text(json.dumps(rec, indent=1) + "\n")
    for key in keys:
        cp = cache_path(a.cache, a.version, key)
        if cp.exists():
            old_mode = {k: json.loads(cp.read_text()).get(k) for k in mode}
            if old_mode != mode:  # resuming with other arms or the other path would sum unlike counters into one cell
                raise L.ReconError(f"cached field {key} was made with {old_mode}, this run uses {mode}")
            if dump_dir is not None and not (dump_dir / f"{field_tag(key)}.done").exists():
                raise L.ReconError(f"cached field {key} has no P dump: use an empty cache with --dump-p")
            last = key
            continue
        dest = Path(a.scratch) / "field"
        saved = []

        def dump(kind, arr, _tag=field_tag(key)):
            np.save(dump_dir / f"{_tag}__{kind}.npy", arr)
            saved.append(kind)

        if dump_dir is not None:  # a half-finished earlier attempt at this field leaves nothing behind
            for f in dump_dir.glob(f"{field_tag(key)}__*.npy"):
                f.unlink()
            (dump_dir / f"{field_tag(key)}.done").unlink(missing_ok=True)
        try:
            files = fetch_field(store, blobs[key], dest)
            inp = IO.read_field(version, files, fast=fast)
            res = R.process_field(version, inp, Path(a.scratch) / "work", expected_copies=EXPECTED_COPIES.get(a.version), fast=fast,
                                  arms_blind=tuple(a.arms.split(",")), arms_full=tuple(x for x in a.arms.split(",") if x != "O"),
                                  dump=dump if dump_dir is not None else None)
        except IO.DiskStop:
            print(f"DISK STOP: last finished field {last}; nothing is reported", file=sys.stderr)
            raise
        finally:
            done_field(store, dest)
        if dump_dir is not None:
            (dump_dir / f"{field_tag(key)}.done").write_text(",".join(sorted(saved)) + "\n")
        cp.parent.mkdir(parents=True, exist_ok=True)
        sidecar_path(cp).parent.mkdir(parents=True, exist_ok=True)
        sidecar_path(cp).write_text(json.dumps({**tool, "finished_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}, indent=1) + "\n")  # before the field file: no field file without it
        cp.write_text(json.dumps({"set": SET_LABEL[key[0]], "field": key[1], "version": a.version, "preprocess_tree": ident["preprocess_tree"] if ident else cv[key]["preprocess_tree_at_parent"], **mode,
                                  "blind": acc_json(res["blind"]), "full": acc_json(res["full"]), "cross": acc_json(res["cross"]),
                                  "recorder": res["recorder"], "info": res["info"]}, default=str))
        last = key
    print("all fields cached:", len(keys))
    return 0


def select_fields(blobs: dict, only: str | None) -> list:
    """All fields (sorted), or those named in ``only``: ``controls`` (the ten control fields) or a comma list of tags (``A__gc_m13``)."""
    keys = sorted(blobs)
    if not only:
        return keys
    if only == "controls":
        return control_list(blobs)
    tags = [t for t in only.split(",") if t]
    by_tag = {field_tag(k): k for k in keys}
    bad = [t for t in tags if t not in by_tag]
    if bad:
        raise L.ReconError(f"--only: unknown field tags {bad[:3]}")
    return [by_tag[t] for t in sorted(set(tags))]


# -------------------------------------------------------------------------------------------------------------- tables
def load_cache(cache: Path, version: str, blobs: dict) -> list:
    """Every field's record, or an error: a table is written for all 400 fields only."""
    recs, missing = [], []
    for key in sorted(blobs):
        p = cache_path(cache, version, key)
        if not p.exists():
            missing.append(key)
        else:
            recs.append(json.loads(p.read_text()))
    if missing:
        raise L.ReconError(f"incomplete: {len(blobs) - len(missing)} of {len(blobs)} fields are cached; no table is written (first missing: {missing[0]})")
    modes = {(r.get("arms"), r.get("fast")) for r in recs}
    if len(modes) != 1:
        raise L.ReconError(f"the cache mixes runs made with different arms or paths: {sorted(map(str, modes))}; no table is written")
    return recs


def merge_cells(recs: list) -> dict:
    cells = {}
    for r in recs:
        for kind in ("blind", "full"):
            cells.setdefault((r["set"], kind), F.Acc()).merge(acc_from(r[kind]))
        cells.setdefault((r["set"], "cross"), F.Acc()).merge(acc_from(r["cross"]))
    return cells


def long_rows(version: str, cells: dict) -> list:
    rows = []
    for (s, kind), acc in sorted(cells.items()):
        for k, v in sorted(acc.c.items()):
            rows.append({"version": version, "set": s, "kind": kind, "key": k, "value": v, "agg": "sum"})
        for k, v in sorted(acc.m.items()):
            rows.append({"version": version, "set": s, "kind": kind, "key": k, "value": v, "agg": "max"})
    return rows


def word_rows(version: str, cells: dict) -> list:
    rows = []
    for (s, kind), acc in sorted(cells.items()):
        if kind not in ("blind", "full"):
            continue
        w = F.words(dict(acc.c), era=(version == "era"), blind=(kind == "blind"))
        rows.append({"version": version, "set": s, "kind": kind, "n_rows": acc.c.get("n_rows", 0), **w})
    return rows


def load_tool_records(cache: Path, version: str, recs: list, assume: str | None) -> dict:
    """``{tag: {commit, dirty, source}}``: which tool code computed each field, from the sidecar written next to the field file.  A field without a sidecar (made by a
    run that did not write one) is given ``assume`` and marked ``assumed``; without ``assume`` the aggregate refuses."""
    out, missing = {}, []
    for r in recs:
        tag = f"{r['set']}__{r['field']}"
        sp = Path(cache) / version / SIDECAR_DIR / f"{tag}.json"
        if sp.exists():
            d = json.loads(sp.read_text())
            out[tag] = {"commit": d["commit"], "dirty": d["dirty"], "source": "recorded"}
        else:
            missing.append(tag)
    if missing:
        if not assume:
            raise L.ReconError(f"{len(missing)} fields have no record of the tool code that computed them (first: {missing[0]}); no table is written (--unrecorded-tool-commit)")
        if not re.fullmatch(r"[0-9a-f]{40}", assume):
            raise L.ReconError("--unrecorded-tool-commit must be a full 40-hex commit id")
        for tag in missing:
            out[tag] = {"commit": assume, "dirty": None, "source": "assumed"}
    return out


def field_rows(version: str, recs: list, tools: dict | None = None) -> list:
    rows = []
    for r in recs:
        tl = (tools or {}).get(f"{r['set']}__{r['field']}", {})
        for kind in ("blind", "full"):
            c = r[kind]["c"]
            if not c.get("n_rows"):
                continue
            rows.append({"version": version, "set": r["set"], "field": r["field"], "preprocess_tree": r["preprocess_tree"][:12], "kind": kind,
                         "n_rows": c.get("n_rows", 0), "n_unpaired": c.get("n_unpaired", 0),
                         "s1_same_rows": c.get("arm.N.s1.same_rows", 0), "s2_same_rows": c.get("arm.N.s2.same_rows", 0),
                         "s3_same_rows": c.get("arm.N.s3.same_rows", 0), "tool_commit": (tl.get("commit") or "")[:12], "tool_commit_source": tl.get("source", ""),
                         "tool_dirty": tl.get("dirty", "")})
    return rows


def recorder_rows(version: str, recs: list, stored_cols: set, static_names: set) -> list:
    """Columns the code asked the table for at run time (names only): count, number of fields, stored in objects_blind?, in the static list?"""
    tot, nf = {}, {}
    for r in recs:
        seen = set()
        for name, kind, present, cnt in r["recorder"]:
            tot[(name, kind, present)] = tot.get((name, kind, present), 0) + cnt
            seen.add((name, kind, present))
        for k in seen:
            nf[k] = nf.get(k, 0) + 1
    rows = []
    for (name, kind, present), cnt in sorted(tot.items()):
        rows.append({"version": version, "column": name, "access": kind, "present_in_table": present, "count": cnt, "n_fields": nf[(name, kind, present)],
                     "stored_in_objects_blind": name in stored_cols, "in_static_list": name in static_names})
    return rows


def write_csv(path: Path, rows: list):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    cols = list(rows[0].keys()) if rows else ["empty"]
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)


def stored_columns(columns_by_kind: Path) -> set:
    return {r["column"] for r in csv.DictReader(open(columns_by_kind)) if r["kind"] == "objects_blind" and int(r["n_fields_with_column"]) > 0}


def static_names(path: Path) -> set:
    return {r["column_or_f_string"] for r in csv.DictReader(open(path))}


def density_copy_sets(recs: list) -> list:
    """The distinct lists of ``qso_options`` copies the density injection found (era: one list of 3; the current code is whatever it is)."""
    out = set()
    for r in recs:
        for kind in ("blind", "full"):
            ri = r["info"].get(kind, {}).get("run_info", {})
            for arm in ri.values():
                d = arm.get("stored", {}).get("density")
                if d:
                    out.add(tuple(d["copies"]))
    return sorted(list(t) for t in out)


def cmd_aggregate(a):
    blobs = IO.read_input_blobs(a.input_blobs)
    t0 = RI.start()
    recs = load_cache(a.cache, a.version, blobs)  # raises when a field is missing
    ident = None
    if a.version == "now":  # the code that was run is written down once per cache; every field must carry its tree
        ipath = Path(a.cache) / a.version / "code_identity.json"
        if not ipath.exists():
            raise L.ReconError(f"{ipath} is missing: this cache was not made by a run that proved its code; no table is written")
        ident = json.loads(ipath.read_text())
        wrong = sorted({r["preprocess_tree"] for r in recs} - {ident["preprocess_tree"]})
        if wrong:
            raise L.ReconError(f"fields were run on other code trees than {ident['preprocess_tree']}: {wrong}; no table is written")
    tools = load_tool_records(a.cache, a.version, recs, a.unrecorded_tool_commit)
    cells = merge_cells(recs)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    write_csv(out / f"cells_{a.version}.csv", long_rows(a.version, cells))
    write_csv(out / f"words_{a.version}.csv", word_rows(a.version, cells))
    write_csv(out / f"fields_{a.version}.csv", field_rows(a.version, recs, tools))
    if a.columns_by_kind and a.static_columns:
        write_csv(out / f"recorder_{a.version}.csv", recorder_rows(a.version, recs, stored_columns(a.columns_by_kind), static_names(a.static_columns)))
    ctrl = Path(a.cache) / a.version / "control.csv"
    if ctrl.exists():
        shutil.copy(ctrl, out / f"control_{a.version}.csv")
    extra = {"version": a.version, "n_fields": len(recs), "arms": recs[0]["arms"], "speed_path": recs[0]["fast"], "preprocess_trees": sorted({r["preprocess_tree"] for r in recs}),
             "density_copies": density_copy_sets(recs), "n_density_copy_sets": len(density_copy_sets(recs))}
    counts = {}
    for t in tools.values():
        counts[t["commit"]] = counts.get(t["commit"], 0) + 1
    extra["tool_commit_counts"] = counts  # {commit of the tool code: number of fields it computed}
    extra["tool_commit_by_field"] = {tag: t["commit"] for tag, t in sorted(tools.items())}
    extra["tool_commit_assumed_fields"] = sorted(tag for tag, t in tools.items() if t["source"] == "assumed")  # no sidecar: --unrecorded-tool-commit was given for these
    extra["tool_dirty_fields"] = sorted(tag for tag, t in tools.items() if t["dirty"])  # computed by tool files that differed from their commit
    if ident:
        extra["code_commit"], extra["code_preprocess_tree"] = ident["commit"], ident["preprocess_tree"]
    RI.write(out, inputs=[a.input_blobs], t0=t0, note=f"reconstruction test tables ({a.version})", extra=extra)
    print("written:", out)
    return 0


def sha256_file(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def cmd_compare_cache(a):
    """Are the field files of two caches the same bytes (the check after a change of the tool: fields that were computed before it must come out the same)?  Compares
    ``<field>.json`` of the chosen fields and, when both caches have them, ``control.csv`` and ``speed_path_ok.txt``.  Exit 0 only when every compared file is the same."""
    t0 = RI.start()
    blobs = IO.read_input_blobs(a.input_blobs)
    pairs = [(field_tag(k), cache_path(a.old_cache, a.version, k), cache_path(a.new_cache, a.version, k)) for k in select_fields(blobs, a.only)]
    for name in ("control.csv", "speed_path_ok.txt"):
        po, pn = Path(a.old_cache) / a.version / name, Path(a.new_cache) / a.version / name
        if po.exists() and pn.exists():
            pairs.append((name, po, pn))
    rows = []
    for name, po, pn in pairs:
        have = (po.exists(), pn.exists())
        so, sn = (sha256_file(po) if have[0] else ""), (sha256_file(pn) if have[1] else "")
        rows.append({"version": a.version, "file": name, "old_exists": have[0], "new_exists": have[1], "sha256_old": so, "sha256_new": sn, "same": bool(have[0] and have[1] and so == sn)})
    n_same = sum(r["same"] for r in rows)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    write_csv(out / f"cache_compare_{a.version}.csv", rows)
    RI.write(out, inputs=[a.input_blobs], t0=t0, note=f"byte comparison of the field files of two caches ({a.version})",
             extra={"version": a.version, "n_compared": len(rows), "n_same": n_same, "only": a.only or "all"})
    print(f"same bytes: {n_same} of {len(rows)} files compared ({a.version})")
    return 0 if n_same == len(rows) else 2


def cmd_compare_env(a):
    """D3: the step-1 P of arm N of the same code in two environments, bit by bit, per set and evidence kind.  Both dumps must hold all fields."""
    t0 = RI.start()
    blobs = IO.read_input_blobs(a.input_blobs)
    keys = sorted(blobs)
    dirs = [Path(a.dump_a) / a.version, Path(a.dump_b) / a.version]
    envs = []
    for d in dirs:
        if not (d / "env.json").exists():
            raise L.ReconError(f"{d}: no env.json")
        envs.append(json.loads((d / "env.json").read_text()))
        missing = [k for k in keys if not (d / f"{field_tag(k)}.done").exists()]
        if missing:
            raise L.ReconError(f"incomplete: {len(keys) - len(missing)} of {len(keys)} fields are dumped in {d}; no table is written (first missing: {missing[0]})")
    cells = {}
    for key in keys:
        kinds = [(d / f"{field_tag(key)}.done").read_text().strip() for d in dirs]
        if kinds[0] != kinds[1]:
            raise L.ReconError(f"field {key}: the two dumps hold different evidence kinds ({kinds[0]!r} vs {kinds[1]!r})")
        for kind in [k for k in kinds[0].split(",") if k]:
            x, y = (np.load(d / f"{field_tag(key)}__{kind}.npy") for d in dirs)
            if x.shape != y.shape:
                raise L.ReconError(f"field {key} {kind}: shapes {x.shape} vs {y.shape}")
            acc = cells.setdefault((SET_LABEL[key[0]], kind), F.Acc())
            F.float_stage(acc, "env", x, y, np.ones(len(x), bool))
            acc.add("fields", 1)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    write_csv(out / f"env_compare_{a.version}.csv", long_rows(a.version, cells))
    RI.write(out, inputs=[a.input_blobs], t0=t0, note=f"D3: step-1 P of the same code in two environments ({a.version})",
             extra={"version": a.version, "env_a": envs[0], "env_b": envs[1], "same_environment": envs[0] == envs[1], "n_fields": len(keys)})
    print("written:", out)
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    ce = sub.add_parser("compare-env")
    ce.add_argument("--version", required=True, choices=("era", "now"))
    ce.add_argument("--dump-a", type=Path, required=True)
    ce.add_argument("--dump-b", type=Path, required=True)
    ce.add_argument("--input-blobs", type=Path, required=True)
    ce.add_argument("--out", type=Path, required=True)
    cc = sub.add_parser("compare-cache")
    cc.add_argument("--version", required=True, choices=("era", "now"))
    cc.add_argument("--old-cache", type=Path, required=True)
    cc.add_argument("--new-cache", type=Path, required=True)
    cc.add_argument("--input-blobs", type=Path, required=True)
    cc.add_argument("--only", help="controls, or a comma list of field tags (A__gc_m13); default: all fields")
    cc.add_argument("--out", type=Path, required=True)
    for name in ("controls", "fields", "aggregate"):
        s = sub.add_parser(name)
        s.add_argument("--version", required=True, choices=("era", "now"))
        s.add_argument("--cache", type=Path, required=True)
        s.add_argument("--input-blobs", type=Path, required=True)
        if name != "aggregate":
            s.add_argument("--pre-dir", type=Path, required=True)
            s.add_argument("--git-dir", type=Path, required=True)
            s.add_argument("--scratch", type=Path, required=True)
            s.add_argument("--now-commit", help="--version now: full id of the commit whose v2/Preprocess is --pre-dir (origin/main at the time of the run)")
            s.add_argument("--repo", type=Path, default=HERE, help="a path inside the git repository that has --now-commit (default: the repository of this tool)")
        if name == "fields":
            s.add_argument("--code-versions", type=Path, required=True)
            s.add_argument("--full-path", action="store_true", help="whole-table path for every field (slow; the fallback when the controls differ)")
            s.add_argument("--arms", default="N,S3,S2,O")
            s.add_argument("--only", help="controls (the ten control fields) or a comma list of field tags (A__gc_m13); use a new cache directory, then compare-cache")
            s.add_argument("--dump-p", type=Path, help="D3: keep the step-1 P of arm N per field here (needs an empty cache; compare two environments with compare-env)")
        if name == "aggregate":
            s.add_argument("--out", type=Path, required=True)
            s.add_argument("--columns-by-kind", type=Path)
            s.add_argument("--static-columns", type=Path)
            s.add_argument("--unrecorded-tool-commit", help="full commit id of the tool code that computed the fields that have no <field>.tool.json (written down as assumed)")
    a = p.parse_args(argv)
    return {"controls": cmd_controls, "fields": cmd_fields, "aggregate": cmd_aggregate, "compare-env": cmd_compare_env, "compare-cache": cmd_compare_cache}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
