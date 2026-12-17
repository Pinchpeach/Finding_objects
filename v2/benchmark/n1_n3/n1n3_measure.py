#!/usr/bin/env python3
"""N1 / N3 measurement on a stored raw set, offline.  Definition: ``v2/MEASURE_DRAFT_N1_N3_2026-12-17.md`` (research-direction branch, 4th edition ``a7f64f26``); how it is read: ``OPERATIONAL_DEFINITIONS.md``.

    unshare -n python n1n3_measure.py run --set rless_third --raw-root DIR --regions regions_third.csv --radius 4 --out OUT --scratch SCR [--jobs 4]
    unshare -n python n1n3_measure.py n1cf --set rless_third ... (the N1 counterfactual pass; only after ``run`` and only when the 0.1 % rule of the definition does not say "do not")
    python n1n3_measure.py ab-n3 --fields-root DIR --out OUT            (stored final tables of sets A/B: N3 report 1 from the Qflg letters)

What ``run`` does for every cone of the set (one child process per pipeline run, the checkout's ``pipeline.py --raw-dir`` unchanged):
  1. the baseline run (B); N1 reports 1-4 from its stage-1 table and final table; N3 reports 1, 2 (replay with call-site counters), 4;
  2. the N3 counterfactual: a copy of the raw folder in which every 2MASS upper-limit band (PSC ``Qflg`` letter U; AllWISE-attached 2MASS value without error) has its magnitude blanked, the pipeline run
     again (C), and the two final tables compared (N3 report 3);
  3. the small tables go to memory, everything else of the cone is deleted.
``n1cf``: for the cones that have pairs M_out, the same pipeline from a MEASUREMENT COPY of ``v2/`` in which ``01_source_association.py`` also applies the cut from the anchor's side to optical rows
(the copy is made and patched by this tool from the checkout; main is not touched).

Offline proof: the tool REFUSES to start unless the network namespace has no interface but ``lo`` (``unshare -n``; ``/proc/self/net/dev``), every pipeline is started with ``V2_HTTP_CAP=1`` and
``V2_HTTP_CAP_FILE`` through ``_child_pipeline.py`` (the request counter of ``Get_data/throttle.py`` installed), and the cap records are summed into ``offline_proof.json`` (runs, sent == 0).
"""

from __future__ import annotations

import argparse
import concurrent.futures as cf
import hashlib
import json
import math
import os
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
REPO = V2.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(BENCH))
import n1n3_lib as L  # noqa: E402
import n1n3_replay as R  # noqa: E402
import run_info as RI  # noqa: E402

CHILD = HERE / "_child_pipeline.py"
PROC_NET_DEV = "/proc/self/net/dev"
CF_COPY_EXCLUDE = ("benchmark", "app", "document", "__pycache__", "rawdata", "legacy")
# the one change of the N1 counterfactual (measurement copy only; the text is asserted to occur once, as in a mutation test)
CF_OLD = '''                if det["catalog"] in _MAX_NSEP and result["normalized_separation"] > _MAX_NSEP[det["catalog"]]:
                    result["accepted"] = False
'''
CF_NEW = CF_OLD + '''                # N1 COUNTERFACTUAL (measurement copy only, not in main): the cut also from the anchor's side, for optical rows
                _anchor_cat = group["anchor"].get("catalog")
                if (
                    det["catalog"] in ("DESI Legacy Surveys DR10", "SDSS DR18 PhotoObj", "Pan-STARRS1 DR2 MeanObject")
                    and _anchor_cat in _MAX_NSEP
                    and result["normalized_separation"] is not None
                    and result["normalized_separation"] > _MAX_NSEP[_anchor_cat]
                ):
                    result["accepted"] = False
'''


class RunStopped(RuntimeError):
    pass


# ---- offline guard ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------
def parse_net_dev(text: str) -> list[str]:
    lines = text.splitlines()
    if len(lines) < 2 or not lines[0].lstrip().startswith("Inter-") or "face" not in lines[1]:
        raise RunStopped(f"{PROC_NET_DEV} has no recognised header: the network namespace cannot be checked")
    names = []
    for line in lines[2:]:
        if not line.strip():
            continue
        if ":" not in line:
            raise RunStopped(f"{PROC_NET_DEV} has a line that is not 'name: counters' ({line!r}): the network namespace cannot be checked")
        names.append(line.split(":", 1)[0].strip())
    return sorted(names)


def require_isolated_network(read=None) -> list[str]:
    try:
        text = (read or (lambda: Path(PROC_NET_DEV).read_text(encoding="utf-8")))()
    except (OSError, UnicodeDecodeError) as exc:
        raise RunStopped(f"cannot read {PROC_NET_DEV} ({exc}): the network namespace cannot be checked") from exc
    names = parse_net_dev(text)
    extra = [n for n in names if n != "lo"]
    if extra:
        raise RunStopped(f"network interfaces {extra} exist in this namespace: start the tool with `unshare -n` (the measurement is offline by definition)")
    return names


# ---- pipeline runs --------------------------------------------------------------------------------------------------------------------------------------------------------------------------
def clean_env(cap_file: Path) -> dict:
    env = {k: v for k, v in os.environ.items() if not k.startswith("V2_")}
    env.update(V2_HTTP_CAP="1", V2_HTTP_CAP_FILE=str(cap_file), PYTHONHASHSEED="0", PYTHONDONTWRITEBYTECODE="1")
    return env


def read_cap_lines(cap_file: Path) -> list[dict]:
    return [json.loads(x) for x in cap_file.read_text().splitlines() if x.strip()] if cap_file.exists() else []


def run_pipeline(v2_root: Path, raw_dir: Path, ra: float, dec: float, radius: float, work: Path, cap_file: Path) -> float:
    """One pipeline run, offline.  It must leave exactly one new line in ``cap_file`` with ``cap`` 1 and ``sent`` 0 (the request-0 proof is a record, not the absence of one): otherwise the tool stops."""
    n_before = len(read_cap_lines(cap_file))
    t0 = time.time()
    cmd = [sys.executable, str(CHILD), str(v2_root), "--raw-dir", str(raw_dir), "--ra", repr(float(ra)), "--dec", repr(float(dec)), "--radius", f"{radius:g}", "--work", str(work)]
    r = subprocess.run(cmd, env=clean_env(cap_file), capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(f"pipeline failed ({work}): exit {r.returncode}\n{r.stderr[-1500:]}")
    lines = read_cap_lines(cap_file)
    if len(lines) != n_before + 1:
        raise RunStopped(f"the run {work} left {len(lines) - n_before} request-cap records (expected 1): the request-0 proof is missing")
    rec = lines[-1]
    if rec.get("cap") != 1 or rec.get("sent") != 0 or rec.get("stopped"):
        raise RunStopped(f"the run {work} reports cap={rec.get('cap')} sent={rec.get('sent')} stopped={rec.get('stopped')}: not an offline run")
    return time.time() - t0


def find_raw_dir(cone_dir: Path) -> Path:
    raw = cone_dir / "raw"
    if any(raw.glob("*.csv")):
        return raw
    subs = sorted(p for p in raw.iterdir() if p.is_dir())
    if len(subs) != 1:
        raise RuntimeError(f"{raw}: expected the csv files or exactly one sub-folder, found {len(subs)} sub-folders")
    return subs[0]


# ---- reading the stage tables -----------------------------------------------------------------------------------------------------------------------------------------------------------------
ASSOC_COLS = ["detection_id", "catalog", "catalog_object_id", "ra", "dec", "object_id", "association_status", "normalized_separation", "match_separation_arcsec", "object_anchor_catalog", "object_ra", "object_dec"]
OBJ_NUM = [
    "ra", "dec", "std_mag__ls_r", "catalog_confidence_allwise",
    "2mass_psc__Jmag", "2mass_psc__Hmag", "2mass_psc__Kmag", "2mass_psc__e_Jmag", "2mass_psc__e_Hmag", "2mass_psc__e_Kmag",
    "allwise__Jmag", "allwise__Hmag", "allwise__Kmag", "allwise__e_Jmag", "allwise__e_Hmag", "allwise__e_Kmag",
]  # fmt: skip
OBJ_TXT = ["object_id", "parent_object_id", "primary_class", "desi_legacy_surveys_dr10__type", "2mass_psc__Qflg", "evidence_json", "catalogs", "subclass_code", "subclass_tags"]


def read_assoc(work: Path) -> pd.DataFrame:
    return pd.read_csv(work / "source_association.csv", usecols=lambda c: c in ASSOC_COLS, dtype={"catalog_object_id": str, "detection_id": str, "object_id": str}, low_memory=False)


def read_final_str(work: Path) -> pd.DataFrame:
    """The whole final table as text (for the exact cell-by-cell comparison of two runs) with the empty cells empty."""
    return pd.read_csv(work / "classified_objects.csv", dtype=str, keep_default_na=False, low_memory=False)


def objects_view(fin: pd.DataFrame) -> pd.DataFrame:
    """The independent objects (no parent) with the columns the counts read, numbers as numbers."""
    top = fin[fin.get("parent_object_id", pd.Series("", index=fin.index)) == ""].copy()
    for c in OBJ_NUM:
        top[c] = pd.to_numeric(top[c], errors="coerce") if c in top else np.nan
    for c in OBJ_TXT:
        if c not in top:
            top[c] = ""
    top["wise_rule"] = top.evidence_json.str.contains(r'"rule_id"\s*:\s*"WISE-AGN-001"', regex=True)  # compact JSON in the stored tables (checked on a probe run), whitespace tolerated
    return top


def read_classifier_rows(work: Path, v2_root: Path) -> list[dict]:
    import importlib.util as iu

    spec = iu.spec_from_file_location("n1n3_table_io", v2_root / "Preprocess" / "table_io.py")
    tio = iu.module_from_spec(spec)
    spec.loader.exec_module(tio)
    return tio.read_table(work / "classifier_input.csv").to_dict("records")


# ---- the N3 counterfactual input ----------------------------------------------------------------------------------------------------------------------------------------------------------------
def blank_upper_limits(raw_dir: Path, dest: Path) -> dict:
    """A copy of ``raw_dir`` (symbolic links for every file but two) in which the magnitude of every 2MASS upper-limit band is empty: PSC ``Qflg`` letter U; AllWISE ``<b>mag`` present with ``e_<b>mag`` empty.

    Text is preserved (every cell read and written as text).  Returns the number of blanked cells per table and band."""
    dest.mkdir(parents=True, exist_ok=True)
    changed = {"twomass": {b: 0 for b in L.BANDS}, "allwise": {b: 0 for b in L.BANDS}}
    for f in sorted(raw_dir.iterdir()):
        target = dest / f.name
        kind = "twomass" if f.name.startswith("twomass_") and f.suffix == ".csv" else ("allwise" if f.name.startswith("allwise_") and f.suffix == ".csv" else None)
        if kind is None:
            os.symlink(f.resolve(), target)
            continue
        t = pd.read_csv(f, dtype=str, keep_default_na=False)
        for i, b in enumerate(L.BANDS):
            if kind == "twomass" and f"{b}mag" in t and "Qflg" in t:
                sel = t.Qflg.map(lambda s: len(s) > i and s[i] == "U") & (t[f"{b}mag"] != "")
            elif kind == "allwise" and f"{b}mag" in t and f"e_{b}mag" in t:
                sel = (t[f"{b}mag"] != "") & (t[f"e_{b}mag"] == "")
            else:
                continue
            changed[kind][b] += int(sel.sum())
            t.loc[sel, f"{b}mag"] = ""
        t.to_csv(target, index=False)
    return changed


# ---- one cone: baseline + N3 counterfactual ---------------------------------------------------------------------------------------------------------------------------------------------------------------
def thresholds_from(v2_root: Path) -> dict:
    return L.load_max_nsep(v2_root / "Preprocess" / "assoc_max_nsep.csv")


def centre_object(top: pd.DataFrame, groups: pd.DataFrame, ra0: float, dec0: float, max_arcsec: float = 2.0):
    """The object at the cone centre: among the independent objects within ``max_arcsec`` of it the one with most members (ties: nearest).  Position only; no class, no label is read."""
    d = np.hypot((top.ra - ra0) * np.cos(np.radians(dec0)), top.dec - dec0) * 3600.0
    near = top.assign(_sep=d)[d <= max_arcsec].merge(groups[["object_id", "n_members"]], on="object_id", how="left")
    if near.empty:
        return None
    return near.sort_values(["n_members", "_sep"], ascending=[False, True]).iloc[0].object_id


def measure_base(job: dict) -> dict:
    """Run for one cone: baseline, replay, N3 counterfactual.  ``job``: name, ra, dec, radius, raw (path), scratch (path), v2 (path), centre (bool), do_replay (bool)."""
    name, v2_root, scratch = job["name"], Path(job["v2"]), Path(job["scratch"]) / job["name"]
    shutil.rmtree(scratch, ignore_errors=True)
    scratch.mkdir(parents=True)
    cap = scratch / "cap.jsonl"
    raw_dir = find_raw_dir(Path(job["raw"]))
    wb = scratch / "B"
    t_b = run_pipeline(v2_root, raw_dir, job["ra"], job["dec"], job["radius"], wb, cap)
    thr = thresholds_from(v2_root)
    assoc = read_assoc(wb)
    fin = read_final_str(wb)
    top = objects_view(fin)
    groups = L.groups_table(assoc)
    m = L.m_rows(assoc, thr, groups)
    n1 = L.n1_counts(top, groups, m)
    l_gal, b_gal = L.galactic(job["ra"], job["dec"])
    cone = dict(cone=name, ra=job["ra"], dec=job["dec"], l=l_gal, b=b_gal, b_stratum=L.b_stratum(b_gal), radius_arcmin=job["radius"], **n1, seconds_baseline=t_b)

    o = top.merge(groups, on="object_id", how="left")
    o["in_ga"] = o.anchor.isin(L.ANCHOR_CATALOGS)
    m_out_ids = set(m[m.out & m.object_id.isin(top.object_id)].object_id)
    m_ids = set(m[m.object_id.isin(top.object_id)].object_id)
    o["has_m"] = o.object_id.isin(m_ids)
    o["has_m_out"] = o.object_id.isin(m_out_ids)
    o["ls_r_stratum"] = [L.bin_label(v, L.LS_R_STRATA) for v in o.std_mag__ls_r]
    o["ls_type"] = o.desi_legacy_surveys_dr10__type.replace("", "none (no LS row)")
    n3 = L.n3_frame(o)
    o = pd.concat([o.reset_index(drop=True), n3.reset_index(drop=True)], axis=1)
    o["cone"] = name
    o["b_stratum"] = cone["b_stratum"]
    if job.get("centre"):
        cid = centre_object(top, groups, job["ra"], job["dec"])
        o["is_centre"] = o.object_id == cid
    else:
        o["is_centre"] = False

    # replay (N3 report 2)
    replay_info = {}
    if job.get("do_replay", True):
        rep = R.Replayer(v2_root)
        axis = pd.read_csv(wb / "classified_objects.csv", usecols=lambda c: c == "object_id" or c in R.AXIS_COLUMNS, dtype={"object_id": str}, low_memory=False)  # typed like the in-memory table subclass.annotate saw
        rows = R.prepare_rows(read_classifier_rows(wb, v2_root), {r["object_id"]: r for r in axis.to_dict("records")})
        stored = {r["object_id"]: r for r in fin[[c for c in ("object_id", "subclass_code", "subclass_tags", "subclass_rule", "phenomenon_class", "phenomenon_status", "physical_status") if c in fin]].to_dict("records")}
        recs, ok = [], []
        for row in rows:
            oid = row.get("object_id")
            res = rep.replay(row)
            recs.append(dict(object_id=oid, **res))
            ok.append(R.compare_with_stored(res, stored.get(oid, {})))
        rp = pd.DataFrame(recs)
        rp["replay_match"] = ok
        o = o.merge(rp, on="object_id", how="left")
        replay_info = dict(n_replayed=len(rows), n_replay_mismatch=int((~pd.Series(ok)).sum()) if ok else 0)

    # N3 counterfactual
    cfres = dict(skipped=True, n_blanked={})
    wc = scratch / "C"
    rawc = scratch / "raw_cf"
    blanked = blank_upper_limits(raw_dir, rawc)
    n_blank = sum(sum(v.values()) for v in blanked.values())
    cfres["n_blanked"] = blanked
    if n_blank:
        t_c = run_pipeline(v2_root, rawc, job["ra"], job["dec"], job["radius"], wc, cap)
        fin_c = read_final_str(wc)
        b_al, c_al, info = L.align(fin, fin_c)
        cfres = dict(skipped=False, n_blanked=blanked, align=info, seconds_cf=t_c,
                     by_group=L.changed_objects_by_group(b_al, c_al), columns=L.changed_columns(b_al, c_al),
                     tags=L.tag_changes(b_al, c_al), trans={c: L.transitions(b_al, c_al, c) for c in ("primary_class", "subclass_code", "phenomenon_class", "physical_class", "physical_status")})  # fmt: skip
        # which objects changed in any subclass* or phenomenon_* column (ids), for the T / label tables
        cols = [c for c in b_al.columns.intersection(c_al.columns) if L.column_group(c) in ("subclass", "phenomenon", "primary")]
        diff = (b_al[cols].fillna("") != c_al[cols].fillna("")).any(axis=1)
        cfres["changed_ids"] = sorted(b_al.index[diff.to_numpy()])
        o["n3_cf_changed"] = o.object_id.isin(cfres["changed_ids"])
    else:
        o["n3_cf_changed"] = False

    # what the optional N1 counterfactual pass needs from the baseline (small)
    anchor_det = {}
    if len(m_out_ids):
        a = assoc.merge(groups[["object_id", "anchor"]], on="object_id")
        a = a[(a.catalog == a.anchor) & (a.ra == a.object_ra) & (a.dec == a.object_dec)].drop_duplicates("object_id")
        anchor_det = dict(zip(a.object_id, a.detection_id))
    base_map = dict(det_to_obj=dict(zip(assoc.detection_id, assoc.object_id)), obj_class=dict(zip(fin.object_id, fin.primary_class)), top_ids=sorted(top.object_id), m_out_ids=sorted(m_out_ids), anchor_det=anchor_det, n_objects_all=int(len(fin)))
    caps = read_cap_lines(cap)
    shutil.rmtree(scratch, ignore_errors=True)
    keep_cols = [c for c in o.columns if c not in ("evidence_json", "catalogs") and not c.startswith("2mass_psc__") and not c.startswith("allwise__")]
    return dict(cone=cone, objects=o[keep_cols], m=m.assign(cone=name), n3cf=cfres, base_map=base_map, caps=caps, replay=replay_info)


# ---- the N1 counterfactual pass -------------------------------------------------------------------------------------------------------------------------------------------------------------------
def make_cf_copy(dest: Path, src_v2: Path = V2) -> dict:
    """A measurement copy of ``v2/`` (without the heavy folders the pipeline does not read) with the N1 counterfactual patch in ``Preprocess/01_source_association.py``.  Returns the record for the run info."""
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(src_v2, dest, ignore=shutil.ignore_patterns(*CF_COPY_EXCLUDE))
    target = dest / "Preprocess" / "01_source_association.py"
    text = target.read_text(encoding="utf-8")
    if text.count(CF_OLD) != 1:
        raise RunStopped(f"the line to patch occurs {text.count(CF_OLD)} times in {target}: the checkout is not the one the definition names")
    orig_sha = hashlib.sha256(text.encode()).hexdigest()
    target.write_text(text.replace(CF_OLD, CF_NEW), encoding="utf-8")
    return dict(patched_file="Preprocess/01_source_association.py", original_sha256=orig_sha, patched_sha256=hashlib.sha256(target.read_bytes()).hexdigest(), patch_old=CF_OLD, patch_new=CF_NEW)


TABLES = ("classified_objects.csv", "source_association.csv")  # the two pipeline outputs the identity checks compare cell by cell


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def cell_diff(a: Path, b: Path) -> dict:
    """Same shape, same column order, same text in every cell?  Returns a small record (no value of a cell is kept)."""
    x = pd.read_csv(a, dtype=str, keep_default_na=False, low_memory=False)
    y = pd.read_csv(b, dtype=str, keep_default_na=False, low_memory=False)
    rec = dict(shape_a=list(x.shape), shape_b=list(y.shape), same_columns=list(x.columns) == list(y.columns), bytes_identical=sha(a) == sha(b))
    if rec["same_columns"] and x.shape == y.shape:
        d = x != y
        rec["n_cells_different"] = int(d.to_numpy().sum())
        rec["columns_with_difference"] = [c for c in x.columns if d[c].any()]
    else:
        rec["n_cells_different"] = None
        rec["columns_with_difference"] = None
    rec["identical"] = bool(rec["same_columns"] and x.shape == y.shape and rec["n_cells_different"] == 0)
    return rec


def n1cf_compare(name: str, assoc: pd.DataFrame, fin: pd.DataFrame, bm: dict, m: pd.DataFrame) -> pd.DataFrame:
    """One row per independent object that holds at least one pair M_out in the baseline, compared with the counterfactual run by DETECTION id (object ids are run-local).

    ``assoc`` / ``fin`` = the counterfactual run's ``source_association.csv`` / ``classified_objects.csv`` (text); ``bm`` = baseline map (``m_out_ids``, ``anchor_det``: object -> the detection of its anchor row,
    ``obj_class``: object -> primary class); ``m`` = the baseline pairs M (``object_id``, ``detection_id``, ``out``).
    Columns: ``base_class``; ``cf_anchor_class`` = class of the counterfactual object that holds the baseline anchor row; ``n_detached`` = M_out rows no longer in that object (in another object);
    ``anchor_found`` = the baseline anchor detection is in the counterfactual table (if not, every landed row counts as detached and the class of the anchor object is empty); ``n_missing_in_cf`` = M_out rows whose detection id is not in the counterfactual table; ``detached_classes`` = classes of the objects the detached rows ended in (detached rows only)."""
    cf_class = dict(zip(fin.object_id, fin.primary_class))
    det_cf = dict(zip(assoc.detection_id, assoc.object_id))
    rows = []
    for oid in bm["m_out_ids"]:
        mo = m[(m.object_id == oid) & m.out]
        a_cf = det_cf.get(bm["anchor_det"].get(oid))
        base_cls = bm["obj_class"].get(oid, "")
        anchor_cls = cf_class.get(a_cf, "")
        landed = [det_cf.get(d) for d in mo.detection_id]
        detached = [x for x in landed if x is not None and x != a_cf]
        rows.append(dict(cone=name, object_id=oid, n_m_out=len(mo), base_class=base_cls, cf_anchor_class=anchor_cls, anchor_found=a_cf is not None, anchor_label_changed=base_cls != anchor_cls,
                         n_detached=len(detached), n_missing_in_cf=sum(1 for x in landed if x is None), detached_classes=";".join(cf_class.get(x, "") for x in detached)))  # fmt: skip
    return pd.DataFrame(rows)


def measure_n1cf(job: dict) -> dict:
    """Run the patched stage 1 on one cone that has pairs M_out and compare, by detection id, with the baseline map (``job['base_map']``)."""
    name, scratch = job["name"], Path(job["scratch"]) / (job["name"] + "_n1cf")
    shutil.rmtree(scratch, ignore_errors=True)
    scratch.mkdir(parents=True)
    cap = scratch / "cap.jsonl"
    raw_dir = find_raw_dir(Path(job["raw"]))
    t = run_pipeline(Path(job["v2_cf"]), raw_dir, job["ra"], job["dec"], job["radius"], scratch / "C", cap)
    assoc = read_assoc(scratch / "C")
    fin = read_final_str(scratch / "C")
    rows = n1cf_compare(name, assoc, fin, job["base_map"], job["m"])
    bm = job["base_map"]
    # objects with no M_out: does the object that holds their anchor row keep its label?
    keep = [o for o in bm["top_ids"] if o not in set(bm["m_out_ids"])]
    # the anchor detections of those objects are not stored (only for M_out objects), so the check is on object counts and on the label mix of all objects
    res = dict(cone=name, rows=rows, n_objects_base=bm["n_objects_all"], n_objects_cf=int(len(fin)), n_top_without_m_out=len(keep), caps=read_cap_lines(cap), seconds=t)
    shutil.rmtree(scratch, ignore_errors=True)  # a cone's work folder is up to ~60 MB; the baseline pass removes its own, this one has to as well (111 cones did not fit on the disk)
    return res


# ---- aggregation --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
def aggregate(results: list[dict], out: Path, meta: dict) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    if meta.get("selection_line"):
        (out / "selection_header.txt").write_text(meta["selection_line"] + "\n", encoding="utf-8")
    cones = pd.DataFrame([r["cone"] for r in results])
    obj = pd.concat([r["objects"] for r in results], ignore_index=True)
    m = pd.concat([r["m"] for r in results], ignore_index=True)
    cones.to_csv(out / "cones.csv", index=False)
    summary = {}

    # N1 report 1
    n_obj = len(obj)
    ga = obj[obj.in_ga]
    rep1 = obj.groupby("b_stratum").agg(n_objects=("object_id", "size"), n_ga=("in_ga", "sum")).reset_index()
    rep1.loc[len(rep1)] = ["all", n_obj, int(obj.in_ga.sum())]
    rep1["share_ga"] = rep1.n_ga / rep1.n_objects
    rep1.to_csv(out / "n1_report1_ga_share_by_b.csv", index=False)
    a = obj.groupby(["b_stratum", "anchor"]).size().rename("n_objects").reset_index()
    a.to_csv(out / "n1_report1_anchor_catalog_by_b.csv", index=False)
    g = ga.groupby(["b_stratum", "has_gaia"]).size().rename("n_objects").reset_index()
    g.to_csv(out / "n1_report1_ga_with_gaia_by_b.csv", index=False)
    cones[["cone", "ra", "dec", "l", "b", "b_stratum", "n_objects", "n_ga", "n_ga_with_gaia", "n_m", "n_m_out", "n_objects_with_m_out"]].assign(share_ga=lambda d: d.n_ga / d.n_objects).to_csv(out / "n1_report1_ga_share_by_cone.csv", index=False)

    # N1 report 2
    def m_summary(sel, label):
        return dict(group=label, n_m=len(sel), n_m_out=int(sel.out.sum()), share_out=float(sel.out.mean()) if len(sel) else np.nan,
                    **{f"nsep_{k}": v for k, v in L.quantiles(sel.normalized_separation).items()},
                    **{f"sep_arcsec_{k}": v for k, v in L.quantiles(sel.match_separation_arcsec).items()})  # fmt: skip

    mb = m.merge(cones[["cone", "b_stratum"]], on="cone", how="left")
    rows2 = [m_summary(mb, "all"), m_summary(mb[mb.out], "M_out only (quantiles over M_out)")]
    for k, s in mb.groupby("anchor"):
        rows2.append(m_summary(s, f"anchor={k}"))
    for k, s in mb.groupby("catalog"):
        rows2.append(m_summary(s, f"catalog={k}"))
    for k, s in mb.groupby("b_stratum"):
        rows2.append(m_summary(s, f"b_stratum={k}"))
    for k, s in mb[~mb.has_gaia.astype(bool)].groupby("anchor"):
        rows2.append(m_summary(s, f"without Gaia row, anchor={k}"))
    for k, s in mb[mb.has_gaia.astype(bool)].groupby("anchor"):
        rows2.append(m_summary(s, f"with Gaia row, anchor={k}"))
    pd.DataFrame(rows2).to_csv(out / "n1_report2_m_and_m_out.csv", index=False)
    m.to_csv(out / "n1_m_rows.csv.gz", index=False)

    # N1 report 3 / 4 (objects holding at least one M_out)
    mo = obj[obj.has_m_out]
    r_cols = [name for *_, name in L.LS_R_STRATA] + ["missing"]  # 열을 고정해 두 표본 묶음의 표가 같은 모양이 되게 한다

    def cross_r(rowvar):
        return pd.crosstab(rowvar, mo.ls_r_stratum).reindex(columns=r_cols, fill_value=0)

    cross_r(mo.ls_type).to_csv(out / "n1_report3_m_out_objects_ls_type_by_r.csv")
    cross_r(mo.b_stratum).to_csv(out / "n1_report3_m_out_objects_b_by_r.csv")
    rep4 = mo.groupby("primary_class").agg(n_objects=("object_id", "size"), n_wise_agn_001=("wise_rule", "sum"), n_cc_allwise_present=("catalog_confidence_allwise", lambda s: int(s.notna().sum()))).reset_index()
    rep4.to_csv(out / "n1_report4_m_out_objects_labels.csv", index=False)
    cc = mo.catalog_confidence_allwise
    summary["n1"] = dict(n_objects=n_obj, n_ga=int(obj.in_ga.sum()), share_ga=float(obj.in_ga.mean()), n_m=len(m), n_m_out=int(m.out.sum()), share_m_out=float(m.out.mean()) if len(m) else None,
                         n_objects_with_m_out=int(len(mo)), share_objects_with_m_out=len(mo) / n_obj if n_obj else None, n_with_m_out_and_wise_agn_001=int(mo.wise_rule.sum()),
                         m_out_cc_allwise_quantiles=L.quantiles(cc), n_m_rows_in_non_top_objects=int(cones.n_m_rows_in_non_top_objects.sum()))  # fmt: skip

    # N1 report 5 (centre objects: a count only, position-based; for a set with no cone-centre object the column is all False)
    c = obj[obj.is_centre]
    summary["n1"]["report5_centre_objects"] = dict(n=int(len(c)), n_in_m_out_object=int(c.has_m_out.sum()), n_in_ga=int(c.in_ga.sum()))

    # N3 report 1, 2, 3, 4
    fr = obj
    L.n3_report1(fr).to_csv(out / "n3_report1_band_rates.csv", index=False)
    L.n3_by_j_bin(fr).to_csv(out / "n3_report1_by_j_bin.csv", index=False)
    summary["n3_faint_rows"] = L.n3_faint_rows(fr)
    if "reach:subclass:873" in obj:
        rows = []
        for site in R.SITE_NAMES:
            r, t, f = obj[f"reach:{site}"].fillna(False).astype(bool), obj[f"T:{site}"].fillna(False).astype(bool), obj[f"fired:{site}"].fillna(False).astype(bool)
            ok = obj.replay_match.fillna(False).astype(bool)
            rows.append(dict(site=site, n_reach=int(r.sum()), n_reach_T=int((r & t).sum()), n_reach_fired=int((r & f).sum()), n_reach_T_fired=int((r & t & f).sum()),
                             n_reach_in_mismatched_rows=int((r & ~ok).sum()), n_reach_T_fired_changed_by_cf=int((r & t & f & obj.n3_cf_changed).sum())))  # fmt: skip
        pd.DataFrame(rows).to_csv(out / "n3_report2_lines.csv", index=False)
        summary["n3_replay"] = dict(n_objects=n_obj, n_replay_mismatch=int((~obj.replay_match.fillna(False).astype(bool)).sum()))
    # T: any upper-limit band among J, H, K the lines read, on the object
    any_u = obj[["J_u", "H_u", "K_u"]].any(axis=1) & (obj[["J_src", "H_src", "K_src"]] != "none").any(axis=1)
    obj_T = obj.assign(T_any=any_u)
    summary["n3"] = dict(n_objects=n_obj, n_with_any_2mass_value=int((obj[["J_src", "H_src", "K_src"]] != "none").any(axis=1).sum()), n_T_any=int(any_u.sum()),
                         n_T_psc=int(obj[["J_u", "H_u", "K_u"]].where(obj[["J_src", "H_src", "K_src"]].to_numpy() == "psc", False).any(axis=1).sum()),
                         n_T_allwise_path=int(obj[["J_u", "H_u", "K_u"]].where(obj[["J_src", "H_src", "K_src"]].to_numpy() == "allwise", False).any(axis=1).sum()))  # fmt: skip
    c = obj_T[obj_T.is_centre]
    summary["n3"]["report4_centre_objects"] = dict(n=int(len(c)), n_in_T=int(c.T_any.sum()))

    # N3 counterfactual (report 3): sums over cones
    cfs = [r["n3cf"] for r in results]
    ran = [x for x in cfs if not x.get("skipped")]
    n3cf = dict(n_cones=len(cfs), n_cones_run=len(ran), n_cones_skipped_nothing_to_blank=len(cfs) - len(ran),
                n_blanked_cells={f"{k}:{b}": sum(x["n_blanked"][k][b] for x in cfs) for k in ("twomass", "allwise") for b in L.BANDS},
                align={k: int(sum(x["align"][k] for x in ran)) for k in ("n_base", "n_cf", "n_aligned", "n_id_moved", "n_only_base", "n_only_cf")} if ran else {},
                n_objects_changed_by_group={g: int(sum(x["by_group"][g] for x in ran)) for g in L.OUTPUT_GROUPS} if ran else {})  # fmt: skip
    if ran:
        cols = pd.concat([x["columns"] for x in ran]).groupby(["column", "group"], as_index=False).n_changed.sum().sort_values("n_changed", ascending=False)
        cols.to_csv(out / "n3_report3_changed_columns.csv", index=False)
        tg = pd.concat([x["tags"] for x in ran]).groupby(["direction", "label"], as_index=False).n_objects.sum()
        tg.to_csv(out / "n3_report3_tag_changes.csv", index=False)
        for c_name in ("primary_class", "subclass_code", "phenomenon_class", "physical_class", "physical_status"):
            parts = [x["trans"][c_name] for x in ran if len(x["trans"][c_name])]
            (pd.concat(parts).groupby(["column", "old", "new"], as_index=False).n_objects.sum().sort_values("n_objects", ascending=False) if parts else pd.DataFrame(columns=["column", "old", "new", "n_objects"])).to_csv(out / f"n3_report3_transitions_{c_name}.csv", index=False)
    summary["n3_counterfactual"] = n3cf

    # offline proof
    caps = [c for r in results for c in r["caps"]]
    n_runs = int(sum(1 + (0 if x.get("skipped") else 1) for x in cfs))
    proof = dict(n_cap_records=len(caps), n_pipeline_runs_expected=n_runs, cap_values=sorted({c.get("cap") for c in caps}), sent_total=int(sum(c.get("sent", 0) for c in caps)), any_stopped=any(c.get("stopped") for c in caps),
                 by_host={}, network_interfaces=require_isolated_network())  # fmt: skip
    (out / "offline_proof.json").write_text(L.dumps(proof), encoding="utf-8")
    summary["offline_proof"] = proof
    summary["meta"] = meta
    (out / "summary.json").write_text(L.dumps(summary), encoding="utf-8")
    return summary


# ---- command line ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------
def selection_line(set_name: str, regions: pd.DataFrame, text: str) -> str:
    """The one line at the head of a set's results (RS decision 5): how the cones were chosen (``text``, written from the repository's own description of the sample), how many, the |b| range of
    their centres (from the cone positions: a position list, no label column) and the area (sum of pi r^2, overlaps not subtracted)."""
    bs = [L.galactic(float(r.ra), float(r.dec))[1] for r in regions.itertuples()]
    radii = sorted({float(x) for x in regions.r})
    area = sum(math.pi * (float(x) / 60.0) ** 2 for x in regions.r)
    return (f"{set_name}: {text} | cones {len(regions)}, radius {', '.join(f'{x:g}' for x in radii)} arcmin, |b| of the cone centres {min(abs(b) for b in bs):.1f}-{max(abs(b) for b in bs):.1f} deg, "
            f"area {area:.3f} deg^2 (sum of pi r^2, overlaps not subtracted)")


REGION_COLUMNS = ("name", "ra", "dec", "r")  # the only columns of a cone list this tool reads (the lowlat_cal list has kind / z / imag / stratum columns that stay unread)


def load_regions(path: Path, radius: float | None) -> pd.DataFrame:
    t = pd.read_csv(path, usecols=lambda c: c in REGION_COLUMNS)
    if "r" not in t.columns:
        t["r"] = radius if radius is not None else 3.0
    return t


def cmd_run(a) -> int:
    require_isolated_network()
    t0 = RI.start()
    regions = load_regions(a.regions, a.radius)
    if a.only:
        regions = regions[regions.name.isin(a.only)]
    scratch = Path(a.scratch)
    scratch.mkdir(parents=True, exist_ok=True)
    thr = thresholds_from(V2)
    jobs = [dict(name=r["name"], ra=float(r["ra"]), dec=float(r["dec"]), radius=float(r["r"]), raw=str(Path(a.raw_root) / r["name"]), scratch=str(scratch / "cones"), v2=str(V2), centre=a.centre, do_replay=not a.no_replay) for _, r in regions.iterrows()]
    results = []
    with cf.ProcessPoolExecutor(max_workers=a.jobs) as pool:
        futs = {pool.submit(measure_base, j): j["name"] for j in jobs}
        for i, fut in enumerate(cf.as_completed(futs), 1):
            results.append(fut.result())
            if i % 10 == 0 or i == len(futs):
                print(f"[{time.strftime('%H:%M:%S')}] {i}/{len(futs)} cones", flush=True)
    results.sort(key=lambda r: r["cone"]["cone"])
    meta = dict(set=a.set, n_cones=len(results), thresholds=thr, radius_default=a.radius, tool_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(), selection_line=selection_line(a.set, regions, a.selection))
    out = Path(a.out)
    summary = aggregate(results, out, meta)
    # keep what the optional N1 counterfactual pass needs, outside the results folder
    import pickle

    with open(scratch / f"base_maps_{a.set}.pkl", "wb") as f:
        pickle.dump({r["cone"]["cone"]: (r["base_map"], r["m"]) for r in results}, f)
    RI.write(out, inputs=[a.regions, a.raw_tar] if a.raw_tar else [a.regions], t0=t0, note=f"N1/N3 measurement, set {a.set}, baseline + N3 counterfactual, offline", env={"V2_HTTP_CAP": "1", "PYTHONHASHSEED": "0"}, replace_env=True,
             extra=dict(tool_sha256=meta["tool_sha256"], n_cones=len(results), sent_total=summary["offline_proof"]["sent_total"], network_interfaces=summary["offline_proof"]["network_interfaces"]))  # fmt: skip
    print(json.dumps(summary["n1"], default=L.json_default)[:600])
    return 0


def measure_n1cf_control(job: dict) -> dict:
    """A control cone (no pair M_out in the baseline): the checkout and the patched measurement copy must give the same cells, because the patched cut can only act on a pair that is out.
    Runs both on the cone and compares ``TABLES`` cell by cell."""
    name, scratch = job["name"], Path(job["scratch"]) / (job["name"] + "_n1cf_control")
    shutil.rmtree(scratch, ignore_errors=True)
    scratch.mkdir(parents=True)
    cap = scratch / "cap.jsonl"
    raw_dir = find_raw_dir(Path(job["raw"]))
    t_base = run_pipeline(Path(job["v2"]), raw_dir, job["ra"], job["dec"], job["radius"], scratch / "B", cap)
    t_cf = run_pipeline(Path(job["v2_cf"]), raw_dir, job["ra"], job["dec"], job["radius"], scratch / "C", cap)
    tables = {t: cell_diff(scratch / "B" / t, scratch / "C" / t) for t in TABLES}
    caps = read_cap_lines(cap)
    shutil.rmtree(scratch, ignore_errors=True)
    return dict(cone=name, tables=tables, identical=all(r["identical"] for r in tables.values()), caps=caps, seconds=dict(base=t_base, cf=t_cf))


def write_n1cf(results: list[dict], out: Path, rec: dict, controls: list[dict] | None = None) -> dict:
    """The tables and the summary of the N1 counterfactual pass (one result per cone that has pairs M_out; ``controls`` = results of ``measure_n1cf_control``)."""
    controls = controls or []
    out.mkdir(parents=True, exist_ok=True)
    rows = pd.concat([r["rows"] for r in results], ignore_index=True) if results else pd.DataFrame()
    rows.to_csv(out / "n1_counterfactual_objects.csv.gz", index=False)
    caps = [c for r in results + controls for c in r["caps"]]
    summary = dict(n_cones_run=len(results), n_objects_with_m_out=int(len(rows)), n_anchor_label_changed=int(rows.anchor_label_changed.sum()) if len(rows) else 0, n_detached_rows=int(rows.n_detached.sum()) if len(rows) else 0,
                   n_missing_in_cf=int(rows.n_missing_in_cf.sum()) if len(rows) else 0, n_anchor_not_found=int((~rows.anchor_found).sum()) if len(rows) else 0, n_objects_base=int(sum(r["n_objects_base"] for r in results)), n_objects_cf=int(sum(r["n_objects_cf"] for r in results)), patch=rec,
                   offline=dict(n_cap_records=len(caps), n_pipeline_runs_expected=len(results) + 2 * len(controls), sent_total=int(sum(c.get("sent", 0) for c in caps)), cap_values=sorted({c.get("cap") for c in caps}), any_stopped=any(c.get("stopped") for c in caps)),
                   controls=dict(n=len(controls), cones=[c["cone"] for c in controls], all_identical=all(c["identical"] for c in controls), n_cells_different=int(sum(r["n_cells_different"] or 0 for c in controls for r in c["tables"].values())),
                   tables={c["cone"]: c["tables"] for c in controls}))  # fmt: skip
    if len(rows):
        pd.crosstab(rows.base_class, rows.cf_anchor_class).to_csv(out / "n1_counterfactual_anchor_label_transitions.csv")
        det = rows[rows.n_detached > 0].detached_classes.str.split(";").explode()
        det.value_counts().rename_axis("class_of_detached_optical_object").reset_index(name="n").to_csv(out / "n1_counterfactual_detached_classes.csv", index=False)
    (out / "n1_counterfactual_summary.json").write_text(L.dumps(summary), encoding="utf-8")
    return summary


def select_controls(maps: dict, k: int) -> list[str]:
    """The first ``k`` cones (by name) that have no pair M_out in the baseline."""
    return sorted(n for n, (bm, _m) in maps.items() if not len(bm["m_out_ids"]))[: max(k, 0)]


def cmd_n1cf(a) -> int:
    require_isolated_network()
    import pickle

    t0 = RI.start()
    scratch = Path(a.scratch)
    with open(scratch / f"base_maps_{a.set}.pkl", "rb") as f:
        maps = pickle.load(f)
    regions = load_regions(a.regions, a.radius).set_index("name")
    rec = make_cf_copy(scratch / "v2_n1cf")
    common = lambda n: dict(name=n, ra=float(regions.at[n, "ra"]), dec=float(regions.at[n, "dec"]), radius=float(regions.at[n, "r"]), raw=str(Path(a.raw_root) / n), scratch=str(scratch / "cones"), v2_cf=str(scratch / "v2_n1cf"))  # noqa: E731
    jobs = [dict(common(n), base_map=bm, m=m) for n, (bm, m) in maps.items() if len(bm["m_out_ids"])]
    control_jobs = [dict(common(n), v2=str(V2)) for n in select_controls(maps, a.controls)]
    results, controls = [], []
    with cf.ProcessPoolExecutor(max_workers=a.jobs) as pool:
        for i, r in enumerate(pool.map(measure_n1cf, jobs), 1):
            results.append(r)
            if i % 10 == 0 or i == len(jobs):
                print(f"[{time.strftime('%H:%M:%S')}] {i}/{len(jobs)} cones (N1 counterfactual)", flush=True)
        controls = list(pool.map(measure_n1cf_control, control_jobs))
    out = Path(a.out)
    summary = write_n1cf(results, out, rec, controls)
    RI.write(out, inputs=[a.regions], t0=t0, note=f"N1 counterfactual (measurement copy of v2 with the anchor-side cut), set {a.set}, offline", env={"V2_HTTP_CAP": "1", "PYTHONHASHSEED": "0"}, replace_env=True,
             extra=dict(patch_original_sha256=rec["original_sha256"], patch_patched_sha256=rec["patched_sha256"], n_cones_run=len(results), sent_total=summary["offline"]["sent_total"]))  # fmt: skip
    print(json.dumps({k: v for k, v in summary.items() if k not in ("patch", "controls")}, default=L.json_default))
    print("controls:", json.dumps({k: v for k, v in summary["controls"].items() if k != "tables"}, default=L.json_default))
    ok = summary["controls"]["all_identical"] and summary["offline"]["sent_total"] == 0 and summary["offline"]["n_cap_records"] == summary["offline"]["n_pipeline_runs_expected"]
    return 0 if ok else 1


def cmd_ab_n3(a) -> int:
    t0 = RI.start()
    root = Path(a.fields_root)
    rows, read = [], []
    for fdir in sorted(p for p in root.iterdir() if p.is_dir()):
        f = fdir / a.table  # only this one file of a field folder is ever opened (a ``truth`` folder next to it is not)
        if not f.exists():
            continue
        read.append(f)
        t = pd.read_csv(f, usecols=lambda c: c in ("2mass_psc__Qflg", "2mass_psc__Kmag", "2mass_psc__Xflg", "2mass_psc__Cflg"), dtype=str, low_memory=False)
        if "2mass_psc__Qflg" not in t:
            continue
        q = t["2mass_psc__Qflg"].dropna()
        q = q[q.str.len() >= 3]
        row = dict(field=fdir.name, n_objects=len(t), n_psc_rows=len(q))
        for i, b in enumerate(L.BANDS):
            letters = q.str[i]
            for s in L.QFLG_STATES:
                row[f"n_{b}_{s}"] = int((letters == s).sum())
        row["n_any_u"] = int((q.str[:3].str.contains("U")).sum())
        rows.append(row)
    d = pd.DataFrame(rows)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    d.to_csv(out / "n3_report1_ab_by_field.csv", index=False)
    tot = d.drop(columns=["field"]).sum()
    tot.to_frame("total").to_csv(out / "n3_report1_ab_total.csv")
    RI.write(out, inputs=read, t0=t0, note=f"N3 report 1 from the Qflg letters of the stored final tables ({a.table}), {len(d)} fields; no error columns exist there, so the error-empty definition cannot be counted")
    print(tot.to_string())
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("run", "n1cf"):
        p = sub.add_parser(name)
        p.add_argument("--set", required=True)
        p.add_argument("--raw-root", type=Path, required=True)
        p.add_argument("--regions", type=Path, required=True)
        p.add_argument("--radius", type=float, default=None)
        p.add_argument("--out", type=Path, required=True)
        p.add_argument("--scratch", type=Path, required=True)
        p.add_argument("--jobs", type=int, default=4)
        if name == "n1cf":
            p.add_argument("--controls", type=int, default=3, help="number of cones WITHOUT any pair M_out run through the patched copy as well and compared cell by cell with the checkout")
        if name == "run":
            p.add_argument("--selection", required=True, help="how the cones of this set were chosen, one sentence from the repository's own description (goes into the first line of the results)")
            p.add_argument("--only", nargs="*")
            p.add_argument("--centre", action="store_true", help="count the object at the cone centre (position only) for reports N1-5 / N3-4")
            p.add_argument("--no-replay", action="store_true")
            p.add_argument("--raw-tar", type=Path, default=None, help="the archive the raw folders came from (its SHA-256 goes into run_info.json)")
    p = sub.add_parser("ab-n3")
    p.add_argument("--fields-root", type=Path, required=True)
    p.add_argument("--table", default="objects.csv.gz")
    p.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    return {"run": cmd_run, "n1cf": cmd_n1cf, "ab-n3": cmd_ab_n3}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
