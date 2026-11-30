#!/usr/bin/env python3
"""Paired mask test: the same objects of full-band cones with the g, r and i columns of their Legacy Surveys rows zeroed, as in a z-only row (task "어", 2026-11-30; measurement only).

    python mask_ls_bands.py --root ROOT --regions fields_ls14.csv --truth lowlat_truth.csv.gz --names lq3_001 lq3_007 ... --out OUT

``ROOT/work/<region>/`` (base) and ``ROOT/work_s2/<region>/`` (``surveys2``) are the runs of ``dissect_ls_cones.py`` on the unchanged raw files.  For every region in ``--names`` this tool copies
the raw files, sets the columns that are zero in a real z-only row (``ZERO``: flux, inverse variance and number of observations of g, r, i, ``fiberflux_r``, ``fracflux_g`` / ``fracflux_r``) to
zero in the Legacy Surveys file, classifies the copy with the default switches and with ``V2_LOWLAT_QSO=surveys2`` (``pipeline.py --raw-dir``), and counts the QSO labels that are not on a
sample quasar in the four runs.  Same objects, same sky, same everything but the three bands: a change in the labels is the effect of the missing bands.  ``mask_test.csv`` also records
how many of the labels of the masked ``surveys2`` run have no magnitude prior (``prior_qso_magnitude`` = 1: no r magnitude).
"""

from __future__ import annotations

import argparse
import glob
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
V2 = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
import dissect_ls_cones as D  # noqa: E402
import run_info as RI  # noqa: E402

ZERO = ["flux_g", "flux_r", "flux_i", "flux_ivar_g", "flux_ivar_r", "flux_ivar_i", "nobs_g", "nobs_r", "nobs_i", "fiberflux_r", "fracflux_g", "fracflux_r"]  # zero in every row of a z-only cone (lq2_012)


def classify(raw: Path, ra: float, dec: float, work: Path, switches: str) -> None:
    if (work / "classified_objects.csv").exists():
        return
    env = dict(os.environ, V2_LOWLAT_QSO=switches)
    r = subprocess.run([sys.executable, str(V2 / "pipeline.py"), "--raw-dir", str(raw), "--ra", str(ra), "--dec", str(dec), "--radius", "3", "--work", str(work)], env=env, capture_output=True, text=True)
    if r.returncode:
        raise SystemExit(f"pipeline failed for {work}:\n{r.stderr[-1500:]}")


def n_labels(work: Path, truth: pd.DataFrame, ra: float, dec: float) -> tuple[int, pd.DataFrame]:
    c = pd.read_csv(work / "classified_objects.csv", low_memory=False)
    ids = D.sample_ids(c, truth, ra, dec, 3.0)
    lab = c[(c.primary_class == "QSO") & ~c.object_id.astype(str).isin(ids)]
    return len(lab), lab


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", type=Path, required=True)
    ap.add_argument("--regions", type=Path, required=True)
    ap.add_argument("--truth", type=Path, required=True)
    ap.add_argument("--names", nargs="+", required=True)
    ap.add_argument("--scratch", type=Path, default=None, help="where the masked raw copies and runs go (default ROOT/mask)")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    t0 = RI.start()
    scratch = a.scratch or a.root / "mask"
    a.out.mkdir(parents=True, exist_ok=True)
    fields = pd.read_csv(a.regions).set_index("name")
    truth = pd.read_csv(a.truth)
    rows = []
    for name in a.names:
        ra, dec = float(fields.at[name, "ra"]), float(fields.at[name, "dec"])
        raw = Path(glob.glob(str(a.root / "work" / name / "raw" / "*"))[0])
        dst = scratch / name / "raw" / raw.name
        if not dst.exists():
            shutil.copytree(raw, dst)
            f = glob.glob(str(dst / "desi_legacy_*.csv"))[0]
            d = pd.read_csv(f, low_memory=False)
            for c in ZERO:
                if c in d:
                    d[c] = 0
            d.to_csv(f, index=False)
        classify(dst, ra, dec, scratch / "work_m" / name, "")
        classify(dst, ra, dec, scratch / "work_m_s2" / name, "surveys2")
        r = dict(region=name)
        for tag, w in (("original_base", a.root / "work" / name), ("original_surveys2", a.root / "work_s2" / name), ("masked_base", scratch / "work_m" / name), ("masked_surveys2", scratch / "work_m_s2" / name)):
            r[tag], lab = n_labels(w, truth, ra, dec)
            if tag == "masked_surveys2":
                r["masked_surveys2_without_magnitude_prior"] = int((lab.prior_qso_magnitude >= 0.9999).sum())
            r["objects"] = len(pd.read_csv(w / "classified_objects.csv", usecols=["object_id"]))
        rows.append(r)
    t = pd.DataFrame(rows)
    tot = {"region": "all"}
    tot.update({k: int(t[k].sum()) for k in t.columns if k != "region"})
    t = pd.concat([t, pd.DataFrame([tot])], ignore_index=True)
    t["original_surveys2_per_1000"] = (1000 * t.original_surveys2 / t.objects).round(2)
    t["masked_surveys2_per_1000"] = (1000 * t.masked_surveys2 / t.objects).round(2)
    t.to_csv(a.out / "mask_test.csv", index=False)
    print(t.to_string(index=False))
    RI.write_args(a, ("root", "regions", "truth"), t0=t0, note="masked columns: " + " ".join(ZERO))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
