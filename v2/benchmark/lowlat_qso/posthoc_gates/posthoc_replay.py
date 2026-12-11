"""Post-hoc gate decomposition (PREREG_POSTHOC_GATES_2026-12-11.md sections 4-7): the stage-5 variables that stand between ``fuse_many`` and the label, recomputed from a captured stage-5
table, and a replay of the stage-5 decision loop.

Why a replay and not a read of the columns: the prediction table has no ``classification_basis``, no ``used`` / ``conflict`` / ``moving`` / ``ll_held``, and ``prior_qso_veto`` multiplies
the two vetoes (``desi_wise_cut``, ``xray_star_side``) into one number.  The variables are recomputed with the functions of the stage-5 module itself (``fuse_many``, ``decisive_gate``,
``_decisive_motion``, ``QSO_OPT.*``, ``LOWLAT.*``, ``NIR.*``, ``BGS.*``, ``SPARSE.*``, ``FAINT.*``, ``CLASS_PRIOR.faint_split``) on the captured table, in the order and with the float operations
of ``05_likelihood_vectors.run`` (lines 617-868 of the blob 5e88c250).  The decision loop (lines 786-868) is written again here because the counterfactual tables need it with other inputs;
``agreement`` counts, over every row of every arm, how many rows the replay reproduces exactly (label, status, basis, confidence, margin, Q, the prior columns).  A counterfactual is only
read where that count is the whole table (criteria section 7); otherwise the tool reports the number of disagreeing rows and nothing else.

Pure functions; nothing here reads a file except ``load_stage5`` (the stage-5 module of the checkout under test).  No network.
"""

from __future__ import annotations

import importlib.util
import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

BRANCH_HOST = "host"
BRANCH_MEMBER = "member"
BRANCH_NIR = "nir"
BRANCH_BGS = "bgs"
BRANCH_SPARSE = "sparse"
BRANCH_NO_EVIDENCE = "no_evidence"
BRANCH_MOVING = "moving"
BRANCH_CONFLICT = "conflict"
BRANCH_ABSTAIN = "abstain"
BRANCH_EVIDENCE = "evidence"
FACTOR_NAMES = ("F2_position", "F2_gaia_density", "F3_qmag", "F4_wisecut", "F6_xray", "F9_faint_star", "F9_faint_galaxy")


class ReplayUnsupported(RuntimeError):
    """The table was made with a switch the replay does not carry (the message names it)."""


def load_stage5(preprocess_dir: Path):
    """``05_likelihood_vectors.py`` of ``preprocess_dir``, imported as the evaluator does (``importlib`` from the file)."""
    path = Path(preprocess_dir) / "05_likelihood_vectors.py"
    spec = importlib.util.spec_from_file_location("posthoc_stage5", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@dataclass
class Prepared:
    n: int
    classes: tuple
    P: np.ndarray
    train_prior: list
    lat: np.ndarray
    qmag: np.ndarray
    wisecut: np.ndarray
    xray: np.ndarray
    veto: float
    qf: np.ndarray
    qveto: np.ndarray
    faint_prior: np.ndarray
    unified: bool
    used: np.ndarray
    star_conflict: np.ndarray
    conflict: np.ndarray
    in_host: np.ndarray
    moving: np.ndarray
    qso_min: np.ndarray
    qfaint: np.ndarray
    ll_i: np.ndarray
    nir: np.ndarray
    nir_p: np.ndarray
    bgs: np.ndarray
    member: np.ndarray
    gaia_star: np.ndarray
    wise_gal: np.ndarray
    literature: np.ndarray = field(default=None)
    item_lists: list = field(default=None)
    params: dict = field(default_factory=dict)


def qf_of(n: int, qmag, wisecut, xray, veto: float) -> np.ndarray:
    """The QSO odds factor of stage 5 lines 698-724 in its order of operations (c4 is off: ``prepare`` refuses a table made with it)."""
    qf = np.ones(n)
    qf *= qmag
    qf *= np.where(wisecut, veto, 1.0)
    qf *= np.where(xray, veto, 1.0)
    return qf


def q_of(P5, train_prior, P, lat, qf, faint_prior, unified: bool = True) -> np.ndarray:
    """Stage 5 lines 686-778: training-prior ratio (identity), position prior on GALAXY and QSO, the QSO factor, the row normalisation, the faint star:galaxy split."""
    classes = P5.CLASSES
    Q = P * np.array(train_prior) / np.array(train_prior)
    Q[:, [classes.index("GALAXY"), classes.index("QSO")]] *= lat[:, None]
    Q[:, classes.index("QSO")] *= qf
    Q = Q / Q.sum(axis=1, keepdims=True) if len(Q) else Q
    if unified:
        Q = P5.CLASS_PRIOR.faint_split(Q, faint_prior)
    return Q


def _ll_held(P5, df, item_lists) -> np.ndarray:
    """Stage 5 lines 731-741: the low-latitude hold that the decision uses (after the spectral / literature exemptions and the r-less hold), not the ``lowlat_qso_hold`` column."""
    LOWLAT, QSO_OPT = P5.LOWLAT, P5.QSO_OPT
    hold = LOWLAT.hold_details(df)
    if LOWLAT.spectro_keep():
        hold = LOWLAT.exempt_spectroscopic(hold, [P5._spectroscopic_qso(items) for items in item_lists])
    if LOWLAT.lit_keep():
        hold = LOWLAT.exempt_literature(hold, [P5._literature_qso(items) for items in item_lists])
    if QSO_OPT.rless_hold_on():
        rless = QSO_OPT.rless_hold_details(df)
        hold = [a or ("" if (b and (P5._spectroscopic_qso(items) or P5._literature_qso(items))) else b) for a, b, items in zip(hold, rless, item_lists)]
    return np.array([bool(x) for x in hold], dtype=bool)


def prepare(df: pd.DataFrame, P5) -> Prepared:
    """The variables of ``05_likelihood_vectors.run`` that the decision loop reads, from the stage-4 columns of ``df`` (the captured stage-5 table has them all)."""
    CLASSES = P5.CLASSES
    opts = P5.QSO_OPT.parse(None)
    if opts:
        raise ReplayUnsupported(f"V2_QSO_OPTIONS {sorted(opts)} is on: the replay carries the default switches only")
    if P5.COARSE_MODEL != "fusion":
        raise ReplayUnsupported(f"V2_COARSE_MODEL={P5.COARSE_MODEL!r}: only the fusion model is replayed")
    model = P5.load_model(P5.MODEL_PATH)
    min_conf = float(model.get("min_confidence", P5.MIN_CONFIDENCE)) if model else P5.MIN_CONFIDENCE
    min_margin = float(model.get("min_margin", P5.MIN_MARGIN)) if model else P5.MIN_MARGIN
    raw_series = df["evidence_json"] if "evidence_json" in df else pd.Series(["[]"] * len(df))
    host_r = pd.to_numeric(df["host_elliptical_radius"], errors="coerce") if "host_elliptical_radius" in df else pd.Series(float("nan"), index=df.index)
    item_lists = []
    for raw in raw_series:
        try:
            item_lists.append(json.loads(raw) if isinstance(raw, str) else [])
        except (json.JSONDecodeError, TypeError):
            item_lists.append([])
    for i in np.flatnonzero(P5.magellanic_region(df)):
        item_lists[i] = [e for e in item_lists[i] if e.get("rule_id") != "DSC-001"]
    fused = P5.fuse_many(item_lists, model, Path(P5.MODEL_PATH).parent)
    motion_gate = P5.decisive_gate(df)
    P_rows, used, star_conflict, conflict, in_host, moving = [], [], [], [], [], []
    for i, (items, hr, (p, u)) in enumerate(zip(item_lists, host_r, fused)):
        strong = P5._strong_classes(items)
        conf = bool(items) and len(strong) > 1
        host = hr < P5.HOST_RADIUS and not P5._gaia_foreground_star(items) and not P5._spectroscopic(items) and not P5._atlas_galaxy(items)
        P_rows.append(np.array([p[c] for c in CLASSES]))
        used.append(u)
        star_conflict.append(conf and "STAR" in strong)
        conflict.append(conf)
        in_host.append(bool(host))
        moving.append(bool(motion_gate[i]) and P5._decisive_motion(items))
    P = np.array(P_rows).reshape(len(P_rows), len(CLASSES))
    train_prior = [float((model or {}).get("training_prior", {}).get(c, 1 / len(CLASSES))) for c in CLASSES]
    rho = P5.QSO_OPT.local_density(df)
    lat = P5.position_prior(df, rho)
    qmag = P5.QSO_OPT.magnitude_prior(df, half="c1a" not in opts)
    share = P5.QSO_OPT.faint_share_factor(df)
    qmag = np.where(np.isfinite(share), share, qmag)
    wisecut = np.asarray(P5.QSO_OPT.desi_wise_cut(df), dtype=bool)
    xray = np.asarray(P5.QSO_OPT.xray_star_side(df), dtype=bool)
    veto = float(P5.QSO_OPT.VETO)
    qf = qf_of(len(df), qmag, wisecut, xray, veto)
    qveto = qf / qmag
    n = len(df)
    ll_i = _ll_held(P5, df, item_lists)
    cats = df["catalogs"].fillna("").astype(str) if "catalogs" in df else pd.Series("", index=df.index)
    member = (cats.str.contains(P5.MEMBER_CATALOG, regex=False).to_numpy()) & ~np.array([P5._spectroscopic(items) for items in item_lists], dtype=bool)
    unified = P5.CLASS_PRIOR.layer() == "unified"
    prep = Prepared(
        n=n, classes=tuple(CLASSES), P=P, train_prior=train_prior, lat=np.asarray(lat, dtype=float), qmag=np.asarray(qmag, dtype=float), wisecut=wisecut, xray=xray, veto=veto, qf=qf, qveto=qveto,
        faint_prior=P5.FAINT.star_galaxy_factors(df), unified=unified, used=np.array(used), star_conflict=np.array(star_conflict, dtype=bool), conflict=np.array(conflict, dtype=bool),
        in_host=np.array(in_host, dtype=bool), moving=np.array(moving, dtype=bool), qso_min=np.zeros(n), qfaint=np.zeros(n, dtype=bool), ll_i=ll_i, nir=np.asarray(P5.NIR.bright_point_source(df)),
        nir_p=np.asarray(P5.NIR.star_probability(df)), bgs=np.asarray(P5.BGS.galaxy_test(df)), member=member, gaia_star=np.asarray(P5.SPARSE.gaia_point_star(df)),
        wise_gal=np.asarray(P5.SPARSE.wise_only_galaxy(df)), item_lists=item_lists,
        params=dict(min_conf=min_conf, min_margin=min_margin, model=bool(model), conflict_resolved_p=P5.CONFLICT_RESOLVED_P, bgs_keep_p=P5.BGS_KEEP_P, member_p=P5.MEMBER_P,
                    bgs_p_galaxy=P5.BGS.P_GALAXY, sparse_p_gaia_star=P5.SPARSE.P_GAIA_STAR, sparse_p_wise_galaxy=P5.SPARSE.P_WISE_GALAXY, member_basis=P5.MEMBER_BASIS, nir_basis=P5.NIR.BASIS,
                    bgs_basis=P5.BGS.BASIS, sparse_gaia_basis=P5.SPARSE.GAIA_BASIS, sparse_wise_basis=P5.SPARSE.WISE_BASIS, literature_status=P5.LITERATURE_STATUS,
                    literature_basis=P5.LITERATURE_BASIS),
    )
    prep.literature = None
    return prep


def decide(P5, prep: Prepared, Q: np.ndarray, rows=None) -> pd.DataFrame:
    """Lines 786-868 on ``Q`` (one row per entry of ``rows``, default all rows).  Returns label, status, confidence, margin, basis, top and the branch name of the criteria section 5
    (``abstain`` carries its causes: ``abstain:conf+margin+hold``; a literature-only label gets ``+literature``)."""
    pr = prep.params
    CLASSES = prep.classes
    idx = np.arange(prep.n) if rows is None else np.asarray(rows, dtype=int)
    S, G, QSO = CLASSES.index("STAR"), CLASSES.index("GALAXY"), CLASSES.index("QSO")
    out = {k: [] for k in ("label", "status", "confidence", "margin", "basis", "top", "branch")}
    for q, i in zip(Q, idx):
        used, star_conflict, conflict, in_host, moving = prep.used[i], bool(prep.star_conflict[i]), bool(prep.conflict[i]), bool(prep.in_host[i]), bool(prep.moving[i])
        qmin, qfaint, ll_i, nir_i, nir_pi, bgs_i, member_i = prep.qso_min[i], bool(prep.qfaint[i]), bool(prep.ll_i[i]), bool(prep.nir[i]), prep.nir_p[i], bool(prep.bgs[i]), bool(prep.member[i])
        gstar_i, wgal_i = bool(prep.gaia_star[i]), bool(prep.wise_gal[i])
        model = pr["model"]
        order = np.argsort(-q)
        conf = float(q[order[0]])
        margin = conf - float(q[order[1]])
        top = CLASSES[order[0]]
        how = "evidence"
        settled = (
            used > 0
            and not (conflict and (not model or conf < pr["conflict_resolved_p"]))
            and conf >= max(pr["min_conf"], pr["bgs_keep_p"])
            and margin >= pr["min_margin"]
            and not (top == "QSO" and (conf < qmin or qfaint))
        )
        if in_host:
            label, status, branch = "UNKNOWN", "WITHIN_LARGE_GALAXY", BRANCH_HOST
        elif member_i and not moving:
            label = top = "STAR"
            status = "CLASSIFIED"
            conf = max(pr["member_p"], float(q[S]))
            margin = 2 * conf - 1
            how = pr["member_basis"]
            branch = BRANCH_MEMBER
        elif nir_i and (used == 0 or (star_conflict and not moving and (not model or conf < pr["conflict_resolved_p"]))):
            label = top = "STAR"
            status = "CLASSIFIED"
            conf = float(nir_pi) if used == 0 else max(float(nir_pi), float(q[S]))
            margin = 2 * conf - 1
            how = pr["nir_basis"]
            branch = BRANCH_NIR
        elif bgs_i and not moving and not settled:
            label = top = "GALAXY"
            status = "CLASSIFIED"
            conf = max(pr["bgs_p_galaxy"], float(q[G]))
            margin = 2 * conf - 1
            how = pr["bgs_basis"]
            branch = BRANCH_BGS
        elif used == 0 and (gstar_i or wgal_i):
            label = top = "STAR" if gstar_i else "GALAXY"
            status = "CLASSIFIED"
            conf = pr["sparse_p_gaia_star"] if gstar_i else pr["sparse_p_wise_galaxy"]
            margin = 2 * conf - 1
            how = pr["sparse_gaia_basis"] if gstar_i else pr["sparse_wise_basis"]
            branch = BRANCH_SPARSE
        elif used == 0:
            label, status, branch = "UNKNOWN", "NO_EVIDENCE", BRANCH_NO_EVIDENCE
        elif moving:
            label = top = "STAR"
            status = "CLASSIFIED"
            conf = max(float(q[S]), 0.99)
            margin = max(0.0, conf - max(float(v) for c, v in zip(CLASSES, q) if c != "STAR"))
            branch = BRANCH_MOVING
        elif conflict and (not model or conf < pr["conflict_resolved_p"]):
            label, status, branch = "UNKNOWN", "CONFLICT", BRANCH_CONFLICT
        elif conf < pr["min_conf"] or margin < pr["min_margin"] or (top == "QSO" and (conf < qmin or qfaint or ll_i)):
            label, status = "UNKNOWN", "LOW_CONFIDENCE"
            causes = []
            if conf < pr["min_conf"]:
                causes.append("conf")
            if margin < pr["min_margin"]:
                causes.append("margin")
            if top == "QSO" and conf < qmin:
                causes.append("qmin")
            if top == "QSO" and qfaint:
                causes.append("qfaint")
            if top == "QSO" and ll_i:
                causes.append("hold")
            branch = f"{BRANCH_ABSTAIN}:{'+'.join(causes)}"
        else:
            label, status, branch = top, "CLASSIFIED", BRANCH_EVIDENCE
        for k, v in zip(out, (label, status, conf, margin, how, top, branch)):
            out[k].append(v)
    res = pd.DataFrame(out)
    lit = P5.literature_only([prep.item_lists[i] for i in idx], list(res["basis"]))
    for j in np.flatnonzero(lit):
        if res.at[j, "label"] in CLASSES:
            res.at[j, "status"] = pr["literature_status"]
            res.at[j, "basis"] = pr["literature_basis"]
            res.at[j, "branch"] = res.at[j, "branch"] + "+literature"
        res.at[j, "confidence"] = res.at[j, "margin"] = float("nan")
    return res


def full_q(P5, prep: Prepared) -> np.ndarray:
    return q_of(P5, prep.train_prior, prep.P, prep.lat, prep.qf, prep.faint_prior, prep.unified)


def same(a, b) -> bool:
    """Exact equality; two NaN are equal (criteria section 6)."""
    if isinstance(a, float) and isinstance(b, float) and np.isnan(a) and np.isnan(b):
        return True
    return bool(a == b)


def _eq_arrays(a, b) -> np.ndarray:
    a, b = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    return (a == b) | (np.isnan(a) & np.isnan(b))


def _eq_text(a, b) -> np.ndarray:
    return np.asarray(a, dtype=object) == np.asarray(b, dtype=object)


def agreement(prep: Prepared, Q: np.ndarray, decided: pd.DataFrame, actual: pd.DataFrame) -> dict:
    """Row counts of the replay against the columns stage 5 wrote (``actual`` = the captured table, same row order).  ``ll_held_vs_column`` is a definition difference, not an error
    (the column is written only for UNKNOWN / LOW_CONFIDENCE rows whose best candidate is QSO); it is counted separately and no decision uses the column."""
    n = len(actual)
    out = {"rows": int(n)}

    def count(name, eq):
        out[name] = int(np.asarray(eq).sum())

    count("label_equal", _eq_text(decided["label"], actual["primary_class"]))
    count("status_equal", _eq_text(decided["status"], actual["classification_status"]))
    count("basis_equal", _eq_text(decided["basis"], actual["classification_basis"]))
    count("confidence_equal", _eq_arrays(decided["confidence"], pd.to_numeric(actual["primary_confidence"], errors="coerce")))
    count("margin_equal", _eq_arrays(decided["margin"], pd.to_numeric(actual["primary_margin"], errors="coerce")))
    for k, c in enumerate(prep.classes):
        count(f"P_{c}_equal", _eq_arrays(prep.P[:, k], pd.to_numeric(actual[f"p_{c.lower()}_training_prior"], errors="coerce")))
        count(f"Q_{c}_equal", _eq_arrays(Q[:, k], pd.to_numeric(actual[f"likelihood_{c.lower()}"], errors="coerce")))
    count("position_equal", _eq_arrays(prep.lat, pd.to_numeric(actual["prior_position"], errors="coerce")))
    count("qmag_equal", _eq_arrays(prep.qmag, pd.to_numeric(actual["prior_qso_magnitude"], errors="coerce")))
    count("qveto_equal__qf_over_qmag", _eq_arrays(prep.qveto, pd.to_numeric(actual["prior_qso_veto"], errors="coerce")))
    product = np.where(prep.wisecut, prep.veto, 1.0) * np.where(prep.xray, prep.veto, 1.0)
    count("qveto_equal__f4_times_f6", _eq_arrays(product, pd.to_numeric(actual["prior_qso_veto"], errors="coerce")))
    col = pd.to_numeric(actual["prior_qso_veto"], errors="coerce").to_numpy(float)
    out["qveto_max_abs_diff__f4_times_f6"] = float(np.nanmax(np.abs(product - col))) if n else 0.0
    count("faint_star_equal", _eq_arrays(prep.faint_prior[:, 0], pd.to_numeric(actual["prior_faint_star"], errors="coerce")))
    count("faint_galaxy_equal", _eq_arrays(prep.faint_prior[:, 1], pd.to_numeric(actual["prior_faint_galaxy"], errors="coerce")))
    hold_col = actual["lowlat_qso_hold"].fillna("").astype(str).str.len().gt(0).to_numpy() if "lowlat_qso_hold" in actual else np.zeros(n, dtype=bool)
    count("ll_held_vs_column__equal", prep.ll_i == hold_col)
    out["ll_held_true"] = int(prep.ll_i.sum())
    out["ll_held_column_nonempty"] = int(hold_col.sum())
    keys = ("label_equal", "status_equal", "basis_equal", "confidence_equal", "margin_equal", *(f"Q_{c}_equal" for c in prep.classes))
    out["decision_replay_exact"] = bool(all(out[k] == n for k in keys))
    out["rows_with_any_decision_difference"] = int(
        (~(_eq_text(decided["label"], actual["primary_class"]) & _eq_text(decided["status"], actual["classification_status"]) & _eq_text(decided["basis"], actual["classification_basis"])
           & _eq_arrays(decided["confidence"], pd.to_numeric(actual["primary_confidence"], errors="coerce"))
           & _eq_arrays(decided["margin"], pd.to_numeric(actual["primary_margin"], errors="coerce")))).sum()
    )
    return out


def factor_table(prep: Prepared, actual: pd.DataFrame) -> pd.DataFrame:
    """The prior-factor vector of every row (names ``FACTOR_NAMES``); F1 (the training / field prior ratio) is the identity and F5 (c4) is off, both constants of the run."""
    return pd.DataFrame({
        "F2_position": prep.lat,
        "F2_gaia_density": pd.to_numeric(actual["prior_gaia_density"], errors="coerce").to_numpy(float) if "prior_gaia_density" in actual else np.full(prep.n, np.nan),
        "F3_qmag": prep.qmag,
        "F4_wisecut": prep.wisecut.astype(float),
        "F6_xray": prep.xray.astype(float),
        "F9_faint_star": prep.faint_prior[:, 0],
        "F9_faint_galaxy": prep.faint_prior[:, 1],
    })


def effective_boundary(P: np.ndarray, Q: np.ndarray, classes=("STAR", "GALAXY", "QSO")) -> pd.DataFrame:
    """``b_c = (Q_c / P_c) / (Q_qso / P_qso)`` for c = STAR, GALAXY: the value of ``P_qso / P_c`` at which Q_qso = Q_c for the row's own ``P_S : P_G`` (criteria 6.1)."""
    S, G, QSO = classes.index("STAR"), classes.index("GALAXY"), classes.index("QSO")
    with np.errstate(divide="ignore", invalid="ignore"):
        r = Q / P
        return pd.DataFrame({"b_star": r[:, S] / r[:, QSO], "b_galaxy": r[:, G] / r[:, QSO]})


def with_factors(P5, prep: Prepared, idx, *, lat=None, qmag=None, wisecut=None, xray=None, faint_prior=None, P=None) -> np.ndarray:
    """Q of the rows ``idx`` with some factors replaced (the others stay the row's own); ``wisecut`` / ``xray`` are the booleans (False = the veto does not fire)."""
    idx = np.asarray(idx, dtype=int)
    g = lambda given, own: own[idx] if given is None else given
    lat_ = g(lat, prep.lat)
    qmag_ = g(qmag, prep.qmag)
    wc_ = g(wisecut, prep.wisecut)
    xr_ = g(xray, prep.xray)
    fp_ = g(faint_prior, prep.faint_prior)
    P_ = prep.P[idx] if P is None else P
    qf = qf_of(len(idx), qmag_, wc_, xr_, prep.veto)
    return q_of(P5, prep.train_prior, P_, lat_, qf, fp_, prep.unified)
