#!/usr/bin/env python3
"""N1 chance-match measurement, offline.  Definition: ``PREREG_DRAFT_N1_CHANCE_MATCH_2026-12-17.md`` (research-direction branch, 9th edition: file blob ``d2a3fa97``, branch commit ``849d7e2``); how it is read: ``OPERATIONAL_DEFINITIONS_N1_CHANCE.md``.

    unshare -n python n1_chance_match.py run --set rless_third --raw-root DIR --regions regions_third.csv --out OUT --scratch SCR [--jobs 4]
    python n1_chance_match.py report --set rless_third --out OUT [--earlier-cones results/rless_third/cones.csv]

What ``run`` does for every cone of the set (one worker process per cone; the checkout's pipeline code is not changed):
  1. the real run: ``pipeline.py --raw-dir`` (stages 1-7, once) from the stored raw folder; its stage-1 table gives A_real, M and M_out (edge rule applied afterwards, by ``n1_chance_lib``) and its final
     table the per-object baseline table (primary class, LS r present, anchor, M_out flag);
  2. five shifted runs of STAGE 1 ONLY (5th edition: S and A are both read from ``source_association.csv``): the raw folder copied with the AllWISE rows moved by 1' along N / S / E / W and the
     2MASS PSC rows by 1' the opposite way, and once 2' (AllWISE north / 2MASS south); optical and Gaia files are links to the originals;
  3. only small tables are kept (``anchors.csv.gz``, ``pairs.csv.gz``, ``cones.csv``, ``objects_baseline.csv.gz``); the per-cone work folder is deleted.
``report`` reads those tables and writes the counts, the f's with the cone bootstrap, the quantiles and the baseline tables (``n1_chance_lib``: pure functions).

Offline proof: ``run`` REFUSES to start unless the network namespace has no interface but ``lo`` (``unshare -n``), every child is started with ``V2_HTTP_CAP=1`` and ``V2_HTTP_CAP_FILE`` (the request
counter of ``Get_data/throttle.py`` installed, ``_child_pipeline.py`` / ``_child_stage1.py``), and the records are summed into ``offline_proof.json`` (``sent`` == 0, one record per run).
"""

from __future__ import annotations

import argparse
import concurrent.futures as cf
import hashlib
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
BENCH = HERE.parent
V2 = BENCH.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(BENCH))
import n1_chance_lib as C  # noqa: E402
import n1n3_lib as L  # noqa: E402
import n1n3_measure as M  # noqa: E402
import run_info as RI  # noqa: E402

CHILD_STAGE1 = HERE / "_child_stage1.py"
SET_ARMS = {"rless_third": (("arm A", "tA_"), ("arm B", "tB_")), "lowlat_cal": (("all cones", ""),)}  # name prefixes of the arms (the two sets are reported apart and never pooled)
# lowlat_cal is also reported for its cones that have Legacy Surveys rows and for those that have none (152 of its 169 LS tables are empty; request of the research-direction and evaluation sessions
# 2026-12-17, before any value): (arm name, the value ``has_ls_rows`` must have).  The arms above and these are reported apart; a cone is in "all cones" and in one of these.
SET_SPLITS = {"lowlat_cal": (("cones with LS rows", True), ("cones without LS rows", False))}
PAIR_KEEP = ["cone", "run", "object_id", "catalog", "anchor", "has_gaia", "normalized_separation", "match_separation_arcsec", "out", "ls_type", "opt_catalog", "type_group", "r_stratum"]
SCOPES = (
    [("all", {})]
    + [(f"anchor={a}", {"anchor": a}) for a in C.ANCHORS]
    + [(f"type_group={g}", {"type_group": g}) for g in (C.PSF_GROUP, C.EXT_GROUP, C.OTHER_GROUP, C.NOT_LS)]
    + [(f"r_stratum={r}", {"r_stratum": r}) for r in (C.R_BRIGHT, C.R_FAINT, C.R_NONE, C.NOT_LS)]
    + [(f"opt_catalog={o}", {"opt_catalog": o}) for o in ("LS", "SDSS", "PS1")]
)
ALL_RUNS = ("real",) + tuple(C.RUNS)


# ---- one stage-1 run ------------------------------------------------------------------------------------------------------------------------------------------------------------------------
def run_stage1(v2_root: Path, raw_dir: Path, work: Path, cap_file: Path) -> float:
    """Stage 1 alone on ``raw_dir``, offline; one new ``{cap: 1, sent: 0}`` record in ``cap_file`` or the tool stops (the absence of a record is not a proof)."""
    n_before = len(M.read_cap_lines(cap_file))
    work.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    r = subprocess.run([sys.executable, str(CHILD_STAGE1), str(v2_root), str(raw_dir), str(work / "source_association.csv")], env=M.clean_env(cap_file), capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(f"stage 1 failed ({work}): exit {r.returncode}\n{r.stderr[-1500:]}")
    lines = M.read_cap_lines(cap_file)
    if len(lines) != n_before + 1:
        raise M.RunStopped(f"the stage-1 run {work} left {len(lines) - n_before} request-cap records (expected 1): the request-0 proof is missing")
    rec = lines[-1]
    if rec.get("cap") != 1 or rec.get("sent") != 0 or rec.get("stopped"):
        raise M.RunStopped(f"the stage-1 run {work} reports cap={rec.get('cap')} sent={rec.get('sent')} stopped={rec.get('stopped')}: not an offline run")
    return time.time() - t0


def arm_cones(set_name: str, cones: pd.DataFrame) -> list:
    """``[(arm, sorted cone names)]`` of a set: the arms by name prefix, then the LS-row split of the sets that have one (needs the ``has_ls_rows`` column of ``cones.csv``)."""
    out = [(arm, sorted(c for c in cones.cone if c.startswith(prefix))) for arm, prefix in SET_ARMS[set_name]]
    for arm, flag in SET_SPLITS.get(set_name, ()):
        if "has_ls_rows" not in cones.columns:
            raise ValueError(f"the cone table has no has_ls_rows column; the LS-row split of {set_name} cannot be made")
        out.append((arm, sorted(cones.cone[cones.has_ls_rows.astype(bool) == flag])))
    return out


def arm_of(set_name: str, cone: str) -> str:
    for arm, prefix in SET_ARMS[set_name]:
        if cone.startswith(prefix):
            return arm
    raise ValueError(f"cone {cone!r} belongs to no arm of set {set_name!r}")


# ---- one cone ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
def measure_cone(job: dict) -> dict:
    """``job``: set, name, ra, dec, radius (arcmin), raw (cone folder), scratch, v2.  Returns the small tables of the cone."""
    name, v2_root, scratch = job["name"], Path(job["v2"]), Path(job["scratch"]) / job["name"]
    shutil.rmtree(scratch, ignore_errors=True)
    scratch.mkdir(parents=True)
    cap = scratch / "cap.jsonl"
    raw_dir = M.find_raw_dir(Path(job["raw"]))
    sj = json.loads((raw_dir / "search.json").read_text(encoding="utf-8"))
    if abs(float(sj["ra"]) - job["ra"]) > 1e-6 or abs(float(sj["dec"]) - job["dec"]) > 1e-6 or abs(float(sj["radius_arcmin"]) - job["radius"]) > 1e-9:
        raise M.RunStopped(f"{name}: the cone list and search.json disagree ({job['ra']}, {job['dec']}, {job['radius']} vs {sj})")
    ls = C.read_ls_info(raw_dir)
    thr = M.thresholds_from(v2_root)
    ra0, dec0, rad = job["ra"], job["dec"], job["radius"]
    anchors_out, pairs_out, times = [], [], {}

    def count(run: str, assoc: pd.DataFrame) -> None:
        anchors = C.anchor_frame(assoc, ra0, dec0, rad)
        pairs = C.pair_frame(assoc, thr, ls)
        anchors_out.append(C.per_anchor(anchors, pairs).assign(run=run, cone=name))
        pairs_out.append(pairs.assign(run=run, cone=name)[[c for c in PAIR_KEEP if c in pairs.columns.union(["run", "cone"])]])

    # the real run (stages 1-7)
    wb = scratch / "B"
    times["real_pipeline"] = M.run_pipeline(v2_root, raw_dir, ra0, dec0, rad, wb, cap)
    assoc = M.read_assoc(wb)
    fin = M.read_final_str(wb)
    top = M.objects_view(fin)
    groups = L.groups_table(assoc)
    m_all = L.m_rows(assoc, thr, groups)
    n1 = L.n1_counts(top, groups, m_all)
    count("real", assoc)
    o = top[["object_id", "primary_class", "std_mag__ls_r", "desi_legacy_surveys_dr10__type"]].merge(groups[["object_id", "anchor"]], on="object_id", how="left")
    m_out_ids = set(m_all[m_all.out].object_id)
    o = pd.DataFrame(dict(cone=name, object_id=o.object_id, primary_class=o.primary_class, ls_r_missing=o.std_mag__ls_r.isna(), ls_type=o.desi_legacy_surveys_dr10__type, anchor=o.anchor,
                          in_ga=o.anchor.isin(L.ANCHOR_CATALOGS), has_m_out=o.object_id.isin(m_out_ids)))  # fmt: skip
    # the shifted runs (stage 1 only)
    shift_info = {}
    for run, (arcmin, pa_aw, pa_tm) in C.RUNS.items():
        rawc = scratch / run / "raw"
        shift_info[run] = C.shift_raw_folder(raw_dir, rawc, arcmin, pa_aw, pa_tm)
        times[run] = run_stage1(v2_root, rawc, scratch / run, cap)
        count(run, M.read_assoc(scratch / run))
        shutil.rmtree(scratch / run)
    caps = M.read_cap_lines(cap)
    shutil.rmtree(scratch, ignore_errors=True)
    cone_row = dict(cone=name, arm=arm_of(job["set"], name), ra=ra0, dec=dec0, radius_arcmin=rad, n_ls_rows=int(len(ls)), has_ls_rows=bool(len(ls) > 0), **n1, **{f"seconds_{k}": v for k, v in times.items()},
                    **{f"n_moved_allwise_{k}": v["n_moved"][C.AW] for k, v in shift_info.items()}, **{f"n_moved_2mass_{k}": v["n_moved"][C.TM] for k, v in shift_info.items()},
                    **{f"n_unmoved_{k}": v["n_unmoved"] for k, v in shift_info.items()})  # fmt: skip
    return dict(cone=cone_row, anchors=pd.concat(anchors_out, ignore_index=True), pairs=pd.concat(pairs_out, ignore_index=True), objects=o, caps=caps)


def cmd_run(a) -> int:
    M.require_isolated_network()
    t0 = RI.start()
    regions = M.load_regions(a.regions, a.radius)
    if a.only:
        regions = regions[regions.name.isin(a.only)]
    scratch = Path(a.scratch)
    scratch.mkdir(parents=True, exist_ok=True)
    jobs = [dict(set=a.set, name=r["name"], ra=float(r["ra"]), dec=float(r["dec"]), radius=float(r["r"]), raw=str(Path(a.raw_root) / r["name"]), scratch=str(scratch / "cones"), v2=str(V2)) for _, r in regions.iterrows()]
    if not jobs:
        raise M.RunStopped(f"no cone to measure ({'--only matched none of the cones of ' if a.only else 'the cone list is empty: '}{a.regions})")
    results = []
    with cf.ProcessPoolExecutor(max_workers=a.jobs) as pool:
        futs = {pool.submit(measure_cone, j): j["name"] for j in jobs}
        for i, fut in enumerate(cf.as_completed(futs), 1):
            results.append(fut.result())
            if i % 10 == 0 or i == len(futs):
                print(f"[{time.strftime('%H:%M:%S')}] {i}/{len(futs)} cones", flush=True)
    results.sort(key=lambda r: r["cone"]["cone"])
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    pd.DataFrame([r["cone"] for r in results]).to_csv(out / "cones.csv", index=False)
    pd.concat([r["anchors"] for r in results], ignore_index=True).to_csv(out / "anchors.csv.gz", index=False)
    pd.concat([r["pairs"] for r in results], ignore_index=True).to_csv(out / "pairs.csv.gz", index=False)
    pd.concat([r["objects"] for r in results], ignore_index=True).to_csv(out / "objects_baseline.csv.gz", index=False)
    caps = [c for r in results for c in r["caps"]]
    n_runs_expected = len(results) * (1 + len(C.RUNS))
    proof = dict(n_cap_records=len(caps), n_runs_expected=n_runs_expected, cap_values=sorted({c.get("cap") for c in caps}), sent_total=int(sum(c.get("sent", 0) for c in caps)), any_stopped=any(c.get("stopped") for c in caps),
                 network_interfaces=M.require_isolated_network())  # fmt: skip
    (out / "offline_proof.json").write_text(L.dumps(proof), encoding="utf-8")
    sel = M.selection_line(a.set, regions, a.selection)
    (out / "selection_header.txt").write_text(sel + "\n", encoding="utf-8")
    RI.write(out, inputs=[a.regions] + ([a.raw_tar] if a.raw_tar else []), t0=t0, note=f"N1 chance match, set {a.set}: real run (stages 1-7) + 5 shifted stage-1 runs per cone, offline",
             env={"V2_HTTP_CAP": "1", "PYTHONHASHSEED": "0"}, replace_env=True,
             extra=dict(tool_sha256={f: hashlib.sha256((HERE / f).read_bytes()).hexdigest() for f in ("n1_chance_lib.py", "n1_chance_match.py", "_child_stage1.py")}, n_cones=len(results), sent_total=proof["sent_total"]))  # fmt: skip
    print("offline proof:", json.dumps({k: v for k, v in proof.items() if k != "network_interfaces"}), flush=True)
    return 0 if proof["sent_total"] == 0 and proof["n_cap_records"] == n_runs_expected else 1


# ---- the report ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
def edge_pairs(anchors: pd.DataFrame, pairs: pd.DataFrame) -> pd.DataFrame:
    keys = anchors[anchors.in_edge.astype(bool)][["cone", "run", "object_id"]]
    return pairs.merge(keys, on=["cone", "run", "object_id"], how="inner")


def run_vec(table: pd.DataFrame, cones: list) -> np.ndarray:
    return table.reindex(cones).fillna(0)[list(C.ALL_COLS)].to_numpy(dtype=float)


def build_report(anchors: pd.DataFrame, pairs: pd.DataFrame, cones: pd.DataFrame, objects: pd.DataFrame, set_name: str, n_boot: int = 2000) -> dict:
    """The tables of the report as DataFrames (a pure function of the stored small tables; the tests call it on synthetic ones)."""
    counts_rows, summary_rows, quant_rows, edge_rows = [], [], [], []
    arms = arm_cones(set_name, cones)
    lat_rows = []
    for arm, names in arms:
        if not names:  # an arm without cones (a smoke run on one cone): nothing to report for it
            continue
        c_arm = cones[cones.cone.isin(names)]
        lat_rows.append(dict(arm=arm, n_cones=len(names), **{f"abs_b_deg_{k}": v for k, v in C.quantiles(np.abs(C.galactic_latitude(c_arm.ra, c_arm.dec))).items()}))
        a_arm, p_arm = anchors[anchors.cone.isin(names)], pairs[pairs.cone.isin(names)]
        for run in ALL_RUNS:
            ar = a_arm[a_arm.run == run]
            edge_rows.append(dict(arm=arm, run=run, n_cones=len(names), n_anchors_all=int(len(ar)), n_anchors_in_edge=int(ar.in_edge.sum())))
        for scope_name, scope in SCOPES:
            tabs = {run: C.cell_table(a_arm[a_arm.run == run], p_arm[p_arm.run == run], scope) for run in ALL_RUNS}
            tabs_sens = {run: C.cell_table(a_arm[a_arm.run == run], p_arm[p_arm.run == run], scope, drop_psf_in_anchors=True) for run in ALL_RUNS if run != "real"}
            tot = {run: {c: int(t[c].sum()) for c in C.ALL_COLS} for run, t in tabs.items()}
            for run in ALL_RUNS:
                counts_rows.append(dict(arm=arm, scope=scope_name, run=run, **tot[run]))
            real = tot["real"]
            fs = {run: C.f_values(tot[run], real) for run in C.RUNS}
            main = [fs[r] for r in C.MAIN_RUNS]
            sens = {run: C.f_values({c: int(t[c].sum()) for c in C.ALL_COLS}, real) for run, t in tabs_sens.items()}
            ci = C.bootstrap_ci(run_vec(tabs["real"], names), [run_vec(tabs[r], names) for r in C.MAIN_RUNS], n_boot=n_boot)
            row = dict(arm=arm, scope=scope_name, n_cones=len(names), A_real=real["A"], M_in=real["S_in"], M_out=real["S_out"], A_with_out_real=real["A_with_out"],
                       **{f"A_free_{c}_real": real[f"A_free_{c}"] for c in C.OPT_CATALOGS})  # fmt: skip
            for k in C.ESTIMATORS:
                vals = [m[k] for m in main]
                row.update({f"{k}_mean": float(np.nanmean(vals)) if np.isfinite(vals).any() else float("nan"), f"{k}_min": float(np.nanmin(vals)) if np.isfinite(vals).any() else float("nan"),
                            f"{k}_max": float(np.nanmax(vals)) if np.isfinite(vals).any() else float("nan"), f"{k}_ci_lo": ci[k]["lo"], f"{k}_ci_hi": ci[k]["hi"], f"{k}_boot_n_undefined": ci[k]["n_nan"]})  # fmt: skip
            row.update({f"{k}_2arcmin": fs[C.SENS_RUN][k] for k in C.ESTIMATORS})
            for k in ("f_out", "f_out_star"):  # the sensitivity of the definition (shifted anchors with an LS PSF row inside the cut left out; the real run is not changed)
                sv = [sens[r][k] for r in C.MAIN_RUNS]
                row[f"{k}_mean_no_psf_in_anchors"] = float(np.nanmean(sv)) if np.isfinite(sv).any() else float("nan")
            ev = [C.slot_expected(tot[r], real) for r in C.MAIN_RUNS]  # E_out of the slot correction, per main run, then the mean (the numerator of f_out_star_mean)
            row["E_out_star_mean_main"] = float(np.nanmean(ev)) if np.isfinite(ev).any() else float("nan")
            row["A_shift_mean_main"] = float(np.mean([tot[r]["A"] for r in C.MAIN_RUNS]))
            for c in C.OPT_CATALOGS:  # q_c: the share of the anchors whose slot of c holds an in-cut row (9th edition): the mean over the main runs, the real run beside it
                qs = [C.in_cut_share(tot[r], c) for r in C.MAIN_RUNS]
                row[f"q_{c}_shift_mean_main"] = float(np.nanmean(qs)) if np.isfinite(qs).any() else float("nan")
                row[f"q_{c}_real"] = C.in_cut_share(real, c)
            row["A_with_out_shift_mean_main"] = float(np.mean([tot[r]["A_with_out"] for r in C.MAIN_RUNS]))  # beside A_out_multi: the size of the double count of the anchor-unit star estimator
            row["A_out_multi_real"] = real["A_out_multi"]
            row["A_out_multi_shift_mean_main"] = float(np.mean([tot[r]["A_out_multi"] for r in C.MAIN_RUNS]))
            row["slot_multi_rows_real"] = real["slot_multi_rows"]  # the premise check (one row per catalogue and group): 0 expected in every run
            row["slot_multi_rows_shift_max"] = max(tot[r]["slot_multi_rows"] for r in C.RUNS)
            row["A_shift_mean_main_no_psf_in"] = float(np.mean([int(tabs_sens[r]["A"].sum()) for r in C.MAIN_RUNS]))
            summary_rows.append(row)
    e = edge_pairs(anchors, pairs)
    for arm, names in arms:
        if not names:
            continue
        sel = e[e.cone.isin(names)]
        for scope_name, scope in (("all", {}),) + tuple((f"anchor={x}", {"anchor": x}) for x in C.ANCHORS):
            s = sel[C.scope_mask(sel, scope) & sel.out.astype(bool)]
            groups = {"real (M_out)": s[s.run == "real"], "shifted 1' runs pooled (S_out)": s[s.run.isin(C.MAIN_RUNS)], "shifted 2' (S_out)": s[s.run == C.SENS_RUN]}
            for g, d in groups.items():
                quant_rows.append(dict(arm=arm, scope=scope_name, rows=g, n=len(d), **{f"nsep_{k}": v for k, v in C.quantiles(d.normalized_separation).items()}, **{f"sep_arcsec_{k}": v for k, v in C.quantiles(d.match_separation_arcsec).items()}))  # fmt: skip
    base_rows = []
    for arm, names in arms:
        ob = objects[objects.cone.isin(names)]
        if ob.empty:
            continue
        for label, sub in (("all independent objects", ob), ("objects holding an M_out pair (no edge rule)", ob[ob.has_m_out.astype(bool)])):
            g = sub.groupby(["primary_class", "ls_r_missing"]).size().rename("n_objects").reset_index()
            g.insert(0, "which", label)
            g.insert(0, "arm", arm)
            base_rows.append(g)
    return dict(counts=pd.DataFrame(counts_rows), summary=pd.DataFrame(summary_rows), quantiles=pd.DataFrame(quant_rows), edge=pd.DataFrame(edge_rows), baseline_classes=pd.concat(base_rows, ignore_index=True), latitude=pd.DataFrame(lat_rows))


def identity_against_earlier(cones: pd.DataFrame, earlier: pd.DataFrame) -> dict:
    """Did this run's real baseline give the same per-cone counts as the first N1 measurement's stored ``cones.csv``?  (Counts of cones, not values.)"""
    cols = ["n_objects", "n_ga", "n_m", "n_m_out", "n_objects_with_m_out"]
    m = cones[["cone"] + cols].merge(earlier[["cone"] + cols], on="cone", how="outer", suffixes=("", "_earlier"), indicator=True)
    both = m[m._merge == "both"]
    diff = {c: int((both[c] != both[f"{c}_earlier"]).sum()) for c in cols}
    return dict(n_cones_this=int(len(cones)), n_cones_earlier=int(len(earlier)), n_in_both=int(len(both)), n_only_this=int((m._merge == "left_only").sum()), n_only_earlier=int((m._merge == "right_only").sum()), n_cones_differing_by_column=diff,
                identical=bool(len(both) == len(cones) == len(earlier) and not any(diff.values())))  # fmt: skip


def cmd_report(a) -> int:
    t0 = RI.start()
    out = Path(a.out)
    anchors = pd.read_csv(out / "anchors.csv.gz", dtype={"object_id": str})
    pairs = pd.read_csv(out / "pairs.csv.gz", dtype={"object_id": str}, keep_default_na=False, na_values=[""])
    pairs["ls_type"] = pairs.ls_type.fillna("")
    cones = pd.read_csv(out / "cones.csv")
    objects = pd.read_csv(out / "objects_baseline.csv.gz", dtype={"object_id": str}, keep_default_na=False, na_values=[""])
    rep = build_report(anchors, pairs, cones, objects, a.set, n_boot=a.n_boot)
    rep_dir = out / "report"
    rep_dir.mkdir(parents=True, exist_ok=True)  # its own folder and run_info.json: the record of the run (offline proof, request counter) stays untouched
    for k, v in rep.items():
        v.to_csv(rep_dir / f"chance_{k}.csv", index=False)
    inputs = [out / f for f in ("anchors.csv.gz", "pairs.csv.gz", "cones.csv", "objects_baseline.csv.gz")]
    if a.earlier_cones:
        ident = identity_against_earlier(cones, pd.read_csv(a.earlier_cones))
        (rep_dir / "chance_baseline_identity_vs_earlier.json").write_text(L.dumps(ident), encoding="utf-8")
        inputs.append(Path(a.earlier_cones))
    RI.write(rep_dir, inputs=inputs, t0=t0, note=f"N1 chance match report, set {a.set} (cone bootstrap {a.n_boot} resamples, seed 20261217); reads the small tables of the run, no pipeline", env={}, replace_env=True)
    print(f"report written to {rep_dir}", flush=True)
    return 0

# ---- checks that come BEFORE any value is read --------------------------------------------------------------------------------------------------------------------------------------------------
def cmd_check(a) -> int:
    """Identity checks of the shifted-run machinery on ``--cones`` (their names only are printed, never a value of a table): (1) stage 1 alone (``_child_stage1.py``) on the raw folder gives the same
    ``source_association.csv`` cell by cell as the stage 1 inside the full pipeline; (2) stage 1 alone on a ZERO-shift copy (``shift_raw_folder`` with 0') gives the same cells again (the copy
    itself changes nothing: text preserved, links for the other files); (3) the same stage-1 run twice is deterministic.  Also a 1' shift really moves: the number of moved AllWISE / 2MASS rows
    equals the number of such rows in the raw tables."""
    M.require_isolated_network()
    t0 = RI.start()
    regions = M.load_regions(a.regions, a.radius).set_index("name")
    scratch = Path(a.scratch)
    shutil.rmtree(scratch, ignore_errors=True)
    scratch.mkdir(parents=True)
    cap = scratch / "cap.jsonl"
    rows = []
    for n in a.cones:
        raw_dir = M.find_raw_dir(Path(a.raw_root) / n)
        ra, dec, rad = float(regions.at[n, "ra"]), float(regions.at[n, "dec"]), float(regions.at[n, "r"])
        base = scratch / n / "B"
        M.run_pipeline(V2, raw_dir, ra, dec, rad, base, cap)
        run_stage1(V2, raw_dir, scratch / n / "S1", cap)
        run_stage1(V2, raw_dir, scratch / n / "S1b", cap)
        info0 = C.shift_raw_folder(raw_dir, scratch / n / "zero" / "raw", 0.0, 0.0, 180.0)
        run_stage1(V2, scratch / n / "zero" / "raw", scratch / n / "S0", cap)
        info1 = C.shift_raw_folder(raw_dir, scratch / n / "one" / "raw", 1.0, 0.0, 180.0)
        n_raw = {cat: int(sum((pd.read_csv(f, usecols=["catalog"], dtype=str, keep_default_na=False).catalog == cat).sum() for f in raw_dir.glob("*.csv") if "catalog" in pd.read_csv(f, nrows=0).columns)) for cat in C.ANCHORS}
        d = lambda x, y: M.cell_diff(x / "source_association.csv", y / "source_association.csv")  # noqa: E731
        r = dict(cone=n, pipeline_vs_stage1=d(base, scratch / n / "S1"), stage1_twice=d(scratch / n / "S1", scratch / n / "S1b"), stage1_vs_zero_shift_copy=d(scratch / n / "S1", scratch / n / "S0"),
                 n_moved_by_1arcmin=info1["n_moved"], n_rows_in_raw=n_raw, zero_shift_files_rewritten=len(info0["files"]))  # fmt: skip
        r["ok"] = bool(r["pipeline_vs_stage1"]["identical"] and r["stage1_twice"]["identical"] and r["stage1_vs_zero_shift_copy"]["identical"] and r["n_moved_by_1arcmin"] == r["n_rows_in_raw"])
        rows.append(r)
        shutil.rmtree(scratch / n)
    caps = M.read_cap_lines(cap)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    res = dict(cones=rows, all_ok=all(r["ok"] for r in rows), n_cap_records=len(caps), sent_total=int(sum(c.get("sent", 0) for c in caps)), any_stopped=any(c.get("stopped") for c in caps))
    (out / "identity_check.json").write_text(L.dumps(res), encoding="utf-8")
    RI.write(out, inputs=[a.regions], t0=t0, note="N1 chance match: identity checks of the shifted-run machinery (before any value)", env={"V2_HTTP_CAP": "1", "PYTHONHASHSEED": "0"}, replace_env=True, extra=dict(all_ok=res["all_ok"], sent_total=res["sent_total"]))
    print(json.dumps({k: v for k, v in res.items() if k != "cones"}), [(r["cone"], r["ok"]) for r in rows], flush=True)
    return 0 if res["all_ok"] and res["sent_total"] == 0 else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("run")
    p.add_argument("--set", required=True, choices=sorted(SET_ARMS))
    p.add_argument("--raw-root", type=Path, required=True)
    p.add_argument("--regions", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--scratch", type=Path, required=True)
    p.add_argument("--jobs", type=int, default=4)
    p.add_argument("--radius", type=float, default=None, help="cone radius (arcmin) when the list has no r column (as n1n3_measure.py)")
    p.add_argument("--only", nargs="*")
    p.add_argument("--selection", required=True, help="how the cones of this set were chosen, one sentence from the repository's own description")
    p.add_argument("--raw-tar", type=Path, default=None)
    p = sub.add_parser("report")
    p.add_argument("--set", required=True, choices=sorted(SET_ARMS))
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--n-boot", type=int, default=2000)
    p.add_argument("--earlier-cones", type=Path, default=None)
    p = sub.add_parser("check")
    p.add_argument("--raw-root", type=Path, required=True)
    p.add_argument("--regions", type=Path, required=True)
    p.add_argument("--radius", type=float, default=None)
    p.add_argument("--cones", nargs="+", required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--scratch", type=Path, required=True)
    a = ap.parse_args()
    return {"run": cmd_run, "report": cmd_report, "check": cmd_check}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
