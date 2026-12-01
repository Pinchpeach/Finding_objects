#!/usr/bin/env python3
"""Protections of the SFD column for stars (task "mo", 2026-12-01): which E(B-V) the classifier should use, judged against the spectroscopic reddening of the APOGEE stars.

    python evaluate_policies.py --table apogee_spec_reddening.csv.gz --out OUT [--select-on cal] [--evaluate conf]

``build_spec_reddening.py`` gives each APOGEE calibration star an E(BP-RP) that does not use a dust map or a Gaia distance: observed Gaia (BP-RP) minus the colour its APOGEE Teff,
log g and [Fe/H] predict.  A policy turns the SFD E(B-V), the fraction of the column in front of the star (``subclass.dust_fraction_in_front``; 1 for a star whose parallax has S/N < 5,
as ``subclass._dust_fraction``), whether a distance exists and |b| into the E(B-V) the classifier will use (or none):

    E_use = min(scale * E_SFD * fraction, cap)           (the ``scale`` and ``cap`` tokens)
    none for a star without a distance at |b| < B0       (``nodist_lowb``)

``sequence`` (a dereddened colour outside the stellar sequence, i.e. < -0.27 or > 5.25 = the Gaia colour range of ``subclass.sequence()`` +- 0.15, drops the correction) is judged on the share of colours it
catches.  The tool selects the constants on the calibration half (``--select-on``; the rules are in ``PREREG_DUST_GUARD_2026-12-01.md``) and reports every policy on both halves.
"""

from __future__ import annotations

import argparse
import importlib.util
import itertools
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
V2 = HERE.parents[1]
sys.path.insert(0, str(V2 / "benchmark"))
import run_info as RI  # noqa: E402

E_BPRP_PER_EBV = 1.339
SEQ_LO, SEQ_HI = -0.12 - 0.15, 5.1 + 0.15  # the range subclass._nearest accepts
GRID_SCALE = (1.0, 0.86, 0.78)
GRID_CAP = (None, 2.0, 1.5, 1.2, 1.0)
GRID_B0 = (0.0, 2.0, 3.0, 5.0, 10.0)  # 0 = off
MIN_E = 0.1  # stars with E_SFD below this are not judged (the correction is smaller than the noise of the reference)


def load_subclass():
    sys.path.insert(0, str(V2 / "Classifier"))
    sys.path.insert(0, str(V2))
    spec = importlib.util.spec_from_file_location("subclass_dg", V2 / "Classifier" / "subclass.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def prepare(table: Path, giants: Path) -> pd.DataFrame:
    sc = load_subclass()
    d = pd.read_csv(table)
    g = pd.read_csv(giants / "apogee.csv.gz", usecols=["cal_id", "gaia_dr3__teff_gspphot"])
    d = d.merge(g, on="cal_id")
    d = d[d.e_bprp_spec.notna() & d.sfd_ebv.notna() & d.gaia_dr3__bp_rp.notna()].copy()
    d["abs_b"] = d.b.abs()
    d["has_dist"] = (d.plx_snr >= 5) & (d.gaia_dr3__parallax > 0)
    d["frac"] = [sc.dust_fraction_in_front(1000.0 / r.gaia_dr3__parallax, r.l, r.b) if r.has_dist else 1.0 for r in d.itertuples()]
    d["set"] = np.where((np.floor(d.l / 20).astype(int) % 2) == 0, "cal", "conf")  # 20-degree longitude bins alternate: cal even, conf odd
    d["gsp"] = d.gaia_dr3__teff_gspphot.notna()
    return d


def e_use(d: pd.DataFrame, scale=1.0, cap=None, b0=0.0, seq=False) -> np.ndarray:
    """E(BP-RP) the policy would use (NaN = no correction).  ``seq``: a correction that takes (BP-RP)0 out of the stellar sequence is dropped (``V2_DUST_GUARD=sequence``)."""
    e = scale * d.sfd_ebv.to_numpy(float) * d.frac.to_numpy(float)
    if cap is not None:
        e = np.minimum(e, cap)
    if b0 > 0:
        e = np.where((~d.has_dist.to_numpy()) & (d.abs_b.to_numpy() < b0), np.nan, e)
    e = E_BPRP_PER_EBV * e
    if seq:
        out = d.gaia_dr3__bp_rp.to_numpy(float) - e
        e = np.where((out < SEQ_LO) | (out > SEQ_HI), np.nan, e)
    return e


def metrics(d: pd.DataFrame, e: np.ndarray, mask: np.ndarray) -> dict:
    x = d[mask]
    ee = e[mask]
    spec = x.e_bprp_spec.to_numpy(float)
    cov = np.isfinite(ee)
    use = np.where(cov, ee, 0.0)  # an uncorrected colour is a correction of 0
    r = use - spec
    bprp0 = x.gaia_dr3__bp_rp.to_numpy(float) - use
    out_seq = (bprp0 < SEQ_LO) | (bprp0 > SEQ_HI)
    return dict(n=int(len(x)), coverage=round(float(cov.mean()), 3) if len(x) else np.nan, bias=round(float(np.median(r)), 3) if len(x) else np.nan,
                mad=round(float(1.4826 * np.median(np.abs(r - np.median(r)))), 3) if len(x) else np.nan, mae=round(float(np.mean(np.abs(r))), 3) if len(x) else np.nan,
                p84_abs=round(float(np.quantile(np.abs(r), 0.84)), 3) if len(x) else np.nan, share_gt_0p3=round(float((np.abs(r) > 0.3).mean()), 3) if len(x) else np.nan,
                share_outside_sequence=round(float(out_seq.mean()), 4) if len(x) else np.nan)


def strata(d: pd.DataFrame) -> dict:
    base = (d.sfd_ebv > MIN_E).to_numpy()
    low = (d.abs_b < 10).to_numpy()
    nd = (~d.has_dist).to_numpy()
    return {
        "lowb_nodist": base & low & nd,
        "lowb_dist": base & low & ~nd,
        "lowb_nodist_gspabsent": base & low & nd & ~d.gsp.to_numpy(),
        "lowb_all": base & low,
        "b_lt_5_nodist": base & (d.abs_b < 5).to_numpy() & nd,
        "highb_all": base & ~low,
    }


def select(d: pd.DataFrame) -> dict:
    """The constants, chosen on the calibration half by the rules of the pre-registration (S1-S3)."""
    cal = d[d.set == "cal"]
    # S1: scale = the grid value nearest to the median E_spec(B-V) / E_SFD of the distant stars at |b| >= 10 deg (fraction >= 0.9), 0.1 < E_SFD < 1.0
    far = cal[(cal.abs_b >= 10) & (cal.frac >= 0.9) & (cal.sfd_ebv > MIN_E) & (cal.sfd_ebv < 1.0)]
    ratio = float(np.median(far.e_bprp_spec / E_BPRP_PER_EBV / far.sfd_ebv))
    scale = min(GRID_SCALE, key=lambda s: abs(s - ratio))
    # S2: cap = the grid value with the smallest 84th percentile of |error| in the stratum "low latitude, no distance" (ties: the larger cap)
    st = strata(d)["lowb_nodist"] & (d.set == "cal").to_numpy()
    best = None
    for cap in GRID_CAP:
        m = metrics(d, e_use(d, scale, cap, 0.0), st)
        key = (m["p84_abs"], -(cap if cap is not None else 1e9))
        if best is None or key < best[0]:
            best = (key, cap, m)
    cap, m_cap = best[1], best[2]
    # S3: the drop of the correction for a star without a distance is chosen only if it lowers that p84 to <= 0.9 x the value without the drop
    drop = None
    for b0 in GRID_B0[1:]:
        m = metrics(d, e_use(d, scale, cap, b0), st)
        if m["p84_abs"] <= 0.9 * m_cap["p84_abs"] and (drop is None or m["p84_abs"] < drop[1]):
            drop = (b0, m["p84_abs"])
    return dict(scale=scale, median_ratio_far_stars=round(ratio, 3), n_far=int(len(far)), cap=cap, p84_nodist_with_cap=m_cap["p84_abs"], b0=drop[0] if drop else 0.0)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--table", type=Path, required=True)
    ap.add_argument("--giants", type=Path, default=V2 / "benchmark" / "giants" / "calibration")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--sets", default="cal", help="the calibration half is explored freely; 'conf' is only allowed with --confirm (one policy)")
    ap.add_argument("--confirm", type=Path, default=None, help="selected.json written by an earlier run: evaluate on the confirmation half the current code, that policy and its alternatives, once")
    a = ap.parse_args()
    t0 = RI.start()
    a.out.mkdir(parents=True, exist_ok=True)
    d = prepare(a.table, a.giants)
    if a.confirm is not None:
        sel = json.loads(a.confirm.read_text())
        pols = {"current": (1.0, None, 0.0, False), "current + sequence": (1.0, None, 0.0, True), "selected": (sel["scale"], sel["cap"], sel["b0"], False), "selected + sequence": (sel["scale"], sel["cap"], sel["b0"], True),
                "selected + drop (b0=5)": (sel["scale"], sel["cap"], 5.0, False), "scale only": (sel["scale"], None, 0.0, False), "cap only": (1.0, sel["cap"], 0.0, False)}
        rows = []
        for name, (sc_, cap_, b0_, seq_) in pols.items():
            e = e_use(d, sc_, cap_, b0_, seq_)
            for sname, m in strata(d).items():
                rows.append(dict(set="conf", policy=name, stratum=sname, **metrics(d, e, m & (d.set == "conf").to_numpy())))
        for sname, m in strata(d).items():
            rows.append(dict(set="conf", policy="no correction", stratum=sname, **metrics(d, np.full(len(d), np.nan), m & (d.set == "conf").to_numpy())))
        pd.DataFrame(rows).to_csv(a.out / "confirm.csv", index=False)
        RI.write(a.out, inputs=[a.table, a.confirm], t0=t0, note="task mo: the selected policy on the confirmation half, once")
        print("wrote", a.out / "confirm.csv")
        return 0
    if "conf" in a.sets:
        ap.error("the confirmation half is evaluated only with --confirm selected.json")
    rows = []
    for scale, cap, b0 in itertools.product(GRID_SCALE, GRID_CAP, GRID_B0):
        e = e_use(d, scale, cap, b0)
        for st in a.sets.split(","):
            for name, m in strata(d).items():
                mm = m & (d.set == st).to_numpy()
                rows.append(dict(set=st, scale=scale, cap=cap if cap is not None else "none", b0=b0, stratum=name, **metrics(d, e, mm)))
    t = pd.DataFrame(rows)
    t.to_csv(a.out / "policy_grid.csv", index=False)
    # the no-correction policy for reference
    ref = []
    for st in a.sets.split(","):
        for name, m in strata(d).items():
            mm = m & (d.set == st).to_numpy()
            ref.append(dict(set=st, policy="no correction", stratum=name, **metrics(d, np.full(len(d), np.nan), mm)))
    pd.DataFrame(ref).to_csv(a.out / "no_correction.csv", index=False)
    sel = select(d)
    (a.out / "selected.json").write_text(json.dumps(sel, indent=1) + "\n")
    print("selected on the calibration half:", sel)
    d[["cal_id", "set", "l", "b", "abs_b", "plx_snr", "has_dist", "frac", "gsp", "sfd_ebv", "e_bprp_spec"]].to_csv(a.out / "stars_used.csv.gz", index=False)
    RI.write(a.out, inputs=[a.table, a.giants / "apogee.csv.gz"], t0=t0, note="task mo: policies of the SFD column for stars against the spectroscopic reddening of the APOGEE stars")
    print("wrote", a.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
