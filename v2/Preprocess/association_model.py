#!/usr/bin/env python3
"""Survey-aware, epoch-aware positional association helpers.

The functions in this module deliberately distinguish three concepts:
(1) catalog positional uncertainty, (2) instrumental PSF/resolution, and
(3) the final association score.  The score is a conservative diagnostic,
not a calibrated posterior probability.

Gaia proper motions use mu_alpha* = d(alpha)/dt cos(delta).  Linear propagation
is adequate for the decade-scale catalog matching performed here; the pipeline
records when this approximation is used so a future full covariance propagation
can replace it without changing the Stage-1 interface.
"""

from __future__ import annotations

from dataclasses import dataclass
import csv
import math
import os
from pathlib import Path
from typing import Mapping, Any


@dataclass(frozen=True)
class SurveyProfile:
    ref_epoch: float | None
    fallback_poserr_arcsec: float
    psf_fwhm_arcsec: float | None
    max_radius_arcsec: float
    entity_kind: str = "persistent_source"


# Fallback values are used only when a catalog row does not provide a per-source
# positional error.  They are intentionally conservative and are kept separate
# from the PSF.  Per-source errors always take precedence.
PROFILES = {
    "Gaia DR3": SurveyProfile(2016.0, 0.10, 0.18, 5.0),
    "AllWISE": SurveyProfile(2010.5, 0.50, 6.1, 8.0),
    "2MASS PSC": SurveyProfile(2000.0, 0.25, 2.5, 6.0),
    # PS1 3pi delivered median PSF FWHM: g 1.47, r 1.31, i 1.19, z 1.14,
    # y 1.09" (Chambers et al. 2016, Table 11); 0.83" was the site DIMM
    # seeing, not the delivered image quality (corrected 2.16.0).  The row's
    # epochMean (MJD) is the epoch of the mean position when fetched.
    "Pan-STARRS1 DR2 MeanObject": SurveyProfile(None, 0.12, 1.2, 4.0),
    # GALEX: 0.49/0.59" absolute astrometry (NUV/FUV, S/N >= 10) and 5.3"
    # NUV FWHM (Morrissey et al. 2007).
    "GALEX AIS": SurveyProfile(None, 0.80, 5.3, 8.0),
    # FIRST: 5.4" beam (Becker, White & Helfand 1995).
    "FIRST": SurveyProfile(None, 1.0, 5.4, 8.0),
    # NVSS: 45" beam (Condon et al. 1998).
    "NVSS": SurveyProfile(None, 3.0, 45.0, 30.0),
    # TGSS ADR1: 25" beam, astrometry better than 2" (Intema et al. 2017).
    "TGSS ADR1": SurveyProfile(None, 2.0, 25.0, 25.0),
    # ZTF: ~0.1" astrometry, ~2" seeing (Bellm et al. 2019; Masci et al. 2019).
    "ZTF periodic variables": SurveyProfile(None, 0.15, 2.0, 3.0),
    "ZTF light curves": SurveyProfile(None, 0.15, 2.0, 3.0),
    # Chandra CSC: on-axis PSF ~0.5"; per-source r0 is a 95 % error-ellipse
    # radius (Evans et al. 2010; CSC column documentation), see
    # infer_poserr_arcsec.
    "Chandra CSC 2.0": SurveyProfile(None, 0.60, 0.5, 5.0),
    # 4XMM: POSERR = RADEC_ERR (+) SYSERRCC, 1 sigma; EPIC on-axis PSF ~6"
    # FWHM (Webb et al. 2020).
    "XMM 4XMM-DR13": SurveyProfile(None, 1.5, 6.0, 10.0),
    # eRASS1 (Merloni et al. 2024): POS_ERR is 1 sigma and peaks at ~4.5";
    # the survey-averaged PSF half-energy width is 30" (an HEW, used here as
    # the resolution scale); survey Dec 2019 - Jun 2020 (corrected 2.16.0).
    "eROSITA eRASS1": SurveyProfile(2020.2, 4.5, 30.0, 20.0),
    "ATNF Pulsar Catalog": SurveyProfile(None, 0.5, None, 5.0),
    # MYStIX MPCM: X-ray (Chandra ACIS), UKIDSS/2MASS or Spitzer positions;
    # ePos is the 1-sigma error, 0-2.1" (Broos et al. 2013, Table 2).
    "MYStIX MPCM": SurveyProfile(None, 0.5, None, 5.0),
    # Roma-BZCAT: radio (VLA/ATCA) or optical positions, ~1" (Massaro+2015).
    "Roma-BZCAT": SurveyProfile(2000.0, 1.0, None, 5.0),
    "HASH PN Catalog": SurveyProfile(None, 1.0, None, 8.0),
    "ASAS-SN Supernova Catalog": SurveyProfile(2000.0, 1.0, None, 5.0, "transient_event"),
    "Asiago Supernova Catalog": SurveyProfile(2000.0, 1.0, None, 5.0, "transient_event"),
    "Acker PN Spectroscopy": SurveyProfile(2000.0, 2.0, None, 8.0),
    # SGA-2020 centres come from Legacy Surveys ellipse fits of large galaxies.
    "SGA-2020": SurveyProfile(None, 1.0, None, 5.0),
    # Legacy Surveys DR10: delivered seeing ~1.3/1.2/1.1" in g/r/z (DECaLS;
    # Dey et al. 2019).  Per-source errors come from ra_ivar/dec_ivar and the
    # epoch from ref_epoch (Gaia-matched stars) when fetched (2.16.0); before
    # this the main photometry source fell back to DEFAULT_PROFILE.  The
    # fallback error stays the conservative 0.6" (2.19.0; 0.10" split the
    # NGC 4522 nucleus from its galaxy), see also LS_RESOLVED_FLOOR_ARCSEC.
    "DESI Legacy Surveys DR10": SurveyProfile(None, 0.6, 1.2, 4.0),
    # DESI DR1 redshift catalogues give TARGET_RA/TARGET_DEC, the imaging
    # position the target was selected at (Legacy Surveys DR9 Tractor or
    # Gaia; Myers et al. 2023, AJ 165, 50), not a fibre or spectral
    # centroid, so the error is that of LS astrometry (~0.03" bright, 0.1"
    # used).  With the 0.6" default, a target 0.01" from its LS source and
    # 0.34" from a neighbouring star scored 0.85 vs 1 and became an
    # evidence-less "ambiguous" object (field RA 250, 2.28.0).  Resolved LS
    # sources keep their own 0.6" floor in the pair sigma.
    "DESI DR1 spectroscopy": SurveyProfile(None, 0.1, None, 5.0),
    "DESI DR1 FastSpecFit": SurveyProfile(None, 0.1, None, 5.0),
}
DEFAULT_PROFILE = SurveyProfile(None, 0.6, None, 5.0)
LS_RESOLVED_FLOOR_ARCSEC = 0.6

# ---------------------------------------------------------------------------------------------------------------------
# Switches of the ambiguity study (2.61.7): V2_ASSOC_AMBIG is a comma list of
#   profiles  SurveyProfiles and position errors for catalogues that fell to DEFAULT_PROFILE (0.6'') (this module)
#   spectra   LAMOST and SDSS spectra are targets like the DESI ones (Stage 1)
#   same      a detection is not ambiguous when its two best candidates are one object (Stage 1)
#   nearest   ... or when the nearest candidate is clearly nearest (Stage 1)
#   best      never ambiguous: join the best-scoring candidate, as Marrese et al. 2017/2019 do (reference only)
# and ``all`` = profiles + spectra + same + nearest.  Unknown words raise: a typo must not look like a variant that did nothing.
# 2.64.0 bundle (user approval relayed 2026-11-30): unset means AMBIG_DEFAULT = same,nearest (the association rules of the decision
# table, benchmark/lowlat_qso/LOWLAT_QSO.md section 9; benchmark/association_truth/METRICS.md for what they change); ``none`` or an
# empty value is the behaviour before 2.64.0 (no ambiguity fix).
AMBIG_OPTIONS = frozenset({"profiles", "spectra", "same", "nearest", "best"})
AMBIG_DEFAULT = "same,nearest"
AMBIG_NONE = "none"


def parse_ambig(text: str) -> frozenset:
    words = {w.strip().lower() for w in str(text or "").split(",") if w.strip()}
    if AMBIG_NONE in words:
        if len(words) > 1:
            raise ValueError(f"V2_ASSOC_AMBIG: {AMBIG_NONE!r} cannot be combined with other options")
        return frozenset()
    if "all" in words:
        words = (words - {"all"}) | {"profiles", "spectra", "same", "nearest"}
    bad = words - AMBIG_OPTIONS
    if bad:
        raise ValueError(f"V2_ASSOC_AMBIG: unknown option(s) {sorted(bad)}; known: {sorted(AMBIG_OPTIONS)}, 'all' and {AMBIG_NONE!r}")
    return frozenset(words)


_ambig_env = os.environ.get("V2_ASSOC_AMBIG")
AMBIG_FIX = parse_ambig(AMBIG_DEFAULT if _ambig_env is None else _ambig_env)

# ---------------------------------------------------------------------------------------------------------------------
# Units of the catalogue position-error columns (2.62.0).  ``infer_poserr_arcsec`` used to read every ``e_RAJ2000`` / ``e_DEJ2000`` pair as
# arcsec.  The stored rows show it is not (benchmark/position_errors/UNITS.md): VLASS e_RAJ2000 is in DEGREES (identical to its e_RAMdeg
# column, 2e-5 -> 0.08'' after x3600), so a VLASS row had a position error of ~1e-4'' that only the 0.02'' pair floor held up; NVSS e_RAJ2000 is
# in SECONDS OF TIME (e_RA x 15 cos(dec) / e_Dec = 0.99 for 47 rows, 0.067 read as arcsec), e_DEJ2000 in arcsec.  TGSS and LoTSS give arcsec.
#   V2_POSERR_UNITS=fixed   the conversions below (default since 2.64.0, the bundle approved by the user on 2026-11-30)
#   V2_POSERR_UNITS=legacy  (default 2.62.2 - 2.63.x) the 2.61.9 reading (every e_RAJ2000 / e_DEJ2000 in arcsec)
# The default stayed legacy until the units VizieR documents for these columns were read: the column metadata of v2_vizier_units.yml (runs
# 46087889093 and 46088138972, benchmark/position_errors/UNITS.md section 1b) gives NVSS e_RAJ2000 in s and VLASS e_RAJ2000 in deg, as the fix
# reads them.  Making fixed the default changes 27 primary labels of the 179 measured regions (WORK_REPORT_2026-11-27i.md; 28 before the
# comparison tool was corrected, 2.62.6); 2.64.0 makes it the default with the rest of the approved bundle, measured and scored on set C together.
POSERR_UNITS = os.environ.get("V2_POSERR_UNITS", "fixed").strip().lower() or "fixed"
if POSERR_UNITS not in ("fixed", "legacy"):
    raise ValueError(f"V2_POSERR_UNITS: unknown value {POSERR_UNITS!r}; known: 'fixed', 'legacy'")

# ---------------------------------------------------------------------------------------------------------------------
# Position errors a catalogue states itself (2.62.4; both switches are off by default and change nothing unless given).
#   V2_POSERR_NATIVE=allwise      AllWISE ``eeMaj`` as the position error.  VizieR II/328 ReadMe: "arcsec eeMaj Semi-major axis of the error ellipse (1)" with
#                                 note (1) "the parameters of the error ellipse are computed from the 1-sigma in RA and Dec (sigra, sigdec) and the co-sigma
#                                 sigradec": a 1-sigma semi-axis in arcsec (CfA mirror of the CDS ReadMe, read 2026-11-28).  The PSF/6 floor of
#                                 ``effective_sigma_arcsec`` (6.1''/6 = 1.02'') stays, so this changes a row only when eeMaj exceeds the floor.
#   V2_POSERR_NATIVE=allwise_raw  the same, and the PSF/6 floor is dropped for AllWISE rows (sigma = eeMaj, at least 0.02'')
#   V2_POSERR_NATIVE=galex        GALEX ``Nerr`` (``Ferr`` when the NUV one is missing) as the position error.  VizieR II/335 ReadMe: "arcsec Nerr Position
#                                 error of the source in the NUV image (nuv_poserr)"; whether it is 1-sigma is not stated in the ReadMe or in Bianchi et al.
#                                 2017 (arXiv:1704.05903).  The PSF/6 floor (5.3''/6 = 0.88'') stays.
# Why the floor matters: benchmark/association_ambiguity/PREDICTIONS_LITERATURE_2026-11-28.md and WORK_REPORT_2026-11-28b.md.
#   V2_ANNOT_ASSOC (NED / SIMBAD rows only; read by 01_source_association): density, typed_close, err, qual, ned_unc.  ``err`` reads SIMBAD ``coo_err_maj`` (mas,
#   see ``infer_poserr_arcsec``); ``qual`` (2.62.7) reads it too and floors it by the SIMBAD coordinate-quality grade ``coo_qual`` (value of the grade when the error is not
#   given); ``ned_unc`` (2.62.7) reads NED's uncertainty ellipse ``ned_unc_maj_arcsec`` (``collect_deep_cosmos_literature.py``) / 2.448.
#   V2_POSERR_NATIVE=allwise_order / allwise_sigma  (2.62.7) ``allwise`` split in two.  ``allwise`` puts eeMaj in ``poserr_arcsec``, which two things read: the
#                                 match radius and score (through ``effective_sigma_arcsec``, where the PSF/6 floor holds 95 % of the AllWISE rows at 1.02'') and the
#                                 ORDER in which Stage 1 builds the groups (``_anchor_key``, which has no floor).  ``allwise_order``: eeMaj only in the order key, sigma
#                                 as in the base run.  ``allwise_sigma``: eeMaj only in sigma, the order key as in the base run.  The order of 2026-11-28, task "너".
#   V2_ASSOC_ORDER_KEY=floored    (2.62.7) the order key of Stage 1 is the sigma that the match uses, ``effective_sigma_arcsec`` without the proper-motion term
#                                 (PSF/6 floor: AllWISE 1.02'', GALEX 0.88'', 2MASS 0.42'' against its stated 0.25''), instead of the unfloored ``poserr_arcsec``.
#                                 Not a literature rule: the literature (Budavari & Basu 2016; Marrese et al. 2017, 2019) decides competing detections by score and
#                                 gives no rule for the order (LITERATURE_ASSOCIATION_ORDER_2026-11-25.md).  The argument is consistency: a row is ranked as precise
#                                 as the radius that Stage 1 then gives it.
POSERR_NATIVE_OPTIONS = frozenset({"allwise", "allwise_raw", "galex", "allwise_order", "allwise_sigma"})
ANNOT_ASSOC_OPTIONS = frozenset({"density", "typed_close", "err", "qual", "ned_unc"})
ORDER_KEY_OPTIONS = frozenset({"floored"})


def _parse_switch(name: str, options: frozenset[str]) -> frozenset[str]:
    words = frozenset(w.strip().lower() for w in os.environ.get(name, "").split(",") if w.strip())
    bad = words - options
    if bad:
        raise ValueError(f"{name}: unknown option(s) {sorted(bad)}; known: {sorted(options)}")
    return words


POSERR_NATIVE = _parse_switch("V2_POSERR_NATIVE", POSERR_NATIVE_OPTIONS)
ANNOT_ASSOC = _parse_switch("V2_ANNOT_ASSOC", ANNOT_ASSOC_OPTIONS)
ORDER_KEY = _parse_switch("V2_ASSOC_ORDER_KEY", ORDER_KEY_OPTIONS)

# Catalogues that have no entry in PROFILES and so are assumed to have 0.6'' position errors (DEFAULT_PROFILE).  Used only with
# ``profiles``; the evidence for every number is in LITERATURE_ASSOCIATION_AMBIGUITY_2026-11-27.md.
#   SDSS imaging: 45 mas rms per coordinate for r < ~20 point sources and ~100 mas at the survey limit, photon-statistics
#     limited (Pier et al. 2003, AJ 125, 1559): 0.1'' for point sources brighter than r = 20 (the stored rows have no raErr/decErr),
#     the old 0.6'' for everything else (see _extra_poserr).  Plus the imaging epoch from the row's ``mjd`` (infer_epoch).
#   VLASS Epoch 1 Quick Look: 0.5'' for Dec > -20 deg, ~1'' further south (Gordon et al. 2021, ApJS 255, 30; NRAO users guide).
#   LoTSS DR2: 0.2'' astrometric accuracy (0.5'' at S/N 5); the catalogue errors are statistical only (Shimwell et al. 2022).
EXTRA_PROFILES = {
    "VLASS": SurveyProfile(None, 0.5, None, 5.0),
    "LoTSS DR2": SurveyProfile(None, 0.3, None, 5.0),
}
SDSS_BRIGHT_PSF_MAG = 20.0  # psfMag_r of the point sources the 45 mas rms of Pier et al. 2003 holds for
VLASS_SYSTEMATIC_ARCSEC = (0.5, 1.0)  # Dec >= -20 deg, further south
LOTSS_SYSTEMATIC_ARCSEC = 0.2


def num(value: Any) -> float | None:
    try:
        x = float(value)
        return x if math.isfinite(x) else None
    except (TypeError, ValueError):
        return None


def _first(row: Mapping[str, Any], keys: tuple[str, ...]) -> float | None:
    """First finite value among ``keys`` (case-insensitive), in ``keys`` order."""
    low = None
    for key in keys:
        if key in row:
            actual = key
        else:
            # Built lazily: Stage-1 detection records use canonical keys, and
            # rebuilding this map per call dominated association runtime.
            if low is None:
                low = {str(k).lower(): k for k in row.keys()}
            actual = low.get(key.lower())
            if actual is None:
                continue
        value = num(row.get(actual))
        if value is not None:
            return value
    return None


# Brightness of a detection, used only to order detections of one catalogue whose position errors are the same (2.61.0,
# 01_source_association._order_key): one band per catalogue, as a magnitude.  A Legacy Surveys flux is in nanomaggies
# (m = 22.5 - 2.5 log10 flux, Dey et al. 2019); a catalogue without a row here (SGA, Galaxy Zoo, X-ray, radio, ...)
# has no brightness and keeps its detections in the order of position and identifier.
TIE_BAND = {
    "DESI Legacy Surveys DR10": ("flux_r", "nmgy"),
    "Pan-STARRS1 DR2 MeanObject": ("rMeanPSFMag", "mag"),
    "SDSS DR18 PhotoObj": ("modelMag_r", "mag"),
    "AllWISE": ("W1mag", "mag"),
    "2MASS PSC": ("Kmag", "mag"),
    "GALEX AIS": ("NUVmag", "mag"),
    "Gaia DR3": ("phot_g_mean_mag", "mag"),
}


def tie_magnitude(catalog: str, row: Mapping[str, Any]) -> float | None:
    """Magnitude of a detection in the band of ``TIE_BAND`` (smaller = brighter), None when the catalogue has no band
    or the value is missing, not finite, a flux <= 0 or an archive's missing-value code (SDSS -9999)."""
    band = TIE_BAND.get(catalog)
    if band is None:
        return None
    value = _first(row, (band[0],))
    if value is None:
        return None
    if band[1] == "nmgy":
        if value <= 0:
            return None
        value = 22.5 - 2.5 * math.log10(value)
    return value if -30.0 < value < 60.0 else None


# Object types that only say in which band something was detected (NED
# IrS/UvS/XrayS/RadioS/VisS, SIMBAD IR/X/Rad/UV/...): NED keeps such entries
# apart from the object until a cross-identification is made (Mazzarella et
# al. 2007, ASPC 382, 165), so several of them can describe one star.  An
# entry with a physical type (galaxy, supernova, cluster of galaxies, ...)
# is an object NED/SIMBAD hold as distinct: a supernova and its host galaxy,
# or an Abell cluster and its brightest galaxy, are separate entries at
# nearly the same position (2.47.0 reference-object probe).
BAND_ONLY_TYPES = frozenset(
    {"IR", "X", "Rad", "UV", "mR", "cm", "smm", "Opt", "?", "Unknown", "IrS", "RadioS", "UvS", "XrayS", "VisS"}
)
TYPED_ANNOTATIONS = {"NED": "Type", "SIMBAD": "otype"}


def annotation_physical_type(catalog: str, row: Mapping[str, Any]) -> str:
    """The physical object type of a NED / SIMBAD row ('' when the row has
    none or only a band-detection type)."""
    col = TYPED_ANNOTATIONS.get(catalog)
    if not col:
        return ""
    v = row.get(col)
    t = "" if v is None else str(v).strip()
    return "" if t.lower() in {"", "nan", "none", "<na>"} or t in BAND_ONLY_TYPES else t


def canonical_aliases(catalog: str, row: Mapping[str, Any], catalog_object_id: str | None = None) -> set[str]:
    """Return namespaced cross-catalog identifiers safe for direct association.

    Only identifiers with an explicit survey namespace are compared.  Generic
    source names are intentionally excluded to avoid accidental merges.
    """
    aliases = set()
    low = {str(k).lower(): k for k in row.keys()}

    def add(ns, value):
        if value is None:
            return
        v = str(value).strip().upper().replace(" ", "")
        if not v or v in {"NAN", "NONE", "--"}:
            return
        aliases.add(f"{ns}:{v}")

    if catalog == "AllWISE":
        add("WISE", catalog_object_id)
    if catalog == "2MASS PSC":
        add("2MASS", catalog_object_id)
    for key in ("wisea", "allwise", "wise", "wise_id"):
        if key in low:
            add("WISE", row.get(low[key]))
    for key in ("_2mass", "2mass", "2mass_name", "tmass"):
        if key in low:
            add("2MASS", row.get(low[key]))
    # Legacy Surveys source identity.  DESI TARGETIDs pack RELEASE, BRICKID and
    # OBJID of the Legacy Surveys target (desitarget.targets.encode_targetid),
    # so a DESI spectrum links to its photometric source exactly where the two
    # releases agree (DR10 keeps the DR9 IDs in the north; release 9011).
    # Bit layout: OBJID 0-21, BRICKID 22-41, RELEASE 42-57,
    # MOCK 58, SKY 59; e.g. 39627887455767055 -> release 9010 (LS DR9 south).
    if catalog == "DESI Legacy Surveys DR10":
        rel, bid, oid = (_int(row.get(low[k])) if k in low else None for k in ("release", "brickid", "objid"))
        if None not in (rel, bid, oid):
            add("LSID", f"{rel}_{bid}_{oid}")
    if catalog in ("DESI DR1 spectroscopy", "DESI DR1 FastSpecFit"):
        tid = _int(catalog_object_id if catalog_object_id is not None else row.get(low.get("targetid", "TargetID")))
        if tid is not None and tid > 0 and not (tid >> 58) & 0x3:  # skip mock / sky targets
            add("LSID", f"{(tid>>42)&0xFFFF}_{(tid>>22)&0xFFFFF}_{tid&0x3FFFFF}")
    return aliases


def _int(v):
    """Exact integer (64-bit IDs must not pass through float)."""
    if v is None:
        return None
    try:
        x = int(str(v).strip())
    except (TypeError, ValueError):
        try:
            x = int(float(v))
        except (TypeError, ValueError, OverflowError):
            return None
    return x if x >= 0 else None


def profile_for(catalog: str, row: Mapping[str, Any] | None = None) -> SurveyProfile:
    row = row or {}
    if catalog == "Suh 2021 AGB Catalog":
        subtype = str(row.get("agb_subclass", "")).upper()
        if "IRAS" in subtype:
            # IRAS-based positions can be displaced by many arcsec.  This is a
            # positional-uncertainty allowance, not permission to merge hosts.
            return SurveyProfile(1983.5, 12.0, 30.0, 45.0)
        if "WISE" in subtype:
            return SurveyProfile(2010.5, 1.0, 6.1, 10.0)
        return SurveyProfile(None, 5.0, 12.0, 20.0)
    if "profiles" in AMBIG_FIX and catalog not in PROFILES:
        return EXTRA_PROFILES.get(catalog, DEFAULT_PROFILE)
    return PROFILES.get(catalog, DEFAULT_PROFILE)


def infer_epoch(catalog: str, row: Mapping[str, Any]) -> float | None:
    explicit = _first(row, ("ref_epoch", "epoch_jyear", "observation_epoch", "obs_epoch"))
    if explicit is not None and 1800.0 < explicit < 2200.0:
        return explicit
    mjd = _first(row, ("obs_mjd", "mjd_obs", "observation_mjd", "epochmean"))
    if mjd is None and "profiles" in AMBIG_FIX and catalog == "SDSS DR18 PhotoObj":
        # SDSS imaging epochs span 2000-2009; with a 0.1'' sigma (below) a star's proper motion since then (0.5'' in 10 yr at
        # 50 mas/yr) must be propagated or the star leaves its group.  ``mjd`` is the observation date of the imaging.
        mjd = _first(row, ("mjd",))
    if mjd is not None and 10000 < mjd < 100000:
        return 2000.0 + (mjd - 51544.5) / 365.25
    return profile_for(catalog, row).ref_epoch


def _extra_poserr(catalog: str, row: Mapping[str, Any]) -> float | None:
    """Position errors of the catalogues in EXTRA_PROFILES (``profiles``; see the comment there)."""
    if catalog == "SDSS DR18 PhotoObj":
        typ, mag = _first(row, ("type",)), _first(row, ("psfmag_r",))
        # 0.1'' only where the literature value holds: a point source (type 6) brighter than r ~ 20 (Pier et al. 2003: 45 mas rms per
        # coordinate there).  Fainter "stars" are partly compact galaxies and their centroids are photon-noise limited, and a
        # galaxy centre differs from another survey's by an arcsec: they keep the old 0.6'' (calibration, 2.61.7: a flat 0.1'' split
        # 330 of 108 932 rows of the nine fields from their Legacy Surveys / PS1 object).
        # 0 < mag: SDSS writes -9999 for a missing magnitude, which must not read as a bright source (Codex review of 2.61.8)
        return 0.1 if typ is not None and int(typ) == 6 and mag is not None and 0.0 < mag < SDSS_BRIGHT_PSF_MAG else DEFAULT_PROFILE.fallback_poserr_arcsec
    if catalog == "VLASS":
        # e_RAJ2000 / e_DEJ2000 of the stored rows peak at 2e-4 and are evidently degrees (0.07'' median): the statistical part is
        # far below the systematic one, which is what is used.
        dec = _first(row, ("dec", "dej2000"))
        return VLASS_SYSTEMATIC_ARCSEC[0] if dec is None or dec >= -20.0 else VLASS_SYSTEMATIC_ARCSEC[1]
    if catalog == "LoTSS DR2":
        a, b = _first(row, ("e_raj2000",)), _first(row, ("e_dej2000",))
        stat = max(a, b) if a is not None and b is not None and max(a, b) > 0 else None
        return math.hypot(stat, LOTSS_SYSTEMATIC_ARCSEC) if stat is not None else EXTRA_PROFILES[catalog].fallback_poserr_arcsec
    return None


def native_radec_errors_arcsec(catalog: str, row: Mapping[str, Any]) -> tuple[float, float] | None:
    """(RA, Dec) 1-sigma errors in arcsec from the catalogue's own ``e_RAJ2000`` / ``e_DEJ2000`` columns, in the unit THAT catalogue gives.

    VLASS (Gordon et al. 2021, ApJS 255, 30; CIRADA Quick Look catalogue) writes E_RA / E_DEC in degrees; NVSS (Condon et al. 1998) writes the
    RA error in seconds of time and the Dec error in arcsec; TGSS ADR1 (Intema et al. 2017: "1-sigma uncertainty in the right ascension in
    arcseconds") and LoTSS DR2 (Shimwell et al. 2022) in arcsec.  Any other catalogue keeps the arcsec reading it always had.
    ``legacy`` reads all of them as arcsec.  The RA error is the error along the RA coordinate on the sky (no cos(dec) is applied to the
    VLASS value: PyBDSF reports it as an angle on the sky; the NVSS seconds are a coordinate difference and get 15 cos(dec)).
    """
    a, b = _first(row, ("e_raj2000",)), _first(row, ("e_dej2000",))
    if a is None or b is None:
        return None
    if POSERR_UNITS == "fixed":
        if catalog == "VLASS":
            return a * 3600.0, b * 3600.0
        if catalog == "NVSS":
            dec = _first(row, ("dec", "dej2000"))
            cosd = abs(math.cos(math.radians(dec))) if dec is not None else 1.0
            return a * 15.0 * cosd, b
    return a, b


# SIMBAD coordinate quality (``basic.coo_qual``, CHAR(1); the grades are those of the SIMBAD help page: "A" VLBI / Hipparcos-level positions down to "E" errors of 10'' or more;
# the bands B 0.01-0.1'', C 0.1-1'', D 1-10'', E >= 10'' were verified from SIMBAD's documentation by an earlier literature check, WORK_REPORT_2026-11-28b.md).
# (lower edge = the floor of the error, value used when ``coo_err_maj`` is missing: the geometric middle of the band).  "A" has no band edge in what was read: 0.005'' is this project's
# assumption, below B.  Only used with V2_ANNOT_ASSOC=qual (off by default).
_SIMBAD_QUAL = {"A": (0.0, 0.005), "B": (0.01, 0.03), "C": (0.1, 0.3), "D": (1.0, 3.0), "E": (10.0, 10.0)}


def infer_poserr_arcsec(catalog: str, row: Mapping[str, Any], native: bool = True) -> float:
    # Chandra CSC: r0 is the major radius of the 95 % confidence ellipse
    # (statistical only); the 1-sigma error is r0/2.448 (2-D Gaussian) and the
    # documented 0.16" astrometric systematic is added in quadrature.
    if catalog == "Chandra CSC 2.0":
        r0 = _first(row, ("err_ellipse_r0", "r0", "errmaj", "err_maj"))
        if r0 is not None and r0 > 0:
            return math.hypot(r0 / 2.448, 0.16)

    explicit = _first(row, ("poserr_arcsec", "pos_err", "radec_err", "err_maj", "errmaj"))
    if explicit is not None and explicit > 0:
        return explicit

    if POSERR_NATIVE and native:
        if catalog == "AllWISE" and POSERR_NATIVE & {"allwise", "allwise_raw", "allwise_sigma"}:
            e = _first(row, ("eemaj",))
            if e is not None and e > 0:
                return e
        if catalog == "GALEX AIS" and "galex" in POSERR_NATIVE:
            e = _first(row, ("nerr",))
            if e is None or e <= 0:
                e = _first(row, ("ferr",))
            if e is not None and e > 0:
                return e
    if ANNOT_ASSOC & {"err", "qual"} and catalog == "SIMBAD":
        # SIMBAD ``basic.coo_err_maj`` is in mas (the stored COSMOS values run 0.024-1050; read as arcsec they would be 1000'').
        e = _first(row, ("coo_err_maj",))
        e = e / 1000.0 if e is not None and e > 0 else None
        if "qual" in ANNOT_ASSOC:  # 2.62.7: the quality grade of the coordinates (``coo_qual``) as a floor, and as the value when the error is not given
            q = _SIMBAD_QUAL.get(str(row.get("coo_qual", "")).strip().upper()[:1])
            if q is not None:
                return max(e, q[0]) if e is not None else q[1]
        if e is not None:
            return e
    if "ned_unc" in ANNOT_ASSOC and catalog == "NED":
        # NED TAP ``objdir.uncmaja`` (arcsec): the semi-major axis of the position-uncertainty ellipse.  Its confidence level is not stated on the NED TAP table page; an earlier
        # check of the NED FAQ said 95 % (not re-read), and for a 2-D Gaussian the 95 % radius is 2.448 sigma (the conversion used for Chandra above).  Not interpreted further.
        e = _first(row, ("ned_unc_maj_arcsec",))
        if e is not None and e > 0:
            return e / 2.448

    if "profiles" in AMBIG_FIX:
        extra = _extra_poserr(catalog, row)
        if extra is not None:
            return extra

    # Catalog-native RA/Dec error pairs in arcsec (AllWISE sigra/sigdec: IPAC explanatory supplement; the e_RAJ2000 pair is converted per
    # catalogue by native_radec_errors_arcsec).
    for keys in (("sigra", "sigdec"), ("e_raj2000", "e_dej2000"), ("rasig", "desig")):
        if keys[0] == "e_raj2000":
            pair = native_radec_errors_arcsec(catalog, row)
        else:
            a, b = _first(row, (keys[0],)), _first(row, (keys[1],))
            pair = (a, b) if a is not None and b is not None else None
        if pair is not None and max(pair) > 0:
            return max(pair)

    # Gaia DR3 coordinate errors are mas.
    if catalog == "Gaia DR3":
        a, b = _first(row, ("ra_error",)), _first(row, ("dec_error",))
        if a is not None and b is not None and max(a, b) > 0:
            return max(a, b) / 1000.0

    # eRASS1 POS_ERR (VizieR posErr) and 4XMM SC_POSERR (VizieR ePos) are
    # 1-sigma with systematics included (Merloni+2024; Webb+2020).  Column
    # names checked on the live VizieR tables (2.19.1 probe).
    if catalog in ("eROSITA eRASS1", "XMM 4XMM-DR13", "MYStIX MPCM"):
        e = _first(row, ("pos_err", "poserr", "e_pos", "epos", "sc_poserr"))
        if e is not None and e > 0:
            return e

    # Legacy Surveys ra_ivar/dec_ivar are inverse variances in 1/deg^2 (RA
    # without the cos(dec) term, i.e. along the RA coordinate).
    if catalog == "DESI Legacy Surveys DR10":
        a, b = _first(row, ("ra_ivar",)), _first(row, ("dec_ivar",))
        if a is not None and b is not None and a > 0 and b > 0:
            cosd = abs(math.cos(math.radians(_first(row, ("dec",)) or 0.0)))
            err = max(cosd / math.sqrt(a), 1.0 / math.sqrt(b)) * 3600.0
            # The ivar error is formal, for the model centre.  For a resolved
            # Tractor model the centre other surveys measure (a nucleus, a
            # moment centroid) differs at the arcsec level (2.2" for the
            # NGC 4522 PS1 / 2MASS nucleus), so resolved sources keep the
            # conservative floor.
            typ = str(row.get("type", "")).strip().upper()
            return max(err, LS_RESOLVED_FLOOR_ARCSEC) if typ and typ not in ("PSF", "GPSF") else err

    # Pan-STARRS DR2 raMeanErr / decMeanErr are in arcsec (MAST PS1 DR2
    # MeanObject schema).  Until 2.19.0 they were divided by 1000 as if in
    # mas, giving 1e-5" errors that only the PSF/6 floor hid.
    if catalog == "Pan-STARRS1 DR2 MeanObject":
        a, b = _first(row, ("rameanerr",)), _first(row, ("decmeanerr",))
        if a is not None and b is not None and max(a, b) > 0:
            return max(a, b)

    return profile_for(catalog, row).fallback_poserr_arcsec


def infer_psf_arcsec(catalog: str, row: Mapping[str, Any]) -> float | None:
    explicit = _first(row, ("psf_fwhm_arcsec", "fwhm_arcsec", "psffwhm"))
    return explicit if explicit is not None and explicit > 0 else profile_for(catalog, row).psf_fwhm_arcsec


def infer_entity_kind(catalog: str, row: Mapping[str, Any]) -> str:
    value = str(row.get("entity_kind", "")).strip()
    return value or profile_for(catalog, row).entity_kind


def _pm(row: Mapping[str, Any]) -> tuple[float | None, float | None, float | None, float | None]:
    return (
        _first(row, ("pmra",)),
        _first(row, ("pmdec",)),
        _first(row, ("pmra_error",)),
        _first(row, ("pmdec_error",)),
    )


def propagate_linear(
    ra_deg: float, dec_deg: float, pmra_masyr: float, pmdec_masyr: float, from_epoch: float, to_epoch: float
) -> tuple[float, float]:
    """Propagate ICRS coordinates with a linear proper motion.

    The displacement is applied along the local east / north unit vectors and
    the result renormalised (2.23.0): the old (dRA / cos dec, dDec) offsets
    gave Dec > 90 for a mover near a pole.  Identical to first order elsewhere.
    pmra is mu_alpha* (includes cos dec), as in Gaia.
    """
    dt = to_epoch - from_epoch
    a, d = math.radians(ra_deg), math.radians(dec_deg)
    k = math.radians(1.0 / 3.6e6) * dt  # mas/yr * yr -> radians
    ue, un = pmra_masyr * k, pmdec_masyr * k
    sa, ca, sd, cd = math.sin(a), math.cos(a), math.sin(d), math.cos(d)
    x = cd * ca - ue * sa - un * sd * ca
    y = cd * sa + ue * ca - un * sd * sa
    z = sd + un * cd
    ra = math.degrees(math.atan2(y, x)) % 360.0
    dec = math.degrees(math.atan2(z, math.hypot(x, y)))
    return ra, dec


def sep_arcsec(ra1: float, dec1: float, ra2: float, dec2: float) -> float:
    dra = math.radians(((ra2 - ra1 + 180.0) % 360.0) - 180.0)
    d1, d2 = math.radians(dec1), math.radians(dec2)
    a = math.sin((d2 - d1) / 2.0) ** 2 + math.cos(d1) * math.cos(d2) * math.sin(dra / 2.0) ** 2
    return math.degrees(2.0 * math.asin(min(1.0, math.sqrt(max(0.0, a))))) * 3600.0


def order_poserr_arcsec(catalog: str, row: Mapping[str, Any], sigma: float, psf: float | None) -> float | None:
    """The position error that the ORDER of Stage 1 ranks a row by (``_anchor_key``), when it is not the ``poserr_arcsec`` the match uses; ``None`` = the same (every switch off).

    ``allwise_order``: AllWISE eeMaj (``sigma`` stays the base value).  ``allwise_sigma``: the base value (``sigma`` is eeMaj).  ``ORDER_KEY floored``: the result is passed through
    ``effective_sigma_arcsec`` (the floor of the match radius), without the proper-motion term."""
    key = None
    if catalog == "AllWISE" and POSERR_NATIVE & {"allwise_order", "allwise_sigma"}:
        if "allwise_order" in POSERR_NATIVE:
            e = _first(row, ("eemaj",))
            key = e if e is not None and e > 0 else None
        else:
            key = infer_poserr_arcsec(catalog, row, native=False)
    if "floored" in ORDER_KEY:
        key = effective_sigma_arcsec({"catalog": catalog, "poserr_arcsec": sigma if key is None else key, "psf_fwhm_arcsec": psf})
    return key


def effective_sigma_arcsec(det: Mapping[str, Any], target_epoch: float | None = None) -> float:
    pos = max(float(det["poserr_arcsec"]), 0.02)
    psf = num(det.get("psf_fwhm_arcsec"))
    # PSF/6 is a conservative centroiding floor; it is not interpreted as a
    # formal astrometric uncertainty.
    if psf is not None and not (det.get("catalog") == "AllWISE" and "allwise_raw" in POSERR_NATIVE):
        pos = max(pos, psf / 6.0)
    epoch = num(det.get("ref_epoch"))
    if target_epoch is not None and epoch is not None:
        _, _, epmra, epmdec = _pm(det)
        if epmra is not None or epmdec is not None:
            pm_sigma = max(epmra or 0.0, epmdec or 0.0) * abs(target_epoch - epoch) / 1000.0
            pos = math.hypot(pos, pm_sigma)
    return pos


def comparison_positions(a: Mapping[str, Any], b: Mapping[str, Any]):
    """Return positions at a common epoch, preferring propagation of a PM source."""
    ara, ade, bra, bde = map(float, (a["ra"], a["dec"], b["ra"], b["dec"]))
    aepoch, bepoch = num(a.get("ref_epoch")), num(b.get("ref_epoch"))
    apmra, apmdec, _, _ = _pm(a)
    bpmra, bpmdec, _, _ = _pm(b)
    if aepoch is not None and bepoch is not None and apmra is not None and apmdec is not None:
        ara, ade = propagate_linear(ara, ade, apmra, apmdec, aepoch, bepoch)
        return ara, ade, bra, bde, bepoch, True, "a_to_b"
    if aepoch is not None and bepoch is not None and bpmra is not None and bpmdec is not None:
        bra, bde = propagate_linear(bra, bde, bpmra, bpmdec, bepoch, aepoch)
        return ara, ade, bra, bde, aepoch, True, "b_to_a"
    return ara, ade, bra, bde, None, False, "none"


def chance_probability(separation_arcsec: float, density_arcsec2: float | None) -> float | None:
    if density_arcsec2 is None or density_arcsec2 < 0:
        return None
    return 1.0 - math.exp(-math.pi * separation_arcsec * separation_arcsec * density_arcsec2)


def assess_pair(a: Mapping[str, Any], b: Mapping[str, Any], density_arcsec2: float | None = None) -> dict[str, Any]:
    ara, ade, bra, bde, epoch, propagated, direction = comparison_positions(a, b)
    sep = sep_arcsec(ara, ade, bra, bde)
    sa = effective_sigma_arcsec(a, epoch)
    sb = effective_sigma_arcsec(b, epoch)
    sigma = max(math.hypot(sa, sb), 0.05)
    psf = max(num(a.get("psf_fwhm_arcsec")) or 0.0, num(b.get("psf_fwhm_arcsec")) or 0.0)
    cap = max(float(a.get("max_radius_arcsec", 5.0)), float(b.get("max_radius_arcsec", 5.0)))
    radius = min(cap, max(0.15, 5.0 * sigma, 0.6 * psf))
    norm = sep / sigma
    positional = math.exp(-0.5 * norm * norm)
    pchance = chance_probability(sep, density_arcsec2)
    score = positional * (1.0 - pchance) if pchance is not None else positional
    accepted = sep <= radius and (pchance is None or pchance <= 0.25) and score >= 1e-5
    # Membership posterior (Budavari & Szalay 2008, ApJ 679, 301): the
    # positional likelihood density of a true counterpart against the
    # background density of unrelated sources.  ``score`` keeps ranking
    # candidates; the posterior is what downstream evidence is weighted by
    # (a unique 3-sigma match is not 1% reliable in a sparse field).
    density_l = positional / (2.0 * math.pi * sigma * sigma)
    posterior = (
        density_l / (density_l + density_arcsec2) if density_arcsec2 is not None and density_arcsec2 > 0 else positional
    )
    # The same quantity as a likelihood ratio, L = f(r) / rho (Fleuren et al. 2012, MNRAS 423, 2407, arXiv:1202.3891v2 eq. 5; Budavari &
    # Szalay 2008 Bayes factor): the posterior above is L / (L + 1).  Kept for the posterior measurements
    # (benchmark/association_truth); no decision reads it.
    lr = density_l / density_arcsec2 if density_arcsec2 is not None and density_arcsec2 > 0 else None
    return {
        "likelihood_ratio": lr,
        "association_posterior": posterior,
        "accepted": accepted,
        "separation_arcsec": sep,
        "comparison_epoch": epoch,
        "proper_motion_propagated": propagated,
        "propagation_direction": direction,
        "combined_sigma_arcsec": sigma,
        "match_radius_arcsec": radius,
        "normalized_separation": norm,
        "positional_likelihood": positional,
        "chance_probability": pchance,
        "association_score": score,
    }


# Photometric prior for low-resolution counterparts (NWAY, Salvato et al. 2018,
# MNRAS 473, 4937; code nwaylib/magnitudeweights.py).  NWAY multiplies the
# positional Bayes factor of a candidate by h_sel(m) / h_all(m): the
# distribution of a property among secure counterparts over that among all
# field sources, normalised so the mean weight over the field is 1.  Here the
# property is the colour between the candidate's band and the optical anchor
# (Gaia G - W1 for AllWISE, G - Ks for 2MASS): a WISE source blended with, or
# offset from, an unrelated optical star has a colour no real counterpart
# shows.  The table is built from our own fields (benchmark/build_phot_prior.py).
# On by default since 2.48.0 (A/B on 26 set-B fields, together with the
# counterpart density of 01_source_association._pair_density: false AllWISE /
# 2MASS associations -14 % / -24 %, truth accuracy unchanged); V2_ASSOC_PHOT_PRIOR=0
# switches it off.
PHOT_PRIOR_BANDS = {"AllWISE": "W1mag", "2MASS PSC": "Kmag"}
_PHOT_PRIOR_FILE = Path(__file__).with_name("phot_prior.csv")
_PHOT_PRIOR: dict[str, list[tuple[float, float, float]]] | None = None


def phot_prior_enabled() -> bool:
    return os.environ.get("V2_ASSOC_PHOT_PRIOR", "1") == "1" and _PHOT_PRIOR_FILE.exists()


def _phot_table():
    global _PHOT_PRIOR
    if _PHOT_PRIOR is None:
        _PHOT_PRIOR = {}
        with open(_PHOT_PRIOR_FILE) as f:
            for r in csv.DictReader(f):
                _PHOT_PRIOR.setdefault(r["catalog"], []).append((float(r["lo"]), float(r["hi"]), float(r["weight"])))
    return _PHOT_PRIOR


def phot_magnitudes(catalog: str, row: Mapping[str, Any]) -> dict[str, float]:
    out = {}
    col = PHOT_PRIOR_BANDS.get(catalog) or ("phot_g_mean_mag" if catalog == "Gaia DR3" else None)
    if col:
        v = num(row.get(col))
        if v is not None:
            out["G" if catalog == "Gaia DR3" else catalog] = v
    return out


def phot_weight(catalog: str, g_anchor: float | None, mag: float | None) -> float:
    """NWAY-style weight h_sel / h_all of the colour G - mag (1 when unknown)."""
    if g_anchor is None or mag is None:
        return 1.0
    rows = _phot_table().get(catalog)
    if not rows:
        return 1.0
    c = g_anchor - mag
    for lo, hi, w in rows:
        if lo <= c < hi:
            return w
    return rows[0][2] if c < rows[0][0] else rows[-1][2]


# Compiled pair kernel (2.69.1, v2/native/src/pair.rs).  ``assess_pair`` runs ~10^5 times per dense field (163k calls on
# a 2' COSMOS cone); the Rust copy performs the same IEEE operations in the same order (CPython's own math.hypot and
# atan2, x**2 through pow(), no fused multiply-add), so every returned value is bit-identical to the function above —
# Preprocess/tests/test_native_pair.py fuzzes the two against each other and checks whole pipelines byte for byte.
# Inputs are read once per detection dict (PairAssessor caches them); V2_NATIVE=0 or a missing module falls back to
# ``assess_pair``.  Python versions whose math.hypot the kernel does not mirror also fall back.
PAIR_KEYS = (
    "likelihood_ratio",
    "association_posterior",
    "accepted",
    "separation_arcsec",
    "comparison_epoch",
    "proper_motion_propagated",
    "propagation_direction",
    "combined_sigma_arcsec",
    "match_radius_arcsec",
    "normalized_separation",
    "positional_likelihood",
    "chance_probability",
    "association_score",
)


def _hypot_version() -> int | None:
    """Which CPython math.hypot the kernel must reproduce: 3.11's Dekker sums, or 3.12/3.13's fma-based one."""
    import sys

    v = sys.version_info[:2]
    return 311 if v == (3, 11) else 312 if v in ((3, 12), (3, 13)) else None


def pair_inputs(d: Mapping[str, Any]) -> tuple:
    """Every value of ``d`` that ``assess_pair`` reads, converted the way it converts them (same exceptions)."""
    return (
        float(d["ra"]),
        float(d["dec"]),
        num(d.get("ref_epoch")),
        *_pm(d),
        float(d["poserr_arcsec"]),
        num(d.get("psf_fwhm_arcsec")),
        float(d.get("max_radius_arcsec", 5.0)),
        d.get("catalog") == "AllWISE" and "allwise_raw" in POSERR_NATIVE,
    )


_NATIVE_PAIR: Any = None  # None = not looked up yet; False = absent or failed the self-check; else the module


def selfcheck_pairs(n: int = 512) -> list[tuple[dict, dict, float | None]]:
    """Fixed pairs (Gaia-like anchor, AllWISE-like counterpart; every other one proper-motion propagated) for the self-check."""
    import random

    rng = random.Random(20261221)
    out = []
    for i in range(n):
        ra, dec = rng.uniform(0.0, 360.0), rng.uniform(-89.9, 89.9)
        a = {"ra": ra, "dec": dec, "poserr_arcsec": 10 ** rng.uniform(-3.0, 0.5), "catalog": "Gaia DR3"}
        b = {
            "ra": ra + rng.gauss(0.0, 2e-4),
            "dec": dec + rng.gauss(0.0, 2e-4),
            "poserr_arcsec": 10 ** rng.uniform(-2.0, 0.5),
            "psf_fwhm_arcsec": rng.uniform(0.5, 7.0),
            "catalog": "AllWISE",
        }
        if i % 2:
            a.update(ref_epoch=2016.0, pmra=rng.gauss(0.0, 30.0), pmdec=rng.gauss(0.0, 30.0), pmra_error=abs(rng.gauss(0.0, 0.3)), pmdec_error=abs(rng.gauss(0.0, 0.3)))
            b["ref_epoch"] = rng.uniform(1990.0, 2020.0)
        out.append((a, b, None if i % 3 == 0 else rng.uniform(1e-4, 0.05)))
    return out


def native_pair_agrees(module) -> bool:
    """The kernel gives the exact ``assess_pair`` values (repr of a float is unique to its bits) on ``selfcheck_pairs``.

    Linux is checked by the tests; on another system the math library the module calls could differ from Python's, so
    the first use in a process checks (about 5 ms) and a single differing bit keeps the Python function."""
    try:
        assessor = PairAssessor(native=module)
        return all(repr(assessor(a, b, rho)) == repr(assess_pair(a, b, rho)) for a, b, rho in selfcheck_pairs())
    except Exception:
        return False


def _native_pair():
    global _NATIVE_PAIR
    if os.environ.get("V2_NATIVE", "").strip() == "0" or _hypot_version() is None:
        return None
    if _NATIVE_PAIR is None:
        try:
            import fo_native
        except ImportError:
            fo_native = None
        _NATIVE_PAIR = fo_native is not None and hasattr(fo_native, "assess_pair") and native_pair_agrees(fo_native) and fo_native
        if fo_native is not None and not _NATIVE_PAIR:
            import warnings

            warnings.warn("fo_native.assess_pair differs from association_model.assess_pair here; using the Python function", RuntimeWarning)
    return _NATIVE_PAIR or None


class PairAssessor:
    """``assess_pair`` with the compiled kernel when it is available; one instance per Stage-1 run.

    The cache maps ``id(d)`` to ``(d, inputs)``: holding ``d`` keeps its id from being reused, and the ``is`` check makes a
    different dict at a recycled address a miss.  Stage 1 never changes a detection dict after loading it."""

    def __init__(self, native=None):
        self.native = _native_pair() if native is None else native
        self.version = _hypot_version()
        self.cache: dict[int, tuple] = {}

    def _inputs(self, d):
        hit = self.cache.get(id(d))
        if hit is not None and hit[0] is d:
            return hit[1]
        t = pair_inputs(d)
        # An infinite RA or Dec makes math.sin raise in assess_pair (the kernel would return NaN): None sends the pair there.
        made = None if math.isinf(t[0]) or math.isinf(t[1]) else self.native.PairInputs(t)
        self.cache[id(d)] = (d, made)
        return made

    def __call__(self, a: Mapping[str, Any], b: Mapping[str, Any], density_arcsec2: float | None = None) -> dict[str, Any]:
        if self.native is None:
            return assess_pair(a, b, density_arcsec2)
        ia, ib = self._inputs(a), self._inputs(b)
        if ia is None or ib is None:
            return assess_pair(a, b, density_arcsec2)
        return dict(zip(PAIR_KEYS, self.native.assess_pair(ia, ib, density_arcsec2, self.version)))
