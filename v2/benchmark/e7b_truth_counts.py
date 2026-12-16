#!/usr/bin/env python3
"""Spectroscopic truth counts per field (STAR / GALAXY / QSO) for a list of independent-validation fields -- truth only, no label table is read.

    python e7b_truth_counts.py --root DIR_WITH_FIELD_FOLDERS --fields fields.txt --out DIR

``--root`` holds one folder per field with ``field.json`` and ``truth/*.csv.gz`` (the files of the ``validation-data`` branch, ``independent_fields_b/<field>/``).
The classes are those of ``score_independent_fields.truth_table`` (survey quality cuts, one object per 1" group, a group on which surveys disagree is dropped), so the numbers are the truth
objects that scoring would use; ``inside_*`` restricts them to the field's circle exactly as ``field_matches`` does (``radius_arcmin`` of ``field.json``), ``stored_*`` is everything the
truth files give.  ``objects*.csv.gz`` (our labels) are never opened.  Used to size the E7b new collection (PREREG draft of the research-direction session)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import run_info as RI  # noqa: E402
import score_independent_fields as SIF  # noqa: E402

CLASSES = ("QSO", "STAR", "GALAXY")


def field_counts(fdir: Path) -> dict:
    info = json.loads((fdir / "field.json").read_text())
    t, conflicts = SIF.truth_table(fdir / "truth")
    row = dict(field=fdir.name, ra=info["ra"], dec=info["dec"], radius_arcmin=info["radius_arcmin"], n_conflicts_dropped=int(conflicts))
    for c in CLASSES:
        row[f"stored_{c}"] = int((t["truth"] == c).sum()) if len(t) else 0
    if len(t):
        sep = np.hypot((t["ra"] - info["ra"]) * np.cos(np.radians(info["dec"])), t["dec"] - info["dec"]) * 60
        inside = t[sep <= info["radius_arcmin"]]
    else:
        inside = t
    for c in CLASSES:
        row[f"inside_{c}"] = int((inside["truth"] == c).sum()) if len(inside) else 0
    row["inside_total"] = int(sum(row[f"inside_{c}"] for c in CLASSES))
    return row


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--root", type=Path, required=True)
    ap.add_argument("--fields", type=Path, required=True, help="one field name per line")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    t0 = RI.start()
    names = [x.strip() for x in a.fields.read_text().splitlines() if x.strip()]
    if len(set(names)) != len(names):
        raise ValueError("the field list has duplicates")
    missing = [n for n in names if not (a.root / n / "field.json").exists()]
    if missing:
        raise FileNotFoundError(f"no field.json for {missing}")
    a.out.mkdir(parents=True, exist_ok=True)
    rows = [field_counts(a.root / n) for n in names]
    df = pd.DataFrame(rows)
    df.to_csv(a.out / "truth_counts.csv", index=False)
    RI.write(a.out, inputs=[a.fields], t0=t0, note="spectroscopic truth counts per field; no label table opened; input fields from validation-data (root: %s)" % a.root.name)
    print(df[["field", "inside_QSO", "inside_STAR", "inside_GALAXY", "stored_QSO", "stored_STAR", "stored_GALAXY"]].to_string(index=False))
    print(df[["inside_QSO", "inside_STAR", "inside_GALAXY", "stored_QSO", "stored_STAR", "stored_GALAXY"]].sum().to_dict())
    return 0


if __name__ == "__main__":
    sys.exit(main())
