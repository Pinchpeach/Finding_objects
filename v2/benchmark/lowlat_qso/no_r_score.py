#!/usr/bin/env python3
"""Score the runs of ``no_r_runs.py`` (PLAN_GBM_NO_R_2026-12-24.md, N3-N6).

    python no_r_score.py spectra --arms ARMS.csv --runs DIR [--masked DIR] --out OUT     # DIR/spectra holds the spectroscopy cones
    python no_r_score.py density --arms ARMS.csv --runs DIR --out OUT

``spectra``: every spectroscopic object of the sample (rules of ``rless_confirm.truth_table``, no per-class cap) with the label of every variant; with ``--masked`` also the labels of
the bricks with r after the Legacy Surveys r columns were hidden.  ``density``: QSO labels per square degree (z < 22.7) and the labels that change on objects with an observed r.
"""

from __future__ import annotations

import argparse
import json
import sys
from functools import lru_cache
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
import rless_confirm as C  # noqa: E402
import run_info as RI  # noqa: E402
from rless_confirm import D  # noqa: E402


COLUMNS = ("object_id", "ra", "dec", "primary_class", "parent_object_id", "flux_z", "desi_legacy_surveys_dr10__mw_transmission_z", "flux_ivar_r")


@lru_cache(maxsize=None)
def read_classified(folder: Path) -> pd.DataFrame:
    """The needed columns only (a table has 1,200 columns and up to 80 MB), identifiers as text as in ``dissect_ls_cones._read``.  Callers do not change the frame."""
    return pd.read_csv(folder / "classified_objects.csv", usecols=lambda c: c in COLUMNS, dtype={"object_id": str, "parent_object_id": str}, low_memory=False)


def variants(runs: Path) -> list[str]:
    from no_r_runs import VARIANTS

    return [v for v in VARIANTS if (runs / v).is_dir()]


def label_table(T: pd.DataFrame, runs: Path, names: list[str], prefix: str = "") -> pd.DataFrame:
    a = SimpleNamespace(scratch=runs)
    for v in names:
        T[f"{prefix}{v}"] = pd.concat([C.labels_of(a, v, g, S) for g, S in T.groupby("region")]).reindex(T.index)
    return T


def counts(T: pd.DataFrame, cols: list[str], reference: str) -> list[dict]:
    out = []
    q = T.truth.eq("QSO")
    for c in cols:
        hit, ref = q & T[c].eq("QSO"), q & T[reference].eq("QSO")
        lost = ref & ~hit
        out.append(dict(labels=c, n=len(T), right=int(T[c].eq(T.truth).sum()), qso=int(q.sum()), qso_found=int(hit.sum()), star_called_qso=int((T.truth.eq("STAR") & T[c].eq("QSO")).sum()),
                        galaxy_called_qso=int((T.truth.eq("GALAXY") & T[c].eq("QSO")).sum()), star_right=int((T.truth.eq("STAR") & T[c].eq("STAR")).sum()), star=int(T.truth.eq("STAR").sum()),
                        galaxy_right=int((T.truth.eq("GALAXY") & T[c].eq("GALAXY")).sum()), galaxy=int(T.truth.eq("GALAXY").sum()),
                        reference=reference, reference_found=int(ref.sum()), lost=int(lost.sum()), gained=int((hit & ~ref).sum()), lost_goes_to=json.dumps(T.loc[lost, c].value_counts().to_dict())))
    return out


def spectra(a) -> None:
    a.out.mkdir(parents=True, exist_ok=True)
    T = C.truth_table(SimpleNamespace(arms=a.arms, scratch=a.runs, out=a.out)).reset_index(drop=True)
    names = variants(a.runs)
    T = label_table(T, a.runs, names)
    rows = [dict(arm=arm) | r for arm, d in T.groupby("arm") for r in counts(d, names, "none")]
    if a.masked:
        B = T[T.arm.eq("B_control")].copy()
        mv = variants(a.masked)
        B = label_table(B, a.masked, mv, "masked_")
        rows += [dict(arm="B_control, r hidden") | r for r in counts(B, [f"masked_{v}" for v in mv], "none")]
        T = T.join(B[[f"masked_{v}" for v in mv]])
    T.to_csv(a.out / "spectra_labels.csv", index=False)
    R = pd.DataFrame(rows)
    R.to_csv(a.out / "spectra_counts.csv", index=False)
    print(R.drop(columns=["reference"]).to_string(index=False))


def density(a) -> None:
    a.out.mkdir(parents=True, exist_ok=True)
    arms, names, rows = pd.read_csv(a.arms), variants(a.runs), []
    for r in arms.itertuples():
        base = None
        for v in names:
            c = D.top_level(D.read_classified(a.runs / v / r.region))
            f, t, iv = (pd.to_numeric(c[k], errors="coerce") if k in c else pd.Series(np.nan, index=c.index) for k in ("flux_z", "desi_legacy_surveys_dr10__mw_transmission_z", "flux_ivar_r"))
            z = 22.5 - 2.5 * np.log10((f / t.where((t > 0) & (t <= 1.2), 1.0)).where(f > 0))
            q = c.primary_class.eq("QSO")
            base = c if v == "none" else base
            same = base is not None and c.object_id.tolist() == base.object_id.tolist()
            ch = c.primary_class.to_numpy() != base.primary_class.to_numpy() if same else np.zeros(len(c), bool)
            rows.append(dict(arm=r.arm, region=r.region, variant=v, objects=len(c), qso=int(q.sum()), qso_z_lt=int((q & (z < C.DENSITY_Z_LIMIT)).sum()), same_objects=same,
                             changed=int(ch.sum()), changed_r_observed=int((ch & (iv > 0).to_numpy()).sum()), r_observed=int((iv > 0).sum())))
    Q = pd.DataFrame(rows)
    Q.to_csv(a.out / "density_by_region.csv", index=False)
    area = np.pi * (C.CONE_RADIUS_ARCMIN / 60) ** 2
    G = Q.groupby(["arm", "variant"], sort=False).agg(cones=("region", "size"), objects=("objects", "sum"), qso=("qso", "sum"), qso_z_lt=("qso_z_lt", "sum"), same_objects=("same_objects", "sum"),
                                                     changed=("changed", "sum"), changed_r_observed=("changed_r_observed", "sum"), r_observed=("r_observed", "sum")).reset_index()
    G["qso_per_deg2"], G["qso_z_lt_per_deg2"] = G.qso / (area * G.cones), G.qso_z_lt / (area * G.cones)
    G.round(1).to_csv(a.out / "density.csv", index=False)
    print(G.round(1).to_string(index=False))


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("cmd", choices=["spectra", "density"])
    p.add_argument("--arms", type=Path, required=True)
    p.add_argument("--runs", type=Path, required=True)
    p.add_argument("--masked", type=Path)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    t0 = RI.start()
    D.read_classified = read_classified  # rless_confirm.truth_table and labels_of read through this name; set here, not on import, so that other users of D keep theirs
    {"spectra": spectra, "density": density}[a.cmd](a)
    RI.write(a.out, inputs=[a.arms], t0=t0, note=f"no_r_score {a.cmd}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
