"""N1 COSMOS truth-pairs measurement: the counting functions.

Definition: ``v2/PREREG_DRAFT_N1_COSMOS_TRUTH_PAIRS_2026-12-21.md`` on the research-direction branch (2nd edition + appendix A: file blob ``1a4dbfab``, branch commits ``8454e70`` and ``981a582``);
how this tool reads it: ``OPERATIONAL_DEFINITIONS_N1_COSMOS.md`` next to this file.

The question: of the optical rows (Legacy Surveys DR10, SDSS DR18, Pan-STARRS1 DR2) that stage 1 attaches to an infrared anchor (AllWISE, 2MASS PSC), what share of the pairs OUTSIDE the anchor
catalogue's cut (``normalized_separation > max_nsep``; the cut stage 1 does not apply on this path) are truth pairs, judged against COSMOS2020 (Weaver et al. 2022)?

Everything here is a pure function of small tables (no file, no network, no pipeline call), so ``Preprocess/tests/test_n1_cosmos_truth.py`` can check every count against a hand-made answer.

Why the truth is NOT re-defined here: the definition of a truth pair is the one written down before any value in ``association_truth/measure_association.py`` (2.60.9).  Its constants (``LOWRES``,
``ID_RADIUS``, ``REF_MAG``, ``BLEND_REACH``, ``ACCEPT_FRACTION``), ``load_truth``, ``Sky`` and ``expected_counterparts`` are imported, not copied: a copy could drift from it, and a new definition
would leave room to pick one after seeing values.  The anchors, the edge rule, the separation and the in / out cut are the N1 functions (``n1_chance_lib``, ``n1_post_lib``, ``n1n3_lib``) unchanged;
only the pair table is built here, because ``n1n3_lib.m_rows`` keeps just the three catalogues of the rule cell and the definition wants Gaia / SGA / Galaxy Zoo pairs as descriptive strata.
``rule_identity_mismatches`` proves, on every field, that the rule subset of this pair table is ``m_rows`` row for row.

Field names: only ``deep_cosmos_1`` ... ``deep_cosmos_9`` (the calibration split of ``association_ambiguity``) are accepted.  ``deep_cosmos_10`` ... ``26`` are LOCKED for a later confirmation:
``canonical_field`` refuses them (and any other name) and every entry point of the tool calls it first.
"""

from __future__ import annotations

import importlib.util
import math
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
BENCH = HERE.parent
sys.path.insert(0, str(HERE))
import n1_chance_lib as C  # noqa: E402
import n1_post_lib as P  # noqa: E402
import n1n3_lib as L  # noqa: E402


def _load_measure_association():
    """The 2.60.9 module, loaded from its file as ``association_ambiguity/candidate_truth.py`` does (it is not a package)."""
    if "measure_association" in sys.modules:
        return sys.modules["measure_association"]
    spec = importlib.util.spec_from_file_location("measure_association", BENCH / "association_truth" / "measure_association.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["measure_association"] = mod
    spec.loader.exec_module(mod)
    return mod


MA = _load_measure_association()

# ---- the fields -----------------------------------------------------------------------------------------------------------------------------------------------------------------------------
FIELDS = tuple(f"deep_cosmos_{i}" for i in range(1, 10))  # the calibration split (A) of association_ambiguity (2.61.7 README): the only fields this tool may read
LOCKED_FIELDS = tuple(f"deep_cosmos_{i}" for i in range(10, 27))  # the confirmation fields: refused by name
SENSITIVITY_FIELDS = ("deep_cosmos_1", "deep_cosmos_2", "deep_cosmos_4", "deep_cosmos_5", "deep_cosmos_8")  # calibration in BOTH split (A) and the older split (B) ``association_truth/fields_split.csv``
_NAME = re.compile(r"^deep_?cosmos_?0*(\d+)$")


class LockedFieldError(RuntimeError):
    """A field name outside ``FIELDS`` (the confirmation fields 10-26 included) was given: the tool stops."""


def canonical_field(name) -> str:
    """``deep_cosmos_N`` for N in 1..9 (case, a missing underscore and leading zeros are tolerated); anything else, 10-26 first of all, raises ``LockedFieldError``."""
    s = str(name).strip().lower()
    m = _NAME.match(s)
    if not m:
        raise LockedFieldError(f"{name!r} is not a field of the calibration split (deep_cosmos_1 ... deep_cosmos_9): refused")
    n = int(m.group(1))
    if not 1 <= n <= 9:
        raise LockedFieldError(f"{name!r}: deep_cosmos_{n} is one of the LOCKED confirmation fields (deep_cosmos_10 ... 26); this tool reads deep_cosmos_1 ... 9 only")
    return f"deep_cosmos_{n}"


def canonical_fields(names) -> list[str]:
    """Every name through ``canonical_field`` (the first refusal stops), no repeats, in the order given."""
    out = []
    for n in names:
        c = canonical_field(n)
        if c in out:
            raise LockedFieldError(f"{n!r}: field {c} given twice")
        out.append(c)
    if not out:
        raise LockedFieldError("no field given")
    return out


# ---- constants of the definition ------------------------------------------------------------------------------------------------------------------------------------------------------------
RULE_CATALOGS = L.OPTICAL_CATALOGS  # the three catalogues of N1's M_out: the rule cell (definition section 3)
DESCRIPTIVE_CATALOGS = tuple(c for c in MA.RESOLVING if c not in RULE_CATALOGS)  # Gaia DR3, SGA-2020, Galaxy Zoo DESI: strata only
PAIR_CATALOGS = RULE_CATALOGS + DESCRIPTIVE_CATALOGS
SHORT = {"DESI Legacy Surveys DR10": "LS", "SDSS DR18 PhotoObj": "SDSS", "Pan-STARRS1 DR2 MeanObject": "PS1", "Gaia DR3": "Gaia", "SGA-2020": "SGA", "Galaxy Zoo DESI": "GalaxyZoo"}
ANCHOR_SCOPES = ("all", *C.ANCHORS)
SEP_BINS = ((-np.inf, 1.0, "<1"), (1.0, 2.0, "1-2"), (2.0, 3.0, "2-3"), (3.0, 4.0, "3-4"), (4.0, 6.0, "4-6"), (6.0, np.inf, ">=6"))  # arcsec of the pair (``match_separation_arcsec``), fixed before any value
WRONG_QUANTILES = (5, 25, 50, 75, 95)
VERDICTS = ("correct", "wrong", "unknown")
KINDS = ("lenient", "strict")
COUNT_COLS = ("n_pairs", "n_correct_lenient", "n_wrong_lenient", "n_unknown_lenient", "n_correct_strict", "n_wrong_strict", "n_unknown_strict")
SEED = 20261221  # the field bootstrap (the definition says "씨앗 고정"; this is the date of the work order)
N_BOOT = 2000


# ---- the anchors ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
def anchor_table(assoc: pd.DataFrame, ra0: float, dec0: float, radius_arcmin: float) -> pd.DataFrame:
    """``n1_post_lib.anchor_table`` (the N1 anchors, the edge rule ``sep_centre <= radius - 30''``, the identity of the anchor row) plus the anchor position (the group's ``object_ra`` / ``object_dec``;
    the row found is the anchor's, ``anchor_at_object_position``, which the premise check counts)."""
    a = P.anchor_table(assoc, ra0, dec0, radius_arcmin)
    pos = assoc.groupby("object_id", sort=False).agg(anchor_ra=("object_ra", "first"), anchor_dec=("object_dec", "first")).reset_index()
    return a.merge(pos, on="object_id", how="left")


def reference_set(truth: pd.DataFrame):
    """(truth row ids of R, ``Sky`` of R): R = COSMOS2020 sources with HSC i < ``REF_MAG``.  The ids are the index of ``truth``: one id space for every truth id (as ``measure_association``)."""
    ref = truth[truth["HSCimagAuto"] < MA.REF_MAG]
    return ref.index.to_numpy(), MA.Sky(ref.ra, ref.dec)


def truth_ids(ra, dec, truth: pd.DataFrame, ref=None) -> np.ndarray:
    """Truth id of each position: the nearest source of R within ``ID_RADIUS`` (0.6''), else -1 (not identified)."""
    ref_ids, ref_sky = ref if ref is not None else reference_set(truth)
    ra, dec = np.asarray(ra, dtype=float), np.asarray(dec, dtype=float)
    out = np.full(len(ra), -1, dtype=int)
    ok = np.isfinite(ra) & np.isfinite(dec)
    if ok.any() and len(ref_ids):
        i, _ = ref_sky.nearest(ra[ok], dec[ok], MA.ID_RADIUS)
        out[ok] = np.where(i >= 0, ref_ids[np.maximum(i, 0)], -1)
    return out


def expectations(anchors: pd.DataFrame, truth: pd.DataFrame, sky=None) -> pd.DataFrame:
    """Per anchor: ``dom`` (truth id of the flux-dominant source within 3 FWHM, -1 = none) and ``acc`` (the acceptable set, a tuple; empty = none): the IR row is a blend of those sources.
    ``measure_association.expected_counterparts`` with its ``LOWRES`` table (AllWISE: IRAC ch1, 6.1''; 2MASS PSC: Ks, 2.5''); ALL truth sources count, not only R.  Index = ``anchors``' rows."""
    sky = MA.Sky(truth.ra, truth.dec) if sky is None else sky
    dom = np.full(len(anchors), -1, dtype=int)
    acc = [()] * len(anchors)
    cats = anchors.anchor.to_numpy()
    for cat in C.ANCHORS:
        col, fwhm = MA.LOWRES[cat]
        idx = np.flatnonzero(cats == cat)
        if not len(idx):
            continue
        if col not in truth.columns:
            raise KeyError(f"the truth flux table has no column {col!r} (the flux of the {cat} counterpart)")
        d = pd.DataFrame({"ra": anchors.anchor_ra.to_numpy(dtype=float)[idx], "dec": anchors.anchor_dec.to_numpy(dtype=float)[idx]})
        dm, ac = MA.expected_counterparts(d, truth, sky, col, fwhm)
        for j, k in enumerate(idx):
            dom[k], acc[k] = dm[j], ac[j]
    return pd.DataFrame({"dom": dom, "acc": acc}, index=anchors.index)


def source_weight(truth: pd.DataFrame, ids, ra, dec, col: str, fwhm: float) -> np.ndarray:
    """w = F exp(-r^2 / 2 s^2), s = FWHM / 2.355, of truth source ``ids`` seen from (ra, dec); 0 for a source without a positive flux, farther than 3 FWHM, or id -1.  The weight of the definition,
    for the "w ratio" of wrong pairs (``expected_counterparts`` keeps only the argmax and the acceptable set)."""
    ids = np.asarray(ids, dtype=int)
    ok = ids >= 0
    k = np.where(ok, ids, 0)
    flux = truth[col].to_numpy(dtype=float)[k]
    sep = C.sep_arcsec(np.asarray(ra, dtype=float), np.asarray(dec, dtype=float), truth.ra.to_numpy(dtype=float)[k], truth.dec.to_numpy(dtype=float)[k])
    s = fwhm / 2.355
    w = np.where(ok & np.isfinite(flux) & (flux > 0) & (sep <= MA.BLEND_REACH * fwhm), flux * np.exp(-0.5 * (sep / s) ** 2), 0.0)
    return np.nan_to_num(w, nan=0.0)


# ---- the pairs -----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
def build_pairs(assoc: pd.DataFrame, thresholds: dict, groups: pd.DataFrame | None = None) -> pd.DataFrame:
    """Every matched row of a resolving catalogue inside a group anchored on AllWISE or 2MASS PSC, with ``out`` (``normalized_separation`` > the ANCHOR catalogue's ``max_nsep``, strict; a row without a
    separation is not ``out`` and has ``nsep_missing``) and ``rule`` (the catalogue is one of the three of the rule cell).  The same selection and cut as ``n1n3_lib.m_rows`` (which keeps ``rule`` rows
    only); Gaia, SGA and Galaxy Zoo rows are added for the descriptive strata."""
    groups = L.groups_table(assoc) if groups is None else groups
    ga = groups[groups.anchor.isin(L.ANCHOR_CATALOGS)][["object_id", "anchor", "has_gaia"]]
    m = assoc[(assoc.association_status == "matched") & assoc.catalog.isin(PAIR_CATALOGS)].merge(ga, on="object_id", how="inner")
    m = m.assign(threshold=m.anchor.map(thresholds).astype(float))
    nsep = pd.to_numeric(m.normalized_separation, errors="coerce")
    m = m.assign(normalized_separation=nsep, nsep_missing=nsep.isna().to_numpy(), out=(nsep > m.threshold).fillna(False).to_numpy(), rule=m.catalog.isin(RULE_CATALOGS).to_numpy())
    keep = [c for c in ("object_id", "detection_id", "catalog_object_id", "catalog", "anchor", "has_gaia", "ra", "dec", "normalized_separation", "match_separation_arcsec", "threshold", "out", "nsep_missing", "rule") if c in m.columns]
    return m[keep].reset_index(drop=True)


def rule_identity_mismatches(pairs: pd.DataFrame, assoc: pd.DataFrame, thresholds: dict, groups: pd.DataFrame | None = None) -> int:
    """Rows of ``n1n3_lib.m_rows`` that are not the rule rows of ``pairs`` (and the reverse), plus rows whose object, anchor, threshold or ``out`` differ: 0 when this table IS ``m_rows`` on its rule subset."""
    m = L.m_rows(assoc, thresholds, groups)
    mine = pairs[pairs.rule]
    key = ["object_id", "anchor", "threshold", "out"]
    t = mine[["detection_id", *key]].merge(m[["detection_id", *key]], on="detection_id", how="outer", suffixes=("", "__m"), indicator=True)
    both = t[t._merge == "both"]
    n_diff = sum(int((both[c].astype(str) != both[f"{c}__m"].astype(str)).sum()) for c in key)
    return int((t._merge != "both").sum()) + n_diff


def add_strata(pairs: pd.DataFrame, ls: pd.DataFrame) -> pd.DataFrame:
    """``opt_catalog`` (LS / SDSS / PS1 / Gaia / SGA / GalaxyZoo), ``type_group`` and ``r_stratum`` (LS rows only, the N1 strata: PSF/REX | EXP/DEV/SER | other; r<22 | r>=22 | none; other catalogues
    ``not LS``) and ``sep_bin`` (``SEP_BINS``).  ``ls`` = ``n1_chance_lib.read_ls_info`` of the raw folder (``catalog_object_id`` -> LS type and r flux)."""
    p = pairs.merge(ls, on="catalog_object_id", how="left") if "catalog_object_id" in pairs.columns else pairs.assign(ls_type=np.nan, ls_flux_r=np.nan)
    is_ls = (p.catalog == "DESI Legacy Surveys DR10").to_numpy()
    p["opt_catalog"] = p.catalog.map(SHORT)
    p["ls_type"] = np.where(is_ls, p.ls_type.fillna("").astype(str).str.upper(), "")
    p["type_group"] = np.where(is_ls, [C.ls_type_group(x) for x in p.ls_type], C.NOT_LS)
    p["r_stratum"] = np.where(is_ls, [C.ls_r_stratum(x) for x in p.ls_flux_r], C.NOT_LS)
    p["sep_bin"] = [L.bin_label(float(x), SEP_BINS) for x in pd.to_numeric(p.match_separation_arcsec, errors="coerce")]
    return p.drop(columns=["ls_flux_r"])


# ---- the verdicts --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
def verdicts(t, dom, acc) -> tuple[list[str], list[str]]:
    """(lenient, strict) verdict per pair.  ``t`` = truth id of the optical row (-1 none), ``dom`` = the anchor's dominant truth source (-1 none), ``acc`` = its acceptable set (tuple).
    correct: t is in the set (lenient) / t is the dominant source (strict); wrong: t exists and is not; unknown: t or the anchor's expected counterpart is missing."""
    lenient, strict = [], []
    for ti, di, ai in zip(t, dom, acc):
        lenient.append("unknown" if ti < 0 or not len(ai) else ("correct" if ti in ai else "wrong"))
        strict.append("unknown" if ti < 0 or di < 0 else ("correct" if ti == di else "wrong"))
    return lenient, strict


def judge(pairs: pd.DataFrame, anchors: pd.DataFrame, exp: pd.DataFrame, truth: pd.DataFrame, ref=None) -> pd.DataFrame:
    """``pairs`` with the truth id of the optical row (``truth_id``), the anchor's expected counterpart (``dom``, ``n_acc``), the two verdicts and, for the content of wrong pairs, ``dist_anchor_arcsec``
    (the pair's truth source to the anchor), ``dist_dom_arcsec`` (to the anchor's dominant source) and ``w_ratio`` (weight of the pair's truth source over the dominant one's; 0 = beyond 3 FWHM or no flux).
    ``in_edge`` and the anchor's detection id come from ``anchors``."""
    a = anchors[["object_id", "in_edge", "anchor_detection_id", "anchor_ra", "anchor_dec"]].assign(dom=exp.dom.to_numpy(), n_acc=[len(x) for x in exp.acc], acc=exp.acc.to_numpy())
    p = pairs.merge(a, on="object_id", how="left")
    p["truth_id"] = truth_ids(p.ra, p.dec, truth, ref)
    acc = [x if isinstance(x, tuple) else () for x in p.acc]
    p["verdict_lenient"], p["verdict_strict"] = verdicts(p.truth_id.to_numpy(), p.dom.fillna(-1).astype(int).to_numpy(), acc)
    p["dist_anchor_arcsec"], p["dist_dom_arcsec"], p["w_ratio"] = np.nan, np.nan, np.nan
    for cat in C.ANCHORS:
        col, fwhm = MA.LOWRES[cat]
        sel = ((p.anchor == cat) & (p.truth_id >= 0)).to_numpy()
        if not sel.any() or col not in truth.columns:
            continue
        t = p.truth_id.to_numpy()[sel]
        ar, ad = p.anchor_ra.to_numpy(dtype=float)[sel], p.anchor_dec.to_numpy(dtype=float)[sel]
        tr, td = truth.ra.to_numpy(dtype=float)[t], truth.dec.to_numpy(dtype=float)[t]
        p.loc[sel, "dist_anchor_arcsec"] = C.sep_arcsec(ar, ad, tr, td)
        dm = p.dom.fillna(-1).astype(int).to_numpy()[sel]
        has = dm >= 0
        dd = np.full(sel.sum(), np.nan)
        dd[has] = C.sep_arcsec(tr[has], td[has], truth.ra.to_numpy(dtype=float)[dm[has]], truth.dec.to_numpy(dtype=float)[dm[has]])
        p.loc[sel, "dist_dom_arcsec"] = dd
        wt, wd = source_weight(truth, t, ar, ad, col, fwhm), source_weight(truth, dm, ar, ad, col, fwhm)
        with np.errstate(divide="ignore", invalid="ignore"):
            p.loc[sel, "w_ratio"] = np.where(wd > 0, wt / wd, np.nan)
    return p.drop(columns=["acc", "anchor_ra", "anchor_dec"])


def measure_tables(assoc: pd.DataFrame, truth: pd.DataFrame, thresholds: dict, ls: pd.DataFrame, ra0: float, dec0: float, radius_arcmin: float) -> dict:
    """One field: the anchors (with their expected counterpart), the pairs (with their verdicts) and the premise counts.  Pure; ``n1_cosmos_truth.measure_field`` reads the files and calls this."""
    anchors = anchor_table(assoc, ra0, dec0, radius_arcmin)
    exp = expectations(anchors, truth)
    groups = L.groups_table(assoc)
    pairs = add_strata(build_pairs(assoc, thresholds, groups), ls)
    ident = rule_identity_mismatches(pairs, assoc, thresholds, groups)
    judged = judge(pairs, anchors, exp, truth)
    out_anchor = anchors.assign(dom=exp.dom.to_numpy(), n_acc=[len(x) for x in exp.acc])
    n = judged[judged.rule].groupby("object_id").agg(n_pairs_rule=("out", "size"), n_out_rule=("out", "sum")).reset_index()
    out_anchor = out_anchor.merge(n, on="object_id", how="left").fillna({"n_pairs_rule": 0, "n_out_rule": 0}).astype({"n_pairs_rule": int, "n_out_rule": int})
    premise = dict(**P.premise_counts(anchors), n_rule_identity_mismatch=int(ident), n_rule_nsep_missing=int(judged[judged.rule].nsep_missing.sum()), n_pair_position_missing=int((~np.isfinite(pd.to_numeric(judged.ra, errors="coerce")) | ~np.isfinite(pd.to_numeric(judged.dec, errors="coerce"))).sum()),
                   n_anchors_in_edge=int(anchors.in_edge.sum()), n_truth_rows=int(len(truth)), n_reference=int((truth["HSCimagAuto"] < MA.REF_MAG).sum()))  # fmt: skip
    return dict(anchors=out_anchor, pairs=judged, premise=premise)


# ---- counting ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
def main_scope(pairs: pd.DataFrame) -> pd.DataFrame:
    """The pairs the rule reads: the three catalogues of the rule cell, anchors inside the edge rule, a defined separation."""
    return pairs[pairs.rule & pairs.in_edge.astype(bool) & ~pairs.nsep_missing.astype(bool)]


def descriptive_scope(pairs: pd.DataFrame) -> pd.DataFrame:
    """Every catalogue (the rule cell and Gaia / SGA / Galaxy Zoo), anchors inside the edge rule, a defined separation: for the strata tables (descriptive; nothing reads them for a decision)."""
    return pairs[pairs.in_edge.astype(bool) & ~pairs.nsep_missing.astype(bool)]


def tally(pairs: pd.DataFrame, by: list) -> pd.DataFrame:
    """Counts per ``by`` and per side (``in`` / ``out`` of the cut): ``COUNT_COLS``."""
    p = pairs.assign(side=np.where(pairs.out.astype(bool), "out", "in"))
    for kind in KINDS:
        v = p[f"verdict_{kind}"]
        for name in VERDICTS:
            p[f"n_{name}_{kind}"] = (v == name).astype(int)
    p["n_pairs"] = 1
    return p.groupby([*by, "side"], sort=True)[list(COUNT_COLS)].sum().reset_index()


def p_value(correct, wrong) -> float:
    """correct / (correct + wrong); NaN when nothing is known."""
    n = correct + wrong
    return float(correct) / float(n) if n > 0 else float("nan")


def wilson(k: float, n: float, z: float = 1.96) -> tuple[float, float]:
    """Wilson score interval of k / n as FRACTIONS (``measure_association.wilson`` returns percent); (NaN, NaN) for n = 0."""
    if n <= 0:
        return float("nan"), float("nan")
    p = k / n
    den = 1.0 + z * z / n
    centre = (p + z * z / (2.0 * n)) / den
    half = z * math.sqrt(p * (1.0 - p) / n + z * z / (4.0 * n * n)) / den
    return max(0.0, centre - half), min(1.0, centre + half)


def field_bootstrap(num, den, n_boot: int = N_BOOT, seed: int = SEED, level: float = 95.0) -> dict:
    """Field bootstrap of sum(num) / sum(den): fields drawn with replacement (the field is the unit of independence), percentile interval over the resamples with a defined ratio.  Fraction units.
    Returns lo, hi and ``n_undefined`` (resamples with an empty denominator).  The same seed and field count give the same resamples for every cell."""
    num, den = np.asarray(num, dtype=float), np.asarray(den, dtype=float)
    n = len(num)
    if n == 0 or den.sum() <= 0:
        return dict(lo=float("nan"), hi=float("nan"), n_undefined=int(n_boot))
    w = np.random.default_rng(seed).multinomial(n, np.full(n, 1.0 / n), size=n_boot).astype(float)
    s_num, s_den = w @ num, w @ den
    ok = s_den > 0
    r = s_num[ok] / s_den[ok]
    lo_q, hi_q = (100.0 - level) / 2.0, 100.0 - (100.0 - level) / 2.0
    return dict(lo=float(np.percentile(r, lo_q)) if len(r) else float("nan"), hi=float(np.percentile(r, hi_q)) if len(r) else float("nan"), n_undefined=int((~ok).sum()))


def field_counts(pairs: pd.DataFrame, fields: list, anchors: pd.DataFrame | None = None) -> pd.DataFrame:
    """Counts per field x anchor scope (``all``, AllWISE, 2MASS PSC) x side, for the main scope; fields without a pair in a cell get zeros (the bootstrap sums over every field).  With ``anchors`` (the
    anchor table of all fields, with ``field``) the columns ``n_anchors`` (inside the edge rule) are added."""
    p = main_scope(pairs)
    rows = []
    for scope in ANCHOR_SCOPES:
        sub = p if scope == "all" else p[p.anchor == scope]
        t = tally(sub, ["field"])
        full = pd.MultiIndex.from_product([list(fields), ["in", "out"]], names=["field", "side"]).to_frame(index=False).merge(t, on=["field", "side"], how="left").fillna(0)
        full[list(COUNT_COLS)] = full[list(COUNT_COLS)].astype(int)
        full.insert(0, "anchor_scope", scope)
        if anchors is not None:
            a = anchors[anchors.in_edge.astype(bool)]
            a = a if scope == "all" else a[a.anchor == scope]
            full = full.merge(a.groupby("field").size().rename("n_anchors").reset_index(), on="field", how="left").fillna({"n_anchors": 0})
            full["n_anchors"] = full.n_anchors.astype(int)
        rows.append(full)
    return pd.concat(rows, ignore_index=True)


def pooled_summary(fc: pd.DataFrame, fields: list, label: str, n_boot: int = N_BOOT, seed: int = SEED) -> pd.DataFrame:
    """Pooled counts over ``fields`` per anchor scope, side and kind with p = correct / (correct + wrong), the pooled Wilson 95 % interval and the field-bootstrap 95 % interval, and the WIDER of the two
    (``wide_lo`` = min of the lower ends, ``wide_hi`` = max of the upper ends; a NaN end is left out): what the definition's reading rule would use.  This function reads no rule."""
    fc = fc[fc.field.isin(fields)].sort_values("field")
    rows = []
    for scope in ANCHOR_SCOPES:
        for side in ("in", "out"):
            c = fc[(fc.anchor_scope == scope) & (fc.side == side)].sort_values("field")
            for kind in KINDS:
                cor, wro, unk = c[f"n_correct_{kind}"].to_numpy(), c[f"n_wrong_{kind}"].to_numpy(), c[f"n_unknown_{kind}"].to_numpy()
                k, n = int(cor.sum()), int(cor.sum() + wro.sum())
                lo_w, hi_w = wilson(k, n)
                b = field_bootstrap(cor, cor + wro, n_boot, seed)
                rows.append(dict(fields_set=label, n_fields=int(len(c)), anchor_scope=scope, side=side, kind=kind, n_pairs=int(c.n_pairs.sum()), n_correct=k, n_wrong=int(wro.sum()), n_unknown=int(unk.sum()),
                                 unknown_share=float(unk.sum()) / float(c.n_pairs.sum()) if c.n_pairs.sum() else float("nan"), p=p_value(k, int(wro.sum())), wilson_lo=lo_w, wilson_hi=hi_w,
                                 boot_lo=b["lo"], boot_hi=b["hi"], boot_n_undefined=b["n_undefined"], wide_lo=float(np.fmin(lo_w, b["lo"])), wide_hi=float(np.fmax(hi_w, b["hi"]))))  # fmt: skip
    return pd.DataFrame(rows)


def strata_table(pairs: pd.DataFrame, by: str, descriptive: bool = False) -> pd.DataFrame:
    """Pooled counts per stratum (``by`` = ``opt_catalog``, ``type_group``, ``sep_bin``, ``r_stratum``), side and anchor scope, with p (lenient and strict) and the Wilson interval (descriptive: no
    bootstrap).  ``descriptive`` adds the Gaia / SGA / Galaxy Zoo pairs (``in_rule_scope`` False)."""
    p = descriptive_scope(pairs) if descriptive else main_scope(pairs)
    rows = []
    for scope in ANCHOR_SCOPES:
        sub = p if scope == "all" else p[p.anchor == scope]
        t = tally(sub, [by])
        for _, r in t.iterrows():
            row = {by: r[by], "anchor_scope": scope, "side": r.side, **{c: int(r[c]) for c in COUNT_COLS}}
            for kind in KINDS:
                k, w = int(r[f"n_correct_{kind}"]), int(r[f"n_wrong_{kind}"])
                lo, hi = wilson(k, k + w)
                row.update({f"p_{kind}": p_value(k, w), f"wilson_lo_{kind}": lo, f"wilson_hi_{kind}": hi})
            if by == "opt_catalog":
                row["in_rule_scope"] = bool(r[by] in {SHORT[c] for c in RULE_CATALOGS})
            rows.append(row)
    return pd.DataFrame(rows)


def wrong_content(pairs: pd.DataFrame, fields: list | None = None) -> pd.DataFrame:
    """What wrong pairs are (descriptive): per anchor scope, side and kind, the number of wrong pairs and the quantiles (``WRONG_QUANTILES``) of the distance of the pair's truth source from the anchor's
    dominant source (``dist_dom_arcsec``), from the anchor itself (``dist_anchor_arcsec``) and of the weight ratio (``w_ratio``, 0 = beyond 3 FWHM, no flux)."""
    p = main_scope(pairs)
    if fields is not None:
        p = p[p.field.isin(fields)]
    rows = []
    for scope in ANCHOR_SCOPES:
        sub = p if scope == "all" else p[p.anchor == scope]
        for side, d in (("in", sub[~sub.out.astype(bool)]), ("out", sub[sub.out.astype(bool)])):
            for kind in KINDS:
                w = d[d[f"verdict_{kind}"] == "wrong"]
                row = dict(anchor_scope=scope, side=side, kind=kind, n_wrong=int(len(w)))
                for col in ("dist_dom_arcsec", "dist_anchor_arcsec", "w_ratio"):
                    v = pd.to_numeric(w[col], errors="coerce").dropna().to_numpy(dtype=float)
                    row[f"n_{col}"] = int(len(v))
                    row.update({f"{col}_q{q}": (float(np.percentile(v, q)) if len(v) else float("nan")) for q in WRONG_QUANTILES})
                rows.append(row)
    return pd.DataFrame(rows)


def x1_value(summary: pd.DataFrame) -> pd.DataFrame:
    """The value of cutting every out-of-cut pair (X1, symmetric cut) as the cut would see it: the correct pairs lost and the wrong pairs removed (and the unknown ones), per fields set, anchor scope and kind.
    Where the removed rows would go is not measured here (that needs stage 1 run with the cut)."""
    o = summary[summary.side == "out"]
    return pd.DataFrame(dict(fields_set=o.fields_set.to_numpy(), anchor_scope=o.anchor_scope.to_numpy(), kind=o.kind.to_numpy(), n_out_pairs=o.n_pairs.to_numpy(), correct_pairs_lost=o.n_correct.to_numpy(),
                             wrong_pairs_removed=o.n_wrong.to_numpy(), unknown_pairs_cut=o.n_unknown.to_numpy(), correct_share_of_known=o.p.to_numpy()))  # fmt: skip


def quantiles_row(x, qs=(5, 25, 50, 75, 95)) -> dict:
    v = np.asarray(pd.to_numeric(pd.Series(x), errors="coerce").dropna(), dtype=float)
    return {f"sep_arcsec_q{q}": (float(np.percentile(v, q)) if len(v) else float("nan")) for q in qs}


def n1_contrast(pairs: pd.DataFrame, earlier_counts: pd.DataFrame | None = None, earlier_quantiles: pd.DataFrame | None = None, fields: list | None = None) -> pd.DataFrame:
    """The sample next to the first N1 measurement: share of the pairs outside the cut (M_out / M, rule cell, anchors inside the edge rule) and the quantiles of the separation of the out pairs.  COSMOS
    side from ``pairs``; the ``rless_third`` side is copied from the first measurement's ``chance_counts.csv`` (real run, scope ``all``: ``A``, ``S_in``, ``S_out``) and ``chance_quantiles.csv`` (rows
    ``real (M_out)`` of scope ``all``) when given."""
    p = main_scope(pairs)
    if fields is not None:
        p = p[p.field.isin(fields)]
    rows = []
    for scope in ANCHOR_SCOPES:
        sub = p if scope == "all" else p[p.anchor == scope]
        o = sub[sub.out.astype(bool)]
        rows.append(dict(source="COSMOS deep_cosmos_1-9" if fields is None else f"COSMOS {len(fields)} fields", anchor_scope=scope, n_pairs=int(len(sub)), n_out=int(len(o)), out_share=float(len(o)) / float(len(sub)) if len(sub) else float("nan"),
                         **quantiles_row(o.match_separation_arcsec)))  # fmt: skip
    if earlier_counts is not None:
        real = earlier_counts[(earlier_counts.run == "real") & (earlier_counts.scope == "all")]
        for _, r in real.iterrows():
            q = earlier_quantiles[(earlier_quantiles.arm == r.arm) & (earlier_quantiles.scope == "all") & (earlier_quantiles.rows == "real (M_out)")] if earlier_quantiles is not None else None
            qd = {f"sep_arcsec_q{k}": (float(q[f"sep_arcsec_q{k}"].iloc[0]) if q is not None and len(q) else float("nan")) for k in (5, 25, 50, 75, 95)}
            n_in, n_out = int(r.S_in), int(r.S_out)
            rows.append(dict(source=f"rless_third {r.arm} (first N1 measurement)", anchor_scope="all", n_pairs=n_in + n_out, n_out=n_out, out_share=float(n_out) / float(n_in + n_out) if n_in + n_out else float("nan"), **qd))
    return pd.DataFrame(rows)
