#!/usr/bin/env python3
"""N9 measurement (PS1-QSO-HIZ-001: photometric-system and extinction mismatch), offline.  Definition: ``MEASURE_DRAFT_N9_PS1_HIZ_2026-12-17.md`` (research-direction branch, 5th edition); how it is read:
``OPERATIONAL_DEFINITIONS_N9.md``.

    python n9_measure.py bench --truth ../truth_data/ground_truth.csv --features ../catalog_features --out OUT
    unshare -n python n9_measure.py fire --set rless_third --raw-root DIR --regions regions_third.csv --out OUT --scratch SCR [--radius 3] [--jobs 4] --selection "..." [--raw-tar TAR]
    python n9_measure.py report --set rless_third --out OUT
    unshare -n python n9_measure.py check --raw-root DIR --regions CSV --out OUT --scratch SCR [--radius 3] --cones NAME [NAME]

* ``bench`` (definition reports 1-3): the SDSS spectroscopic benchmark, **train split only** (``frozen_split`` + ``cv_folds.reject_split_ids``: a calibration or test id stops the tool); the PS1 and Legacy Surveys
  columns come from the stored ``catalog_features`` files.  Counts of the four cuts per truth class (QSO split at z = 3.5), the objects that change between cuts, Wilson intervals, the sensitivities.
* ``fire`` (definition report 4, the replacement of 5th edition): the number of objects each cut fires on in the two stored raw sets, WITHOUT any truth.  Per cone: stage 1 of the pipeline (offline, the checkout's
  code, ``_child_stage1.py``) links each PS1 row to the Legacy Surveys row of its group (E(B-V) for the dereddened cut); the cuts are evaluated on the raw PS1 rows.  Per-cone fire counts are not written (the centre
  object of a ``lowlat_cal`` cone is a literature quasar: the definition does not count whether it fired).  For that reason the PS1 rows within 1 arcsec of a ``lowlat_cal`` cone centre are left out of every count
  of that set (``CENTRE_EXCLUDE_ARCSEC``; ``--centre-exclude-arcsec 0`` switches it off; the number left out is reported).  This radius is this tool's reading of the definition, asked of the evaluation session.
* ``report`` reads the tables ``fire`` kept and writes the counts per scope (``rless_third``: arm A and arm B apart; ``lowlat_cal``: all cones, the cones with LS rows, the cones without).
* ``check`` = identity checks before any value (definition of the checks: ``OPERATIONAL_DEFINITIONS_N9.md`` section 5).

Files the tool never opens: any path with ``desi_external``, ``confirmation``, ``pn_truth`` or ``deep_cosmos`` in it (``refuse_forbidden``); ``desi_fusion`` is not read here (the definition makes it conditional on the
evaluation session's reading of "train split", see the definition document).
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

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
BENCH = HERE.parent
V2 = BENCH.parent
N1N3 = BENCH / "n1_n3"
for p in (HERE, BENCH, BENCH / "split_key", N1N3):
    sys.path.insert(0, str(p))
import cv_folds  # noqa: E402
import frozen_split as FS  # noqa: E402
import n9_lib as N  # noqa: E402
import run_info as RI  # noqa: E402

FORBIDDEN_PARTS = ("desi_external", "confirmation", "pn_truth", "deep_cosmos")  # the data the evaluation session closed for N9 (it said so 2026-12-17; the tool refuses to open them)
TRUTH_TABLE = "sdss_ground_truth"
PS1_LABEL, LS_LABEL = "Pan-STARRS1 DR2 MeanObject", "DESI Legacy Surveys DR10"  # the stage-1 catalogue names
PS1_COLS = ["gMeanPSFMag", "rMeanPSFMag", "iMeanPSFMag", "zMeanPSFMag", "rMeanPSFMagErr", "iMeanPSFMagErr", "iMeanKronMag"]  # the raw columns the rule's inputs are built from (03_extract_features.py)
SET_SCOPES = {"rless_third": (("arm A", "tA_"), ("arm B", "tB_"))}  # name prefixes of the arms of rless_third; never pooled
# lowlat_cal cones are centred on a literature quasar: the definition does not count whether that object fired (it would read the truth), so the PS1 rows within this radius of the cone centre are left out of every
# count of that set.  The radius is this tool's reading, taken from the positions alone (no magnitude, flag or truth was read): in the 169 stored cones the nearest raw PS1 row lies within 0.1" of the centre in 128,
# within 0.1-0.5" in 39 and within 0.5-1" in 2, and in none beyond 1" (the cone centres are PS1-grade positions, not 1" literature positions); 1" holds the centre object of every cone (170 rows in 169 cones) and takes
# in 35 fewer field rows than 2" would (205).  The exclusion therefore also drops a rare real neighbour inside 1"; the number of rows left out per set is written to the report (n_centre_rows_excluded).  0 = nothing is left out.
CENTRE_EXCLUDE_ARCSEC = {"lowlat_cal": 1.0}


class Forbidden(RuntimeError):
    pass


def refuse_forbidden(path) -> None:
    low = str(Path(path)).lower()
    for part in FORBIDDEN_PARTS:
        if part in low:
            raise Forbidden(f"{path}: the path contains {part!r}; N9 does not open it (evaluation session's order of 2026-12-17)")


# ---- bench: reports 1-3 on the train split of the SDSS benchmark -----------------------------------------------------------------------------------------------------------------------
def load_bench(truth_csv: Path, features_dir: Path, split_path: Path | None = None) -> tuple[pd.DataFrame, dict]:
    """One row per TRAIN truth object (calibration and test rows are dropped before any feature is read): ``benchmark_id``, ``group`` (``n9_lib.class_group``), the raw PS1 columns, ``t_g`` (the LS
    ``mw_transmission_g``) and ``has_ps1``.  Returns the frame and ``meta`` (counts of the split, file SHA-256).  Duplicated keys or ids, or a disagreeing ``truth_class``, stop the tool."""
    refuse_forbidden(truth_csv)
    refuse_forbidden(features_dir)
    gt = pd.read_csv(truth_csv, usecols=lambda c: c in ("specobjid", "benchmark_id", "z", "truth_class"), low_memory=False)
    if gt.benchmark_id.duplicated().any():
        raise ValueError(f"{truth_csv}: benchmark_id is not unique")
    split = FS.assign(gt, TRUTH_TABLE, split_path)
    counts = {k: int((split == k).sum()) for k in FS.NAMES}
    table = pd.DataFrame({"benchmark_id": gt.benchmark_id.astype(str), "split": split.to_numpy()})
    train = gt[split.eq("train").to_numpy()].copy()
    train["benchmark_id"] = train.benchmark_id.astype(str)
    cv_folds.reject_split_ids(train.benchmark_id, table, allowed=("train",))  # the guard of the fusion fit: a calibration / test / unknown id cannot be in the frame
    ids = set(train.benchmark_id)

    def read_features(name: str, cols: list) -> pd.DataFrame:
        f = Path(features_dir) / name
        t = pd.read_csv(f, usecols=lambda c: c in ["benchmark_id", "truth_class"] + cols, low_memory=False)
        t["benchmark_id"] = t.benchmark_id.astype(str)
        t = t[t.benchmark_id.isin(ids)]
        if t.benchmark_id.duplicated().any():
            raise ValueError(f"{f}: {int(t.benchmark_id.duplicated().sum())} duplicated benchmark_id among the train rows")
        return t

    ps1 = read_features("panstarrs1_trd.csv.gz", PS1_COLS)
    ls = read_features("desi_legacy_trd.csv.gz", ["mw_transmission_g"])
    out = train[["benchmark_id", "truth_class", "z"]].merge(ps1.drop(columns=["truth_class"], errors="ignore").assign(has_ps1=True), on="benchmark_id", how="left").merge(
        ls[["benchmark_id", "mw_transmission_g"]].rename(columns={"mw_transmission_g": "t_g"}), on="benchmark_id", how="left")  # fmt: skip
    out["has_ps1"] = out.has_ps1.fillna(False).astype(bool)
    if "truth_class" in ps1.columns:  # the feature files carry their own copy of the truth class: it must agree with the truth table for the same id
        m = ps1[["benchmark_id", "truth_class"]].merge(train[["benchmark_id", "truth_class"]], on="benchmark_id", suffixes=("_f", "_t"))
        disagree = int((m.truth_class_f.astype(str) != m.truth_class_t.astype(str)).sum())
        if disagree:
            raise ValueError(f"{disagree} train rows have another truth_class in panstarrs1_trd than in the truth table")
    out["group"] = [N.class_group(c, z) for c, z in zip(out.truth_class, out.z)]
    meta = dict(split_counts=counts, n_train=int(len(train)), n_with_ps1_row=int(out.has_ps1.sum()), n_with_ls_transmission=int(pd.to_numeric(out.t_g, errors="coerce").notna().sum()),
                files={k: hashlib.sha256(Path(v).read_bytes()).hexdigest() for k, v in (("truth", truth_csv), ("panstarrs1_trd", Path(features_dir) / "panstarrs1_trd.csv.gz"), ("desi_legacy_trd", Path(features_dir) / "desi_legacy_trd.csv.gz"))})  # fmt: skip
    return out, meta


def bench_tables(frame: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """The report tables of the SDSS train sample from ``load_bench``'s frame: input counts, pass counts (all objects with the cut's inputs, and the common subset that has an E(B-V)), switches, sensitivities."""
    p = N.prepare(frame)
    flags = N.all_flags(p, frame["t_g"])
    g = frame["group"].reset_index(drop=True)
    flags = flags.reset_index(drop=True)
    inputs = pd.DataFrame([dict(group=gr, n_train=int((g == gr).sum()), n_with_ps1_row=int(frame.has_ps1.reset_index(drop=True)[g == gr].sum()), n_inputs_c0=int(flags.in_c0[g == gr].sum()),
                                n_inputs_c1=int(flags.in_c1[g == gr].sum()), n_ebv=int((flags.in_c1 & flags.ebv.notna())[g == gr].sum()), n_inputs_c3=int(flags.in_c3[g == gr].sum()))
                           for gr in N.order_groups(g)])  # fmt: skip
    common = flags.in_c3.to_numpy()
    sens_rows = []
    for name, changed in N.SENSITIVITIES:
        for c in changed:
            col = f"{c}_{name}"
            for gr in N.order_groups(g):
                sel = (g == gr).to_numpy() & flags[f"in_{c}"].to_numpy()
                k_main, k_sens = int(flags.loc[sel, c].sum()), int(flags.loc[sel, col].sum())
                sens_rows.append(dict(sensitivity=name, cut=N.CUT_NAMES[c], group=gr, n_inputs=int(sel.sum()), n_pass_main=k_main, n_pass_sensitivity=k_sens, same=bool(k_main == k_sens), changed_objects=int((flags.loc[sel, c] != flags.loc[sel, col]).sum())))  # fmt: skip
    return dict(
        inputs=inputs,
        passes=N.pass_table(frame.reset_index(drop=True), flags, g),
        passes_common=N.pass_table(frame.reset_index(drop=True)[common], flags[common].reset_index(drop=True), g[common].reset_index(drop=True)),
        switches=N.switch_table(flags, g),
        sensitivities=pd.DataFrame(sens_rows),
    )


def cmd_bench(a) -> int:
    t0 = RI.start()
    frame, meta = load_bench(Path(a.truth), Path(a.features))
    tables = bench_tables(frame)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    for k, t in tables.items():
        t.to_csv(out / f"bench_{k}.csv", index=False)
    (out / "bench_meta.json").write_text(json.dumps(meta, indent=1, sort_keys=True), encoding="utf-8")
    RI.write(out, inputs=[a.truth, Path(a.features) / "panstarrs1_trd.csv.gz", Path(a.features) / "desi_legacy_trd.csv.gz"], t0=t0, note="N9 bench: PS1-QSO-HIZ-001 four cuts on the TRAIN split of the SDSS benchmark",
             extra=dict(tool_sha256={f: hashlib.sha256((HERE / f).read_bytes()).hexdigest() for f in ("n9_lib.py", "n9_measure.py")}, n_train=meta["n_train"]))  # fmt: skip
    return 0


# ---- fire: counts without truth on the two raw sets ------------------------------------------------------------------------------------------------------------------------------------
def arm_of(set_name: str, cone: str) -> str:
    for arm, prefix in SET_SCOPES.get(set_name, ()):
        if cone.startswith(prefix):
            return arm
    return "all cones"


def link_ps1_ls(assoc: pd.DataFrame, ps1: pd.DataFrame, ls: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """The raw PS1 rows with the ``object_id`` of their stage-1 group and ``t_g`` = ``mw_transmission_g`` of the Legacy Surveys row of that group (NaN when the group has none or the value is missing).

    ``assoc``: the stage-1 table (columns ``object_id``, ``catalog``, ``catalog_object_id``); ``ps1`` / ``ls``: the raw tables (``catalog_object_id`` text key).  A PS1 row the stage-1 table does not list gets no
    group (counted in ``n_ps1_not_in_assoc``); a group with two LS rows takes the first by raw order (counted in ``n_groups_multi_ls``: the premise of one row per catalogue per group predicts 0)."""
    a = assoc[["object_id", "catalog", "catalog_object_id"]].astype(str)
    pa = a[a.catalog == PS1_LABEL].drop_duplicates("catalog_object_id")[["object_id", "catalog_object_id"]]
    la = a[a.catalog == LS_LABEL][["object_id", "catalog_object_id"]].rename(columns={"catalog_object_id": "ls_id"})
    n_multi = int(la.object_id.duplicated().sum())
    la = la.drop_duplicates("object_id")
    lt = ls[["catalog_object_id", "mw_transmission_g"]].astype({"catalog_object_id": str}).drop_duplicates("catalog_object_id").rename(columns={"catalog_object_id": "ls_id", "mw_transmission_g": "t_g"})
    p = ps1.assign(catalog_object_id=ps1.catalog_object_id.astype(str)).merge(pa, on="catalog_object_id", how="left").merge(la, on="object_id", how="left").merge(lt, on="ls_id", how="left")
    return p, dict(n_ps1_not_in_assoc=int(p.object_id.isna().sum()), n_groups_multi_ls=n_multi, n_ps1_with_ls_group=int(p.ls_id.notna().sum()))


def read_raw_ps1_ls(raw_dir: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    """The cone's raw PS1 table (columns of ``PS1_COLS`` plus ``catalog_object_id``, ``objID``) and LS table (``catalog_object_id``, ``mw_transmission_g``); a missing LS file gives an empty frame."""
    refuse_forbidden(raw_dir)
    fp = sorted(Path(raw_dir).glob("panstarrs1_*.csv"))
    if len(fp) != 1:
        raise RuntimeError(f"{raw_dir}: expected one panstarrs1_*.csv, found {len(fp)}")
    ps1 = pd.read_csv(fp[0], usecols=lambda c: c in PS1_COLS + ["catalog_object_id", "objID", "ra", "dec"], dtype={"catalog_object_id": str, "objID": str}, low_memory=False)
    fl = sorted(Path(raw_dir).glob("desi_legacy_*.csv"))
    if fl:
        ls = pd.read_csv(fl[0], usecols=lambda c: c in ("catalog_object_id", "mw_transmission_g"), dtype={"catalog_object_id": str}, low_memory=False)
        if "mw_transmission_g" not in ls.columns:
            ls["mw_transmission_g"] = np.nan
    else:
        ls = pd.DataFrame({"catalog_object_id": pd.Series(dtype=str), "mw_transmission_g": pd.Series(dtype=float)})
    return ps1, ls


def centre_rows(ps1: pd.DataFrame, ra0: float, dec0: float, radius_arcsec: float) -> pd.Series:
    """True for the PS1 rows within ``radius_arcsec`` of the cone centre (flat-sky offsets, right ascension wrapped; a row without a position is never within; radius 0 = no row)."""
    if radius_arcsec <= 0 or "ra" not in ps1.columns or "dec" not in ps1.columns:
        return pd.Series(False, index=ps1.index)
    ra, dec = pd.to_numeric(ps1["ra"], errors="coerce"), pd.to_numeric(ps1["dec"], errors="coerce")
    dra = ((ra - ra0 + 180.0) % 360.0 - 180.0) * np.cos(np.radians(dec0))
    sep = np.hypot(dra, dec - dec0) * 3600.0
    return (sep <= radius_arcsec).fillna(False)


FLAG_COLS = ["in_c0", "in_c1", "in_c2", "in_c3", "c0", "c1", "c2", "c3", "c2_quad", "c3_quad", "c3_rg3237", "c3_idered"]


def measure_cone(job: dict) -> dict:
    """One cone: stage 1 offline, the link, the cuts.  ``job``: set, name, ra, dec, radius, raw, scratch, v2.  Returns the per-object flags (no truth, no position), the cone row and the cap records."""
    import n1_chance_match as NC  # noqa: E402  (the offline stage-1 runner of the N1 tool; imported here so that the pure modules do not need it)
    import n1n3_measure as M  # noqa: E402

    name, v2_root = job["name"], Path(job["v2"])
    scratch = Path(job["scratch"]) / name
    shutil.rmtree(scratch, ignore_errors=True)
    scratch.mkdir(parents=True)
    cap = scratch / "cap.jsonl"
    raw_dir = M.find_raw_dir(Path(job["raw"]))
    sj = json.loads((raw_dir / "search.json").read_text(encoding="utf-8"))
    if abs(float(sj["ra"]) - job["ra"]) > 1e-6 or abs(float(sj["dec"]) - job["dec"]) > 1e-6 or abs(float(sj["radius_arcmin"]) - job["radius"]) > 1e-9:
        raise M.RunStopped(f"{name}: the cone list and search.json disagree ({job['ra']}, {job['dec']}, {job['radius']} vs {sj})")
    ps1, ls = read_raw_ps1_ls(raw_dir)
    secs = NC.run_stage1(v2_root, raw_dir, scratch / "s1", cap)
    assoc = pd.read_csv(scratch / "s1" / "source_association.csv", usecols=["object_id", "catalog", "catalog_object_id"], dtype=str, keep_default_na=False)
    linked, link_info = link_ps1_ls(assoc, ps1, ls)
    flags = N.all_flags(N.prepare(linked), linked["t_g"])
    obj = pd.concat([linked[["catalog_object_id"]].reset_index(drop=True), flags[FLAG_COLS].reset_index(drop=True)], axis=1).assign(cone=name)
    centre = centre_rows(linked, job["ra"], job["dec"], float(job.get("centre_arcsec", 0.0))).reset_index(drop=True)
    obj = obj[~centre]  # the object at the cone centre is not counted (the flags of these rows are never written)
    caps = M.read_cap_lines(cap)
    shutil.rmtree(scratch, ignore_errors=True)
    cone = dict(cone=name, arm=arm_of(job["set"], name), ra=job["ra"], dec=job["dec"], radius_arcmin=job["radius"], n_ps1_rows=int(len(ps1)), n_ps1_objid_duplicated=int(ps1.objID.duplicated().sum()) if "objID" in ps1 else 0,
                n_ls_rows=int(len(ls)), has_ls_rows=bool(len(ls) > 0), n_centre_excluded=int(centre.sum()), seconds_stage1=secs, **link_info)  # fmt: skip
    return dict(cone=cone, objects=obj, caps=caps)


def cmd_fire(a) -> int:
    import n1n3_measure as M  # noqa: E402

    M.require_isolated_network()
    t0 = RI.start()
    refuse_forbidden(a.raw_root)
    regions = M.load_regions(a.regions, a.radius)
    if a.only:
        regions = regions[regions.name.isin(a.only)]
    scratch = Path(a.scratch)
    scratch.mkdir(parents=True, exist_ok=True)
    centre_arcsec = CENTRE_EXCLUDE_ARCSEC.get(a.set, 0.0) if a.centre_exclude_arcsec is None else a.centre_exclude_arcsec
    jobs = [dict(set=a.set, name=r["name"], ra=float(r["ra"]), dec=float(r["dec"]), radius=float(r["r"]), raw=str(Path(a.raw_root) / r["name"]), scratch=str(scratch / "cones"), v2=str(V2), centre_arcsec=centre_arcsec)
            for _, r in regions.iterrows()]  # fmt: skip
    if not jobs:
        raise M.RunStopped("no cone to measure")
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
    pd.concat([r["objects"] for r in results], ignore_index=True).to_csv(out / "objects.csv.gz", index=False)
    caps = [c for r in results for c in r["caps"]]
    proof = dict(n_cap_records=len(caps), n_runs_expected=len(results), cap_values=sorted({c.get("cap") for c in caps}), sent_total=int(sum(c.get("sent", 0) for c in caps)), any_stopped=any(c.get("stopped") for c in caps),
                 network_interfaces=M.require_isolated_network())  # fmt: skip
    (out / "offline_proof.json").write_text(json.dumps(proof, indent=1, sort_keys=True), encoding="utf-8")
    (out / "selection_header.txt").write_text(M.selection_line(a.set, regions, a.selection) + "\n", encoding="utf-8")
    RI.write(out, inputs=[a.regions] + ([a.raw_tar] if a.raw_tar else []), t0=t0, note=f"N9 fire counts, set {a.set}: stage 1 per cone + PS1 rule cuts, offline, no truth", env={"V2_HTTP_CAP": "1", "PYTHONHASHSEED": "0"}, replace_env=True,
             extra=dict(tool_sha256={f: hashlib.sha256((HERE / f).read_bytes()).hexdigest() for f in ("n9_lib.py", "n9_measure.py")}, n_cones=len(results), sent_total=proof["sent_total"], centre_exclude_arcsec=centre_arcsec))  # fmt: skip
    print("offline proof:", json.dumps({k: v for k, v in proof.items() if k != "network_interfaces"}), flush=True)
    return 0 if proof["sent_total"] == 0 and proof["n_cap_records"] == len(results) else 1


# ---- report on the fire tables ----------------------------------------------------------------------------------------------------------------------------------------------------------------
def scopes_of(set_name: str, cones: pd.DataFrame) -> list[dict]:
    """The scopes the counts are reported for (never pooled across scopes with different samples): name, the cones in it, and whether the dereddened cut is evaluated there.  ``rless_third``: arm A, arm B.
    ``lowlat_cal``: all cones (c3 not evaluated: 152 of 169 cones have no LS rows), the cones with LS rows (c3 evaluated; written ``n/N 원뿔``), the cones without."""
    n_all = len(cones)
    if set_name == "rless_third":
        return [dict(name=arm, cones=cones[cones.arm == arm].cone.tolist(), c3=True, note="") for arm, _ in SET_SCOPES["rless_third"]]
    has = cones[cones.has_ls_rows.astype(bool)].cone.tolist()
    no = cones[~cones.has_ls_rows.astype(bool)].cone.tolist()
    return [dict(name="all cones", cones=cones.cone.tolist(), c3=False, note=f"c3 only in the {len(has)}/{n_all} cones with LS rows"),
            dict(name=f"cones with LS rows ({len(has)}/{n_all} 원뿔)", cones=has, c3=True, note=""),
            dict(name=f"cones without LS rows ({len(no)}/{n_all} 원뿔)", cones=no, c3=False, note="no LS row: c3 not evaluated")]  # fmt: skip


def count_table(objects: pd.DataFrame, cones: pd.DataFrame, set_name: str) -> dict[str, pd.DataFrame]:
    """Counts per scope and cut: PS1 rows (``n_ps1_rows``), rows with the cut's inputs (``n_inputs``), rows it fires on (``n_fire``); the rows that have an E(B-V) and the shares without; the common subset
    (rows with the inputs of c3) for c1, c2, c3 side by side; the sensitivities.  No per-cone or per-object value is written."""
    rows, common, sens, ebv = [], [], [], []
    for sc in scopes_of(set_name, cones):
        o = objects[objects.cone.isin(sc["cones"])]
        sub = cones[cones.cone.isin(sc["cones"])]
        n_rows = int(sub.n_ps1_rows.sum() - (sub.n_centre_excluded.sum() if "n_centre_excluded" in sub.columns else 0))  # the rows that are counted: PS1 rows minus those at a cone centre
        for c in N.CUTS:
            if c == "c3" and not sc["c3"]:
                rows.append(dict(scope=sc["name"], cut=N.CUT_NAMES[c], n_cones=len(sc["cones"]), n_ps1_rows=n_rows, n_inputs=np.nan, n_fire=np.nan, note=sc["note"] or "not evaluated"))
                continue
            rows.append(dict(scope=sc["name"], cut=N.CUT_NAMES[c], n_cones=len(sc["cones"]), n_ps1_rows=n_rows, n_inputs=int(o[f"in_{c}"].sum()), n_fire=int(o[c].sum()), note=sc["note"]))
        n_in1 = int(o.in_c1.sum())
        n_e = int(o.in_c3.sum())
        ebv.append(dict(scope=sc["name"], n_ps1_rows=n_rows, n_inputs_c1=n_in1, n_with_ebv=n_e, share_without_ebv=(1 - n_e / n_in1) if n_in1 else np.nan, note=sc["note"]))
        if sc["c3"]:
            s = o[o.in_c3]
            common.append(dict(scope=sc["name"], n_common=int(len(s)), fire_c1=int(s.c1.sum()), fire_c2=int(s.c2.sum()), fire_c3=int(s.c3.sum()), fire_c0=int(s.c0.sum())))
            for name, changed in N.SENSITIVITIES:
                for c in changed:
                    sub = o[o[f"in_{c}"]]
                    sens.append(dict(scope=sc["name"], sensitivity=name, cut=N.CUT_NAMES[c], n_inputs=int(len(sub)), n_fire_main=int(sub[c].sum()), n_fire_sensitivity=int(sub[f"{c}_{name}"].sum()),
                                     same=bool(sub[c].sum() == sub[f"{c}_{name}"].sum())))  # fmt: skip
        else:
            for name, changed in N.SENSITIVITIES:
                for c in changed:
                    if c == "c3":
                        continue
                    sub = o[o[f"in_{c}"]]
                    sens.append(dict(scope=sc["name"], sensitivity=name, cut=N.CUT_NAMES[c], n_inputs=int(len(sub)), n_fire_main=int(sub[c].sum()), n_fire_sensitivity=int(sub[f"{c}_{name}"].sum()),
                                     same=bool(sub[c].sum() == sub[f"{c}_{name}"].sum())))  # fmt: skip
    return dict(fire_counts=pd.DataFrame(rows), fire_ebv=pd.DataFrame(ebv), fire_common=pd.DataFrame(common), fire_sensitivities=pd.DataFrame(sens))


def cmd_report(a) -> int:
    t0 = RI.start()
    out = Path(a.out)
    cones = pd.read_csv(out / "cones.csv")
    objects = pd.read_csv(out / "objects.csv.gz", dtype={"catalog_object_id": str})
    tables = count_table(objects, cones, a.set)
    rep = out / "report"
    rep.mkdir(exist_ok=True)
    for k, t in tables.items():
        t.to_csv(rep / f"{k}.csv", index=False)
    link = dict(n_cones=int(len(cones)), n_ps1_rows=int(cones.n_ps1_rows.sum()), n_ps1_not_in_assoc=int(cones.n_ps1_not_in_assoc.sum()), n_groups_multi_ls=int(cones.n_groups_multi_ls.sum()),
                n_centre_rows_excluded=int(cones.n_centre_excluded.sum()) if "n_centre_excluded" in cones.columns else 0, n_ps1_objid_duplicated_within_cones=int(cones.n_ps1_objid_duplicated.sum()), n_objects_rows=int(len(objects)), objid_text_duplicated_across_cones=int(objects.catalog_object_id.duplicated().sum()))  # fmt: skip
    (rep / "link_facts.json").write_text(json.dumps(link, indent=1, sort_keys=True), encoding="utf-8")
    RI.write(rep, inputs=[out / "cones.csv", out / "objects.csv.gz"], t0=t0, note=f"N9 report, set {a.set}")
    return 0


# ---- check: identity against the checkout's own pipeline, before any value ----------------------------------------------------------------------------------------------------------------
RULE_ID = "PS1-QSO-HIZ-001"
DERIVED = {"gr": "ps1_g_r_color", "ri": "ps1_r_i_color", "iz": "ps1_i_z_color", "er": "ps1_r_psf_mag_err", "ei": "ps1_i_psf_mag_err", "pk": "ps1_i_psf_minus_kron"}  # my column -> the stage-3 column it must equal


def same_values(a: pd.Series, b: pd.Series, tol: float = 1e-9) -> pd.Series:
    """Element-wise equality of two numeric series where NaN equals NaN (``True`` = the same)."""
    a, b = pd.to_numeric(a, errors="coerce").astype(float), pd.to_numeric(b, errors="coerce").astype(float)
    both_nan = a.isna() & b.isna()
    return both_nan | ((a - b).abs() <= tol)


def hit_in_evidence(evidence_json) -> bool:
    """The object's stage-4 evidence list holds a QSO item of PS1-QSO-HIZ-001."""
    try:
        items = json.loads(evidence_json) if isinstance(evidence_json, str) and evidence_json else []
    except ValueError:
        return False
    return any(isinstance(e, dict) and e.get("rule_id") == RULE_ID and e.get("class") == "QSO" for e in items)


def compare_with_pipeline(ps1: pd.DataFrame, ls: pd.DataFrame, work: Path) -> dict:
    """Compare what this tool computes for one cone with the stage-3 / stage-4 tables of the checkout's own full pipeline run in ``work``.  Counts mismatches only (no hit or fire count is written)."""
    feat_cols = ["object_id", "pan_starrs1_dr2_meanobject__catalog_object_id", "pan_starrs1_dr2_meanobject__iMeanPSFMag", "association_confidence__pan_starrs1_dr2_meanobject",
                 "desi_legacy_surveys_dr10__mw_transmission_g", *DERIVED.values()]  # fmt: skip
    feat = pd.read_csv(work / "features.csv", usecols=lambda c: c in feat_cols, dtype={"object_id": str, "pan_starrs1_dr2_meanobject__catalog_object_id": str}, low_memory=False)
    feat = feat[feat["pan_starrs1_dr2_meanobject__catalog_object_id"].notna()].rename(columns={"pan_starrs1_dr2_meanobject__catalog_object_id": "catalog_object_id"})
    ev = pd.read_csv(work / "evidence.csv", usecols=["object_id", "evidence_json"], dtype={"object_id": str})
    assoc = pd.read_csv(work / "source_association.csv", usecols=["object_id", "catalog", "catalog_object_id"], dtype=str, keep_default_na=False)
    linked, _ = link_ps1_ls(assoc, ps1, ls)
    flags = N.all_flags(N.prepare(linked), linked["t_g"])
    mine = pd.concat([linked[["catalog_object_id"]].reset_index(drop=True), N.prepare(linked).reset_index(drop=True), flags[["c1", "c0"]].reset_index(drop=True), linked[["t_g"]].reset_index(drop=True)], axis=1)
    m = mine.merge(feat, on="catalog_object_id", how="left", suffixes=("", "_pipe")).merge(ev, on="object_id", how="left")
    in_pipe = m["object_id"].notna()
    res = dict(n_ps1_rows=int(len(mine)), n_in_pipeline_features=int(in_pipe.sum()), n_not_in_pipeline_features=int((~in_pipe).sum()))
    for mine_col, pipe_col in DERIVED.items():
        res[f"mismatch_{mine_col}"] = int((~same_values(m.loc[in_pipe, mine_col], m.loc[in_pipe, pipe_col])).sum())
    res["mismatch_imag"] = int((~same_values(m.loc[in_pipe, "imag"], m.loc[in_pipe, "pan_starrs1_dr2_meanobject__iMeanPSFMag"])).sum()) if "pan_starrs1_dr2_meanobject__iMeanPSFMag" in m else -1
    res["mismatch_t_g"] = int((~same_values(m.loc[in_pipe, "t_g"], m.loc[in_pipe, "desi_legacy_surveys_dr10__mw_transmission_g"])).sum()) if "desi_legacy_surveys_dr10__mw_transmission_g" in m else -1
    arel = pd.to_numeric(m.get("association_confidence__pan_starrs1_dr2_meanobject"), errors="coerce")
    pred = m["c1"].astype(bool) & ~(arel == 0)  # emit() drops an item whose effective score is 0: a zero association confidence silences the hit
    got = m["evidence_json"].map(hit_in_evidence).astype(bool)
    res["mismatch_hit_c1"] = int((pred[in_pipe] != got[in_pipe]).sum())
    res["n_zero_association_confidence"] = int((arel[in_pipe] == 0).sum())
    return res


def check_cone(job: dict) -> dict:
    import n1_chance_match as NC  # noqa: E402
    import n1n3_measure as M  # noqa: E402

    name, v2_root = job["name"], Path(job["v2"])
    scratch = Path(job["scratch"]) / name
    shutil.rmtree(scratch, ignore_errors=True)
    scratch.mkdir(parents=True)
    cap = scratch / "cap.jsonl"
    raw_dir = M.find_raw_dir(Path(job["raw"]))
    ps1, ls = read_raw_ps1_ls(raw_dir)
    M.run_pipeline(v2_root, raw_dir, job["ra"], job["dec"], job["radius"], scratch / "B", cap)
    NC.run_stage1(v2_root, raw_dir, scratch / "s1", cap)
    stage1 = M.cell_diff(scratch / "B" / "source_association.csv", scratch / "s1" / "source_association.csv")
    res = compare_with_pipeline(ps1, ls, scratch / "B")
    res.update(cone=name, stage1_identical=bool(stage1.get("identical", stage1.get("n_diff_cells", 1) == 0)), raw_columns_ok=bool(set(PS1_COLS) <= set(pd.read_csv(sorted(raw_dir.glob("panstarrs1_*.csv"))[0], nrows=0).columns)))
    res["caps"] = M.read_cap_lines(cap)
    shutil.rmtree(scratch, ignore_errors=True)
    return res


def check_verdict(results: list[dict], proof: dict) -> tuple[bool, list[str]]:
    """``all_ok`` of the identity check and the names of the mismatching columns: every ``mismatch_*`` count is 0 (a ``-1`` = column missing is a failure too), stage 1 is cell-identical to the pipeline's,
    the raw columns exist, every PS1 row is in the pipeline's features, and the cap records show 0 requests sent and no stop."""
    mism = [k for r in results for k, v in r.items() if k.startswith("mismatch_") and v != 0]
    ok = not mism and all(r["stage1_identical"] and r["raw_columns_ok"] and r["n_not_in_pipeline_features"] == 0 for r in results) and proof["sent_total"] == 0 and not proof["any_stopped"]
    return bool(ok), mism


def cmd_check(a) -> int:
    import n1n3_measure as M  # noqa: E402

    M.require_isolated_network()
    t0 = RI.start()
    refuse_forbidden(a.raw_root)
    regions = M.load_regions(a.regions, a.radius)
    regions = regions[regions.name.isin(a.cones)]
    if len(regions) != len(a.cones):
        raise M.RunStopped(f"cones {a.cones} not all in {a.regions}")
    scratch = Path(a.scratch)
    jobs = [dict(name=r["name"], ra=float(r["ra"]), dec=float(r["dec"]), radius=float(r["r"]), raw=str(Path(a.raw_root) / r["name"]), scratch=str(scratch / "cones"), v2=str(V2)) for _, r in regions.iterrows()]
    results = [check_cone(j) for j in jobs]
    caps = [c for r in results for c in r.pop("caps")]
    proof = dict(n_cap_records=len(caps), sent_total=int(sum(c.get("sent", 0) for c in caps)), any_stopped=any(c.get("stopped") for c in caps))
    ok, mism = check_verdict(results, proof)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "check_result.json").write_text(json.dumps(dict(all_ok=bool(ok), cones=results, offline_proof=proof, mismatching_columns=mism), indent=1, sort_keys=True), encoding="utf-8")
    RI.write(out, inputs=[a.regions], t0=t0, note="N9 identity check against the full pipeline (stage 3 columns, stage 4 hits, LS link)", env={"V2_HTTP_CAP": "1", "PYTHONHASHSEED": "0"}, replace_env=True,
             extra=dict(tool_sha256={f: hashlib.sha256((HERE / f).read_bytes()).hexdigest() for f in ("n9_lib.py", "n9_measure.py")}, all_ok=bool(ok)))  # fmt: skip
    print("check all_ok:", ok)
    return 0 if ok else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("bench")
    b.add_argument("--truth", required=True)
    b.add_argument("--features", required=True)
    b.add_argument("--out", required=True)
    f = sub.add_parser("fire")
    f.add_argument("--set", required=True, choices=["rless_third", "lowlat_cal"])
    f.add_argument("--raw-root", required=True)
    f.add_argument("--regions", required=True)
    f.add_argument("--radius", type=float, default=None)
    f.add_argument("--out", required=True)
    f.add_argument("--scratch", required=True)
    f.add_argument("--jobs", type=int, default=4)
    f.add_argument("--only", nargs="*")
    f.add_argument("--centre-exclude-arcsec", type=float, default=None, help="PS1 rows this close to the cone centre are not counted (default: 2 for lowlat_cal, 0 for rless_third)")
    f.add_argument("--selection", required=True)
    f.add_argument("--raw-tar", default=None)
    c = sub.add_parser("check")
    c.add_argument("--raw-root", required=True)
    c.add_argument("--regions", required=True)
    c.add_argument("--radius", type=float, default=None)
    c.add_argument("--out", required=True)
    c.add_argument("--scratch", required=True)
    c.add_argument("--cones", nargs="+", required=True)
    r = sub.add_parser("report")
    r.add_argument("--set", required=True, choices=["rless_third", "lowlat_cal"])
    r.add_argument("--out", required=True)
    a = ap.parse_args()
    return {"bench": cmd_bench, "fire": cmd_fire, "report": cmd_report, "check": cmd_check}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
