"""EXPLORATION (not a decision; PREREG ADDENDUM 2b): how stable is the pre-registered RUWE choice when whole cones are drawn again?

The choice itself is ``decide_dr4_gaia.py ruwe`` (one pass over the 36 ruwe_cal cones).  This re-applies the same rule (``ruwe_candidates`` + ``choose_ruwe`` of that tool, nothing re-implemented)
to 2000 draws of the 36 cones with replacement, and to the 36 leave-one-cone-out samples.  Only Gaia files; no classification, truth table or label is read.
    python explore_ruwe_robustness.py PAIR_DIR > robustness.txt
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import decide_dr4_gaia as D  # noqa: E402

pair = Path(sys.argv[1])
names = list(pd.read_csv(Path(__file__).resolve().parents[1] / "regions_ruwe_cal.csv").name)
d3, d4, ids, info = D.read_ruwe_sample(pair, names)
by3 = {n: g for n, g in d3.groupby("region")}
by4 = {n: g for n, g in d4.groupby("region")}


def run(sel):
    t = D.ruwe_candidates(pd.concat([by3[n] for n in sel], ignore_index=True), pd.concat([by4[n] for n in sel], ignore_index=True), ids)
    c = D.choose_ruwe(t)
    return t.set_index("candidate"), c


base_t, base_c = run(names)
print("all 36 cones:", base_c["choice"], "positives with RUWE", base_c["n_positives_with_ruwe"])
rng = np.random.default_rng(20261205)
choices, diff_ba, diff_ca, rec = [], [], [], {k: [] for k in "abcd"}
for _ in range(2000):
    sel = [names[i] for i in rng.integers(0, len(names), len(names))]
    t, c = run(sel)
    choices.append(c["choice"] if c["conclusive"] else "none")
    for k in "abcd":
        rec[k].append(t.loc[k, "recall"])
    diff_ba.append(t.loc["b", "recall"] - t.loc["a", "recall"])
    diff_ca.append(t.loc["c", "recall"] - t.loc["a", "recall"])
s = pd.Series(choices).value_counts(normalize=True).sort_index()
print("cone bootstrap (2000 draws): share of draws that choose", {k: round(float(v), 3) for k, v in s.items()})
for k in "abc":
    print(f"  recall ({k}): median {np.nanmedian(rec[k]):.3f}, 95% of draws {np.nanpercentile(rec[k], 2.5):.3f}-{np.nanpercentile(rec[k], 97.5):.3f}")
print(f"  recall(b) - recall(a): median {np.nanmedian(diff_ba)*100:.1f} pp, 95% of draws {np.nanpercentile(diff_ba, 2.5)*100:.1f} to {np.nanpercentile(diff_ba, 97.5)*100:.1f} pp; share of draws with b > a: {np.mean(np.array(diff_ba) > 0):.3f}")
loo = [run([m for m in names if m != n])[1]["choice"] for n in names]
print("leave-one-cone-out choices:", pd.Series(loo).value_counts().to_dict())
pos = d4.assign(sid=pd.to_numeric(d4["source_id"], errors="coerce")).query("sid in @ids")
pos = D.bright(pos)
per = pos.groupby("region").size().sort_values(ascending=False)
print("positives with RUWE per cone: max", int(per.iloc[0]), f"({per.index[0]}), cones with none: {len(names) - len(per)}, top-3 share {per.iloc[:3].sum() / per.sum():.2f}")
