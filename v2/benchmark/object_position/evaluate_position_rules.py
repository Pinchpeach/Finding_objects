#!/usr/bin/env python3
"""The candidate rules of the output-position study against Gaia, with Gaia taken out of the candidates (task "퍼", 2026-12-01; ``PREREG_BEST_POSITION_2026-12-01.md`` ADDENDUM 1, A1.2 bright side).

    python evaluate_position_rules.py bright --members DIR --out OUT [--label calibration]

``DIR`` holds the member tables of ``build_member_tables.py`` (one ``<region>.csv.gz`` per cone).  The test is that of ``validate_against_gaia.py`` (task "저"): the evaluable objects are the
Stage 1 objects with exactly one Gaia DR3 row and at least one other member; the truth is the Gaia position (moved to the epoch of the chosen row by Gaia's proper motion); Gaia is then taken out and
the printed position is chosen from the other members by each variant: ``anchor`` (the association order without Gaia), ``best_current`` (``object_position`` with the Pan-STARRS1 floor of 0.6'') and the six
candidates ``D0, D10, D20, P0, P10, P20`` (kind D / P, sigma_mu 0 / 10 / 20 mas/yr; ``position_rules.py``).  Written:

    bright_summary.csv         per variant: objects, regions, M = share beyond 0.3'' (%), median, 90 / 99 percentile, share beyond 0.5 / 1.0''
    bright_pair_vs_anchor.csv  per variant: M(variant) - M(anchor) in percentage points, with a region bootstrap 95 % interval (whole regions resampled, 4,000 draws, seed 20261201)
    bright_by_catalogue.csv    per variant: how often each catalogue's row is printed, and M inside each
    bright_residuals.csv.gz    the residual of every evaluable object and variant (the raw material of the three tables)
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
V2 = HERE.parents[1]
sys.path.insert(0, str(V2))
sys.path.insert(0, str(V2 / "benchmark"))
sys.path.insert(0, str(HERE))
import object_position as OP  # noqa: E402
import position_rules as R  # noqa: E402
import run_info as RI  # noqa: E402
import validate_against_gaia as VG  # noqa: E402

SEED = 20261201
BOOT = 4000


def variants() -> list[tuple[str, callable]]:
    out = [("anchor", lambda o: _anchor(o)), ("best_current", lambda o: _best_current(o))]
    for kind, mu in R.CANDIDATES:
        out.append((f"{kind}{int(mu)}", (lambda o, k=kind, m=mu: R.choose(o, k, m, OP.TIE_PRIORITY))))
    return out


def _anchor(o: pd.DataFrame) -> pd.DataFrame:
    t = VG.anchor_without_gaia(o)
    return pd.DataFrame(dict(ra=t.ra, dec=t.dec, epoch=pd.to_numeric(t.ref_epoch, errors="coerce"), source=t.catalog), index=t.index)


def _best_current(o: pd.DataFrame) -> pd.DataFrame:
    b = OP.best_positions(o)
    return pd.DataFrame(dict(ra=b.ra, dec=b.dec, epoch=b.epoch, source=b.source), index=b.index)


def run(members: Path) -> pd.DataFrame:
    rows = []
    for f in sorted(members.glob("*.csv.gz")):
        a = VG.read_table(f)
        if a.empty:
            continue
        a["object_id"] = a.object_id.astype(str)
        g, o = VG.evaluable(a)
        if not len(g):
            continue
        for name, choose in variants():
            r = VG.residuals(g, choose(o))
            r.insert(0, "variant", name)
            r.insert(0, "region", f.name.removesuffix(".csv.gz"))
            rows.append(r)
    return pd.concat(rows, ignore_index=True)


def summary(d: pd.DataFrame) -> pd.DataFrame:
    out = []
    for v, g in d.groupby("variant", sort=False):
        r = g.residual.to_numpy()
        out.append(dict(variant=v, objects=len(g), regions=g.region.nunique(), M_gt_0p3_pct=100 * float((r > 0.3).mean()), median_arcsec=float(np.median(r)), p90_arcsec=float(np.quantile(r, 0.9)),
                        p99_arcsec=float(np.quantile(r, 0.99)), gt_0p5_pct=100 * float((r > 0.5).mean()), gt_1p0_pct=100 * float((r > 1.0).mean())))
    return pd.DataFrame(out)


def pair_vs_anchor(d: pd.DataFrame) -> pd.DataFrame:
    """M(variant) - M(anchor), percentage points, and the region bootstrap interval (the objects are the same for every variant: only the regions are resampled)."""
    d = d.assign(exceed=(d.residual > 0.3).astype(int))
    cnt = d.pivot_table(index="region", columns="variant", values="exceed", aggfunc="sum", fill_value=0)
    n = d.pivot_table(index="region", columns="variant", values="exceed", aggfunc="size", fill_value=0)["anchor"].to_numpy(float)
    rng = np.random.default_rng(SEED)
    regions = len(cnt)
    idx = rng.integers(0, regions, size=(BOOT, regions))
    out = []
    for v in cnt.columns:
        diff_region = cnt[v].to_numpy(float) - cnt["anchor"].to_numpy(float)
        point = 100 * diff_region.sum() / n.sum()
        boot = 100 * diff_region[idx].sum(axis=1) / n[idx].sum(axis=1)
        out.append(dict(variant=v, diff_vs_anchor_pp=point, lo95=float(np.quantile(boot, 0.025)), hi95=float(np.quantile(boot, 0.975))))
    return pd.DataFrame(out)


def by_catalogue(d: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for (v, s), g in d.groupby(["variant", "source"], sort=False):
        tot = int((d.variant == v).sum())
        rows.append(dict(variant=v, source=s, objects=len(g), share_pct=100 * len(g) / tot, M_gt_0p3_pct=100 * float((g.residual > 0.3).mean())))
    return pd.DataFrame(rows)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mode", choices=["bright"])
    ap.add_argument("--members", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--label", default="")
    a = ap.parse_args()
    t0 = RI.start()
    a.out.mkdir(parents=True, exist_ok=True)
    d = run(a.members)
    d.to_csv(a.out / "bright_residuals.csv.gz", index=False)
    s, p, c = summary(d), pair_vs_anchor(d), by_catalogue(d)
    s.round(4).to_csv(a.out / "bright_summary.csv", index=False)
    p.round(4).to_csv(a.out / "bright_pair_vs_anchor.csv", index=False)
    c.round(4).to_csv(a.out / "bright_by_catalogue.csv", index=False)
    print(s.round(3).to_string(index=False))
    print(p.round(3).to_string(index=False))
    RI.write(a.out, inputs=[a.members / "members_manifest.csv"], t0=t0, note=f"PREREG_BEST_POSITION ADDENDUM 1: the bright side (Gaia taken out of the candidates), {a.label}", extra={"label": a.label, "bootstrap": BOOT, "seed": SEED})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
