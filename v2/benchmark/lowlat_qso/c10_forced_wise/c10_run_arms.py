#!/usr/bin/env python3
"""C10 (forced WISE fill), value stage, arm runner: ``PREREG_C10_LOCK_2026-12-10.md`` section 4.1 / 4.8 as a script.  Offline: it starts ``make_our_label.py`` and nothing else.

    python c10_run_arms.py --truth sdss_sky/truth.csv --manifest sdss_sky/manifest.csv --catalog-root sdss_sky/catalog_features --prereg-commit <lock> --out SCRATCH

Order (lock 4.8 and 4.4-6): D -> **H2** -> F1 -> F0 -> D again.  H2 = the D label is byte-identical to the stored M2 label L (SHA-256 ``e9ede0e2...``, 5,848 / 5,848 rows).  If H2 fails the
runner stops and F1 / F0 are NOT run (the environment is fixed first).  The second D only measures the run-to-run spread of the wall-clock time and that D is deterministic.

Design (why this shape):

* ``make_our_label.py`` is called as it is (M2-locked; its SHA-256 is recorded) with the arm in the environment ``V2_WISE_FILL``: the tool passes the environment on to the pipeline, so no tool had
  to change.  The arm is recorded as **the code read it** (``wise_fill.arm(child environment)``, normalised), not as the string given.
* Every inherited ``V2_*`` variable is dropped from the child's environment (the names are recorded): the three arms and L are then made with the defaults of the checkout and
  ``V2_WISE_FILL`` alone differs.  A stray shell variable would otherwise make H2 fail late or, worse, change the three arms alike.
* The runner refuses an ``--out`` inside ``v2/``: ``make_our_label`` requires ``v2/`` to be clean when it starts (the lock's "clean checkout" rule) and the first arm's output would make the second one
  refuse.  The scorer copies the finished arms into the repository's results folder.
* The two pipeline files the value depends on are checked against the blobs of the lock (section 1) before the first run; a different blob stops the run ("값을 만들지 않고 잠금을 고쳐 다시 잠근다").
* ``run_arms`` takes the thing that starts the child as an argument (``runner``).  The real runner is ``subprocess.run``; the tests give a fake that writes label files, so no test runs the pipeline,
  and the real runner is exercised on a stand-in script under a socket guard.  This tool imports no network library and has no way to send a request; the pipeline it starts is the benchmark path
  (stored tables only).
* The ``[wise_fill] arm=... filled=...`` line of each run log (both models) is parsed and stored; the scorer recomputes the fill with the pipeline's own function and compares (lock 4.1).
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
from ast import literal_eval
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
LOWLAT = HERE.parent
BENCH = LOWLAT.parent
V2 = BENCH.parent
PRE = V2 / "Preprocess"
sys.path.insert(0, str(BENCH))
sys.path.insert(0, str(LOWLAT))
sys.path.insert(0, str(HERE))
import c10_counts_before_values as C  # noqa: E402
import make_our_label as M  # noqa: E402
import run_info as RI  # noqa: E402

WF = C._load(PRE / "wise_fill.py", "v2_wise_fill_run")
MAKE_LABEL = LOWLAT / "make_our_label.py"
STORED_LABEL = LOWLAT / "results_2026-12-08_m2_label" / "our_label.csv"
L_SHA256 = "e9ede0e215386833ff8afcedc385dce4919a71815d59e29f36a40ba51a44b32c"  # lock 4.5 (H2)
MODELS = ("fusion", "gbm")  # the M2 command: --models fusion gbm
ORDER = ("D", "F1", "F0", "D2")  # runs; D2 is the arm D again (timing and determinism)
ARM_OF = {"D": "D", "F1": "F1", "F0": "F0", "D2": "D"}
PINNED_BLOBS = {"v2/Preprocess/wise_fill.py": "d9c6191e", "v2/Preprocess/03_extract_features.py": "d589b5f5"}  # lock section 1 (git blob prefixes)
FILL_LINE = re.compile(r"^\[wise_fill\] arm=(\S+) rows=(\d+) no_allwise_row=(\d+) filled=(\d+) reasons=(\{[^}]*\}) artifact_masked=(\d+) band_withheld=(\{[^}]*\})", re.M)


class RunStopped(RuntimeError):
    """A condition of the lock stopped the run (the message says which)."""


def file_sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def child_env(arm: str, environ=None) -> tuple[dict, list[str]]:
    """The environment of one run: the caller's without any ``V2_*`` variable, plus ``V2_WISE_FILL=<arm>``.  Returns it and the dropped names."""
    src = dict(os.environ if environ is None else environ)
    dropped = sorted(k for k in src if k.startswith("V2_"))
    env = {k: v for k, v in src.items() if not k.startswith("V2_")}
    env[WF.ENV] = arm
    return env, dropped


def parse_fill_lines(text: str) -> list[dict]:
    """Every ``[wise_fill]`` line of a run log as the report dict ``wise_fill.apply`` makes it (the default arm prints none)."""
    out = []
    for m in FILL_LINE.finditer(text):
        out.append(dict(arm=m.group(1), rows=int(m.group(2)), no_allwise_row=int(m.group(3)), filled=int(m.group(4)), reasons=literal_eval(m.group(5)), artifact_masked=int(m.group(6)),
                        band_withheld=literal_eval(m.group(7))))
    return out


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


def check_pinned_blobs(blob_of=None) -> dict:
    """The blobs of the two pipeline files the value depends on must be those of the lock.  ``blob_of(relative path) -> hex``: ``git hash-object`` of the working file (the working tree is what runs)."""
    def default(rel: str) -> str:
        r = subprocess.run(["git", "-C", str(V2.parent), "hash-object", rel], capture_output=True, text=True)
        if r.returncode:
            raise RunStopped(f"git hash-object {rel}: {r.stderr.strip()}")
        return r.stdout.strip()

    got = {rel: (blob_of or default)(rel) for rel in PINNED_BLOBS}
    bad = {rel: (got[rel], want) for rel, want in PINNED_BLOBS.items() if not got[rel].startswith(want)}
    if bad:
        raise RunStopped(f"a pinned file is not the one of the lock (path: (blob, expected prefix)): {bad}; the value is not made, the lock is corrected and made again")
    return got


def ensure_out_outside_repo(out: Path) -> None:
    out = Path(out).resolve()
    if out == V2 or V2 in out.parents:
        raise RunStopped(f"--out {out} is inside v2/: make_our_label needs a clean v2/ at the start of every arm, so the first arm's output would stop the second; use a folder outside the repository")


def make_cmd(arm_dir: Path, truth: Path, manifest: Path, root: Path, prereg_commit: str) -> list[str]:
    """The command of lock 4.1 (the M2 label's command: --models fusion gbm, default switches)."""
    return [sys.executable, "-B", str(MAKE_LABEL), "--truth", str(truth), "--catalog-root", str(root), "--manifest", str(manifest), "--models", *MODELS, "--prereg-commit", prereg_commit,
            "--out", str(arm_dir)]


def subprocess_runner(cmd: list[str], env: dict) -> tuple[int, str, str]:
    r = subprocess.run(cmd, env=env, capture_output=True, text=True)
    return r.returncode, r.stdout, r.stderr


def run_one(name: str, out: Path, truth: Path, manifest: Path, root: Path, prereg_commit: str, runner, clock) -> dict:
    arm = ARM_OF[name]
    arm_dir = out / f"arm_{name}"
    if arm_dir.exists():
        raise RunStopped(f"{arm_dir} exists: arms are never written into an earlier run's folder")
    env, dropped = child_env(arm)
    code_arm = WF.arm(env)  # the arm as the code reads the child's environment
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
    log_fill = {}
    for model in MODELS:
        log = arm_dir / f"evaluate_rule_baseline_{model}.log"
        if not log.exists():  # the default arm's "no line" only means something if the log is there
            raise RunStopped(f"{name}: no {log.name} in {arm_dir}")
        lines = parse_fill_lines(log.read_text())
        want = 0 if arm == WF.DEFAULT_ARM else 1
        if len(lines) != want:
            raise RunStopped(f"{name}: the {model} run log has {len(lines)} [wise_fill] line(s), expected {want}")
        if lines and lines[0]["arm"] != code_arm:
            raise RunStopped(f"{name}: the log says arm {lines[0]['arm']!r}, the code read {code_arm!r}")
        log_fill[model] = lines[0] if lines else None
    with open(label) as fh:
        rows = sum(1 for _ in fh) - 1  # header
    return dict(folder=arm_dir.name, wise_fill_arm=code_arm, v2_vars_dropped=dropped, wall_s=round(wall, 3), label_sha256=sha, label_rows=rows, log_fill=log_fill)


def run_arms(truth: Path, manifest: Path, root: Path, out: Path, prereg_commit: str, stored_label: Path = STORED_LABEL, runner=None, clock=time.monotonic) -> dict:
    """Runs D, H2, then F1, F0, D again.  Writes ``c10_arms_run.json`` after every run.  Returns the summary (``status``: complete / stopped_h2)."""
    runner = runner or subprocess_runner
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    summary = dict(status="running", prereg_commit=prereg_commit, order=list(ORDER), arms={}, h2=None, d2_same_as_d=None, stored_label=str(stored_label), make_our_label_sha256=file_sha256(MAKE_LABEL))

    def save():
        (out / "c10_arms_run.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1) + "\n")

    save()
    for name in ORDER:
        try:
            summary["arms"][name] = run_one(name, out, truth, manifest, root, prereg_commit, runner, clock)
        except Exception as exc:  # a run that did not finish is recorded as such (the summary is read by the scorer, which refuses anything but "complete")
            summary["status"], summary["error"] = "failed", f"{name}: {exc}"
            save()
            raise
        if name == "D":
            summary["h2"] = h2_check(out / "arm_D" / "our_label.csv", stored_label)
            if not summary["h2"]["passed"]:
                summary["status"] = "stopped_h2"  # F1 and F0 are not run (lock 4.8)
                save()
                return summary
        save()
    summary["d2_same_as_d"] = bool(summary["arms"]["D2"]["label_sha256"] == summary["arms"]["D"]["label_sha256"])
    summary["status"] = "complete"
    save()
    return summary


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--truth", type=Path, required=True)
    ap.add_argument("--manifest", type=Path, required=True)
    ap.add_argument("--catalog-root", type=Path, required=True)
    ap.add_argument("--prereg-commit", required=True, help="the C10 lock commit (make_our_label checks it is an ancestor of HEAD and that v2/ is clean)")
    ap.add_argument("--stored-label", type=Path, default=STORED_LABEL, help="the stored M2 label L, for H2")
    ap.add_argument("--out", type=Path, required=True, help="a folder OUTSIDE v2/ (the arms' work area)")
    a = ap.parse_args(argv)
    t0 = RI.start()
    ensure_out_outside_repo(a.out)
    lock = M.require_lock(a.prereg_commit)
    blobs = check_pinned_blobs()
    summary = None
    try:
        summary = run_arms(a.truth, a.manifest, a.catalog_root, a.out, lock, a.stored_label)
    finally:
        done = summary is not None and summary["status"] == "complete"
        extra = {"prereg_commit": lock, "pinned_blobs": blobs, "make_our_label_sha256": file_sha256(MAKE_LABEL)}
        if summary:
            extra.update(wise_fill_arm={k: v["wise_fill_arm"] for k, v in summary["arms"].items()}, wise_fill_report={k: v["log_fill"] for k, v in summary["arms"].items()},
                         label_sha256={k: v["label_sha256"] for k, v in summary["arms"].items()}, h2=summary["h2"], wall_s={k: v["wall_s"] for k, v in summary["arms"].items()}, status=summary["status"])
        RI.write(a.out, inputs=[a.truth, a.manifest, a.catalog_root, a.stored_label], t0=t0, status="ok" if done else "failed", extra=extra,
                 note="C10 arm runner (PREREG_C10_LOCK_2026-12-10.md 4.1): D, H2, F1, F0, D again; each arm = make_our_label.py with V2_WISE_FILL set; no request")
    print(json.dumps({k: summary[k] for k in ("status", "h2", "d2_same_as_d")}, indent=1) if summary else "no summary")
    return 0 if summary["status"] == "complete" else 3


if __name__ == "__main__":
    raise SystemExit(main())
