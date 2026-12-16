#!/usr/bin/env python3
"""Mutation check of the reconstruction tool (PREREG_RECONSTRUCTION_2026-12-11.md section 16; synthetic tables only, no stored value is opened).

    mutation_check.py --check                       every snippet occurs exactly once and every mutated file still parses (nothing is run)
    mutation_check.py --run --out DIR [--jobs 3] [--only id,id]

One mutation = one text replacement in ONE copy of the tool files (``recon_*.py``, ``reconstruct.py``, ``run_info.py``, ``facts/input_blobs.csv``) in a temporary
tree; the tool files of the repository are never touched (their md5 is recorded before and after).  The unchanged copy must pass the whole test file first
(baseline); then ``Preprocess/tests/test_replay_reconstruct.py`` runs against each mutated copy (``RECON_LIB_DIR``) and stops at the first failure
(``-x``).  killed = the test file fails (or hangs: timeout), survived = it passes.  A survivor is either a test that is missing or a mutation that does not
change behaviour; each survivor is judged by hand and written next to the table (never silently counted as dead).

Why a text mutation list and not a generic mutator: the list is the set of mistakes that would make the reconstruction test say something false (a density
copy that is not swapped, a recorder that is not inherited, an injection that is not made, a tolerance instead of bits, a disk guard that does not stop ...),
named before the tool met any stored value, so the check measures the tests against the risks of this test, not against random edits.
"""
from __future__ import annotations

import argparse
import ast
import concurrent.futures as cf
import csv
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
V2 = HERE.parents[3]
sys.path.insert(0, str(V2 / "benchmark"))
import run_info as RI  # noqa: E402

TEST_FILE = V2 / "Preprocess" / "tests" / "test_replay_reconstruct.py"
TOOL_FILES = ("recon_lib.py", "recon_field.py", "recon_run.py", "recon_io.py", "reconstruct.py", "picked_columns.py")

MUTATIONS: list = []


def M(mid, file, old, new, why, registered=False):
    MUTATIONS.append(dict(id=mid, file=file, old=old, new=new, why=why, registered=registered))


LIB, FLD, RUN, IO_, DRV, PCK = "recon_lib.py", "recon_field.py", "recon_run.py", "recon_io.py", "reconstruct.py", "picked_columns.py"

# ---------------------------------------------------------------------------------------------------- the five named by the evaluation session
M("density_copy_QSO_OPT_not_swapped", LIB, "            if label in self.skip:\n                continue\n",
  '            if label in self.skip or label == "QSO_OPT":\n                continue\n', "the Stage 5 copy of qso_options keeps its own density function", True)
M("density_copy_BGS_not_swapped", LIB, "            if label in self.skip:\n                continue\n",
  '            if label in self.skip or label == "BGS.QSO_OPT":\n                continue\n', "the bgs copy keeps its own density function", True)
M("density_copy_SPARSE_not_swapped", LIB, "            if label in self.skip:\n                continue\n",
  '            if label in self.skip or label == "SPARSE.QSO_OPT":\n                continue\n', "the sparse copy keeps its own density function", True)
M("recorder_not_inherited_by_partial_tables", LIB, "    def _constructor(self):\n        return RecordingFrame\n",
  "    def _constructor(self):\n        return pd.DataFrame\n", "copies and partial tables are plain DataFrames: the columns read from them are not recorded", True)
M("fuse_injection_omitted", LIB, "            if s.calls != 1:\n                return res\n", "            if True:\n                return res\n",
  "the stored P is never put in: steps 2 and 3 silently run on the code's own P", True)
M("bits_become_tolerance", LIB, "    return (a.view(np.int64) == b.view(np.int64)) | (np.isnan(a) & np.isnan(b))",
  "    return np.isclose(a, b, rtol=1e-12, atol=0.0) | (np.isnan(a) & np.isnan(b))", "bitwise comparison replaced by a relative tolerance of 1e-12", True)
M("control_compare_tolerance", RUN,
  '                d = ~L.same_bits(pd.to_numeric(a[c], errors="coerce"), pd.to_numeric(b[c], errors="coerce"))',
  '                d = ~np.isclose(pd.to_numeric(a[c], errors="coerce"), pd.to_numeric(b[c], errors="coerce"), rtol=1e-9, atol=0.0, equal_nan=True)',
  "the speed-path control compares with a tolerance", True)

# ----------------------------------------------------------------------------------------------------------------- bits / recorder
M("bits_nan_not_equal", LIB, "    return (a.view(np.int64) == b.view(np.int64)) | (np.isnan(a) & np.isnan(b))", "    return a.view(np.int64) == b.view(np.int64)",
  "NaN != NaN: a row with a missing value on both sides counts as different")
M("recorder_getitem_silent", LIB, '        self._note(key, "getitem")\n        return super().__getitem__(key)', "        return super().__getitem__(key)",
  "df[name] is not recorded")
M("recorder_contains_silent", LIB, '        self._note(key, "contains", present=r)\n', "", "name in df is not recorded")
M("recorder_absent_recorded_as_present", LIB, "rec.note(n, kind, (n in cols) if present is None else present)", "rec.note(n, kind, True)",
  "a column the table does not have is recorded as present")
M("recorder_never_activated", LIB, "            st.enter_context(recorder.active())", "            pass", "run_stage5 never switches the recorder on")
M("recorder_frame_not_used", LIB, "    tbl = RecordingFrame(table.copy())", "    tbl = table.copy()", "Stage 5 reads a plain DataFrame")

# ------------------------------------------------------------------------------------------------------------------ injections
M("fuse_injected_on_every_call", LIB, "            if s.calls != 1:\n                return res\n", "            if False:\n                return res\n",
  "the second fusion (without catalogue labels) is injected too")
M("fuse_used_dropped", LIB, "                out.append((p, used))", "                out.append((p, []))", "the original's used-evidence list is dropped")
M("fuse_length_unchecked", LIB, "            if len(res) != len(s.P):", "            if False:", "fused rows against stored rows are not checked")
M("fuse_injected_for_rows_without_stored_p", LIB, "                if s.has[i]:", "                if True:", "rows without a stored P get NaN")
M("fuse_not_restored", LIB, "    def __exit__(self, *exc):\n        self.s5.fuse_many = self.orig", "    def __exit__(self, *exc):\n        pass",
  "fuse_many stays patched after the run")
M("density_query_rows_have_finite_g", LIB, "np.concatenate([ref[\"gaia_dr3__phot_g_mean_mag\"].to_numpy(float), np.full(nq, np.nan)]),",
  "np.concatenate([ref[\"gaia_dr3__phot_g_mean_mag\"].to_numpy(float), np.full(nq, 15.0)]),", "the query rows enter the k-d tree")
M("density_returns_head_not_tail", LIB, "            return np.asarray(res)[len(ref):]", "            return np.asarray(res)[:nq]", "the density of the reference rows is returned")
M("tripwire_counts_everything_inside", LIB, "            if owner._inside:\n                owner.trees_inside += 1", "            if True:\n                owner.trees_inside += 1",
  "a tree built outside a wrapper is counted as inside")
M("tripwire_not_restored", LIB, "        self._sps.cKDTree = self._tree\n        if exc_type is None:", "        if exc_type is None:", "cKDTree stays patched")
M("density_functions_not_restored", LIB, "        for mod, fname, orig in self._saved:\n            setattr(mod, fname, orig)\n        self._sps.cKDTree = self._tree",
  "        self._sps.cKDTree = self._tree", "the density functions stay swapped")
M("copy_count_rule_off", LIB, "if self.expected is not None and len(copies) != self.expected:", "if False:", "a different number of copies than expected is accepted")
M("late_copy_check_off", LIB, "            if late:\n", "            if False:\n", "a qso_options copy loaded during the run is not noticed")
M("copies_scan_every_live_module", LIB, "    for o in version._created:", "    for o in live_density_modules(root):",
  "copies of another Version in the process are counted as this Version's")
M("copies_no_snapshot_scan", LIB, "    for o in version._created:", "    for o in []:", "a copy not reachable by attributes is not found")
M("copies_no_attribute_walk", LIB, '    walk(version.s5, "")\n', "    pass\n", "copies are only found by the load snapshot (labels change)")

# --------------------------------------------------------------------------------------------------------------- run / tables
M("float_parse_probe_unchecked", LIB, "            if same_bits(got, x).all():\n                _EXACT_KW = kw", "            if True:\n                _EXACT_KW = kw",
  "the first parser option is taken without checking its bits (pandas 3.0 default is one ulp off)")
M("float_parse_never_stops", LIB, '            raise ReconError("this pandas does not parse CSV floats bit-exactly with any known option")', "            _EXACT_KW = {}",
  "no exact parser: carry on with the default")
M("output_read_with_default_floats", LIB, 'dtype={"object_id": str}, low_memory=False, **exact_float_kwargs())', 'dtype={"object_id": str}, low_memory=False)',
  "the Stage 5 output CSV is read with the pandas default")
M("table_keeps_stage5_output_columns", LIB, "    drop = [c for c in base.columns if is_stage5_output(c)]", "    drop = []", "stored output columns go into Stage 5's input")
M("unpaired_evidence_rows_paired_with_row_0", LIB, ".fillna(-1).astype(int).to_numpy()", ".fillna(0).astype(int).to_numpy()", "an evidence row without a partner takes row 0")
M("output_prefix_rule_loses_prior_", LIB, 'STAGE5_OUT_PREFIX = ("likelihood_", "p_star", "p_galaxy", "p_qso", "field_prior_", "prior_")',
  'STAGE5_OUT_PREFIX = ("likelihood_", "p_star", "p_galaxy", "p_qso", "field_prior_")', "stored prior_* columns stay in the input")
M("arm_S3_without_sdss", LIB, ', ("sdss_dr18_photoobj__r", "std_mag__sdss_r")),', "),", "S3 fills only two of the three r columns")
M("arm_O_length_unchecked", LIB, "        if o_r is None or len(o_r) != len(t):", "        if o_r is None:", "arm O accepts a wrong number of r values")
M("env_halt_off", LIB, '    if bad:\n        raise ReconError(f"V2_* variables set: {bad}")', '    if False:\n        raise ReconError(f"V2_* variables set: {bad}")',
  "V2_* variables do not stop the run")
M("output_rows_unchecked", LIB,
  '    if len(res) != len(table) or not np.array_equal(res["object_id"].to_numpy(object), table["object_id"].to_numpy(object)):', "    if False:",
  "Stage 5 output rows are not checked against the input rows")
M("read_table_patch_not_restored", LIB, '        st.callback(setattr, s5.TABLE_IO, "read_table", orig_rt)\n', "", "TABLE_IO.read_table stays patched")

# ------------------------------------------------------------------------------------------------------------------- one field
M("tripwire_check_off", RUN, '        if d is not None and d["trees_outside"] > 0:', "        if False:", "a density copy that built its own tree does not stop the run")
M("touch_axis_inverted", RUN, "    touch = (~L.same_bits(r_N, r_S3))[np.where(paired, pos, 0)] & paired", "    touch = (L.same_bits(r_N, r_S3))[np.where(paired, pos, 0)] & paired",
  "the 닿음 axis is inverted")
M("upper_reference_equals_lower", RUN, "    return lo, hi, len(extra)", "    return lo, lo, len(extra)", "the density bracket has no upper end")
M("speed_path_without_reference_table", RUN, "    kw = dict(density_ref=ref if fast else None,", "    kw = dict(density_ref=None,",
  "the evidence rows alone build the density tree (the crowded-field failure)")
M("control_ignores_text_columns", RUN, '            if a[c].dtype.kind == "f" or b[c].dtype.kind == "f":', "            if True:",
  "labels are compared as numbers (all NaN, so always equal)")
M("control_compares_only_real_run", RUN, '    for which, label in ((0, "real"), (1, "stored")):', '    for which, label in ((0, "real"),):',
  "the control skips the run with the stored P injected")
M("control_skips_the_label_column", RUN, "        for c in sorted(L.OUT_KEEP):", '        for c in sorted(L.OUT_KEEP - {"primary_class"}):',
  "the control does not compare the label")
M("control_fast_path_uses_the_whole_table", RUN,
  '            sub_t, sub_pos, _ = L.build_table(inp_full_table.blind_rows[inp_full_table.blind_rows["object_id"].isin(set(ev["object_id"]))], ev)',
  "            sub_t, sub_pos, _ = L.build_table(inp_full_table.blind_rows, ev)", "the speed path of the control is the full path (the control compares a path with itself)")

M("step1_against_the_wrong_columns", FLD, 's1 = float_stage(acc, f"{a}.s1", _P(real, L.PT_COLS), stored_PT, paired)',
  's1 = float_stage(acc, f"{a}.s1", _P(real, L.PT_COLS), stored_P, paired)', "step 1 is judged against p_* instead of p_*_training_prior")
M("step2_from_the_real_run", FLD, 's2 = float_stage(acc, f"{a}.s2", _P(stor, L.P_COLS), stored_P, paired)',
  's2 = float_stage(acc, f"{a}.s2", _P(real, L.P_COLS), stored_P, paired)', "step 2 uses the run without the injection")
M("step3_from_the_real_run", FLD, '        lab = L.same_str(stor["primary_class"], tgt) & paired & tgt.notna().to_numpy(bool)',
  '        lab = L.same_str(real["primary_class"], tgt) & paired & tgt.notna().to_numpy(bool)', "step 3 uses the run without the injection")
M("end_to_end_p_from_the_injected_run", FLD, 'e2 = float_stage(acc, f"{a}.e2e_p", _P(real, L.P_COLS), stored_P, paired)',
  'e2 = float_stage(acc, f"{a}.e2e_p", _P(stor, L.P_COLS), stored_P, paired)', "the end to end run is the injected one")
M("unpaired_rows_count_as_same", FLD, "    same = rows_same3(ours, ref) & paired\n", "    same = rows_same3(ours, ref)\n", "a row without a partner can match")
M("cell8_stored_axis_swapped", FLD, 'for sk, sv in (("eq_stored", eq_stored), ("ne_stored", ~eq_stored)):',
  'for sk, sv in (("eq_stored", ~eq_stored), ("ne_stored", eq_stored)):', "the 8-cell table swaps equal / different to the stored value")
M("post_rows_include_missing_target", FLD, "    post = (tgt.notna() & (tgt != stored_primary)).to_numpy(bool) if has_target else np.zeros(n, bool)",
  "    post = (tgt != stored_primary).to_numpy(bool) if has_target else np.zeros(n, bool)", "rows without a base_class count as post-processed")
M("mismatch_basis_counted_for_all_rows", FLD, "pd.Series(basis, dtype=object)[mis].fillna", "pd.Series(basis, dtype=object).fillna",
  "the basis value is tallied for every row, not for the mismatched rows")
M("words_c12_phrase_without_step1_mismatch", FLD, "        if ok2 and ok3 and not ok1:", "        if ok2 and ok3:", "the 'C12류' phrase is given even when step 1 matched")
M("words_given_to_the_current_code", FLD, "    if not era:\n        return out", "    if False:\n        return out", "the current-code version gets a reading word")
M("words_ignore_step3", FLD, 'out["word"] = "재생 가능" if (ok2 and ok3) else "부분 재생"', 'out["word"] = "재생 가능" if ok2 else "부분 재생"',
  "the cell word ignores step 3")
# added after the evaluation session's review of f0de1da (its own five mutations: three were killed, these two survived; marked "ES 검토" in `why`); the three
# "작업 세션 보탬" lines are the neighbours of the same two code lines (the other terms of the condition), added so the new tests are measured on the whole line
M("words_c12_phrase_without_step3_match", FLD, "        if ok2 and ok3 and not ok1:", "        if ok2 and not ok1:",
  "ES 검토: the 'C12류' phrase is given when steps 1 and 3 differ and step 2 matches (step 3 is not asked)")
M("ne3_label_and_status_joined_by_or", FLD, 'S["stor"]["primary_class"]) & L.same_str(N["stor"]["classification_status"],',
  'S["stor"]["primary_class"]) | L.same_str(N["stor"]["classification_status"],',
  "ES 검토: N != S3 at step 3 needs the label AND the status to differ (a row that differs in only one of them is not counted)")
M("words_c12_phrase_without_step2_match", FLD, "        if ok2 and ok3 and not ok1:", "        if ok3 and not ok1:",
  "작업 세션 보탬: the 'C12류' phrase is given when step 2 differs (step 2 is not asked)")
M("ne3_ignores_the_status", FLD, 'ne3 = ~(L.same_str(N["stor"]["primary_class"], S["stor"]["primary_class"]) & L.same_str(N["stor"]["classification_status"],\n'
  '                                                                                                    S["stor"]["classification_status"])) & paired',
  'ne3 = ~L.same_str(N["stor"]["primary_class"], S["stor"]["primary_class"]) & paired', "작업 세션 보탬: a status-only difference between N and S3 is not counted at step 3")
M("ne3_ignores_the_label", FLD, 'ne3 = ~(L.same_str(N["stor"]["primary_class"], S["stor"]["primary_class"]) & L.same_str(N["stor"]["classification_status"],\n'
  '                                                                                                    S["stor"]["classification_status"])) & paired',
  'ne3 = ~L.same_str(N["stor"]["classification_status"], S["stor"]["classification_status"]) & paired',
  "작업 세션 보탬: a label-only difference between N and S3 is not counted at step 3")
M("parent_flag_counts_the_string_nan", FLD, ' & (s.astype(str).str.lower() != "nan")', "", "the text 'nan' counts as a parent id")
M("xray_prefix_list_loses_erosita", FLD, 'XRAY_PREFIXES = ("chandra_csc_2_0", "xmm_4xmm_dr13", "erosita_erass1")', 'XRAY_PREFIXES = ("chandra_csc_2_0", "xmm_4xmm_dr13")',
  "eROSITA is not an X-ray catalogue")
M("catalog_prefix_cut_at_16", FLD, '    return s[:32] or "catalog"', '    return s[:16] or "catalog"', "the era 32-character prefix rule is not followed")
M("cross_parent_rows_not_split", FLD, 'acc.add(f"cross.{scope}.post_parent_rows", (post & par).sum())', 'acc.add(f"cross.{scope}.post_parent_rows", post.sum())',
  "post-processed parent rows are all post-processed rows")

# ---------------------------------------------------------------------------------------------------------------- files / disk
M("disk_guard_off", IO_, "        if free < need:", "        if False:", "a full disk does not stop the run")
M("disk_guard_ignores_the_field_size", IO_, "        need = 3 * sum(sizes) + self.margin", "        need = self.margin", "the guard checks only the margin")
M("pack_cleanup_deletes_nothing", IO_, "                p.unlink()\n                gone.append(p.name)", "                gone.append(p.name)", "fetched packs stay on the disk")
M("pack_cleanup_deletes_the_clone_state", IO_, "            if p.name not in self._base:", "            if True:", "the packs of the clone itself are deleted")
M("no_space_error_not_a_stop", IO_, "            if e.errno == errno.ENOSPC:", "            if False:", "ENOSPC while writing a blob is a plain error")
M("reader_uses_pandas_default_floats", IO_, "    return version.s5.TABLE_IO.read_table(path, **{**L.exact_float_kwargs(), **kw})", "    return version.s5.TABLE_IO.read_table(path, **kw)",
  "stored files are read with the pandas default float parser")
M("chunked_read_drops_a_row_per_chunk", IO_, '        rows.append(ch[ch["object_id"].isin(ids)])', '        rows.append(ch[ch["object_id"].isin(ids)].iloc[1:])',
  "the chunked read of the evidence rows loses one row per chunk")
M("qso_options_r_not_read", IO_, 'usecols=lambda c: c in ("object_id", "ra", "dec", "r", "base_class")', 'usecols=lambda c: c in ("object_id", "ra", "dec", "base_class")',
  "arm O has no r")

# --------------------------------------------------------------------------------------------------------------------- driver
M("fields_run_without_control_verdict", DRV, '    if fast and not (ok_file.exists() and ok_file.read_text().strip() == "1"):', "    if False:",
  "the speed path runs without a passed control")
M("controls_pass_with_differences", DRV, '    ok = total.c["control.rows_any_diff"] == 0 and total.c["control.n_rows"] > 0', '    ok = total.c["control.n_rows"] > 0',
  "the controls pass although a row differs")
M("controls_pass_with_zero_rows", DRV, '    ok = total.c["control.rows_any_diff"] == 0 and total.c["control.n_rows"] > 0', '    ok = total.c["control.rows_any_diff"] == 0',
  "the controls pass without having compared a row")
M("stale_control_verdict_kept", DRV, '    (out / "speed_path_ok.txt").unlink(missing_ok=True)', "    pass", "a half-run controls stage keeps the earlier verdict")
M("aggregate_writes_a_partial_table", DRV, '    if missing:\n        raise L.ReconError(f"incomplete', '    if False:\n        raise L.ReconError(f"incomplete',
  "tables are written when fields are missing")
M("cache_arms_mix_not_checked_in_aggregate", DRV, "    if len(modes) != 1:", "    if False:", "a cache of mixed arms / paths is summed")
M("cache_arms_mix_not_checked_in_resume", DRV, "            if old_mode != mode:", "            if False:", "a resumed run with other arms / path carries on")
M("field_packs_not_deleted", DRV, "    shutil.rmtree(dest, ignore_errors=True)\n    store.cleanup()", "    shutil.rmtree(dest, ignore_errors=True)", "packs stay after a field")
M("field_files_not_deleted", DRV, "    shutil.rmtree(dest, ignore_errors=True)\n    store.cleanup()", "    store.cleanup()", "blob files stay after a field")
M("control_list_takes_four", DRV, "        out += [(s, f) for f in names[:5]]", "        out += [(s, f) for f in names[:4]]", "only four control fields per set")
M("control_list_not_sorted", DRV, "        names = sorted(f for (ss, f) in blobs if ss == s)", "        names = [f for (ss, f) in blobs if ss == s]", "control fields by file order")
M("era_copy_count_changed", DRV, 'EXPECTED_COPIES = {"era": 3}', 'EXPECTED_COPIES = {"era": 4}', "the registered era copy count is wrong")
M("disk_stop_swallowed", DRV, "            print(f\"DISK STOP: last finished field {last}; nothing is reported\", file=sys.stderr)\n            raise\n",
  "            print(f\"DISK STOP: last finished field {last}; nothing is reported\", file=sys.stderr)\n            pass\n", "a disk stop does not stop the run")
M("current_version_gets_words_in_tables", DRV, '        w = F.words(dict(acc.c), era=(version == "era"), blind=(kind == "blind"))',
  '        w = F.words(dict(acc.c), era=True, blind=(kind == "blind"))', "words are attached to the current-code version")
M("full_run_arms_include_O", DRV, 'arms_full=tuple(x for x in a.arms.split(",") if x != "O"),', 'arms_full=tuple(a.arms.split(",")),',
  "arm O is run on the full-run evidence (which has no base_class r)")

# ------------------------------------------------------------------ which code is run (added after the ES review of f0de1da: "now" = origin/main at the run)
M("identity_tree_not_compared", LIB, "    if got != want:\n        raise ReconError(f\"{pre_dir} is not v2/Preprocess of commit", "    if False:\n        raise ReconError(f\"{pre_dir} is not v2/Preprocess of commit",
  "the bytes of the directory are not compared with the commit's v2/Preprocess")
M("identity_accepts_a_short_id_or_a_name", LIB, "    if not re.fullmatch(r\"[0-9a-f]{40}\", str(commit)):", "    if False:", "a branch name or a short id is taken for the commit")
M("identity_accepts_a_tag_object", LIB, "    if _git([\"rev-parse\", \"--verify\", f\"{commit}^{{commit}}\"], cwd=repo) != commit:", "    if False:",
  "the id of an annotated tag (which peels to a commit) is taken for the commit id")
M("identity_hash_includes_bytecode", LIB, ", \":(exclude,glob)**/__pycache__/**\", \":(exclude,glob)**/*.pyc\"]", "]", "__pycache__ and .pyc files change the tree id")
M("identity_hash_includes_stray_pyc", LIB, ", \":(exclude,glob)**/*.pyc\"]", "]", "a stray .pyc file outside a __pycache__ folder changes the tree id")
M("identity_hash_obeys_gitignore", LIB, "[\"add\", \"-A\", \"-f\", \"--\", \".\",", "[\"add\", \"-A\", \"--\", \".\",", "a .gitignore inside the directory hides files from the hash")
M("identity_hash_ignores_the_mode_of_files", LIB, 'cmd = ["git", "-c", "core.autocrlf=false", "-c", "core.safecrlf=false"]',
  'cmd = ["git", "-c", "core.autocrlf=false", "-c", "core.safecrlf=false", "-c", "core.fileMode=false"]', "the executable bit is not part of the hash")
M("driver_era_accepts_now_commit", DRV, '        if a.now_commit:\n            raise L.ReconError("--now-commit is for --version now only")', "        if False:\n            raise L.ReconError(\"--now-commit is for --version now only\")",
  "an era run with a --now-commit is taken (the commit would be recorded for code it does not name)")
M("driver_now_run_without_proof", DRV, "    ident = L.verify_code_identity(a.pre_dir, a.now_commit, a.repo)", "    ident = {\"commit\": a.now_commit, \"preprocess_tree\": \"0\" * 40}",
  "the commit is written down without comparing the directory with it")
M("driver_other_identity_in_cache_accepted", DRV, "    if path.exists() and json.loads(path.read_text()) != ident:", "    if False:", "counters of two code trees are summed into one cache")
M("driver_controls_do_not_prove_the_code", DRV, "    L.assert_clean_env()\n    code_identity(a)\n", "    L.assert_clean_env()\n", "the controls run on code that has not been proven")
M("driver_fields_record_the_era_tree_for_now", DRV, 'ident["preprocess_tree"] if ident else cv[key]["preprocess_tree_at_parent"]', 'cv[key]["preprocess_tree_at_parent"]',
  "a field of the current version carries the tree name of the era table")
M("aggregate_without_code_identity_accepted", DRV, "        if not ipath.exists():\n            raise L.ReconError", "        if False:\n            raise L.ReconError",
  "a current-version table is written for a cache that never proved its code")
M("aggregate_does_not_check_field_trees", DRV, "        if wrong:\n            raise L.ReconError", "        if False:\n            raise L.ReconError", "fields of other code are summed with the proven code")
M("run_info_without_code_commit", DRV, "    if ident:\n        extra[\"code_commit\"]", "    if False:\n        extra[\"code_commit\"]", "the run_info of a current-version table does not name the commit")

# ------------------------------------------------ found in the values stage (field bngp_207m05 has no gaia_dr3__* column): the reference table reads an absent column as NaN
M("ref_tables_index_stored_columns_directly", RUN, "    lo = blind_light.reindex(columns=cols).reset_index(drop=True)", "    lo = blind_light[cols].reset_index(drop=True)",
  "작업 세션 보탬: 실제 값 실행에서 발견 — 저장된 표에 없는 열(Gaia G)을 NaN으로 읽지 않고 KeyError로 멈춘다")
M("ref_tables_extra_rows_are_gaia_sources_without_a_g_column", RUN, "    g_extra = 0.0 if REF_COLS[2] in blind_light.columns else np.nan", "    g_extra = 0.0",
  "작업 세션 보탬: 실제 값 실행에서 발견 — G 열이 없는 필드의 위쪽 기준표가 qso_options 전용 행을 Gaia 원천(G=0.0)으로 센다")
M("absent_column_counter_not_written", RUN, '        out["blind"].add(k, v)', '        out["blind"].add(k, 0)',
  "작업 세션 보탬: 실제 값 실행에서 발견 — 저장된 표에 열이 없는 필드가 집계에서 보이지 않는다")
M("absent_column_counter_inverted", RUN, "int(c not in inp.blind_light.columns) for c in REF_COLS", "int(c in inp.blind_light.columns) for c in REF_COLS",
  "작업 세션 보탬: 실제 값 실행에서 발견 — 열 없음 표지가 거꾸로 센다")

# ---------------------------- conditions of the evaluation session after the defect: column list, which tool code computed a field, re-computing fields and comparing bytes
WHY = "작업 세션 보탬: 값 단계 결함 뒤 ES 조건 — "
M("only_controls_is_every_field", DRV, '    if only == "controls":\n        return control_list(blobs)', '    if only == "controls":\n        return keys', WHY + "--only controls computes every field")
M("only_unknown_tag_accepted", DRV, "    if bad:\n        raise L.ReconError(f\"--only: unknown field tags", "    if False:\n        raise L.ReconError(f\"--only: unknown field tags", WHY + "a misspelt field tag is taken")
M("only_ignored_by_fields", DRV, "    keys = select_fields(blobs, a.only)\n    tool = tool_identity()", "    keys = sorted(blobs)\n    tool = tool_identity()", WHY + "fields ignores --only")
M("sidecar_not_written", DRV, "        sidecar_path(cp).write_text(", "        (lambda *_: None)(", WHY + "no record of the tool code next to the field file")
M("sidecar_record_inside_the_field_file", DRV, '"recorder": res["recorder"], "info": res["info"]}, default=str))', '"recorder": res["recorder"], "info": res["info"], "tool": tool}, default=str))',
  WHY + "the field file's bytes depend on the tool record")
M("tool_dirty_never_reported", DRV, "        dirty = bool(st.strip())", "        dirty = False", WHY + "a tool that differs from its commit is reported as clean")
M("tool_dirty_counts_other_files", DRV, '"--untracked-files=all", "--", *TOOL_FILES]', '"--untracked-files=all", "--", "."]', WHY + "any file next to the tool makes it 'dirty'")
M("tool_hash_of_the_wrong_file", DRV, 'files = {f: hashlib.sha256((here / f).read_bytes()).hexdigest() for f in TOOL_FILES}', 'files = {f: hashlib.sha256((here / TOOL_FILES[0]).read_bytes()).hexdigest() for f in TOOL_FILES}',
  WHY + "every tool file gets the hash of the first")
M("assumed_commit_marked_recorded", DRV, 'out[tag] = {"commit": assume, "dirty": None, "source": "assumed"}', 'out[tag] = {"commit": assume, "dirty": None, "source": "recorded"}', WHY + "an assumed commit looks recorded")
M("missing_record_without_assumption_accepted", DRV, "        if not assume:\n            raise L.ReconError(f\"{len(missing)} fields have no record", "        if False:\n            raise L.ReconError(f\"{len(missing)} fields have no record",
  WHY + "fields without a record of the tool code are tabulated")
M("assumed_commit_not_validated", DRV, '        if not re.fullmatch(r"[0-9a-f]{40}", assume):', "        if False:", WHY + "a short id or a name is taken for the tool commit")
M("tool_commit_counts_not_written", DRV, '    extra["tool_commit_counts"] = counts', '    extra["tool_commit_counts"] = {}', WHY + "run_info has no count of fields per tool commit")
M("tool_commit_by_field_one_for_all", DRV, '    extra["tool_commit_by_field"] = {tag: t["commit"] for tag, t in sorted(tools.items())}', '    extra["tool_commit_by_field"] = {tag: next(iter(counts)) for tag, t in sorted(tools.items())}',
  WHY + "every field gets the first commit")
M("compare_cache_same_when_both_exist", DRV, '"same": bool(have[0] and have[1] and so == sn)', '"same": bool(have[0] and have[1])', WHY + "two different files count as the same")
M("compare_cache_exit_code_always_zero", DRV, "    return 0 if n_same == len(rows) else 2", "    return 0", WHY + "a difference does not change the exit code")
M("compare_cache_skips_control_files", DRV, "        if po.exists() and pn.exists():\n            pairs.append((name, po, pn))", "        if False:\n            pairs.append((name, po, pn))", WHY + "control.csv and the speed-path verdict are not compared")
M("compare_cache_hash_of_old_for_new", DRV, "so, sn = (sha256_file(po) if have[0] else \"\"), (sha256_file(pn) if have[1] else \"\")", "so, sn = (sha256_file(po) if have[0] else \"\"), (sha256_file(po) if have[1] else \"\")", WHY + "the new file is never read")
M("picked_flag_misses_one_file", PCK, '                if cell and 0 < n < cell["files"]:', '                if cell and 0 < n < cell["files"] - 1:', WHY + "a column in 199 of 200 files counts as in every file")
M("picked_leaves_out_built_names", PCK, "    names = sorted((set(consts) & all_cols) | set(built))", "    names = sorted(set(consts) & all_cols)", WHY + "the p_* columns the tool builds are not listed")
M("picked_file_count_is_the_minimum", PCK, '            cell["files"] = max(cell["files"], int(r["n_fields_with_file"]))', '            cell["files"] = min(cell["files"], int(r["n_fields_with_file"]))', WHY + "the number of files of a kind is wrong")
M("picked_scan_skips_first_file", PCK, "    for f in TOOL_FILES:\n        for n in ast.walk", "    for f in TOOL_FILES[1:]:\n        for n in ast.walk", WHY + "the first tool file is not scanned")
M("picked_set_b_not_read", PCK, 'SETS = (("A", "independent_fields"), ("B", "independent_fields_b"))', 'SETS = (("A", "independent_fields"),)', WHY + "set B is left out of the column table")

# ----------------------------------------------------------------------------------------------- D3: the same code in two environments
M("d3_dump_is_the_stored_run", RUN, 'dump("blind" if blind else "full", F._P(runs["N"]["real"], L.PT_COLS))', 'dump("blind" if blind else "full", F._P(runs["N"]["stored"], L.PT_COLS))',
  "the dump holds the run with the stored P injected, not the code's own step-1 P")
M("d3_dump_is_rounded", DRV, "            np.save(dump_dir / f\"{_tag}__{kind}.npy\", arr)", "            np.save(dump_dir / f\"{_tag}__{kind}.npy\", np.round(arr, 9))", "the dumped P is rounded")
M("d3_compare_env_tolerance", DRV, 'F.float_stage(acc, "env", x, y, np.ones(len(x), bool))', 'F.float_stage(acc, "env", np.round(x, 9), np.round(y, 9), np.ones(len(x), bool))',
  "the two environments are compared with a tolerance")
M("d3_incomplete_dump_unchecked", DRV, '        if missing:\n            raise L.ReconError(f"incomplete: {len(keys) - len(missing)}', '        if False:\n            raise L.ReconError(f"incomplete: {len(keys) - len(missing)}',
  "a dump that lacks fields is compared")
M("d3_kinds_unchecked", DRV, "        if kinds[0] != kinds[1]:", "        if False:", "dumps with other evidence kinds are compared")
M("d3_shapes_unchecked", DRV, "            if x.shape != y.shape:", "            if False:", "dumps with other shapes are compared")
M("d3_dump_dir_of_another_environment_accepted", DRV, '        if (dump_dir / "env.json").exists() and json.loads((dump_dir / "env.json").read_text()) != rec:', "        if False:",
  "a dump directory made by another environment is written into")
M("d3_dump_without_arm_n", DRV, '        if "N" not in a.arms.split(","):', "        if False:", "--dump-p without arm N is accepted (nothing would be dumped)")
M("d3_cached_field_without_dump_accepted", DRV, '            if dump_dir is not None and not (dump_dir / f"{field_tag(key)}.done").exists():', "            if False:",
  "a field cached without a dump is skipped by a dump run")
M("d3_stale_values_kept", DRV, "                f.unlink()\n", "                pass\n", "the dump files of an earlier attempt at this field are kept")
M("d3_stale_marker_kept", DRV, '            (dump_dir / f"{field_tag(key)}.done").unlink(missing_ok=True)\n', "            pass\n", "the marker of an earlier attempt is kept")
M("d3_same_environment_always_true", DRV, '"same_environment": envs[0] == envs[1]', '"same_environment": True', "the run_info says the environments are the same")
M("d3_env_b_recorded_as_a", DRV, '"env_a": envs[0], "env_b": envs[1]', '"env_a": envs[0], "env_b": envs[0]', "the second environment is not recorded")
M("d3_env_record_without_scipy_version", DRV, '"scipy": scipy.__version__}', '"scipy": "?"}', "the environment record has no scipy version")


def md5(p: Path) -> str:
    return hashlib.md5(p.read_bytes()).hexdigest()


def build_tree(root: Path) -> Path:
    """Mirror of the repository paths the tool expects: <root>/v2/benchmark/lowlat_qso/posthoc_gates/replay_reconstruct/*.py + <root>/v2/benchmark/run_info.py."""
    rd = root / "v2" / "benchmark" / "lowlat_qso" / "posthoc_gates" / "replay_reconstruct"
    (rd / "facts").mkdir(parents=True)
    for f in TOOL_FILES:
        shutil.copy2(HERE / f, rd / f)
    shutil.copy2(HERE / "facts" / "input_blobs.csv", rd / "facts" / "input_blobs.csv")
    shutil.copy2(V2 / "benchmark" / "run_info.py", root / "v2" / "benchmark" / "run_info.py")
    return rd


def apply(m: dict, rd: Path) -> str | None:
    """Apply one mutation to the copy; returns an error text if it cannot be applied cleanly."""
    p = rd / m["file"]
    s = p.read_text(encoding="utf-8")
    n = s.count(m["old"])
    if n != 1:
        return f"snippet occurs {n} times"
    t = s.replace(m["old"], m["new"])
    if t == s:
        return "mutation changes nothing"
    try:
        ast.parse(t)
    except SyntaxError as e:
        return f"mutated file does not parse: {e}"
    p.write_text(t, encoding="utf-8")
    return None


def pytest_run(rd: Path, timeout: int, first_failure_only=True) -> tuple:
    env = dict(os.environ, RECON_LIB_DIR=str(rd), PYTHONDONTWRITEBYTECODE="1")
    for k in [k for k in env if k.startswith("V2_")]:
        del env[k]
    cmd = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--tb=no", "-rfE", str(TEST_FILE)]
    if first_failure_only:
        cmd.insert(4, "-x")
    t0 = time.time()
    try:
        r = subprocess.run(cmd, cwd=V2, env=env, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return "timeout", "(timeout)", time.time() - t0, ""
    out = r.stdout + r.stderr
    m = re.search(r"^(?:FAILED|ERROR) \S*?::(\S+)", out, re.M)
    first = m.group(1) if m else ""
    tail = out.strip().splitlines()[-1] if out.strip() else ""
    return ("passed" if r.returncode == 0 else "failed"), first, time.time() - t0, tail


def run_one(m: dict, tmp: Path, timeout: int) -> dict:
    root = tmp / m["id"]
    rd = build_tree(root)
    err = apply(m, rd)
    if err:
        return dict(id=m["id"], status="invalid", killed_by="", seconds=0.0, detail=err)
    status, first, secs, tail = pytest_run(rd, timeout)
    st = "survived" if status == "passed" else "killed"
    shutil.rmtree(root, ignore_errors=True)
    return dict(id=m["id"], status=st, killed_by=first if st == "killed" else "", seconds=round(secs, 1), detail=tail if st == "survived" else status)


def cmd_check(_a) -> int:
    ids = [m["id"] for m in MUTATIONS]
    assert len(ids) == len(set(ids)), "duplicate ids"
    bad = 0
    with tempfile.TemporaryDirectory() as t:
        for m in MUTATIONS:
            root = Path(t) / m["id"]
            rd = build_tree(root)
            err = apply(m, rd)
            if err:
                bad += 1
                print(f"INVALID {m['id']}: {err}")
            shutil.rmtree(root, ignore_errors=True)
    print(f"{len(MUTATIONS)} mutations, {bad} invalid; registered (named by the evaluation session): {sum(m['registered'] for m in MUTATIONS)}")
    return 1 if bad else 0


def cmd_run(a) -> int:
    t0 = RI.start()
    before = {f: md5(HERE / f) for f in TOOL_FILES}
    todo = [m for m in MUTATIONS if not a.only or m["id"] in a.only.split(",")]
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        rd = build_tree(tmp / "baseline")
        status, first, secs, tail = pytest_run(rd, a.timeout, first_failure_only=False)
        print(f"baseline (unmutated copy): {status} in {secs:.0f} s: {tail}", flush=True)
        if status != "passed":
            print(f"baseline failed at {first}: no mutation was run", file=sys.stderr)
            return 3
        shutil.rmtree(tmp / "baseline", ignore_errors=True)
        results = []
        with cf.ThreadPoolExecutor(max_workers=a.jobs) as ex:
            futs = {ex.submit(run_one, m, tmp, a.timeout): m for m in todo}
            for fu in cf.as_completed(futs):
                m = futs[fu]
                r = fu.result()
                r.update(file=m["file"], registered=m["registered"], why=m["why"])
                results.append(r)
                print(f"{r['status']:9s} {r['id']}  {r['killed_by']}  {r['seconds']} s", flush=True)
    after = {f: md5(HERE / f) for f in TOOL_FILES}
    if before != after:
        print("THE TOOL FILES CHANGED DURING THE CHECK", file=sys.stderr)
        return 4
    order = {m["id"]: i for i, m in enumerate(MUTATIONS)}
    results.sort(key=lambda r: order[r["id"]])
    with open(out / "mutation_results.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["id", "registered", "file", "status", "killed_by", "seconds", "detail", "why"])
        w.writeheader()
        w.writerows({k: r.get(k, "") for k in w.fieldnames} for r in results)
    n = {k: sum(r["status"] == k for r in results) for k in ("killed", "survived", "invalid")}
    print(f"{len(results)} mutations: killed {n['killed']}, survived {n['survived']}, invalid {n['invalid']}")
    RI.write(out, inputs=[TEST_FILE], t0=t0, note="mutation check of the reconstruction tool (synthetic tables)",
             extra={"n_mutations": len(results), **n, "baseline": status, "tool_md5": before, "test_file_md5": md5(TEST_FILE), "survivors": [r["id"] for r in results if r["status"] == "survived"]})
    return 0 if n["invalid"] == 0 else 5


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--check", action="store_true")
    g.add_argument("--run", action="store_true")
    p.add_argument("--out", type=Path)
    p.add_argument("--jobs", type=int, default=3)
    p.add_argument("--timeout", type=int, default=900, help="seconds per test run")
    p.add_argument("--only", default="")
    a = p.parse_args(argv)
    if a.check:
        return cmd_check(a)
    if not a.out:
        p.error("--run needs --out")
    return cmd_run(a)


if __name__ == "__main__":
    sys.exit(main())
