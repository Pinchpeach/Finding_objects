#!/usr/bin/env python3
"""Post-hoc gate decomposition, step 1 (PREREG_POSTHOC_GATES_2026-12-11.md sections 1-3): regenerate the label of ONE arm from a clean checkout of the commit the arm was run at,
keep the stage-5 table of the ``fusion`` run in a scratch folder, and check that the label file has the SHA-256 of the stored one.

    env -i PATH=... HOME=... PYTHONDONTWRITEBYTECODE=1 unshare -n python3 -B posthoc_regen.py --arm C10_F1 --worktree WT --out SCRATCH/C10_F1

What runs: the unmodified ``make_our_label.main`` of the checkout (``--models fusion gbm --prereg-commit <the arm's lock>``, the command of the arm runs), in this process.  The only
difference to the arm run is that ``make_our_label.BENCH`` points to a scratch folder holding ``posthoc_capture_shim.py`` under the name ``evaluate_rule_baseline.py``: the child process
``run_model`` starts is the shim, which imports the real script of the checkout, calls its ``main()`` and copies the stage-5 output of the ``fusion`` run.  No file of the checkout is
changed (checked: ``git status`` is clean before and after).  The label SHA-256 equal to the stored one is what shows that the shim changed nothing; when it is not equal the run stops
with exit code 3 and says so (no table is analysed).

Guards, each a test: a network namespace without interface (the arm runs were made the same way), no ``V2_*`` variable in the environment (``V2_WISE_FILL`` is set here for the two C10
arms, as ``c10_run_arms.child_env`` does), the checkout is at the commit of the arm and clean, no output inside the checkout, the C13 tables are the six of the lock (stored: D, rebuilt:
U) and ``upper_limit_rows.csv`` has the pinned SHA-256.  Nothing is read from the ``test`` split (``make_our_label`` cuts the train rows; its guards run unchanged).
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
SHIM = HERE / "posthoc_capture_shim.py"
STAGE5_CAPTURE = "likelihood_fusion.csv.gz"

# The four arms.  ``expected`` = the SHA-256 in the stored ``our_label.sha256`` of the arm (a test compares the constants with those files and with the run records).
ARMS = {
    "C10_D": dict(commit="efc3bd47044b9613035eae0ac4457e784fb376f7", prereg="d9c3da00a04bde9ebf5b162729cce35668b90c29", wise_fill="D", variant=False,
                  expected="e9ede0e215386833ff8afcedc385dce4919a71815d59e29f36a40ba51a44b32c",
                  stored="v2/benchmark/lowlat_qso/c10_forced_wise/results_2026-12-11_c10_arms/arms/arm_D/our_label.sha256"),
    "C10_F1": dict(commit="efc3bd47044b9613035eae0ac4457e784fb376f7", prereg="d9c3da00a04bde9ebf5b162729cce35668b90c29", wise_fill="F1", variant=False,
                   expected="6f65747caea72cd51c1d27aef448caeb8612b91b147270d2b34797e2a8f50934",
                   stored="v2/benchmark/lowlat_qso/c10_forced_wise/results_2026-12-11_c10_arms/arms/arm_F1/our_label.sha256"),
    "C13_D": dict(commit="e0ca87a2d5137fc871fedfd536c4934cd52c038f", prereg="047ab7519bcbd863135b0d055198d4700b0562d2", wise_fill=None, variant=False,
                  expected="e9ede0e215386833ff8afcedc385dce4919a71815d59e29f36a40ba51a44b32c",
                  stored="v2/benchmark/lowlat_qso/c13_upper_limits/results_2026-12-11/arms/arm_D/our_label.sha256"),
    "C13_U": dict(commit="e0ca87a2d5137fc871fedfd536c4934cd52c038f", prereg="047ab7519bcbd863135b0d055198d4700b0562d2", wise_fill=None, variant=True,
                  expected="4f5fb4477bf1dc24bb6620666a51629478f4e0ec4379728b8544ecda8cb18e7a",
                  stored="v2/benchmark/lowlat_qso/c13_upper_limits/results_2026-12-11/arms/arm_U/our_label.sha256"),
}
WISE_FILL_ENV = "V2_WISE_FILL"
EXIT_SHA_DIFFERS = 3


class RegenStopped(RuntimeError):
    """A condition of the criteria document stopped the run (the message says which)."""


def sha256_file(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def network_interfaces(read=None) -> list[str]:
    """The interfaces of the network namespace this process is in, without the loopback (``/proc/self/net/dev``, not ``/sys/class/net``: the latter shows the host's)."""
    text = (read or (lambda: Path("/proc/self/net/dev").read_text()))()
    names = [ln.split(":", 1)[0].strip() for ln in text.splitlines()[2:] if ":" in ln]
    return [n for n in names if n and n != "lo"]


def require_isolated_network(read=None) -> None:
    found = network_interfaces(read)
    if found:
        raise RegenStopped(f"the process can reach a network (interfaces {found}); run it under `unshare -n`")


def require_clean_v2_env(environ=None) -> None:
    bad = sorted(k for k in (os.environ if environ is None else environ) if k.startswith("V2_"))
    if bad:
        raise RegenStopped(f"the environment has V2_* variables {bad}: the arm runs dropped them; start with `env -i`")


def _git(repo: Path, *args: str) -> str:
    r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)
    if r.returncode:
        raise RegenStopped(f"git {' '.join(args)} failed in {repo}: {r.stderr.strip()[:200]}")
    return r.stdout


def check_worktree(worktree: Path, commit: str) -> dict:
    """The checkout is at ``commit`` (full hash) and has no change, tracked or not."""
    head = _git(worktree, "rev-parse", "HEAD").strip()
    if head != commit:
        raise RegenStopped(f"{worktree} is at {head}, the arm was run at {commit}")
    dirty = _git(worktree, "status", "--porcelain").strip()
    if dirty:
        raise RegenStopped(f"{worktree} is not clean: {dirty.splitlines()[0]}")
    return {"head": head, "clean": True}


def ensure_outside(out: Path, worktree: Path) -> None:
    o, w = Path(out).resolve(), Path(worktree).resolve()
    if o == w or w in o.parents:
        raise RegenStopped(f"--out {o} is inside the checkout {w}: the checkout must stay clean")


def load_module(name: str, path: Path):
    """``path`` imported as ``name`` (this file's own search path is not used: the code of the checkout under test is what runs)."""
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def prepare_shim(shim_dir: Path, real_bench: Path, capture_dir: Path) -> Path:
    """The scratch folder ``make_our_label.BENCH`` is pointed to: the shim under the name the real script has, and the configuration it reads."""
    shim_dir.mkdir(parents=True, exist_ok=True)
    (shim_dir / "evaluate_rule_baseline.py").write_bytes(SHIM.read_bytes())
    (shim_dir / "capture_config.json").write_text(json.dumps({"real_bench": str(real_bench), "capture_dir": str(capture_dir), "capture_models": ["fusion"]}, indent=1) + "\n")
    return shim_dir


def run_arm(arm: str, worktree: Path, out: Path, truth: Path | None = None, manifest: Path | None = None, load=load_module, run_main=None) -> dict:
    """Regenerate the label of ``arm``.  ``load`` and ``run_main`` are for the tests (a fake ``make_our_label`` and a fake run)."""
    spec = ARMS[arm]
    worktree, out = Path(worktree).resolve(), Path(out).resolve()
    ensure_outside(out, worktree)
    summary = dict(arm=arm, commit=spec["commit"], prereg=spec["prereg"], wise_fill=spec["wise_fill"], expected_sha256=spec["expected"], status="running")
    summary["worktree_before"] = check_worktree(worktree, spec["commit"])
    bench = worktree / "v2" / "benchmark"
    truth = Path(truth) if truth else bench / "sdss_sky" / "truth.csv"
    manifest = Path(manifest) if manifest else bench / "sdss_sky" / "manifest.csv"
    root = bench / "sdss_sky" / "catalog_features"
    out.mkdir(parents=True, exist_ok=True)
    M = load("make_our_label", bench / "lowlat_qso" / "make_our_label.py")
    if spec["variant"] or arm.startswith("C13"):
        C13 = bench / "lowlat_qso" / "c13_upper_limits"
        sys.path.insert(0, str(C13))
        T = load("c13_make_upper_limit_table", C13 / "c13_make_upper_limit_table.py")
        R = load("c13_run_arms", C13 / "c13_run_arms.py")
        summary["tables_source"] = R.check_tables(root, 0)
        if spec["variant"]:
            variant_dir = out / "variant"
            info = T.run(root, variant_dir)
            root = variant_dir / "catalog_features"
            summary["tables_variant"] = R.check_tables(root, 1)
            rows_sha = sha256_file(variant_dir / "upper_limit_rows.csv")
            if rows_sha != R.UPPER_LIMIT_ROWS_SHA256:
                raise RegenStopped(f"upper_limit_rows.csv has SHA-256 {rows_sha}, the lock pins {R.UPPER_LIMIT_ROWS_SHA256}")
            summary["upper_limit_rows_sha256"] = rows_sha
            summary["rows_written"] = (info or {}).get("rows_written")
    label_dir, capture_dir = out / "label", out / "captured"
    shim_dir = prepare_shim(Path(tempfile.mkdtemp(prefix="shim_", dir=out)), bench, capture_dir)
    argv = ["make_our_label.py", "--truth", str(truth), "--catalog-root", str(root), "--manifest", str(manifest), "--models", "fusion", "gbm", "--prereg-commit", spec["prereg"],
            "--out", str(label_dir)]
    saved_argv, saved_bench, saved_env = sys.argv, M.BENCH, os.environ.get(WISE_FILL_ENV)
    t0 = time.monotonic()
    try:
        M.BENCH = shim_dir
        sys.argv = argv
        if spec["wise_fill"]:
            os.environ[WISE_FILL_ENV] = spec["wise_fill"]
        rc = (run_main or M.main)()
    finally:
        sys.argv, M.BENCH = saved_argv, saved_bench
        if saved_env is None:
            os.environ.pop(WISE_FILL_ENV, None)
        else:
            os.environ[WISE_FILL_ENV] = saved_env
    summary["wall_s"] = round(time.monotonic() - t0, 3)
    summary["make_our_label_rc"] = rc
    if rc:
        summary["status"] = "failed"
        raise RegenStopped(f"make_our_label.main returned {rc}")
    label = label_dir / "our_label.csv"
    got = sha256_file(label)
    summary.update(got_sha256=got, label_equals_stored=bool(got == spec["expected"]), label_rows=sum(1 for _ in open(label)) - 1)
    cap = capture_dir / STAGE5_CAPTURE
    summary["captured"] = {"path": str(cap), "bytes": cap.stat().st_size, "sha256": sha256_file(cap)} if cap.exists() else None
    summary["worktree_after"] = check_worktree(worktree, spec["commit"])
    shutil.rmtree(shim_dir, ignore_errors=True)
    summary["status"] = "complete" if summary["label_equals_stored"] and summary["captured"] else "stopped_sha" if not summary["label_equals_stored"] else "failed"
    return summary


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--arm", required=True, choices=sorted(ARMS))
    ap.add_argument("--worktree", type=Path, required=True, help="a clean checkout of the commit the arm was run at")
    ap.add_argument("--out", type=Path, required=True, help="scratch folder (outside the checkout; never committed)")
    ap.add_argument("--truth", type=Path, default=None)
    ap.add_argument("--manifest", type=Path, default=None)
    a = ap.parse_args(argv)
    require_isolated_network()
    require_clean_v2_env()
    if not sys.dont_write_bytecode:
        raise RegenStopped("start python with -B / PYTHONDONTWRITEBYTECODE=1: the checkout must stay clean")
    sky = a.worktree / "v2" / "benchmark" / "sdss_sky"
    a.truth, a.manifest = a.truth or sky / "truth.csv", a.manifest or sky / "manifest.csv"
    try:
        summary = run_arm(a.arm, a.worktree, a.out, a.truth, a.manifest)
    except RegenStopped as exc:
        print(f"STOPPED: {exc}", file=sys.stderr)
        return 2
    (a.out / f"regen_{a.arm}.json").write_text(json.dumps(summary, indent=1) + "\n")
    # The record of THIS tool is written with the run_info of the repository the tool lives in (its commit and ``dirty`` are the tool's), loaded under its own name: the checkout under test
    # has its own ``run_info`` module (imported by its make_our_label, which wrote its own run_info.json into ``label/``) and must not be replaced.
    RI = load_module("posthoc_run_info", HERE.parents[1] / "run_info.py")
    RI.write_args(a, ("truth", "manifest"), env={WISE_FILL_ENV: summary["wise_fill"]} if summary["wise_fill"] else {}, replace_env=True,
                  note=f"posthoc_regen {a.arm}: label regenerated from a clean checkout of {summary['commit']}; stage-5 table captured in scratch; label SHA-256 equals the stored one: {summary['label_equals_stored']}",
                  extra={k: summary.get(k) for k in ("commit", "prereg", "expected_sha256", "got_sha256", "label_equals_stored", "status")})
    print(json.dumps({k: summary.get(k) for k in ("arm", "status", "expected_sha256", "got_sha256", "label_equals_stored", "label_rows", "wall_s")}, indent=1))
    if not summary["label_equals_stored"]:
        print("the label regenerated from the checkout is not the stored one: stopped; no table of this arm is analysed", file=sys.stderr)
        return EXIT_SHA_DIFFERS
    return 0 if summary["status"] == "complete" else 1


if __name__ == "__main__":
    raise SystemExit(main())
