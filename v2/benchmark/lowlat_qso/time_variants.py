#!/usr/bin/env python3
"""Wall time of one pipeline run per cone, ``V2_LS_BANDS`` variants against each other (speed condition of the r-less re-judgement: a variant may cost at most +10 % per cone).

    python time_variants.py --raw-root ROOT --raw-sub work --names n1 n2 ... --regions fields.csv --scratch SCR --variants none pzr_rc [--repeats 2] --out DIR

One run at a time (no parallel jobs: the processes would compete for the cores and the ratio would measure the contention).  The runs are the same command as ``ls_bands_variants.run_one``
(``pipeline.py --raw-dir ... --work ...`` with ``V2_LS_BANDS`` and ``V2_LOWLAT_QSO`` set by the variant), but the work folder is deleted after the run and nothing is kept.  The order inside a cone
alternates (none, variant / variant, none) with the cone and the repeat, so a file cache or a warming machine does not favour one variant; a first run of the first cone that is not recorded
warms the file cache.  Output: ``times.csv`` (one row per run), ``summary.csv`` (median seconds per variant; per variant the median and the mean of the paired ratio ``time(variant) / time(none)``
over (cone, repeat) with a 95 % interval over cones), ``run_info.json``.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
V2 = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
import ls_bands_variants as LV  # noqa: E402
import run_info as RI  # noqa: E402


def command(raw: Path, ra: float, dec: float, work: Path, radius: float) -> list:
    return [sys.executable, str(V2 / "pipeline.py"), "--raw-dir", str(raw), "--ra", str(ra), "--dec", str(dec), "--radius", f"{radius:g}", "--work", str(work)]


def timed_run(raw: Path, ra: float, dec: float, work: Path, radius: float, variant: str) -> float:
    ls, lowlat = LV.spec(variant)
    env = {k: v for k, v in os.environ.items() if k not in ("V2_LS_BANDS", "V2_LOWLAT_QSO")}
    env.update(V2_LS_BANDS=ls, V2_LOWLAT_QSO=lowlat)
    if work.exists():
        shutil.rmtree(work)
    t = time.perf_counter()
    r = subprocess.run(command(raw, ra, dec, work, radius), env=env, capture_output=True, text=True)
    dt = time.perf_counter() - t
    shutil.rmtree(work, ignore_errors=True)
    if r.returncode:
        raise SystemExit(f"pipeline failed (variant {variant}):\n{r.stderr[-1500:]}")
    return dt


def schedule(names: list, variants: list, repeats: int) -> list:
    """(cone, repeat, position, variant): the order of the variants inside a cone alternates with the cone and the repeat."""
    rows = []
    for i, name in enumerate(names):
        for rep in range(repeats):
            order = list(variants) if (i + rep) % 2 == 0 else list(reversed(variants))
            rows += [(name, rep, pos, v) for pos, v in enumerate(order)]
    return rows


def summarize(t: pd.DataFrame, base: str, seed: int = 20261206, boot: int = 2000) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    rows = []
    b = t[t.variant == base].set_index(["cone", "repeat"]).seconds
    for v, g in t.groupby("variant", sort=False):
        s = g.set_index(["cone", "repeat"]).seconds
        row = dict(variant=v, runs=len(s), median_seconds=float(s.median()), mean_seconds=float(s.mean()))
        if v != base:
            ratio = (s / b).dropna()
            per_cone = ratio.groupby(level=0).mean()
            cones = per_cone.index.to_numpy()
            bs = [per_cone.loc[rng.choice(cones, size=len(cones), replace=True)].mean() for _ in range(boot)]
            row.update(median_ratio=float(ratio.median()), mean_ratio=float(ratio.mean()), ratio_ci_low=float(np.percentile(bs, 2.5)), ratio_ci_high=float(np.percentile(bs, 97.5)))
        rows.append(row)
    return pd.DataFrame(rows)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--raw-root", type=Path, required=True)
    ap.add_argument("--raw-sub", default="work")
    ap.add_argument("--names", nargs="+", required=True)
    ap.add_argument("--regions", type=Path, required=True)
    ap.add_argument("--scratch", type=Path, required=True)
    ap.add_argument("--variants", nargs="+", default=["none", "pzr_rc"])
    ap.add_argument("--repeats", type=int, default=2)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    t0 = RI.start()
    a.out.mkdir(parents=True, exist_ok=True)
    fields = pd.read_csv(a.regions).set_index("name")

    def args_of(name):
        raw = sorted((a.raw_root / a.raw_sub / name / "raw").glob("*"))[0]
        return raw, float(fields.at[name, "ra"]), float(fields.at[name, "dec"]), (float(fields.at[name, "r"]) if "r" in fields.columns else 3.0)

    raw, ra, dec, rad = args_of(a.names[0])
    timed_run(raw, ra, dec, a.scratch / "warmup", rad, a.variants[0])  # not recorded: warms the file cache
    rows = []
    for name, rep, pos, v in schedule(a.names, a.variants, a.repeats):
        raw, ra, dec, rad = args_of(name)
        load1 = os.getloadavg()[0]
        rows.append(dict(cone=name, repeat=rep, position=pos, variant=v, seconds=timed_run(raw, ra, dec, a.scratch / "run", rad, v), load1_before=round(load1, 2)))
    t = pd.DataFrame(rows)
    t.to_csv(a.out / "times.csv", index=False)
    s = summarize(t, a.variants[0])
    s.to_csv(a.out / "summary.csv", index=False)
    print(s.to_string(index=False))
    RI.write_args(a, t0=t0)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
