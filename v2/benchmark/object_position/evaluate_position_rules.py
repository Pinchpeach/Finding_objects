#!/usr/bin/env python3
"""The candidate rules of the output-position study (task "퍼", 2026-12-01; ``PREREG_BEST_POSITION_2026-12-01.md`` ADDENDUM 1, A1.2 - A1.4).

    python evaluate_position_rules.py bright --members DIR --out OUT [--label calibration]
    python evaluate_position_rules.py faint  --members DIR --truth-root ROOT --out OUT [--label calibration]
    python evaluate_position_rules.py select --bright DIR --faint DIR --out OUT [--metric M|U]
    python evaluate_position_rules.py decide --bright DIR --faint DIR --out OUT

``bright`` (A1.2, the bright side M).  ``DIR`` holds the member tables of ``build_member_tables.py`` (one ``<region>.csv.gz`` per cone).  The test is that of ``validate_against_gaia.py`` (task "저"):
the evaluable objects are the Stage 1 objects with exactly one Gaia DR3 row and at least one other member; the truth is the Gaia position (moved to the epoch of the chosen row by Gaia's proper
motion); Gaia is then taken out and the printed position is chosen from the other members by each variant: ``anchor`` (the association order without Gaia), ``best_current``
(``object_position`` with the Pan-STARRS1 floor of 0.6'') and the six candidates ``D0, D10, D20, P0, P10, P20`` (kind D / P, sigma_mu 0 / 10 / 20 mas/yr; ``position_rules.py``).  Written:

    bright_summary.csv         per variant: objects, regions, M = share beyond 0.3'' (%), median, 90 / 99 percentile, share beyond 0.5 / 1.0''
    bright_pair_vs_anchor.csv  per variant: M(variant) - M(anchor) in percentage points, with a region bootstrap 95 % interval (whole regions resampled, 4,000 draws, seed 20261201)
    bright_by_catalogue.csv    per variant: how often each catalogue's row is printed, and M inside each
    bright_residuals.csv.gz    the residual of every evaluable object and variant (the raw material of the three tables)

    Epoch metric U (review session 2026-12-01 08:47; calibration only): the test above moves the Gaia position to the epoch of the chosen row, so it cannot see what an old-epoch row costs.  ``U`` compares
    the chosen row's coordinates (never propagated: ``object_position`` prints a member's own position at its own epoch, ``position_epoch``) with the Gaia position at J2016.0 WITHOUT moving it - what a user
    who reads the coordinate as J2016.0 meets, proper motion x dt included.  Written: ``bright_summary.csv`` gets ``MU_gt_0p3_pct`` (+ median / p90), ``bright_pair_vs_anchor_U.csv`` (as the M table),
    ``bright_pair_vs_D0.csv`` (both metrics, every variant against the candidate D0: what the epoch term P / sigma_mu buys), ``bright_by_pm.csv`` (U by Gaia proper motion, mas/yr).

``faint`` (A1.2, the faint side F): the COSMOS2020 test of ``cosmos2020_floor_check.py``.  ``ROOT/<region>/field.json`` gives the field centre and ``ROOT/<region>/truth/J_ApJS_258_11_classic.csv.gz`` the
COSMOS2020 sources (``collect_deep_cosmos.py``).  The clean objects are those of ``position_residual.py`` (their resolving rows reach exactly ONE COSMOS2020 source with HSC i < 25); the rule is applied
to the WHOLE object (Gaia included - a Gaia row is the most accurate and wins whenever it is a member) and F = the share of the clean objects whose printed position lies more than 0.5'' from that
source.  ``anchor`` here is the position of Stage 1 itself (Gaia included).  Written: ``faint_summary.csv`` (+ share beyond 0.3 / 1.0'', median, percentiles), ``faint_pair_vs_anchor.csv`` (region
bootstrap, the regions are the fields), ``faint_by_imag.csv`` (F by HSC i bin: where a rule gains or loses), ``faint_by_catalogue.csv``, ``faint_residuals.csv.gz``.

``decide`` (ADDENDUM 2, A2.3): the single confirmation.  Reads the pair tables of the confirmation (``bright_pair_vs_anchor.csv`` = M, ``bright_pair_vs_anchor_U.csv`` = U, ``faint_pair_vs_anchor.csv`` = F) and
applies the three conditions to the rule D0: B-M upper bound <= +0.05 pp, B-U upper bound <= +0.05 pp, F upper bound <= -1.0 pp (the lines were fixed before any confirmation data was opened).  Written ``decision.json``.

``select`` (A1.3): the pre-registered selection, applied mechanically to the two summaries of the calibration.  A candidate is *eligible* when M_cal(c) <= M_cal(anchor) + 0.05 pp AND
F(c) <= F(anchor) - 1.0 pp; the chosen one is the eligible with the smallest F, a tie (within 0.1 pp of the smallest) going to the simpler one (kind D before P, then the smaller sigma_mu);
nothing eligible = the study stops.  Written ``selection.csv`` (every candidate with its two numbers and eligibility) and ``selection.json`` (the choice, or null).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
V2 = HERE.parents[1]
sys.path.insert(0, str(V2))
sys.path.insert(0, str(V2 / "benchmark"))
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(V2 / "benchmark" / "association_truth"))
import measure_association as MA  # noqa: E402
import object_position as OP  # noqa: E402
import position_residual as PR  # noqa: E402
import position_rules as R  # noqa: E402
import run_info as RI  # noqa: E402
import validate_against_gaia as VG  # noqa: E402

SEED = 20261201
BOOT = 4000
BRIGHT_THRESHOLD, FAINT_THRESHOLD = 0.3, 0.5  # arcsec: the lines of M and F
ELIGIBLE_BRIGHT_PP, ELIGIBLE_FAINT_PP, TIE_PP = 0.05, 1.0, 0.1  # A1.3
B_M_UPPER, B_U_UPPER, F_UPPER = 0.05, 0.05, -1.0  # A2.3: the 95 % upper bounds of (D0 - anchor), percentage points, that make D0 an adoption candidate
CONFIRMED_RULE = "D0"
IBINS = [(-np.inf, 20.0, "i<20"), (20.0, 22.0, "20-22"), (22.0, 24.0, "22-24"), (24.0, 25.0, "24-25")]
TRUTH_FILE = "J_ApJS_258_11_classic.csv.gz"


def candidate_name(kind: str, mu: float) -> str:
    return f"{kind}{int(mu)}"


def variants(whole_object: bool = False) -> list[tuple[str, callable]]:
    """The two references and the six candidates.  ``whole_object``: the anchor is Stage 1's own position (Gaia included; the faint side) instead of the association order without Gaia (the bright side)."""
    out = [("anchor", _anchor_whole if whole_object else _anchor), ("best_current", _best_current)]
    for kind, mu in R.CANDIDATES:
        out.append((candidate_name(kind, mu), (lambda o, k=kind, m=mu: R.choose(o, k, m, OP.TIE_PRIORITY))))
    return out


def _anchor_whole(o: pd.DataFrame) -> pd.DataFrame:
    t = o.drop_duplicates("object_id").set_index("object_id")
    return pd.DataFrame(dict(ra=t.object_ra, dec=t.object_dec, epoch=np.nan, source=t.object_anchor_catalog))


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
        u = g.residual_nopm.to_numpy()
        out.append(dict(variant=v, objects=len(g), regions=g.region.nunique(), M_gt_0p3_pct=100 * float((r > 0.3).mean()), median_arcsec=float(np.median(r)), p90_arcsec=float(np.quantile(r, 0.9)),
                        p99_arcsec=float(np.quantile(r, 0.99)), gt_0p5_pct=100 * float((r > 0.5).mean()), gt_1p0_pct=100 * float((r > 1.0).mean()),
                        MU_gt_0p3_pct=100 * float((u > 0.3).mean()), MU_median_arcsec=float(np.median(u)), MU_p90_arcsec=float(np.quantile(u, 0.9))))
    return pd.DataFrame(out)


def pair_vs_anchor(d: pd.DataFrame, threshold: float = BRIGHT_THRESHOLD, column: str = "residual", reference: str = "anchor") -> pd.DataFrame:
    """share(variant) - share(``reference``) beyond ``threshold`` of ``column``, percentage points, and the region bootstrap interval (the objects are the same for every variant: only the regions are resampled)."""
    d = d.assign(exceed=(d[column] > threshold).astype(int))
    cnt = d.pivot_table(index="region", columns="variant", values="exceed", aggfunc="sum", fill_value=0)
    n = d.pivot_table(index="region", columns="variant", values="exceed", aggfunc="size", fill_value=0)[reference].to_numpy(float)
    rng = np.random.default_rng(SEED)
    regions = len(cnt)
    idx = rng.integers(0, regions, size=(BOOT, regions))
    out = []
    for v in cnt.columns:
        diff_region = cnt[v].to_numpy(float) - cnt[reference].to_numpy(float)
        point = 100 * diff_region.sum() / n.sum()
        boot = 100 * diff_region[idx].sum(axis=1) / n[idx].sum(axis=1)
        out.append({"variant": v, f"diff_vs_{reference}_pp": point, "lo95": float(np.quantile(boot, 0.025)), "hi95": float(np.quantile(boot, 0.975))})
    return pd.DataFrame(out)


def by_pm(d: pd.DataFrame) -> pd.DataFrame:
    """U (share beyond 0.3'' of the unmoved Gaia J2016.0 position) by the Gaia proper motion of the object (mas/yr)."""
    bins = [(0, 5, "<5"), (5, 20, "5-20"), (20, 50, "20-50"), (50, 1e9, ">=50")]
    rows = []
    for v, g in d.groupby("variant", sort=False):
        for lo, hi, lab in bins:
            x = g[(g.pm_mas_yr >= lo) & (g.pm_mas_yr < hi)]
            if len(x):
                rows.append(dict(variant=v, pm_bin=lab, objects=len(x), MU_gt_0p3_pct=100 * float((x.residual_nopm > 0.3).mean()), M_gt_0p3_pct=100 * float((x.residual > 0.3).mean())))
    return pd.DataFrame(rows)


def by_catalogue(d: pd.DataFrame, threshold: float = BRIGHT_THRESHOLD, column: str = "M_gt_0p3_pct") -> pd.DataFrame:
    rows = []
    for (v, s), g in d.groupby(["variant", "source"], sort=False):
        tot = int((d.variant == v).sum())
        rows.append({"variant": v, "source": s, "objects": len(g), "share_pct": 100 * len(g) / tot, column: 100 * float((g.residual > threshold).mean())})
    return pd.DataFrame(rows)


def faint_residuals(a: pd.DataFrame, truth: pd.DataFrame, region: str) -> pd.DataFrame:
    """The residual (arcsec) of every clean object of one field for each variant (the whole object, Gaia included)."""
    clean = PR.clean_objects(a, truth).drop(columns=["object_ra", "object_dec"])
    rows = []
    for name, choose in variants(whole_object=True):
        ch = choose(a)
        x = clean.copy()
        x["residual"] = PR.sep_arcsec(ch.ra.reindex(x.object_id).to_numpy(), ch.dec.reindex(x.object_id).to_numpy(), x.truth_ra.to_numpy(), x.truth_dec.to_numpy())
        x["source"] = ch.source.reindex(x.object_id).to_numpy()
        x.insert(0, "variant", name)
        x.insert(0, "region", region)
        rows.append(x[["region", "variant", "object_id", "imag", "residual", "source"]])
    return pd.concat(rows, ignore_index=True)


def run_faint(members: Path, truth_root: Path) -> pd.DataFrame:
    rows = []
    for f in sorted(members.glob("*.csv.gz")):
        name = f.name.removesuffix(".csv.gz")
        a = VG.read_table(f)
        if a.empty:
            continue
        a["object_id"] = a.object_id.astype(str)
        info = json.loads((truth_root / name / "field.json").read_text())
        truth = MA.load_truth(truth_root / name / "truth" / TRUTH_FILE, (info["ra"], info["dec"]))
        rows.append(faint_residuals(a, truth, name))
    return pd.concat(rows, ignore_index=True)


def faint_summary(d: pd.DataFrame) -> pd.DataFrame:
    out = []
    for v, g in d.groupby("variant", sort=False):
        r = g.residual.to_numpy()
        out.append(dict(variant=v, objects=len(g), regions=g.region.nunique(), F_gt_0p5_pct=100 * float((r > 0.5).mean()), gt_0p3_pct=100 * float((r > 0.3).mean()), gt_1p0_pct=100 * float((r > 1.0).mean()),
                        median_arcsec=float(np.median(r)), p90_arcsec=float(np.quantile(r, 0.9)), p99_arcsec=float(np.quantile(r, 0.99))))
    return pd.DataFrame(out)


def faint_by_imag(d: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for v, g in d.groupby("variant", sort=False):
        for lo, hi, lab in IBINS:
            s = g[(g.imag >= lo) & (g.imag < hi)]
            if len(s):
                rows.append(dict(variant=v, imag_bin=lab, objects=len(s), F_gt_0p5_pct=100 * float((s.residual > 0.5).mean()), median_arcsec=float(s.residual.median())))
    return pd.DataFrame(rows)


def select(bright: pd.DataFrame, faint: pd.DataFrame, metric: str = "M") -> tuple[pd.DataFrame, dict | None]:
    """A1.3, mechanically: eligible = M(c) <= M(anchor) + 0.05 pp and F(c) <= F(anchor) - 1.0 pp; the smallest F wins; within 0.1 pp of it the simpler one (D before P, then the smaller sigma_mu)."""
    m = bright.set_index("variant")["M_gt_0p3_pct" if metric == "M" else "MU_gt_0p3_pct"]  # M: the Gaia position moved to the chosen row's epoch; U: the unmoved J2016.0 position
    f = faint.set_index("variant").F_gt_0p5_pct
    rows = []
    for kind, mu in R.CANDIDATES:
        n = candidate_name(kind, mu)
        rows.append(dict(candidate=n, kind=kind, sigma_mu=mu, M_cal=m[n], dM_vs_anchor_pp=m[n] - m["anchor"], F_cal=f[n], dF_vs_anchor_pp=f[n] - f["anchor"]))
    t = pd.DataFrame(rows)
    t["bright_ok"] = t.dM_vs_anchor_pp <= ELIGIBLE_BRIGHT_PP
    t["faint_ok"] = t.dF_vs_anchor_pp <= -ELIGIBLE_FAINT_PP
    t["eligible"] = t.bright_ok & t.faint_ok
    e = t[t.eligible]
    if e.empty:
        return t, None
    near = e[e.F_cal <= e.F_cal.min() + TIE_PP].sort_values(["kind", "sigma_mu"])
    c = near.iloc[0]
    return t, dict(candidate=c.candidate, kind=c.kind, sigma_mu_mas_yr=float(c.sigma_mu), M_cal=float(c.M_cal), F_cal=float(c.F_cal), tie_set=list(near.candidate))


def adoption(pair_m: pd.DataFrame, pair_u: pd.DataFrame, pair_f: pd.DataFrame, rule: str = CONFIRMED_RULE) -> dict:
    """The three conditions of A2.3 for ``rule``, from the pair tables (percentage points, 95 % region bootstrap).  An interval that crosses a line fails it: the test is on the upper bound."""
    out = {}
    for key, tab, line in (("B-M", pair_m, B_M_UPPER), ("B-U", pair_u, B_U_UPPER), ("F", pair_f, F_UPPER)):
        r = tab.set_index("variant").loc[rule]
        out[key] = dict(point_pp=float(r.diff_vs_anchor_pp), lo95=float(r.lo95), hi95=float(r.hi95), upper_line_pp=line, passed=bool(r.hi95 <= line))
    out["adoption_candidate"] = all(out[k]["passed"] for k in ("B-M", "B-U", "F"))
    out["rule"] = rule
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mode", choices=["bright", "faint", "select", "decide"])
    ap.add_argument("--members", type=Path)
    ap.add_argument("--truth-root", type=Path)
    ap.add_argument("--bright", type=Path)
    ap.add_argument("--faint", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--label", default="")
    ap.add_argument("--metric", choices=["M", "U"], default="M", help="select: the bright-side metric (M = the pre-registered one; U = the epoch metric of the 08:47 review)")
    a = ap.parse_args()
    t0 = RI.start()
    a.out.mkdir(parents=True, exist_ok=True)
    if a.mode == "decide":
        dec = adoption(pd.read_csv(a.bright / "bright_pair_vs_anchor.csv"), pd.read_csv(a.bright / "bright_pair_vs_anchor_U.csv"), pd.read_csv(a.faint / "faint_pair_vs_anchor.csv"))
        (a.out / "decision.json").write_text(json.dumps(dec, indent=1))
        print(json.dumps(dec, indent=1))
        RI.write(a.out, inputs=[a.bright / "bright_pair_vs_anchor.csv", a.bright / "bright_pair_vs_anchor_U.csv", a.faint / "faint_pair_vs_anchor.csv"], t0=t0,
                 note="PREREG_BEST_POSITION ADDENDUM 2 A2.3: the single confirmation, the three conditions for the rule D0", extra={"decision": dec})
        return 0
    if a.mode == "select":
        t, choice = select(pd.read_csv(a.bright / "bright_summary.csv"), pd.read_csv(a.faint / "faint_summary.csv"), a.metric)
        t.round(4).to_csv(a.out / "selection.csv", index=False)
        (a.out / "selection.json").write_text(json.dumps(dict(choice=choice, eligible=list(t[t.eligible].candidate), rule=f"M_cal <= M_cal(anchor) + {ELIGIBLE_BRIGHT_PP} pp and F_cal <= F_cal(anchor) - {ELIGIBLE_FAINT_PP} pp; smallest F; tie within {TIE_PP} pp: D before P, smaller sigma_mu"), indent=1))
        print(t.round(3).to_string(index=False))
        print("choice:", choice)
        RI.write(a.out, inputs=[a.bright / "bright_summary.csv", a.faint / "faint_summary.csv"], t0=t0, note=f"PREREG_BEST_POSITION ADDENDUM 1 A1.3: the selection on the calibration (bright metric {a.metric})", extra={"choice": choice, "metric": a.metric})
        return 0
    if a.mode == "faint":
        d = run_faint(a.members, a.truth_root)
        d.to_csv(a.out / "faint_residuals.csv.gz", index=False)
        s, p, imag = faint_summary(d), pair_vs_anchor(d, FAINT_THRESHOLD), faint_by_imag(d)
        c = by_catalogue(d, FAINT_THRESHOLD, "F_gt_0p5_pct")
        s.round(4).to_csv(a.out / "faint_summary.csv", index=False)
        p.round(4).to_csv(a.out / "faint_pair_vs_anchor.csv", index=False)
        imag.round(4).to_csv(a.out / "faint_by_imag.csv", index=False)
        c.round(4).to_csv(a.out / "faint_by_catalogue.csv", index=False)
        print(s.round(3).to_string(index=False))
        print(p.round(3).to_string(index=False))
        RI.write(a.out, inputs=[a.members / "members_manifest.csv"], t0=t0, note=f"PREREG_BEST_POSITION ADDENDUM 1: the faint side (COSMOS2020, whole object), {a.label}", extra={"label": a.label, "bootstrap": BOOT, "seed": SEED})
        return 0
    d = run(a.members)
    d.to_csv(a.out / "bright_residuals.csv.gz", index=False)
    s, p, c = summary(d), pair_vs_anchor(d), by_catalogue(d)
    s.round(4).to_csv(a.out / "bright_summary.csv", index=False)
    p.round(4).to_csv(a.out / "bright_pair_vs_anchor.csv", index=False)
    c.round(4).to_csv(a.out / "bright_by_catalogue.csv", index=False)
    pu = pair_vs_anchor(d, BRIGHT_THRESHOLD, "residual_nopm")
    pu.round(4).to_csv(a.out / "bright_pair_vs_anchor_U.csv", index=False)
    p0 = pd.concat([pair_vs_anchor(d, BRIGHT_THRESHOLD, col, "D0").assign(metric=m) for m, col in (("M", "residual"), ("U", "residual_nopm"))], ignore_index=True)
    p0.round(4).to_csv(a.out / "bright_pair_vs_D0.csv", index=False)
    by_pm(d).round(4).to_csv(a.out / "bright_by_pm.csv", index=False)
    print(pu.round(3).to_string(index=False))
    print(s.round(3).to_string(index=False))
    print(p.round(3).to_string(index=False))
    RI.write(a.out, inputs=[a.members / "members_manifest.csv"], t0=t0, note=f"PREREG_BEST_POSITION ADDENDUM 1: the bright side (Gaia taken out of the candidates), {a.label}", extra={"label": a.label, "bootstrap": BOOT, "seed": SEED})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
