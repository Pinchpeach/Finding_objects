#!/usr/bin/env python3
"""Post-hoc gate decomposition, step 2 (PREREG_POSTHOC_GATES_2026-12-11.md sections 4-9): from the captured stage-5 tables of the four arms, the final branch and the prior factors of the
objects of the cell sets, compared between the two arms of a pair, plus the counterfactual tables.  POST HOC: no number, verdict or threshold of C10 / C13 is changed; no sentence of the output
says why a label changed.

    python3 -B posthoc_decompose.py --arm-dir C10_D=S/C10_D --arm-dir C10_F1=S/C10_F1 --arm-dir C13_D=S/C13_D --arm-dir C13_U=S/C13_U \\
        --preprocess-dir WT/v2/Preprocess --truth T --manifest M --catalog-root R --out SCRATCH/decomposition

Reads, per arm folder (made by ``posthoc_regen.py``): ``regen_<arm>.json`` (must say ``label_equals_stored``), ``label/our_label.csv`` (its SHA-256 is compared again with the stored one here),
``captured/likelihood_fusion.csv.gz`` (the stage-5 table of the fusion run).  Train rows only: the ids of every table are compared with the train ids of the manifest, and the scope table
(``c10_score_arms.masks_of``, the one the C10 scorer uses) is built from the train rows.

Writes ``<out>/committed/*.csv|json`` (aggregates only; ``c13_eight.csv`` is the one table with ids, the eight C13 objects whose ids are already committed) and
``<out>/scratch_objects/*.csv`` (one row per object of the cell sets: never committed).
"""

from __future__ import annotations

import argparse
import gzip
import json
import os
import shutil
import subprocess
import sys
from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
BENCH = HERE.parents[1]
LOWLAT = HERE.parent
for _p in (HERE, LOWLAT, BENCH, LOWLAT / "c10_forced_wise"):
    sys.path.insert(0, str(_p))
import posthoc_regen as REGEN  # noqa: E402
import posthoc_replay as RP  # noqa: E402
import run_info as RI  # noqa: E402

STAGE5_BLOB = "5e88c250c0b03c2b24a95dba8b88c36354f28dbd"  # criteria document, table of blobs
C13_IDS = ("SKY007116", "SKY008122", "SKY008324", "SKY008437", "SKY008687", "SKY008825", "SKY003332", "SKY004989")  # the eight objects whose C13 fusion label changed (committed)
KNOWN_SIZES = {"S1": 67, "S1a": 26, "S1p": 47, "S2": 27, "S6": 2, "S5": 8}  # from the stored 11-column labels (criteria section 0 / 8); a difference is reported, not corrected
KNOWN_SIZES_PER_ARM = {"S3": {"C10_D": 4, "C10_F1": 4}, "S4": {"C10_D": 8, "C10_F1": 10}}
PAIRS = {"C10": ("C10_D", "C10_F1"), "C13": ("C13_D", "C13_U")}
SETS_OF_PAIR = {"C10": ("S1", "S1a", "S1p", "S2", "S6", "S3", "S4"), "C13": ("S5",)}
CF_VARIANTS = ("none", "F2_to_1", "F3_to_1", "F4_to_1", "F6_to_1", "F2_F3_F4_F6_to_1", "F9_to_1", "all_five_to_1")
NEAR_EQUAL = 1e-9  # relative; only to REPORT how many exact differences are float noise (the classification itself is exact)


# ---- one arm ---------------------------------------------------------------------------------------------------------------------------------------------------------------------
class ArmData:
    def __init__(self, name, df, prep, Q, decided, factors, bound, ok, labels, agreement):
        self.name, self.df, self.prep, self.Q, self.decided, self.factors, self.bound, self.ok, self.labels, self.agreement = name, df, prep, Q, decided, factors, bound, ok, labels, agreement
        self.ids = df["benchmark_id"].astype(str).to_numpy()
        self.pos = {i: k for k, i in enumerate(self.ids)}

    def rows(self, ids):
        return np.array([self.pos[i] for i in ids], dtype=int)


def gunzip(src: Path, dest: Path) -> Path:
    with gzip.open(src, "rb") as fi, open(dest, "wb") as fo:
        shutil.copyfileobj(fi, fo)
    return dest


def row_ok(decided: pd.DataFrame, actual: pd.DataFrame) -> np.ndarray:
    return (RP._eq_text(decided["label"], actual["primary_class"]) & RP._eq_text(decided["status"], actual["classification_status"]) & RP._eq_text(decided["basis"], actual["classification_basis"])
            & RP._eq_arrays(decided["confidence"], pd.to_numeric(actual["primary_confidence"], errors="coerce")) & RP._eq_arrays(decided["margin"], pd.to_numeric(actual["primary_margin"], errors="coerce")))


def check_arm_folder(name: str, folder: Path) -> dict:
    """The regeneration of this arm must have said that the label equals the stored one, and the label file is hashed again here."""
    rec = json.loads((folder / f"regen_{name}.json").read_text())
    expected = REGEN.ARMS[name]["expected"]
    got = REGEN.sha256_file(folder / "label" / "our_label.csv")
    if not rec.get("label_equals_stored") or got != expected or rec.get("status") != "complete":
        raise REGEN.RegenStopped(f"{name}: label SHA-256 {got} (expected {expected}), regen status {rec.get('status')!r}: the arm is not analysed")
    return {"arm": name, "expected": expected, "got": got, "equal": True, "regen_status": rec["status"], "commit": rec["commit"]}


def load_arm(name: str, folder: Path, P5, work: Path) -> tuple[ArmData, dict]:
    sha = check_arm_folder(name, folder)
    table = gunzip(folder / "captured" / REGEN.STAGE5_CAPTURE, work / f"{name}_stage5.csv")
    # float_precision="round_trip": the default pandas parser can differ from the written repr in the last digit (measured on a 400-row slice: P, Q, confidence off by 1 ulp in 40-60 % of
    # the rows), which would make an exact replay of stage 5 impossible; with the exact parser the replay equals stage 5 on every slice row.
    df = P5.TABLE_IO.read_table(table, float_precision="round_trip")
    prep = RP.prepare(df, P5)
    Q = RP.full_q(P5, prep)
    decided = RP.decide(P5, prep, Q)
    ok = row_ok(decided, df)
    agree = RP.agreement(prep, Q, decided, df)
    labels = pd.read_csv(folder / "label" / "our_label.csv", dtype={"benchmark_id": str}).set_index("benchmark_id")
    return ArmData(name, df, prep, Q, decided, RP.factor_table(prep, df), RP.effective_boundary(prep.P, Q, prep.classes), ok, labels, agree), sha


# ---- the cell sets ---------------------------------------------------------------------------------------------------------------------------------------------------------------
def blocked(lab: pd.DataFrame) -> pd.Series:
    return (lab["fusion_argmax_class"] == "QSO") & (lab["fusion_class"] != "QSO")


def cell_sets(masks: dict, frame: pd.DataFrame, labels: dict) -> tuple[dict, dict]:
    """The sets of criteria section 8, from the scope table and the (SHA-checked) labels.  Returns ``{name: id list}`` (S3 / S4 are per arm: ``{name: {arm: ids}}``)."""
    ids = frame["benchmark_id"].astype(str)
    truth = frame["truth_class"].to_numpy()
    P, main = masks["P"].to_numpy(bool), masks["main_cell"].to_numpy(bool)
    d, f = labels["C10_D"].reindex(ids), labels["C10_F1"].reindex(ids)
    bd, bf = blocked(d).to_numpy(bool), blocked(f).to_numpy(bool)
    s1 = P & bd
    out = {"S1": list(ids[s1]), "S1a": list(ids[s1 & (f["fusion_class"] == "QSO").to_numpy(bool)]), "S1p": list(ids[P & bf]),
           "S2": list(ids[P & (d["fusion_class"] != "QSO").to_numpy(bool) & (f["fusion_class"] == "QSO").to_numpy(bool)]),
           "S6": list(ids[P & (d["fusion_class"] == "QSO").to_numpy(bool) & (f["fusion_class"] != "QSO").to_numpy(bool)]), "S5": list(C13_IDS)}
    per_arm = {"S3": {"C10_D": list(ids[main & (truth == "STAR") & bd]), "C10_F1": list(ids[main & (truth == "STAR") & bf])},
               "S4": {"C10_D": list(ids[main & (truth == "GALAXY") & bd]), "C10_F1": list(ids[main & (truth == "GALAXY") & bf])}}
    return out, per_arm


def set_union_for_pair(name: str, sets: dict, per_arm: dict) -> list[str]:
    if name in sets:
        return sets[name]
    arms = per_arm[name]
    return sorted(set().union(*arms.values()))


def sets_of_arm(name: str, sets: dict, per_arm: dict) -> dict:
    """The sets in which arm ``name`` is looked at: the C13 arms in S5 only, the C10 arms in S1-S6 (S3 / S4: the arm's own blocked ids)."""
    if name.startswith("C13"):
        return {"S5": sets["S5"]}
    out = {k: sets[k] for k in SETS_OF_PAIR["C10"] if k in sets}
    out.update({k: per_arm[k][name] for k in per_arm})
    return out


NOTICE_CF = "# The rows of this table describe what the replay of stage 5 gives when an input is changed; it does not say why a label is what it is (the factors multiply and overlap; the changed input did not occur in any run). Post hoc."
NOTICE_POSTHOC = "# Post hoc: made after the C10 / C13 values were known; no number, verdict or threshold of those runs is changed."


def write_csv(df: pd.DataFrame, path: Path, notice: str | None = None) -> None:
    """One CSV; ``notice`` becomes the first line (``# ...``; read with ``pd.read_csv(..., comment='#')``)."""
    with open(path, "w", newline="") as fh:
        if notice:
            fh.write(notice.rstrip("\n") + "\n")
        df.to_csv(fh, index=False)


# ---- the comparison of two arms -------------------------------------------------------------------------------------------------------------------------------------------
def classify_pair(branch_x: str, branch_y: str, factors_x: dict, factors_y: dict) -> dict:
    """(iii) the branches differ / (i) same branch, at least one prior factor differs / (ii) same branch and same factors; exact equality, NaN equals NaN (criteria section 6)."""
    differing = [k for k in RP.FACTOR_NAMES if not RP.same(float(factors_x[k]), float(factors_y[k]))]
    near = [k for k in differing if np.isfinite(factors_x[k]) and np.isfinite(factors_y[k]) and abs(factors_x[k] - factors_y[k]) <= NEAR_EQUAL * max(abs(factors_x[k]), abs(factors_y[k]), 1e-300)]
    if branch_x != branch_y:
        cat = "iii"
    elif differing:
        cat = "i"
    else:
        cat = "ii"
    return {"category": cat, "branch_pair": f"{branch_x}->{branch_y}", "differing_factors": "+".join(differing), "float_noise_only": bool(differing) and len(near) == len(differing)}


def pair_rows(X: ArmData, Y: ArmData, ids: list[str], set_name: str) -> pd.DataFrame:
    rx, ry = X.rows(ids), Y.rows(ids)
    out = []
    for i, a, b in zip(ids, rx, ry):
        okx, oky = bool(X.ok[a]), bool(Y.ok[b])
        lx, ly = X.df["primary_class"].iloc[a], Y.df["primary_class"].iloc[b]
        row = {"set": set_name, "benchmark_id": i, "pair": f"{X.name}|{Y.name}", "label_x": lx, "label_y": ly, "same_label": bool(lx == ly), "replay_ok": okx and oky,
               "branch_x": X.decided["branch"].iloc[a], "branch_y": Y.decided["branch"].iloc[b]}
        if okx and oky:
            row.update(classify_pair(row["branch_x"], row["branch_y"], X.factors.iloc[a].to_dict(), Y.factors.iloc[b].to_dict()))
        else:
            row.update(category="replay_mismatch", branch_pair=f"{row['branch_x']}->{row['branch_y']}", differing_factors="", float_noise_only=False)
        for tag, arm, k in (("x", X, a), ("y", Y, b)):
            P, Q, bd = arm.prep.P[k], arm.Q[k], arm.bound.iloc[k]
            row.update({f"p_qso_{tag}": P[2], f"p_star_{tag}": P[0], f"p_galaxy_{tag}": P[1], f"p_qso_over_p_star_{tag}": P[2] / P[0] if P[0] else np.nan,
                        f"p_qso_over_p_galaxy_{tag}": P[2] / P[1] if P[1] else np.nan, f"b_star_{tag}": bd["b_star"], f"b_galaxy_{tag}": bd["b_galaxy"],
                        f"conf_{tag}": arm.decided["confidence"].iloc[k], f"margin_{tag}": arm.decided["margin"].iloc[k]})
            row.update({f"{n}_{tag}": arm.factors.iloc[k][n] for n in RP.FACTOR_NAMES})
        out.append(row)
    return pd.DataFrame(out)


def aggregate_pairs(rows: pd.DataFrame) -> dict:
    """``pair_classes`` ((iii)/(i)/(ii) x same/different final label), the branch-name pairs of (iii), the factor-name sets of (i)."""
    if rows.empty:
        return {k: pd.DataFrame() for k in ("pair_classes", "branch_pairs", "differing_factors")}
    rows = rows.assign(final_label=np.where(rows["same_label"], "same", "different"))
    pc = rows.groupby(["set", "pair", "category", "final_label"]).size().rename("n").reset_index()
    iii = rows[rows["category"] == "iii"].groupby(["set", "pair", "branch_pair", "final_label"]).size().rename("n").reset_index()
    i_ = rows[rows["category"] == "i"].groupby(["set", "pair", "differing_factors", "final_label", "float_noise_only"]).size().rename("n").reset_index()
    return {"pair_classes": pc, "branch_pairs": iii, "differing_factors": i_}


def boundary_table(rows: pd.DataFrame) -> pd.DataFrame:
    """Category (ii): count / min / max (no quantiles) of the ratios and the boundaries of each arm, by same / different final label."""
    ii = rows[rows["category"] == "ii"]
    if ii.empty:
        return pd.DataFrame()
    cols = [c for c in ii.columns if c.startswith(("p_qso_over", "b_star", "b_galaxy", "conf_", "margin_"))]
    g = ii.assign(final_label=np.where(ii["same_label"], "same", "different")).groupby(["set", "pair", "final_label"])
    return g[cols].agg(["count", "min", "max"]).pipe(lambda d: d.set_axis(["_".join(c) for c in d.columns], axis=1)).reset_index()


# ---- counterfactuals (descriptive; they do not say why a label changed) -----------------------------------------------------------------------------------------------
def variant_q(P5, arm: ArmData, idx: np.ndarray, variant: str) -> np.ndarray:
    n = len(idx)
    kw = {}
    if variant in ("F2_to_1", "F2_F3_F4_F6_to_1", "all_five_to_1"):
        kw["lat"] = np.ones(n)
    if variant in ("F3_to_1", "F2_F3_F4_F6_to_1", "all_five_to_1"):
        kw["qmag"] = np.ones(n)
    if variant in ("F4_to_1", "F2_F3_F4_F6_to_1", "all_five_to_1"):
        kw["wisecut"] = np.zeros(n, dtype=bool)
    if variant in ("F6_to_1", "F2_F3_F4_F6_to_1", "all_five_to_1"):
        kw["xray"] = np.zeros(n, dtype=bool)
    if variant in ("F9_to_1", "all_five_to_1"):
        kw["faint_prior"] = np.full((n, 2), np.nan)  # NaN rows are left unchanged by faint_split: the exact "no faint prior"
    return RP.with_factors(P5, arm.prep, idx, **kw)


def single_factor_rows(P5, arm: ArmData, ids: list[str], set_name: str) -> pd.DataFrame:
    idx = arm.rows(ids)
    out = []
    for v in CF_VARIANTS:
        d = RP.decide(P5, arm.prep, variant_q(P5, arm, idx, v), rows=idx)
        out.append(pd.DataFrame({"set": set_name, "arm": arm.name, "benchmark_id": ids, "variant": v, "label": d["label"].to_numpy(), "status": d["status"].to_numpy(), "branch": d["branch"].to_numpy(),
                                 "actual_label": arm.df["primary_class"].iloc[idx].to_numpy(), "actual_branch": arm.decided["branch"].iloc[idx].to_numpy(), "replay_ok": arm.ok[idx]}))
    return pd.concat(out, ignore_index=True)


def aggregate_single(rows: pd.DataFrame) -> pd.DataFrame:
    if rows.empty:
        return pd.DataFrame()
    r = rows.assign(final_qso=rows["label"] == "QSO", changes_label=rows["label"] != rows["actual_label"])
    g = r.groupby(["set", "arm", "actual_branch", "variant"]).agg(n=("benchmark_id", "size"), n_final_qso=("final_qso", "sum"), n_label_differs_from_actual=("changes_label", "sum"), n_replay_not_ok=("replay_ok", lambda s: int((~s).sum())))
    return g.reset_index()


def cross_rows(P5, X: ArmData, Y: ArmData, ids: list[str], set_name: str) -> pd.DataFrame:
    """X's P with Y's prior-factor VALUES (lat, qmag, the two vetoes, the two faint factors), X's own flags: the label it gives, against X's and Y's actual labels."""
    ix, iy = X.rows(ids), Y.rows(ids)
    Q = RP.with_factors(P5, X.prep, ix, lat=Y.prep.lat[iy], qmag=Y.prep.qmag[iy], wisecut=Y.prep.wisecut[iy], xray=Y.prep.xray[iy], faint_prior=Y.prep.faint_prior[iy])
    d = RP.decide(P5, X.prep, Q, rows=ix)
    lx, ly = X.df["primary_class"].iloc[ix].to_numpy(), Y.df["primary_class"].iloc[iy].to_numpy()
    return pd.DataFrame({"set": set_name, "direction": f"{X.name}_P_with_{Y.name}_factors", "benchmark_id": ids, "label": d["label"].to_numpy(), "branch": d["branch"].to_numpy(), "label_x": lx, "label_y": ly,
                         "replay_ok": X.ok[ix] & Y.ok[iy]})


CROSS_COLUMNS = ["set", "direction", "n", "n_label_differs_from_own_actual", "n_label_equals_other_arm_actual", "n_replay_not_ok"]


def aggregate_cross(rows: pd.DataFrame) -> pd.DataFrame:
    if rows.empty:  # no category (i) pair: the table has its header and no row (a file with no header cannot be read back)
        return pd.DataFrame(columns=CROSS_COLUMNS)
    r = rows.assign(differs_from_x=rows["label"] != rows["label_x"], equals_y=rows["label"] == rows["label_y"])
    return r.groupby(["set", "direction"]).agg(n=("benchmark_id", "size"), n_label_differs_from_own_actual=("differs_from_x", "sum"), n_label_equals_other_arm_actual=("equals_y", "sum"),
                                               n_replay_not_ok=("replay_ok", lambda s: int((~s).sum()))).reset_index()


def factor_activity(arms: dict) -> pd.DataFrame:
    """Per arm, over all captured rows: how many rows each prior factor differs from 1 (F4, F6: flag set) or has a value at all.  Added after the values were opened (report section 'changes after the values were opened')."""
    out = []
    for name, arm in arms.items():
        f = arm.factors
        out.append({"arm": name, "rows": len(f), "F2_position_not_1": int((f["F2_position"] != 1.0).sum()), "F2_gaia_density_given": int(f["F2_gaia_density"].notna().sum()),
                    "F3_qmag_nan": int(f["F3_qmag"].isna().sum()), "F3_qmag_below_1": int((f["F3_qmag"] < 1.0).sum()), "F3_qmag_min": float(f["F3_qmag"].min()), "F3_qmag_max": float(f["F3_qmag"].max()),
                    "F4_flag_rows": int((f["F4_wisecut"] > 0).sum()), "F6_flag_rows": int((f["F6_xray"] > 0).sum()),
                    "F9_faint_star_given": int(f["F9_faint_star"].notna().sum()), "F9_faint_galaxy_given": int(f["F9_faint_galaxy"].notna().sum())})
    return pd.DataFrame(out)


def branch_counts_all_rows(arms: dict) -> pd.DataFrame:
    """Every captured (train) row of each arm: replayed final branch x final class, with the rows the replay did not reproduce; branch names the replay can give but that no row took are listed with n = 0
    (so a reader sees which branches of the stage-5 loop the data exercised).  Added after the values were opened."""
    names = [RP.BRANCH_HOST, RP.BRANCH_MEMBER, RP.BRANCH_NIR, RP.BRANCH_BGS, RP.BRANCH_SPARSE, RP.BRANCH_NO_EVIDENCE, RP.BRANCH_MOVING, RP.BRANCH_CONFLICT, RP.BRANCH_EVIDENCE]
    out = []
    for name, arm in arms.items():
        t = pd.DataFrame({"branch": arm.decided["branch"].to_numpy(), "final_class": arm.df["primary_class"].to_numpy(), "replay_ok": arm.ok})
        g = t.groupby(["branch", "final_class"]).agg(n=("replay_ok", "size"), n_replay_not_ok=("replay_ok", lambda s: int((~s).sum()))).reset_index()
        seen = set(g["branch"])
        missing = [b for b in names if b not in seen] + ([RP.BRANCH_ABSTAIN] if not any(b.startswith(RP.BRANCH_ABSTAIN) for b in seen) else [])
        g = pd.concat([g, pd.DataFrame([{"branch": b, "final_class": "", "n": 0, "n_replay_not_ok": 0} for b in missing])], ignore_index=True)
        g.insert(0, "arm", name)
        out.append(g)
    return pd.concat(out, ignore_index=True)


# ---- driver ----------------------------------------------------------------------------------------------------------------------------------------------------------------------
def blob_of(path: Path) -> str:
    return subprocess.run(["git", "hash-object", str(path)], capture_output=True, text=True, check=True).stdout.strip()


def build_scopes(truth: Path, manifest: Path, root: Path):
    import c10_score_arms as S  # noqa: E402

    tf = pd.read_csv(truth, dtype={"benchmark_id": str})
    mf = pd.read_csv(manifest, dtype={"benchmark_id": str})
    frame = S.O.build(mf, tf[["benchmark_id", "truth_class", "gal_b", "dec", "z"]], root)
    frame["ls_type_nearest"] = S.C.ls_type_label(frame["ls_type"])
    masks, pop = S.masks_of(frame)
    train = set(mf.loc[mf["split"].astype(str).eq("train"), "benchmark_id"])
    return frame, masks, pop, train


def run(a) -> dict:
    out = Path(a.out)
    (out / "committed").mkdir(parents=True, exist_ok=True)
    (out / "scratch_objects").mkdir(parents=True, exist_ok=True)
    work = out / "work"
    work.mkdir(exist_ok=True)
    bad = sorted(k for k in os.environ if k.startswith("V2_"))
    if bad:
        raise REGEN.RegenStopped(f"V2_* variables in the environment {bad}: start with `env -i`")
    if blob_of(Path(a.preprocess_dir) / "05_likelihood_vectors.py") != STAGE5_BLOB:
        raise REGEN.RegenStopped("05_likelihood_vectors.py is not the blob of the criteria document")
    P5 = RP.load_stage5(a.preprocess_dir)
    folders = dict(x.split("=", 1) for x in a.arm_dir)
    arms, shas = {}, []
    for name in REGEN.ARMS:
        arms[name], sha = load_arm(name, Path(folders[name]), P5, work)
        shas.append(sha)
    frame, masks, pop, train = build_scopes(a.truth, a.manifest, a.catalog_root)
    ids_frame = set(frame["benchmark_id"].astype(str))
    for name, arm in arms.items():
        if set(arm.ids) != ids_frame or not ids_frame <= train:
            raise REGEN.RegenStopped(f"{name}: the captured ids are not the train ids of the scope table (a test row or a missing row): stopped")
    labels = {n: arm.labels for n, arm in arms.items()}
    sets, per_arm = cell_sets(masks, frame, labels)
    committed = out / "committed"
    # sizes
    sizes = [{"set": k, "arm": "", "n": len(v), "known_from_stored_labels": KNOWN_SIZES.get(k), "equal_to_known": (len(v) == KNOWN_SIZES[k]) if k in KNOWN_SIZES else ""} for k, v in sets.items()]
    for k, d in per_arm.items():
        sizes += [{"set": k, "arm": arm, "n": len(v), "known_from_stored_labels": KNOWN_SIZES_PER_ARM[k][arm], "equal_to_known": len(v) == KNOWN_SIZES_PER_ARM[k][arm]} for arm, v in d.items()]
    write_csv(pd.DataFrame(sizes), committed / "set_sizes.csv", NOTICE_POSTHOC)
    (committed / "sha_check.json").write_text(json.dumps(shas, indent=1) + "\n")
    write_csv(pd.DataFrame([{"arm": n, **arm.agreement} for n, arm in arms.items()]), committed / "replay_agreement.csv", NOTICE_POSTHOC)
    write_csv(factor_activity(arms), committed / "factor_activity.csv", NOTICE_POSTHOC)
    write_csv(branch_counts_all_rows(arms), committed / "branch_counts_all_rows.csv", NOTICE_POSTHOC)
    # branch counts: the sets of the arm's own pair (C10 arms: S1 ... S4, C13 arms: S5), final branch x final class
    bc = []
    for arm_name, arm in arms.items():
        for k, ids in sets_of_arm(arm_name, sets, per_arm).items():
            idx = arm.rows(ids)
            t = pd.DataFrame({"branch": arm.decided["branch"].iloc[idx].to_numpy(), "final_class": arm.df["primary_class"].iloc[idx].to_numpy(), "replay_ok": arm.ok[idx]})
            for (b_, c_, ok), n in t.groupby(["branch", "final_class", "replay_ok"]).size().items():
                bc.append({"set": k, "arm": arm_name, "branch": b_ if ok else "replay_mismatch", "final_class": c_, "n": int(n)})
    write_csv(pd.DataFrame(bc).groupby(["set", "arm", "branch", "final_class"], as_index=False)["n"].sum(), committed / "branch_counts.csv", NOTICE_POSTHOC)
    # pair comparisons
    all_rows, singles, crosses = [], [], []
    for fam, (xn, yn) in PAIRS.items():
        X, Y = arms[xn], arms[yn]
        for k in SETS_OF_PAIR[fam]:
            ids = set_union_for_pair(k, sets, per_arm)
            if ids:
                all_rows.append(pair_rows(X, Y, ids, k))
    rows = pd.concat(all_rows, ignore_index=True)
    rows.to_csv(out / "scratch_objects" / "pair_rows.csv", index=False)
    agg = aggregate_pairs(rows.drop(columns=[c for c in rows.columns if c.startswith(("p_", "b_", "conf_", "margin_", "F"))], errors="ignore"))
    for name, df in agg.items():
        write_csv(df, committed / f"{name}.csv", NOTICE_POSTHOC)
    write_csv(boundary_table(rows), committed / "boundary_ii.csv", NOTICE_POSTHOC)
    # counterfactuals: (a) single factor on the blocked sets of each arm, (b) the other arm's factor values on category (i)
    for k, arm_name in (("S1", "C10_D"), ("S1p", "C10_F1")):  # the blocked set of each arm (S1: D's, S1': F1's own)
        singles.append(single_factor_rows(P5, arms[arm_name], sets[k], k))
    for k in ("S3", "S4"):
        for arm_name, ids in per_arm[k].items():
            if ids:
                singles.append(single_factor_rows(P5, arms[arm_name], ids, k))
    single = pd.concat(singles, ignore_index=True)
    single.to_csv(out / "scratch_objects" / "counterfactual_single_rows.csv", index=False)
    write_csv(aggregate_single(single), committed / "counterfactual_single.csv", NOTICE_CF)
    for fam, (xn, yn) in PAIRS.items():
        for k in SETS_OF_PAIR[fam]:
            sub = rows[(rows["set"] == k) & (rows["category"] == "i") & (rows["pair"] == f"{xn}|{yn}")]
            ids = list(sub["benchmark_id"])
            if ids:
                crosses.append(cross_rows(P5, arms[xn], arms[yn], ids, k))
                crosses.append(cross_rows(P5, arms[yn], arms[xn], ids, k))
    cross = pd.concat(crosses, ignore_index=True) if crosses else pd.DataFrame()
    cross.to_csv(out / "scratch_objects" / "counterfactual_cross_rows.csv", index=False)
    write_csv(aggregate_cross(cross), committed / "counterfactual_cross.csv", NOTICE_CF)
    # the eight C13 objects (the one committed table with ids: they are committed already), per object and arm
    eight_out = []
    truth_of = frame.set_index("benchmark_id")["truth_class"]
    for _, r in rows[rows["set"] == "S5"].iterrows():
        for tag, arm_name in (("x", "C13_D"), ("y", "C13_U")):
            arm = arms[arm_name]
            rec = {"benchmark_id": r["benchmark_id"], "arm": arm_name, "truth_class": truth_of[r["benchmark_id"]], "label": r[f"label_{tag}"], "category": r["category"], "same_label": r["same_label"],
                   "branch_pair": r["branch_pair"], "differing_factors": r["differing_factors"], "replay_ok": r["replay_ok"]}
            rec.update({k[: -len(tag) - 1]: r[k] for k in r.index if k.endswith(f"_{tag}") and not k.startswith("label_")})
            q = arm.Q[arm.pos[r["benchmark_id"]]]
            rec.update({"Q_star": q[0], "Q_galaxy": q[1], "Q_qso": q[2]})
            eight_out.append(rec)
    write_csv(pd.DataFrame(eight_out), committed / "c13_eight.csv", NOTICE_POSTHOC)
    shutil.rmtree(work, ignore_errors=True)
    return {"sets": {k: len(v) for k, v in sets.items()}, "agreement": {n: arm.agreement["decision_replay_exact"] for n, arm in arms.items()}}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--arm-dir", action="append", required=True, metavar="ARM=DIR")
    ap.add_argument("--preprocess-dir", type=Path, required=True)
    ap.add_argument("--truth", type=Path, required=True)
    ap.add_argument("--manifest", type=Path, required=True)
    ap.add_argument("--catalog-root", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    t0 = RI.start()
    info = run(a)
    RI.write_args(a, ("truth", "manifest", "catalog_root"), t0=t0, note="posthoc_decompose: final branch and prior factors of the cell sets, post hoc; no label, number or threshold is changed", extra=info)
    print(json.dumps(info, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
