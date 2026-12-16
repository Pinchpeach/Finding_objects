"""E1 post-hoc: the highest-p_qso STAR-truth objects of the E1 G cells (|b| >= 20), read from stored files only (0 requests).

Run from the repository root:  python -I v2/benchmark/lowlat_qso/results_2026-12-10_e1_posthoc/top_star_check.py
Prints, per G range, the number of train STAR objects (all |b| and |b| >= 20) and the three highest p_qso."""
import pandas as pd

TRUTH = "v2/benchmark/sdss_sky/truth.csv"
PROB = "v2/benchmark/lowlat_qso/results_2026-12-10_e1_e3/e1_derive/our_prob.csv"
GAIA = "v2/benchmark/sdss_sky/catalog_features/gaia_dr3_trd.csv.gz"
t = pd.read_csv(TRUTH, dtype={"benchmark_id": str, "specobjid": str})
p = pd.read_csv(PROB, dtype={"benchmark_id": str})
g = pd.read_csv(GAIA, dtype={"benchmark_id": str}, low_memory=False)[["benchmark_id", "phot_g_mean_mag"]]
d = t[t.benchmark_id.isin(p.benchmark_id)].merge(g, on="benchmark_id", how="left").merge(p[["benchmark_id", "p_qso", "fusion_class"]], on="benchmark_id")
star = d[d.truth_class == "STAR"]
for name, lo, hi in (("20-20.5", 20.0, 20.5), ("20.5-21", 20.5, 21.0)):
    cell = star[(star.phot_g_mean_mag >= lo) & (star.phot_g_mean_mag < hi)]
    hb = cell[cell.gal_b.abs() >= 20]
    print(f"G {name}: STAR all |b| = {len(cell)}, |b| >= 20 = {len(hb)}")
    print(hb.nlargest(3, "p_qso")[["benchmark_id", "phot_g_mean_mag", "gal_b", "p_qso", "fusion_class", "subclass", "zwarning"]].to_string(index=False))
