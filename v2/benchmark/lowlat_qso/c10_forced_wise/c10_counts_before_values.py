#!/usr/bin/env python3
"""C10 (forced WISE fill): the counts that the lock fixes BEFORE any arm value is read -- offline, no request, no label, no arm output.

    python c10_counts_before_values.py --truth sdss_sky/truth.csv --manifest sdss_sky/manifest.csv --catalog-root sdss_sky/catalog_features --out DIR

What it counts (``PREREG_C10_LOCK_2026-12-10.md``, section 2), for the ``g_none_highb`` cell (no Gaia G, |b| >= 20 deg; the main cell of the question) and for ``highb``:

1. ``ls_type_counts.csv``       the Legacy Surveys morphological ``type`` of the NEAREST LS row (the rule of ``our_side_experiments.ls_r``) per truth class: PSF / REX / SER / DEV / EXP / DUP /
                                other / none (no LS row).  ``n_P`` of the pre-registration = the spectroscopic quasars of the main cell with type PSF.  The rule "n_P < 200 -> the main question
                                is asked on all 598" is evaluated here and written to ``c10_counts.json``.
2. ``pipeline_row_check.csv``   the pipeline does not read the nearest row: ``evaluate_rule_baseline.wide`` keeps the FIRST row of each id in file order (``drop_duplicates("benchmark_id")``).
                                How many objects of the cell have more than one LS row, and for how many does the type of the first row differ from the type of the nearest row (and the
                                PSF count under each reading)?  The lock defines the population with the nearest row (the E4 rule, the number the research session used); this table is the
                                size of the difference, a limit written down before any value.
3. ``h3_columns.json``          H3 (zero new requests): the LS columns that the fill reads exist in the benchmark-path table under the names ``wise_fill`` uses
                                (``desi_legacy_surveys_dr10__flux_w1`` ... ``maskbits``), are numeric, and how many of the train rows have a finite value (whole table, no class, no threshold).
4. ``position_counts.csv``      the benchmark path has no ``ra`` / ``dec`` column, so a filled row passes the R90 sky mask (``04_build_evidence._r90_sky``: |b| > 10 deg AND > 30 deg from the Galactic
                                Centre; an unknown position is allowed).  How many objects of the cell would the mask remove if the position were there (truth ``ra`` / ``dec``)?  Also: how many are
                                within 30 deg of the Galactic Centre, have |b| <= 10 deg by position, have |b| below the lowlat switch limit by position (that switch moves only below it), have no position.

What it does NOT do: it opens no label table and no output of any arm (it has no argument for one), it does not run the pipeline (``wide`` only joins the stored tables), it computes no S/N, no
fill count and no colour, and it sends no request.  The numbers are of the truth positions and the stored tables, i.e. of the D arm's inputs."""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
BENCH = HERE.parents[1]
V2 = BENCH.parent
PRE = V2 / "Preprocess"
sys.path.insert(0, str(BENCH))
sys.path.insert(0, str(HERE.parent))
import our_side_experiments as O  # noqa: E402
import run_info as RI  # noqa: E402

LS_TYPES = ("PSF", "REX", "SER", "DEV", "EXP", "DUP")
TYPE_ORDER = (*LS_TYPES, "other", "none")
SCOPES = ("g_none_highb", "highb")
CLASSES = O.CLASSES
MAIN_MIN_N = 200  # PREREG_DRAFT_C10 section 3: n_P < 200 -> the main question is asked on all quasars of the cell
LS_FILL_COLUMNS = ("flux_w1", "flux_w2", "flux_ivar_w1", "flux_ivar_w2", "maskbits")  # what ``wise_fill`` reads from the LS table (names without the namespace)
GC_LIMIT_DEG = 30.0  # R90 footprint of the pipeline: more than 30 deg from the Galactic Centre
B_LIMIT_R90_DEG = 10.0  # ... and |b| > 10 deg


def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def ls_type_label(types: pd.Series) -> pd.Series:
    """The LS ``type`` as one of ``TYPE_ORDER``: upper-cased and stripped; a missing / empty value is ``none`` (no LS row), an unknown one ``other``."""
    t = types.fillna("").astype(str).str.strip().str.upper()
    out = pd.Series("other", index=t.index, dtype=object)
    out[t.isin(LS_TYPES)] = t[t.isin(LS_TYPES)]
    out[t == ""] = "none"
    return out


def type_counts(frame: pd.DataFrame, col: str = "ls_type_nearest") -> pd.DataFrame:
    """The objects per scope, truth class and LS type; every type is a row, an empty one too."""
    rows = []
    for scope in SCOPES:
        sm = O.scope_mask(frame, scope)
        for cls in CLASSES:
            m = sm & (frame["truth_class"] == cls)
            for t in TYPE_ORDER:
                rows.append(dict(scope=scope, truth_class=cls, ls_type=t, n=int((m & (frame[col] == t)).sum())))
    return pd.DataFrame(rows)


def main_population(frame: pd.DataFrame, col: str = "ls_type_nearest") -> dict:
    """``n_P`` (quasars of the main cell with LS type PSF) and the population the main question is asked on (the rule of section 3 of the draft)."""
    m = O.scope_mask(frame, "g_none_highb")
    q = frame[m & (frame["truth_class"] == "QSO")]
    n_p = int((q[col] == "PSF").sum())
    n_all = int(len(q))
    pop = "P" if n_p >= MAIN_MIN_N else "all"
    return dict(
        n_qso_main_cell=n_all, n_P=n_p, min_n_P_for_psf_population=MAIN_MIN_N, population=pop, n_population=n_p if pop == "P" else n_all,
        n_star_main_cell=int((m & (frame["truth_class"] == "STAR")).sum()), n_galaxy_main_cell=int((m & (frame["truth_class"] == "GALAXY")).sum()),
        n_psf_star_main_cell=int((m & (frame["truth_class"] == "STAR") & (frame[col] == "PSF")).sum()), n_psf_galaxy_main_cell=int((m & (frame["truth_class"] == "GALAXY") & (frame[col] == "PSF")).sum()),
    )


def pipeline_row_check(frame: pd.DataFrame, ls_rows_per_id: pd.Series, pipeline_type: pd.Series) -> pd.DataFrame:
    """Per scope and truth class: objects, objects with more than one LS row, objects whose first-row type differs from the nearest-row type, and the PSF count under each reading.

    ``ls_rows_per_id``: the number of LS rows per ``benchmark_id`` in the stored table; ``pipeline_type``: the LS type of the row the benchmark path keeps (first in file order), indexed by id."""
    f = frame.assign(
        n_ls_rows=frame["benchmark_id"].map(ls_rows_per_id).fillna(0).astype(int),
        ls_type_pipeline=ls_type_label(frame["benchmark_id"].map(pipeline_type)),
    )
    rows = []
    for scope in SCOPES:
        sm = O.scope_mask(f, scope)
        for cls in CLASSES:
            m = sm & (f["truth_class"] == cls)
            near, pipe = f["ls_type_nearest"] == "PSF", f["ls_type_pipeline"] == "PSF"
            rows.append(dict(
                scope=scope, truth_class=cls, n=int(m.sum()), n_more_than_one_ls_row=int((m & (f["n_ls_rows"] > 1)).sum()),
                n_type_differs=int((m & (f["ls_type_nearest"] != f["ls_type_pipeline"])).sum()),
                n_psf_nearest=int((m & near).sum()), n_psf_pipeline=int((m & pipe).sum()), n_psf_both=int((m & near & pipe).sum()),
                n_psf_nearest_only=int((m & near & ~pipe).sum()), n_psf_pipeline_only=int((m & ~near & pipe).sum()),
            ))
    return pd.DataFrame(rows)


def h3_columns(wide: pd.DataFrame, prefix: str) -> dict:
    """The LS columns ``wise_fill`` reads: present under ``prefix + name`` in the benchmark-path table, numeric, and the number of finite values among the rows (the whole table)."""
    out = {}
    for name in LS_FILL_COLUMNS:
        col = prefix + name
        if col not in wide.columns:
            out[col] = dict(present=False, numeric=False, n_rows=int(len(wide)), n_finite=0)
            continue
        v = pd.to_numeric(wide[col], errors="coerce")
        out[col] = dict(present=True, numeric=bool(pd.api.types.is_numeric_dtype(wide[col])), n_rows=int(len(wide)), n_finite=int(np.isfinite(v.to_numpy(float)).sum()))
    return out


def position_counts(frame: pd.DataFrame, truth_pos: pd.DataFrame, r90_sky, centre_distance, latitude, lowlat_limit: float) -> pd.DataFrame:
    """For each scope and truth class: how many objects the R90 sky mask would remove if the benchmark path had the position, and why.

    ``r90_sky(ra, dec)`` is the pipeline's function (a scalar rule; unknown -> allowed); ``centre_distance`` / ``latitude`` are those of ``lowlat_qso`` (arrays, degrees).  The position is the truth
    table's ``ra`` / ``dec`` -- the object position a region run would give stage 3 within the matching radius.  ``lowlat_limit`` is ``max_abs_b()`` of the low-latitude switches (they act only below it)."""
    f = frame.drop(columns=[c for c in ("ra", "dec") if c in frame.columns]).merge(truth_pos[["benchmark_id", "ra", "dec"]].drop_duplicates("benchmark_id"), on="benchmark_id", how="left")
    ra, dec = pd.to_numeric(f["ra"], errors="coerce").to_numpy(float), pd.to_numeric(f["dec"], errors="coerce").to_numpy(float)
    have = np.isfinite(ra) & np.isfinite(dec)
    gc = np.full(len(f), np.nan)
    b = np.full(len(f), np.nan)
    gc[have], b[have] = centre_distance(ra[have], dec[have]), latitude(ra[have], dec[have])
    blocked = np.array([False if not h else (not r90_sky(float(r), float(d))) for h, r, d in zip(have, ra, dec)])
    f = f.assign(_have=have, _blocked=blocked, _gc30=have & (gc <= GC_LIMIT_DEG), _b10=have & (np.abs(b) <= B_LIMIT_R90_DEG), _blow=have & (np.abs(b) < lowlat_limit))
    rows = []
    for scope in SCOPES:
        sm = O.scope_mask(f, scope)
        for cls in CLASSES:
            m = sm & (f["truth_class"] == cls)
            rows.append(dict(
                scope=scope, truth_class=cls, n=int(m.sum()), n_no_position=int((m & ~f["_have"]).sum()), n_removed_by_r90_sky=int((m & f["_blocked"]).sum()),
                n_within_30deg_of_galactic_centre=int((m & f["_gc30"]).sum()), n_abs_b_le_10_by_position=int((m & f["_b10"]).sum()),
                n_abs_b_below_lowlat_limit_by_position=int((m & f["_blow"]).sum()),
            ))
    return pd.DataFrame(rows)


def run(truth_path: Path, manifest_path: Path, root: Path, out: Path) -> dict:
    O.refuse_list_paths(truth_path, manifest_path, root, out)
    t0 = RI.start()
    out.mkdir(parents=True, exist_ok=True)
    manifest = pd.read_csv(manifest_path, dtype={"benchmark_id": str})
    truth_full = pd.read_csv(truth_path, dtype={"benchmark_id": str})
    truth = truth_full[["benchmark_id", "truth_class", "gal_b", "dec", "z"]]
    frame = O.build(manifest, truth, root)
    frame["ls_type_nearest"] = ls_type_label(frame["ls_type"])

    # the pipeline's reading of the stored tables (stage 2 and later are not run: ``wide`` only joins)
    sys.path.insert(0, str(BENCH))
    import evaluate_rule_baseline as E  # noqa: E402

    E.pre = E.load_script("02_integrate_objects.py")
    wf = _load(PRE / "wise_fill.py", "v2_wise_fill")
    train_ids = set(frame["benchmark_id"])
    tsub = truth_full[truth_full["benchmark_id"].astype(str).isin(train_ids)].drop_duplicates("benchmark_id").reset_index(drop=True)
    wide = E.wide(tsub, E.read_catalogs(root))
    ls_all = pd.read_csv(root / "desi_legacy_trd.csv.gz", usecols=lambda c: c in ("benchmark_id", "type"), dtype={"benchmark_id": str}, low_memory=False)
    rows_per_id = ls_all.groupby("benchmark_id").size()
    ptype = wide.set_index(wide["benchmark_id"].astype(str))[wf.LS + "type"] if (wf.LS + "type") in wide.columns else pd.Series(dtype=object)

    tc = type_counts(frame)
    prc = pipeline_row_check(frame, rows_per_id, ptype)
    h3 = h3_columns(wide, wf.LS)
    ev4 = _load(PRE / "04_build_evidence.py", "v2_stage4")
    lq = _load(PRE / "lowlat_qso.py", "v2_lowlat_qso")
    pc = position_counts(frame, truth_full.assign(benchmark_id=truth_full["benchmark_id"].astype(str)), ev4._r90_sky, lq.galactic_centre_distance, lq.galactic_latitude, float(lq.max_abs_b()))

    tc.to_csv(out / "ls_type_counts.csv", index=False)
    prc.to_csv(out / "pipeline_row_check.csv", index=False)
    pc.to_csv(out / "position_counts.csv", index=False)
    info = dict(
        n_train=int(len(frame)), main_population=main_population(frame), h3_columns=h3, h3_table_has_ls_type_column=bool((wf.LS + "type") in wide.columns),
        scopes={s: {c: int((O.scope_mask(frame, s) & (frame["truth_class"] == c)).sum()) for c in CLASSES} for s in SCOPES},
        rule_for_position="04_build_evidence._r90_sky on the truth ra/dec; lowlat limit = lowlat_qso.max_abs_b()", lowlat_limit_deg=float(lq.max_abs_b()),
        opened="no label table, no arm output; the stored benchmark files and the truth table only",
    )
    (out / "c10_counts.json").write_text(json.dumps(info, indent=1, sort_keys=True) + "\n")
    RI.write(out, inputs=[truth_path, manifest_path, root], t0=t0, note="C10 counts before any arm value (PREREG_C10_LOCK_2026-12-10.md section 2): n_P, first-row check, H3 columns, position counts; no label, no request")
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
