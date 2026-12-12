#!/usr/bin/env python3
"""M2 scoring: our QSO label and the published quasar lists, on the same spectroscopic objects (``PREREG_M2_SCORING``), offline.

    python score_m2.py --manifest sdss_sky/manifest.csv --truth sdss_sky/truth.csv --gaia sdss_sky/catalog_features/gaia_dr3_trd.csv.gz \
        --our-label OUR.csv --our-cols fusion=primary_class gbm=gbm_class \
        --membership quaia=DIR/membership_quaia.csv.gz --membership catnorth=DIR/membership_catnorth.csv.gz ... --coverage coverage.json [--tests tests.json] --out DIR
    python score_m2.py --counts-only --manifest ... --truth ... --gaia ... --coverage coverage.json --out DIR      # the class counts per cell: truth labels, G, |b| only

What it reads: the train objects of the manifest ONLY (a table that holds a test or calibration id stops the run: ``cv_folds.reject_split_ids``), ``truth.csv`` (class, ``gal_b``, ``dec``),
the Gaia DR3 feature file (G, DSC-Combmod probabilities, the ``QSO`` flag, proper motion), our label per object and one membership table per list (``list_membership.py``).
Nothing in this file knows a list's columns, footprint or file: those are inputs, and they are written into the pre-registration after the test queries.  The tool computes;
it does not choose and it does not decide: ``m2_tests.csv`` holds the numbers of the pre-registered tests T1-T3 (difference, exact McNemar p, Holm p, the false-positive differences of STAR and
GALAXY in the same cells, with the discordant-pair counts and the size of ONE object in percentage points: the "<= +2 pp" line is crossed by one or two objects), the verdict rule is applied by
whoever owns it.  The coverage file has no defaults: a list without an entry gets the whole-sample denominator (b) only.

Per comparator (our labels, ``gaia_dsc`` = DSC-Combmod argmax is quasar (ties = no), ``gaia_dsc_p50`` = ``PQSO >= 0.5``, ``gaia_qsocand`` = the Gaia ``QSO`` flag, each list):
completeness of the spectroscopic QSOs and false-positive rate of the STARs, the GALAXYs and both together, by Gaia G bin x |b| stratum, with the Clopper-Pearson interval, under two denominators:
(a) the objects the comparator can see (its coverage), (b) every object of the stratum (an object outside the coverage is a member when the list's membership table says so and missed when it does not: the coverage window is not multiplied into the membership).  A cell with fewer than ``MIN_CELL`` objects in its denominator
shows the counts only: no rate, no interval, no test.  Our label against each other comparator on the SAME objects: the 2x2 table, the exact two-sided McNemar p, the difference with
Newcombe's paired Wilson interval and the exact conditional (binomial) interval of the share of the discordant pairs that favour ours.  No purity is computed: the sample is class balanced, not the sky.

Columns added at the right end of ``m2_rates.csv``, ``m2_paired.csv`` and ``m2_tests.csv`` (stage 4 of the M2 tool fixes; every older column and its order are unchanged, so each line of a new table starts with the
same line of the old table, see ``m2_prefix_check.py``):
  * ``wilson_lo``/``wilson_hi`` (rates) and ``disc_wilson_lo``/``disc_wilson_hi`` (paired): the Wilson score interval beside the exact one (Agresti & Coull 1998, Am. Stat. 52, 119: the exact interval is conservative; Brown, Cai & DasGupta 2001, Stat. Sci. 16, 101: Wilson is recommended for small n);
    Newcombe's paired interval stays method 10.  ``mcnemar_midp`` (paired, tests) and ``holm_midp`` (tests): the two-sided mid-p McNemar value (Fagerland, Lydersen & Laake 2013, BMC Med. Res. Methodol. 13, 91: the exact conditional test
    performs poorly, the mid-p test performs well; here mid-p = exact p - P(X = k) with k the smaller discordant count) and its Holm value over the same family as ``holm_p``.  The decision columns (``mcnemar_p``, ``holm_p``) are not touched.
  * ``*_literal`` (rates, paired): POST HOC (after the scoring of ``results_2026-12-10_m2_scored``; not part of the pre-registration), on the literal reading of pre-registration section 2 "an object outside the coverage is missed": in the
    denominator (b) a list member that lies outside the coverage window counts as missed (list-side flag = member AND in window).  The columns without the suffix keep the reading the stored tables were
    written with (a member outside the window is a member).  The two readings differ in denominator (b) only, and only for a member outside the window; in denominator (a) every ``*_literal`` column equals its plain twin.
  * the four p-value columns ``mcnemar_midp``, ``mcnemar_p_literal``, ``mcnemar_midp_literal``, ``holm_midp`` are written with six significant digits (``%.6g``), not ``%.6f``: a p of 1e-18 must not read 0.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import cv_folds  # noqa: E402
import run_info as RI  # noqa: E402

Z95 = 1.959964
G_LABELS = ("<19", "19-20", "20-20.5", "20.5-21", ">=21", "none")
G_MERGED = {"<20": ("<19", "19-20"), "20-21": ("20-20.5", "20.5-21"), "all": G_LABELS}
B_STRATA = ("all", "lowb", "highb")
LOWB_DEG = 20.0  # |b| < 20 deg is "lowb" (ledger 9.2)
MIN_CELL = 30  # a cell whose denominator is smaller than this shows the counts only: no rate, interval or test (research-direction draft section 5)
MIN_QSO_TEST = 100  # a pre-registered test whose cell holds fewer spectroscopic QSOs than this is descriptive and stays out of the Holm family (section 6)
COVERAGE_KEYS = {"dec_min", "dec_gt", "dec_max", "abs_b_min", "g_max", "needs_gaia"}
CLASS_GROUPS = ("QSO", "STAR", "GALAXY", "NONQSO")
PM_FAST_MAS = 62.5  # 1 arcsec over the ~16 yr between an SDSS epoch and Gaia 2016.0: a faster star can miss its row at 1 arcsec (pre-registration 3)


def wilson(k: int, n: int, z: float = Z95) -> tuple[float, float]:
    if n == 0:
        return float("nan"), float("nan")
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return float(max(c - h, 0.0)), float(min(c + h, 1.0))


def clopper_pearson(k: int, n: int, alpha: float = 0.05) -> tuple[float, float]:
    """The exact (Clopper-Pearson) two-sided interval of a binomial proportion."""
    from scipy.stats import beta

    if n == 0:
        return float("nan"), float("nan")
    lo = 0.0 if k == 0 else float(beta.ppf(alpha / 2, k, n - k + 1))
    hi = 1.0 if k == n else float(beta.ppf(1 - alpha / 2, k + 1, n - k))
    return lo, hi


def holm_adjust(p) -> list[float]:
    """Holm's step-down adjusted p-values (family-wise level alpha is then compared with the adjusted p)."""
    p = [float(x) for x in p]
    order = sorted(range(len(p)), key=lambda i: p[i])
    adj, run = [0.0] * len(p), 0.0
    for rank, i in enumerate(order):
        run = max(run, min(1.0, (len(p) - rank) * p[i]))
        adj[i] = run
    return adj


def exact_mcnemar(b: int, c: int) -> float:
    """Two-sided exact McNemar p from the two discordant counts (binomial, p = 1/2)."""
    from scipy.stats import binomtest

    n = b + c
    return 1.0 if n == 0 else float(binomtest(min(b, c), n, 0.5).pvalue)


def mcnemar_midp(b: int, c: int) -> float:
    """Two-sided mid-p McNemar value from the two discordant counts: twice the binomial (p = 1/2) tail BELOW the smaller count plus the point probability of that count (the exact test counts the point
    probability twice).  Written with the cdf below ``k`` so that a p of 1e-18 keeps its digits (1 - sf would lose them).  No discordant pair: 1."""
    from scipy.stats import binom

    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    return float(min(1.0, 2.0 * binom.cdf(k - 1, n, 0.5) + binom.pmf(k, n, 0.5)))


def newcombe_paired(both: int, a_only: int, b_only: int, neither: int, z: float = Z95) -> tuple[float, float, float]:
    """Difference p_a - p_b of two paired proportions and its Newcombe (1998) score interval with the correlation correction (Newcombe RG 1998, Statist. Med. 17, 2635-2650, method 10; checked against the original by the
    evaluation session on 2026-12-08, except the pairing of lower / upper limits, which was read from the structure of the formulas because the text extraction lost the
    subscripts; ``test_score_m2.py`` also checks its coverage by simulation)."""
    n = both + a_only + b_only + neither
    if n == 0:
        return float("nan"), float("nan"), float("nan")
    p1, p2 = (both + a_only) / n, (both + b_only) / n
    l1, u1 = wilson(both + a_only, n, z)
    l2, u2 = wilson(both + b_only, n, z)
    big_a = float((both + a_only)) * (b_only + neither) * (both + b_only) * (a_only + neither)
    big_b = float(both) * neither - float(a_only) * b_only
    if big_a == 0:
        phi = 0.0
    else:
        c = big_b - n / 2 if big_b > n / 2 else (0.0 if big_b >= 0 else big_b)
        phi = c / np.sqrt(big_a)
    d = p1 - p2
    lo = d - np.sqrt(max((p1 - l1) ** 2 + (u2 - p2) ** 2 - 2 * phi * (p1 - l1) * (u2 - p2), 0.0))
    hi = d + np.sqrt(max((u1 - p1) ** 2 + (p2 - l2) ** 2 - 2 * phi * (u1 - p1) * (p2 - l2), 0.0))
    return float(d), float(lo), float(hi)


def g_bin(g: pd.Series) -> pd.Series:
    """Gaia G bins ``[-inf,19) [19,20) [20,20.5) [20.5,21) [21,inf)`` (closed below, open above); a missing G (no Gaia row or no G) is ``none``."""
    g = pd.to_numeric(g, errors="coerce")
    out = pd.Series("none", index=g.index, dtype=object)
    ok = g.notna()
    for lo, hi, lab in ((-np.inf, 19.0, "<19"), (19.0, 20.0, "19-20"), (20.0, 20.5, "20-20.5"), (20.5, 21.0, "20.5-21"), (21.0, np.inf, ">=21")):
        out[ok & (g >= lo) & (g < hi)] = lab
    return out


def gaia_flags(gaia: pd.DataFrame) -> tuple[dict[str, pd.Series], dict[str, pd.Series]]:
    """(member, covered) of the three Gaia comparators.  The DSC is read only where its three probabilities exist; the ``QSO`` flag where a Gaia row exists."""
    p = gaia[["PQSO", "PGal", "PSS"]].apply(pd.to_numeric, errors="coerce")
    have = p.notna().all(axis=1)
    top = p.max(axis=1)
    argmax_qso = have & (p["PQSO"] == top) & (p["PQSO"] > p[["PGal", "PSS"]].max(axis=1))
    member = {"gaia_dsc": argmax_qso, "gaia_dsc_p50": have & (p["PQSO"] >= 0.5), "gaia_qsocand": pd.to_numeric(gaia["QSO"], errors="coerce").fillna(0).astype(int).eq(1) & gaia["has_gaia_row"]}
    covered = {"gaia_dsc": have, "gaia_dsc_p50": have, "gaia_qsocand": gaia["has_gaia_row"].astype(bool)}
    return member, covered


def coverage_mask(frame: pd.DataFrame, cfg: dict) -> pd.Series:
    """The objects a list can see: the sky window (``dec_min``/``dec_max``, ``abs_b_min``) and its input condition (``g_max``: a Gaia G below it; ``needs_gaia``: a Gaia G at all)."""
    bad = set(cfg) - COVERAGE_KEYS
    if bad:
        raise ValueError(f"unknown coverage key(s) {sorted(bad)}; allowed {sorted(COVERAGE_KEYS)}")
    m = pd.Series(True, index=frame.index)
    if cfg.get("dec_min") is not None:
        m &= frame["dec"] >= float(cfg["dec_min"])
    if cfg.get("dec_gt") is not None:
        m &= frame["dec"] > float(cfg["dec_gt"])
    if cfg.get("dec_max") is not None:
        m &= frame["dec"] <= float(cfg["dec_max"])
    if cfg.get("abs_b_min") is not None:
        m &= frame["gal_b"].abs() >= float(cfg["abs_b_min"])
    if cfg.get("needs_gaia"):
        m &= frame["g"].notna()
    if cfg.get("g_max") is not None:
        m &= frame["g"] < float(cfg["g_max"])  # a missing G compares False: no Gaia G, not inside the limit
    return m


def strata(frame: pd.DataFrame) -> dict[tuple[str, str], pd.Series]:
    """(G stratum, |b| stratum) -> object mask; the G strata are the six bins and the merged ``<20``, ``20-21``, ``all``."""
    out = {}
    low = frame["gal_b"].abs() < LOWB_DEG
    bmask = {"all": pd.Series(True, index=frame.index), "lowb": low, "highb": ~low}
    for gname, labs in {**{k: (k,) for k in G_LABELS}, **G_MERGED}.items():
        gm = frame["g_bin"].isin(labs)
        for bname, bm in bmask.items():
            out[(gname, bname)] = gm & bm
    return out


def class_masks(frame: pd.DataFrame) -> dict[str, pd.Series]:
    t = frame["truth_class"]
    return {"QSO": t == "QSO", "STAR": t == "STAR", "GALAXY": t == "GALAXY", "NONQSO": t.isin(["STAR", "GALAXY"])}


def _small(n: int) -> bool:
    return n < MIN_CELL


def rate_table(frame: pd.DataFrame, member: dict[str, pd.Series], covered: dict[str, pd.Series | None]) -> pd.DataFrame:
    """One row per (comparator, denominator, class group, G stratum, |b| stratum): objects, members, rate, Clopper-Pearson (exact) interval, small-cell mark.
    Denominator ``a`` = objects in the comparator's coverage (no row where no coverage is defined), ``b`` = every object of the stratum; ``k`` is the number of members in the cell,
    and in ``b`` a member outside the comparator's coverage still counts as a member.  The columns after ``small_cell`` are the stage-4 additions: the Wilson interval beside the exact one, and the
    ``*_literal`` columns (post hoc) that read ``b`` the other way: a member outside the coverage window is missed (``k_literal`` = members in the cell AND in the window; the same as ``k`` in ``a``, and for a
    comparator without a coverage entry)."""
    rows = []
    st, cm = strata(frame), class_masks(frame)
    nan = float("nan")
    for name, mem in member.items():
        for den in ("a", "b"):
            cov = covered.get(name)
            if den == "a" and cov is None:
                continue
            for grp, gm in cm.items():
                for (g, b), sm in st.items():
                    m = gm & sm & (cov if den == "a" else True)
                    n = int(m.sum())
                    k = int((m & mem).sum())
                    k_lit = k if cov is None else int((m & mem & cov).sum())
                    small = _small(n)
                    lo, hi = (nan, nan) if small else clopper_pearson(k, n)
                    wlo, whi = (nan, nan) if small else wilson(k, n)
                    if small:
                        r_lit, lo_lit, hi_lit, wlo_lit, whi_lit = nan, nan, nan, nan, nan
                    elif k_lit == k:
                        r_lit, lo_lit, hi_lit, wlo_lit, whi_lit = k / n, lo, hi, wlo, whi
                    else:
                        r_lit, (lo_lit, hi_lit), (wlo_lit, whi_lit) = k_lit / n, clopper_pearson(k_lit, n), wilson(k_lit, n)
                    rows.append(dict(comparator=name, denominator=den, class_group=grp, metric="completeness" if grp == "QSO" else "false_positive", g_stratum=g, b_stratum=b, n=n, k=k,
                                     rate=nan if small else k / n, lo=lo, hi=hi, small_cell=small, wilson_lo=wlo, wilson_hi=whi, k_literal=k_lit, rate_literal=r_lit, lo_literal=lo_lit, hi_literal=hi_lit,
                                     wilson_lo_literal=wlo_lit, wilson_hi_literal=whi_lit))
    return pd.DataFrame(rows)


def paired_table(frame: pd.DataFrame, a: str, b: str, member: dict[str, pd.Series], covered: dict[str, pd.Series | None]) -> pd.DataFrame:
    """Comparator ``a`` (ours) against ``b`` on the same objects: the 2x2 table, exact McNemar p and the Newcombe interval of rate_a - rate_b.
    Denominator ``a``: the objects ``b`` can see (ours is defined everywhere); ``b``: every object of the stratum (a member of ``b`` outside its coverage is a member in the 2x2 table).
    The columns after ``small_cell`` are the stage-4 additions: the mid-p McNemar value, the Wilson interval of the discordant share, and the ``*_literal`` columns (post hoc) with the list side
    read as member AND in the coverage window (a member outside the window is missed); ours is unchanged, so ``rate_a`` has no literal twin.  In denominator ``a`` every literal column equals its twin."""
    rows = []
    st, cm = strata(frame), class_masks(frame)
    nan = float("nan")
    for den in ("a", "b"):
        cov = covered.get(b)
        if den == "a" and cov is None:
            continue
        for grp, gm in cm.items():
            for (g, bs), sm in st.items():
                m = gm & sm & (cov if den == "a" else True)
                x, y = member[a][m], member[b][m]
                both, ao, bo = int((x & y).sum()), int((x & ~y).sum()), int((~x & y).sum())
                neither = int(m.sum()) - both - ao - bo
                n = int(m.sum())
                y_lit = y if cov is None else y & cov[m]
                both_l, ao_l, bo_l = int((x & y_lit).sum()), int((x & ~y_lit).sum()), int((~x & y_lit).sum())
                neither_l = n - both_l - ao_l - bo_l
                small = _small(n)
                d, lo, hi = (nan, nan, nan) if small else newcombe_paired(both, ao, bo, neither)
                d_l, lo_l, hi_l = (nan, nan, nan) if small else newcombe_paired(both_l, ao_l, bo_l, neither_l)
                share, slo, shi = (nan, nan, nan) if small or ao + bo == 0 else (ao / (ao + bo), *clopper_pearson(ao, ao + bo))
                swlo, swhi = (nan, nan) if small or ao + bo == 0 else wilson(ao, ao + bo)
                rows.append(dict(a=a, b=b, denominator=den, class_group=grp, metric="completeness" if grp == "QSO" else "false_positive", g_stratum=g, b_stratum=bs, n=n, both=both, a_only=ao,
                                 b_only=bo, neither=neither, rate_a=nan if small else (both + ao) / n, rate_b=nan if small else (both + bo) / n, diff=d, diff_lo=lo, diff_hi=hi,
                                 disc_share_a=share, disc_lo=slo, disc_hi=shi, mcnemar_p=nan if small else exact_mcnemar(ao, bo), small_cell=small,
                                 mcnemar_midp=nan if small else mcnemar_midp(ao, bo), disc_wilson_lo=swlo, disc_wilson_hi=swhi,
                                 both_literal=both_l, a_only_literal=ao_l, b_only_literal=bo_l, neither_literal=neither_l, rate_b_literal=nan if small else (both_l + bo_l) / n,
                                 diff_literal=d_l, diff_lo_literal=lo_l, diff_hi_literal=hi_l,
                                 mcnemar_p_literal=nan if small else exact_mcnemar(ao_l, bo_l), mcnemar_midp_literal=nan if small else mcnemar_midp(ao_l, bo_l)))
    return pd.DataFrame(rows)


def counts_table(frame: pd.DataFrame, covered: dict[str, pd.Series]) -> pd.DataFrame:
    """Spectroscopic objects per (coverage, class, G stratum, |b| stratum): truth labels, Gaia G and |b| only, no prediction and no list value (pre-registration 8.4).
    ``coverage`` ``all`` is the whole sample, the others are the coverage windows of the lists."""
    rows = []
    st = strata(frame)
    for name, cov in {"all": pd.Series(True, index=frame.index), **covered}.items():
        for grp in ("QSO", "STAR", "GALAXY"):
            gm = frame["truth_class"] == grp
            for (g, b), sm in st.items():
                rows.append(dict(coverage=name, truth_class=grp, g_stratum=g, b_stratum=b, n=int((gm & sm & cov).sum())))
    return pd.DataFrame(rows)


def tests_table(paired: pd.DataFrame, tests: list[dict], min_qso: int = MIN_QSO_TEST) -> pd.DataFrame:
    """The numbers of the pre-registered tests (each ``{id, a, b, g, b_stratum, denominator}``): completeness difference with its intervals and exact McNemar p, Holm p over the tests that
    hold at least ``min_qso`` spectroscopic QSOs (the others are descriptive), and the false-positive differences of STAR and GALAXY in the SAME cell.  No verdict: the rule is not applied here.
    ``mcnemar_midp`` and ``holm_midp`` (Holm over the same family) are the last two columns."""
    rows, midp = [], []
    key = ["a", "b", "denominator", "g_stratum", "b_stratum"]
    for t in tests:
        want = dict(a=t["a"], b=t["b"], denominator=t["denominator"], g_stratum=t["g"], b_stratum=t["b_stratum"])

        def row(group):
            q = paired
            for k, v in want.items():
                q = q[q[k] == v]
            q = q[q["class_group"] == group]
            if len(q) != 1:
                raise ValueError(f"test {t['id']}: {len(q)} rows of the paired table for {want} / {group}")
            return q.iloc[0]

        q, star, gal = row("QSO"), row("STAR"), row("GALAXY")
        rows.append(dict(id=t["id"], **want, n_qso=int(q.n), a_only=int(q.a_only), b_only=int(q.b_only), rate_a=q.rate_a, rate_b=q.rate_b, diff=q["diff"], diff_lo=q.diff_lo, diff_hi=q.diff_hi,
                         mcnemar_p=q.mcnemar_p, in_family=bool(q.n >= min_qso and not np.isnan(q.mcnemar_p)),
                         star_n=int(star.n), star_diff=star["diff"], star_lo=star.diff_lo, star_hi=star.diff_hi, star_a_only=int(star.a_only), star_b_only=int(star.b_only),
                         star_unit_pp=100.0 / star.n if star.n else np.nan,
                         galaxy_n=int(gal.n), galaxy_diff=gal["diff"], galaxy_lo=gal.diff_lo, galaxy_hi=gal.diff_hi, galaxy_a_only=int(gal.a_only), galaxy_b_only=int(gal.b_only),
                         galaxy_unit_pp=100.0 / gal.n if gal.n else np.nan))
        midp.append(q.mcnemar_midp)
    out = pd.DataFrame(rows)
    out["holm_p"] = np.nan
    fam = out["in_family"]
    if fam.any():
        out.loc[fam, "holm_p"] = holm_adjust(out.loc[fam, "mcnemar_p"])
    # stage-4 additions, after ``holm_p`` (the decision columns above are not touched): the mid-p value of the same cell and its Holm value over the same family
    out["mcnemar_midp"] = midp
    out["holm_midp"] = np.nan
    if fam.any():
        out.loc[fam, "holm_midp"] = holm_adjust(out.loc[fam, "mcnemar_midp"])
    assert not out.duplicated(["id"]).any(), "duplicate test ids"
    return out


P_STRING_COLS = {"paired": ("mcnemar_midp", "mcnemar_p_literal", "mcnemar_midp_literal"), "tests": ("mcnemar_midp", "holm_midp")}


def p_as_text(df: pd.DataFrame, cols) -> pd.DataFrame:
    """A copy of ``df`` whose p-value columns ``cols`` are text with six significant digits (empty where missing): ``float_format="%.6f"`` would print a p of 1e-18 as 0.000000.  Only the stage-4
    columns go through here; the older p columns keep their format (the stored tables must not change)."""
    out = df.copy()

    def one(v):
        if pd.isna(v):
            return ""
        t = f"{float(v):.6g}"
        return t if any(ch in t for ch in ".e") else t + ".0"

    for c in cols:
        out[c] = [one(v) for v in out[c]]
    return out


def agreement_table(frame: pd.DataFrame, memberships: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """For each list with an id reading: how many objects of each spectroscopic class are (position, id) members / differ (the STAR rows answer the proper-motion question)."""
    rows = []
    cls = frame.set_index("benchmark_id")["truth_class"]
    for name, t in memberships.items():
        if "agreement" not in t.columns:
            continue
        x = t.assign(truth_class=t["benchmark_id"].astype(str).map(cls))
        for (c, ag, st), g in x.groupby(["truth_class", "agreement", "status"], observed=True):
            rows.append(dict(list=name, truth_class=c, agreement=ag, status=st, n=len(g)))
    return pd.DataFrame(rows, columns=["list", "truth_class", "agreement", "status", "n"])


def abstain_table(frame: pd.DataFrame, our: pd.DataFrame, cols: dict[str, str]) -> pd.DataFrame:
    """Objects our label did not classify (``UNKNOWN``) or has no row for, by (label, truth class, G stratum, |b| stratum): an abstention is not a QSO, and is counted here."""
    o = _our_rows(frame, our)
    rows, st = [], strata(frame)
    for name, col in cols.items():
        v = frame["benchmark_id"].map(o[col])
        state = pd.Series(np.where(v.isna(), "missing", np.where(v == "UNKNOWN", "unknown", "classified")), index=frame.index)
        for grp in ("QSO", "STAR", "GALAXY"):
            gm = frame["truth_class"] == grp
            for (g, b), sm in st.items():
                for s_ in ("unknown", "missing", "classified"):
                    rows.append(dict(label=f"our_{name}", truth_class=grp, g_stratum=g, b_stratum=b, state=s_, n=int((gm & sm & (state == s_)).sum())))
    return pd.DataFrame(rows)


def missed_inputs_table(frame: pd.DataFrame, member: dict[str, pd.Series], lists: list[str]) -> pd.DataFrame:
    """Spectroscopic QSOs a list does not have, by the catalogues that hold them (manifest ``has_*`` flags): is the miss the criterion or an input the list needs?  Which input a list needs is
    in the pre-registration, not here."""
    flags = [c for c in ("has_gaia_dr3", "has_allwise", "has_panstarrs1") if c in frame.columns]
    q = frame["truth_class"] == "QSO"
    rows = []
    for name in lists:
        miss = q & ~member[name]
        rows.append(dict(list=name, group="all QSO", n=int(q.sum()), n_missed=int(miss.sum())))
        for f in flags:
            for v in (True, False):
                m = q & (frame[f].fillna(False).astype(bool) == v)
                rows.append(dict(list=name, group=f"{f}={v}", n=int(m.sum()), n_missed=int((m & ~member[name]).sum())))
    return pd.DataFrame(rows)


def reject_duplicate_ids(ids: pd.Series, what: str) -> None:
    """Stop when an id occurs more than once among ``ids`` (the rows of a table that the caller is going to read).  Keeping "the first row" would be a silent choice between rows that may differ."""
    d = ids[ids.duplicated(keep=False)]
    if len(d):
        raise ValueError(f"{what}: {d.nunique()} id(s) occur more than once ({len(d)} rows), for example {sorted(set(d))[:3]}; the scorer does not choose between rows")


def build_frame(manifest: pd.DataFrame, truth: pd.DataFrame, gaia: pd.DataFrame) -> pd.DataFrame:
    """The train objects, one row each, in ``benchmark_id`` order (the answer cannot depend on the file order).  An id that occurs twice among the rows of the train objects (in the manifest, the
    truth table or the Gaia table) stops the run: the earlier versions kept the first row without a word.  Rows of other objects are never read, so a duplicate there is not looked at."""
    train = manifest[manifest["split"].astype(str) == "train"]["benchmark_id"].astype(str)
    ids = set(train)
    m_ids = manifest["benchmark_id"].astype(str)
    reject_duplicate_ids(m_ids[m_ids.isin(ids)], "manifest.csv")
    t = truth.assign(benchmark_id=truth["benchmark_id"].astype(str))
    t = t[t["benchmark_id"].isin(ids)]
    reject_duplicate_ids(t["benchmark_id"], "truth.csv")
    if len(t) != train.nunique():
        raise ValueError(f"truth.csv lacks {train.nunique() - len(t)} of the {train.nunique()} train objects")
    g = gaia.assign(benchmark_id=gaia["benchmark_id"].astype(str))
    g = g[g["benchmark_id"].isin(ids)]
    reject_duplicate_ids(g["benchmark_id"], "the Gaia feature table")
    g = g[["benchmark_id", "phot_g_mean_mag", "PQSO", "PGal", "PSS", "QSO", "pmra", "pmdec"]].assign(has_gaia_row=True)
    flags = [c for c in ("has_gaia_dr3", "has_allwise", "has_panstarrs1") if c in manifest.columns]
    f = t[["benchmark_id", "truth_class", "gal_b", "dec"]].merge(g, on="benchmark_id", how="left").merge(manifest[["benchmark_id", *flags]].astype({"benchmark_id": str}), on="benchmark_id", how="left")
    f = f.sort_values("benchmark_id").reset_index(drop=True)
    f["has_gaia_row"] = f["has_gaia_row"].fillna(False).astype(bool)
    f["g"] = pd.to_numeric(f["phot_g_mean_mag"], errors="coerce")
    f["g_bin"] = g_bin(f["g"])
    return f


def _our_rows(frame: pd.DataFrame, our: pd.DataFrame) -> pd.DataFrame:
    """The rows of our label table that belong to the objects of ``frame``, indexed by id.  An id twice among them stops the run (the earlier versions kept the first row without a word)."""
    ids = our["benchmark_id"].astype(str)
    mine = ids.isin(set(frame["benchmark_id"]))
    reject_duplicate_ids(ids[mine], "our-label table")
    return our[mine].assign(benchmark_id=ids[mine].to_numpy()).set_index("benchmark_id")


def our_flags(frame: pd.DataFrame, our: pd.DataFrame, cols: dict[str, str]) -> tuple[dict[str, pd.Series], dict[str, int]]:
    """``our_<name>`` = the class in ``cols[name]`` is QSO.  An object without a row or without a class counts as not QSO (counted).  An id twice in the label table stops the run."""
    o = _our_rows(frame, our)
    member, missing = {}, {}
    for name, col in cols.items():
        if col not in o.columns:
            raise ValueError(f"our-label column {col!r} is not in the table (has {list(o.columns)})")
        v = frame["benchmark_id"].map(o[col])
        missing[f"our_{name}_missing"] = int(v.isna().sum())
        member[f"our_{name}"] = v.astype(object).eq("QSO")
    return member, missing


def list_flags(frame: pd.DataFrame, name: str, table: pd.DataFrame, manifest: pd.DataFrame) -> pd.Series:
    """Membership flags of one list from its ``list_membership.py`` table: the table must hold exactly the train ids, and no object without a position."""
    ids = table["benchmark_id"].astype(str)
    cv_folds.reject_split_ids(ids, manifest, allowed=("train",))
    if ids.duplicated().any():
        raise ValueError(f"{name}: the membership table lists an id twice")
    if set(ids) != set(frame["benchmark_id"]):
        raise ValueError(f"{name}: the membership table does not hold exactly the {len(frame)} train objects ({len(set(ids) ^ set(frame['benchmark_id']))} ids differ)")
    if (table["status"] == "no_position").any():
        raise ValueError(f"{name}: {(table['status'] == 'no_position').sum()} object(s) have no position: not scored silently")
    if not table["status"].isin(["member", "not_member"]).all():
        raise ValueError(f"{name}: unknown status values {sorted(set(table['status']) - {'member', 'not_member'})}")
    return frame["benchmark_id"].map(pd.Series((table["status"] == "member").to_numpy(), index=ids)).astype(bool)


def _coverage_for(name: str, cfg: dict) -> dict | None:
    """The coverage entry of a comparator; a variant ``name@tag`` (a radius sensitivity run, say) shares the entry of ``name``."""
    return cfg.get(name, cfg.get(name.split("@")[0]))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--manifest", type=Path, required=True)
    ap.add_argument("--truth", type=Path, required=True)
    ap.add_argument("--gaia", type=Path, required=True)
    ap.add_argument("--counts-only", action="store_true", help="only the class counts per cell (no label, no membership table is read)")
    ap.add_argument("--our-label", type=Path, default=None)
    ap.add_argument("--our-cols", nargs="+", default=[], help="NAME=COLUMN, e.g. fusion=primary_class gbm=gbm_class (the comparators are called our_NAME)")
    ap.add_argument("--membership", action="append", default=[], help="NAME=PATH of a list_membership.py table (repeatable); NAME@TAG shares the coverage of NAME")
    ap.add_argument("--coverage", type=Path, required=True, help="JSON {comparator: {dec_min, dec_gt, dec_max, abs_b_min, g_max, needs_gaia}}; no defaults")
    ap.add_argument("--tests", type=Path, default=None, help="JSON [{id, a, b, g, b_stratum, denominator}]: the pre-registered tests (numbers only, no verdict)")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    if not a.counts_only and (a.our_label is None or not a.our_cols):
        ap.error("--our-label and --our-cols are required unless --counts-only")
    t0 = RI.start()
    manifest = pd.read_csv(a.manifest, dtype={"benchmark_id": str})
    truth = pd.read_csv(a.truth, usecols=["benchmark_id", "truth_class", "gal_b", "dec"], dtype={"benchmark_id": str})
    gaia = pd.read_csv(a.gaia, usecols=["benchmark_id", "phot_g_mean_mag", "PQSO", "PGal", "PSS", "QSO", "pmra", "pmdec"], dtype={"benchmark_id": str}, low_memory=False)
    frame = build_frame(manifest, truth, gaia)
    cfg = json.loads(a.coverage.read_text())
    a.out.mkdir(parents=True, exist_ok=True)
    inputs = ("manifest", "truth", "gaia", "our_label", "membership", "coverage", "tests")
    if a.counts_only:
        counts_table(frame, {k: coverage_mask(frame, v) for k, v in cfg.items()}).to_csv(a.out / "m2_class_counts.csv", index=False)
        RI.write_args(a, inputs, t0=t0, note="score_m2 --counts-only: spectroscopic class counts per Gaia G x |b| x coverage cell (truth labels, G and |b| only)")
        print(frame["truth_class"].value_counts().to_string())
        return 0
    our = pd.read_csv(a.our_label, dtype={"benchmark_id": str})
    cols = dict(s.split("=", 1) for s in a.our_cols)
    ours, info = our_flags(frame, our, cols)
    gm, gc = gaia_flags(frame)
    member = {**ours, **gm}
    covered: dict[str, pd.Series | None] = {k: pd.Series(True, index=frame.index) for k in ours}  # our label is defined everywhere: its two denominators coincide
    covered.update(gc)
    tables = {}
    for spec in a.membership:
        name, path = spec.split("=", 1)
        tables[name] = pd.read_csv(path, dtype={"benchmark_id": str})
        member[name] = list_flags(frame, name, tables[name], manifest)
        entry = _coverage_for(name, cfg)
        covered[name] = coverage_mask(frame, entry) if entry is not None else None
    stems = {n.split("@")[0] for n in member}
    for k in cfg:
        if k not in member and k not in stems:
            raise ValueError(f"coverage entry {k!r} names no comparator")
    rate_table(frame, member, covered).to_csv(a.out / "m2_rates.csv", index=False, float_format="%.6f")
    paired = pd.concat([paired_table(frame, o, b, member, covered) for o in ours for b in member if b != o and not b.startswith("our_")], ignore_index=True)
    p_as_text(paired, P_STRING_COLS["paired"]).to_csv(a.out / "m2_paired.csv", index=False, float_format="%.6f")
    if a.tests is not None:
        p_as_text(tests_table(paired, json.loads(a.tests.read_text())), P_STRING_COLS["tests"]).to_csv(a.out / "m2_tests.csv", index=False, float_format="%.6f")
    agreement_table(frame, tables).to_csv(a.out / "m2_agreement.csv", index=False)
    abstain_table(frame, our, cols).to_csv(a.out / "m2_abstain.csv", index=False)
    missed_inputs_table(frame, member, list(tables)).to_csv(a.out / "m2_missed_inputs.csv", index=False)
    counts_table(frame, {k: coverage_mask(frame, v) for k, v in cfg.items()}).to_csv(a.out / "m2_class_counts.csv", index=False)
    speed = np.hypot(pd.to_numeric(frame["pmra"], errors="coerce"), pd.to_numeric(frame["pmdec"], errors="coerce"))
    star = frame["truth_class"] == "STAR"
    info.update(n_objects=int(len(frame)), n_by_class=frame["truth_class"].value_counts().to_dict(), n_no_gaia_row=int((~frame["has_gaia_row"]).sum()), n_g_none=int((frame["g_bin"] == "none").sum()),
                n_g_bin=frame["g_bin"].value_counts().to_dict(), dsc_argmax_vs_p50_differ=int((member["gaia_dsc"] != member["gaia_dsc_p50"]).sum()),
                n_star_pm_above_limit=int((star & (speed > PM_FAST_MAS)).sum()), pm_limit_mas_per_yr=PM_FAST_MAS, min_cell=MIN_CELL, min_qso_test=MIN_QSO_TEST, comparators=sorted(member))
    (a.out / "m2_info.json").write_text(json.dumps(info, indent=1, sort_keys=True))
    RI.write_args(a, inputs, t0=t0, note="score_m2: completeness / false-positive rates by Gaia G x |b| of our label, Gaia DSC and the published quasar lists on the train objects of the sky benchmark")
    print(json.dumps({k: info[k] for k in ("n_objects", "n_by_class", "n_g_bin")}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
