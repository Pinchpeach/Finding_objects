"""Which Legacy Surveys r columns a "r not observed" mask may set, and to what value (results_2026-12-06_rless_unobserved_r_values; the numbers are pinned to the committed tables by a test).

Definition of an unobserved row (ADDENDUM 1 of PREREG_RLESS_UNOBSERVED_VALUES_2026-12-06.md): ``nobs_r == 0`` and ``flux_ivar_r`` not positive.  Counted over the 69,247 such rows of the 120 cones of the
rejudgement (arm A 68,465; arm B 782).

Rule of the mask list (a decision of the research-direction session, draft section 1, commit b6e83bc; it is a rule change, not a new measurement): an r-band column is set to the value that at least
``MASK_MIN_SHARE`` = 99.9 % of the really unobserved rows have.  The pre-registration used the strict rule "all rows equal"; under it only the first three columns of ``R_ONLY_MASK`` qualify (the file
``second_nobs0_ivar_nonpos/r_only_mask.json`` of the results keeps that list).  ``fiberflux_r`` and ``fracflux_r`` are 0 in 69,242 of 69,247 rows (99.993 %); the five exceptions are kept as they are in the tables.

This module only records the counts; nothing here builds or applies a mask (the paired experiment, a later step, owns that).
"""

MASK_MIN_SHARE = 0.999

R_ONLY_MASK = {"flux_r": 0.0, "flux_ivar_r": 0.0, "nobs_r": 0.0, "fiberflux_r": 0.0, "fracflux_r": 0.0}

# columns the collector receives that are not set: not (nearly) constant, or not an r-band column
NOT_MASKED = {
    "mw_transmission_r": "depends on the position (E(B-V)), 0.506-0.980; prior_zr restores A_r from it",
    "shape_r": "half-light radius of the Tractor model, not an r-band column",
    "shape_r_ivar": "inverse variance of the half-light radius, not an r-band column",
}

# r columns of the draft that the LS collector does not receive (absent from the raw files): nothing to mask
ABSENT = (
    "fibertotflux_r", "apflux_r", "apflux_ivar_r", "apflux_resid_r", "apflux_masked_r", "apflux_blobresid_r",
    "psfdepth_r", "galdepth_r", "psfsize_r", "rchisq_r", "fracmasked_r", "fracin_r", "anymask_r", "allmask_r",
)
