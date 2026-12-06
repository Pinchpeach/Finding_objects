#!/usr/bin/env python3
"""M3 (PROGRAM_OWN_CRITERIA_2026-12-06 section 10.3): how well does a stand-in r magnitude recover the r that was measured?  Photometry only: no label is read, nothing is collected.

    python m3_stand_in_accuracy.py --cones NAME=SCRATCH ... --arms NAME=arms.csv ... --out DIR [--k 15] [--boot 2000] [--seed 20261206]

The objects are the independent objects (``dissect_ls_cones.top_level``) of the control cones (``B_control`` of ``arms.csv``) of the calibration sample, classified without a switch
(``SCRATCH/var/none/<region>/classified_objects.csv``, as ``stand_in_offsets.py`` reads them).  The rules (split, population, estimators, metrics, how G1-G4 are scored) are in
``PREREG_M3_STAND_IN_ACCURACY_2026-12-06.md`` and were committed before this tool ran on the data.

For every object whose r was observed with S/N >= 3 and whose stand-in band (the first of z, i, g with a positive flux, as ``ls_bands.stand_in_r`` takes it) lies in the window in which the
offsets of ``ls_bands.STAND_IN_OFFSETS`` were measured (``stand_in_offsets.WINDOW``), r is hidden and three estimates are made:

  (a) ``ls_bands.stand_in_r``                    the present stand-in (called, not re-implemented)
  (b) g - i interpolation                          r - i = alpha + beta (g - i), per Legacy Surveys type group, g and i detected (S/N >= 3)
  (c) kNN imputation (a baseline that does not ask why a band is missing)   r - i from the median of the k nearest objects in (g - i, i - z, z - W1, W1 - W2, z)

The control cones are split in two by the SHA-256 of the region name: the coefficients of (b) and the neighbours of (c) come from half F only, every residual is measured on half E.
(a) was measured (offsets) on all 120 cones, so it is in-sample on E: that favours (a) and is stated, not corrected.
"""

from __future__ import annotations

import argparse
import hashlib
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.spatial import cKDTree

HERE = Path(__file__).resolve().parent
V2 = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(V2 / "Preprocess"))
import dissect_ls_cones as D  # noqa: E402
import faint_class_prior as FCP  # noqa: E402
import ls_bands as LB  # noqa: E402
import run_info as RI  # noqa: E402
import stand_in_offsets as SO  # noqa: E402

LS = SO.LS
SNR_MIN = 3.0
MIN_CELL = 30  # a cell with fewer objects is left empty
K_DEFAULT = 15
BOOT_DEFAULT = 2000
SEED_DEFAULT = 20261206
R_EDGES = FCP.R_EDGES  # the class-fraction table: 0.5 mag bins of the OBSERVED r (``faint_class_prior``)
MAG_EDGES = (-np.inf, 18.0, 20.0, 21.0, 22.0, np.inf)  # the QSO fraction table (``qso_options.MAG_EDGES``; a test compares the two)
Z_BINS = [(-np.inf, 21.0), (21.0, 21.5), (21.5, 22.0), (22.0, 22.7), (22.7, np.inf)]
ZBIN_ORDER = ["<21", "21-21.5", "21.5-22", "22-22.7", ">=22.7", "no_z"]
GROUPS = ("extended", "PSF", "other")
METHODS = ("a", "b", "c")


def group_of(typ: pd.Series) -> np.ndarray:
    t = typ.astype(str).str.strip().str.upper().to_numpy()
    return np.where(np.isin(t, SO.EXTENDED), "extended", np.where(t == "PSF", "PSF", "other"))


def _num(d: pd.DataFrame, col: str) -> np.ndarray:
    return pd.to_numeric(d[col], errors="coerce").to_numpy(float) if col in d else np.full(len(d), np.nan)


def ab(flux: np.ndarray, trans: np.ndarray) -> np.ndarray:
    """Dereddened AB magnitude of a positive flux in nanomaggies (a transmission that is not a positive number counts as 1, as in ``ls_bands.stand_in_r``)."""
    t = np.where(np.isfinite(trans) & (trans > 0), trans, 1.0)
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(flux > 0, 22.5 - 2.5 * np.log10(flux / t), np.nan)


def zbin_label(m: float) -> str:
    """The z-magnitude bin (dereddened AB z) of an object: ``<21``, ``21-21.5``, ``21.5-22``, ``22-22.7``, ``>=22.7``; ``no_z`` where z has no positive flux."""
    if not np.isfinite(m):
        return "no_z"
    for lo, hi in Z_BINS:
        if lo <= m < hi:
            return f"<{hi:g}" if not np.isfinite(lo) else (f">={lo:g}" if not np.isfinite(hi) else f"{lo:g}-{hi:g}")
    return "no_z"


def photometry(c: pd.DataFrame) -> pd.DataFrame:
    """The columns this measurement needs from the Legacy Surveys row of every object (``c`` is a classified table with the prefixed Legacy Surveys columns)."""
    out = pd.DataFrame(index=c.index)
    out["group"] = group_of(c[f"{LS}type"]) if f"{LS}type" in c else np.full(len(c), "other")
    for b in ("g", "r", "i", "z", "w1", "w2"):
        f, iv, t = _num(c, f"{LS}flux_{b}"), _num(c, f"{LS}flux_ivar_{b}"), _num(c, f"{LS}mw_transmission_{b}")
        out[f"m_{b}"] = ab(f, t)
        with np.errstate(invalid="ignore"):
            out[f"snr_{b}"] = np.where(iv > 0, f * np.sqrt(np.where(iv > 0, iv, 0.0)), np.nan)
        out[f"seen_{b}"] = np.isfinite(iv) & (iv > 0)
    tr = _num(c, f"{LS}mw_transmission_r")
    tr = np.where(np.isfinite(tr) & (tr > 0), tr, 1.0)
    out["a_r"] = -2.5 * np.log10(tr)  # extinction in r: the class-fraction table is built on observed magnitudes (Codex review of 2.62.31)
    # the band that ``stand_in_r`` takes (the first of z, i, g with a positive flux) and its magnitude
    band = np.full(len(c), "", dtype=object)
    mb = np.full(len(c), np.nan)
    for b in ("z", "i", "g"):
        take = (band == "") & np.isfinite(out[f"m_{b}"].to_numpy())
        band[take] = b
        mb[take] = out[f"m_{b}"].to_numpy()[take]
    out["band"], out["m_band"] = band, mb
    out["m_a"] = LB.stand_in_r(c)  # method (a): the function itself
    lo = np.array([SO.WINDOW[b][0] if b else np.nan for b in band])
    hi = np.array([SO.WINDOW[b][1] if b else np.nan for b in band])
    with np.errstate(invalid="ignore"):
        out["in_window"] = (band != "") & (mb >= lo) & (mb <= hi)
    out["r_true"] = np.where(out["seen_r"] & (out["snr_r"] >= SNR_MIN), out["m_r"], np.nan)
    out["b_ok"] = (out["snr_g"] >= SNR_MIN) & (out["snr_i"] >= SNR_MIN)
    out["c_ok"] = np.isfinite(out[["m_g", "m_i", "m_z", "m_w1", "m_w2"]].to_numpy()).all(axis=1)
    out["combo"] = [("g" if g else "") + ("i" if i else "") + ("z" if z else "") or "-" for g, i, z in zip(out.snr_g >= SNR_MIN, out.snr_i >= SNR_MIN, out.snr_z >= SNR_MIN)]
    out["zbin"] = [zbin_label(m) for m in out["m_z"]]
    return out


def split_regions(regions) -> pd.DataFrame:
    """Half F (coefficients, neighbours) and half E (residuals): the regions sorted by the SHA-256 of their name, alternately F, E, F, E ... (fixed before any photometry was looked at)."""
    rg = sorted({str(r) for r in regions}, key=lambda r: (hashlib.sha256(r.encode()).hexdigest(), r))
    return pd.DataFrame(dict(region=rg, half=["F" if i % 2 == 0 else "E" for i in range(len(rg))], sha256=[hashlib.sha256(r.encode()).hexdigest() for r in rg]))


def load(cones: dict, arms: dict) -> pd.DataFrame:
    parts = []
    for task, root in cones.items():
        t = pd.read_csv(arms[task])
        for r in t[t.arm == "B_control"].itertuples():
            c = D.top_level(D.read_classified(Path(root) / "var" / "none" / r.region)).reset_index(drop=True)
            p = photometry(c)
            p.insert(0, "region", r.region)
            p.insert(0, "task", task)
            parts.append(p)
    return pd.concat(parts, ignore_index=True)


def fit_b(F: pd.DataFrame) -> pd.DataFrame:
    """r - i = alpha + beta (g - i), least squares, per group of half F (a group with fewer than MIN_CELL objects takes the fit of all groups)."""
    d = F[F.in_window & F.r_true.notna() & F.b_ok]
    rows = []
    for grp in list(GROUPS) + ["all"]:
        s = d if grp == "all" else d[d.group == grp]
        if len(s) < 2:
            rows.append(dict(group=grp, n=len(s), alpha=np.nan, beta=np.nan, rms=np.nan))
            continue
        x, y = (s.m_g - s.m_i).to_numpy(), (s.r_true - s.m_i).to_numpy()
        beta, alpha = np.polyfit(x, y, 1)
        rows.append(dict(group=grp, n=len(s), alpha=float(alpha), beta=float(beta), rms=float(np.sqrt(np.mean((y - alpha - beta * x) ** 2)))))
    return pd.DataFrame(rows)


def predict_b(P: pd.DataFrame, fit: pd.DataFrame) -> np.ndarray:
    f = fit.set_index("group")
    out = np.full(len(P), np.nan)
    for grp in GROUPS:
        use = grp if f.loc[grp, "n"] >= MIN_CELL else "all"
        m = (P.group == grp).to_numpy() & P.b_ok.to_numpy()
        out[m] = (P.m_i + f.loc[use, "alpha"] + f.loc[use, "beta"] * (P.m_g - P.m_i)).to_numpy()[m]
    return out


def _feat(P: pd.DataFrame) -> np.ndarray:
    return np.column_stack([P.m_g - P.m_i, P.m_i - P.m_z, P.m_z - P.m_w1, P.m_w1 - P.m_w2, P.m_z]).astype(float)


def predict_c(P: pd.DataFrame, F: pd.DataFrame, k: int) -> tuple[np.ndarray, pd.DataFrame]:
    """r - i from the median of the k nearest objects of half F (same type group; all groups together if the group has fewer than 2k), in standardised (g - i, i - z, z - W1, W1 - W2, z)."""
    tr = F[F.in_window & F.r_true.notna() & F.c_ok]
    out = np.full(len(P), np.nan)
    rows = []
    for grp in GROUPS:
        T = tr[tr.group == grp] if (tr.group == grp).sum() >= 2 * k else tr
        rows.append(dict(group=grp, n_train=int((tr.group == grp).sum()), trained_on=("group" if (tr.group == grp).sum() >= 2 * k else "all groups")))
        m = (P.group == grp).to_numpy() & P.c_ok.to_numpy()
        if not m.any() or len(T) < k:
            continue
        X = _feat(T)
        mu, sd = X.mean(axis=0), X.std(axis=0)
        sd = np.where(sd > 0, sd, 1.0)
        _, idx = cKDTree((X - mu) / sd).query((_feat(P[m]) - mu) / sd, k=k)
        y = (T.r_true - T.m_i).to_numpy()
        out[m] = P.m_i.to_numpy()[m] + np.median(y[idx], axis=1)
    return out, pd.DataFrame(rows)


def stats(x: np.ndarray) -> dict:
    x = np.asarray(x, float)
    x = x[np.isfinite(x)]
    if len(x) == 0:
        return dict(n=0, median=np.nan, p16=np.nan, p84=np.nan, width=np.nan)
    p16, med, p84 = np.percentile(x, [16, 50, 84])
    return dict(n=int(len(x)), median=float(med), p16=float(p16), p84=float(p84), width=float(p84 - p16))


def wrong_bin(est: np.ndarray, true: np.ndarray, a_r: np.ndarray, edges) -> np.ndarray:
    """1 where the estimate falls in another bin of the prior table than the measured r (both on the observed scale: dereddened + A_r)."""
    return (np.digitize(est + a_r, edges) != np.digitize(true + a_r, edges)).astype(float)


def summarize(d: pd.DataFrame, keys: list, methods=METHODS) -> pd.DataFrame:
    rows = []
    for key, g in (d.groupby(keys) if keys else [((), d)]):
        key = key if isinstance(key, tuple) else (key,)
        for m in methods:
            res = (g[f"r_{m}"] - g.r_true).to_numpy()
            s = stats(res)
            if keys and s["n"] < MIN_CELL:
                s = dict(n=s["n"], median=np.nan, p16=np.nan, p84=np.nan, width=np.nan)
            rows.append({**dict(zip(keys, key)), "method": m, **s})
    return pd.DataFrame(rows)


def _by_zbin(t: pd.DataFrame) -> pd.DataFrame:
    """Rows in the order of the z bins (a text sort would put ``<21`` after ``22-22.7``)."""
    t = t.assign(_o=t.zbin.map({z: i for i, z in enumerate(ZBIN_ORDER)})).sort_values(["_o"], kind="stable")
    return t.drop(columns="_o").reset_index(drop=True)


def measure(P: pd.DataFrame, half: pd.DataFrame, k: int = K_DEFAULT) -> dict:
    """Everything except the bootstrap: the objects of half E with the three estimates, and the tables."""
    P = P.merge(half[["region", "half"]], on="region", how="left")
    F, E = P[P.half == "F"], P[P.half == "E"].copy()
    fit = fit_b(F)
    E["r_a"] = E.m_a
    E["r_b"] = predict_b(E, fit)
    E["r_c"], knn = predict_c(E, F, k)
    ev = E[E.in_window & E.r_true.notna()].copy()
    sets = {"B2": ev[ev.r_a.notna() & ev.r_b.notna()], "C": ev[ev.r_a.notna() & ev.r_b.notna() & ev.r_c.notna()]}
    T = {"fit_b.csv": fit, "knn_train.csv": knn}
    pooled, byz, byc, wb = [], [], [], []
    for name, s in sets.items():
        methods = ("a", "b") if name == "B2" else METHODS
        for tab, dest in ((summarize(s, ["group"], methods), pooled), (summarize(s, ["group", "zbin"], methods), byz), (summarize(s, ["group", "combo"], methods), byc)):
            tab.insert(0, "set", name)
            dest.append(tab)
        allg = s[s.group.isin(["extended", "PSF"])]
        t = summarize(allg, [], methods)
        t.insert(0, "group", "PSF+extended")
        t.insert(0, "set", name)
        pooled.append(t)
        for edges_name, edges in (("R_EDGES", R_EDGES), ("MAG_EDGES", MAG_EDGES)):
            for grp, gg in [(g, s[s.group == g]) for g in ("extended", "PSF")] + [("PSF+extended", allg)]:
                for m in methods:
                    w = wrong_bin(gg[f"r_{m}"].to_numpy(), gg.r_true.to_numpy(), gg.a_r.to_numpy(), edges) if len(gg) else np.array([])
                    wb.append(dict(set=name, edges=edges_name, group=grp, method=m, n=len(gg), frac_other_bin=float(w.mean()) if len(w) else np.nan))
    ea = ev[ev.r_a.notna()]  # method (a) alone, every detection combination (where (b) and (c) do not apply)
    t = summarize(ea, ["group", "combo"], ("a",))
    t.insert(0, "set", "A_all")
    byc.append(t)
    T["residuals_pooled.csv"] = pd.concat(pooled, ignore_index=True)
    # one block per (set, group), its rows in z-bin order; an explicit loop, because ``groupby(...).apply`` of pandas 3 drops the grouping columns (the first run of 2026-12-06 08:12Z lost ``set`` and ``group`` that way)
    zt = pd.concat(byz, ignore_index=True)
    T["residuals_by_z.csv"] = pd.concat([_by_zbin(g) for _, g in zt.groupby(["set", "group"], sort=False)], ignore_index=True)
    T["residuals_by_combo.csv"] = pd.concat(byc, ignore_index=True)
    T["bin_change.csv"] = pd.DataFrame(wb)
    # where (b) and (c) apply, and G3: every E object with r observed (any S/N), z detected, in the z bin 22.0-22.7
    seen = E[E.seen_r & (E.snr_z >= SNR_MIN)]
    rows = []
    for zb in [z for z in ZBIN_ORDER if z in set(seen.zbin)]:
        for grp in ("extended", "PSF", "other", "all"):
            s = seen[(seen.zbin == zb) & ((seen.group == grp) | (grp == "all"))]
            rows.append(dict(zbin=zb, group=grp, n=len(s), frac_b_applies=float(s.b_ok.mean()) if len(s) else np.nan, frac_c_applies=float(s.c_ok.mean()) if len(s) else np.nan))
    T["application.csv"] = pd.DataFrame(rows)
    return dict(tables=T, E=E, ev=ev, sets=sets, seen=seen, fit=fit)


def _boot_stats(sets: dict, seen: pd.DataFrame, regions: np.ndarray, rng, boot: int) -> pd.DataFrame:
    """Statistics of the four predictions on boot resamples of the regions of half E."""
    idx = {n: {r: g.index.to_numpy() for r, g in s.groupby("region")} for n, s in sets.items()}
    idx_seen = {r: g.index.to_numpy() for r, g in seen.groupby("region")}
    out = []
    for _ in range(boot):
        pick = rng.choice(regions, size=len(regions), replace=True)
        row = {}
        b2 = sets["B2"].loc[np.concatenate([idx["B2"].get(r, np.empty(0, int)) for r in pick])]
        for grp in ("extended", "PSF"):
            g = b2[b2.group == grp]
            wa, wb_ = stats(g.r_a - g.r_true)["width"], stats(g.r_b - g.r_true)["width"]
            row[f"g1_ratio_{grp}"] = wb_ / wa if wa and np.isfinite(wa) else np.nan
        g = b2[b2.group == "PSF"]
        row["g2_median_a_psf"] = stats(g.r_a - g.r_true)["median"]
        row["g2_median_b_psf"] = stats(g.r_b - g.r_true)["median"]
        sn = seen.loc[np.concatenate([idx_seen.get(r, np.empty(0, int)) for r in pick])]
        z = sn[(sn.m_z >= 22.0) & (sn.m_z < 22.7)]
        row["g3_frac"] = float(z.b_ok.mean()) if len(z) else np.nan
        c = sets["C"].loc[np.concatenate([idx["C"].get(r, np.empty(0, int)) for r in pick])]
        c = c[c.group.isin(["extended", "PSF"])]
        wc, wb2 = stats(c.r_c - c.r_true)["width"], stats(c.r_b - c.r_true)["width"]
        row["g4_ratio_c_over_b"] = wc / wb2 if wb2 and np.isfinite(wb2) else np.nan
        if len(c):
            row["g4_diff_bin_c_minus_b"] = float(wrong_bin(c.r_c.to_numpy(), c.r_true.to_numpy(), c.a_r.to_numpy(), R_EDGES).mean() - wrong_bin(c.r_b.to_numpy(), c.r_true.to_numpy(), c.a_r.to_numpy(), R_EDGES).mean())
        else:
            row["g4_diff_bin_c_minus_b"] = np.nan
        out.append(row)
    return pd.DataFrame(out)


def score(res: dict, boot: pd.DataFrame) -> pd.DataFrame:
    """G1-G4 of PROGRAM_OWN_CRITERIA section 10.3, as the rule document defines them.  ``yes`` / ``no`` from the point estimates; the 95 % interval over the regions is reported next to it."""
    sets, seen, T = res["sets"], res["seen"], res["tables"]
    ci = lambda col: (float(np.nanpercentile(boot[col], 2.5)), float(np.nanpercentile(boot[col], 97.5))) if col in boot and boot[col].notna().any() else (np.nan, np.nan)
    fmt = lambda col: "[{:.3f}, {:.3f}]".format(*ci(col))
    b2, c = sets["B2"], sets["C"][sets["C"].group.isin(["extended", "PSF"])]
    rows = []
    # G1: with g and i detected, the width of (b) is at most half the width of (a), for PSF and for extended objects
    r = {}
    for grp in ("extended", "PSF"):
        g = b2[b2.group == grp]
        wa, wb = stats(g.r_a - g.r_true)["width"], stats(g.r_b - g.r_true)["width"]
        r[grp] = wb / wa if wa and np.isfinite(wa) else np.nan
    rows.append(dict(id="G1", statement="g and i detected: width(b) <= 0.5 width(a), PSF and extended", value=f"ratio PSF {r['PSF']:.3f}, extended {r['extended']:.3f}",
                     ci95=f"PSF {fmt('g1_ratio_PSF')}, extended {fmt('g1_ratio_extended')}", holds=bool(r["PSF"] <= 0.5 and r["extended"] <= 0.5)))
    # G2: PSF objects: median residual of (a) positive, (b) within 0.1 mag
    g = b2[b2.group == "PSF"]
    ma, mb = stats(g.r_a - g.r_true)["median"], stats(g.r_b - g.r_true)["median"]
    rows.append(dict(id="G2", statement="PSF: median(a) > 0 and |median(b)| <= 0.1", value=f"median(a) {ma:+.3f}, median(b) {mb:+.3f}",
                     ci95=f"a {fmt('g2_median_a_psf')}, b {fmt('g2_median_b_psf')}", holds=bool(ma > 0 and abs(mb) <= 0.1)))
    # G3: z 22.0-22.7: (b) applies to less than 60 % of the objects (E objects with r observed, any S/N, z detected)
    z = seen[(seen.m_z >= 22.0) & (seen.m_z < 22.7)]
    f3 = float(z.b_ok.mean()) if len(z) else np.nan
    rows.append(dict(id="G3", statement="z 22.0-22.7: share of objects where (b) applies < 0.60", value=f"{f3:.3f} (n={len(z)})", ci95=fmt("g3_frac"), holds=bool(f3 < 0.60)))
    # G4: (c) has about the width of (b) (within 20 %) and does not change the table cell any differently (interval of the difference includes 0)
    wc, wb = stats(c.r_c - c.r_true)["width"], stats(c.r_b - c.r_true)["width"]
    d = (wrong_bin(c.r_c.to_numpy(), c.r_true.to_numpy(), c.a_r.to_numpy(), R_EDGES).mean() - wrong_bin(c.r_b.to_numpy(), c.r_true.to_numpy(), c.a_r.to_numpy(), R_EDGES).mean()) if len(c) else np.nan
    lo, hi = ci("g4_diff_bin_c_minus_b")
    rows.append(dict(id="G4", statement="(c) vs (b): width ratio in 0.8-1.2 and the interval of the wrong-cell difference includes 0", value=f"width ratio {wc / wb:.3f}, wrong-cell difference (c-b) {d:+.4f}",
                     ci95=f"ratio {fmt('g4_ratio_c_over_b')}, difference {fmt('g4_diff_bin_c_minus_b')}", holds=bool(0.8 <= wc / wb <= 1.2 and lo <= 0 <= hi)))
    return pd.DataFrame(rows)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cones", nargs="+", required=True)
    ap.add_argument("--arms", nargs="+", required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--k", type=int, default=K_DEFAULT)
    ap.add_argument("--boot", type=int, default=BOOT_DEFAULT)
    ap.add_argument("--seed", type=int, default=SEED_DEFAULT)
    a = ap.parse_args()
    t0 = RI.start()
    a.out.mkdir(parents=True, exist_ok=True)
    P = load(dict(x.split("=", 1) for x in a.cones), dict(x.split("=", 1) for x in a.arms))
    half = split_regions(P.region.unique())
    half.to_csv(a.out / "split.csv", index=False)
    res = measure(P, half, a.k)
    for name, t in res["tables"].items():
        t.to_csv(a.out / name, index=False)
    boot = _boot_stats(res["sets"], res["seen"], np.array(sorted(res["E"].region.unique())), np.random.default_rng(a.seed), a.boot)
    sc = score(res, boot)
    sc.to_csv(a.out / "predictions_scored.csv", index=False)
    cols = ["region", "task", "group", "combo", "zbin", "m_z", "m_i", "m_g", "a_r", "r_true", "r_a", "r_b", "r_c"]
    res["ev"][cols].round(4).to_csv(a.out / "objects_E.csv.gz", index=False)
    print(f"regions {len(half)} (F {int((half.half == 'F').sum())}, E {int((half.half == 'E').sum())}); objects with r observed at S/N >= 3 in the window: F {int(((P.merge(half, on='region').half == 'F') & P.in_window & P.r_true.notna()).sum())}, E {len(res['ev'])}")
    print(res["tables"]["fit_b.csv"].to_string(index=False))
    print(res["tables"]["residuals_pooled.csv"].to_string(index=False))
    print(sc.to_string(index=False))
    RI.write_args(a, t0=t0)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
