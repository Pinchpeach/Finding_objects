#!/usr/bin/env python3
"""The candidate rules for the printed position of an object, ranked by documented astrometric accuracy and by epoch (task "퍼", 2026-12-01; ``PREREG_BEST_POSITION_2026-12-01.md`` ADDENDUM 1).

The rank error of a member row ``i`` of catalogue ``c`` (the member with the smallest one is printed; ties as in ``object_position.best_positions``):

    sigma_i^2 = sigma_floor(c, m)^2 + sigma_stat_i^2 + sigma_epoch_i^2          (arcsec)

* ``sigma_floor``: the accuracy the catalogue's own documentation or paper states (``DOC``; ``LITERATURE_ASTROMETRY_ACCURACY_2026-12-01.md``).  SDSS and the 2MASS brightness split depend on the magnitude;
  a catalogue with no documented number (radio, X-ray, variability lists, literature compilations) keeps its own error as given, floored at 0.02'' like the association's effective error.
* ``sigma_stat``: ``kind = "D"`` (documented): only the formal errors that the documentation defines as errors: 2MASS ``err_maj`` (``poserr_arcsec``) and the Legacy Surveys formal error from
  ``ra_ivar`` / ``dec_ivar`` (``ls_sigma_arcsec``).  ``kind = "P"`` (photon noise): FWHM / (2 S/N) for every optical / infrared row with a signal-to-noise (the form Wright et al. 2010 state for WISE
  at lower S/N; applied to the other catalogues as a stated modelling choice, not as a law the literature proves); a row without S/N counts as S/N = 1.
* ``sigma_epoch``: ``sigma_mu * |t_i - 2016.0|``, ``sigma_mu`` in mas/yr, for a row whose object has no proper motion from any member (every object of the Gaia-excluded test; a Gaia row is never
  penalised).  The printed position is the member's own at its own epoch (no propagation), as ``object_position`` does.

Nothing here reads a truth.  ``choose`` returns the same columns as ``validate_against_gaia.Variant.choose``.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

GAIA, LS, PS1, SDSS, TMASS, WISE, GALEX = ("Gaia DR3", "DESI Legacy Surveys DR10", "Pan-STARRS1 DR2 MeanObject", "SDSS DR18 PhotoObj", "2MASS PSC", "AllWISE", "GALEX AIS")
T_REF = 2016.0  # the Gaia reference epoch
OPT_IR = (LS, PS1, SDSS, TMASS, WISE, GALEX)  # the rows that get the photon-noise term of kind "P"

# the floors (arcsec) of the documents; each entry names its source in LITERATURE_ASTROMETRY_ACCURACY_2026-12-01.md
DOC = {
    GAIA: 0.001,  # EDR3: 0.01-1 mas by G (summary of Table 3), systematics < 0.05 mas
    LS: 0.02,  # Dey+2019 sect 7.1 "rms scatters of ~20 mas"; the DR10 page: "typically smaller than +-0.03''"
    PS1: 0.022,  # Magnier+2020 sect 7.1.3 "median per-measurement error floor of ~22 mas"
    WISE: 0.10,  # IRSA Explanatory Supplement IV.4.c "~0.1'' (1-sigma per axis) for high S/N sources"
    GALEX: 0.5,  # Morrissey+2007 "of order 0.5'' RMS"
}
SDSS_BRIGHT, SDSS_FAINT, SDSS_R_BRIGHT, SDSS_R_FAINT = 0.045, 0.100, 20.0, 22.0  # Pier+2003: 45 mas (r < 20) -> 100 mas (r ~ 22)
TMASS_BRIGHT_KS, TMASS_BRIGHT, TMASS_MID = 9.0, 0.12, 0.075  # IRSA 2MASS: ~120 mas brighter than Ks = 9, 70-80 mas for 9 < Ks < 14
OTHER_FLOOR = 0.02  # a catalogue without a documented number: its own error, floored as the association does
SIGMA_MU_MAS_YR = (0.0, 10.0, 20.0)  # the candidates of the unknown proper-motion scale (calibration picks one)
KINDS = ("D", "P")


def sigma_floor(o: pd.DataFrame) -> np.ndarray:
    cat = o["catalog"].to_numpy(object)
    mag = pd.to_numeric(o["mag"], errors="coerce").to_numpy(float) if "mag" in o else np.full(len(o), np.nan)
    band = o["mag_band"].to_numpy(object) if "mag_band" in o else np.full(len(o), "", object)
    pos = pd.to_numeric(o["poserr_arcsec"], errors="coerce").to_numpy(float)
    out = np.where(np.isfinite(pos), np.maximum(pos, OTHER_FLOOR), np.maximum(OTHER_FLOOR, 0.0))
    out = np.where(np.isfinite(pos), out, 99.0)  # no error at all: last
    for c, v in DOC.items():
        out = np.where(cat == c, v, out)
    sd = (cat == SDSS)
    r = np.where(sd & np.isin(band, ("r", "i", "g")) & np.isfinite(mag), mag, np.nan)
    frac = np.clip((r - SDSS_R_BRIGHT) / (SDSS_R_FAINT - SDSS_R_BRIGHT), 0.0, 1.0)
    sdss = np.where(np.isfinite(r), SDSS_BRIGHT + frac * (SDSS_FAINT - SDSS_BRIGHT), SDSS_BRIGHT)
    out = np.where(sd, sdss, out)
    tm = (cat == TMASS)
    ks = np.where(tm & (band == "Ks") & np.isfinite(mag), mag, np.nan)
    out = np.where(tm, np.where(np.isfinite(ks) & (ks <= TMASS_BRIGHT_KS), TMASS_BRIGHT, TMASS_MID), out)
    return out


def sigma_stat(o: pd.DataFrame, kind: str) -> np.ndarray:
    cat = o["catalog"].to_numpy(object)
    n = len(o)
    if kind == "D":
        pos = pd.to_numeric(o["poserr_arcsec"], errors="coerce").to_numpy(float)
        ls = pd.to_numeric(o["ls_sigma_arcsec"], errors="coerce").to_numpy(float) if "ls_sigma_arcsec" in o else np.full(n, np.nan)
        out = np.zeros(n)
        out = np.where(cat == TMASS, np.where(np.isfinite(pos), pos, 0.0), out)
        out = np.where(cat == LS, np.where(np.isfinite(ls), ls, 0.0), out)
        return out
    if kind == "P":
        fwhm = pd.to_numeric(o["psf_fwhm_arcsec"], errors="coerce").to_numpy(float) if "psf_fwhm_arcsec" in o else np.full(n, np.nan)
        snr = pd.to_numeric(o["snr"], errors="coerce").to_numpy(float) if "snr" in o else np.full(n, np.nan)
        snr = np.where(np.isfinite(snr) & (snr > 0), snr, 1.0)
        return np.where(np.isin(cat, OPT_IR) & np.isfinite(fwhm) & (fwhm > 0), fwhm / (2.0 * snr), 0.0)
    raise ValueError(f"kind {kind!r}: expected one of {KINDS}")


def sigma_epoch(o: pd.DataFrame, sigma_mu_mas_yr: float) -> np.ndarray:
    cat = o["catalog"].to_numpy(object)
    t = pd.to_numeric(o["ref_epoch"], errors="coerce").to_numpy(float)
    dt = np.where(np.isfinite(t), np.abs(t - T_REF), 0.0)
    return np.where(cat == GAIA, 0.0, sigma_mu_mas_yr / 1000.0 * dt)


def rank_sigma(o: pd.DataFrame, kind: str, sigma_mu_mas_yr: float) -> np.ndarray:
    return np.sqrt(sigma_floor(o) ** 2 + sigma_stat(o, kind) ** 2 + sigma_epoch(o, sigma_mu_mas_yr) ** 2)


def choose(o: pd.DataFrame, kind: str, sigma_mu_mas_yr: float, tie_priority: tuple) -> pd.DataFrame:
    """One row per ``object_id``: the member with the smallest rank error; ties by the catalogue's own measured error, ``tie_priority``, the catalogue name and the detection id (as ``best_positions``)."""
    a = o[["object_id", "catalog", "ra", "dec"]].copy()
    a["detection_id"] = o["detection_id"].astype(str) if "detection_id" in o else ""
    a["epoch"] = pd.to_numeric(o["ref_epoch"], errors="coerce") if "ref_epoch" in o else np.nan
    a["ra"], a["dec"] = pd.to_numeric(a["ra"], errors="coerce"), pd.to_numeric(a["dec"], errors="coerce")
    a["sigma"] = rank_sigma(o, kind, sigma_mu_mas_yr)
    a["measured"] = pd.to_numeric(o["poserr_arcsec"], errors="coerce").fillna(99.0)
    rank = {c: i for i, c in enumerate(tie_priority)}
    a["rank"] = a["catalog"].map(rank).fillna(len(tie_priority)).astype(int)
    a = a[np.isfinite(a["ra"]) & np.isfinite(a["dec"]) & np.isfinite(a["sigma"])]
    a = a.sort_values(["object_id", "sigma", "measured", "rank", "catalog", "detection_id"], kind="mergesort").drop_duplicates("object_id")
    return a.set_index("object_id")[["ra", "dec", "catalog", "sigma", "epoch"]].rename(columns={"catalog": "source"})


CANDIDATES = [(k, mu) for k in KINDS for mu in SIGMA_MU_MAS_YR]  # the six candidates of the study
