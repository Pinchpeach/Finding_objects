#!/usr/bin/env python3
"""E1 (our completeness at the same STAR false-positive count as a published list) and E3 (list completeness by LS r and z bins), offline (``SPEC_E1_E3_LISTS_2026-12-10.md``).

    python e1_e3_lists.py --truth sdss_sky/truth.csv --manifest sdss_sky/manifest.csv --catalog-root sdss_sky/catalog_features \
        --our-label results_2026-12-08_m2_label/our_label.csv --our-prob results_2026-12-10_e1_e3/e1_derive/our_prob.csv \
        --coverage results_2026-12-10_m2_scoring_inputs/scoring_inputs/m2_coverage_scoring.json \
        --membership catnorth=... --membership quaia=... --membership shu_c75=... \
        --m2-paired results_2026-12-10_m2_scored/m2_paired.csv --m2-rates results_2026-12-10_m2_scored/m2_rates.csv \
        --ourside-rates results_2026-12-08_ourside/values/rates_fusion.csv --prereg-commit COMMIT --out DIR

It reads the train objects only (``cv_folds.reject_split_ids`` through ``score_m2.list_flags``), the truth class / ``z`` / ``gal_b``, the Gaia G and DSC columns, the LS ``flux_r`` (the frame of
``our_side_experiments.build``, imported, not copied), the fixed label table L, the re-derived probability table of ``e1_derive_probs.py`` and the membership tables of M2.  It computes; it does not
choose a threshold and it does not decide (the verdicts, and the Q1 / Q3 predictions, belong to the research-direction session).

E1.  For a cell (list, Gaia G bin, high |b|, inside the list's locked coverage) and a score column of ours (``post`` = ``p_qso``, ``fusion`` = ``p_qso_training_prior``, ``lik`` = ``likelihood_qso``):
the curve "QSO if score >= t" at every distinct score (plus t = +inf); the list is one binary point (its ``member`` flag; no list probability is ever read).
(a) ``C_match`` = the largest completeness of a curve point whose STAR false positives are <= k, k = the list's STAR false positives in the cell;
(b) the STAR / GALAXY false positives of the strictest threshold whose completeness is >= the list's.  D = C_match - C_list (percentage points) with a paired, class-stratified object bootstrap
(B = 10,000, ``SeedSequence(20261210)`` spawned per cell; the threshold is matched again in every replicate; GALAXY objects do not enter D and are not drawn).
The thresholds are chosen on the sample they are scored on: the result is an upper bound for ours, not an adoption criterion.
The bootstrap interval of D is kept as a REFERENCE only (``ref_boot_*``): its replicate threshold is an extreme order statistic, for which the bootstrap is not consistent (specification section 7.2).
What is judged is the fixed-threshold table (``e1_fixed_thresholds.csv``, specification section 7.3): for the thresholds that allow our STAR false positives j = 0, 1, 2 (and the list's own k), the paired
completeness difference ours - list on the same QSOs with its Newcombe interval, the exact McNemar p, and our STAR / GALAXY false positives with Clopper-Pearson intervals; the row with j == k is marked ``matched_k``.
The intervals are conditional on the fixed threshold, and the threshold was chosen on this sample.

E3.  Completeness of each list (and of ours, from L) by LS r bin and z bin of the spectroscopic QSOs, with the two denominators of M2: (a) the QSOs the list can see, (b) all QSOs of the cell.

Self-checks (the run stops on any difference): the default point of L (``fusion_class`` / ``fusion_argmax_class`` == QSO) and the list points of every E1 cell equal ``m2_paired.csv`` / ``m2_rates.csv``;
the curve end points; the E3 totals equal ``m2_rates.csv`` and our E3 cells (denominator b) equal the our-side table of the evaluation (``rates_fusion.csv``)."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
import make_our_label as M  # noqa: E402
import our_side_experiments as OS  # noqa: E402
import run_info as RI  # noqa: E402
import score_m2 as SM  # noqa: E402

SEED = 20261210
BOOT = 10_000
CELLS = (("T1", "catnorth", "20-20.5"), ("T2", "catnorth", "20.5-21"), ("T3", "quaia", "20-20.5"), ("X1", "shu_c75", "20-20.5"), ("X2", "shu_c75", "20.5-21"))  # X1, X2: auxiliary, descriptive (not S1/S2: those are the E7b strata)
J_VALUES = (0, 1, 2)  # the numbers of our STAR false positives the fixed-threshold table allows (specification section 7.3); the list's own k is added when it lies outside
Q1_MARGIN_PP = -3.0  # the margin of the prediction Q1, compared by arithmetic only (the verdict belongs to the research-direction session)
Q1_TOL = 1e-9  # percentage points: a difference of exactly -3 counts (0.40 - 0.43 is -3.0000000000000027 in floating point) is not "below" the margin
B_STRATUM = "highb"  # the same |b| stratum for the main and the auxiliary cells (specification section 5)
SCORES = {"post": "p_qso", "fusion": "p_qso_training_prior", "lik": "likelihood_qso"}
LISTS = ("catnorth", "quaia", "shu_c75", "gaia_dsc")
E3_SCOPES = ("highb", "all")
R_GE22 = ("22-23", ">=23")
CLASSES = ("QSO", "STAR", "GALAXY")
OUR_LABELS = {"our_fusion": ("fusion", "fusion_class"), "our_fusion_argmax": ("fusion_argmax", "fusion_argmax_class")}
PROB_COLUMN = re.compile(r"(^|_)(p|prob|proba|probability|pqso|pgal|pss)(_|$)|^p[A-Z]|prob", re.I)
CONDITIONAL_SENTENCE = "문턱은 이 표본에서 골랐고, 구간은 문턱을 고정한 조건부이다. (The thresholds were chosen on this sample; the intervals are conditional on the fixed threshold.)"
BOOT_NOTE = ("Reference only: the replicate threshold is an extreme order statistic (the (k+1)-th highest STAR score; the maximum when k = 0), for which the nonparametric bootstrap is not consistent and the percentile interval is biased "
             "upward (Bickel & Freedman 1981, Ann. Statist. 9, 1196, as cited by the evaluation session); it is not used for any judgment.")
LIMIT_SENTENCE = ("The thresholds of ours are moved on the sample they are scored on (the list is one fixed point): the matched completeness is an upper bound for ours, not evidence for adopting a threshold. "
                  "No list probability column is read.")


# --- guards -----------------------------------------------------------------------------------------------------------------------------------------------------
def reject_list_probability_columns(columns, name: str = "list") -> None:
    """A membership table that carries a probability-like column is refused: a list is one binary point, never a curve (the locked document forbids a list-side threshold sweep)."""
    bad = [c for c in columns if PROB_COLUMN.search(str(c))]
    if bad:
        raise ValueError(f"{name}: the membership table has probability-like column(s) {bad}; a list probability must not be an input of E1")


def prepare_scores(values) -> np.ndarray:
    """Float scores; a missing score stays NaN (counted as 'not QSO' at every threshold).  An infinite value or one outside [0, 1] is not a probability: the run stops."""
    s = pd.to_numeric(pd.Series(values), errors="coerce").to_numpy(float)
    if np.isinf(s).any():
        raise ValueError("a score column holds an infinite value")
    fin = s[np.isfinite(s)]
    if len(fin) and (fin.min() < 0.0 or fin.max() > 1.0):
        raise ValueError(f"a score column leaves [0, 1] (min {fin.min()}, max {fin.max()}): not a probability")
    return s


def _ci(k: int, n: int) -> tuple[float, float, float]:
    """rate and Clopper-Pearson 95 % interval; NaN where the denominator is smaller than ``score_m2.MIN_CELL`` (counts only)."""
    if n < SM.MIN_CELL:
        return float("nan"), float("nan"), float("nan")
    lo, hi = SM.clopper_pearson(int(k), int(n))
    return k / n, lo, hi


# --- E1: curve and matched points ------------------------------------------------------------------------------------------------------------------------------
def curve_points(score, truth) -> pd.DataFrame:
    """One row per threshold, ascending: ``t`` = every distinct finite score, then ``+inf``; ``n_qso_hit`` / ``n_star_hit`` / ``n_gal_hit`` = objects of that truth class with score >= t.
    A missing score is below every threshold (never a hit)."""
    s = np.asarray(score, float)
    t = np.asarray(truth)
    fin = np.isfinite(s)
    vals = np.unique(s[fin])
    ts = np.concatenate([vals, [np.inf]])
    out = {"t": ts}
    for name, cls in (("n_qso_hit", "QSO"), ("n_star_hit", "STAR"), ("n_gal_hit", "GALAXY")):
        sc = np.sort(s[fin & (t == cls)])
        out[name] = len(sc) - np.searchsorted(sc, ts, side="left")
    return pd.DataFrame(out)


def match_same_fp(curve: pd.DataFrame, k: int) -> dict:
    """(a): of the curve points with at most ``k`` STAR false positives the one with the most QSOs; among equal QSO counts the highest threshold."""
    ok = curve[curve["n_star_hit"] <= k]
    best = ok["n_qso_hit"].max()
    row = ok[ok["n_qso_hit"] == best].sort_values("t").iloc[-1]
    return dict(n_qso=int(row["n_qso_hit"]), n_star=int(row["n_star_hit"]), n_gal=int(row["n_gal_hit"]), t=float(row["t"]))


def match_same_completeness(curve: pd.DataFrame, c_count: int) -> dict:
    """(b): the strictest threshold (largest t) whose QSO count is at least ``c_count``; ``reached`` False when even the loosest threshold stays below (then the maximum is reported)."""
    ok = curve[curve["n_qso_hit"] >= c_count]
    if ok.empty:
        return dict(reached=False, max_qso=int(curve["n_qso_hit"].max()))
    row = ok.sort_values("t").iloc[-1]
    return dict(reached=True, t=float(row["t"]), n_qso=int(row["n_qso_hit"]), n_star=int(row["n_star_hit"]), n_gal=int(row["n_gal_hit"]))


def closed_form_match(star_scores, qso_scores, k) -> np.ndarray | int:
    """The QSO count of (a) without building the curve: with s_cut = the (k+1)-th highest finite STAR score (-inf when there are not that many), the allowed thresholds are the observed scores above
    s_cut, the loosest of them keeps every QSO with score > s_cut.  Equal to ``match_same_fp`` (a test compares them); the bootstrap uses this form, vectorised over the replicates."""
    ss = np.sort(np.where(np.isfinite(star_scores), star_scores, -np.inf))[::-1]
    ss = np.concatenate([ss, [-np.inf]])
    cut = ss[min(int(k), len(ss) - 1)]  # k above the number of STARs: nothing to cut (the padded -inf)
    qs = np.where(np.isfinite(qso_scores), qso_scores, -np.inf)
    return int((qs > cut).sum())


def bootstrap_d(arrays: dict[str, tuple[np.ndarray, np.ndarray]], qso_list: np.ndarray, star_list: np.ndarray, B: int, rng: np.random.Generator, chunk: int = 1000) -> dict[str, np.ndarray]:
    """D (percentage points) of B paired, class-stratified bootstrap replicates, one array per score column; the QSO and STAR draws of a replicate are shared by the score columns (the same
    objects, the same list flags: a pair).  ``arrays[name] = (qso_scores, star_scores)`` with a missing score as -inf."""
    nq, ns = len(qso_list), len(star_list)
    if nq == 0 or ns == 0:
        raise ValueError("a cell without QSOs or without STARs has no matched point")
    out = {n: [] for n in arrays}
    done = 0
    while done < B:
        b = min(chunk, B - done)
        iq = rng.integers(0, nq, size=(b, nq))
        is_ = rng.integers(0, ns, size=(b, ns))
        k = star_list[is_].sum(axis=1).astype(int)
        cl = qso_list[iq].sum(axis=1)
        for name, (qs, ss) in arrays.items():
            srt = np.sort(ss[is_], axis=1)[:, ::-1]
            srt = np.concatenate([srt, np.full((b, 1), -np.inf)], axis=1)
            cut = np.take_along_axis(srt, k[:, None], axis=1)[:, 0]
            cm = (qs[iq] > cut[:, None]).sum(axis=1)
            out[name].append(100.0 * (cm - cl) / nq)
        done += b
    return {n: np.concatenate(v) for n, v in out.items()}


def e1_cell(cell: str, lst: str, g: str, sub: pd.DataFrame, flag: np.ndarray, score_cols: dict[str, str], B: int, seed_seq) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """The curves and the matched-point rows of one cell: ``sub`` = the cell's objects (``truth_class`` and one column per score), ``flag`` = the list's ``member`` flag of those objects."""
    truth = sub["truth_class"].to_numpy()
    if not set(np.unique(truth)) <= set(CLASSES):
        raise ValueError(f"{cell}: truth classes {sorted(set(truth) - set(CLASSES))} are not QSO / STAR / GALAXY")
    flag = np.asarray(flag, bool)
    q, s_, gm = truth == "QSO", truth == "STAR", truth == "GALAXY"
    nq, ns, ng = int(q.sum()), int(s_.sum()), int(gm.sum())
    kq, ks, kg = int(flag[q].sum()), int(flag[s_].sum()), int(flag[gm].sum())
    arrays = {}
    for name, col in score_cols.items():
        v = prepare_scores(sub[col])
        v = np.where(np.isfinite(v), v, -np.inf)
        arrays[name] = (v[q], v[s_])
    rng = np.random.default_rng(seed_seq)
    boot = bootstrap_d(arrays, flag[q].astype(int), flag[s_].astype(int), B, rng)
    curves, rows = [], []
    for name, col in score_cols.items():
        sc = prepare_scores(sub[col])
        cv = curve_points(sc, truth)
        cv.insert(0, "score", name)
        cv.insert(0, "cell", cell)
        for src, tot, dst in (("n_qso_hit", nq, "C"), ("n_star_hit", ns, "F_star"), ("n_gal_hit", ng, "F_gal")):
            ci = [_ci(int(k), tot) for k in cv[src]]
            cv[dst], cv[f"{dst}_lo"], cv[f"{dst}_hi"] = [c[0] for c in ci], [c[1] for c in ci], [c[2] for c in ci]
        curves.append(cv)
        full = cv.drop(columns=["cell", "score"])
        mt = match_same_fp(full, ks)
        if mt["n_qso"] != closed_form_match(sc[s_], sc[q], ks):
            raise RuntimeError(f"{cell}/{name}: the curve and the closed form of the matched point disagree")
        rv = match_same_completeness(full, kq)
        cm, lo, hi = _ci(mt["n_qso"], nq)
        cl, cl_lo, cl_hi = _ci(kq, nq)
        d = boot[name]
        row = dict(cell=cell, list=lst, g_stratum=g, b_stratum=B_STRATUM, score=name, score_column=col, n_qso=nq, n_star=ns, n_gal=ng,
                   n_score_missing_qso=int((~np.isfinite(sc[q])).sum()), n_score_missing_star=int((~np.isfinite(sc[s_])).sum()), n_score_missing_gal=int((~np.isfinite(sc[gm])).sum()),
                   list_qso_n=kq, list_star_n=ks, list_gal_n=kg, C_L=cl, C_L_lo=cl_lo, C_L_hi=cl_hi,
                   F_star_L=_ci(ks, ns)[0], F_gal_L=_ci(kg, ng)[0],
                   match_k=ks, match_C_n=mt["n_qso"], match_C=cm, match_C_lo=lo, match_C_hi=hi, match_F_star_n=mt["n_star"], match_F_gal_n=mt["n_gal"], match_t=mt["t"],
                   D_pp=100.0 * (mt["n_qso"] - kq) / nq, ref_boot_D_lo=float(np.percentile(d, 2.5)), ref_boot_D_hi=float(np.percentile(d, 97.5)), ref_boot_D_sd=float(np.std(d, ddof=1)),
                   ref_boot_B=int(len(d)), ref_boot_seed=SEED, reached=rv["reached"])
        if rv["reached"]:
            row.update(rev_C_n=kq, rev_t=rv["t"], rev_F_star_n=rv["n_star"], rev_F_star=_ci(rv["n_star"], ns)[0], rev_F_gal_n=rv["n_gal"], rev_F_gal=_ci(rv["n_gal"], ng)[0], rev_max_C_n=np.nan)
        else:
            row.update(rev_C_n=kq, rev_t=np.nan, rev_F_star_n=np.nan, rev_F_star=np.nan, rev_F_gal_n=np.nan, rev_F_gal=np.nan, rev_max_C_n=rv["max_qso"])
        rows.append(row)
    info = dict(cell=cell, list=lst, n_qso=nq, n_star=ns, n_gal=ng, list_star_fp=ks)
    return pd.concat(curves, ignore_index=True), pd.DataFrame(rows), info


def fixed_threshold_rows(cell: str, lst: str, g: str, sub: pd.DataFrame, flag: np.ndarray, score_cols: dict[str, str], js=J_VALUES) -> pd.DataFrame:
    """The fixed-threshold table of one cell (specification section 7.3): for every score column and every j in ``js`` (plus the list's own STAR false-positive count k) the threshold of
    ``match_same_fp(curve, j)``; on the cell's QSOs the paired counts ours / list (ours = score >= t, a missing score is not QSO), the difference ours - list in percentage points with its Newcombe
    interval (conditional on the threshold), the exact McNemar p of the two discordant counts, and our and the list's STAR / GALAXY false positives with Clopper-Pearson intervals.
    ``matched_k`` marks the row whose j equals k, read here from the list-side counts of ``flag`` (never typed in).  A QSO denominator below ``SM.MIN_CELL`` keeps the counts only."""
    truth = sub["truth_class"].to_numpy()
    if not set(np.unique(truth)) <= set(CLASSES):
        raise ValueError(f"{cell}: truth classes {sorted(set(truth) - set(CLASSES))} are not QSO / STAR / GALAXY")
    flag = np.asarray(flag, bool)
    q, s_, gm = truth == "QSO", truth == "STAR", truth == "GALAXY"
    nq, ns, ng = int(q.sum()), int(s_.sum()), int(gm.sum())
    kq, ks, kg = int(flag[q].sum()), int(flag[s_].sum()), int(flag[gm].sum())
    rows = []
    for name, col in score_cols.items():
        sc = prepare_scores(sub[col])
        cvf = curve_points(sc, truth)
        for j in sorted(set(int(x) for x in js) | {ks}):
            mt = match_same_fp(cvf, j)
            ours = np.isfinite(sc) & (sc >= mt["t"])
            both, ours_only = int((ours & flag & q).sum()), int((ours & ~flag & q).sum())
            list_only = int((~ours & flag & q).sum())
            neither = nq - both - ours_only - list_only
            o_star, o_gal = int((ours & s_).sum()), int((ours & gm).sum())
            if (both + ours_only, o_star, o_gal) != (mt["n_qso"], mt["n_star"], mt["n_gal"]):
                raise RuntimeError(f"{cell}/{name}/j={j}: the objects at the threshold disagree with the curve point")
            if nq >= SM.MIN_CELL:
                d, lo, hi = (100.0 * x for x in SM.newcombe_paired(both, ours_only, list_only, neither))
                p = SM.exact_mcnemar(ours_only, list_only)
            else:
                d = lo = hi = p = float("nan")
            row = dict(cell=cell, list=lst, g_stratum=g, b_stratum=B_STRATUM, score=name, score_column=col, j=j, k=ks, matched_k=bool(j == ks), t=mt["t"], n_qso=nq, n_star=ns, n_gal=ng,
                       both=both, ours_only=ours_only, list_only=list_only, neither=neither, ours_qso_n=both + ours_only, list_qso_n=kq,
                       C_ours=_ci(both + ours_only, nq)[0], C_list=_ci(kq, nq)[0], diff_pp=d, diff_lo_pp=lo, diff_hi_pp=hi, mcnemar_p=p,
                       diff_pp_ge_m3=(bool(d >= Q1_MARGIN_PP - Q1_TOL) if np.isfinite(d) else None), diff_lo_ge_m3=(bool(lo >= Q1_MARGIN_PP - Q1_TOL) if np.isfinite(lo) else None))
            for tag, n_s, n_g in (("ours", o_star, o_gal), ("list", ks, kg)):
                for cls, kk, nn in (("star", n_s, ns), ("gal", n_g, ng)):
                    rate, rlo, rhi = _ci(kk, nn)
                    row.update({f"{tag}_{cls}_n": kk, f"{tag}_{cls}_rate": rate, f"{tag}_{cls}_lo": rlo, f"{tag}_{cls}_hi": rhi})
            rows.append(row)
    return pd.DataFrame(rows)


def check_k_against_m2(cell: str, lst: str, g: str, k: int, m2_rates: pd.DataFrame) -> None:
    """The list's STAR false-positive count read from the membership table equals the STAR ``k`` of ``m2_rates.csv`` of the same cell (denominator a, high |b|); any difference stops the run."""
    rr = m2_rates[(m2_rates["comparator"] == lst) & (m2_rates["denominator"] == "a") & (m2_rates["class_group"] == "STAR") & (m2_rates["g_stratum"] == g) & (m2_rates["b_stratum"] == B_STRATUM)]
    if len(rr) != 1:
        raise RuntimeError(f"{cell}: m2_rates has {len(rr)} STAR rows for {lst} / {g} / {B_STRATUM}, expected 1")
    if int(rr.iloc[0]["k"]) != int(k):
        raise RuntimeError(f"{cell}: the list's STAR false positives read from the membership table ({k}) differ from m2_rates.csv ({int(rr.iloc[0]['k'])})")


def check_fixed_rows(fixed: pd.DataFrame, matched: pd.DataFrame) -> None:
    """Self-checks of the fixed-threshold table (specification section 7.4); any failure raises: (1) exactly one ``matched_k`` row per cell x score and its counts equal the matched point of
    ``e1_matched.csv`` (same threshold, same objects); (2) the four paired counts add up to the cell's QSOs and ``both + list_only`` to the list's QSO count; (3) as j grows the threshold does not rise
    and our QSO / STAR / GALAXY counts do not fall; (4) our STAR false positives never exceed j."""
    for (cell, name), grp in fixed.groupby(["cell", "score"], sort=False):
        grp = grp.sort_values("j")
        mk = grp[grp["matched_k"]]
        if len(mk) != 1:
            raise RuntimeError(f"{cell}/{name}: {len(mk)} matched_k rows, expected exactly 1")
        m = matched[(matched["cell"] == cell) & (matched["score"] == name)]
        if len(m) != 1:
            raise RuntimeError(f"{cell}/{name}: e1_matched has {len(m)} rows, expected 1")
        m, r = m.iloc[0], mk.iloc[0]
        if (int(r["ours_qso_n"]), int(r["ours_star_n"]), int(r["ours_gal_n"]), r["t"]) != (int(m["match_C_n"]), int(m["match_F_star_n"]), int(m["match_F_gal_n"]), m["match_t"]) or int(r["j"]) != int(m["match_k"]):
            raise RuntimeError(f"{cell}/{name}: the matched_k row differs from the matched point of e1_matched.csv")
        if (grp["both"] + grp["ours_only"] + grp["list_only"] + grp["neither"] != grp["n_qso"]).any() or (grp["both"] + grp["list_only"] != grp["list_qso_n"]).any():
            raise RuntimeError(f"{cell}/{name}: the paired counts do not add up")
        if (grp["ours_star_n"] > grp["j"]).any():
            raise RuntimeError(f"{cell}/{name}: a row has more STAR false positives than j")
        if (np.diff(grp["t"].to_numpy(float)) > 0).any() or any((np.diff(grp[c].to_numpy(int)) < 0).any() for c in ("ours_qso_n", "ours_star_n", "ours_gal_n")):
            raise RuntimeError(f"{cell}/{name}: the thresholds are not monotone in j")


def check_curve_end_points(cv: pd.DataFrame, truth, score) -> None:
    """The last point (t = +inf) holds nothing; the first (lowest threshold) holds every object with a finite score, class by class."""
    last = cv.iloc[-1]
    if not (np.isinf(last["t"]) and last["n_qso_hit"] == 0 and last["n_star_hit"] == 0 and last["n_gal_hit"] == 0):
        raise RuntimeError("the curve does not end at (0, 0, 0)")
    fin = np.isfinite(np.asarray(score, float))
    t = np.asarray(truth)
    first = cv.iloc[0]
    for col, cls in (("n_qso_hit", "QSO"), ("n_star_hit", "STAR"), ("n_gal_hit", "GALAXY")):
        if len(cv) > 1 and first[col] != int((fin & (t == cls)).sum()):
            raise RuntimeError(f"the first curve point does not hold every scored {cls}")


# --- default point: the self-check against M2 --------------------------------------------------------------------------------------------------------------------------
def default_point_rows(cell: str, lst: str, g: str, mask: pd.Series, frame: pd.DataFrame, ours: dict[str, pd.Series], member: pd.Series, m2_paired: pd.DataFrame, m2_rates: pd.DataFrame) -> list[dict]:
    """Our default labels and the list on the cell's objects, per truth class, next to the M2 numbers; any difference raises."""
    rows = []
    for cmp_name in ours:
        for cls in CLASSES:
            m = mask & (frame["truth_class"] == cls)
            n, k_our, k_list = int(m.sum()), int((m & ours[cmp_name]).sum()), int((m & member).sum())
            pr = m2_paired[(m2_paired["a"] == cmp_name) & (m2_paired["b"] == lst) & (m2_paired["denominator"] == "a") & (m2_paired["class_group"] == cls) & (m2_paired["g_stratum"] == g) & (m2_paired["b_stratum"] == B_STRATUM)]
            rr = m2_rates[(m2_rates["comparator"] == lst) & (m2_rates["denominator"] == "a") & (m2_rates["class_group"] == cls) & (m2_rates["g_stratum"] == g) & (m2_rates["b_stratum"] == B_STRATUM)]
            if len(pr) != 1 or len(rr) != 1:
                raise RuntimeError(f"{cell}/{cmp_name}/{cls}: m2_paired has {len(pr)} and m2_rates {len(rr)} matching row(s), expected 1 each")
            p, r = pr.iloc[0], rr.iloc[0]
            m2_n, m2_our, m2_list = int(p["both"] + p["a_only"] + p["b_only"] + p["neither"]), int(p["both"] + p["a_only"]), int(p["both"] + p["b_only"])
            same = (n == m2_n == int(r["n"])) and (k_our == m2_our) and (k_list == m2_list == int(r["k"]))
            rows.append(dict(cell=cell, list=lst, label=cmp_name, truth_class=cls, n=n, our_k=k_our, list_k=k_list, m2_n=m2_n, m2_our_k=m2_our, m2_list_k=m2_list, m2_rates_n=int(r["n"]), m2_rates_k=int(r["k"]), equal=bool(same)))
            if not same:
                raise RuntimeError(f"{cell}/{cmp_name}/{cls}: our counts (n {n}, ours {k_our}, list {k_list}) differ from M2 (n {m2_n}/{int(r['n'])}, ours {m2_our}, list {m2_list}/{int(r['k'])})")
    return rows


# --- E3: list completeness by LS r and z -------------------------------------------------------------------------------------------------------------------------------
def e3_axes(frame: pd.DataFrame) -> list[tuple[str, str, pd.Series]]:
    """(axis, bin, mask) of the QSO cells: all, LS r fine bins (+ the merged ``>=22``), z bins; every bin is listed, also an empty one."""
    cells = [("all", "all", pd.Series(True, index=frame.index))]
    for b in OS.BIN_ORDER["r_fine"]:
        cells.append(("r_fine", b, frame["r_fine"] == b))
    cells.append(("r_ge22", ">=22", frame["r_fine"].isin(R_GE22)))
    for b in OS.BIN_ORDER["z_fine"]:
        cells.append(("z_fine", b, frame["z_fine"] == b))
    return cells


def e3_rows(frame: pd.DataFrame, member: dict[str, pd.Series], covered: dict[str, pd.Series], ours: pd.Series, scopes=E3_SCOPES) -> pd.DataFrame:
    """One row per scope x axis x bin x list x denominator.  ``a``: the QSOs the list can see; ``b``: every QSO of the cell (outside the coverage = missed).  Ours = L's ``fusion_class`` == QSO:
    on the same objects for ``a`` (paired difference, Newcombe interval, no p value), on the whole cell for ``b``.  A denominator below ``MIN_CELL`` shows the counts only."""
    rows = []
    qso = frame["truth_class"] == "QSO"
    for scope in scopes:
        sm = OS.scope_mask(frame, scope)
        for axis, b, am in e3_axes(frame):
            cell = sm & qso & am
            for lst in LISTS:
                mem, cov = member[lst], covered[lst]
                out_cov = int((cell & ~cov).sum())
                for den in ("a", "b"):
                    m = cell & cov if den == "a" else cell
                    n, k = int(m.sum()), int((m & mem).sum())
                    k_our = int((m & ours).sum())
                    rate, lo, hi = _ci(k, n)
                    our_rate, our_lo, our_hi = _ci(k_our, n)
                    row = dict(scope=scope, axis=axis, bin=b, list=lst, denominator=den, n=n, k=k, rate=rate, lo=lo, hi=hi, n_outside_coverage=out_cov, small_cell=n < SM.MIN_CELL,
                               our_k=k_our, our_rate=our_rate, our_lo=our_lo, our_hi=our_hi, diff_pp=np.nan, diff_lo=np.nan, diff_hi=np.nan)
                    if den == "a" and n >= SM.MIN_CELL:
                        both, a_only, b_only = int((m & ours & mem).sum()), int((m & ours & ~mem).sum()), int((m & ~ours & mem).sum())
                        d, dlo, dhi = SM.newcombe_paired(both, a_only, b_only, n - both - a_only - b_only)
                        row.update(diff_pp=100 * d, diff_lo=100 * dlo, diff_hi=100 * dhi)
                    rows.append(row)
    return pd.DataFrame(rows)


def e3_checks(e3: pd.DataFrame, m2_rates: pd.DataFrame, ourside: pd.DataFrame) -> pd.DataFrame:
    """E3 against the numbers already on record: (1) the axis-``all`` cells equal ``m2_rates.csv`` (QSO, G stratum ``all``) for every list and both denominators, ours (b) included;
    (2) our cells of the denominator ``b`` equal the our-side table (``rates_fusion.csv``: label fusion, QSO) cell by cell, ``>=22`` as the sum of ``22-23`` and ``>=23``.  Any difference raises."""
    rows = []
    for _, r in e3[(e3["axis"] == "all") & e3["scope"].isin(["highb", "all"])].iterrows():
        mr = m2_rates[(m2_rates["comparator"] == r["list"]) & (m2_rates["denominator"] == r["denominator"]) & (m2_rates["class_group"] == "QSO") & (m2_rates["g_stratum"] == "all") & (m2_rates["b_stratum"] == r["scope"])]
        if len(mr) != 1:
            raise RuntimeError(f"m2_rates has {len(mr)} rows for {r['list']}/{r['denominator']}/{r['scope']}")
        ok = int(mr.iloc[0]["n"]) == r["n"] and int(mr.iloc[0]["k"]) == r["k"]
        rows.append(dict(check="e3_total_vs_m2_rates", scope=r["scope"], axis="all", bin="all", list=r["list"], denominator=r["denominator"], n=r["n"], k=r["k"], ref_n=int(mr.iloc[0]["n"]), ref_k=int(mr.iloc[0]["k"]), equal=bool(ok)))
    one = e3[(e3["list"] == LISTS[0]) & (e3["denominator"] == "b")]  # ours does not depend on the list
    for _, r in one.iterrows():
        sc = ourside[(ourside["label"] == "fusion") & (ourside["scope"] == r["scope"]) & (ourside["truth_class"] == "QSO") & (ourside["axis"] == r["axis"]) & (ourside["bin"] == r["bin"])]
        if r["axis"] == "r_ge22":
            parts = ourside[(ourside["label"] == "fusion") & (ourside["scope"] == r["scope"]) & (ourside["truth_class"] == "QSO") & (ourside["axis"] == "r_fine") & ourside["bin"].isin(R_GE22)]
            ref_n, ref_k = int(parts["n"].sum()), int(parts["k"].sum())
            if len(parts) != len(R_GE22):
                raise RuntimeError("the our-side table lacks the 22-23 / >=23 cells")
        else:
            if len(sc) != 1:
                raise RuntimeError(f"the our-side table has {len(sc)} rows for {r['scope']}/{r['axis']}/{r['bin']}")
            ref_n, ref_k = int(sc.iloc[0]["n"]), int(sc.iloc[0]["k"])
        ok = (ref_n == r["n"]) and (ref_k == r["our_k"])
        rows.append(dict(check="our_e3_vs_ourside_table", scope=r["scope"], axis=r["axis"], bin=r["bin"], list="", denominator="b", n=r["n"], k=r["our_k"], ref_n=ref_n, ref_k=ref_k, equal=bool(ok)))
    out = pd.DataFrame(rows)
    bad = out[~out["equal"]]
    if len(bad):
        raise RuntimeError(f"{len(bad)} E3 check(s) differ from the record, first: {bad.iloc[0].to_dict()}")
    return out


# --- inputs ------------------------------------------------------------------------------------------------------------------------------------------------------------
def check_derive_info(prob_path: Path, label_sha: str) -> dict:
    """``our_prob.csv`` next to its ``our_prob.sha256`` and ``derive_info.json``: the hash matches, the table was made against this very L and reproduced it without a single difference."""
    side = prob_path.with_name("our_prob.sha256")
    if not side.exists():
        raise ValueError(f"{side} is missing")
    got = hashlib.sha256(prob_path.read_bytes()).hexdigest()
    if got != side.read_text().split()[0].strip().lower():
        raise ValueError(f"{prob_path}: SHA-256 {got} is not the recorded one")
    info = json.loads(prob_path.with_name("derive_info.json").read_text())
    if info.get("label_sha256") != label_sha:
        raise ValueError("derive_info.json was made against another label table")
    bad = {k: v for k, v in info["reproduction"].items() if k.startswith("differ_") and v}
    if bad:
        raise ValueError(f"the probability table does not reproduce L: {bad}")
    return info


def load_scores(frame: pd.DataFrame, path: Path) -> pd.DataFrame:
    p = pd.read_csv(path, dtype={"benchmark_id": str})
    if p["benchmark_id"].duplicated().any() or set(p["benchmark_id"]) != set(frame["benchmark_id"]):
        raise ValueError("the probability table does not hold exactly the train ids")
    missing = [c for c in SCORES.values() if c not in p.columns]
    if missing:
        raise ValueError(f"the probability table lacks {missing}")
    p = p.set_index("benchmark_id")
    out = frame.copy()
    for col in SCORES.values():
        out[col] = prepare_scores(frame["benchmark_id"].map(p[col]))
    return out


def read_membership(spec: str, frame: pd.DataFrame, manifest: pd.DataFrame) -> tuple[str, pd.Series]:
    name, path = spec.split("=", 1)
    head = pd.read_csv(path, nrows=0)
    reject_list_probability_columns(head.columns, name)
    table = pd.read_csv(path, dtype={"benchmark_id": str})
    return name, SM.list_flags(frame, name, table, manifest)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--truth", type=Path, required=True)
    ap.add_argument("--manifest", type=Path, required=True)
    ap.add_argument("--catalog-root", type=Path, required=True)
    ap.add_argument("--our-label", type=Path, required=True)
    ap.add_argument("--label-sha256", default="e9ede0e215386833ff8afcedc385dce4919a71815d59e29f36a40ba51a44b32c")
    ap.add_argument("--our-prob", type=Path, required=True, help="our_prob.csv of e1_derive_probs.py (next to its our_prob.sha256 and derive_info.json)")
    ap.add_argument("--coverage", type=Path, required=True, help="the locked m2_coverage_scoring.json")
    ap.add_argument("--membership", action="append", default=[], help="NAME=PATH of the M2 membership table of catnorth, quaia, shu_c75 (repeatable)")
    ap.add_argument("--m2-paired", type=Path, required=True)
    ap.add_argument("--m2-rates", type=Path, required=True)
    ap.add_argument("--ourside-rates", type=Path, required=True, help="results_2026-12-08_ourside/values/rates_fusion.csv")
    ap.add_argument("--prereg-commit", required=True, help="the specification commit (SPEC_E1_E3_LISTS_2026-12-10.md); must be an ancestor of HEAD with v2/ clean")
    ap.add_argument("--boot", type=int, default=BOOT)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    lock = M.require_lock(a.prereg_commit)
    sha = RI.sha256_file(a.our_label)
    if sha != a.label_sha256:
        raise RuntimeError(f"our_label.csv SHA-256 {sha} is not the locked {a.label_sha256}")
    derive = check_derive_info(a.our_prob, sha)
    t0 = RI.start()
    a.out.mkdir(parents=True, exist_ok=True)
    manifest = pd.read_csv(a.manifest, dtype={"benchmark_id": str})
    truth = pd.read_csv(a.truth, usecols=["benchmark_id", "truth_class", "gal_b", "dec", "z"], dtype={"benchmark_id": str})
    frame = OS.build(manifest, truth, a.catalog_root)
    label = pd.read_csv(a.our_label, dtype={"benchmark_id": str})
    if label["benchmark_id"].duplicated().any() or set(label["benchmark_id"]) != set(frame["benchmark_id"]):
        raise ValueError("the label table does not hold exactly the train ids")
    ours, missing = SM.our_flags(frame, label, {"fusion": "fusion_class", "fusion_argmax": "fusion_argmax_class"})
    if any(missing.values()):
        raise ValueError(f"label rows missing: {missing}")
    frame = load_scores(frame, a.our_prob)
    cfg = json.loads(a.coverage.read_text())
    member, covered = {}, {}
    for spec in a.membership:
        name, flag = read_membership(spec, frame, manifest)
        member[name] = flag
        covered[name] = SM.coverage_mask(frame, cfg[name])
    gm, gc = SM.gaia_flags(frame)
    member["gaia_dsc"], covered["gaia_dsc"] = gm["gaia_dsc"], gc["gaia_dsc"]
    missing_lists = [x for x in LISTS if x not in member]
    if missing_lists:
        raise ValueError(f"membership tables missing for {missing_lists}")
    m2_paired = pd.read_csv(a.m2_paired)
    m2_rates = pd.read_csv(a.m2_rates)
    ourside = pd.read_csv(a.ourside_rates)
    st = SM.strata(frame)
    seeds = np.random.SeedSequence(SEED).spawn(len(CELLS))
    curves, matched, infos, defaults, fixed = [], [], [], [], []
    for (cell, lst, g), ss in zip(CELLS, seeds):
        mask = covered[lst] & st[(g, B_STRATUM)]
        defaults += default_point_rows(cell, lst, g, mask, frame, {k: ours[k] for k in OUR_LABELS}, member[lst], m2_paired, m2_rates)
        sub = frame[mask]
        cv, mt, info = e1_cell(cell, lst, g, sub, member[lst][mask].to_numpy(), SCORES, a.boot, ss)
        check_k_against_m2(cell, lst, g, info["list_star_fp"], m2_rates)
        fixed.append(fixed_threshold_rows(cell, lst, g, sub, member[lst][mask].to_numpy(), SCORES))
        for name, col in SCORES.items():
            check_curve_end_points(cv[cv["score"] == name].drop(columns=["cell", "score"]).reset_index(drop=True), sub["truth_class"], sub[col])
        curves.append(cv)
        matched.append(mt)
        infos.append(info)
    matched_df, fixed_df = pd.concat(matched, ignore_index=True), pd.concat(fixed, ignore_index=True)
    check_fixed_rows(fixed_df, matched_df)
    pd.concat(curves, ignore_index=True).to_csv(a.out / "e1_curves.csv", index=False)
    matched_df.to_csv(a.out / "e1_matched.csv", index=False)
    fixed_df.to_csv(a.out / "e1_fixed_thresholds.csv", index=False)
    pd.DataFrame(defaults).to_csv(a.out / "e1_default_point.csv", index=False)
    e3 = e3_rows(frame, member, covered, ours["our_fusion"])
    e3.to_csv(a.out / "e3_lists_rates.csv", index=False)
    e3_checks(e3, m2_rates, ourside).to_csv(a.out / "e3_checks.csv", index=False)
    info = dict(prereg_commit=lock, label_sha256=sha, our_prob_sha256=hashlib.sha256(a.our_prob.read_bytes()).hexdigest(), derive_info=derive, seed=SEED, boot=a.boot, cells=infos, scores=SCORES,
                limitation=LIMIT_SENTENCE, conditional_interval=CONDITIONAL_SENTENCE, bootstrap_note=BOOT_NOTE, fixed_thresholds=dict(j=list(J_VALUES), q1_margin_pp=Q1_MARGIN_PP), b_stratum=B_STRATUM, seed_streams="np.random.SeedSequence(20261210).spawn(5), one stream per cell in the order of the cell list")
    (a.out / "e1_info.json").write_text(json.dumps(info, indent=1, sort_keys=True, default=str) + "\n")
    RI.write_args(a, ("truth", "manifest", "catalog_root", "our_label", "our_prob", "coverage", "membership", "m2_paired", "m2_rates", "ourside_rates"), t0=t0,
                  note="e1_e3_lists: matched operating points of ours vs published quasar lists (E1) and list completeness by LS r / z (E3); numbers only, no verdict", extra={"prereg_commit": lock})
    print(json.dumps({"cells": infos, "boot": a.boot}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
