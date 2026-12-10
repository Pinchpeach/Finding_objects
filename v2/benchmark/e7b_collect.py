#!/usr/bin/env python3
"""E7b stage-4 collection of ONE field by method A or B, under the request cap of the lock (section A3 of ``PREREG_E7B_RLESS_STAGE4_2026-12-10.md``).

    python v2/benchmark/e7b_collect.py --method B --field bsgp_354m25 --field-json .../field.json --cap 105 --cstar <40 hex> \
        --expected .../expected_effective/collect_B.json --scratch DIR --out DIR

Why this is a Python tool and not shell lines in the workflow: the rules below must be tested, and a ``set -e`` script cannot be.

* **Every ``pipeline.py`` call goes through ``e7b_run_pipeline.py``** (the runner, a computing device: it changes no value, it only installs the request counter first and writes its summary line before the
  ``os._exit`` of ``pipeline.py``; see that file).  Without it a successful call left no line and the ``--raw-dir`` re-run had no counter at all (evaluation session review of f23f6b08).
* **Method B** (every field of waves 1-3 and the second run of the 0th wave): ONE ``pipeline.py`` call with ``V2_SKIP_COLLECTORS=blind`` (the collectors whose answers a blind run drops are not asked).
* **Method A** (only the G2 field): three calls, as the stored set-B workflow did: the truth cone (``independent_truth_field.py truth``), ``pipeline.py`` (``V2_SKIP_COLLECTORS=ned``, as the
  stored workflow's default), then ``pipeline.py --raw-dir`` on the raw files minus the spectroscopic and literature ones (the blind re-run).
* **One cap for all calls of a field.**  Each call gets ``V2_HTTP_CAP = cap - (requests the earlier calls sent)`` and a ``V2_HTTP_CAP_FILE`` of its own; with nothing left (<= 0) the next call is not run and the
  field is incomplete.  Before every call the code-identity checker runs in the call's own environment against an expected-values file made for that call's cap (the cap is one of the values it compares).
* **Counting** (lock A3): a call's ``sent`` is the sum of the summary lines in its cap file.  A call whose own process left no summary line (exit 87, a crash, a kill, a timeout, or a call that ended with exit
  0 without one) counts at its cap: the total is never smaller than what went out.
* **Incomplete** = a call stopped at the cap (exit 87 or ``stopped``), ended with another non-zero exit, timed out, left no summary line, reports more than its cap, or a collector of the collection call
  ended in ``error`` / ``timeout``.  An incomplete field leaves ``incomplete.json`` and nothing else in ``--out`` (the summary lines and the exit states are in it): no stage-4 table, no label table.
* **The offline label table is checked to be offline.**  ``independent_truth_field.py compact`` runs with ``V2_HTTP_CAP=1``, a cap file of its own and every proxy variable pointed at a closed local port; its own
  summary line must say ``sent == 0`` (a request it did send would still have gone nowhere), else the field is incomplete.  Its own time-out is ``--compact-timeout-minutes`` (default 20).
* **Complete**: ``evidence.csv.gz`` (the stage-4 table), ``objects_blind.csv.gz`` (``independent_truth_field.py compact``), ``collection_summary.csv``, ``collect_report.json``, ``field_used.json``, the cap files,
  the identity records and ``run_info.json`` (and the work files named by ``--keep``).  ``--keep`` is best effort: a named work file that is missing or cannot be copied is listed in
  ``keep_missing`` / ``keep_failed`` of ``collect_report.json`` and never makes the field incomplete (the stage-4 table and the label table are what E7b judges).

The tool prints request counts and states only.  The pipeline's own output goes to log files in ``--scratch/logs``, so no class count of the field is printed to a workflow log.

Exit status: 0 complete, 3 incomplete (``incomplete.json`` written), 4 a code-identity check failed (``incomplete.json`` written, the requests already sent are in it), 2 bad arguments (nothing run), 1 an internal error
(``incomplete.json`` written when ``--out`` could be used).
"""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import json
import os
import shutil
import signal
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
sys.path.insert(0, str(HERE))
import run_info as RI  # noqa: E402

CAP_EXIT_CODE = 87  # Get_data/throttle.py::CAP_EXIT_CODE
SKIP_COLLECTORS = {"A": "ned", "B": "blind"}
TRUTH_RADIUS_ARCMIN = "40"
# What the blind re-run of method A removes from the raw folder (the workflows' list; Get_data/controller.BLIND_DROPPED is the same set of names: a test compares them).
BLIND_DROP_PREFIXES = ("lamost_spectroscopy_", "sdss_spectroscopy_", "desi_spectroscopy_", "desi_fastspec_", "simbad_", "ned_", "bzcat_", "pn_spectroscopy_", "hash_pn_",
                       "asas_sn_supernova_", "asiago_supernova_", "agb_suh2021_", "atnf_pulsar_", "galaxy_clusters_")
FAILED_STATUSES = ("error", "timeout")
COMPACT_CAP = 1  # the offline label-table call: a cap of 1 and a closed proxy; it must report sent == 0
BLACKHOLE = {"HTTP_PROXY": "http://127.0.0.1:9", "HTTPS_PROXY": "http://127.0.0.1:9", "ALL_PROXY": "http://127.0.0.1:9", "http_proxy": "http://127.0.0.1:9", "https_proxy": "http://127.0.0.1:9",
             "all_proxy": "http://127.0.0.1:9", "NO_PROXY": "", "no_proxy": ""}
KEEPABLE = ("source_association.csv", "integrated_objects.csv", "features.csv", "evidence.csv", "likelihood_vectors.csv", "classifier_input.csv")


@dataclass
class Call:
    name: str
    argv: list
    env: dict = field(default_factory=dict)
    collection: bool = False  # the call whose collector statuses decide "incomplete"
    prepare: object = None  # a function run right before the call (the blind raw folder of method A)


# --- small helpers -----------------------------------------------------------------------------------------------------------------------------------------------
def now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def blob_sha(path: Path) -> str:
    """The git blob id of a file (what ``git hash-object`` prints), so a report can name the exact version of a tool without a git call."""
    data = path.read_bytes()
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def tool_files(a) -> dict:
    """The files that made this field's products, by git blob id and SHA-256 (the work-branch ``independent_truth_field.py`` is not the one on ``validation-data``: its compact step adds columns)."""
    out = {}
    for name, path in (("driver", Path(__file__).resolve()), ("runner", a.runner), ("pipeline", a.pipeline), ("truth_tool", a.truth_tool), ("identity_tool", a.identity_tool)):
        try:
            out[name] = {"path": str(path), "git_blob": blob_sha(path), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
        except OSError as exc:
            out[name] = {"path": str(path), "error": repr(exc)}
    return out


def child_env(extra: dict, xdg: Path, cap: int | None = None, cap_file: Path | None = None) -> dict:
    """The environment of a call: this process's, without any ``V2_*`` (the lock's defaults), a fresh empty cache directory, the call's own ``V2_*`` and its cap."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("V2_")}
    env["XDG_CACHE_HOME"] = str(xdg)
    env.update({k: str(v) for k, v in extra.items()})
    if cap is not None:
        env["V2_HTTP_CAP"] = str(cap)
        env["V2_HTTP_CAP_FILE"] = str(cap_file)
    return env


def expected_for(base: dict, cap: int) -> dict:
    """The expected-values record of one call: the committed record of the method with ``HTTP_CAP`` replaced by the call's cap."""
    d = json.loads(json.dumps(base))
    target = d["effective"] if isinstance(d.get("effective"), dict) else d
    if "HTTP_CAP" not in target:
        raise ValueError("the expected-values file has no HTTP_CAP entry")
    target["HTTP_CAP"] = cap
    return d


def read_summary_lines(path: Path) -> tuple[list[dict], int]:
    """The JSON summary lines of a cap file, and how many lines could not be read (a torn last line of a killed process)."""
    lines, bad = [], 0
    if path.exists():
        for raw in path.read_text(errors="replace").splitlines():
            if not raw.strip():
                continue
            try:
                obj = json.loads(raw)
            except ValueError:
                bad += 1
                continue
            if isinstance(obj, dict):
                lines.append(obj)
            else:
                bad += 1
    return lines, bad


def account(lines: list[dict], pid: int, cap: int) -> dict:
    """``sent`` of one call.  The call's own process must have left a line; if it did not, the call counts at its cap."""
    own = [ln for ln in lines if ln.get("pid") == pid]
    if not own:
        return {"sent": cap, "basis": "assumed_cap_no_summary_line", "stopped": None, "by_host": None}
    by_host: dict = {}
    for ln in lines:
        for h, n in (ln.get("by_host") or {}).items():
            by_host[h] = by_host.get(h, 0) + int(n)
    return {"sent": sum(int(ln.get("sent", 0)) for ln in lines), "basis": "summary_line", "stopped": any(bool(ln.get("stopped")) for ln in lines), "by_host": dict(sorted(by_host.items()))}


def gzip_copy(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    with open(src, "rb") as fi, open(dst, "wb") as raw, gzip.GzipFile(filename="", mode="wb", fileobj=raw, compresslevel=9, mtime=0) as fo:
        shutil.copyfileobj(fi, fo)


def collector_failures(work: Path) -> tuple[dict, bool]:
    """``{collector: status}`` of the collectors that ended in error / timeout in the collection summary of ``work``, and whether a summary was found."""
    files = sorted((work / "raw").glob("*/collection_summary_*.csv")) if (work / "raw").is_dir() else []
    if not files:
        return {}, False
    failed: dict = {}
    for f in files:
        with open(f, newline="") as fh:
            for row in csv.DictReader(fh):
                if (row.get("status") or "").strip() in FAILED_STATUSES:
                    failed[row.get("collector", "?")] = row["status"].strip()
    return failed, True


# --- the calls of a field -----------------------------------------------------------------------------------------------------------------------------------------
def build_calls(method: str, a, dirs: dict) -> list[Call]:
    ra, dec, rad = repr(a.ra), repr(a.dec), repr(a.radius)
    head = [sys.executable, "-u", str(a.runner), str(a.pipeline)]  # the runner installs the request counter first and writes its line before pipeline.py's os._exit
    cone = ["--ra", ra, "--dec", dec, "--radius", rad]
    collect = Call("collect", [*head, *cone, "--work", str(dirs["field"])], {"V2_SKIP_COLLECTORS": SKIP_COLLECTORS[method]}, collection=True)
    if method == "B":
        return [collect]
    truth = Call("truth", [sys.executable, "-u", str(a.truth_tool), "truth", ra, dec, TRUTH_RADIUS_ARCMIN, str(dirs["truth"])])

    def blind_raw():
        raw_dirs = sorted(p for p in (dirs["field"] / "raw").iterdir() if p.is_dir())
        if len(raw_dirs) != 1:
            raise RuntimeError(f"expected one raw folder in {dirs['field'] / 'raw'}, found {[p.name for p in raw_dirs]}")
        dirs["blindraw"].mkdir(parents=True, exist_ok=True)
        for f in sorted(raw_dirs[0].glob("*.csv")):
            if not f.name.startswith(BLIND_DROP_PREFIXES):
                shutil.copy2(f, dirs["blindraw"] / f.name)

    blind = Call("blind_rerun", [*head, "--raw-dir", str(dirs["blindraw"]), *cone, "--work", str(dirs["blind"])], prepare=blind_raw)
    return [truth, collect, blind]


def run_process(argv: list, env: dict, log: Path, timeout: float | None) -> tuple[int | None, int, float, bool]:
    """Run ``argv``; return (exit code or None when killed on the timeout, pid, seconds, timed_out).  The output goes to ``log``."""
    log.parent.mkdir(parents=True, exist_ok=True)
    t0 = time.monotonic()
    with open(log, "ab") as fh:
        proc = subprocess.Popen(argv, env=env, stdout=fh, stderr=subprocess.STDOUT, cwd=str(REPO), start_new_session=True)
        try:
            code = proc.wait(timeout=timeout)
            return code, proc.pid, time.monotonic() - t0, False
        except subprocess.TimeoutExpired:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            proc.wait()
            return None, proc.pid, time.monotonic() - t0, True


def run_field(a, report: dict) -> int:
    """Run the calls of the field; fill ``report``; return the exit status (0 complete, 3 incomplete, 4 identity failed)."""
    scratch = a.scratch
    dirs = {k: scratch / k for k in ("field", "blind", "blindraw", "truth", "compact")}
    caps_dir, exp_dir, logs, idn = scratch / "caps", scratch / "expected", scratch / "logs", scratch / "identity"
    for d in (caps_dir, exp_dir, logs, idn):
        d.mkdir(parents=True, exist_ok=True)
    base = json.loads(a.expected.read_text())
    xdg = scratch / "xdg"
    xdg.mkdir(parents=True, exist_ok=True)
    calls = build_calls(a.method, a, dirs)
    sent_total, reasons = 0, report["reasons"]
    status = 0
    for call in calls:
        remaining = a.cap - sent_total
        if remaining < 1:
            reasons.append(f"no request left for the call '{call.name}' ({sent_total} of {a.cap} sent by the earlier calls)")
            return 3
        if call.prepare:
            call.prepare()
        cap_file = caps_dir / f"{call.name}.jsonl"
        env = child_env(call.env, xdg, remaining, cap_file)
        exp_file = exp_dir / f"{call.name}.json"
        exp_file.write_text(json.dumps(expected_for(base, remaining), indent=1))
        ident_json = idn / f"{call.name}.json"
        ident = subprocess.run([sys.executable, str(a.identity_tool), "--cstar", a.cstar, "--expect-effective", str(exp_file), "--out-json", str(ident_json)], env=env, cwd=str(REPO),
                               capture_output=True, text=True)
        entry = {"name": call.name, "argv": call.argv, "cap": remaining, "identity_exit": ident.returncode}
        report["calls"].append(entry)
        if ident.returncode:
            entry["identity_stderr"] = ident.stderr.strip().splitlines()[-5:]
            reasons.append(f"the code-identity check before the call '{call.name}' failed (exit {ident.returncode}); the call was not run")
            return 4
        code, pid, seconds, timed_out = run_process(call.argv, env, logs / f"{call.name}.log", a.call_timeout)
        lines, bad = read_summary_lines(cap_file)
        acc = account(lines, pid, remaining)
        entry.update(exit_code=code, pid=pid, seconds=round(seconds, 1), timed_out=timed_out, summary_lines=lines, unreadable_summary_lines=bad, **acc)
        sent_total += acc["sent"]
        report["sent_total"] = sent_total
        print(f"[collect] {a.field} {a.method} call {call.name}: cap {remaining}, exit {code}, sent {acc['sent']} ({acc['basis']})", flush=True)
        if timed_out:
            reasons.append(f"the call '{call.name}' timed out after {a.call_timeout:.0f} s and was killed (counted at its cap {remaining})")
        if code == CAP_EXIT_CODE or acc["stopped"]:
            reasons.append(f"the call '{call.name}' stopped at its request cap {remaining} (exit {code})")
        elif code not in (0, None):
            reasons.append(f"the call '{call.name}' ended with exit {code}")
        if acc["basis"] != "summary_line" and not timed_out and code == 0:
            reasons.append(f"the call '{call.name}' ended with exit 0 but left no summary line (its cap {remaining} is counted)")
        if acc["sent"] > remaining:
            reasons.append(f"the call '{call.name}' reports {acc['sent']} requests, more than its cap {remaining}")
        if reasons:
            return 3
        if call.collection:
            failed, found = collector_failures(dirs["field"])
            report["collectors_failed"] = failed
            if not found:
                reasons.append(f"no collection_summary_*.csv under {dirs['field'] / 'raw'}")
            if failed:
                reasons.append(f"collectors ended in error/timeout: {failed}")
            if reasons:
                return 3
    final = dirs["blind"] if a.method == "A" else dirs["field"]
    report["final_work"] = final.name
    # the offline products: the label table (compact) and the stage-4 table; no cap, no request
    # (a cap of 1, a cap file and a closed proxy: the claim "it sends nothing" is read from its own summary line, not assumed)
    compact_cap_file = caps_dir / "compact.jsonl"
    cenv = {**child_env({}, xdg, COMPACT_CAP, compact_cap_file), **BLACKHOLE}
    code, cpid, _, timed = run_process([sys.executable, "-u", str(a.truth_tool), "compact", str(final), repr(a.ra), repr(a.dec), repr(a.radius), str(dirs["compact"]), "objects_blind"],
                                       cenv, logs / "compact.log", a.compact_timeout)
    clines, cbad = read_summary_lines(compact_cap_file)
    cacc = account(clines, cpid, COMPACT_CAP)
    report["compact_exit"] = code
    report["compact"] = {"cap": COMPACT_CAP, "exit_code": code, "pid": cpid, "timed_out": timed, "summary_lines": clines, "unreadable_summary_lines": cbad, **cacc}
    sent_total += cacc["sent"]  # 0 when it is offline; whatever it reports (or its cap, without a line) when it is not: the total is never smaller than what went out
    report["sent_total"] = sent_total
    print(f"[collect] {a.field} {a.method} label table: exit {code}, sent {cacc['sent']} ({cacc['basis']})", flush=True)
    if timed:
        reasons.append(f"the label table call timed out after {a.compact_timeout:.0f} s and was killed")
        return 3
    if code != 0 or not (dirs["compact"] / "objects_blind.csv.gz").exists():
        reasons.append(f"the label table could not be made (compact exit {code})")
        return 3
    if cacc["basis"] != "summary_line":
        reasons.append("the label table call left no summary line: that it sent no request is not checked")
        return 3
    if cacc["sent"] != 0 or cacc["stopped"]:
        reasons.append(f"the label table call sent {cacc['sent']} request(s); it must send none")
        return 3
    if not (final / "evidence.csv").exists():
        reasons.append(f"no evidence.csv (stage 4) in {final.name}")
        return 3
    return status


def write_products(a, report: dict) -> None:
    """The files of a complete field (``--out`` is empty before)."""
    out, scratch = a.out, a.scratch
    final = scratch / report["final_work"]
    out.mkdir(parents=True, exist_ok=True)
    gzip_copy(final / "evidence.csv", out / "evidence.csv.gz")
    shutil.copy2(scratch / "compact" / "objects_blind.csv.gz", out / "objects_blind.csv.gz")
    cov = scratch / "compact" / "objects_blind_coverage.json"
    if cov.exists():
        shutil.copy2(cov, out / "objects_blind_coverage.json")
    summaries = sorted((scratch / "field" / "raw").glob("*/collection_summary_*.csv"))
    shutil.copy2(summaries[-1], out / "collection_summary.csv")
    for n in a.keep:  # best effort: a kept work file that is missing or cannot be copied is written down and never makes the field incomplete (evaluation session, 2026-12-10)
        src, dst = final / n, out / "kept" / f"{n}.gz"
        if not src.exists():
            report["keep_missing"].append(n)
            continue
        try:
            gzip_copy(src, dst)
        except OSError as exc:
            dst.unlink(missing_ok=True)
            report["keep_failed"].append(f"{n}: {exc!r}")
    for sub in ("caps", "identity", "expected"):
        shutil.copytree(scratch / sub, out / sub)
    (out / "field_used.json").write_text(json.dumps({"field": a.field, "ra": a.ra, "dec": a.dec, "radius_arcmin": a.radius, "field_json": str(a.field_json),
                                                      "field_json_sha256": hashlib.sha256(a.field_json.read_bytes()).hexdigest()}, indent=1) + "\n")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--method", choices=("A", "B"), required=True)
    ap.add_argument("--field", required=True)
    ap.add_argument("--field-json", type=Path, required=True, help="the stored field.json of the field (centre and radius)")
    ap.add_argument("--cap", type=int, required=True, help="the whole request cap of this field (one cap for all its calls)")
    ap.add_argument("--cstar", required=True)
    ap.add_argument("--expected", type=Path, required=True, help="the committed expected-values file of the method (collect_A.json / collect_B*.json)")
    ap.add_argument("--scratch", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--keep", default="", help="comma list of work files to keep next to the stage-4 table (default none)")
    ap.add_argument("--call-timeout-minutes", type=float, default=100.0)
    ap.add_argument("--compact-timeout-minutes", type=float, default=20.0, help="time-out of the offline label-table call (it makes no request; 20 minutes is far above its seconds)")
    ap.add_argument("--pipeline", type=Path, default=HERE.parent / "pipeline.py")
    ap.add_argument("--runner", type=Path, default=HERE / "e7b_run_pipeline.py", help="runs pipeline.py with the request counter installed first and its summary line written before exit")
    ap.add_argument("--truth-tool", type=Path, default=REPO / ".github" / "scripts" / "independent_truth_field.py")
    ap.add_argument("--identity-tool", type=Path, default=HERE / "e7b_code_identity.py")
    a = ap.parse_args(argv)
    a.call_timeout = a.call_timeout_minutes * 60.0
    a.compact_timeout = a.compact_timeout_minutes * 60.0
    a.keep = [n for n in (x.strip() for x in a.keep.split(",")) if n]
    if a.cap < 1:
        ap.error("--cap must be >= 1")
    bad = [n for n in a.keep if n not in KEEPABLE]
    if bad:
        ap.error(f"--keep: unknown {bad}; known: {list(KEEPABLE)}")
    if a.out.exists() and any(a.out.iterdir()):
        ap.error(f"--out {a.out} is not empty")
    if a.scratch.exists() and any(a.scratch.iterdir()):  # an old cap file would add its lines to this run's count
        ap.error(f"--scratch {a.scratch} is not empty")
    try:
        fj = json.loads(a.field_json.read_text())
        a.ra, a.dec, a.radius = float(fj["ra"]), float(fj["dec"]), float(fj["radius_arcmin"])
    except (OSError, ValueError, KeyError) as exc:
        ap.error(f"--field-json {a.field_json}: {exc!r}")
    t0 = RI.start()
    a.scratch.mkdir(parents=True, exist_ok=True)
    report = {"field": a.field, "method": a.method, "cap_total": a.cap, "ra": a.ra, "dec": a.dec, "radius_arcmin": a.radius, "cstar": a.cstar, "keep": a.keep, "keep_missing": [], "keep_failed": [], "status": "failed", "reasons": [],
              "sent_total": 0, "calls": [], "tool_files": tool_files(a), "started_utc": now()}
    code = 1
    try:
        code = run_field(a, report)
        report["status"] = {0: "complete", 3: "incomplete", 4: "identity_failed"}[code]
    except Exception as exc:  # noqa: BLE001  (the requests already sent must be written down whatever went wrong)
        report["reasons"].append(f"internal error: {exc!r}")
        report["status"], code = "failed", 1
    report["finished_utc"] = now()
    a.out.mkdir(parents=True, exist_ok=True)
    if code == 0:
        try:
            write_products(a, report)
            (a.out / "collect_report.json").write_text(json.dumps(report, indent=1, default=str) + "\n")
        except Exception as exc:  # noqa: BLE001  (a half-written --out would look like a complete field: leave only incomplete.json)
            shutil.rmtree(a.out, ignore_errors=True)
            a.out.mkdir(parents=True, exist_ok=True)
            report["reasons"].append(f"internal error while writing the products: {exc!r}")
            report["status"], code = "failed", 1
    print(f"[collect] {a.field} {a.method}: {report['status']}, {report['sent_total']} of {a.cap} requests counted" + (f"; {'; '.join(report['reasons'])}" if report["reasons"] else ""), flush=True)
    if code == 0:
        RI.write_args(a, ("field_json", "expected"), t0=t0, note=f"e7b_collect: stage-4 collection of {a.field}, method {a.method}, cap {a.cap}",
                      env={"V2_SKIP_COLLECTORS": SKIP_COLLECTORS[a.method], "V2_HTTP_CAP": a.cap}, replace_env=True, extra={"sent_total": report["sent_total"], "status": report["status"]})
    else:
        (a.out / "incomplete.json").write_text(json.dumps(report, indent=1, default=str) + "\n")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
