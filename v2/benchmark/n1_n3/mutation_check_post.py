"""Mutation check of the N1 post-hoc sensitivities tool: does ``test_n1_post_hoc.py`` catch a deliberately wrong tool?

Same method and rules as ``mutation_check_chance.py``: every mutant is a one-place change a careless edit could make (a ``!=`` that becomes ``==``, a column read from the wrong catalogue, a condition that no
longer stops, ...).  Each is applied to a COPY of the tool (never to the checkout), the test file is run on the copy, and the mutant counts as *killed* if a test fails.  A survivor is either fixed with a new
test or written down as an equivalent change (one that cannot change any count, table or exit status) with the reason.  The checkout's tool files are hashed before and after and must be identical; the copy
is made under ``--scratch``; bytecode is not written; the cache provider is off.

Usage:  python benchmark/n1_n3/mutation_check_post.py --scratch DIR [--out result.json] [--only ID ...] [--check-only]
        ``--check-only`` only verifies that every mutant's old text occurs exactly as often as stated (no test is run).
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

LIB, HOC = "n1_post_lib.py", "n1_post_hoc.py"
TOOL_FILES = [LIB, HOC]
TEST = "Preprocess/tests/test_n1_post_hoc.py"

# (id, file, old text, new text, how many times ``old`` must occur, what the change breaks)
MUTANTS = [
    # --- the columns the definition names ---
    ("P01", LIB, 'SIGMA_COL = "poserr_arcsec"', 'SIGMA_COL = "match_separation_arcsec"', 1, "sigma is read from another column of the stage-1 table"),
    ("P02", LIB, 'MAG_COL = {C.AW: "W1mag", C.TM: "Kmag"}', 'MAG_COL = {C.AW: "W1mag", C.TM: "W1mag"}', 1, "the 2MASS magnitude is looked for in a W1 column"),
    ("P03", LIB, 'MAG_COL = {C.AW: "W1mag", C.TM: "Kmag"}', 'MAG_COL = {C.AW: "Kmag", C.TM: "Kmag"}', 1, "the AllWISE magnitude is read from a Ks column"),
    ("P04", LIB, "QUANTILES = (10, 50, 90)", "QUANTILES = (16, 50, 84)", 1, "the quantiles of the definition"),
    ("P05", LIB, 'VARIANTS = ("same_detection", "same_detection_real_edge")', 'VARIANTS = ("same_detection",)', 1, "the second reading of (ii) is not made"),
    # --- the anchor row of a group ---
    ("P06", LIB, "rows = assoc[(assoc.catalog == cat) & cat.isin(C.ANCHORS)]", "rows = assoc[(assoc.catalog == cat)]", 1, "a group anchored on an optical row has an 'anchor row' too"),
    ("P07", LIB, 'first = rows.drop_duplicates("object_id", keep="first")', 'first = rows.drop_duplicates("object_id", keep="last")', 1, "of two rows of the anchor catalogue the last is taken"),
    ("P08", LIB, "atol=1e-9", "atol=1e-3", 2, "a row 0.4'' from the anchor position is the anchor"),
    ("P09", LIB, 'atol=1e-9) & np.isclose(', 'atol=1e-9) | np.isclose(', 1, "a row is at the anchor position when EITHER coordinate agrees"),
    ("P10", LIB, 'out["n_anchor_rows"] = out.n_anchor_rows.fillna(0).astype(int)', 'out["n_anchor_rows"] = out.n_anchor_rows.fillna(1).astype(int)', 1, "a group without an anchor row counts one"),
    ("P11", LIB, 'out["anchor_at_object_position"] = out.anchor_at_object_position.fillna(False).astype(bool)', 'out["anchor_at_object_position"] = out.anchor_at_object_position.fillna(True).astype(bool)', 1, "a group without an anchor row is 'at the position'"),
    ("P12", LIB, "n_anchor_rows_not_one=int((anchors.n_anchor_rows != 1).sum())", "n_anchor_rows_not_one=int((anchors.n_anchor_rows > 1).sum())", 1, "a group without any anchor row is not counted by the premise"),
    ("P13", LIB, "n_anchor_not_at_position=int((~anchors.anchor_at_object_position.astype(bool)).sum())", "n_anchor_not_at_position=int((anchors.anchor_at_object_position.astype(bool)).sum())", 1, "the premise counts the rows that ARE at the position"),
    ("P14", LIB, "return out.merge(n.reset_index(), on=\"object_id\", how=\"left\")", "return out.merge(n.reset_index(), on=\"object_id\", how=\"inner\")", 1, "a group is lost when it has no row count"),
    # --- the magnitude of the anchor row ---
    ("P15", LIB, "return s or str(row)", "return s", 1, "an empty raw id is not the row number (the row check fails for such rows)"),
    ("P16", LIB, 'else str(raw_cid).strip()', 'else str(raw_cid)', 1, "the raw id is not stripped before it is compared"),
    ("P17", LIB, "valid = rows.notna() & (rows >= 0) & (rows < len(t))", "valid = rows.notna() & (rows > 0) & (rows < len(t))", 1, "the raw row 0 is not a row"),
    ("P18", LIB, "valid = rows.notna() & (rows >= 0) & (rows < len(t))", "valid = rows.notna() & (rows >= 0) & (rows <= len(t))", 1, "the row one past the end of the raw table is read"),
    ("P19", LIB, '== str(sub.at[i, "anchor_catalog_object_id"]))', '!= str(sub.at[i, "anchor_catalog_object_id"]))', 1, "the raw row is the anchor's when its id DIFFERS"),
    ("P20", LIB, 'out["anchor_mag_row_ok"] = False', 'out["anchor_mag_row_ok"] = True', 1, "a row that could not be read is 'the anchor's row'"),
    ("P21", LIB, "            if col in t.columns:\n", "            if True:\n", 1, "a raw table without the magnitude column raises"),
    ("P22", LIB, 'c in ("catalog_object_id", "W1mag", "Kmag")', 'c in ("catalog_object_id", "W1mag")', 1, "the Ks column of the 2MASS table is not read"),
    ("P23", LIB, "return dict(n_mag_row_not_anchor=int((~anchors.anchor_mag_row_ok.astype(bool)).sum()), n_mag_missing=int(anchors.anchor_mag.isna().sum()))", "return dict(n_mag_row_not_anchor=int((anchors.anchor_mag_row_ok.astype(bool)).sum()), n_mag_missing=int(anchors.anchor_mag.isna().sum()))", 1, "the premise counts the rows that ARE the anchor's"),
    # --- the detection ids of a run (condition b) ---
    ("P24", LIB, "ids = sorted(assoc.detection_id[assoc.catalog == cat].astype(str))", "ids = list(assoc.detection_id[assoc.catalog == cat].astype(str))", 1, "the id digest depends on the row order"),
    ("P25", LIB, '"\\n".join(ids)', '",".join(ids)', 1, "the id digest is made another way"),
    ("P26", LIB, "t[\"equal\"] = (t.n_real == t.n_run) & (t.sha256_real == t.sha256_run) & t.run.notna()", "t[\"equal\"] = (t.n_real == t.n_run) & t.run.notna()", 1, "two sets of the same size are equal"),
    ("P27", LIB, "t[\"equal\"] = (t.n_real == t.n_run) & (t.sha256_real == t.sha256_run) & t.run.notna()", "t[\"equal\"] = (t.sha256_real == t.sha256_run) & t.run.notna()", 1, "the count is not compared (the digest covers it)"),
    ("P28", LIB, "t[\"equal\"] = (t.n_real == t.n_run) & (t.sha256_real == t.sha256_run) & t.run.notna()", "t[\"equal\"] = (t.n_real == t.n_run) & (t.sha256_real == t.sha256_run)", 1, "a row without a run is only 'not equal' by its missing numbers"),
    ("P29", LIB, 't = runs.merge(real, on=["cone", "catalog"], how="outer")', 't = runs.merge(real, on=["cone", "catalog"], how="inner")', 1, "a run without a real record, or a real record without runs, drops out of the table"),
    ("P30", LIB, 'real = records[records.run == "real"].rename', 'real = records[records.run != "real"].rename', 1, "the shifted runs are compared with each other"),
    ("P31", LIB, 'runs = records[records.run != "real"].rename', 'runs = records[records.run == "real"].rename', 1, "the real run is compared with itself"),
    # --- the 'same detection' subsets ---
    ("P32", LIB, 'key_edge = pd.MultiIndex.from_frame(real[real.in_edge.astype(bool)][ID_KEY].drop_duplicates())', 'key_edge = pd.MultiIndex.from_frame(real[ID_KEY].drop_duplicates())', 1, "the second reading does not ask for the real edge"),
    ("P33", LIB, 'out["same_detection_real_edge"] = is_real | mine.isin(key_edge)', 'out["same_detection_real_edge"] = mine.isin(key_edge)', 1, "a real anchor outside the real edge is cut from the real side of the second reading"),
    ("P34", LIB, 'out["same_detection"] = is_real | mine.isin(key_all)', 'out["same_detection"] = mine.isin(key_all)', 1, "the real rows of the first reading come from the match (no change: real rows are in the key)"),
    ("P35", LIB, 'ID_KEY = ["cone", "anchor", "anchor_detection_id"]', 'ID_KEY = ["anchor", "anchor_detection_id"]', 1, "detections are matched across cones"),
    ("P36", LIB, 'ID_KEY = ["cone", "anchor", "anchor_detection_id"]', 'ID_KEY = ["cone", "anchor_detection_id"]', 1, "detections are matched across catalogues"),
    ("P37", LIB, 'real = anchors[anchors.run == "real"]\n    key_all', 'real = anchors[anchors.run != "real"]\n    key_all', 1, "the shifted anchors are matched against themselves"),
    ("P38", LIB, "return anchors[anchors[variant].astype(bool)].reset_index(drop=True)", "return anchors[~anchors[variant].astype(bool)].reset_index(drop=True)", 1, "the subset keeps the anchors it should cut"),
    ("P39", LIB, "    if variant not in VARIANTS:", "    if False:", 1, "an unknown variant is not refused"),
    # --- the quantile tables (i) ---
    ("P40", LIB, "a = anchors[anchors.cone.isin(cones) & anchors.in_edge.astype(bool)]", "a = anchors[anchors.cone.isin(cones)]", 1, "anchors outside the edge rule are in the quantiles"),
    ("P41", LIB, "a = anchors[anchors.cone.isin(cones) & anchors.in_edge.astype(bool)]", "a = anchors[anchors.in_edge.astype(bool)]", 1, "the quantiles of an arm include the other arm's cones"),
    ("P42", LIB, "\"shifted 1' runs pooled\": a[a.run.isin(C.MAIN_RUNS)]", "\"shifted 1' runs pooled\": a[a.run.isin(tuple(C.RUNS))]", 1, "the 2' run is pooled with the 1' runs"),
    ("P43", LIB, "\"real\": a[a.run == \"real\"]", "\"real\": a[a.run != \"real\"]", 1, "the 'real' anchors are the shifted ones"),
    ("P44", LIB, "[groups[\"shifted 1' runs pooled\"].same_detection.astype(bool)]", "[groups[\"shifted 1' runs pooled\"].same_detection_real_edge.astype(bool)]", 1, "the first reading uses the second reading's flag"),
    ("P45", LIB, "[groups[\"shifted 1' runs pooled\"].same_detection_real_edge.astype(bool)]", "[groups[\"shifted 1' runs pooled\"].same_detection.astype(bool)]", 1, "the second reading uses the first reading's flag"),
    ("P46", LIB, 'if scope_name == "all":', "if False:", 1, "the scope 'all' gets a magnitude of one band"),
    ("P47", LIB, "mag = d.anchor_mag\n", "mag = d.anchor_poserr_arcsec\n", 1, "the magnitude quantiles are those of sigma"),
    ("P48", LIB, "sig = d.anchor_poserr_arcsec", "sig = d.anchor_mag", 1, "the sigma quantiles are those of the magnitude"),
    ("P49", LIB, "np.percentile(v, q)) for q in QUANTILES]", "np.percentile(v, 100 - q)) for q in QUANTILES]", 1, "the 10 % quantile is the 90 % one"),
    ("P50", LIB, 'errors="coerce").dropna(), dtype=float)', 'errors="coerce"), dtype=float)', 1, "a missing value makes every quantile NaN"),
    ("P51", LIB, "n_sigma_missing=int(sig.isna().sum())", "n_sigma_missing=int(sig.notna().sum())", 1, "the number of missing sigmas is the number of present ones"),
    # --- the reproduction check (condition a) ---
    ("P52", LIB, "rtol: float = 0.0) -> dict:", "rtol: float = 1e-6) -> dict:", 1, "the default comparison is not exact"),
    ("P53", LIB, "same = (x.isna() & y.isna()) | np.isclose(x.astype(float), y.astype(float), rtol=rtol, atol=0.0, equal_nan=False)", "same = np.isclose(x.astype(float), y.astype(float), rtol=rtol, atol=0.0, equal_nan=False)", 1, "NaN is different from NaN"),
    ("P54", LIB, "n_diff += int((~same).sum())", "n_diff += int((~same).any())", 1, "a column with several differing cells counts one"),
    ("P55", LIB, "identical=bool(not n_diff and not n_only_new and not n_only_earlier and not missing)", "identical=bool(not n_diff and not n_only_earlier and not missing)", 1, "a row only the new table has does not break identity"),
    ("P56", LIB, "identical=bool(not n_diff and not n_only_new and not n_only_earlier and not missing)", "identical=bool(not n_diff and not n_only_new and not missing)", 1, "a row only the earlier table has does not break identity"),
    ("P57", LIB, "identical=bool(not n_diff and not n_only_new and not n_only_earlier and not missing)", "identical=bool(not n_diff and not n_only_new and not n_only_earlier)", 1, "a column the new table lacks does not break identity"),
    ("P58", LIB, 'on=keys, how="outer", suffixes=("", "__earlier"), indicator=True)', 'on=keys, how="inner", suffixes=("", "__earlier"), indicator=True)', 1, "rows only one side has are not seen"),
    ("P59", LIB, "n_cells_compared=int(len(both) * (len(cols) - len(missing)))", "n_cells_compared=int(len(both) * len(cols))", 1, "cells of a missing column are counted as compared"),
    # --- the tool ---
    ("H01", HOC, 'ASSOC_COLS = M.ASSOC_COLS + ["input_file", "source_row", "poserr_arcsec"]', 'ASSOC_COLS = M.ASSOC_COLS + ["input_file", "source_row"]', 1, "sigma is not read from the stage-1 table"),
    ("H02", HOC, 'ASSOC_COLS = M.ASSOC_COLS + ["input_file", "source_row", "poserr_arcsec"]', 'ASSOC_COLS = M.ASSOC_COLS + ["input_file", "poserr_arcsec"]', 1, "the raw row number of the anchor is not read"),
    ("H03", HOC, 'count("real", read_assoc(wr))', 'count("sh_real", read_assoc(wr))', 1, "the real run is labelled as another run"),
    ("H04", HOC, "C.shift_raw_folder(raw_dir, rawc, arcmin, pa_aw, pa_tm)", "C.shift_raw_folder(raw_dir, rawc, arcmin, pa_tm, pa_aw)", 1, "the two catalogues take each other's direction"),
    ("H05", HOC, "has_ls_rows=bool(len(ls) > 0)", "has_ls_rows=bool(len(ls) >= 0)", 1, "every cone has LS rows"),
    ("H06", HOC, 'abs(float(sj["radius_arcmin"]) - job["radius"]) > 1e-9', 'abs(float(sj["radius_arcmin"]) - job["radius"]) > 1.0', 1, "a cone list with another radius than the raw folder is accepted"),
    ("H07", HOC, 'abs(float(sj["ra"]) - job["ra"]) > 1e-6', 'abs(float(sj["ra"]) - job["ra"]) > 1.0', 1, "a cone list with another RA than the raw folder is accepted"),
    ("H08", HOC, 'abs(float(sj["dec"]) - job["dec"]) > 1e-6', 'abs(float(sj["dec"]) - job["dec"]) > 1.0', 1, "a cone list with another Dec than the raw folder is accepted"),
    ("H09", HOC, "anchors = P.add_anchor_mag(pd.concat(anchors_out, ignore_index=True), raw_dir)", "anchors = pd.concat(anchors_out, ignore_index=True)", 1, "the anchors have no magnitude"),
    ("H10", HOC, "results.sort(key=lambda r: r[\"cone\"][\"cone\"])", "pass", 1, "the cones are written in the order the workers finished"),
    ("H11", HOC, "n_runs_expected = len(results) * len(ALL_RUNS)", "n_runs_expected = len(results)", 1, "the number of expected request records is one per cone"),
    ("H12", HOC, 'return 0 if proof["sent_total"] == 0 and proof["n_cap_records"] == n_runs_expected else 1', 'return 0 if proof["sent_total"] == 0 or proof["n_cap_records"] == n_runs_expected else 1', 1, "a run that sent a request is a success while the record count is right"),
    ("H13", HOC, 'return 0 if proof["sent_total"] == 0 and proof["n_cap_records"] == n_runs_expected else 1', 'return 0 if proof["n_cap_records"] == n_runs_expected else 1', 1, "sent requests are not an error"),
    ("H14", HOC, 'return 0 if proof["sent_total"] == 0 and proof["n_cap_records"] == n_runs_expected else 1', 'return 0 if proof["sent_total"] == 0 else 1', 1, "a missing request record is not an error"),
    ("H15", HOC, 'env={"V2_HTTP_CAP": "1", "PYTHONHASHSEED": "0"}, replace_env=True,\n             extra=dict(tool_sha256', 'env={"V2_HTTP_CAP": "0", "PYTHONHASHSEED": "0"}, replace_env=True,\n             extra=dict(tool_sha256', 1, "the record says the request cap was 0"),
    ("H16", HOC, 'for f in (*TOOL_FILES, "n1_chance_lib.py", "n1_chance_match.py", "_child_stage1.py")', 'for f in ("n1_chance_lib.py", "n1_chance_match.py", "_child_stage1.py")', 1, "the hashes of this tool's own files are not recorded"),
    ("H17", HOC, "if a.jobs <= 1:", "if a.jobs < 1:", 1, "one job runs in a process pool (no change in the output)"),
    # --- the conditions and the report ---
    ("H18", HOC, "expected = int(len(cones) * len(ALL_RUNS) * len(C.ANCHORS))", "expected = int(len(cones) * len(ALL_RUNS))", 1, "one id record per cone and run is expected"),
    ("H19", HOC, '"n_id_unequal": int((~id_check.equal).sum())}', '"n_id_unequal": int((id_check.equal).sum())}', 1, "the number of unequal id sets is the number of equal ones"),
    ("H20", HOC, 'if premise["n_id_records"] != expected:', "if False:", 1, "missing id records do not stop"),
    ("H21", HOC, 'if premise["n_id_unequal"]:', "if False:", 1, "unequal id sets do not stop"),
    ("H22", HOC, 'if premise["n_anchor_rows_not_one"]:', "if False:", 1, "a group without exactly one anchor row does not stop"),
    ("H23", HOC, 'if premise["n_anchor_not_at_position"]:', "if False:", 1, "an anchor row off the anchor position does not stop"),
    ("H24", HOC, 'if premise["n_mag_row_not_anchor"]:', "if False:", 1, "a magnitude read from another row does not stop"),
    ("H25", HOC, 'out[f"share_{v}"] = out[f"A_{v}"] / out.A_all', 'out[f"share_{v}"] = out.A_all / out[f"A_{v}"]', 1, "the share kept is the inverse"),
    ("H26", HOC, 'full = full[full.scope == "all"][["arm", "run", "A"]]', 'full = full[full.scope != "all"][["arm", "run", "A"]]', 1, "the retained table counts a restricted scope"),
    ("H27", HOC, 'res["reproduction"] = P.compare_tables(full["counts"], earlier_counts, keys=["arm", "scope", "run"])', 'res["reproduction"] = P.compare_tables(full["counts"], earlier_counts, keys=["arm", "run"])', 1, "the counts are compared without the scope in the key"),
    ("H28", HOC, 'if not res["reproduction"]["identical"]:', "if False:", 1, "a counts table that does not reproduce does not stop"),
    ("H29", HOC, "    for v in P.VARIANTS:", "    for v in P.VARIANTS[:1]:", 1, "only the first reading of (ii) is made"),
    ("H30", HOC, "rep = CM.build_report(P.restrict(flagged, v), pairs, cones, obj, set_name, n_boot=n_boot)", "rep = CM.build_report(flagged, pairs, cones, obj, set_name, n_boot=n_boot)", 1, "the sensitivity counts the whole anchor table"),
    ("H31", HOC, "for arm, names in CM.arm_cones(set_name, cones) if names for r in", "for arm, names in CM.arm_cones(set_name, cones) for r in", 1, "an arm without cones gets (empty) quantile rows"),
    ("H32", HOC, "        return 2\n", "        return 1\n", 1, "a stopped report has the exit status of a failed run"),
    ("H33", HOC, '    if rep["stop"]:\n        (rep_dir / "STOP.json")', '    if False:\n        (rep_dir / "STOP.json")', 1, "a stopped report writes no stop file and exits 0"),
    ("H34", HOC, 'for k, v in rep["tables"].items():', 'for k, v in list(rep["tables"].items())[:1]:', 1, "only one table is written"),
    # --- the checks before any value ---
    ("H35", HOC, 'return bool(rows) and ok_rows and proof["sent_total"] == 0 and not proof["any_stopped"] and proof["n_cap_records"] > 0', 'return ok_rows and proof["sent_total"] == 0 and not proof["any_stopped"] and proof["n_cap_records"] > 0', 1, "no cone checked is a pass"),
    ("H36", HOC, 'return bool(rows) and ok_rows and proof["sent_total"] == 0 and not proof["any_stopped"] and proof["n_cap_records"] > 0', 'return bool(rows) and proof["sent_total"] == 0 and not proof["any_stopped"] and proof["n_cap_records"] > 0', 1, "a failed cone is not a failed check"),
    ("H37", HOC, 'return bool(rows) and ok_rows and proof["sent_total"] == 0 and not proof["any_stopped"] and proof["n_cap_records"] > 0', 'return bool(rows) and ok_rows and not proof["any_stopped"] and proof["n_cap_records"] > 0', 1, "sent requests do not fail the check"),
    ("H38", HOC, 'return bool(rows) and ok_rows and proof["sent_total"] == 0 and not proof["any_stopped"] and proof["n_cap_records"] > 0', 'return bool(rows) and ok_rows and proof["sent_total"] == 0 and proof["n_cap_records"] > 0', 1, "a stopped run does not fail the check"),
    ("H39", HOC, 'return bool(rows) and ok_rows and proof["sent_total"] == 0 and not proof["any_stopped"] and proof["n_cap_records"] > 0', 'return bool(rows) and ok_rows and proof["sent_total"] == 0 and not proof["any_stopped"]', 1, "no request record is a pass"),
    ("H40", HOC, 'and r["n_anchors"] > 0 and r["n_ir_id_comparisons"] == 12)', 'and r["n_anchors"] >= 0 and r["n_ir_id_comparisons"] == 12)', 1, "a cone without any anchor passes the check"),
    ("H41", HOC, 'and r["n_anchors"] > 0 and r["n_ir_id_comparisons"] == 12)', 'and r["n_anchors"] > 0)', 1, "a check with missing id records passes"),
    ("H42", HOC, 'n_zero_shift_anchor_count_differs=int(len(zero) != len(real))', 'n_zero_shift_anchor_count_differs=int(len(zero) == len(real))', 1, "the zero-shift copy's anchor count is not compared"),
    ("H43", HOC, 'n_zero_shift_anchors_not_same_detection=int((~flagged[flagged.run == "sh_zero"].same_detection).sum())', 'n_zero_shift_anchors_not_same_detection=int((flagged[flagged.run == "sh_zero"].same_detection).sum())', 1, "the zero-shift anchors that ARE the same detection are counted as wrong"),
    ("H44", HOC, 'n_ir_id_sets_differing=int((~idc.equal).sum())', 'n_ir_id_sets_differing=int((idc.equal).sum())', 1, "the number of differing id sets is the number of equal ones"),
    ("H45", HOC, 'n_anchor_table_rows_differing_twice=int(len(real[key].merge(twice[key], how="outer", indicator=True).query("_merge != \'both\'")))', 'n_anchor_table_rows_differing_twice=0', 1, "the determinism of stage 1 is not checked"),
]

# Survivors that are equivalent changes (no count, table, exit status or record can differ), with the reason.  A survivor NOT listed here fails the check.
EQUIVALENT = {
    "P14": "``n`` and ``first`` are built from the same anchor rows, so every group that has an anchor row also has a row count; the left merge loses no group an inner merge would keep",
    "P28": "a row without a run record has NaN in ``n_run``, so ``n_real == n_run`` is already False for it; the explicit ``t.run.notna()`` guard adds nothing",
    "P34": "the real rows are the key of the match (``key_all`` is built from them), so they are in it whether or not ``is_real`` is OR-ed in; the guard of the first reading is redundant (the second reading needs it: P33)",
    "H17": "a pool of one worker runs the same jobs as the in-process loop and the results are sorted afterwards, so the files are the same; only the progress lines differ",
}


def run_tests(tree: Path) -> tuple[int, str]:
    env = {k: v for k, v in os.environ.items() if not k.startswith("V2_")}
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", TEST], cwd=tree, env=env, capture_output=True, text=True)
    tail = [ln for ln in (r.stdout + r.stderr).strip().splitlines() if ln.strip()]
    return r.returncode, (tail[-1] if tail else "")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--scratch")
    ap.add_argument("--out")
    ap.add_argument("--only", nargs="*", help="mutant ids to run (default: all)")
    ap.add_argument("--check-only", action="store_true", help="only check that every old text occurs the stated number of times")
    a = ap.parse_args()
    if a.check_only:
        bad = 0
        for mid, fname, old, new, count, why in MUTANTS:
            n = (HERE / fname).read_text(encoding="utf-8").count(old)
            if n != count or old == new:
                bad += 1
                print(f"{mid}: old text occurs {n} times, expected {count}" + ("; old == new" if old == new else ""))
        ids = [m[0] for m in MUTANTS]
        assert len(ids) == len(set(ids)), "duplicate mutant ids"
        print(f"{len(MUTANTS)} mutants, {bad} not applicable")
        return 1 if bad else 0
    if not a.scratch:
        ap.error("--scratch is required")
    t0 = RI.start()
    before = {f: MC.sha(HERE / f) for f in TOOL_FILES + ["mutation_check_post.py"]}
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
    after = {f: MC.sha(HERE / f) for f in TOOL_FILES + ["mutation_check_post.py"]}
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
        RI.write(a.out, inputs=[HERE / f for f in TOOL_FILES + ["mutation_check_post.py"]] + [HERE.parent.parent / TEST], t0=t0,
                 note=f"mutation check of the N1 post-hoc sensitivities tool: {len(results)} mutants, killed {n_k}, equivalent {n_e}, survived {n_s}, not applied {n_n}",
                 env={}, replace_env=True)  # the copy's tests run without V2_* variables (run_tests)
    return 0 if (n_s == 0 and n_n == 0) else 1


if __name__ == "__main__":
    raise SystemExit(main())
