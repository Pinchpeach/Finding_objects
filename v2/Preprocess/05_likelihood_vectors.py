#!/usr/bin/env python3
"""Stage 5: fuse coarse evidence into STAR/GALAXY/QSO scores.

Fusion is a linear log-odds model: each evidence item contributes
``w[rule:class][target] * logit(score)`` to every coarse class.  Without a
fitted model the weights are the hand-set priors in ``WEIGHT`` applied to the
item's target group, and the outputs are normalized evidence scores, not
calibrated probabilities.  When ``fusion_weights.json`` exists, weights for
evidence keys with independent training support (benchmark train split) are
replaced by fitted multinomial-logistic coefficients, and the abstention
threshold is the one chosen on the calibration split; keys without support
keep their prior weights.  See v2/benchmark/fit_fusion_weights.py.

Hybrid fusion (2.25.0): when the model names a ``gbm`` tree file, the fitted
part is a gradient-boosted tree model over the same supported keys (absent
evidence = missing, not 0), so evidence can interact -- e.g. a colour can
count differently for resolved and unresolved sources, which a linear sum
cannot express.  Unsupported keys are still added with their prior weights
on top of the trees' log-odds.  The result is blended (geometric mean,
weight ``blend``) with the linear model of the same fit.  The trees are
evaluated with numpy only (``ls_gbm.raw_scores``), as for LS-GBM-001.
"""

from __future__ import annotations
import argparse, json, math, os
from pathlib import Path
import numpy as np
import pandas as pd
import importlib.util as _tio_u

_tio_s = _tio_u.spec_from_file_location(
    "v2_table_io", Path(__file__).resolve().parents[1] / "Preprocess" / "table_io.py"
)
TABLE_IO = _tio_u.module_from_spec(_tio_s)
_tio_s.loader.exec_module(TABLE_IO)
_gbm_s = _tio_u.spec_from_file_location("v2_ls_gbm_trees", Path(__file__).resolve().parent / "ls_gbm.py")
TREES = _tio_u.module_from_spec(_gbm_s)
_gbm_s.loader.exec_module(TREES)
_qo_s = _tio_u.spec_from_file_location("v2_qso_options", Path(__file__).resolve().parent / "qso_options.py")
QSO_OPT = _tio_u.module_from_spec(_qo_s)
_qo_s.loader.exec_module(QSO_OPT)
_nir_s = _tio_u.spec_from_file_location("v2_nir_star", Path(__file__).resolve().parent / "nir_star.py")
NIR = _tio_u.module_from_spec(_nir_s)
_nir_s.loader.exec_module(NIR)
_bgs_s = _tio_u.spec_from_file_location("v2_bgs_galaxy", Path(__file__).resolve().parent / "bgs_galaxy.py")
BGS = _tio_u.module_from_spec(_bgs_s)
_bgs_s.loader.exec_module(BGS)
_sp_s = _tio_u.spec_from_file_location("v2_sparse_priors", Path(__file__).resolve().parent / "sparse_priors.py")
SPARSE = _tio_u.module_from_spec(_sp_s)
_sp_s.loader.exec_module(SPARSE)
_fp_s = _tio_u.spec_from_file_location("v2_faint_class_prior", Path(__file__).resolve().parent / "faint_class_prior.py")
FAINT = _tio_u.module_from_spec(_fp_s)
_fp_s.loader.exec_module(FAINT)
_ah_s = _tio_u.spec_from_file_location("v2_agn_host", Path(__file__).resolve().parent / "agn_host.py")
AGN_HOST = _tio_u.module_from_spec(_ah_s)
_ah_s.loader.exec_module(AGN_HOST)
_ll_s = _tio_u.spec_from_file_location("v2_lowlat_qso", Path(__file__).resolve().parent / "lowlat_qso.py")
LOWLAT = _tio_u.module_from_spec(_ll_s)
_ll_s.loader.exec_module(LOWLAT)
_cg_s = _tio_u.spec_from_file_location("v2_coarse_gbm", Path(__file__).resolve().parent / "coarse_gbm.py")
COARSE_GBM = _tio_u.module_from_spec(_cg_s)
_cg_s.loader.exec_module(COARSE_GBM)
_cp_s = _tio_u.spec_from_file_location("v2_class_prior", Path(__file__).resolve().parent / "class_prior.py")
CLASS_PRIOR = _tio_u.module_from_spec(_cp_s)
_cp_s.loader.exec_module(CLASS_PRIOR)
_ga_s = _tio_u.spec_from_file_location("v2_gaia_assumptions", Path(__file__).resolve().parent / "gaia_assumptions.py")
GA = _tio_u.module_from_spec(_ga_s)  # Gaia release constants (2.60.6)
_ga_s.loader.exec_module(GA)
# Coarse model (2.51.0, coarse_gbm.py): "fusion" = rule fusion (linear + trees
# over evidence scores); "gbm" = one gradient-boosted model on the measured
# quantities for every object without a catalogue label, the rule fusion where
# a spectroscopic / literature label exists (lookup vs inference, review 7.2).
COARSE_MODEL = os.environ.get("V2_COARSE_MODEL", "fusion").strip().lower()
CATALOG_LABEL_RULES = ("SPC-", "SIMBAD-TYPE", "NED-TYPE", "SGA-")
# Literature compilations (2.54.0).  An object whose only evidence is a NED or
# SIMBAD type has no measurement behind its class: the fused value was the
# fixed prior weight of a catalogue label (e.g. 0.80 for every NED-only QSO,
# 241 objects of a 2' COSMOS search, mostly JWST high-z candidates without
# any measurement in the collected surveys).  NED and SIMBAD types are
# heterogeneous literature assignments, not a calibrated classifier (NED:
# Mazzarella et al. 2007; SIMBAD: Wenger et al. 2000), so such a class is
# reported as a literature label without a probability.
LITERATURE_LABEL_RULES = ("NED-TYPE", "SIMBAD-TYPE")
LITERATURE_STATUS = "LITERATURE_LABEL"
LITERATURE_BASIS = "literature type only (NED / SIMBAD), no measurement"
CLASSES = ("STAR", "GALAXY", "QSO")
WEIGHT = {"direct_probability": 1.0, "catalog_label": 1.5, "continuous_score": 0.35, "binary_evidence": 0.35}
MIN_CONFIDENCE = 0.50
MIN_MARGIN = 0.10
# EXTRAGALACTIC (astrometric null, mid-IR AGN colour) cannot separate
# galaxies from quasars; POINT_SOURCE (unresolved morphology) cannot separate
# stars from quasars. Together they single out QSO.
GROUPS = {"EXTRAGALACTIC": ("GALAXY", "QSO"), "POINT_SOURCE": ("STAR", "QSO")}
# Inside a large galaxy's D26 ellipse, survey detections are mostly pieces of
# that galaxy (HII regions, arms) rather than independent objects; only a
# Gaia-confirmed foreground star is classified there.
HOST_RADIUS = 1.0
# Minimum independent objects (with evidence, outside large-galaxy hosts) needed
# to re-estimate the field's class mix.
FIELD_PRIOR_MIN_OBJECTS = 50
CONFLICT_RESOLVED_P = 0.99
# The BGS Gaia galaxy test (bgs_galaxy.py) does not overrule evidence that
# already classifies at this probability.
BGS_KEEP_P = 0.9
MEMBER_CATALOG = "MYStIX MPCM"
MEMBER_P = 0.95
MEMBER_BASIS = "young-star membership (MYStIX)"
# A Gaia parallax or proper motion measured at >= 10 sigma is physically
# incompatible with a galaxy or a quasar: Gaia DR3 quasars scatter about
# zero with normalised parallax/proper-motion widths of ~1.05-1.1
# (Lindegren et al. 2021, A&A 649, A2; Gaia-CRF3, Klioner et al. 2022), so
# 10 sigma stays decisive even if the faint-end errors are underestimated by
# ~1.5 (El-Badry, Rix & Heintz 2021). Benchmarks: of the objects at >= 10
# sigma, 99.6% (SDSS, n = 2989) and 99.0% (DESI, n = 518) are spectroscopic
# stars; the rest are mis-associations already predicted STAR. Such an object
# is classified STAR even when other (photometric) evidence conflicts.
DECISIVE_MOTION_SIGMA = 10.0
DECISIVE_MIN_RELIABILITY = 0.8  # Gaia astrometry quality (RUWE <= ~1.75) and association
# V2_FUSION_WEIGHTS: alternative fitted model for experiments (2.51.0 A/B)
MODEL_PATH = Path(os.environ.get("V2_FUSION_WEIGHTS") or Path(__file__).resolve().parent / "fusion_weights.json")
# Stage-4 rules measuring a significant Gaia parallax / proper motion.
GAIA_MOTION_RULES = frozenset({"AST-GAL-001", "AST-GAL-002"})


def _or1(v):
    return 1.0 if v is None else v


def evidence_features(items):
    """Map evidence items to {"RULE:CLASS": logit(score)} plus their kinds."""
    x = {}
    kinds = {}
    for e in items:
        c = e.get("class")
        if e.get("kind") == "linear_feature":
            # Continuous feature (e.g. a colour): enters the model linearly and
            # carries weight only when a fitted model provides one.
            try:
                x[f"{e.get('rule_id')}:{c}"] = float(e.get("value"))
                kinds[f"{e.get('rule_id')}:{c}"] = "linear_feature"
            except (TypeError, ValueError):
                pass
            continue
        if c in {"WD", "BINARY"}:
            c = "STAR"
        if c not in GROUPS and c not in CLASSES:
            continue
        # Reliability discounts the evidence in log-odds space: weight x
        # logit(raw score).  Folding it into the score instead (logit of
        # raw x reliability) turns an unreliable claim into strong evidence
        # *against* the class (a resolved Tractor model with near-zero
        # association reliability gave p_star = 1.00 for galaxies).
        try:
            raw = e.get("raw_score")
            if raw is not None:
                r = min(max(float(raw), 0.01), 0.99)
                rel = float(_or1(e.get("reliability"))) * float(_or1(e.get("association_reliability")))
                v = max(0.0, min(1.0, rel)) * math.log(r / (1 - r))
            else:
                s = min(max(float(e.get("score", 0)), 0.01), 0.99)
                v = math.log(s / (1 - s))
        except (TypeError, ValueError):
            continue
        key = f"{e.get('rule_id')}:{c}"
        x[key] = x.get(key, 0.0) + v
        kinds[key] = e.get("kind")
    return x, kinds


def prior_coef(key, kind):
    if kind == "linear_feature":
        return {t: 0.0 for t in CLASSES}
    c = key.rsplit(":", 1)[1]
    w = WEIGHT.get(kind, 0.25)
    return {t: (w if t in GROUPS.get(c, (c,)) else 0.0) for t in CLASSES}


def load_model(path=MODEL_PATH):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def _add_prior(logit, key, kind, v):
    """Unfitted rules are one-sided support: a low-confidence claim (e.g. a
    catalogue label with poor association reliability) is weak support, not
    evidence against the class."""
    w = prior_coef(key, kind)
    v = max(v, 0.0)
    for t in CLASSES:
        logit[t] += w.get(t, 0.0) * v


def fuse(items, model=None):
    return _fuse_linear(*evidence_features(items), model)


# Continuous features of these rules are never the only evidence of a
# training object: every benchmark object has optical photometry, and the
# augmentation that drops LS/PS1 drops WISE with them.  An AllWISE-only
# source with just its colours is therefore outside the fitted range (the
# trees called most such sources in a b = -10 deg open cluster GALAXY,
# 2.44.0 field run), so these features add to the class odds but do not
# make an object "with evidence"; the sparse priors handle it instead.
SUPPORT_ONLY_RULES = ("WISE-COLOR-001:",)


def _strong_classes(items) -> set:
    """Classes claimed by strong (score >= 0.8) non-soft evidence, as the conflict test of run()."""
    strong = set()
    for e in items:
        c = e.get("class")
        if c in {"WD", "BINARY"}:
            c = "STAR"
        try:
            s = float(e.get("score", 0))
        except (TypeError, ValueError):
            s = 0
        if c in CLASSES and s >= 0.8 and not str(e.get("rule_id", "")).endswith(("-CKNN-001", "-GBM-001")):
            strong.add(c)
    return strong


def literature_only(item_lists, basis) -> np.ndarray:
    """Objects whose evidence is only NED / SIMBAD types and whose label came
    from the fused evidence (not from a measurement rule such as the 2MASS
    counts, the BGS Gaia test or MYStIX membership)."""
    return np.array(
        [
            bool(items)
            and b == "evidence"
            and all(str(e.get("rule_id", "")).startswith(LITERATURE_LABEL_RULES) for e in items)
            for items, b in zip(item_lists, basis)
        ],
        dtype=bool,
    )


def _counts(key, kind, fitted):
    if kind != "linear_feature":
        return 1
    return int(fitted and not key.startswith(SUPPORT_ONLY_RULES))


def _fuse_linear(x, kinds, model):
    """Linear log-odds fusion of ``evidence_features`` output."""
    coef = (model or {}).get("coef", {})
    # The fitted intercept is the baseline of the fitted feature set; with
    # none of those features present (e.g. only SIMBAD/NED labels, which use
    # prior weights) it would be an extrapolation, so equal odds are used.
    fitted = any(k in coef for k in x)
    logit = {c: float((model or {}).get("intercept", {}).get(c, 0.0)) if fitted else 0.0 for c in CLASSES}
    used = 0
    for key, v in x.items():
        w = coef.get(key)
        if w is None:
            _add_prior(logit, key, kinds[key], v)
        else:
            for t in CLASSES:
                logit[t] += w.get(t, 0.0) * v
        # A continuous feature without a fitted weight carries no evidence.
        used += _counts(key, kinds[key], key in coef)
    return _softmax(logit), used


def _softmax(logit):
    m = max(logit.values())
    p = {c: math.exp(v - m) for c, v in logit.items()}
    z = sum(p.values())
    return {c: p[c] / z for c in CLASSES}


def _gbm(model, base_dir=None):
    """(spec, trees, class order) of the model's tree part, or None (no tree
    file: the linear coefficients of the same fit are used instead)."""
    g = (model or {}).get("gbm")
    if not g:
        return None
    trees = TREES.load_model(str(Path(base_dir or MODEL_PATH.parent) / g["file"]))
    if trees is None:
        return None
    names = [str(c) for c in trees["classes"]]
    return g, trees, [names.index(c) for c in CLASSES]


def fuse_many(item_lists, model=None, base_dir=None):
    """``fuse`` for many objects; the tree part is evaluated in one batch."""
    gb = _gbm(model, base_dir)
    if gb is None:
        return [fuse(items, model) for items in item_lists]
    spec, trees, order = gb
    keys = spec["keys"]
    col = {k: j for j, k in enumerate(keys)}
    feats = [evidence_features(items) for items in item_lists]
    X = np.full((len(feats), len(keys)), np.nan)
    for r, (x, _) in enumerate(feats):
        for k, v in x.items():
            j = col.get(k)
            if j is not None:
                X[r, j] = v
    fitted = np.isfinite(X).any(axis=1)
    Z = np.zeros((len(feats), len(CLASSES)))
    if fitted.any():
        Z[fitted] = TREES.raw_scores(X[fitted], trees)[:, order] / float(spec.get("temperature", 1.0))
    a = float(spec.get("blend", 1.0))
    out = []
    for r, (x, kinds) in enumerate(feats):
        # Without any supported key the trees' baseline would be an
        # extrapolation (as the linear intercept), so odds start equal.
        logit = dict(zip(CLASSES, Z[r] if fitted[r] else np.zeros(len(CLASSES))))
        used = 0
        for key, v in x.items():
            if key in col:
                used += _counts(key, kinds[key], True)
                continue
            _add_prior(logit, key, kinds[key], v)
            used += int(kinds[key] != "linear_feature")
        p = _softmax(logit)
        if a < 1.0:
            # Geometric mean with the sign-constrained linear model of the same
            # fit (product of experts): the trees add interactions, the linear
            # part keeps its predictable direction for evidence combinations
            # rare in training (Gaia-only faint stars, 2.25.0 measurement).
            q, _ = _fuse_linear(x, kinds, model)
            p = _softmax({c: (1 - a) * math.log(max(q[c], 1e-300)) + a * math.log(max(p[c], 1e-300)) for c in CLASSES})
        out.append((p, used))
    return out


# Astrometry of a source whose Gaia BP/RP flux excess is > 5 sigma from that
# of an isolated point source (Riello et al. 2021 C*; ``cstar_sigma`` from
# Stage 4) belongs to an extended or blended source -- e.g. a galaxy nucleus,
# where spurious 14-sigma "proper motions" occur (NGC 4522, 2.22.0) -- and is
# not used to override the in-galaxy status or the fusion.
CSTAR_MAX_SIGMA = 5.0


# Inside bright nebulae C* is raised by the nebular background, not by a
# spurious solution.  Rybizki et al. (2022, MNRAS 510, 2597) trained a
# classifier on Gaia's own astrometric quality columns that separates good from
# spurious solutions with 99.3 % purity and 97.3 % completeness; with
# fidelity_v2 >= FIDELITY_MIN (their strict example cut) the astrometry is
# used whatever C* (2.42.0).
FIDELITY_MIN = 0.9


def _point_like(e):
    try:
        if float(e.get("fidelity")) >= FIDELITY_MIN:
            return True
    except (TypeError, ValueError):
        pass
    try:
        return float(e.get("cstar_sigma")) <= CSTAR_MAX_SIGMA
    except (TypeError, ValueError):
        return True  # not measured: keep the old behaviour


def _gaia_foreground_star(items):
    """Significant Gaia parallax or proper motion (S/N >= 5; Stage-4 score >= 0.5)
    of a point-like source."""
    return any(
        e.get("rule_id") in GAIA_MOTION_RULES and float(e.get("raw_score", 0)) >= 0.5 and _point_like(e) for e in items
    )


# The C* gate guards against spurious *proper motions* of blended or
# extended sources (the NGC 4522 nucleus, 2.22.0).  Inside bright nebulae
# (ONC, M8) the BP/RP excess of genuine young stars is raised by the nebular
# background, so C* > 5 there too, and the gate hid their parallaxes
# (200-region validation, 2026-10-24: ONC 64 % correct, 27 % UNKNOWN).  A
# parallax at >= 15 sigma is kept decisive whatever C*: of the 152 C*-failing
# truth objects with such a parallax (reliability and association >= 0.8),
# 151 are spectroscopic stars (the other, a galaxy, was UNKNOWN before), and
# the Gaia quasar parallaxes scatter with a width of ~1.1 (Lindegren et al.
# 2021), so 15 sigma also covers an error underestimate of ~1.5 for blended
# faint sources (El-Badry, Rix & Heintz 2021; Fabricius et al. 2021, A&A
# 649, A5).  Proper motion keeps the C* gate.
DECISIVE_PARALLAX_NONPOINT_SIGMA = 15.0


def _decisive_motion(items):
    """Gaia parallax or proper motion at >= DECISIVE_MOTION_SIGMA with a good
    astrometric solution and a reliable association (a parallax of a
    non-point-like source only at >= DECISIVE_PARALLAX_NONPOINT_SIGMA)."""
    for e in items:
        if e.get("rule_id") not in GAIA_MOTION_RULES:
            continue
        if _point_like(e):
            need = DECISIVE_MOTION_SIGMA
        elif e.get("rule_id") == "AST-GAL-001":
            need = DECISIVE_PARALLAX_NONPOINT_SIGMA
        else:
            continue
        try:
            if (
                float(e.get("value")) >= need
                and float(e.get("reliability", 0)) >= DECISIVE_MIN_RELIABILITY
                and float(e.get("association_reliability", 0)) >= DECISIVE_MIN_RELIABILITY
            ):
                return True
        except (TypeError, ValueError):
            continue
    return False


UNRELIABLE_ASTROMETRY_COLUMN = "gaia_dr3__unreliable_astrometry"
_NOT_UNRELIABLE = GA.NOT_UNRELIABLE  # one copy with Stage 4's AST-GAL gate (gaia_assumptions.astrometry_flag_is_false)


def decisive_gate(df: pd.DataFrame) -> np.ndarray:
    """Per row: may the decisive-motion rule fire (Gaia DR4, PREREG_DR4_CRITERIA 3.4 candidate 0, chosen 2026-12-07)?

    On a release with ``decisive_motion_requires_reliable_astrometry`` (DR4) the rule needs the row's ``unreliable_astrometry`` flag to be False; True and
    null do not pass (a flagged or unflagged-because-missing solution cannot settle a class by itself).  DR3 has no such flag: every row passes, so the DR3
    result does not change.  A DR4 table without the column cannot be gated and passes unchanged -- the same reading as the measurement tool
    (``fix_dr4_values.gate_zero``).  The significance condition itself (10 sigma point-like, 15 sigma for a non-point parallax) is not touched, and no error scale or floor is
    added: candidate 0 alone met both pre-registered conditions (false triggers on true galaxies and quasars <= DR3 + 0.1 pp, true-star triggers >= 0.95 of DR3's)."""
    n = len(df)
    ga = GA.for_values(df["gaia_dr3__gaia_release"] if "gaia_dr3__gaia_release" in df else None)
    if not ga.decisive_motion_requires_reliable_astrometry or UNRELIABLE_ASTROMETRY_COLUMN not in df:
        return np.ones(n, dtype=bool)
    return df[UNRELIABLE_ASTROMETRY_COLUMN].astype(str).str.strip().str.lower().isin(_NOT_UNRELIABLE).to_numpy(bool)


def _spectroscopic_qso(items):
    """Pipeline spectral class QSO at this position (SPC-SDSS-003, SPC-DESI-003, SPC-LAMOST-003)."""
    return any(
        str(e.get("rule_id", "")).startswith("SPC-") and e.get("class") == "QSO" and float(e.get("raw_score", 0) or 0) >= 0.5
        for e in items
    )


def _literature_qso(items):
    """Class QSO from a NED / SIMBAD physical type (NED-TYPE-001, SIMBAD-TYPE-001), the evidence of an object the surveys do not list (lit_keep)."""
    return any(
        e.get("rule_id") in ("NED-TYPE-001", "SIMBAD-TYPE-001") and e.get("class") == "QSO" and float(e.get("raw_score", 0) or 0) >= 0.5 for e in items
    )


def _spectroscopic(items):
    """Pipeline spectral class of this position (SPC-* rules, e.g. SDSS
    CLASS with ZWARNING == 0; Bolton et al. 2012, AJ 144, 144).  A spectrum
    classifies the light in its own fibre, so it stays valid inside a large
    galaxy: the nucleus or an HII region gives GALAXY, a foreground star STAR."""
    return any(str(e.get("rule_id", "")).startswith("SPC-") and float(e.get("raw_score", 0) or 0) >= 0.5 for e in items)


def _atlas_galaxy(items):
    """The object is itself a Siena Galaxy Atlas 2020 galaxy (SGA-001).  The
    atlas fits overlapping large galaxies together as groups (Moustakas et al.
    2023, ApJS 269, 3, sec. 3), so an atlas galaxy inside a neighbour's D26
    ellipse is a pair or group member, not a piece of that neighbour (2.45.0:
    in the 2.44.0 independent fields 19 of 801 atlas rows were left UNKNOWN
    this way, and the 11 truth objects grouped under them with them)."""
    return any(e.get("rule_id") == "SGA-001" and e.get("class") == "GALAXY" for e in items)


def estimate_field_prior(P, train_prior, iters=200, tol=1e-7):
    """EM re-estimation of class priors under label shift.

    Saerens, Latinne & Decaestecker (2002, Neural Computation 14, 21): with
    posteriors calibrated under ``train_prior``, iterate
    pi <- mean_i p_i(pi), p_i(pi) ~ p_i * pi / train_prior.
    """
    base = np.asarray(train_prior, dtype=float)
    pi = base.copy()
    for _ in range(iters):
        Q = P * pi / base
        Q /= Q.sum(axis=1, keepdims=True)
        new = Q.mean(axis=0)
        done = np.abs(new - pi).max() < tol
        pi = new
        if done:
            break
    return pi


# Galactic-latitude class prior (2.35.0).  The fusion was trained and tested
# on SDSS/DESI objects, none of them at |b| < 10 deg and 21 of 23,000 at
# |b| < 20 deg, so it assumes high-latitude class odds.  Toward the plane the
# star counts rise roughly as csc|b| (plane-parallel disc; Bahcall & Soneira
# 1980) while extragalactic counts fall (extinction), and Gaia's
# zero-motion/zero-parallax test passes distant disc stars, most of all toward
# the anticentre: a field at l = 182, b = +2 had 616 "QSO" among G ~ 20 stars
# (2026-10-21).  Gaia DR3 source classification uses a class prior that varies
# with latitude for this reason (Hughes, Bailer-Jones & Jamal 2022, A&A 668,
# A99; Bailer-Jones et al. 2024), and quasar catalogues cut |sin b| <= 0.1.
# Here the GALAXY and QSO odds are scaled by the star-count ratio
# sin|b| / sin(20 deg) below 20 deg (extinction ignored, i.e. conservative);
# at |b| >= 20 deg, where all benchmarks lie, nothing changes.
LATITUDE_PRIOR_DEG = 20.0


def latitude_factor(df: pd.DataFrame) -> np.ndarray:
    """Per-row factor (0, 1] on the GALAXY and QSO odds from Galactic latitude; 1 without a position."""
    ra = pd.to_numeric(df.get("ra", pd.Series(np.nan, index=df.index)), errors="coerce").to_numpy(float)
    dec = pd.to_numeric(df.get("dec", pd.Series(np.nan, index=df.index)), errors="coerce").to_numpy(float)
    a, d = np.radians(ra), np.radians(dec)
    # sin b = n_gp . r, north Galactic pole at ICRS (192.85948, +27.12825) deg
    # (Hipparcos catalogue, ESA 1997, vol. 1 sec. 1.5.3)
    sinb = np.abs(-0.867666135683 * np.cos(d) * np.cos(a) - 0.198076389613 * np.cos(d) * np.sin(a) + 0.455983794521 * np.sin(d))
    f = np.minimum(1.0, sinb / np.sin(np.radians(LATITUDE_PRIOR_DEG)))
    return np.where(np.isfinite(f), np.maximum(f, 1e-3), 1.0)


# Magellanic Cloud prior (2.37.0).  Inside the LMC and SMC the star counts
# reach 10^6 deg^-2 (Gaia DR3 sources in the 200-region validation: lmc_bar
# 1.3e6, smc_bar 1.1e6) against ~10^4 at the same latitudes elsewhere, while
# background quasars stay at ~10^2 deg^-2, so a photometric QSO there is
# almost always a faint Cloud star: the blind run predicted 2,900-5,900 QSO
# per 6' field (~10^5 deg^-2).  Gaia DR3 meets the same contamination: 38 %
# of its DSC quasar labels lie in the LMC and 6.4 % in the SMC (Delchambre et
# al. 2023, A&A 674, A31), and excluding generous regions around the Clouds
# removes 41 % of the 6.6 million qso_candidates (Gaia Collaboration,
# Bailer-Jones et al. 2023, A&A 674, A41); Quaia adds a G-W1 / W1-W2 cut
# against Cloud stars (Storey-Fisher et al. 2024, ApJ 964, 69).  Behind the
# Clouds there are ~25 quasars deg^-2 at I < 20 against > 10^6 stars deg^-2
# (Kozlowski et al. 2013, ApJ 775, 92).  (Corrected in 2.37.1; checked
# against the papers' text, v2/LITERATURE_QSO.md.)
# Two factors on the GALAXY and QSO odds, never above 1:
#   * prior: the local star-count excess rho_ref / rho(R), rho(R) =
#     rho0 exp(-R / h), fitted to the Gaia counts of the 11 Cloud fields
#     (LMC rho0 = 1.2e6, h = 1.97 deg; SMC 1.09e6, 0.66 deg; scatter 0.2 dex)
#     with rho_ref the median count of the |b| = 25-35 (LMC, b = -33) and
#     35-45 deg (SMC, b = -44) fields away from the Clouds (1.2e4, 6.6e3).
#     It reaches 1 at R = 9.1 deg (LMC) and 3.4 deg (SMC), the usual extent
#     of their discs;
#   * proper motion: the likelihood ratio of the Gaia proper motion under
#     "Cloud member" (systemic motion with an internal spread) and
#     "background source" (zero; errors scaled by 1.1 as for Gaia-CRF3
#     quasars, Lindegren et al. 2021).  Systemic motions (mas/yr): the
#     linear fits at the Clouds' centres of Gaia Collaboration, Luri et al.
#     2021 (A&A 649, A7, Table 4; checked against the paper text, 2.38.0):
#     LMC (1.871, 0.391), SMC (0.686, -1.237); spreads 0.4 (LMC disc
#     rotation ~0.3 mas/yr at 50 kpc; their LMC sample sigma 0.45/0.64) and
#     0.3 (SMC sample sigma 0.37/0.30).  2.37.0 used (1.88, 0.31) and
#     (0.82, -1.21) from the range of DR1-EDR3/HST values.
#     A motion consistent with zero but not with the Cloud (bright
#     quasars) raises the odds again, at most back to the fusion's.
MAGELLANIC = (
    # name, centre (deg), rho0, scale length (deg), rho_ref (deg^-2), systemic PM, internal spread (mas/yr)
    ("LMC", 80.89, -69.76, 1.2e6, 1.97, 1.2e4, (1.871, 0.391), 0.4),
    ("SMC", 13.19, -72.83, 1.09e6, 0.66, 6.6e3, (0.686, -1.237), 0.3),
)
MAGELLANIC_PM_ERROR_SCALE = 1.1  # DR3 value; the live one is GaiaAssumptions.crf_error_scale (gaia_assumptions.py)
MAGELLANIC_MIN_RELIABILITY = 0.8


def _col(df, name):
    return pd.to_numeric(df[name], errors="coerce").to_numpy(float) if name in df else np.full(len(df), np.nan)


def magellanic_region(df: pd.DataFrame) -> np.ndarray:
    """True where the Magellanic star-count prior is below 1 (inside the Clouds' discs)."""
    ra, dec = _col(df, "ra"), _col(df, "dec")
    inside = np.zeros(len(df), bool)
    for _, ra0, dec0, rho0, h, rho_ref, _, _ in MAGELLANIC:
        c = np.sin(np.radians(dec)) * np.sin(np.radians(dec0)) + np.cos(np.radians(dec)) * np.cos(
            np.radians(dec0)
        ) * np.cos(np.radians(ra - ra0))
        r = np.degrees(np.arccos(np.clip(c, -1, 1)))
        inside |= np.isfinite(r) & (rho_ref / (rho0 * np.exp(-r / h)) < 1.0)
    return inside


def magellanic_factor(df: pd.DataFrame, systemic=None) -> np.ndarray:
    """Per-row factor (0, 1] on the GALAXY and QSO odds inside the Magellanic Clouds; 1 elsewhere.

    ``systemic`` = {"LMC": (pmra, pmdec), "SMC": ...} overrides the adopted motions."""
    ra, dec = _col(df, "ra"), _col(df, "dec")
    f = np.ones(len(df))
    pa, pd_ = _col(df, "gaia_dr3__pmra"), _col(df, "gaia_dr3__pmdec")
    scale = GA.for_values(df["gaia_dr3__gaia_release"] if "gaia_dr3__gaia_release" in df else None).crf_error_scale
    ea, ed = (scale * _col(df, c) for c in ("gaia_dr3__pmra_error", "gaia_dr3__pmdec_error"))
    rel = np.fmin(
        np.nan_to_num(_col(df, "catalog_confidence_gaia_astrometry"), nan=0.0),
        np.nan_to_num(_col(df, "association_confidence__gaia_dr3"), nan=1.0),
    )
    ok = np.isfinite(pa + pd_ + ea + ed) & (ea > 0) & (ed > 0) & (rel >= MAGELLANIC_MIN_RELIABILITY)
    for name, ra0, dec0, rho0, h, rho_ref, (ma, md), s in MAGELLANIC:
        ma, md = (systemic or {}).get(name, (ma, md))
        c = np.sin(np.radians(dec)) * np.sin(np.radians(dec0)) + np.cos(np.radians(dec)) * np.cos(
            np.radians(dec0)
        ) * np.cos(np.radians(ra - ra0))
        r = np.degrees(np.arccos(np.clip(c, -1, 1)))
        prior = np.minimum(1.0, rho_ref / (rho0 * np.exp(-r / h)))
        inside = np.isfinite(r) & (prior < 1.0)
        if not inside.any():
            continue
        # ln L(member) - ln L(zero motion), independent Gaussian components
        va, vd = ea**2 + s**2, ed**2 + s**2
        with np.errstate(invalid="ignore", divide="ignore"):
            lnlr = (
                -0.5 * ((pa - ma) ** 2 / va + (pd_ - md) ** 2 / vd)
                - 0.5 * np.log(va * vd)
                + 0.5 * ((pa / ea) ** 2 + (pd_ / ed) ** 2)
                + 0.5 * np.log(ea**2 * ed**2)
            )
        lnlr = np.where(ok, np.clip(lnlr, -700, 700), 0.0)
        g = np.minimum(1.0, prior * np.exp(-lnlr))
        f = np.where(inside, np.minimum(f, g), f)
    return np.maximum(f, 1e-6)


def position_prior(df: pd.DataFrame, rho=None) -> np.ndarray:
    """The GALAXY / QSO position factor of Stage 5: c1b (``min(1, rho_ref / rho)`` from the Gaia density at the object) where it can be measured, the
    latitude and Magellanic factors elsewhere.  ``V2_C1B=off`` (diagnostic, default on; ``qso_options.c1b_enabled``) skips c1b and uses the second
    kind everywhere -- the prior of 2.38.0 and before.  Kept as one function so that the default output can be shown to be unchanged by a test."""
    dens = QSO_OPT.density_prior(df, rho)
    if not QSO_OPT.c1b_enabled():
        dens = np.full(len(df), np.nan)
    return np.where(np.isfinite(dens), dens, latitude_factor(df) * magellanic_factor(df))


def run(evidence, out, model_path=MODEL_PATH, min_confidence=None, field_prior=False, options=None):
    opts = QSO_OPT.parse(options)
    model = load_model(model_path)
    min_conf = float(model.get("min_confidence", MIN_CONFIDENCE)) if model else MIN_CONFIDENCE
    if min_confidence is not None:
        min_conf = float(min_confidence)  # caller trades coverage for precision
    min_margin = float(model.get("min_margin", MIN_MARGIN)) if model else MIN_MARGIN
    df = TABLE_IO.read_table(evidence)
    raw_series = df["evidence_json"] if "evidence_json" in df else pd.Series(["[]"] * len(df))
    host_r = (
        pd.to_numeric(df["host_elliptical_radius"], errors="coerce")
        if "host_elliptical_radius" in df
        else pd.Series(float("nan"), index=df.index)
    )
    item_lists = []
    for raw in raw_series:
        try:
            item_lists.append(json.loads(raw) if isinstance(raw, str) else [])
        except (json.JSONDecodeError, TypeError):
            item_lists.append([])
    # Gaia DSC is ignored inside the Magellanic Clouds, where 38 % of its
    # quasar labels lie (Delchambre et al. 2023); 200-field replay (2.39.0):
    # Magellanic QSO predictions 5,657 -> 3,162, other fields unchanged.
    for i in np.flatnonzero(magellanic_region(df)):
        item_lists[i] = [e for e in item_lists[i] if e.get("rule_id") != "DSC-001"]
    fused = fuse_many(item_lists, model, Path(model_path).parent)
    if COARSE_MODEL == "gbm":
        g = COARSE_GBM.predict_proba(df, os.environ.get("V2_COARSE_GBM") or str(COARSE_GBM.MODEL_PATH))
        if g is not None:
            G, has = g
            for i, items in enumerate(item_lists):
                if has[i] and not any(str(e.get("rule_id", "")).startswith(CATALOG_LABEL_RULES) for e in items):
                    fused[i] = (dict(zip(CLASSES, G[i])), fused[i][1])
    rows = []
    motion_gate = decisive_gate(df)
    for i, (items, hr, (p, used)) in enumerate(zip(item_lists, host_r, fused)):
        strong = set()
        for e in items:
            c = e.get("class")
            if c in {"WD", "BINARY"}:
                c = "STAR"
            try:
                s = float(e.get("score", 0))
            except (TypeError, ValueError):
                s = 0
            # Colour-kNN fractions are soft evidence for the fitted fusion,
            # not hard claims (same rule as Stage 4's evidence_conflict).
            if c in CLASSES and s >= 0.8 and not str(e.get("rule_id", "")).endswith(("-CKNN-001", "-GBM-001")):
                strong.add(c)
        conflict = bool(items) and len(strong) > 1
        in_host = (
            hr < HOST_RADIUS and not _gaia_foreground_star(items) and not _spectroscopic(items) and not _atlas_galaxy(items)
        )
        rows.append((np.array([p[c] for c in CLASSES]), used, conflict and "STAR" in strong, conflict, in_host, bool(motion_gate[i]) and _decisive_motion(items)))
    P = np.array([r[0] for r in rows]).reshape(len(rows), len(CLASSES))
    # Field-prior adjustment needs calibrated posteriors (fitted model) and
    # enough independent objects in the field to estimate the class mix.
    eligible = np.array(
        [used > 0 and not conflict and not in_host for _, used, _, conflict, in_host, _ in rows], dtype=bool
    )
    train_prior = [float((model or {}).get("training_prior", {}).get(c, 1 / len(CLASSES))) for c in CLASSES]
    # The EM estimate assumes pure label shift with calibrated posteriors.
    # Real fields also shift which evidence exists (depth, footprint, archive
    # outages), and on five DESI-checked fields applying it lowered accuracy
    # in four; it is therefore estimated and reported, but applied only on
    # request (``field_prior=True``).
    estimable = bool(model) and int(eligible.sum()) >= FIELD_PRIOR_MIN_OBJECTS
    prior = estimate_field_prior(P[eligible], train_prior) if estimable else np.array(train_prior)
    adjust = estimable and bool(field_prior)
    Q = P * (prior if adjust else np.array(train_prior)) / np.array(train_prior)
    # Local stellar-density prior (2.39.0): the Gaia source density at the
    # object (10th neighbour) against the training sky, min(1, rho_ref/rho)
    # -- a continuous position prior as in Jamal & Bailer-Jones 2024 and
    # Hughes et al. 2022 that covers the plane, the bulge, clusters and the
    # Clouds alike.  200-field replay: Stage-5 accuracy 96.12 -> 96.16 %,
    # QSO predictions -16 % outside and -59 % inside the Clouds.  Where it
    # cannot be measured (small searches, < 11 Gaia sources) the latitude and
    # Magellanic priors above are used.
    rho = QSO_OPT.local_density(df)
    lat = position_prior(df, rho)
    Q[:, [CLASSES.index("GALAXY"), CLASSES.index("QSO")]] *= lat[:, None]
    qf = np.ones(len(df))
    # Magnitude prior on the QSO odds (2.40.0): the fusion was trained with
    # about equal classes, the sky has 0.07-0.8 % quasars per r bin
    # (natural_purity, 2.36.0), so the QSO odds are scaled by the square
    # root of the real-sky / training odds (a tempered label-shift prior,
    # Saerens et al. 2002; number-count priors as in Bovy et al. 2011 and
    # Jamal & Bailer-Jones 2024).  2.39.0 200-field replay: Stage-5 accuracy
    # 96.21 -> 96.31 %, QSO precision 79.5 -> 86.9 %, recall 94.4 -> 90.9 %;
    # QSO-rich benchmarks lose (SDSS -0.75, DESI -3.4 %p).  Option c1a
    # applies the full prior.
    qmag = QSO_OPT.magnitude_prior(df, half="c1a" not in opts)
    # COSMOS type-1 share at 22 <= r < 24 instead of the spectroscopic-field bin (2.57.0; off by default)
    share = QSO_OPT.faint_share_factor(df)
    qmag = np.where(np.isfinite(share), share, qmag)
    qf *= qmag
    # DESI QSO preselection W1 < 22.3 and W2 < 22.3 AB (Chaussidon et al.
    # 2023, Sect. 3; removes stars faint in WISE, e.g. the Sagittarius
    # stream): QSO odds x VETO otherwise (2.39.0; fields +0.09 %p, SDSS
    # -0.10 %p, DESI +0.10 %p).
    qf *= np.where(QSO_OPT.desi_wise_cut(df), QSO_OPT.VETO, 1.0)
    if "c4" in opts:
        qf *= np.where(QSO_OPT.quaia_fail(df), QSO_OPT.VETO, 1.0)
    # An X-ray source on the stellar side of the X-ray-flux / W1 relation
    # (Salvato et al. 2018, MNRAS 473, 4937, Eq. 2; coronal stars are bright
    # in W1 for their X-ray flux): QSO odds x VETO (2.38.0; SDSS 98.69 ->
    # 98.74 % with the Mahalanobis motion test, DESI unchanged).
    qf *= np.where(QSO_OPT.xray_star_side(df), QSO_OPT.VETO, 1.0)
    Q[:, CLASSES.index("QSO")] *= qf
    qveto = qf / qmag  # literature cuts failed (VETO each), evidence rather than a prior
    qso_min = QSO_OPT.desi_threshold(df) if "c3b" in opts else np.zeros(len(df))
    faint = QSO_OPT.r_mag(df) > 22 if "c8" in opts else np.zeros(len(df), bool)
    # Low-latitude limits on the QSO label (2.61.3, lowlat_qso.py; V2_LOWLAT_QSO, default surveys2,lit_keep since 2.64.0): held back like a faint QSO
    # (kept apart from `faint`: a held QSO must abstain, not open the BGS galaxy override that an unsettled label opens)
    lowlat_hold = LOWLAT.hold_details(df)
    lowlat_raw = list(lowlat_hold)  # before the spectral / literature exemptions (for the catalogue-free decision below)
    if LOWLAT.spectro_keep():  # 2.61.5: a spectral class QSO is not held back (V2_LOWLAT_QSO=spectro_keep)
        lowlat_hold = LOWLAT.exempt_spectroscopic(lowlat_hold, [_spectroscopic_qso(items) for items in item_lists])
    if LOWLAT.lit_keep():  # 2.62.4: a NED / SIMBAD physical type QSO is not held back (V2_LOWLAT_QSO=lit_keep)
        lowlat_hold = LOWLAT.exempt_literature(lowlat_hold, [_literature_qso(items) for items in item_lists])
    if QSO_OPT.rless_hold_on():  # V2_LS_BANDS=hold_rless / hold_rless_ls (task "do"): a QSO label needs an r-band measurement; a spectrum or a NED / SIMBAD physical type is exempt
        rless = QSO_OPT.rless_hold_details(df)
        lowlat_hold = [a or ("" if (b and (_spectroscopic_qso(items) or _literature_qso(items))) else b) for a, b, items in zip(lowlat_hold, rless, item_lists)]
        lowlat_raw = [a or b for a, b in zip(lowlat_raw, rless)]
    ll_held = np.array([bool(x) for x in lowlat_hold], dtype=bool)
    # The class without the catalogue labels (below) judges the measurements alone, so the holds there carry no exemption that a spectrum or a
    # NED / SIMBAD type bought (spectro_keep, lit_keep, the hold_rless exemption): otherwise a catalogue-dependent QSO reads as INFERRED
    # (Classifier/provenance.of_primary; Codex review of 2.62.31).  Without the switches both masks are all False.
    ll_held_meas = np.array([bool(x) for x in lowlat_raw], dtype=bool)
    # Bright clean 2MASS point sources (2.41.0, nir_star.py): where the
    # evidence is absent or conflicting with STAR among it, the sky counts
    # decide (stars outnumber galaxies >= 25:1 and quasars >= 10^4:1 at
    # Ks < 13 with gal_contam = 0).  Young stars in nebulae and crowded
    # cluster stars, independent regions A+B: 64 stars against <= 3 galaxies.
    nir = NIR.bright_point_source(df)
    nir_p = NIR.star_probability(df)
    # DESI BGS Gaia star-galaxy test (2.42.0, bgs_galaxy.py): a resolved LS
    # source with G - r_raw > 0.6 or without a Gaia source at r < 20 is a
    # galaxy (Ruiz-Macias et al. 2021; Hahn et al. 2023, AJ 165, 253, sec. 3: G_Gaia - r_raw > 0.6, checked in the original); used where the evidence does not
    # already give a class at >= BGS_KEEP_P.  Independent regions A+B
    # (replay): 31 fixed, 1 broken, mostly the 2dFGRS SGP strip.
    bgs = BGS.galaxy_test(df)
    # Priors for evidence-free objects (2.43.0, sparse_priors.py): crowded-
    # field Gaia sources are stars, mid-IR-only red W2-W3 sources galaxies.
    gaia_star = SPARSE.gaia_point_star(df)
    wise_gal = SPARSE.wise_only_galaxy(df)
    # Young-star membership (2.42.0): an X-ray- or IR-excess-selected MYStIX
    # Probable Complex Member (Broos et al. 2013) is a star; its own spectrum
    # still decides.  Covers nebula stars whose Gaia colours, DSC and PS1
    # morphology the nebula spoils, including embedded ones without Gaia.
    cats = df["catalogs"].fillna("").astype(str) if "catalogs" in df else pd.Series("", index=df.index)
    member = (cats.str.contains(MEMBER_CATALOG, regex=False).to_numpy()) & ~np.array(
        [_spectroscopic(items) for items in item_lists], dtype=bool
    )
    Q = Q / Q.sum(axis=1, keepdims=True) if len(Q) else Q
    faint_prior = FAINT.star_galaxy_factors(df)
    # One prior layer (2.52.0, class_prior.py): the faint star:galaxy prior
    # enters the probabilities before the decision instead of re-deciding the
    # label after it, so p_* and the label agree.
    unified = CLASS_PRIOR.layer() == "unified"
    if unified:
        Q = CLASS_PRIOR.faint_split(Q, faint_prior)
    labels = []
    confidence = []
    margins = []
    statuses = []
    basis = []
    best_candidates = []
    best_candidate_scores = []
    for q, (_, used, star_conflict, conflict, in_host, moving), qmin, qfaint, ll_i, nir_i, nir_pi, bgs_i, member_i, gstar_i, wgal_i, faint_i in zip(
        Q, rows, qso_min, faint, ll_held, nir, nir_p, bgs, member, gaia_star, wise_gal, faint_prior
    ):
        order = np.argsort(-q)
        conf = float(q[order[0]])
        margin = conf - float(q[order[1]])
        top = CLASSES[order[0]]
        how = "evidence"
        settled = (
            used > 0
            and not (conflict and (not model or conf < CONFLICT_RESOLVED_P))
            and conf >= max(min_conf, BGS_KEEP_P)
            and margin >= min_margin
            and not (top == "QSO" and (conf < qmin or qfaint))
        )
        # Inside a large galaxy the host status is the most informative one,
        # with or without evidence (e.g. Legacy Surveys DUP sources there).
        if in_host:
            label = "UNKNOWN"
            status = "WITHIN_LARGE_GALAXY"
        elif member_i and not moving:
            label = top = "STAR"
            status = "CLASSIFIED"
            conf = max(MEMBER_P, float(q[CLASSES.index("STAR")]))
            margin = 2 * conf - 1
            how = MEMBER_BASIS
        elif nir_i and (used == 0 or (star_conflict and not moving and (not model or conf < CONFLICT_RESOLVED_P))):
            label = top = "STAR"
            status = "CLASSIFIED"
            conf = float(nir_pi) if used == 0 else max(float(nir_pi), float(q[CLASSES.index("STAR")]))
            margin = 2 * conf - 1
            how = NIR.BASIS
        elif bgs_i and not moving and not settled:
            label = top = "GALAXY"
            status = "CLASSIFIED"
            conf = max(BGS.P_GALAXY, float(q[CLASSES.index("GALAXY")]))
            margin = 2 * conf - 1
            how = BGS.BASIS
        elif used == 0 and (gstar_i or wgal_i):
            label = top = "STAR" if gstar_i else "GALAXY"
            status = "CLASSIFIED"
            conf = SPARSE.P_GAIA_STAR if gstar_i else SPARSE.P_WISE_GALAXY
            margin = 2 * conf - 1
            how = SPARSE.GAIA_BASIS if gstar_i else SPARSE.WISE_BASIS
        elif used == 0:
            label = "UNKNOWN"
            status = "NO_EVIDENCE"
        elif moving:
            # Confidence = the rule's benchmark precision (>= 0.99), or the
            # fused STAR probability when that is higher.
            label = "STAR"
            status = "CLASSIFIED"
            top = "STAR"
            conf = max(float(q[CLASSES.index("STAR")]), 0.99)
            margin = max(0.0, conf - max(float(v) for c, v in zip(CLASSES, q) if c != "STAR"))
        # Strong evidence pointing at different classes abstains unless the
        # fitted fusion resolves it decisively (benchmark held-out conflicts
        # with p >= 0.99: 19/19 correct; at p >= 0.9: 91-100%).
        elif conflict and (not model or conf < CONFLICT_RESOLVED_P):
            label = "UNKNOWN"
            status = "CONFLICT"
        elif conf < min_conf or margin < min_margin or (top == "QSO" and (conf < qmin or qfaint or ll_i)):
            label = "UNKNOWN"
            status = "LOW_CONFIDENCE"
        else:
            label = top
            status = "CLASSIFIED"
            # Faint star:galaxy number-count prior (2.46.0, faint_class_prior.py;
            # Henrion et al. 2011): STAR/GALAXY only, never QSO or moving stars.
            if label in ("STAR", "GALAXY") and not unified:
                redo = FAINT.apply(q, faint_i, CLASSES)
                if redo is not None and redo[0] != "QSO":
                    label, conf, margin = redo
                    top = label
        labels.append(label)
        confidence.append(conf)
        margins.append(margin)
        statuses.append(status)
        basis.append(how)
        if used == 0 and how == "evidence":
            best_candidates.append("UNKNOWN")
            best_candidate_scores.append(float("nan"))
        else:
            best_candidates.append(top)
            best_candidate_scores.append(conf)
    # The class without the catalogue labels (2.55.0): where a spectroscopic
    # class, a NED / SIMBAD type or the SGA decided nothing the measurements
    # did not already decide, the coarse class is an inference that the
    # catalogue agrees with, not a lookup (Classifier/provenance.of_primary).
    # Re-fused for the evidence-decided rows that carry a catalogue label,
    # under the same sky priors; rule-decided rows keep their label.
    without_catalog = np.array(labels, dtype=object)
    cat_rows = np.flatnonzero(
        [
            b == "evidence" and any(str(e.get("rule_id", "")).startswith(CATALOG_LABEL_RULES) for e in items)
            for items, b in zip(item_lists, basis)
        ]
    )
    if len(cat_rows):
        meas = [[e for e in item_lists[i] if not str(e.get("rule_id", "")).startswith(CATALOG_LABEL_RULES)] for i in cat_rows]
        fm = fuse_many(meas, model, Path(model_path).parent)
        Pm = np.array([[p[c] for c in CLASSES] for p, _ in fm], dtype=float)
        Qm = Pm * (prior if adjust else np.array(train_prior)) / np.array(train_prior)
        Qm[:, [CLASSES.index("GALAXY"), CLASSES.index("QSO")]] *= lat[cat_rows][:, None]
        Qm[:, CLASSES.index("QSO")] *= qf[cat_rows]
        Qm = Qm / Qm.sum(axis=1, keepdims=True)
        if unified:
            Qm = CLASS_PRIOR.faint_split(Qm, faint_prior[cat_rows])
        for j, i in enumerate(cat_rows):
            o = np.argsort(-Qm[j])
            c, m = float(Qm[j][o[0]]), float(Qm[j][o[0]] - Qm[j][o[1]])
            top_m = CLASSES[o[0]]
            # the evidence-decision gates of the loop above, on the measurements alone
            strong = _strong_classes(meas[j])
            gated = (
                fm[j][1] == 0
                or (len(strong) > 1 and (not model or c < CONFLICT_RESOLVED_P))
                or c < min_conf
                or m < min_margin
                or (top_m == "QSO" and (c < qso_min[i] or faint[i] or ll_held_meas[i]))
            )
            without_catalog[i] = "UNKNOWN" if gated else top_m
    literature = literature_only(item_lists, basis)
    for i in np.flatnonzero(literature):
        if labels[i] in CLASSES:
            statuses[i] = LITERATURE_STATUS
            basis[i] = LITERATURE_BASIS
        confidence[i] = margins[i] = best_candidate_scores[i] = float("nan")
    result_columns = {}
    for i, c in enumerate(CLASSES):
        result_columns[f"likelihood_{c.lower()}"] = Q[:, i] if len(Q) else []
        result_columns[f"p_{c.lower()}"] = Q[:, i] if len(Q) else []  # legacy alias
        result_columns[f"p_{c.lower()}_training_prior"] = P[:, i] if len(P) else []
        result_columns[f"field_prior_{c.lower()}"] = [float(prior[i])] * len(df)
    # Every factor between the balanced-training probabilities and p_* (2.52.0),
    # so a replay or a calibration study can rebuild the layer exactly:
    # p_* ~ p_*_training_prior x (1, position, position x qso_magnitude x qso_veto)
    result_columns.update(
        {
            "prior_gaia_density": rho,  # Gaia DR3 sources / deg^2 (10th neighbour)
            "prior_position": lat,  # on GALAXY and QSO
            "prior_qso_magnitude": qmag,
            "prior_qso_veto": qveto,
            # STAR / GALAXY only (faint_class_prior.py; NaN = not applied): inside p_* in the
            # unified layer, after the decision on the label in the legacy one
            "prior_faint_star": faint_prior[:, 0] if len(df) else [],
            "prior_faint_galaxy": faint_prior[:, 1] if len(df) else [],
            "prior_layer": ["unified" if unified else "legacy"] * len(df),
        }
    )
    # Unified layer: p_* agree with the label where a rule set it (2.52.0,
    # class_prior.consistent); likelihood_* keep the evidence-and-prior values.
    if unified and len(Q):
        Pf = CLASS_PRIOR.consistent(Q, labels, confidence, CLASSES)
        for i, c in enumerate(CLASSES):
            result_columns[f"p_{c.lower()}"] = Pf[:, i]
    if literature.any():
        for c in CLASSES:
            for col in (f"p_{c.lower()}", f"p_{c.lower()}_training_prior"):
                v = np.array(result_columns[col], dtype=float, copy=True)
                v[literature] = np.nan
                result_columns[col] = v
    result_columns.update(
        {
            # 2.51: not calibrated -- priors multiplied in at two places, the
            # faint one on the label only (COSMOS: p >= 0.9 wrong 2.75 % of the
            # time).  2.52.0 unified layer: one prior, checked against outcome
            # frequencies on held-out validation fields (class_prior.py; QSO
            # not measured on the real-sky mix: too few QSO truth objects).
            "coarse_probability_calibrated": [bool(unified)] * len(df),
            "coarse_prior_adjusted": [adjust] * len(df),
            "coarse_score_semantics": [
                (model or {}).get("semantics", "normalized evidence likelihood; not a calibrated posterior probability")
                + ("; class priors re-estimated for this field (Saerens+2002 EM)" if adjust else "")
                + ("; p_* = posterior under one sky prior (position, QSO magnitude, faint star:galaxy counts), agreeing with the label (2.52.0)" if unified else "")
            ]
            * len(df),
            "primary_class": labels,
            "primary_confidence": confidence,
            "primary_margin": margins,
            "classification_status": statuses,
            "classification_basis": basis,
            "best_candidate_class": best_candidates,
            "best_candidate_probability": best_candidate_scores,
            "primary_without_catalog": without_catalog,
        }
    )
    # Dual GALAXY/QSO reading of active galaxies (2.46.0, agn_host.py).
    sec, why = AGN_HOST.secondary(df, labels, item_lists)
    # Faint quasar candidates (2.57.0, qso_options.faint_candidates): next to a label that is not QSO
    sec, why = QSO_OPT.faint_candidates(df, labels, np.asarray(result_columns["p_qso"], dtype=float), sec, why)
    # QSO readings the low-latitude switches held back (2.61.3 review): visible as a reading with its reason, not only as UNKNOWN
    if LOWLAT.label_switches_on() or QSO_OPT.rless_hold_on():
        sec, why, held = LOWLAT.held_readings(lowlat_hold, labels, statuses, best_candidates, sec, why)
        result_columns[LOWLAT.HOLD_COLUMN] = held
    result_columns["secondary_class"] = sec
    result_columns["secondary_class_reason"] = why
    df = pd.concat([df, pd.DataFrame(result_columns, index=df.index)], axis=1)
    out.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(out, index=False)
    print(
        f"[OK] {len(df)} sources -> {out}"
        + (
            f"; field prior estimate {dict(zip(CLASSES,(round(float(x),3) for x in prior)))}"
            + (" (applied)" if adjust else " (not applied)")
            if estimable
            else ""
        )
    )
    return out


def main():
    root = Path(__file__).resolve().parent
    p = argparse.ArgumentParser()
    p.add_argument("--evidence", type=Path, default=root / "evidence.csv")
    p.add_argument("--out", type=Path, default=root / "likelihood_vectors.csv")
    p.add_argument(
        "--min-confidence",
        type=float,
        help="override the abstention threshold (see COARSE_BENCHMARK_RESULTS.md for coverage/accuracy)",
    )
    p.add_argument(
        "--field-prior",
        action="store_true",
        help="apply the EM field class-prior re-estimate (Saerens+2002) to the labels",
    )
    a = p.parse_args()
    run(a.evidence, a.out, min_confidence=a.min_confidence, field_prior=a.field_prior)


if __name__ == "__main__":
    main()
