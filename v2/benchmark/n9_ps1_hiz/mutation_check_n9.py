"""Mutation check of the N9 tool: does ``test_n9_ps1_hiz.py`` catch a deliberately wrong tool?

Same method and rules as ``n1_n3/mutation_check.py`` and ``mutation_check_chance.py``: every mutant is a one-place change a careless edit could make (a ``>`` that becomes ``>=``, a Tonry coefficient with two
digits swapped, a band's extinction coefficient, a guard dropped, a join turned into an inner join, ...).  Each is applied to a COPY of the tool (never to the checkout), the test file is run on the copy, and the
mutant counts as *killed* if a test fails.  A survivor is either fixed with a new test or written down as an equivalent change (one that cannot change any number the tool writes) with the reason.  The
checkout's tool files are hashed before and after and must be identical; the copy is made under ``--scratch``; bytecode is not written; the cache provider is off.

Usage:  python benchmark/n9_ps1_hiz/mutation_check_n9.py --scratch DIR [--out result.json] [--only ID ...] [--check-applies]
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
sys.path.insert(0, str(HERE.parent))
import run_info as RI  # noqa: E402  the record of what a result file was made with (benchmark/run_info.py)

LIB, MEAS = "n9_lib.py", "n9_measure.py"
TOOL_FILES = [LIB, MEAS]
TEST = "Preprocess/tests/test_n9_ps1_hiz.py"


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def make_tree(dest: Path) -> None:
    """A copy of what the tests read: the tool, the N1 helpers it imports, the split key, the stage files and the test (no data files)."""
    if dest.exists():
        shutil.rmtree(dest)
    ignore = shutil.ignore_patterns("__pycache__", "rawdata", "legacy", "document", "app", "reference_objects", "scripts", "x", "results*")
    dest.mkdir(parents=True)
    for sub in ("Classifier", "Preprocess", "Get_data"):
        shutil.copytree(V2 / sub, dest / sub, ignore=ignore)
    (dest / "benchmark").mkdir()
    for sub in ("n9_ps1_hiz", "n1_n3", "split_key"):
        shutil.copytree(V2 / "benchmark" / sub, dest / "benchmark" / sub, ignore=ignore)
    for f in V2.glob("benchmark/*.py"):  # the helpers the tool imports (run_info, cv_folds, int_keys, ...): the top-level scripts of benchmark/ are small, the data folders are not copied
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


# (id, file, old text, new text, how many times ``old`` must occur, what the change breaks)
MUTANTS = [
    # --- the rule's constants and operators (Preprocess/04_build_evidence.py) ---
    ("N01", LIB, "GR_MIN, GR_RED = 1.0, 2.26", "GR_MIN, GR_RED = 1.1, 2.26", 1, "the g-r floor of the rule"),
    ("N02", LIB, "GR_MIN, GR_RED = 1.0, 2.26", "GR_MIN, GR_RED = 1.0, 2.3", 1, "the g-r value above which the r-i condition is dropped"),
    ("N03", LIB, "RI_INTERCEPT, RI_SLOPE, RI_GR0 = 0.08, 0.42, 0.96", "RI_INTERCEPT, RI_SLOPE, RI_GR0 = 0.09, 0.42, 0.96", 1, "the intercept of the r-i line"),
    ("N04", LIB, "RI_INTERCEPT, RI_SLOPE, RI_GR0 = 0.08, 0.42, 0.96", "RI_INTERCEPT, RI_SLOPE, RI_GR0 = 0.08, 0.40, 0.96", 1, "the slope of the r-i line"),
    ("N05", LIB, "RI_INTERCEPT, RI_SLOPE, RI_GR0 = 0.08, 0.42, 0.96", "RI_INTERCEPT, RI_SLOPE, RI_GR0 = 0.08, 0.42, 0.97", 1, "the g-r pivot of the r-i line"),
    ("N06", LIB, "IZ_MAX = 0.25", "IZ_MAX = 0.26", 1, "the i-z ceiling"),
    ("N07", LIB, "ERR_MAX, PK_MAX = 0.2, 0.05", "ERR_MAX, PK_MAX = 0.3, 0.05", 1, "the PSF error limit"),
    ("N08", LIB, "ERR_MAX, PK_MAX = 0.2, 0.05", "ERR_MAX, PK_MAX = 0.2, 0.06", 1, "the PSF - Kron limit"),
    ("N09", LIB, "I_MIN, I_MAX = 15.0, 20.2", "I_MIN, I_MAX = 14.0, 20.2", 1, "the bright limit of the i window"),
    ("N10", LIB, "I_MIN, I_MAX = 15.0, 20.2", "I_MIN, I_MAX = 15.0, 20.3", 1, "the faint limit of the i window"),
    ("N11", LIB, "(gr > GR_MIN) & ((ri < RI_INTERCEPT", "(gr >= GR_MIN) & ((ri < RI_INTERCEPT", 1, "g-r > 1.0 becomes >="),
    ("N12", LIB, "| (gr > GR_RED)) & (iz < IZ_MAX)", "& (gr > GR_RED)) & (iz < IZ_MAX)", 1, "the r-i line OR the red end becomes AND"),
    ("N13", LIB, "(ri < RI_INTERCEPT + RI_SLOPE * (gr - RI_GR0))", "(ri <= RI_INTERCEPT + RI_SLOPE * (gr - RI_GR0))", 1, "r-i < line becomes <="),
    ("N14", LIB, "(iz < IZ_MAX)", "(iz <= IZ_MAX)", 1, "i-z < 0.25 becomes <="),
    ("N15", LIB, "| (gr > GR_RED)) & (iz < IZ_MAX)", "| (gr >= GR_RED)) & (iz < IZ_MAX)", 1, "g-r > 2.26 becomes >="),
    ("N16", LIB, "return (imag > I_MIN) & (imag <= I_MAX)", "return (imag >= I_MIN) & (imag <= I_MAX)", 1, "15.0 < i becomes 15.0 <= i"),
    ("N17", LIB, "return (imag > I_MIN) & (imag <= I_MAX)", "return (imag > I_MIN) & (imag < I_MAX)", 1, "i <= 20.2 becomes i < 20.2"),
    ("N18", LIB, 'small = (p["er"] < ERR_MAX) & (p["ei"] < ERR_MAX) & (p["pk"] < PK_MAX)', 'small = (p["er"] <= ERR_MAX) & (p["ei"] < ERR_MAX) & (p["pk"] < PK_MAX)', 1, "r error < 0.2 becomes <="),
    ("N19", LIB, 'small = (p["er"] < ERR_MAX) & (p["ei"] < ERR_MAX) & (p["pk"] < PK_MAX)', 'small = (p["er"] < ERR_MAX) & (p["ei"] <= ERR_MAX) & (p["pk"] < PK_MAX)', 1, "i error < 0.2 becomes <="),
    ("N20", LIB, 'small = (p["er"] < ERR_MAX) & (p["ei"] < ERR_MAX) & (p["pk"] < PK_MAX)', 'small = (p["er"] < ERR_MAX) & (p["ei"] < ERR_MAX) & (p["pk"] <= PK_MAX)', 1, "PSF - Kron < 0.05 becomes <="),
    ("N21", LIB, 'small = (p["er"] < ERR_MAX) & (p["ei"] < ERR_MAX) & (p["pk"] < PK_MAX)', 'small = (p["ei"] < ERR_MAX) & (p["pk"] < PK_MAX)', 1, "the r error condition is dropped"),
    ("N22", LIB, 'small = (p["er"] < ERR_MAX) & (p["ei"] < ERR_MAX) & (p["pk"] < PK_MAX)', 'small = (p["er"] < ERR_MAX) & (p["pk"] < PK_MAX)', 1, "the i error condition is dropped"),
    ("N23", LIB, 'small = (p["er"] < ERR_MAX) & (p["ei"] < ERR_MAX) & (p["pk"] < PK_MAX)', 'small = (p["er"] < ERR_MAX) & (p["ei"] < ERR_MAX)', 1, "the PSF - Kron condition is dropped"),
    # --- stage 3's inputs ---
    ("N24", LIB, "MAG_LOW, MAG_HIGH = 0.0, 40.0", "MAG_LOW, MAG_HIGH = -1000.0, 40.0", 1, "PS1's -999 missing value is a magnitude"),
    ("N25", LIB, "MAG_LOW, MAG_HIGH = 0.0, 40.0", "MAG_LOW, MAG_HIGH = 0.0, 50.0", 1, "the upper validity bound of a magnitude"),
    ("N26", LIB, "ERR_LOW, ERR_HIGH = 0.0, 5.0", "ERR_LOW, ERR_HIGH = -1000.0, 5.0", 1, "a -999 error is an error"),
    ("N27", LIB, "ERR_LOW, ERR_HIGH = 0.0, 5.0", "ERR_LOW, ERR_HIGH = 0.0, 6.0", 1, "the upper validity bound of an error"),
    ("N28", LIB, "return s.where((s > MAG_LOW) & (s < MAG_HIGH))", "return s.where((s >= MAG_LOW) & (s < MAG_HIGH))", 1, "a zero magnitude is valid"),
    ("N29", LIB, "return s.where((s > ERR_LOW) & (s < ERR_HIGH))", "return s.where((s >= ERR_LOW) & (s < ERR_HIGH))", 1, "a zero error is valid"),
    ("N30", LIB, 'kron_i = valid_mag(_num(raw, "iMeanKronMag"))', 'kron_i = _num(raw, "iMeanKronMag")', 1, "a -999 Kron magnitude goes into PSF - Kron"),
    ("N31", LIB, 'p["pk"] = p["i"] - kron_i', 'p["pk"] = p["g"] - kron_i', 1, "PSF - Kron uses the g PSF magnitude"),
    ("N32", LIB, 'p["er"] = valid_err(_num(raw, "rMeanPSFMagErr"))', 'p["er"] = valid_err(_num(raw, "iMeanPSFMagErr"))', 1, "the r error column is the i error column"),
    ("N33", LIB, 'p["ei"] = valid_err(_num(raw, "iMeanPSFMagErr"))', 'p["ei"] = valid_err(_num(raw, "rMeanPSFMagErr"))', 1, "the i error column is the r error column"),
    ("N34", LIB, 'p["gr"], p["ri"], p["iz"] = p["g"] - p["r"], p["r"] - p["i"], p["i"] - p["z"]', 'p["gr"], p["ri"], p["iz"] = p["r"] - p["g"], p["r"] - p["i"], p["i"] - p["z"]', 1, "g-r with the wrong sign"),
    ("N35", LIB, 'p["gr"], p["ri"], p["iz"] = p["g"] - p["r"], p["r"] - p["i"], p["i"] - p["z"]', 'p["gr"], p["ri"], p["iz"] = p["g"] - p["r"], p["i"] - p["r"], p["i"] - p["z"]', 1, "r-i with the wrong sign"),
    ("N36", LIB, 'p["gr"], p["ri"], p["iz"] = p["g"] - p["r"], p["r"] - p["i"], p["i"] - p["z"]', 'p["gr"], p["ri"], p["iz"] = p["g"] - p["r"], p["r"] - p["i"], p["z"] - p["i"]', 1, "i-z with the wrong sign"),
    ("N37", LIB, 'p["imag"] = imag.where(np.isfinite(imag))', 'p["imag"] = imag', 1, "an infinite i magnitude counts as a present input"),
    ("N38", LIB, '    for b in "griz":\n        p[b] = valid_mag(', '    for b in "griz":\n        p[b] = (lambda s: s)(', 1, "the magnitudes are not masked"),
    # --- Tonry et al. 2012 Table 6 (second block) ---
    ("N39", LIB, '"g": (0.014, 0.162)', '"g": (0.014, 0.126)', 1, "the g slope has two digits swapped"),
    ("N40", LIB, '"g": (0.014, 0.162)', '"g": (0.041, 0.162)', 1, "the g offset has two digits swapped"),
    ("N41", LIB, '"r": (-0.001, 0.011)', '"r": (0.001, 0.011)', 1, "the r offset loses its sign"),
    ("N42", LIB, '"r": (-0.001, 0.011)', '"r": (-0.001, 0.101)', 1, "the r slope is ten times too large"),
    ("N43", LIB, '"i": (-0.004, 0.020)', '"i": (0.004, 0.020)', 1, "the i offset loses its sign"),
    ("N44", LIB, '"i": (-0.004, 0.020)', '"i": (-0.004, 0.002)', 1, "the i slope is ten times too small"),
    ("N45", LIB, '"z": (0.013, -0.050)', '"z": (0.013, 0.050)', 1, "the z slope loses its sign"),
    ("N46", LIB, '"z": (0.013, -0.050)', '"z": (0.031, -0.050)', 1, "the z offset has two digits swapped"),
    ("N47", LIB, "TONRY_G_QUADRATIC = (0.013, 0.145, 0.019)", "TONRY_G_QUADRATIC = (0.013, 0.145, 0.0019)", 1, "the quadratic term is ten times too small"),
    ("N48", LIB, "TONRY_G_QUADRATIC = (0.013, 0.145, 0.019)", "TONRY_G_QUADRATIC = (0.013, 0.154, 0.019)", 1, "the quadratic fit's slope has two digits swapped"),
    ("N49", LIB, "dg = a + b * x + c * x * x", "dg = a + b * x + c * x", 1, "the quadratic term is linear"),
    ("N50", LIB, "return gr + (dg - dr), ri + (dr - di), iz + (di - dz)", "return gr - (dg - dr), ri + (dr - di), iz + (di - dz)", 1, "the g-r shift has the wrong sign"),
    ("N51", LIB, "return gr + (dg - dr), ri + (dr - di), iz + (di - dz)", "return gr + (dg - dr), ri + (di - dr), iz + (di - dz)", 1, "the r-i shift has the wrong sign"),
    ("N52", LIB, "return gr + (dg - dr), ri + (dr - di), iz + (di - dz)", "return gr + (dg - dr), ri + (dr - di), iz + (dz - di)", 1, "the i-z shift has the wrong sign"),
    ("N53", LIB, 'if g_model == "linear":\n        dg', 'if g_model == "quadratic":\n        dg', 1, "the two g models are swapped"),
    ("N54", LIB, 'if g_model not in ("linear", "quadratic"):', "if False:", 1, "an unknown g model is not refused"),
    ("N55", LIB, "x = gr\n", "x = ri\n", 1, "the shifts are functions of r-i, not of g-r"),
    # --- E(B-V) and the extinction ---
    ("N56", LIB, "R_G_DECAM = 3.214", "R_G_DECAM = 3.241", 1, "R_g of the Legacy Surveys has two digits swapped"),
    ("N57", LIB, "e = -2.5 * np.log10(t.where(ok)) / r_g", "e = 2.5 * np.log10(t.where(ok)) / r_g", 1, "E(B-V) has the wrong sign"),
    ("N58", LIB, "e = -2.5 * np.log10(t.where(ok)) / r_g", "e = -2.5 * np.log(t.where(ok)) / r_g", 1, "the natural logarithm for the decimal one"),
    ("N59", LIB, "e = -2.5 * np.log10(t.where(ok)) / r_g", "e = -2.5 * np.log10(t.where(ok))", 1, "no division by R_g"),
    ("N60", LIB, "ok = (t > 0) & (t <= 1)", "ok = (t >= 0) & (t <= 1)", 1, "a zero transmission is valid (infinite E(B-V))"),
    ("N61", LIB, "ok = (t > 0) & (t <= 1)", "ok = (t > 0) & (t < 1)", 1, "a transmission of exactly 1 (no extinction) is invalid"),
    ("N62", LIB, "ok = (t > 0) & (t <= 1)", "ok = (t > 0)", 1, "a transmission above 1 gives a negative E(B-V)"),
    ("N63", LIB, 'R_PS1 = {"g": 3.172, "r": 2.271, "i": 1.682, "z": 1.322}', 'R_PS1 = {"g": 3.127, "r": 2.271, "i": 1.682, "z": 1.322}', 1, "R_g of PS1 has two digits swapped"),
    ("N64", LIB, 'R_PS1 = {"g": 3.172, "r": 2.271, "i": 1.682, "z": 1.322}', 'R_PS1 = {"g": 3.172, "r": 2.217, "i": 1.682, "z": 1.322}', 1, "R_r of PS1 has two digits swapped"),
    ("N65", LIB, 'R_PS1 = {"g": 3.172, "r": 2.271, "i": 1.682, "z": 1.322}', 'R_PS1 = {"g": 3.172, "r": 2.271, "i": 1.628, "z": 1.322}', 1, "R_i of PS1 has two digits swapped"),
    ("N66", LIB, 'R_PS1 = {"g": 3.172, "r": 2.271, "i": 1.682, "z": 1.322}', 'R_PS1 = {"g": 3.172, "r": 2.271, "i": 1.682, "z": 1.232}', 1, "R_z of PS1 has two digits swapped"),
    ("N67", LIB, 'd[b] = p[b] - R_PS1[b] * ebv', 'd[b] = p[b] + R_PS1[b] * ebv', 1, "the magnitudes are reddened instead of dereddened"),
    ("N68", LIB, 'd["gr"], d["ri"], d["iz"] = d["g"] - d["r"], d["r"] - d["i"], d["i"] - d["z"]', 'd["gr"], d["ri"], d["iz"] = d["g"] - d["r"], d["i"] - d["r"], d["i"] - d["z"]', 1, "the dereddened r-i has the wrong sign"),
    ("N69", LIB, "R_G_DECAM_ALT = 3.237", "R_G_DECAM_ALT = 3.273", 1, "the sensitivity's R_g has two digits swapped"),
    # --- the four cuts ---
    ("N70", LIB, 'out["in_c0"] = six\n', 'out["in_c0"] = six & p["imag"].notna()\n', 1, "c0 needs an i magnitude"),
    ("N71", LIB, 'out["in_c1"] = six & p["imag"].notna()', 'out["in_c1"] = six', 1, "c1 does not need an i magnitude"),
    ("N72", LIB, 'out["in_c2"] = out["in_c1"]', 'out["in_c2"] = six', 1, "c2 does not need an i magnitude"),
    ("N73", LIB, 'out["c0"] = out["in_c0"] & small & colour_cut', 'out["c0"] = out["in_c0"] & colour_cut', 1, "c0 loses the error and compactness conditions"),
    ("N74", LIB, 'out["c1"] = out["in_c1"] & in_window(p["imag"]) & small & colour_cut(', 'out["c1"] = out["in_c1"] & small & colour_cut(', 1, "c1 loses the i window"),
    ("N75", LIB, 'out["c1"] = out["in_c1"] & in_window(p["imag"]) & small & colour_cut(', 'out["c1"] = out["in_c1"] & in_window(p["imag"]) & colour_cut(', 1, "c1 loses the error and compactness conditions"),
    ("N76", LIB, 'out["c1"] = out["in_c1"] & in_window(p["imag"]) & small & colour_cut(', 'out["c1"] = in_window(p["imag"]) & small & colour_cut(', 1, "c1 does not require its inputs"),
    ("N77", LIB, 'out["c2"] = out["in_c2"] & in_window(p["imag"]) & small & colour_cut(s_gr, s_ri, s_iz)', 'out["c2"] = out["in_c2"] & in_window(p["imag"]) & small & colour_cut(p["gr"], p["ri"], p["iz"])', 1, "c2 does not move the colours"),
    ("N78", LIB, 'out["c2"] = out["in_c2"] & in_window(p["imag"]) & small & colour_cut(s_gr, s_ri, s_iz)', 'out["c2"] = out["in_c2"] & small & colour_cut(s_gr, s_ri, s_iz)', 1, "c2 loses the i window"),
    ("N79", LIB, 'out["c2"] = out["in_c2"] & in_window(p["imag"]) & small & colour_cut(s_gr, s_ri, s_iz)', 'out["c2"] = out["in_c2"] & in_window(p["imag"]) & colour_cut(s_gr, s_ri, s_iz)', 1, "c2 loses the error and compactness conditions"),
    ("N80", LIB, "s_gr, s_ri, s_iz = transform_colours(p[\"gr\"], p[\"ri\"], p[\"iz\"], g_model)", "s_gr, s_ri, s_iz = transform_colours(p[\"gr\"], p[\"ri\"], p[\"iz\"])", 1, "c2 ignores the g model of the sensitivity"),
    ("N81", LIB, 'd_gr, d_ri, d_iz = transform_colours(d["gr"], d["ri"], d["iz"], g_model)', 'd_gr, d_ri, d_iz = transform_colours(d["gr"], d["ri"], d["iz"])', 1, "c3 ignores the g model of the sensitivity"),
    ("N82", LIB, 'd_gr, d_ri, d_iz = transform_colours(d["gr"], d["ri"], d["iz"], g_model)', 'd_gr, d_ri, d_iz = transform_colours(p["gr"], p["ri"], p["iz"], g_model)', 1, "c3 moves the observed colours, not the dereddened ones"),
    ("N83", LIB, 'out["c3"] = out["in_c3"] & in_window(limit_i) & small & colour_cut(d_gr, d_ri, d_iz)', 'out["c3"] = out["in_c3"] & in_window(limit_i) & small & colour_cut(d["gr"], d["ri"], d["iz"])', 1, "c3 does not move the dereddened colours"),
    ("N84", LIB, 'out["c3"] = out["in_c3"] & in_window(limit_i) & small & colour_cut(d_gr, d_ri, d_iz)', 'out["c3"] = out["in_c3"] & in_window(p["imag"]) & small & colour_cut(d_gr, d_ri, d_iz)', 1, "the sensitivity's limit on the dereddened i is not used"),
    ("N85", LIB, 'out["c3"] = out["in_c3"] & in_window(limit_i) & small & colour_cut(d_gr, d_ri, d_iz)', 'out["c3"] = out["in_c3"] & small & colour_cut(d_gr, d_ri, d_iz)', 1, "c3 loses the i window"),
    ("N86", LIB, 'out["c3"] = out["in_c3"] & in_window(limit_i) & small & colour_cut(d_gr, d_ri, d_iz)', 'out["c3"] = out["in_c3"] & in_window(limit_i) & colour_cut(d_gr, d_ri, d_iz)', 1, "c3 loses the error and compactness conditions"),
    ("N87", LIB, 'out["in_c3"] = out["in_c1"] & ebv.notna() & d[["gr", "ri", "iz"]].notna().all(axis=1)', 'out["in_c3"] = ebv.notna() & d[["gr", "ri", "iz"]].notna().all(axis=1)', 1, "c3's inputs do not require the i magnitude"),
    ("N88", LIB, 'out["in_c3"] = out["in_c1"] & ebv.notna() & d[["gr", "ri", "iz"]].notna().all(axis=1)', 'out["in_c3"] = out["in_c1"] & d[["gr", "ri", "iz"]].notna().all(axis=1)', 1, "c3's inputs do not name the E(B-V) (the dereddened colours are NaN without it)"),
    ("N89", LIB, 'limit_i = p["imag"] if i_limit == "observed" else p["imag"] - R_PS1["i"] * ebv', 'limit_i = p["imag"] if i_limit == "dereddened" else p["imag"] - R_PS1["i"] * ebv', 1, "the two limits of the sensitivity are swapped"),
    ("N90", LIB, 'limit_i = p["imag"] if i_limit == "observed" else p["imag"] - R_PS1["i"] * ebv', 'limit_i = p["imag"] if i_limit == "observed" else p["imag"] - R_PS1["r"] * ebv', 1, "the dereddened i uses R_r"),
    ("N91", LIB, 'if i_limit not in ("observed", "dereddened"):', "if False:", 1, "an unknown limit mode is not refused"),
    ("N92", LIB, "    ebv = ebv.reindex(p.index)\n", "", 1, "the E(B-V) is not aligned to the rows"),
    ("N93", LIB, "    if ebv is None:\n        ebv = pd.Series(np.nan, index=p.index)\n", "", 1, "no E(B-V) series (None) is not handled"),
    # --- reporting helpers ---
    ("N94", LIB, "Z_95 = 1.959964", "Z_95 = 1.644854", 1, "the 90 % quantile for the 95 % one"),
    ("N95", LIB, "den = 1.0 + z * z / n", "den = 1.0 - z * z / n", 1, "the Wilson denominator"),
    ("N96", LIB, "centre = (p + z * z / (2.0 * n)) / den", "centre = (p + z * z / n) / den", 1, "the Wilson centre"),
    ("N97", LIB, "z * math.sqrt(p * (1.0 - p) / n + z * z / (4.0 * n * n)) / den", "z * math.sqrt(p * (1.0 - p) / n + z * z / (2.0 * n * n)) / den", 1, "the Wilson half width"),
    ("N98", LIB, "return (max(0.0, centre - half), min(1.0, centre + half))", "return (centre - half, centre + half)", 1, "the interval leaves [0, 1]"),
    ("N99", LIB, "    if n <= 0:\n        return (float(\"nan\"), float(\"nan\"))", "    if n < 0:\n        return (float(\"nan\"), float(\"nan\"))", 1, "an empty sample divides by zero"),
    ("N100", LIB, "QSO_HIGH_Z = 3.5", "QSO_HIGH_Z = 3.0", 1, "the QSO split redshift"),
    ("N101", LIB, 'return "QSO z>3.5" if zz > QSO_HIGH_Z else "QSO z<=3.5"', 'return "QSO z>3.5" if zz >= QSO_HIGH_Z else "QSO z<=3.5"', 1, "z = 3.5 is a high-z quasar"),
    ("N102", LIB, "if not math.isfinite(zz):\n            return \"QSO z missing\"", "if not math.isfinite(zz):\n            return \"QSO z<=3.5\"", 1, "a QSO without a finite redshift is a low-z QSO"),
    ("N103", LIB, 'c = str(truth_class).strip().upper() if', 'c = str(truth_class).strip() if', 1, "the class name is case sensitive"),
    ("N104", LIB, 'if c in ("STAR", "GALAXY"):', 'if c in ("STAR",):', 1, "GALAXY is not a group of its own"),
    ("N105", LIB, 'return "QSO z missing"\n        if not', 'return "QSO z<=3.5"\n        if not', 1, "a QSO with an unreadable redshift is a low-z QSO"),
    ("N106", LIB, 'GROUP_ORDER = ("QSO z<=3.5", "QSO z>3.5", "QSO 3.5<z<=4.5", "QSO z>4.5", "QSO z missing", "STAR", "GALAXY")', 'GROUP_ORDER = ("QSO z>3.5", "QSO z<=3.5", "QSO 3.5<z<=4.5", "QSO z>4.5", "QSO z missing", "STAR", "GALAXY")', 1, "the report order of the groups"),
    ("N107", LIB, "return [g for g in GROUP_ORDER if g in seen] + sorted(g for g in seen if g not in GROUP_ORDER)", "return [g for g in GROUP_ORDER if g in seen]", 1, "an unexpected class is dropped from the report"),
    ("N108", LIB, 'n_in = int(flags.loc[sel, f"in_{c}"].sum())', "n_in = int(sel.sum())", 1, "the denominator is all objects, not those with inputs"),
    ("N109", LIB, 'k = int(flags.loc[sel, c].sum())', 'k = int(flags.loc[sel, f"in_{c}"].sum())', 1, "the pass count is the input count"),
    ("N110", LIB, "share=(k / n_in if n_in else float(\"nan\"))", "share=(k / int(sel.sum()) if int(sel.sum()) else float(\"nan\"))", 1, "the share is of all objects"),
    ("N111", LIB, 'both = flags[f"in_{a}"] & flags[f"in_{b}"]', 'both = flags[f"in_{a}"] | flags[f"in_{b}"]', 1, "a switch is counted for objects that have only one cut's inputs"),
    ("N112", LIB, "gain, loss = int((~pa & pb).sum()), int((pa & ~pb).sum())", "gain, loss = int((pa & ~pb).sum()), int((~pa & pb).sum())", 1, "gain and loss are swapped"),
    ("N113", LIB, "net=gain - loss,", "net=gain + loss,", 1, "net is a sum"),
    ("N114", LIB, "indistinct=bool(abs(gain - loss) <= INDISTINCT_MAX)", "indistinct=bool(abs(gain - loss) < INDISTINCT_MAX)", 1, "3 objects are distinguishable"),
    ("N115", LIB, "indistinct=bool(abs(gain - loss) <= INDISTINCT_MAX)", "indistinct=bool((gain - loss) <= INDISTINCT_MAX)", 1, "a large loss is called indistinct"),
    ("N116", LIB, "INDISTINCT_MAX = 3", "INDISTINCT_MAX = 4", 1, "the threshold of the indistinct flag"),
    ("N117", LIB, 'pairs=(("c1", "c2"), ("c2", "c3"))', 'pairs=(("c1", "c2"), ("c1", "c3"))', 1, "the second switch is c1 to c3"),
    ("N118", LIB, 'SENSITIVITIES = (("quad", ("c2", "c3")), ("rg3237", ("c3",)), ("idered", ("c3",)))', 'SENSITIVITIES = (("quad", ("c2",)), ("rg3237", ("c3",)), ("idered", ("c3",)))', 1, "the quadratic sensitivity skips c3"),
    ("N119", LIB, '"rg3237": cuts(p, ebv_from_transmission(tg, R_G_DECAM_ALT))', '"rg3237": cuts(p, ebv_from_transmission(tg))', 1, "the R_g sensitivity uses the main R_g"),
    ("N120", LIB, '"quad": cuts(p, ebv, g_model="quadratic")', '"quad": cuts(p, ebv, g_model="linear")', 1, "the quadratic sensitivity uses the linear fit"),
    ("N121", LIB, '"idered": cuts(p, ebv, i_limit="dereddened")', '"idered": cuts(p, ebv, i_limit="observed")', 1, "the limit sensitivity uses the observed i"),
    ("N122", LIB, "ebv = ebv_from_transmission(tg)\n    out = cuts(p, ebv)", "ebv = ebv_from_transmission(tg, R_G_DECAM_ALT)\n    out = cuts(p, ebv)", 1, "the main cuts use the sensitivity's R_g"),
    # --- n9_measure.py: the closed data, the train-only rule, the link ---
    ("N123", MEAS, 'FORBIDDEN_PARTS = ("desi_external", "confirmation", "pn_truth", "deep_cosmos")', 'FORBIDDEN_PARTS = ("confirmation", "pn_truth", "deep_cosmos")', 1, "desi_external is not refused"),
    ("N124", MEAS, 'FORBIDDEN_PARTS = ("desi_external", "confirmation", "pn_truth", "deep_cosmos")', 'FORBIDDEN_PARTS = ("desi_external", "pn_truth", "deep_cosmos")', 1, "the confirmation split is not refused"),
    ("N125", MEAS, 'FORBIDDEN_PARTS = ("desi_external", "confirmation", "pn_truth", "deep_cosmos")', 'FORBIDDEN_PARTS = ("desi_external", "confirmation", "deep_cosmos")', 1, "pn_truth is not refused"),
    ("N126", MEAS, 'FORBIDDEN_PARTS = ("desi_external", "confirmation", "pn_truth", "deep_cosmos")', 'FORBIDDEN_PARTS = ("desi_external", "confirmation", "pn_truth")', 1, "the COSMOS raw data are not refused"),
    ("N127", MEAS, "low = str(Path(path)).lower()", "low = str(Path(path))", 1, "the refusal is case sensitive"),
    ("N128", MEAS, "        if part in low:\n", "        if part in low and False:\n", 1, "nothing is refused"),
    ("N129", MEAS, 'train = gt[split.eq("train").to_numpy()].copy()', 'train = gt[split.ne("test").to_numpy()].copy()', 1, "calibration rows are kept"),
    ("N130", MEAS, 'train = gt[split.eq("train").to_numpy()].copy()', 'train = gt[split.eq("test").to_numpy()].copy()', 1, "the test rows are kept"),
    ("N131", MEAS, 'cv_folds.reject_split_ids(train.benchmark_id, table, allowed=("train",))', "cv_folds.reject_split_ids(train.benchmark_id, table, allowed=None)", 1, "the guard only refuses test ids, not calibration ones"),
    ("N132", MEAS, "    t = t[t.benchmark_id.isin(ids)]\n", "", 1, "the feature rows of the other splits are read into the table"),
    ("N133", MEAS, '    if gt.benchmark_id.duplicated().any():\n        raise ValueError(f"{truth_csv}: benchmark_id is not unique")\n    split = ', '    if False:\n        raise ValueError(f"{truth_csv}: benchmark_id is not unique")\n    split = ', 1, "a duplicated truth id does not stop the tool"),
    ("N134", MEAS, "    if t.benchmark_id.duplicated().any():", "    if False:", 1, "a duplicated feature id does not stop the tool"),
    ("N135", MEAS, "disagree = int((m.truth_class_f.astype(str) != m.truth_class_t.astype(str)).sum())", "disagree = 0", 1, "a disagreeing truth class does not stop the tool"),
    ("N136", MEAS, "out[\"has_ps1\"] = out.has_ps1.fillna(False).astype(bool)", "out[\"has_ps1\"] = True", 1, "every object has a PS1 row"),
    ("N137", MEAS, 'for c, z in zip(out.truth_class, out.z)]', 'for c, z in zip(out.truth_class, out.z.shift())]', 1, "the redshift belongs to another object"),
    ("N138", MEAS, '.merge(\n        ls[["benchmark_id", "mw_transmission_g"]]', '.merge(\n        ls[["benchmark_id", "mw_transmission_g"]].iloc[:0]', 1, "no LS transmission is joined"),
    ("N139", MEAS, 'pa = a[a.catalog == PS1_LABEL]', 'pa = a[a.catalog == LS_LABEL]', 1, "the PS1 rows of the stage-1 table are the LS rows"),
    ("N140", MEAS, 'la = a[a.catalog == LS_LABEL]', 'la = a[a.catalog == PS1_LABEL]', 1, "the LS rows of the stage-1 table are the PS1 rows"),
    ("N141", MEAS, 'n_multi = int(la.object_id.duplicated().sum())', 'n_multi = 0', 1, "a group with two LS rows is not counted"),
    ("N142", MEAS, '    la = la.drop_duplicates("object_id")\n', "", 1, "a group with two LS rows multiplies its PS1 rows"),
    ("N143", MEAS, '.merge(pa, on="catalog_object_id", how="left")', '.merge(pa, on="catalog_object_id", how="inner")', 1, "a PS1 row without a group is dropped"),
    ("N144", MEAS, '.merge(la, on="object_id", how="left")', '.merge(la, on="object_id", how="inner")', 1, "a PS1 row whose group has no LS row is dropped"),
    ("N145", MEAS, '.merge(lt, on="ls_id", how="left")', '.merge(lt, on="ls_id", how="inner")', 1, "a PS1 row whose LS row has no transmission is dropped"),
    ("N146", MEAS, 'n_ps1_not_in_assoc=int(p.object_id.isna().sum())', 'n_ps1_not_in_assoc=int(p.object_id.notna().sum())', 1, "the count of rows without a group counts the others"),
    ("N147", MEAS, 'n_ps1_with_ls_group=int(p.ls_id.notna().sum())', 'n_ps1_with_ls_group=int(p.ls_id.isna().sum())', 1, "the count of rows with an LS group counts the others"),
    ("N148", MEAS, 'lt = ls[["catalog_object_id", "mw_transmission_g"]].astype({"catalog_object_id": str}).drop_duplicates("catalog_object_id")', 'lt = ls[["catalog_object_id", "mw_transmission_g"]].astype({"catalog_object_id": str})', 1, "an LS id that occurs twice multiplies the PS1 rows"),
    ("N149", MEAS, "    if len(fp) != 1:\n", "    if len(fp) > 1:\n", 1, "a cone without a PS1 table is not an error"),
    ("N150", MEAS, 'dtype={"catalog_object_id": str, "objID": str}', 'dtype={"catalog_object_id": float, "objID": str}', 1, "the PS1 object id is read as a float (loses digits)"),
    # --- n9_measure.py: scopes and counts ---
    ("N151", MEAS, "if cone.startswith(prefix):", "if cone.endswith(prefix):", 1, "the arm is the end of the name"),
    ("N152", MEAS, 'SET_SCOPES = {"rless_third": (("arm A", "tA_"), ("arm B", "tB_"))}', 'SET_SCOPES = {"rless_third": (("arm A", "tB_"), ("arm B", "tA_"))}', 1, "the two arms swap names"),
    ("N153", MEAS, "has = cones[cones.has_ls_rows.astype(bool)].cone.tolist()", "has = cones[~cones.has_ls_rows.astype(bool)].cone.tolist()", 1, "the cones with LS rows are the others"),
    ("N154", MEAS, "no = cones[~cones.has_ls_rows.astype(bool)].cone.tolist()", "no = cones[cones.has_ls_rows.astype(bool)].cone.tolist()", 1, "the cones without LS rows are the others"),
    ("N155", MEAS, 'dict(name="all cones", cones=cones.cone.tolist(), c3=False,', 'dict(name="all cones", cones=cones.cone.tolist(), c3=True,', 1, "c3 is evaluated over all lowlat_cal cones"),
    ("N156", MEAS, 'dict(name=f"cones with LS rows ({len(has)}/{n_all} 원뿔)", cones=has, c3=True,', 'dict(name=f"cones with LS rows ({len(has)}/{n_all} 원뿔)", cones=has, c3=False,', 1, "c3 is not evaluated where it can be"),
    ("N157", MEAS, 'name=f"cones with LS rows ({len(has)}/{n_all} 원뿔)"', 'name=f"cones with LS rows ({len(has)}/{len(no)} 원뿔)"', 1, "the written fraction has the wrong denominator"),
    ("N158", MEAS, 'return [dict(name=arm, cones=cones[cones.arm == arm].cone.tolist(), c3=True, note="") for arm, _ in SET_SCOPES["rless_third"]]', 'return [dict(name="arms A and B", cones=cones.cone.tolist(), c3=True, note="")]', 1, "the two arms are pooled"),
    ("N159", MEAS, '        sub = cones[cones.cone.isin(sc["cones"])]\n', "        sub = cones\n", 1, "the PS1 row count is of all cones, not of the scope"),
    ("N160", MEAS, '        o = objects[objects.cone.isin(sc["cones"])]', "        o = objects", 1, "the counts of a scope include the other scopes' cones"),
    ("N161", MEAS, 'if c == "c3" and not sc["c3"]:', "if False:", 1, "c3 is counted in a scope where it is not evaluated"),
    ("N162", MEAS, 'n_inputs=int(o[f"in_{c}"].sum()), n_fire=int(o[c].sum()), note=sc["note"]))', 'n_inputs=int(o[f"in_{c}"].sum()), n_fire=int(o[f"in_{c}"].sum()), note=sc["note"]))', 1, "the fire count is the input count"),
    ("N163", MEAS, 'n_inputs=int(o[f"in_{c}"].sum()), n_fire=int(o[c].sum()), note=sc["note"]))', 'n_inputs=int(o[c].sum()), n_fire=int(o[c].sum()), note=sc["note"]))', 1, "the input count is the fire count"),
    ("N164", MEAS, "share_without_ebv=(1 - n_e / n_in1) if n_in1 else np.nan", "share_without_ebv=(n_e / n_in1) if n_in1 else np.nan", 1, "the share without E(B-V) is the share with it"),
    ("N165", MEAS, "n_e = int(o.in_c3.sum())", "n_e = int(o.in_c1.sum())", 1, "every row has an E(B-V)"),
    ("N166", MEAS, "            s = o[o.in_c3]\n", "            s = o\n", 1, "the common subset is all rows"),
    ("N167", MEAS, "fire_c0=int(s.c0.sum())", "fire_c0=int(s.c1.sum())", 1, "c0 in the common table is c1"),
    ("N168", MEAS, "fire_c3=int(s.c3.sum()), fire_c0", "fire_c3=int(s.c2.sum()), fire_c0", 1, "c3 in the common table is c2"),
    ("N169", MEAS, '                    if c == "c3":\n                        continue\n', '                    if False:\n                        continue\n', 1, "a scope without c3 reports a c3 sensitivity"),
    ("N170", MEAS, 'n_fire_sensitivity=int(sub[f"{c}_{name}"].sum()),\n                                     same=bool(sub[c].sum() == sub[f"{c}_{name}"].sum())))  # fmt: skip\n        else:', 'n_fire_sensitivity=int(sub[c].sum()),\n                                     same=bool(sub[c].sum() == sub[f"{c}_{name}"].sum())))  # fmt: skip\n        else:', 1, "a sensitivity count is the main count"),
    # --- n9_measure.py: the identity check ---
    ("N171", MEAS, "def same_values(a: pd.Series, b: pd.Series, tol: float = 1e-9) -> pd.Series:", "def same_values(a: pd.Series, b: pd.Series, tol: float = 1e-3) -> pd.Series:", 1, "the identity tolerance is a million times larger"),
    ("N172", MEAS, "    both_nan = a.isna() & b.isna()\n    return both_nan | ((a - b).abs() <= tol)", "    return (a - b).abs() <= tol", 1, "NaN against NaN is a mismatch"),
    ("N173", MEAS, "    both_nan = a.isna() & b.isna()\n    return both_nan | ((a - b).abs() <= tol)", "    both_nan = a.isna() | b.isna()\n    return both_nan | ((a - b).abs() <= tol)", 1, "a NaN against a number is the same"),
    ("N174", MEAS, 'e.get("rule_id") == RULE_ID and e.get("class") == "QSO"', 'e.get("rule_id") == RULE_ID', 1, "an item of the rule with another class is a hit"),
    ("N175", MEAS, 'pred = m["c1"].astype(bool) & ~(arel == 0)', 'pred = m["c1"].astype(bool)', 1, "a zero association confidence does not silence the hit"),
    ("N176", MEAS, 'res["mismatch_hit_c1"] = int((pred[in_pipe] != got[in_pipe]).sum())', 'res["mismatch_hit_c1"] = 0', 1, "the stage-4 hit is not compared"),
    ("N177", MEAS, "    for mine_col, pipe_col in DERIVED.items():\n        res[f\"mismatch_{mine_col}\"] = int((~same_values(m.loc[in_pipe, mine_col], m.loc[in_pipe, pipe_col])).sum())\n", "    for mine_col, pipe_col in DERIVED.items():\n        res[f\"mismatch_{mine_col}\"] = 0\n", 1, "the derived columns are not compared"),
    ("N178", MEAS, 'res["mismatch_t_g"] = int((~same_values(m.loc[in_pipe, "t_g"], m.loc[in_pipe, "desi_legacy_surveys_dr10__mw_transmission_g"])).sum())', 'res["mismatch_t_g"] = 0', 1, "the transmission is not compared"),
    ("N179", MEAS, 'res["mismatch_imag"] = int((~same_values(m.loc[in_pipe, "imag"], m.loc[in_pipe, "pan_starrs1_dr2_meanobject__iMeanPSFMag"])).sum())', 'res["mismatch_imag"] = 0', 1, "the i magnitude is not compared"),
    ("N180", MEAS, 'DERIVED = {"gr": "ps1_g_r_color", "ri": "ps1_r_i_color", "iz": "ps1_i_z_color", "er": "ps1_r_psf_mag_err", "ei": "ps1_i_psf_mag_err", "pk": "ps1_i_psf_minus_kron"}', 'DERIVED = {"gr": "ps1_g_r_color", "ri": "ps1_r_i_color", "iz": "ps1_i_z_color", "er": "ps1_r_psf_mag_err", "ei": "ps1_r_psf_mag_err", "pk": "ps1_i_psf_minus_kron"}', 1, "the i error is compared with the r error column"),
    ("N181", MEAS, '    ok = not mism and all(r["stage1_identical"]', '    ok = all(r["stage1_identical"]', 1, "a mismatch does not fail the check"),
    ("N182", MEAS, 'if k.startswith("mismatch_") and v != 0]', 'if k.startswith("mismatch_") and v > 0]', 1, "a -1 (column missing) is not a failure"),
    ("N183", MEAS, '    return 0 if ok else 1\n\n\ndef main', '    return 0\n\n\ndef main', 1, "the check's exit status is always 0"),
    # --- n9_measure.py: one cone, the report, the check's guards ---
    ("N184", MEAS, '"c3_rg3237", "c3_idered"]\n', '"c3_rg3237"]\n', 1, "a flag column is not kept"),
    ("N185", MEAS, '    flags = N.all_flags(N.prepare(linked), linked["t_g"])\n    obj = pd.concat(', '    flags = N.all_flags(N.prepare(linked), None)\n    obj = pd.concat(', 1, "the cone's cuts get no E(B-V)"),
    ("N186", MEAS, "has_ls_rows=bool(len(ls) > 0)", "has_ls_rows=bool(len(ls) > 1)", 1, "a cone with one LS row has none"),
    ("N187", MEAS, "n_ls_rows=int(len(ls))", "n_ls_rows=int(len(ps1))", 1, "the LS row count is the PS1 row count"),
    ("N188", MEAS, ' or abs(float(sj["dec"]) - job["dec"]) > 1e-6', "", 1, "a disagreeing declination is not noticed"),
    ("N189", MEAS, ' or abs(float(sj["radius_arcmin"]) - job["radius"]) > 1e-9', "", 1, "a disagreeing radius is not noticed"),
    ("N190", MEAS, "    caps = M.read_cap_lines(cap)\n    shutil.rmtree(scratch, ignore_errors=True)\n    cone = dict(", "    caps = M.read_cap_lines(cap)\n    cone = dict(", 1, "the cone's work folder stays on the disk"),
    ("N191", MEAS, 'arm=arm_of(job["set"], name)', 'arm="all cones"', 1, "a cone has no arm"),
    ("N192", MEAS, "seconds_stage1=secs", "seconds_stage1=0", 1, "the stage 1 time is not kept"),
    ("N193", MEAS, "n_ps1_not_in_assoc=int(cones.n_ps1_not_in_assoc.sum())", "n_ps1_not_in_assoc=int(cones.n_ps1_not_in_assoc.max())", 1, "a report fact is the largest cone's, not the sum"),
    ("N194", MEAS, "objid_text_duplicated_across_cones=int(objects.catalog_object_id.duplicated().sum())", "objid_text_duplicated_across_cones=int(objects.catalog_object_id.nunique())", 1, "the duplicate-id fact counts the unique ids"),
    ("N195", MEAS, "    refuse_forbidden(a.raw_root)\n    regions = M.load_regions(a.regions, a.radius)\n    regions = regions[regions.name.isin(a.cones)]", "    regions = M.load_regions(a.regions, a.radius)\n    regions = regions[regions.name.isin(a.cones)]", 1, "the check opens a closed raw folder"),
    ("N196", MEAS, "    if len(regions) != len(a.cones):", "    if False:", 1, "a cone that is not in the list is silently left out"),
    ("N197", MEAS, "    M.require_isolated_network()\n    t0 = RI.start()\n    refuse_forbidden(a.raw_root)\n    regions = M.load_regions(a.regions, a.radius)\n    regions = regions[", "    t0 = RI.start()\n    refuse_forbidden(a.raw_root)\n    regions = M.load_regions(a.regions, a.radius)\n    regions = regions[", 1, "the check runs without an isolated network"),
    ("N198", MEAS, 'CENTRE_EXCLUDE_ARCSEC = {"lowlat_cal": 1.0}', 'CENTRE_EXCLUDE_ARCSEC = {"lowlat_cal": 10.0}', 1, "the cone-centre radius"),
    ("N199", MEAS, "return (sep <= radius_arcsec).fillna(False)", "return (sep < radius_arcsec).fillna(False)", 1, "a row exactly at the radius is not at the centre"),
    ("N200", MEAS, "dra = ((ra - ra0 + 180.0) % 360.0 - 180.0) * np.cos(np.radians(dec0))", "dra = ((ra - ra0 + 180.0) % 360.0 - 180.0)", 1, "the right-ascension offset is not scaled by cos(dec)"),
    ("N201", MEAS, "dra = ((ra - ra0 + 180.0) % 360.0 - 180.0) * np.cos(np.radians(dec0))", "dra = (ra - ra0) * np.cos(np.radians(dec0))", 1, "the right-ascension difference is not wrapped"),
    ("N202", MEAS, '    if radius_arcsec <= 0 or "ra" not in ps1.columns or "dec" not in ps1.columns:', '    if "ra" not in ps1.columns or "dec" not in ps1.columns:', 1, "a radius of 0 still leaves out the row exactly at the centre"),
    ("N203", MEAS, "    obj = obj[~centre]", "    obj = obj", 1, "the row at the cone centre is counted"),
    ("N204", MEAS, "n_centre_excluded=int(centre.sum())", "n_centre_excluded=0", 1, "the number of rows left out is not kept"),
    ("N205", MEAS, 'float(job.get("centre_arcsec", 0.0))', 'float(job.get("centre_arcsec", 2.0))', 1, "a job without a radius leaves the centre rows out"),
    ("N206", MEAS, "n_rows = int(sub.n_ps1_rows.sum() - (sub.n_centre_excluded.sum() if \"n_centre_excluded\" in sub.columns else 0))", "n_rows = int(sub.n_ps1_rows.sum())", 1, "the PS1 row count includes the rows left out"),
    ("N207", MEAS, 'n_centre_rows_excluded=int(cones.n_centre_excluded.sum()) if "n_centre_excluded" in cones.columns else 0', "n_centre_rows_excluded=0", 1, "the report does not say how many rows were left out"),
    ("N208", MEAS, "centre_arcsec = resolve_centre_exclude(a.set, a.centre_exclude_arcsec)", "centre_arcsec = 0.0", 1, "the fire run counts the cone centre: any radius is accepted (the test that gives 0 and 0.5 on lowlat_cal sees it)"),
    # ---- added 2026-12-17: the desi_fusion reader, the radius that never goes below its default, the per-scope count of rows without a stage-1 group ------------------------------------------------------------
    ("N209", LIB, "QSO_VERY_HIGH_Z = 4.5", "QSO_VERY_HIGH_Z = 4.4", 1, "the second z split of desi_fusion is lower"),
    ("N210", LIB, "QSO_VERY_HIGH_Z = 4.5", "QSO_VERY_HIGH_Z = 4.6", 1, "the second z split of desi_fusion is higher"),
    ("N211", LIB, 'return "QSO z>4.5" if float(z) > QSO_VERY_HIGH_Z else "QSO 3.5<z<=4.5"', 'return "QSO z>4.5" if float(z) >= QSO_VERY_HIGH_Z else "QSO 3.5<z<=4.5"', 1, "a QSO at z = 4.5 is above the split"),
    ("N212", LIB, 'return "QSO z>4.5" if float(z) > QSO_VERY_HIGH_Z else "QSO 3.5<z<=4.5"', 'return "QSO 3.5<z<=4.5" if float(z) > QSO_VERY_HIGH_Z else "QSO z>4.5"', 1, "the two high-z groups of desi_fusion are swapped"),
    ("N213", LIB, '    if g != "QSO z>3.5":\n        return g\n', '    if False:\n        return g\n', 1, "every class is split by z, not only the QSOs above z = 3.5"),
    ("N214", LIB, 'GROUP_ORDER = ("QSO z<=3.5", "QSO z>3.5", "QSO 3.5<z<=4.5", "QSO z>4.5",', 'GROUP_ORDER = ("QSO z<=3.5", "QSO z>3.5", "QSO z>4.5", "QSO 3.5<z<=4.5",', 1, "the report order of the two desi_fusion high-z groups"),
    ("N215", LIB, "for prog in sorted(program.astype(str).unique()):", "for prog in program.astype(str).unique():", 1, "the programs are not in sorted order"),
    ("N216", LIB, 't.insert(0, "desi_program", prog)', 't.insert(1, "desi_program", prog)', 1, "the program column is not the first"),
    ("N217", LIB, "t = pass_table(None, flags[sel].reset_index(drop=True), group[sel].reset_index(drop=True))", "t = pass_table(None, flags.reset_index(drop=True), group[sel].reset_index(drop=True))", 1, "the flags of all programs go into every program's table"),
    ("N218", LIB, "return pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()", "return pd.concat(parts) if parts else pd.DataFrame()", 1, "the per-program tables keep their own row numbers"),
    ("N219", LIB, "return pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()", "return pd.concat(parts, ignore_index=True)", 1, "no program at all stops the table"),
    ("N220", LIB, "t = s.dropna().astype(str).str.strip()", "t = s.astype(str).str.strip()", 1, "a missing identifier is the text 'None' or 'nan'"),
    ("N221", LIB, "t = s.dropna().astype(str).str.strip()", "t = s.dropna().astype(str)", 1, "an identifier with a blank at its end is another identifier"),
    ("N222", LIB, 'return set(t[(t != "") & (t.str.lower() != "nan")])', 'return set(t[(t.str.lower() != "nan")])', 1, "an empty text is an identifier"),
    ("N223", LIB, 'return set(t[(t != "") & (t.str.lower() != "nan")])', 'return set(t[(t != "")])', 1, "the text 'nan' is an identifier"),
    ("N224", LIB, "return len(ids(a) & ids(b))", "return len(ids(a) | ids(b))", 1, "the overlap counts the identifiers of either sample"),
    ("N225", LIB, "return len(ids(a) & ids(b))", "return len(ids(a))", 1, "the overlap is the size of the first sample"),
    ("N226", MEAS, 'OBJID_COL = "objID"', 'OBJID_COL = "objName"', 1, "another PS1 column is the identifier"),
    ("N227", MEAS, 'PS1_COLS + [OBJID_COL], ids, dtype={OBJID_COL: str})', 'PS1_COLS + [OBJID_COL], ids)', 1, "the object id is read as a number (digits are lost)"),
    ("N228", MEAS, "    if OBJID_COL not in ps1.columns:\n", "    if False:\n", 1, "a feature file without the object id column does not stop the tool"),
    ("N229", MEAS, "    require_desi_fusion(truth_csv)\n    require_desi_fusion(features_dir)\n", "    require_desi_fusion(features_dir)\n", 1, "the truth path of the desi_fusion reader is not checked"),
    ("N230", MEAS, "    require_desi_fusion(truth_csv)\n    require_desi_fusion(features_dir)\n", "    require_desi_fusion(truth_csv)\n", 1, "the feature directory of the desi_fusion reader is not checked"),
    ("N231", MEAS, "    if DESI_FUSION not in str(Path(path)).lower():", "    if False:", 1, "a path that is not desi_fusion is read by its reader"),
    ("N232", MEAS, "    if DESI_FUSION not in str(Path(path)).lower():", "    if DESI_FUSION not in str(Path(path)):", 1, "the directory name is compared with case"),
    ("N233", MEAS, "    refuse_forbidden(path)\n    if DESI_FUSION", "    if DESI_FUSION", 1, "the closed names are not refused by the desi_fusion reader"),
    ("N234", MEAS, 'DESI_FUSION = "desi_fusion"', 'DESI_FUSION = "desi"', 1, "the reader accepts a shorter name (every desi_* directory)"),
    ("N235", MEAS, '    if "desi_program" not in gt.columns:\n        raise ValueError(f"{truth_csv}: no desi_program column")\n', "", 1, "a table without the program column stops with another error (or none)"),
    ("N236", MEAS, 'usecols=lambda c: c in ("benchmark_id", "z", "truth_class", "desi_program")', 'usecols=lambda c: c in ("benchmark_id", "z", "truth_class")', 1, "the program column is not read"),
    ("N237", MEAS, 'gt["desi_program"] = gt.desi_program.fillna("missing").astype(str)', 'gt["desi_program"] = gt.desi_program.astype(str)', 1, "an object without a program is the program 'nan'"),
    ("N238", MEAS, 'gt["desi_program"] = gt.desi_program.fillna("missing").astype(str)', 'gt["desi_program"] = gt.desi_program.fillna("missing")', 1, "a program that is a number stays a number"),
    ("N239", MEAS, 'gt[["benchmark_id", "truth_class", "z", "desi_program"]], features_dir, N.desi_class_group)', 'gt[["benchmark_id", "truth_class", "z", "desi_program"]], features_dir, N.class_group)', 1, "the desi_fusion table is grouped like the SDSS table (no z = 4.5 split)"),
    ("N240", MEAS, '    gt["benchmark_id"] = gt.benchmark_id.astype(str)\n    gt["desi_program"]', '    gt["desi_program"]', 1, "the desi_fusion ids stay as read (a number id does not match the feature files' text ids)"),
    ("N241", MEAS, '    if gt.benchmark_id.duplicated().any():\n        raise ValueError(f"{truth_csv}: benchmark_id is not unique")\n    gt["benchmark_id"]', '    if False:\n        raise ValueError(f"{truth_csv}: benchmark_id is not unique")\n    gt["benchmark_id"]', 1, "a duplicated desi_fusion id does not stop the tool"),
    ("N242", MEAS, 'if "desi_program" in frame.columns:', "if False:", 1, "the per-program table is not written"),
    ("N243", MEAS, 'N.program_pass_table(frame["desi_program"].reset_index(drop=True), flags, g)', 'N.program_pass_table(frame["desi_program"].reset_index(drop=True).iloc[::-1].reset_index(drop=True), flags, g)', 1, "the programs are matched to the objects in reverse"),
    ("N244", MEAS, "    if a.desi_fusion:\n        d = Path(a.desi_fusion)", "    if True:\n        d = Path(a.desi_fusion)", 1, "the desi_fusion tables are always written"),
    ("N245", MEAS, "write_tables(bench_tables(dframe), dout)", "write_tables(bench_tables(frame), dout)", 1, "the desi_fusion directory gets the SDSS tables"),
    ("N246", MEAS, "N.overlap_count(frame.ps1_objid, dframe.ps1_objid)", "N.overlap_count(frame.ps1_objid, frame.ps1_objid)", 1, "the overlap is the size of the SDSS sample"),
    ("N247", MEAS, 'extra["n_desi_fusion"] = dmeta["n_rows"]', 'extra["n_desi_fusion"] = dmeta["n_with_ps1_row"]', 1, "the run record gives another desi_fusion row count"),
    ("N248", MEAS, '(dout / "DESCRIPTIVE_NOTE.txt").write_text(DESI_NOTE, encoding="utf-8")', "pass", 1, "the descriptive note is not written"),
    ("N249", MEAS, '"A pass share here is the share of the objects of this sample that a cut passes: it is not a completeness.\\n"', '"A pass share here is the completeness of the cut.\\n"', 1, "the note calls the pass share a completeness"),
    ("N250", MEAS, '        inputs += [d / "truth.csv", d / "catalog_features" / "panstarrs1_trd.csv.gz", d / "catalog_features" / "desi_legacy_trd.csv.gz"]\n', "", 1, "the desi_fusion files are not in the run record"),
    ("N251", MEAS, "    default = CENTRE_EXCLUDE_ARCSEC.get(set_name, 0.0)", "    default = CENTRE_EXCLUDE_ARCSEC.get(set_name, 1.0)", 1, "a set without a default radius gets 1 arcsec"),
    ("N252", MEAS, "    if requested < default:", "    if requested <= default:", 1, "the default radius itself is refused"),
    ("N253", MEAS, "    if requested < default:", "    if requested < 0:", 1, "a radius below the default is accepted (0 on lowlat_cal)"),
    ("N254", MEAS, "    return float(requested)\n", "    return default\n", 1, "a larger radius than the default is ignored"),
    ("N255", MEAS, "    if requested is None:\n        return default\n", "    if requested is None:\n        return 0.0\n", 1, "the default radius is 0"),
    ("N256", MEAS, "    centre_arcsec = resolve_centre_exclude(a.set, a.centre_exclude_arcsec)  # first:", "    import n1n3_measure as M0  # noqa: E402\n\n    M0.require_isolated_network()\n    centre_arcsec = resolve_centre_exclude(a.set, a.centre_exclude_arcsec)  # first:", 1, "the radius is checked after the network, not first"),
    ("N257", MEAS, "n_not_in_assoc = int((linked.object_id.isna().reset_index(drop=True) & ~centre).sum())", "n_not_in_assoc = int(linked.object_id.isna().sum())", 1, "the rows without a group include the rows left out at the centre"),
    ("N258", MEAS, "n_not_in_assoc = int((linked.object_id.isna().reset_index(drop=True) & ~centre).sum())", "n_not_in_assoc = int((linked.object_id.isna().reset_index(drop=True) & centre).sum())", 1, "only the rows at the centre are counted as without a group"),
    ("N259", MEAS, "n_ps1_not_in_assoc_counted=n_not_in_assoc, ", "n_ps1_not_in_assoc_counted=0, ", 1, "the cone row does not keep the count of rows without a group"),
    ("N260", MEAS, 'n_no_group = int(sub.n_ps1_not_in_assoc_counted.sum()) if "n_ps1_not_in_assoc_counted" in sub.columns else np.nan', 'n_no_group = int(sub.n_ps1_not_in_assoc_counted.max()) if "n_ps1_not_in_assoc_counted" in sub.columns else np.nan', 1, "the scope count is the largest cone's, not the sum"),
    ("N261", MEAS, 'if "n_ps1_not_in_assoc_counted" in sub.columns else np.nan', 'if "n_ps1_not_in_assoc_counted" in sub.columns else 0', 1, "an older result folder gives 0 rows without a group"),
    ("N262", MEAS, 'n_ps1_rows=n_rows, n_ps1_not_in_assoc=n_no_group, n_inputs=np.nan, n_fire=np.nan,', 'n_ps1_rows=n_rows, n_inputs=np.nan, n_fire=np.nan,', 1, "the not-evaluated rows of the count table do not have the count"),
    ("N263", MEAS, 'n_ps1_rows=n_rows, n_ps1_not_in_assoc=n_no_group, n_inputs=int(o[f"in_{c}"].sum())', 'n_ps1_rows=n_rows, n_inputs=int(o[f"in_{c}"].sum())', 1, "the evaluated rows of the count table do not have the count"),
    ("N264", MEAS, 'ebv.append(dict(scope=sc["name"], n_ps1_rows=n_rows, n_ps1_not_in_assoc=n_no_group,', 'ebv.append(dict(scope=sc["name"], n_ps1_rows=n_rows,', 1, "the E(B-V) table does not have the count"),
]

# survivors that cannot change any number or file the tool writes (id -> why)
EQUIVALENT: dict[str, str] = {
    "N37": "``p['imag']`` is the raw iMeanPSFMag; a non-finite value is also masked in ``p['i']`` (``valid_mag`` keeps only 0 < m < 40), so a row with a non-finite imag already lacks the six colour inputs that ``in_c1`` requires first; with ``prepare`` as the only producer of ``p`` no input differs",
    "N76": "removing ``in_c1`` from the c1 conjunction: without an i magnitude ``in_window`` is False (NaN comparisons are False) and a NaN in any of the six inputs makes ``small`` or ``colour_cut`` False, so the remaining conjunction already implies ``in_c1``",
    "N88": "removing ``ebv.notna()`` from ``in_c3``: a NaN E(B-V) makes every dereddened magnitude (``p - R * NaN``) and so the three dereddened colours NaN, which the next term of the same conjunction already tests",
    "N92": "``ebv.reindex(p.index)``: every operation that uses ``ebv`` afterwards (arithmetic with the rows' magnitudes, ``&`` of boolean series, assignment into ``out``) aligns on the index by itself, so a differently ordered ebv, or one with a label that is not a row, gives the same result without the line (the test ``test_ebv_is_aligned_to_the_rows_by_index`` runs both cases); it states the alignment explicitly",
}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--scratch", required=True)
    ap.add_argument("--out")
    ap.add_argument("--only", nargs="*", help="mutant ids to run (default: all)")
    ap.add_argument("--check-applies", action="store_true", help="only check that every `old` text occurs the stated number of times")
    a = ap.parse_args()
    t0 = RI.start()
    before = {f: sha(HERE / f) for f in TOOL_FILES + ["mutation_check_n9.py"]}
    if a.check_applies:
        bad = 0
        for mid, fname, old, new, count, why in MUTANTS:
            n = (HERE / fname).read_text(encoding="utf-8").count(old)
            if n != count or old == new:
                bad += 1
                print(f"{mid}: {n} occurrences (expected {count}){' [old == new]' if old == new else ''}  {why}")
        print(f"{len(MUTANTS)} mutants, {bad} do not apply")
        return 1 if bad else 0
    tree = Path(a.scratch) / "mut_tree"
    make_tree(tree)
    tool = tree / "benchmark" / "n9_ps1_hiz"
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
        print(f"{mid} {status:8s} {fname:14s} {why}  | {last}", flush=True)
    rc, last = run_tests(tree)
    print(f"restored copy: exit {rc}  {last}")
    after = {f: sha(HERE / f) for f in TOOL_FILES + ["mutation_check_n9.py"]}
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
        RI.write(a.out, inputs=[HERE / f for f in TOOL_FILES + ["mutation_check_n9.py"]] + [V2 / TEST], t0=t0,
                 note=f"mutation check of the N9 tool: {len(results)} mutants, killed {n_k}, equivalent {n_e}, survived {n_s}, not applied {n_n}",
                 env={}, replace_env=True)  # the copy's tests run without V2_* variables (run_tests)
    return 0 if (n_s == 0 and n_n == 0) else 1


if __name__ == "__main__":
    raise SystemExit(main())
