"""Mutation check of the N1 / N3 measurement tool: does the test file catch a deliberately wrong tool?

Why this exists: the tests of the tool are the only thing that stands between a wrong count and a reported value (the pipeline itself is the thing under measurement and is not changed).  A test that
passes on a wrong tool proves nothing, so every mutant below is a one-place change a careless edit could make (a ``>`` that becomes ``>=``, a catalogue dropped from a tuple, a letter position
off by one, ...).  Each is applied to a COPY of the tool (never to the files in the checkout), the test file is run on the copy, and the mutant counts as *killed* if the tests fail.
A survivor is either fixed with a new test or written down as an equivalent change (one that cannot change any count) with the reason.

Rules kept: the checkout's tool files are hashed before and after and must be identical; the copy is made under ``--scratch``; bytecode is not written; the cache provider is off.

Usage:  python benchmark/n1_n3/mutation_check.py --scratch DIR [--out result.json]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
V2 = HERE.parent.parent
TOOL_FILES = ["n1n3_lib.py", "n1n3_replay.py", "n1n3_measure.py", "_child_pipeline.py", "identity_check.py"]
TEST = "Preprocess/tests/test_n1_n3_measure.py"

# (id, file, old text, new text, how many times ``old`` must occur, what the change breaks)
MUTANTS = [
    ("M01", "n1n3_lib.py", "out=(nsep > m.threshold)", "out=(nsep >= m.threshold)", 1, "the cut is strict: a pair exactly at the threshold is accepted by stage 1"),
    ("M02", "n1n3_lib.py", 'ANCHOR_CATALOGS = ("AllWISE", "2MASS PSC")', 'ANCHOR_CATALOGS = ("AllWISE",)', 1, "G_A loses the 2MASS-anchored groups"),
    ("M03", "n1n3_lib.py", '"SDSS DR18 PhotoObj", ', "", 1, "SDSS is not counted as an optical row"),
    ("M04", "n1n3_lib.py", '(assoc.association_status == "matched")', '(assoc.association_status != "new")', 1, "ambiguous_new rows count as matched"),
    ("M05", "n1n3_lib.py", '"|b|<20" if ab < 20.0', '"|b|<20" if ab <= 20.0', 1, "the |b| = 20 edge goes to the other stratum"),
    ("M06", "n1n3_lib.py", 'return q[i] if len(q) > i else ""', 'return q[i - 1] if len(q) > i else ""', 1, "Qflg letter position off by one"),
    ("M07", "n1n3_lib.py", 'np.where(src == "allwise", e_aw.isna(), False)', 'np.where(src == "allwise", e_aw.notna(), False)', 1, "AllWISE upper-limit rule inverted"),
    ("M08", "n1n3_lib.py", 'src = np.where(psc.notna(), "psc", np.where(aw.notna(), "allwise", "none"))', 'src = np.where(aw.notna(), "allwise", np.where(psc.notna(), "psc", "none"))', 1, "AllWISE preferred over PSC (the code reads PSC first)"),
    ("M09", "n1n3_lib.py", "len(s) >= 3).astype(bool)", "len(s) >= 1).astype(bool)", 1, "a one-letter flag counts as a PSC row"),
    ("M10", "n1n3_lib.py", 'out[f"{b}_{st.lower()}"] = (out.psc_row & (letter == st)).astype(bool)', 'out[f"{b}_{st.lower()}"] = (out.psc_row & (letter == st) & psc.notna()).astype(bool)', 1, "X/F/E counted only where a magnitude exists (X rows have none)"),
    ("M11", "n1n3_lib.py", '.where(psc.J_src == "psc") > 16.0]', '.where(psc.J_src == "psc") >= 16.0]', 1, "the faint-row edge J = 16"),
    ("M12", "n1n3_lib.py", "keep = common[same_pos.to_numpy()]", "keep = common", 1, "ids matched without the position check"),
    ("M13", "n1n3_lib.py", 'n = int((b[col].fillna("") != c[col].fillna("")).sum())', "n = int((b[col] != c[col]).sum())", 1, "empty cells compare unequal"),
    ("M14", "n1n3_lib.py", '"removed"', '"gone"', 2, "tag removals reported under another label"),
    ("M15", "n1n3_lib.py", '"n_m_rows_in_non_top_objects": int(len(m) - len(m_top))', '"n_m_rows_in_non_top_objects": int(len(m))', 1, "M rows in non-independent objects"),
    ("M16", "n1n3_lib.py", "in_ga & ~top.has_gaia.fillna(False).astype(bool)", "in_ga & top.has_gaia.fillna(False).astype(bool)", 1, "G_A without Gaia is G_A with Gaia"),
    ("M17", "n1n3_lib.py", '(22.0, 23.0, "22<=r<23")', '(22.5, 23.0, "22<=r<23")', 1, "an LS-r stratum edge"),
    ("M18", "n1n3_lib.py", "math.radians(122.93192)", "math.radians(123.93192)", 1, "galactic longitude origin"),
    ("M19", "n1n3_lib.py", "g.catalog.agg(lambda s: bool((s == GAIA).any()))", "g.catalog.agg(lambda s: bool((s != GAIA).any()))", 1, "has_gaia inverted"),
    ("M20", "n1n3_lib.py", "x = x[x.old != x.new]", "x = x[x.old == x.new]", 1, "transitions keep the unchanged"),
    ("M21", "n1n3_lib.py", 'out[name] = int((b[gc].fillna("") != c[gc].fillna("")).any(axis=1).sum())', 'out[name] = int((b[gc].fillna("") != c[gc].fillna("")).all(axis=1).sum())', 1, "an object changed in ANY column of a group becomes ALL columns"),
    ("M22", "n1n3_lib.py", '(16.0, 17.0, "16<=J<17")', '(16.5, 17.0, "16<=J<17")', 1, "a J-bin edge"),
    ("M23", "n1n3_lib.py", 'rows.append(dict(path="allwise", band=b, n_rows=len(s), n_u=int(s[f"{b}_u"].sum())', 'rows.append(dict(path="allwise", band=b, n_rows=len(s), n_u=int(len(s) - s[f"{b}_u"].sum())', 1, "AllWISE-path upper limits inverted"),
    ("M24", "n1n3_lib.py", 'n_u_with_error=int((s[f"{b}_psc_u"] & ~s[f"{b}_psc_err_empty"]).sum())', 'n_u_with_error=int((s[f"{b}_psc_u"] & s[f"{b}_psc_err_empty"]).sum())', 1, "the two definitions' disagreement"),
    ("M25", "n1n3_lib.py", 'int(m_top.normalized_separation.isna().sum())', 'int(m_top.normalized_separation.notna().sum())', 1, "matched rows without a separation counted as the others"),
    ("M26", "n1n3_measure.py", 'area = sum(math.pi * (float(x) / 60.0) ** 2 for x in regions.r)', 'area = sum(math.pi * (float(x) / 60.0) for x in regions.r)', 1, "the header line's area formula"),
    ("M30", "n1n3_measure.py", 'extra = [n for n in names if n != "lo"]', 'extra = [n for n in names if n not in ("lo", "eth0")]', 1, "the offline guard tolerates an ethernet interface"),
    ("M31", "n1n3_measure.py", '"face" not in lines[1]', "False", 1, "the net-dev header is no longer checked"),
    ("M32", "n1n3_measure.py", 's[i] == "U")', 's[i] in "UX")', 1, "the counterfactual also blanks X-flag bands"),
    ("M33", "n1n3_measure.py", '& (t[f"e_{b}mag"] == "")', '& (t[f"e_{b}mag"] != "")', 1, "AllWISE blanking rule inverted"),
    ("M34", "n1n3_measure.py", "if text.count(CF_OLD) != 1:", "if text.count(CF_OLD) < 1:", 1, "the patch applied where its line occurs more than once"),
    ("M35", "n1n3_measure.py", 'result["normalized_separation"] > _MAX_NSEP[_anchor_cat]', 'result["normalized_separation"] >= _MAX_NSEP[_anchor_cat]', 1, "the counterfactual cut is not strict (the stage-1 cut is)"),
    ("M36", "n1n3_measure.py", 'ascending=[False, True]', "ascending=[True, True]", 1, "the cone-centre object is the one with fewest members"),
    ("M37", "n1n3_measure.py", 'env = {k: v for k, v in os.environ.items() if not k.startswith("V2_")}', "env = dict(os.environ)", 1, "V2_* variables leak into the pipeline"),
    ("M38", "n1n3_measure.py", 'V2_HTTP_CAP="1"', 'V2_HTTP_CAP="9999"', 1, "the request cap is not 1"),
    ("M46", "_child_pipeline.py", "throttle._cap_write_summary()  # the line", "pass  # the line", 1, "the pipeline's os._exit skips the cap line again"),
    ("M47", "n1n3_measure.py", 'rec.get("sent") != 0 or', 'rec.get("sent") is None or', 1, "a run that tried to send requests passes as offline"),
    ("M48", "n1n3_measure.py", "if len(lines) != n_before + 1:", "if len(lines) < n_before:", 1, "a run without its cap record passes"),
    ("M50", "n1n3_measure.py", '.reindex(columns=r_cols, fill_value=0)', '.reindex(columns=r_cols[:-1], fill_value=0)', 1, "the report-3 tables lose a fixed column"),
    ("M51", "n1n3_measure.py", 'n_T_psc=int(obj[["J_u", "H_u", "K_u"]].where(obj[["J_src", "H_src", "K_src"]].to_numpy() == "psc", False).any(axis=1).sum())', 'n_T_psc=int(obj[["J_u", "H_u", "K_u"]].any(axis=1).sum())', 1, "the PSC-path T count is not restricted to PSC-sourced values"),
    ("M52", "n1n3_measure.py", 'n_runs = int(sum(1 + (0 if x.get("skipped") else 1) for x in cfs))', 'n_runs = len(cfs)', 1, "the expected number of pipeline runs ignores the counterfactual runs"),
    ("M53", "n1n3_measure.py", 'sent_total=int(sum(c.get("sent", 0) for c in caps))', 'sent_total=0', 2, "the proof's sent total is not summed (both the main and the counterfactual proof)"),
    ("M58", "n1n3_measure.py", 'detached = [x for x in landed if x is not None and x != a_cf]', 'detached = [x for x in landed if x is not None]', 1, "rows that stayed with the anchor are counted as detached"),
    ("M59", "n1n3_measure.py", 'n_missing_in_cf=sum(1 for x in landed if x is None)', 'n_missing_in_cf=0', 1, "a row absent from the counterfactual table is not reported"),
    ("M60", "n1n3_measure.py", 'anchor_label_changed=base_cls != anchor_cls', 'anchor_label_changed=base_cls == anchor_cls', 1, "the anchor-label change inverted"),
    ("M61", "n1n3_measure.py", 'a_cf = det_cf.get(bm["anchor_det"].get(oid))', 'a_cf = det_cf.get(bm["anchor_det"].get(oid)) or next(iter(det_cf.values()), None)', 1, "a missing anchor detection falls back to some object"),
    ("M62", "n1n3_measure.py", 'det = rows[rows.n_detached > 0].detached_classes', 'det = rows.detached_classes', 1, "classes of objects with no detached row are listed"),
    ("M63", "n1n3_measure.py", 'n_pipeline_runs_expected=len(results)', 'n_pipeline_runs_expected=0', 1, "the counterfactual proof expects no runs"),
    ("M54", "n1n3_measure.py", 'n_objects_with_m_out=int(len(mo))', 'n_objects_with_m_out=int(len(m))', 1, "objects with M_out counted as M_out rows"),
    ("M55", "n1n3_measure.py", 'rep1.loc[len(rep1)] = ["all", n_obj, int(obj.in_ga.sum())]', 'rep1.loc[len(rep1)] = ["all", n_obj, int(obj.in_ga.sum()) - 1]', 1, "the all-strata row of report 1"),
    ("M56", "n1n3_measure.py", 'n_with_m_out_and_wise_agn_001=int(mo.wise_rule.sum())', 'n_with_m_out_and_wise_agn_001=int(obj.wise_rule.sum())', 1, "WISE-AGN-001 counted over all objects, not the M_out ones"),
    ("M57", "n1n3_measure.py", 'n_cones_skipped_nothing_to_blank=len(cfs) - len(ran)', 'n_cones_skipped_nothing_to_blank=len(ran)', 1, "skipped counterfactual cones counted the wrong way"),
    ("M64", "n1n3_measure.py", 'rec["identical"] = bool(rec["same_columns"] and x.shape == y.shape and rec["n_cells_different"] == 0)', 'rec["identical"] = bool(rec["same_columns"] and x.shape == y.shape)', 1, "two tables of the same shape are called identical whatever their cells"),
    ("M65", "n1n3_measure.py", 'x = pd.read_csv(a, dtype=str, keep_default_na=False, low_memory=False)', 'x = pd.read_csv(a, low_memory=False)', 1, "the cell comparison reads numbers instead of text"),
    ("M66", "n1n3_measure.py", 'return sorted(n for n, (bm, _m) in maps.items() if not len(bm["m_out_ids"]))[: max(k, 0)]', 'return sorted(n for n, (bm, _m) in maps.items())[: max(k, 0)]', 1, "a cone with M_out can be a control"),
    ("M67", "n1n3_measure.py", 'tables = {t: cell_diff(scratch / "B" / t, scratch / "C" / t) for t in TABLES}', 'tables = {t: cell_diff(scratch / "B" / t, scratch / "B" / t) for t in TABLES}', 1, "the control compares the checkout run with itself"),
    ("M68", "n1n3_measure.py", 'identical=all(r["identical"] for r in tables.values())', 'identical=any(r["identical"] for r in tables.values())', 1, "a control with one table different is called identical"),
    ("M69", "n1n3_measure.py", 'n_pipeline_runs_expected=len(results) + 2 * len(controls)', 'n_pipeline_runs_expected=len(results) + len(controls)', 1, "the control's two runs are expected as one"),
    ("M70", "n1n3_measure.py", 'all_identical=all(c["identical"] for c in controls)', 'all_identical=True', 1, "the summary says all controls are identical whatever they are"),
    ("M71", "n1n3_measure.py", '    shutil.rmtree(scratch, ignore_errors=True)  # a cone\'s work folder is up to ~60 MB', '    pass  # a cone\'s work folder is up to ~60 MB', 1, "the N1 counterfactual leaves its work folders on the disk"),
    ("M72", "n1n3_measure.py", "    RI.write(out, inputs=read, t0=t0, note=f\"N3 report 1 from the Qflg letters", "    RI.write(out, inputs=[], t0=t0, note=f\"N3 report 1 from the Qflg letters", 1, "sets A/B: the files that were read are not recorded with their SHA-256"),
    ("M73", "n1n3_measure.py", "        q = q[q.str.len() >= 3]\n        row = dict(field=fdir.name", "        q = q[q.str.len() >= 2]\n        row = dict(field=fdir.name", 1, "sets A/B: a two-letter value is taken for a PSC row"),
    ("M74", "n1n3_measure.py", "            letters = q.str[i]\n            for s in L.QFLG_STATES:\n                row[f\"n_{b}_{s}\"]", "            letters = q.str[0]\n            for s in L.QFLG_STATES:\n                row[f\"n_{b}_{s}\"]", 1, "sets A/B: every band reads the first letter"),
    ("M75", "n1n3_measure.py", "        row[\"n_any_u\"] = int((q.str[:3].str.contains(\"U\")).sum())", "        row[\"n_any_u\"] = int((q.str[:1].str.contains(\"U\")).sum())", 1, "sets A/B: the 'any band U' count looks at the J letter only"),
    ("M76", "n1n3_measure.py", "    t = pd.read_csv(path, usecols=lambda c: c in REGION_COLUMNS)", "    t = pd.read_csv(path)", 1, "the cone list is read with all its columns (kind, z, imag, stratum of lowlat_cal)"),
    ("M77", "n1n3_measure.py", 'REGION_COLUMNS = ("name", "ra", "dec", "r")', 'REGION_COLUMNS = ("name", "ra", "dec", "r", "kind")', 1, "the list of columns that are read has a label column in it"),
    ("M40", "n1n3_replay.py", '("sub", "agb_features", K_KEYS): ("subclass:1040", "K")', '("sub", "agb_features", K_KEYS): ("subclass:1040", "J")', 1, "line 1040 attributed to band J"),
    ("M41", "n1n3_replay.py", 'any(t.get("tag") == "RED_CLUMP" for t in tags)', 'any(t.get("tag") == "RED_CLUMP2" for t in tags)', 1, "the fired test of line 873"),
    ("M42", "n1n3_replay.py", 'if site == "subclass:1107" and self.ctx == "physical":', 'if site == "subclass:1107" and self.ctx == "never":', 1, "the physical axis' abs_mags call is not its own site"),
    ("M43", "n1n3_replay.py", 'e[band] = (val is not None, L.band_is_upper_limit(row, band) if val is not None else None)', 'e[band] = (val is not None, False)', 1, "the replay never sees an upper limit"),
    ("M44", "n1n3_replay.py", '("subclass.py", 1107): \'_num(row, "2mass_psc__Kmag", "allwise__Kmag")\'', '("subclass.py", 1108): \'_num(row, "2mass_psc__Kmag", "allwise__Kmag")\'', 1, "a pin on the wrong line (the pins must refuse a moved line)"),
]


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def make_tree(dest: Path) -> None:
    """A copy of what the tests read: the tool, the run_info helper, the classifier, the stage files and the test."""
    if dest.exists():
        shutil.rmtree(dest)
    ignore = shutil.ignore_patterns("__pycache__", "rawdata", "legacy", "document", "app", "reference_objects", "scripts", "x")
    dest.mkdir(parents=True)
    for sub in ("Classifier", "Preprocess", "Get_data"):
        shutil.copytree(V2 / sub, dest / sub, ignore=ignore)
    (dest / "benchmark").mkdir()
    shutil.copytree(HERE, dest / "benchmark" / "n1_n3", ignore=ignore)
    for f in V2.glob("benchmark/run_info*"):
        if f.is_file():
            shutil.copy2(f, dest / "benchmark" / f.name)
    for f in V2.glob("*.py"):
        shutil.copy2(f, dest / f.name)
    (dest / "VERSION").write_text((V2 / "VERSION").read_text())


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
    a = ap.parse_args()
    before = {f: sha(HERE / f) for f in TOOL_FILES + ["mutation_check.py"]}
    tree = Path(a.scratch) / "mut_tree"
    make_tree(tree)
    tool = tree / "benchmark" / "n1_n3"
    rc, last = run_tests(tree)
    print(f"unmutated copy: exit {rc}  {last}")
    if rc:
        print("the tests fail on the unmutated copy: no mutation result is meaningful")
        return 2
    results = []
    for mid, fname, old, new, count, why in MUTANTS:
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
        print(f"{mid} {status:8s} {fname:16s} {why}  | {last}")
    rc, last = run_tests(tree)
    print(f"restored copy: exit {rc}  {last}")
    after = {f: sha(HERE / f) for f in TOOL_FILES + ["mutation_check.py"]}
    assert before == after, "the checkout's tool files changed during the mutation run"
    n_k = sum(r["status"] == "killed" for r in results)
    n_s = sum(r["status"] == "SURVIVED" for r in results)
    n_n = sum(r["status"] == "NOT_APPLIED" for r in results)
    print(f"mutants {len(results)}: killed {n_k}, survived {n_s}, not applied {n_n}; checkout tool files unchanged (sha-256 before == after)")
    if a.out:
        Path(a.out).write_text(json.dumps(dict(results=results, killed=n_k, survived=n_s, not_applied=n_n, tool_sha256=before), indent=1, ensure_ascii=False))
    return 0 if (n_s == 0 and n_n == 0) else 1


if __name__ == "__main__":
    raise SystemExit(main())
