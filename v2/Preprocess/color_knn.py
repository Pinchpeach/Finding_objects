"""Nonparametric colour-space class evidence (k nearest neighbours).

Stars, galaxies and quasars occupy curved, overlapping regions of optical/IR
colour space (the stellar locus, e.g. Covey et al. 2007; the mid-IR excess of
galaxies and quasars used by DESI target selection, Zhou et al. 2023 and
Chaussidon et al. 2023).  A linear model on colours cannot follow the stellar
locus, so it learns whatever split the training set rewards (e.g. "red point
source = star"), which breaks for faint objects without a morphology
measurement.  kNN classification in colour space (Ball et al. 2007, ApJ 663,
774; instance-based star/galaxy/QSO classification of SDSS) has no such shape restriction.

The reference set holds Legacy Surveys colours of spectroscopically classified
benchmark objects (train split only).  An object is compared only with
reference objects measured in the same colours (at least two), so a missing
colour is never imputed.  Output is the Laplace-smoothed class fraction among
the k nearest neighbours; Stage 5 learns how much to trust it.
"""

from __future__ import annotations
import importlib.util as _ilu
from pathlib import Path
import numpy as np
import pandas as pd

_lbs = _ilu.spec_from_file_location("v2_ls_bands_knn", Path(__file__).resolve().parent / "ls_bands.py")
LS_BANDS = _ilu.module_from_spec(_lbs)  # V2_LS_BANDS (2.62.18)
_lbs.loader.exec_module(LS_BANDS)

# The dereddened r magnitude (scaled: 4 mag of r count like 1 mag of colour)
# is a kNN coordinate too, so a faint object is compared with reference
# objects of similar depth: at r > 21 colour errors grow and the class mix
# changes (2.6.5).  On the DESI DR1 held-out split the kNN alone goes from
# 0.805 to 0.834 accuracy (0.932 -> 0.959 at fraction >= 0.8).  It never counts
# towards MIN_COLORS.  Basis: XDQSO (Bovy et al. 2011, ApJ 729, 141) models the
# star / quasar colour densities as functions of apparent magnitude, because
# both the colour distributions and the class number counts change with depth.
MAG_DIMS = {"ls_r_mag_scaled": ("desi_legacy_surveys_dr10__flux_r", "desi_legacy_surveys_dr10__mw_transmission_r", 4.0)}
COLORS = ("ls_g_r_color", "ls_r_z_color", "ls_z_w1_color", "ls_w1_w2_color", "ls_r_mag_scaled")
# Pan-STARRS1 PSF colours cover the whole sky north of Dec -30 (also where the
# Legacy Surveys are missing or unavailable).  Not dereddened: PS1 rows carry
# no extinction, so this set is less reliable at low Galactic latitude.
PS1_COLORS = ("ps1_g_r_color", "ps1_r_i_color", "ps1_i_z_color", "ps1_z_y_color")
COLOR_SETS = {"LS-CKNN-001": COLORS, "PS1-CKNN-001": PS1_COLORS}
OPTICAL_COLORS = ("ls_g_r_color", "ls_r_z_color")  # the optical colours of the Legacy Surveys set (z-W1 and W1-W2 are infrared)
# A colour enters only if its propagated error (``<colour>_err``) is at most this.
MAX_COLOR_ERR = 0.2
CLASSES = ("STAR", "GALAXY", "QSO")
REFERENCE_PATH = Path(__file__).with_name("color_reference.csv.gz")
K = 31
MIN_COLORS = 2
CHUNK = 1024


def load_reference(path=REFERENCE_PATH):
    path = Path(path)
    if not path.exists():
        return None
    ref = pd.read_csv(path)
    return ref if "truth_class" in ref.columns else None


def color_matrix(df: pd.DataFrame, colors) -> np.ndarray:
    """Colours as floats; NaN where missing or where ``<colour>_err`` > MAX_COLOR_ERR."""
    cols = []
    for c in colors:
        if c in MAG_DIMS and c not in df:
            flux, mw, scale = MAG_DIMS[c]
            f = pd.to_numeric(df[flux], errors="coerce") if flux in df else pd.Series(np.nan, index=df.index)
            t = pd.to_numeric(df[mw], errors="coerce").fillna(1.0) if mw in df else 1.0
            cols.append(((22.5 - 2.5 * np.log10((f / t).where(f > 0))) / scale).to_numpy(float))
            continue
        v = pd.to_numeric(df[c], errors="coerce") if c in df else pd.Series(np.nan, index=df.index)
        if f"{c}_err" in df:
            v = v.where(pd.to_numeric(df[f"{c}_err"], errors="coerce") <= MAX_COLOR_ERR)
        cols.append(v.to_numpy(float))
    return np.column_stack(cols)


def class_fractions(df: pd.DataFrame, ref: pd.DataFrame, k: int = K, ids=None, colors=COLORS):
    """Return (n, 3) smoothed STAR/GALAXY/QSO fractions; NaN rows lack colours.

    ``ids`` (optional, aligned with ``df``) are matched against ``ref.id`` so a
    reference object never counts itself (leave-one-out on the train split).
    """
    # A reference built before a magnitude dimension existed simply lacks it.
    colors = tuple(c for c in colors if c in ref or c not in MAG_DIMS)
    X = color_matrix(df, colors)
    if not all(c in ref for c in colors):
        return np.full((len(df), len(CLASSES)), np.nan)
    R = ref[list(colors)].to_numpy(float)
    y = ref["truth_class"].map({c: i for i, c in enumerate(CLASSES)}).to_numpy()
    rid = ref["id"].astype(str).to_numpy() if ids is not None and "id" in ref else None
    out = np.full((len(df), len(CLASSES)), np.nan)
    present = ~np.isnan(X)
    patterns = {}
    is_colour = np.array([c not in MAG_DIMS for c in colors])
    # V2_LS_BANDS=knn_optical (2.62.18): the Legacy Surveys set needs an optical colour besides the infrared ones (a z-only row has only z-W1, W1-W2)
    is_optical = np.array([c in OPTICAL_COLORS for c in colors])
    need_optical = bool(is_optical.any()) and "knn_optical" in LS_BANDS.options()
    # V2_LS_BANDS=knn_imaged (2.62.18): only a row with no optical imaging at all (z only) is held back, the colours' own precision is not asked
    opts = LS_BANDS.options()
    unimaged = LS_BANDS.z_only(df) if is_optical.any() and "knn_imaged" in opts else np.zeros(len(df), bool)
    if is_optical.any() and "knn_robserved" in opts:  # V2_LS_BANDS=knn_robserved: no r imaging -> no optical colour can exist in the reference's sense
        unimaged = unimaged | ~LS_BANDS.observed(df, "r")
    for i, p in enumerate(map(tuple, present)):
        if unimaged[i]:
            continue
        if int(np.sum(np.array(p) & is_colour)) >= MIN_COLORS and (not need_optical or np.any(np.array(p) & is_optical)):
            patterns.setdefault(p, []).append(i)
    for p, rows in patterns.items():
        cols = np.array(p)
        cand = np.flatnonzero(~np.isnan(R[:, cols]).any(axis=1))
        kk = min(k, len(cand) - 1)
        if kk < 1:
            continue
        Rc = R[np.ix_(cand, cols)]
        yc = y[cand]
        rn = (Rc * Rc).sum(axis=1)
        pos = {v: j for j, v in enumerate(rid[cand])} if rid is not None else {}
        rows = np.array(rows)
        for s in range(0, len(rows), CHUNK):
            r = rows[s : s + CHUNK]
            Xr = X[np.ix_(r, cols)]
            D = (Xr * Xr).sum(axis=1)[:, None] + rn[None, :] - 2.0 * Xr @ Rc.T
            if pos:
                for a, oid in enumerate(np.asarray(ids)[r]):
                    j = pos.get(str(oid))
                    if j is not None:
                        D[a, j] = np.inf
            nn = np.argpartition(D, kk - 1, axis=1)[:, :kk]
            counts = np.stack([(yc[nn] == c).sum(axis=1) for c in range(len(CLASSES))], axis=1)
            out[r] = (counts + 1.0) / (kk + len(CLASSES))
    return out
