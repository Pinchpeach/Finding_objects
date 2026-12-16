#!/usr/bin/env python3
"""C13 (AllWISE upper limits as missing values), value stage, arm runner: ``PREREG_C13_LOCK_2026-12-11.md`` section 4.1 / 4.4 / 4.8 as a script.  Offline: it starts ``make_our_label.py`` and nothing else.

    unshare -n python c13_run_arms.py --truth sdss_sky/truth.csv --manifest sdss_sky/manifest.csv --catalog-root sdss_sky/catalog_features --prereg-commit 047ab75... --out SCRATCH

Order (lock 4.8 step 3): the six stored tables are checked against their SHA-256 -> the variant tables of arm U are made with the table tool and checked (six SHA-256, ``upper_limit_rows.csv``)
-> **D** -> **H2** -> **U**.  H2 = the D label is byte-identical to the stored M2 label L (SHA-256 ``e9ede0e2...``, 5,848 / 5,848 rows).  If H2 fails the runner stops and U is NOT run ("환경부터 맞춘다").
There is no D2: the lock asks for D and U once each (section 4.1) and states H1 for the pair (D, U).

Design (why this shape):

* ``make_our_label.py`` is called as it is (M2-locked; its SHA-256 is recorded).  Arm U differs from arm D by the INPUT TABLE only (the lock's rejected alternative was a stage-3 switch), so the child
  gets the same command and the same environment twice and only ``--catalog-root`` changes.  No arm variable exists in this tool.
* Every inherited ``V2_*`` variable is dropped from the child's environment (the names are recorded): both arms are made with the defaults of the checkout.
* The runner REFUSES to start outside a network namespace without interfaces (``unshare -n``): lock 4.1 makes H3 ("0 requests") an execution fact, and an unprotected D that reproduces L would not
  show that the pipeline needs no network.  The check reads ``/proc/self/net/dev`` (only ``lo`` allowed; NOT ``/sys/class/net``, which lists the namespace of the sysfs mount and still shows the outer interfaces inside ``unshare -n``); it is a refusal, not a recommendation.
* The variant tables are made BY THIS RUN (the table tool's ``run``, in a folder of ``--out``), not taken from a folder somebody made earlier: the run then owns its input, and the six SHA-256 of both
  folders and the SHA-256 of ``upper_limit_rows.csv`` are compared with the values the lock pinned (constants below; a test compares the constants with the lock document and with the real stored
  tables).  A table that differs stops the run before any label exists.
* The code state is checked three ways before the first label: ``make_our_label.require_lock`` (the lock commit is an ancestor of HEAD, ``v2/`` clean), the blobs of the seventeen files of the lock's section 1 (``git hash-object`` of the working file), and the diff
  ``git diff --name-only <lock> HEAD -- v2 pyproject.toml ':!v2/Preprocess/tests'`` which may list only the value-stage tools, documents and result folders (lock 4.1, last bullet); the list is recorded whole.
* ``run_arms`` takes the thing that starts the child as an argument (``runner``).  The real one is ``subprocess.run``; the tests give a fake that writes label files, so no test runs the pipeline, and the real
  runner is exercised on a stand-in script under a socket guard.  This tool imports no network library and has no way to send a request.
* The tool is self-contained: it does not import the C10 runner.  The C10 files are not in the C13 lock's blob table, so an import would be a dependency that the lock does not pin; the three small functions
  copied here (SHA-256, the H2 comparison, the child runner) are the C10 ones.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
LOWLAT = HERE.parent
BENCH = LOWLAT.parent
V2 = BENCH.parent
REPO = V2.parent
for _p in (BENCH, LOWLAT, HERE):
    sys.path.insert(0, str(_p))
import c13_make_upper_limit_table as T  # noqa: E402
import make_our_label as M  # noqa: E402
import run_info as RI  # noqa: E402

MAKE_LABEL = LOWLAT / "make_our_label.py"
STORED_LABEL = LOWLAT / "results_2026-12-08_m2_label" / "our_label.csv"
L_SHA256 = "e9ede0e215386833ff8afcedc385dce4919a71815d59e29f36a40ba51a44b32c"  # lock 4.4 (H2)
LOCK_COMMIT = "047ab7519bcbd863135b0d055198d4700b0562d2"  # lock 2nd edition: the evaluation session fixed it as ``--prereg-commit`` (2026-12-11)
MODELS = ("fusion", "gbm")  # the M2 command: --models fusion gbm
ORDER = ("D", "U")
UPPER_LIMIT_ROWS_SHA256 = "4abc3da79a1f023d34a0fc2b128d199cc3eeecd354f80503dd3aba99c1034625"  # lock 4.7: variant_table_record/upper_limit_rows.csv (293 rows)
TABLE_HASHES = {  # lock 3.1: table -> (SHA-256 of the stored table = folder D, SHA-256 in the variant folder = folder U)
    "allwise_trd.csv.gz": ("651847a929f00b2b9fb7fb1598daf6228a2137152cbf60164f7b8e26035007bd", "fe1af52eb0ff1c05fd326f0e7732ecac702799f4c70f1624ff25f75fe4159580"),
    "desi_legacy_trd.csv.gz": ("b4bc20d044bff40d36431d0aaf03558a993e6729da2329ff5c1aa5098f23e257",) * 2,
    "gaia_dr3_trd.csv.gz": ("94427f63c0b77049792fabb4763137cd8c519c52321d05cb3cefe6932496f29b",) * 2,
    "galex_trd.csv.gz": ("3cc54973080ff17d6b6471bd31b35396112504ed4e53f605f125d95c4d6508cd",) * 2,
    "panstarrs1_trd.csv.gz": ("4a35095b7e2e3c7053dfd066e8a8ff27a97e6d2a92837e26d9108a083936b939",) * 2,
    "twomass_trd.csv.gz": ("57547d0b2879db33a42a07dba2181cb696a8879752e10dd03c9d6668ab1f54a8",) * 2,
}
PINNED_BLOBS = {  # lock section 1: path (from the repository root) -> git blob prefix
    "v2/benchmark/lowlat_qso/c13_upper_limits/DEFINITION_C13_UPPER_LIMITS_2026-12-10.md": "668a79dc",
    "v2/benchmark/lowlat_qso/c13_upper_limits/c13_make_upper_limit_table.py": "b97a3a52",
    "v2/benchmark/lowlat_qso/c13_upper_limits/c13_count_upper_limits.py": "86dfdcd3",
    "v2/Preprocess/tests/test_c13_make_upper_limit_table.py": "8036d220",
    "v2/Preprocess/tests/test_c13_count_upper_limits.py": "62211af7",
    "v2/benchmark/lowlat_qso/our_side_experiments.py": "786a05c1",
    "v2/benchmark/lowlat_qso/c10_forced_wise/c10_counts_before_values.py": "aaec3428",
    "v2/benchmark/run_info.py": "60afec5a",
    "v2/benchmark/lowlat_qso/make_our_label.py": "eb3be6d2",
    "v2/benchmark/evaluate_rule_baseline.py": "0b08537b",
    "v2/Preprocess/03_extract_features.py": "d589b5f5",
    "v2/Preprocess/wise_fill.py": "d9c6191e",
    "v2/Preprocess/04_build_evidence.py": "d0261467",
    "v2/Preprocess/coarse_gbm.py": "b51fff5f",
    "v2/Preprocess/sparse_priors.py": "f945af2e",
    "v2/Preprocess/qso_options.py": "0d3bfb1e",
    "v2/benchmark/lowlat_qso/score_m2.py": "d0dfa076",
}
C13 = "v2/benchmark/lowlat_qso/c13_upper_limits"
ALLOWED_AFTER_LOCK = tuple(re.compile(p) for p in (  # lock 4.1, last bullet: the value-stage tools, documents and result folders only
    rf"^{C13}/(c13_run_arms|c13_score_arms)\.py$",
    rf"^{C13}/PREREG_C13_LOCK_ADDENDUM[^/]*\.md$",
    rf"^{C13}/results_[^/]+/.+$",
    r"^v2/WORK_REPORT_[^/]*\.md$",
    r"^v2/benchmark/lowlat_qso/c10_forced_wise/(results_[^/]+/.+|PREREG_C10_[^/]*\.md)$",
))


class RunStopped(RuntimeError):
    """A condition of the lock stopped the run (the message says which)."""


def file_sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


# ---- conditions checked before the first label --------------------------------------------------------------------------------------------------------------------------------------
PROC_NET_DEV = "/proc/self/net/dev"  # the interfaces of the network namespace of THIS process (``/sys/class/net`` shows the namespace of the sysfs MOUNT, which ``unshare -n`` does not change)


def _read_proc_net_dev() -> str:
    return Path(PROC_NET_DEV).read_text(encoding="utf-8")


def parse_net_dev(text: str) -> list[str]:
    """Interface names of a ``/proc/net/dev`` text, sorted.  The two header lines are checked, and a line that is not ``name: counters`` stops the run: a format that is not recognised is not read as "no interface"."""
    lines = text.splitlines()
    if len(lines) < 2 or not lines[0].lstrip().startswith("Inter-") or "face" not in lines[1]:
        raise RunStopped(f"{PROC_NET_DEV} has no recognised header (first lines {lines[:2]!r}): the network namespace cannot be checked")
    names = []
    for line in lines[2:]:
        if not line.strip():
            continue
        if ":" not in line:
            raise RunStopped(f"{PROC_NET_DEV} has a line that is not 'name: counters' ({line!r}): the network namespace cannot be checked")
        names.append(line.split(":", 1)[0].strip())
    return sorted(names)


def network_interfaces(read=None) -> list[str]:
    """The interface names of this process's network namespace (read from ``/proc/self/net/dev``; ``read`` is the thing that returns the text, for the tests of the parser)."""
    try:
        text = (read or _read_proc_net_dev)()
    except (OSError, UnicodeDecodeError) as exc:
        raise RunStopped(f"cannot read {PROC_NET_DEV} ({exc}): the network namespace cannot be checked") from exc
    return parse_net_dev(text)


def require_isolated_network(read=None) -> list[str]:
    """Lock 4.1: D and U run under ``unshare -n``.  Only the loop-back interface may exist; any other interface stops the run.  Returns the interface names (they are recorded)."""
    names = network_interfaces(read)
    extra = [n for n in names if n != "lo"]
    if extra:
        raise RunStopped(f"network interfaces {extra} exist: D and U run under `unshare -n` (lock 4.1), so that 'no request' is a fact of the run and not a declaration")
    return names


def check_pinned_blobs(blob_of=None) -> dict:
    """The blobs of the seventeen files of the lock's section 1 (``git hash-object`` of the working file) must be those of the lock; a different blob stops the run (the lock is corrected and made again)."""
    def default(rel: str) -> str:
        r = subprocess.run(["git", "-C", str(REPO), "hash-object", rel], capture_output=True, text=True)
        if r.returncode:
            raise RunStopped(f"git hash-object {rel}: {r.stderr.strip()}")
        return r.stdout.strip()

    got = {rel: (blob_of or default)(rel) for rel in PINNED_BLOBS}
    bad = {rel: (got[rel], want) for rel, want in PINNED_BLOBS.items() if not got[rel].startswith(want)}
    if bad:
        raise RunStopped(f"a pinned file is not the one of the lock (path: (blob, expected prefix)): {bad}; the value is not made, the lock is corrected and made again")
    return got


def changes_since_lock(lock: str, git_diff=None) -> list[str]:
    """``git diff --name-only <lock> HEAD -- v2 pyproject.toml ':!v2/Preprocess/tests'`` (the pathspec of the E7b sameness check plus the top-level ``pyproject.toml``): the files that differ from the locked state."""
    if git_diff is None:
        def git_diff(commit):
            r = subprocess.run(["git", "-C", str(REPO), "diff", "--name-only", commit, "HEAD", "--", "v2", "pyproject.toml", ":!v2/Preprocess/tests"], capture_output=True, text=True)
            if r.returncode:
                raise RunStopped(f"git diff {commit}: {r.stderr.strip()}")
            return r.stdout.splitlines()

    return sorted(p for p in git_diff(lock) if p)


def check_changes_since_lock(files: list[str]) -> list[str]:
    """Lock 4.1: the diff may list only the value-stage tools (``c13_run_arms.py``, ``c13_score_arms.py``), documents (``PREREG_C13_LOCK_ADDENDUM*.md``, ``WORK_REPORT_*.md``, the C10 addenda) and result folders.
    Anything else (the pipeline, ``make_our_label.py``, ``pyproject.toml``, a pinned file, the lock document itself) stops the run.  Returns the whole list for the record."""
    bad = [p for p in files if not any(rx.match(p) for rx in ALLOWED_AFTER_LOCK)]
    if bad:
        raise RunStopped(f"files differ from the lock commit that may not ({bad[:8]}{' ...' if len(bad) > 8 else ''}); the value is not made (lock 4.1)")
    return list(files)


def ensure_out_outside_repo(out: Path) -> None:
    out = Path(out).resolve()
    if out == V2 or V2 in out.parents:
        raise RunStopped(f"--out {out} is inside v2/: make_our_label needs a clean v2/ at the start of every arm, so the first arm's output would stop the second; use a folder outside the repository")


def check_tables(folder: Path, which: int, expected=None) -> dict:
    """The folder holds exactly the six tables and each has the SHA-256 of the lock (``which`` 0 = stored tables = arm D, 1 = variant tables = arm U).  Returns the hashes; a difference stops the run."""
    expected = TABLE_HASHES if expected is None else expected
    names = sorted(p.name for p in Path(folder).iterdir())
    if names != sorted(expected):
        raise RunStopped(f"{folder}: the files are {names}, the lock's six tables are {sorted(expected)}")
    got = {n: file_sha256(Path(folder) / n) for n in names}
    bad = {n: (got[n], expected[n][which]) for n in names if got[n] != expected[n][which]}
    if bad:
        raise RunStopped(f"{folder}: SHA-256 of {sorted(bad)} differs from the lock (section 3.1); no label is made.  (found, expected): {bad}")
    return got


# ---- H2 and the runs ---------------------------------------------------------------------------------------------------------------------------------------------------------------------
def h2_check(d_label: Path, stored_label: Path) -> dict:
    """H2: the D label equals the stored L: file SHA-256 and row by row (every column compared as text).  The stored file must itself be L."""
    stored_sha = file_sha256(stored_label)
    d_sha = file_sha256(d_label)
    a = pd.read_csv(d_label, dtype=str, keep_default_na=False).sort_values("benchmark_id").reset_index(drop=True)
    b = pd.read_csv(stored_label, dtype=str, keep_default_na=False).sort_values("benchmark_id").reset_index(drop=True)
    same_shape = a.shape == b.shape and list(a.columns) == list(b.columns) and a["benchmark_id"].tolist() == b["benchmark_id"].tolist()
    rows_equal = int((a == b).all(axis=1).sum()) if same_shape else 0
    return dict(sha256_equal=bool(d_sha == L_SHA256 and stored_sha == L_SHA256), d_sha256=d_sha, stored_sha256=stored_sha, expected_sha256=L_SHA256, rows_equal=rows_equal, rows_total=int(len(b)),
                passed=bool(d_sha == L_SHA256 and stored_sha == L_SHA256 and same_shape and rows_equal == len(b) and len(b) > 0))


def child_env(environ=None) -> tuple[dict, list[str]]:
    """The environment of one run: the caller's without any ``V2_*`` variable.  Returns it and the dropped names (the same for both arms)."""
    src = dict(os.environ if environ is None else environ)
    dropped = sorted(k for k in src if k.startswith("V2_"))
    return {k: v for k, v in src.items() if not k.startswith("V2_")}, dropped


def make_cmd(arm_dir: Path, truth: Path, manifest: Path, root: Path, prereg_commit: str) -> list[str]:
    """The command of lock 4.1 (the M2 label's command: --models fusion gbm, default switches); ``root`` is the only thing that differs between D and U."""
    return [sys.executable, "-B", str(MAKE_LABEL), "--truth", str(truth), "--catalog-root", str(root), "--manifest", str(manifest), "--models", *MODELS, "--prereg-commit", prereg_commit,
            "--out", str(arm_dir)]


def subprocess_runner(cmd: list[str], env: dict) -> tuple[int, str, str]:
    r = subprocess.run(cmd, env=env, capture_output=True, text=True)
    return r.returncode, r.stdout, r.stderr


def run_one(name: str, root: Path, out: Path, truth: Path, manifest: Path, prereg_commit: str, runner, clock) -> dict:
    arm_dir = out / f"arm_{name}"
    if arm_dir.exists():
        raise RunStopped(f"{arm_dir} exists: arms are never written into an earlier run's folder")
    env, dropped = child_env()
    t = clock()
    rc, so, se = runner(make_cmd(arm_dir, truth, manifest, root, prereg_commit), env)
    wall = clock() - t
    (out / "logs").mkdir(exist_ok=True)
    (out / "logs" / f"make_our_label_{name}.log").write_text(so + "\n--- stderr ---\n" + se)
    if rc:
        raise RunStopped(f"make_our_label.py ({name}) exited with {rc}; see {out / 'logs'}")
    label = arm_dir / "our_label.csv"
    if not label.exists():
        raise RunStopped(f"make_our_label.py ({name}) wrote no our_label.csv")
    sha = file_sha256(label)
    (arm_dir / "our_label.sha256").write_text(f"{sha}  our_label.csv\n")
    with open(label) as fh:
        rows = sum(1 for _ in fh) - 1  # header
    return dict(folder=arm_dir.name, catalog_root=str(root), v2_vars_dropped=dropped, wall_s=round(wall, 3), label_sha256=sha, label_rows=rows)


def run_arms(truth: Path, manifest: Path, root: Path, out: Path, prereg_commit: str, stored_label: Path = STORED_LABEL, runner=None, clock=time.monotonic, expected=None,
             expected_rows_sha256: str = UPPER_LIMIT_ROWS_SHA256, build_variant=None) -> dict:
    """The six stored tables -> the variant tables (made here) -> D -> H2 -> U.  Writes ``c13_arms_run.json`` after every step.  Returns the summary (``status``: complete / stopped_h2)."""
    runner = runner or subprocess_runner
    build_variant = build_variant or T.run
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    summary = dict(status="running", prereg_commit=prereg_commit, order=list(ORDER), arms={}, h2=None, stored_label=str(stored_label), make_our_label_sha256=file_sha256(MAKE_LABEL), tables=None)

    def save():
        (out / "c13_arms_run.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1) + "\n")

    save()
    try:
        source = check_tables(root, 0, expected)  # before anything is made: the input of D is the lock's
        variant_dir = out / "variant"
        info = build_variant(root, variant_dir)  # the table tool: H4 in memory and on disk, the six tables, upper_limit_rows.csv
        variant = check_tables(variant_dir / "catalog_features", 1, expected)
        rows_sha = file_sha256(variant_dir / "upper_limit_rows.csv")
        if rows_sha != expected_rows_sha256:
            raise RunStopped(f"upper_limit_rows.csv has SHA-256 {rows_sha}, the lock pins {expected_rows_sha256}; no label is made")
        summary["tables"] = dict(source_sha256=source, variant_sha256=variant, upper_limit_rows_sha256=rows_sha, rows_written=info.get("rows_written"))
        save()
        for name, arm_root in (("D", root), ("U", variant_dir / "catalog_features")):
            summary["arms"][name] = run_one(name, arm_root, out, truth, manifest, prereg_commit, runner, clock)
            if name == "D":
                summary["h2"] = h2_check(out / "arm_D" / "our_label.csv", stored_label)
                if not summary["h2"]["passed"]:
                    summary["status"] = "stopped_h2"  # U is not run (lock 4.4)
                    save()
                    return summary
            save()
    except Exception as exc:  # a run that did not finish is recorded as such (the scorer refuses anything but "complete")
        summary["status"], summary["error"] = "failed", str(exc)
        save()
        raise
    summary["status"] = "complete"
    save()
    return summary


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--truth", type=Path, required=True)
    ap.add_argument("--manifest", type=Path, required=True)
    ap.add_argument("--catalog-root", type=Path, required=True)
    ap.add_argument("--prereg-commit", required=True, help="the C13 lock commit (make_our_label checks it is an ancestor of HEAD and that v2/ is clean); only the 2nd edition is accepted")
    ap.add_argument("--stored-label", type=Path, default=STORED_LABEL, help="the stored M2 label L, for H2")
    ap.add_argument("--out", type=Path, required=True, help="a folder OUTSIDE v2/ (the arms' work area)")
    a = ap.parse_args(argv)
    t0 = RI.start()
    ensure_out_outside_repo(a.out)
    lock = M.require_lock(a.prereg_commit)
    if lock != LOCK_COMMIT:
        raise RunStopped(f"--prereg-commit is {lock}; the evaluation session fixed {LOCK_COMMIT} (lock 2nd edition) for C13")
    interfaces = require_isolated_network()
    blobs = check_pinned_blobs()
    diff = check_changes_since_lock(changes_since_lock(lock))
    summary = None
    try:
        summary = run_arms(a.truth, a.manifest, a.catalog_root, a.out, lock, a.stored_label)
    finally:
        done = summary is not None and summary["status"] == "complete"
        extra = {"prereg_commit": lock, "pinned_blobs": blobs, "make_our_label_sha256": file_sha256(MAKE_LABEL), "network_interfaces": interfaces, "files_differing_from_lock": diff}
        if summary:
            extra.update(label_sha256={k: v["label_sha256"] for k, v in summary["arms"].items()}, h2=summary["h2"], wall_s={k: v["wall_s"] for k, v in summary["arms"].items()}, status=summary["status"],
                         tables=summary["tables"], v2_vars_dropped={k: v["v2_vars_dropped"] for k, v in summary["arms"].items()})
        RI.write(a.out, inputs=[a.truth, a.manifest, a.catalog_root, a.stored_label], t0=t0, status="ok" if done else "failed", extra=extra,
                 note="C13 arm runner (PREREG_C13_LOCK_2026-12-11.md 4.1): variant tables, D, H2, U; each arm = make_our_label.py with the stored / variant table folder; no request")
    print(json.dumps({k: summary[k] for k in ("status", "h2")}, indent=1) if summary else "no summary")
    return 0 if summary["status"] == "complete" else 3


if __name__ == "__main__":
    raise SystemExit(main())
