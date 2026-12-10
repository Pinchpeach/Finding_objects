"""C10 (experiment, opt-in ``V2_WISE_FILL``): AllWISE W1 / W2 for an object that has no AllWISE row, from the Legacy Surveys DR10 unWISE forced photometry.

The default is unchanged: with ``V2_WISE_FILL`` unset (arm ``D``) nothing here touches a table (``apply`` returns the frame it was given) and stage 3 writes the same bytes
as before (``tests/test_wise_fill.py``).  The arms are pre-registered in ``PREREG_DRAFT_C10_FORCED_WISE_2026-12-10.md`` (section 2):

``F1`` (main arm)  an object with no AllWISE row whose forced photometry has S/N >= 5 in W1 or W2 gets the AllWISE columns of the bands with S/N >= 2:
                   W1 / W2 Vega magnitude, its error and S/N.  A band with S/N < 2 gets no magnitude (NaN; the pipeline would read an upper limit as a measurement, see below)
                   but keeps its S/N so the confidence index sees it.
``F0``             descriptive arm, no S/N condition: both bands with positive flux and a positive inverse variance are filled.  Used only to see what the S/N rule held back.

Where the numbers come from (CLAUDE.md rule 1; the AllWISE rules are the pre-registration's section 2, confirmed there by investigation M from the Explanatory Supplement
-- this session read the draft, not the supplement):

* The AllWISE source list holds a source with S/N >= 5 in at least one band; ``w?snr < 2`` means ``w?mpro`` is an upper limit and ``w?sigmpro`` is null.  F1 follows both
  (listing: ``LIST_SNR``; band value: ``BAND_SNR``).  A band below ``BAND_SNR`` has no magnitude here because ``03_extract_features.wise_w1_w2_color`` has no S/N mask: it
  would carry an upper limit into the colour as a measurement.
* The magnitudes are the ones ``02_integrate_objects.ls_forced_wise`` computes for an object that has both rows: ``22.5 - 2.5 log10(flux) - AB_VEGA`` (Vega = AB - 2.699 / 3.339,
  Jarrett et al. 2011, ApJ 735, 112), error ``1.0857 / S/N``, S/N = ``flux * sqrt(ivar)``.  No Milky-Way transmission correction: AllWISE magnitudes carry none and the fill has to
  sit on their scale (``qso_options._ls_ab`` applies one for the LS-only features; that is a different column).
* Forced photometry measures the flux at the optical position with the optical model as the profile, which deblends neighbours and reaches fainter than the AllWISE
  source list (Lang, Hogg & Schlegel 2016, AJ 151, 36; Dey et al. 2019, AJ 157, 168; Schlafly et al. 2019, ApJS 240, 30: unWISE ~0.7 mag deeper).  The S/N of a forced
  measurement at a known position is not the S/N of a blind detection, so ``LIST_SNR`` borrows the AllWISE rule without making the two populations the same.
* Artefact gate.  The confidence of an AllWISE row (``03_extract_features``: ``catalog_confidence_allwise``) is 0 for a blend (nb > 2) or a contamination flag (cc_flags);
  a filled row has neither.  The nearest thing the Legacy Surveys table carries is ``maskbits`` bit 8 (WISEM1) / bit 9 (WISEM2): "touches a pixel of the WISEMASK_W1 / W2 bright-star
  mask" (DR10 documentation, via investigation O).  Those masks hold the bright-star core and wings, diffraction spikes, ghosts, latents and halos; the text names a correspondence
  to cc_flags only for halos, so this is a gate of the same kind, not the same gate (it also removes bright-star cores and saturation: somewhat stricter).  A filled row with
  either bit set gets confidence 0.  There is no counterpart of the blend gate (``fracflux_w1/w2`` is not in the stored tables).

What the confidence reaches (``tests/test_wise_inputs_today.py``): the two AGN rules WISE-AGN-001 / WISE-AGN-R90-001 are scaled by it and cannot fire at 0; the fused colour
feature (WISE-COLOR-001 and the GBM feature ``wise_w1_w2_color``) is NOT gated by it, for an AllWISE row or a filled one.  So the artefact gate reaches the AGN rules only.

Design (why this shape): one pure function on the table stage 3 reads, called at the top of ``03_extract_features.run``.  The benchmark path (``evaluate_rule_baseline``)
and the field path (``Preprocess/run_all``) both call that function, so the two cannot use different formulas.  The fill never changes ``catalogs`` (a filled object does not
become an "AllWISE" object for the catalogue-membership logic: ``sparse_priors.wise_only_galaxy``, the low-latitude switches, ``association_confidence__allwise``); it marks
its rows with ``wise_photometry_source = LS_FORCED_UNWISE_FILL`` and stage 3 gives them a confidence through the same index formula as an AllWISE row.  An object counts as "no
AllWISE row" only when ``catalogs`` does not name AllWISE AND neither W1 nor W2 holds a value: an existing value is never overwritten.
"""

from __future__ import annotations

import os

import numpy as np
import pandas as pd

ENV = "V2_WISE_FILL"
DEFAULT_ARM, MAIN_ARM, DESCRIPTIVE_ARM = "D", "F1", "F0"
ARMS = (DEFAULT_ARM, MAIN_ARM, DESCRIPTIVE_ARM)

LS = "desi_legacy_surveys_dr10__"
AB_VEGA = {"1": 2.699, "2": 3.339}  # Vega = AB - offset (Jarrett et al. 2011); the same numbers as 02_integrate_objects._WISE_AB_VEGA (pinned by a test)
LIST_SNR = 5.0  # AllWISE source list: S/N >= 5 in at least one band
BAND_SNR = 2.0  # below it the AllWISE magnitude is an upper limit
MASK_BITS = (8, 9)  # LS maskbits WISEM1, WISEM2

SOURCE_COLUMN = "wise_photometry_source"
SOURCE_VALUE = "LS_FORCED_UNWISE_FILL"
ARTIFACT_COLUMN = "wise_fill_artifact"  # 1.0 where a maskbits bit 8 / 9 is set on a filled row, 0.0 where not, NaN on every other row
REASON_COLUMN = "wise_fill_reason"  # "" where the object has an AllWISE row (or values); "filled", or why not, where it has none

REASON_FILLED = "filled"
REASON_NO_PHOTOMETRY = "no_ls_forced_photometry"
REASON_BELOW_LISTING = "snr_below_listing_threshold"
REASON_BAND_NOT_USABLE = "a_band_has_no_positive_flux_or_ivar"


def arm(environ=None) -> str:
    """The arm named by ``V2_WISE_FILL`` (unset or empty = the default ``D``).  A value that is not an arm stops the run: a typo must not run the default silently."""
    raw = (os.environ if environ is None else environ).get(ENV, "")
    name = str(raw).strip().upper() or DEFAULT_ARM
    if name not in ARMS:
        raise ValueError(f"{ENV}={raw!r}: expected one of {', '.join(ARMS)} or unset")
    return name


def _num(df: pd.DataFrame, col: str) -> pd.Series:
    return pd.to_numeric(df[col], errors="coerce") if col in df.columns else pd.Series(np.nan, index=df.index, dtype=float)


def _put(out: pd.DataFrame, col: str, values: pd.Series, rows: pd.Series) -> None:
    """``out.loc[rows, col] = values[rows]``; a new column starts as NaN, so a row that is not in ``rows`` keeps what it had."""
    if col not in out.columns:
        out[col] = np.nan
    out.loc[rows, col] = values[rows]


def filled_rows(df: pd.DataFrame) -> pd.Series:
    """True for the rows this fill wrote (all False when it did not run)."""
    if SOURCE_COLUMN not in df.columns:
        return pd.Series(False, index=df.index)
    return df[SOURCE_COLUMN].eq(SOURCE_VALUE)


def gate_artifacts(q: pd.Series, df: pd.DataFrame) -> pd.Series:
    """The confidence ``q`` with 0 on the filled rows that touch a WISE bright-star mask (maskbits bit 8 or 9)."""
    if ARTIFACT_COLUMN not in df.columns:
        return q
    return q.where(~(filled_rows(df) & df[ARTIFACT_COLUMN].eq(1.0)), 0.0)


def apply(df: pd.DataFrame, arm_name: str | None = None):
    """``(frame, report)``: the frame stage 3 goes on with and what was done (``None`` in the default arm, where ``frame`` is ``df`` itself)."""
    name = arm() if arm_name is None else arm_name
    if name not in ARMS:
        raise ValueError(f"arm {name!r}: expected one of {', '.join(ARMS)}")
    if name == DEFAULT_ARM:
        return df, None
    if "catalogs" not in df.columns:
        raise ValueError("the table has no 'catalogs' column: which objects have an AllWISE row cannot be told, so nothing is filled")
    flux_cols = [LS + f"flux_w{b}" for b in "12"] + [LS + f"flux_ivar_w{b}" for b in "12"]
    report = {"arm": name, "rows": int(len(df)), "no_allwise_row": 0, "filled": 0, "reasons": {}, "artifact_masked": 0, "band_withheld": {"W1": 0, "W2": 0}}
    if not all(c in df.columns for c in flux_cols):
        report["note"] = "the table has no Legacy Surveys forced-photometry columns: nothing to fill from"
        return df, report

    out = df.copy()
    cats = out["catalogs"].fillna("").astype(str)
    no_row = ~cats.str.contains("AllWISE", regex=False) & _num(out, "allwise__W1mag").isna() & _num(out, "allwise__W2mag").isna()

    flux = {b: _num(out, LS + f"flux_w{b}") for b in "12"}
    ivar = {b: _num(out, LS + f"flux_ivar_w{b}") for b in "12"}
    ok = {b: flux[b].notna() & ivar[b].notna() & (ivar[b] > 0) for b in "12"}  # S/N is defined
    snr = {b: (flux[b] * np.sqrt(ivar[b].where(ok[b]))).where(ok[b]) for b in "12"}

    if name == MAIN_ARM:
        eligible = no_row & ((snr["1"] >= LIST_SNR) | (snr["2"] >= LIST_SNR))
        band_on = {b: eligible & ok[b] & (snr[b] >= BAND_SNR) for b in "12"}
        refused = REASON_BELOW_LISTING
    else:  # F0: the condition of ls_forced_wise on both bands, no S/N threshold
        eligible = no_row & ok["1"] & ok["2"] & (flux["1"] > 0) & (flux["2"] > 0)
        band_on = {b: eligible for b in "12"}
        refused = REASON_BAND_NOT_USABLE

    for b in "12":
        usable = flux[b].where(band_on[b])
        mag = 22.5 - 2.5 * np.log10(usable) - AB_VEGA[b]
        err = 1.0857 / snr[b].where(band_on[b])
        _put(out, f"allwise__W{b}mag", mag, eligible)
        _put(out, f"allwise__e_W{b}mag", err, eligible)
        _put(out, f"allwise__snr{b}", snr[b], eligible)  # also where the band has no magnitude: the confidence index reads the measured S/N
    if "ra" in out.columns and "dec" in out.columns:  # the forced photometry sits at the object's position: the position the R90 sky mask and the low-latitude switches read
        _put(out, "allwise__RAJ2000", _num(out, "ra"), eligible)
        _put(out, "allwise__DEJ2000", _num(out, "dec"), eligible)

    if SOURCE_COLUMN not in out.columns:
        out[SOURCE_COLUMN] = pd.Series(np.nan, index=out.index, dtype=object)
    out.loc[eligible, SOURCE_COLUMN] = SOURCE_VALUE

    mask = _num(out, LS + "maskbits")
    wise_mask = sum(1 << bit for bit in MASK_BITS)
    touched = (mask.fillna(0).astype("int64") & wise_mask) != 0  # a missing maskbits blocks nothing
    artifact = pd.Series(np.nan, index=out.index, dtype=float)
    artifact[eligible] = touched[eligible].astype(float)
    out[ARTIFACT_COLUMN] = artifact

    reason = pd.Series("", index=out.index, dtype=object)
    reason[no_row & ~ok["1"] & ~ok["2"]] = REASON_NO_PHOTOMETRY
    reason[no_row & (ok["1"] | ok["2"]) & ~eligible] = refused
    reason[eligible] = REASON_FILLED
    out[REASON_COLUMN] = reason

    report.update(no_allwise_row=int(no_row.sum()), filled=int(eligible.sum()), reasons={k: int(v) for k, v in reason[no_row].value_counts().items()},
                  artifact_masked=int((eligible & touched).sum()), band_withheld={f"W{b}": int((eligible & ~band_on[b]).sum()) for b in "12"})
    return out, report
