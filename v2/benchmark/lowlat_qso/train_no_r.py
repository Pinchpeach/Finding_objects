#!/usr/bin/env python3
"""Train the Legacy Surveys boosted model without the r band (PLAN_GBM_NO_R_2026-12-24.md) and compare it with the shipped feature set on the same held-out spectra.

    python train_no_r.py --out DIR      # DIR/ls_gbm_no_r_model.npz, holdout.csv, run_info.json

A separate model without the missing feature is preferred to filling the feature in (Saar-Tsechansky & Provost 2007, JMLR 8, 1623).  Training rows, hyper-parameters, split and
export are those of ``train_ls_gbm.py``; only the features differ.  ``both`` is fitted again here because the shipped file was not written with this split's report by r.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import run_info as RI  # noqa: E402
import train_ls_gbm as T  # noqa: E402
from train_ls_gbm import ls_gbm  # noqa: E402

SEED = 7
TRAIN = T.BENCH / "desi_gbm_truth" / "train.csv.gz"
NO_R = ("z_mag", "g_z", "g_w1", "zw1_gz", "z_w1", "w1_w2", "log_snr_z", *[f"type_{t}" for t in ls_gbm.TYPES], "dchisq_rex_rel_log", "size_sig_log")
R_BINS = ((0, 30), (0, 19), (19, 21), (21, 22), (22, 23))


def no_r_features(F: pd.DataFrame) -> np.ndarray:
    """The columns of ``NO_R`` from a frame with the production column names; r is never read."""
    def mag(b):
        f, t = F[ls_gbm.P + f"flux_{b}"], F[ls_gbm.P + f"mw_transmission_{b}"]
        return (22.5 - 2.5 * np.log10((f / t).where((f > 0) & (t > 0)))).to_numpy(float)

    z, g, w1 = mag("z"), mag("g"), mag("w1")
    own = {"z_mag": z, "g_z": g - z, "g_w1": g - w1, "zw1_gz": (z - w1) - (0.4 * (g - z) - 0.6)}  # DESI star locus (z-W1 against r-z) written with r-z ~ (g-z)/2
    rest = [n for n in NO_R if n not in own]
    return np.column_stack([*[own[n] for n in NO_R if n in own], ls_gbm.features(F, names=rest)])


def main() -> int:
    from sklearn.ensemble import HistGradientBoostingClassifier

    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    t0 = RI.start()
    a.out.mkdir(parents=True, exist_ok=True)
    d = pd.read_csv(TRAIN, low_memory=False)
    d = d[d.spectype.isin(ls_gbm.CLASSES)].reset_index(drop=True)
    F = T.production_frame(d)
    names = ls_gbm.FEATURES + ls_gbm.FIT_FEATURES
    X, N = ls_gbm.features(F, names=names), no_r_features(F)
    y = d.spectype.map({c: i for i, c in enumerate(ls_gbm.CLASSES)}).to_numpy()
    keep = np.isfinite(X[:, 0]) | np.isfinite(X[:, 3])  # the rows of the shipped model
    X, N, y = X[keep], N[keep], y[keep]
    hold = np.random.default_rng(SEED).random(len(y)) < 0.1
    rows = []
    for name, A in (("both", X), ("no_r", N)):
        m = HistGradientBoostingClassifier(max_iter=400, learning_rate=0.08, max_leaf_nodes=31, min_samples_leaf=40, l2_regularization=1.0, early_stopping=True, validation_fraction=0.1,
                                           n_iter_no_change=20, random_state=SEED).fit(A[~hold], y[~hold])
        if name == "no_r":
            T.export(m, a.out / "ls_gbm_no_r_model.npz", NO_R)
        q, t, r = m.predict(A[hold]), y[hold], X[hold, 0]
        for lo, hi in R_BINS:
            i = (r >= lo) & (r < hi)
            rows.append(dict(model=name, r=f"{lo}-{hi}", n=int(i.sum()), accuracy=round(100 * (q[i] == t[i]).mean(), 2))
                        | {f"recall_{c}": round(100 * (q[i & (t == j)] == j).mean(), 1) for j, c in enumerate(ls_gbm.CLASSES)}
                        | {f"n_{c}": int((i & (t == j)).sum()) for j, c in enumerate(ls_gbm.CLASSES)}
                        | {"purity_QSO": round(100 * (t[i & (q == 2)] == 2).mean(), 1)})
    R = pd.DataFrame(rows)
    R.to_csv(a.out / "holdout.csv", index=False)
    RI.write(a.out, inputs=[TRAIN], t0=t0, note="train_no_r")
    print(R.to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
