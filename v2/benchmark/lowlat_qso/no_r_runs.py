#!/usr/bin/env python3
"""Run the r-free LS boosted model (PLAN_GBM_NO_R_2026-12-24.md) on the two stored samples of real r-less Legacy Surveys sky.

    python no_r_runs.py --arms ARMS.csv --raw ROOT --runs DIR [--mask-control [m1|m2]] [--variants none pzr_rc nor nor_pzr] [--jobs 4]

``--raw`` holds ``<region>/raw/<cone>/*.csv`` (validation-data, raw_archive/rless_confirm or rless_third).  ``--mask-control`` runs only the bricks with r and hides the
Legacy Surveys r columns first (``mask_r_cosmos.apply_mask``; m2: also the r of Pan-STARRS1 and SDSS): the labels with r are then the reference.  One ``classified_objects.csv`` per variant and region is kept.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
import mask_r_cosmos as M  # noqa: E402
import run_info as RI  # noqa: E402

SWITCH = "V2_LS_GBM_NO_R"
PZR = {"V2_LS_BANDS": "prior_zr,rchain_clean"}
VARIANTS = {"none": {}, "pzr_rc": PZR, "nor": {SWITCH: "on"}, "nor_pzr": PZR | {SWITCH: "on"}}
RADIUS_ARCMIN = 4.0


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--arms", type=Path, required=True)
    p.add_argument("--raw", type=Path, required=True)
    p.add_argument("--runs", type=Path, required=True)
    p.add_argument("--variants", nargs="+", default=list(VARIANTS), choices=list(VARIANTS))
    p.add_argument("--mask-control", nargs="?", const="m1", choices=M.MASKS)
    p.add_argument("--jobs", type=int, default=4)
    a = p.parse_args()
    t0 = RI.start()
    if SWITCH not in (M.B.V2 / "Preprocess" / "ls_gbm.py").read_text(encoding="utf-8"):
        raise SystemExit(f"this tree has no {SWITCH}: in a separate worktree apply results_2026-12-24_no_r_gbm/ls_gbm_no_r.patch and copy training/ls_gbm_no_r_model.npz to Preprocess/ (a proposal, not part of the classifier)")
    arms = pd.read_csv(a.arms)
    if a.mask_control:
        arms = arms[arms.arm == "B_control"]
    base = {k: v for k, v in os.environ.items() if not k.startswith("V2_")} | {"V2_CACHE": "0", "OMP_NUM_THREADS": "1"}
    a.runs.mkdir(parents=True, exist_ok=True)

    def one(r) -> None:
        todo = [v for v in a.variants if not (a.runs / v / r.region / "classified_objects.csv").exists()]
        if not todo:
            return
        (src,) = [d for d in (a.raw / r.region / "raw").iterdir() if d.is_dir()]
        with tempfile.TemporaryDirectory(dir=a.runs) as td:
            raw = Path(td) / src.name
            shutil.copytree(src, raw)
            if a.mask_control:
                M.apply_mask(raw, a.mask_control)
            for v in todo:
                subprocess.run([sys.executable, str(M.B.V2 / "pipeline.py"), "--raw-dir", str(raw), "--ra", str(r.ra), "--dec", str(r.dec), "--radius", f"{RADIUS_ARCMIN:g}", "--work", str(Path(td) / v)],
                               env=base | VARIANTS[v], check=True, timeout=3600, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                dst = a.runs / v / r.region / "classified_objects.csv"
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(Path(td) / v / "classified_objects.csv", dst)
                shutil.rmtree(Path(td) / v)

    with ThreadPoolExecutor(a.jobs) as ex:
        list(ex.map(one, list(arms.itertuples())))
    RI.write(a.runs, inputs=[a.arms], t0=t0, note=f"no_r_runs; variants {a.variants}; mask_control {a.mask_control}", env=base, replace_env=True)
    print("done", len(arms), a.variants)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
