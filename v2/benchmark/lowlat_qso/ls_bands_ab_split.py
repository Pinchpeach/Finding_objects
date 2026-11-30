#!/usr/bin/env python3
"""Set B A/B of ``V2_LS_BANDS`` (review session request after 2.62.22): the matched truth objects of two A/B variants, split by the Legacy Surveys
imaging of their row.

    python ls_bands_ab_split.py --exp v2/benchmark/experiments/ls_bands_setb --base base --variant lsbki_pzq --out DIR

Input: the ``truth_probs_<variant>.csv.gz`` files that ``compare_ab_fields.py`` writes into the experiment folder (the truth objects matched in every
variant, with ``ours`` and the Legacy Surveys ``flux_ivar_<band>`` of the matched object since 2.62.23).  The groups, fixed before the run
(``PREDICTIONS_LS_BANDS_SETB_2026-11-30.md``):

* ``r_observed``: the Legacy Surveys row has r imaging (``flux_ivar_r > 0``);
* ``no_r_imaging``: a Legacy Surveys row without r imaging (``flux_ivar_r = 0``); ``z_only`` is the part with z imaging and no g, r, i;
* ``no_ls_row``: no Legacy Surveys row (every ``flux_ivar`` missing).

Per group and variant: objects, accuracy, QSO precision (true QSO among QSO labels), QSO recall (QSO labels among true QSO), QSO labels, labels
that differ from the base variant, and the paired McNemar test of correctness against the base (``field_stats.mcnemar``).

Added after the set B run (post hoc, 2.62.24): ``probs_changed``, the objects whose class probabilities (``p_star``, ``p_galaxy``, ``p_qso``) differ
from the base by more than ``1e-9``, and ``qso_prior_changed``, those whose QSO magnitude prior (``prior_qso_magnitude``) differs.  The pre-registered
power rule counted the objects of a group; these two count the objects the switch actually acted on, so that "no label changed" can be told apart
from "nothing to act on".

Written: ``ab_split.csv`` and ``run_info.json``.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
BENCH = HERE.parent
sys.path.insert(0, str(BENCH))
import field_stats as FS  # noqa: E402
import run_info as RI  # noqa: E402

LS = "desi_legacy_surveys_dr10__"
KEY = ["field", "t_ra", "t_dec"]
PROBS = ("p_star", "p_galaxy", "p_qso")
TOUCH = 1e-9  # a probability that moved by more than this was acted on (the outputs are written with more digits)


def groups(d: pd.DataFrame) -> pd.Series:
    """The imaging group of each matched object (see the module docstring)."""
    iv = {b: pd.to_numeric(d[f"{LS}flux_ivar_{b}"], errors="coerce") if f"{LS}flux_ivar_{b}" in d else pd.Series(np.nan, index=d.index)
          for b in "griz"}  # fmt: skip
    has_row = pd.concat(iv.values(), axis=1).notna().any(axis=1)
    r_obs = iv["r"].fillna(0) > 0
    z_only = (iv["z"].fillna(0) > 0) & (iv["g"].fillna(0) <= 0) & (iv["r"].fillna(0) <= 0) & (iv["i"].fillna(0) <= 0)
    g = pd.Series("no_ls_row", index=d.index)
    g[has_row & r_obs] = "r_observed"
    g[has_row & ~r_obs] = "no_r_imaging"
    return g.where(~(has_row & ~r_obs & z_only), "no_r_imaging_z_only")


def metrics(truth: pd.Series, ours: pd.Series) -> dict:
    t_q, o_q = truth.eq("QSO"), ours.eq("QSO")
    return dict(n=int(len(truth)), acc=round(100 * float((truth == ours).mean()), 3) if len(truth) else None,
                qso_labels=int(o_q.sum()), true_qso=int(t_q.sum()),
                qso_precision=round(100 * float((t_q & o_q).sum() / o_q.sum()), 2) if o_q.any() else None,
                qso_recall=round(100 * float((t_q & o_q).sum() / t_q.sum()), 2) if t_q.any() else None)  # fmt: skip


def _moved(b: pd.DataFrame, v: pd.DataFrame, cols) -> int:
    """Objects for which any of ``cols`` (present in both tables) differs by more than ``TOUCH``; a value present in one table only counts as moved."""
    cols = [c for c in cols if c in b and c in v]
    if not cols:
        return 0
    x, y = (t[cols].apply(pd.to_numeric, errors="coerce").to_numpy(float) for t in (b, v))
    moved = (np.abs(x - y) > TOUCH) | (np.isnan(x) != np.isnan(y))
    return int(moved.any(axis=1).sum())


def split(base: pd.DataFrame, var: pd.DataFrame, name: str) -> pd.DataFrame:
    b = base.assign(k=base[KEY].round(6).apply(tuple, axis=1)).drop_duplicates("k").set_index("k")
    v = var.assign(k=var[KEY].round(6).apply(tuple, axis=1)).drop_duplicates("k").set_index("k")
    common = b.index.intersection(v.index)
    b, v = b.loc[common], v.loc[common]
    g = groups(b)  # the imaging of the matched object: the same rows in both variants (the switch does not change Stage 1)
    rows = []
    for label, mask in [("all", pd.Series(True, index=g.index)), ("r_observed", g.eq("r_observed")),
                        ("no_r_imaging (incl. z_only)", g.str.startswith("no_r_imaging")), ("no_r_imaging_z_only", g.eq("no_r_imaging_z_only")),
                        ("no_ls_row", g.eq("no_ls_row"))]:  # fmt: skip
        bm, vm = b[mask], v[mask]
        okb, okv = (bm.ours == bm.t_truth).to_numpy(), (vm.ours == vm.t_truth).to_numpy()
        p, only_v, only_b = FS.mcnemar(okv, okb) if len(bm) else (None, 0, 0)
        rows.append(dict(group=label, variant="base", **metrics(bm.t_truth, bm.ours)))
        rows.append(dict(group=label, variant=name, **metrics(vm.t_truth, vm.ours), labels_changed=int((bm.ours != vm.ours).sum()),
                         probs_changed=_moved(bm, vm, PROBS), qso_prior_changed=_moved(bm, vm, ["prior_qso_magnitude"]),
                         mcnemar_p=p, only_variant_right=only_v, only_base_right=only_b))  # fmt: skip
    return pd.DataFrame(rows)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--exp", type=Path, required=True, help="the experiment folder with truth_probs_<variant>.csv.gz")
    ap.add_argument("--base", default="base")
    ap.add_argument("--variant", required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    t0 = RI.start()
    files = [a.exp / f"truth_probs_{a.base}.csv.gz", a.exp / f"truth_probs_{a.variant}.csv.gz"]
    base, var = (pd.read_csv(f, low_memory=False) for f in files)
    out = split(base, var, a.variant)
    a.out.mkdir(parents=True, exist_ok=True)
    out.to_csv(a.out / "ab_split.csv", index=False)
    with pd.option_context("display.width", 250):
        print(out.to_string(index=False))
    RI.write(a.out, files, t0=t0, note=f"set B A/B of V2_LS_BANDS split by Legacy Surveys imaging: {a.base} vs {a.variant}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
