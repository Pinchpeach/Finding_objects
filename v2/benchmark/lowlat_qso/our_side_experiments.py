#!/usr/bin/env python3
"""Our-side experiments E4, E3 (our part) and E2 before the M2 scoring (OURSIDE_SPEC_2026-12-08.md), offline.

    python our_side_experiments.py --counts-only --truth sdss_sky/truth.csv --manifest sdss_sky/manifest.csv --catalog-root sdss_sky/catalog_features --out DIR
    python our_side_experiments.py --truth ... --manifest ... --catalog-root ... --label results_2026-12-08_m2_label/our_label.csv --out DIR

What it reads: the train objects of the sky benchmark -- ``truth.csv`` (class, ``z``), the Gaia G, the Legacy Surveys ``flux_r`` / ``nobs_r`` / ``type``, the AllWISE W1 / W2 -- and, without ``--counts-only``,
the one fixed label table of M2 (its SHA-256 must be the one in ``our_label.sha256``).  What it does NOT read: any membership table or collected list of M2 -- a path that names one is refused --
and it computes none of the paired statistics of T1-T3.  ``--counts-only`` never opens the label table: its output is the number of objects per truth class and bin.

The definitions (bins, "no r", the minimum cell size, the interval) are in the specification, written before the values.  The class counts of a cell, the Gaia "none" cell and the
Clopper-Pearson interval are those of ``score_m2.py`` (imported, not copied)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
import run_info as RI  # noqa: E402
import score_m2 as SM  # noqa: E402

FORBIDDEN_IN_PATH = ("membership", "m2_collect", "vizier_rows", "lists_info", "m2_list", "catglobe", "catnorth", "catsouth", "quaia", "shu_c75", "partial")  # the M2 list material: not an input of this tool
CLASSES = ("QSO", "STAR", "GALAXY")
LABELS = {"fusion": "fusion_class", "fusion_argmax": "fusion_argmax_class", "gbm": "gbm_class"}  # E2: the three label columns that the table already has
LABEL_STATES = ("QSO", "STAR", "GALAXY", "UNKNOWN")
FEATURE_TABLES = ("allwise_trd", "desi_legacy_trd", "gaia_dr3_trd", "galex_trd", "panstarrs1_trd", "twomass_trd")
R_FINE = ((-np.inf, 19.0, "<19"), (19.0, 20.0, "19-20"), (20.0, 21.0, "20-21"), (21.0, 22.0, "21-22"), (22.0, 23.0, "22-23"), (23.0, np.inf, ">=23"))
R_COARSE = ((-np.inf, 21.0, "<21"), (21.0, 22.0, "21-22"), (22.0, 23.0, "22-23"), (23.0, np.inf, ">=23"))
Z_FINE = ((-np.inf, 1.0, "<1"), (1.0, 2.2, "1-2.2"), (2.2, 3.5, "2.2-3.5"), (3.5, np.inf, ">=3.5"))
Z_COARSE = ((-np.inf, 1.0, "<1"), (1.0, 2.2, "1-2.2"), (2.2, np.inf, ">=2.2"))
AXES = {"r_fine": ("r", R_FINE), "r_coarse": ("r", R_COARSE), "z_fine": ("z", Z_FINE), "z_coarse": ("z", Z_COARSE)}
SCOPES = ("all", "highb", "g_none", "g_none_highb")  # highb = |b| >= LOWB_DEG of score_m2 (the stratum the research session counts: "598/147/1,296"); the low-|b| rest is the difference
E4_SCOPES = ("g_none_highb", "g_none")
BIN_ORDER = {axis: [lab for _, _, lab in bins] + ["none"] for axis, (_, bins) in AXES.items()}  # every bin is listed, also an empty one: nothing disappears from a table
R_REASONS = ("measured", "no_ls_row", "nobs_r_0", "flux_r_missing", "flux_r_nonpositive")


def refuse_list_paths(*paths) -> None:
    """The M2 list material is not an input: a path that names one stops the run (the label table and the benchmark files never do)."""
    for p in paths:
        if p is None:
            continue
        low = str(p).lower()
        hit = [w for w in FORBIDDEN_IN_PATH if w in low]
        if hit:
            raise ValueError(f"{p}: names M2 list material ({hit}); this tool reads only the sky benchmark files and the fixed label table")


def bin_of(values: pd.Series, bins) -> pd.Series:
    """Closed below, open above (the rule of the Gaia G bins of M2); a missing value is ``none``."""
    v = pd.to_numeric(values, errors="coerce")
    out = pd.Series("none", index=v.index, dtype=object)
    ok = v.notna()
    for lo, hi, lab in bins:
        out[ok & (v >= lo) & (v < hi)] = lab
    return out


def ls_r(ls: pd.DataFrame | None, ids: pd.Series) -> pd.DataFrame:
    """LS r of each id: ``22.5 - 2.5 log10(flux_r)`` (observed AB, no extinction correction); the reason when there is none.  One row per id: the smallest ``_sep_arcsec``."""
    out = pd.DataFrame({"benchmark_id": ids.astype(str).to_numpy()})
    if ls is None or ls.empty:
        out["r"], out["r_reason"], out["ls_type"] = np.nan, "no_ls_row", ""
        return out
    d = ls.assign(benchmark_id=ls["benchmark_id"].astype(str))
    d["_sep"] = pd.to_numeric(d.get("_sep_arcsec"), errors="coerce").fillna(np.inf)
    d = d.sort_values(["benchmark_id", "_sep"], kind="mergesort").drop_duplicates("benchmark_id")
    flux = pd.to_numeric(d["flux_r"], errors="coerce")
    nobs = pd.to_numeric(d.get("nobs_r"), errors="coerce")
    with np.errstate(divide="ignore", invalid="ignore"):
        r = pd.Series(np.where(flux > 0, 22.5 - 2.5 * np.log10(flux.where(flux > 0, 1.0)), np.nan), index=d.index)
    reason = pd.Series("measured", index=d.index, dtype=object)
    reason[flux.isna()] = "flux_r_missing"
    reason[flux <= 0] = "flux_r_nonpositive"
    reason[(nobs == 0) & ~(flux > 0)] = "nobs_r_0"  # observed zero times: no measurement (a positive flux with nobs 0 does not occur; it would stay measured)
    d2 = pd.DataFrame({"benchmark_id": d["benchmark_id"], "r": r, "r_reason": reason, "ls_type": d.get("type", pd.Series("", index=d.index)).fillna("").astype(str).str.strip()})
    out = out.merge(d2, on="benchmark_id", how="left")
    out["r_reason"] = out["r_reason"].fillna("no_ls_row")
    out["ls_type"] = out["ls_type"].fillna("")
    return out


def w1_w2(allwise: pd.DataFrame | None, ids: pd.Series) -> pd.DataFrame:
    out = pd.DataFrame({"benchmark_id": ids.astype(str).to_numpy()})
    if allwise is None or allwise.empty:
        out["w1w2"] = np.nan
        return out
    d = allwise.assign(benchmark_id=allwise["benchmark_id"].astype(str))
    d["_sep"] = pd.to_numeric(d.get("_sep_arcsec"), errors="coerce").fillna(np.inf)
    d = d.sort_values(["benchmark_id", "_sep"], kind="mergesort").drop_duplicates("benchmark_id")
    d["w1w2"] = pd.to_numeric(d["W1mag"], errors="coerce") - pd.to_numeric(d["W2mag"], errors="coerce")
    return out.merge(d[["benchmark_id", "w1w2"]], on="benchmark_id", how="left")


def is_highb(gal_b: pd.Series) -> pd.Series:
    """|b| >= ``score_m2.LOWB_DEG``: the rule of ``score_m2.strata`` (``lowb`` is ``|b| < 20``, ``highb`` is its complement, so a missing latitude counts as high)."""
    return ~(pd.to_numeric(gal_b, errors="coerce").abs() < SM.LOWB_DEG)


def build(manifest: pd.DataFrame, truth: pd.DataFrame, root: Path) -> pd.DataFrame:
    """One row per train object: truth class, Gaia G (``g_bin``), z, LS r with its bins, LS type, W1-W2 and the number of feature tables that hold the object."""
    gaia = pd.read_csv(root / "gaia_dr3_trd.csv.gz", usecols=["benchmark_id", "phot_g_mean_mag", "PQSO", "PGal", "PSS", "QSO", "pmra", "pmdec"], dtype={"benchmark_id": str}, low_memory=False)
    frame = SM.build_frame(manifest, truth, gaia)
    z = truth.assign(benchmark_id=truth["benchmark_id"].astype(str)).drop_duplicates("benchmark_id")[["benchmark_id", "z"]]
    frame = frame.merge(z, on="benchmark_id", how="left")
    ls = pd.read_csv(root / "desi_legacy_trd.csv.gz", usecols=lambda c: c in ("benchmark_id", "flux_r", "nobs_r", "type", "_sep_arcsec"), dtype={"benchmark_id": str}, low_memory=False)
    frame = frame.merge(ls_r(ls, frame["benchmark_id"]), on="benchmark_id", how="left")
    aw = pd.read_csv(root / "allwise_trd.csv.gz", usecols=lambda c: c in ("benchmark_id", "W1mag", "W2mag", "_sep_arcsec"), dtype={"benchmark_id": str}, low_memory=False)
    frame = frame.merge(w1_w2(aw, frame["benchmark_id"]), on="benchmark_id", how="left")
    ids = set(frame["benchmark_id"])
    held = {}
    for name in FEATURE_TABLES:
        col = pd.read_csv(root / f"{name}.csv.gz", usecols=["benchmark_id"], dtype={"benchmark_id": str})["benchmark_id"]
        held[name] = frame["benchmark_id"].isin(set(col) & ids)
    frame["n_surveys"] = pd.DataFrame(held).sum(axis=1).astype(int)
    for axis, (col, bins) in AXES.items():
        frame[axis] = bin_of(frame[col], bins)
    frame["g_none"] = frame["g_bin"] == "none"
    frame["highb"] = is_highb(frame["gal_b"])
    return frame


def scope_mask(frame: pd.DataFrame, scope: str) -> pd.Series:
    if scope == "all":
        return pd.Series(True, index=frame.index)
    if scope == "highb":
        return frame["highb"]
    if scope == "g_none":
        return frame["g_none"]
    if scope == "g_none_highb":
        return frame["g_none"] & frame["highb"]
    raise ValueError(f"unknown scope {scope!r}")


def counts_table(frame: pd.DataFrame) -> pd.DataFrame:
    """The number of objects per truth class, scope, axis and bin: no label is involved."""
    rows = []
    for scope in SCOPES:
        sm = scope_mask(frame, scope)
        for cls in CLASSES:
            cm = frame["truth_class"] == cls
            rows.append(dict(scope=scope, truth_class=cls, axis="all", bin="all", n=int((sm & cm).sum())))
            for axis in AXES:
                if axis.startswith("z") and cls != "QSO":
                    continue  # z is read for the spectroscopic quasars only
                for b in BIN_ORDER[axis]:
                    rows.append(dict(scope=scope, truth_class=cls, axis=axis, bin=b, n=int((sm & cm & (frame[axis] == b)).sum())))
    return pd.DataFrame(rows)


def r_none_reasons(frame: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for scope in SCOPES:
        sm = scope_mask(frame, scope)
        for cls in CLASSES:
            g = frame[sm & (frame["truth_class"] == cls)]
            for reason in R_REASONS:
                rows.append(dict(scope=scope, truth_class=cls, r_reason=reason, n=int((g["r_reason"] == reason).sum())))
    return pd.DataFrame(rows)


def rates_table(frame: pd.DataFrame, label: str, col: str, min_cell: int = SM.MIN_CELL) -> pd.DataFrame:
    """For every scope / truth class / axis / bin: n, the label counts, the share labelled QSO with its Clopper-Pearson interval -- or the counts only when n < ``min_cell``."""
    rows = []
    state = frame[col].fillna("UNKNOWN").astype(str).where(lambda s: s.isin(LABEL_STATES), "UNKNOWN")
    for scope in SCOPES:
        sm = scope_mask(frame, scope)
        for cls in CLASSES:
            cm = (frame["truth_class"] == cls) & sm
            cells = [("all", "all", cm)]
            for axis in AXES:
                if axis.startswith("z") and cls != "QSO":
                    continue
                for b in BIN_ORDER[axis]:
                    cells.append((axis, b, cm & (frame[axis] == b)))
            for axis, b, m in cells:
                n = int(m.sum())
                k = int((m & (state == "QSO")).sum())
                row = dict(label=label, scope=scope, truth_class=cls, axis=axis, bin=b, n=n, k=k, **{f"n_{s}": int((m & (state == s)).sum()) for s in LABEL_STATES})
                if n >= min_cell:
                    lo, hi = SM.clopper_pearson(k, n)
                    row.update(rate=k / n, ci_lo=lo, ci_hi=hi, status="ok")
                else:
                    row.update(rate=np.nan, ci_lo=np.nan, ci_hi=np.nan, status="not judgeable (n < %d)" % min_cell)
                rows.append(row)
    cols = ["label", "scope", "truth_class", "axis", "bin", "n", "k", *[f"n_{s}" for s in LABEL_STATES], "rate", "ci_lo", "ci_hi", "status"]
    return pd.DataFrame(rows)[cols]


def confusion_table(frame: pd.DataFrame, label: str, col: str) -> pd.DataFrame:
    state = frame[col].fillna("UNKNOWN").astype(str)
    rows = []
    for scope in SCOPES:
        sm = scope_mask(frame, scope)
        for cls in CLASSES:
            m = sm & (frame["truth_class"] == cls)
            rows.append(dict(label=label, scope=scope, truth_class=cls, n=int(m.sum()), **{f"n_{s}": int((m & (state == s)).sum()) for s in LABEL_STATES}))
    return pd.DataFrame(rows)


def missed_features(frame: pd.DataFrame, col: str) -> pd.DataFrame:
    """E4, descriptive: the quasars of the G-none cell (high |b| and all |b|) that we labelled QSO ("found") and the ones we did not ("missed"), by LS r bin, LS type, number of feature tables, abstention and W1-W2."""
    rows = []
    for scope in E4_SCOPES:
        q = frame[scope_mask(frame, scope) & (frame["truth_class"] == "QSO")].copy()
        q["group"] = np.where(q[col] == "QSO", "found", "missed")
        q["abstained"] = (q[col].fillna("UNKNOWN") == "UNKNOWN")
        for grp, g in q.groupby("group"):
            base = dict(scope=scope, group=grp, n=len(g))
            for feature, series in (("r_fine", g["r_fine"]), ("r_reason", g["r_reason"]), ("ls_type", g["ls_type"].replace("", "none")), ("n_surveys", g["n_surveys"].astype(str)), ("abstained", g["abstained"].astype(str)),
                                    ("our_label", g[col].fillna("UNKNOWN").astype(str)), ("z_fine", g["z_fine"])):
                for v, n in series.value_counts().sort_index().items():
                    rows.append(dict(**base, feature=feature, value=str(v), count=int(n), stat=""))
            w = g["w1w2"].dropna()
            rows.append(dict(**base, feature="w1w2", value="present", count=int(len(w)), stat=""))
            if len(w):
                for p in (10, 50, 90):
                    rows.append(dict(**base, feature="w1w2", value=f"p{p}", count=int(len(w)), stat=f"{np.percentile(w, p):.3f}"))
    return pd.DataFrame(rows)


def load_label(path: Path, frame: pd.DataFrame) -> tuple[pd.DataFrame, str]:
    """The fixed label table: its SHA-256 must be the one of ``our_label.sha256`` and its ids exactly the train ids."""
    sha = RI.sha256_file(path)
    side = path.with_name("our_label.sha256")
    if not side.exists():
        raise ValueError(f"{side} is missing: the label table cannot be checked against its recorded SHA-256")
    want = side.read_text().split()[0].strip().lower()
    if sha.lower() != want:
        raise ValueError(f"{path}: SHA-256 {sha} is not the recorded {want}")
    lab = pd.read_csv(path, dtype={"benchmark_id": str})
    if lab["benchmark_id"].duplicated().any() or set(lab["benchmark_id"]) != set(frame["benchmark_id"]):
        raise ValueError("the label table does not hold exactly the train ids")
    for col in LABELS.values():
        if col not in lab.columns:
            raise ValueError(f"the label table has no column {col}")
    return lab, sha


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--truth", type=Path, required=True)
    ap.add_argument("--manifest", type=Path, required=True)
    ap.add_argument("--catalog-root", type=Path, required=True)
    ap.add_argument("--label", type=Path, help="the fixed our_label.csv (not read with --counts-only)")
    ap.add_argument("--counts-only", action="store_true", help="the objects per truth class and bin; no label is opened")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    refuse_list_paths(a.truth, a.manifest, a.catalog_root, a.label, a.out)
    if not a.counts_only and a.label is None:
        ap.error("--label is required unless --counts-only")
    t0 = RI.start()
    a.out.mkdir(parents=True, exist_ok=True)
    manifest = pd.read_csv(a.manifest, dtype={"benchmark_id": str})
    truth = pd.read_csv(a.truth, usecols=["benchmark_id", "truth_class", "gal_b", "dec", "z"], dtype={"benchmark_id": str})
    frame = build(manifest, truth, a.catalog_root)
    info = dict(n_train=int(len(frame)), n_by_class=frame["truth_class"].value_counts().to_dict(), n_g_none_by_class=frame[frame["g_none"]]["truth_class"].value_counts().to_dict(),
                n_g_none_highb_by_class=frame[frame["g_none"] & frame["highb"]]["truth_class"].value_counts().to_dict(), n_highb_by_class=frame[frame["highb"]]["truth_class"].value_counts().to_dict(), min_cell=SM.MIN_CELL, counts_only=bool(a.counts_only))
    counts_table(frame).to_csv(a.out / "counts_truth_bins.csv", index=False)
    r_none_reasons(frame).to_csv(a.out / "counts_r_none_reasons.csv", index=False)
    inputs = [a.truth, a.manifest, a.catalog_root]
    if not a.counts_only:
        lab, sha = load_label(a.label, frame)
        info["label_sha256"] = sha
        joined = frame.merge(lab[["benchmark_id", *LABELS.values()]], on="benchmark_id", how="left", validate="one_to_one")
        for name, col in LABELS.items():
            rates_table(joined, name, col).to_csv(a.out / f"rates_{name}.csv", index=False)
            confusion_table(joined, name, col).to_csv(a.out / f"e4_confusion_{name}.csv", index=False)
            missed_features(joined, col).to_csv(a.out / f"e4_missed_features_{name}.csv", index=False)
        inputs.append(a.label)
    (a.out / "ourside_info.json").write_text(json.dumps(info, indent=1, sort_keys=True, default=str) + "\n")
    RI.write(a.out, inputs=inputs, t0=t0, note="our-side experiments before the M2 scoring (OURSIDE_SPEC_2026-12-08.md); " + ("counts only, no label opened" if a.counts_only else "label SHA-256 checked"))
    print(json.dumps(info, indent=1, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
