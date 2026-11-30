#!/usr/bin/env python3
"""Merge the shards of the independent truth validation, decide OK / DEGRADED, write the report (2.61.9).

    python aggregate_independent_truth.py --shards DIR --truth-dir DIR --out DIR [--frozen true|false] [--fitted-on-out FILE]

Used by the ``aggregate`` job of ``v2_scientific_cross_validation.yml`` (it used to be a heredoc there, which nothing could test).  Reads every
``**/independent_truth_predictions.csv`` below ``--shards``, writes the predictions, the summary and the markdown report to ``--out`` and
``validation_status.json``: ``status`` OK or DEGRADED (a row met an archive error that the retry did not clear, or crashed), the SHA-256 of the truth list
(the manifest of ``--truth-dir``) and whether that list is the committed one; with ``--baseline`` a class whose classified share fell more than the tolerance below the
share measured on the frozen list also makes the run DEGRADED (``--write-baseline`` writes such a file from an OK run).  With ``--fitted-on-out`` it also writes the provenance JSON that
``calibration/fit_axis_calibration.py --fitted-on-json`` stamps into a refit.  Prints ``state=OK|CHANGED|DRIFTED|DEGRADED`` (for ``$GITHUB_OUTPUT``).

2.62.19 (review of the three baselines, ``validation/reproducibility/BASELINE_RUNS_2026-11-30.md``):

* the predictions are written in the order (axis, class, truth id), so two runs with the same results differ only in the collector seconds;
* ``--previous`` (the committed predictions, read before they are overwritten) is compared object by object.  A run without archive errors
  whose predictions differ is ``CHANGED`` when the code that makes the predictions changed since the compared run, and ``DRIFTED`` when it did
  not (``code_sha256``: the files of Get_data, Preprocess and Classifier, ``code_sha256()``): the same code with other predictions means the
  archives answered otherwise, so the workflow commits a CHANGED run (the new reference) and not a DRIFTED one (artifact and warning, as a
  DEGRADED run: the reference must not follow the state of the services silently, review of 2.62.19).  ``changed_objects.csv`` lists the
  objects; ``validation_status.json`` has the count, the code version, both code hashes and the source commit of the compared run;
  ``--summary-md`` writes a summary for the workflow page;
* ``--exclude "compact|PULSAR phenomenon|SN"``: classes this run did not validate (a push run leaves out the two slow shards).  Their rows are
  carried over from ``--previous`` unchanged, the status names them (``carried_over``) and the report says "PULSAR·SN 빠짐".  Carried rows
  are not compared (they would count as "unchanged"): ``compared_rows`` and ``carried_over.rows`` are reported apart.  ``carried_over.code_sha256``
  is the hash of the code that computed them (kept when they are carried again), and the next run weighs a change of those classes against
  it (``code_compared_carried``; per object ``code_compared`` in ``changed_objects.csv``): a run is DRIFTED when any object changed under the
  same code (``drifted_objects``), CHANGED when every change came from other or unknown code.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import sys
from pathlib import Path

import pandas as pd

CLS = Path(__file__).resolve().parent


def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


# The code that makes a prediction of the cross validation: the collectors, the stages, the classifier with its rules, models and calibration.
CODE_DIRS = ("Get_data", "Preprocess", "Classifier")
CODE_SUFFIXES = (".py", ".json", ".csv", ".joblib", ".pkl", ".npz")
NOT_CODE = ("tests", "validation", "work", "generated", "__pycache__")  # tests, the products of the runs, the truth lists being built
# products and data of other validations that the prediction path does not read, several of them committed by workflows (no review): a bot commit
# there must not change the hash, or an archive drift in the same week would pass as CHANGED and be committed (test_..._workflow_commits)
NOT_CODE += ("star_diverse_validation", "wd_hr_gates_gaia", "wd_hr_gates_gaia_regenerated", "wd_subtype_xp_data")
# training truth lists (rebuilt by their builder workflows); the models trained from them are in the hash
NOT_CODE_FILES = ("Classifier/star_truth.csv", "Classifier/lamost_star_external_truth.csv", "Classifier/wd_subtype_truth.csv")


def code_sha256(v2: Path = CLS.parent) -> tuple[str, int]:
    """(SHA-256 over the path and content of every code file, how many files).  The same hash in two runs means the same code made their
    predictions; a doc or a test does not count."""
    files = []
    for d in CODE_DIRS:
        for f in sorted((v2 / d).rglob("*")):
            rel = f.relative_to(v2)
            if f.is_file() and f.suffix in CODE_SUFFIXES and not any(part in NOT_CODE for part in rel.parts[1:-1]) and rel.as_posix() not in NOT_CODE_FILES:
                files.append(rel)
    files += sorted(f.relative_to(v2) for f in v2.glob("*.py"))
    h = hashlib.sha256()
    for rel in files:
        h.update(f"{rel.as_posix()}\n".encode())
        h.update(hashlib.sha256((v2 / rel).read_bytes()).digest())
    return h.hexdigest(), len(files)


def _read_json(p: Path | None) -> dict:
    return json.loads(p.read_text(encoding="utf-8")) if p and Path(p).exists() else {}


def aggregate(shards: Path, truth_dir: Path, out: Path, frozen: bool, source_commit: str = "", baseline: Path | None = None, previous: Path | None = None,
              previous_status: Path | None = None, excluded: tuple[str, ...] = (), code_version: str = "", code_hash: str = "") -> dict:
    files = sorted(shards.glob("**/independent_truth_predictions.csv"))
    if not files:
        raise SystemExit("no shard predictions")
    rows = pd.concat([pd.read_csv(p) for p in files], ignore_index=True)
    # the committed run, read before this run's files replace it
    prev = pd.read_csv(previous) if previous and Path(previous).exists() else None
    prev_status = _read_json(previous_status)
    val = _load(CLS / "validate_independent_truth_sets.py", "agg_validate")
    bld = _load(CLS / "truth" / "build_independent_truth_sets.py", "agg_build")
    base = json.loads(baseline.read_text(encoding="utf-8")) if baseline and baseline.exists() else None
    list_sha = bld.list_sha256(truth_dir)
    mismatch = None
    if base is not None and base.get("truth_list_sha256") != list_sha:
        # a baseline measured on another truth list (left in truth/fixed/ after a refreeze) says nothing about this one: it is not used, as if
        # there were none, and the status names it so that a new baseline is committed (Codex review of 2.62.0)
        mismatch = {"baseline_truth_list_sha256": base.get("truth_list_sha256"), "truth_list_sha256": list_sha}
        base = None
    status = val.run_status(rows, base)
    status["baseline_mismatch"] = mismatch
    status["truth_list_sha256"] = list_sha
    status["truth_list_frozen"] = bool(frozen)
    status["source_commit"] = source_commit
    status["code_version"] = code_version
    # classes this run did not validate: their rows of the committed run are carried over, named in the status and the report
    excluded = tuple(sorted(set(excluded)))
    cls = lambda d: d["axis"].astype(str) + "|" + d["truth_class"].astype(str)  # noqa: E731
    carried = prev[cls(prev).isin(excluded)] if prev is not None and excluded else None
    status["excluded_classes"] = list(excluded)
    status["carried_over"] = None
    prev_carried = (prev_status.get("carried_over") or {}) if prev is not None else {}
    if excluded:
        # rows carried twice keep the commit and the code hash of the run that really computed them (Codex review of 2.62.19: the code hash of
        # this run would make the next full run read a change of the carried classes, made by this run's code, as drift)
        again = set(excluded) <= set(prev_carried.get("classes") or [])
        origin = prev_carried.get("from_source_commit") if again else prev_status.get("source_commit")
        origin_code = prev_carried.get("code_sha256") if again else prev_status.get("code_sha256")
        status["carried_over"] = dict(classes=list(excluded), rows=0 if carried is None else int(len(carried)), from_source_commit=origin, code_sha256=origin_code)
    # object by object against the committed run, on the classes this run validated
    compared = prev[~cls(prev).isin(excluded)] if prev is not None else None
    changes = val.compare_predictions(compared, rows) if compared is not None else val.compare_predictions(None, rows)
    status["compared_with"] = None if prev is None else dict(source_commit=prev_status.get("source_commit"), rows=int(len(compared)),
                                                             code_sha256=prev_status.get("code_sha256"))  # fmt: skip
    status["compared_rows"] = 0 if compared is None else int(len(compared))
    status["changed_objects"] = int(len(changes))
    status["code_sha256"] = code_hash

    def code_vs(before):
        return "unknown" if not (before and code_hash) else ("same" if before == code_hash else "different")

    status["code_compared"] = code_vs(prev_status.get("code_sha256") if prev is not None else None)
    # the rows the compared run carried over were computed by older code: a change of those classes is weighed against that code's hash
    carried_before = set(prev_carried.get("classes") or [])
    status["code_compared_carried"] = dict(classes=sorted(carried_before), code_sha256=prev_carried.get("code_sha256"),
                                           compared=code_vs(prev_carried.get("code_sha256"))) if carried_before else None  # fmt: skip
    if len(changes):
        key = changes["axis"].astype(str) + "|" + changes["truth_class"].astype(str)
        changes["code_compared"] = [status["code_compared_carried"]["compared"] if k in carried_before else status["code_compared"] for k in key]
    else:
        changes["code_compared"] = pd.Series(dtype=str)
    # objects that changed under the same code: the archives answered otherwise
    status["drifted_objects"] = int((changes["code_compared"] == "same").sum())
    if status["status"] == "OK" and len(changes):
        # any change under the same code: DRIFTED (not committed); every change under other or unknown code: CHANGED (the new reference)
        status["status"] = "DRIFTED" if status["drifted_objects"] else "CHANGED"
    report_rows = pd.concat([rows, carried], ignore_index=True) if carried is not None and len(carried) else rows
    out.mkdir(parents=True, exist_ok=True)
    val.write_report(report_rows, out, status, changes)
    changes.to_csv(out / "changed_objects.csv", index=False)
    times = val.collector_times(rows)  # per class and collector, from the seconds in the logs (2.62.12); none for logs written before
    if len(times):
        times.to_csv(out / "collector_times.csv", index=False)
    (out / "validation_status.json").write_text(json.dumps(status, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    status["_changes"] = changes  # for summary_md; not written
    return status


def summary_md(status: dict, limit: int = 30) -> str:
    """The run on the workflow page: state, code version, the compared run, the changed objects, the collection errors, the classes left out."""
    cw = status.get("compared_with") or {}
    lines = [f"### Cross validation: {status['status']}", "",
             f"- code {status.get('code_version') or '?'} at {str(status.get('source_commit') or '?')[:12]}; {status['rows']} rows validated",
             f"- compared object by object with the committed run of {str(cw.get('source_commit') or '?')[:12]} ({status.get('compared_rows', 0)} rows; "
             f"{(status.get('carried_over') or {}).get('rows', 0)} carried over, not compared): {status.get('changed_objects', 0)} changed; "
             f"code {status.get('code_compared', 'unknown')} ({str(cw.get('code_sha256') or '?')[:12]} -> {str(status.get('code_sha256') or '?')[:12]})"
             if cw else "- no committed run to compare with",
             f"- collection errors after the retry: {status['archive_error_rows']} rows {status.get('errors_by_collector') or ''}; crashed {status['evaluation_error_rows']}"]  # fmt: skip
    if status.get("coverage_drops"):
        lines.append(f"- coverage below the baseline: {[(d['class'], d['baseline'], d['observed']) for d in status['coverage_drops']]}")
    if status.get("carried_over"):
        c = status["carried_over"]
        lines.append(f"- **{'·'.join(x.split('|')[1] for x in c['classes'])} 빠짐** (a push run): {c['rows']} rows carried over from {str(c.get('from_source_commit') or '?')[:12]}"
                     f" (code {str(c.get('code_sha256') or '?')[:12]})")
    if status.get("code_compared_carried") and status.get("changed_objects"):
        cc = status["code_compared_carried"]
        lines.append(f"- {'·'.join(x.split('|')[1] for x in cc['classes'])} were carried over in the compared run: their changes are weighed against the code "
                     f"that computed them ({str(cc.get('code_sha256') or '?')[:12]}: {cc['compared']}); {status.get('drifted_objects', 0)} object(s) changed under the same code")
    ch = status.get("_changes")
    if ch is not None and len(ch):
        lines += ["", "| axis | class | truth id | change | columns | old | new |", "|---|---|---|---|---|---|---|"]
        for _, r in ch.head(limit).iterrows():
            lines.append(f"| {r.axis} | {r.truth_class} | {r.truth_id} | {r.change} | {r.changed_columns} | {r.old_predicted_class} / {r.old_status} | {r.new_predicted_class} / {r.new_status} |")
        if len(ch) > limit:
            lines.append(f"\n{len(ch) - limit} more in changed_objects.csv")
    return "\n".join(lines) + "\n"


def fitted_on(status: dict, predictions: Path, run_id: str = "") -> dict:
    return {
        "truth_list_sha256": status["truth_list_sha256"],
        "truth_list_frozen": status["truth_list_frozen"],
        "predictions_sha256": hashlib.sha256(predictions.read_bytes()).hexdigest(),
        "run_status": status["status"],
        "source_commit": status.get("source_commit", ""),
        "run_id": run_id,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--shards", type=Path, required=True)
    ap.add_argument("--truth-dir", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--frozen", default="false")
    ap.add_argument("--fitted-on-out", type=Path)
    ap.add_argument("--baseline", type=Path, help="truth/fixed/baseline_coverage.json: classified share per class measured once on the frozen list")
    ap.add_argument("--write-baseline", type=Path, help="write this run's classified shares as a baseline candidate (commit it by hand after an OK run on the frozen list)")
    ap.add_argument("--previous", type=Path, help="the committed predictions to compare with object by object (read before --out is written)")
    ap.add_argument("--previous-status", type=Path, help="the validation_status.json of the committed run (its source commit, the rows it carried over)")
    ap.add_argument("--exclude", default="", help='classes this run did not validate, "axis|class" separated by spaces; their rows are carried over from --previous')
    ap.add_argument("--summary-md", type=Path, help="write a summary of the run for the workflow page")
    a = ap.parse_args()
    version = (CLS.parent / "VERSION").read_text().strip() if (CLS.parent / "VERSION").exists() else ""
    code_hash, _ = code_sha256()
    status = aggregate(a.shards, a.truth_dir, a.out, a.frozen.lower() == "true", os.environ.get("GITHUB_SHA", ""), a.baseline, a.previous, a.previous_status,
                       tuple(a.exclude.split()), version, code_hash)  # fmt: skip
    if a.summary_md:
        a.summary_md.write_text(summary_md(status), encoding="utf-8")
    status.pop("_changes", None)
    if a.write_baseline:
        val = _load(CLS / "validate_independent_truth_sets.py", "agg_validate")
        rows = pd.read_csv(a.out / "independent_truth_predictions.csv")
        a.write_baseline.write_text(json.dumps({"tolerance": val.COVERAGE_TOLERANCE, "truth_list_sha256": status["truth_list_sha256"], "run_status": status["status"],
                                                "source_commit": status["source_commit"], "classes": val.coverage_by_class(rows)}, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    if a.fitted_on_out:
        a.fitted_on_out.write_text(json.dumps(fitted_on(status, a.out / "independent_truth_predictions.csv", os.environ.get("GITHUB_RUN_ID", "")), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"state={status['status']}")
    print(json.dumps(status, indent=2, sort_keys=True), file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
