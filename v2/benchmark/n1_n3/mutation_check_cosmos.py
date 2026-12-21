"""Mutation check of the N1 COSMOS truth-pairs tool: does ``test_n1_cosmos_truth.py`` catch a deliberately wrong tool?

Same method and rules as ``mutation_check_post.py``: every mutant is a one-place change a careless edit could make (a ``<`` that becomes ``<=``, a locked field that is let through, a verdict column
read from the wrong kind, a condition that no longer stops, ...).  Each is applied to a COPY of the tool (never to the checkout), the test file is run on the copy, and the mutant counts as *killed* if a
test fails.  A survivor is either fixed with a new test or written down as an equivalent change (one that cannot change any count, table or exit status) with the reason.  The checkout's tool files are
hashed before and after and must be identical; the copy is made under ``--scratch``; bytecode is not written; the cache provider is off.

Usage:  python benchmark/n1_n3/mutation_check_cosmos.py --scratch DIR [--out result.json] [--only ID ...] [--check-only]
        ``--check-only`` only verifies that every mutant's old text occurs exactly as often as stated (no test is run).
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import mutation_check as MC  # the tree copy and the hash helper of the first tool's check (same folder)

HERE = MC.HERE
sys.path.insert(0, str(HERE.parent))
import run_info as RI  # noqa: E402  the record of what a result file was made with (benchmark/run_info.py)

LIB, CLI = "n1_cosmos_lib.py", "n1_cosmos_truth.py"
TOOL_FILES = [LIB, CLI]
TEST = "Preprocess/tests/test_n1_cosmos_truth.py"

# (id, file, old text, new text, how many times ``old`` must occur, what the change breaks)
MUTANTS = [
    # --- the locked fields ---
    ("K01", LIB, "if not 1 <= n <= 9:", "if not 1 <= n <= 10:", 1, "deep_cosmos_10 is accepted"),
    ("K02", LIB, "if not 1 <= n <= 9:", "if not 0 <= n <= 9:", 1, "deep_cosmos_0 is accepted"),
    ("K03", LIB, "if not 1 <= n <= 9:", "if False:", 1, "no field number is refused (10-26 included)"),
    ("K04", LIB, "    if not m:\n        raise LockedFieldError(f\"{name!r} is not a field", "    if False:\n        raise LockedFieldError(f\"{name!r} is not a field", 1, "a name that is not a field name is not refused as such"),
    ("K05", LIB, r'_NAME = re.compile(r"^deep_?cosmos_?0*(\d+)$")', r'_NAME = re.compile(r"^deep_?cosmos_?0*(\d+)")', 1, "a name with a suffix (deep_cosmos_1x) is accepted"),
    ("K06", LIB, "s = str(name).strip().lower()", "s = str(name).strip()", 1, "an upper-case name is refused"),
    ("K07", LIB, "        if c in out:", "        if False:", 1, "a field given twice is accepted"),
    ("K08", LIB, "    if not out:\n        raise LockedFieldError(\"no field given\")", "    if False:\n        raise LockedFieldError(\"no field given\")", 1, "an empty field list is accepted"),
    ("K09", LIB, 'FIELDS = tuple(f"deep_cosmos_{i}" for i in range(1, 10))', 'FIELDS = tuple(f"deep_cosmos_{i}" for i in range(1, 11))', 1, "the calibration split has ten fields"),
    ("K10", LIB, 'LOCKED_FIELDS = tuple(f"deep_cosmos_{i}" for i in range(10, 27))', 'LOCKED_FIELDS = tuple(f"deep_cosmos_{i}" for i in range(10, 26))', 1, "deep_cosmos_26 is not on the locked list"),
    ("K11", LIB, '"deep_cosmos_5", "deep_cosmos_8")', '"deep_cosmos_5", "deep_cosmos_9")', 1, "the five-field sensitivity subset holds field 9 instead of 8"),
    ("K12", CLI, 'names = CL.canonical_fields(a.fields)  # refuses deep_cosmos_10 ... 26 (and any other name) before anything is read', "names = list(a.fields)", 1, "run takes locked names (it only fails later, after the folders exist)"),
    ("K13", CLI, "    names = CL.canonical_fields(a.fields)\n    manifest = parse_flux_manifest(Path(a.flux_manifest).read_text(encoding=\"utf-8\")) if a.flux_manifest else None\n    scratch = Path(a.scratch)\n    shutil.rmtree",
     "    names = list(a.fields)\n    manifest = parse_flux_manifest(Path(a.flux_manifest).read_text(encoding=\"utf-8\")) if a.flux_manifest else None\n    scratch = Path(a.scratch)\n    shutil.rmtree", 1, "check takes locked names"),
    ("K14", CLI, '    name = CL.canonical_field(job["name"])\n    cone_dir', '    name = str(job["name"])\n    cone_dir', 1, "read_field takes a locked name"),
    ("K15", CLI, 'out[CL.canonical_field(f"deep_cosmos_{m.group(1)}")] = (int(m.group(2)), m.group(3))', 'out[f"deep_cosmos_{m.group(1)}"] = (int(m.group(2)), m.group(3))', 1, "a locked field in the flux manifest is accepted"),
    ("K16", CLI, "    try:\n        CL.canonical_fields(fields.field)\n    except CL.LockedFieldError as exc:\n        stop.append(", "    try:\n        pass\n    except CL.LockedFieldError as exc:\n        stop.append(", 1, "the report reads a run that contains a locked field"),
    ("K17", CLI, "                CL.canonical_field(form)\n                n_not_refused += 1", "                n_not_refused += 0", 1, "the refusal check never counts a name that was let through"),
    # --- constants of the definition ---
    ("C01", LIB, "RULE_CATALOGS = L.OPTICAL_CATALOGS", "RULE_CATALOGS = L.OPTICAL_CATALOGS[:2]", 1, "Pan-STARRS rows are not in the rule cell"),
    ("C02", LIB, '(1.0, 2.0, "1-2")', '(1.0, 2.5, "1-2")', 1, "a separation bin edge moves"),
    ("C03", LIB, '(4.0, 6.0, "4-6")', '(4.0, 5.0, "4-6")', 1, "a separation bin edge moves"),
    ("C04", LIB, "SEED = 20261221", "SEED = 20261222", 1, "the bootstrap seed is not the recorded one"),
    ("C05", LIB, "N_BOOT = 2000", "N_BOOT = 1000", 1, "the bootstrap has 1,000 resamples"),
    ("C06", LIB, "WRONG_QUANTILES = (5, 25, 50, 75, 95)", "WRONG_QUANTILES = (10, 25, 50, 75, 90)", 1, "other quantiles of the wrong pairs"),
    ("C07", LIB, '"Gaia DR3": "Gaia"', '"Gaia DR3": "GAIA"', 1, "a catalogue label changes"),
    # --- the truth ids and the expected counterparts ---
    ("T01", LIB, 'ref = truth[truth["HSCimagAuto"] < MA.REF_MAG]', 'ref = truth[truth["HSCimagAuto"] <= MA.REF_MAG]', 1, "i = 25 is in the reference set"),
    ("T02", LIB, 'ref = truth[truth["HSCimagAuto"] < MA.REF_MAG]', "ref = truth", 1, "every truth source is in the reference set"),
    ("T03", LIB, "i, _ = ref_sky.nearest(ra[ok], dec[ok], MA.ID_RADIUS)", "i, _ = ref_sky.nearest(ra[ok], dec[ok], MA.ID_RADIUS * 2)", 1, "the identification radius is 1.2''"),
    ("T04", LIB, "i, _ = ref_sky.nearest(ra[ok], dec[ok], MA.ID_RADIUS)", "i, _ = ref_sky.nearest(ra[ok], dec[ok], MA.ID_RADIUS / 2)", 1, "the identification radius is 0.3''"),
    ("T05", LIB, "out[ok] = np.where(i >= 0, ref_ids[np.maximum(i, 0)], -1)", "out[ok] = np.where(i >= 0, ref_ids[i], -1)", 1, "a position without a source takes the LAST reference source"),
    ("T06", LIB, "out[ok] = np.where(i >= 0, ref_ids[np.maximum(i, 0)], -1)", "out[ok] = np.where(i >= 0, np.maximum(i, 0), -1)", 1, "the index in R is returned instead of the truth id"),
    ("T07", LIB, "return ref.index.to_numpy(), MA.Sky(ref.ra, ref.dec)", "return np.arange(len(ref)), MA.Sky(ref.ra, ref.dec)", 1, "the ids of R are its running numbers, not the truth ids"),
    ("T08", LIB, "dom = np.full(len(anchors), -1, dtype=int)", "dom = np.zeros(len(anchors), dtype=int)", 1, "an anchor without a counterpart has the dominant source 0"),
    ("T09", LIB, 'd = pd.DataFrame({"ra": anchors.anchor_ra.to_numpy(dtype=float)[idx], "dec": anchors.anchor_dec.to_numpy(dtype=float)[idx]})', 'd = pd.DataFrame({"ra": anchors.anchor_dec.to_numpy(dtype=float)[idx], "dec": anchors.anchor_ra.to_numpy(dtype=float)[idx]})', 1, "the anchor position is read with the coordinates swapped"),
    ("T10", LIB, 'pos = assoc.groupby("object_id", sort=False).agg(anchor_ra=("object_ra", "first"), anchor_dec=("object_dec", "first")).reset_index()', 'pos = assoc.groupby("object_id", sort=False).agg(anchor_ra=("ra", "first"), anchor_dec=("object_dec", "first")).reset_index()', 1, "the anchor RA is the first row's own RA"),
    ("T11", LIB, 'pos = assoc.groupby("object_id", sort=False).agg(anchor_ra=("object_ra", "first"), anchor_dec=("object_dec", "first")).reset_index()', 'pos = assoc.groupby("object_id", sort=False).agg(anchor_ra=("object_ra", "first"), anchor_dec=("dec", "first")).reset_index()', 1, "the anchor Dec is the first row's own Dec"),
    ("T12", LIB, "    for cat in C.ANCHORS:\n        col, fwhm = MA.LOWRES[cat]\n        idx = np.flatnonzero(cats == cat)", "    for cat in C.ANCHORS[:1]:\n        col, fwhm = MA.LOWRES[cat]\n        idx = np.flatnonzero(cats == cat)", 1, "2MASS anchors get no expected counterpart"),
    ("T13", LIB, "    s = fwhm / 2.355\n    w = np.where(ok", "    s = fwhm / 2.0\n    w = np.where(ok", 1, "the PSF width is FWHM / 2"),
    ("T14", LIB, "(sep <= MA.BLEND_REACH * fwhm)", "(sep <= 2 * MA.BLEND_REACH * fwhm)", 1, "the weight is not cut at 3 FWHM but at 6"),
    ("T15", LIB, "flux * np.exp(-0.5 * (sep / s) ** 2), 0.0)", "flux * np.exp(-1.0 * (sep / s) ** 2), 0.0)", 1, "the Gaussian has the wrong exponent"),
    ("T16", LIB, "np.isfinite(flux) & (flux > 0)", "np.isfinite(flux)", 1, "a source without a positive flux has a weight (negative fluxes count)"),
    # --- the pairs ---
    ("B01", LIB, '(assoc.association_status == "matched") & assoc.catalog.isin(PAIR_CATALOGS)', '(assoc.association_status != "matched") & assoc.catalog.isin(PAIR_CATALOGS)', 1, "unmatched rows are the pairs"),
    ("B02", LIB, "& assoc.catalog.isin(PAIR_CATALOGS)].merge(ga", "& assoc.catalog.isin(RULE_CATALOGS)].merge(ga", 1, "Gaia / SGA / Galaxy Zoo rows are not pairs"),
    ("B03", LIB, "ga = groups[groups.anchor.isin(L.ANCHOR_CATALOGS)][", "ga = groups[~groups.anchor.isin(L.ANCHOR_CATALOGS)][", 1, "the groups NOT anchored on an infrared row are used"),
    ("B04", LIB, "out=(nsep > m.threshold).fillna(False).to_numpy()", "out=(nsep >= m.threshold).fillna(False).to_numpy()", 1, "a pair exactly at the cut is out"),
    ("B05", LIB, "nsep_missing=nsep.isna().to_numpy()", "nsep_missing=nsep.notna().to_numpy()", 1, "the flag of a missing separation is inverted"),
    ("B06", LIB, "rule=m.catalog.isin(RULE_CATALOGS).to_numpy()", "rule=m.catalog.isin(PAIR_CATALOGS).to_numpy()", 1, "every pair is in the rule cell"),
    ("B07", LIB, "m = m.assign(threshold=m.anchor.map(thresholds).astype(float))", "m = m.assign(threshold=2.5)", 1, "one cut for both anchor catalogues"),
    ("B08", LIB, "    mine = pairs[pairs.rule]\n", "    mine = pairs\n", 1, "the identity check compares the descriptive rows with m_rows too"),
    ("B09", LIB, "    return int((t._merge != \"both\").sum()) + n_diff", "    return int((t._merge != \"both\").sum())", 1, "differing cells are not counted by the identity check"),
    ("B10", LIB, "    return int((t._merge != \"both\").sum()) + n_diff", "    return n_diff", 1, "rows only one table has are not counted by the identity check"),
    ("B11", LIB, '    key = ["object_id", "anchor", "threshold", "out"]', '    key = ["object_id", "anchor", "threshold"]', 1, "the identity check does not compare the cut side"),
    ("B12", LIB, '    key = ["object_id", "anchor", "threshold", "out"]', '    key = ["anchor", "threshold", "out"]', 1, "the identity check does not compare the object"),
    ("B13", LIB, '    key = ["object_id", "anchor", "threshold", "out"]', '    key = ["object_id", "threshold", "out"]', 1, "the identity check does not compare the anchor catalogue"),
    ("B14", LIB, '    key = ["object_id", "anchor", "threshold", "out"]', '    key = ["object_id", "anchor", "out"]', 1, "the identity check does not compare the threshold"),
    # --- the strata ---
    ("S01", LIB, 'is_ls = (p.catalog == "DESI Legacy Surveys DR10").to_numpy()', 'is_ls = (p.catalog == "SDSS DR18 PhotoObj").to_numpy()', 1, "the LS strata are read for SDSS rows"),
    ("S02", LIB, 'pairs.merge(ls, on="catalog_object_id", how="left")', 'pairs.merge(ls, on="catalog_object_id", how="inner")', 1, "pairs without an LS table row are lost"),
    ("S03", LIB, 'p["type_group"] = np.where(is_ls, [C.ls_type_group(x) for x in p.ls_type], C.NOT_LS)', 'p["type_group"] = np.where(is_ls, [C.ls_type_group(x) for x in p.ls_type], C.OTHER_GROUP)', 1, "a non-LS row is in the group 'other'"),
    ("S04", LIB, 'p["r_stratum"] = np.where(is_ls, [C.ls_r_stratum(x) for x in p.ls_flux_r], C.NOT_LS)', 'p["r_stratum"] = np.where(is_ls, [C.ls_r_stratum(x) for x in p.ls_type], C.NOT_LS)', 1, "the r stratum is read from the type column"),
    ("S05", LIB, 'for x in pd.to_numeric(p.match_separation_arcsec, errors="coerce")]', 'for x in pd.to_numeric(p.normalized_separation, errors="coerce")]', 1, "the separation bins are made of the normalised separation"),
    # --- the verdicts ---
    ("V01", LIB, 'lenient.append("unknown" if ti < 0 or not len(ai)', 'lenient.append("unknown" if ti <= 0 or not len(ai)', 1, "truth id 0 is 'no truth source'"),
    ("V02", LIB, 'lenient.append("unknown" if ti < 0 or not len(ai) else', 'lenient.append("unknown" if ti < 0 else', 1, "a pair whose anchor has no expected counterpart is judged"),
    ("V03", LIB, '("correct" if ti in ai else "wrong"))\n        strict.append', '("correct" if ti == di else "wrong"))\n        strict.append', 1, "the lenient verdict is the strict one"),
    ("V04", LIB, 'strict.append("unknown" if ti < 0 or di < 0 else', 'strict.append("unknown" if ti < 0 else', 1, "a pair without a dominant source is judged strictly"),
    ("V05", LIB, '("correct" if ti == di else "wrong"))\n    return lenient, strict', '("correct" if ti in ai else "wrong"))\n    return lenient, strict', 1, "the strict verdict is the lenient one"),
    ("V06", LIB, "    return lenient, strict", "    return strict, lenient", 1, "the two verdicts are returned swapped"),
    ("V07", LIB, 'strict.append("unknown" if ti < 0 or di < 0', 'strict.append("unknown" if ti < 0 or di <= 0', 1, "dominant source 0 is 'none'"),
    ("V08", LIB, 'n_acc=[len(x) for x in exp.acc]', 'n_acc=[len(x) + 1 for x in exp.acc]', 2, "the size of the acceptable set is off by one"),
    ("V09", LIB, 'p["truth_id"] = truth_ids(p.ra, p.dec, truth, ref)', 'p["truth_id"] = truth_ids(p.dec, p.ra, truth, ref)', 1, "the optical row's position is read with the coordinates swapped"),
    ("V10", LIB, '        sel = ((p.anchor == cat) & (p.truth_id >= 0)).to_numpy()', '        sel = ((p.anchor == cat) & (p.truth_id >= 1)).to_numpy()', 1, "truth id 0 gets no distances"),
    ("V11", LIB, "        has = dm >= 0\n", "        has = dm > 0\n", 1, "dominant source 0 has no distance"),
    ("V12", LIB, 'p.loc[sel, "dist_anchor_arcsec"] = C.sep_arcsec(ar, ad, tr, td)', 'p.loc[sel, "dist_anchor_arcsec"] = C.sep_arcsec(ar, ad, tr + 1.0 / 3600.0, td)', 1, "the distance to the anchor is off by 1''"),
    ("V13", LIB, "wt, wd = source_weight(truth, t, ar, ad, col, fwhm), source_weight(truth, dm, ar, ad, col, fwhm)", "wd, wt = source_weight(truth, t, ar, ad, col, fwhm), source_weight(truth, dm, ar, ad, col, fwhm)", 1, "the weight ratio is inverted"),
    ("V14", LIB, 'p.loc[sel, "w_ratio"] = np.where(wd > 0, wt / wd, np.nan)', 'p.loc[sel, "w_ratio"] = np.where(wd > 0, wt, np.nan)', 1, "the weight ratio is the weight"),
    ("V15", LIB, 'dd[has] = C.sep_arcsec(tr[has], td[has], truth.ra.to_numpy(dtype=float)[dm[has]], truth.dec.to_numpy(dtype=float)[dm[has]])', 'dd[has] = C.sep_arcsec(ar[has], ad[has], truth.ra.to_numpy(dtype=float)[dm[has]], truth.dec.to_numpy(dtype=float)[dm[has]])', 1, "the distance from the dominant source is measured from the anchor"),
    # --- the premises and the anchor table ---
    ("A01", LIB, "n_rule_nsep_missing=int(judged[judged.rule].nsep_missing.sum())", "n_rule_nsep_missing=int(judged.nsep_missing.sum())", 1, "a missing Gaia separation counts as a missing rule separation"),
    ("A02", LIB, "n_anchors_in_edge=int(anchors.in_edge.sum())", "n_anchors_in_edge=int(len(anchors))", 1, "every anchor is inside the edge rule"),
    ("A03", LIB, 'n_reference=int((truth["HSCimagAuto"] < MA.REF_MAG).sum())', 'n_reference=int((truth["HSCimagAuto"] <= MA.REF_MAG).sum())', 1, "the reference count includes i = 25"),
    ("A04", LIB, 'n = judged[judged.rule].groupby("object_id")', "n = judged.groupby(\"object_id\")", 1, "the pairs per anchor include the descriptive rows"),
    ("A05", LIB, '.fillna({"n_pairs_rule": 0, "n_out_rule": 0})', '.fillna({"n_pairs_rule": 1, "n_out_rule": 0})', 1, "an anchor without a pair has one"),
    ("A06", LIB, "    ident = rule_identity_mismatches(pairs, assoc, thresholds, groups)\n", "    ident = 0\n", 1, "the identity with m_rows is not computed"),
    # --- counting ---
    ("N01", LIB, "return pairs[pairs.rule & pairs.in_edge.astype(bool) & ~pairs.nsep_missing.astype(bool)]", "return pairs[pairs.rule & ~pairs.nsep_missing.astype(bool)]", 1, "the main scope has anchors outside the edge rule"),
    ("N02", LIB, "return pairs[pairs.rule & pairs.in_edge.astype(bool) & ~pairs.nsep_missing.astype(bool)]", "return pairs[pairs.in_edge.astype(bool) & ~pairs.nsep_missing.astype(bool)]", 1, "the main scope has the descriptive catalogues"),
    ("N03", LIB, "return pairs[pairs.rule & pairs.in_edge.astype(bool) & ~pairs.nsep_missing.astype(bool)]", "return pairs[pairs.rule & pairs.in_edge.astype(bool)]", 1, "the main scope has pairs without a separation"),
    ("N04", LIB, "return pairs[pairs.in_edge.astype(bool) & ~pairs.nsep_missing.astype(bool)]", "return pairs[~pairs.nsep_missing.astype(bool)]", 1, "the descriptive scope has anchors outside the edge rule"),
    ("N05", LIB, "return pairs[pairs.in_edge.astype(bool) & ~pairs.nsep_missing.astype(bool)]", "return pairs[pairs.in_edge.astype(bool)]", 1, "the descriptive scope has pairs without a separation"),
    ("N06", LIB, 'p = pairs.assign(side=np.where(pairs.out.astype(bool), "out", "in"))', 'p = pairs.assign(side=np.where(pairs.out.astype(bool), "in", "out"))', 1, "the cut sides are swapped"),
    ("N07", LIB, "sub = p if scope == \"all\" else p[p.anchor == scope]\n        t = tally(sub, [\"field\"])", "sub = p if scope == \"all\" else p[p.anchor != scope]\n        t = tally(sub, [\"field\"])", 1, "an anchor scope counts the other catalogue"),
    ("N08", LIB, "            a = anchors[anchors.in_edge.astype(bool)]\n", "            a = anchors\n", 1, "the anchor counts include the anchors outside the edge rule"),
    ("N09", LIB, "    n = correct + wrong\n    return float(correct) / float(n) if n > 0 else float(\"nan\")", "    n = correct + wrong + 1\n    return float(correct) / float(n) if n > 0 else float(\"nan\")", 1, "p has a pseudo-count in the denominator"),
    ("N10", LIB, "def wilson(k: float, n: float, z: float = 1.96)", "def wilson(k: float, n: float, z: float = 1.645)", 1, "a 90 % interval"),
    ("N11", LIB, "    if n <= 0:\n        return float(\"nan\"), float(\"nan\")", "    if n < 0:\n        return float(\"nan\"), float(\"nan\")", 1, "n = 0 divides by zero"),
    ("N12", LIB, "return max(0.0, centre - half), min(1.0, centre + half)", "return centre - half, centre + half", 1, "the Wilson interval is not clipped to [0, 1]"),
    ("N13", LIB, "half = z * math.sqrt(p * (1.0 - p) / n + z * z / (4.0 * n * n)) / den", "half = z * math.sqrt(p * (1.0 - p) / n) / den", 1, "the Wald half width with the Wilson centre"),
    ("N14", LIB, "ok = s_den > 0\n", "ok = s_den >= 0\n", 1, "a resample without a denominator has a ratio"),
    ("N15", LIB, "lo_q, hi_q = (100.0 - level) / 2.0, 100.0 - (100.0 - level) / 2.0", "lo_q, hi_q = 100.0 - level, level", 1, "a one-sided 95 % interval"),
    ("N16", LIB, "n_boot: int = N_BOOT, seed: int = SEED, level: float = 95.0) -> dict:", "n_boot: int = N_BOOT, seed: int = SEED, level: float = 90.0) -> dict:", 1, "a 90 % bootstrap interval"),
    ("N17", LIB, "w = np.random.default_rng(seed).multinomial(n, np.full(n, 1.0 / n), size=n_boot).astype(float)", "w = np.random.default_rng(seed + 1).multinomial(n, np.full(n, 1.0 / n), size=n_boot).astype(float)", 1, "the seed is not the one given"),
    ("N18", LIB, "    fc = fc[fc.field.isin(fields)].sort_values(\"field\")", "    fc = fc.sort_values(\"field\")", 1, "the pooled summary pools every field of the table, not the ones asked for"),
    ("N19", LIB, "k, n = int(cor.sum()), int(cor.sum() + wro.sum())", "k, n = int(cor.sum()), int(cor.sum() + wro.sum() + unk.sum())", 1, "unknown pairs are in the denominator of p"),
    ("N20", LIB, "wide_lo=float(np.fmin(lo_w, b[\"lo\"]))", "wide_lo=float(np.fmax(lo_w, b[\"lo\"]))", 1, "the 'wider' interval takes the higher lower end"),
    ("N21", LIB, "wide_hi=float(np.fmax(hi_w, b[\"hi\"]))", "wide_hi=float(np.fmin(hi_w, b[\"hi\"]))", 1, "the 'wider' interval takes the lower upper end"),
    ("N22", LIB, "b = field_bootstrap(cor, cor + wro, n_boot, seed)", "b = field_bootstrap(cor, cor + wro + unk, n_boot, seed)", 1, "the bootstrap ratio has the unknown pairs in the denominator"),
    ("N23", LIB, "unknown_share=float(unk.sum()) / float(c.n_pairs.sum()) if c.n_pairs.sum() else float(\"nan\")", "unknown_share=float(unk.sum()) / float(cor.sum() + wro.sum()) if (cor.sum() + wro.sum()) else float(\"nan\")", 1, "the unknown share is relative to the known pairs"),
    ("N24", LIB, '                cor, wro, unk = c[f"n_correct_{kind}"].to_numpy(), c[f"n_wrong_{kind}"].to_numpy(), c[f"n_unknown_{kind}"].to_numpy()', '                cor, wro, unk = c["n_correct_lenient"].to_numpy(), c["n_wrong_lenient"].to_numpy(), c["n_unknown_lenient"].to_numpy()', 1, "the strict rows carry the lenient counts"),
    ("N25", LIB, "    p = descriptive_scope(pairs) if descriptive else main_scope(pairs)", "    p = main_scope(pairs) if descriptive else descriptive_scope(pairs)", 1, "the strata scopes are swapped"),
    ("N26", LIB, 'row["in_rule_scope"] = bool(r[by] in {SHORT[c] for c in RULE_CATALOGS})', 'row["in_rule_scope"] = True', 1, "every catalogue is marked as in the rule scope"),
    ("N27", LIB, '                w = d[d[f"verdict_{kind}"] == "wrong"]', '                w = d[d[f"verdict_{kind}"] == "correct"]', 1, "the content of the correct pairs is described as the wrong ones"),
    ("N28", LIB, '        for side, d in (("in", sub[~sub.out.astype(bool)]), ("out", sub[sub.out.astype(bool)])):', '        for side, d in (("out", sub[~sub.out.astype(bool)]), ("in", sub[sub.out.astype(bool)])):', 1, "the sides of the wrong-pair table are swapped"),
    ("N29", LIB, "    o = summary[summary.side == \"out\"]", "    o = summary[summary.side == \"in\"]", 1, "the value of cutting is read from the in-cut pairs"),
    ("N30", LIB, "correct_pairs_lost=o.n_correct.to_numpy(),\n                             wrong_pairs_removed=o.n_wrong.to_numpy()", "correct_pairs_lost=o.n_wrong.to_numpy(),\n                             wrong_pairs_removed=o.n_correct.to_numpy()", 1, "lost and removed are swapped"),
    ("N31", LIB, 'real = earlier_counts[(earlier_counts.run == "real") & (earlier_counts.scope == "all")]', 'real = earlier_counts[(earlier_counts.run != "real") & (earlier_counts.scope == "all")]', 1, "the shifted runs of the first measurement are copied as the real one"),
    ("N32", LIB, 'real = earlier_counts[(earlier_counts.run == "real") & (earlier_counts.scope == "all")]', 'real = earlier_counts[(earlier_counts.run == "real")]', 1, "restricted scopes of the first measurement are copied too"),
    ("N33", LIB, 'q = earlier_quantiles[(earlier_quantiles.arm == r.arm) & (earlier_quantiles.scope == "all") & (earlier_quantiles.rows == "real (M_out)")]', 'q = earlier_quantiles[(earlier_quantiles.scope == "all") & (earlier_quantiles.rows == "real (M_out)")]', 1, "the quantiles of the other arm are copied"),
    ("N34", LIB, 'q = earlier_quantiles[(earlier_quantiles.arm == r.arm) & (earlier_quantiles.scope == "all") & (earlier_quantiles.rows == "real (M_out)")]', 'q = earlier_quantiles[(earlier_quantiles.arm == r.arm) & (earlier_quantiles.scope == "all")]', 1, "the shifted quantiles are copied as the real ones"),
    ("N35", LIB, "out_share=float(len(o)) / float(len(sub)) if len(sub) else float(\"nan\")", "out_share=float(len(o)) / float(len(o) + len(sub)) if len(sub) else float(\"nan\")", 1, "the out share has the out pairs twice in the denominator"),
    # --- inputs of the tool ---
    ("I01", CLI, 'FLUX_COLUMNS = ("ra", "dec", "HSCimagAuto", "FIRACCH1", "FUVISTAKs")', 'FLUX_COLUMNS = ("ra", "dec", "HSCimagAuto", "FIRACCH1")', 1, "the Ks flux column is not required"),
    ("I02", CLI, 'FLUX_COLUMNS = ("ra", "dec", "HSCimagAuto", "FIRACCH1", "FUVISTAKs")', 'FLUX_COLUMNS = ("ra", "dec", "FIRACCH1", "FUVISTAKs")', 1, "the HSC i column is not required"),
    ("I03", CLI, "sha256=([0-9a-f]{64})", "sha256=([0-9a-f]{40})", 1, "the manifest hash has 40 characters"),
    ("I04", CLI, '    return bool(facts["n_rows"] == rows and facts["sha256"] == sha)', '    return bool(facts["n_rows"] == rows or facts["sha256"] == sha)', 1, "the flux file passes the manifest when ONE of rows and hash agrees"),
    ("I05", CLI, "    if manifest is None:\n        return True", "    if manifest is None:\n        return False", 1, "no manifest means the flux file does not match"),
    ("I06", CLI, "    if field not in manifest:\n        raise", "    if False:\n        raise", 1, "a field missing from the manifest is not stopped"),
    ("I07", CLI, 'abs(float(sj["ra"]) - ra0) > 1e-6', 'abs(float(sj["ra"]) - ra0) > 1.0', 1, "another RA in search.json is accepted"),
    ("I08", CLI, 'abs(float(sj["dec"]) - dec0) > 1e-6', 'abs(float(sj["dec"]) - dec0) > 1.0', 1, "another Dec in search.json is accepted"),
    ("I09", CLI, 'abs(float(sj["radius_arcmin"]) - rad) > 1e-9', 'abs(float(sj["radius_arcmin"]) - rad) > 1.0', 1, "another radius in search.json is accepted"),
    ("I10", CLI, '    if flux.name != f"{name}.csv.gz":', "    if False:", 1, "a flux file of another name is read"),
    ("I11", CLI, "    if not flux.exists():", "    if False:", 1, "a missing flux file is not a RunStopped"),
    ("I12", CLI, "    if not ok:\n        raise M.RunStopped(", "    if False:\n        raise M.RunStopped(", 1, "a flux file that differs from its manifest is read"),
    ("I13", CLI, "    truth = MA.load_truth(flux, centre=(ra0, dec0))", "    truth = MA.load_truth(flux)", 1, "the truth table has no distance from the field centre"),
    ("I14", CLI, 'flux_manifest_ok=True, seconds_stage1=seconds', 'flux_manifest_ok=False, seconds_stage1=seconds', 1, "the field record says the manifest did not match"),
    ("I15", CLI, '    caps = M.read_cap_lines(cap)\n    shutil.rmtree(scratch, ignore_errors=True)\n    row = dict(', '    caps = M.read_cap_lines(cap)\n    row = dict(', 1, "the work folder of a field is left on the disk"),
    # --- the run ---
    ("R01", CLI, 'results.sort(key=lambda r: r["field"]["field"])', "pass", 1, "the fields are written in the order they finished"),
    ("R02", CLI, 'return 0 if proof["sent_total"] == 0 and proof["n_cap_records"] == proof["n_fields_expected"] else 1', 'return 0 if proof["sent_total"] == 0 or proof["n_cap_records"] == proof["n_fields_expected"] else 1', 1, "a sent request OR a missing record is not an error"),
    ("R03", CLI, 'return 0 if proof["sent_total"] == 0 and proof["n_cap_records"] == proof["n_fields_expected"] else 1', 'return 0 if proof["n_cap_records"] == proof["n_fields_expected"] else 1', 1, "sent requests are not an error"),
    ("R04", CLI, 'return 0 if proof["sent_total"] == 0 and proof["n_cap_records"] == proof["n_fields_expected"] else 1', 'return 0 if proof["sent_total"] == 0 else 1', 1, "a missing request record is not an error"),
    ("R05", CLI, 'env={"V2_HTTP_CAP": "1", "PYTHONHASHSEED": "0"}, replace_env=True, content=True, extra=extra)', 'env={"V2_HTTP_CAP": "0", "PYTHONHASHSEED": "0"}, replace_env=True, content=True, extra=extra)', 1, "the record says the request cap was off"),
    ("R06", CLI, 'replace_env=True, content=True, extra=extra)', "replace_env=True, content=False, extra=extra)", 1, "the input folders are hashed by listing only"),
    ("R07", CLI, "for f in (*TOOL_FILES, *FOREIGN_FILES)}", "for f in (*TOOL_FILES,)}", 1, "the hashes of the N1 code the tool imports are not recorded"),
    ("R08", CLI, "    M.require_isolated_network()\n    t0 = RI.start()\n    names = CL.canonical_fields(a.fields)  # refuses", "    t0 = RI.start()\n    names = CL.canonical_fields(a.fields)  # refuses", 1, "run starts with a network interface"),
    ("R09", CLI, "extra = dict(tool_sha256=", "extra = dict(unused=", 1, "the hashes of the tool files are not recorded"),
    ("R10", CLI, 'flux_artifacts=(Path(a.artifact_manifest).read_text(encoding="utf-8").splitlines() if a.artifact_manifest else [])', "flux_artifacts=[]", 1, "the workflow artifact ids of the flux tables are not recorded"),
    ("R11", CLI, "if a.jobs <= 1:", "if a.jobs < 1:", 1, "one job runs in a process pool (no change in the output)"),
    # --- the stop conditions of the report ---
    ("O01", CLI, 'if proof.get("sent_total") != 0:', "if False:", 1, "sent requests do not stop the report"),
    ("O02", CLI, 'if proof.get("n_cap_records") != len(fields) or proof.get("n_cap_records") != proof.get("n_fields_expected"):', 'if proof.get("n_cap_records") != len(fields) and proof.get("n_cap_records") != proof.get("n_fields_expected"):', 1, "a run with fewer records than fields stops only when both counts are wrong"),
    ("O03", CLI, 'if proof.get("n_cap_records") != len(fields) or proof.get("n_cap_records") != proof.get("n_fields_expected"):', 'if proof.get("n_cap_records") != proof.get("n_fields_expected"):', 1, "the number of fields in the table is not compared with the number of records"),
    ("O04", CLI, 'if proof.get("any_stopped"):', "if False:", 1, "a stage-1 run stopped by the cap does not stop the report"),
    ("O05", CLI, 'if proof.get("cap_values") != [1]:', "if False:", 1, "another request cap does not stop the report"),
    ("O06", CLI, 'PREMISE_COLS = ("n_anchor_rows_not_one", "n_anchor_not_at_position", "n_rule_identity_mismatch", "n_rule_nsep_missing")', 'PREMISE_COLS = ("n_anchor_rows_not_one", "n_anchor_not_at_position", "n_rule_identity_mismatch")', 1, "a missing rule separation does not stop the report"),
    ("O07", CLI, 'PREMISE_COLS = ("n_anchor_rows_not_one", "n_anchor_not_at_position", "n_rule_identity_mismatch", "n_rule_nsep_missing")', 'PREMISE_COLS = ("n_anchor_rows_not_one", "n_anchor_not_at_position", "n_rule_nsep_missing")', 1, "a pair table that is not m_rows does not stop the report"),
    ("O08", CLI, "        if r.n_anchors_in_edge <= 0:", "        if r.n_anchors_in_edge < 0:", 1, "a field without any anchor inside the edge does not stop the report"),
    ("O09", CLI, "        if r.n_reference <= 0:", "        if r.n_reference < 0:", 1, "an empty reference set does not stop the report"),
    ("O10", CLI, "        if not bool(r.flux_manifest_ok):", "        if False:", 1, "a flux file that does not match its manifest does not stop the report"),
    ("O11", CLI, "bad = fields[fields[c] != 0]", "bad = fields[fields[c] > 0]", 1, "a negative premise count does not stop (no change for counts)"),
    ("O12", CLI, '    if stop:\n        (rep / "STOP.json")', '    if False:\n        (rep / "STOP.json")', 1, "a stopped report goes on"),
    ("O13", CLI, "        print(\"STOP:\", *stop, sep=\"\\n  \", flush=True)\n        return 2", "        print(\"STOP:\", *stop, sep=\"\\n  \", flush=True)\n        return 1", 1, "a stopped report has the exit status of a failed run"),
    ("O14", CLI, '    if (rep / "STOP.json").exists():\n        (rep / "STOP.json").unlink()\n', "", 1, "an old stop file stays beside the tables of a clean run"),
    ("O15", CLI, 'sens = [f for f in CL.SENSITIVITY_FIELDS if f in fields]', "sens = list(fields)", 1, "the sensitivity subset is every field"),
    ("O16", CLI, '"fields 1-9" if len(fields) == 9 else f"{len(fields)} fields"', '"fields 1-9" if len(fields) == 3 else f"{len(fields)} fields"', 1, "the nine-field run is not labelled as such"),
    ("O17", CLI, 'strata_opt_catalog=CL.strata_table(pairs, "opt_catalog", descriptive=True)', 'strata_opt_catalog=CL.strata_table(pairs, "opt_catalog", descriptive=False)', 1, "the catalogue strata have no Gaia / SGA / Galaxy Zoo"),
    ("O18", CLI, 't["wrong_content_5fields"] = CL.wrong_content(pairs, sens)', 't["wrong_content_5fields"] = CL.wrong_content(pairs)', 1, "the five-field wrong-pair table uses every field"),
    ("O19", CLI, 't["n1_contrast_5fields"] = CL.n1_contrast(pairs, None, None, sens)', 't["n1_contrast_5fields"] = CL.n1_contrast(pairs, None, None)', 1, "the five-field contrast table uses every field"),
    ("O20", CLI, '(rep / "report_header.txt").write_text((out / "selection_header.txt").read_text(encoding="utf-8") + f"field bootstrap {a.n_boot} resamples, seed {CL.SEED}; Wilson 95 %; no reading rule applied\\n" + NOTE, encoding="utf-8")', '(rep / "report_header.txt").write_text((out / "selection_header.txt").read_text(encoding="utf-8") + NOTE, encoding="utf-8")', 1, "the report header does not say that no reading rule was applied"),
    # --- the checks before any value ---
    ("D01", CLI, 'return bool(rows) and all(r["ok"] for r in rows) and proof["sent_total"] == 0', 'return all(r["ok"] for r in rows) and proof["sent_total"] == 0', 1, "nothing checked is a pass"),
    ("D02", CLI, 'proof["n_cap_records"] == 2 * len(rows)', 'proof["n_cap_records"] == len(rows)', 1, "the check expects one stage-1 run per field (it makes two)"),
    ("D03", CLI, "and not any(refusals.values())", "", 1, "a locked name let through does not fail the check"),
    ("D04", CLI, 'and proof["sent_total"] == 0 and not proof["any_stopped"]', 'and not proof["any_stopped"]', 1, "a sent request does not fail the check"),
    ("D05", CLI, "n_pair_table_differs_twice=int(not pa.equals(pb))", "n_pair_table_differs_twice=int(pa.equals(pb))", 1, "the determinism of the pair table is checked the wrong way round"),
    ("D06", CLI, "n_anchor_table_differs_twice=int(not aa.equals(ab))", "n_anchor_table_differs_twice=0", 1, "the determinism of the anchor table is not checked"),
    ("D07", CLI, "n_tally_not_pairs=int(int(tt.n_pairs.sum() if len(tt) else 0) != n_pairs_in_scope)", "n_tally_not_pairs=0", 1, "the tally is not compared with the number of pairs"),
    ("D08", CLI, 'r["ok"] = bool(r["n_anchors"] > 0 and r["n_rule_pairs_in_scope"] > 0 and', 'r["ok"] = bool(r["n_anchors"] > 0 and', 1, "a field without a rule pair passes the check"),
    ("D09", CLI, 'unknown_differs = int(((ln == "unknown") != (st == "unknown")).sum())', "unknown_differs = 0", 1, "the two verdicts may disagree on 'unknown' without notice"),
    ("D10", CLI, 'strict_not_lenient = int(((st == "correct") & (ln != "correct")).sum())', "strict_not_lenient = 0", 1, "a strict-correct pair that is not lenient-correct passes"),
    ("D11", CLI, "bad_values = int((~ln.isin(CL.VERDICTS)).sum() + (~st.isin(CL.VERDICTS)).sum())", "bad_values = int((~ln.isin(CL.VERDICTS)).sum())", 1, "a strict verdict outside the three words passes"),
    ("D12", CLI, '    t["HSCimagAuto"] = 20.0\n', '    t["HSCimagAuto"] = 26.0\n', 1, "the synthetic truth is not in the reference set"),
    ("D13", CLI, '    t["FIRACCH1"] = 1.0\n', '    t["FIRACCH1"] = 0.0\n', 1, "the synthetic truth has no IRAC flux"),
    ("D14", CLI, '    t["FUVISTAKs"] = 1.0\n', '    t["FUVISTAKs"] = 0.0\n', 1, "the synthetic truth has no Ks flux"),
    ("D15", CLI, "    CM.run_stage1(V2, f[\"raw_dir\"], w / \"S1b\", cap)\n", "    CM.run_stage1(V2, f[\"raw_dir\"], w / \"S1\", cap)\n", 1, "the second stage-1 run overwrites the first (determinism cannot be seen)"),
]

# Survivors that are equivalent changes (no count, table, exit status or record can differ), with the reason.  A survivor NOT listed here fails the check.
EQUIVALENT = {
    "T05": "``np.where(i >= 0, ref_ids[...], -1)`` takes the -1 branch wherever ``i < 0``, so the value ``ref_ids[-1]`` that the mutant reads there is never used; both forms raise IndexError on an empty ``ref_ids`` "
           "(and that case is cut off by ``len(ref_ids)`` before this line).  No count, table or exit status can differ.",
}


def make_tree(dest: Path) -> None:
    """``mutation_check.make_tree`` plus ``benchmark/association_truth`` (the 2.60.9 module the tool imports)."""
    MC.make_tree(dest)
    src = HERE.parent / "association_truth"
    shutil.copytree(src, dest / "benchmark" / "association_truth", ignore=shutil.ignore_patterns("__pycache__", "results*", "*.gz"))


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
    before = {f: MC.sha(HERE / f) for f in TOOL_FILES + ["mutation_check_cosmos.py"]}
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
    after = {f: MC.sha(HERE / f) for f in TOOL_FILES + ["mutation_check_cosmos.py"]}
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
        RI.write(a.out, inputs=[HERE / f for f in TOOL_FILES + ["mutation_check_cosmos.py"]] + [HERE.parent.parent / TEST], t0=t0,
                 note=f"mutation check of the N1 COSMOS truth-pairs tool: {len(results)} mutants, killed {n_k}, equivalent {n_e}, survived {n_s}, not applied {n_n}",
                 env={}, replace_env=True)  # the copy's tests run without V2_* variables (run_tests)
    return 0 if (n_s == 0 and n_n == 0) else 1


if __name__ == "__main__":
    raise SystemExit(main())
