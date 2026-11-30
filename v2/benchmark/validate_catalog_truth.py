#!/usr/bin/env python3
from __future__ import annotations
import argparse, json
from pathlib import Path
import numpy as np, pandas as pd
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent / "split_key"))
import frozen_split as FS  # noqa: E402

CLASSES = ("STAR", "GALAXY", "QSO")


def split_for(bid: str) -> str:
    """The plain hash split of a string (``cell:<n>`` of the sky benchmark).  NOT for the row-number ``benchmark_id`` of a truth table since 2.62.15: ``split_key/frozen_split.py`` looks the
    split of those up by the object's stable key (``--split-table``), so that renumbering a list does not move objects between splits."""
    return FS.hash_split(bid)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--truth", type=Path, required=True)
    p.add_argument("--catalog-root", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--allow-unbalanced", action="store_true")
    # 2.26.0: the DESI fusion-training set (benchmark/desi_fusion) is used for
    # training only; the SDSS / DESI external test splits stay the reference.
    p.add_argument("--split-all", choices=("train", "calibration", "test"), default=None)
    # 2.52.0: spatial split (SCIENTIFIC_REVIEW_2026-11-11 item 6.8).  Objects
    # sharing a value of this column (e.g. sky_cell of build_sdss_sky_truth.py)
    # land in the same split, so neighbouring objects -- same plate, depth and
    # extinction -- never sit on both sides (Roberts et al. 2017, Ecography 40, 913).
    p.add_argument("--split-column", default=None)
    # 2.62.15: the split by stable object key (benchmark/split_key/split_frozen.csv).  Default: the registered table whose truth file this is; ``legacy`` = the old SHA-256 of the
    # row-number benchmark_id (a truth file the registry does not know, e.g. a synthetic one in a test).
    p.add_argument("--split-table", default=None, choices=(*FS.TABLES, "legacy"))
    a = p.parse_args()
    truth = pd.read_csv(a.truth)
    a.out.mkdir(parents=True, exist_ok=True)
    if len(truth) == 0 or set(truth.truth_class) != set(CLASSES):
        raise AssertionError("truth set must be non-empty and contain exactly STAR/GALAXY/QSO")
    assert truth.benchmark_id.is_unique
    counts = truth.truth_class.value_counts().to_dict()
    if not a.allow_unbalanced:
        if len(set(counts.values())) != 1:
            raise AssertionError(f"truth classes must be balanced; got {counts}")
        expected_per_class = len(truth) // len(CLASSES)
        if len(truth) % len(CLASSES) or counts != {c: expected_per_class for c in CLASSES}:
            raise AssertionError(f"truth set size/classes inconsistent; rows={len(truth)}, counts={counts}")
    elif any(counts.get(c, 0) < 20 for c in CLASSES):
        raise AssertionError(f"unbalanced benchmark still requires >=20 examples per class; got {counts}")
    manifest = truth[["benchmark_id", "truth_class", "ra", "dec"]].copy()
    if a.split_all:
        manifest["split"] = a.split_all
    elif a.split_column:
        manifest["split"] = truth[a.split_column].astype(str).map(lambda v: split_for(f"cell:{v}"))
    else:
        table = a.split_table or FS.table_for_path(a.truth) or "legacy"
        if table == "legacy":
            print(f"split: {a.truth} is not a registered truth table: SHA-256 of the row-number benchmark_id (split_key/frozen_split.py)", file=sys.stderr)
            manifest["split"] = manifest.benchmark_id.map(split_for)  # legacy: only for a truth file that is not a registered table (see the message above)
        else:
            manifest["split"] = FS.assign(truth, table)  # the frozen split of the object's stable key; a new object gets the hash of its key
    reports = []
    files = sorted([*a.catalog_root.rglob("*_trd.csv"), *a.catalog_root.rglob("*_trd.csv.gz")])
    for f in files:
        cat = f.name.split("_trd.csv")[0]
        d = pd.read_csv(f, low_memory=False)
        present = set(d.benchmark_id.astype(str)) if len(d) else set()
        manifest[f"has_{cat}"] = manifest.benchmark_id.astype(str).isin(present)
        dup = int(d.benchmark_id.duplicated().sum()) if len(d) else 0
        bad_class = int((~d.truth_class.isin(CLASSES)).sum()) if len(d) and "truth_class" in d else 0
        bad_coord = 0
        sep_bad = 0
        sep_max = np.nan
        if len(d):
            for c in ("truth_ra", "truth_dec"):
                if c in d:
                    bad_coord += int(pd.to_numeric(d[c], errors="coerce").isna().sum())
            if "_sep_arcsec" in d:
                s = pd.to_numeric(d._sep_arcsec, errors="coerce")
                sep_max = float(s.max())
                if "match_threshold_arcsec" in d:
                    sep_bad = int((s > pd.to_numeric(d.match_threshold_arcsec, errors="coerce")).sum())
        matched = len(d)
        bad = bool(dup or bad_class or bad_coord or sep_bad)  # all zero when matched == 0
        use_for_model_validation = matched > 0 and not bad
        reports.append(
            {
                "catalog": cat,
                "matched": matched,
                "coverage_fraction": matched / len(truth),  # truth is non-empty (asserted above)
                "use_for_model_validation": use_for_model_validation,
                "exclusion_reason": (
                    "" if use_for_model_validation else ("validation_problem" if bad else "zero_coverage")
                ),
                "duplicates": dup,
                "bad_truth_class": bad_class,
                "bad_coordinates": bad_coord,
                "separation_violations": sep_bad,
                "max_sep_arcsec": sep_max,
                **{c: int((d.truth_class == c).sum()) if len(d) and "truth_class" in d else 0 for c in CLASSES},
            }
        )
    active_catalogs = [r["catalog"] for r in reports if r["use_for_model_validation"]]
    excluded_catalogs = [
        {
            "catalog": r["catalog"],
            "reason": r["exclusion_reason"],
            "matched": r["matched"],
            "coverage_fraction": r["coverage_fraction"],
        }
        for r in reports
        if not r["use_for_model_validation"]
    ]
    problems = [r["catalog"] for r in reports if r["exclusion_reason"] == "validation_problem"]
    pd.DataFrame(reports).to_csv(a.out / "catalog_validation.csv", index=False)
    manifest.to_csv(a.out / "benchmark_manifest.csv", index=False)
    split_counts = manifest.groupby(["split", "truth_class"]).size().unstack(fill_value=0)
    split_counts.to_csv(a.out / "split_counts.csv")
    selection = {
        "policy": "Catalogs with matched > 0 and no validation problem are used for model validation; zero-coverage catalogs are temporarily excluded.",
        "active_catalogs": active_catalogs,
        "excluded_catalogs": excluded_catalogs,
    }
    (a.out / "model_validation_catalogs.json").write_text(json.dumps(selection, indent=2) + "\n")
    meta = {
        "truth_rows": len(truth),
        "catalog_files": len(files),
        "invalid_catalogs": problems,
        "model_validation_catalogs": active_catalogs,
        "temporarily_excluded_catalogs": [x["catalog"] for x in excluded_catalogs],
        "label_leakage_policy": "truth_class/truth_source and spectroscopy truth identifiers are targets/metadata only; never classifier features",
        "coverage_policy": "preserve observed catalog coverage; no fabricated or duplicated detections; zero-coverage catalogs are excluded from model validation until usable coverage is demonstrated",
    }
    (a.out / "validation_summary.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(pd.DataFrame(reports).to_string(index=False))
    print(split_counts.to_string())
    if problems:
        raise SystemExit("Validation failed: " + ", ".join(problems))


if __name__ == "__main__":
    main()
