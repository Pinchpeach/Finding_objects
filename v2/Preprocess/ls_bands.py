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
  prior_zr           (task "do", after the calibration showed that ``prior_z`` leaves 7-24 % of the extended sources at z 21.5-22.7 without a GALAXY label: a z magnitude stands in for r as if r = z,
                     but r is fainter than z by 0.8-1.2 mag for the objects of the control bricks) ``prior_z`` for both priors with r = band + (r - band) of the control bricks: the first detected band of
                     z, i, g, plus the median colour of the objects of the same Legacy Surveys type group (``STAND_IN_OFFSETS``, measured by ``benchmark/lowlat_qso/stand_in_offsets.py`` on the 120
                     control cones of the calibration sample, colours only).  Replaces ``prior_z`` where both are set.
  rchain_clean       (task "do") the r magnitude of ``qso_options.r_mag`` is read the way its comment says: every candidate of the chain (Legacy Surveys r, Pan-STARRS1 r, SDSS r, Gaia G)
                     must be a magnitude (5 < m < 30) before it is taken, and the SDSS column is ``std_mag__sdss_r``.  Default: the raw Pan-STARRS1 column's missing-value code -999 counts as a
                     measurement and hides the survey, the Gaia G and the ``prior_z`` stand-in behind it, and the SDSS column name matches no column (measured:
                     ``benchmark/lowlat_qso/results_2026-11-30_rless_cause``).
  hold_rless         (task "do") the simple prescription: a QSO label needs an r-band measurement (the clean chain above, or a Legacy Surveys r that was observed); an object without one is UNKNOWN
                     (LOW_CONFIDENCE, secondary reading QSO with the reason, column ``lowlat_qso_hold``) unless its class is a spectrum or a NED / SIMBAD physical type.  Where there is no r the
                     magnitude prior of the QSO odds is 1 (no suppression); the label then rests on colours that were built with r (Chaussidon et al. 2023: 16.5 < r < 23 and grzW1W2).
  hold_rless_ls      the same for the rows of the Legacy Surveys only (the objects of the DR10 gaps without r imaging); objects without a Legacy Surveys row are left to the other rules
  rsn_flux, rsn_limit, rsn_post   (task "ro", 2026-12-01; at most one of the three) the QSO magnitude prior of an object whose Legacy Surveys r was OBSERVED (``flux_ivar_r > 0``) but has S/N < 3 and
                     that no survey measures (the chain of ``qso_options.r_mag`` is empty, so the prior was 1): ``ls_r_mag`` is defined only for S/N >= 3 (``03_extract_features.ls_mag``), whereas the
                     faint star / galaxy prior has always read these objects.  ``rsn_flux``: the plain dereddened AB magnitude of the positive flux (Hogg & Turner 1998: biased bright at S/N < 4, undefined for
                     flux <= 0, which then keep no prior); ``rsn_limit``: the dereddened 3 sigma upper-limit magnitude for every such object (flux <= 0 included; Lupton, Gunn & Szalay 1999 call the
                     replacement of a flux by an upper limit a loss of information); ``rsn_post``: no magnitude, the prior fraction is the average of ``PI_QSO`` over the posterior of the true flux (Gaussian
                     likelihood of the measured flux, flat prior, true flux > 0; Benitez 2000 Eq. 10 in spirit; flux <= 0 included).  ``LITERATURE_RSN_PRIOR_2026-12-01.md``.
  gbm_no_r           (2.70.0) a row whose r was NOT OBSERVED but with g and z observed and z detected gets the boosted-tree evidence ``LS-GBM-001`` from a second model trained without r
                     (``ls_gbm.py``); by default such a row gets none.  Meant to be used with ``prior_zr,rchain_clean``: those two remove the false QSO labels of r-less sky, this one gives back most of the
                     quasars they lose (real DESI quasars lost with r hidden: 22 of 50 without it, 2 of 50 with it; galaxies called QSO 7 -> 15 of 458).  Exploratory values
                     (``benchmark/lowlat_qso/results_2026-12-24_no_r_gbm``).  Alone it only halves the QSO label density of r-less sky (2,933 -> 1,374 per deg^2, against 201 with all three).
  zonly_independent  a Legacy Surveys row with no g, r, i observation (z only) is not an independent optical detection: (a) ``lowlat_qso.n_surveys`` does not count it, and (b) the
                     2.55.0 gate of ``detection_quality.flag_ls_z_only`` also holds a z-only row whose r was NOT OBSERVED (``flux_ivar_r = 0``; the gate had asked for ``flux_ivar_r > 0``) and
                     that no survey but Legacy Surveys and AllWISE (whose W1, W2 are the same WISE imaging as the Legacy Surveys forced photometry) sees.
"""

from __future__ import annotations

import os

import numpy as np
import pandas as pd

OPTIONS = ("knn_optical", "knn_imaged", "knn_robserved", "prior_z", "prior_z_qso", "prior_z_sg", "zonly_independent", "rchain_clean", "hold_rless", "hold_rless_ls", "prior_zr", "rsn_flux", "rsn_limit", "rsn_post", "gbm_no_r")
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


# median (r - b) of the objects of the 120 control cones of the calibration sample that have r and b detected, b in the window of ``stand_in_offsets.WINDOW``; by Legacy Surveys type group
# (extended = REX, EXP, DEV, SER; PSF; all = every other type and rows without a type).  benchmark/lowlat_qso/results_2026-11-30_rless_cause/stand_in_offsets.csv
STAND_IN_OFFSETS = {
    "z": {"extended": 0.839, "PSF": 1.208, "all": 0.928},
    "i": {"extended": 0.509, "PSF": 0.819, "all": 0.578},
    "g": {"extended": -0.712, "PSF": -1.197, "all": -0.797},
}
EXTENDED_TYPES = ("REX", "EXP", "DEV", "SER")


def stand_in_r(df: pd.DataFrame) -> np.ndarray:
    """The r magnitude a row without r would have: its first detected band of z, i, g (dereddened AB) plus the median r - band colour of its type group; NaN where none of the three is detected."""
    n = len(df)
    typ = df[f"{LS}type"].astype(str).str.strip().str.upper().to_numpy() if f"{LS}type" in df else np.full(n, "")
    group = np.where(np.isin(typ, EXTENDED_TYPES), "extended", np.where(typ == "PSF", "PSF", "all"))
    out = np.full(n, np.nan)
    for b in ("z", "i", "g"):
        f, t = _col(df, f"{LS}flux_{b}"), _col(df, f"{LS}mw_transmission_{b}")
        t = np.where(np.isfinite(t) & (t > 0), t, 1.0)
        with np.errstate(divide="ignore", invalid="ignore"):
            m = np.where(f > 0, 22.5 - 2.5 * np.log10(f / t), np.nan)
        off = np.array([STAND_IN_OFFSETS[b][g] for g in group])
        out = np.where(np.isfinite(out), out, m + off)
    return out


def optical_observed(df: pd.DataFrame) -> np.ndarray:
    return observed(df, "g") | observed(df, "r") | observed(df, "i")


def z_only(df: pd.DataFrame) -> np.ndarray:
    """z observed, none of g, r, i observed: the row of a DR10 area with z imaging only (the row is there for the z and WISE forced photometry)."""
    return observed(df, "z") & ~optical_observed(df)
