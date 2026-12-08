#!/usr/bin/env python3
"""The value-fixing computations of ``PREREG_DR4_CRITERIA_2026-12-06.md`` (sections 3.1-3.5, 3.7 and ADDENDUM 3), written BEFORE any value of the collection is read.

    python fix_dr4_values.py density   --d3 DIR --out OUT          # 3.1  C11 density_reference_deg2 (R, its 95 % interval, 5,000 x R rounded to 100); ADDENDUM 5e: report-only R without the gc_* fields + their quantiles
    python fix_dr4_values.py sigma     --d2 DIR --out OUT          # 3.2  sigma_C*(G): shapes F1-F3 on D2-A by cone-level 6-fold CV, adoption on D2-B
    python fix_dr4_values.py ruwe      --d2 DIR --out OUT          # 3.3  RUWE (b) 1.158488 on all D2 cones
    python fix_dr4_values.py crf       --d4-tarball d4.tar.gz --d1 FILE --d1-dr3 FILE --out OUT   # 3.4/3.5 + ADDENDUM 3b: crf_error_scale, parallax zero point, the C8 candidate table; D4 = the FINAL run's tarball (SHA-256 pinned, 5c suppl. 7)
    python fix_dr4_values.py extras    --d2 DIR --out OUT          # ADDENDUM 5d: the removal list from the state files alone (no star value, no CSV)
    python fix_dr4_values.py d1unmatched --d1-dir DIR --out OUT    # ADDENDUM 5f (d): why the D1 truth objects have no DR4 match (counts by reason and class)
    python fix_dr4_values.py door5      --d2 DIR --sigma sigma.json --out OUT    # 3.2 doors (i), ADDENDUM 5h: DR4/DR3 ratio of the 5-sigma C* flag share per G bin, D2-B cones, the adopted sigma_C*(G)
    python fix_dr4_values.py doorwd     --d1 FILE --d1-dr3 FILE --out OUT        # 3.2 doors (ii), ADDENDUM 5h: |C*| < 0.6 pass rate of the D1 train truth WD / hot subdwarfs, DR4 vs DR3
    python fix_dr4_values.py ruwelayers --d2 DIR --out OUT                       # 3.3 (iii), ADDENDUM 5h: the RUWE (b) share difference per |b| layer (report only)
    python fix_dr4_values.py readings                              # the open readings R1-R15, printed for the evaluation session

ADDENDUM 5d: ``sigma`` and ``ruwe`` read ``collection_state.json`` / ``<chunk>.collection_state.json`` of the D2 folder; ``sigma`` removes every cone whose ``cstar_udf`` is incomplete (and prints the list),
``ruwe`` lists the incomplete extras and removes nothing (it reads only the base tables).  ``density`` compares the rows of the D3 DR3/DR4 base files with the state records too (5e supplement 3); no state file at all stops it (supplement 4).

``bgs_shift``, ``bprp_map`` and ``nss_missing_counts`` (3.7 / ADDENDUM 3 N1, N3, N5) are pure functions with synthetic tests but have NO command yet (the N4 duplicate pairs are read by ``density``, ADDENDUM 5e supplement 2, and N4 (ii) by ``sigma``, supplement 3): the files they read
(the legacy-surveys r magnitude of D1, the spectral letters) are not fixed by the pre-registration, so the wiring waits for the evaluation session's answer on the readings.

Status: the rules below were written and committed BEFORE any star value was read (ADDENDUM 5f, commit 7083980).  The values were first read on 2026-12-07, after that commit; they are in ``results_criteria_values_2026-12-07/``.  Before that, real files were read only
for checks and not for a value: ``extras`` on the 12 stored D2 state files (JSON only) and ``read_final_d4`` on the stored D4 tarball (SHA-256, row counts and column count only).  It exists so that the choice is a computation (the rules of the pre-registration are pure functions below, pinned by synthetic tests in
``Preprocess/tests/test_fix_dr4_values.py``); a rule that is wrong here cannot be 'fixed' after the data are seen without a visible change of that test file.  Every place where the
pre-registration leaves a reading open is marked ``[reading]`` and listed in ``READINGS`` so that the evaluation session can confirm or change it BEFORE the first value is looked at.

Nothing here reads a classification result, a label of a test split or the evaluation samples.  Seed of every bootstrap: ``SEED`` = 20261206, 2,000 draws (PREREG section 3).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
V2 = HERE.parents[1]
sys.path.insert(0, str(V2 / "benchmark"))
sys.path.insert(0, str(V2 / "Preprocess"))
sys.path.insert(0, str(HERE))
import decide_dr4_gaia as DG  # noqa: E402  (the C* binning of A2.3 is reused, not copied)

SEED = 20261206
BOOT = 2000

# --- 3.1 ------------------------------------------------------------------------------------------------------------------------------------------------------
DENSITY_BASE = 5000.0
DENSITY_ROUND = 100.0
DENSITY_STRATA_B = ((30.0, 45.0), (45.0, 60.0), (60.0, 90.0))
DENSITY_QUARTILE_SPREAD = 0.05  # R of the DR3-density quartiles: max - min above this = "density dependent", the decision goes to the evaluation session
DENSITY_CONTROL_TOL = 0.02  # same-day DR3 S1 vs the stored 2026-10-24 S1: the median ratio must be within 2 %
MAGELLANIC_PREFIXES = ("lmc", "smc", "mag")
GC_PREFIX = "gc_"  # ADDENDUM 5e: the globular-cluster fields of D3 (report-only sensitivity populations)

# --- 3.2 ------------------------------------------------------------------------------------------------------------------------------------------------------
SHAPES = ("F1", "F2", "F3")
CV_FOLDS = 6
CV_TIE = 0.02  # candidates within 0.02 of the best cross-validated weighted rms: the one with fewer parameters
ADOPT_RMS = 0.25
ADOPT_MIN_BINS = 8
ADOPT_3SIGMA_MAX = 0.999
ADOPT_3SIGMA_MARGIN = 0.01
ADOPT_1SIGMA = (0.62, 0.74)
F1_EXPONENTS = np.arange(1.0, 30.0001, 0.05)  # sigma = a + b G^c, c >= 1 free
F2_RATES = np.arange(0.02, 3.0001, 0.01)  # sigma = a + b exp(c (G - 15)), c > 0

# --- 3.3 ------------------------------------------------------------------------------------------------------------------------------------------------------
RUWE_B = 1.158488
RUWE_DR3 = 1.4

# --- late-implemented checks (PREREG 3.2 doors, 3.3 (iii); ADDENDUM 5h; evaluation-session decisions 1 and 2 of 2026-12-07) ------------------------------------------------------------------
HOST5_SIGMA = 5.0  # 05_likelihood_vectors.CSTAR_MAX_SIGMA: host grouping and Stage 5 treat |C*| / sigma_C*(G) > 5 as "not a point source"
HOST5_MIN_N = 100  # PREREG 3.2: bins "with 100 or more sources"; read as: at least 100 in BOTH releases
HOST5_RATIO = (0.5, 2.0)  # PREREG 3.2: DR4 / DR3 share ratio inside [0.5, 2] in every such bin
HOST5_EDGES = tuple(float(x) for x in np.arange(8.0, 21.0001, 0.5))  # G half-magnitude bins as in 3.2 (a bin = 0.5 mag), wider than the sigma fit's 11-20.5 so that the faint end, where sigma is extrapolated, is seen
GATE_ABS_CSTAR = 0.6  # Classifier.axes.physical.HSD_MAX_ABS_CSTAR (Culpan+2022 Table 1): the |C*| cut of the hot-subdwarf evidence
GATE_PAIR_MIN = 30  # PREREG 3.2: fewer matched objects than this: no verdict ("not verified")
GATE_PASS_MARGIN = 0.02  # DR4 pass rate >= DR3 pass rate - 2 percentage points
WD_SUBCLASS = re.compile(r"WD")  # SDSS spectral subclass: WD, CarbonWD, ... (white dwarfs)
HS_SUBCLASS = re.compile(r"^sd[OB]")  # SDSS spectral subclass: sdO, sdB, sdOB (hot subdwarfs; sdM and other cool subdwarfs are not hot subdwarfs)
RUWE_PASS = 0.010  # the 95 % interval of the share difference must lie inside +-1.0 percentage points
RUWE_MIN_POSITIVES = 30

# --- 3.4 / 3.5 ------------------------------------------------------------------------------------------------------------------------------------------------
CRF_MIN_N = 200
CRF_ROUND = 0.05
CRF_FLOOR_K = 1.0
CRF_BIN_DEVIATION = 0.15  # a G bin whose width differs from the total by more than this: "grade dependent"
CRF_G_BINS = ((None, 17.0), (17.0, 18.0), (18.0, 19.0), (19.0, 20.0), (20.0, 21.0))
CRF_G_MAX = 21.0  # PREREG 3.4 'sum w' is the sum for G < 21 [reading R5]
PM_FLOORS = (0.05, 0.1, 0.2, 0.3, 0.5, 1.0)  # mas/yr, added in quadrature to the error multiplied by k
DECISIVE_SIGMA = 10.0  # 05_likelihood_vectors.DECISIVE_MOTION_SIGMA, point-like source
DECISIVE_PLX_NONPOINT = 15.0  # 05_likelihood_vectors.DECISIVE_PARALLAX_NONPOINT_SIGMA, the parallax of a non-point-like source (supplementary report of reading R6)
F4_MARGIN = 0.001  # f4 <= f3 + 0.1 percentage point
F3_MIN_TRIGGERS = 10
RETENTION_MIN = 0.95  # ADDENDUM 3b: decisive triggers of true stars (G < 21) kept relative to the DR3 stored features
PLX_TOTAL_MAX = 0.010
PLX_BIN_MAX = 0.015
PLX_BIN_MIN_N = 5000
PLX_NULL_MAX = 0.015
PLX_D1_DISAGREE = 0.020
NULL_BIAS_SHIFT_DR4 = 0.046

# --- 3.7 ------------------------------------------------------------------------------------------------------------------------------------------------------
BGS_WINDOW = (0.3, 0.9)
BGS_MIN_SHIFT = 0.005
BPRP_MIN_PER_LETTER = 30
BPRP_LETTER_SPREAD = 0.03
LETTERS = "OBAFGKM"

# --- ADDENDUM 5d (incomplete extras of a D2 cone) -------------------------------------------------------------------------------------------------------------
EXTRAS_ROW_LIMIT = 50_000  # = collect_gaia_pair.ANON_ROW_LIMIT, the anonymous TAP cut (a test keeps the two equal); an extra with this many rows may be cut
EXTRAS_SEEN = ("cstar_udf", "nss_two_body_orbit", "b_rows")  # the extras whose state is reported; only the first two have a rule that removes a cone (5d rules 3 and 4)
# ADDENDUM 5c supplement 7 (evaluation session 21:22Z): the D4 table of the value fixing is the table of the FINAL D4 run (the third run, slab 36 with 2,900 rows, 64/64 + pilot 8/8, 84,086 rows),
# read from its stored tarball (validation-data raw_archive/gaia_dr4_criteria/47702620476/d4/d4.tar.gz) whose SHA-256 is pinned here: the table of the earlier resume run (83,985 rows, no slab 36) must not be read by mistake.
D4_FINAL_RUN = 47702620476
D4_FINAL_TARBALL_SHA256 = "33ee75a81dfc5514da4de8ac6c12ff5fbc8a903788b153c0086653aac5036bff"
D4_TABLE_MEMBER = "gaia_dr4_crf4.csv.gz"
D4_STATE_MEMBER = "collection_state.json"
EXTRAS_REPORT_ONLY = ("b_rows",)  # no rule removes a cone for it; the d2 run does not ask for it (workflow: --extras nss_two_body_orbit,cstar_udf), so "no record in any cone" = not requested, not incomplete

READINGS = {
    "R1": "3.1 'R' = the median over regions of rho4/rho3, rho = the region's median S2 (10th-neighbour density of its Gaia sources); the interval is a region-level bootstrap of that median.",
    "R2": "3.2 the cross-validated rms pools every held-out (fold, bin) residual with its 1/se^2 weight; 'fewer parameters': F1 and F2 have 3, F3 has as many as counted bins, ties go to the lower rms.",
    "R3": "3.2 (b) the 3-sigma and 1-sigma shares use the B stars' own G-bin medians of C*, only stars in counted B bins; 'DR3 reference' is an input, computed outside from DR3 Eq. 18 and phot_bp_rp_excess_factor.",
    "R4": "3.3 the share difference is POOLED (all G<=18 sources with a RUWE of all cones, DR4 > 1.158488 minus DR3 > 1.4); the bootstrap resamples cones; not the mean of per-cone differences.",
    "R5": "3.4 'sum w' (PREREG 3.4: the sum for G < 21) = the width of the sample with the classifier's phot_g_mean_mag < 21 (R14) of each proper-motion component, ALL origins; crf_error_scale = mean of the two, rounded to 0.05, not below 1.0.  Objects with G >= 21 and with no G are not in the sample: they are counted and reported, not judged (D4 and D1 the same rule; evaluation-session ruling 2026-12-06T08:39Z).",
    "R6": "3.4 a floor enters the error in quadrature AFTER the factor k: sigma' = sqrt((k sigma)^2 + floor^2); f4/f3 count the significance condition only (parallax or proper motion >= 10 sigma, every object treated as point-like; reliability factors are not applied).  Why: PREREG 3.4 says 'significance condition', both releases get the SAME condition so the pair comparison is fair, and it does not lean on C* / RUWE values that are not yet fixed.  The real classifier (``_decisive_motion``) uses proper motion only for point-like sources, a parallax of 15 sigma for the others, and requires reliability and association >= 0.8, so f can come out LARGER than in the classifier (conservative).  Supplementary report (NOT a ruling, the candidate choice uses the main reading only): per candidate f3, f4 and the retention for (a) proper motion >= 10 sigma only, (b) parallax >= 10 sigma only, (c) parallax >= 15 sigma only (the non-point-like path).",
    "R7": "ADDENDUM 3b: star retention = decisive triggers of the true STARS with G < 21 under the candidate / decisive triggers of the same stars in the DR3 stored features (same significance condition, DR3 zero point), >= 0.95.",
    "R8": "N2 gate zero: the gate passes only where unreliable_astrometry is False; True and null do not pass.",
    "R9": "3.5 the corrected parallax is parallax + GaiaAssumptions('DR4').parallax_shift(tentative_parallax_bias), i.e. - bias where it exists and +0.046 where it is null.",
    "R10": "3.7 delta_G is the median of G(DR4) - G(DR3) over matched objects with G - r (LS r) between 0.3 and 0.9; the object-level 95 % interval is a bootstrap.",
    "R13": "D1 train = the frozen split of ``split_key/frozen_split.py`` (table sdss_ground_truth, looked up by benchmark_id) minus the truth objects inside an evaluation cone (column ``truth_in_evaluation``, when the D1 file has it).  'Spectral quality passed' of PREREG 3.4 holds by construction: ground_truth.csv is built only from SDSS ZWARNING = 0 and sciencePrimary (``truth_quality = ZWARNING_0_SCIENCEPRIMARY``, build_truth_sets.py).  When the D1 file has a ``truth_quality`` column the tool counts the objects with another value (reported, the run is not stopped); without the column this sentence is the record.",
    "R14": "G bins of 3.4 / 3.5 use the classifier's ``phot_g_mean_mag`` (v3.5-shifted, what ``_dr4_finish`` writes), not ``phot_g_mean_mag_archive`` used only for the D4 strata.",
    "R15": "ADDENDUM 5c supplement 7 (evaluation session 21:22Z): D4 = the table of the FINAL D4 run (third run 47702620476, 84,086 rows, slab 36 included), read from the stored d4.tar.gz whose SHA-256 (33ee75a8...) is pinned in ``D4_FINAL_TARBALL_SHA256`` and compared before anything is read; the earlier resume run's table (83,985 rows) is never read; the tarball hash is recorded in the result (``d4_input``) and in run_info.json (inputs).",
    "R12": "ADDENDUM 3b: only objects matched in BOTH releases enter f3, f4 and the retention; the others are dropped, counted and their triggers (STAR G < 21 and the zero-motion classes, DR4-only per candidate, DR3-only at k = 1) are reported separately in ``one_sided`` -- the same treatment for the retention and for f3 / f4 (evaluation-session approval, 2026-12-06T08:21Z). With fewer than 10 DR3 triggers no floor candidate is tried, the other candidates are judged as usual.",
    "R11": "Where the DR3 stored features (VizieR names) and the DR4 features (the collector's names) are paired for 3.4 and 3.7, only columns that have the same name in both are used (pmra, pmra_error, pmdec, pmdec_error, parallax, parallax_error, phot_g_mean_mag, bp_rp).",
}


# ---------------------------------------------------------------------------------------------------------------------------------------------------------------
# bootstrap helpers

def _rng(seed: int = SEED) -> np.random.Generator:
    return np.random.default_rng(seed)


def unit_bootstrap(n_units: int, stat, n_boot: int = BOOT, seed: int = SEED) -> tuple[float, float]:
    """95 % interval of ``stat(indices)`` over ``n_boot`` resamples of ``n_units`` units (regions, cones or objects) drawn with replacement."""
    if n_units == 0:
        return (float("nan"), float("nan"))
    rng = _rng(seed)
    draws = np.empty(n_boot)
    for b in range(n_boot):
        draws[b] = stat(rng.integers(0, n_units, n_units))
    draws = draws[np.isfinite(draws)]
    if len(draws) == 0:
        return (float("nan"), float("nan"))
    return (float(np.percentile(draws, 2.5)), float(np.percentile(draws, 97.5)))


def clopper_pearson(k: int, n: int, alpha: float = 0.05) -> tuple[float, float]:
    from scipy.stats import beta

    if n == 0:
        return (float("nan"), float("nan"))
    lo = 0.0 if k == 0 else float(beta.ppf(alpha / 2, k, n - k + 1))
    hi = 1.0 if k == n else float(beta.ppf(1 - alpha / 2, k + 1, n - k))
    return (lo, hi)


def width_p16_p84(x) -> float:
    """(P84 - P16) / 2 of a sample (the width the pre-registration uses for normalised residuals)."""
    x = np.asarray(x, dtype=float)
    x = x[np.isfinite(x)]
    if len(x) == 0:
        return float("nan")
    p16, p84 = np.percentile(x, [16.0, 84.0])
    return float((p84 - p16) / 2.0)


# ---------------------------------------------------------------------------------------------------------------------------------------------------------------
# 3.1  density reference

def density_population(regions: pd.DataFrame, b_deg, criterion3: set[str] | frozenset = frozenset(), b_min: float = 30.0) -> dict[str, np.ndarray]:
    """The two populations of the pre-registration as boolean masks over ``regions`` (``name``): ``p130`` = centre |b| > 30 deg without the Magellanic names, ``p104`` = p130 without the criterion-3 fields.
    ADDENDUM 5e adds the two report-only sensitivity populations ``p130_no_gc`` and ``p104_no_gc`` (the same without the names that start with ``gc_``); the decision population stays ``p104``."""
    b = np.abs(np.asarray(b_deg, dtype=float))
    name = regions["name"].astype(str).str.lower()
    mag = np.asarray([n.startswith(MAGELLANIC_PREFIXES) for n in name])
    gc = np.asarray([n.startswith(GC_PREFIX) for n in name])
    p130 = (b > b_min) & ~mag
    p104 = p130 & ~regions["name"].isin(criterion3).to_numpy()
    return {"p130": p130, "p104": p104, "p130_no_gc": p130 & ~gc, "p104_no_gc": p104 & ~gc}


def density_ratio(rho3, rho4, n_boot: int = BOOT, seed: int = SEED) -> dict:
    """R = median(rho4 / rho3) over regions, with its region-level bootstrap 95 % interval [reading R1]; regions without both densities are listed, not guessed."""
    r3, r4 = np.asarray(rho3, dtype=float), np.asarray(rho4, dtype=float)
    ok = np.isfinite(r3) & np.isfinite(r4) & (r3 > 0)
    ratio = r4[ok] / r3[ok]
    if len(ratio) == 0:
        return {"n": 0, "R": float("nan"), "ci_lo": float("nan"), "ci_hi": float("nan"), "n_dropped": int((~ok).sum())}
    lo, hi = unit_bootstrap(len(ratio), lambda i: float(np.median(ratio[i])), n_boot, seed)
    return {"n": int(len(ratio)), "R": float(np.median(ratio)), "ci_lo": lo, "ci_hi": hi, "n_dropped": int((~ok).sum())}


def density_value(res: dict, base: float = DENSITY_BASE) -> dict:
    """The value rule: base x R rounded to 100; **keep the base when the 95 % interval of R contains 1.00** (evaluation-session decision)."""
    if not np.isfinite(res["R"]):
        return {"value": None, "rule": "no regions: no value"}
    if res["ci_lo"] <= 1.0 <= res["ci_hi"]:
        return {"value": base, "rule": f"the 95 % interval of R [{res['ci_lo']:.4f}, {res['ci_hi']:.4f}] contains 1.00: the base {base:g} is kept"}
    v = round(base * res["R"] / DENSITY_ROUND) * DENSITY_ROUND
    return {"value": float(v), "rule": f"the 95 % interval of R [{res['ci_lo']:.4f}, {res['ci_hi']:.4f}] excludes 1.00: {base:g} x {res['R']:.4f} rounded to {DENSITY_ROUND:g}"}


def density_report_only(res: dict) -> dict:
    """ADDENDUM 5e: the R of a sensitivity population is REPORTED, never turned into a value: no ``value`` and no ``rule`` key, so that it cannot be mistaken for a decision."""
    one = bool(np.isfinite(res["R"]) and res["ci_lo"] <= 1.0 <= res["ci_hi"])
    return {**res, "report_only": True, "ci_contains_1": one}


def rank_quantile(x, dist) -> float:
    """ADDENDUM 5e: the mid-rank share of ``dist`` below ``x``: (#(dist < x) + 0.5 x #(dist == x)) / n.  Non-finite entries of ``dist`` are ignored; no entries or a non-finite ``x`` give NaN.
    ``x`` may or may not be a member of ``dist`` (a region outside the population is compared with it, not added to it)."""
    d = np.asarray(dist, dtype=float)
    d = d[np.isfinite(d)]
    if len(d) == 0 or not np.isfinite(x):
        return float("nan")
    return float((np.sum(d < x) + 0.5 * np.sum(d == x)) / len(d))


def density_breakdown(rho3, rho4, b_deg) -> dict:
    """R by |b| layer and by DR3-density quartile (report only); the spread of the quartile R above 0.05 is flagged 'density dependent' and the decision is handed to the evaluation session."""
    r3, r4 = np.asarray(rho3, dtype=float), np.asarray(rho4, dtype=float)
    b = np.abs(np.asarray(b_deg, dtype=float))
    ok = np.isfinite(r3) & np.isfinite(r4) & (r3 > 0)
    out: dict = {"by_b": {}, "by_quartile": {}}
    for lo, hi in DENSITY_STRATA_B:
        m = ok & (b > lo) & (b <= hi)
        out["by_b"][f"{lo:g}-{hi:g}"] = {"n": int(m.sum()), "R": float(np.median(r4[m] / r3[m])) if m.any() else float("nan")}
    if ok.sum() >= 4:
        edges = np.percentile(r3[ok], [0, 25, 50, 75, 100])
        q = np.clip(np.searchsorted(edges, r3, side="right") - 1, 0, 3)
        rs = []
        for k in range(4):
            m = ok & (q == k)
            R = float(np.median(r4[m] / r3[m])) if m.any() else float("nan")
            out["by_quartile"][f"Q{k + 1}"] = {"n": int(m.sum()), "R": R, "rho3_range": [float(edges[k]), float(edges[k + 1])]}
            rs.append(R)
        rs = [x for x in rs if np.isfinite(x)]
        out["quartile_spread"] = float(max(rs) - min(rs)) if rs else float("nan")
        out["density_dependent"] = bool(rs and (max(rs) - min(rs)) > DENSITY_QUARTILE_SPREAD)
    else:
        out["quartile_spread"], out["density_dependent"] = float("nan"), False
    return out


def density_control(s1_today, s1_stored) -> dict:
    """Same-day DR3 S1 against the stored 2026-10-24 S1, region by region: a median ratio more than 2 % from 1 means the archive's DR3 itself changed and R carries a caveat."""
    a, b = np.asarray(s1_today, dtype=float), np.asarray(s1_stored, dtype=float)
    ok = np.isfinite(a) & np.isfinite(b) & (b > 0)
    if not ok.any():
        return {"n": 0, "median_ratio": float("nan"), "caveat": True}
    m = float(np.median(a[ok] / b[ok]))
    return {"n": int(ok.sum()), "median_ratio": m, "caveat": bool(abs(m - 1.0) > DENSITY_CONTROL_TOL)}


def local_density_s2(ra, dec, g) -> float:
    """S2 of one region: the median over its Gaia sources (a G magnitude is required) of the classifier's own 10th-neighbour density (``qso_options.local_density``)."""
    import qso_options as Q

    df = pd.DataFrame({"ra": ra, "dec": dec, "gaia_dr3__phot_g_mean_mag": g})
    rho = Q.local_density(df)
    return float(np.nanmedian(rho)) if np.isfinite(rho).any() else float("nan")


# ---------------------------------------------------------------------------------------------------------------------------------------------------------------
# 3.2  sigma_C*(G)

def _nnls_ab(basis: np.ndarray, y: np.ndarray, w: np.ndarray) -> tuple[float, float, float]:
    from scipy.optimize import nnls

    A = np.column_stack([np.ones(len(y)), basis]) * w[:, None]
    (a, b), res = nnls(A, y * w)
    return float(a), float(b), float(res**2)


def fit_shape(bins: pd.DataFrame, shape: str) -> dict | None:
    """Fit one candidate shape to the counted bins (weights 1/se).  Returns a dict with ``predict`` (a callable of G) and the parameters, or None when it cannot be fitted."""
    t = bins[bins.counted]
    if len(t) < 3:
        return None
    g, y, se = t.g_median.to_numpy(float), t.sigma.to_numpy(float), t.se.to_numpy(float)
    w = 1.0 / se
    if shape == "F1":
        best = None
        for c in F1_EXPONENTS:
            a, b, sse = _nnls_ab(g**c, y, w)
            if best is None or sse < best[0]:
                best = (sse, a, b, float(c))
        _, a, b, c = best
        return {"shape": "F1", "params": {"a": a, "b": b, "c": c}, "n_params": 3, "predict": lambda x, a=a, b=b, c=c: a + b * np.asarray(x, dtype=float) ** c}
    if shape == "F2":
        best = None
        for c in F2_RATES:
            a, b, sse = _nnls_ab(np.exp(c * (g - 15.0)), y, w)
            if best is None or sse < best[0]:
                best = (sse, a, b, float(c))
        _, a, b, c = best
        return {"shape": "F2", "params": {"a": a, "b": b, "c": c}, "n_params": 3, "predict": lambda x, a=a, b=b, c=c: a + b * np.exp(c * (np.asarray(x, dtype=float) - 15.0))}
    if shape == "F3":
        order = np.argsort(g)
        gx, ly = g[order], np.log(y[order])
        # outside the G range of the fit the end values are held (evaluation-session decision)
        return {"shape": "F3", "params": {"g": gx.tolist(), "sigma": np.exp(ly).tolist()}, "n_params": int(len(gx)),
                "predict": lambda x, gx=gx, ly=ly: np.exp(np.interp(np.asarray(x, dtype=float), gx, ly))}
    raise ValueError(shape)


def weighted_rms(bins: pd.DataFrame, predict) -> tuple[float, int]:
    """Weighted rms (weights 1/se^2) of sigma_bin / sigma_fit - 1 over the counted bins, and the number of bins."""
    t = bins[bins.counted]
    if len(t) == 0:
        return float("nan"), 0
    pred = np.asarray(predict(t.g_median.to_numpy(float)), dtype=float)
    rel = t.sigma.to_numpy(float) / pred - 1.0
    w = 1.0 / t.se.to_numpy(float) ** 2
    return float(np.sqrt(np.average(rel**2, weights=w))), int(len(t))


def cone_folds(names, k: int = CV_FOLDS) -> dict[str, int]:
    """Fold of every cone by the SHA-256 order of its name (row order and values play no part), cones dealt round-robin."""
    order = sorted(names, key=lambda n: hashlib.sha256(str(n).encode()).hexdigest())
    return {n: i % k for i, n in enumerate(order)}


def cv_select(cones: dict[str, pd.DataFrame], k: int = CV_FOLDS) -> dict:
    """Shape selection on D2-A: cone-level K-fold cross-validation of the weighted rms of sigma_bin / sigma_fit - 1 [reading R2].

    ``cones`` maps a cone name to its isolated clean stars (columns G, cstar; ``decide_dr4_gaia.scatter_sample``).  Held-out residuals of every fold are pooled with their weights."""
    names = list(cones)
    fold = cone_folds(names, k)
    rows = []
    for shape in SHAPES:
        num = den = 0.0
        n_res = 0
        for f in range(k):
            tr = [cones[n] for n in names if fold[n] != f]
            te = [cones[n] for n in names if fold[n] == f]
            if not tr or not te:
                continue
            fit = fit_shape(DG.scatter_bins(pd.concat(tr, ignore_index=True)), shape)
            if fit is None:
                continue
            tb = DG.scatter_bins(pd.concat(te, ignore_index=True))
            t = tb[tb.counted]
            if len(t) == 0:
                continue
            rel = t.sigma.to_numpy(float) / np.asarray(fit["predict"](t.g_median.to_numpy(float)), dtype=float) - 1.0
            w = 1.0 / t.se.to_numpy(float) ** 2
            num += float(np.sum(w * rel**2))
            den += float(np.sum(w))
            n_res += len(t)
        full = fit_shape(DG.scatter_bins(pd.concat(list(cones.values()), ignore_index=True)), shape)
        rows.append({"shape": shape, "cv_rms": float(math.sqrt(num / den)) if den > 0 else float("nan"), "n_heldout_bins": n_res,
                     "n_params": full["n_params"] if full else None})
    table = pd.DataFrame(rows)
    ok = table[np.isfinite(table.cv_rms)]
    if ok.empty:
        return {"table": table, "chosen": None, "reason": "no shape could be cross-validated"}
    best = float(ok.cv_rms.min())
    near = ok[ok.cv_rms < best + CV_TIE]
    chosen = near.sort_values(["n_params", "cv_rms"]).iloc[0]
    return {"table": table, "chosen": str(chosen["shape"]), "best_cv_rms": best,
            "reason": f"best cross-validated rms {best:.4f}; candidates within {CV_TIE} of it: {', '.join(near['shape'])}; fewest parameters then lowest rms: {chosen['shape']}"}


def _deviations(stars: pd.DataFrame, bins: pd.DataFrame, predict) -> tuple[np.ndarray, np.ndarray]:
    """(C* minus the median of its own G bin, sigma_fit(G)) of the stars that sit in the COUNTED bins of ``bins`` (a ``DG.scatter_bins`` table, which need not be built from ``stars``); empty arrays when none does."""
    edges = np.asarray(DG.SCATTER_BIN_EDGES)
    counted = np.zeros(len(edges) - 1, dtype=bool)
    med = np.full(len(edges) - 1, np.nan)
    for i, r in bins.iterrows():
        counted[i], med[i] = bool(r.counted), r.cstar_median
    idx = np.digitize(stars["G"].to_numpy(float), edges) - 1
    use = (idx >= 0) & (idx < len(edges) - 1)
    use[use] = counted[idx[use]]
    if not use.any():
        return np.empty(0), np.empty(0)
    g, c = stars["G"].to_numpy(float)[use], stars["cstar"].to_numpy(float)[use]
    return c - med[idx[use]], np.asarray(predict(g), dtype=float)


def share_within(stars: pd.DataFrame, predict) -> dict:
    """Shares of stars with |C* - median of its own G bin| < 1 and < 3 sigma_fit(G) [reading R3]; only stars in counted bins of ``stars`` itself."""
    d, sig = _deviations(stars, DG.scatter_bins(stars), predict)
    if not len(d):
        return {"n": 0, "share_1sigma": float("nan"), "share_3sigma": float("nan")}
    dev = np.abs(d)
    return {"n": int(len(d)), "share_1sigma": float(np.mean(dev < sig)), "share_3sigma": float(np.mean(dev < 3 * sig))}


def abs_b_of_stratum(stratum: str) -> int | None:
    """|b| in degrees of a D2 stratum label (``criteria_samples.stratum``: ``bm05`` = b = -5, ``bp45`` = b = +45); None for any other label."""
    m = re.fullmatch(r"b[mp](\d+)", str(stratum))
    return int(m.group(1)) if m else None


def b_layer_residuals(cone_stars: dict[str, pd.DataFrame], layer_of: dict[str, str], bins_all: pd.DataFrame, predict) -> dict[str, dict]:
    """ADDENDUM 5f (a), report only: the normalised residual z = (C* - median of its G bin in ALL B stars) / sigma_fit(G) of the B stars of each layer.

    ``cone_stars``: cone -> its ``DG.scatter_sample`` stars; ``layer_of``: cone -> layer label; ``bins_all``: the ``DG.scatter_bins`` of all B stars (the bins of the adoption, so a layer's offset from the B-wide median
    shows up in ``median_z`` instead of being absorbed by a median of its own).  Per layer: cones, stars in counted bins, the median of z, its half 16-84 range, the 1 and 3 sigma shares (the pooled shares of the
    adoption are the star-weighted mean of these)."""
    out: dict[str, dict] = {}
    for layer in sorted(set(layer_of.values())):
        names = [n for n in cone_stars if layer_of.get(n) == layer]
        stars = pd.concat([cone_stars[n] for n in names], ignore_index=True) if names else pd.DataFrame(columns=["G", "cstar"])
        d, sig = _deviations(stars, bins_all, predict)
        z = d / sig if len(d) else d
        out[layer] = {"n_cones": len(names), "n_stars": int(len(z)),
                      "median_z": float(np.median(z)) if len(z) else float("nan"),
                      "halfwidth_z": float((np.percentile(z, 84) - np.percentile(z, 16)) / 2.0) if len(z) else float("nan"),
                      "share_1sigma": float(np.mean(np.abs(d) < sig)) if len(z) else float("nan"),
                      "share_3sigma": float(np.mean(np.abs(d) < 3 * sig)) if len(z) else float("nan")}
    return out


def sigma_b_by_layer(cone_stars: dict[str, pd.DataFrame], strata: dict[str, str], bins_all: pd.DataFrame, fit: dict, dr3_frames: dict[str, pd.DataFrame], cone_rows: dict[str, float | None]) -> dict:
    """ADDENDUM 5f (a): the D2-B validation of sigma_C* by |b| layer and by stratum, and the adoption rule recomputed without the densest |b| layer (report only; the adoption of 3.2 is the one in ``adoption``).

    The densest |b| layer is the one whose B cones hold the most DR4 base rows by the state records (``cone_rows``, a count, no star value); a cone without a row count counts 0 and is listed.
    ``dr3_frames``: the DR3 base frames of the same B cones, for the DR3 reference share of the reduced B."""
    layer_of = {n: f"|b|={abs_b_of_stratum(strata.get(n, ''))}" if abs_b_of_stratum(strata.get(n, "")) is not None else "unknown" for n in cone_stars}
    stratum_of = {n: str(strata.get(n, "unknown")) for n in cone_stars}
    rows_by_layer: dict[str, float] = {}
    for n, layer in layer_of.items():
        rows_by_layer[layer] = rows_by_layer.get(layer, 0.0) + float(cone_rows.get(n) or 0.0)
    known = {k: v for k, v in rows_by_layer.items() if k != "unknown"}
    densest = max(sorted(known), key=lambda k: known[k]) if known else None
    out: dict = {"report_only": True, "layers": b_layer_residuals(cone_stars, layer_of, bins_all, fit["predict"]), "strata": b_layer_residuals(cone_stars, stratum_of, bins_all, fit["predict"]),
                 "dr4_base_rows_by_layer": rows_by_layer, "densest_layer": densest, "cones_without_row_count": sorted(n for n in cone_stars if cone_rows.get(n) is None), "cones_unknown_layer": sorted(n for n, l in layer_of.items() if l == "unknown")}
    if densest is not None:
        keep = [n for n in cone_stars if layer_of[n] != densest]
        if keep:
            stars_k = pd.concat([cone_stars[n] for n in keep], ignore_index=True)
            ref = dr3_reference_share([dr3_frames[n] for n in keep if n in dr3_frames])
            out["without_densest_layer"] = {"removed_layer": densest, "n_cones": len(keep), "dr3_reference": ref, "adoption": adopt_sigma(fit, stars_k, ref["share_3sigma"])}
        else:
            out["without_densest_layer"] = {"removed_layer": densest, "n_cones": 0, "adoption": None}
    return out


def dr3_reference_share(frames: list[pd.DataFrame]) -> dict:
    """The DR3 3-sigma share of the same cones: C* = phot_bp_rp_excess_factor - f(BP-RP) (Riello+2021 Eq. 6 / Table 2), sigma = Eq. 18 (``GaiaAssumptions('DR3')``), same star selection as DR4.

    Each frame: ra, dec, phot_g_mean_mag, ruwe, astrometry_origin, phot_bp_rp_excess_factor, bp_rp."""
    import gaia_assumptions as GA

    ga = GA.for_release("DR3")
    cones = []
    for df in frames:
        bprp = pd.to_numeric(df["bp_rp"], errors="coerce").to_numpy(float)
        exc = pd.to_numeric(df["phot_bp_rp_excess_factor"], errors="coerce").to_numpy(float)
        f = np.full(len(df), np.nan)
        ok = np.isfinite(bprp)
        f[ok] = [ga.cstar_correction(x) for x in bprp[ok]]
        cones.append(df.assign(cstar_udf_dr4arg=exc - f))
    stars = DG.scatter_sample(cones)
    return {**share_within(stars, lambda g: ga.cstar_scatter(np.asarray(g, dtype=float))), "n_stars": int(len(stars))}


def adopt_sigma(fit: dict, stars_b: pd.DataFrame, dr3_reference: float) -> dict:
    """Adoption on D2-B only, nothing refitted: (a) the A2.3 rule on B's bins, (b) the 3-sigma share >= DR3 reference - 0.01 and <= 0.999, the 1-sigma share in [0.62, 0.74] [reading R3].

    ``dr3_reference`` is the 3-sigma share of the same B cones under DR3 Eq. 18 (``dr3_reference_share``); it goes into the report."""
    bins = DG.scatter_bins(stars_b)
    t = bins[bins.counted]
    rms, n = weighted_rms(bins, fit["predict"])
    a_ok = bool(n >= ADOPT_MIN_BINS and len(t) and t.g_median.min() < DG.SCATTER_BRIGHT_BELOW and t.g_median.max() >= DG.SCATTER_FAINT_FROM and rms <= ADOPT_RMS)
    out = {"n_bins": n, "weighted_rms": rms, "a_ok": a_ok, "dr3_reference_3sigma": dr3_reference}
    if len(t) == 0:
        return {**out, "b_ok": False, "adopted": False, "reason": "no counted bin in B"}
    sh = share_within(stars_b, fit["predict"])
    s3, s1 = sh["share_3sigma"], sh["share_1sigma"]
    b_ok = bool((s3 >= dr3_reference - ADOPT_3SIGMA_MARGIN) and (s3 <= ADOPT_3SIGMA_MAX) and (ADOPT_1SIGMA[0] <= s1 <= ADOPT_1SIGMA[1]))
    out.update({"share_3sigma": s3, "share_1sigma": s1, "b_ok": b_ok, "n_stars": sh["n"]})
    out["adopted"] = bool(a_ok and b_ok)
    out["reason"] = ("adopted: A2.3 rule and the 3-sigma / 1-sigma shares both pass" if out["adopted"]
                     else "not adopted, DR4 C* stays off (path c): " + "; ".join(x for x, ok in (("A2.3 rule fails", a_ok), ("share rule fails", b_ok)) if not ok))
    return out


# ---------------------------------------------------------------------------------------------------------------------------------------------------------------
# 3.3  RUWE (b) on all D2 cones

def ruwe_share_difference(cones: list[tuple[pd.DataFrame, pd.DataFrame]], n_boot: int = BOOT, seed: int = SEED) -> dict:
    """Pooled share of G <= 18 sources with a DR4 RUWE above 1.158488 minus the pooled share with a DR3 RUWE above 1.4, the cones resampled in the bootstrap [reading R4].

    ``cones`` = [(dr3 frame, dr4 frame)] of the same cones and day.  Pass when the 95 % interval lies inside +-1.0 percentage points."""
    n3, k3, n4, k4 = [], [], [], []
    rows_in = {"dr3": 0, "dr4": 0}
    by_mask = {"dr3": 0, "dr4": 0}  # the rows the masks keep, counted apart from the frames bright() returns (ADDENDUM 5g: a filter that keeps nothing must stay empty)
    for d3, d4 in cones:
        b3, b4 = DG.bright(d3), DG.bright(d4)
        c3, c4 = DG.bright_counts(d3), DG.bright_counts(d4)
        rows_in["dr3"] += c3["n_rows"]
        rows_in["dr4"] += c4["n_rows"]
        by_mask["dr3"] += c3["n_kept"]
        by_mask["dr4"] += c4["n_kept"]
        n3.append(len(b3)), k3.append(int((b3["ruwe"] > RUWE_DR3).sum()))
        n4.append(len(b4)), k4.append(int((b4["ruwe"] > RUWE_B).sum()))
    n3, k3, n4, k4 = (np.asarray(x, dtype=float) for x in (n3, k3, n4, k4))

    def stat(i):
        a, b = n4[i].sum(), n3[i].sum()
        return float(k4[i].sum() / a - k3[i].sum() / b) if a > 0 and b > 0 else float("nan")

    diff = stat(np.arange(len(n3)))
    lo, hi = unit_bootstrap(len(n3), stat, n_boot, seed)
    return {"n_cones": int(len(n3)), "share_dr4": float(k4.sum() / n4.sum()) if n4.sum() else float("nan"), "share_dr3": float(k3.sum() / n3.sum()) if n3.sum() else float("nan"),
            "difference": diff, "ci_lo": lo, "ci_hi": hi, "passes": bool(lo >= -RUWE_PASS and hi <= RUWE_PASS),
            "filter_rows": {"dr3_rows_in": rows_in["dr3"], "dr3_kept_by_filter": int(n3.sum()), "dr3_kept_by_mask": by_mask["dr3"],
                            "dr4_rows_in": rows_in["dr4"], "dr4_kept_by_filter": int(n4.sum()), "dr4_kept_by_mask": by_mask["dr4"],
                            "n_cones_without_a_kept_row": {"dr3": int((n3 == 0).sum()), "dr4": int((n4 == 0).sum())}}}


def ruwe_by_group(cones: list[tuple[pd.DataFrame, pd.DataFrame]], groups: list[str]) -> pd.DataFrame:
    """The same difference per group of cones (A/B, |b| layers); report only, no bootstrap."""
    rows = []
    for g in sorted(set(groups)):
        sub = [c for c, gg in zip(cones, groups) if gg == g]
        r = ruwe_share_difference(sub, n_boot=1)
        rows.append({"group": g, "n_cones": r["n_cones"], "difference": r["difference"], "share_dr4": r["share_dr4"], "share_dr3": r["share_dr3"]})
    return pd.DataFrame(rows)


def ruwe_nss_positives(dr4: pd.DataFrame) -> dict:
    """Report: NSS astrometric-solution sources (G <= 18) whose RUWE exceeds the threshold; fewer than 30 positives with a RUWE: 'insufficient sample'."""
    nss = DG.flag_d(dr4)
    sub = dr4[nss]
    b = DG.bright(sub)
    n = int(len(b))
    c = DG.bright_counts(sub)
    return {"n_positives_with_ruwe": n, "share_above": float((b["ruwe"] > RUWE_B).mean()) if n else float("nan"), "insufficient": bool(n < RUWE_MIN_POSITIVES),
            "filter_rows": {"nss_origin_rows_in": c["n_rows"], "with_g_le_18": c["n_g_le_max"], "kept_by_filter": n, "kept_by_mask": c["n_kept"]}}


# ---------------------------------------------------------------------------------------------------------------------------------------------------------------
# 3.4 / 3.5  crf_error_scale, decisive-motion false triggers, parallax zero point

def g_bin_labels(g) -> np.ndarray:
    g = np.asarray(g, dtype=float)
    out = np.full(len(g), "", dtype=object)
    for lo, hi in CRF_G_BINS:
        m = np.isfinite(g) & (g < hi) & (True if lo is None else g >= lo)
        out[m] = f"<{hi:g}" if lo is None else f"{lo:g}-{hi:g}"
    return out


def crf_error_scale(df: pd.DataFrame) -> dict:
    """crf_error_scale of the pre-registration: the widths of pmra/pmra_error and pmdec/pmdec_error of the objects with G < 21, their mean rounded to 0.05, not below 1.0 [reading R5]; the minimum sample is 200.

    G is the classifier's ``phot_g_mean_mag`` (reading R14), every origin is kept.  The objects with G >= 21 and those without G are counted (``n_g_ge_21``, ``n_g_missing``), not used.
    A G bin whose width differs from the total by more than 0.15 turns the value into 'grade dependent' (the decision goes to the evaluation session); a bin under 200 objects is reported, not judged."""
    x = df["pmra"].to_numpy(float) / df["pmra_error"].to_numpy(float)
    y = df["pmdec"].to_numpy(float) / df["pmdec_error"].to_numpy(float)
    g = pd.to_numeric(df["phot_g_mean_mag"], errors="coerce").to_numpy(float) if "phot_g_mean_mag" in df else np.full(len(df), np.nan)
    finite = np.isfinite(x) & np.isfinite(y)
    ok = finite & np.isfinite(g) & (g < CRF_G_MAX)
    n = int(ok.sum())
    out: dict = {"n": n, "n_rows": int(len(df)), "n_pm_not_finite": int((~finite).sum()), "n_g_ge_21": int((finite & np.isfinite(g) & (g >= CRF_G_MAX)).sum()),
                 "n_g_missing": int((finite & ~np.isfinite(g)).sum()), "w_pmra": width_p16_p84(x[ok]), "w_pmdec": width_p16_p84(y[ok]), "bins": {}}
    if n < CRF_MIN_N:
        return {**out, "value": None, "grade_dependent": False, "reason": f"{n} objects with G < 21 (< {CRF_MIN_N}): no value"}
    mean_w = 0.5 * (out["w_pmra"] + out["w_pmdec"])
    out["mean_width"] = mean_w
    out["value"] = float(max(CRF_FLOOR_K, round(round(mean_w / CRF_ROUND) * CRF_ROUND, 2)))
    lab = g_bin_labels(g)
    dep = False
    for _, name in [(lo, f"<{hi:g}" if lo is None else f"{lo:g}-{hi:g}") for lo, hi in CRF_G_BINS]:
        m = ok & (lab == name)
        nb = int(m.sum())
        wb = 0.5 * (width_p16_p84(x[m]) + width_p16_p84(y[m])) if nb else float("nan")
        judged = nb >= CRF_MIN_N
        out["bins"][name] = {"n": nb, "w": wb, "judged": judged, "deviation": wb - mean_w if judged else float("nan")}
        dep = dep or (judged and abs(wb - mean_w) > CRF_BIN_DEVIATION)
    out["grade_dependent"] = bool(dep)
    out["reason"] = ("grade dependent: a G bin differs from the total width by more than 0.15; no single value, the decision goes to the evaluation session" if dep
                     else f"mean width {mean_w:.3f} -> {out['value']:.2f}")
    return out


def pm_significance(df: pd.DataFrame, scale: float = 1.0, floor: float = 0.0) -> np.ndarray:
    """Total proper-motion significance sqrt((pmra/s_a)^2 + (pmdec/s_d)^2) with s = sqrt((k sigma)^2 + floor^2) [reading R6]."""
    sa = np.sqrt((scale * df["pmra_error"].to_numpy(float)) ** 2 + floor**2)
    sd = np.sqrt((scale * df["pmdec_error"].to_numpy(float)) ** 2 + floor**2)
    return np.sqrt((df["pmra"].to_numpy(float) / sa) ** 2 + (df["pmdec"].to_numpy(float) / sd) ** 2)


def parallax_significance(df: pd.DataFrame, shift) -> np.ndarray:
    """max(parallax + shift, 0) / parallax_error: only a positive parallax is evidence of distance (the classifier's AST-GAL-001 rule)."""
    return np.maximum(df["parallax"].to_numpy(float) + shift, 0.0) / df["parallax_error"].to_numpy(float)


def decisive(df: pd.DataFrame, scale: float = 1.0, floor: float = 0.0, shift=0.0, gate=None, use=("pm", "plx"), plx_sigma: float = DECISIVE_SIGMA) -> np.ndarray:
    """The significance condition of ``_decisive_motion`` for a point-like source: proper motion or parallax >= 10 sigma [reading R6]; ``gate`` (bool array) = candidate 0 of N2 [reading R8].

    ``use`` / ``plx_sigma`` only serve the supplementary report of reading R6 (proper motion only, parallax only, parallax at 15 sigma); the default is the main reading."""
    with np.errstate(invalid="ignore", divide="ignore"):
        hit = np.zeros(len(df), dtype=bool)
        if "pm" in use:
            hit |= pm_significance(df, scale, floor) >= DECISIVE_SIGMA
        if "plx" in use:
            hit |= parallax_significance(df, shift) >= plx_sigma
    if gate is not None:
        hit &= np.asarray(gate, dtype=bool)
    return hit


def gate_zero(df: pd.DataFrame) -> np.ndarray:
    """N2 candidate 0: True only where ``unreliable_astrometry`` is False [reading R8]."""
    if "unreliable_astrometry" not in df:
        return np.ones(len(df), dtype=bool)
    s = df["unreliable_astrometry"]
    return (s.astype(str).str.strip().str.lower().isin({"false", "f", "0", "0.0"})).to_numpy(bool)


def _c8_masks(dr4: pd.DataFrame, truth_class, shift4):
    """The zero-motion objects (true GALAXY and QSO), the true stars with G < 21, the per-object DR4 zero-point shift and the gate of N2 candidate 0."""
    tc = np.asarray(truth_class)
    nz = np.isin(tc, ["GALAXY", "QSO"])
    g = pd.to_numeric(dr4["phot_g_mean_mag"], errors="coerce").to_numpy(float) if "phot_g_mean_mag" in dr4 else np.zeros(len(dr4))
    star = (tc == "STAR") & (g < 21.0)
    sh4 = np.asarray(shift4, dtype=float) if not np.isscalar(shift4) else np.full(len(dr4), float(shift4))
    return nz, star, sh4, gate_zero(dr4)


def choose_c8(dr4: pd.DataFrame, dr3: pd.DataFrame, truth_class, k: float, shift4=0.0, shift3: float = 0.017) -> dict:
    """The candidate order of C8 (PREREG 3.4 + ADDENDUM 3 N2 as fixed by ADDENDUM 3b): the first candidate that meets BOTH conditions wins.

    Order: 0 (gate) -> 0+1 (gate + k) -> 0+1+floor (grid, small first) -> 1 (k) -> 1+floor (grid, small first).  Conditions: f4 <= f3 + 0.1 pp, and star retention >= 0.95.
    ``dr4`` / ``dr3``: the SAME objects, rows aligned, matched in both releases (the caller drops the others and reports them) [reading R12]; ``truth_class``: GALAXY / QSO / STAR.
    f = share of the true GALAXY and QSO (their proper motion and parallax are zero) that the significance condition [reading R6] would call decisive.
    Retention [reading R7] = decisive triggers of the true STARS with G < 21 under the candidate / decisive triggers of the same stars in the DR3 stored features (``shift3`` = the DR3 zero point).
    Fewer than 10 DR3 triggers among the zero-motion objects: the exact interval is reported and the floor candidates are not tried (PREREG 3.4: the floor stays 0).
    Every candidate is evaluated and listed (the 'no candidate' report needs the whole (f4, retention) table); ``chosen`` is the first that meets both."""
    nz, star, sh4, gate = _c8_masks(dr4, truth_class, shift4)
    h3 = decisive(dr3[nz], 1.0, 0.0, shift3)
    f3, n3 = float(h3.mean()) if nz.any() else float("nan"), int(h3.sum())
    star3 = int(decisive(dr3[star], 1.0, 0.0, shift3).sum())

    def row(name, scale, floor, use_gate):
        h = decisive(dr4[nz], scale, floor, sh4[nz], gate[nz] if use_gate else None)
        hs = decisive(dr4[star], scale, floor, sh4[star], gate[star] if use_gate else None)
        f4 = float(h.mean()) if nz.any() else float("nan")
        ret = float(hs.sum() / star3) if star3 else float("nan")
        m_f4, m_ret = bool(f4 <= f3 + F4_MARGIN), bool(np.isfinite(ret) and ret >= RETENTION_MIN)
        return {"candidate": name, "k": scale, "floor": floor, "gate0": use_gate, "f4": f4, "n_trigger": int(h.sum()), "n_zero_motion": int(nz.sum()), "star_triggers": int(hs.sum()),
                "star_triggers_dr3": star3, "retention": ret, "meets_f4": m_f4, "meets_retention": m_ret, "meets_both": m_f4 and m_ret}

    few = n3 < F3_MIN_TRIGGERS
    rows = [row("0: gate", 1.0, 0.0, True), row("0+1: gate + k", k, 0.0, True)]
    if not few:
        rows += [row(f"0+1+floor {fl:g}: gate + k + floor", k, fl, True) for fl in PM_FLOORS]
    rows.append(row("1: k", k, 0.0, False))
    if not few:
        rows += [row(f"1+floor {fl:g}: k + floor", k, fl, False) for fl in PM_FLOORS]
    table = pd.DataFrame(rows)
    ok = table[table.meets_both]
    chosen = ok.iloc[0] if len(ok) else None
    out = {"table": table, "f3": f3, "n_f3_triggers": n3, "n_dr3_star_triggers": star3, "chosen": str(chosen["candidate"]) if chosen is not None else None,
           "floor": float(chosen["floor"]) if chosen is not None else None,
           "reason": (f"first candidate meeting f4 <= f3 + 0.1 pp and retention >= {RETENTION_MIN}: {chosen['candidate']}" if chosen is not None
                      else "no candidate meets both conditions: the (f4, retention) table is the report; the decision is the evaluation session's and the user's")}
    if few:
        out["f3_exact_interval"] = list(clopper_pearson(n3, int(nz.sum())))
        out["note"] = f"only {n3} DR3 triggers (< {F3_MIN_TRIGGERS}): the exact interval is reported and no floor candidate is tried"
    return out


# the three readings of the supplementary report of reading R6: name -> (parts of the condition, parallax threshold)
R6_SUPPLEMENT = {"a_pm_10": (("pm",), DECISIVE_SIGMA), "b_plx_10": (("plx",), DECISIVE_SIGMA), "c_plx_15": (("plx",), DECISIVE_PLX_NONPOINT)}


def c8_supplement(dr4: pd.DataFrame, dr3: pd.DataFrame, truth_class, table: pd.DataFrame, shift4=0.0, shift3: float = 0.017) -> pd.DataFrame:
    """Supplementary report of reading R6, NOT a ruling: for every candidate of ``choose_c8()['table']`` and each of (a) proper motion >= 10 sigma only, (b) parallax >= 10 sigma only,
    (c) parallax >= 15 sigma only (the classifier's path for a non-point-like source) the f3, f4 and the star retention, with the same objects and the same candidate parameters.
    No ``meets_*`` column: the candidate choice stays with the main reading (proper motion or parallax >= 10 sigma, every object point-like)."""
    nz, star, sh4, gate = _c8_masks(dr4, truth_class, shift4)
    rows = []
    for var, (use, plx_sigma) in R6_SUPPLEMENT.items():
        h3 = decisive(dr3[nz], 1.0, 0.0, shift3, None, use, plx_sigma)
        f3, n3 = (float(h3.mean()) if nz.any() else float("nan")), int(h3.sum())
        star3 = int(decisive(dr3[star], 1.0, 0.0, shift3, None, use, plx_sigma).sum())
        for c in table.itertuples():
            h = decisive(dr4[nz], c.k, c.floor, sh4[nz], gate[nz] if c.gate0 else None, use, plx_sigma)
            hs = decisive(dr4[star], c.k, c.floor, sh4[star], gate[star] if c.gate0 else None, use, plx_sigma)
            rows.append({"variant": var, "candidate": c.candidate, "k": c.k, "floor": c.floor, "gate0": bool(c.gate0), "f3": f3, "n_f3_triggers": n3, "f4": float(h.mean()) if nz.any() else float("nan"),
                         "n_trigger": int(h.sum()), "star_triggers": int(hs.sum()), "star_triggers_dr3": star3, "retention": float(hs.sum() / star3) if star3 else float("nan")})
    return pd.DataFrame(rows)


def one_sided_triggers(table: pd.DataFrame, dr4_only: pd.DataFrame, dr3_only: pd.DataFrame, truth_dr4, truth_dr3, shift4_only=0.0, shift3: float = 0.017) -> dict:
    """The objects that were matched in ONE release only (evaluation-session approval of reading R12): they are not in f3, f4 or the retention, so their triggers are reported here, by class.

    ``table``: ``choose_c8()["table"]`` (every candidate is applied to the DR4-only objects); ``dr4_only`` / ``dr3_only``: the objects matched in DR4 only / DR3 only, ``truth_dr4`` / ``truth_dr3``:
    their classes.  Per class group: STAR (G < 21) and zero motion (GALAXY and QSO), the number of objects and of decisive triggers.  The DR3-only triggers use the DR3 stored features
    (k = 1, floor 0, no gate), so they do not depend on the candidate."""
    def counts(df, tc, scale, floor, shift, gate):
        tc = np.asarray(tc)
        g = pd.to_numeric(df["phot_g_mean_mag"], errors="coerce").to_numpy(float) if "phot_g_mean_mag" in df else np.zeros(len(df))
        hit = decisive(df, scale, floor, shift, gate_zero(df) if gate else None)
        star, zero = (tc == "STAR") & (g < 21.0), np.isin(tc, ["GALAXY", "QSO"])
        return {"star_n": int(star.sum()), "star_triggers": int(hit[star].sum()), "zero_motion_n": int(zero.sum()), "zero_motion_triggers": int(hit[zero].sum())}

    sh4 = np.asarray(shift4_only, dtype=float) if not np.isscalar(shift4_only) else np.full(len(dr4_only), float(shift4_only))
    rows = [{"candidate": c.candidate, **counts(dr4_only, truth_dr4, c.k, c.floor, sh4, bool(c.gate0))} for c in table.itertuples()]
    return {"dr4_only_by_candidate": pd.DataFrame(rows), "dr3_only": counts(dr3_only, truth_dr3, 1.0, 0.0, shift3, False), "n_dr4_only": int(len(dr4_only)), "n_dr3_only": int(len(dr3_only))}


def parallax_zero_point(df: pd.DataFrame, n_boot: int = BOOT, seed: int = SEED) -> dict:
    """3.5 on quasars: the inverse-variance weighted mean of the corrected parallax with its error, in total, per G bin and for the objects without ``tentative_parallax_bias`` [reading R9].

    Pass (D4 only): |total mean| <= 0.010 mas, every bin with >= 5,000 objects <= 0.015 mas, the null-bias group (after +0.046) <= 0.015 mas.  A failure is reported, no new zero point is set."""
    import gaia_assumptions as GA

    bias = df["tentative_parallax_bias"].to_numpy(float) if "tentative_parallax_bias" in df else np.full(len(df), np.nan)
    shift = GA.for_release("DR4").parallax_shift(bias)
    corr = df["parallax"].to_numpy(float) + shift
    err = df["parallax_error"].to_numpy(float)
    ok = np.isfinite(corr) & np.isfinite(err) & (err > 0)

    def wmean(m):
        if not m.any():
            return float("nan"), float("nan"), 0
        w = 1.0 / err[m] ** 2
        return float(np.sum(w * corr[m]) / w.sum()), float(1.0 / math.sqrt(w.sum())), int(m.sum())

    mean, e, n = wmean(ok)
    lab = g_bin_labels(df["phot_g_mean_mag"].to_numpy(float))
    bins = {}
    for lo, hi in CRF_G_BINS:
        name = f"<{hi:g}" if lo is None else f"{lo:g}-{hi:g}"
        m_, e_, n_ = wmean(ok & (lab == name))
        bins[name] = {"mean": m_, "error": e_, "n": n_, "judged": bool(n_ >= PLX_BIN_MIN_N)}
    null = ok & ~np.isfinite(bias)
    m0, e0, n0 = wmean(null)
    lo_ci, hi_ci = unit_bootstrap(int(ok.sum()), lambda i: float(np.sum(corr[ok][i] / err[ok][i] ** 2) / np.sum(1.0 / err[ok][i] ** 2)), n_boot, seed)
    checks = {"total": bool(np.isfinite(mean) and abs(mean) <= PLX_TOTAL_MAX), "bins": all(abs(v["mean"]) <= PLX_BIN_MAX for v in bins.values() if v["judged"]),
              "null_bias": bool(n0 == 0 or abs(m0) <= PLX_NULL_MAX)}
    return {"total": {"mean": mean, "error": e, "n": n, "ci_lo": lo_ci, "ci_hi": hi_ci}, "bins": bins, "null_bias": {"mean": m0, "error": e0, "n": n0}, "checks": checks,
            "passes": bool(all(checks.values())), "note": "a failure is reported as a residual; no new zero point is set by this tool"}


def d1_consistency(d4_mean: float, d1_ci: tuple[float, float], d1_mean: float) -> dict:
    """D1 is a consistency check only: 'inconsistent' when the D1 95 % interval excludes the D4 mean AND |D1 - D4| > 0.02 mas."""
    excl = bool(d4_mean < d1_ci[0] or d4_mean > d1_ci[1])
    diff = abs(d1_mean - d4_mean)
    return {"difference": float(diff), "ci_excludes_d4": excl, "inconsistent": bool(excl and diff > PLX_D1_DISAGREE)}


# ---------------------------------------------------------------------------------------------------------------------------------------------------------------
# 3.7  BGS colour offset and the BP-RP map

def bgs_shift(g3, g4, g_minus_r, n_boot: int = BOOT, seed: int = SEED) -> dict:
    """delta_G = median(G4 - G3) of matched objects with G - r in [0.3, 0.9] [reading R10]; a candidate shift of the 0.6 threshold only if the 95 % interval excludes 0 and |delta_G| >= 0.005 mag."""
    g3, g4, c = (np.asarray(x, dtype=float) for x in (g3, g4, g_minus_r))
    m = np.isfinite(g3) & np.isfinite(g4) & np.isfinite(c) & (c >= BGS_WINDOW[0]) & (c <= BGS_WINDOW[1])
    d = (g4 - g3)[m]
    if len(d) == 0:
        return {"n": 0, "delta_G": float("nan"), "ci_lo": float("nan"), "ci_hi": float("nan"), "shift": 0.0, "rule": "no matched objects in the window"}
    lo, hi = unit_bootstrap(len(d), lambda i: float(np.median(d[i])), n_boot, seed)
    dg = float(np.median(d))
    move = bool((lo > 0 or hi < 0) and abs(dg) >= BGS_MIN_SHIFT)
    return {"n": int(len(d)), "delta_G": dg, "ci_lo": lo, "ci_hi": hi, "shift": dg if move else 0.0,
            "rule": ("interval excludes 0 and |delta_G| >= 0.005: the threshold moves by delta_G" if move else "keep 0.6")}


def bprp_map(letters, bprp3, bprp4, g) -> dict:
    """Median (BP-RP)(DR4) - (BP-RP)(DR3) per spectral letter (letters with >= 30 matched stars judged), for G < 19 and all, with quantiles.

    Spread of the judged letters' medians <= 0.03 mag: one shift (the median over the pooled letters); otherwise the table per letter."""
    L = np.asarray(letters, dtype=object)
    d = np.asarray(bprp4, dtype=float) - np.asarray(bprp3, dtype=float)
    g = np.asarray(g, dtype=float)
    out: dict = {"scopes": {}}
    for scope, sel in (("all", np.ones(len(d), dtype=bool)), ("G<19", g < 19.0)):
        rows = {}
        for ch in LETTERS:
            m = sel & (L == ch) & np.isfinite(d)
            n = int(m.sum())
            rows[ch] = {"n": n, "judged": bool(n >= BPRP_MIN_PER_LETTER), "median": float(np.median(d[m])) if n else float("nan"),
                        "p16": float(np.percentile(d[m], 16)) if n else float("nan"), "p84": float(np.percentile(d[m], 84)) if n else float("nan")}
        med = [v["median"] for v in rows.values() if v["judged"]]
        pooled = np.isin(L, [ch for ch, v in rows.items() if v["judged"]]) & sel & np.isfinite(d)
        spread = float(max(med) - min(med)) if med else float("nan")
        one = bool(med and spread <= BPRP_LETTER_SPREAD)
        out["scopes"][scope] = {"letters": rows, "spread": spread, "single_shift": float(np.median(d[pooled])) if one and pooled.any() else None,
                                "rule": "one shift" if one else "table per letter"}
    return out


# ---------------------------------------------------------------------------------------------------------------------------------------------------------------
# ADDENDUM 3 counts

def nss_missing_counts(df: pd.DataFrame) -> dict:
    """N1 (i): sources whose astrometry comes from an NSS solution (``astrometry_origin`` nss_acceleration_astro / nss_two_body_orbit) and how many of them have no parallax / pmra / pmdec."""
    org = df["astrometry_origin"].astype(str).str.strip().str.lower() if "astrometry_origin" in df else pd.Series("", index=df.index)
    nss = org.isin({"nss_acceleration_astro", "nss_two_body_orbit"})
    miss = nss & df[["parallax", "pmra", "pmdec"]].isna().any(axis=1) if {"parallax", "pmra", "pmdec"} <= set(df.columns) else nss & False
    return {"n_nss": int(nss.sum()), "n_nss_missing": int(miss.sum())}


DUP_ARCSEC = 0.120  # ADDENDUM 3 N4: pairs closer than 120 mas


def close_pairs(ra, dec, arcsec: float = DUP_ARCSEC) -> np.ndarray:
    """N4: the index pairs (i < j, one row per pair) of sources closer than ``arcsec``.  The search runs on unit vectors with the chord of the angle (as the classifier's own ``local_density`` does),
    so a cone that crosses RA = 0 / 360 is searched like any other.  (The first version projected around the mean RA and would have missed every pair across the wrap; no D3 cone crosses it, the nearest has its western edge at
    RA = 0.03 deg, so the D3 numbers do not depend on the fix, but the function must not depend on that arithmetic.)"""
    from scipy.spatial import cKDTree

    a, d = np.radians(np.asarray(ra, dtype=float)), np.radians(np.asarray(dec, dtype=float))
    if len(a) < 2:
        return np.zeros((0, 2), dtype=np.int64)
    xyz = np.column_stack([np.cos(d) * np.cos(a), np.cos(d) * np.sin(a), np.sin(d)])
    chord = 2.0 * math.sin(math.radians(arcsec / 3600.0) / 2.0)
    return cKDTree(xyz).query_pairs(r=chord, output_type="ndarray")


def duplicate_pair_ids(ra, dec, source_id, arcsec: float = DUP_ARCSEC) -> np.ndarray:
    """N4: for every pair of sources closer than ``arcsec`` the larger ``source_id`` (one per pair; a chain of three yields two): the sources dropped by the sensitivity check."""
    ra, dec = np.asarray(ra, dtype=float), np.asarray(dec, dtype=float)
    sid = np.asarray(source_id)
    pairs = close_pairs(ra, dec, arcsec)
    if len(pairs) == 0:
        return np.zeros(0, dtype=sid.dtype)
    a, b = sid[pairs[:, 0]], sid[pairs[:, 1]]
    return np.unique(np.where(a > b, a, b))


def duplicate_summary(df: pd.DataFrame, s2_without: bool = True) -> dict:
    """N4 of one cone table (the rows are the sources of the table): the number of pairs closer than 120 mas (a pair once) and, when ``s2_without``, S2 of the table without the larger-id member of
    each pair.  Rows without a usable position or ``source_id`` do not take part in the pair search and are counted.  A table lacking one of the columns gives ``pairs: None`` and the reason:
    nothing is guessed."""
    need = ("ra", "dec", "source_id", "phot_g_mean_mag")
    miss = [c for c in need if c not in df.columns]
    if miss:
        return {"pairs": None, "s2_without": None, "n_unusable": None, "reason": f"missing column(s) {', '.join(miss)}"}
    ra, dec = pd.to_numeric(df["ra"], errors="coerce"), pd.to_numeric(df["dec"], errors="coerce")
    sid = pd.to_numeric(df["source_id"], errors="coerce")
    use = (ra.notna() & dec.notna() & sid.notna()).to_numpy()
    out = {"pairs": 0, "s2_without": None, "n_unusable": int((~use).sum()), "reason": None}
    r, d, i = ra.to_numpy(float)[use], dec.to_numpy(float)[use], sid.to_numpy()[use].astype(np.int64)
    pairs = close_pairs(r, d)
    out["pairs"] = int(len(pairs))
    if s2_without:
        drop = duplicate_pair_ids(r, d, i)
        keep = np.ones(len(df), dtype=bool)
        keep[np.flatnonzero(use)[np.isin(i, drop)]] = False  # by position, so the 19-digit ids are never compared as floats
        out["s2_without"] = local_density_s2(df["ra"][keep], df["dec"][keep], df["phot_g_mean_mag"][keep]) if len(drop) else None
    return out


def density_duplicate_check(s2_all, s2_without) -> dict:
    """N4 (i): the median over regions of S2(all sources) / S2(without the larger-id member of each pair); more than 1 % from 1: 'duplicate influence' (a label, not a decision)."""
    a, b = np.asarray(s2_all, dtype=float), np.asarray(s2_without, dtype=float)
    ok = np.isfinite(a) & np.isfinite(b) & (b > 0)
    m = float(np.median(a[ok] / b[ok])) if ok.any() else float("nan")
    return {"n": int(ok.sum()), "median_ratio": m, "duplicate_influence": bool(np.isfinite(m) and abs(m - 1.0) > 0.01)}


N4_II_COLUMNS = ("ra", "dec", "source_id", "phot_g_mean_mag", "ruwe", "astrometry_origin", "cstar_udf_dr4arg")
N4_II_COUNTS = ("n_pairs", "n_members", "n_members_pass_other_cuts", "n_sample", "n_sample_without_larger_id", "n_regained", "n_unusable_rows")


def sigma_pair_members(df: pd.DataFrame) -> dict:
    """ADDENDUM 3 N4 (ii) of one DR4 cone table of §3.2 (ADDENDUM 5e supplement 3; report only, no rule and no sample changes).

    §3.2's stars have no other source within 5 arcsec, so a member of a pair closer than 120 mas (its partner is inside the 5 arcsec) can never be in the sample: the pair is removed by the
    isolation test.  Two counts say how much that is:
      * ``n_members_pass_other_cuts``: members of a pair that pass every other §3.2 cut (finite G and C*, RUWE not above 1.4, astrometry not from an NSS solution), i.e. the stars the pair keeps out;
      * ``n_regained``: the size of the sample when the larger-``source_id`` member of every pair is dropped BEFORE the isolation test, minus the sample size now (the smaller member of a pair
        stays and is isolated when nothing else is within 5 arcsec).  That is what a 'drop the duplicate, keep the star' treatment would add; the sample itself is not changed.
    The PRIMARY figure of N4 (ii) is ``n_regained`` (evaluation session 00:05Z: it counts the stars lost to duplicates, which is what the pre-registered sentence asks); ``n_members_pass_other_cuts`` is auxiliary.
    ``n_sample`` is ``decide_dr4_gaia.scatter_sample`` of the table as it is (the one function that defines the sample); a column that is missing gives the counts as None and the reason, nothing is guessed."""
    miss = [c for c in N4_II_COLUMNS if c not in df.columns]
    if miss:
        return {**{k: None for k in N4_II_COUNTS}, "reason": f"missing column(s) {', '.join(miss)}"}
    ra, dec = pd.to_numeric(df["ra"], errors="coerce"), pd.to_numeric(df["dec"], errors="coerce")
    sid = pd.to_numeric(df["source_id"], errors="coerce")
    use = (ra.notna() & dec.notna() & sid.notna()).to_numpy()
    pos = np.flatnonzero(use)
    pairs = close_pairs(ra.to_numpy(float)[use], dec.to_numpy(float)[use])
    n_sample = int(len(DG.scatter_sample([df])))
    out = {"n_pairs": int(len(pairs)), "n_members": 0, "n_members_pass_other_cuts": 0, "n_sample": n_sample, "n_sample_without_larger_id": n_sample, "n_regained": 0, "n_unusable_rows": int((~use).sum()), "reason": None}
    if len(pairs) == 0:
        return out
    member = pos[np.unique(pairs.ravel())]
    g = pd.to_numeric(df["phot_g_mean_mag"], errors="coerce").to_numpy(float)
    c = pd.to_numeric(df["cstar_udf_dr4arg"], errors="coerce").to_numpy(float)
    ruwe = pd.to_numeric(df["ruwe"], errors="coerce").to_numpy(float)
    nss = df["astrometry_origin"].astype("string").fillna("").str.startswith("nss_").to_numpy(bool)
    other = np.isfinite(g) & np.isfinite(c) & ~(ruwe > DG.CLEAN_RUWE) & ~nss      # the cuts of scatter_sample except the isolation
    ids = sid.to_numpy()[use].astype(np.int64)
    larger = np.unique(np.where(ids[pairs[:, 0]] > ids[pairs[:, 1]], pairs[:, 0], pairs[:, 1]))   # by position: the 19-digit ids are only compared as integers
    keep = np.ones(len(df), dtype=bool)
    keep[pos[larger]] = False
    out["n_members"] = int(len(member))
    out["n_members_pass_other_cuts"] = int(other[member].sum())
    out["n_sample_without_larger_id"] = int(len(DG.scatter_sample([df[keep]])))
    out["n_regained"] = out["n_sample_without_larger_id"] - n_sample
    return out


def sigma_pair_summary(names, frames) -> dict:
    """N4 (ii) over the cones of one split: the counts of ``sigma_pair_members`` summed, the cones without a usable table listed, and one row per cone (counts only, no star value)."""
    rows, total, unusable = [], {k: 0 for k in N4_II_COUNTS}, {}
    for n, f in zip(names, frames):
        r = sigma_pair_members(f)
        if r["reason"]:
            unusable[str(n)] = r["reason"]
            continue
        rows.append({"name": str(n), **{k: r[k] for k in N4_II_COUNTS}})
        for k in N4_II_COUNTS:
            total[k] += r[k]
    return {"n_cones": len(rows), **total, "cones_without_usable_table": unusable, "by_cone": rows}


# ---------------------------------------------------------------------------------------------------------------------------------------------------------------
# readers (column moving only) and the command line

def _one(folder: Path, pattern: str) -> Path | None:
    hits = sorted(folder.glob(pattern))
    return hits[0] if hits else None


def read_pair_cone(pair: Path, name: str) -> tuple[pd.DataFrame, pd.DataFrame] | None:
    """The DR3 and DR4 ``gaia_dr3_ra*.csv`` of a cone of ``collect_gaia_pair.py``, or None when either is missing (the caller lists it).
    Pairing uses only the columns that carry the same name in both releases [reading R11]."""
    f3, f4 = _one(pair / name / "dr3", "gaia_dr3_ra*.csv"), _one(pair / name / "dr4", "gaia_dr3_ra*.csv")
    if f3 is None or f4 is None:
        return None
    return pd.read_csv(f3, low_memory=False), pd.read_csv(f4, low_memory=False)


def pair_state_files(pair: Path) -> list[Path]:
    """The state files of the cones of ``pair``: the merged ``collection_state.json`` and the per-chunk ``<chunk>.collection_state.json`` that the workflow stores beside the tarballs (extracting
    every chunk tarball into one folder leaves only the last chunk's ``collection_state.json``, so the per-chunk files are the complete record)."""
    return sorted(set(pair.glob("collection_state.json")) | set(pair.glob("*.collection_state.json")))


def read_pair_state(pair: Path, required: bool = True) -> dict[str, dict] | None:
    """Cone name -> its entry of the collector's state files (strings and counts only, no star value).  Two files that hold the same cone must hold the same entry; otherwise the run stops (which
    one is right cannot be guessed).  No state file: ``SystemExit`` when ``required``, else None (the caller says so in its output)."""
    files = pair_state_files(pair)
    if not files:
        if required:
            raise SystemExit(f"no collection_state.json or <chunk>.collection_state.json in {pair}: ADDENDUM 5d needs the state of the extras of every cone (a cone without a record counts as incomplete, so nothing is guessed)")
        return None
    regions: dict[str, dict] = {}
    for f in files:
        for name, entry in json.loads(f.read_text(encoding="utf-8")).get("regions", {}).items():
            if name in regions and regions[name] != entry:
                raise SystemExit(f"cone {name} has two different state entries ({f.name} and an earlier state file in {pair}); remove the stale file")
            regions[name] = entry
    return regions


def extras_reasons(entry: dict | None, extra: str) -> list[str]:
    """ADDENDUM 5d rule 1: why the extra ``extra`` of a cone is incomplete (empty list = complete).  (a) ok is not True, or there is no record; (b) rows >= 50,000; (c) for ``cstar_udf``, rows differ from
    the DR4 base rows of the cone (an archive answer cut at the anonymous limit is recorded ok=True by ``collect_cstar_udf``, which has no row check).  A count that cannot be compared is reported, not assumed fine."""
    if entry is None:
        return ["no record of the cone in the state files"]
    ex = entry.get("extras")
    rec = ex.get(extra) if isinstance(ex, dict) else None
    if not isinstance(rec, dict):
        return [f"no record of {extra}"]
    why: list[str] = []
    if rec.get("ok") is not True:
        why.append(f"ok={rec.get('ok')!r}" + (f" ({rec['reason']})" if rec.get("reason") else ""))
    rows = rec.get("rows", rec.get("extra_rows"))
    if rec.get("ok") is True and (isinstance(rows, bool) or not isinstance(rows, (int, float))):
        why.append("no row count in the record")
    elif isinstance(rows, (int, float)) and not isinstance(rows, bool):
        if rows >= EXTRAS_ROW_LIMIT:
            why.append(f"rows {int(rows)} >= {EXTRAS_ROW_LIMIT}")
        if extra == "cstar_udf":
            dr4 = entry.get("DR4") if isinstance(entry.get("DR4"), dict) else {}
            base = dr4.get("rows")
            if dr4.get("ok") is not True or isinstance(base, bool) or not isinstance(base, (int, float)):
                why.append("no DR4 base row count to compare with")
            elif int(rows) != int(base):
                why.append(f"rows {int(rows)} != DR4 base rows {int(base)}")
    return why


def split_labels(split: pd.DataFrame) -> dict[str, tuple[str, str]]:
    """name -> (split A/B, |b| stratum) of ``criteria_d2_split.csv``."""
    return dict(zip(split["name"].astype(str), zip(split["split"].astype(str), split["stratum"].astype(str))))


def incomplete_cones(regions: dict[str, dict] | None, names, extra: str, split: pd.DataFrame) -> list[dict]:
    """The cones of ``names`` whose ``extra`` is incomplete (5d rule 1), each with its split and stratum (rule 3's report: name, A/B, |b| stratum) and the reasons.  ``regions`` None = no state file."""
    lab = split_labels(split)
    out = []
    for n in names:
        why = ["no state file"] if regions is None else extras_reasons(regions.get(n), extra)
        if why:
            sp, st = lab.get(n, ("?", "?"))
            out.append({"name": str(n), "extra": extra, "split": sp, "stratum": st, "reasons": why})
    return out


def without_incomplete(regions: dict[str, dict], names, extra: str, split: pd.DataFrame) -> tuple[list[str], list[dict]]:
    """``names`` without the cones whose ``extra`` is incomplete (5d rules 3 and 4); the removed cones are returned and printed, never dropped silently, and a partial row set is never used (a cut
    answer is the archive's order, not a random subset)."""
    removed = incomplete_cones(regions, names, extra, split)
    gone = {r["name"] for r in removed}
    for r in removed:
        print(f"[fix_dr4_values] ADDENDUM 5d: {r['extra']} incomplete, cone removed: {r['name']} (split {r['split']}, stratum {r['stratum']}): {'; '.join(r['reasons'])}", flush=True)
    return [n for n in names if str(n) not in gone], removed


def extras_report(regions: dict[str, dict] | None, split: pd.DataFrame) -> tuple[dict[str, list[dict]], list[str]]:
    """(per extra of ``EXTRAS_SEEN`` the cones that are incomplete, the extras that were not requested).  Information only; the cone removal of a command is its own call of ``without_incomplete``.
    A report-only extra (``EXTRAS_REPORT_ONLY``) that no cone has a record of was not asked for in this run: it is listed as not requested and is NOT counted incomplete (evaluation-session ruling
    2026-12-06T18:18Z).  The two extras that have a removal rule are never treated so: a missing record there is always incomplete (rule 1 a), also when it is missing in every cone."""
    names = list(split["name"])
    out, not_requested = {}, []
    for e in EXTRAS_SEEN:
        asked = regions is None or any(isinstance((r.get("extras") if isinstance(r, dict) else None), dict) and isinstance(r["extras"].get(e), dict) for r in regions.values())
        if e in EXTRAS_REPORT_ONLY and not asked:
            not_requested.append(e)
            out[e] = []
        else:
            out[e] = incomplete_cones(regions, names, e, split)
    return out, not_requested


def check_cstar_file_rows(pair: Path, names, regions: dict[str, dict]) -> None:
    """Evaluation-session request 2026-12-06T18:18Z: a cone that is kept is read only if the stored ``extras_cstar_udf`` file holds exactly the number of rows its state record says (a cheap check of the
    storage step: a truncated or damaged file shows up here).  Every mismatch is listed, then the run stops.  A cone without the file is not checked (the reader lists it as dropped)."""
    bad = []
    for n in names:
        f = _one(pair / str(n) / "dr4", "extras_cstar_udf_*.csv")
        if f is None:
            continue
        want = regions[str(n)]["extras"]["cstar_udf"].get("rows")  # the cone was kept, so the record exists and has a row count (extras_reasons)
        got = int(len(pd.read_csv(f, usecols=["source_id"], low_memory=False)))
        if got != want:
            bad.append(f"{n}: {f.name} has {got} rows, the state says {want}")
    if bad:
        raise SystemExit("ADDENDUM 5d: stored cstar_udf file and state record disagree (damaged storage?): " + "; ".join(bad))


def galactic_b(ra, dec) -> np.ndarray:
    from astropy import units as u
    from astropy.coordinates import SkyCoord

    return SkyCoord(ra=np.asarray(ra) * u.deg, dec=np.asarray(dec) * u.deg).galactic.b.deg


def _write(out: Path, name: str, obj) -> None:
    def default(o):
        if isinstance(o, (np.integer,)):
            return int(o)
        if isinstance(o, (np.floating,)):
            return float(o)
        if isinstance(o, (np.bool_,)):
            return bool(o)
        if isinstance(o, pd.DataFrame):
            return o.to_dict(orient="records")
        return str(o)

    (out / name).write_text(json.dumps(obj, indent=2, default=default), encoding="utf-8")


def _dr4_rows(regions: dict[str, dict] | None, name: str) -> int | None:
    """The DR4 base row count of a cone in the state records, or None (no record, no count, or not a number)."""
    dr4 = ((regions or {}).get(name) or {}).get("DR4")
    rows = dr4.get("rows") if isinstance(dr4, dict) else None
    return None if isinstance(rows, bool) or not isinstance(rows, (int, float)) else int(rows)


def origin_counts(df: pd.DataFrame) -> dict:
    """ADDENDUM 5f (b), report only: the rows of a DR4 base table per value of ``astrometry_origin`` (values as written, whitespace stripped; a missing or empty value is ``<missing>``).
    A table without the column gets ``column_present`` False and no counts, which is said and never guessed."""
    n = int(len(df))
    if "astrometry_origin" not in df:
        return {"n_rows": n, "column_present": False, "counts": {}}
    s = df["astrometry_origin"].astype("string").str.strip()
    s = s.where(s.notna() & (s != ""), "<missing>")
    return {"n_rows": n, "column_present": True, "counts": {str(k): int(v) for k, v in s.value_counts().sort_index().items()}}


def origin_table(per_name: dict[str, dict], labels: dict[str, dict] | None = None) -> pd.DataFrame:
    """Long table name, [labels], n_rows, value, n (one line per cone and value; a cone with no value, or no column, has one line with value ``<no column>`` / ``<no rows>``)."""
    rows = []
    for name, rec in per_name.items():
        base = {"name": name, **((labels or {}).get(name) or {}), "n_rows": rec["n_rows"]}
        if not rec["column_present"]:
            rows.append({**base, "value": "<no column>", "n": rec["n_rows"]})
        elif not rec["counts"]:
            rows.append({**base, "value": "<no rows>", "n": 0})
        for k, v in rec["counts"].items():
            rows.append({**base, "value": k, "n": v})
    return pd.DataFrame(rows)


def origin_totals(per_name: dict[str, dict]) -> dict:
    """The sum of the per-cone counts over the cones and the number of cones whose table had no ``astrometry_origin`` column."""
    tot: dict[str, int] = {}
    for rec in per_name.values():
        for k, v in rec["counts"].items():
            tot[k] = tot.get(k, 0) + v
    return {"n_cones": len(per_name), "n_rows": int(sum(r["n_rows"] for r in per_name.values())), "counts": dict(sorted(tot.items())), "n_cones_without_the_column": int(sum(not r["column_present"] for r in per_name.values()))}


# ADDENDUM 5f (d): the composition of the D1 truth objects without a DR4 match (counts by reason and class; no Gaia value)
D1_SEP_BINS = ((2.0, 3.0), (3.0, 5.0), (5.0, 15.0))


def d1_unmatched_composition(report: pd.DataFrame, unmatched: pd.DataFrame) -> dict:
    """Why the unmatched D1 truth objects have no match, from ``match_report.csv`` of the collector (``n_cand_15``: DR4 sources within 15 arcsec of the truth position, ``n_within_2``: of those within 2 arcsec after the
    proper-motion move to the truth epoch, ``sep_arcsec``: the nearest separation after the move).  Reasons: (i) no DR4 source within 15 arcsec; (ii) sources within 15 arcsec but none within 2 arcsec after the move, split by
    the nearest separation (2-3, 3-5, 5-15 arcsec, beyond 15 after the move).  An unmatched object the report lists with a match (``n_within_2 > 0``) or does not list at all is counted as ``inconsistent`` and named, never placed in a reason."""
    rep = report.set_index("benchmark_id")
    cls = unmatched.set_index("benchmark_id")["truth_class"].astype(str).to_dict() if "truth_class" in unmatched else {}
    counts: dict[tuple[str, str], int] = {}
    inconsistent = []
    for bid in unmatched["benchmark_id"]:
        c = cls.get(bid, "unknown")
        if bid not in rep.index:
            inconsistent.append(str(bid))
            reason = "inconsistent: not in match_report.csv"
        else:
            r = rep.loc[bid]
            n15, n2, sep = int(r["n_cand_15"]), int(r["n_within_2"]), float(r["sep_arcsec"]) if pd.notna(r["sep_arcsec"]) else float("nan")
            if n2 > 0:
                inconsistent.append(str(bid))
                reason = "inconsistent: the report has a match"
            elif n15 == 0:
                reason = "no DR4 source within 15 arcsec"
            else:
                reason = "sources within 15 arcsec, none within 2 arcsec after the motion: nearest beyond 15 arcsec after the move"
                for lo, hi in D1_SEP_BINS:
                    if lo < sep <= hi:
                        reason = f"sources within 15 arcsec, none within 2 arcsec after the motion: nearest {lo:g}-{hi:g} arcsec after the move"
                        break
        counts[(reason, c)] = counts.get((reason, c), 0) + 1
    table = pd.DataFrame([{"reason": k[0], "truth_class": k[1], "n": v} for k, v in sorted(counts.items())], columns=["reason", "truth_class", "n"])
    by_reason = table.groupby("reason")["n"].sum().to_dict() if len(table) else {}
    return {"n_unmatched": int(len(unmatched)), "by_reason": {k: int(v) for k, v in sorted(by_reason.items())}, "table": table.to_dict("records"), "inconsistent": inconsistent}


def cmd_d1unmatched(a) -> dict:
    """ADDENDUM 5f (d): the composition of the D1 truth objects without a DR4 match, from the collector's ``match_report.csv`` and ``unmatched.csv`` (stored in ``d1.tar.gz``) and its state counts."""
    d = Path(a.d1_dir)
    need = {"match_report.csv": None, "unmatched.csv": None, "collection_state.json": None}
    missing = [k for k in need if not (d / k).is_file()]
    if missing:
        raise SystemExit(f"{d} has no {', '.join(missing)} (the members of the stored D1 tarball)")
    state = json.loads((d / "collection_state.json").read_text(encoding="utf-8"))
    report, unmatched = pd.read_csv(d / "match_report.csv"), pd.read_csv(d / "unmatched.csv")
    for col in ("benchmark_id", "n_cand_15", "n_within_2", "sep_arcsec"):
        if col not in report:
            raise SystemExit(f"match_report.csv has no column {col}")
    if "unmatched" in state and int(state["unmatched"]) != len(unmatched):
        raise SystemExit(f"unmatched.csv has {len(unmatched)} rows but the state says {state['unmatched']}")
    out = d1_unmatched_composition(report, unmatched)
    out.update({"n_objects_in_report": int(len(report)), "state": {k: state.get(k) for k in ("candidates", "matched", "unmatched")}, "report_only": True})
    if getattr(a, "out", None) is not None:
        pd.DataFrame(out["table"]).to_csv(Path(a.out) / "d1_unmatched_by_reason.csv", index=False)
    return out


def cmd_density(a) -> dict:
    regions = pd.read_csv(a.regions)
    stored = pd.read_csv(a.stored)
    # ADDENDUM 5e supplements 3 and 4 (evaluation session 23:53Z, 00:05Z): the rows of every DR3 and DR4 base file as READ are compared with the ``rows`` of its state record.  The check sits in the read
    # loop (the frame is in memory anyway, no second pass over a 405,000-row file); a cone that fails it is not computed (no S2 on a damaged file) and the run stops after the loop with EVERY mismatch
    # listed, before any statistic.  No state file at all stops the run before anything is read (d3 carries the decision of C11, and its storage has per-chunk state files): as ``sigma``, not as ``ruwe``.
    if not pair_state_files(a.d3):
        raise SystemExit(f"no collection_state.json or <chunk>.collection_state.json in {a.d3}: the DR3/DR4 base-file rows cannot be compared with the state (ADDENDUM 5e supplement 4), so density does not run")
    state = read_pair_state(a.d3)
    bad, checked, unchecked = [], {"DR3": 0, "DR4": 0}, {"DR3": [], "DR4": []}
    rows, origins = [], {}
    for n in regions["name"]:
        c = read_pair_cone(a.d3, n)
        if c is None:
            rows.append({"name": n, "dropped": "missing dr3 or dr4 file"})
            continue
        d3, d4 = c
        b3, u3 = base_row_problems("DR3", [n], [d3], state)
        b4, u4 = base_row_problems("DR4", [n], [d4], state)
        for rel, u in (("DR3", u3), ("DR4", u4)):
            unchecked[rel] += u
            checked[rel] += 0 if u else 1
        if b3 or b4:
            bad += b3 + b4
            continue
        origins[n] = origin_counts(d4)  # ADDENDUM 5f (b): report only, no use below
        du4, du3 = duplicate_summary(d4), duplicate_summary(d3, s2_without=False)  # ADDENDUM 5e supplement 2 (N4): DR4 is the release of the known issue, DR3 the reference count
        rows.append({"name": n, "rho3": local_density_s2(d3["ra"], d3["dec"], d3["phot_g_mean_mag"]), "rho4": local_density_s2(d4["ra"], d4["dec"], d4["phot_g_mean_mag"]),
                     "s1_dr3": float(d3["phot_g_mean_mag"].notna().sum()), "s1_dr4": float(d4["phot_g_mean_mag"].notna().sum()),
                     "dup_pairs_dr4": du4["pairs"], "dup_pairs_dr3": du3["pairs"], "dup_s2_dr4_without": du4["s2_without"], "dup_reason": du4["reason"] or du3["reason"]})
    stop_on_base_mismatch(bad)
    t = pd.DataFrame(rows).merge(regions[["name", "ra", "dec", "r"]], on="name").merge(stored, on="name", how="left")
    t["b"] = galactic_b(t["ra"], t["dec"])
    cal3 = set(stored.loc[stored["criterion3_field"].astype(str).str.lower() == "true", "name"])
    pops = density_population(t, t["b"], cal3)
    out = {"base_rows_5d": {"state_files": [f.name for f in pair_state_files(a.d3)], "base_rows_checked": checked, "base_rows_unchecked": unchecked,
                            "note": "rows of each read DR3/DR4 base file vs the state record; a cone whose record has no row count is listed as unchecked, never assumed fine; no state file at all stops the run (ADDENDUM 5e supplements 3 and 4)"},
           "populations": {}}
    out["astrometry_origin_dr4"] = {"report_only": True, "note": "rows of each region's DR4 base table per value of astrometry_origin (ADDENDUM 5f b); the per-region table is astrometry_origin_dr4_d3.csv", **origin_totals(origins)}
    if getattr(a, "out", None) is not None:
        origin_table(origins).to_csv(Path(a.out) / "astrometry_origin_dr4_d3.csv", index=False)
    for key, m in pops.items():
        s = t[m & t["rho3"].notna() & t["rho4"].notna()]
        r = density_ratio(s["rho3"], s["rho4"])
        if key.endswith("_no_gc"):  # ADDENDUM 5e: report only, no value
            out["populations"][key] = density_report_only(r)
        else:
            out["populations"][key] = {**r, **density_value(r), "breakdown": density_breakdown(s["rho3"], s["rho4"], s["b"])}
    area = np.pi * t["r"].to_numpy(float) ** 2 / 3600.0
    out["control"] = density_control(t["s1_dr3"] / area, t["gaia_dr3_rows_stored_2026_10_24"] / area)
    # ADDENDUM 5e: every region's ratio and its mid-rank quantile in the ratio distribution of the decision population (p104) and of p130 (members as they are, gc_* included)
    ok = (t["rho3"].notna() & t["rho4"].notna() & (t["rho3"] > 0)).to_numpy()
    t["ratio"] = np.where(ok, t["rho4"] / t["rho3"].where(t["rho3"] > 0), np.nan)
    t["is_gc"] = t["name"].astype(str).str.lower().str.startswith(GC_PREFIX)
    for key in ("p104", "p130"):
        t[f"in_{key}"] = pops[key]
        dist = t.loc[pops[key] & ok, "ratio"].to_numpy(float)
        t[f"q_{key}"] = [rank_quantile(x, dist) for x in t["ratio"]]
    # N4 (ADDENDUM 3, wired by 5e supplement 2): S2 of the DR4 table over S2 without the larger-id member of each pair; a region with no pair has the ratio 1 (nothing was removed)
    for col in ("dup_pairs_dr4", "dup_pairs_dr3", "dup_s2_dr4_without"):
        if col not in t:
            t[col] = np.nan
    t["dup_s2_dr4_without"] = pd.to_numeric(t["dup_s2_dr4_without"], errors="coerce")
    t["dup_pairs_dr4"] = pd.to_numeric(t["dup_pairs_dr4"], errors="coerce")
    t["dup_pairs_dr3"] = pd.to_numeric(t["dup_pairs_dr3"], errors="coerce")
    s2_wo = t["dup_s2_dr4_without"].where(t["dup_pairs_dr4"] > 0, t["rho4"]).where(t["dup_pairs_dr4"].notna())
    t["dup_s2_used"] = s2_wo
    t["dup_ratio"] = np.where(s2_wo > 0, t["rho4"] / s2_wo.where(s2_wo > 0), np.nan)
    out["duplicates"] = {"note": "N4 removes only the sources that have a partner closer than 120 mas; a crowded-field source without a partner stays in S2 (ADDENDUM 5e supplement 2)", "populations": {}}
    for key, m in pops.items():
        s = t[m]
        chk = density_duplicate_check(s["rho4"], s["dup_s2_used"])
        pr = s["dup_pairs_dr4"].dropna()
        out["duplicates"]["populations"][key] = {**chk, "n_regions": int(m.sum()), "n_with_pairs_count": int(len(pr)), "pairs_dr4_total": int(pr.sum()), "pairs_dr4_median": float(pr.median()) if len(pr) else float("nan"),
                                                  "pairs_dr3_total": int(s["dup_pairs_dr3"].dropna().sum()), "report_only": True}
    gc = t[t["is_gc"]]
    out["gc_regions"] = [{"name": r["name"], "b": float(r["b"]), "in_p130": bool(r["in_p130"]), "in_p104": bool(r["in_p104"]),
                          "dup_pairs_dr4": None if not np.isfinite(r["dup_pairs_dr4"]) else int(r["dup_pairs_dr4"]),
                          "dup_pairs_dr3": None if not np.isfinite(r["dup_pairs_dr3"]) else int(r["dup_pairs_dr3"]),
                          "dup_ratio": None if not np.isfinite(r["dup_ratio"]) else float(r["dup_ratio"]),
                          "ratio": None if not np.isfinite(r["ratio"]) else float(r["ratio"]),
                          "q_p104": None if not np.isfinite(r["q_p104"]) else float(r["q_p104"]),
                          "q_p130": None if not np.isfinite(r["q_p130"]) else float(r["q_p130"]),
                          "dropped": None if np.isfinite(r["ratio"]) else (r["dropped"] if isinstance(r.get("dropped"), str) else "no usable density")} for _, r in gc.iterrows()]
    q_in = gc.loc[gc["in_p104"] & gc["q_p104"].notna(), "q_p104"]
    out["gc_summary"] = {"n_gc": int(len(gc)), "n_in_p130": int(gc["in_p130"].sum()), "n_in_p104": int(gc["in_p104"].sum()),
                         "n_without_ratio": int(gc["ratio"].isna().sum()),
                         "median_q_p104_of_gc_in_p104": float(q_in.median()) if len(q_in) else float("nan")}
    t.to_csv(a.out / "density_regions.csv", index=False)
    return out


def _strip(o):
    """JSON-safe copy: the callable ``predict`` of a fit is dropped."""
    if isinstance(o, dict):
        return {k: _strip(v) for k, v in o.items() if k != "predict"}
    return o


def _read_dr3_for_reference(pair: Path, names: list[str]) -> tuple[list[pd.DataFrame], dict]:
    """The DR3 files of cones (columns the DR3 reference share reads); a cone without the file is listed.  DR3 has no ``astrometry_origin``: an empty one is added."""
    frames, used, dropped = [], [], {}
    for n in names:
        f = _one(pair / n / "dr3", "gaia_dr3_ra*.csv")
        if f is None:
            dropped[n] = "missing dr3 file"
            continue
        g = pd.read_csv(f, low_memory=False)
        for need in ("ruwe", "astrometry_origin", "phot_bp_rp_excess_factor", "bp_rp"):
            if need not in g.columns:
                g[need] = np.nan
        frames.append(g[["ra", "dec", "phot_g_mean_mag", "ruwe", "astrometry_origin", "phot_bp_rp_excess_factor", "bp_rp"]])
        used.append(n)
    return frames, {"used": used, "dropped": dropped}


def base_row_problems(release: str, names, frames, regions: dict[str, dict] | None) -> tuple[list[str], list[str]]:
    """Evaluation-session request 2026-12-06T18:24Z: the number of rows of a DR3 or DR4 base file as it was READ must equal the ``rows`` of its state record (the frames are already in memory, so
    the check costs no second pass over the file).  Returns (the mismatches, the cones whose state has no row count to compare with: they are listed in the output, never assumed fine)."""
    bad, unchecked = [], []
    for n, f in zip(names, frames):
        rec = regions.get(str(n), {}).get(release) if regions is not None else None
        want = rec.get("rows") if isinstance(rec, dict) else None
        if isinstance(want, bool) or not isinstance(want, (int, float)):
            unchecked.append(str(n))
        elif len(f) != int(want):
            bad.append(f"{n} {release}: the file has {len(f)} rows, the state says {int(want)}")
    return bad, unchecked


def stop_on_base_mismatch(bad: list[str]) -> None:
    if bad:
        raise SystemExit("ADDENDUM 5d: stored base file and state record disagree (damaged storage?), no value is computed: " + "; ".join(bad))


def extras_5d_lists(regions: dict[str, dict] | None, split: pd.DataFrame) -> dict:
    if regions is None:
        return {"incomplete_extras": "no state file: not reported", "not_requested": "no state file: not reported"}
    inc, not_requested = extras_report(regions, split)
    return {"incomplete_extras": inc, "not_requested": not_requested}


def cmd_extras(a) -> dict:
    """ADDENDUM 5d, state only (evaluation-session request 2026-12-06T18:18Z): read the state files of a stored D2 folder and print who would be removed from 3.2 (``cstar_udf``) and from NSS items
    (``nss_two_body_orbit``), per split and stratum.  No star value and no CSV is opened: the output is compared with the review session's report of the extras."""
    split = pd.read_csv(a.split)
    regions = read_pair_state(a.d2)
    inc, not_requested = extras_report(regions, split)
    names = set(split["name"].astype(str))
    n = len(names)
    summary = {e: {"n_cones": n, "n_incomplete": len(inc[e]), "n_complete": n - len(inc[e]) if e not in not_requested else None} for e in EXTRAS_SEEN}
    for e in ("cstar_udf", "nss_two_body_orbit"):
        for r in inc[e]:
            print(f"[fix_dr4_values] ADDENDUM 5d: {e} incomplete: {r['name']} (split {r['split']}, stratum {r['stratum']}): {'; '.join(r['reasons'])}", flush=True)
    return {"state_files": [f.name for f in pair_state_files(a.d2)], "n_cones_in_split": n, "cones_in_state_not_in_split": sorted(set(regions) - names), "summary": summary,
            "removed_from_3_2": inc["cstar_udf"], "removed_from_nss_items": inc["nss_two_body_orbit"], "report_only": {e: inc[e] for e in EXTRAS_REPORT_ONLY}, "not_requested": not_requested}


def cmd_sigma(a) -> dict:
    """3.2: shape selection on D2-A (cone-level CV), the fit on all of A, adoption on D2-B against the DR3 share of the same B cones."""
    split = pd.read_csv(a.split)
    names_a, names_b = list(split.loc[split["split"] == "A", "name"]), list(split.loc[split["split"] == "B", "name"])
    # ADDENDUM 5d rule 3: a cone whose cstar_udf is incomplete leaves 3.2 as a whole (fit, CV, B adoption; its DR3 pair too, because the DR3 reference below reads only the B cones kept here)
    regions = read_pair_state(a.d2)
    names_a, removed_a = without_incomplete(regions, names_a, "cstar_udf", split)
    names_b, removed_b = without_incomplete(regions, names_b, "cstar_udf", split)
    check_cstar_file_rows(a.d2, names_a + names_b, regions)
    fa, info_a = DG.read_scatter_sample(a.d2, names_a)
    fb, info_b = DG.read_scatter_sample(a.d2, names_b)
    d3f, info3 = _read_dr3_for_reference(a.d2, info_b["used"])
    # every file is read before any statistic is computed: a base file whose row count differs from its state record stops the run here, with every mismatch listed
    bad, unchecked = [], {}
    for rel, used, frames in (("DR4", info_a["used"], fa), ("DR4", info_b["used"], fb), ("DR3", info3["used"], d3f)):
        b, u = base_row_problems(rel, used, frames, regions)
        bad += b
        unchecked.setdefault(rel, []).extend(u)
    stop_on_base_mismatch(bad)
    cones = {n: DG.scatter_sample([f]) for n, f in zip(info_a["used"], fa)}
    sel = cv_select(cones)
    out: dict = {"extras_5d": {"extra": "cstar_udf", "removed": removed_a + removed_b, "n_removed": {"A": len(removed_a), "B": len(removed_b)}, "n_kept": {"A": len(names_a), "B": len(names_b)},
                               "base_rows_checked": {"DR4": len(info_a["used"]) + len(info_b["used"]) - len(unchecked["DR4"]), "DR3": len(info3["used"]) - len(unchecked["DR3"])}, "base_rows_unchecked": unchecked},
                 "cones_A": info_a, "cv": {"table": sel["table"], "chosen": sel["chosen"], "reason": sel["reason"]}}
    # ADDENDUM 3 N4 (ii) (wired by 5e supplement 3): the pair members the 5 arcsec isolation keeps out of the sample; report only, the sample and every rule below are as before
    n4a, n4b = sigma_pair_summary(info_a["used"], fa), sigma_pair_summary(info_b["used"], fb)
    out["n4_pairs_in_3_2"] = {"report_only": True, "primary_figure": "n_regained", "auxiliary_figures": ["n_members_pass_other_cuts"],
                              "note": "primary figure (evaluation session 00:05Z): the stars the 3.2 sample would gain if the larger-source_id member of each pair < 120 mas were dropped before the 5 arcsec isolation (n_regained); "
                                      "pair members never pass the isolation; counts only, no sigma is recomputed (ADDENDUM 5e supplements 3 and 4)",
                              "A": n4a, "B": n4b, "A_plus_B": {k: n4a[k] + n4b[k] for k in N4_II_COUNTS}}
    if sel["chosen"] is None:
        return out
    fit = fit_shape(DG.scatter_bins(pd.concat(list(cones.values()), ignore_index=True)), sel["chosen"])
    out["fit"] = _strip(fit)
    stars_b = DG.scatter_sample(fb)
    ref = dr3_reference_share(d3f)
    out.update({"cones_B": info_b, "dr3_cones_B": info3, "dr3_reference": ref, "adoption": adopt_sigma(fit, stars_b, ref["share_3sigma"])})
    # ADDENDUM 5f (a), report only: the same validation by |b| layer of the B cones, and the adoption rule without the densest layer; nothing above is changed by it
    strata = {n: split_labels(split).get(n, ("", ""))[1] for n in info_b["used"]}
    out["b_by_layer_5f"] = sigma_b_by_layer({n: DG.scatter_sample([f]) for n, f in zip(info_b["used"], fb)}, strata, DG.scatter_bins(stars_b), fit, dict(zip(info3["used"], d3f)),
                                            {n: _dr4_rows(regions, n) for n in info_b["used"]})
    return out


def cmd_ruwe(a) -> dict:
    """3.3: RUWE (b) on all D2 cones: the pooled share difference with its cone bootstrap, the same per group A/B, and the NSS positives."""
    split = pd.read_csv(a.split)
    cones, groups, used, dropped = [], [], [], {}
    for n, g in zip(split["name"], split["split"]):
        c = read_pair_cone(a.d2, n)
        if c is None:
            dropped[n] = "missing dr3 or dr4 file"
            continue
        cones.append(c)
        groups.append(str(g))
        used.append(str(n))
    if not cones:
        raise SystemExit(f"no cone of {len(split)} has both files: {dropped}")
    regions = read_pair_state(a.d2, required=False)
    # 5d (request 18:24Z): the DR3 and DR4 base files of all cones are compared with their state row counts before any share is computed; no state file: nothing to compare, said in the output
    b3, u3 = base_row_problems("DR3", used, [c[0] for c in cones], regions)
    b4, u4 = base_row_problems("DR4", used, [c[1] for c in cones], regions)
    stop_on_base_mismatch(b3 + b4)
    # ADDENDUM 5f (b), report only: the DR4 base rows of every cone per value of astrometry_origin, with the cone's split and stratum
    origins = {n: origin_counts(c[1]) for n, c in zip(used, cones)}
    lab = {n: {"split": g, "stratum": split_labels(split).get(n, ("", ""))[1]} for n, g in zip(used, groups)}
    if getattr(a, "out", None) is not None:
        origin_table(origins, lab).to_csv(Path(a.out) / "astrometry_origin_dr4_d2.csv", index=False)
    return {"n_cones": len(cones), "dropped": dropped, "difference": ruwe_share_difference(cones), "by_group": ruwe_by_group(cones, groups),
            "astrometry_origin_dr4": {"report_only": True, "note": "rows of each cone's DR4 base table per value of astrometry_origin (ADDENDUM 5f b); the per-cone table is astrometry_origin_dr4_d2.csv",
                                      **origin_totals(origins), "by_split": {g: origin_totals({n: origins[n] for n in used if lab[n]["split"] == g}) for g in sorted(set(groups))}},
            "nss_positives": ruwe_nss_positives(pd.concat([d4 for _, d4 in cones], ignore_index=True)),
            # ADDENDUM 5d rule 2: this command reads only the base tables (and the base column astrometry_origin for the NSS positives), so every cone with a complete base answer counts; the extras
            # that are incomplete are listed for the record and no cone is removed here (rule 4 removes a cone only from an item that reads the NSS table; this one does not)
            "extras_5d": {"state_files": [f.name for f in pair_state_files(a.d2)], "removed_here": [], **extras_5d_lists(regions, split),
                          "base_rows_checked": {"DR3": len(used) - len(u3), "DR4": len(used) - len(u4)}, "base_rows_unchecked": {"DR3": u3, "DR4": u4}}}


# ---------------------------------------------------------------------------------------------------------------------------------------------------------------
# 3.2 doors, late implementation (ADDENDUM 5h): the places where C* is USED, checked on the adopted sigma_C*(G)

def predict_from_fit(fit: dict):
    """The callable sigma_C*(G) of a stored fit (``sigma.json``: ``fit.shape`` and ``fit.params``), the same formula as ``fit_shape``."""
    shape, p = fit["shape"], fit["params"]
    if shape == "F1":
        return lambda x: p["a"] + p["b"] * np.asarray(x, dtype=float) ** p["c"]
    if shape == "F2":
        return lambda x: p["a"] + p["b"] * np.exp(p["c"] * (np.asarray(x, dtype=float) - 15.0))
    if shape == "F3":
        gx, ly = np.asarray(p["g"], dtype=float), np.log(np.asarray(p["sigma"], dtype=float))
        return lambda x: np.exp(np.interp(np.asarray(x, dtype=float), gx, ly))
    raise ValueError(shape)


def host5_counts(g, cstar, predict, edges=HOST5_EDGES, k_sigma: float = HOST5_SIGMA) -> pd.DataFrame:
    """Per half-magnitude bin of G: the sources with a finite G, C* and sigma_C*(G) > 0 (``n``) and those with |C*| / sigma_C*(G) above ``k_sigma`` (``k``).  Sources outside the bins are not counted."""
    g, c = np.asarray(g, dtype=float), np.asarray(cstar, dtype=float)
    sig = np.full(len(g), np.nan)
    ok_g = np.isfinite(g)
    sig[ok_g] = predict(g[ok_g])
    ok = ok_g & np.isfinite(c) & np.isfinite(sig) & (sig > 0)
    idx = np.digitize(g, np.asarray(edges)) - 1
    inside = ok & (idx >= 0) & (idx < len(edges) - 1)
    flag = np.zeros(len(g), dtype=bool)
    flag[inside] = np.abs(c[inside]) / sig[inside] > k_sigma
    nb = len(edges) - 1
    n = np.bincount(idx[inside], minlength=nb)
    k = np.bincount(idx[inside & flag], minlength=nb)
    return pd.DataFrame({"g_lo": np.asarray(edges[:-1]), "g_hi": np.asarray(edges[1:]), "n": n.astype(int), "k": k.astype(int)})


def host5_compare(t4: pd.DataFrame, t3: pd.DataFrame, fit_range: tuple[float, float] | None = None) -> dict:
    """PREREG 3.2: the DR4 / DR3 ratio of the 5-sigma flag share in every G bin that holds at least ``HOST5_MIN_N`` sources in both releases must lie in [0.5, 2]; else the threshold goes to review.

    Ratio rules (fixed here, before any value): share_dr3 > 0 -> share_dr4 / share_dr3; both shares 0 -> ratio 1 (nothing is flagged in either); share_dr3 = 0 < share_dr4 -> ratio undefined and OUT of range.
    ``passes`` is None when no bin has enough sources in both releases ("not verified").  ``fit_range`` = (lo, hi) gives the same verdict for the bins inside the sigma fit's G range (report only)."""
    t = t3.merge(t4, on=["g_lo", "g_hi"], suffixes=("_dr3", "_dr4"))
    t["share_dr3"] = np.where(t["n_dr3"] > 0, t["k_dr3"] / t["n_dr3"].where(t["n_dr3"] > 0, 1), np.nan)
    t["share_dr4"] = np.where(t["n_dr4"] > 0, t["k_dr4"] / t["n_dr4"].where(t["n_dr4"] > 0, 1), np.nan)
    t["evaluated"] = (t["n_dr3"] >= HOST5_MIN_N) & (t["n_dr4"] >= HOST5_MIN_N)
    both_zero = (t["k_dr3"] == 0) & (t["k_dr4"] == 0)
    ratio = np.where(t["k_dr3"] > 0, t["share_dr4"] / t["share_dr3"].where(t["share_dr3"] > 0, np.nan), np.where(both_zero, 1.0, np.nan))
    t["ratio"] = ratio
    t["in_range"] = both_zero | ((t["k_dr3"] > 0) & (t["ratio"] >= HOST5_RATIO[0]) & (t["ratio"] <= HOST5_RATIO[1]))
    if fit_range is not None:
        t["in_fit_range"] = (t["g_lo"] >= fit_range[0]) & (t["g_hi"] <= fit_range[1] + 1e-9)

    def verdict(mask) -> dict:
        ev = t[mask & t["evaluated"]]
        bad = ev[~ev["in_range"]]
        return {"n_bins_evaluated": int(len(ev)), "n_bins_in_range": int(ev["in_range"].sum()), "passes": None if len(ev) == 0 else bool(len(bad) == 0),
                "failing_bins": [{"g_lo": float(r.g_lo), "g_hi": float(r.g_hi), "n_dr3": int(r.n_dr3), "k_dr3": int(r.k_dr3), "n_dr4": int(r.n_dr4), "k_dr4": int(r.k_dr4)} for r in bad.itertuples()]}

    out = {"rule": "PREREG 3.2 doors: every G half-magnitude bin with >= 100 sources in both releases has a DR4/DR3 share ratio of |C*|/sigma > 5 inside [0.5, 2]",
           "all_bins": verdict(pd.Series(True, index=t.index)),
           "pooled_evaluated_bins": {}}
    ev = t[t["evaluated"]]
    if len(ev):
        n3, k3, n4, k4 = (int(ev[c].sum()) for c in ("n_dr3", "k_dr3", "n_dr4", "k_dr4"))
        out["pooled_evaluated_bins"] = {"n_dr3": n3, "k_dr3": k3, "n_dr4": n4, "k_dr4": k4, "share_dr3": k3 / n3, "share_dr4": k4 / n4, "ratio": (k4 / n4) / (k3 / n3) if k3 > 0 else None}
    if fit_range is not None:
        out["inside_sigma_fit_range"] = {"range": list(fit_range), **verdict(t["in_fit_range"])}
    out["bins"] = t.drop(columns=[c for c in ("in_fit_range",) if c in t and fit_range is None]).to_dict(orient="records")
    return out


def cstar_dr3(df: pd.DataFrame) -> np.ndarray:
    """DR3 C* = phot_bp_rp_excess_factor - f(BP-RP) (Riello+2021 Eq. 6 / Table 2, ``GaiaAssumptions('DR3')``); NaN where the colour or the excess factor is missing."""
    import gaia_assumptions as GA

    ga = GA.for_release("DR3")
    bprp = pd.to_numeric(df["bp_rp"], errors="coerce").to_numpy(float)
    exc = pd.to_numeric(df["phot_bp_rp_excess_factor"], errors="coerce").to_numpy(float)
    f = np.full(len(df), np.nan)
    ok = np.isfinite(bprp)
    f[ok] = [ga.cstar_correction(x) for x in bprp[ok]]
    return exc - f


def gate_pass_rates(c3, c4, groups) -> dict:
    """The |C*| < ``GATE_ABS_CSTAR`` pass rate of the same truth objects in DR3 and in DR4 (PREREG 3.2, the white-dwarf / hot-subdwarf gate), paired.

    ``c3``, ``c4`` = C* of each object in the two releases (NaN = no value), ``groups`` = the group label of each object ('WD', 'HS' or '').  Fixed here, before any value:
    the denominator is the objects matched in BOTH releases and a missing C* is NOT a pass (the gate then returns no evidence); the same rates over the objects with a C* in both are
    given beside it.  The verdict (DR4 rate >= DR3 rate - 2 points) is over the WD and HS objects together and is None ("not verified") with fewer than ``GATE_PAIR_MIN`` of them."""
    c3, c4, grp = np.asarray(c3, dtype=float), np.asarray(c4, dtype=float), np.asarray(groups, dtype=object)

    def one(sel) -> dict:
        a3, a4 = c3[sel], c4[sel]
        p3, p4 = np.isfinite(a3) & (np.abs(a3) < GATE_ABS_CSTAR), np.isfinite(a4) & (np.abs(a4) < GATE_ABS_CSTAR)
        n = int(sel.sum())
        fin = np.isfinite(a3) & np.isfinite(a4)
        nf = int(fin.sum())
        r3, r4 = (float(p3.mean()), float(p4.mean())) if n else (float("nan"), float("nan"))
        return {"n_matched_both": n, "n_without_cstar_dr3": int((~np.isfinite(a3)).sum()), "n_without_cstar_dr4": int((~np.isfinite(a4)).sum()),
                "pass_dr3": int(p3.sum()), "pass_dr4": int(p4.sum()), "rate_dr3": r3, "rate_dr4": r4, "difference": r4 - r3,
                "pairs": {"both": int((p3 & p4).sum()), "dr3_only": int((p3 & ~p4).sum()), "dr4_only": int((~p3 & p4).sum()), "neither": int((~p3 & ~p4).sum())},
                "with_cstar_in_both": {"n": nf, "rate_dr3": float(p3[fin].mean()) if nf else float("nan"), "rate_dr4": float(p4[fin].mean()) if nf else float("nan")}}

    union = np.isin(grp, ["WD", "HS"])
    out = {"union": one(union), "WD": one(grp == "WD"), "HS": one(grp == "HS")}
    n = out["union"]["n_matched_both"]
    if n < GATE_PAIR_MIN:
        out["verdict"] = {"passes": None, "reason": f"{n} WD / hot-subdwarf objects matched in both releases (< {GATE_PAIR_MIN}): not verified"}
    else:
        d = out["union"]["difference"]
        out["verdict"] = {"passes": bool(d >= -GATE_PASS_MARGIN - 1e-12), "reason": f"DR4 pass rate {out['union']['rate_dr4']:.4f} vs DR3 {out['union']['rate_dr3']:.4f} (difference {d:+.4f}; limit {-GATE_PASS_MARGIN:+.2f})"}
    return out


def truth_group(subclass) -> np.ndarray:
    """'WD' for the white-dwarf SDSS subclasses, 'HS' for the hot-subdwarf ones (sdO/sdB), '' for the rest."""
    sub = pd.Series(subclass).fillna("").astype(str)
    out = np.full(len(sub), "", dtype=object)
    out[sub.str.contains(WD_SUBCLASS).to_numpy()] = "WD"
    out[sub.str.contains(HS_SUBCLASS).to_numpy()] = "HS"
    return out


def ruwe_layers(cones: list[tuple[pd.DataFrame, pd.DataFrame]], strata: list[str]) -> list[dict]:
    """PREREG 3.3 (iii), report only: the share difference (DR4 > 1.158488 minus DR3 > 1.4, G <= 18, with a RUWE) per |b| stratum (8 signed strata), per |b| (4, both signs) and per sign of b,
    each with the numbers of sources behind it; no interval."""
    def lab(f):
        return [f(x) for x in strata]

    rows = []
    for kind, labels in (("stratum", lab(str)), ("abs_b", lab(lambda x: str(abs_b_of_stratum(x)))), ("sign", lab(lambda x: "north" if x.startswith("bp") else "south" if x.startswith("bm") else "?"))):
        for g in sorted(set(labels)):
            sub = [c for c, gg in zip(cones, labels) if gg == g]
            r = ruwe_share_difference(sub, n_boot=1)
            f = r["filter_rows"]
            rows.append({"kind": kind, "layer": g, "n_cones": r["n_cones"], "n_dr3": f["dr3_kept_by_filter"], "n_dr4": f["dr4_kept_by_filter"], "share_dr3": r["share_dr3"], "share_dr4": r["share_dr4"], "difference": r["difference"]})
    return rows


def cmd_door5(a) -> dict:
    """PREREG 3.2 doors (i), ADDENDUM 5h: the DR4 / DR3 ratio of the host-grouping 5-sigma flag share per G half-magnitude bin on the D2-B cones, with the ADOPTED sigma_C*(G) read from ``sigma.json``.

    DR4 C* = the archive UDF value of the cone's ``extras_cstar_udf`` file; DR3 C* = excess factor minus f(BP-RP); the DR3 sigma is Eq. 18; sources are ALL base rows of the cones (host grouping meets every Gaia source,
    not only the isolated clean stars of the fit)."""
    import gaia_assumptions as GA

    sig = json.loads(Path(a.sigma).read_text(encoding="utf-8"))
    if "fit" not in sig or "adoption" not in sig:
        raise SystemExit(f"{a.sigma} has no fit / adoption: sigma_C*(G) was not fitted there, the door check has nothing to apply")
    names = list(sig["cones_B"]["used"])
    f4, info4 = DG.read_scatter_sample(a.d2, names)
    f3, info3 = _read_dr3_for_reference(a.d2, info4["used"])
    use = [n for n in info4["used"] if n in set(info3["used"])]
    d4 = dict(zip(info4["used"], f4))
    d3 = dict(zip(info3["used"], f3))
    regions = read_pair_state(a.d2, required=False)
    b4, u4 = base_row_problems("DR4", use, [d4[n] for n in use], regions)
    b3, u3 = base_row_problems("DR3", use, [d3[n] for n in use], regions)
    stop_on_base_mismatch(b4 + b3)
    df4 = pd.concat([d4[n] for n in use], ignore_index=True)
    df3 = pd.concat([d3[n] for n in use], ignore_index=True)
    pred4 = predict_from_fit(sig["fit"])
    ga3 = GA.for_release("DR3")
    t4 = host5_counts(pd.to_numeric(df4["phot_g_mean_mag"], errors="coerce"), pd.to_numeric(df4["cstar_udf_dr4arg"], errors="coerce"), pred4)
    t3 = host5_counts(pd.to_numeric(df3["phot_g_mean_mag"], errors="coerce"), cstar_dr3(df3), lambda x: ga3.cstar_scatter(np.asarray(x, dtype=float)))
    out = {"sigma_json": str(a.sigma), "sigma_fit": sig["fit"], "sigma_adopted": bool(sig["adoption"]["adopted"]),
           "cones": {"used": use, "n": len(use), "dropped_dr4": info4["dropped"], "dropped_dr3": info3["dropped"], "not_in_both": [n for n in info4["used"] if n not in set(info3["used"])]},
           "n_sources": {"dr4_rows": int(len(df4)), "dr3_rows": int(len(df3)), "dr4_with_cstar_in_bins": int(t4["n"].sum()), "dr3_with_cstar_in_bins": int(t3["n"].sum())},
           "base_rows_checked": {"DR3": len(use) - len(u3), "DR4": len(use) - len(u4)}}
    out.update(host5_compare(t4, t3, fit_range=(float(DG.SCATTER_BIN_EDGES[0]), float(DG.SCATTER_BIN_EDGES[-1]))))
    return out


def cmd_doorwd(a) -> dict:
    """PREREG 3.2 doors (ii), ADDENDUM 5h: the |C*| < 0.6 pass rate of the D1 train truth white dwarfs and hot subdwarfs matched in both releases, DR4 against DR3."""
    sys.path.insert(0, str(V2 / "benchmark" / "split_key"))
    d1 = pd.read_csv(a.d1, low_memory=False)
    tr, info = _d1_train(d1)
    dr3 = pd.read_csv(a.d1_dr3, low_memory=False, usecols=["benchmark_id", "bp_rp", "E(BP/RP)"]).rename(columns={"E(BP/RP)": "phot_bp_rp_excess_factor"})
    truth = pd.read_csv(a.truth, low_memory=False, usecols=["benchmark_id", "truth_class", "subclass"])
    dup = {"d1_train": int(tr["benchmark_id"].duplicated().sum()), "dr3": int(dr3["benchmark_id"].duplicated().sum()), "truth": int(truth["benchmark_id"].duplicated().sum())}
    tr = tr.drop_duplicates("benchmark_id")
    both = tr[["benchmark_id", "phot_bp_rp_excess_factor_corr"]].merge(dr3.drop_duplicates("benchmark_id"), on="benchmark_id", how="inner").merge(truth.drop_duplicates("benchmark_id"), on="benchmark_id", how="left")
    both = both[both["truth_class"] == "STAR"]
    c3 = cstar_dr3(both)
    c4 = pd.to_numeric(both["phot_bp_rp_excess_factor_corr"], errors="coerce").to_numpy(float)
    grp = truth_group(both["subclass"])
    out = {"d1_split_info": info, "duplicates_dropped": dup, "n_train_matched_both_star": int(len(both)), "subclass_counts_in_groups": both.loc[grp != "", "subclass"].value_counts().to_dict(),
           "definitions": {"WD": WD_SUBCLASS.pattern, "HS": HS_SUBCLASS.pattern, "abs_cstar_max": GATE_ABS_CSTAR, "margin": GATE_PASS_MARGIN, "min_pairs": GATE_PAIR_MIN}}
    out.update(gate_pass_rates(c3, c4, grp))
    return out


def cmd_ruwelayers(a) -> dict:
    """PREREG 3.3 (iii), ADDENDUM 5h, report only: the RUWE (b) share difference per |b| layer of the D2 strata."""
    split = pd.read_csv(a.split)
    lab = split_labels(split)
    cones, strata, used, dropped = [], [], [], {}
    for n in split["name"]:
        c = read_pair_cone(a.d2, str(n))
        if c is None:
            dropped[str(n)] = "missing dr3 or dr4 file"
            continue
        cones.append(c)
        strata.append(lab[str(n)][1])
        used.append(str(n))
    if not cones:
        raise SystemExit(f"no cone of {len(split)} has both files: {dropped}")
    regions = read_pair_state(a.d2, required=False)
    b3, u3 = base_row_problems("DR3", used, [c[0] for c in cones], regions)
    b4, u4 = base_row_problems("DR4", used, [c[1] for c in cones], regions)
    stop_on_base_mismatch(b3 + b4)
    rows = ruwe_layers(cones, strata)
    pooled = ruwe_share_difference(cones, n_boot=1)
    return {"n_cones": len(cones), "dropped": dropped, "pooled_difference": pooled["difference"], "layers": rows,
            "base_rows_checked": {"DR3": len(used) - len(u3), "DR4": len(used) - len(u4)}}


def _train_lookup():
    import frozen_split as FS

    return FS.splitter("sdss_ground_truth")


TRUTH_QUALITY = "ZWARNING_0_SCIENCEPRIMARY"  # build_truth_sets.py: ground_truth.csv holds only SDSS ZWARNING = 0 and sciencePrimary


def _d1_train(d1: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """D1 objects of the frozen train split, without the truth objects inside an evaluation cone (``truth_in_evaluation``) [reading R13].

    'Spectral quality passed' holds by construction (``TRUTH_QUALITY``); with a ``truth_quality`` column the objects of another value are counted and reported, the run goes on."""
    sp = d1["benchmark_id"].map(_train_lookup())
    out = d1[sp == "train"]
    n_all = len(out)
    if "truth_in_evaluation" in out:
        out = out[~out["truth_in_evaluation"].astype(str).str.strip().str.lower().isin({"true", "1", "t"})]
    info = {"n_train": n_all, "n_train_without_evaluation_cones": len(out), "n_d1": len(d1)}
    if "truth_quality" in d1:
        other = d1["truth_quality"].astype(str).str.strip() != TRUTH_QUALITY
        info.update({"truth_quality_column": True, "n_d1_truth_quality_other": int(other.sum()), "n_train_truth_quality_other": int((out["truth_quality"].astype(str).str.strip() != TRUTH_QUALITY).sum())})
    else:
        info.update({"truth_quality_column": False, "truth_quality_note": f"no truth_quality column: the truth set is built from SDSS ZWARNING = 0 and sciencePrimary only ({TRUTH_QUALITY}), so the spectral quality of 3.4 holds by construction"})
    return out, info


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def read_final_d4(tarball: Path) -> tuple[pd.DataFrame, dict]:
    """The D4 table of the FINAL D4 run (ADDENDUM 5c supplement 7), read from the stored ``d4.tar.gz``.  The SHA-256 of the tarball is compared with ``D4_FINAL_TARBALL_SHA256`` BEFORE anything is read;
    a different tarball (the earlier resume run's, a re-packed one) stops the command and nothing is read.  The table must have as many data rows as the ``collection_state.json`` of the same tarball says.
    Returns the table and the comparison, which the result file and ``run_info.json`` (inputs with SHA-256) record."""
    import tarfile

    got = sha256_file(tarball)
    if got != D4_FINAL_TARBALL_SHA256:
        raise SystemExit(f"ADDENDUM 5c supplement 7: the D4 input {tarball} is not the stored tarball of the final D4 run {D4_FINAL_RUN} (SHA-256 {got}, expected {D4_FINAL_TARBALL_SHA256}); "
                         "nothing is read.  The table of the earlier resume run (without slab 36) is not used.")
    with tarfile.open(tarball) as t:
        files = {m.name.removeprefix("./"): m for m in t.getmembers() if m.isfile()}
        missing = [n for n in (D4_TABLE_MEMBER, D4_STATE_MEMBER) if n not in files]
        if missing:
            raise SystemExit(f"ADDENDUM 5c supplement 7: the tarball {tarball} has the expected SHA-256 but lacks {missing}; nothing is read.")
        state = json.load(t.extractfile(files[D4_STATE_MEMBER]))
        d4 = pd.read_csv(t.extractfile(files[D4_TABLE_MEMBER]), compression="gzip", low_memory=False)
    if state.get("rows") is None or len(d4) != state["rows"]:
        raise SystemExit(f"ADDENDUM 5c supplement 7: the D4 table has {len(d4)} data rows but the collection_state.json of the same tarball says {state.get('rows')}; no value is computed.")
    return d4, {"run": D4_FINAL_RUN, "tarball_sha256": got, "expected_sha256": D4_FINAL_TARBALL_SHA256, "sha256_matches": True, "table_member": D4_TABLE_MEMBER, "rows_in_table": int(len(d4)), "rows_in_state": int(state["rows"])}


def cmd_crf(a) -> dict:
    """3.4 / 3.5 and ADDENDUM 3 / 3b: ``crf_error_scale`` and the parallax zero point on D4 and on D1 train quasars; the C8 candidate table on the D1 train objects matched in both releases.
    G bins: the classifier's ``phot_g_mean_mag`` [reading R14].  D4 = the final run's table from its stored tarball, SHA-256 pinned [reading R15] (ADDENDUM 5c supplement 7)."""
    import gaia_assumptions as GA

    sys.path.insert(0, str(V2 / "benchmark" / "split_key"))
    d4, d4_input = read_final_d4(a.d4_tarball)
    out: dict = {"d4_input": d4_input, "d4": {"n": len(d4), "crf_error_scale": crf_error_scale(d4), "parallax": parallax_zero_point(d4)}}
    d1 = pd.read_csv(a.d1, low_memory=False)
    tr, info = _d1_train(d1)
    q = tr[tr["truth_class"] == "QSO"]
    d1_plx = parallax_zero_point(q)
    out["d1_train_qso"] = {"split_info": info, "n": len(q), "crf_error_scale": crf_error_scale(q), "parallax": d1_plx,
                           "consistency": d1_consistency(out["d4"]["parallax"]["total"]["mean"], (d1_plx["total"]["ci_lo"], d1_plx["total"]["ci_hi"]), d1_plx["total"]["mean"])}
    w4, w1 = out["d4"]["crf_error_scale"].get("mean_width"), out["d1_train_qso"]["crf_error_scale"].get("mean_width")
    out["total_width_difference_d4_minus_d1"] = None if w4 is None or w1 is None else float(w4 - w1)
    d3 = pd.read_csv(a.d1_dr3, low_memory=False)
    d3_train = d3[d3["benchmark_id"].map(_train_lookup()) == "train"]
    both = tr.merge(d3[["benchmark_id"] + [c for c in d3.columns if c in set(tr.columns) and c != "benchmark_id" and c not in ("truth_class",)]],
                    on="benchmark_id", suffixes=("", "__dr3"))
    d4m = both[[c for c in both.columns if not c.endswith("__dr3")]].reset_index(drop=True)
    d3m = both[["benchmark_id"] + [c for c in both.columns if c.endswith("__dr3")]].rename(columns=lambda c: c[:-5] if c.endswith("__dr3") else c).reset_index(drop=True)
    value = out["d4"]["crf_error_scale"]["value"]
    bias = d4m["tentative_parallax_bias"].to_numpy(float) if "tentative_parallax_bias" in d4m else np.full(len(d4m), np.nan)
    only4, only3 = tr[~tr["benchmark_id"].isin(d3["benchmark_id"])], d3_train[~d3_train["benchmark_id"].isin(d1["benchmark_id"])]
    out["c8"] = {"n_matched_both": len(d4m), "n_train_dropped_unmatched": int(len(tr) - len(d4m)), "k": value, "n_matched_dr4_only": len(only4), "n_matched_dr3_only": len(only3)}
    if value is None or out["d4"]["crf_error_scale"]["grade_dependent"]:
        out["c8"]["note"] = "no single crf_error_scale (no value or grade dependent): the C8 candidates need k; the decision goes to the evaluation session"
    else:
        shift4 = GA.for_release("DR4").parallax_shift(bias)
        out["c8"].update(choose_c8(d4m, d3m, d4m["truth_class"].to_numpy(), k=value, shift4=shift4))
        out["c8"]["supplement_r6"] = c8_supplement(d4m, d3m, d4m["truth_class"].to_numpy(), out["c8"]["table"], shift4=shift4)
        b4 = only4["tentative_parallax_bias"].to_numpy(float) if "tentative_parallax_bias" in only4 else np.full(len(only4), np.nan)
        out["c8"]["one_sided"] = one_sided_triggers(out["c8"]["table"], only4, only3, only4["truth_class"].to_numpy(), only3["truth_class"].to_numpy(), GA.for_release("DR4").parallax_shift(b4))
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="what", required=True)
    d = sub.add_parser("density")
    d.add_argument("--d3", type=Path, required=True)
    d.add_argument("--regions", type=Path, default=HERE / "regions_criteria_d3.csv")
    d.add_argument("--stored", type=Path, default=HERE / "criteria_d3_stored_dr3.csv")
    d.add_argument("--out", type=Path, required=True)
    for name in ("sigma", "ruwe", "extras"):
        x = sub.add_parser(name)
        x.add_argument("--d2", type=Path, required=True)
        x.add_argument("--split", type=Path, default=HERE / "criteria_d2_split.csv")
        x.add_argument("--out", type=Path, required=True)
    u = sub.add_parser("d1unmatched")
    u.add_argument("--d1-dir", type=Path, required=True, help="the unpacked d1.tar.gz of the D1 run (match_report.csv, unmatched.csv, collection_state.json)")
    u.add_argument("--out", type=Path, required=True)
    c = sub.add_parser("crf", allow_abbrev=False)  # no abbreviation: an old ``--d4 FILE`` (a CSV) must fail loudly, not be read as ``--d4-tarball``
    c.add_argument("--d4-tarball", type=Path, required=True, help=f"the stored d4.tar.gz of the FINAL D4 run {D4_FINAL_RUN} (SHA-256 {D4_FINAL_TARBALL_SHA256[:8]}..., compared before anything is read)")
    c.add_argument("--d1", type=Path, required=True, help="gaia_dr4_trd.csv.gz of collect_dr4_truth_features.py")
    c.add_argument("--d1-dr3", type=Path, required=True, help="benchmark/catalog_features/gaia_dr3_trd.csv.gz (the DR3 stored features of the same truth objects)")
    c.add_argument("--out", type=Path, required=True)
    d5 = sub.add_parser("door5")
    d5.add_argument("--d2", type=Path, required=True)
    d5.add_argument("--sigma", type=Path, required=True, help="the sigma.json of the sigma command (the adopted sigma_C*(G) and the B cones it was judged on)")
    d5.add_argument("--out", type=Path, required=True)
    dw = sub.add_parser("doorwd")
    dw.add_argument("--d1", type=Path, required=True, help="gaia_dr4_trd.csv.gz of collect_dr4_truth_features.py")
    dw.add_argument("--d1-dr3", type=Path, required=True, help="benchmark/catalog_features/gaia_dr3_trd.csv.gz")
    dw.add_argument("--truth", type=Path, default=V2 / "benchmark" / "truth_data" / "ground_truth.csv")
    dw.add_argument("--out", type=Path, required=True)
    rl = sub.add_parser("ruwelayers")
    rl.add_argument("--d2", type=Path, required=True)
    rl.add_argument("--split", type=Path, default=HERE / "criteria_d2_split.csv")
    rl.add_argument("--out", type=Path, required=True)
    sub.add_parser("readings")
    a = ap.parse_args()
    if a.what == "readings":
        print(json.dumps(READINGS, indent=2))
        return 0
    import run_info as RI

    t0 = RI.start()
    a.out.mkdir(parents=True, exist_ok=True)
    if a.what == "density":
        result, inputs, note = cmd_density(a), [a.regions, a.stored, *pair_state_files(a.d3)], "PREREG_DR4_CRITERIA 3.1 density reference; ADDENDUM 5e (+ supplements 1-3)"
    elif a.what == "sigma":
        result, inputs, note = cmd_sigma(a), [a.split, *pair_state_files(a.d2)], "PREREG_DR4_CRITERIA 3.2 sigma_C*(G) and ADDENDUM 5d"
    elif a.what == "extras":
        result, inputs, note = cmd_extras(a), [a.split, *pair_state_files(a.d2)], "ADDENDUM 5d: removal list from the state files only"
    elif a.what == "ruwe":
        result, inputs, note = cmd_ruwe(a), [a.split, *pair_state_files(a.d2)], "PREREG_DR4_CRITERIA 3.3 RUWE (b) and ADDENDUM 5d"
    elif a.what == "door5":
        result, inputs, note = cmd_door5(a), [a.sigma, *pair_state_files(a.d2)], "PREREG_DR4_CRITERIA 3.2 doors (i), ADDENDUM 5h: host-grouping 5-sigma flag share DR4/DR3 per G bin"
    elif a.what == "doorwd":
        result, inputs, note = cmd_doorwd(a), [a.d1, a.d1_dr3, a.truth], "PREREG_DR4_CRITERIA 3.2 doors (ii), ADDENDUM 5h: |C*| < 0.6 pass rate of D1 train WD and hot subdwarfs, DR4 vs DR3"
    elif a.what == "ruwelayers":
        result, inputs, note = cmd_ruwelayers(a), [a.split, *pair_state_files(a.d2)], "PREREG_DR4_CRITERIA 3.3 (iii), ADDENDUM 5h: RUWE (b) share difference per |b| layer (report only)"
    elif a.what == "d1unmatched":
        result, inputs, note = cmd_d1unmatched(a), [a.d1_dir / "match_report.csv", a.d1_dir / "unmatched.csv", a.d1_dir / "collection_state.json"], "ADDENDUM 5f (d): composition of the D1 truth objects without a DR4 match"
    else:
        result, inputs, note = cmd_crf(a), [a.d4_tarball, a.d1, a.d1_dr3], "PREREG_DR4_CRITERIA 3.4 / 3.5 and ADDENDUM 3b; D4 = the final run's tarball (ADDENDUM 5c supplement 7)"
    _write(a.out, f"{a.what}.json", _strip(result))
    print(json.dumps(_strip(result), indent=2, default=str))
    RI.write(a.out, inputs=inputs, t0=t0, note=note, status="ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
