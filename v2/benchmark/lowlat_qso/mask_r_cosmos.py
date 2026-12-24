#!/usr/bin/env python3
"""QSO labels of the opened COSMOS fields when the r band is taken away: the defaults against ``V2_LS_BANDS=prior_zr,rchain_clean`` (goal G3, exploratory; PLAN_MASK_R_COSMOS_2026-12-24.md).

    python mask_r_cosmos.py run   --tars TARS --runs RUNS [--jobs 3]
    python mask_r_cosmos.py score --base RUNS_DEV --runs RUNS --out OUT

``run`` classifies deep_cosmos_1-9 again from copies of the stored raw files with the r columns set to the values a source without r has: mask ``m1`` the Legacy Surveys r (``R_ONLY_MASK``), mask ``m2``
also the Pan-STARRS1 r (its own code -999, zero detections) and the SDSS r (empty).  Each mask is classified with the defaults and with the two switches.  ``score`` compares the QSO labels with the
Chandra type-1 AGN of the same objects; the magnitude bin and the truth of an object always come from the unmasked run (``--base``, the runs of ``score_bright_qso.py classify --set dev``).
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
import r_mask_columns as RMC  # noqa: E402
import run_info as RI  # noqa: E402
import score_bright_qso as B  # noqa: E402

PS1_MAGS = ["rMeanPSFMag", "rMeanPSFMagErr", "rMeanKronMag", "rMeanKronMagErr", "rMeanApMag", "rMeanApMagErr", "rMeanPSFMagStd"]  # -999 in every row with nr = 0
PS1_COUNTS = ["nr", "rMeanPSFMagNpt"]
SDSS_R = ["psfMag_r", "psfMagErr_r", "modelMag_r", "modelMagErr_r", "petroMag_r", "petroMagErr_r"]
MASKS = ("m1", "m2")
PAIR_ARCSEC = 0.5
VARIANTS = {"default": {}, "pzr_rc": {"V2_LS_BANDS": "prior_zr,rchain_clean"}, "nor": {"V2_LS_BANDS": "gbm_no_r"}, "nor_pzr": {"V2_LS_BANDS": "prior_zr,rchain_clean,gbm_no_r"}}


def _set(path: Path, values: dict) -> None:
    d = pd.read_csv(path, dtype=str, keep_default_na=False)
    missing = [c for c in values if c not in d]
    if missing and len(d):
        raise ValueError(f"{path.name}: no column {missing}")
    d.assign(**{c: v for c, v in values.items() if c in d}).to_csv(path, index=False)


def apply_mask(raw: Path, mask: str) -> None:
    def one(prefix: str, required: bool = True) -> Path | None:
        f = list(raw.glob(f"{prefix}_ra*.csv"))
        if not f and not required:
            return None  # the archive was missing at collection (rB_0367p197 has no SDSS file): no r to hide
        if len(f) != 1:
            raise ValueError(f"{raw}: {len(f)} files {prefix}_ra*.csv")
        return f[0]

    _set(one("desi_legacy"), {c: str(v) for c, v in RMC.R_ONLY_MASK.items()})
    if mask == "m2":
        for prefix, values in (("panstarrs1", {**dict.fromkeys(PS1_MAGS, "-999.0"), **dict.fromkeys(PS1_COUNTS, "0")}), ("sdss_dr18", dict.fromkeys(SDSS_R, ""))):
            if (f := one(prefix, required=False)) is not None:
                _set(f, values)


def run(a) -> None:
    from concurrent.futures import ThreadPoolExecutor

    t0 = RI.start()
    base = {k: v for k, v in os.environ.items() if not k.startswith("V2_")} | {"V2_CACHE": "0", "OMP_NUM_THREADS": "1"}
    centres = B.field_centres("dev")
    a.runs.mkdir(parents=True, exist_ok=True)
    for f in centres:
        if B.git_blob_id(a.tars / f"{f}.tar.gz") != B.BLOBS[f]:
            raise SystemExit(f"{f}: not the stored archive")

    def one(job) -> None:
        f, mask = job
        todo = [v for v in VARIANTS if not (a.runs / mask / v / f / "classified_objects.csv").exists()]
        if not todo:
            return
        with tempfile.TemporaryDirectory(dir=a.runs) as td:
            td = Path(td)
            with tarfile.open(a.tars / f"{f}.tar.gz") as z:
                z.extractall(td / "x", filter="data")
            (raw,) = [p for p in (td / "x" / "raw").iterdir() if p.is_dir()]
            apply_mask(raw, mask)
            ra, dec = centres[f]
            for v in todo:
                subprocess.run([sys.executable, str(B.V2 / "pipeline.py"), "--raw-dir", str(raw), "--ra", str(ra), "--dec", str(dec), "--radius", str(B.RADIUS_ARCMIN), "--work", str(td / v)],
                               env=base | VARIANTS[v], check=True, timeout=3600, stdout=subprocess.DEVNULL)
                dst = a.runs / mask / v / f / "classified_objects.csv"
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(td / v / "classified_objects.csv", dst)
        print(f, mask, flush=True)

    with ThreadPoolExecutor(a.jobs) as ex:
        list(ex.map(one, [(f, m) for m in MASKS for f in centres]))
    RI.write(a.runs, inputs=[a.tars / f"{f}.tar.gz" for f in centres], t0=t0, note=f"mask_r_cosmos run; variants {VARIANTS}", env=base, replace_env=True)


def labels_at(o: pd.DataFrame, x: pd.DataFrame) -> tuple[pd.Series, int]:
    """Class of the object of another run at the position of each object of ``o`` (the nearest within PAIR_ARCSEC, '' without one), and the number of QSO labels
    of that run that no object of ``o`` takes.  By position, not by ``object_id``: the masked magnitudes change a few associations, and the ids are numbered per run."""
    out = pd.Series("", index=o.index, dtype=object)
    m = B.nearest(o, x.ra, x.dec, PAIR_ARCSEC)
    m = m[~m.dup]
    out[m.index] = x.primary_class.to_numpy()[m.src.to_numpy(int)]
    return out, int(x.primary_class.drop(x.index[m.src.to_numpy(int)]).eq("QSO").sum())


def table(base: Path, runs: Path) -> tuple[pd.DataFrame, dict]:
    """One row per independent object of the unmasked run that is a type-1 AGN or a QSO label of any run: bin, truth and the label of every run; and the
    QSO labels of the masked runs on objects that the unmasked run does not have."""
    t = B.load_truth()
    rows, new = [], {}
    for f, c in B.field_centres("dev").items():
        o = B.load_field(base / f / "classified_objects.csv", f, c)
        r = pd.to_numeric(o.std_mag__ls_r, errors="coerce")
        d = o[["field", "object_id", "ra", "dec"]].assign(ls_r=r, r_bin="", truth="", original=o.primary_class)
        for name in B.BINS:
            k = B.in_bin(r, name)
            d.loc[k, "r_bin"] = name
            d.loc[k, "truth"] = B.truth_pairs(o[k], t)
        for m in MASKS:
            for v in VARIANTS:
                x = B.load_field(runs / m / v / f / "classified_objects.csv", f, c)
                d[f"{m}_{v}"], n = labels_at(d, x)
                new[f"{m}_{v}"] = new.get(f"{m}_{v}", 0) + n
        lab = [c for c in d if c == "original" or c.startswith(MASKS)]
        rows.append(d[d.truth.eq("TYPE1") | d[lab].eq("QSO").any(axis=1)])
    return pd.concat(rows, ignore_index=True), new


def summary(d: pd.DataFrame) -> dict:
    d = d[~d.truth.eq("DUP")]
    lab = [c for c in d if c == "original" or c.startswith(MASKS)]
    res = {}
    for n in [*B.BINS, "all"]:
        s = d if n == "all" else d[d.r_bin.eq(n)]
        t1 = s.truth.eq("TYPE1")
        res[n] = {"type1": int(t1.sum())}
        for c in lab:
            q, q0 = s[c].eq("QSO"), s.original.eq("QSO")
            res[n][c] = {"labels": int(q.sum()), "purity": B.rate(int((q & t1).sum()), int(q.sum())), "recall": B.rate(int((q & t1).sum()), int(t1.sum())),
                         "lost_type1": int((q0 & t1 & ~q).sum()), "gained_type1": int((q & t1 & ~q0).sum()), "lost_goes_to": s.loc[q0 & t1 & ~q, c].value_counts().to_dict()}
        for m in MASKS:
            a, b = s[f"{m}_default"].eq("QSO"), s[f"{m}_pzr_rc"].eq("QSO")
            res[n][f"{m}_pairs"] = {k: [int((b & ~a & w).sum()), int((a & ~b & w).sum()), B.exact_mcnemar(int((b & ~a & w).sum()), int((a & ~b & w).sum()))] for k, w in (("type1", t1), ("not_type1", ~t1))}
    return res


def score(a) -> None:
    t0 = RI.start()
    d, new = table(a.base, a.runs)
    a.out.mkdir(parents=True, exist_ok=True)
    d.to_csv(a.out / "objects.csv.gz", index=False, compression={"method": "gzip", "mtime": 0})
    res = summary(d) | {"labels_on_new_objects": new}
    (a.out / "summary.json").write_text(json.dumps(res, indent=1) + "\n")
    RI.write(a.out, inputs=[a.base, a.runs, B.MX.TRUTH], t0=t0, note="mask_r_cosmos score")
    print("labels on objects the unmasked run does not have:", new)
    for n, b in res.items():
        if n == "labels_on_new_objects":
            continue
        print(n, "type1", b["type1"])
        for k, v in b.items():
            if k != "type1":
                print("   ", k, v if k.endswith("pairs") else f"{v['purity']['k']}/{v['labels']} purity {v['purity']['value']} recall {v['recall']['value']} lost {v['lost_type1']} {v['lost_goes_to']} gained {v['gained_type1']}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("run")
    p.add_argument("--tars", type=Path, required=True)
    p.add_argument("--runs", type=Path, required=True)
    p.add_argument("--jobs", type=int, default=3)
    p = sub.add_parser("score")
    p.add_argument("--base", type=Path, required=True)
    p.add_argument("--runs", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    {"run": run, "score": score}[a.cmd](a)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
