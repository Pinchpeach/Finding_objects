#!/usr/bin/env python3
"""C13 (AllWISE upper limits as missing values), value stage, scoring: the definitions of ``PREREG_C13_LOCK_2026-12-11.md`` section 4.3 / 4.4 as code.  Offline, no request.

    python c13_score_arms.py --truth sdss_sky/truth.csv --manifest sdss_sky/manifest.csv --catalog-root sdss_sky/catalog_features --arms-dir RUN --out DIR

``RUN`` is the folder ``c13_run_arms.py`` made (``arm_D`` and ``arm_U`` with one ``our_label.csv`` each, ``variant/upper_limit_rows.csv`` and ``c13_arms_run.json``).

**This tool makes no judgement.**  The lock's reading rules (4.3 items 1, 6, 7) forbid a verdict sentence, a "no effect" sentence and an adoption decision, so the tool has no thresholds, no words for an outcome and no sentence
built from a count: it writes counts, rates and the tables of the lock.  (A test reads every string of this module and every output file for the words of a verdict.)  The only text that is not a table is the first line of
``report.txt``: the two firing counts of the lock's 4.3 item 10 (ledger rule O2: "0" is read together with the number of times the option fired).

Design (why this shape):

* ``score`` is a pure function of ONE table (one row per train object: truth class, scope flags, which bands are upper limits, the D colour, and the five label / status columns of D and U).  Every count is a boolean-mask
  count over that table, so a synthetic table with answers worked out by hand (``tests/test_c13_score_arms.py``) pins each definition; reading the stored files (``build_frame``) is a thin layer on top.
* **Input-changed object** = an object of ``upper_limit_rows.csv`` (the rows the table tool turned into missing; lock 4.2).  The tool re-derives, from that file and the stored tables, the counts the lock fixed before any label
  (``counts_before_values/u_counts.csv`` and ``u_colour_split.csv``: the U bands per scope and class, and the D colour of the U objects) and refuses to score if any differs (lock 4.2: "다르면 값을 내지 않는다").
  The D colour is read from stage 3 (``03_extract_features.py``) on the stored tables, the way the counting tool reads it, so that the colour bins of the table are the ones counted before.
* **H1** (lock 4.4): the five label / status columns of the objects whose input did not change (5,681) are compared between D and U.  A difference takes the refusal path of C10's ADDENDUM 2: ``score_refused.json``
  holds the per-column number of changed objects (zeros included) and the id, the D value and the U value of every changed object, and NOTHING about the 167 input-changed objects (no count, no table, no group size,
  no arm folder).  The check runs after the pre-value counts and before any table.
* On success the finished arms (label tables, logs, the variant record without the tables themselves) are copied into ``--out/arms``; on a refusal nothing is copied (lock 4.4 (나)).
* Rates, differences, intervals and McNemar p are written only for the whole scope (``scope_all``) and only for n >= 30 (``score_m2.MIN_CELL``); among the input-changed objects only counts are written.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
LOWLAT = HERE.parent
BENCH = LOWLAT.parent
V2 = BENCH.parent
PRE = V2 / "Preprocess"
for _p in (BENCH, LOWLAT, LOWLAT / "c10_forced_wise", HERE):
    sys.path.insert(0, str(_p))
import c10_counts_before_values as C10  # noqa: E402
import c13_count_upper_limits as CC  # noqa: E402
import c13_run_arms as R  # noqa: E402
import our_side_experiments as O  # noqa: E402
import run_info as RI  # noqa: E402
import score_m2 as SM  # noqa: E402

LABELS = ("fusion_class", "gbm_class")  # lock 4.2: scored each on its own
H1_COLUMNS = ("fusion_class", "fusion_status", "fusion_argmax_class", "gbm_class", "gbm_status")  # lock 4.4 H1 (C10 ADDENDUM 1's five columns)
STATES = O.LABEL_STATES  # QSO / STAR / GALAXY / UNKNOWN
CLASSES = O.CLASSES
SCOPES = CC.SCOPES  # all / highb / g_none_highb (the main cell) / P
SCOPE_CLASSES = CC.SCOPE_CLASSES
MIN_CELL = SM.MIN_CELL  # 30: rates, intervals and p only from this many objects
POPULATIONS = ("input_changed", "scope_all")
U_GROUPS = ("w1_only", "w2_only", "both")
COLOUR_BINS = ("colour_ge_0.8", "colour_lt_0.8", "colour_none")
FIRING = dict(cells_changed=293, cells_by_column=dict(W1mag=1, W2mag=292, e_W1mag=0, e_W2mag=0), input_changed_train=167, by_class=dict(QSO=30, STAR=119, GALAXY=18), main_cell=43, P=11)  # lock 2.1 / 2.6 / 4.3-10


class ScoreRefused(RuntimeError):
    """A condition of the lock is not met: no table is written.  ``facts``: what goes into ``score_refused.json`` next to the message."""

    def __init__(self, message: str, facts: dict | None = None):
        super().__init__(message)
        self.facts = facts or {}


# ---- small helpers -----------------------------------------------------------------------------------------------------------------------------------------------------------------
def _changed(x: pd.Series, y: pd.Series) -> pd.Series:
    """True where the two label columns differ; a missing value on both sides is the same (C10 ADDENDUM 1 / 2 and lock 4.4 H1)."""
    x, y = x.astype(object), y.astype(object)
    return ~((x == y) | (x.isna() & y.isna()))


def _text(value):
    """A label value for JSON: a missing value is ``None``, anything else its string."""
    return None if pd.isna(value) else str(value)


def is_qso(labels) -> np.ndarray:
    """True where the label is exactly "QSO" (UNKNOWN, any other class and a missing label are not)."""
    return (pd.Series(labels, dtype=object) == "QSO").to_numpy(bool)


def pair_counts(d_flag, u_flag) -> tuple[int, int, int, int]:
    """(a, b, c, d) = both, only U, only D, neither."""
    d_flag, u_flag = np.asarray(d_flag, bool), np.asarray(u_flag, bool)
    if d_flag.shape != u_flag.shape:
        raise ValueError("the two flag vectors differ in length")
    return int((d_flag & u_flag).sum()), int((u_flag & ~d_flag).sum()), int((d_flag & ~u_flag).sum()), int((~d_flag & ~u_flag).sum())


def paired_row(a: int, b: int, c: int, d: int, stats: bool, **keys) -> dict:
    """One row of a paired table; rate, difference, interval and p only when ``stats`` and n >= MIN_CELL (below it counts only)."""
    n = a + b + c + d
    row = dict(**keys, n=n, a=a, b=b, c=c, d=d, k_D=a + c, k_U=a + b, small=bool(n < MIN_CELL))
    nan = float("nan")
    if stats and n >= MIN_CELL:
        diff, lo, hi = SM.newcombe_paired(a, b, c, d)  # U is the "a_only" arm: difference = P(U positive) - P(D positive) = (b - c) / n
        row.update(rate_D=(a + c) / n, rate_U=(a + b) / n, diff_pp=100 * diff, ci_lo_pp=100 * lo, ci_hi_pp=100 * hi, p_mcnemar=SM.exact_mcnemar(b, c))
    else:
        row.update(rate_D=nan, rate_U=nan, diff_pp=nan, ci_lo_pp=nan, ci_hi_pp=nan, p_mcnemar=nan)
    return row


def input_changed(frame: pd.DataFrame) -> pd.Series:
    """The objects whose input changed: a band that is an upper limit in W1 or W2 (an object of ``upper_limit_rows.csv``)."""
    return (frame["u_w1"] | frame["u_w2"]).astype(bool)


def u_group(frame: pd.DataFrame) -> pd.Series:
    """W1 only / W2 only / both for the input-changed objects, "" for the others."""
    w1, w2 = frame["u_w1"].astype(bool), frame["u_w2"].astype(bool)
    return pd.Series(np.where(w1 & w2, "both", np.where(w1, "w1_only", np.where(w2, "w2_only", ""))), index=frame.index, dtype=object)


def colour_bin(colour: pd.Series) -> pd.Series:
    """The D colour W1 - W2 against the 0.8 of ``WISE-AGN-001`` (the pre-value counts' bins): >= 0.8 / < 0.8 / no colour."""
    c = pd.to_numeric(colour, errors="coerce")
    return pd.Series(np.where(c.isna(), "colour_none", np.where(c >= CC.COLOUR_THRESHOLD, "colour_ge_0.8", "colour_lt_0.8")), index=colour.index, dtype=object)


def scope_class_masks(frame: pd.DataFrame):
    """Yields (scope, truth class, boolean array) over the scope x class pairs of the lock (P is a population of quasars)."""
    masks = CC.scope_masks(frame)
    for scope in SCOPES:
        for cls in SCOPE_CLASSES[scope]:
            yield scope, cls, (masks[scope] & (frame["truth_class"] == cls)).to_numpy(bool)


# ---- the firing counts (lock 4.3 item 10) ------------------------------------------------------------------------------------------------------------------------------------------
def firing_counts(rows: pd.DataFrame, frame: pd.DataFrame) -> dict:
    """The two numbers of the lock's item 10: the cells the table tool emptied (non-empty ``W?mag`` / ``e_W?mag`` of the rows turned into missing, the whole table) and the train objects whose input changed (with
    their split by class and by scope).  ``rows`` is read as text (``upper_limit_rows.csv``)."""
    cells = {}
    for band in ("W1", "W2"):
        sub = rows[rows["band"] == band]
        cells[f"{band}mag"] = int((sub["stored_mag"] != "").sum())
        cells[f"e_{band}mag"] = int((sub["stored_e_mag"] != "").sum())
    ic = input_changed(frame)
    by_scope = {}
    for scope, cls, m in scope_class_masks(frame):
        by_scope.setdefault(scope, {})[cls] = int((m & ic.to_numpy(bool)).sum())
    return dict(cells_changed=int(sum(cells.values())), cells_by_column=cells, input_changed_train=int(ic.sum()), by_scope_and_class=by_scope,
                n_rows_in_file=int(len(rows)), n_rows_in_file_by_band={b: int((rows["band"] == b).sum()) for b in ("W1", "W2")})


def firing_line(f: dict) -> str:
    """The first line of the results (lock 4.3 item 10)."""
    c = f["cells_by_column"]
    return (f"U 팔의 발동 수: 바뀐 칸 {f['cells_changed']} (W1 {c['W1mag'] + c['e_W1mag']}, W2 {c['W2mag'] + c['e_W2mag']}), 입력이 바뀐 train 천체 {f['input_changed_train']}. "
            "라벨 변화는 이 수와 함께 읽는다(잠금 §4.3-10).")


# ---- H1 (lock 4.4) -----------------------------------------------------------------------------------------------------------------------------------------------------------------------
def h1_refusal_facts(frame: pd.DataFrame) -> dict:
    """The facts of an H1 defect and nothing else: per column the number of changed objects among those whose input did not change (zeros included; no group size), and every changed object with its id and
    the D and U value of that column, sorted by id (so that two runs write the same file)."""
    keep = ~input_changed(frame).to_numpy(bool)
    sub = frame[keep]
    by_column, objects = [], []
    for col in H1_COLUMNS:
        changed = _changed(sub[f"D__{col}"], sub[f"U__{col}"]).to_numpy(bool)
        by_column.append(dict(column=col, n_changed=int(changed.sum())))
        hit = sub[changed]
        for i, d_value, u_value in sorted(zip(hit["benchmark_id"].astype(str), hit[f"D__{col}"], hit[f"U__{col}"]), key=lambda t: t[0]):
            objects.append(dict(column=col, benchmark_id=i, d_value=_text(d_value), u_value=_text(u_value)))
    return dict(by_column=by_column, objects=objects)


def check_h1(frame: pd.DataFrame) -> dict:
    """H1: no label or status change among the objects whose input did not change.  A defect is a refusal that carries ``h1_refusal_facts`` only.  Returns the passed record (the number of objects compared)."""
    facts = h1_refusal_facts(frame)
    bad = [r for r in facts["by_column"] if r["n_changed"] > 0]
    if bad:
        where = "; ".join(f"{r['column']}: {r['n_changed']}" for r in bad)
        raise ScoreRefused(f"H1 failed: U changed a label or status of an object whose input did not change ({where}); no table and no number of the input-changed objects is written (lock 4.4)", facts=dict(h1=facts))
    return dict(passed=True, n_objects_compared=int((~input_changed(frame)).sum()), columns=list(H1_COLUMNS), n_changed={r["column"]: r["n_changed"] for r in facts["by_column"]})


# ---- the tables (lock 4.3) ---------------------------------------------------------------------------------------------------------------------------------------------------------
def crosstab(frame: pd.DataFrame) -> pd.DataFrame:
    """Item 3: the input-changed objects per scope, truth class and label column: every D label (row) x U label (column) cell of the 4 x 4 table is a row (zeros too); the off-diagonal cells are the label changes."""
    ic = input_changed(frame).to_numpy(bool)
    rows = []
    for label in LABELS:
        d, u = frame[f"D__{label}"].astype(object), frame[f"U__{label}"].astype(object)
        for scope, cls, m in scope_class_masks(frame):
            m = m & ic
            cells = [(ds, us, int((m & (d == ds).to_numpy(bool) & (u == us).to_numpy(bool)).sum())) for ds in STATES for us in STATES]
            if sum(n for _, _, n in cells) != int(m.sum()):
                raise ValueError(f"{label}: a label outside the four states (or a missing one) in the input-changed objects of {scope}/{cls}: the 4 x 4 table would lose objects")
            rows.extend(dict(label=label, scope=scope, truth_class=cls, d_label=ds, u_label=us, n=n) for ds, us, n in cells)
    return pd.DataFrame(rows)


def changed_objects(frame: pd.DataFrame, label: str) -> pd.DataFrame:
    """Item 3, the list: every input-changed object whose label in this column changed, with its truth class, the D and U label, the U band(s), the D colour bin and its scope flags; sorted by id."""
    ic = input_changed(frame)
    ch = _changed(frame[f"D__{label}"], frame[f"U__{label}"]) & ic
    masks = CC.scope_masks(frame)
    sub = frame[ch.to_numpy(bool)]
    out = pd.DataFrame(dict(benchmark_id=sub["benchmark_id"].astype(str).to_numpy(), truth_class=sub["truth_class"].to_numpy(), d_label=sub[f"D__{label}"].map(_text).to_numpy(), u_label=sub[f"U__{label}"].map(_text).to_numpy(),
                            u_band=u_group(frame)[ch].to_numpy(), d_colour_bin=colour_bin(frame["d_colour"])[ch].to_numpy(), highb=masks["highb"][ch].to_numpy(), g_none_highb=masks["g_none_highb"][ch].to_numpy(),
                            P=masks["P"][ch].to_numpy()))
    return out.sort_values("benchmark_id", kind="stable").reset_index(drop=True)


def qso_decision_table(frame: pd.DataFrame) -> pd.DataFrame:
    """Item 4: D only QSO (c) / U only QSO (b) / both (a) / neither (d) per scope, truth class and label column, for the input-changed objects and for the whole scope.  For the quasars it is the completeness
    (k_D, k_U of n), for stars and galaxies the new and the gone false quasar labels.  Rates, difference, interval and p only for the whole scope and n >= 30; no threshold is applied."""
    ic = input_changed(frame).to_numpy(bool)
    rows = []
    for label in LABELS:
        dq, uq = is_qso(frame[f"D__{label}"]), is_qso(frame[f"U__{label}"])
        for scope, cls, m in scope_class_masks(frame):
            for population in POPULATIONS:
                mm = m & ic if population == "input_changed" else m
                rows.append(paired_row(*pair_counts(dq[mm], uq[mm]), stats=population == "scope_all", label=label, scope=scope, truth_class=cls, population=population))
    return pd.DataFrame(rows)


def accuracy_table(frame: pd.DataFrame) -> pd.DataFrame:
    """Item 5, description only: ``class == truth class`` (UNKNOWN is wrong) for D and U, the discordant pairs and the exact McNemar p, per scope, label column and population; ``truth_class`` "all" pools the classes."""
    ic = input_changed(frame).to_numpy(bool)
    rows = []
    masks = CC.scope_masks(frame)
    for label in LABELS:
        dok = (frame[f"D__{label}"].astype(object) == frame["truth_class"].astype(object)).to_numpy(bool)
        uok = (frame[f"U__{label}"].astype(object) == frame["truth_class"].astype(object)).to_numpy(bool)
        for scope in SCOPES:
            for cls in ("all", *SCOPE_CLASSES[scope]):
                m = masks[scope].to_numpy(bool) & ((frame["truth_class"] == cls).to_numpy(bool) if cls != "all" else True)
                for population in POPULATIONS:
                    mm = m & ic if population == "input_changed" else m
                    n = int(mm.sum())
                    b, c = int((uok[mm] & ~dok[mm]).sum()), int((dok[mm] & ~uok[mm]).sum())  # b: only U correct, c: only D correct
                    rows.append(dict(label=label, scope=scope, truth_class=cls, population=population, n=n, n_correct_D=int(dok[mm].sum()), n_correct_U=int(uok[mm].sum()), b_only_U_correct=b, c_only_D_correct=c,
                                     acc_D=int(dok[mm].sum()) / n if n else float("nan"), acc_U=int(uok[mm].sum()) / n if n else float("nan"), p_mcnemar=SM.exact_mcnemar(b, c)))
    return pd.DataFrame(rows)


def colour_table(frame: pd.DataFrame) -> pd.DataFrame:
    """Item 8: the input-changed objects by U band x D colour bin, per scope and truth class: how many there are (the denominator, the pre-value counts) and in how many the label changed, per label column."""
    ic = input_changed(frame).to_numpy(bool)
    ug, cb = u_group(frame), colour_bin(frame["d_colour"])
    changed = {label: _changed(frame[f"D__{label}"], frame[f"U__{label}"]).to_numpy(bool) for label in LABELS}
    rows = []
    for scope, cls, m in scope_class_masks(frame):
        for g in U_GROUPS:
            for b in COLOUR_BINS:
                cell = m & ic & (ug == g).to_numpy(bool) & (cb == b).to_numpy(bool)
                row = dict(scope=scope, truth_class=cls, u_group=g, colour_bin=b, n_input_changed=int(cell.sum()))
                for label in LABELS:
                    row[f"n_label_changed_{label}"] = int((cell & changed[label]).sum())
                rows.append(row)
    return pd.DataFrame(rows)


def bound_check(frame: pd.DataFrame) -> dict:
    """Item 9: in every scope x class x label column the number of objects whose label changed is at most the number of objects whose input changed (it follows from H1; written as a check).  The largest
    completeness difference the P quasars could show is the share of the input-changed ones: n_input_changed(P) / n_P, in percentage points."""
    ic = input_changed(frame).to_numpy(bool)
    ok, cells = True, []
    for label in LABELS:
        ch = _changed(frame[f"D__{label}"], frame[f"U__{label}"]).to_numpy(bool)
        for scope, cls, m in scope_class_masks(frame):
            n_in, n_ch = int((m & ic).sum()), int((m & ch).sum())
            ok &= n_ch <= n_in
            cells.append(dict(label=label, scope=scope, truth_class=cls, n_input_changed=n_in, n_label_changed=n_ch))
    p = CC.scope_masks(frame)["P"].to_numpy(bool)
    n_p, n_p_in = int(p.sum()), int((p & ic).sum())
    return dict(all_ok=bool(ok), cells=cells, P=dict(n=n_p, n_input_changed=n_p_in, max_completeness_difference_pp=(100.0 * n_p_in / n_p) if n_p else None))


def score(frame: pd.DataFrame, firing: dict) -> dict:
    """All tables of the lock from one table (see the module docstring).  H1 is refused before anything is computed from the labels."""
    h1 = check_h1(frame)
    return dict(firing=firing, h1=h1, crosstab=crosstab(frame), changed={label: changed_objects(frame, label) for label in LABELS}, qso=qso_decision_table(frame), accuracy=accuracy_table(frame),
                colour=colour_table(frame), bound=bound_check(frame))


# ---- reading the stored files and the arms ----------------------------------------------------------------------------------------------------------------------------------------
def check_summary(summary: dict) -> None:
    """The runner's own conditions: complete, H2 passed, the lock commit, the tables of the lock (six + six SHA-256 and ``upper_limit_rows.csv``) as recorded."""
    if summary.get("status") != "complete":
        raise ScoreRefused(f"the arm run is {summary.get('status')!r}, not complete")
    if summary.get("prereg_commit") != R.LOCK_COMMIT:
        raise ScoreRefused(f"the arm run was made under {summary.get('prereg_commit')!r}, not the lock commit {R.LOCK_COMMIT}")
    if not summary.get("h2", {}).get("passed"):
        raise ScoreRefused("H2 did not pass: the D arm does not reproduce the stored label L; no arm value is used")
    for arm in R.ORDER:
        if arm not in summary.get("arms", {}):
            raise ScoreRefused(f"the arm run has no arm {arm}")
    t = summary.get("tables") or {}
    if t.get("source_sha256") != {n: v[0] for n, v in R.TABLE_HASHES.items()} or t.get("variant_sha256") != {n: v[1] for n, v in R.TABLE_HASHES.items()}:
        raise ScoreRefused("the table SHA-256 of the arm run are not those of the lock (section 3.1)")
    if t.get("upper_limit_rows_sha256") != R.UPPER_LIMIT_ROWS_SHA256:
        raise ScoreRefused("the SHA-256 of upper_limit_rows.csv recorded by the arm run is not the one of the lock")


def stage3_colour(truth_full: pd.DataFrame, train_ids: set, root: Path) -> pd.Series:
    """The D colour ``wise_w1_w2_color`` of stage 3 on the stored tables (the value the counting tool read for its colour bins and the colour consumer reads), indexed by id."""
    import evaluate_rule_baseline as E  # noqa: E402

    E.pre = E.load_script("02_integrate_objects.py")
    s3 = E.load_script("03_extract_features.py")
    tsub = truth_full[truth_full["benchmark_id"].isin(train_ids)].drop_duplicates("benchmark_id").reset_index(drop=True)
    fd = CC.stage3(s3, E.wide(tsub, E.read_catalogs(root)), PRE / CC.RULES_NAME)
    return pd.Series(pd.to_numeric(fd["wise_w1_w2_color"], errors="coerce").to_numpy(), index=fd["benchmark_id"].astype(str).to_numpy())


def build_frame(truth_path: Path, manifest_path: Path, root: Path, arms_dir: Path, summary: dict, rows: pd.DataFrame, colour_reader=stage3_colour) -> tuple[pd.DataFrame, dict]:
    """One table of the train objects: scopes (``our_side_experiments.build``), the U bands from ``upper_limit_rows.csv``, the D colour, and the five label / status columns of D and U (each label file must be
    the one the runner hashed).  Returns the table and the label SHA-256 per arm."""
    truth_full = pd.read_csv(truth_path, dtype={"benchmark_id": str})
    manifest = pd.read_csv(manifest_path, dtype={"benchmark_id": str})
    frame = O.build(manifest, truth_full[["benchmark_id", "truth_class", "gal_b", "dec", "z"]], root)
    frame["ls_type_nearest"] = C10.ls_type_label(frame["ls_type"])
    ids = frame["benchmark_id"].astype(str)
    frame["u_w1"] = ids.isin(set(rows.loc[rows["band"] == "W1", "benchmark_id"])).to_numpy(bool)
    frame["u_w2"] = ids.isin(set(rows.loc[rows["band"] == "W2", "benchmark_id"])).to_numpy(bool)
    colour = colour_reader(truth_full, set(ids), root)
    frame["d_colour"] = colour.reindex(ids).to_numpy(float)
    shas = {}
    for arm in R.ORDER:
        lab, sha = O.load_label(arms_dir / f"arm_{arm}" / "our_label.csv", frame)
        if sha != summary["arms"][arm]["label_sha256"]:
            raise ScoreRefused(f"arm {arm}: the label file is not the one the runner hashed")
        shas[arm] = sha
        missing = [c for c in H1_COLUMNS if c not in lab.columns]
        if missing:
            raise ScoreRefused(f"arm {arm}: the label table has no column {missing}")
        for label in LABELS:
            odd = sorted(set(lab[label].map(lambda v: "<missing>" if pd.isna(v) else str(v))) - set(STATES))  # the lock's 4 x 4 table has four states: a missing label is not one of them
            if odd:
                raise ScoreRefused(f"arm {arm}: column {label} holds values that are no label state: {odd}")
        frame = frame.merge(lab[["benchmark_id", *H1_COLUMNS]].rename(columns={c: f"{arm}__{c}" for c in H1_COLUMNS}), on="benchmark_id", how="left", validate="one_to_one")
    return frame, shas


def check_counted_inputs(frame: pd.DataFrame, firing: dict, counts_dir: Path) -> dict:
    """Lock 4.2: the counts rebuilt here from ``upper_limit_rows.csv`` and the stored tables are those counted before any label (``u_counts.csv``: the U bands per scope and class; ``u_colour_split.csv``: the U objects
    by band and D colour), and the firing counts are the lock's (293 cells, 167 objects).  A difference is a refusal that carries the differing counts (they are input facts, not labels)."""
    u1, u2 = frame["u_w1"].astype(bool), frame["u_w2"].astype(bool)
    vec = {"n_u_w1": u1, "n_u_w2": u2, "n_u_either": u1 | u2, "n_u_both": u1 & u2}
    got = CC.count_rows(frame, vec).rename(columns={"quantity": "q"})  # n_objects and the four U quantities, per scope and truth class
    want = pd.read_csv(counts_dir / "u_counts.csv")
    want = want[["scope", "truth_class", "n_objects", *vec]].melt(id_vars=["scope", "truth_class"], var_name="q", value_name="n_want")
    cmp = want.merge(got[["scope", "truth_class", "q", "n"]], on=["scope", "truth_class", "q"], how="outer")
    bad_u = cmp[cmp["n"].isna() | cmp["n_want"].isna() | (cmp["n"] != cmp["n_want"])]
    split = CC.colour_split(frame, u1, u2, frame["d_colour"])
    want_split = pd.read_csv(counts_dir / "u_colour_split.csv")
    cmp2 = want_split.merge(split, on=["scope", "truth_class", "u_group", "colour_bin"], how="outer", suffixes=("_want", ""))
    bad_split = cmp2[cmp2["n"].isna() | cmp2["n_want"].isna() | (cmp2["n"] != cmp2["n_want"])]
    problems = []
    if len(bad_u):
        problems.append(f"{len(bad_u)} cell(s) of u_counts.csv")
    if len(bad_split):
        problems.append(f"{len(bad_split)} cell(s) of u_colour_split.csv")
    if firing["cells_changed"] != FIRING["cells_changed"] or firing["cells_by_column"] != FIRING["cells_by_column"]:
        problems.append(f"changed cells {firing['cells_by_column']} (lock: {FIRING['cells_by_column']})")
    if firing["input_changed_train"] != FIRING["input_changed_train"]:
        problems.append(f"input-changed train objects {firing['input_changed_train']} (lock: {FIRING['input_changed_train']})")
    if problems:
        facts = dict(counts=dict(u_counts_differing_cells=bad_u.astype(object).where(bad_u.notna(), None).to_dict("records"), colour_split_differing_cells=bad_split.astype(object).where(bad_split.notna(), None).to_dict("records"),
                                 firing={k: firing[k] for k in ("cells_changed", "cells_by_column", "input_changed_train")}))
        raise ScoreRefused("the counts rebuilt from the stored tables are not those counted before any value: " + "; ".join(problems) + " (lock 4.2); no label table is read for a value", facts=facts)
    return dict(u_counts_cells_compared=int(len(want)), colour_split_cells_compared=int(len(want_split)), equal=True)


def _pp(x) -> str:
    return "n/a" if x is None else f"{x:.2f} %p"


def render_report(res: dict, shas: dict, summary: dict) -> str:
    """A text copy of the numbers: the firing line first (lock 4.3 item 10), then the checks, then per label column and scope the counts of the input-changed objects.  No sentence about what a count means."""
    lines = [firing_line(res["firing"]), "", f"H2: D 라벨 SHA-256 {'= L' if summary['h2']['sha256_equal'] else '≠ L'} ({summary['h2']['rows_equal']}/{summary['h2']['rows_total']}행 같음).",
             f"H1: 입력이 같은 {res['h1']['n_objects_compared']}개 × 다섯 열({', '.join(res['h1']['columns'])}) 라벨·상태 변화 " + ", ".join(f"{k} {v}" for k, v in res["h1"]["n_changed"].items()) + ".",
             f"상한 확인: 라벨이 바뀐 수 ≤ 입력이 바뀐 수 모든 칸 {res['bound']['all_ok']}; P의 완전도 차이 최대치 {res['bound']['P']['n_input_changed']}/{res['bound']['P']['n']} = {_pp(res['bound']['P']['max_completeness_difference_pp'])}.", ""]
    cells = pd.DataFrame(res["bound"]["cells"])
    q = res["qso"]
    for label in LABELS:
        lines.append(f"[{label}] 입력이 바뀐 천체, 범위·정답 등급별 (입력이 바뀐 수 / 라벨이 바뀐 수 / D만 QSO c / U만 QSO b / 둘 다 QSO a / 둘 다 아님 d)")
        for scope in SCOPES:
            for cls in SCOPE_CLASSES[scope]:
                r = q[(q["label"] == label) & (q["scope"] == scope) & (q["truth_class"] == cls) & (q["population"] == "input_changed")].iloc[0]
                n_ch = int(cells[(cells["label"] == label) & (cells["scope"] == scope) & (cells["truth_class"] == cls)].iloc[0]["n_label_changed"])
                lines.append(f"  {scope:13s} {cls:7s} 입력 {int(r['n']):4d}  라벨 {n_ch:3d}  c {int(r['c']):3d}  b {int(r['b']):3d}  a {int(r['a']):3d}  d {int(r['d']):3d}")
        lines.append("")
    lines.append("label SHA-256: " + ", ".join(f"{arm} {sha}" for arm, sha in shas.items()))
    return "\n".join(lines) + "\n"


def copy_arms(arms_dir: Path, out: Path) -> None:
    """Success only: the finished label tables, logs and run record, and the variant record WITHOUT the variant tables themselves (``variant/catalog_features``)."""
    dest = out / "arms"
    if arms_dir.resolve() == dest.resolve():
        return
    ignore = shutil.ignore_patterns("__pycache__", "*.pyc", "catalog_features")
    shutil.copytree(arms_dir, dest, dirs_exist_ok=True, ignore=ignore)


def run(truth_path: Path, manifest_path: Path, root: Path, arms_dir: Path, counts_dir: Path, out: Path, colour_reader=stage3_colour) -> dict:
    O.refuse_list_paths(truth_path, manifest_path, root, arms_dir, out)
    t0 = RI.start()
    out.mkdir(parents=True, exist_ok=True)
    summary = json.loads((arms_dir / "c13_arms_run.json").read_text())
    inputs = [truth_path, manifest_path, root, arms_dir, counts_dir]
    try:
        check_summary(summary)
        rows_path = arms_dir / "variant" / "upper_limit_rows.csv"
        if RI.sha256_file(rows_path) != R.UPPER_LIMIT_ROWS_SHA256:
            raise ScoreRefused("upper_limit_rows.csv in the arm folder is not the file of the lock (SHA-256)")
        rows = pd.read_csv(rows_path, dtype=str, keep_default_na=False)
        frame, shas = build_frame(truth_path, manifest_path, root, arms_dir, summary, rows, colour_reader)
        firing = firing_counts(rows, frame)
        counted = check_counted_inputs(frame, firing, counts_dir)
        res = score(frame, firing)  # H1 first: a defect is refused before any table exists
    except ScoreRefused as exc:
        (out / "score_refused.json").write_text(json.dumps({"refused": str(exc), **exc.facts}, ensure_ascii=False, indent=1, allow_nan=False) + "\n")
        RI.write(out, inputs=inputs, t0=t0, status="failed", note=f"C13 scoring refused: {exc}", extra={"prereg_commit": summary.get("prereg_commit"), **exc.facts})
        raise
    copy_arms(arms_dir, out)
    res["crosstab"].to_csv(out / "crosstab_input_changed.csv", index=False)
    for label, df in res["changed"].items():
        df.to_csv(out / f"changed_objects_{label}.csv", index=False)
    res["qso"].to_csv(out / "qso_decision_counts.csv", index=False)
    res["accuracy"].to_csv(out / "accuracy_description.csv", index=False)
    res["colour"].to_csv(out / "colour_band_table.csv", index=False)
    (out / "firing_counts.json").write_text(json.dumps(res["firing"], ensure_ascii=False, indent=1, allow_nan=False) + "\n")
    (out / "h1_check.json").write_text(json.dumps(res["h1"], ensure_ascii=False, indent=1, allow_nan=False) + "\n")
    (out / "bound_check.json").write_text(json.dumps(res["bound"], ensure_ascii=False, indent=1, allow_nan=False) + "\n")
    info = dict(label_sha256=shas, prereg_commit=summary["prereg_commit"], h2=summary["h2"], counted_inputs=counted, tables=summary["tables"], d_colour="stage 3 on the stored tables (wise_w1_w2_color)")
    (out / "score_info.json").write_text(json.dumps(info, ensure_ascii=False, indent=1, allow_nan=False) + "\n")
    text = render_report(res, shas, summary)
    (out / "report.txt").write_text(text)
    RI.write(out, inputs=inputs, t0=t0, note="C13 scoring of the arms D and U (PREREG_C13_LOCK_2026-12-11.md section 4.3 / 4.4): counts and tables only, no judgement; no request, no refit",
             extra={"prereg_commit": summary["prereg_commit"], "label_sha256": shas, "firing_counts": {k: res["firing"][k] for k in ("cells_changed", "cells_by_column", "input_changed_train")}})
    res["report_text"] = text
    return res


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--truth", type=Path, required=True)
    ap.add_argument("--manifest", type=Path, required=True)
    ap.add_argument("--catalog-root", type=Path, required=True)
    ap.add_argument("--arms-dir", type=Path, required=True)
    ap.add_argument("--counts-dir", type=Path, default=HERE / "counts_before_values", help="the counts made before any label (u_counts.csv, u_colour_split.csv)")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    res = run(a.truth, a.manifest, a.catalog_root, a.arms_dir, a.counts_dir, a.out)
    print(res["report_text"], end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
