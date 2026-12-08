#!/usr/bin/env python3
"""M3b (PREREG_M3B_PATTERN_CONSTANTS_2026-12-06.md): a table of substitute r constants by detection pattern x morphology.  Photometry only: no label is read, nothing is collected.

    python m3b_pattern_constants.py --cones NAME=SCRATCH ... --arms NAME=arms.csv ... --out DIR [--m3-split M3_split.csv]

The objects, the split (half F / half E) and the r that is hidden are those of ``m3_stand_in_accuracy.py`` (M3): the independent objects of the 120 control cones of the calibration sample,
classified without a switch.  Per cell (pattern of the detected bands among g, i, z  x  Legacy Surveys type group) the constant is ``median(r_true - m_band)`` of half F (``none``: ``median(r_true)``),
``band`` = the first DETECTED band of z, i, g; a cell with fewer than 30 objects is left empty.  Half E only shows what the constants do (a description, not a validation: PREREG section 1).

Nothing here changes ``ls_bands.stand_in_r``, ``STAND_IN_OFFSETS`` or a default.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
V2 = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(V2 / "Preprocess"))
import dissect_ls_cones as D  # noqa: E402
import ls_bands as LB  # noqa: E402
import m3_stand_in_accuracy as M3  # noqa: E402
import run_info as RI  # noqa: E402
import stand_in_offsets as SO  # noqa: E402

PATTERNS = ("giz", "gi", "gz", "iz", "z", "i", "g", "none")
GROUPS = M3.GROUPS
MIN_CELL = M3.MIN_CELL
SNR_MIN = M3.SNR_MIN
USE_ORDER = ("z", "i", "g")  # the band that carries the constant: the first DETECTED one of these
P1_CELLS = {"giz": -1, "gz": -1, "iz": +1, "z": +1}  # sign of (constant - current z offset) predicted by P1 (opposite to the sign of the E residual of (a))
STATUSES = ("all_observed", "some_unobserved")


def band_of(pattern: str) -> str:
    """The band whose magnitude carries the constant of a pattern ('' for ``none``)."""
    return next((b for b in USE_ORDER if b in pattern), "")


def photometry_b(c: pd.DataFrame) -> pd.DataFrame:
    """M3's photometry plus what M3b needs: detection per band, the band that carries the constant, the status of the three bands (detected / observed but S/N < 3 / not observed)."""
    p = M3.photometry(c)
    for b in "giz":
        col = f"{M3.LS}nobs_{b}"
        if col not in c:
            raise SystemExit(f"column {col} is missing: the observed / not observed distinction needs it")
        p[f"nobs_{b}"] = M3._num(c, col)
        p[f"det_{b}"] = (p[f"snr_{b}"] >= SNR_MIN).to_numpy(bool)  # NaN (ivar <= 0) compares False
    for k in ("ra", "dec"):
        p[k] = pd.to_numeric(c[k], errors="coerce").to_numpy(float) if k in c else np.nan
    det = {b: p[f"det_{b}"].to_numpy(bool) for b in "giz"}
    p["pattern"] = ["".join(b for b in "giz" if det[b][k]) or "none" for k in range(len(p))]
    band = np.full(len(p), "", dtype=object)
    mag = np.full(len(p), np.nan)
    for b in USE_ORDER:
        take = (band == "") & det[b]
        band[take] = b
        mag[take] = p[f"m_{b}"].to_numpy()[take]
    p["u_band"], p["u_mag"] = band, mag
    lo = np.array([SO.WINDOW[b][0] if b else -np.inf for b in band])
    hi = np.array([SO.WINDOW[b][1] if b else np.inf for b in band])
    with np.errstate(invalid="ignore"):
        p["u_in_window"] = np.where(band == "", True, (mag >= lo) & (mag <= hi))  # ``none`` has no band, so no window
    unobs = {b: (~det[b]) & ~(p[f"nobs_{b}"].to_numpy(float) > 0) for b in "giz"}  # nobs = 0 or empty; a detected band is observed by definition
    for b in "giz":
        p[f"unobs_{b}"] = unobs[b]
    p["n_unobs"] = sum(unobs[b].astype(int) for b in "giz")
    p["status"] = np.where(p["n_unobs"] > 0, "some_unobserved", "all_observed")
    p["pop"] = p["r_true"].notna() & p["u_in_window"]
    return p


def load(cones: dict, arms: dict) -> pd.DataFrame:
    """The control-cone objects of M3 (same cones, same independent objects) with the M3b columns."""
    parts = []
    for task, root in cones.items():
        t = pd.read_csv(arms[task])
        for r in t[t.arm == "B_control"].itertuples():
            c = D.top_level(D.read_classified(Path(root) / "var" / "none" / r.region)).reset_index(drop=True)
            p = photometry_b(c)
            p.insert(0, "region", r.region)
            p.insert(0, "task", task)
            parts.append(p)
    return pd.concat(parts, ignore_index=True)


def _x(s: pd.DataFrame, pattern: str) -> pd.Series:
    """What the constant of a cell is the median of: ``r_true - m_band`` (``none``: ``r_true`` itself, an absolute magnitude)."""
    return s["r_true"] if pattern == "none" else s["r_true"] - s["u_mag"]


def constants(P: pd.DataFrame) -> pd.DataFrame:
    """One row per (pattern, group) of the objects ``P`` (population objects of one half): n and the median constant (empty below 30 objects)."""
    rows = []
    for pat in PATTERNS:
        for grp in GROUPS:
            s = P[(P.pattern == pat) & (P.group == grp)]
            x = _x(s, pat)
            rows.append(dict(pattern=pat, group=grp, kind="absolute" if pat == "none" else "offset", band=band_of(pat), n=len(s),
                             const=float(np.median(x)) if len(s) >= MIN_CELL else np.nan))
    return pd.DataFrame(rows)


def estimate(P: pd.DataFrame, table: pd.DataFrame, key=("pattern", "group")) -> np.ndarray:
    """r_hat = m_band + constant of the cell (``none``: the constant itself); NaN where the cell is empty."""
    m = P[list(key)].merge(table[list(key) + ["const"]], on=list(key), how="left")
    c = m["const"].to_numpy(float)
    return np.where(P["pattern"].to_numpy() == "none", c, P["u_mag"].to_numpy(float) + c)


def _resid_stats(x: np.ndarray, prefix: str = "") -> dict:
    s = M3.stats(x)
    if s["n"] < MIN_CELL:
        s = dict(n=s["n"], median=np.nan, p16=np.nan, p84=np.nan, width=np.nan)
    return {f"{prefix}{k}": v for k, v in s.items()}


def residual_table(E: pd.DataFrame, table: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Half E under the constants of half F: per cell, the residual of the new constant and (on the objects the present stand-in covers: the same objects) of ``stand_in_r``; then pooled rows.  Returns the table and ``E`` with the estimates."""
    E = E.copy()
    E["r_hat"] = estimate(E, table)
    E["res_new"] = E["r_hat"] - E["r_true"]
    E["res_a"] = np.where(E["in_window"] & E["m_a"].notna(), E["m_a"] - E["r_true"], np.nan)
    rows = []

    def block(s: pd.DataFrame, pat: str, grp: str):
        sa = s[s["res_a"].notna() & s["res_new"].notna()]
        rows.append(dict(pattern=pat, group=grp, **_resid_stats(s["res_new"].to_numpy(), "new_"), **_resid_stats(sa["res_new"].to_numpy(), "new_on_a_"), **_resid_stats(sa["res_a"].to_numpy(), "a_")))

    for pat in PATTERNS:
        for grp in GROUPS:
            block(E[(E.pattern == pat) & (E.group == grp) & E.res_new.notna()], pat, grp)
    for grp, mask in [(g, E.group == g) for g in GROUPS] + [("PSF+extended", E.group.isin(["PSF", "extended"]))]:
        block(E[mask & E.res_new.notna()], "ALL", grp)  # every pattern whose cell has a constant
    return pd.DataFrame(rows), E


def constants_table(F: pd.DataFrame, E: pd.DataFrame) -> pd.DataFrame:
    cf, ce = constants(F), constants(E)
    t = cf.rename(columns={"n": "n_F", "const": "const_F"}).merge(ce[["pattern", "group", "n", "const"]].rename(columns={"n": "n_E", "const": "const_E_stability_only"}), on=["pattern", "group"])
    t["diff_E_minus_F"] = t["const_E_stability_only"] - t["const_F"]
    return t


def status_table(P: pd.DataFrame, half: pd.DataFrame) -> pd.DataFrame:
    """Per half, pattern and group: the objects with a true r (any window), how many have a band that is not observed, which band, and the population (in the window)."""
    P = P.merge(half[["region", "half"]], on="region", how="left")
    d = P[P.r_true.notna()]
    rows = []
    for (h, pat, grp), s in d.groupby(["half", "pattern", "group"]):
        rows.append(dict(half=h, pattern=pat, group=grp, n_r_true=len(s), n_population=int(s["pop"].sum()), n_unobs_g=int(s.unobs_g.sum()), n_unobs_i=int(s.unobs_i.sum()),
                         n_unobs_z=int(s.unobs_z.sum()), n_some_unobserved=int((s.n_unobs > 0).sum())))
    return pd.DataFrame(rows)


def constants_by_status(F: pd.DataFrame, E: pd.DataFrame) -> pd.DataFrame:
    """The constants of a cell split by 'every band that is not detected was observed' / 'at least one band was not observed' (PREREG section 4); half E shows the residual under the F constant of the same cell and status."""
    rows = []
    for pat in PATTERNS:
        for grp in GROUPS:
            for st in STATUSES:
                f = F[(F.pattern == pat) & (F.group == grp) & (F.status == st)]
                e = E[(E.pattern == pat) & (E.group == grp) & (E.status == st)]
                if len(f) == 0 and len(e) == 0:
                    continue
                c = float(np.median(_x(f, pat))) if len(f) >= MIN_CELL else np.nan
                res = np.array([])
                if np.isfinite(c) and len(e):
                    res = (e["u_mag"].to_numpy(float) + c if pat != "none" else np.full(len(e), c)) - e["r_true"].to_numpy(float)
                rows.append(dict(pattern=pat, group=grp, status=st, n_F=len(f), const_F=c, n_E=len(e), **_resid_stats(res, "E_")))
    return pd.DataFrame(rows)


def cell_heterogeneity(F: pd.DataFrame) -> pd.DataFrame:
    """ADDENDUM 1, table 1 (half F, population objects): how concentrated and how region-dependent the objects of a cell are."""
    rows = []
    for pat in PATTERNS:
        for grp in GROUPS:
            s = F[(F.pattern == pat) & (F.group == grp)]
            if len(s) == 0:
                rows.append(dict(pattern=pat, group=grp, n=0))
                continue
            vc = s["region"].value_counts()
            x = _x(s, pat)
            byr = x.groupby(s["region"]).agg(["median", "size"])
            byr = byr[byr["size"] >= 10]
            q = byr["median"].quantile([0.25, 0.5, 0.75]) if len(byr) else None
            rows.append(dict(pattern=pat, group=grp, n=len(s), n_regions=int(s["region"].nunique()), top1_share=float(vc.iloc[0] / len(s)), top3_share=float(vc.head(3).sum() / len(s)),
                             n_regions_ge10=len(byr), region_median_of_const=float(q[0.5]) if q is not None else np.nan,
                             region_iqr_of_const=float(q[0.75] - q[0.25]) if q is not None and len(byr) > 2 else np.nan))
    return pd.DataFrame(rows)


def constants_boot(F: pd.DataFrame, ct: pd.DataFrame, n_boot: int = 2000, seed: int = 20261206) -> pd.DataFrame:
    """ADDENDUM 1, table 2: region-level bootstrap interval of the F constant (cells with >= 30 objects) and whether the E constant lies inside it."""
    regions = np.array(sorted(F["region"].unique()))
    rng = np.random.default_rng(seed)
    picks = rng.choice(len(regions), size=(n_boot, len(regions)), replace=True)
    rows = []
    for r in ct.itertuples():
        s = F[(F.pattern == r.pattern) & (F.group == r.group)]
        if len(s) < MIN_CELL:
            continue
        x = _x(s, r.pattern)
        per = {reg: g.to_numpy(float) for reg, g in x.groupby(s["region"])}
        empty = np.empty(0)
        meds = np.array([np.median(np.concatenate([per.get(regions[j], empty) for j in pick])) if any(len(per.get(regions[j], empty)) for j in pick) else np.nan for pick in picks])
        lo, hi = np.nanpercentile(meds, [2.5, 97.5])
        rows.append(dict(pattern=r.pattern, group=r.group, n_F=r.n_F, const_F=r.const_F, ci95_lo=float(lo), ci95_hi=float(hi), ci95_width=float(hi - lo),
                         const_E_stability_only=r.const_E_stability_only, E_inside_interval=bool(np.isfinite(r.const_E_stability_only) and lo <= r.const_E_stability_only <= hi)))
    return pd.DataFrame(rows)


def none_population(F: pd.DataFrame) -> pd.DataFrame:
    """ADDENDUM 1, table 3: the ``none`` objects of half F (g, i, z all below S/N 3, r detected)."""
    rows = []
    for grp in list(GROUPS) + ["all"]:
        s = F[(F.pattern == "none") & ((F.group == grp) | (grp == "all"))]
        if len(s) == 0:
            rows.append(dict(group=grp, n=0))
            continue
        q = np.percentile(s["r_true"], [5, 25, 50, 75, 95])
        rows.append(dict(group=grp, n=len(s), r_p05=q[0], r_p25=q[1], r_p50=q[2], r_p75=q[3], r_p95=q[4], snr_r_median=float(np.nanmedian(s["snr_r"])), n_regions=int(s["region"].nunique()),
                         share_density_sample=float((s["task"] == "density").mean()), share_some_unobserved=float((s["n_unobs"] > 0).mean())))
    return pd.DataFrame(rows)


def score(ct: pd.DataFrame, res: pd.DataFrame, status: pd.DataFrame, P: pd.DataFrame) -> pd.DataFrame:
    """P1-P5 of PREREG section 5, as the rule document defines them."""
    c = ct.set_index(["pattern", "group"])
    rows = []
    # P1: the sign of (constant - the present z offset) in the eight z cells
    judged = mism = 0
    detail = []
    for pat, sign in P1_CELLS.items():
        for grp in ("PSF", "extended"):
            k = c.loc[(pat, grp), "const_F"]
            if not np.isfinite(k):
                continue
            shift = k - LB.STAND_IN_OFFSETS["z"][grp]
            judged += 1
            bad = bool(np.sign(shift) != sign)
            mism += bad
            detail.append(f"{pat}/{grp} {shift:+.3f}{'' if not bad else ' (opposite)'}")
    rows.append(dict(id="P1", statement="the sign of c - z offset is negative for giz, gz and positive for iz, z (PSF, extended); at most one cell opposite", value=f"{judged} cells judged, {mism} opposite: " + "; ".join(detail),
                     holds=("not judged" if judged < 6 else bool(mism <= 1))))
    # P2: split-half agreement in the cells with >= 300 objects in both halves
    big = c[(c.n_F >= 300) & (c.n_E >= 300) & c.const_F.notna() & c.const_E_stability_only.notna()]
    d = (big.const_E_stability_only - big.const_F).abs()
    rows.append(dict(id="P2", statement="|c_F - c_E| <= 0.10 in every cell with >= 300 objects in both halves", value=f"{len(big)} cells, largest difference {d.max():.3f}" if len(big) else "no such cell",
                     holds=("not judged" if not len(big) else bool((d <= 0.10).all()))))
    # P3: E median residual near zero under the F constants
    r = res[(res.pattern != "ALL") & (res.new_n >= MIN_CELL)]
    lim = np.where(r.new_n >= 300, 0.10, 0.15)
    rows.append(dict(id="P3", statement="E median residual: |median| <= 0.10 (cells >= 300 objects) or <= 0.15 (30-299)", value=f"{len(r)} cells, largest |median| {r.new_median.abs().max():.3f}" if len(r) else "no cell",
                     holds=("not judged" if not len(r) else bool((r.new_median.abs() <= lim).all()))))
    # P4: the extended ``none`` cell is a prior, not an estimator
    z = res[(res.pattern == "none") & (res.group == "extended")]
    w = float(z.new_width.iloc[0]) if len(z) else np.nan
    rows.append(dict(id="P4", statement="extended 'none' cell: E residual width >= 0.8 mag", value=f"width {w:.3f}" if np.isfinite(w) else "cell empty", holds=("not judged" if not np.isfinite(w) else bool(w >= 0.8))))
    # P5: objects with a true r that have a band of g, i, z that is not observed
    d = P[P.r_true.notna()]
    share = float((d.n_unobs > 0).mean()) if len(d) else np.nan
    rows.append(dict(id="P5", statement="share of objects with a true r and at least one of g, i, z not observed < 0.03", value=f"{share:.4f} ({int((d.n_unobs > 0).sum())} of {len(d)})", holds=bool(share < 0.03)))
    return pd.DataFrame(rows)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cones", nargs="+", required=True)
    ap.add_argument("--arms", nargs="+", required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--m3-split", type=Path, default=None, help="split.csv of the M3 result: the split of this tool must equal it")
    a = ap.parse_args()
    t0 = RI.start()
    a.out.mkdir(parents=True, exist_ok=True)
    P = load(dict(x.split("=", 1) for x in a.cones), dict(x.split("=", 1) for x in a.arms))
    half = M3.split_regions(P.region.unique())
    if a.m3_split is not None:
        old = pd.read_csv(a.m3_split)
        if not (old[["region", "half", "sha256"]].reset_index(drop=True).equals(half[["region", "half", "sha256"]].reset_index(drop=True))):
            raise SystemExit(f"the split differs from {a.m3_split}: M3b must use the split of M3")
    half.to_csv(a.out / "split.csv", index=False)
    Q = P.merge(half[["region", "half"]], on="region", how="left")
    F, E = Q[(Q.half == "F") & Q["pop"]], Q[(Q.half == "E") & Q["pop"]]
    ct = constants_table(F, E)
    res, Er = residual_table(E, ct.rename(columns={"const_F": "const"}))
    stat = status_table(P, half)
    cs = constants_by_status(F, E)
    sc = score(ct, res, stat, P)
    ct.to_csv(a.out / "constants_F.csv", index=False)
    res.to_csv(a.out / "residuals_E.csv", index=False)
    stat.to_csv(a.out / "pattern_status.csv", index=False)
    cs.to_csv(a.out / "constants_by_status.csv", index=False)
    sc.to_csv(a.out / "predictions_scored.csv", index=False)
    cell_heterogeneity(F).to_csv(a.out / "cell_heterogeneity.csv", index=False)  # ADDENDUM 1 (after the first run): descriptive only
    constants_boot(F, ct).to_csv(a.out / "constants_F_boot.csv", index=False)
    none_population(F).to_csv(a.out / "none_population.csv", index=False)
    cols = ["region", "task", "ra", "dec", "group", "pattern", "status", "u_band", "u_mag", "r_true", "r_hat", "m_a", "a_r"]
    Er[cols].round(4).to_csv(a.out / "objects_E.csv.gz", index=False)
    print(f"regions {len(half)} (F {int((half.half == 'F').sum())}, E {int((half.half == 'E').sum())}); population (true r, in the window): F {len(F)}, E {len(E)}")
    print(ct.to_string(index=False))
    print(res.to_string(index=False))
    print(sc.to_string(index=False))
    RI.write_args(a, t0=t0)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
