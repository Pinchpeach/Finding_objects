"""N1 post-hoc sensitivities (i) and (ii) of the chance-match measurement: the counting functions.

Definition: ``SCIENTIFIC_REVIEW_2026-12-17.md`` section 12.6 on the research-direction branch (commit ``7cc5cc39``; "sensitivities fixed AFTER the values of the N1 chance-match measurement were seen,
the verdict is unchanged") with the evaluation session's conditions of 2026-12-17 16:55Z; how this tool reads it: ``OPERATIONAL_DEFINITIONS_N1_POSTHOC.md`` next to this file.

The question (research-direction session, section 12.6): the real anchors are about 1/3 (``rless_third``) and 1/11 (``lowlat_cal``) of the infrared rows; the bright infrared detections (small position error
sigma) are absorbed into optical groups and cannot be anchors, so the shifted anchors, which are almost every infrared row, carry brighter, smaller-sigma detections than the real anchors.  The
acceptance region of a pair grows with sigma, so a chance rate measured on shifted anchors can be too LOW for the real ones (f_out* biased downward).
  (i)  the quantiles (10, 50, 90 %) of sigma and of the magnitude of the anchor rows, real against shifted (the size of the selection);
  (ii) the "same detection" sensitivity: the shifted anchors are cut to the infrared detections that were ALSO anchors in the real run of the cone (matched by catalogue and detection id), the counts
       of the main estimator are made inside that subset with the same definitions, the real side is unchanged.

Everything here is a pure function of small tables or files given to it (no network, no pipeline call), so ``Preprocess/tests/test_n1_post_hoc.py`` can check each count against a hand-made answer.
The counting itself (cell tables, the slot-corrected estimators, the cone bootstrap) is NOT re-implemented: ``n1_post_hoc.py`` calls ``n1_chance_match.build_report`` on the restricted anchor table,
so the sensitivity and the main estimator are the same code.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import numpy as np
import pandas as pd

import n1_chance_lib as C

SIGMA_COL = "poserr_arcsec"  # the stage-1 column of the infrared row's position error (``Preprocess/01_source_association.py`` ``load``: ``infer_poserr_arcsec``); the one the pair's normalised separation is built from
MAG_COL = {C.AW: "W1mag", C.TM: "Kmag"}  # the RAW table column of the anchor's magnitude: W1 for AllWISE; Ks for 2MASS PSC (the band ``PHOT_PRIOR_BANDS`` of ``association_model.py`` uses; W1 does not exist for it)
QUANTILES = (10, 50, 90)
VARIANTS = ("same_detection", "same_detection_real_edge")  # (ii) as the research-direction session wrote it, and the same with the real-run anchor also inside the real run's edge rule (this tool's second reading)
ID_KEY = ["cone", "anchor", "anchor_detection_id"]


# ---- the anchor row of a stage-1 group --------------------------------------------------------------------------------------------------------------------------------------------------------
def anchor_rows(assoc: pd.DataFrame) -> pd.DataFrame:
    """One row per stage-1 group whose anchor is AllWISE or 2MASS PSC, from the rows of the group that carry the anchor's catalogue.

    Columns: ``object_id``, ``anchor_detection_id`` (``detection_id`` = ``<raw file stem>:<row>`` of the anchor's own row), ``anchor_input_file``, ``anchor_source_row``, ``anchor_catalog_object_id``,
    ``anchor_poserr_arcsec`` (``poserr_arcsec`` of that row), ``n_anchor_rows`` (rows of the group in the anchor's catalogue; the stage keeps one row per catalogue and group, so 1 is expected) and
    ``anchor_at_object_position`` (the row's own ``ra`` / ``dec`` equal the group's ``object_ra`` / ``object_dec``, which are the anchor's: the row found is the anchor).  The first such row is taken when
    there are several, and the premise columns then say so (the tool stops on them)."""
    cat = assoc.object_anchor_catalog
    rows = assoc[(assoc.catalog == cat) & cat.isin(C.ANCHORS)]
    n = rows.groupby("object_id", sort=False).size().rename("n_anchor_rows")
    first = rows.drop_duplicates("object_id", keep="first")
    at = np.isclose(pd.to_numeric(first.ra, errors="coerce"), pd.to_numeric(first.object_ra, errors="coerce"), rtol=0, atol=1e-9) & np.isclose(
        pd.to_numeric(first.dec, errors="coerce"), pd.to_numeric(first.object_dec, errors="coerce"), rtol=0, atol=1e-9
    )  # fmt: skip
    out = pd.DataFrame({"object_id": first.object_id.to_numpy(), "anchor_detection_id": first.detection_id.astype(str).to_numpy(), "anchor_input_file": first.input_file.astype(str).to_numpy(),
                        "anchor_source_row": pd.to_numeric(first.source_row, errors="coerce").to_numpy(), "anchor_catalog_object_id": first.catalog_object_id.astype(str).to_numpy(),
                        "anchor_poserr_arcsec": pd.to_numeric(first[SIGMA_COL], errors="coerce").to_numpy(), "anchor_at_object_position": at})  # fmt: skip
    return out.merge(n.reset_index(), on="object_id", how="left")


def anchor_table(assoc: pd.DataFrame, ra0: float, dec0: float, radius_arcmin: float) -> pd.DataFrame:
    """``n1_chance_lib.anchor_frame`` (the anchors of the main estimator, with the edge rule at the position of THIS run) plus the identity of the anchor row (``anchor_rows``).  A group whose anchor has no
    row of its catalogue gets ``n_anchor_rows`` 0 (the premise check counts it)."""
    a = C.anchor_frame(assoc, ra0, dec0, radius_arcmin)
    d = anchor_rows(assoc)
    out = a.merge(d, on="object_id", how="left")
    out["n_anchor_rows"] = out.n_anchor_rows.fillna(0).astype(int)
    out["anchor_at_object_position"] = out.anchor_at_object_position.fillna(False).astype(bool)
    return out


def premise_counts(anchors: pd.DataFrame) -> dict:
    """Premises of the reading, counted over an anchor table of one or more runs: groups whose anchor catalogue has not exactly one row in the group, rows that are not at the group's anchor position."""
    return dict(n_anchors=int(len(anchors)), n_anchor_rows_not_one=int((anchors.n_anchor_rows != 1).sum()), n_anchor_not_at_position=int((~anchors.anchor_at_object_position.astype(bool)).sum()))


# ---- the magnitude of the anchor row (raw tables) -----------------------------------------------------------------------------------------------------------------------------------------
def expected_catalog_object_id(raw_cid, row: int) -> str:
    """The ``catalog_object_id`` stage 1 writes for a raw row: the stripped raw value, or the row number when the raw value is empty (``load``: ``cid or str(i)``)."""
    s = "" if raw_cid is None or (isinstance(raw_cid, float) and np.isnan(raw_cid)) or pd.isna(raw_cid) else str(raw_cid).strip()
    return s or str(row)


def add_anchor_mag(anchors: pd.DataFrame, raw_dir: Path) -> pd.DataFrame:
    """Add ``anchor_mag`` (the anchor row's ``W1mag`` for AllWISE, ``Kmag`` for 2MASS PSC, read from the raw table of ``anchor_input_file`` at row ``anchor_source_row``), ``anchor_mag_column`` and
    ``anchor_mag_row_ok``: the raw row found is the anchor's row (its ``catalog_object_id`` is the one the stage-1 table holds).  The magnitudes do not move with a shift (only positions do), so the raw
    folder of the REAL run serves every run of the cone.  A file or a row that is not there: magnitude NaN and ``anchor_mag_row_ok`` False (counted by ``mag_premise_counts``)."""
    out = anchors.reset_index(drop=True)
    out["anchor_mag"] = np.nan
    out["anchor_mag_column"] = out.anchor.map(MAG_COL)
    out["anchor_mag_row_ok"] = False
    for fname, idx in out.groupby("anchor_input_file").groups.items():
        path = Path(raw_dir) / str(fname)
        if not path.exists():
            continue
        t = pd.read_csv(path, usecols=lambda c: c in ("catalog_object_id", "W1mag", "Kmag"), dtype={"catalog_object_id": "string"}, low_memory=False)  # the index is the row number, as in stage 1
        sub = out.loc[idx]
        rows = pd.to_numeric(sub.anchor_source_row, errors="coerce")
        valid = rows.notna() & (rows >= 0) & (rows < len(t))
        for i in sub.index[valid]:
            r = int(rows[i])
            col = sub.at[i, "anchor_mag_column"]
            if col in t.columns:
                out.at[i, "anchor_mag"] = pd.to_numeric(t[col].iloc[r], errors="coerce")
            out.at[i, "anchor_mag_row_ok"] = bool(expected_catalog_object_id(t["catalog_object_id"].iloc[r] if "catalog_object_id" in t.columns else None, r) == str(sub.at[i, "anchor_catalog_object_id"]))
    return out


def mag_premise_counts(anchors: pd.DataFrame) -> dict:
    return dict(n_mag_row_not_anchor=int((~anchors.anchor_mag_row_ok.astype(bool)).sum()), n_mag_missing=int(anchors.anchor_mag.isna().sum()))


# ---- the infrared rows of a stage-1 table: same detection id in every run (evaluation session's condition b) ---------------------------------------------------------------------------
def ir_id_records(assoc: pd.DataFrame, cone: str, run: str) -> list:
    """Per infrared catalogue: the number of its rows in the stage-1 table and the SHA-256 of their sorted ``detection_id`` list (equal sets give equal digests)."""
    out = []
    for cat in C.ANCHORS:
        ids = sorted(assoc.detection_id[assoc.catalog == cat].astype(str))
        out.append(dict(cone=cone, run=run, catalog=cat, n=len(ids), sha256=hashlib.sha256("\n".join(ids).encode("utf-8")).hexdigest()))
    return out


def id_check_table(records: pd.DataFrame) -> pd.DataFrame:
    """Every run of a cone against its real run, per infrared catalogue: ``n_real``, ``n_run``, ``equal`` (count AND digest).  A (cone, catalogue) without a real record, or a run without its record, is
    ``equal`` False.  Only the non-real runs are rows of the table."""
    real = records[records.run == "real"].rename(columns={"n": "n_real", "sha256": "sha256_real"}).drop(columns="run")
    runs = records[records.run != "real"].rename(columns={"n": "n_run", "sha256": "sha256_run"})
    t = runs.merge(real, on=["cone", "catalog"], how="outer")
    t["equal"] = (t.n_real == t.n_run) & (t.sha256_real == t.sha256_run) & t.run.notna()
    t["equal"] = t.equal.fillna(False).astype(bool)
    return t.sort_values(["cone", "run", "catalog"], na_position="last").reset_index(drop=True)


# ---- the "same detection" subset ----------------------------------------------------------------------------------------------------------------------------------------------------------
def mark_same_detection(anchors: pd.DataFrame) -> pd.DataFrame:
    """Add the two flags of (ii) to the anchors of every non-real run.  ``same_detection``: the anchor's infrared detection (``anchor``, ``anchor_detection_id`` of the cone) was an anchor of the REAL
    run too.  ``same_detection_real_edge``: and that real-run anchor was inside the real run's edge rule (a second reading of "the same detection that was an anchor": it adds the real run's own edge
    rule on the real position to the shifted run's edge rule on the shifted position).  The real run's rows carry True in both (they are never cut).  ``anchors`` has ``run``, ``cone``, ``anchor``,
    ``anchor_detection_id``, ``in_edge``."""
    real = anchors[anchors.run == "real"]
    key_all = pd.MultiIndex.from_frame(real[ID_KEY].drop_duplicates())
    key_edge = pd.MultiIndex.from_frame(real[real.in_edge.astype(bool)][ID_KEY].drop_duplicates())
    mine = pd.MultiIndex.from_frame(anchors[ID_KEY])
    out = anchors.copy()
    is_real = (out.run == "real").to_numpy()
    out["same_detection"] = is_real | mine.isin(key_all)
    out["same_detection_real_edge"] = is_real | mine.isin(key_edge)
    return out


def restrict(anchors: pd.DataFrame, variant: str) -> pd.DataFrame:
    """The anchor table of a variant of (ii): the real run whole, the shifted runs cut to the flagged anchors (``mark_same_detection`` first)."""
    if variant not in VARIANTS:
        raise ValueError(f"unknown variant {variant!r} (one of {VARIANTS})")
    return anchors[anchors[variant].astype(bool)].reset_index(drop=True)


# ---- the sigma and magnitude quantiles (i) -----------------------------------------------------------------------------------------------------------------------------------------------
def quantile_rows(anchors: pd.DataFrame, arm: str, cones: list) -> list:
    """Rows of table (i) for one arm: per anchor scope (``all``, ``anchor=AllWISE``, ``anchor=2MASS PSC``) and per group of anchors (``real``; ``shifted 1' runs pooled``; the pooled shifted anchors that
    are the same detection as a real anchor; the same with the real anchor inside the real edge), the number of anchors inside the edge rule (the A of the estimator) and the quantiles of the position
    error and of the magnitude (``MAG_COL``; for the scope ``all`` the magnitudes of two bands are not mixed: no magnitude quantiles).  ``anchors`` is ``mark_same_detection`` output."""
    a = anchors[anchors.cone.isin(cones) & anchors.in_edge.astype(bool)]
    groups = {"real": a[a.run == "real"], "shifted 1' runs pooled": a[a.run.isin(C.MAIN_RUNS)]}
    groups["shifted 1' runs pooled, same detection"] = groups["shifted 1' runs pooled"][groups["shifted 1' runs pooled"].same_detection.astype(bool)]
    groups["shifted 1' runs pooled, same detection, real anchor in the real edge"] = groups["shifted 1' runs pooled"][groups["shifted 1' runs pooled"].same_detection_real_edge.astype(bool)]
    rows = []
    for scope_name, scope in (("all", {}), *((f"anchor={x}", {"anchor": x}) for x in C.ANCHORS)):
        for g, d in groups.items():
            d = d[C.scope_mask(d, scope)]
            sig = d.anchor_poserr_arcsec
            row = dict(arm=arm, scope=scope_name, anchors=g, n=int(len(d)), n_sigma_missing=int(sig.isna().sum()), **{f"sigma_arcsec_q{q}": v for q, v in zip(QUANTILES, _q(sig))})
            if scope_name == "all":
                row.update(mag_column="", n_mag_missing=np.nan, **{f"mag_q{q}": float("nan") for q in QUANTILES})
            else:
                mag = d.anchor_mag
                row.update(mag_column=MAG_COL[scope["anchor"]], n_mag_missing=int(mag.isna().sum()), **{f"mag_q{q}": v for q, v in zip(QUANTILES, _q(mag))})
            rows.append(row)
    return rows


def _q(x) -> list:
    """The 10 / 50 / 90 % quantiles of a series (NaN-free part; NaN each when there is none)."""
    v = np.asarray(pd.to_numeric(pd.Series(x), errors="coerce").dropna(), dtype=float)
    return [float(np.percentile(v, q)) for q in QUANTILES] if len(v) else [float("nan")] * len(QUANTILES)


# ---- the reproduction check (evaluation session's condition a) ---------------------------------------------------------------------------------------------------------------------------
def compare_tables(new: pd.DataFrame, earlier: pd.DataFrame, keys: list, cols: list | None = None, rtol: float = 0.0) -> dict:
    """Cell-by-cell comparison of two tables on ``keys`` (the counts table: ``arm``, ``scope``, ``run``).  ``cols``: the compared columns (default: every non-key column of the earlier table).  Returns the
    number of rows on each side, rows only on one side, cells compared and cells that differ (NaN equal to NaN; numbers equal within ``rtol``, default exact), and ``identical``."""
    cols = [c for c in earlier.columns if c not in keys] if cols is None else list(cols)
    missing = [c for c in cols if c not in new.columns]
    m = new[keys + [c for c in cols if c in new.columns]].merge(earlier[keys + cols], on=keys, how="outer", suffixes=("", "__earlier"), indicator=True)
    both = m[m._merge == "both"]
    n_diff = 0
    for c in cols:
        if c not in new.columns:
            continue
        x, y = both[c], both[f"{c}__earlier"]
        if pd.api.types.is_numeric_dtype(x) and pd.api.types.is_numeric_dtype(y):
            same = (x.isna() & y.isna()) | np.isclose(x.astype(float), y.astype(float), rtol=rtol, atol=0.0, equal_nan=False)
        else:
            same = (x.isna() & y.isna()) | (x.astype(str) == y.astype(str))
        n_diff += int((~same).sum())
    n_only_new, n_only_earlier = int((m._merge == "left_only").sum()), int((m._merge == "right_only").sum())
    return dict(n_rows_new=int(len(new)), n_rows_earlier=int(len(earlier)), n_only_new=n_only_new, n_only_earlier=n_only_earlier, n_columns_missing_in_new=len(missing), columns_missing_in_new=missing,
                n_cells_compared=int(len(both) * (len(cols) - len(missing))), n_cells_differing=n_diff, identical=bool(not n_diff and not n_only_new and not n_only_earlier and not missing))  # fmt: skip
