#!/usr/bin/env python3
"""N1 COSMOS truth-pairs measurement, offline: of the optical rows stage 1 attaches to an infrared anchor, how many of the pairs outside the anchor catalogue's cut are truth pairs?

Definition: ``v2/PREREG_DRAFT_N1_COSMOS_TRUTH_PAIRS_2026-12-21.md`` (research-direction branch, 2nd edition + appendix A, blob ``1a4dbfab``); how it is read: ``OPERATIONAL_DEFINITIONS_N1_COSMOS.md``.

    unshare -n python n1_cosmos_truth.py run --raw-root DIR --flux-root DIR --out OUT --scratch SCR [--fields deep_cosmos_1 ...] [--jobs 3] [--flux-manifest FILE] [--artifact-manifest FILE]
    python n1_cosmos_truth.py report --out OUT [--n-boot 2000] [--n1-report DIR]
    unshare -n python n1_cosmos_truth.py check --raw-root DIR --flux-root DIR --out OUT --scratch SCR --fields deep_cosmos_1 [...] [--flux-manifest FILE]

``run``: for every field, STAGE 1 only (the checkout's code, ``_child_stage1.py``, main defaults) on the raw folder, offline (one request-cap record per field with ``cap`` 1 and ``sent`` 0, or the tool
stops); the pairs, the anchors and the verdicts against the COSMOS2020 flux table are written as small tables.  Only ``deep_cosmos_1`` ... ``9`` are accepted: the confirmation fields 10-26 are LOCKED and
every command refuses them by name (``n1_cosmos_lib.canonical_field``).
``report``: the stop conditions first (premises, identity with ``m_rows``, offline proof), then the tables of the definition's section 4.  It prints and applies NO reading rule: numbers only.
``check``: identity checks BEFORE any value (only counts of mismatches and booleans are printed): stage 1 twice gives the same tables; the anchor row of every group is found once and at the anchor's
position; the pair table's rule rows are ``m_rows``; the flux file is the one of the manifest; and the whole verdict path runs on the real stage-1 tables against a SYNTHETIC truth made from the rows'
own positions (the structural invariants of the verdicts are asserted; no COSMOS truth source is read into any count).
"""

from __future__ import annotations

import argparse
import concurrent.futures as cf
import hashlib
import json
import re
import shutil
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
import n1_chance_match as CM  # noqa: E402
import n1_cosmos_lib as CL  # noqa: E402
import n1_post_hoc as H  # noqa: E402
import n1n3_lib as L  # noqa: E402
import n1n3_measure as M  # noqa: E402
import run_info as RI  # noqa: E402

MA = CL.MA
TOOL_FILES = ("n1_cosmos_lib.py", "n1_cosmos_truth.py")
FOREIGN_FILES = ("n1_chance_lib.py", "n1_chance_match.py", "_child_stage1.py", "n1_post_lib.py", "n1_post_hoc.py", "n1n3_lib.py", "n1n3_measure.py")  # the N1 code this tool imports, unchanged
FLUX_COLUMNS = ("ra", "dec", "HSCimagAuto", "FIRACCH1", "FUVISTAKs")  # what ``load_truth`` returns of the flux table (RAJ2000 / DEJ2000 renamed) that this tool reads
NOTE = ("The values in this folder are the numbers of the N1 COSMOS truth-pairs measurement (fields deep_cosmos_1-9 only).  They are NOT a verdict: the reading rule of the definition (section 6) is "
        "applied by the research-direction / evaluation sessions, not by this tool.\n")  # fmt: skip
SELECTION_TEXT = "deep COSMOS fields 1-9 (the calibration split (A) of association_ambiguity); the confirmation fields 10-26 are locked and never read"


# ---- inputs --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
def parse_flux_manifest(text: str) -> dict:
    """``{field: (rows, sha256)}`` from lines ``field N rows=R sha256=H`` (the manifest written when the flux tables were taken from the workflow artifacts); a malformed line stops."""
    out = {}
    for ln in text.splitlines():
        if not ln.strip() or ln.lstrip().startswith("#"):
            continue
        m = re.fullmatch(r"\s*field\s+(\d+)\s+rows=(\d+)\s+sha256=([0-9a-f]{64})\s*", ln)
        if not m:
            raise M.RunStopped(f"flux manifest: cannot read the line {ln!r}")
        out[CL.canonical_field(f"deep_cosmos_{m.group(1)}")] = (int(m.group(2)), m.group(3))
    return out


def flux_facts(path: Path) -> dict:
    """Header columns, number of data rows and SHA-256 of a flux file (no value is looked at)."""
    t = pd.read_csv(path, low_memory=False)
    return dict(n_rows=int(len(t)), columns=list(t.columns), sha256=hashlib.sha256(Path(path).read_bytes()).hexdigest())


def check_flux_against_manifest(field: str, facts: dict, manifest: dict | None) -> bool:
    if manifest is None:
        return True
    if field not in manifest:
        raise M.RunStopped(f"{field}: not in the flux manifest")
    rows, sha = manifest[field]
    return bool(facts["n_rows"] == rows and facts["sha256"] == sha)


def read_field(job: dict) -> dict:
    """The field's position and radius (``field.json``, cross-checked with the raw folder's ``search.json``), the raw folder and the truth flux table."""
    name = CL.canonical_field(job["name"])
    cone_dir = Path(job["raw"])
    raw_dir = M.find_raw_dir(cone_dir)
    fj = json.loads((cone_dir / "field.json").read_text(encoding="utf-8"))
    sj = json.loads((raw_dir / "search.json").read_text(encoding="utf-8"))
    ra0, dec0, rad = float(fj["ra"]), float(fj["dec"]), float(fj["radius_arcmin"])
    if abs(float(sj["ra"]) - ra0) > 1e-6 or abs(float(sj["dec"]) - dec0) > 1e-6 or abs(float(sj["radius_arcmin"]) - rad) > 1e-9:
        raise M.RunStopped(f"{name}: field.json and search.json disagree ({ra0}, {dec0}, {rad} vs {sj})")
    flux = Path(job["flux"])
    if flux.name != f"{name}.csv.gz":
        raise M.RunStopped(f"{name}: the flux file must be named {name}.csv.gz, got {flux.name}")
    if not flux.exists():
        raise M.RunStopped(f"{name}: no flux file {flux}")
    facts = flux_facts(flux)
    ok = check_flux_against_manifest(name, facts, job.get("manifest"))
    if not ok:
        raise M.RunStopped(f"{name}: the flux file does not match the manifest (rows {facts['n_rows']}, sha256 {facts['sha256']})")
    truth = MA.load_truth(flux, centre=(ra0, dec0))
    missing = [c for c in FLUX_COLUMNS if c not in truth.columns]
    if missing:
        raise M.RunStopped(f"{name}: the flux table has no column(s) {missing}")
    return dict(name=name, ra=ra0, dec=dec0, radius=rad, raw_dir=raw_dir, truth=truth, flux_facts=facts)


# ---- one field -----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
def measure_field(job: dict) -> dict:
    """``job``: name, raw (field folder), flux (file), scratch, v2, manifest (optional).  Stage 1 on the raw folder (offline); returns the small tables of the field."""
    f = read_field(job)
    name, v2_root, scratch = f["name"], Path(job["v2"]), Path(job["scratch"]) / f["name"]
    shutil.rmtree(scratch, ignore_errors=True)
    scratch.mkdir(parents=True)
    cap = scratch / "cap.jsonl"
    thr = M.thresholds_from(v2_root)
    ls = C.read_ls_info(f["raw_dir"])
    seconds = CM.run_stage1(v2_root, f["raw_dir"], scratch / "S1", cap)
    assoc = H.read_assoc(scratch / "S1")
    tabs = CL.measure_tables(assoc, f["truth"], thr, ls, f["ra"], f["dec"], f["radius"])
    caps = M.read_cap_lines(cap)
    shutil.rmtree(scratch, ignore_errors=True)
    row = dict(field=name, ra=f["ra"], dec=f["dec"], radius_arcmin=f["radius"], n_flux_rows=f["flux_facts"]["n_rows"], flux_sha256=f["flux_facts"]["sha256"], flux_manifest_ok=True, seconds_stage1=seconds,
               n_ls_rows=int(len(ls)), **tabs["premise"])  # fmt: skip
    return dict(field=row, anchors=tabs["anchors"].assign(field=name), pairs=tabs["pairs"].assign(field=name), caps=caps)


def cmd_run(a) -> int:
    M.require_isolated_network()
    t0 = RI.start()
    names = CL.canonical_fields(a.fields)  # refuses deep_cosmos_10 ... 26 (and any other name) before anything is read
    manifest = parse_flux_manifest(Path(a.flux_manifest).read_text(encoding="utf-8")) if a.flux_manifest else None
    scratch = Path(a.scratch)
    scratch.mkdir(parents=True, exist_ok=True)
    jobs = [dict(name=n, raw=str(Path(a.raw_root) / n), flux=str(Path(a.flux_root) / f"{n}.csv.gz"), scratch=str(scratch / "fields"), v2=str(V2), manifest=manifest) for n in names]
    results = []
    if a.jobs <= 1:
        for i, j in enumerate(jobs, 1):
            results.append(measure_field(j))
            print(f"[{time.strftime('%H:%M:%S')}] {i}/{len(jobs)} fields", flush=True)
    else:
        with cf.ProcessPoolExecutor(max_workers=a.jobs) as pool:
            futs = {pool.submit(measure_field, j): j["name"] for j in jobs}
            for i, fut in enumerate(cf.as_completed(futs), 1):
                results.append(fut.result())
                print(f"[{time.strftime('%H:%M:%S')}] {i}/{len(futs)} fields", flush=True)
    results.sort(key=lambda r: r["field"]["field"])
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    fields = pd.DataFrame([r["field"] for r in results])
    fields.to_csv(out / "fields.csv", index=False)
    pd.concat([r["anchors"] for r in results], ignore_index=True).to_csv(out / "anchors.csv.gz", index=False)
    pd.concat([r["pairs"] for r in results], ignore_index=True).to_csv(out / "pairs.csv.gz", index=False)
    caps = [c for r in results for c in r["caps"]]
    proof = dict(n_cap_records=len(caps), n_fields_expected=len(results), cap_values=sorted({c.get("cap") for c in caps}), sent_total=int(sum(c.get("sent", 0) for c in caps)), any_stopped=any(c.get("stopped") for c in caps),
                 network_interfaces=M.require_isolated_network())  # fmt: skip
    (out / "offline_proof.json").write_text(L.dumps(proof), encoding="utf-8")
    regions = fields.rename(columns={"field": "name", "radius_arcmin": "r"})[["name", "ra", "dec", "r"]]
    (out / "selection_header.txt").write_text(M.selection_line("cosmos_truth", regions, SELECTION_TEXT) + "\n", encoding="utf-8")
    (out / "COSMOS_NOTE.txt").write_text(NOTE, encoding="utf-8")
    inputs = [Path(a.flux_root) / f"{n}.csv.gz" for n in names] + [Path(a.raw_root) / n for n in names] + ([Path(a.flux_manifest)] if a.flux_manifest else []) + ([Path(a.artifact_manifest)] if a.artifact_manifest else [])
    extra = dict(tool_sha256={f: hashlib.sha256((HERE / f).read_bytes()).hexdigest() for f in (*TOOL_FILES, *FOREIGN_FILES)}, measure_association_sha256=hashlib.sha256((BENCH / "association_truth" / "measure_association.py").read_bytes()).hexdigest(),
                 fields=names, n_fields=len(results), sent_total=proof["sent_total"], flux_artifacts=(Path(a.artifact_manifest).read_text(encoding="utf-8").splitlines() if a.artifact_manifest else []))  # fmt: skip
    RI.write(out, inputs=inputs, t0=t0, note="N1 COSMOS truth pairs: stage 1 of deep_cosmos_1-9 offline, verdicts against the COSMOS2020 flux tables", env={"V2_HTTP_CAP": "1", "PYTHONHASHSEED": "0"}, replace_env=True, content=True, extra=extra)
    print("offline proof:", json.dumps({k: v for k, v in proof.items() if k != "network_interfaces"}), flush=True)
    return 0 if proof["sent_total"] == 0 and proof["n_cap_records"] == proof["n_fields_expected"] else 1


# ---- the report ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
PREMISE_COLS = ("n_anchor_rows_not_one", "n_anchor_not_at_position", "n_rule_identity_mismatch", "n_rule_nsep_missing")  # must all be 0 in every field


def conditions(fields: pd.DataFrame, proof: dict) -> list:
    """The reasons to stop BEFORE any table is made (empty = go on): a field outside the calibration split, the offline proof, the premises of the reading, a field without anchors or without a reference set."""
    stop = []
    try:
        CL.canonical_fields(fields.field)
    except CL.LockedFieldError as exc:
        stop.append(f"field names: {exc}")
    if proof.get("sent_total") != 0:
        stop.append(f"offline proof: sent_total {proof.get('sent_total')} (expected 0)")
    if proof.get("n_cap_records") != len(fields) or proof.get("n_cap_records") != proof.get("n_fields_expected"):
        stop.append(f"offline proof: {proof.get('n_cap_records')} request-cap records for {len(fields)} fields (expected one per field)")
    if proof.get("any_stopped"):
        stop.append("offline proof: a stage-1 run was stopped by the request cap")
    if proof.get("cap_values") != [1]:
        stop.append(f"offline proof: cap values {proof.get('cap_values')} (expected [1])")
    for c in PREMISE_COLS:
        bad = fields[fields[c] != 0]
        if len(bad):
            stop.append(f"premise {c} is not 0 in {', '.join(bad.field)}")
    for _, r in fields.iterrows():
        if r.n_anchors_in_edge <= 0:
            stop.append(f"{r.field}: no anchor inside the edge rule")
        if r.n_reference <= 0:
            stop.append(f"{r.field}: the reference set R is empty")
        if not bool(r.flux_manifest_ok):
            stop.append(f"{r.field}: the flux file does not match its manifest")
    return stop


def read_pairs(path: Path) -> pd.DataFrame:
    p = pd.read_csv(path, low_memory=False, dtype={"object_id": str, "detection_id": str, "catalog_object_id": str})
    for c in ("out", "rule", "in_edge", "nsep_missing"):
        p[c] = p[c].astype(bool)
    return p


def build_tables(pairs: pd.DataFrame, anchors: pd.DataFrame, fields: list, n_boot: int, earlier_counts=None, earlier_quantiles=None) -> dict:
    """Every table of the definition's section 4 from the small tables of a run.  Pure (tested on synthetic tables)."""
    fc = CL.field_counts(pairs, fields, anchors)
    sens = [f for f in CL.SENSITIVITY_FIELDS if f in fields]
    summary = pd.concat([CL.pooled_summary(fc, fields, "fields 1-9" if len(fields) == 9 else f"{len(fields)} fields", n_boot)] + ([CL.pooled_summary(fc, sens, "fields 1,2,4,5,8 (sensitivity)", n_boot)] if sens else []), ignore_index=True)
    t = dict(counts_by_field=fc, summary_pooled=summary, x1_value=CL.x1_value(summary), wrong_content=CL.wrong_content(pairs),
             strata_opt_catalog=CL.strata_table(pairs, "opt_catalog", descriptive=True), strata_type_group=CL.strata_table(pairs, "type_group"), strata_sep_bin=CL.strata_table(pairs, "sep_bin"),
             strata_r_stratum=CL.strata_table(pairs, "r_stratum"), n1_contrast=CL.n1_contrast(pairs, earlier_counts, earlier_quantiles))  # fmt: skip
    if sens:
        t["wrong_content_5fields"] = CL.wrong_content(pairs, sens)
        t["n1_contrast_5fields"] = CL.n1_contrast(pairs, None, None, sens)
    return t


def cmd_report(a) -> int:
    t0 = RI.start()
    out = Path(a.out)
    rep = out / "report"
    fields_df = pd.read_csv(out / "fields.csv")
    proof = json.loads((out / "offline_proof.json").read_text(encoding="utf-8"))
    stop = conditions(fields_df, proof)
    rep.mkdir(parents=True, exist_ok=True)
    if stop:
        (rep / "STOP.json").write_text(L.dumps(dict(stop=stop)), encoding="utf-8")
        print("STOP:", *stop, sep="\n  ", flush=True)
        return 2
    if (rep / "STOP.json").exists():
        (rep / "STOP.json").unlink()
    pairs, anchors = read_pairs(out / "pairs.csv.gz"), pd.read_csv(out / "anchors.csv.gz", low_memory=False)
    ec = pd.read_csv(Path(a.n1_report) / "chance_counts.csv") if a.n1_report else None
    eq = pd.read_csv(Path(a.n1_report) / "chance_quantiles.csv") if a.n1_report else None
    tables = build_tables(pairs, anchors, sorted(fields_df.field), a.n_boot, ec, eq)
    for k, v in tables.items():
        v.to_csv(rep / f"{k}.csv", index=False)
    (rep / "report_header.txt").write_text((out / "selection_header.txt").read_text(encoding="utf-8") + f"field bootstrap {a.n_boot} resamples, seed {CL.SEED}; Wilson 95 %; no reading rule applied\n" + NOTE, encoding="utf-8")
    inputs = [out / "fields.csv", out / "anchors.csv.gz", out / "pairs.csv.gz", out / "offline_proof.json"] + ([Path(a.n1_report) / "chance_counts.csv", Path(a.n1_report) / "chance_quantiles.csv"] if a.n1_report else [])
    RI.write(rep, inputs=inputs, t0=t0, note=f"N1 COSMOS truth pairs report (field bootstrap {a.n_boot} resamples, seed {CL.SEED}); reads the small tables of the run, no pipeline", env={}, replace_env=True,
             extra=dict(tool_sha256={f: hashlib.sha256((HERE / f).read_bytes()).hexdigest() for f in TOOL_FILES}))  # fmt: skip
    print("report written:", *sorted(tables), sep=" ", flush=True)
    return 0


# ---- the checks before any value ------------------------------------------------------------------------------------------------------------------------------------------------------
def synthetic_truth_from_rows(assoc: pd.DataFrame) -> pd.DataFrame:
    """A truth table made of the stage-1 rows' OWN positions (one source per distinct position of a resolving or an anchor row, HSC i = 20, unit IR fluxes): every optical row is identified, so every branch
    of the verdicts runs on the real tables' shapes without reading a COSMOS source."""
    rows = assoc[assoc.catalog.isin(MA.RESOLVING) | assoc.catalog.isin(C.ANCHORS)]
    t = rows[["ra", "dec"]].apply(pd.to_numeric, errors="coerce").dropna().drop_duplicates().reset_index(drop=True)
    t["HSCimagAuto"] = 20.0
    t["FIRACCH1"] = 1.0
    t["FUVISTAKs"] = 1.0
    return t


def verdict_invariants(pairs: pd.DataFrame) -> dict:
    """Structural facts of the verdict columns, counted as violations (0 = holds)."""
    ln, st = pairs.verdict_lenient, pairs.verdict_strict
    bad_values = int((~ln.isin(CL.VERDICTS)).sum() + (~st.isin(CL.VERDICTS)).sum())
    unknown_differs = int(((ln == "unknown") != (st == "unknown")).sum())  # t missing or the anchor's expected counterpart missing: the same set for both
    strict_not_lenient = int(((st == "correct") & (ln != "correct")).sum())  # the dominant source is in the acceptable set
    return dict(n_bad_verdict_values=bad_values, n_unknown_differs=unknown_differs, n_strict_correct_not_lenient=strict_not_lenient)


def check_field(name: str, a, cap: Path, scratch: Path, manifest: dict | None) -> dict:
    job = dict(name=name, raw=str(Path(a.raw_root) / name), flux=str(Path(a.flux_root) / f"{name}.csv.gz"), manifest=manifest)
    f = read_field(job)
    thr = M.thresholds_from(V2)
    ls = C.read_ls_info(f["raw_dir"])
    w = scratch / name
    CM.run_stage1(V2, f["raw_dir"], w / "S1", cap)
    CM.run_stage1(V2, f["raw_dir"], w / "S1b", cap)
    assoc, assoc_b = H.read_assoc(w / "S1"), H.read_assoc(w / "S1b")
    syn = synthetic_truth_from_rows(assoc)
    tabs = CL.measure_tables(assoc, syn, thr, ls, f["ra"], f["dec"], f["radius"])
    again = CL.measure_tables(assoc_b, syn, thr, ls, f["ra"], f["dec"], f["radius"])
    key = ["object_id", "detection_id", "out", "verdict_lenient", "verdict_strict", "truth_id", "dom", "in_edge"]
    pa, pb = tabs["pairs"][key].sort_values("detection_id").reset_index(drop=True), again["pairs"][key].sort_values("detection_id").reset_index(drop=True)
    ak = ["object_id", "anchor", "in_edge", "dom", "n_acc", "anchor_detection_id"]
    aa, ab = tabs["anchors"][ak].sort_values("object_id").reset_index(drop=True), again["anchors"][ak].sort_values("object_id").reset_index(drop=True)
    pr = tabs["premise"]
    inv = verdict_invariants(tabs["pairs"])
    tt = CL.tally(CL.main_scope(tabs["pairs"]), [])
    n_pairs_in_scope = int(len(CL.main_scope(tabs["pairs"])))
    r = dict(field=name, n_anchors=int(len(tabs["anchors"])), n_rule_pairs_in_scope=n_pairs_in_scope, n_flux_rows_differs_manifest=int(not check_flux_against_manifest(name, f["flux_facts"], manifest)),
             n_anchor_rows_not_one=pr["n_anchor_rows_not_one"], n_anchor_not_at_position=pr["n_anchor_not_at_position"], n_rule_identity_mismatch=pr["n_rule_identity_mismatch"], n_rule_nsep_missing=pr["n_rule_nsep_missing"],
             n_pair_table_differs_twice=int(not pa.equals(pb)), n_anchor_table_differs_twice=int(not aa.equals(ab)), n_tally_not_pairs=int(int(tt.n_pairs.sum() if len(tt) else 0) != n_pairs_in_scope),
             n_missing_flux_column=int(any(c not in f["truth"].columns for c in FLUX_COLUMNS)), n_pairs_total=int(len(tabs["pairs"])), **inv)  # fmt: skip
    r["ok"] = bool(r["n_anchors"] > 0 and r["n_rule_pairs_in_scope"] > 0 and not any(v for k, v in r.items() if k.startswith("n_") and k not in ("n_anchors", "n_rule_pairs_in_scope", "n_pairs_total")))
    shutil.rmtree(w, ignore_errors=True)
    return r


def refusal_check() -> dict:
    """The refusal of the locked names, run for every one of the 17 and for the forms a typo could take (case, no underscore, leading zero)."""
    n_not_refused = 0
    for n in CL.LOCKED_FIELDS:
        for form in (n, n.upper(), n.replace("deep_cosmos_", "deepcosmos"), n.replace("_cosmos_", "_cosmos_0")):
            try:
                CL.canonical_field(form)
                n_not_refused += 1
            except CL.LockedFieldError:
                pass
    n_wrongly_refused = 0
    for n in CL.FIELDS:
        try:
            CL.canonical_field(n)
        except CL.LockedFieldError:
            n_wrongly_refused += 1
    return dict(n_locked_forms_not_refused=n_not_refused, n_calibration_names_refused=n_wrongly_refused)


def check_verdict(rows: list, proof: dict, refusals: dict) -> bool:
    return bool(rows) and all(r["ok"] for r in rows) and proof["sent_total"] == 0 and not proof["any_stopped"] and proof["n_cap_records"] == 2 * len(rows) and not any(refusals.values())


def cmd_check(a) -> int:
    M.require_isolated_network()
    t0 = RI.start()
    names = CL.canonical_fields(a.fields)
    manifest = parse_flux_manifest(Path(a.flux_manifest).read_text(encoding="utf-8")) if a.flux_manifest else None
    scratch = Path(a.scratch)
    shutil.rmtree(scratch, ignore_errors=True)
    scratch.mkdir(parents=True)
    cap = scratch / "cap.jsonl"
    rows = [check_field(n, a, cap, scratch, manifest) for n in names]
    caps = M.read_cap_lines(cap)
    proof = dict(n_cap_records=len(caps), sent_total=int(sum(c.get("sent", 0) for c in caps)), any_stopped=any(c.get("stopped") for c in caps))
    refusals = refusal_check()
    res = dict(fields=rows, refusals=refusals, all_ok=check_verdict(rows, proof, refusals), offline_proof=proof)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "identity_check.json").write_text(L.dumps(res), encoding="utf-8")
    inputs = [Path(a.flux_root) / f"{n}.csv.gz" for n in names] + [Path(a.raw_root) / n for n in names]
    RI.write(out, inputs=inputs, t0=t0, note="N1 COSMOS truth pairs: identity checks of the new machinery (before any value; synthetic truth from the rows' own positions)", env={"V2_HTTP_CAP": "1", "PYTHONHASHSEED": "0"}, replace_env=True,
             extra=dict(all_ok=res["all_ok"], sent_total=proof["sent_total"], tool_sha256={f: hashlib.sha256((HERE / f).read_bytes()).hexdigest() for f in TOOL_FILES}))  # fmt: skip
    print("check all_ok:", res["all_ok"], [(r["field"], r["ok"]) for r in rows], refusals, flush=True)
    return 0 if res["all_ok"] else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("run")
    p.add_argument("--raw-root", type=Path, required=True, help="folder with deep_cosmos_N/ (field.json and raw/<tag>/*.csv) for the fields of --fields")
    p.add_argument("--flux-root", type=Path, required=True, help="folder with deep_cosmos_N.csv.gz (the COSMOS2020 flux tables of collect_truth_flux.py)")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--scratch", type=Path, required=True)
    p.add_argument("--fields", nargs="+", default=list(CL.FIELDS), help="deep_cosmos_1 ... deep_cosmos_9 only; deep_cosmos_10 ... 26 are refused")
    p.add_argument("--jobs", type=int, default=3)
    p.add_argument("--flux-manifest", type=Path, default=None, help="lines 'field N rows=R sha256=H': the run stops when a flux file differs")
    p.add_argument("--artifact-manifest", type=Path, default=None, help="text recorded in run_info.json (workflow artifact ids and zip hashes of the flux tables)")
    p = sub.add_parser("report")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--n-boot", type=int, default=CL.N_BOOT)
    p.add_argument("--n1-report", type=Path, default=None, help="the first N1 measurement's report folder of rless_third (chance_counts.csv, chance_quantiles.csv) for the contrast table")
    p = sub.add_parser("check")
    p.add_argument("--raw-root", type=Path, required=True)
    p.add_argument("--flux-root", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--scratch", type=Path, required=True)
    p.add_argument("--fields", nargs="+", required=True)
    p.add_argument("--flux-manifest", type=Path, default=None)
    a = ap.parse_args()
    return {"run": cmd_run, "report": cmd_report, "check": cmd_check}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
