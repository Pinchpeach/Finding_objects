#!/usr/bin/env python3
"""C10 (forced WISE fill), value stage, scoring: the definitions of ``PREREG_C10_LOCK_2026-12-10.md`` section 4 as code.  Offline, no request.

    python c10_score_arms.py --truth sdss_sky/truth.csv --manifest sdss_sky/manifest.csv --catalog-root sdss_sky/catalog_features --arms-dir RUN --out DIR

``RUN`` is the folder ``c10_run_arms.py`` made (``arm_D``, ``arm_F1``, ``arm_F0``, ``arm_D2`` with one ``our_label.csv`` each, and ``c10_arms_run.json``).  This tool defines nothing:
every threshold below is a number of the lock (section 4.3: +5 / +2 percentage points, p < 0.05, STAR <= 2, GALAXY <= 3; section 4.4: n < 30, W1 < 16.0, quartiles).

Design (why this shape):

* ``score`` is a pure function of ONE table (one row per train object: truth, scope flags, the labels of the three arms, the arm-independent stage-3 inputs that the descriptive
  columns read, and per fill arm the reason / filled W1).  Everything the lock calls a count is a plain boolean-mask count over that table, so a synthetic table with answers worked out
  by hand (``tests/test_c10_score_arms.py``) pins every definition, and the reading of the stored files (``build_frame``) is a thin layer on top.
* The verdict is made by ``verdict`` from five integers (b, c, n, new STAR false, new GALAXY false) with integer comparisons (``100 * (b - c) >= 5 * n``), not floats: the lock's
  boundaries (b - c = 25 at n = 497) are exact there.  The two sentences and the head verdict come from the six-row table of section 4.3 and nothing else.
* The tool refuses to score (writes ``score_refused.json``, no table) when the wrapper's H2 did not pass, when the label file is not the one the wrapper hashed, when the population it
  rebuilds is not the one counted before any value (``counts_before_values/c10_counts.json``: n_P = 497 ...), or when the fill counts it computes with the pipeline's own function
  differ from the ``[wise_fill]`` line of the arm's run log (lock 4.1: "다르면 값을 판정에 쓰지 않는다"), or when D2 (the default arm run again at the end) differs from D in any of the five label / status
  columns for any of the train objects (``PREREG_C10_LOCK_ADDENDUM_1_2026-12-11.md``: no verdict sentence, no F1 / F0 table, only the facts of the D - D2 difference go to ``score_refused.json``).
* H1 (lock 4.5: "0이 아니면 판정하지 않고 원인을 찾는다"; ADDENDUM 2 of the lock): when a fill arm changes a label or status of an object with stored AllWISE values or of a "no row, not filled" object, the tool takes
  the SAME refusal path as a D2 that differs from D: ``score_refused.json`` holds the facts of the defect only (per arm / group / column the number of changed objects, and the id, the D label and the arm label of every changed
  object), no head verdict, no sentence, no table, no count of the filled objects, nothing of the descriptive tables, and the arms folder is not copied.  The size of the "no row, not filled" group is left out too
  (it would give the number of filled objects).  When D2 = D, the largest absolute differences of the four confidence / margin columns are described in ``report.txt`` and ``main_question.json`` (never a condition:
  bit identity of probabilities is not required); when D2 differs, ``d2_vs_d`` lists the objects (column, id, D value, D2 value: values of the default arm only).  A depth column that is not bit-for-bit equal is marked
  unused in ``report.txt``.
* The fill is computed with ``WF.apply`` of the SAME module object stage 3 loads (``03_extract_features.WF``), on the table stage 3 reads (``wide`` of the cut tables written to a CSV and read
  back with stage 3's ``TABLE_IO``): "same function, same input" of lock 4.1.

Reading choices fixed here before any arm value (reported to the evaluation session):

* Quartiles of ``fracflux_r`` need n_finite >= 30 (the number of values they are computed from); below that the values are listed.  A group with n >= 30 objects but fewer finite values is listed.
* The binned tables (z, LS r, morphology) are given for the quasars of BOTH the main cell and the whole high-latitude stratum (the lock names no scope for them).
* Morphology: PSF / extended (every other LS type, incl. DUP and unknown) / none (no LS row), by the type of the NEAREST row (the rule of the population ``P``).
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
LOWLAT = HERE.parent
BENCH = LOWLAT.parent
V2 = BENCH.parent
PRE = V2 / "Preprocess"
for _p in (BENCH, LOWLAT, HERE):
    sys.path.insert(0, str(_p))
import c10_counts_before_values as C  # noqa: E402
import make_our_label as M  # noqa: E402
import our_side_experiments as O  # noqa: E402
import run_info as RI  # noqa: E402
import score_m2 as SM  # noqa: E402

WF = C._load(PRE / "wise_fill.py", "v2_wise_fill_score")  # constants only (AB_VEGA, REASON_*, ENV); the fill itself is called through stage 3's own module object

ARMS = ("D", "F1", "F0")
FILL_ARMS = ("F1", "F0")
LABELS = ("fusion_class", "fusion_argmax_class", "gbm_class")
STATUSES = ("fusion_status", "gbm_status")
FINAL = "fusion_class"  # "QSO label" of the question (all gates applied; UNKNOWN is not QSO)
CLASSES = O.CLASSES
MIN_CELL = SM.MIN_CELL  # 30: below it counts only
ALPHA = 0.05
UP_PP, NOT_PP = 5, 2  # percentage points of the completeness difference (lock 4.3)
STAR_NEW_MAX, GALAXY_NEW_MAX = 2, 3  # new false QSO labels allowed in the main cell (lock 4.3)
DEPTH_W1_VEGA = 16.0  # lock 4.4 item 8: strict "<"
BIT8, BIT9 = 1 << 8, 1 << 9  # LS maskbits WISEM1 / WISEM2
COL_FLUX_W1, COL_MASK, COL_FRACFLUX = "in__flux_w1", "in__maskbits", "in__fracflux_r"
ALL_REASONS = ("", WF.REASON_FILLED, WF.REASON_NO_PHOTOMETRY, WF.REASON_BELOW_LISTING, WF.REASON_BAND_NOT_USABLE)
PAIR_GROUPS = (("P", "QSO"), ("main_cell", "QSO"), ("main_cell", "STAR"), ("main_cell", "GALAXY"), ("highb", "QSO"), ("highb", "STAR"), ("highb", "GALAXY"), ("all", "QSO"), ("all", "STAR"), ("all", "GALAXY"))
BIN_SCOPES = ("main_cell", "highb")
BIN_AXES = ("z_fine", "r_coarse", "morph")
MORPH_ORDER = ("PSF", "extended", "none")
NEW_GROUPS = (("P", "QSO"), ("main_cell", "QSO"), ("main_cell", "STAR"), ("main_cell", "GALAXY"))  # new QSO labels (b) and new false labels, for the maskbits and fracflux columns
H1_ZERO_GROUPS = ("stored_allwise_values", "no_row_not_filled")  # lock 4.5: label changes expected to be 0 in these two states of the object
H1_COLUMNS = (*LABELS[:1], STATUSES[0], LABELS[2], STATUSES[1])  # fusion_class, fusion_status, gbm_class, gbm_status: the columns of the H1 table
D2_DIFF_COLUMNS = (*LABELS, *STATUSES)  # ADDENDUM 1 of the lock: D2 "differs" from D when any of these five columns differs for any train object
D2_NUMERIC_COLUMNS = ("fusion_confidence", "fusion_margin", "gbm_confidence", "gbm_margin")  # ADDENDUM 1: only the largest absolute difference is described (no bit identity required)


class ScoreRefused(RuntimeError):
    """A condition of the lock is not met: no table is written and the value is not used for a verdict.  ``facts``: the facts that go into ``score_refused.json`` next to the message."""

    def __init__(self, message: str, facts: dict | None = None):
        super().__init__(message)
        self.facts = facts or {}


# ---- the verdict (lock 4.3) ------------------------------------------------------------------------------------------------------------------------------------------------------------
def completeness_word(b: int, c: int, n: int, p: float) -> str:
    """① "조건 충족" = difference >= +5 %p and p < 0.05; "올리지 못한다" = difference < +2 %p; otherwise "미결".  Integer arithmetic: (b - c) / n >= 5 / 100 is 100 * (b - c) >= 5 * n."""
    if n <= 0:
        raise ValueError("the population is empty")
    net = b - c
    if 100 * net >= UP_PP * n and p < ALPHA:
        return "조건 충족"
    if 100 * net < NOT_PP * n:
        return "올리지 못한다"
    return "미결"


def safety_word(star_new: int, galaxy_new: int) -> str:
    return "통과" if star_new <= STAR_NEW_MAX and galaxy_new <= GALAXY_NEW_MAX else "부작용 있음"


def head_word(completeness: str, safety: str) -> str:
    """The six-row table of the lock: "올린다" only when ① is met and ② passes; a failed ② is "부작용 있음(완전도: ①)"; a passed ② and an unmet ① is the word of ①."""
    if safety == "통과":
        return "올린다" if completeness == "조건 충족" else completeness
    return f"부작용 있음(완전도: {completeness})"


def verdict(a: int, b: int, c: int, d: int, star_new: int, galaxy_new: int) -> dict:
    """The main question from the paired counts of P (a both QSO, b only F1, c only D, d neither) and the new false labels of the main cell.  Always two sentences and a head."""
    n = a + b + c + d
    p = SM.exact_mcnemar(b, c)
    diff, lo, hi = SM.newcombe_paired(a, b, c, d)  # F1 is "a_only": difference = P(F1 QSO) - P(D QSO) = (b - c) / n
    comp, safe = completeness_word(b, c, n, p), safety_word(star_new, galaxy_new)
    head = head_word(comp, safe)
    s1 = f"① 완전도: {comp} — 팔 D 대비 F1의 QSO 판정 차이 {100 * diff:+.2f} %p (b={b}, c={c}, n={n}; 95 % 구간 [{100 * lo:+.2f}, {100 * hi:+.2f}] %p; 정확 McNemar p={p:.4g})."
    s2 = f"② 안전: {safe} — 주 칸 새 오판 STAR {star_new}개(상한 {STAR_NEW_MAX}), GALAXY {galaxy_new}개(상한 {GALAXY_NEW_MAX})."
    return dict(a=a, b=b, c=c, d=d, n=n, diff_pp=100 * diff, ci_lo_pp=100 * lo, ci_hi_pp=100 * hi, p=p, star_new=star_new, galaxy_new=galaxy_new,
                completeness=comp, safety=safe, head=head, sentence_1=s1, sentence_2=s2, text=f"머리 판정: {head}\n{s1}\n{s2}")


# ---- counting helpers -------------------------------------------------------------------------------------------------------------------------------------------------------------
def is_qso(labels) -> np.ndarray:
    """True where the label is exactly "QSO" (UNKNOWN, any other class and a missing label are not)."""
    return (pd.Series(labels, dtype=object) == "QSO").to_numpy(bool)


def pair_counts(d_qso, f_qso) -> tuple[int, int, int, int]:
    """(a, b, c, d) = both QSO, only the arm (new), only D (gone), neither."""
    d_qso, f_qso = np.asarray(d_qso, bool), np.asarray(f_qso, bool)
    if d_qso.shape != f_qso.shape:
        raise ValueError("the two label vectors differ in length")
    return int((d_qso & f_qso).sum()), int((f_qso & ~d_qso).sum()), int((d_qso & ~f_qso).sum()), int((~d_qso & ~f_qso).sum())


def paired_row(a: int, b: int, c: int, d: int, **keys) -> dict:
    """One row of the paired table; rates, difference, interval and p only when n >= MIN_CELL (lock 4.4: below it counts only)."""
    n = a + b + c + d
    row = dict(**keys, n=n, a=a, b=b, c=c, d=d, k_D=a + c, k_arm=a + b, small=bool(n < MIN_CELL))
    nan = float("nan")
    if n >= MIN_CELL:
        diff, lo, hi = SM.newcombe_paired(a, b, c, d)
        row.update(rate_D=(a + c) / n, rate_arm=(a + b) / n, diff_pp=100 * diff, ci_lo_pp=100 * lo, ci_hi_pp=100 * hi, p_mcnemar=SM.exact_mcnemar(b, c))
    else:
        row.update(rate_D=nan, rate_arm=nan, diff_pp=nan, ci_lo_pp=nan, ci_hi_pp=nan, p_mcnemar=nan)
    return row


def masks_of(frame: pd.DataFrame) -> tuple[dict[str, pd.Series], dict]:
    """The scopes: all / highb / main_cell (= ``g_none_highb``) and ``P`` = the population of the question (main-cell quasars with LS type PSF; all main-cell quasars when n_P < 200)."""
    pop = C.main_population(frame)
    main = O.scope_mask(frame, "g_none_highb")
    p = main & (frame["truth_class"] == "QSO")
    if pop["population"] == "P":
        p = p & (frame["ls_type_nearest"] == "PSF")
    return {"all": O.scope_mask(frame, "all"), "highb": O.scope_mask(frame, "highb"), "main_cell": main, "P": p}, pop


def morphology(ls_type_nearest: pd.Series) -> pd.Series:
    t = ls_type_nearest.astype(object)
    return pd.Series(np.where(t == "PSF", "PSF", np.where(t == "none", "none", "extended")), index=ls_type_nearest.index, dtype=object)


def _flags(frame: pd.DataFrame, arm: str, label: str) -> np.ndarray:
    return is_qso(frame[f"{arm}__{label}"])


# ---- the tables --------------------------------------------------------------------------------------------------------------------------------------------------------------------
def paired_table(frame: pd.DataFrame, masks: dict) -> pd.DataFrame:
    """Every arm against D, for every label column: per (scope, truth class), and for the quasars of the main cell / high-latitude stratum per z, LS r and morphology bin.  Every bin is a row."""
    rows = []
    morph = morphology(frame["ls_type_nearest"])
    bins = {"z_fine": (frame["z_fine"], O.BIN_ORDER["z_fine"]), "r_coarse": (frame["r_coarse"], O.BIN_ORDER["r_coarse"]), "morph": (morph, list(MORPH_ORDER))}
    for label in LABELS:
        dq = _flags(frame, "D", label)
        for arm in FILL_ARMS:
            fq = _flags(frame, arm, label)
            for scope, cls in PAIR_GROUPS:
                m = (masks[scope] & (frame["truth_class"] == cls)).to_numpy(bool)
                rows.append(paired_row(*pair_counts(dq[m], fq[m]), scope=scope, truth_class=cls, axis="all", bin="all", label=label, arm=arm))
            for scope in BIN_SCOPES:
                base = (masks[scope] & (frame["truth_class"] == "QSO")).to_numpy(bool)
                for axis in BIN_AXES:
                    col, order = bins[axis]
                    for b in order:
                        m = base & (col == b).to_numpy(bool)
                        rows.append(paired_row(*pair_counts(dq[m], fq[m]), scope=scope, truth_class="QSO", axis=axis, bin=b, label=label, arm=arm))
    return pd.DataFrame(rows)


def main_question(frame: pd.DataFrame, masks: dict) -> dict:
    dq, fq = _flags(frame, "D", FINAL), _flags(frame, "F1", FINAL)
    p = masks["P"].to_numpy(bool)
    a, b, c, d = pair_counts(dq[p], fq[p])
    news = {}
    for cls in ("STAR", "GALAXY"):
        m = (masks["main_cell"] & (frame["truth_class"] == cls)).to_numpy(bool)
        sa, sb, sc, sd = pair_counts(dq[m], fq[m])
        news[cls] = dict(n=sa + sb + sc + sd, new=sb, gone=sc, k_D=sa + sc, k_F1=sa + sb, rate_diff_pp=100.0 * (sb - sc) / (sa + sb + sc + sd) if (sa + sb + sc + sd) else float("nan"))
    out = verdict(a, b, c, d, news["STAR"]["new"], news["GALAXY"]["new"])
    out["false_labels_main_cell"] = news  # new and gone side by side, with the net difference of the false-label rate (lock 4.3)
    return out


def _changed(x: pd.Series, y: pd.Series) -> pd.Series:
    """True where the two label columns differ; a missing value on both sides is the same (H1 and D2 share this rule)."""
    x, y = x.astype(object), y.astype(object)
    return ~((x == y) | (x.isna() & y.isna()))


def _text(value):
    """A label value for JSON: a missing value is ``None``, anything else its string."""
    return None if pd.isna(value) else str(value)


def h1_groups(frame: pd.DataFrame, arm: str) -> dict[str, pd.Series]:
    """The three states of an object in a fill arm: stored AllWISE values ("" = no fill needed) / no row and not filled / filled."""
    reason = frame[f"{arm}__reason"].fillna("").astype(str)
    return {"stored_allwise_values": reason == "", "no_row_not_filled": ~reason.isin(["", WF.REASON_FILLED]), "filled": reason == WF.REASON_FILLED}


def h1_table(frame: pd.DataFrame) -> pd.DataFrame:
    """H1 (lock 4.5): label changes against D, by the object's state in the fill: stored AllWISE values ("") / no row, not filled / filled.  Expected 0 in the first two.  Written only when H1 holds
    (``check_h1`` refuses otherwise), so the "filled" rows are never written next to a failure."""
    rows = []
    for arm in FILL_ARMS:
        for gname, g in h1_groups(frame, arm).items():
            for col in H1_COLUMNS:
                changed = _changed(frame.loc[g, f"D__{col}"], frame.loc[g, f"{arm}__{col}"])
                rows.append(dict(arm=arm, group=gname, column=col, n=int(g.sum()), n_changed=int(changed.sum())))
    return pd.DataFrame(rows)


def h1_refusal_facts(frame: pd.DataFrame) -> dict:
    """ADDENDUM 2 of the lock: the facts of an H1 defect and nothing else.  ``by_column``: per fill arm, per group that must be 0 and per column, the number of changed objects (zeros included; no group
    size, no number of the filled objects).  ``objects``: every changed object with its id and the D label and the arm label of that column.  Sorted, so that two runs write the same file."""
    by_column, objects = [], []
    for arm in FILL_ARMS:
        groups = h1_groups(frame, arm)
        for gname in H1_ZERO_GROUPS:
            g = groups[gname]
            for col in H1_COLUMNS:
                changed = _changed(frame.loc[g, f"D__{col}"], frame.loc[g, f"{arm}__{col}"])
                by_column.append(dict(arm=arm, group=gname, column=col, n_changed=int(changed.sum())))
                hit = frame.loc[g][changed.to_numpy(bool)]
                for i, d_value, arm_value in sorted(zip(hit["benchmark_id"].astype(str), hit[f"D__{col}"], hit[f"{arm}__{col}"]), key=lambda t: t[0]):
                    objects.append(dict(arm=arm, group=gname, column=col, benchmark_id=i, d_value=_text(d_value), arm_value=_text(arm_value)))
    return dict(by_column=by_column, objects=objects)


def check_h1(frame: pd.DataFrame) -> None:
    """H1 (lock 4.5, ADDENDUM 2): a label or status change in an object with stored AllWISE values or in a "no row, not filled" object is a defect: the scoring is refused like a D2 that differs from D.
    The refusal carries ``h1_refusal_facts`` only."""
    facts = h1_refusal_facts(frame)
    bad = [r for r in facts["by_column"] if r["n_changed"] > 0]
    if bad:
        where = "; ".join(f"{r['arm']} {r['group']}/{r['column']}: {r['n_changed']}" for r in bad)
        raise ScoreRefused(f"H1 failed: a fill arm changed a label or status of an object with stored AllWISE values or of a 'no row, not filled' object ({where}); no verdict, no table and no number of "
                           "the filled objects is written (ADDENDUM 2 of the lock)", facts=dict(h1=facts))


def d2_vs_d(frame: pd.DataFrame) -> dict:
    """ADDENDUM 1 of the lock: D2 (the default arm run again at the end) against D over all train objects.  ``different`` = any of the five label / status columns differs for any object (a missing
    value on both sides is not a difference); ``different_objects`` lists them per column (ADDENDUM 2: id, D value, D2 value).  The largest absolute difference of the four confidence / margin columns is only described; where the two files are byte-identical it is 0."""
    any_diff = pd.Series(False, index=frame.index)
    by_col, objects = {}, {}
    ids = frame["benchmark_id"].astype(str)
    for col in D2_DIFF_COLUMNS:
        changed = _changed(frame[f"D__{col}"], frame[f"D2__{col}"])
        by_col[col] = int(changed.sum())
        any_diff |= changed
        hit = changed.to_numpy(bool)  # the objects that differ, by column: id, D value, D2 value (the two default runs only; no fill-arm value)
        objects[col] = [dict(benchmark_id=i, D=_text(a), D2=_text(b)) for i, a, b in sorted(zip(ids[hit], frame.loc[hit, f"D__{col}"], frame.loc[hit, f"D2__{col}"]), key=lambda t: t[0])]
    max_abs, mismatch = {}, {}
    for col in D2_NUMERIC_COLUMNS:
        x, y = (pd.to_numeric(frame[f"{arm}__{col}"], errors="coerce").to_numpy(float) for arm in ("D", "D2"))
        both = np.isfinite(x) & np.isfinite(y)
        max_abs[col] = float(np.abs(x[both] - y[both]).max()) if both.any() else 0.0
        mismatch[col] = int((np.isfinite(x) != np.isfinite(y)).sum())  # finite on one side only: counted, not part of the maximum
    return dict(n=int(len(frame)), different=bool(any_diff.any()), n_objects_different=int(any_diff.sum()), n_different_by_column=by_col, different_objects=objects, max_abs_diff=max_abs, n_finite_mismatch=mismatch)


def fill_table(frame: pd.DataFrame, masks: dict) -> pd.DataFrame:
    """Per arm, scope and truth class: objects per ``wise_fill_reason`` ("" = has AllWISE values); the "no row" total and the filled count."""
    rows = []
    for arm in FILL_ARMS:
        reason = frame[f"{arm}__reason"].fillna("").astype(str)
        for scope in ("all", "highb", "main_cell", "P"):
            for cls in CLASSES:
                if scope == "P" and cls != "QSO":
                    continue  # P is a population of quasars
                m = masks[scope] & (frame["truth_class"] == cls)
                row = dict(arm=arm, scope=scope, truth_class=cls, n=int(m.sum()))
                for r in ALL_REASONS:
                    row["has_allwise_values" if r == "" else r] = int((m & (reason == r)).sum())
                row["no_allwise_row"] = int((m & (reason != "")).sum())
                rows.append(row)
    return pd.DataFrame(rows)


def new_object_masks(frame: pd.DataFrame, masks: dict, arm: str) -> dict[tuple[str, str], pd.Series]:
    """The objects of each (scope, truth class) of ``NEW_GROUPS`` that the arm labels QSO and D does not: b of section 4.3 for P, the new false labels for STAR / GALAXY."""
    dq, fq = _flags(frame, "D", FINAL), _flags(frame, arm, FINAL)
    new = pd.Series(fq & ~dq, index=frame.index)
    return {(s, c): masks[s] & (frame["truth_class"] == c) & new for s, c in NEW_GROUPS}


def maskbits_table(frame: pd.DataFrame, masks: dict) -> pd.DataFrame:
    """Lock 3.3 / 4.4-5: among the new QSO labels and the new false labels, how many touch the WISE bright-star mask bit 8, bit 9, both, any."""
    mask = pd.to_numeric(frame[COL_MASK], errors="coerce").fillna(0).astype("int64")
    b8, b9 = (mask & BIT8) != 0, (mask & BIT9) != 0
    rows = []
    for arm in FILL_ARMS:
        for (scope, cls), m in new_object_masks(frame, masks, arm).items():
            rows.append(dict(arm=arm, scope=scope, truth_class=cls, n_new=int(m.sum()), bit8_only=int((m & b8 & ~b9).sum()), bit9_only=int((m & ~b8 & b9).sum()), both=int((m & b8 & b9).sum()),
                             any_bit=int((m & (b8 | b9)).sum())))
    return pd.DataFrame(rows)


def _dist(values: pd.Series) -> dict:
    v = pd.to_numeric(values, errors="coerce").to_numpy(float)
    f = np.sort(v[np.isfinite(v)])
    out = dict(n=int(len(v)), n_missing=int(len(v) - len(f)), n_finite=int(len(f)), median=float(np.median(f)) if len(f) else float("nan"), q25=float("nan"), q75=float("nan"), values="")
    if len(f) >= MIN_CELL:
        out["q25"], out["q75"] = (float(x) for x in np.percentile(f, [25, 75]))  # numpy default: linear interpolation
    else:
        out["values"] = ";".join(f"{x:.6g}" for x in f)  # fewer than 30 values: no quartiles, every value listed in ascending order
    return out


def fracflux_table(frame: pd.DataFrame, masks: dict) -> pd.DataFrame:
    """Lock 4.4-9: ``fracflux_r`` of the new quasars (P) and the new false labels (main-cell STAR, GALAXY) per fill arm, next to the reference distributions (P / main-cell STAR / GALAXY; arm-free)."""
    rows = []
    for arm in FILL_ARMS:
        for (scope, cls), m in new_object_masks(frame, masks, arm).items():
            if (scope, cls) == ("main_cell", "QSO"):
                continue  # the lock names the new quasars of P only
            rows.append(dict(group=f"new_{cls}_{scope}", arm=arm, **_dist(frame.loc[m, COL_FRACFLUX])))
    for scope, cls in (("P", "QSO"), ("main_cell", "STAR"), ("main_cell", "GALAXY")):
        rows.append(dict(group=f"reference_{cls}_{scope}", arm="none", **_dist(frame.loc[masks[scope] & (frame["truth_class"] == cls), COL_FRACFLUX])))
    return pd.DataFrame(rows)


def w1_vega(flux: pd.Series) -> pd.Series:
    """The magnitude of ``wise_fill.apply`` for W1: ``22.5 - 2.5 log10(flux) - AB_VEGA['1']`` with the same operation order (so a comparison can be bit-exact); NaN where flux <= 0 or missing."""
    f = pd.to_numeric(flux, errors="coerce")
    return 22.5 - 2.5 * np.log10(f.where(f > 0)) - WF.AB_VEGA["1"]


def depth_table(frame: pd.DataFrame, masks: dict) -> tuple[pd.DataFrame, dict]:
    """Lock 4.4-8: among the objects F1 filled, how many have the forced W1 magnitude < 16.0 (strict), computed whenever flux_w1 > 0 whatever the band S/N; plus the bit-for-bit check against the filled frame."""
    filled = frame["F1__reason"].fillna("").astype(str) == WF.REASON_FILLED
    flux = pd.to_numeric(frame[COL_FLUX_W1], errors="coerce")
    m1 = w1_vega(flux)
    below = filled & (m1 < DEPTH_W1_VEGA)
    morph = morphology(frame["ls_type_nearest"])
    groups = {"all_filled": filled, "all_filled_PSF": filled & (morph == "PSF"), "all_filled_extended": filled & (morph == "extended"), "all_filled_none": filled & (morph == "none"), "P_filled": filled & masks["P"]}
    rows = []
    for gname, g in groups.items():
        for cls in (*CLASSES, "total"):
            m = g if cls == "total" else g & (frame["truth_class"] == cls)
            rows.append(dict(group=gname, truth_class=cls, n_filled=int(m.sum()), n_flux_w1_positive=int((m & (flux > 0)).sum()), n_flux_w1_not_positive_or_missing=int((m & ~(flux > 0)).sum()),
                             n_w1_below_16=int((m & below).sum()), note="고립 여부는 확인하지 못한 수(상한 가늠, 판정 아님)"))
    w1 = pd.to_numeric(frame["F1__w1mag"], errors="coerce")
    shown = filled & w1.notna()
    exact = bool(np.array_equal(w1[shown].to_numpy(float), m1[shown].to_numpy(float))) if shown.any() else True
    check = dict(n_filled=int(filled.sum()), n_w1_band_on=int(shown.sum()), n_w1_band_withheld=int((filled & w1.isna()).sum()), bit_equal=exact, n_bit_equal=int((w1[shown].to_numpy(float) == m1[shown].to_numpy(float)).sum()))
    return pd.DataFrame(rows), check


def score(frame: pd.DataFrame, reports: dict) -> dict:
    """All tables of the lock from one table (see the module docstring for its columns).  ``reports``: the ``wise_fill.apply`` report per fill arm (counts only).  An H1 defect is refused before anything
    is computed from the arms (``check_h1``)."""
    check_h1(frame)
    masks, pop = masks_of(frame)
    depth, depth_check = depth_table(frame, masks)
    return dict(population=pop, main=main_question(frame, masks), paired=paired_table(frame, masks), h1=h1_table(frame), fill=fill_table(frame, masks), maskbits=maskbits_table(frame, masks),
                fracflux=fracflux_table(frame, masks), depth=depth, depth_check=depth_check)


# ---- reading the stored files and the arms -----------------------------------------------------------------------------------------------------------------------------------------
def compare_report_to_log(report: dict, log: dict) -> list[str]:
    """The keys in which the fill report computed here differs from the ``[wise_fill]`` line of the arm's run log (empty = the same)."""
    keys = ("arm", "rows", "no_allwise_row", "filled", "reasons", "artifact_masked", "band_withheld")
    return [k for k in keys if report.get(k) != log.get(k)]


def check_counted_population(pop: dict, stored: dict) -> None:
    for k in ("n_P", "n_population", "n_qso_main_cell", "n_star_main_cell", "n_galaxy_main_cell", "population"):
        if pop[k] != stored[k]:
            raise ScoreRefused(f"the population rebuilt here ({k} = {pop[k]!r}) is not the one counted before any value ({stored[k]!r}, counts_before_values/c10_counts.json)")


def build_frame(truth_path: Path, manifest_path: Path, root: Path, arms_dir: Path, summary: dict, work: Path) -> tuple[pd.DataFrame, dict, str]:
    """One table of the train objects: scopes and bins (``our_side_experiments.build``), the labels of the three arms, the stage-3 inputs the descriptive columns read, and per fill arm the
    reason and the filled W1 of ``WF.apply``.  Returns the table, the fill report per arm and the stage-3 module's ``WF`` source SHA-256 (for the record)."""
    sys.path.insert(0, str(BENCH))
    import evaluate_rule_baseline as E  # noqa: E402

    truth_full = pd.read_csv(truth_path, dtype={"benchmark_id": str})
    manifest = pd.read_csv(manifest_path, dtype={"benchmark_id": str})
    sub = M.train_subset(truth_full, manifest)
    frame = O.build(manifest, truth_full[["benchmark_id", "truth_class", "gal_b", "dec", "z"]], root)
    frame["ls_type_nearest"] = C.ls_type_label(frame["ls_type"])
    # the table stage 3 reads: the cut tables, ``wide``, a CSV, ``TABLE_IO.read_table`` (what make_our_label and evaluate_rule_baseline do)
    cats = work / "catalog_features"
    M.cut_catalogs(root, set(sub["benchmark_id"]), cats, manifest)
    truth_csv = work / "truth.csv"
    sub.to_csv(truth_csv, index=False)
    E.pre = E.load_script("02_integrate_objects.py")
    raw = E.wide(pd.read_csv(truth_csv), E.read_catalogs(cats))
    objects = work / "objects.csv"
    raw.to_csv(objects, index=False)
    s3 = E.load_script("03_extract_features.py")
    df = s3.TABLE_IO.read_table(objects)
    ids = df["benchmark_id"].astype(str)
    reports, joined = {}, {"benchmark_id": ids}
    LS = s3.WF.LS
    for name, col in (("flux_w1", COL_FLUX_W1), ("maskbits", COL_MASK), ("fracflux_r", COL_FRACFLUX)):
        joined[col] = df[LS + name] if (LS + name) in df.columns else pd.Series(np.nan, index=df.index)
    for arm in FILL_ARMS:
        filled, rep = s3.WF.apply(df, arm)
        reports[arm] = rep
        joined[f"{arm}__reason"] = filled[s3.WF.REASON_COLUMN] if s3.WF.REASON_COLUMN in filled.columns else pd.Series("", index=df.index)
        joined[f"{arm}__w1mag"] = filled["allwise__W1mag"] if "allwise__W1mag" in filled.columns else pd.Series(np.nan, index=df.index)
    frame = frame.merge(pd.DataFrame(joined), on="benchmark_id", how="left", validate="one_to_one")
    shas = {}
    for arm in (*ARMS, "D2"):  # D2 = the default arm run again at the end (ADDENDUM 1: compared with D; never scored as an arm)
        lab, sha = O.load_label(arms_dir / f"arm_{arm}" / "our_label.csv", frame)
        if sha != summary["arms"][arm]["label_sha256"]:
            raise ScoreRefused(f"arm {arm}: the label file is not the one the wrapper hashed")
        shas[arm] = sha
        cols = ["benchmark_id", *LABELS, *STATUSES, *(D2_NUMERIC_COLUMNS if arm in ("D", "D2") else ())]
        missing = [c for c in cols if c not in lab.columns]
        if missing:
            raise ScoreRefused(f"arm {arm}: the label table has no column {missing}")
        frame = frame.merge(lab[cols].rename(columns={c: f"{arm}__{c}" for c in cols[1:]}), on="benchmark_id", how="left", validate="one_to_one")
    return frame, reports, shas


def check_summary(summary: dict) -> None:
    """The wrapper's own conditions: complete, H2 passed, every fill arm's log line present once per model and equal to the arm asked for."""
    if summary.get("status") != "complete":
        raise ScoreRefused(f"the arm run is {summary.get('status')!r}, not complete")
    h2 = summary.get("h2", {})
    if not h2.get("passed"):
        raise ScoreRefused("H2 did not pass: the D arm does not reproduce the stored label L; no arm value is used")
    if "D2" not in summary.get("arms", {}):
        raise ScoreRefused("the arm run has no D2 (the default arm run again): the check of ADDENDUM 1 cannot be made")
    for arm in FILL_ARMS:
        a = summary["arms"][arm]
        if a["wise_fill_arm"] != arm:
            raise ScoreRefused(f"arm {arm}: the code read the arm as {a['wise_fill_arm']!r}")
        for model in ("fusion", "gbm"):
            if not a["log_fill"].get(model):
                raise ScoreRefused(f"arm {arm}: no [wise_fill] line in the {model} run log")


def render_report(res: dict, summary: dict, checks: dict) -> str:
    m = res["main"]
    d2 = checks["d2_vs_d"]
    lines = ["C10 (AllWISE W1·W2 채움, 팔 F1 대 D): 주 질문 — 숫자와 두 문장 (판정은 연구 방향·평가 세션)", "", m["text"], "",
             f"P = {res['population']['n_population']}개 ({res['population']['population']}); 짝 수: 둘 다 QSO a={m['a']}, F1만 b={m['b']}, D만 c={m['c']}, 둘 다 아님 d={m['d']}.",
             f"주 칸 오판 (F1 − D): STAR 새 {m['false_labels_main_cell']['STAR']['new']} / 없어짐 {m['false_labels_main_cell']['STAR']['gone']} (n={m['false_labels_main_cell']['STAR']['n']}, 순차이 "
             f"{m['false_labels_main_cell']['STAR']['rate_diff_pp']:+.2f} %p); GALAXY 새 {m['false_labels_main_cell']['GALAXY']['new']} / 없어짐 {m['false_labels_main_cell']['GALAXY']['gone']} "
             f"(n={m['false_labels_main_cell']['GALAXY']['n']}, 순차이 {m['false_labels_main_cell']['GALAXY']['rate_diff_pp']:+.2f} %p).", "",
             f"H2: D 라벨 SHA-256 {'= L' if summary['h2']['sha256_equal'] else '≠ L'} ({summary['h2']['rows_equal']}/{summary['h2']['rows_total']}행 같음).",
             "H1: " + ", ".join(f"{r.arm} {r.group}/{r.column}: {r.n_changed}/{r.n}" for r in res["h1"].itertuples() if r.group != "filled"),
             f"채움 수: " + ", ".join(f"{arm} {reports['filled']}" for arm, reports in checks["reports"].items()),
             f"깊이 열 일관성: W1 밴드 켜진 {res['depth_check']['n_w1_band_on']}개 비트 단위 일치={res['depth_check']['bit_equal']}, 꺼진 {res['depth_check']['n_w1_band_withheld']}개 (보고 {checks['reports']['F1']['band_withheld']['W1']}).",
             ("깊이 열 사용 안 함: 비트 단위 일치가 아니다(잠금 §4.4-8). depth_w1.csv는 판정에도 서술에도 쓰지 않는다." if not res["depth_check"]["bit_equal"] else "깊이 열 사용함(비트 단위 일치)."),
             f"D2 대 D (ADDENDUM 1): 다섯 열(라벨·상태) {'모두 같음' if not d2['different'] else '다름'} (train {d2['n']}개); 파일 SHA-256 {'같음' if d2['sha256_equal'] else '다름'} (d2_same_as_d={summary.get('d2_same_as_d')}); "
             "최대 절대 차이 " + ", ".join(f"{k} {v:.3g}" for k, v in d2["max_abs_diff"].items()) + "; 한쪽만 유한한 천체 " + ", ".join(f"{k} {v}" for k, v in d2["n_finite_mismatch"].items()) + ".", ""]
    return "\n".join(lines)


def run(truth_path: Path, manifest_path: Path, root: Path, arms_dir: Path, counts_json: Path, out: Path) -> dict:
    O.refuse_list_paths(truth_path, manifest_path, root, arms_dir, out)
    t0 = RI.start()
    out.mkdir(parents=True, exist_ok=True)
    summary = json.loads((arms_dir / "c10_arms_run.json").read_text())
    try:
        check_summary(summary)
        with tempfile.TemporaryDirectory(prefix="c10_score_", dir=out) as td:
            frame, reports, shas = build_frame(truth_path, manifest_path, root, arms_dir, summary, Path(td))
        d2 = d2_vs_d(frame)
        d2["sha256_equal"] = bool(shas["D2"] == shas["D"])
        if d2["different"]:  # ADDENDUM 1 of the lock: no verdict sentence, no F1 / F0 table, not even as description; only the facts of the difference
            cols = ", ".join(f"{c} {n}" for c, n in d2["n_different_by_column"].items() if n)
            raise ScoreRefused(f"D2 (the default arm run again) differs from D in {d2['n_objects_different']} of {d2['n']} train objects ({cols}); no verdict and no F1/F0 value is written (ADDENDUM 1 of the lock)",
                               facts=dict(d2_vs_d=d2))
        masks, pop = masks_of(frame)
        check_counted_population(pop, json.loads(counts_json.read_text())["main_population"])
        for arm in FILL_ARMS:
            for model in ("fusion", "gbm"):
                diff = compare_report_to_log(reports[arm], summary["arms"][arm]["log_fill"][model])
                if diff:
                    raise ScoreRefused(f"arm {arm}: the fill counts computed here differ from the {model} run log in {diff}; the value is not used for a verdict")
        check_h1(frame)  # ADDENDUM 2 of the lock: the same refusal path as D2; after the fill-count check, which says that the groups of the H1 table are the ones the run log describes
    except ScoreRefused as exc:
        (out / "score_refused.json").write_text(json.dumps({"refused": str(exc), **exc.facts}, ensure_ascii=False, indent=1) + "\n")
        RI.write(out, inputs=[truth_path, manifest_path, root, arms_dir, counts_json], t0=t0, status="failed", note=f"C10 scoring refused: {exc}", extra={"prereg_commit": summary.get("prereg_commit"), **exc.facts})
        raise
    res = score(frame, reports)
    res["d2_vs_d"] = res["main"]["d2_vs_d"] = d2  # D2 = D in the five label / status columns here (else refused above): the four confidence / margin differences are described, no verdict word
    if arms_dir.resolve() != (out / "arms").resolve():  # the arms' work area is outside v2/ (c10_run_arms.py); the finished label tables, logs and the run record belong with the scores
        shutil.copytree(arms_dir, out / "arms", dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    res["paired"].to_csv(out / "paired_counts.csv", index=False)
    res["h1"].to_csv(out / "h1_label_changes.csv", index=False)
    res["fill"].to_csv(out / "fill_counts.csv", index=False)
    res["maskbits"].to_csv(out / "maskbits_new.csv", index=False)
    res["fracflux"].to_csv(out / "fracflux_r.csv", index=False)
    res["depth"].to_csv(out / "depth_w1.csv", index=False)
    timing = [dict(run=name, wall_s=summary["arms"][name]["wall_s"]) for name in summary["order"]]
    pd.DataFrame(timing).to_csv(out / "timing.csv", index=False)
    (out / "main_question.json").write_text(json.dumps(res["main"], ensure_ascii=False, indent=1) + "\n")
    (out / "main_question.txt").write_text(res["main"]["text"] + "\n")
    checks = dict(reports=reports, depth_check=res["depth_check"], depth_column_used=bool(res["depth_check"]["bit_equal"]), d2_vs_d=d2, label_sha256=shas, population=res["population"],
                  prereg_commit=summary["prereg_commit"], h2=summary["h2"])
    (out / "score_info.json").write_text(json.dumps(checks, ensure_ascii=False, indent=1, default=str) + "\n")
    (out / "report.txt").write_text(render_report(res, summary, checks))
    RI.write(out, inputs=[truth_path, manifest_path, root, arms_dir, counts_json], t0=t0, note="C10 scoring of the three arms (PREREG_C10_LOCK_2026-12-10.md section 4); no request, no refit",
             extra={"wise_fill_arm": {arm: WF.arm({WF.ENV: arm}) for arm in FILL_ARMS}, "wise_fill_report": reports, "prereg_commit": summary["prereg_commit"], "label_sha256": shas})
    return res


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--truth", type=Path, required=True)
    ap.add_argument("--manifest", type=Path, required=True)
    ap.add_argument("--catalog-root", type=Path, required=True)
    ap.add_argument("--arms-dir", type=Path, required=True)
    ap.add_argument("--counts-json", type=Path, default=HERE / "counts_before_values" / "c10_counts.json")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    res = run(a.truth, a.manifest, a.catalog_root, a.arms_dir, a.counts_json, a.out)
    print(res["main"]["text"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
