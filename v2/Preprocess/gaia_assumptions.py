"""What the classification assumes about the Gaia release its Gaia columns come from (2.60.6, DR4 readiness; DR4 filled in 3.0.0).

Collection (tables, columns, epoch) is in ``Get_data/gaia_release.py``.  This module holds the *classification-side*
constants that are properties of one Gaia release, so that they live in one table keyed by the release name and a
different release cannot silently inherit DR3's values.  The release of a data set is read from its own
``gaia_release`` column (each Gaia row records the release it really holds, 2.9.0); no column means DR3 (the stored
benchmark features, and every raw file collected before DR4).

DR3 values are the ones the stages always used.  DR4 (3.0.0, documentation read 2026-12-03, ``v2/LITERATURE_GAIA_DR4_2026-12-03.md``):
what the documentation changes is changed (the parallax zero point is read per source, C* does not exist), and every constant the
documentation says nothing usable about is the DR3 value, listed in ``unvalidated`` -- a carried-over number, not a validated one.
A release that is known to the collector but has no entry here (a future DR5) still raises ``LookupError``: the classification then
stops with a message instead of running its columns through another release's assumptions.

========================  =====================================================  ==========================================================
constant                  DR3 value and basis                                    DR4 (documentation 2026-12-03; unvalidated = carried over)
========================  =====================================================  ==========================================================
parallax zero point       +0.017 mas added to the parallax: the Gaia-CRF3        per source: parallax - tentative_parallax_bias ("note the
(parallax_shift)          quasar zero point (Lindegren+2021 A&A 649 A2;          minus sign!"); where the bias is null (233.7 million rows
                          Klioner+2022 Eq. 2)                                    of gaia_source) the documentation gives no rule, so the
                                                                                 global zero point is used: the Gaia-CRF4 quasar median
                                                                                 is -46 microarcsec (Gaia DR4 astrometry, 4.6.3.1), i.e. the
                                                                                 same rule as DR3's global constant (``parallax_offset_mas``
                                                                                 = +0.046 added; decided 2026-12-03, a rule, not a measurement)
ext_max_parallax_error    0.3 mas: AST-EXT-001 is informative only when the     0.3, unvalidated (DR4 errors are re-derived)
                          parallax error is small (2.16.0)
crf_error_scale           1.1: Gaia-CRF3 quasar astrometry is 1.05-1.1 times     1.1, measured 2026-12-07 (PREREG_DR4_CRITERIA 3.4, D4 = 84,043
                          wider than the formal errors (Lindegren+2021)          Gaia-CRF4 quasars): mean width of the two proper-motion
                                                                                 residuals 1.092 -> 1.10 (0.05 steps, floor 1.0); no G bin
                                                                                 further than 0.15 from it.  The documentation says formal
                                                                                 errors are "generally underestimated ... usually in the range
                                                                                 1.05 to 1.3" and gives no quasar value
ruwe_binary               1.4 (Lindegren+2018; Belokurov+2020)                   1.158488 (3.0.0, PREREG ADDENDUM 2b, candidate (b)): the DR4
                                                                                 RUWE that flags the same share of G <= 18 sources (5.80 %)
                                                                                 as RUWE > 1.4 flags in DR3 on the same 36 calibration cones.
                                                                                 "ruwe is retained with the same name and nominal meaning" but
                                                                                 is re-normalised and no threshold is named.  Calibrated, and the
                                                                                 independent validation on the 72 D2 cones FAILED the pre-registered
                                                                                 rule (2026-12-07, PREREG 3.3): DR4 - DR3 = +1.11 pp, 95 % interval
                                                                                 [-0.23, +2.76] pp, not inside +-1.0 pp (the threshold is kept, as
                                                                                 the rule says).  It finds 13 of the 73 two-body-orbit sources that
                                                                                 have a RUWE (17.8 %, 1.4 finds 7 = 9.6 %), and 84 % of the
                                                                                 454 orbit sources have no RUWE at all
density_reference_deg2    5,000 deg^-2: the local Gaia density at which the      5,300, measured 2026-12-07 (PREREG_DR4_CRITERIA 3.1, 104 D3
                          position prior of GALAXY and QSO starts to fall        regions at |b| > 30 deg): median per-region ratio of the
                                                                                 10th-neighbour density DR4/DR3 R = 1.0580, 95 % interval
                                                                                 [1.0442, 1.0709] excludes 1, so 5,000 x R rounded to 100.
                                                                                 The thresholds written in density units (bgs_galaxy.
                                                                                 MAX_GAIA_DENSITY, sparse_priors.CROWDED_GAIA_DENSITY, both
                                                                                 1e5 deg^-2) do not move with this constant: rho_ref cancels
                                                                                 in ``density_prior >= rho_ref / MAX`` (benchmark/gaia_dr4/results_criteria_values_2026-12-07/README.md section 10)
DSC class prior           Delchambre+2023 A&A 674 A31 Table 2, three coarse   Table 16.11 of the DR4 documentation (3 classes, no white
(dsc_prior)               classes: star+binary+WD 0.998813, galaxy 0.000198,     dwarf / binary): star 0.998813, galaxy 0.000198, quasar
                          quasar 0.000989                                        0.000989 (the numbers equal DR3's coarse ones; a different
                                                                                 DR4 table must change this entry, not Stage 4)
C* (cstar_*)              Riello+2021 A&A 649 A3 Eq. 6 / Table 2 and Eq. 18     phot_bp_rp_excess_factor is in no DR4 table.  The archive UDF
                                                                                 GAIA_PHOT_BP_RP_EXCESS_FACTOR_CORR(..., 'DR4') returns C* itself
                                                                                 (``cstar_column``); on the same inputs its output differs from the
                                                                                 'DR3' argument's on every row (PREREG_DR4_PAIRED A2.1, measured: median
                                                                                 difference 0.113), but that it holds DR4 coefficients, and what they
                                                                                 are, is not documented (LITERATURE_H, H6).  sigma_C*(G) is Eq. 18's
                                                                                 form refitted on isolated stars (``cstar_scatter_coeffs``, PREREG
                                                                                 ADDENDUM 2).  The
                                                                                 2026-12-04 fit was rejected by its own rule (ADDENDUM 2b: weighted
                                                                                 rms 0.73 > 0.25).  The 2026-12-07 refit (PREREG 3.2, shape F2, D2-B
                                                                                 36 cones) passed the adoption rule (rms 0.238), but the 5-sigma
                                                                                 point-likeness test then flags 1.67 times (G 15-16.5: 3.4 times)
                                                                                 as many DR4 as DR3 sources (door (i), ratio outside [0.5, 2] in 12
                                                                                 of 18 bins).  ADDENDUM 5i (values 2026-12-07, results_criteria_values_
                                                                                 2026-12-07/README.md section 12) then compared five candidate
                                                                                 thresholds: T2 (k(G) from a per-0.5-mag quantile of the DR3 flag rate) is
                                                                                 the only one that met the qualification; T3 (the larger of two
                                                                                 sigmas) missed it by one object (combined QSO share 0.2320 against
                                                                                 the allowed 0.2317, a boundary the evaluation session did not move);
                                                                                 the GALAXY-share selection criterion could not tell the candidates
                                                                                 apart on this truth sample (DR3 99.8 %).  ``has_cstar`` stays False and
                                                                                 ``cstar_scatter_coeffs`` None: DR4 C* is T2 of ADDENDUM 5i and is NOT
                                                                                 switched on (evaluation session 2026-12-07: the k(G) table is noisy,
                                                                                 the red end is untested, the UDF output was not re-contrasted) -- a
                                                                                 decision, not a result of the pre-registered rule.  Switching it on
                                                                                 needs a new pre-registration (a smooth k(G), a colour-residual
                                                                                 correction (C7), red-star truth, a UDF re-contrast)
decisive_motion_gate      not applied: a Gaia proper motion or parallax at    applied (``decisive_motion_requires_reliable_astrometry``):
(Stage 5)                 >= 10 sigma decides a STAR by itself                   the decisive-motion rule fires only where ``unreliable_astrometry``
                                                                                 is False (null does not pass).  Candidate 0 of PREREG 3.4 / ADDENDUM
                                                                                 3b, chosen on D1 train: false decisive triggers on 3,232 true
                                                                                 galaxies and quasars 10 (0.309 %) against 8 (0.248 %) for DR3,
                                                                                 true-star triggers kept 1.042 times the DR3 number
AST-GAL evidence gate     not applied: AST-GAL-001 (parallax S/N) and -002      the same flag (``ast_gal_requires_reliable_astrometry``, evaluation
(Stage 4)                 (proper-motion S/N) give STAR evidence from any       session 2026-12-07): both rules give no evidence where
                          row with the measurement                              ``unreliable_astrometry`` is not False (True and null).  A table without
                                                                                 the column passes, as in Stage 5.  Candidate 0 was chosen on decisive
                                                                                 triggers only: this extension is UNTESTED as a change of the
                                                                                 classification (the share of true stars that lose the evidence is a
                                                                                 report-only item of ADDENDUM 5g supplement 2); AST-EXT-001/002 are not gated
good-parallax origin      not applied: ``subclass._good_parallax`` needs        an environment-origin solution (``astrometry_origin`` =
rule (subclass)           S/N >= 5 and RUWE < 1.4 where a RUWE exists           ``gaia_source_environment``) without a RUWE has no good parallax
                                                                                 (``parallax_needs_ruwe_origins``): the RUWE test cannot see a companion
                                                                                 there.  42.3 % of the DR3 RUWE > 1.4, G <= 18 sources are such sources in
                                                                                 DR4.  NSS and crowded-field origins are not named (the NSS tag covers
                                                                                 the first); effect on the classification not measured
close-companion tag       not applied: no tag for a source that                  ``CLOSE_COMPANION`` (``subclass.close_companion_here``, PREREG ADDENDUM 5k):
(subclass)                Gaia solved with its close neighbours                  ``astrometry_origin`` = ``gaia_source_environment`` (SEAPipe, LITERATURE_G).
                                                                                 A catalogue fact with no threshold, no RUWE condition and no separation:
                                                                                 it says the source was processed together with close neighbours, not whether
                                                                                 the neighbour is bound or a chance projection, nor whether this row is the
                                                                                 primary or the secondary (not found in the documentation).  Chance
                                                                                 projections are expected to be more frequent in dense fields (an expectation,
                                                                                 not measured).  Stars only; DR3 rows never get it; the class is unchanged;
                                                                                 it is listed in the tags but is never the fallback label of a star with no
                                                                                 other sub-class evidence (``subclass.NO_LABEL_TAGS``, README 14.8)
========================  =====================================================  ==========================================================

``validation_failed`` (DR4: ``ruwe_binary``) lists constants whose independent validation was run and failed its pre-registered rule, the number kept as the rule says;
``unvalidated`` lists constants never validated on the release.  A constant is in at most one of the two.

What a missing C* does (DR4 while ``has_cstar`` is False, and any row whose UDF value is missing), written down because several rules read it:
* Stage 4 ``cstar_sigma`` is None, so no ``cstar_sigma`` tag; Stage 5 ``_point_like`` then keeps "not measured: keep the old behaviour" (point-like),
  i.e. the protection against spurious proper motions of extended sources is only as good as the rest of the evidence (fidelity is also absent);
* ``Classifier.axes.physical.hot_subdwarf_evidence`` needs |C*| < 0.6 and returns None (no hot-subdwarf evidence from Gaia);
* the HR-locus gates that need C* (``plx4_cstar*``) abstain; the default gate ``plx4_or_pm10_p75`` does not read it;
* the display colour's C* gate is off by default (``GAIA_CSTAR_GATE = "off"``).
"""

# No ``from __future__ import annotations``: the stage modules load this file by path without registering it in
# sys.modules, and dataclasses with string annotations need the module there.
from dataclasses import dataclass

import numpy as np

# The strings (lower case, stripped) that read as "``unreliable_astrometry`` is False".  Anything else -- true, null, NaN, text -- does not pass.  One copy for Stage 4
# (AST-GAL evidence) and Stage 5 (decisive-motion rule) so the two readings cannot drift apart.
NOT_UNRELIABLE = frozenset({"false", "f", "0", "0.0"})


def astrometry_flag_is_false(value) -> bool:
    """One ``unreliable_astrometry`` value: True only where it reads as False (None, NaN, <NA>, true and anything else: False)."""
    return str(value).strip().lower() in NOT_UNRELIABLE


@dataclass(frozen=True)
class GaiaAssumptions:
    release: str
    parallax_offset_mas: float
    ext_max_parallax_error_mas: float
    crf_error_scale: float
    ruwe_binary: float
    density_reference_deg2: float
    # DR4: the column that carries the per-source parallax bias (subtract it).  None: the constant ``parallax_offset_mas`` is added (DR3).
    parallax_bias_column: str | None = None
    # False where C* is not usable on this release: no excess factor column and no validated scatter (DR4 until ``cstar_scatter_coeffs`` is set)
    has_cstar: bool = True
    # DR4: the column that already holds the corrected excess C* (the archive UDF's output); the DR3 route (raw excess factor minus the Riello+2021 locus) is not used then.  None: DR3 route.
    cstar_column: str | None = None
    # (a, b, c) of sigma_C*(G) = a + b G^c.  DR3: Riello+2021 Eq. 18.  DR4: the same form with c kept and (a, b) refitted on isolated stars of the calibration cones (PREREG ADDENDUM 2);
    # None until that fit exists.
    cstar_scatter_coeffs: tuple | None = (0.0059898, 8.817481e-12, 7.618399)
    # names of the constants above that are carried over from DR3 without validation on this release
    unvalidated: tuple = ()
    # the class prior DSC divides out of its published posterior (DSC-001); coarse classes STAR (every stellar class of the release) / GALAXY / QSO
    dsc_prior: tuple = (("STAR", 0.988728 + 0.009887 + 0.000198), ("GALAXY", 0.000198), ("QSO", 0.000989))
    # DR4 (2026-12-07, PREREG 3.4 candidate 0): Stage 5's decisive-motion rule needs the row's ``unreliable_astrometry`` flag to be False.  DR3 has no such column: False, nothing changes.
    decisive_motion_requires_reliable_astrometry: bool = False
    # DR4 (2026-12-07, evaluation session): the same flag also takes the Gaia astrometric STAR evidence (Stage 4 AST-GAL-001 parallax S/N, AST-GAL-002 proper-motion S/N) away where
    # ``unreliable_astrometry`` is not False.  Separate from the field above because candidate 0 was chosen on decisive triggers only; this extension was not measured (PREREG ADDENDUM 5g
    # supplement 2 reports its cost afterwards).  DR3 has no such flag: False, nothing changes.
    ast_gal_requires_reliable_astrometry: bool = False
    # DR4: ``astrometry_origin`` values whose parallax is not called good (Classifier.subclass._good_parallax) while the row has no RUWE: the RUWE flag cannot see such a solution, so
    # S/N >= 5 alone is not enough.  The names are the DR4 data model's own (gaia_source.astrometry_origin).  DR3 has no such column: empty.
    parallax_needs_ruwe_origins: tuple = ()
    # names of the constants above whose independent validation on this release was run and FAILED its pre-registered rule (the number is kept, as the rule says); distinct from
    # ``unvalidated`` (carried over, never validated)
    validation_failed: tuple = ()

    def parallax_shift(self, bias=None):
        """The shift (mas) ADDED to a parallax to correct its zero point.

        DR3: the constant ``parallax_offset_mas`` (+0.017), whatever ``bias`` is.  DR4: ``-tentative_parallax_bias`` for each source that has one (ESA: the corrected parallax
        is ``parallax - tentative_parallax_bias``); a source without a bias (None / NaN) gets ``parallax_offset_mas`` (+0.046: the global zero point, the documentation has no rule for null rows).  ``bias`` may be a number or an array;
        a number gives a float, an array gives an array."""
        if self.parallax_bias_column is None or bias is None:
            return self.parallax_offset_mas
        b = np.asarray(bias, dtype=float)
        shift = np.where(np.isfinite(b), -b, self.parallax_offset_mas)
        return float(shift) if shift.ndim == 0 else shift

    def dsc_prior_map(self):
        """{"STAR": ., "GALAXY": ., "QSO": .}: the class prior the release's DSC posterior carries."""
        return dict(self.dsc_prior)

    def cstar_correction(self, bp_rp):
        """f(BP-RP) of Riello+2021 Eq. 6 / Table 2: C* = C - f (isolated-source locus of the BP/RP flux excess)."""
        if not self.has_cstar or self.release != "DR3":  # only DR3 has coefficients (DR4 documents none)
            raise LookupError(f"no C* coefficients for Gaia {self.release}")
        x = bp_rp
        if x < 0.5:
            return 1.154360 + 0.033772 * x + 0.032277 * x * x
        if x < 4.0:
            return 1.162004 + 0.011464 * x + 0.049255 * x * x - 0.005879 * x**3
        return 1.057572 + 0.140537 * x

    def cstar_scatter(self, g):
        """1-sigma scatter of C* for well-behaved isolated sources: Riello+2021 Eq. 18 (DR3), or the DR4 refit of the same form (``cstar_scatter_coeffs``)."""
        if not self.has_cstar or self.cstar_scatter_coeffs is None:
            raise LookupError(f"no C* scatter for Gaia {self.release}")
        a, b, c = self.cstar_scatter_coeffs
        return a + b * g**c


ASSUMPTIONS = {
    "DR3": GaiaAssumptions(
        release="DR3",
        parallax_offset_mas=0.017,
        ext_max_parallax_error_mas=0.3,
        crf_error_scale=1.1,
        ruwe_binary=1.4,
        density_reference_deg2=5.0e3,
    ),
    "DR4": GaiaAssumptions(
        release="DR4",
        # only where tentative_parallax_bias is null: ESA's corrected parallax is parallax - bias, so the global bias -0.046 mas (CRF4 quasar median, astrometry chapter 4.6.3.1,
        # "-46 microarcsec for Gaia DR4") gives + 0.046 added to the parallax.  The documentation has no rule for null rows; this one is the DR3 rule moved to the DR4 constant.
        parallax_offset_mas=0.046,
        ext_max_parallax_error_mas=0.3,
        crf_error_scale=1.1,
        ruwe_binary=1.158488,  # candidate (b) of PREREG 7.2, chosen by the pre-registered rule on the 36 ruwe_cal cones (ADDENDUM 2b); DR3 keeps 1.4
        density_reference_deg2=5.3e3,  # 5,000 x R, R = 1.0580 [1.0442, 1.0709] on the 104 D3 regions (PREREG_DR4_CRITERIA 3.1, results_criteria_values_2026-12-07)
        parallax_bias_column="tentative_parallax_bias",
        # C* stays off.  The 2026-12-04 refit was rejected by its acceptance rule (ADDENDUM 2b); the 2026-12-07 refit (F2) passed adoption but its 5-sigma point-likeness test fails door (i), and
        # the evaluation session HOLDS C* on DR4 until that threshold is reviewed (ADDENDUM 5i) -- a decision, not a result of the pre-registered rule.  cstar_column says where C* would come from
        has_cstar=False,
        cstar_column="phot_bp_rp_excess_factor_corr",
        cstar_scatter_coeffs=None,
        dsc_prior=(("STAR", 0.998813), ("GALAXY", 0.000198), ("QSO", 0.000989)),  # Table 16.11 (documentation 2026-12-03)
        decisive_motion_requires_reliable_astrometry=True,
        ast_gal_requires_reliable_astrometry=True,
        parallax_needs_ruwe_origins=("gaia_source_environment",),
        validation_failed=("ruwe_binary",),  # PREREG_DR4_CRITERIA 3.3: DR4 - DR3 = +1.11 pp on the 72 independent D2 cones, not inside +-1.0 pp; kept as the rule says
        # parallax_offset_mas (+0.046 for null-bias rows: C1 on D4 passed, 2026-12-07), crf_error_scale (1.10, measured) and density_reference_deg2 (5,300, measured) are no longer carried-over numbers
        unvalidated=("ext_max_parallax_error_mas",),
    ),
}
KNOWN_RELEASES = ("DR3", "DR4")  # releases the collection side knows (Get_data/gaia_release.py)


def for_release(name: str | None = "DR3") -> GaiaAssumptions:
    key = "DR3" if name is None else str(name).strip().upper()
    if key in ASSUMPTIONS:
        return ASSUMPTIONS[key]
    if key in KNOWN_RELEASES:
        raise LookupError(
            f"Gaia {key}: the classification assumptions (parallax zero point, C*, RUWE, density reference, ...) "
            "are not set; they are decided from the release's documentation and a measured comparison "
            "(v2/GAIA_DR4_READINESS_2026-11-25.md), not guessed. Classify DR3 or DR4 data, or set the values first."
        )
    raise ValueError(f"unknown Gaia release {name!r}")


def release_of(values) -> str:
    """The release named by the ``gaia_release`` values of a data set (null, empty or missing: DR3).

    Several releases in one data set cannot be classified with one set of constants: ``ValueError``.
    """
    if values is None:
        return "DR3"
    seen = set()
    for v in np.asarray(values, dtype=object).ravel() if not isinstance(values, str) else [values]:
        if v is None or (isinstance(v, float) and np.isnan(v)):
            continue
        t = str(v).strip().upper()
        if t and t not in ("NAN", "NONE", "<NA>"):
            seen.add(t)
    if not seen:
        return "DR3"
    if len(seen) > 1:
        raise ValueError(f"one data set holds Gaia rows of several releases: {sorted(seen)}")
    return seen.pop()


def for_values(values) -> GaiaAssumptions:
    """Assumptions of the release the ``gaia_release`` values name (see ``release_of``)."""
    return for_release(release_of(values))
