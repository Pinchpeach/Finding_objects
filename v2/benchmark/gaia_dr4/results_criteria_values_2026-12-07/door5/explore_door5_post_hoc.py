"""POST HOC (not a decision; after the verdict of ``door5`` was read, ADDENDUM 5h): why is the DR4 5-sigma flag share larger than DR3's?

Reads only the Gaia files of the D2-B cones and the adopted ``sigma.json``; no classification, no label.  Nothing here changes the verdict of ``fix_dr4_values.py door5``.
    python explore_door5_post_hoc.py D2_DIR > explore_post_hoc.txt
Two questions: (1) does centring C* on the median of its own G bin (the fit is on the scatter about that median) remove the excess? (2) is the excess in one value of ``astrometry_origin``?
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
V2 = HERE.parents[3]
sys.path[:0] = [str(V2 / "benchmark"), str(V2 / "Preprocess"), str(V2 / "benchmark/gaia_dr4")]
import decide_dr4_gaia as DG  # noqa: E402
import fix_dr4_values as F  # noqa: E402
import gaia_assumptions as GA  # noqa: E402

d2 = Path(sys.argv[1])
sig = json.load(open(HERE.parent / "sigma/sigma.json"))
names = sig["cones_B"]["used"]
f4, i4 = DG.read_scatter_sample(d2, names)
f3, i3 = F._read_dr3_for_reference(d2, i4["used"])
ga3 = GA.for_release("DR3")
s3 = lambda x: ga3.cstar_scatter(np.asarray(x, dtype=float))  # noqa: E731
pred4 = F.predict_from_fit(sig["fit"])
edges = np.asarray(F.HOST5_EDGES)
df4, df3 = pd.concat(f4, ignore_index=True), pd.concat(f3, ignore_index=True)
c4 = pd.to_numeric(df4["cstar_udf_dr4arg"], errors="coerce").to_numpy(float)
c3 = F.cstar_dr3(df3)
g4, g3 = (pd.to_numeric(d["phot_g_mean_mag"], errors="coerce").to_numpy(float) for d in (df4, df3))


def medians(g, c, frames):
    """Median C* per G bin of the isolated clean stars (the sample of the fit), >= 15 stars per bin."""
    st = DG.scatter_sample(frames)
    idx = np.digitize(st["G"].to_numpy(float), edges) - 1
    return np.array([np.median(st["cstar"].to_numpy(float)[idx == b]) if (idx == b).sum() >= 15 else np.nan for b in range(len(edges) - 1)])


m4 = medians(g4, c4, f4)
m3 = medians(g3, c3, [df3.assign(cstar_udf_dr4arg=c3)[["ra", "dec", "phot_g_mean_mag", "ruwe", "astrometry_origin", "cstar_udf_dr4arg"]]])


def centred(g, c, m):
    idx = np.digitize(g, edges) - 1
    ok = np.isfinite(g) & (idx >= 0) & (idx < len(edges) - 1)
    off = np.zeros(len(g))
    off[ok] = np.nan_to_num(m[idx[ok]], nan=0.0)
    return c - off


def line(tag, t4, t3):
    r = F.host5_compare(t4, t3, fit_range=(11.0, 20.5))
    a, p = r["all_bins"], r["pooled_evaluated_bins"]
    print(f"{tag:46s} bins evaluated {a['n_bins_evaluated']:2d}, in [0.5, 2] {a['n_bins_in_range']:2d}, pooled share DR3 {p['share_dr3']:.4f} DR4 {p['share_dr4']:.4f} ratio {p['ratio']:.2f}")
    return r


print("as run (not centred)")
base = line("all sources, |C*|/sigma > 5", F.host5_counts(g4, c4, pred4), F.host5_counts(g3, c3, s3))
print("(1) C* centred on the median of its own G bin (both releases)")
line("all sources, |C* - median|/sigma > 5", F.host5_counts(g4, centred(g4, c4, m4), pred4), F.host5_counts(g3, centred(g3, c3, m3), s3))
print("(2) by astrometry_origin of the DR4 source (DR3 has none): DR4 share / DR3 share of the as-run flag, bins G 14-19")
origin = df4["astrometry_origin"].astype("string").fillna("(null)").to_numpy()
t3 = F.host5_counts(g3, c3, s3)
sel3 = t3[(t3.g_lo >= 14.0) & (t3.g_hi <= 19.0)]
s3_share = sel3.k.sum() / sel3.n.sum()
print(f"DR3, all sources G 14-19: n {int(sel3.n.sum())}, flagged {int(sel3.k.sum())}, share {s3_share:.4f}")
for o in sorted(set(origin), key=lambda x: -(origin == x).sum()):
    m = origin == o
    t = F.host5_counts(g4[m], c4[m], pred4)
    s = t[(t.g_lo >= 14.0) & (t.g_hi <= 19.0)]
    if s.n.sum() >= 50:
        print(f"DR4 {o:28s}: n {int(s.n.sum()):6d}, flagged {int(s.k.sum()):5d}, share {s.k.sum() / s.n.sum():.4f}, ratio to DR3 {s.k.sum() / s.n.sum() / s3_share:.2f}")
    else:
        print(f"DR4 {o:28s}: n {int(s.n.sum()):6d} (< 50: no share)")
print("(3) median C* per G bin of the isolated clean stars: bin lo, DR3, DR4, sigma_DR4(G)")
for b in range(len(edges) - 1):
    if np.isfinite(m3[b]) or np.isfinite(m4[b]):
        print(f"  {edges[b]:5.1f} {m3[b]:9.4f} {m4[b]:9.4f} {float(pred4(np.array([edges[b] + 0.25]))[0]):8.5f}")
