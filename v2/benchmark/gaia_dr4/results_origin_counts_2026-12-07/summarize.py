#!/usr/bin/env python3
"""Within-sample shares from the two origin-count tables (no new query).  Usage: python -I summarize.py [DIR]  (DIR defaults to this folder)."""
import sys
from pathlib import Path

import pandas as pd

D = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent
for q, what in (("q1", "Q1: random_index < 2,000,000 (all-sky random sample)"), ("q2", "Q2: gc_omegacen cone (6 arcmin)")):
    d = pd.read_csv(D / f"{q}_counts.csv", keep_default_na=False)
    n = int(d.n.sum())
    d["colour_origin_empty"] = d.colour_origin == ""
    print(f"## {what}: {len(d)} groups, sum n = {n}")
    by = d.groupby("astrometry_origin").n.sum().sort_values(ascending=False)
    emp = d[d.colour_origin_empty].groupby("astrometry_origin").n.sum().reindex(by.index, fill_value=0)
    out = pd.DataFrame({"n": by, "share_of_sample_%": (100 * by / n).round(2), "colour_origin_empty": emp, "empty_share_within_origin_%": (100 * emp / by).round(1)})
    print(out.to_string())
    print(f"colour_origin empty, all origins: {int(d[d.colour_origin_empty].n.sum())} = {100 * d[d.colour_origin_empty].n.sum() / n:.2f} % of the sample")
    g = d.groupby("g_photometry_origin").n.sum().sort_values(ascending=False)
    print("g_photometry_origin:", ", ".join(f"{k} {v} ({100 * v / n:.2f} %)" for k, v in g.items()))
    print()
