"""Switches for objects whose Legacy Surveys DR10 row has no optical bands (task "커", 2026-11-30).  Every switch is off by default.

Where DR10 has no exposure in g, r or i, the Tractor row keeps ``flux = flux_ivar = nobs = 0`` for that band (measured on the 14 low-latitude cones of
``benchmark/lowlat_qso/results_2026-11-30_ls_residual``; the DR10 documentation does not say how a missing band is stored).  The derived magnitudes and colours are NaN, never 0
(``benchmark/lowlat_qso/results_2026-11-30_ls_bands/flux_zero_audit.csv``), so nothing reads the 0 as a measurement.  What happens is that the guards that need an optical band go
quiet: the colour kNN decides on (z - W1, W1 - W2) alone, the magnitude prior is 1.0 without r, the 2.55.0 "z only" gate needs ``flux_ivar_r > 0``, and the survey count of the low-latitude
switch counts the Legacy Surveys row as an independent survey whatever bands it has.  Of the Tractor rows of the 14 low-latitude cones with Legacy Surveys data, 26 % are "z only" (31 of
the 46 QSO labels that ``surveys2`` leaves are such rows); at |b| > 45 deg none of 25,363 rows are.

``V2_LS_BANDS`` is a comma list of

  knn_optical        the Legacy Surveys colour kNN (``LS-CKNN-001``) needs at least one OPTICAL colour (g - r or r - z) besides the infrared ones; otherwise it gives no evidence.  Basis:
                     Stern et al. 2012 and Assef et al. 2018 built the W1 - W2 selection for bright W2 (<~ 15-17) and Assef 2018 needs a redder cut at fainter W2; Chaussidon et al. 2023 (DESI)
                     use ten colours of grzW1W2 and r (``LITERATURE_LS_BANDS_2026-11-30.md``).  No paper gives the purity of a z - W1, W1 - W2 selection alone.
  knn_imaged         the same idea in its narrowest form: the colour kNN gives no evidence for a row with NO optical imaging at all (g, r, i all unobserved, i.e. a z-only row), however many infrared
                     colours it has.  A row with imaging in any of g, r, i is never touched, so nothing changes where the bands exist (``knn_optical`` also drops faint rows whose optical colours exceed
                     the colour-error limit 0.2).
  knn_robserved      post hoc (2.62.22, after the high-latitude cones showed the same fault in rows with g, i, z but no r): the colour kNN needs an OBSERVED r band (``flux_ivar_r > 0``).
                     Every optical colour of its reference (g - r, r - z) and its magnitude coordinate involve r, so without r the row is judged on infrared colours alone, as a z-only row.  A row with r
                     imaging is never touched, whatever the precision of its colours.
  prior_z            where no r magnitude exists (none of Legacy Surveys, PS1, SDSS, Gaia) and the Legacy Surveys r was NOT OBSERVED (``flux_ivar_r = 0``), the z magnitude of the Legacy Surveys row stands in for r in the magnitude priors
                     (``qso_options.r_mag`` and ``faint_class_prior.r_magnitude``).  An empirical stand-in (r - z ~ 0.3-1 for most faint sources): there is no literature on quasar counts in z or W1.
  prior_z_qso        post hoc (2.62.22, after the first calibration table showed that ``prior_z`` also moves STAR / GALAXY labels): ``prior_z`` for the QSO magnitude prior only
  prior_z_sg         post hoc: ``prior_z`` for the faint star / galaxy number-count prior only
  rchain_clean       (task "do") the r magnitude of ``qso_options.r_mag`` is read the way its comment says: every candidate of the chain (Legacy Surveys r, Pan-STARRS1 r, SDSS r, Gaia G)
                     must be a magnitude (5 < m < 30) before it is taken, and the SDSS column is ``std_mag__sdss_r``.  Default: the raw Pan-STARRS1 column's missing-value code -999 counts as a
                     measurement and hides the survey, the Gaia G and the ``prior_z`` stand-in behind it, and the SDSS column name matches no column (measured:
                     ``benchmark/lowlat_qso/results_2026-11-30_rless_cause``).
  hold_rless         (task "do") the simple prescription: a QSO label needs an r-band measurement (the clean chain above, or a Legacy Surveys r that was observed); an object without one is UNKNOWN
                     (LOW_CONFIDENCE, secondary reading QSO with the reason, column ``lowlat_qso_hold``) unless its class is a spectrum or a NED / SIMBAD physical type.  Where there is no r the
                     magnitude prior of the QSO odds is 1 (no suppression); the label then rests on colours that were built with r (Chaussidon et al. 2023: 16.5 < r < 23 and grzW1W2).
  hold_rless_ls      the same for the rows of the Legacy Surveys only (the objects of the DR10 gaps without r imaging); objects without a Legacy Surveys row are left to the other rules
  zonly_independent  a Legacy Surveys row with no g, r, i observation (z only) is not an independent optical detection: (a) ``lowlat_qso.n_surveys`` does not count it, and (b) the
                     2.55.0 gate of ``detection_quality.flag_ls_z_only`` also holds a z-only row whose r was NOT OBSERVED (``flux_ivar_r = 0``; the gate had asked for ``flux_ivar_r > 0``) and
                     that no survey but Legacy Surveys and AllWISE (whose W1, W2 are the same WISE imaging as the Legacy Surveys forced photometry) sees.
"""

from __future__ import annotations

import os

import numpy as np
import pandas as pd

OPTIONS = ("knn_optical", "knn_imaged", "knn_robserved", "prior_z", "prior_z_qso", "prior_z_sg", "zonly_independent", "rchain_clean", "hold_rless", "hold_rless_ls")
LS = "desi_legacy_surveys_dr10__"
LS_CATALOG = "DESI Legacy Surveys DR10"


def options() -> frozenset:
    raw = os.environ.get("V2_LS_BANDS", "").strip()
    got = [t.strip() for t in raw.split(",") if t.strip()]
    bad = [t for t in got if t not in OPTIONS]
    if bad:
        raise ValueError(f"V2_LS_BANDS={raw!r}: unknown {bad}; known: {list(OPTIONS)}")
    return frozenset(got)


def _col(df: pd.DataFrame, name: str) -> np.ndarray:
    return pd.to_numeric(df[name], errors="coerce").to_numpy(float) if name in df else np.full(len(df), np.nan)


def observed(df: pd.DataFrame, band: str) -> np.ndarray:
    """True where the Legacy Surveys row has imaging in ``band`` (``flux_ivar > 0``; a band without imaging has flux_ivar = 0)."""
    iv = _col(df, f"{LS}flux_ivar_{band}")
    with np.errstate(invalid="ignore"):
        return np.isfinite(iv) & (iv > 0)


def optical_observed(df: pd.DataFrame) -> np.ndarray:
    return observed(df, "g") | observed(df, "r") | observed(df, "i")


def z_only(df: pd.DataFrame) -> np.ndarray:
    """z observed, none of g, r, i observed: the row of a DR10 area with z imaging only (the row is there for the z and WISE forced photometry)."""
    return observed(df, "z") & ~optical_observed(df)
