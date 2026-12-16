#!/usr/bin/env python3
"""One field, one code version: stored frames -> counters (PREREG sections 4-11).  Orchestrates ``recon_lib`` (runs) and ``recon_field`` (counting).

``FieldInputs`` holds the stored frames of a field (read by ``recon_io``); ``process_field`` returns ``(counters-by-kind, recorder rows, info)``.  The speed
path (``fast=True``) runs the evidence rows alone with the density reference table passed to the swapped density functions; ``fast=False`` runs the whole
stored table (used on the control fields to show that both give the same bits, and as the fallback).
"""
from __future__ import annotations

import dataclasses

import numpy as np
import pandas as pd

import recon_field as F
import recon_lib as L

CLASSES = L.CLASSES


@dataclasses.dataclass
class FieldInputs:
    """Stored frames of one field.  ``blind_rows``: rows of ``objects_blind`` (all columns; the evidence rows only in the speed path, every row otherwise);
    ``blind_light``: every row, ``F.LIGHT_COLS`` only; ``objects``: ``objects.csv.gz`` (all rows, all columns); ``ev_blind`` / ``ev_full``: evidence files
    (``object_id``, ``evidence_json``, ``p_*``, ``p_*_training_prior``) or None; ``qopt``: ``qso_options_blind`` or None."""

    blind_rows: pd.DataFrame
    blind_light: pd.DataFrame
    objects: pd.DataFrame | None
    ev_blind: pd.DataFrame | None
    ev_full: pd.DataFrame | None
    qopt: pd.DataFrame | None


REF_COLS = ("ra", "dec", "gaia_dr3__phot_g_mean_mag")


def ref_tables(blind_light: pd.DataFrame, qopt: pd.DataFrame | None) -> tuple:
    """Density reference tables: lower = the stored ``objects_blind`` rows; upper = those + the rows only in ``qso_options_blind`` (their G taken as
    finite; the position is theirs).  The original run's table lies between (its Gaia magnitudes are not stored for those rows).

    A column the stored table does not have reads as NaN, as the code under test reads it (``qso_options._col``): the field ``bngp_207m05`` of the real
    data has no ``gaia_dr3__*`` column at all (found in the values stage; ``test_ref_tables_*``).  Without a stored G column no row counts as a Gaia source,
    so the extra rows of the upper table get G = NaN too (not 0.0) and the upper table gives the lower table's density."""
    cols = list(REF_COLS)
    lo = blind_light.reindex(columns=cols).reset_index(drop=True)
    if qopt is None or "ra" not in qopt.columns:
        return lo, lo, 0
    extra = qopt[~qopt["object_id"].isin(set(blind_light["object_id"]))]
    g_extra = 0.0 if REF_COLS[2] in blind_light.columns else np.nan
    hi = pd.concat([lo, pd.DataFrame({"ra": extra["ra"].to_numpy(float), "dec": extra["dec"].to_numpy(float), REF_COLS[2]: g_extra})], ignore_index=True)
    return lo, hi, len(extra)


def take_rows(frame: pd.DataFrame, pos: np.ndarray) -> pd.DataFrame:
    """The table rows of the evidence rows (NaN rows where ``pos`` is -1)."""
    ok = pos >= 0
    out = frame.iloc[np.where(ok, pos, 0)].reset_index(drop=True)
    if not ok.all():
        out = out.astype(object).where(pd.Series(ok), np.nan)
        for c in out.columns:
            if c in L.OUT_KEEP and c not in ("object_id", "primary_class", "classification_status", "classification_basis", "best_candidate_class"):
                out[c] = pd.to_numeric(out[c], errors="coerce")
    return out


def by_id(series_or_frame: pd.DataFrame, key: str, ids) -> pd.DataFrame:
    """Rows of ``series_or_frame`` for ``ids`` (first row of a duplicated id; NaN where absent)."""
    f = series_or_frame.drop_duplicates(key).set_index(key)
    return f.reindex(pd.Index(ids))


def density_values(version: L.Version, table: pd.DataFrame, ref: pd.DataFrame) -> np.ndarray:
    """What the swapped density function of the first copy gives for ``table`` rows against the reference ``ref`` (diagnostic: bracket of section 9)."""
    with L.DensityInjection(version, ref) as di:
        _, mod, fname = version.copies()[0]
        return np.asarray(getattr(mod, fname)(table), float)


def run_arm(version, t: pd.DataFrame, arm, pos, paired, stored_PT, ref, workdir, *, o_r=None, recorder=None, expected_copies=None, fast=True,
            skip_density=()):
    """The two runs of one arm: ``real`` (own fusion) and ``stored`` (stored P injected); evidence rows of both."""
    ta = L.apply_arm(t, arm, o_r)
    P_tab = np.full((len(t), 3), np.nan)
    P_tab[pos[paired]] = stored_PT[paired]
    has = np.zeros(len(t), bool)
    has[pos[paired]] = True
    kw = dict(density_ref=ref if fast else None, expected_copies=expected_copies, skip_density=skip_density)
    real, i_real = L.run_stage5(version, ta, workdir, recorder=recorder, **kw)
    stor, i_stor = L.run_stage5(version, ta, workdir, stored_P=P_tab, has_P=has, recorder=recorder, **kw)
    for i in (i_real, i_stor):
        d = i.get("density")
        if d is not None and d["trees_outside"] > 0:
            raise L.ReconError(f"a density copy built its own k-d tree outside the swap ({d})")
    return take_rows(real, pos), take_rows(stor, pos), {"real": i_real, "stored": i_stor}


def kind_counters(version, *, base: pd.DataFrame, ev: pd.DataFrame, qopt, ref, ref_hi, arms, workdir, blind: bool, labels: pd.DataFrame, recorder,
                  expected_copies, fast, dump=None) -> tuple:
    """Counters of one evidence kind.  ``labels``: stored label columns of the table rows (blind: ``blind_light`` by id; full: the ``objects`` frame)."""
    t, pos, binfo = L.build_table(base, ev)
    paired = pos >= 0
    n = len(ev)
    stored_PT = ev[list(L.PT_COLS)].to_numpy(float)
    stored_P = ev[list(L.P_COLS)].to_numpy(float)
    ids = ev["object_id"].to_numpy(object)
    if blind:
        lab = by_id(labels, "object_id", ids)
        tgt = by_id(qopt, "object_id", ids)["base_class"] if qopt is not None else pd.Series([np.nan] * n)
        o_r_ev = by_id(qopt, "object_id", ids)["r"].to_numpy(float) if qopt is not None and "r" in qopt.columns else None
        o_r_tab = None
        if o_r_ev is not None:
            rmap = qopt.drop_duplicates("object_id").set_index("object_id")["r"]
            o_r_tab = rmap.reindex(t["object_id"]).to_numpy(float)
        target = tgt.to_numpy(object)
    else:
        lab = labels.reset_index(drop=True).iloc[np.where(paired, pos, 0)].reset_index(drop=True)
        o_r_ev, o_r_tab, target = None, None, None
    stored_primary = lab["primary_class"].to_numpy(object)
    stored_status = lab["classification_status"].to_numpy(object)
    stored_basis = lab["classification_basis"].to_numpy(object)
    parent = F.parent_flag(lab["parent_object_id"]) if "parent_object_id" in lab.columns else np.zeros(n, bool)
    cats = t["catalogs"].to_numpy(object)[np.where(paired, pos, 0)] if "catalogs" in t.columns else np.full(n, np.nan, object)
    xray = F.xray_flag(cats) & paired
    # r chains (the "닿음" axis)
    r_N = L.r_chain(version, t)
    r_S3 = L.r_chain(version, L.apply_arm(t, "S3"))
    touch = (~L.same_bits(r_N, r_S3))[np.where(paired, pos, 0)] & paired
    runs, infos = {}, {}
    for arm in arms:
        real, stor, inf = run_arm(version, t, arm, pos, paired, stored_PT, ref, workdir, o_r=o_r_tab if arm == "O" else None,
                                  recorder=recorder if arm == "N" else None, expected_copies=expected_copies, fast=fast)
        runs[arm] = {"real": real, "stored": stor}
        infos[arm] = inf
    if dump is not None and "N" in runs:  # D3: the code's own step-1 P of the evidence rows (NaN for a row without a partner), kept locally by the caller
        dump("blind" if blind else "full", F._P(runs["N"]["real"], L.PT_COLS))
    r_arms = {"N": r_N[np.where(paired, pos, 0)], "S3": r_S3[np.where(paired, pos, 0)]}
    acc = F.compare_kind(n=n, paired=paired, stored_PT=stored_PT, stored_P=stored_P, runs=runs, touch=touch, target=target, stored_primary=stored_primary,
                         stored_status=stored_status, stored_basis=stored_basis, parent=parent, xray=xray, o_r=o_r_ev, r_arms=r_arms if blind else None)
    # density bracket (section 9): rows whose density differs between the lower and the upper reference table; p_* agreement with the upper one
    if "N" in arms and ref_hi is not None and fast:
        tN = t
        d_lo = density_values(version, tN, ref)[np.where(paired, pos, 0)]
        d_hi = density_values(version, tN, ref_hi)[np.where(paired, pos, 0)]
        diff = ~L.same_bits(d_lo, d_hi) & paired
        acc.add("dens.rows_differ", diff.sum())
        both = diff & np.isfinite(d_lo) & np.isfinite(d_hi) & (d_lo != 0)
        if both.any():
            acc.max("dens.max_rel_diff", np.max(np.abs(d_hi[both] - d_lo[both]) / np.abs(d_lo[both])))
        _, stor_hi, _ = run_arm(version, t, "N", pos, paired, stored_PT, ref_hi, workdir, expected_copies=expected_copies, fast=True)
        s2_hi = F.rows_same3(F._P(stor_hi, L.P_COLS), stored_P) & paired
        acc.add("dens.s2_same_rows_upper_ref", s2_hi.sum())
    acc.add("binfo.n_dup_base_ids", binfo["n_dup_base_ids"])
    acc.add("binfo.n_dup_evidence_ids", binfo.get("n_dup_evidence_ids", 0))
    return acc, {"dropped_output_columns": binfo["dropped_output_columns"], "run_info": {a: infos[a] for a in infos}}


def process_field(version: L.Version, inp: FieldInputs, workdir, *, expected_copies=None, fast=True, arms_blind=("N", "S3", "S2", "O"),
                  arms_full=("N", "S3", "S2"), dump=None) -> dict:
    """Counters for the blind and the full-run evidence of one field + the stored-only cross tables + the columns that were read."""
    rec = L.Recorder()
    lo, hi, n_extra = ref_tables(inp.blind_light, inp.qopt)
    out = {"blind": F.Acc(), "full": F.Acc(), "cross": F.Acc(), "info": {"n_qopt_only_rows": n_extra}}
    absent = {f"ref.absent.{c}": int(c not in inp.blind_light.columns) for c in REF_COLS}  # 1 = the stored table has no such column (read as NaN)
    if inp.ev_blind is not None and len(inp.ev_blind):
        acc, info = kind_counters(version, base=inp.blind_rows, ev=inp.ev_blind, qopt=inp.qopt, ref=lo, ref_hi=hi, arms=arms_blind, workdir=workdir, blind=True,
                                  labels=inp.blind_light, recorder=rec, expected_copies=expected_copies, fast=fast, dump=dump)
        out["blind"], out["info"]["blind"] = acc, info
        out["blind"].add("d1.ev_not_in_objects_blind", (~inp.ev_blind["object_id"].isin(set(inp.blind_light["object_id"]))).sum())
        out["blind"].add("d1.ev_not_in_qso_options", (~inp.ev_blind["object_id"].isin(set(inp.qopt["object_id"]))).sum() if inp.qopt is not None else len(inp.ev_blind))
    if inp.ev_full is not None and len(inp.ev_full) and inp.objects is not None:
        acc, info = kind_counters(version, base=inp.objects, ev=inp.ev_full, qopt=inp.qopt, ref=lo, ref_hi=hi if fast else None, arms=arms_full, workdir=workdir, blind=False,
                                  labels=inp.objects, recorder=rec, expected_copies=expected_copies, fast=True, dump=dump)
        out["full"], out["info"]["full"] = acc, info
    for k, v in absent.items():
        out["blind"].add(k, v)
    ev_ids = inp.ev_blind["object_id"] if inp.ev_blind is not None else []
    out["cross"] = F.cross_tables(inp.blind_light, inp.qopt, ev_ids)
    out["recorder"] = rec.rows()
    return out


def control_compare(version: L.Version, inp_full_table: FieldInputs, workdir, *, expected_copies=None) -> F.Acc:
    """Speed path against full table path on the blind evidence rows (arm N, both runs): every output column bitwise.  ``inp_full_table.blind_rows`` must hold
    every row of ``objects_blind``.  Returns counters ``control.*`` (rows compared, rows that differ per column)."""
    acc = F.Acc()
    ev = inp_full_table.ev_blind
    lo, _, _ = ref_tables(inp_full_table.blind_light, inp_full_table.qopt)
    t, pos, _ = L.build_table(inp_full_table.blind_rows, ev)
    paired = pos >= 0
    stored_PT = ev[list(L.PT_COLS)].to_numpy(float)
    res = {}
    for name, fast in (("full", False), ("fast", True)):
        if fast:
            sub_t, sub_pos, _ = L.build_table(inp_full_table.blind_rows[inp_full_table.blind_rows["object_id"].isin(set(ev["object_id"]))], ev)
            real, stor, _ = run_arm(version, sub_t, "N", sub_pos, sub_pos >= 0, stored_PT, lo, workdir, expected_copies=expected_copies, fast=True)
        else:
            real, stor, _ = run_arm(version, t, "N", pos, paired, stored_PT, None, workdir, expected_copies=expected_copies, fast=False)
        res[name] = (real, stor)
    acc.add("control.n_rows", paired.sum())
    anydiff = np.zeros(len(ev), bool)
    for which, label in ((0, "real"), (1, "stored")):
        a, b = res["full"][which], res["fast"][which]
        for c in sorted(L.OUT_KEEP):
            if c not in a.columns or c not in b.columns:
                continue
            if a[c].dtype.kind == "f" or b[c].dtype.kind == "f":
                d = ~L.same_bits(pd.to_numeric(a[c], errors="coerce"), pd.to_numeric(b[c], errors="coerce"))
            else:
                d = ~L.same_str(a[c], b[c])
            d = d & paired
            acc.add(f"control.{label}.diff.{c}", d.sum())
            anydiff |= d
    acc.add("control.rows_any_diff", anydiff.sum())
    return acc
