#!/usr/bin/env python3
"""The output position of ``V2_OBJECT_POSITION=best`` against Gaia DR3, with Gaia taken out of the candidates (task "저", 2026-11-30; predictions: ``PREDICTIONS_GAIA_CHECK_2026-11-30.md``).

    python validate_against_gaia.py --set cal=STAGE1_CAL --set conf=STAGE1_CONF --set cosmos=STAGE1_COSMOS --ps1 cal=PS1_CAL --ps1 conf=PS1_CONF \\
        --floors 0 0.3 0.45 0.6 0.8 --out OUT

``--set NAME=DIR``: a folder of ``<region>.csv.gz`` (or ``<region>/source_association.csv``) Stage 1 tables.  ``--ps1 NAME=DIR``: the Pan-STARRS1 rows with magnitudes of the same regions (``iMeanPSFMag``), needed for the
magnitude model only.  Per region, the evaluable objects are the Stage 1 objects with exactly one Gaia DR3 row and at least one other member.  The truth is the Gaia position; Gaia is then removed and the
printed position is chosen from the other members:

  anchor   the first of the other members in the association order (``01_source_association._anchor_key``: a row with a proper motion first, then the smaller ``poserr_arcsec``; the brightness that ends the
           real order is not in the table, so ties are broken by the catalogue priority and the detection id: an approximation, checked against the real anchor where that is not Gaia)
  best     ``object_position.best_positions`` of the other members (PS1 floor ``--floors``, or the magnitude model ``--mag-model``)

and the residual is the angular distance of that position from the Gaia position moved to the epoch of the chosen row (``pmra``, ``pmdec`` of Gaia; without them, or without an epoch of the chosen row, not moved).
Written: ``summary_<set>.csv`` (per variant: objects, share beyond 0.3'' = the primary reading M, median, 90 / 99 percentile, share beyond 0.5 / 1.0'', by the catalogue of the chosen row and by the Gaia proper motion),
``floors.csv`` (M of every floor on the calibration set and the paired region-bootstrap difference against 0.6''), ``ps1_residual_by_i.csv`` (the PS1-Gaia residual by PS1 i magnitude: the empirical error curve),
``anchor_check.csv`` (the approximation of the anchor against the real one), ``display_shift.csv`` (how many objects change their distance to the cone centre across the cone radius when printed at ``best``).
"""

from __future__ import annotations

import argparse
import gzip
import sys
from pathlib import Path
from unittest import mock

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
V2 = HERE.parents[1]
sys.path.insert(0, str(V2))
sys.path.insert(0, str(V2 / "benchmark"))
import object_position as OP  # noqa: E402
import run_info as RI  # noqa: E402

GAIA = "Gaia DR3"
PS1 = "Pan-STARRS1 DR2 MeanObject"
THRESH = (0.3, 0.5, 1.0)
PM_BINS = [(0, 20, "<20"), (20, 100, "20-100"), (100, np.inf, ">=100")]


def sep_arcsec(ra1, dec1, ra2, dec2):
    a1, d1, a2, d2 = (np.radians(np.asarray(x, float)) for x in (ra1, dec1, ra2, dec2))
    h = np.sin((d2 - d1) / 2) ** 2 + np.cos(d1) * np.cos(d2) * np.sin((a2 - a1) / 2) ** 2  # the haversine form is exact for small separations (arccos of a number near 1 is not)
    return np.degrees(2 * np.arcsin(np.sqrt(np.clip(h, 0, 1)))) * 3600.0


def read_table(p: Path) -> pd.DataFrame:
    return pd.read_csv(p, low_memory=False)


def regions(folder: Path) -> list[tuple[str, Path]]:
    out = [(f.name.removesuffix(".csv.gz"), f) for f in sorted(folder.glob("*.csv.gz"))]
    out += [(d.name, d / "source_association.csv") for d in sorted(folder.iterdir()) if d.is_dir() and (d / "source_association.csv").exists()]
    return out


def evaluable(a: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(Gaia rows of the evaluable objects, the other rows of those objects)."""
    g = a[a.catalog == GAIA]
    ok_g = g.groupby("object_id").size()
    ids = set(ok_g[ok_g == 1].index)
    o = a[(a.catalog != GAIA) & a.ra.notna() & a.dec.notna() & a.object_id.isin(ids)]
    ids &= set(o.object_id)
    return g[g.object_id.isin(ids)].set_index("object_id"), o[o.object_id.isin(ids)]


def anchor_without_gaia(o: pd.DataFrame) -> pd.DataFrame:
    """One row per object: the first row in the association order among the rows without Gaia (see the module text)."""
    t = o.copy()
    has = t.pmra.notna() & t.pmdec.notna() & t.ref_epoch.notna()
    t["_k0"] = np.where(has, 1, 2)
    t["_k1"] = pd.to_numeric(t.poserr_arcsec, errors="coerce").fillna(99.0)
    rank = {c: i for i, c in enumerate(OP.TIE_PRIORITY)}
    t["_k2"] = t.catalog.map(rank).fillna(len(OP.TIE_PRIORITY))
    t["_k3"] = t.detection_id.astype(str)
    return t.sort_values(["object_id", "_k0", "_k1", "_k2", "catalog", "_k3"], kind="mergesort").drop_duplicates("object_id").set_index("object_id")


def gaia_at(g: pd.DataFrame, ids, epoch) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Gaia position of ``ids`` moved to ``epoch`` (an array: where the epoch or a proper motion is missing the position is not moved).  Returns (ra, dec, moved)."""
    gg = g.reindex(ids)
    ra, dec = gg.ra.to_numpy(float), gg.dec.to_numpy(float)
    pmra, pmdec = gg.pmra.to_numpy(float), gg.pmdec.to_numpy(float)
    t0 = gg.ref_epoch.to_numpy(float)
    dt = np.asarray(epoch, float) - t0
    moved = np.isfinite(pmra) & np.isfinite(pmdec) & np.isfinite(dt)
    dra = np.where(moved, pmra * dt / 3.6e6 / np.cos(np.radians(dec)), 0.0)
    ddec = np.where(moved, pmdec * dt / 3.6e6, 0.0)
    return ra + dra, dec + ddec, moved


def residuals(g: pd.DataFrame, chosen: pd.DataFrame) -> pd.DataFrame:
    """``chosen``: indexed by object_id with ra, dec, epoch and the catalogue.  The residual against Gaia moved to the chosen row's epoch, and against Gaia at its own epoch."""
    ids = chosen.index.to_numpy()
    gra, gdec, moved = gaia_at(g, ids, chosen["epoch"].to_numpy(float))
    res = sep_arcsec(chosen.ra, chosen.dec, gra, gdec)
    g0 = g.reindex(ids)
    res0 = sep_arcsec(chosen.ra, chosen.dec, g0.ra.to_numpy(float), g0.dec.to_numpy(float))
    pm = np.hypot(g0.pmra.to_numpy(float), g0.pmdec.to_numpy(float))
    return pd.DataFrame(dict(object_id=ids, residual=res, residual_nopm=res0, moved=moved, pm_mas_yr=pm, source=chosen["source"].to_numpy()))


class Variant:
    """A way to choose the printed position: ``anchor`` or ``best`` with a PS1 floor (``floor``: None keeps ``OP.POSITION_FLOOR``) or the magnitude model."""

    def __init__(self, name: str, kind: str, floor: float | None = None, mag_A: float | None = None, step_ic: float | None = None, ext_delta: float | None = None, ls_first: bool = False):
        self.name, self.kind, self.floor, self.mag_A, self.step_ic, self.ext_delta, self.ls_first = name, kind, floor, mag_A, step_ic, ext_delta, ls_first

    def choose(self, o: pd.DataFrame, ps1_mag: pd.DataFrame | None) -> pd.DataFrame:
        if self.kind == "anchor":
            t = anchor_without_gaia(o)
            return pd.DataFrame(dict(ra=t.ra, dec=t.dec, epoch=pd.to_numeric(t.ref_epoch, errors="coerce"), source=t.catalog), index=t.index)
        if self.ls_first or self.mag_A is not None or self.step_ic is not None or self.ext_delta is not None:
            return self._best_mag(o, ps1_mag)
        floors = {} if not self.floor else {PS1: float(self.floor)}
        with mock.patch.object(OP, "POSITION_FLOOR", floors):
            b = OP.best_positions(o)
        return pd.DataFrame(dict(ra=b.ra, dec=b.dec, epoch=b.epoch, source=b.source), index=b.index)

    def _poserr_bound(self, o: pd.DataFrame, ps1: pd.DataFrame | None) -> pd.DataFrame:
        """A copy of ``o`` in which the PS1 rows that are to be bounded get ``poserr_arcsec = max(poserr_arcsec, bound)``.  The bound then acts on the effective error AND on the measured error of
        the tie key, exactly as ``OP.POSITION_FLOOR`` does (an earlier version of this tool bounded only the first, so the unbounded measured error of PS1 won every tie against Legacy Surveys:
        the ``ls_first`` and ``step`` variants of the first run were wrong for that reason and are not reported).  ``mag_A`` replaces the bound by A 10^(0.4 (i - 20)) (clipped 0.02 - 0.6'')."""
        t = o.copy()
        is_ps1 = (t["catalog"] == PS1).to_numpy()
        pos = pd.to_numeric(t["poserr_arcsec"], errors="coerce").to_numpy(float)
        key = t["catalog_object_id"].astype(str)
        m = key.map(ps1["i"]).to_numpy(float) if ps1 is not None else np.full(len(t), np.nan)
        dm = key.map(ps1["d"]).to_numpy(float) if ps1 is not None else np.full(len(t), np.nan)
        bound = np.full(len(t), 0.6)  # the rows that stay bounded
        if self.mag_A is not None:
            ok = np.isfinite(m)
            bound = np.where(ok, np.clip(self.mag_A * 10 ** (0.4 * (m - 20.0)), 0.02, 0.6), 0.6)
        elif self.step_ic is not None:
            bound = np.where(np.isfinite(m) & (m < self.step_ic), 0.0, 0.6)
        elif self.ext_delta is not None:
            bound = np.where(np.isfinite(dm) & (dm <= self.ext_delta), 0.0, 0.6)
        elif self.ls_first:
            has_ls = t.groupby("object_id").catalog.transform(lambda c: (c == "DESI Legacy Surveys DR10").any()).to_numpy()
            bound = np.where(has_ls, 0.6, 0.0)
        new = np.where(is_ps1, np.fmax(np.where(np.isfinite(pos), pos, 99.0), bound), pos)
        t["poserr_arcsec"] = new
        return t

    def _best_mag(self, o: pd.DataFrame, ps1: pd.DataFrame | None) -> pd.DataFrame:
        with mock.patch.object(OP, "POSITION_FLOOR", {}):
            b = OP.best_positions(self._poserr_bound(o, ps1))
        return pd.DataFrame(dict(ra=b.ra, dec=b.dec, epoch=b.epoch, source=b.source), index=b.index)


def ps1_mags(path: Path | None) -> pd.DataFrame | None:
    """PS1 i magnitude (``i``) and the PSF - Kron difference (``d``, > 0.05 is the usual extended-source cut) by object id."""
    if path is None or not path.exists():
        return None
    d = pd.read_csv(path, low_memory=False)
    if not len(d) or "iMeanPSFMag" not in d:
        return None
    psf = pd.to_numeric(d.iMeanPSFMag, errors="coerce").where(lambda x: x > -900)
    kron = pd.to_numeric(d.get("iMeanKronMag"), errors="coerce").where(lambda x: x > -900) if "iMeanKronMag" in d else pd.Series(np.nan, index=d.index)
    key = d.get("catalog_object_id", d.get("objID")).astype(str)
    return pd.DataFrame(dict(i=psf.to_numpy(), d=(psf - kron).to_numpy()), index=key.to_numpy())


def run_set(name: str, files: list, ps1_dir: Path | None, variants: list[Variant]) -> tuple[pd.DataFrame, pd.DataFrame]:
    rows, ps1_rows = [], []
    for region, f in files:
        a = read_table(f)
        a["object_id"] = a.object_id.astype(str)
        g, o = evaluable(a)
        if not len(g):
            continue
        mag = ps1_mags(ps1_dir / f"{region}.csv.gz") if ps1_dir else None
        for v in variants:
            ch = v.choose(o, mag)
            r = residuals(g, ch)
            r.insert(0, "variant", v.name)
            r.insert(0, "region", region)
            rows.append(r)
        # the PS1 row of every evaluable object, by magnitude (the empirical error curve of PS1 against Gaia; no choice involved)
        p = o[o.catalog == PS1]
        if len(p) and mag is not None:
            ch = pd.DataFrame(dict(ra=p.ra.to_numpy(), dec=p.dec.to_numpy(), epoch=pd.to_numeric(p.ref_epoch, errors="coerce").to_numpy(), source=PS1), index=p.object_id.to_numpy())
            r = residuals(g, ch)
            r["i_mag"] = p.catalog_object_id.astype(str).map(mag["i"]).to_numpy(float)
            r["region"] = region
            ps1_rows.append(r)
    return (pd.concat(rows, ignore_index=True) if rows else pd.DataFrame()), (pd.concat(ps1_rows, ignore_index=True) if ps1_rows else pd.DataFrame())


def summarise(d: pd.DataFrame, by: list[str] | None = None) -> pd.DataFrame:
    by = ["variant"] + (by or [])
    out = []
    for key, g in d.groupby(by):
        key = key if isinstance(key, tuple) else (key,)
        r = g.residual.to_numpy()
        row = dict(zip(by, key), objects=len(g), regions=g.region.nunique(), M_gt_0p3_pct=round(100 * float((r > 0.3).mean()), 3), median_arcsec=round(float(np.median(r)), 4),
                   p90_arcsec=round(float(np.percentile(r, 90)), 4), p99_arcsec=round(float(np.percentile(r, 99)), 4), gt_0p5_pct=round(100 * float((r > 0.5).mean()), 3),
                   gt_1p0_pct=round(100 * float((r > 1.0).mean()), 3), moved_by_proper_motion=int(g.moved.sum()))  # fmt: skip
        out.append(row)
    return pd.DataFrame(out)


def with_pm_bin(d: pd.DataFrame) -> pd.DataFrame:
    d = d.copy()
    d["pm_bin"] = "no pm"
    for lo, hi, lab in PM_BINS:
        d.loc[(d.pm_mas_yr >= lo) & (d.pm_mas_yr < hi), "pm_bin"] = lab
    return d


def paired_bootstrap(d: pd.DataFrame, a: str, b: str, n=2000, seed=1) -> tuple[float, float, float]:
    """M(a) - M(b) in percentage points over the evaluable objects of both, with a bootstrap 95 % interval over the REGIONS (the unit of independence)."""
    x = d[d.variant == a].set_index(["region", "object_id"]).residual
    y = d[d.variant == b].set_index(["region", "object_id"]).residual
    idx = x.index.intersection(y.index)
    diff = ((x.loc[idx] > 0.3).astype(float) - (y.loc[idx] > 0.3).astype(float)).rename("d").reset_index()
    per = diff.groupby("region").d.agg(["sum", "count"])
    rng = np.random.default_rng(seed)
    k = len(per)
    est = 100 * per["sum"].sum() / per["count"].sum()
    s = np.array([100 * per["sum"].to_numpy()[i].sum() / per["count"].to_numpy()[i].sum() for i in (rng.integers(0, k, k) for _ in range(n))])
    return round(float(est), 3), round(float(np.percentile(s, 2.5)), 3), round(float(np.percentile(s, 97.5)), 3)


def vs_anchor(d: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(M by the catalogue of the ANCHOR for every best variant, the share of objects where a best variant is worse than the anchor by more than 0.1'' and better by more than 0.1'')."""
    a = d[d.variant == "anchor"].set_index(["region", "object_id"])
    rows, share = [], []
    for v, g in d[d.variant != "anchor"].groupby("variant"):
        g = g.set_index(["region", "object_id"])
        j = g[["residual"]].join(a[["residual", "source"]], rsuffix="_anchor", how="inner")
        for src, h in j.groupby("source"):
            rows.append(dict(variant=v, anchor_catalog=src, objects=len(h), M_anchor_pct=round(100 * float((h.residual_anchor > 0.3).mean()), 3), M_variant_pct=round(100 * float((h.residual > 0.3).mean()), 3),
                             median_anchor=round(float(h.residual_anchor.median()), 4), median_variant=round(float(h.residual.median()), 4)))  # fmt: skip
        dd = j.residual - j.residual_anchor
        share.append(dict(variant=v, objects=len(j), worse_by_gt_0p1_pct=round(100 * float((dd > 0.1).mean()), 3), better_by_gt_0p1_pct=round(100 * float((dd < -0.1).mean()), 3), identical_position_pct=round(100 * float((dd.abs() < 1e-9).mean()), 2)))  # fmt: skip
    return pd.DataFrame(rows), pd.DataFrame(share)


def anchor_check(files) -> pd.DataFrame:
    """Where the real anchor is not Gaia, does the approximation pick the same row (same position)?"""
    n = same = 0
    for _, f in files:
        a = read_table(f)
        a["object_id"] = a.object_id.astype(str)
        g, o = evaluable(a)
        if not len(g):
            continue
        t = anchor_without_gaia(o)
        real = a.drop_duplicates("object_id").set_index("object_id")
        r = real.reindex(t.index)
        use = r.object_anchor_catalog.ne(GAIA) & r.object_ra.notna()
        d = sep_arcsec(t.ra[use], t.dec[use], r.object_ra[use], r.object_dec[use])
        n += int(use.sum())
        same += int((d < 1e-3).sum())
    return pd.DataFrame([dict(objects_with_a_real_anchor_that_is_not_gaia=n, approximation_picks_the_same_position=same, share=round(same / max(n, 1), 4))])


def display_shift(files, centres: pd.DataFrame | None, radius_arcmin: float) -> pd.DataFrame:
    """How many objects of the regions change their distance to the cone centre across the cone radius when they are printed at the ``best`` position instead of the anchor position (all objects, Gaia kept)."""
    rows = []
    for region, f in files:
        if centres is None or region not in centres.index:
            continue
        a = read_table(f)
        a["object_id"] = a.object_id.astype(str)
        b = OP.best_positions(a)
        anc = a.drop_duplicates("object_id").set_index("object_id")
        both = anc.join(b[["ra", "dec"]], rsuffix="_best", how="inner")
        c = centres.loc[region]
        d_anchor = sep_arcsec(both.object_ra, both.object_dec, c.ra, c.dec) / 60.0
        d_best = sep_arcsec(both.ra_best, both.dec_best, c.ra, c.dec) / 60.0
        shift = sep_arcsec(both.object_ra, both.object_dec, both.ra_best, both.dec_best)
        rows.append(dict(region=region, objects=len(both), shifted_gt_0p1=int((shift > 0.1).sum()), shifted_gt_1=int((shift > 1.0).sum()), max_shift_arcsec=round(float(shift.max()), 3),
                         crosses_radius=int(((d_anchor <= radius_arcmin) != (d_best <= radius_arcmin)).sum()), inside_radius_by_anchor=int((d_anchor <= radius_arcmin).sum())))  # fmt: skip
    return pd.DataFrame(rows)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--set", action="append", required=True, help="NAME=DIR of Stage 1 tables (calibration first: the floors and the magnitude model are chosen on the set named 'cal')")
    ap.add_argument("--ps1", action="append", default=[], help="NAME=DIR of the PS1 rows with magnitudes")
    ap.add_argument("--floors", type=float, nargs="+", default=[0.0, 0.3, 0.45, 0.6, 0.8])
    ap.add_argument("--step-ic", type=float, nargs="*", default=[], help="POST HOC variants (found after the first run, not in the predictions): PS1 without a floor brighter than this i magnitude, 0.6'' beyond")
    ap.add_argument("--regions-csv", action="append", default=[], help="NAME=CSV with name, ra, dec of the regions (for the display shift)")
    ap.add_argument("--ext-delta", type=float, nargs="*", default=[], help="POST HOC variants: PS1 without a floor for point-like rows (PSF - Kron <= this), 0.6'' for extended ones")
    ap.add_argument("--ls-first", action="store_true", help="POST HOC variant: PS1 bounded at 0.6'' only where the object has a Legacy Surveys row")
    ap.add_argument("--radius-arcmin", type=float, default=3.0)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    t0 = RI.start()
    a.out.mkdir(parents=True, exist_ok=True)
    sets = {s.split("=")[0]: Path(s.split("=", 1)[1]) for s in a.set}
    ps1 = {s.split("=")[0]: Path(s.split("=", 1)[1]) for s in a.ps1}
    cents = {s.split("=")[0]: pd.read_csv(s.split("=", 1)[1]).set_index("name") for s in a.regions_csv}
    files = {k: regions(p) for k, p in sets.items()}
    variants = [Variant("anchor", "anchor")] + [Variant(f"best_floor_{f:g}", "best", f) for f in a.floors]
    steps = [Variant(f"best_step_i{ic:g}", "best", step_ic=ic) for ic in a.step_ic] + [Variant(f"best_ext_{e:g}", "best", ext_delta=e) for e in a.ext_delta] + ([Variant("best_ls_first", "best", ls_first=True)] if a.ls_first else [])
    results, ps1_curves = {}, {}
    # calibration first: the floor and the magnitude model's A are chosen there
    order = (["cal"] if "cal" in sets else []) + [k for k in sets if k != "cal"]
    A = None
    for name in order:
        vs = list(variants)
        if A is not None and name in ps1:
            vs.append(Variant("best_mag_model", "best", mag_A=A))
        if name in ps1:
            vs += steps
        d, p = run_set(name, files[name], ps1.get(name), vs)
        if name == "cal" and len(p):
            sel = p[(p.i_mag > 19.5) & (p.i_mag < 20.5) & p.residual.notna()]
            if len(sel) < 20:
                sel = p[(p.i_mag > 19.0) & (p.i_mag < 21.0) & p.residual.notna()]
            A = float(np.median(sel.residual)) / 1.177
            print(f"magnitude model: A = {A:.4f}'' from {len(sel)} PS1 rows with 19.5 < i < 20.5 (or the widened bin)")
            d2, _ = run_set(name, files[name], ps1.get(name), [Variant("best_mag_model", "best", mag_A=A)])
            d = pd.concat([d, d2], ignore_index=True)
        results[name], ps1_curves[name] = d, p
        d = with_pm_bin(d)
        summarise(d).to_csv(a.out / f"summary_{name}.csv", index=False)
        summarise(d, ["source"]).to_csv(a.out / f"summary_{name}_by_chosen_catalog.csv", index=False)
        summarise(d, ["pm_bin"]).to_csv(a.out / f"summary_{name}_by_proper_motion.csv", index=False)
        nopm = d.assign(residual=d.residual_nopm)
        summarise(nopm, ["pm_bin"]).to_csv(a.out / f"summary_{name}_by_proper_motion_not_moved.csv", index=False)
        d.to_csv(a.out / f"residuals_{name}.csv.gz", index=False, compression="gzip")
        by_anchor, worse = vs_anchor(d)
        by_anchor.to_csv(a.out / f"by_anchor_catalog_{name}.csv", index=False)
        worse.to_csv(a.out / f"worse_than_anchor_{name}.csv", index=False)
        pb = [dict(variant=v, **dict(zip(("diff_vs_anchor_pp", "ci_lo", "ci_hi"), paired_bootstrap(d, v, "anchor")))) for v in d.variant.unique() if v != "anchor"]
        pd.DataFrame(pb).to_csv(a.out / f"paired_vs_anchor_{name}.csv", index=False)
        pd.DataFrame([dict(set=name, magnitude_model_A=A)]).to_csv(a.out / f"magnitude_model_{name}.csv", index=False)
        print(f"== {name}\n{summarise(d).to_string(index=False)}")
    if "cal" in results and len(results["cal"]):
        d = results["cal"]
        rows = []
        for v in [v.name for v in variants if v.kind == "best"] + (["best_mag_model"] if "best_mag_model" in set(d.variant) else []) + [v.name for v in steps if v.name in set(d.variant)]:
            m = summarise(d[d.variant == v]).iloc[0]
            est, lo, hi = paired_bootstrap(d, v, "best_floor_0.6") if "best_floor_0.6" in set(d.variant) and v != "best_floor_0.6" else (0.0, 0.0, 0.0)
            rows.append(dict(variant=v, objects=int(m.objects), M_gt_0p3_pct=m.M_gt_0p3_pct, diff_vs_floor_0p6_pp=est, ci_lo=lo, ci_hi=hi, ci_includes_0=bool(lo <= 0 <= hi)))
        pd.DataFrame(rows).to_csv(a.out / "floors.csv", index=False)
        print(pd.DataFrame(rows).to_string(index=False))
    allp = pd.concat([p.assign(set=k) for k, p in ps1_curves.items() if len(p)], ignore_index=True) if any(len(p) for p in ps1_curves.values()) else pd.DataFrame()
    if len(allp):
        allp["i_bin"] = pd.cut(allp.i_mag, [-np.inf, 15, 16, 17, 18, 19, 20, 21, 22, np.inf]).astype(str)
        allp[allp.pm_mas_yr < 20].groupby(["set", "i_bin"]).residual.agg(rows="size", median_arcsec="median", p68=lambda x: np.percentile(x, 68), p95=lambda x: np.percentile(x, 95)).round(4).to_csv(a.out / "ps1_residual_by_i.csv")
    ac = anchor_check([f for k in files for f in files[k]])
    ac.to_csv(a.out / "anchor_check.csv", index=False)
    print(ac.to_string(index=False))
    ds = pd.concat([display_shift(files[k], cents.get(k), a.radius_arcmin).assign(set=k) for k in files if k in cents], ignore_index=True) if cents else pd.DataFrame()
    if len(ds):
        ds.to_csv(a.out / "display_shift.csv", index=False)
    RI.write_args(a, (), t0=t0)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
