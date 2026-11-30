#!/usr/bin/env python3
"""The committed Gaia DR3 crossmatch of the three WD HR-gates truth lists (2.62.18).

    python wd_hr_gates_gaia.py check    [--dir DIR]                                   the tables in DIR were made from the truth lists as they are now
    python wd_hr_gates_gaia.py features [--dir DIR]                                   the --features argument of evaluate_wd_hr_gates.py
    python wd_hr_gates_gaia.py collect  --out DIR --batch-cache CACHE [--only NAME]   crossmatch again (CDS XMatch, else VizieR blocks) into DIR
    python wd_hr_gates_gaia.py compare  OLD.json NEW.json [--out FILE]                the two evaluations, gate by gate

Why.  ``evaluate-wd-hr-gates.yml`` crossmatched the same three lists (SDSS STAR 1,000, LAMOST 1,000, SDSS mixed 9,999) to Gaia DR3 on every run.
The lists and Gaia DR3 are fixed, so the answer is the same each time, but while CDS XMatch and the Strasbourg VizieR do not answer the
query goes to the other VizieR mirrors at their speed of the day (IDIA 0.9 positions/s on 2026-11-30: about four hours, run 46353153882
cancelled at 150 minutes).  The review of 2026-11-30 decided to commit the crossmatch, as the frozen truth lists (2.62.9) and the reference
list (2.62.11), and to keep a batch cache only for the rebuild (``WORK_REPORT_2026-11-30_wd_gaia.md``):

* ``Classifier/wd_hr_gates_gaia/<set>.csv.gz``: only the columns the gates read (``collect_star_gaia.EVAL_INPUTS``), the identifiers, the
  stable keys, the Gaia ``source_id``, the separation and ``gaia_service`` (which copy and mirror answered the row); SHA-256 in
  ``benchmark/truth_tables_manifest.json`` (table ``wd_hr_gates_gaia``).
* ``<set>.provenance.json``: the Gaia copy and the services by row count, the collector (SHA-256, v2 version, commit), the dates, the radius,
  the SHA-256 of the truth list it was made from.  ``check`` fails when a truth list changed after the crossmatch.
* the workflow reads the committed tables by default; ``recollect=true`` runs ``collect`` with the batch cache into
  ``Classifier/wd_hr_gates_gaia_regenerated/<run id>/`` and commits that copy once all three lists are complete.  Replacing the committed
  tables is a person's decision: move the copy, run ``python v2/benchmark/truth_manifest.py build``, commit both.

Rebuild rule (README of the directory): at the switch to Gaia DR4, and when a truth list changes (``check`` says so); not for the return of
the ESA archive (review of 2026-11-30: VizieR I/355 is a copy of Gaia DR3 ``gaia_source``, so a ``source_id`` has the same values there; only the
matching differs, and ``gaia_service`` and the radius record it).  The tables of a rebuild are compared with the committed ones (``compare``)
before they replace them.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
import tempfile
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
V2 = HERE.parent
sys.path.insert(0, str(V2 / "benchmark"))
import int_keys  # noqa: E402  (2.62.21)
import run_info as RI  # noqa: E402

COMMITTED = HERE / "wd_hr_gates_gaia"
# name -> the truth list (relative to v2), the minimum number of matches the collector requires, the name of the set in the evaluation
SETS = {
    "sdss_star": dict(truth="Classifier/star_truth.csv", min_matches=500, label="sdss_star"),
    "lamost_star": dict(truth="Classifier/lamost_star_external_truth.csv", min_matches=500, label="lamost_external"),
    "sdss_mixed": dict(truth="benchmark/truth_data/ground_truth.csv", min_matches=100, label="sdss_mixed_classes", mixed=True),
}
MIXED_RULE = "star_truth_class = WHITE_DWARF where class == STAR and subclass starts with WD, else NON_WD; origin_class = class"


def _collector():
    spec = importlib.util.spec_from_file_location("collect_star_gaia", HERE / "collect_star_gaia.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def mixed_truth(ground_truth: Path) -> pd.DataFrame:
    """The mixed SDSS STAR / GALAXY / QSO list of the contamination check (the step the workflow ran inline before 2.62.18)."""
    C = _collector()
    d = C.read_truth(ground_truth)
    wd = d["class"].eq("STAR") & d.subclass.fillna("").str.startswith("WD")
    d["star_truth_class"] = wd.map({True: "WHITE_DWARF", False: "NON_WD"})
    d["origin_class"] = d["class"]
    return d


def table(name: str, root: Path = COMMITTED) -> Path:
    return Path(root) / f"{name}.csv.gz"


def provenance_path(name: str, root: Path = COMMITTED) -> Path:
    return Path(root) / f"{name}.provenance.json"


def check(root: Path = COMMITTED, v2: Path = V2) -> list[str]:
    """The problems of the tables in ``root`` (empty: they are usable): a table or its provenance missing, a table that is not the one its
    provenance describes, a truth list that changed after the crossmatch, an evaluation column missing."""
    C = _collector()
    problems = []
    for name, s in SETS.items():
        t, p = table(name, root), provenance_path(name, root)
        if not t.exists() or not p.exists():
            problems.append(f"{name}: {t.name if not t.exists() else p.name} is missing (run the workflow with recollect=true)")
            continue
        rec = json.loads(p.read_text())
        if C.sha256_file(t) != rec.get("table_sha256"):
            problems.append(f"{name}: {t.name} is not the table its provenance describes (SHA-256)")
        now = C.sha256_file(v2 / s["truth"])
        if now != rec.get("truth_sha256"):
            problems.append(f"{name}: the truth list {s['truth']} changed after the crossmatch (SHA-256 {now[:12]} != {str(rec.get('truth_sha256'))[:12]}): rebuild")
        frame = pd.read_csv(t, low_memory=False)
        missing = [c for c in C.EVAL_INPUTS if c not in frame.columns]
        if missing:
            problems.append(f"{name}: columns the gates read are missing: {missing}")
        problems += [f"{name}: {p}" for p in int_keys.problems(frame)]  # 2.62.21: a Gaia source_id or specobjid that went through float
    return problems


def features(root: Path = COMMITTED) -> list[str]:
    return [f"{s['label']}={table(name, root)}" for name, s in SETS.items()]


def truth_inputs(only: list[str] | None = None, v2: Path = V2) -> list[Path]:
    """The truth lists a collection reads, for ``run_info.json`` (their SHA-256 is also in each table's provenance; the 2.62.18 collection run recorded none)."""
    return [v2 / s["truth"] for name, s in SETS.items() if not only or name in only]


def collect(out: Path, cache: Path, only: list[str] | None = None, v2: Path = V2) -> dict:
    """Crossmatch the lists into ``out`` (one ``<set>.csv.gz`` and ``<set>.provenance.json`` each).  The provenance names the truth list as it
    is in the repository (path and SHA-256); for the mixed list, which is derived, also the rule and the SHA-256 of the derived file."""
    C = _collector()
    out.mkdir(parents=True, exist_ok=True)
    done = {}
    for name, s in SETS.items():
        if only and name not in only:
            continue
        src = v2 / s["truth"]
        with tempfile.TemporaryDirectory() as tmp:
            truth_file = src
            if s.get("mixed"):
                truth_file = Path(tmp) / "mixed_truth.csv"
                m = mixed_truth(src)
                m.to_csv(truth_file, index=False)
                print(m.star_truth_class.value_counts().to_string())
            C.run(truth_file, table(name, out), min_matches=s["min_matches"], batch_cache=cache / name, slim=True, provenance=provenance_path(name, out))
            rec = json.loads(provenance_path(name, out).read_text())
            if s.get("mixed"):
                rec.update(derived_from=s["truth"], derivation=MIXED_RULE, derived_truth_sha256=rec["truth_sha256"])
            rec.update(truth_file=s["truth"], truth_sha256=C.sha256_file(src))
            provenance_path(name, out).write_text(json.dumps(rec, indent=1, sort_keys=True) + "\n")
            done[name] = rec
    return done


def compare(old: dict, new: dict) -> pd.DataFrame:
    """One row per (set, gate) of either evaluation: rows, usable, flagged, tp, fp, precision and recall of both and whether they are equal."""
    rows = []
    keys = ("rows", "usable", "flagged_wd", "true_wd", "tp", "fp", "wd_precision", "wd_recall")
    for s in sorted(set(old) | set(new)):
        for g in sorted(set(old.get(s, {})) | set(new.get(s, {}))):
            a, b = old.get(s, {}).get(g, {}), new.get(s, {}).get(g, {})
            r = dict(set=s, gate=g)
            for k in keys:
                r[f"{k}_old"], r[f"{k}_new"] = a.get(k), b.get(k)
            r["same"] = all(a.get(k) == b.get(k) for k in keys) and a.get("false_wd_by_origin") == b.get("false_wd_by_origin")
            rows.append(r)
    return pd.DataFrame(rows)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["check", "features", "collect", "compare"])
    ap.add_argument("files", nargs="*", type=Path, help="compare: OLD.json NEW.json")
    ap.add_argument("--dir", type=Path, default=COMMITTED)
    ap.add_argument("--out", type=Path, default=None, help="collect: the directory of the new tables; compare: a CSV of the comparison")
    ap.add_argument("--batch-cache", type=Path, default=None)
    ap.add_argument("--only", nargs="*", default=None, choices=list(SETS))
    a = ap.parse_args()
    if a.cmd == "check":
        problems = check(a.dir)
        for p in problems:
            print("PROBLEM", p)
        print(f"{'OK' if not problems else 'FAILED'}: {len(SETS)} crossmatch table(s) in {a.dir}")
        return 1 if problems else 0
    if a.cmd == "features":
        print(" ".join(features(a.dir)))
        return 0
    if a.cmd == "compare":
        old, new = (json.loads(Path(f).read_text()) for f in a.files)
        t = compare(old, new)
        if a.out:
            t.to_csv(a.out, index=False)
        cols = ["set", "gate", "usable_old", "usable_new", "tp_old", "tp_new", "fp_old", "fp_new", "same"]
        print(t[cols].to_string(index=False))
        print(f"{int(t.same.sum())} of {len(t)} (set, gate) rows identical")
        return 0
    if a.out is None or a.batch_cache is None:
        ap.error("collect needs --out and --batch-cache")
    t0 = RI.start()
    collect(a.out, a.batch_cache, a.only)
    RI.write(a.out, truth_inputs(a.only), t0=t0, note="Gaia DR3 crossmatch of the WD HR-gates truth lists")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
