"""Mutation check of the N1 chance-match tool: does ``test_n1_chance_match.py`` catch a deliberately wrong tool?

Same method and rules as ``mutation_check.py`` (the first N1 / N3 tool): every mutant is a one-place change a careless edit could make (a ``<=`` that becomes ``<``, a position angle swapped between the two
catalogues, a column left out of a count, a record check weakened, ...).  Each is applied to a COPY of the tool (never to the checkout), the test file is run on the copy, and the mutant counts as *killed* if
a test fails.  A survivor is either fixed with a new test or written down as an equivalent change (one that cannot change any count) with the reason.  The checkout's tool files are hashed before and after
and must be identical; the copy is made under ``--scratch``; bytecode is not written; the cache provider is off.

Usage:  python benchmark/n1_n3/mutation_check_chance.py --scratch DIR [--out result.json]
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

import mutation_check as MC  # the tree copy and the hash helper of the first tool's check (same folder)

HERE = MC.HERE
sys.path.insert(0, str(HERE.parent))
import run_info as RI  # noqa: E402  the record of what a result file was made with (benchmark/run_info.py)

TOOL_FILES = ["n1_chance_lib.py", "n1_chance_match.py", "_child_stage1.py"]
TEST = "Preprocess/tests/test_n1_chance_match.py"
LIB, MAT, CH = "n1_chance_lib.py", "n1_chance_match.py", "_child_stage1.py"

# (id, file, old text, new text, how many times ``old`` must occur, what the change breaks)
MUTANTS = [
    # --- the sky ---
    ("C01", LIB, "    if arcsec == 0:  # a zero displacement", "    if False:  # a zero displacement", 1, "a zero shift is no longer the exact identity"),
    ("C02", LIB, "np.cos(d) * math.sin(delta) * math.cos(theta)", "np.cos(d) * math.sin(delta) * math.sin(theta)", 1, "north / south displacement uses the wrong trigonometric function of the position angle"),
    ("C03", LIB, "a2 = a + np.arctan2(", "a2 = a - np.arctan2(", 1, "east is west"),
    ("C04", LIB, "return np.degrees(a2) % 360.0, np.degrees(d2)", "return np.degrees(a2), np.degrees(d2)", 1, "right ascension is not wrapped into [0, 360)"),
    ("C05", LIB, "np.sqrt(np.clip(h, 0.0, 1.0)))) * 3600.0", "np.sqrt(np.clip(h, 0.0, 1.0)))) * 60.0", 1, "separation in arcminutes called arcseconds"),
    ("C06", LIB, "np.cos(d1) * np.cos(d2) * np.sin((a2 - a1) / 2) ** 2", "np.cos(d1) * np.sin((a2 - a1) / 2) ** 2", 1, "the haversine term of the right-ascension difference loses cos(dec2)"),
    # --- the shifted raw folder ---
    ("C07", LIB, "arcsec = arcmin * 60.0", "arcsec = arcmin * 30.0", 1, "a 1' shift is 30''"),
    ("C08", LIB, "for cat, pa in ((AW, pa_allwise), (TM, pa_2mass)):", "for cat, pa in ((AW, pa_2mass), (TM, pa_allwise)):", 1, "the two catalogues take each other's direction"),
    ("C09", LIB, '        if f.suffix != ".csv":\n            os.symlink', '        if False:\n            os.symlink', 1, "a file that is not a table goes through the table reader"),
    ("C10", LIB, "        if not (cats & set(ANCHORS)):\n            os.symlink(f.resolve(), target)\n            continue", "        if not cats:\n            os.symlink(f.resolve(), target)\n            continue", 1, "a table without an AllWISE / 2MASS row is rewritten instead of linked"),
    ("C11", LIB, '(("ra", "dec"), ("RAJ2000", "DEJ2000"), ("RA_pm", "DE_pm"))', '(("ra", "dec"),)', 1, "the native position copies are not moved with the main position"),
    ("C12", LIB, "ok = sel & np.isfinite(ra) & np.isfinite(dec)", "ok = sel", 1, "a row without a usable position is 'moved' to nan"),
    ("C13", LIB, "if (ra_c, dec_c) == POSITION_PAIRS[0]:", "if True:", 1, "a row is counted once per position pair that it has"),
    ("C14", LIB, 'if t in ("PSF", "REX"):', 'if t in ("PSF",):', 1, "REX is not a compact type"),
    ("C15", LIB, 'if t in ("EXP", "DEV", "SER"):', 'if t in ("EXP", "DEV"):', 1, "SER is not an extended type"),
    ("C16", LIB, "if not np.isfinite(f) or f <= 0.0:", "if not np.isfinite(f) or f < 0.0:", 1, "a zero flux gets a magnitude (the logarithm of zero)"),
    ("C17", LIB, "< 22.0 else R_FAINT", "< 23.0 else R_FAINT", 1, "the r stratum edge"),
    ("C18", LIB, "22.5 - 2.5 * math.log10(f) < 22.0", "22.5 + 2.5 * math.log10(f) < 22.0", 1, "the magnitude has the wrong sign"),
    ("C19", LIB, '.rename(columns={"type": "ls_type", "flux_r": "ls_flux_r"}).drop_duplicates("catalog_object_id")', '.rename(columns={"type": "ls_type", "flux_r": "ls_flux_r"})', 1, "an LS id that occurs twice multiplies its pair rows"),
    ("C20", LIB, 'is_ls = p.catalog == "DESI Legacy Surveys DR10"', 'is_ls = p.catalog != "DESI Legacy Surveys DR10"', 1, "LS rows are the other rows"),
    ("C21", LIB, '"SDSS DR18 PhotoObj": "SDSS", "Pan-STARRS1 DR2 MeanObject": "PS1"', '"SDSS DR18 PhotoObj": "PS1", "Pan-STARRS1 DR2 MeanObject": "SDSS"', 1, "SDSS and PS1 rows swap labels"),
    # --- anchors and pairs ---
    ("C22", LIB, "a[\"in_edge\"] = a.sep_centre_arcsec <= (radius_arcmin * 60.0 - edge_arcsec)", "a[\"in_edge\"] = a.sep_centre_arcsec <= (radius_arcmin * 60.0)", 1, "the edge band is not removed"),
    ("C23", LIB, 'a = groups[groups.anchor.isin(ANCHORS)][["object_id", "anchor"]]', 'a = groups[groups.anchor.isin((AW,))][["object_id", "anchor"]]', 1, "2MASS-anchored groups are not anchors"),
    ("C24", LIB, 'p = pairs.assign(_psf_in=(pairs.ls_type == "PSF") & ~pairs.out)', 'p = pairs.assign(_psf_in=(pairs.ls_type == "PSF"))', 1, "a PSF row outside the cut counts as a PSF row inside"),
    ("C25", LIB, 'has_psf_in=("_psf_in", "any")', 'has_psf_in=("_psf_in", "all")', 1, "an anchor with one PSF row among several is not a PSF-in anchor"),
    ("C26", LIB, "if not a_num or not a_den or not den:", "if not a_num or not a_den:", 1, "a real run without pairs divides by zero"),
    ("C27", LIB, "return (num / a_num) / (den / a_den)", "return (num / a_num) / (den / a_num)", 1, "the real run is normalised by the shifted run's anchor count"),
    ("C28", LIB, "qs=(0, 5, 25, 50, 75, 95, 100)", "qs=(0, 5, 25, 50, 75, 90, 100)", 1, "a quantile of the report"),
    ("C29", LIB, "m &= (df[k] == v) if k in df.columns else False", "m &= (df[k] == v) if k in df.columns else True", 1, "a scope on a column that does not exist is every row"),
    ("C30", LIB, 'a_scope = {k: v for k, v in scope.items() if k == "anchor"}', 'a_scope = {k: v for k, v in scope.items() if k != "anchor"}', 1, "the anchor scope restricts the pairs only (and the others the anchors)"),
    ("C31", LIB, "a = anchors[scope_mask(anchors, a_scope) & anchors.in_edge.astype(bool)]", "a = anchors[scope_mask(anchors, a_scope)]", 1, "the edge rule is not applied"),
    ("C32", LIB, "a = a[~a.has_psf_in.astype(bool)]", "a = a[a.has_psf_in.astype(bool)]", 1, "the sensitivity keeps the anchors it should drop"),
    ("C33", LIB, 'p = pairs[scope_mask(pairs, scope)].merge(keys, on=["cone", "object_id"], how="inner")', 'p = pairs[scope_mask(pairs, scope)].merge(keys, on=["object_id"], how="inner")', 1, "object ids of different cones are mixed"),
    ("C34", LIB, '"A_with_out": p[out].groupby("cone").object_id.nunique()', '"A_with_out": p[out].groupby("cone").size()', 1, "anchors with an out pair counted as out pairs"),
    ("C35", LIB, '"S_in": p[~out].groupby("cone").size()', '"S_in": p[out].groupby("cone").size()', 1, "pairs inside the cut counted as outside"),
    ("C36", LIB, 'f_out_anchor=ratio(shift["A_with_out"], shift["A"], real["A_with_out"], real["A"])', 'f_out_anchor=ratio(shift["S_out"], shift["A"], real["S_out"], real["A"])', 1, "the per-object ratio is the per-pair ratio"),
    ("C37", LIB, "def bootstrap_ci(real: np.ndarray, shifts: list, n_boot: int = 2000, seed: int = 20261217, level: float = 95.0)", "def bootstrap_ci(real: np.ndarray, shifts: list, n_boot: int = 2000, seed: int = 20261218, level: float = 95.0)", 1, "the seed fixed by the definition"),
    ("C38", LIB, "w = rng.multinomial(n, np.full(n, 1.0 / n), size=n_boot).astype(float)", "w = rng.multinomial(n - 1, np.full(n, 1.0 / n), size=n_boot).astype(float)", 1, "a resample has one cone fewer"),
    ("C39", LIB, "return np.where((an > 0) & (ar > 0) & (rn > 0), v, np.nan)", "return np.where((an > 0) & (ar > 0), v, np.nan)", 1, "a resample without real pairs gives an infinite ratio"),
    ("C40", LIB, 'f_out=lambda t: ratio_v(t, "S_out")', 'f_out=lambda t: ratio_v(t, "S_in")', 1, "f_out reads the shifted run's S_in"),
    ("C41", LIB, "lo_q, hi_q = (100.0 - level) / 2.0, 100.0 - (100.0 - level) / 2.0", "lo_q, hi_q = (100.0 - level), level", 1, "a 95 % interval is [5, 95]"),
    ("C42", LIB, "m = np.nanmean(per_run, axis=1) if len(ts) else np.full(n_boot, np.nan)", "m = np.nanmedian(per_run, axis=1) if len(ts) else np.full(n_boot, np.nan)", 1, "the bootstrap estimate is a median over the runs, the report's estimate a mean"),
    ("C43", LIB, "EDGE_ARCSEC = 30.0", "EDGE_ARCSEC = 20.0", 1, "the edge band of the definition"),
    ("C44", LIB, '"sh1_aw_E_tm_W": (1.0, 90.0, 270.0)', '"sh1_aw_E_tm_W": (1.0, 90.0, 90.0)', 1, "2MASS moves with AllWISE in the east run"),
    ("C45", LIB, '"sh2_aw_N_tm_S": (2.0, 0.0, 180.0)', '"sh2_aw_N_tm_S": (2.0, 0.0, 0.0)', 1, "2MASS moves with AllWISE in the 2' run"),
    ("C46", LIB, '"sh1_aw_S_tm_N": (1.0, 180.0, 0.0)', '"sh1_aw_S_tm_N": (1.0, 0.0, 180.0)', 1, "the south run is the north run"),
    ("C47", LIB, 'MAIN_RUNS = ("sh1_aw_N_tm_S", "sh1_aw_S_tm_N", "sh1_aw_E_tm_W", "sh1_aw_W_tm_E")', 'MAIN_RUNS = ("sh1_aw_N_tm_S", "sh1_aw_S_tm_N", "sh1_aw_E_tm_W")', 1, "the main runs lose the west run"),
    # --- the tool ---
    ("T01", MAT, "    if len(lines) != n_before + 1:\n        raise M.RunStopped(f\"the stage-1 run", "    if len(lines) < n_before:\n        raise M.RunStopped(f\"the stage-1 run", 1, "a stage-1 run without its cap record passes"),
    ("T02", MAT, 'if rec.get("cap") != 1 or rec.get("sent") != 0 or rec.get("stopped"):\n        raise M.RunStopped(f"the stage-1 run', 'if rec.get("cap") != 1 or rec.get("stopped"):\n        raise M.RunStopped(f"the stage-1 run', 1, "a stage-1 run that sent requests passes as offline"),
    ("T03", MAT, 'if rec.get("cap") != 1 or rec.get("sent") != 0 or rec.get("stopped"):\n        raise M.RunStopped(f"the stage-1 run', 'if rec.get("sent") != 0 or rec.get("stopped"):\n        raise M.RunStopped(f"the stage-1 run', 1, "a stage-1 run without the request cap passes"),
    ("T04", MAT, 'if rec.get("cap") != 1 or rec.get("sent") != 0 or rec.get("stopped"):\n        raise M.RunStopped(f"the stage-1 run', 'if rec.get("cap") != 1 or rec.get("sent") != 0:\n        raise M.RunStopped(f"the stage-1 run', 1, "a stopped stage-1 run passes"),
    ("T05", MAT, "    if r.returncode:\n        raise RuntimeError(f\"stage 1 failed", "    if False:\n        raise RuntimeError(f\"stage 1 failed", 1, "a failed stage-1 child is not reported"),
    ("T06", MAT, "        if cone.startswith(prefix):\n            return arm", "        if not cone.startswith(prefix):\n            return arm", 1, "a cone is put in the other arm"),
    ("T07", MAT, "    if abs(float(sj[\"ra\"]) - job[\"ra\"]) > 1e-6 or", "    if False or", 1, "a cone list that disagrees with search.json in right ascension is not caught"),
    ("T08", MAT, 'abs(float(sj["dec"]) - job["dec"]) > 1e-6 or', "False or", 1, "...in declination"),
    ("T09", MAT, 'abs(float(sj["radius_arcmin"]) - job["radius"]) > 1e-9:', "False:", 1, "...in radius"),
    ("T10", MAT, "        shift_info[run] = C.shift_raw_folder(raw_dir, rawc, arcmin, pa_aw, pa_tm)", "        shift_info[run] = C.shift_raw_folder(raw_dir, rawc, arcmin, pa_tm, pa_aw)", 1, "the shifted raw copy moves the catalogues the wrong way round"),
    ("T11", MAT, "        count(run, M.read_assoc(scratch / run))\n        shutil.rmtree(scratch / run)", "        count(run, M.read_assoc(wb))\n        shutil.rmtree(scratch / run)", 1, "a shifted run is counted from the real run's table"),
    ("T12", MAT, '        anchors_out.append(C.per_anchor(anchors, pairs).assign(run=run, cone=name))', '        anchors_out.append(C.per_anchor(anchors, pairs).assign(run="real", cone=name))', 1, "every run is stored under the real run's name"),
    ("T13", MAT, "    shutil.rmtree(scratch, ignore_errors=True)\n    cone_row = dict(", "    cone_row = dict(", 1, "the cone's work folder stays on the disk"),
    ("T14", MAT, "in_ga=o.anchor.isin(L.ANCHOR_CATALOGS), has_m_out=o.object_id.isin(m_out_ids)))", "in_ga=o.anchor.isin(L.ANCHOR_CATALOGS), has_m_out=~o.object_id.isin(m_out_ids)))", 1, "the baseline table's M_out flag is inverted"),
    ("T15", MAT, 'm_out_ids = set(m_all[m_all.out].object_id)', 'm_out_ids = set(m_all.object_id)', 1, "every object with a pair has an M_out pair"),
    ("T16", MAT, "    if not jobs:\n        raise M.RunStopped(", "    if False:\n        raise M.RunStopped(", 1, "an empty cone list gives a crash that says nothing"),
    ("T17", MAT, "    n_runs_expected = len(results) * (1 + len(C.RUNS))", "    n_runs_expected = len(results) * len(C.RUNS)", 1, "the expected number of runs forgets the real run"),
    ("T18", MAT, 'sent_total=int(sum(c.get("sent", 0) for c in caps))', "sent_total=0", 2, "the proof's sent total is not summed (the run's proof and the check's)"),
    ("T19", MAT, 'return 0 if proof["sent_total"] == 0 and proof["n_cap_records"] == n_runs_expected else 1', "return 0", 1, "the command succeeds whatever the proof says"),
    ("T20", MAT, '    if a.only:\n        regions = regions[regions.name.isin(a.only)]', '    if a.only:\n        regions = regions[~regions.name.isin(a.only)]', 1, "--only drops the named cones"),
    ("T22", MAT, "    keys = anchors[anchors.in_edge.astype(bool)][[\"cone\", \"run\", \"object_id\"]]", "    keys = anchors[[\"cone\", \"run\", \"object_id\"]]", 1, "the quantile tables ignore the edge rule"),
    ("T23", MAT, "out = [(arm, sorted(c for c in cones.cone if c.startswith(prefix))) for arm, prefix in SET_ARMS[set_name]]", "out = [(arm, sorted(c for c in cones.cone)) for arm, prefix in SET_ARMS[set_name]]", 1, "every arm contains every cone"),
    ("T24", MAT, "ci = C.bootstrap_ci(run_vec(tabs[\"real\"], names), [run_vec(tabs[r], names) for r in C.MAIN_RUNS], n_boot=n_boot)", "ci = C.bootstrap_ci(run_vec(tabs[\"real\"], names), [run_vec(tabs[r], names) for r in C.MAIN_RUNS], n_boot=200)", 1, "the bootstrap ignores --n-boot"),
    ("T25", MAT, "main = [fs[r] for r in C.MAIN_RUNS]", "main = [fs[r] for r in C.RUNS]", 1, "the estimate is a mean over the five runs, the 2' run included"),
    ("T26", MAT, 'row.update({f"{k}_2arcmin": fs[C.SENS_RUN][k] for k in C.ESTIMATORS})', 'row.update({f"{k}_2arcmin": fs[C.MAIN_RUNS[0]][k] for k in C.ESTIMATORS})', 1, "the 2' columns are the first 1' run"),
    ("T27", MAT, "tabs_sens = {run: C.cell_table(a_arm[a_arm.run == run], p_arm[p_arm.run == run], scope, drop_psf_in_anchors=True) for run in ALL_RUNS if run != \"real\"}", "tabs_sens = {run: C.cell_table(a_arm[a_arm.run == run], p_arm[p_arm.run == run], scope, drop_psf_in_anchors=False) for run in ALL_RUNS if run != \"real\"}", 1, "the 'no PSF in the cut' sensitivity drops nothing"),
    ("T28", MAT, 'row["A_shift_mean_main"] = float(np.mean([tot[r]["A"] for r in C.MAIN_RUNS]))', 'row["A_shift_mean_main"] = float(np.mean([tot[r]["A"] for r in C.RUNS]))', 1, "the mean shifted anchor count includes the 2' run"),
    ("T29", MAT, 'cols = ["n_objects", "n_ga", "n_m", "n_m_out", "n_objects_with_m_out"]', 'cols = ["n_objects", "n_ga", "n_m", "n_m_out"]', 1, "the identity with the first N1 measurement forgets the per-object M_out count"),
    ("T30", MAT, 'identical=bool(len(both) == len(cones) == len(earlier) and not any(diff.values())))', 'identical=bool(not any(diff.values())))', 1, "a different number of cones is called identical"),
    ("T31", MAT, "    r[\"ok\"] = bool(r[\"pipeline_vs_stage1\"][\"identical\"] and r[\"stage1_twice\"][\"identical\"] and r[\"stage1_vs_zero_shift_copy\"][\"identical\"] and r[\"n_moved_by_1arcmin\"] == r[\"n_rows_in_raw\"])", "    r[\"ok\"] = bool(r[\"stage1_twice\"][\"identical\"] and r[\"stage1_vs_zero_shift_copy\"][\"identical\"] and r[\"n_moved_by_1arcmin\"] == r[\"n_rows_in_raw\"])", 1, "the check does not compare stage 1 alone with stage 1 of the pipeline"),
    ("T32", MAT, "info0 = C.shift_raw_folder(raw_dir, scratch / n / \"zero\" / \"raw\", 0.0, 0.0, 180.0)", "info0 = C.shift_raw_folder(raw_dir, scratch / n / \"zero\" / \"raw\", 1.0, 0.0, 180.0)", 1, "the 'zero shift' copy of the check is a 1' shift"),
    ("T33", MAT, 'all_ok=all(r["ok"] for r in rows)', "all_ok=True", 1, "the check's summary says ok whatever a cone says"),
    ("T34", MAT, 'return 0 if res["all_ok"] and res["sent_total"] == 0 else 1', "return 0", 1, "the check command succeeds whatever it found"),
    # --- the LS-row split of lowlat_cal and the latitude table (added 2026-12-17 before any value) ---
    ("C48", LIB, "NGP_RA_DEG, NGP_DEC_DEG = 192.85948, 27.12825", "NGP_RA_DEG, NGP_DEC_DEG = 192.0, 27.12825", 1, "the right ascension of the north Galactic pole"),
    ("C49", LIB, "np.cos(d) * math.cos(d0) * np.cos(a - a0)", "np.cos(d) * math.cos(d0) * np.cos(a + a0)", 1, "the hour-angle term of the Galactic latitude has the wrong sign"),
    ("C50", LIB, "np.sin(d) * math.sin(d0) + np.cos(d)", "np.sin(d) * math.cos(d0) + np.cos(d)", 1, "the declination term of the Galactic latitude uses the cosine"),
    ("C51", LIB, "np.cos(a - a0), -1.0, 1.0)))", "np.cos(a - a0), -2.0, 2.0)))", 1, "the Galactic latitude of a pole is not clipped into the range of arcsin"),
    ("T35", MAT, "out.append((arm, sorted(cones.cone[cones.has_ls_rows.astype(bool) == flag])))", "out.append((arm, sorted(cones.cone[cones.has_ls_rows.astype(bool) != flag])))", 1, "the cones with LS rows are the cones without"),
    ("T36", MAT, "has_ls_rows=bool(len(ls) > 0)", "has_ls_rows=bool(len(ls) >= 0)", 1, "every cone has LS rows, an empty table too"),
    ("T37", MAT, 'if "has_ls_rows" not in cones.columns:', "if False:", 1, "a cone table without the LS-row column is split by a KeyError instead of a stated reason"),
    ("T38", MAT, "np.abs(C.galactic_latitude(c_arm.ra, c_arm.dec))", "C.galactic_latitude(c_arm.ra, c_arm.dec)", 1, "the latitude table keeps the sign of b"),
    ("T39", MAT, "        c_arm = cones[cones.cone.isin(names)]", "        c_arm = cones", 1, "the latitude of an arm is the latitude of every cone"),
    ("T40", MAT, "        sel = e[e.cone.isin(names)]", "        sel = e", 1, "the quantile table of an arm uses the pairs of every cone"),
    ("T41", MAT, "        ob = objects[objects.cone.isin(names)]", "        ob = objects", 1, "the baseline table of an arm counts the objects of every cone"),
    ("T42", MAT, 'SET_SPLITS = {"lowlat_cal": (("cones with LS rows", True), ("cones without LS rows", False))}', 'SET_SPLITS = {"lowlat_cal": (("cones with LS rows", False), ("cones without LS rows", True))}', 1, "the two LS-row arms swap their names"),
    ("T43", MAT, "for arm, flag in SET_SPLITS.get(set_name, ()):", 'for arm, flag in SET_SPLITS.get("lowlat_cal", ()):', 1, "rless_third gets the LS-row arms of lowlat_cal"),
    ("T44", MAT, "n_ls_rows=int(len(ls)),", "n_ls_rows=int(len(ls)) + 1,", 1, "the number of LS rows of a cone is one too many"),
    ("T45", MAT, 'f"abs_b_deg_{k}"', 'f"abs_b_{k}"', 1, "the latitude columns are named otherwise"),
    # --- the slot correction (7th to 9th edition, section 1.2a; added 2026-12-17 before any value) ---
    ("C52", LIB, 'every = pairs[scope_mask(pairs, a_scope)].merge(keys, on=["cone", "object_id"], how="inner")', 'every = pairs[scope_mask(pairs, a_scope)].merge(keys, on=["object_id"], how="inner")', 1, "the rows that hold a slot of one cone are matched to the anchors of other cones"),
    ("C53", LIB, 'every = pairs[scope_mask(pairs, a_scope)].merge(', 'every = pairs[scope_mask(pairs, scope)].merge(', 1, "a stratum restricts the rows that hold the slots (only an anchor's rows of that stratum hold it)"),
    ("C54", LIB, "held = every[~every.out.astype(bool)]", "held = every[every.out.astype(bool)]", 1, "the out-of-cut rows hold the slots, not the in-cut rows"),
    ("C55", LIB, 'cols[f"_held_{c}"] = held[held.opt_catalog == c]', 'cols[f"_held_{c}"] = held[held.opt_catalog != c]', 1, "the slot of catalogue c is held by the rows of the other catalogues"),
    ("C56", LIB, 't[f"A_free_{c}"] = t.A - t.pop(f"_held_{c}")', 't[f"A_free_{c}"] = t.pop(f"_held_{c}")', 1, "the free slots are the held ones"),
    ("C57", LIB, 'cols[f"S_out_{c}"] = p[out & (p.opt_catalog == c)]', 'cols[f"S_out_{c}"] = p[~out & (p.opt_catalog == c)]', 1, "the per-catalogue out pairs are the in-cut pairs"),
    ("C58", LIB, 'cols[f"A_with_out_{c}"] = p[out & (p.opt_catalog == c)].groupby("cone").object_id.nunique()', 'cols[f"A_with_out_{c}"] = p[out & (p.opt_catalog == c)].groupby("cone").size()', 1, "the anchors with an out pair of c are counted as out pairs"),
    ("C59", LIB, "if not pairs.opt_catalog.isin(OPT_CATALOGS).all():", "if False:", 1, "a pair of another catalogue drops out of the per-catalogue sums without a word"),
    ("C60", LIB, 'OPT_CATALOGS = ("LS", "SDSS", "PS1")', 'OPT_CATALOGS = ("LS", "SDSS")', 1, "the PS1 slots are left out of the correction"),
    ("C61", LIB, 'terms.append(shift[f"{num}_{c}"] / free * real[f"A_free_{c}"])', 'terms.append(shift[f"{num}_{c}"] / free * real["A"])', 1, "the correction uses all real anchors, as the uncorrected f_out"),
    ("C62", LIB, 'terms.append(shift[f"{num}_{c}"] / free * real[f"A_free_{c}"])', 'terms.append(shift[f"{num}_{c}"] / free * real["A_free_LS"])', 1, "the LS free slots stand for every catalogue's (one combined free count instead of one per catalogue)"),
    ("C63", LIB, "    if not real[num] or math.isnan(e):", "    if math.isnan(e):", 1, "a real run without out pairs divides by zero"),
    ("C64", LIB, 'f_out_star=slot_ratio(shift, real, "S_out"),', 'f_out_star=slot_ratio(shift, real, "A_with_out"),', 1, "f_out_star is the per-anchor ratio"),
    ("C65", LIB, 'f_out_anchor_star=slot_ratio(shift, real, "A_with_out"),', 'f_out_anchor_star=slot_ratio(shift, real, "S_out"),', 1, "f_out_anchor_star is the per-pair ratio"),
    ("C66", LIB, 'e = sum(t[:, ix[f"{num}_{c}"]] / t[:, ix[f"A_free_{c}"]] * rt[:, ix[f"A_free_{c}"]] for c in OPT_CATALOGS)', 'e = sum(t[:, ix[f"{num}_{c}"]] / t[:, ix[f"A_free_{c}"]] * rt[:, ix["A"]] for c in OPT_CATALOGS)', 1, "the bootstrap of the corrected f uses all real anchors"),
    ("C67", LIB, 'if x.ndim != 2 or x.shape[1] != len(ALL_COLS):', 'if x.ndim != 2:', 1, "arrays without the per-catalogue columns are accepted by the bootstrap"),
    ("C68", LIB, "return {k: dict(lo=float(\"nan\"), hi=float(\"nan\"), n_nan=n_boot) for k in ESTIMATORS}", "return {k: dict(lo=float(\"nan\"), hi=float(\"nan\"), n_nan=n_boot) for k in ESTIMATORS[:3]}", 1, "the empty bootstrap lacks the corrected estimators"),
    ("C69", LIB, 'f_out_star=lambda t: slot_v(t, "S_out"), f_out_anchor_star=lambda t: slot_v(t, "A_with_out")', 'f_out_star=lambda t: slot_v(t, "A_with_out"), f_out_anchor_star=lambda t: slot_v(t, "S_out")', 1, "the bootstrap of the two corrected estimators is swapped"),
    ("T46", MAT, "ev = [C.slot_expected(tot[r], real) for r in C.MAIN_RUNS]", "ev = [C.slot_expected(tot[r], real) for r in C.RUNS]", 1, "the expected chance count of the correction includes the 2' run"),
    ("T47", MAT, 'for k in ("f_out", "f_out_star"):', 'for k in ("f_out",):', 1, "the 'no PSF in the cut' sensitivity has no corrected column"),
    ("T48", MAT, '**{f"A_free_{c}_real": real[f"A_free_{c}"] for c in C.OPT_CATALOGS}', '**{f"A_free_{c}_real": real["A"] for c in C.OPT_CATALOGS}', 1, "the free slots reported are the anchor count"),
    ("T49", MAT, "[list(C.ALL_COLS)].to_numpy(dtype=float)", "[list(C.CELL_COLS)].to_numpy(dtype=float)", 1, "the bootstrap gets the four base columns only"),
    ("T50", MAT, "            for k in C.ESTIMATORS:\n                vals = [m[k] for m in main]", "            for k in C.ESTIMATORS[:3]:\n                vals = [m[k] for m in main]", 1, "the summary lacks the corrected estimators"),
    # --- the 9th edition: free slots on both sides, q_c, the reported-only counts (added 2026-12-17 before any value) ---
    ("C70", LIB, 'terms.append(shift[f"{num}_{c}"] / free * real[f"A_free_{c}"])', 'terms.append(shift[f"{num}_{c}"] / shift["A"] * real[f"A_free_{c}"])', 1, "the rate of the shifted runs is divided by all shifted anchors again (8th edition), biased downward by 1 - q_c"),
    ("C71", LIB, '        if not free:\n            return float("nan")', '        if False:\n            return float("nan")', 1, "a catalogue without a free shifted slot divides by zero instead of being undefined"),
    ("C72", LIB, 'e = sum(t[:, ix[f"{num}_{c}"]] / t[:, ix[f"A_free_{c}"]] * rt', 'e = sum(t[:, ix[f"{num}_{c}"]] / t[:, ix["A"]] * rt', 1, "the bootstrap divides the shifted rate by all anchors"),
    ("C73", LIB, 'else 1.0 - counts[f"A_free_{c}"] / counts["A"]', 'else counts[f"A_free_{c}"] / counts["A"]', 1, "q_c is the free share"),
    ("C74", LIB, 'return float("nan") if not counts["A"] else', 'return float("nan") if False else', 1, "q_c of a run without anchors divides by zero"),
    ("C75", LIB, "n_cat_out[n_cat_out >= 2]", "n_cat_out[n_cat_out >= 1]", 1, "every anchor with an out pair has out pairs of several catalogues"),
    ("C76", LIB, '.groupby(["cone", "object_id"]).opt_catalog.nunique()', '.groupby(["cone", "object_id"]).opt_catalog.size()', 1, "anchors with several out pairs of ONE catalogue count as multi-catalogue anchors"),
    ("C77", LIB, "n_rows[n_rows >= 2]", "n_rows[n_rows >= 1]", 1, "every (anchor, catalogue) case has two rows"),
    ("C78", LIB, "n_rows = every.groupby(", "n_rows = p.groupby(", 1, "the rows per slot are counted over the pairs of the stratum only"),
    ("C79", LIB, 'n_rows = every.groupby(["cone", "object_id", "opt_catalog"]).size()', 'n_rows = pairs.groupby(["cone", "object_id", "opt_catalog"]).size()', 1, "the rows per slot are counted over anchors outside the edge and the anchor scope too"),
    ("C80", LIB, 'n_rows = every.groupby(["cone", "object_id", "opt_catalog"]).size()', 'n_rows = every.groupby(["cone", "object_id"]).size()', 1, "the rows per slot ignore the catalogue"),
    ("C81", LIB, "ALL_COLS = CELL_COLS + SLOT_COLS + EXTRA_COLS", "ALL_COLS = CELL_COLS + SLOT_COLS", 1, "the reported-only counts are not in the tables"),
    ("T51", MAT, 'row[f"q_{c}_real"] = C.in_cut_share(real, c)', 'row[f"q_{c}_real"] = C.in_cut_share(tot[C.MAIN_RUNS[0]], c)', 1, "q_c of the real run is the one of a shifted run"),
    ("T52", MAT, 'qs = [C.in_cut_share(tot[r], c) for r in C.MAIN_RUNS]', 'qs = [C.in_cut_share(tot[r], c) for r in C.RUNS]', 1, "q_c of the shifted runs includes the 2' run"),
    ("T53", MAT, 'row["A_with_out_shift_mean_main"] = float(np.mean([tot[r]["A_with_out"] for r in C.MAIN_RUNS]))', 'row["A_with_out_shift_mean_main"] = float(np.mean([tot[r]["A_out_multi"] for r in C.MAIN_RUNS]))', 1, "the anchors with an out pair of the shifted runs are the multi-catalogue ones"),
    ("T54", MAT, 'row["A_out_multi_real"] = real["A_out_multi"]', 'row["A_out_multi_real"] = real["A_with_out"]', 1, "the real multi-catalogue anchors are all anchors with an out pair"),
    ("T55", MAT, 'np.mean([tot[r]["A_out_multi"] for r in C.MAIN_RUNS])', 'np.mean([tot[r]["A_out_multi"] for r in C.RUNS])', 1, "the multi-catalogue anchors of the shifted runs include the 2' run"),
    ("T56", MAT, 'row["slot_multi_rows_real"] = real["slot_multi_rows"]', 'row["slot_multi_rows_real"] = real["A_out_multi"]', 1, "the premise check of the real run reports another column"),
    ("T57", MAT, 'max(tot[r]["slot_multi_rows"] for r in C.RUNS)', 'max(tot[r]["slot_multi_rows"] for r in C.MAIN_RUNS)', 1, "the premise check leaves the 2' run out"),
    # --- the child wrapper ---
    ("W01", CH, "throttle._cap_write_summary()  # the line the os._exit below would skip", "pass  # the line the os._exit below would skip", 1, "the stage-1 child leaves no request-cap record"),
    ("W02", CH, "throttle.install()", "pass", 1, "the request counter is not installed in the stage-1 child"),
    ("W03", CH, "stage1.run(raw, out)", "pass", 1, "the stage-1 child does not run stage 1"),
]


# Survivors that are equivalent changes (no count, interval or proof can differ), with the reason.  A survivor NOT listed here fails the check.
EQUIVALENT = {
    "C39": "the guard on a real run without pairs (rn > 0) is redundant: a resample without real pairs gives inf or nan for every run (the real run is common to all runs), the mean over runs is then inf or nan, "
    "and bootstrap_ci keeps only finite means (np.isfinite) and counts the others in n_nan; with or without the guard the same resamples are dropped and counted",
    "C51": "np.clip only guards arcsin against a rounding excess of sin(b) above 1; no input could be found that makes the sum exceed 1 (the north Galactic pole itself, and 2 million random declinations "
    "within 0.001 deg of it at the pole's right ascension, where sin(b) is largest, gave at most exactly 1.0), so the guard cannot be seen from outside; not proven equivalent for every input",
}


def run_tests(tree: Path) -> tuple[int, str]:
    env = {k: v for k, v in os.environ.items() if not k.startswith("V2_")}
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", TEST], cwd=tree, env=env, capture_output=True, text=True)
    tail = [ln for ln in (r.stdout + r.stderr).strip().splitlines() if ln.strip()]
    return r.returncode, (tail[-1] if tail else "")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--scratch", required=True)
    ap.add_argument("--out")
    ap.add_argument("--only", nargs="*", help="mutant ids to run (default: all)")
    a = ap.parse_args()
    t0 = RI.start()
    before = {f: MC.sha(HERE / f) for f in TOOL_FILES + ["mutation_check_chance.py"]}
    tree = Path(a.scratch) / "mut_tree"
    MC.make_tree(tree)
    tool = tree / "benchmark" / "n1_n3"
    rc, last = run_tests(tree)
    print(f"unmutated copy: exit {rc}  {last}")
    if rc:
        print("the tests fail on the unmutated copy: no mutation result is meaningful")
        return 2
    results = []
    for mid, fname, old, new, count, why in MUTANTS:
        if a.only and mid not in a.only:
            continue
        p = tool / fname
        orig = p.read_text(encoding="utf-8")
        if orig.count(old) != count:
            results.append(dict(id=mid, file=fname, status="NOT_APPLIED", why=why, detail=f"old text occurs {orig.count(old)} times, expected {count}"))
            print(f"{mid} NOT APPLIED  ({orig.count(old)} occurrences)  {why}")
            continue
        p.write_text(orig.replace(old, new), encoding="utf-8")
        try:
            rc, last = run_tests(tree)
        finally:
            p.write_text(orig, encoding="utf-8")
        status = "killed" if rc else "SURVIVED"
        results.append(dict(id=mid, file=fname, status=status, why=why, test_tail=last))
        print(f"{mid} {status:8s} {fname:20s} {why}  | {last}", flush=True)
    rc, last = run_tests(tree)
    print(f"restored copy: exit {rc}  {last}")
    after = {f: MC.sha(HERE / f) for f in TOOL_FILES + ["mutation_check_chance.py"]}
    assert before == after, "the checkout's tool files changed during the mutation run"
    n_k = sum(r["status"] == "killed" for r in results)
    n_s = sum(r["status"] == "SURVIVED" for r in results)
    n_n = sum(r["status"] == "NOT_APPLIED" for r in results)
    for r in results:
        if r["status"] == "SURVIVED" and r["id"] in EQUIVALENT:
            r["status"], r["equivalent_because"] = "equivalent", EQUIVALENT[r["id"]]
    n_e = sum(r["status"] == "equivalent" for r in results)
    n_s -= n_e
    print(f"mutants {len(results)}: killed {n_k}, equivalent (documented) {n_e}, survived {n_s}, not applied {n_n}; checkout tool files unchanged (sha-256 before == after)")
    if a.out:
        Path(a.out).write_text(json.dumps(dict(results=results, killed=n_k, equivalent=n_e, survived=n_s, not_applied=n_n, equivalent_reasons=EQUIVALENT, tool_sha256=before), indent=1, ensure_ascii=False))
        RI.write(a.out, inputs=[HERE / f for f in TOOL_FILES + ["mutation_check_chance.py"]] + [HERE.parent.parent / TEST], t0=t0,
                 note=f"mutation check of the N1 chance-match tool: {len(results)} mutants, killed {n_k}, equivalent {n_e}, survived {n_s}, not applied {n_n}",
                 env={}, replace_env=True)  # the copy's tests run without V2_* variables (run_tests)
    return 0 if (n_s == 0 and n_n == 0) else 1


if __name__ == "__main__":
    raise SystemExit(main())
