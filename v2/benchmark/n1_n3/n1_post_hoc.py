#!/usr/bin/env python3
"""N1 post-hoc sensitivities (i) and (ii), offline.  Definition: ``SCIENTIFIC_REVIEW_2026-12-17.md`` section 12.6 (research-direction branch, commit ``7cc5cc39``) and the evaluation session's conditions
(2026-12-17 16:55Z); how it is read: ``OPERATIONAL_DEFINITIONS_N1_POSTHOC.md``.  EVERY output of this tool is an "output added after the values of the first measurement were seen" (post hoc; the verdict
of the N1 measurement does not change with it).

    unshare -n python n1_post_hoc.py run --set rless_third --raw-root DIR --regions regions_third.csv --out OUT --scratch SCR [--jobs 4] --selection "..."
    python n1_post_hoc.py report --set rless_third --out OUT --earlier-counts .../value_5c9dc51/rless_third/report/chance_counts.csv [--earlier-summary .../chance_summary.csv]
    unshare -n python n1_post_hoc.py check --raw-root DIR --regions CSV --out OUT --scratch SCR [--radius 3] --cones NAME [NAME]

``run``: for every cone, STAGE 1 only (the checkout's code, ``_child_stage1.py``) on the real raw folder and on the five shifted copies of the first measurement (``n1_chance_lib.RUNS``); the small tables
kept are the anchors (with the detection id, position error and magnitude of the anchor row), the pairs, the per-run infrared detection-id digests and the cone table.  The real run is stage 1 alone
(the first measurement ran stages 1-7 for its object baseline, which the counts do not use).
``report``: (1) the evaluation session's two conditions BEFORE any sensitivity is computed: (b) every shifted run holds exactly the real run's infrared detection ids (count and elements) in every cone, and
(a) the main estimator's counts table of this run series equals the first measurement's ``chance_counts.csv`` in every cell; either fails -> ``STOP.json`` and exit status 2, and NO sensitivity is written.
(2) table (i) (quantiles of sigma and magnitude), (3) the main estimator on the same-detection subsets of the shifted anchors (``n1_chance_match.build_report`` on the restricted anchor table: the same code
as the main estimator, the cone bootstrap with its 2,000 resamples and seed).
``check``: identity checks before any value (only counts of mismatches are printed).
"""

from __future__ import annotations

import argparse
import concurrent.futures as cf
import hashlib
import json
import shutil
import sys
import time
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
BENCH = HERE.parent
V2 = BENCH.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(BENCH))
import n1_chance_lib as C  # noqa: E402
import n1_chance_match as CM  # noqa: E402
import n1_post_lib as P  # noqa: E402
import n1n3_lib as L  # noqa: E402
import n1n3_measure as M  # noqa: E402
import run_info as RI  # noqa: E402

ASSOC_COLS = M.ASSOC_COLS + ["input_file", "source_row", "poserr_arcsec"]  # the stage-1 columns of the identity of the anchor row (``n1n3_measure.read_assoc`` reads the columns the first measurement used)
ALL_RUNS = CM.ALL_RUNS
TOOL_FILES = ("n1_post_lib.py", "n1_post_hoc.py")
NOTE = ("Post hoc: every table in this folder was added AFTER the values of the N1 chance-match measurement were seen (research-direction review section 12.6, request of the evaluation session). "
        "The verdict of that measurement does not change with these tables.\n")  # fmt: skip


def read_assoc(work: Path) -> pd.DataFrame:
    return pd.read_csv(work / "source_association.csv", usecols=lambda c: c in ASSOC_COLS, dtype={"catalog_object_id": str, "detection_id": str, "object_id": str, "input_file": str}, low_memory=False)


# ---- one cone ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
def measure_cone(job: dict) -> dict:
    """``job``: set, name, ra, dec, radius (arcmin), raw (cone folder), scratch, v2.  Stage 1 on the real raw folder and on the five shifted copies; returns the small tables of the cone."""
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
    anchors_out, pairs_out, ids_out, times, shift_info = [], [], [], {}, {}

    def count(run: str, assoc: pd.DataFrame) -> None:
        pairs = C.pair_frame(assoc, thr, ls)
        anchors_out.append(C.per_anchor(P.anchor_table(assoc, ra0, dec0, rad), pairs).assign(run=run, cone=name))
        pairs_out.append(pairs.assign(run=run, cone=name)[[c for c in CM.PAIR_KEEP if c in pairs.columns.union(["run", "cone"])]])
        ids_out.extend(P.ir_id_records(assoc, name, run))

    wr = scratch / "real"
    times["real"] = CM.run_stage1(v2_root, raw_dir, wr, cap)
    count("real", read_assoc(wr))
    shutil.rmtree(wr)
    for run, (arcmin, pa_aw, pa_tm) in C.RUNS.items():
        rawc = scratch / run / "raw"
        shift_info[run] = C.shift_raw_folder(raw_dir, rawc, arcmin, pa_aw, pa_tm)
        times[run] = CM.run_stage1(v2_root, rawc, scratch / run, cap)
        count(run, read_assoc(scratch / run))
        shutil.rmtree(scratch / run)
    anchors = P.add_anchor_mag(pd.concat(anchors_out, ignore_index=True), raw_dir)  # the raw tables are read once per cone: a shift moves positions only, the magnitudes are the real folder's
    caps = M.read_cap_lines(cap)
    shutil.rmtree(scratch, ignore_errors=True)
    cone_row = dict(cone=name, arm=CM.arm_of(job["set"], name), ra=ra0, dec=dec0, radius_arcmin=rad, n_ls_rows=int(len(ls)), has_ls_rows=bool(len(ls) > 0), **P.premise_counts(anchors), **P.mag_premise_counts(anchors),
                    **{f"seconds_{k}": v for k, v in times.items()}, **{f"n_moved_allwise_{k}": v["n_moved"][C.AW] for k, v in shift_info.items()}, **{f"n_moved_2mass_{k}": v["n_moved"][C.TM] for k, v in shift_info.items()},
                    **{f"n_unmoved_{k}": v["n_unmoved"] for k, v in shift_info.items()})  # fmt: skip
    return dict(cone=cone_row, anchors=anchors, pairs=pd.concat(pairs_out, ignore_index=True), ids=pd.DataFrame(ids_out), caps=caps)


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
    if a.jobs <= 1:  # in this process (the tests and a one-cone smoke run use it)
        for i, j in enumerate(jobs, 1):
            results.append(measure_cone(j))
            print(f"[{time.strftime('%H:%M:%S')}] {i}/{len(jobs)} cones", flush=True)
    else:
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
    pd.concat([r["ids"] for r in results], ignore_index=True).to_csv(out / "ir_ids.csv", index=False)
    caps = [c for r in results for c in r["caps"]]
    n_runs_expected = len(results) * len(ALL_RUNS)
    proof = dict(n_cap_records=len(caps), n_runs_expected=n_runs_expected, cap_values=sorted({c.get("cap") for c in caps}), sent_total=int(sum(c.get("sent", 0) for c in caps)), any_stopped=any(c.get("stopped") for c in caps),
                 network_interfaces=M.require_isolated_network())  # fmt: skip
    (out / "offline_proof.json").write_text(L.dumps(proof), encoding="utf-8")
    (out / "selection_header.txt").write_text(M.selection_line(a.set, regions, a.selection) + "\n", encoding="utf-8")
    (out / "POSTHOC_NOTE.txt").write_text(NOTE, encoding="utf-8")
    RI.write(out, inputs=[a.regions] + ([a.raw_tar] if a.raw_tar else []), t0=t0, note=f"N1 post-hoc sensitivities, set {a.set}: stage 1 of the real raw folder and of five shifted copies per cone, offline (post hoc)",
             env={"V2_HTTP_CAP": "1", "PYTHONHASHSEED": "0"}, replace_env=True,
             extra=dict(tool_sha256={f: hashlib.sha256((HERE / f).read_bytes()).hexdigest() for f in (*TOOL_FILES, "n1_chance_lib.py", "n1_chance_match.py", "_child_stage1.py")}, n_cones=len(results), sent_total=proof["sent_total"]))  # fmt: skip
    print("offline proof:", json.dumps({k: v for k, v in proof.items() if k != "network_interfaces"}), flush=True)
    return 0 if proof["sent_total"] == 0 and proof["n_cap_records"] == n_runs_expected else 1


# ---- the report -----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
def placeholder_objects(cones: pd.DataFrame) -> pd.DataFrame:
    """``n1_chance_match.build_report`` also builds a table of the per-object baseline (stage 7), which this tool does not run; a placeholder with one row per cone keeps the function whole and the
    table it makes (``baseline_classes``) is never written."""
    return pd.DataFrame(dict(cone=cones.cone.astype(str).to_numpy(), primary_class="n/a", ls_r_missing=False, has_m_out=False))


def conditions(anchors: pd.DataFrame, cones: pd.DataFrame, ids: pd.DataFrame) -> dict:
    """Premises and condition (b) of the evaluation session.  Returns ``id_check`` (table), ``premise`` (counts), ``stop`` (list of reasons; empty = go on)."""
    id_check = P.id_check_table(ids)
    expected = int(len(cones) * len(ALL_RUNS) * len(C.ANCHORS))
    premise = {**P.premise_counts(anchors), **P.mag_premise_counts(anchors), "n_id_records": int(len(ids)), "n_id_records_expected": expected, "n_id_comparisons": int(len(id_check)), "n_id_unequal": int((~id_check.equal).sum())}
    stop = []
    if premise["n_id_records"] != expected:
        stop.append(f"condition (b): {premise['n_id_records']} infrared id records, {expected} expected ({len(cones)} cones x {len(ALL_RUNS)} runs x {len(C.ANCHORS)} catalogues)")
    if premise["n_id_unequal"]:
        stop.append(f"condition (b): {premise['n_id_unequal']} of {premise['n_id_comparisons']} (cone, run, catalogue) infrared detection-id sets differ from the real run's (count or elements)")
    if premise["n_anchor_rows_not_one"]:
        stop.append(f"premise: {premise['n_anchor_rows_not_one']} anchors whose catalogue has not exactly one row in the group")
    if premise["n_anchor_not_at_position"]:
        stop.append(f"premise: {premise['n_anchor_not_at_position']} anchor rows are not at the group's anchor position")
    if premise["n_mag_row_not_anchor"]:
        stop.append(f"premise: {premise['n_mag_row_not_anchor']} anchors whose raw row (file, row number) is not the anchor's (catalog_object_id differs)")
    return dict(id_check=id_check, premise=premise, stop=stop)


def retained_table(counts_by_variant: dict) -> pd.DataFrame:
    """Per arm and run, the anchors inside the edge rule (scope ``all``, the A of the estimator) of the full table and of each variant, and the share the variant keeps."""
    full = counts_by_variant["full"]
    full = full[full.scope == "all"][["arm", "run", "A"]].rename(columns={"A": "A_all"})
    out = full
    for v, c in counts_by_variant.items():
        if v == "full":
            continue
        c = c[c.scope == "all"][["arm", "run", "A"]].rename(columns={"A": f"A_{v}"})
        out = out.merge(c, on=["arm", "run"], how="left")
        out[f"share_{v}"] = out[f"A_{v}"] / out.A_all
    return out


def build_post_report(anchors: pd.DataFrame, pairs: pd.DataFrame, cones: pd.DataFrame, ids: pd.DataFrame, set_name: str, earlier_counts: pd.DataFrame, earlier_summary: pd.DataFrame | None = None, n_boot: int = 2000) -> dict:
    """The report as DataFrames (a pure function of the stored small tables and the first measurement's counts; the tests call it on synthetic ones).  Returns ``{"conditions": {...}, "reproduction": {...},
    "stop": [reasons], "tables": {name: DataFrame}}``; ``tables`` is empty when ``stop`` is not (no sensitivity is computed after a failed condition)."""
    cond = conditions(anchors, cones, ids)
    stop = list(cond["stop"])
    res = dict(conditions=dict(premise=cond["premise"]), id_check=cond["id_check"], reproduction=None, summary_comparison=None, stop=stop, tables={})
    if stop:
        return res
    obj = placeholder_objects(cones)
    full = CM.build_report(anchors, pairs, cones, obj, set_name, n_boot=n_boot)
    res["reproduction"] = P.compare_tables(full["counts"], earlier_counts, keys=["arm", "scope", "run"])
    if earlier_summary is not None:
        res["summary_comparison"] = P.compare_tables(full["summary"], earlier_summary, keys=["arm", "scope"], rtol=1e-9)
    if not res["reproduction"]["identical"]:
        stop.append(f"condition (a): the counts table of this run series differs from the first measurement's in {res['reproduction']['n_cells_differing']} cells "
                    f"({res['reproduction']['n_only_new']} rows only here, {res['reproduction']['n_only_earlier']} rows only in the first measurement)")  # fmt: skip
        return res
    flagged = P.mark_same_detection(anchors)
    tables = {}
    quant = [r for arm, names in CM.arm_cones(set_name, cones) if names for r in P.quantile_rows(flagged, arm, names)]
    tables["post_sigma_mag_quantiles"] = pd.DataFrame(quant)
    counts_by_variant = {"full": full["counts"]}
    for v in P.VARIANTS:
        rep = CM.build_report(P.restrict(flagged, v), pairs, cones, obj, set_name, n_boot=n_boot)
        counts_by_variant[v] = rep["counts"]
        for k in ("counts", "summary", "quantiles", "edge"):
            tables[f"post_{v}_{k}"] = rep[k]
    tables["post_retained"] = retained_table(counts_by_variant)
    res["tables"] = tables
    return res


def cmd_report(a) -> int:
    t0 = RI.start()
    out = Path(a.out)
    anchors = pd.read_csv(out / "anchors.csv.gz", dtype={"object_id": str, "anchor_detection_id": str, "anchor_catalog_object_id": str, "anchor_input_file": str})
    pairs = pd.read_csv(out / "pairs.csv.gz", dtype={"object_id": str}, keep_default_na=False, na_values=[""])
    pairs["ls_type"] = pairs.ls_type.fillna("")
    cones = pd.read_csv(out / "cones.csv")
    ids = pd.read_csv(out / "ir_ids.csv", dtype={"sha256": str})
    earlier_counts = pd.read_csv(a.earlier_counts)
    earlier_summary = pd.read_csv(a.earlier_summary) if a.earlier_summary else None
    rep = build_post_report(anchors, pairs, cones, ids, a.set, earlier_counts, earlier_summary, n_boot=a.n_boot)
    rep_dir = out / "report_post"
    rep_dir.mkdir(parents=True, exist_ok=True)
    (rep_dir / "POSTHOC_NOTE.txt").write_text(NOTE, encoding="utf-8")
    rep["id_check"].to_csv(rep_dir / "post_ir_id_check.csv", index=False)
    (rep_dir / "post_conditions.json").write_text(L.dumps(dict(premise=rep["conditions"]["premise"], reproduction=rep["reproduction"], summary_comparison=rep["summary_comparison"], stop=rep["stop"])), encoding="utf-8")
    for k, v in rep["tables"].items():
        v.to_csv(rep_dir / f"{k}.csv", index=False)
    inputs = [out / f for f in ("anchors.csv.gz", "pairs.csv.gz", "cones.csv", "ir_ids.csv")] + [Path(a.earlier_counts)] + ([Path(a.earlier_summary)] if a.earlier_summary else [])
    RI.write(rep_dir, inputs=inputs, t0=t0, note=f"N1 post-hoc sensitivities report, set {a.set} (cone bootstrap {a.n_boot} resamples, seed 20261217; post hoc); reads the small tables of the run, no pipeline", env={}, replace_env=True,
             extra=dict(stopped=bool(rep["stop"]), stop=rep["stop"]))  # fmt: skip
    if rep["stop"]:
        (rep_dir / "STOP.json").write_text(L.dumps(dict(stop=rep["stop"], note="a condition of the evaluation session failed: no sensitivity was written")), encoding="utf-8")
        print("STOP:", "; ".join(rep["stop"]), flush=True)
        return 2
    print(f"report written to {rep_dir}", flush=True)
    return 0


# ---- checks that come BEFORE any value is read -----------------------------------------------------------------------------------------------------------------------------------------------
def check_verdict(rows: list, proof: dict) -> bool:
    """``rows``: one dict per cone from ``cmd_check``.  Every count of a mismatch must be 0, every boolean identity true, and the offline proof clean."""
    ok_rows = all(r["ok"] for r in rows)
    return bool(rows) and ok_rows and proof["sent_total"] == 0 and not proof["any_stopped"] and proof["n_cap_records"] > 0


def cmd_check(a) -> int:
    """Identity checks of the new machinery on ``--cones`` (only mismatch counts are printed and written, never a table value): on the REAL run (1) the anchor row of every group is found exactly once and at the
    anchor's position, (2) the raw row the magnitude is read from is the anchor's row, (3) stage 1 run twice gives the same anchor table; on a ZERO-shift copy (4) the infrared detection ids are the real run's and
    (5) every anchor is the same detection as a real anchor (the key logic end to end); on the five shifted runs (6) the infrared detection ids are the real run's.  The quantities that are the point of the
    measurement (the shares kept by the same-detection subset) are not printed."""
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
        CM.run_stage1(V2, raw_dir, scratch / n / "S1", cap)
        CM.run_stage1(V2, raw_dir, scratch / n / "S1b", cap)
        assoc, assoc_b = read_assoc(scratch / n / "S1"), read_assoc(scratch / n / "S1b")
        real = P.add_anchor_mag(P.anchor_table(assoc, ra, dec, rad).assign(cone=n, run="real"), raw_dir)
        twice = P.anchor_table(assoc_b, ra, dec, rad).assign(cone=n, run="real")
        ids = P.ir_id_records(assoc, n, "real")
        C.shift_raw_folder(raw_dir, scratch / n / "zero" / "raw", 0.0, 0.0, 180.0)
        CM.run_stage1(V2, scratch / n / "zero" / "raw", scratch / n / "S0", cap)
        assoc0 = read_assoc(scratch / n / "S0")
        zero = P.anchor_table(assoc0, ra, dec, rad).assign(cone=n, run="sh_zero")
        ids += P.ir_id_records(assoc0, n, "sh_zero")
        for run, (arcmin, pa_aw, pa_tm) in C.RUNS.items():
            C.shift_raw_folder(raw_dir, scratch / n / run / "raw", arcmin, pa_aw, pa_tm)
            CM.run_stage1(V2, scratch / n / run / "raw", scratch / n / run, cap)
            ids += P.ir_id_records(read_assoc(scratch / n / run), n, run)
            shutil.rmtree(scratch / n / run)
        idc = P.id_check_table(pd.DataFrame(ids))
        flagged = P.mark_same_detection(pd.concat([real, zero], ignore_index=True))
        key = [c for c in real.columns if c not in ("anchor_mag", "anchor_mag_row_ok", "anchor_mag_column")]
        r = dict(cone=n, n_anchors=int(len(real)), **{k: v for k, v in {**P.premise_counts(real), **P.mag_premise_counts(real)}.items() if k not in ("n_anchors", "n_mag_missing")},
                 n_anchor_table_rows_differing_twice=int(len(real[key].merge(twice[key], how="outer", indicator=True).query("_merge != 'both'"))),
                 n_zero_shift_anchors_not_same_detection=int((~flagged[flagged.run == "sh_zero"].same_detection).sum()), n_zero_shift_anchor_count_differs=int(len(zero) != len(real)),
                 n_ir_id_sets_differing=int((~idc.equal).sum()), n_ir_id_comparisons=int(len(idc)))  # fmt: skip
        r["ok"] = bool(not any(v for k, v in r.items() if k.startswith(("n_anchor_rows", "n_anchor_not", "n_mag_row", "n_anchor_table", "n_zero", "n_ir_id_sets"))) and r["n_anchors"] > 0 and r["n_ir_id_comparisons"] == 12)
        rows.append(r)
        shutil.rmtree(scratch / n)
    caps = M.read_cap_lines(cap)
    proof = dict(n_cap_records=len(caps), sent_total=int(sum(c.get("sent", 0) for c in caps)), any_stopped=any(c.get("stopped") for c in caps))
    res = dict(cones=rows, all_ok=check_verdict(rows, proof), offline_proof=proof)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "identity_check.json").write_text(L.dumps(res), encoding="utf-8")
    RI.write(out, inputs=[a.regions], t0=t0, note="N1 post-hoc sensitivities: identity checks of the new machinery (before any value)", env={"V2_HTTP_CAP": "1", "PYTHONHASHSEED": "0"}, replace_env=True, extra=dict(all_ok=res["all_ok"], sent_total=proof["sent_total"]))
    print("check all_ok:", res["all_ok"], [(r["cone"], r["ok"]) for r in rows], flush=True)
    return 0 if res["all_ok"] else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("run")
    p.add_argument("--set", required=True, choices=sorted(CM.SET_ARMS))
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
    p.add_argument("--set", required=True, choices=sorted(CM.SET_ARMS))
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--n-boot", type=int, default=2000)
    p.add_argument("--earlier-counts", type=Path, required=True, help="the first measurement's report/chance_counts.csv of this set (condition a)")
    p.add_argument("--earlier-summary", type=Path, default=None, help="the first measurement's report/chance_summary.csv (an informational comparison, not a stop condition)")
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
