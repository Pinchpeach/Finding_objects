#!/usr/bin/env python3
"""Is the 2.65.0 M1 star result (R1: median Delta E 2.79, p90 7.45, n = 257) a property of its sample's spectral-type mix?  (review session, 2026-12-01 08:21, item 2; POST-HOC REPORT, no verdict is changed)

    python weight_m1_by_composition.py --out DIR

The M1 stars are the set B stars with a Legacy Surveys colour (``measure_real_spectra.py``); their spectral-type letter is the first letter of the SDSS ``subclass`` (O B A F G K M, else ``other``: white
dwarfs, carbon / CV stars, L, T ...; the rule of ``measure_real_spectra.py``).  The comparison sample is the 3,333 STAR rows of ``benchmark/sdss_sky`` (a pseudo-random subset of SDSS spectra on equal-area sky
cells, ZWARNING 0): the same letter rule gives its composition.  Every M1 star with a Delta E gets the weight  share_sky(letter) / share_M1(letter)  and the weighted median and p90 are taken.  A 90 %
interval comes from a stratified bootstrap (M1 stars resampled inside their letter, the sky composition resampled as a multinomial of its 3,333 stars; 4,000 draws, seed 20261201).

THE LINE, written before the weighted numbers were computed (the review session left "very different from Delta E ~ 3" open): the help text and the README say "typical Delta E ~ 3 for a star" (and M stars ~ 8).
That sentence is changed to per-type values when the weighted median is >= 4.0 (one unit above 3, the size of a just-noticeable step is 2.3) OR the weighted p90 is >= 10.0 (the line that R1 itself used).  Below both,
the sentence stays and only the composition is added to the notes.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
V2 = HERE.parents[1]
sys.path.insert(0, str(V2 / "benchmark"))
import run_info as RI  # noqa: E402

SEED, BOOT = 20261201, 4000
LETTERS = ["O", "B", "A", "F", "G", "K", "M", "other"]
LINE_MEDIAN, LINE_P90 = 4.0, 10.0


def letter(sub: pd.Series) -> pd.Series:
    first = sub.astype(str).str.strip().str[0].str.upper()
    return first.where(first.isin(list("OBAFGKM")), "other")


def wquantile(x: np.ndarray, w: np.ndarray, q: float) -> float:
    o = np.argsort(x, kind="mergesort")
    x, w = x[o], w[o]
    c = np.cumsum(w) - 0.5 * w
    return float(np.interp(q * w.sum(), c, x))


def weighted(x: np.ndarray, grp: np.ndarray, share_sky: dict) -> tuple[float, float]:
    n = pd.Series(grp).value_counts()
    w = np.array([share_sky.get(g, 0.0) / (n[g] / len(grp)) for g in grp])
    return wquantile(x, w, 0.5), wquantile(x, w, 0.9)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    t0 = RI.start()
    a.out.mkdir(parents=True, exist_ok=True)
    m1 = pd.read_csv(HERE / "results_container/m1/per_object.csv")
    m1 = m1[(m1.cls == "STAR") & m1.delta_e_pchip.notna()].copy()
    m1["letter"] = letter(m1.subclass)
    sky = pd.read_csv(V2 / "benchmark/sdss_sky/truth.csv")
    sky = sky[(sky.truth_class == "STAR") & (sky.zwarning == 0)].copy()
    sky["letter"] = letter(sky.subclass)
    setb = pd.read_csv(V2 / "benchmark/truth_data/ground_truth.csv")
    setb = setb[(setb.truth_class == "STAR") & (setb.zwarning == 0)].copy()
    setb["letter"] = letter(setb.subclass)
    comp = pd.DataFrame({"M1_n": m1.letter.value_counts(), "sdss_sky_n": sky.letter.value_counts(), "setB_n": setb.letter.value_counts()}).reindex(LETTERS).fillna(0).astype(int)
    for c in ("M1", "sdss_sky", "setB"):
        comp[f"{c}_share_pct"] = (100 * comp[f"{c}_n"] / comp[f"{c}_n"].sum()).round(2)
    by = m1.groupby("letter").delta_e_pchip.agg(n="size", median="median", p90=lambda x: float(np.percentile(x, 90))).reindex(LETTERS)
    comp = comp.join(by.rename(columns={"n": "M1_deltaE_n", "median": "M1_deltaE_median", "p90": "M1_deltaE_p90"}).round(3))
    comp.index.name = "spectral_letter"
    comp.to_csv(a.out / "composition.csv")
    share_sky = (comp.sdss_sky_n / comp.sdss_sky_n.sum()).to_dict()
    x, g = m1.delta_e_pchip.to_numpy(float), m1.letter.to_numpy()
    med0, p900 = float(np.median(x)), float(np.percentile(x, 90))
    wmed, wp90 = weighted(x, g, share_sky)
    # stratified bootstrap
    rng = np.random.default_rng(SEED)
    idx = {k: np.flatnonzero(g == k) for k in LETTERS if (g == k).any()}
    counts = comp.sdss_sky_n.to_numpy(float)
    meds, p90s = [], []
    for _ in range(BOOT):
        pick = np.concatenate([rng.choice(v, len(v), replace=True) for v in idx.values()])
        sk = rng.multinomial(int(counts.sum()), counts / counts.sum())
        sh = dict(zip(comp.index, sk / sk.sum()))
        m_, p_ = weighted(x[pick], g[pick], sh)
        meds.append(m_)
        p90s.append(p_)
    out = pd.DataFrame([
        dict(weights="none (as measured)", n=len(x), median=med0, p90=p900, median_lo90="", median_hi90="", p90_lo90="", p90_hi90=""),
        dict(weights="sdss_sky composition", n=len(x), median=wmed, p90=wp90, median_lo90=np.quantile(meds, 0.05), median_hi90=np.quantile(meds, 0.95), p90_lo90=np.quantile(p90s, 0.05), p90_hi90=np.quantile(p90s, 0.95)),
    ])
    out.round(3).to_csv(a.out / "weighted.csv", index=False)
    change = bool(wmed >= LINE_MEDIAN or wp90 >= LINE_P90)
    (a.out / "decision.txt").write_text(f"weighted median {wmed:.3f} (line {LINE_MEDIAN}), weighted p90 {wp90:.3f} (line {LINE_P90}): " + ("the help text and README sentence is changed to per-type values" if change else "the sentence stays") + "\n")
    with pd.option_context("display.width", 200):
        print(comp.to_string())
        print(out.round(3).to_string(index=False))
    print((a.out / "decision.txt").read_text())
    RI.write(a.out, inputs=[HERE / "results_container/m1/per_object.csv", V2 / "benchmark/sdss_sky/truth.csv", V2 / "benchmark/truth_data/ground_truth.csv"], t0=t0, note="review session 2026-12-01 item 2: M1 R1 re-weighted to the sdss_sky composition (post hoc, no verdict changed)", extra={"seed": SEED, "boot": BOOT, "line_median": LINE_MEDIAN, "line_p90": LINE_P90})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
