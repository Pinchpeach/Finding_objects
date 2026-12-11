#!/usr/bin/env python3
"""C13 (AllWISE upper limits as missing values): the counts that the lock fixes BEFORE any label is read -- offline, no request, no label, no arm output.

    python c13_count_upper_limits.py --truth sdss_sky/truth.csv --manifest sdss_sky/manifest.csv --catalog-root sdss_sky/catalog_features --out DIR

``DEFINITION_C13_UPPER_LIMITS_2026-12-10.md`` section 5.  It builds the benchmark path's input table twice -- from the stored tables (arm D) and from the same tables with the U bands of W1 and W2 turned
into missing (arm U; the same function as ``c13_make_upper_limit_table.py``) -- runs stage 3 (``03_extract_features.py``, a feature table, not a label) on both, and counts, per scope and truth class, the
objects whose INPUT of each consumer of section 1.3 differs between D and U.  The consumers are read with the pipeline's own functions on the two tables (``coarse_gbm.features``,
``sparse_priors.wise_only_galaxy``, ``qso_options.wise_vega / quaia_fail / xray_star_side``), not re-implemented; the colours are read from the stage-3 output.  Besides the named consumers it lists EVERY
stage-3 column that differs between the two tables, so that a consumer that the definition has not named shows up here.

Outputs (``--out``):

    u_counts.csv             scope x truth class: n, objects with an AllWISE row, U in W1, U in W2, U in either, U in both            (section 5, first table)
    consumer_counts.csv      scope x truth class x consumer: objects whose input differs between D and U                            (section 5, second table; consumers a, a2, b, c, e, f, g and the check d)
    u_colour_split.csv       scope x truth class x U group (W1 only / W2 only / both) x D colour (>= 0.8 / < 0.8 / none): objects  (section 5, "U and colour >= 0.8")
    stage3_differing_columns.csv   every stage-3 column that differs between D and U and the number of objects (train)
    c13_counts.json          the stored-table facts (U letters, e_mag empty, S/N at 2.0), the consistency checks and the facts that explain a zero (no position columns, no X-ray columns, ...)
    run_info.json

Scopes: ``all`` (the 5,848 train objects), ``highb`` (|b| >= 20), ``g_none_highb`` (the main cell: no Gaia G, |b| >= 20), ``P`` (main-cell quasars with the nearest LS row of type PSF; the C10 population).

What it does NOT do: it opens no label table and no output of an arm (it has no argument for one), runs no stage 4 or 5, applies no model, and sends no request."""

from __future__ import annotations

import argparse
import importlib.util
import io
import json
import sys
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
BENCH = HERE.parents[1]
V2 = BENCH.parent
PRE = V2 / "Preprocess"
sys.path.insert(0, str(BENCH))
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parent / "c10_forced_wise"))
sys.path.insert(0, str(HERE))
import c10_counts_before_values as C10  # noqa: E402  (the LS type label of the C10 population P)
import c13_make_upper_limit_table as T  # noqa: E402  (arm U's table: one function for the table and for the counts)
import our_side_experiments as O  # noqa: E402
import run_info as RI  # noqa: E402

CLASSES = O.CLASSES
SCOPES = ("all", "highb", "g_none_highb", "P")
SCOPE_CLASSES = {"all": CLASSES, "highb": CLASSES, "g_none_highb": CLASSES, "P": ("QSO",)}  # P is the quasars of the main cell with LS type PSF
COLOUR_THRESHOLD = 0.8  # WISE-AGN-001: W1 - W2 >= 0.8 (04_build_evidence.py; Stern et al. 2012); no new threshold is chosen here
AGN_SNR_RULES = (("WISE-AGN-001", 10.0, ">=", 10.0, ">="), ("WISE-AGN-R90-001", 3.0, ">=", 5.0, ">"))  # (rule, S/N W1 minimum, its operator, S/N W2 minimum, its operator): 04_build_evidence.py
XRAY_COLUMNS = ("chandra_csc_2_0__Fluxb", "xmm_4xmm_dr13__Flux8", "erosita_erass1__MLFlux1", "erosita_erass1__EXTLike")  # read by qso_options.xray_star_side (c6)
POSITION_COLUMNS = ("ra", "dec")  # read by sparse_priors.wise_only_galaxy (|b| >= 20); the benchmark path drops them
ALLWISE_WIDE_COLUMNS = {f"{p}{c}" for p in ("", "allwise__") for c in ("W1mag", "e_W1mag", "W2mag", "e_W2mag")}  # the only columns of the benchmark-path table that arm U may change
RULES_NAME = "classification_rules.csv"


def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ---- pure functions on two aligned tables ------------------------------------------------------------------------------------------------------------------------------------------
def nan_differ(a: pd.Series, b: pd.Series) -> pd.Series:
    """True where the two values differ; a value that is missing on both sides is the same.  Numbers compare as numbers, anything else as text."""
    na, nb = a.isna(), b.isna()
    if pd.api.types.is_numeric_dtype(a) and pd.api.types.is_numeric_dtype(b):
        same = (a == b) | (na & nb)
    else:
        same = (a.astype(str) == b.astype(str)) | (na & nb)
    return ~same


def differing_columns(d: pd.DataFrame, u: pd.DataFrame) -> dict[str, pd.Series]:
    """The columns that both tables hold and whose values differ in at least one row, each with its row mask.  The tables must have the same rows in the same order."""
    if len(d) != len(u) or not d["benchmark_id"].astype(str).equals(u["benchmark_id"].astype(str)):
        raise ValueError("the D and U tables do not have the same rows in the same order")
    out = {}
    for c in d.columns:
        if c in u.columns:
            m = nan_differ(d[c], u[c])
            if m.any():
                out[c] = m
    return out


def band_is_upper(qph: pd.Series, band: str) -> pd.Series:
    """The band's letter of ``qph`` is U (a missing ``qph`` is not an upper limit)."""
    q = qph.astype(str).where(qph.notna(), "")
    return q.str[T.BANDS[band]] == T.UPPER


def agn_snr_condition(snr1: pd.Series, snr2: pd.Series) -> dict[str, pd.Series]:
    """The S/N conditions of the two WISE AGN rules (consumer d); the colour and magnitude conditions are not part of this pre-check."""
    s1, s2 = pd.to_numeric(snr1, errors="coerce"), pd.to_numeric(snr2, errors="coerce")
    ok = {}
    for rule, m1, op1, m2, op2 in AGN_SNR_RULES:
        ok[rule] = ((s1 >= m1) if op1 == ">=" else (s1 > m1)) & ((s2 >= m2) if op2 == ">=" else (s2 > m2))
    return ok


def consumer_changes(fd: pd.DataFrame, fu: pd.DataFrame, gbm, sparse, qso_opt) -> tuple[dict[str, pd.Series], dict]:
    """Per consumer of section 1.3: the objects whose input differs between D and U (a boolean per row), and the facts behind them.

    ``fd`` / ``fu`` are the stage-3 tables of the two arms; ``gbm`` / ``sparse`` / ``qso_opt`` the pipeline modules (``coarse_gbm``, ``sparse_priors``, ``qso_options``)."""
    diff = differing_columns(fd, fu)
    never = pd.Series(False, index=fd.index)
    out = {
        "a_wise_w1_w2_colour": diff.get("wise_w1_w2_color", never),
        "a2_wise_w1_w2_colour_err": diff.get("wise_w1_w2_color_err", never),
        "b_wise_w2_w3_colour": diff.get("wise_w2_w3_color", never),
        "e_catalog_confidence_allwise": diff.get("catalog_confidence_allwise", never),
    }
    gd, gu = gbm.features(fd), gbm.features(fu)
    gdiff = {c: nan_differ(gd[c], gu[c]) for c in gd.columns}
    gdiff = {c: m for c, m in gdiff.items() if m.any()}
    out["c_gbm_w2_raw"] = gdiff.get("w2", never)
    out["gbm_any_input"] = pd.concat(list(gdiff.values()), axis=1).any(axis=1) if gdiff else never
    wd, wu = sparse.wise_only_galaxy(fd), sparse.wise_only_galaxy(fu)
    out["f_wise_only_galaxy_output"] = pd.Series(np.asarray(wd) != np.asarray(wu), index=fd.index)
    u2 = band_is_upper(fd["allwise__qph"], "W2") if "allwise__qph" in fd else never
    cats = sparse._catalogs(fd)
    only_ir = cats.str.contains("AllWISE", regex=False)
    for opt in sparse.OPTICAL:
        only_ir &= ~cats.str.contains(opt, regex=False)
    out["f_u_w2_and_only_ir_by_tag"] = pd.Series(u2.to_numpy() & only_ir.to_numpy(), index=fd.index)
    vd, vu = qso_opt.wise_vega(fd), qso_opt.wise_vega(fu)
    ch1, ch2 = nan_differ(pd.Series(vd[0]), pd.Series(vu[0])).to_numpy(), nan_differ(pd.Series(vd[1]), pd.Series(vu[1])).to_numpy()
    out["g_wise_vega"] = pd.Series(ch1 | ch2, index=fd.index)
    # what the changed band becomes in U: a Legacy Surveys forced-photometry value ("replaced"; the fallback of ``wise_vega``) or missing (no usable LS value)
    fin1, fin2 = np.isfinite(np.asarray(vu[0], float)), np.isfinite(np.asarray(vu[1], float))
    for name, changed, finite in (("w1", ch1, fin1), ("w2", ch2, fin2)):
        out[f"g_wise_vega_{name}_replaced_by_ls"] = pd.Series(changed & finite, index=fd.index)
        out[f"g_wise_vega_{name}_becomes_missing"] = pd.Series(changed & ~finite, index=fd.index)
    out["g_quaia_fail_c4_off"] = pd.Series(np.asarray(qso_opt.quaia_fail(fd)) != np.asarray(qso_opt.quaia_fail(fu)), index=fd.index)
    out["g_xray_star_side_c6"] = pd.Series(np.asarray(qso_opt.xray_star_side(fd)) != np.asarray(qso_opt.xray_star_side(fu)), index=fd.index)
    u1 = band_is_upper(fd["allwise__qph"], "W1") if "allwise__qph" in fd else never
    uany = u1 | u2
    snr = agn_snr_condition(fd.get("allwise__snr1", pd.Series(np.nan, index=fd.index)), fd.get("allwise__snr2", pd.Series(np.nan, index=fd.index)))
    for rule, ok in snr.items():
        out[f"d_{rule}_snr_condition_met_on_a_u_row"] = ok & uany
    out["any_stage3_column"] = pd.concat(list(diff.values()), axis=1).any(axis=1) if diff else never
    facts = dict(
        stage3_differing_columns={c: int(m.sum()) for c, m in sorted(diff.items())},
        gbm_input_columns_differing={c: int(m.sum()) for c, m in sorted(gdiff.items())},
        wide_has_position_columns=[c for c in POSITION_COLUMNS if c in fd.columns],
        table_has_xray_columns=[c for c in XRAY_COLUMNS if c in fd.columns],
    )
    return {k: v.astype(bool) for k, v in out.items()}, facts


def scope_masks(frame: pd.DataFrame) -> dict[str, pd.Series]:
    """The four scopes over the train objects.  ``P`` = the quasars of the main cell whose nearest LS row is of type PSF (the C10 population, ``ls_type_nearest``)."""
    main = O.scope_mask(frame, "g_none_highb")
    return {"all": O.scope_mask(frame, "all"), "highb": O.scope_mask(frame, "highb"), "g_none_highb": main, "P": main & (frame["truth_class"] == "QSO") & (frame["ls_type_nearest"] == "PSF")}


def count_rows(frame: pd.DataFrame, vectors: dict[str, pd.Series]) -> pd.DataFrame:
    """Per scope, truth class and quantity: the number of objects with the quantity true (``n_objects`` = all of them).  ``vectors`` are aligned to ``frame`` row by row."""
    masks = scope_masks(frame)
    rows = []
    for scope in SCOPES:
        for cls in SCOPE_CLASSES[scope]:
            m = masks[scope] & (frame["truth_class"] == cls)
            rows.append(dict(scope=scope, truth_class=cls, quantity="n_objects", n=int(m.sum())))
            for name, v in vectors.items():
                rows.append(dict(scope=scope, truth_class=cls, quantity=name, n=int((m & v).sum())))
    return pd.DataFrame(rows)


def u_count_table(frame: pd.DataFrame, has_row: pd.Series, u1: pd.Series, u2: pd.Series) -> pd.DataFrame:
    """Section 5, first table: per scope and truth class the objects, those with an AllWISE row and those with U in W1 / W2 / either / both."""
    vec = {"n_allwise_row": has_row, "n_u_w1": u1, "n_u_w2": u2, "n_u_either": u1 | u2, "n_u_both": u1 & u2}
    t = count_rows(frame, vec).pivot_table(index=["scope", "truth_class"], columns="quantity", values="n", aggfunc="sum").reset_index()
    order = {s: i for i, s in enumerate(SCOPES)}
    t = t.assign(_s=t["scope"].map(order), _c=t["truth_class"].map({c: i for i, c in enumerate(CLASSES)})).sort_values(["_s", "_c"]).drop(columns=["_s", "_c"])
    t.columns.name = None
    return t[["scope", "truth_class", "n_objects", *vec]].reset_index(drop=True)


def colour_split(frame: pd.DataFrame, u1: pd.Series, u2: pd.Series, colour: pd.Series) -> pd.DataFrame:
    """Per scope, truth class and U group (W1 only / W2 only / both) the objects with the D colour W1 - W2 >= 0.8 / < 0.8 / no colour (the stage-3 value that the colour consumer reads)."""
    c = pd.to_numeric(colour, errors="coerce")
    bins = {"colour_ge_0.8": c >= COLOUR_THRESHOLD, "colour_lt_0.8": c < COLOUR_THRESHOLD, "colour_none": c.isna()}
    groups = {"w1_only": u1 & ~u2, "w2_only": u2 & ~u1, "both": u1 & u2}
    masks = scope_masks(frame)
    rows = []
    for scope in SCOPES:
        for cls in SCOPE_CLASSES[scope]:
            m = masks[scope] & (frame["truth_class"] == cls)
            for g, gm in groups.items():
                for b, bm in bins.items():
                    rows.append(dict(scope=scope, truth_class=cls, u_group=g, colour_bin=b, n=int((m & gm & bm).sum())))
    return pd.DataFrame(rows)


def stored_table_facts(text: pd.DataFrame) -> dict:
    """The facts about the stored AllWISE table (all its rows, as text) that section 1.2 of the definition relies on."""
    masks = T.upper_masks(text)
    snr = {b: pd.to_numeric(text[f"snr{b[1]}"], errors="coerce") for b in T.BANDS}
    out = dict(n_rows=int(len(text)), n_ids=int(text["benchmark_id"].nunique()))
    for b, m in masks.items():
        e = text.loc[m, f"e_{b}mag"]
        s = snr[b]
        out[b] = dict(
            n_upper=int(m.sum()), n_upper_with_empty_e_mag=int((e == "").sum()), n_upper_with_snr_below_2=int((m & (s < 2)).sum()), n_upper_with_snr_exactly_2_0=int((m & (s == 2.0)).sum()),
            n_upper_with_snr_above_2=int((m & (s > 2)).sum()), n_upper_with_empty_mag=int((text.loc[m, f"{b}mag"] == "").sum()), n_not_upper_with_snr_below_2=int((~m & (s < 2)).sum()),
        )
    out["n_upper_either"] = int((masks["W1"] | masks["W2"]).sum())
    out["n_upper_both"] = int((masks["W1"] & masks["W2"]).sum())
    out["letters_seen"] = sorted(set("".join(text["qph"].tolist())))
    return out


# ---- the run -----------------------------------------------------------------------------------------------------------------------------------------------------------------------
def stage3(s3, wide: pd.DataFrame, rules: Path) -> pd.DataFrame:
    """The stage-3 feature table of a benchmark-path table (the same calls as ``evaluate_rule_baseline.main``)."""
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        wide.to_csv(td / "objects.csv", index=False)
        s3.run(td / "objects.csv", rules, td / "features.csv")
        return pd.read_csv(td / "features.csv", low_memory=False)


def run(truth_path: Path, manifest_path: Path, root: Path, out: Path) -> dict:
    O.refuse_list_paths(truth_path, manifest_path, root, out)
    t0 = RI.start()
    out.mkdir(parents=True, exist_ok=True)
    manifest = pd.read_csv(manifest_path, dtype={"benchmark_id": str})
    truth_full = pd.read_csv(truth_path, dtype={"benchmark_id": str})
    frame = O.build(manifest, truth_full[["benchmark_id", "truth_class", "gal_b", "dec", "z"]], root)
    frame["ls_type_nearest"] = C10.ls_type_label(frame["ls_type"])
    train_ids = set(frame["benchmark_id"])

    import evaluate_rule_baseline as E  # noqa: E402

    E.pre = E.load_script("02_integrate_objects.py")
    s3 = E.load_script("03_extract_features.py")
    gbm, sparse, qso_opt = _load(PRE / "coarse_gbm.py", "v2_coarse_gbm"), _load(PRE / "sparse_priors.py", "v2_sparse_priors"), _load(PRE / "qso_options.py", "v2_qso_options")
    tsub = truth_full[truth_full["benchmark_id"].isin(train_ids)].drop_duplicates("benchmark_id").reset_index(drop=True)

    cats_d = E.read_catalogs(root)
    text = T.read_table_text(root / T.TABLE)
    variant, upper_rows = T.apply_upper_limit(text)
    h4 = T.check_variant(text, variant)
    cats_u = dict(cats_d)
    cats_u["allwise"] = pd.read_csv(io.StringIO(T.csv_bytes(variant).decode("utf-8")), low_memory=False)  # read the way the pipeline reads a stored table
    wide_d, wide_u = E.wide(tsub, cats_d), E.wide(tsub, cats_u)
    wide_diff = differing_columns(wide_d, wide_u)
    unexpected = sorted(set(wide_diff) - ALLWISE_WIDE_COLUMNS)
    if unexpected:
        raise RuntimeError(f"the D and U benchmark-path tables differ in columns that arm U may not change: {unexpected}")

    rules = PRE / RULES_NAME
    fd, fu = stage3(s3, wide_d, rules), stage3(s3, wide_u, rules)
    vectors, facts = consumer_changes(fd, fu, gbm, sparse, qso_opt)

    # align the per-object vectors (stage-3 row order = tsub order) to the scope frame
    ids = fd["benchmark_id"].astype(str)
    def align(v: pd.Series) -> pd.Series:
        return pd.Series(v.to_numpy(), index=ids.to_numpy()).reindex(frame["benchmark_id"]).fillna(False).astype(bool).set_axis(frame.index)

    qph = pd.Series(fd["allwise__qph"].to_numpy(), index=ids.to_numpy()).reindex(frame["benchmark_id"]).set_axis(frame.index) if "allwise__qph" in fd else pd.Series(np.nan, index=frame.index)
    u1, u2 = band_is_upper(qph, "W1"), band_is_upper(qph, "W2")
    cats = pd.Series(fd["catalogs"].fillna("").astype(str).to_numpy(), index=ids.to_numpy()).reindex(frame["benchmark_id"]).fillna("").set_axis(frame.index)
    has_row = cats.str.contains("AllWISE", regex=False)
    colour = pd.Series(pd.to_numeric(fd["wise_w1_w2_color"], errors="coerce").to_numpy(), index=ids.to_numpy()).reindex(frame["benchmark_id"]).set_axis(frame.index) if "wise_w1_w2_color" in fd else pd.Series(np.nan, index=frame.index)

    # consistency: the U rows seen through the pipeline's table are the rows the table tool turns into missing (restricted to the train objects)
    in_train = upper_rows[upper_rows["benchmark_id"].isin(train_ids)]
    by_band = {b: int((in_train["band"] == b).sum()) for b in T.BANDS}
    seen = {"W1": int(u1.sum()), "W2": int(u2.sum())}
    if by_band != seen:
        raise RuntimeError(f"the U rows of the table tool in the train objects {by_band} are not the U rows seen in the stage-3 table {seen}")

    ut = u_count_table(frame, has_row, u1, u2)
    ct = count_rows(frame, {k: align(v) for k, v in vectors.items()})
    cs = colour_split(frame, u1, u2, colour)
    diffs = pd.DataFrame([dict(stage3_column=c, n_objects=n) for c, n in facts["stage3_differing_columns"].items()])
    ut.to_csv(out / "u_counts.csv", index=False)
    ct.to_csv(out / "consumer_counts.csv", index=False)
    cs.to_csv(out / "u_colour_split.csv", index=False)
    diffs.to_csv(out / "stage3_differing_columns.csv", index=False)
    info = dict(
        n_train=int(len(frame)), stored_table=stored_table_facts(text), h4_table=h4, u_rows_in_train_by_band=by_band, u_rows_seen_in_stage3_table=seen,
        wide_columns_differing=sorted(wide_diff), wide_objects_differing=int(pd.concat(list(wide_diff.values()), axis=1).any(axis=1).sum()) if wide_diff else 0,
        stage3_columns_differing=facts["stage3_differing_columns"], gbm_input_columns_differing=facts["gbm_input_columns_differing"],
        wide_has_position_columns=facts["wide_has_position_columns"], table_has_xray_columns=facts["table_has_xray_columns"],
        optical_catalog_names_of_sparse_priors=list(sparse.OPTICAL), wide_catalog_tags=sorted({t for s in cats for t in s.split("|") if t}),
        opened="no label table, no arm output; the stored benchmark files and the truth table only; stage 3 (features) on the D and U tables",
        scopes={s: {c: int((scope_masks(frame)[s] & (frame["truth_class"] == c)).sum()) for c in SCOPE_CLASSES[s]} for s in SCOPES},
    )
    (out / "c13_counts.json").write_text(json.dumps(info, indent=1, sort_keys=True) + "\n")
    RI.write(out, inputs=[truth_path, manifest_path, root], t0=t0, note="C13 counts before any label (DEFINITION_C13_UPPER_LIMITS_2026-12-10.md section 5): U bands, input changes per consumer, U and colour; no label, no request")
    return info


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--truth", type=Path, required=True)
    ap.add_argument("--manifest", type=Path, required=True)
    ap.add_argument("--catalog-root", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    info = run(a.truth, a.manifest, a.catalog_root, a.out)
    print(json.dumps(info, indent=1, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
