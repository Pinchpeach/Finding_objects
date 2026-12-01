#!/usr/bin/env python3
"""Independent check of the candidate ``V2_LS_BANDS=knn_imaged,prior_z_qso`` on spectroscopic truth in Legacy Surveys DR10 bricks without r (task "터", 2026-11-30).

    python rless_confirm.py select  --bricks BRICKS_SLIM.csv.gz --tiles ../../Get_data/desi_dr1_tiles.csv.gz --out rless_confirm/        # arms, no data collected
    python rless_confirm.py collect --arms rless_confirm/arms.csv --scratch SCR [--jobs 3]       # blind pipeline cones + spectroscopy-only cones
    python rless_confirm.py truth   --arms ... --scratch SCR --out OUT                             # truth table from the spectroscopy cones
    python rless_confirm.py classify / score  (see ``PREREG_RLESS_CONFIRM_2026-11-30.md``)

Everything the rule says is in ``PREREG_RLESS_CONFIRM_2026-11-30.md`` (written and committed before ``collect`` was run).  ``select`` reads only the brick table and the DESI DR1 tile list:
no catalogue, no spectrum, no classification.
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

sys.path.insert(0, str(HERE))
import dissect_ls_cones as D  # noqa: E402  (top_level, read_classified: independent objects only, identifier columns as text)

TILE_RADIUS_DEG = 1.6  # DESI DR1 tile radius used for the arms: 1.7 deg holds every object (Get_data/footprint.py); 1.6 deg keeps the brick centre well inside
MIN_ABSB = 20.0
CONE_RADIUS_ARCMIN = 4.0  # the brick is 15' wide: a 4' cone around its centre lies inside it
CONTROL_MIN_SEP_DEG = 0.3  # a control brick is not a neighbour of an r-less brick
CONTROL_MAX_ZERO_FRAC_R = 0.05


def galactic_absb(ra, dec):
    r, d = np.radians(ra), np.radians(dec)
    x, y, z = np.cos(d) * np.cos(r), np.cos(d) * np.sin(r), np.sin(d)
    return np.abs(np.degrees(np.arcsin(-0.8676661490 * x - 0.1980763734 * y + 0.4559837762 * z)))


def sep_deg(ra1, dec1, ra2, dec2):
    a1, d1, a2, d2 = map(np.radians, (ra1, dec1, ra2, dec2))
    c = np.sin(d1) * np.sin(d2) + np.cos(d1) * np.cos(d2) * np.cos(a1 - a2)
    return np.degrees(np.arccos(np.clip(c, -1, 1)))


def min_tile_sep(ra, dec, tiles):
    out = np.empty(len(ra))
    tra, tde = np.radians(tiles.ra.values), np.radians(tiles.dec.values)
    a, d = np.radians(np.asarray(ra, float)), np.radians(np.asarray(dec, float))
    for k in range(0, len(a), 500):
        c = np.sin(d[k : k + 500, None]) * np.sin(tde[None, :]) + np.cos(d[k : k + 500, None]) * np.cos(tde[None, :]) * np.cos(a[k : k + 500, None] - tra[None, :])
        out[k : k + 500] = np.degrees(np.arccos(np.clip(c.max(axis=1), -1, 1)))
    return out


def select(a) -> int:
    t0 = RI.start()
    b = pd.read_csv(a.bricks)
    tiles = pd.read_csv(a.tiles)
    b = b[b.survey_primary.astype(bool)].copy()
    b["absb"] = galactic_absb(b.ra.values, b.dec.values)
    b = b[b.absb > MIN_ABSB].copy()
    b["pattern"] = ["".join(c for c, n in zip("griz", row) if n > 0) for row in zip(b.nexp_g, b.nexp_r, b.nexp_i, b.nexp_z)]
    b["tile_sep"] = min_tile_sep(b.ra.values, b.dec.values, tiles)
    b = b[b.tile_sep < TILE_RADIUS_DEG]
    arm_a = b[(b.nexp_r == 0) & (b.nexp_z > 0)].sort_values("brickname").copy()
    pool = b[(b.nexp_g > 0) & (b.nexp_r > 0) & (b.nexp_i > 0) & (b.nexp_z > 0) & (b.zero_frac_r < CONTROL_MAX_ZERO_FRAC_R)].copy()
    used, rows = set(), []
    for _, r in arm_a.iterrows():  # nearest unused control brick that is not a neighbour of any r-less brick (greedy, in brick-name order: no random numbers)
        s = sep_deg(r.ra, r.dec, pool.ra.values, pool.dec.values)
        far = np.array([sep_deg(p.ra, p.dec, arm_a.ra.values, arm_a.dec.values).min() >= CONTROL_MIN_SEP_DEG for p in pool.itertuples()]) if "far" not in locals() else far
        ok = far & ~pool.brickname.isin(used).values
        j = np.where(ok)[0][np.argmin(s[ok])]
        c = pool.iloc[j]
        used.add(c.brickname)
        rows.append(dict(arm="B_control", brickname=c.brickname, ra=c.ra, dec=c.dec, pattern=c.pattern, absb=round(c.absb, 2), tile_sep=round(c.tile_sep, 3), matched_to=r.brickname, matched_sep_deg=round(float(s[j]), 3)))
    A = pd.DataFrame(dict(arm="A_rless", brickname=arm_a.brickname, ra=arm_a.ra, dec=arm_a.dec, pattern=arm_a.pattern, absb=arm_a.absb.round(2), tile_sep=arm_a.tile_sep.round(3), matched_to="", matched_sep_deg=np.nan))
    out = pd.concat([A, pd.DataFrame(rows)], ignore_index=True)
    out["region"] = [("rA_" if x == "A_rless" else "rB_") + n for x, n in zip(out.arm, out.brickname)]
    a.out.mkdir(parents=True, exist_ok=True)
    out.to_csv(a.out / "arms.csv", index=False)
    print(out.groupby(["arm", "pattern"]).size().to_string())
    print(f"arms: A {len(A)} bricks, B {len(rows)} bricks -> {a.out / 'arms.csv'}")
    RI.write_args(a, ("bricks", "tiles"), t0=t0)
    return 0


def collect(a) -> int:
    """Blind pipeline cone (``V2_SKIP_COLLECTORS=blind``) and the spectroscopy-only cone of every brick of ``arms.csv``, once, in brick-name order; a re-run skips finished ones."""
    import os
    import subprocess
    import time
    from concurrent.futures import ThreadPoolExecutor

    t0 = RI.start()
    arms = pd.read_csv(a.arms)
    scr = a.scratch
    (scr / "logs").mkdir(parents=True, exist_ok=True)

    def one(r):
        work = scr / "work" / r.region
        if (work / "done.txt").exists():
            return
        t = time.time()
        env = dict(os.environ, V2_SKIP_COLLECTORS="blind")
        cmd = [sys.executable, str(V2 / "pipeline.py"), "--ra", str(r.ra), "--dec", str(r.dec), "--radius", str(CONE_RADIUS_ARCMIN), "--work", str(work)]
        if (work / "classified_objects.csv").exists() or work.exists() and any(work.glob("raw*")):  # a started run: only the archives that failed
            cmd += ["--retry-failed"]
        p = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=3600)
        (scr / "logs" / f"{r.region}.log").write_text(p.stdout[-6000:] + "\n" + p.stderr[-6000:])
        if p.returncode == 0 and (work / "classified_objects.csv").exists():
            (work / "done.txt").write_text(f"{time.time() - t:.0f} s\n")
        print(f"{r.region} rc={p.returncode} {time.time() - t:.0f} s", flush=True)

    with ThreadPoolExecutor(max(1, a.jobs)) as ex:
        list(ex.map(one, arms.itertuples()))
    flds = scr / "regions_for_spectra.csv"
    pd.DataFrame(dict(name=arms.region, ra=arms.ra, dec=arms.dec, kind="qso")).to_csv(flds, index=False)
    if not getattr(a, "no_spectra", False):
        subprocess.run([sys.executable, str(HERE / "collect_spectra.py"), "collect", "--regions", str(flds), "--out", str(scr / "spectra"), "--jobs", str(a.jobs), "--radius", str(CONE_RADIUS_ARCMIN)], check=False)
    RI.write_args(a, ("arms",), t0=t0)
    return 0


# --------------------------------------------------------------------------------------------------------------------------------------------- truth and scoring
CLASSES = ("STAR", "GALAXY", "QSO")
SEED = 20261130
CAP = 60
MATCH_ARCSEC = 1.5
NAMES_OF = {"A_rless": "rA_", "B_control": "rB_"}


def read_truth(spectra: Path, region: str) -> pd.DataFrame:
    """Spectral classes of the 4' cone of one brick: DESI DR1, SDSS DR18, LAMOST DR5, with the quality rule of the pre-registration (section 3)."""
    rows = []
    d = spectra / region
    for f in sorted(d.glob("*spectroscopy*_ra*.csv")):
        t = pd.read_csv(f, low_memory=False)
        if not len(t):
            continue
        name = f.name.lower()
        if "desi" in name:
            ok = t["OType"].astype(str).str.upper().isin(CLASSES) & pd.to_numeric(t["ZWARN"], errors="coerce").eq(0) & (pd.to_numeric(t["delChi2"], errors="coerce") >= 25)
            if "Type" in t.columns:
                ok &= t["Type"].astype(str).str.strip().eq("TGT")
            cls, src = t["OType"].astype(str).str.upper(), "DESI"
        elif "sdss" in name:
            ok = t["class"].astype(str).str.upper().isin(CLASSES) & pd.to_numeric(t["zwarning"], errors="coerce").eq(0)
            cls, src = t["class"].astype(str).str.upper(), "SDSS"
        elif "lamost" in name:
            ok = t["Class"].astype(str).str.upper().isin(CLASSES)
            cls, src = t["Class"].astype(str).str.upper(), "LAMOST"
        else:
            continue
        rows.append(pd.DataFrame(dict(region=region, source=src, ra=pd.to_numeric(t["ra"], errors="coerce"), dec=pd.to_numeric(t["dec"], errors="coerce"), truth=cls, ok=ok)))
    return pd.concat(rows, ignore_index=True) if rows else pd.DataFrame(columns=["region", "source", "ra", "dec", "truth", "ok"])


def nearest(ra, dec, cra, cdec):
    """Index of the nearest catalogue position and the separation in arcsec (flat sky, valid at 4')."""
    cosd = np.cos(np.radians(np.asarray(cdec, float)))
    out_i, out_s = [], []
    for a, d in zip(ra, dec):
        dx = (np.asarray(cra, float) - a) * np.cos(np.radians(d)) * 3600.0
        dy = (np.asarray(cdec, float) - d) * 3600.0
        r = np.hypot(dx, dy)
        j = int(np.argmin(r))
        out_i.append(j)
        out_s.append(float(r[j]))
    return np.array(out_i), np.array(out_s)


def truth_table(a) -> pd.DataFrame:
    """One row per spectroscopic object tied to a classified object of the default run: region, arm, object key, truth class (the pre-registered quality and agreement rules)."""
    arms = pd.read_csv(a.arms)
    rows, notes = [], []
    for r in arms.itertuples():
        c = D.top_level(D.read_classified(a.scratch / "none" / r.region))[["object_id", "ra", "dec", "primary_class"]]
        t = read_truth(a.scratch / "spectra", r.region)
        n_all = len(t)
        t = t[t.ok].copy()
        if not len(t):
            notes.append(dict(region=r.region, arm=r.arm, spectra=n_all, quality_ok=0, matched=0, conflicting=0))
            continue
        i, sep = nearest(t.ra.values, t.dec.values, c.ra.values, c.dec.values)
        t["sep"], t["object_id"] = sep, c.object_id.astype(str).values[i]
        t["ora"], t["odec"] = c.ra.values[i], c.dec.values[i]
        m = t[t.sep <= MATCH_ARCSEC]
        g = m.groupby("object_id").truth.agg(lambda s: s.iloc[0] if s.nunique() == 1 else None)
        conflicting = int(g.isna().sum())
        g = g.dropna()
        first = m.drop_duplicates("object_id").set_index("object_id").loc[g.index]
        out = pd.DataFrame(dict(region=r.region, arm=r.arm, object_id=g.index, truth=g.values, ra=first.ora.values, dec=first.odec.values, source=first.source.values))
        rows.append(out)
        notes.append(dict(region=r.region, arm=r.arm, spectra=n_all, quality_ok=len(t), matched=len(out), conflicting=conflicting))
    pd.DataFrame(notes).to_csv(a.out / "truth_counts_by_brick.csv", index=False)
    return pd.concat(rows, ignore_index=True) if rows else pd.DataFrame()


def draw_sample(T: pd.DataFrame) -> pd.DataFrame:
    """Section 3: up to CAP per class in arm A (random, fixed seed); arm B gets the same number per class from its own pool (the pre-registered rule)."""
    rng = np.random.default_rng(SEED)
    out = []
    n_a = {}
    for cls in CLASSES:
        pool = T[(T.arm == "A_rless") & (T.truth == cls)].sort_values(["region", "object_id"])
        k = min(CAP, len(pool))
        n_a[cls] = k
        out.append(pool.iloc[rng.permutation(len(pool))[:k]].assign(in_sample=True))
    for cls in CLASSES:
        pool = T[(T.arm == "B_control") & (T.truth == cls)].sort_values(["region", "object_id"])
        k = min(n_a[cls], len(pool))
        out.append(pool.iloc[rng.permutation(len(pool))[:k]].assign(in_sample=True))
    return pd.concat(out, ignore_index=True)


def wilson(k, n, z=1.96):
    if n == 0:
        return (np.nan, np.nan)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (c - h, c + h)


def mcnemar_exact(b, c):
    from math import comb

    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    return min(1.0, 2 * sum(comb(n, i) for i in range(k + 1)) / 2**n)


def labels_of(a, variant: str, region: str, S: pd.DataFrame) -> pd.Series:
    """The primary label of every sampled truth object of a region in one variant (nearest classified object within MATCH_ARCSEC of the default run's position)."""
    c = D.top_level(D.read_classified(a.scratch / variant / region))[["ra", "dec", "primary_class"]]
    i, sep = nearest(S.ra.values, S.dec.values, c.ra.values, c.dec.values)
    lab = np.where(sep <= MATCH_ARCSEC, c.primary_class.values[i], "NO_ROW")
    return pd.Series(lab, index=S.index)


def metrics(df: pd.DataFrame, lab: str, w=None) -> dict:
    acc = (df[lab] == df.truth).mean()
    q = df[lab] == "QSO"
    tq = df.truth == "QSO"
    prec = ((q & tq).sum() / q.sum()) if q.sum() else np.nan
    rec = ((q & tq).sum() / tq.sum()) if tq.sum() else np.nan
    out = dict(n=len(df), accuracy=acc, qso_labels=int(q.sum()), qso_true_labels=int((q & tq).sum()), qso_truth=int(tq.sum()), qso_precision=prec, qso_recall=rec)
    if w is not None:
        ww = df.truth.map(w).astype(float)
        den = ww[q].sum()
        out["qso_precision_natural"] = (ww[q & tq].sum() / den) if den else np.nan
    return out


def score(a) -> int:
    t0 = RI.start()
    a.out.mkdir(parents=True, exist_ok=True)
    T = truth_table(a)
    T.to_csv(a.out / "truth_objects_all.csv", index=False)
    S = draw_sample(T)
    S = S.reset_index(drop=True)
    total = T.groupby(["arm", "truth"]).size()
    S.to_csv(a.out / "sample_objects.csv", index=False)
    variants = [v for v in a.variants]
    for v in variants:
        parts = []
        for region, g in S.groupby("region"):
            parts.append(labels_of(a, v, region, g))
        S[f"label_{v}"] = pd.concat(parts).reindex(S.index)
    S.to_csv(a.out / "sample_with_labels.csv", index=False)
    rows, tests = [], []
    for arm, d in S.groupby("arm"):
        w = {c: total.get((arm, c), 0) / max(1, int((d.truth == c).sum())) for c in CLASSES}
        for v in variants:
            m = metrics(d, f"label_{v}", w)
            lo, hi = wilson(round(m["accuracy"] * m["n"]), m["n"])
            m.update(arm=arm, variant=v, acc_lo=lo, acc_hi=hi)
            plo, phi = wilson(m["qso_true_labels"], m["qso_labels"])
            rlo, rhi = wilson(m["qso_true_labels"], m["qso_truth"])
            m.update(prec_lo=plo, prec_hi=phi, rec_lo=rlo, rec_hi=rhi)
            rows.append(m)
        base = d["label_none"] == d.truth
        for v in variants:
            if v == "none":
                continue
            cand = d[f"label_{v}"] == d.truth
            b, c = int((base & ~cand).sum()), int((~base & cand).sum())
            tests.append(dict(arm=arm, variant=v, b_default_right_candidate_wrong=b, c_default_wrong_candidate_right=c, mcnemar_p=mcnemar_exact(b, c), objects_label_changed_in_sample=int((d["label_none"] != d[f"label_{v}"]).sum())))
    pd.DataFrame(rows).to_csv(a.out / "metrics_by_arm_variant.csv", index=False)
    pd.DataFrame(tests).to_csv(a.out / "mcnemar_by_arm_variant.csv", index=False)
    # bootstrap over bricks of the differences candidate - default
    rng = np.random.default_rng(SEED)
    boot = []
    for arm, d in S.groupby("arm"):
        regs = d.region.unique()
        by = {r: d[d.region == r] for r in regs}
        for v in variants:
            if v == "none":
                continue
            diffs = []
            for _ in range(2000):
                pick = rng.choice(regs, len(regs))
                x = pd.concat([by[r] for r in pick], ignore_index=True)
                m0, m1 = metrics(x, "label_none"), metrics(x, f"label_{v}")
                diffs.append((m1["accuracy"] - m0["accuracy"], m1["qso_precision"] - m0["qso_precision"], m1["qso_recall"] - m0["qso_recall"]))
            dd = np.array(diffs, float)
            q = lambda j: tuple(np.nanpercentile(dd[:, j], [2.5, 97.5]))  # noqa: E731
            m0, m1 = metrics(d, "label_none"), metrics(d, f"label_{v}")
            boot.append(dict(arm=arm, variant=v, d_accuracy=m1["accuracy"] - m0["accuracy"], d_accuracy_lo=q(0)[0], d_accuracy_hi=q(0)[1], d_qso_precision=m1["qso_precision"] - m0["qso_precision"], d_qso_precision_lo=q(1)[0], d_qso_precision_hi=q(1)[1], d_qso_recall=m1["qso_recall"] - m0["qso_recall"], d_qso_recall_lo=q(2)[0], d_qso_recall_hi=q(2)[1]))
    pd.DataFrame(boot).to_csv(a.out / "bootstrap_differences.csv", index=False)
    # label changes over every classified object
    ch = []
    arms = pd.read_csv(a.arms)
    for v in variants:
        if v == "none":
            continue
        for r in arms.itertuples():
            c0 = D.top_level(D.read_classified(a.scratch / "none" / r.region))
            c1 = D.top_level(D.read_classified(a.scratch / v / r.region))
            j = pd.DataFrame(dict(a=c0.primary_class.to_numpy(object), b=variant_labels(c0, c1))).dropna(subset=["b"])
            ch.append(dict(arm=r.arm, region=r.region, pattern=r.pattern, variant=v, objects=len(j), changed=int((j.a != j.b).sum()), qso_default=int((j.a == "QSO").sum()), qso_variant=int((j.b == "QSO").sum())))
    ch = pd.DataFrame(ch)
    ch.to_csv(a.out / "label_changes_by_brick.csv", index=False)
    tot = ch.groupby(["arm", "variant"])[["objects", "changed", "qso_default", "qso_variant"]].sum().reset_index()
    tot.to_csv(a.out / "label_changes_total.csv", index=False)
    with pd.option_context("display.width", 250, "display.max_columns", 30):
        print(pd.DataFrame(rows)[["arm", "variant", "n", "accuracy", "acc_lo", "acc_hi", "qso_labels", "qso_true_labels", "qso_truth", "qso_precision", "qso_recall", "qso_precision_natural"]].round(3).to_string(index=False))
        print(pd.DataFrame(tests).round(4).to_string(index=False))
        print(pd.DataFrame(boot).round(3).to_string(index=False))
        print(tot.to_string(index=False))
    RI.write_args(a, ("arms",), t0=t0)
    return 0


def explore(a) -> int:
    """NOT pre-registered (labelled as such in the results README): where the candidate acts.  QSO-label rate by Legacy Surveys z magnitude, QSO-label density, destinations of the removed labels,
    and the labels of every matched spectroscopic object without the per-class cap."""
    t0 = RI.start()
    a.out.mkdir(parents=True, exist_ok=True)
    arms = pd.read_csv(a.arms)
    area = np.pi * (CONE_RADIUS_ARCMIN / 60.0) ** 2 * len(arms[arms.arm == "A_rless"])  # deg^2 per arm (60 cones of 4')
    frames = []
    for r in arms.itertuples():
        full0 = D.top_level(D.read_classified(a.scratch / "none" / r.region))
        c0 = full0[["ra", "dec", "primary_class", "flux_z", "flux_ivar_r"]].copy()
        c0["cand"] = variant_labels(full0, D.top_level(D.read_classified(a.scratch / "ki_pzq" / r.region)))
        c0["arm"], c0["region"], c0["pattern"] = r.arm, r.region, r.pattern
        c0["flux_z"] = pd.to_numeric(c0.flux_z, errors="coerce")
        c0["flux_ivar_r"] = pd.to_numeric(c0.flux_ivar_r, errors="coerce")
        c0["z"] = 22.5 - 2.5 * np.log10(c0.flux_z.where(c0.flux_z > 0))
        frames.append(c0)
    Q = pd.concat(frames, ignore_index=True)
    Q["zbin"] = pd.cut(Q.z, [0, 19, 20, 21, 21.5, 22, 22.5, 23, 30])
    t = Q.groupby(["arm", "zbin"], observed=True).agg(objects=("z", "size"), qso_default=("primary_class", lambda s: (s == "QSO").sum()), qso_candidate=("cand", lambda s: (s == "QSO").sum())).reset_index()
    t["rate_default_pct"], t["rate_candidate_pct"] = (100 * t.qso_default / t.objects).round(2), (100 * t.qso_candidate / t.objects).round(2)
    t.to_csv(a.out / "qso_label_rate_by_z_mag.csv", index=False)
    rows = []
    for arm, d in Q.groupby("arm"):
        rem = d[(d.primary_class == "QSO") & (d.cand != "QSO")]
        rows.append(dict(arm=arm, area_deg2=round(area, 3), objects=len(d), qso_default=int((d.primary_class == "QSO").sum()), qso_candidate=int((d.cand == "QSO").sum()),
                         qso_default_per_deg2=round((d.primary_class == "QSO").sum() / area), qso_candidate_per_deg2=round((d.cand == "QSO").sum() / area),
                         removed=len(rem), removed_to_GALAXY=int((rem.cand == "GALAXY").sum()), removed_to_STAR=int((rem.cand == "STAR").sum()), removed_to_UNKNOWN=int((rem.cand == "UNKNOWN").sum()),
                         default_qso_with_r_observed_pct=round(100 * (d[d.primary_class == "QSO"].flux_ivar_r > 0).mean(), 1)))
    pd.DataFrame(rows).to_csv(a.out / "qso_label_density.csv", index=False)
    T = pd.read_csv(a.out / "truth_objects_all.csv")
    parts = {}
    for v in ("none", "ki_pzq"):
        res = []
        for region, g in T.groupby("region"):
            c = D.top_level(D.read_classified(a.scratch / v / region))[["ra", "dec", "primary_class", "flux_z"]]
            c = c.assign(flux_z=pd.to_numeric(c.flux_z, errors="coerce"))
            i, sep = nearest(g.ra.values, g.dec.values, c.ra.values, c.dec.values)
            z = 22.5 - 2.5 * np.log10(pd.Series(c.flux_z.values[i]).where(lambda s: s > 0))
            res.append(pd.DataFrame(dict(l=np.where(sep <= MATCH_ARCSEC, c.primary_class.values[i], "NO_ROW"), z=z.values), index=g.index))
        parts[v] = pd.concat(res).reindex(T.index)
    T["label_default"], T["label_candidate"], T["z_mag"] = parts["none"].l, parts["ki_pzq"].l, parts["none"].z
    T.to_csv(a.out / "truth_objects_uncapped_with_labels.csv", index=False)
    u = []
    for (arm, cls), g in T.groupby(["arm", "truth"]):
        u.append(dict(arm=arm, truth=cls, n=len(g), changed=int((g.label_default != g.label_candidate).sum()), acc_default=round((g.label_default == cls).mean(), 3), acc_candidate=round((g.label_candidate == cls).mean(), 3),
                      qso_labels_default=int((g.label_default == "QSO").sum()), qso_labels_candidate=int((g.label_candidate == "QSO").sum()), z_median=round(g.z_mag.median(), 2), z_p90=round(g.z_mag.quantile(0.9), 2),
                      n_z_gt_21p5=int((g.z_mag > 21.5).sum()), n_z_gt_22=int((g.z_mag > 22).sum())))
    pd.DataFrame(u).to_csv(a.out / "exploratory_uncapped_truth.csv", index=False)
    with pd.option_context("display.width", 250, "display.max_columns", 30):
        print(pd.DataFrame(rows).to_string(index=False))
        print(t.to_string(index=False))
        print(pd.DataFrame(u).to_string(index=False))
    RI.write_args(a, ("arms",), t0=t0)
    return 0


def reach(a) -> int:
    """How many spectroscopic objects the candidate can reach (the review of set B, 2026-11-30): ``prior_z_qso`` changes the QSO magnitude prior only where NO survey gives an r magnitude (Legacy Surveys,
    Pan-STARRS1, SDSS, Gaia G, in the order of ``qso_options.MAG_COLUMNS``) and r was not observed in the Legacy Surveys row; ``knn_imaged`` only where g, r and i are all unobserved (z only).  Counted on the
    independent objects of the default run, for every classified object and for the matched spectroscopic objects."""
    import importlib.util
    import os

    t0 = RI.start()
    os.environ.pop("V2_LS_BANDS", None)
    spec = importlib.util.spec_from_file_location("qso_options_reach", V2 / "Preprocess" / "qso_options.py")
    QO = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(QO)
    lsb = importlib.util.spec_from_file_location("ls_bands_reach", V2 / "Preprocess" / "ls_bands.py")
    LB = importlib.util.module_from_spec(lsb)
    lsb.loader.exec_module(LB)
    arms = pd.read_csv(a.arms)
    T = pd.read_csv(a.out / "truth_objects_all.csv")
    pop, sp = [], []
    for r in arms.itertuples():
        c = D.top_level(D.read_classified(a.scratch / "none" / r.region)).copy()
        num = lambda col: pd.to_numeric(c[col], errors="coerce") if col in c else pd.Series(np.nan, index=c.index)  # noqa: E731
        for col in list(c.columns):
            if col.startswith("desi_legacy_surveys_dr10__") or col in QO.MAG_COLUMNS:
                c[col] = pd.to_numeric(c[col], errors="coerce")
        r_default = QO.r_mag(c)
        zm = QO._ls_ab(c, "z")
        r_observed = LB.observed(c, "r")
        reach_prior = ~np.isfinite(r_default) & ~np.asarray(r_observed, bool) & np.isfinite(zm)
        reach_knn = np.asarray(LB.z_only(c), bool)
        c["reach_prior_z_qso"], c["reach_knn_imaged"] = reach_prior, reach_knn
        c["reach_any"] = reach_prior | reach_knn
        c["has_ls"] = c.get("catalogs", pd.Series("", index=c.index)).astype(str).str.contains("Legacy Surveys", regex=False)
        c["arm"], c["region"] = r.arm, r.region
        pop.append(c[["arm", "region", "ra", "dec", "primary_class", "has_ls", "reach_prior_z_qso", "reach_knn_imaged", "reach_any"]])
        g = T[T.region == r.region]
        if len(g):
            i, sep = nearest(g.ra.values, g.dec.values, c.ra.values, c.dec.values)
            sp.append(g.assign(has_ls=c.has_ls.values[i], reach_prior_z_qso=reach_prior[i], reach_knn_imaged=reach_knn[i], reach_any=(reach_prior | reach_knn)[i]))
    P = pd.concat(pop, ignore_index=True)
    S = pd.concat(sp, ignore_index=True)
    rows = []
    for arm, d in P.groupby("arm"):
        rows.append(dict(arm=arm, kind="all objects", cls="all", n=len(d), n_with_ls_row=int(d.has_ls.sum()), reach_prior_z_qso=int(d.reach_prior_z_qso.sum()), reach_knn_imaged=int(d.reach_knn_imaged.sum()), reach_any=int(d.reach_any.sum())))
        q = d[d.primary_class == "QSO"]
        rows.append(dict(arm=arm, kind="default QSO labels", cls="QSO", n=len(q), n_with_ls_row=int(q.has_ls.sum()), reach_prior_z_qso=int(q.reach_prior_z_qso.sum()), reach_knn_imaged=int(q.reach_knn_imaged.sum()), reach_any=int(q.reach_any.sum())))
    for (arm, cls), d in S.groupby(["arm", "truth"]):
        rows.append(dict(arm=arm, kind="matched spectroscopic objects", cls=cls, n=len(d), n_with_ls_row=int(d.has_ls.sum()), reach_prior_z_qso=int(d.reach_prior_z_qso.sum()), reach_knn_imaged=int(d.reach_knn_imaged.sum()), reach_any=int(d.reach_any.sum())))
    R = pd.DataFrame(rows)
    R.to_csv(a.out / "candidate_reach.csv", index=False)
    S.to_csv(a.out / "truth_objects_reach_flags.csv", index=False)
    with pd.option_context("display.width", 250, "display.max_columns", 30):
        print(R.to_string(index=False))
    a.out = a.out / "reach"
    RI.write_args(a, ("arms",), t0=t0)
    return 0


# ------------------------------------------------------------------------------------------------------------------------------ task "go": QSO-label density (pre-registered)
DENSITY_Z_LIMIT = 22.7  # dereddened Legacy Surveys AB z; r < 23 for a quasar with r - z ~ 0.3 (the median of the control-arm QSO labels with measured colours; PREREG_RLESS_DENSITY_2026-11-30.md)
DENSITY_LITERATURE = 304.0  # deg^-2 quasars to r < 23, Palanque-Delabrouille et al. 2016, A&A 587, A41, Sect. 6 (model mean; Table 5: 311 PLE, 296 PLE+LEDE)
# ls_w1_w2_color is AB (03_extract_features.py: 22.5 - 2.5 log10 of the dereddened Legacy Surveys fluxes); the W1 - W2 quasar cuts of the
# literature (Stern+2012 >= 0.8, Assef+2018) are Vega.  (W1 - W2)_Vega = (W1 - W2)_AB + (W2_AB_VEGA - W1_AB_VEGA) = AB + 0.640
# (Preprocess/qso_options.py W1_AB_VEGA 2.699, W2_AB_VEGA 3.339).  Codex review of 2.62.27: the descriptors compared AB values with Vega cuts.
W1W2_AB_TO_VEGA = 3.339 - 2.699
RULE = dict(k_default=3.0, k_candidate=1.5, m_relative=2.5, control_lo=0.4, control_hi=1.5, control_changed_frac=0.001, control_qso_lost_frac=0.05)  # the pre-registered thresholds
LS_TYPES = ("PSF", "REX", "EXP", "DEV", "SER")


def select_density(a) -> int:
    """New r-less bricks for the density check: |b| > 20 deg, no DESI footprint rule (no spectra are needed), the 60 bricks of ``--exclude`` (the spectroscopic check) are left out, then a seeded random draw;
    each is paired with the nearest unused all-band brick (same pairing rule as ``select``)."""
    t0 = RI.start()
    b = pd.read_csv(a.bricks)
    b = b[b.survey_primary.astype(bool)].copy()
    b["absb"] = galactic_absb(b.ra.values, b.dec.values)
    b = b[b.absb > MIN_ABSB].copy()
    b["pattern"] = ["".join(c for c, n in zip("griz", row) if n > 0) for row in zip(b.nexp_g, b.nexp_r, b.nexp_i, b.nexp_z)]
    used = set(pd.read_csv(a.exclude).brickname)
    pool_a = b[(b.nexp_r == 0) & (b.nexp_z > 0) & ~b.brickname.isin(used)].sort_values("brickname")
    rng = np.random.default_rng(a.seed)
    arm_a = pool_a.iloc[np.sort(rng.choice(len(pool_a), a.n, replace=False))].copy()
    all_rless = b[(b.nexp_r == 0) & (b.nexp_z > 0)]
    pool_b = b[(b.nexp_g > 0) & (b.nexp_r > 0) & (b.nexp_i > 0) & (b.nexp_z > 0) & (b.zero_frac_r < CONTROL_MAX_ZERO_FRAC_R) & ~b.brickname.isin(used)].copy()
    far = np.array([sep_deg(p.ra, p.dec, all_rless.ra.values, all_rless.dec.values).min() >= CONTROL_MIN_SEP_DEG for p in pool_b.itertuples()])
    rows = []
    taken = set()
    for _, r in arm_a.iterrows():
        sep = sep_deg(r.ra, r.dec, pool_b.ra.values, pool_b.dec.values)
        ok = far & ~pool_b.brickname.isin(taken).values
        j = np.where(ok)[0][np.argmin(sep[ok])]
        c = pool_b.iloc[j]
        taken.add(c.brickname)
        rows.append(dict(arm="B_control", brickname=c.brickname, ra=c.ra, dec=c.dec, pattern=c.pattern, absb=round(c.absb, 2), matched_to=r.brickname, matched_sep_deg=round(float(sep[j]), 3)))
    A = pd.DataFrame(dict(arm="A_rless", brickname=arm_a.brickname, ra=arm_a.ra, dec=arm_a.dec, pattern=arm_a.pattern, absb=arm_a.absb.round(2), matched_to="", matched_sep_deg=np.nan))
    out = pd.concat([A, pd.DataFrame(rows)], ignore_index=True)
    out["region"] = [f"{a.prefix}{'A' if x == 'A_rless' else 'B'}_" + n for x, n in zip(out.arm, out.brickname)]  # prefix "d": the density check (task "go"); "t": the third sample (task "do")
    a.out.mkdir(parents=True, exist_ok=True)
    out.to_csv(a.out / "arms.csv", index=False)
    print(out.groupby(["arm", "pattern"]).size().to_string())
    print("A dec < -30 (no Pan-STARRS1):", int((arm_a.dec < -30).sum()), "of", len(arm_a), "; pool of r-less bricks:", len(pool_a))
    RI.write_args(a, ("bricks", "exclude"), t0=t0)
    return 0


def _pos_key(c: pd.DataFrame) -> pd.Series:
    return c.ra.round(6).astype(str) + "," + c.dec.round(6).astype(str)


def variant_labels(c0: pd.DataFrame, c1: pd.DataFrame) -> np.ndarray:
    """The variant's ``primary_class`` for every row of the default output ``c0`` (NaN where the variant output has no such object).

    Matched on ``object_id`` when both outputs carry unique ids: Stage 1 (association) does not read the classification switches, so the same
    raw data give the same ids, and two objects at one rounded position stay apart.  A matched id whose position differs by more than 1e-5 deg
    means the association differed between the runs and stops the measurement.  Without ids, the position rounded to 1e-6 deg is the key and a
    position shared by two objects in either output is left unmatched (NaN) instead of handing one object's class to the other.
    Codex review of 2.62.27: the density sample has 42 such pairs (e.g. ``dB_3146m220``: a GALAXY and a STAR both read STAR); the earlier
    position match also explains the 85,289 / 85,334 counts of task "teo" (README 3)."""
    if "object_id" in c0 and "object_id" in c1:
        i0, i1 = pd.Index(c0.object_id.astype(str).to_numpy(object)), pd.Index(c1.object_id.astype(str).to_numpy(object))
        if not i0.duplicated().any() and not i1.duplicated().any():
            p1 = pd.DataFrame({"ra": c1.ra.to_numpy(float), "dec": c1.dec.to_numpy(float)}, index=i1).reindex(i0)
            off = np.hypot((p1.ra.to_numpy(float) - c0.ra.to_numpy(float)) * np.cos(np.radians(c0.dec.to_numpy(float))), p1.dec.to_numpy(float) - c0.dec.to_numpy(float))
            if np.nanmax(off, initial=0.0) > 1e-5:
                raise ValueError("object_id matches objects at different positions: the association differed between the two runs")
            return pd.Series(c1.primary_class.to_numpy(object), index=i1).reindex(i0).to_numpy(object)
    k0, k1 = pd.Index(_pos_key(c0).to_numpy(object)), pd.Index(_pos_key(c1).to_numpy(object))
    s1 = pd.Series(c1.primary_class.to_numpy(object), index=k1)
    s1 = s1[~s1.index.duplicated(keep=False)]
    out = s1.reindex(k0).to_numpy(object)
    out[k0.duplicated(keep=False)] = np.nan
    return out


def density_verdict(T: pd.DataFrame, cand0: str) -> pd.DataFrame:
    """The pre-registered rules R0-R4 of ``PREREG_RLESS_DENSITY_2026-11-30.md`` on the table of ``density`` (rows: arm x variant)."""
    g = lambda arm, v: T[(T.arm == arm) & (T.variant == v)].iloc[0]  # noqa: E731
    A0, A1, B0, B1 = g("A_rless", "none"), g("A_rless", cand0), g("B_control", "none"), g("B_control", cand0)
    U = DENSITY_LITERATURE
    ver = [
        ("R0 control sanity: control default density within [%.1f, %.1f] x literature" % (RULE["control_lo"], RULE["control_hi"]), B0.qso_z_lt_limit_per_deg2, "%.0f-%.0f" % (RULE["control_lo"] * U, RULE["control_hi"] * U), RULE["control_lo"] * U <= B0.qso_z_lt_limit_per_deg2 <= RULE["control_hi"] * U),
        ("R1 default arm A density > %.1f x literature" % RULE["k_default"], A0.qso_z_lt_limit_per_deg2, "> %.0f" % (RULE["k_default"] * U), A0.qso_z_lt_limit_per_deg2 > RULE["k_default"] * U),
        ("R2 candidate arm A density <= %.1f x literature" % RULE["k_candidate"], A1.qso_z_lt_limit_per_deg2, "<= %.0f" % (RULE["k_candidate"] * U), A1.qso_z_lt_limit_per_deg2 <= RULE["k_candidate"] * U),
        ("R3 candidate arm A density <= %.1f x control default" % RULE["m_relative"], A1.qso_z_lt_limit_per_deg2, "<= %.0f" % (RULE["m_relative"] * B0.qso_z_lt_limit_per_deg2), A1.qso_z_lt_limit_per_deg2 <= RULE["m_relative"] * B0.qso_z_lt_limit_per_deg2),
        ("R4a control objects changed by the candidate <= %.2f %%" % (100 * RULE["control_changed_frac"]), B1.changed_vs_default, "<= %.0f" % (RULE["control_changed_frac"] * B1.objects), B1.changed_vs_default <= RULE["control_changed_frac"] * B1.objects),
        ("R4b control QSO labels lost <= %.0f %%" % (100 * RULE["control_qso_lost_frac"]), B1.qso_lost, "<= %.0f" % (RULE["control_qso_lost_frac"] * B0.qso_labels), B1.qso_lost <= RULE["control_qso_lost_frac"] * B0.qso_labels),
    ]
    V = pd.DataFrame(ver, columns=["rule", "measured", "threshold", "pass"])
    V["pass"] = V["pass"].astype(bool)
    V["measured"] = V["measured"].astype(float).round(2)  # display only: "pass" was decided on the unrounded value
    return V


def density(a) -> int:
    """QSO-label density of the default and of the candidate in both arms (task "go"): pre-registered rule in ``PREREG_RLESS_DENSITY_2026-11-30.md``; descriptors of the objects the candidate changes."""
    t0 = RI.start()
    a.out.mkdir(parents=True, exist_ok=True)
    arms = pd.read_csv(a.arms)
    area_each = np.pi * (CONE_RADIUS_ARCMIN / 60.0) ** 2
    frames = []
    for r in arms.itertuples():
        c0 = D.top_level(D.read_classified(a.scratch / "none" / r.region))
        keep = ["object_id", "ra", "dec", "primary_class", "flux_z", "desi_legacy_surveys_dr10__mw_transmission_z", "desi_legacy_surveys_dr10__type", "ls_w1_w2_color", "ls_zw1_excess", "ls_z_w1_color", "flux_ivar_r"]
        c0 = c0[[k for k in keep if k in c0.columns]].copy()
        for v in a.variants:
            if v == "none":
                continue
            c0[f"label_{v}"] = variant_labels(c0, D.top_level(D.read_classified(a.scratch / v / r.region)))
        for col in ("flux_z", "desi_legacy_surveys_dr10__mw_transmission_z", "ls_w1_w2_color", "ls_zw1_excess", "ls_z_w1_color", "flux_ivar_r"):
            if col in c0:
                c0[col] = pd.to_numeric(c0[col], errors="coerce")
        t = c0.get("desi_legacy_surveys_dr10__mw_transmission_z", pd.Series(1.0, index=c0.index))
        t = t.where((t > 0) & (t <= 1.2), 1.0)
        c0["z_ab"] = 22.5 - 2.5 * np.log10((c0.flux_z / t).where(c0.flux_z > 0))
        c0["arm"], c0["region"], c0["pattern"], c0["dec_brick"] = r.arm, r.region, r.pattern, r.dec
        frames.append(c0)
    Q = pd.concat(frames, ignore_index=True)
    T = density_table(Q, arms, a.variants, area_each)
    DENSITY_COLS = ["qso_per_deg2", "qso_z_lt_limit_per_deg2", "qso_z_lt_22p3_per_deg2", "qso_z_lt_23p0_per_deg2"]
    T.assign(**{c: T[c].round() for c in DENSITY_COLS}).to_csv(a.out / "density_by_arm_variant.csv", index=False)  # rounded for display only
    cand0 = [x for x in a.variants if x != "none"][0]
    V = density_verdict(T, cand0)  # the rules see the unrounded densities (Codex review of 2.62.27: 456.4 must not pass "<= 456")
    V.to_csv(a.out / "verdict.csv", index=False)
    print(V.to_string(index=False))
    print("PASS" if V["pass"].all() else ("INVALID (control not sane)" if not V["pass"].iloc[0] else "NOT PASSED"))
    return _density_tables(a, Q, T, arms, area_each, t0)


def density_table(Q: pd.DataFrame, arms: pd.DataFrame, variants, area_each: float) -> pd.DataFrame:
    """Densities (unrounded) and label changes per arm and variant; ``Q`` holds the default ``primary_class`` and ``label_<variant>``."""
    rows = []
    for arm, d in Q.groupby("arm"):
        n_cones = int((arms.arm == arm).sum())
        area = area_each * n_cones
        for v in ["none"] + [x for x in variants if x != "none"]:
            lab = d["primary_class"] if v == "none" else d[f"label_{v}"]
            q = lab == "QSO"
            rows.append(dict(arm=arm, variant=v, cones=n_cones, area_deg2=round(area, 3), objects=len(d), qso_labels=int(q.sum()), qso_per_deg2=q.sum() / area, qso_z_lt_limit=int((q & (d.z_ab < DENSITY_Z_LIMIT)).sum()), qso_z_lt_limit_per_deg2=(q & (d.z_ab < DENSITY_Z_LIMIT)).sum() / area,
                             qso_z_lt_22p3_per_deg2=(q & (d.z_ab < 22.3)).sum() / area, qso_z_lt_23p0_per_deg2=(q & (d.z_ab < 23.0)).sum() / area,
                             changed_vs_default=0 if v == "none" else int((d[f"label_{v}"] != d.primary_class).sum()),
                             qso_lost=0 if v == "none" else int(((d.primary_class == "QSO") & (d[f"label_{v}"] != "QSO")).sum())))
    return pd.DataFrame(rows)


def _density_tables(a, Q: pd.DataFrame, T: pd.DataFrame, arms: pd.DataFrame, area_each: float, t0) -> int:
    """The descriptive tables of ``density`` (not used by the verdict)."""
    # by Pan-STARRS1 coverage (Dec > -30) in arm A and by brick pattern
    parts = []
    for (arm, grp), d in Q.assign(ps1=np.where(Q.dec_brick > -30, "PS1 (Dec > -30)", "no PS1 (Dec <= -30)")).groupby(["arm", "ps1"]):
        n_cones = int(((arms.arm == arm) & ((arms.dec > -30) == (grp.startswith("PS1")))).sum())
        area = area_each * max(n_cones, 1)
        for v in ["none"] + [x for x in a.variants if x != "none"]:
            lab = d["primary_class"] if v == "none" else d[f"label_{v}"]
            parts.append(dict(arm=arm, ps1=grp, variant=v, cones=n_cones, objects=len(d), qso_per_deg2_z_lt_limit=round(((lab == "QSO") & (d.z_ab < DENSITY_Z_LIMIT)).sum() / area)))
    pd.DataFrame(parts).to_csv(a.out / "density_by_ps1_coverage.csv", index=False)
    # residual excess by z bin
    Q["zbin"] = pd.cut(Q.z_ab, [0, 19, 20, 21, 21.5, 22, 22.5, 23, 30])
    zt = []
    for (arm, zb), d in Q.groupby(["arm", "zbin"], observed=True):
        row = dict(arm=arm, zbin=str(zb), objects=len(d), qso_default=int((d.primary_class == "QSO").sum()))
        for v in a.variants:
            if v != "none":
                row[f"qso_{v}"] = int((d[f"label_{v}"] == "QSO").sum())
        zt.append(row)
    Z = pd.DataFrame(zt)
    Z["rate_default_pct"] = (100 * Z.qso_default / Z.objects).round(2)
    cand = [x for x in a.variants if x != "none"][0]
    Z["rate_candidate_pct"] = (100 * Z[f"qso_{cand}"] / Z.objects).round(2)
    Z.to_csv(a.out / "qso_label_rate_by_z_mag.csv", index=False)
    # descriptors of the objects the candidate changes (arm A) and of the QSO labels it leaves
    d = Q[Q.arm == "A_rless"]
    ch = d[d.primary_class != d[f"label_{cand}"]]
    rem = d[(d.primary_class == "QSO") & (d[f"label_{cand}"] != "QSO")]
    left = d[d[f"label_{cand}"] == "QSO"]
    desc = []
    ctrl = Q[(Q.arm == "B_control") & (Q.primary_class == "QSO")]
    for name, g in (("changed (any class)", ch), ("QSO labels removed", rem), ("QSO labels left", left), ("control arm QSO labels (default)", ctrl)):
        typ = g.get("desi_legacy_surveys_dr10__type", pd.Series("", index=g.index)).astype(str).str.upper().str.strip()
        row = dict(group=name, n=len(g), z_median=round(g.z_ab.median(), 2), z_p10=round(g.z_ab.quantile(0.1), 2), z_p90=round(g.z_ab.quantile(0.9), 2), w1_w2_median=round(g.ls_w1_w2_color.median(), 2) if "ls_w1_w2_color" in g else np.nan,
                   z_w1_median=round(g.ls_z_w1_color.median(), 2) if "ls_z_w1_color" in g else np.nan, n_w1_w2_measured=int(g.ls_w1_w2_color.notna().sum()) if "ls_w1_w2_color" in g else 0,
                   w1_w2_ge_0p5_pct_of_measured=round(100 * (g.ls_w1_w2_color.dropna() > 0.5).mean(), 1) if "ls_w1_w2_color" in g else np.nan,
                   w1_w2_vega_median=round(g.ls_w1_w2_color.median() + W1W2_AB_TO_VEGA, 2) if "ls_w1_w2_color" in g else np.nan,
                   w1_w2_vega_ge_0p8_pct_of_measured=round(100 * (g.ls_w1_w2_color.dropna() + W1W2_AB_TO_VEGA >= 0.8).mean(), 1) if "ls_w1_w2_color" in g else np.nan)
        for t in LS_TYPES:
            row[f"type_{t}_pct"] = round(100 * (typ == t).mean(), 1)
        desc.append(row)
    pd.DataFrame(desc).to_csv(a.out / "changed_object_descriptors.csv", index=False)
    with pd.option_context("display.width", 250, "display.max_columns", 30):
        print(T.to_string(index=False))
        print(pd.DataFrame(parts).to_string(index=False))
        print(Z.to_string(index=False))
        print(pd.DataFrame(desc).to_string(index=False))
    RI.write_args(a, ("arms",), t0=t0)
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("collect")
    c.add_argument("--arms", type=Path, required=True)
    c.add_argument("--scratch", type=Path, required=True)
    c.add_argument("--jobs", type=int, default=3)
    c.add_argument("--out", type=Path, default=HERE / "rless_confirm" / "collect")
    c.add_argument("--no-spectra", action="store_true", help="the density check needs no spectroscopy")
    sc = sub.add_parser("score")
    sc.add_argument("--arms", type=Path, required=True)
    sc.add_argument("--scratch", type=Path, required=True)
    sc.add_argument("--out", type=Path, required=True)
    sc.add_argument("--variants", nargs="+", default=["none", "ki_pzq"])
    sd = sub.add_parser("select-density")
    sd.add_argument("--bricks", type=Path, required=True)
    sd.add_argument("--exclude", type=Path, required=True)
    sd.add_argument("--out", type=Path, required=True)
    sd.add_argument("--seed", type=int, required=True)
    sd.add_argument("--n", type=int, default=60)
    sd.add_argument("--prefix", default="d", help="first letter of the region names (d: density check, t: third sample)")
    dn = sub.add_parser("density")
    dn.add_argument("--arms", type=Path, required=True)
    dn.add_argument("--scratch", type=Path, required=True)
    dn.add_argument("--out", type=Path, required=True)
    dn.add_argument("--variants", nargs="+", default=["none", "ki_pzq"])
    rc = sub.add_parser("reach")
    rc.add_argument("--arms", type=Path, required=True)
    rc.add_argument("--scratch", type=Path, required=True)
    rc.add_argument("--out", type=Path, required=True)
    ex = sub.add_parser("explore")
    ex.add_argument("--arms", type=Path, required=True)
    ex.add_argument("--scratch", type=Path, required=True)
    ex.add_argument("--out", type=Path, required=True)
    s = sub.add_parser("select")
    s.add_argument("--bricks", type=Path, required=True)
    s.add_argument("--tiles", type=Path, required=True)
    s.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    return {"select": select, "collect": collect, "score": score, "explore": explore, "reach": reach, "select-density": select_density, "density": density}[a.cmd](a)


if __name__ == "__main__":
    raise SystemExit(main())
