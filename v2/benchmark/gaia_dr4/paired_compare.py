#!/usr/bin/env python3
"""The measures of the Gaia DR3 / DR4 paired comparison (3.0.0), as code.

Definitions are the ones of ``PREREG_DR4_PAIRED_2026-12-03.md`` (sections 4-6); nothing here chooses a threshold: the locked ones of
``GAIA_DR4_READINESS_2026-11-25.md`` section 4 (da) are the constants ``LOCK`` below.

    python paired_compare.py prepare  --deep DIR --pair DIR --regions regions_pair.csv     # variant raw folders (Gaia file replaced)
    python paired_compare.py classify --deep DIR --regions regions_pair.csv --variants base,dr4a[,dr4b,dr3stored] [--jobs N]
    python paired_compare.py measure  --deep DIR --pair DIR --regions regions_pair.csv --out OUT [--variants ...] [--ab-tables A.csv B.csv]
    python paired_compare.py axes-check --deep DIR --variant base                          # which axis columns the classified files really have

Layout.  ``DIR/<region>/raw/<tag>/*.csv`` (+ ``truth/``) is the stored raw collection (``fetch_confirmation_data.py``; the region layout of
``collect_deep_cosmos.py``).  ``--pair`` is the output of ``collect_gaia_pair.py`` (``<region>/dr3/gaia_dr3_<tag>.csv``, ``<region>/dr4/...``,
``<region>/dr4/extras_b_rows_<tag>.csv``, ``collection_state.json``).  ``prepare`` writes ``DIR/variant_raw/<variant>/<region>/<tag>/`` = the stored files
(symbolic links) with ``gaia_dr3_<tag>.csv`` replaced; the variants are

    base       the same-day ESA DR3 cone (the DR3 side of the pair; named ``base`` because ``faint_qso_candidates.accuracy_tables`` calls its reference that)
    dr4a       arm A: the same-day ESA DR4 ``gaia_source`` cone (the decision candidate)
    dr4b       arm B: arm A + the ``all_source_*`` rows that are not in ``gaia_source`` (reported)
    dr3stored  control: the stored raw files untouched (what the earlier measurements used); tells how much the archive day alone moves

``classify`` runs ``pipeline.py`` on each variant folder into ``DIR/run_<variant>/<region>/`` (the folders ``faint_qso_candidates`` and
``compare_ab_fields`` read).  ``measure`` computes items 1-7 and the adoption table (da) 1-6.

Why the pure functions take data frames and nothing else: the numbers of an adoption decision must be reproducible on synthetic data
(``test_paired_compare.py``) before the first real DR4 row is read; the file readers around them only move columns.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
V2 = HERE.parents[1]
sys.path.insert(0, str(V2 / "benchmark"))
sys.path.insert(0, str(V2 / "Get_data"))

NBOOT = 4000
BOOT_SEED = 20261203  # the date of the pre-registration
#: the locked adoption thresholds (GAIA_DR4_READINESS_2026-11-25.md section 4 (da)); they are copied here, not chosen
LOCK = {
    "acc_ci_lower_pp": -0.10,  # (1) lower end of the 95 % interval of (DR4 - DR3) accuracy, percentage points
    "acc_group_pp": -0.5,  # (1) no group (calibration / test; latitude groups of the independent table) worse than this
    "hc_purity_lower84": 0.98,  # (2) r > 22 GALAXY high-confidence natural purity, 84 % lower bound
    "hc_count_ratio": 0.95,  # (2) high-confidence objects at most 5 % fewer than with DR3
    "ab_acc_pp": -0.2,  # (3) blind accuracy of the A/B subset
    "ab_qso_recall_pp": -1.0,  # (3) QSO recall may not fall by more than 1 point
    "axis_loss": 0.05,  # (5) share of the DR3 labels of an axis that DR4 may lose
    "axis_min_labels": 30,  # (5) smaller axes are counted, not judged (PREREG section 3, item 5)
    "time_ratio": 1.20,  # (6) collection may not be more than 20 % slower
}
NULL_LABELS = {"", "nan", "none", "unknown", "<na>", "null"}
#: axis -> classified_objects.csv column (README_MULTI_AXIS.md names the four axis columns; ``subclass_code`` carries the MK letter; fixed
#: after ``axes-check`` on DR3 output only, before any DR4 file was classified)
AXES = {
    "spectral_letter": "subclass_code",
    "physical": "physical_class",
    "compact": "compact_class",
    "variability": "variability_class",
    "extragalactic": "extragalactic_class",
}
MK_LETTERS = "OBAFGKMLTY"
VARIANTS = ("base", "dr4a", "dr4b", "dr3stored")


def split_of(field: str) -> str:
    """The deep COSMOS split of ``faint_qso_candidates.split_of``: odd field numbers calibrate, even ones test."""
    return "cal" if int(str(field).rsplit("_", 1)[1]) % 2 else "test"


# ------------------------------------------------------------------ arm B
def build_arm_b(arm_a: pd.DataFrame, extra: pd.DataFrame) -> pd.DataFrame:
    """Arm B = arm A + the extra rows (sources of ``all_source_*`` that are not in ``gaia_source``).  Refuses a mixture of releases and any ``source_id``
    present in both (an extra row is by construction not in ``gaia_source``); ``gaia_arm_b_extra`` marks the added rows (1) against arm A's (0)."""
    a = arm_a.copy()
    a["gaia_arm_b_extra"] = 0
    if extra is None or extra.empty:
        return a
    rel = set(a["gaia_release"].astype(str)) | set(extra["gaia_release"].astype(str))
    if rel != {"DR4"}:
        raise ValueError(f"arm B needs DR4 rows only, got {sorted(rel)}")
    both = set(a["source_id"].astype("int64")) & set(extra["source_id"].astype("int64"))
    if both:
        raise ValueError(f"{len(both)} extra rows are also in gaia_source (e.g. {sorted(both)[:3]})")
    e = extra.copy()
    e["gaia_arm_b_extra"] = 1
    out = pd.concat([a, e], ignore_index=True, sort=False)
    return out.sort_values("source_id", kind="stable").reset_index(drop=True)


# ----------------------------------------------------- variant folders and classification
def _gaia_file(folder: Path) -> Path:
    hits = sorted(folder.glob("gaia_dr3_ra*.csv"))
    if len(hits) != 1:
        raise FileNotFoundError(f"{folder}: expected exactly one gaia_dr3_ra*.csv, found {len(hits)}")
    return hits[0]


def stored_raw_dir(deep: Path, region: str) -> Path:
    d = sorted((deep / region / "raw").glob("ra*"))
    if not d:
        raise FileNotFoundError(f"no raw folder in {deep / region}")
    return d[0]


CSTAR_COLUMN = "phot_bp_rp_excess_factor_corr"


def merge_cstar_udf(arm_a: pd.DataFrame, udf: pd.DataFrame | None) -> pd.DataFrame:
    """The collector's DR4 column ``phot_bp_rp_excess_factor_corr`` (``gaia_release.DR4_PRODUCTS['cstar']``: the archive UDF with argument 'DR4') for a pair file collected before that product
    was part of the collector: the probe file's ``cstar_udf_dr4arg`` by ``source_id`` (the same expression on the same archive day).  A file that already carries the column is left alone;
    a source the probe does not list stays missing (the pipeline reads a missing C* as 'not measured').  DR3 rows are refused: the column belongs to DR4."""
    a = arm_a.copy()
    if CSTAR_COLUMN in a.columns and pd.to_numeric(a[CSTAR_COLUMN], errors="coerce").notna().any():
        return a
    if set(a["gaia_release"].astype(str)) != {"DR4"}:
        raise ValueError("the C* UDF column is merged into DR4 rows only")
    if udf is None or udf.empty:
        a[CSTAR_COLUMN] = np.nan
        a["gaia_cstar_query_status"] = "absent"
        return a
    m = udf[["source_id", "cstar_udf_dr4arg"]].drop_duplicates("source_id").rename(columns={"cstar_udf_dr4arg": CSTAR_COLUMN})
    a = a.drop(columns=[CSTAR_COLUMN], errors="ignore").merge(m, on="source_id", how="left")
    a["gaia_cstar_query_status"] = "probe"
    return a


def make_variant_raw(deep: Path, pair: Path, region: str, variant: str) -> Path:
    """``DEEP/variant_raw/<variant>/<region>/<tag>/`` with every stored file linked and the Gaia file replaced by the variant's.  ``dr3stored`` is the stored folder itself."""
    src = stored_raw_dir(deep, region)
    if variant == "dr3stored":
        return src
    dest = deep / "variant_raw" / variant / region / src.name
    dest.mkdir(parents=True, exist_ok=True)
    stored_gaia = _gaia_file(src).name
    for f in src.iterdir():
        if f.name != stored_gaia and not (dest / f.name).exists():
            (dest / f.name).symlink_to(f.resolve())
    target = dest / stored_gaia
    if target.exists() or target.is_symlink():
        target.unlink()
    if variant == "base":
        df = pd.read_csv(_gaia_file(pair / region / "dr3"), low_memory=False)
    elif variant in ("dr4a", "dr4b"):
        a = pd.read_csv(_gaia_file(pair / region / "dr4"), low_memory=False)
        u = sorted((pair / region / "dr4").glob("extras_cstar_udf_*.csv"))
        a = merge_cstar_udf(a, pd.read_csv(u[0], low_memory=False) if u else None)  # the C* of path (a), PREREG ADDENDUM 2
        if variant == "dr4a":
            df = a
        else:
            ex = sorted((pair / region / "dr4").glob("extras_b_rows_*.csv"))
            df = build_arm_b(a, pd.read_csv(ex[0], low_memory=False) if ex else None)
    else:
        raise ValueError(f"unknown variant {variant!r}")
    df.to_csv(target, index=False)
    return dest


def variant_raw_dir(deep: Path, region: str, variant: str) -> Path:
    return stored_raw_dir(deep, region) if variant == "dr3stored" else sorted((deep / "variant_raw" / variant / region).glob("ra*"))[0]


def classify_variant(deep: Path, regions: pd.DataFrame, variant: str, jobs: int = 1, timeout: int = 3600) -> None:
    """``pipeline.py --raw-dir`` on each region of the variant, like ``faint_qso_candidates.classify`` (the same command; only the raw folder differs).  The release of a Gaia
    row is read from its own ``gaia_release`` column, so no environment variable selects DR3 or DR4."""
    from concurrent.futures import ThreadPoolExecutor

    env = {k: v for k, v in os.environ.items() if not k.startswith("V2_") or k in ("V2_CACHE", "V2_CACHE_DIR")}

    def one(r) -> None:
        work = deep / f"run_{variant}" / r.name
        if (work / "classified_objects.csv").exists():
            print(f"[{variant}] {r.name}: done", flush=True)
            return
        cmd = [sys.executable, str(V2 / "pipeline.py"), "--raw-dir", str(variant_raw_dir(deep, r.name, variant)), "--ra", str(r.ra), "--dec", str(r.dec),
               "--radius", str(r.r), "--work", str(work)]
        print(f"[{variant}] {r.name}", flush=True)
        subprocess.run(cmd, env=env, check=True, timeout=timeout, stdout=subprocess.DEVNULL)

    with ThreadPoolExecutor(max_workers=max(1, jobs)) as ex:
        list(ex.map(one, list(regions.itertuples())))


# -------------------------------------------------------------- item 1: accuracy
def _merge_truth(a: pd.DataFrame, b: pd.DataFrame) -> pd.DataFrame:
    """The truth objects both variants matched, paired by (field, truth position): the key ``compare_ab_fields.py`` intersects on.  Columns ``field, t_ra, t_dec, t_truth, ours``."""
    key = ["field", "k_ra", "k_dec"]
    x, y = a.copy(), b.copy()
    for d in (x, y):
        d["k_ra"], d["k_dec"] = d["t_ra"].round(6), d["t_dec"].round(6)
    m = x.merge(y, on=key, suffixes=("_a", "_b"))
    m["ok_a"], m["ok_b"] = m["ours_a"] == m["t_truth_a"], m["ours_b"] == m["t_truth_b"]
    return m


def _boot_diff(m: pd.DataFrame, nboot: int, seed: int) -> tuple[float, float]:
    """95 % interval (percentage points) of accuracy(b) - accuracy(a) when whole fields are drawn again (paired: both variants keep the same objects)."""
    g = m.groupby("field").agg(n=("ok_a", "size"), ka=("ok_a", "sum"), kb=("ok_b", "sum"))
    if len(g) < 2:
        return float("nan"), float("nan")
    n, ka, kb = g.n.to_numpy(float), g.ka.to_numpy(float), g.kb.to_numpy(float)
    idx = np.random.default_rng(seed).integers(0, len(g), size=(nboot, len(g)))
    d = 100 * (kb[idx].sum(1) - ka[idx].sum(1)) / n[idx].sum(1)
    return float(np.percentile(d, 2.5)), float(np.percentile(d, 97.5))


def paired_accuracy(a: pd.DataFrame, b: pd.DataFrame, nboot: int = NBOOT, seed: int = BOOT_SEED) -> pd.DataFrame:
    """Accuracy of variant ``b`` against ``a`` on the truth objects both matched, for the calibration fields, the test fields and all of them: n, accuracies, difference (b - a,
    points), field-bootstrap 95 % interval of the difference, fixed / broken objects and the exact two-sided McNemar p."""
    from scipy.stats import binomtest

    m = _merge_truth(a, b)
    m["split"] = m["field"].map(split_of)
    rows = []
    for split in ("cal", "test", "all"):
        x = m if split == "all" else m[m.split == split]
        fixed, broken = int((x.ok_b & ~x.ok_a).sum()), int((~x.ok_b & x.ok_a).sum())
        lo, hi = _boot_diff(x, nboot, seed)
        rows.append(
            {
                "split": split,
                "n": len(x),
                "n_fields": int(x.field.nunique()),
                "acc_a": round(100 * float(x.ok_a.mean()), 3) if len(x) else float("nan"),
                "acc_b": round(100 * float(x.ok_b.mean()), 3) if len(x) else float("nan"),
                "diff_pp": round(100 * float(x.ok_b.mean() - x.ok_a.mean()), 4) if len(x) else float("nan"),
                "ci_lo_pp": round(lo, 4),
                "ci_hi_pp": round(hi, 4),
                "fixed": fixed,
                "broken": broken,
                "mcnemar_p": round(float(binomtest(fixed, fixed + broken, 0.5).pvalue), 5) if fixed + broken else 1.0,
            }
        )
    return pd.DataFrame(rows)


def paired_recall(a: pd.DataFrame, b: pd.DataFrame, cls: str = "QSO") -> dict:
    """Recall of the truth class ``cls`` in both variants on the objects both matched (criterion (da) 3)."""
    m = _merge_truth(a, b)
    x = m[m.t_truth_a == cls]
    if x.empty:
        return {"class": cls, "n": 0, "recall_a": float("nan"), "recall_b": float("nan"), "diff_pp": float("nan")}
    return {"class": cls, "n": len(x), "recall_a": round(100 * float(x.ok_a.mean()), 3), "recall_b": round(100 * float(x.ok_b.mean()), 3),
            "diff_pp": round(100 * float(x.ok_b.mean() - x.ok_a.mean()), 3)}


# -------------------------------------------------------- item 3: decisive motion
def _stage5():
    """``Preprocess/05_likelihood_vectors.py`` loaded by path (its name starts with a digit), so the rule is the pipeline's own function, not a copy."""
    import importlib.util

    pre = V2 / "Preprocess"
    if str(pre) not in sys.path:
        sys.path.insert(0, str(pre))
    spec = importlib.util.spec_from_file_location("v2_stage5_for_paired_compare", pre / "05_likelihood_vectors.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def decisive_flags(evidence_json: pd.Series, decisive_fn=None) -> np.ndarray:
    """True where ``_decisive_motion`` (>= 10 sigma point-like / >= 15 sigma non-point-like Gaia parallax or proper motion, reliabilities >= 0.8) fires on the object's evidence items."""
    fn = decisive_fn or _stage5()._decisive_motion
    out = np.zeros(len(evidence_json), bool)
    for i, raw in enumerate(evidence_json):
        try:
            items = json.loads(raw) if isinstance(raw, str) else []
        except (json.JSONDecodeError, TypeError):
            items = []
        out[i] = bool(fn(items))
    return out


def false_triggers(truth_class: pd.Series, fired: pd.Series) -> dict:
    """Objects whose decisive-motion rule fired, and those among them whose truth is GALAXY or QSO (a decisive STAR on an object that does not move)."""
    t = truth_class.astype(str)
    f = fired.astype(bool)
    return {"fired": int(f.sum()), "false": int((f & t.isin(["GALAXY", "QSO"])).sum()), "fired_star": int((f & (t == "STAR")).sum())}


# ------------------------------------------------------------- item 4: axes
def _clean(s: pd.Series) -> pd.Series:
    t = s.astype("object").where(s.notna(), None)
    return t.map(lambda v: None if v is None or str(v).strip().lower() in NULL_LABELS else str(v).strip())


def _axis_values(df: pd.DataFrame, axis: str, col: str) -> pd.Series | None:
    if col not in df.columns:
        return None
    v = _clean(df[col])
    if axis == "spectral_letter":  # the MK letter of the code ("K3V" -> "K"); a code that does not start with one is not a spectral type
        v = v.map(lambda x: x[0] if isinstance(x, str) and x and x[0] in MK_LETTERS else None)  # a missing code can arrive as NaN (pandas turns None in a string column into NaN)
    return v


def axis_changes(a: pd.DataFrame, b: pd.DataFrame, axes: dict | None = None, min_labels: int | None = None) -> pd.DataFrame:
    """Per axis (and per DR3 label of the axis): how many DR3 labels there are, how many DR4 loses (the DR3 label is not the DR4 one; ``to_null`` of them become no label),
    how many it gains, and the lost share.  ``a`` and ``b`` are row-aligned (the same objects).  An axis whose column is missing is listed as ``column absent``, never as zero.
    Axes with fewer than ``min_labels`` DR3 labels are counted but ``judged`` is False (a single object would be more than 3 %); every row that loses at least one object has
    ``any_lost`` True, judged or not (evaluation session, 2026-12-03: "mark apart even one lost label")."""
    axes = axes or AXES
    k = LOCK["axis_min_labels"] if min_labels is None else min_labels
    rows = []
    for axis, col in axes.items():
        va, vb = _axis_values(a, axis, col), _axis_values(b, axis, col)
        if va is None or vb is None:
            rows.append({"axis": axis, "label": "ALL", "n_a": 0, "lost": 0, "to_null": 0, "gained": 0, "lost_share": float("nan"), "judged": False, "over_limit": False, "any_lost": False, "note": "column absent"})
            continue
        va, vb = va.reset_index(drop=True), vb.reset_index(drop=True)
        for label in ["ALL"] + sorted(set(va.dropna())):
            has = va.notna() if label == "ALL" else (va == label)
            n = int(has.sum())
            lost = int((has & (vb != va)).sum())
            to_null = int((has & vb.isna()).sum())
            gained = int((va.isna() & vb.notna()).sum()) if label == "ALL" else 0
            share = lost / n if n else float("nan")
            judged = n >= k
            rows.append({"axis": axis, "label": label, "n_a": n, "lost": lost, "to_null": to_null, "gained": gained, "lost_share": round(share, 4) if n else share,
                         "judged": judged, "over_limit": bool(judged and share > LOCK["axis_loss"]), "any_lost": lost > 0, "note": ""})
    return pd.DataFrame(rows)


# ------------------------------------------------- the DR4 non-single-star mark (A1.11)
# Labels exactly as ``Classifier/subclass.star_tags`` writes them into ``subclass_tags`` (a test pins both strings to the classifier's own output).
NSS_LABEL = "binary (Gaia DR4 non-single-star solution)"
RUWE_LABEL = "astrometric binary candidate"
NSS_COLUMNS = ("subclass", "subclass_code", "subclass_status", "subclass_provenance", "subclass_rule", "primary_class") + tuple(v for v in AXES.values() if v != "subclass_code")
NO_LABEL = {"", "none", "nan", "unknown", "no_subclass_evidence", "not_routed"}


def _has_tag(df: pd.DataFrame, label: str) -> pd.Series | None:
    if "subclass_tags" not in df.columns:
        return None
    return df["subclass_tags"].fillna("").astype(str).map(lambda x: label in [t.strip() for t in x.split(";")]).astype(bool).reset_index(drop=True)


def _present(s: pd.Series) -> pd.Series:
    return s.map(lambda v: not (v is None or str(v).strip().lower() in NO_LABEL)).astype(bool)  # astype: an empty selection maps to a string dtype that cannot be combined with &


def nss_mark_changes(a: pd.DataFrame, b: pd.DataFrame) -> pd.DataFrame:
    """What the DR4 "non-single-star solution" mark (``NSS_BINARY``, rule ``GAIA_DR4_NSS``) did, apart from everything else that differs between the two variants.
    ``a`` is the DR3 variant, ``b`` the DR4 one, row-aligned.  The mark is new in DR4 (DR3 has no ``astrometry_origin``), so what it causes is a label that *appears*
    ("새로 생김"), never one that is lost.  Two kinds of rows:
      * ``kind='tag'``: rows carrying the NSS mark and the RUWE tag in each variant (``n_a``, ``n_b``) and how many rows gain (``gained``) or lose (``lost``) it;
      * ``kind='column'``: for the rows where the NSS mark is new in ``b`` (``rows``), per output column: ``new`` (no label in ``a``, a label in ``b``), ``changed`` (a label in
        both, different: the mark must never do this, the code takes ``tags[0]`` only where no sub-class exists), ``lost`` (a label in ``a``, none in ``b``), ``same``.
    A column that is missing is listed as ``column absent``, never as zero."""
    base = {"kind": "", "name": "", "rows": 0, "n_a": 0, "n_b": 0, "gained": 0, "lost": 0, "new": 0, "changed": 0, "same": 0, "note": ""}
    rows = []
    for name, label in (("NSS_BINARY", NSS_LABEL), ("ASTROMETRIC_BINARY", RUWE_LABEL)):
        ta, tb = _has_tag(a, label), _has_tag(b, label)
        if ta is None or tb is None:
            rows.append({**base, "kind": "tag", "name": name, "note": "column absent"})
        else:
            rows.append({**base, "kind": "tag", "name": name, "n_a": int(ta.sum()), "n_b": int(tb.sum()), "gained": int((~ta & tb).sum()), "lost": int((ta & ~tb).sum())})
    ta, tb = _has_tag(a, NSS_LABEL), _has_tag(b, NSS_LABEL)
    if ta is None or tb is None:
        return pd.DataFrame(rows)
    m = (~ta & tb).to_numpy()  # the rows where the mark is new
    for col in NSS_COLUMNS:
        if col not in a.columns or col not in b.columns:
            rows.append({**base, "kind": "column", "name": col, "rows": int(m.sum()), "note": "column absent"})
            continue
        va, vb = a[col].reset_index(drop=True)[m], b[col].reset_index(drop=True)[m]
        pa, pb = _present(va), _present(vb)
        same = va.astype(str).str.strip() == vb.astype(str).str.strip()
        rows.append({**base, "kind": "column", "name": col, "rows": int(m.sum()), "new": int((~pa & pb).sum()), "changed": int((pa & pb & ~same).sum()),
                     "lost": int((pa & ~pb).sum()), "same": int(same.sum())})
    return pd.DataFrame(rows)


def nss_note(t: pd.DataFrame) -> str:
    """One line for criterion 5: how many rows gained the NSS mark and what labels that made appear (``new``), and whether it ever replaced or removed one (must be 0)."""
    tag = t[(t.kind == "tag") & (t.name == "NSS_BINARY")]
    cols = t[t.kind == "column"]
    if tag.empty or tag.iloc[0].note:
        return "NSS mark: column subclass_tags absent"
    n = int(tag.iloc[0].gained)
    new = {r.name: int(r.new) for r in cols.itertuples() if r.new}
    bad = int(cols.changed.sum() + cols.lost.sum())
    return (f"NSS mark (new in DR4, counted as '새로 생김' not as a loss): {n} rows gain it; labels that appear: " + (", ".join(f"{k} {v}" for k, v in new.items()) or "none")
            + f"; labels it replaced or removed: {bad}")


# ----------------------------------------------------------- object pairing
#: the columns item 4 and the NSS table read; a classified_objects.csv has ~2,800 columns and 29 regions x 3 variants held whole used 14 GB (the first measurement
#: attempt on ecd4d75 was killed by the memory limit there), so only these are read.  The outputs are the same as with every column (``test_paired_compare`` checks it).
PARTNER_ID, ARM_B_FLAG = "gaia_dr3__source_id", "gaia_dr3__gaia_arm_b_extra"  # the Gaia partner of an object is the row of the Gaia catalog it is associated with (the slot is named "Gaia DR3" for every release)
PAIRING_COLUMNS = ("ra", "dec", "primary_class", "subclass_tags", PARTNER_ID, ARM_B_FLAG)


def needed_columns(header) -> list[str]:
    """The columns of ``classified_objects.csv`` that pairing (``ra``, ``dec``, ids ending ``__ls_id`` / ``__objid``), the axes and the NSS table use, in file order."""
    want = set(PAIRING_COLUMNS) | set(AXES.values()) | set(NSS_COLUMNS)
    return [c for c in header if c in want or c.endswith("__ls_id") or c.endswith("__objid")]


def read_classified(path: Path) -> pd.DataFrame:
    """``classified_objects.csv`` with only the columns :func:`needed_columns` names."""
    return pd.read_csv(path, usecols=needed_columns(pd.read_csv(path, nrows=0).columns), low_memory=False)


def pair_objects(a: pd.DataFrame, b: pd.DataFrame, arcsec: float = 1.0) -> pd.DataFrame:
    """Row index pairs ``(ia, ib)`` of the same object in two variants (DR4 changes no ``source_id`` relation we could use, so the identity comes from the other archives):
    first the Legacy Surveys ``ls_id`` (a column ending ``__ls_id``), then the Pan-STARRS ``objid`` (ending ``__objid``) of what is still unpaired, then the nearest neighbour within
    ``arcsec`` (mutual).  Objects paired by none are not returned; the caller counts them."""
    pairs, ua, ub = [], set(a.index), set(b.index)
    for suffix in ("__ls_id", "__objid"):
        ca = next((c for c in a.columns if c.endswith(suffix) and c in b.columns), None)
        if not ca:
            continue
        x = a.loc[sorted(ua), [ca]].dropna()
        y = b.loc[sorted(ub), [ca]].dropna()
        x, y = x[~x[ca].duplicated(keep=False)], y[~y[ca].duplicated(keep=False)]
        m = x.reset_index().merge(y.reset_index(), on=ca, suffixes=("_a", "_b"))
        for ia, ib in zip(m["index_a"], m["index_b"]):
            pairs.append((ia, ib))
        ua -= set(m["index_a"])
        ub -= set(m["index_b"])
    if ua and ub:
        from astropy.coordinates import SkyCoord
        import astropy.units as u

        ia_l, ib_l = sorted(ua), sorted(ub)
        ca = SkyCoord(a.loc[ia_l, "ra"].to_numpy(float) * u.deg, a.loc[ia_l, "dec"].to_numpy(float) * u.deg)
        cb = SkyCoord(b.loc[ib_l, "ra"].to_numpy(float) * u.deg, b.loc[ib_l, "dec"].to_numpy(float) * u.deg)
        j, s, _ = ca.match_to_catalog_sky(cb)
        back, _, _ = cb.match_to_catalog_sky(ca)
        for n, (jj, ss) in enumerate(zip(j, s.arcsec)):
            if ss <= arcsec and back[jj] == n:
                pairs.append((ia_l[n], ib_l[jj]))
    return pd.DataFrame(pairs, columns=["ia", "ib"])


# ------------------------------------------------- item 5: the Gaia partners (PREREG section 5, item 5)
def partner_counts(a: pd.DataFrame, b: pd.DataFrame, pairs: pd.DataFrame) -> dict:
    """Item 5 counts for one region and one variant: ``a`` and ``b`` are the whole classified files of the DR3 base and the variant, ``pairs`` their identity pairs (``pair_objects``).
    ``base_partner`` / ``variant_partner``: objects with a Gaia partner (a non-empty ``gaia_dr3__source_id``); ``partner_lost``: paired objects that have one in the base and none
    in the variant (for arm A these are the DR3 partners with no ``gaia_source`` row in DR4); ``partner_gained``: the other way round; ``arm_b_partner``: variant objects whose
    partner is a row that arm B added (not in ``gaia_source``).  A missing column gives ``None``, never zero.  The false-association rate of a shifted list (item 5, third part)
    needs the raw variant files of ``measure_association.py`` and is not measured here."""
    if PARTNER_ID not in a.columns or PARTNER_ID not in b.columns:
        return {"n_base": len(a), "n_variant": len(b), "base_partner": None, "variant_partner": None, "partner_lost": None, "partner_gained": None, "arm_b_partner": None}
    ha, hb = a[PARTNER_ID].notna().to_numpy(), b[PARTNER_ID].notna().to_numpy()
    pa, pb = ha[pairs.ia.to_numpy()], hb[pairs.ib.to_numpy()]
    arm_b = int((pd.to_numeric(b[ARM_B_FLAG], errors="coerce").fillna(0).to_numpy() == 1)[hb].sum()) if ARM_B_FLAG in b.columns else None
    return {"n_base": len(a), "n_variant": len(b), "base_partner": int(ha.sum()), "variant_partner": int(hb.sum()),
            "partner_lost": int((pa & ~pb).sum()), "partner_gained": int((~pa & pb).sum()), "arm_b_partner": arm_b}


# ------------------------------------------------- the control (stored DR3 against same-day DR3)
def control_caveats(pair: pd.DataFrame, control: pd.DataFrame, col: str = "diff_pp") -> pd.DataFrame:
    """Per split (or group): the difference the Gaia swap makes (``pair``: DR4 against the same-day DR3) next to the difference the archive day alone makes (``control``: stored DR3
    against the same-day DR3).  ``caveat`` is True where the control moves the result by more than half of what the pair does (evaluation session, 2026-12-03): that group's
    conclusion then carries a reservation.  A control that does not move at all never gives a caveat."""
    m = pair[["split", col]].merge(control[["split", col]], on="split", suffixes=("_pair", "_control"))
    m["caveat"] = (m[f"{col}_control"].abs() > 0) & (m[f"{col}_control"].abs() > 0.5 * m[f"{col}_pair"].abs())
    return m


# -------------------------------------------------------------- item 6: time
def time_ratio(states: list[dict]) -> dict:
    """Per region (DR4 seconds)/(DR3 seconds) of the kept attempts of ``collect_gaia_pair.py`` (retry waits are not in them), their median, and the median ratio of the requests.
    A region where either release did not finish ``ok`` is left out and counted."""
    sec, req, with_udf, skipped = [], [], [], 0
    for st in states:
        for name, r in st.get("regions", {}).items():
            d3, d4 = r.get("DR3", {}), r.get("DR4", {})
            if not (d3.get("ok") and d4.get("ok")) or not d3.get("last_attempt_seconds"):
                skipped += 1
                continue
            sec.append(d4["last_attempt_seconds"] / d3["last_attempt_seconds"])
            if d3.get("last_attempt_requests"):
                req.append(d4["last_attempt_requests"] / d3["last_attempt_requests"])
            udf = (r.get("extras") or {}).get("cstar_udf") or {}
            if udf.get("ok") and udf.get("seconds") is not None:  # the UDF probe stands for the DR4 'cstar' product the collector now adds to every DR4 collection
                with_udf.append((d4["last_attempt_seconds"] + float(udf["seconds"])) / d3["last_attempt_seconds"])
    med = lambda v: round(float(np.median(v)), 3) if v else float("nan")  # noqa: E731
    return {"regions": len(sec), "skipped": skipped, "seconds_ratio_median": med(sec), "requests_ratio_median": med(req),
            "seconds_ratio_median_with_udf": med(with_udf), "regions_with_udf": len(with_udf)}


# --------------------------------------------------------- the adoption table
def adoption(acc: pd.DataFrame, hc: dict, trig: dict | None, axes: pd.DataFrame, timing: dict, ab: dict | None = None, explained: set | None = None, caveats: dict | None = None, nss_note: str = "") -> pd.DataFrame:
    """(da) 1-6 of the locked protocol as pass / fail / pending with the number each rests on.

    ``acc`` = ``paired_accuracy`` (b = DR4); ``hc`` = {"purity_lower84", "hc_count_dr3", "hc_count_dr4"}; ``trig`` = {"false_dr3", "false_dr4"}; ``ab`` = {"acc_diff_pp", "qso_recall_diff_pp"} or None
    (phase 2 not measured); ``explained`` = {(axis, label)} whose loss is explained by a DR4 column that does not exist (shown, not judged as a failure)."""
    rows = []
    g = {r.split: r for r in acc.itertuples()}
    a_all = g["all"]
    c1 = bool(a_all.ci_lo_pp >= LOCK["acc_ci_lower_pp"] and g["cal"].diff_pp >= LOCK["acc_group_pp"] and g["test"].diff_pp >= LOCK["acc_group_pp"]
              and not (a_all.mcnemar_p < 0.05 and a_all.broken > a_all.fixed))
    rows.append({"criterion": "1 accuracy non-inferiority", "status": "pass" if c1 else "fail",
                 "value": f"diff {a_all.diff_pp:+.3f} pp, 95% [{a_all.ci_lo_pp:+.3f}, {a_all.ci_hi_pp:+.3f}]; cal {g['cal'].diff_pp:+.3f}, test {g['test'].diff_pp:+.3f}; fixed {a_all.fixed} broken {a_all.broken} McNemar p {a_all.mcnemar_p}",
                 "threshold": f"CI lower >= {LOCK['acc_ci_lower_pp']} pp; groups >= {LOCK['acc_group_pp']} pp; no significant excess of broken"})
    ratio = hc["hc_count_dr4"] / hc["hc_count_dr3"] if hc.get("hc_count_dr3") else float("nan")
    c2 = bool(hc["purity_lower84"] >= LOCK["hc_purity_lower84"] and ratio >= LOCK["hc_count_ratio"])
    rows.append({"criterion": "2 high-confidence purity", "status": "pass" if c2 else "fail", "value": f"84% lower bound {hc['purity_lower84']:.4f}; count ratio {ratio:.4f}",
                 "threshold": f">= {LOCK['hc_purity_lower84']}; ratio >= {LOCK['hc_count_ratio']}"})
    if ab is None:
        rows.append({"criterion": "3 A/B subset (phase 2)", "status": "pending", "value": "not measured", "threshold": f"accuracy >= {LOCK['ab_acc_pp']} pp; QSO recall >= {LOCK['ab_qso_recall_pp']} pp"})
    else:
        c3 = bool(ab["acc_diff_pp"] >= LOCK["ab_acc_pp"] and ab["qso_recall_diff_pp"] >= LOCK["ab_qso_recall_pp"])
        rows.append({"criterion": "3 A/B subset (phase 2)", "status": "pass" if c3 else "fail",
                     "value": f"accuracy {ab['acc_diff_pp']:+.3f} pp; QSO recall {ab['qso_recall_diff_pp']:+.3f} pp", "threshold": f">= {LOCK['ab_acc_pp']} pp; >= {LOCK['ab_qso_recall_pp']} pp"})
    if trig is None:
        rows.append({"criterion": "4 decisive-motion false triggers", "status": "pending", "value": "not measured", "threshold": "DR4 <= DR3"})
    else:
        rows.append({"criterion": "4 decisive-motion false triggers", "status": "pass" if trig["false_dr4"] <= trig["false_dr3"] else "fail",
                     "value": f"DR3 {trig['false_dr3']}, DR4 {trig['false_dr4']}", "threshold": "DR4 <= DR3"})
    explained = explained or set()
    judged = axes[axes.judged]
    over = judged[judged.over_limit]
    unexplained = over[[(r.axis, r.label) not in explained and (r.axis, "ALL") not in explained for r in over.itertuples()]]
    small = axes[(~axes.judged) & axes["any_lost"].fillna(False).astype(bool)] if "any_lost" in axes else axes.iloc[0:0]
    small_txt = ("; NOT JUDGED (fewer than %d DR3 labels) but lost at least one: " % LOCK["axis_min_labels"] + ", ".join(f"{r.axis}:{r.label} {r.lost}/{r.n_a}" for r in small.itertuples())) if len(small) else ""
    rows.append({"criterion": "5 detailed axes", "status": "fail" if len(unexplained) else "pass",
                 "value": (f"over {LOCK['axis_loss']:.0%}: " + ", ".join(f"{r.axis}:{r.label} {r.lost_share:.1%}" for r in unexplained.itertuples())) if len(unexplained)
                 else f"{len(judged)} judged axis rows within the limit; {len(over) - len(unexplained)} explained; {int((~axes.judged).sum())} not judged (< {LOCK['axis_min_labels']} labels or column absent)",
                 "threshold": f"each judged axis loses <= {LOCK['axis_loss']:.0%} of its DR3 labels"})
    rows[-1]["value"] += small_txt
    if nss_note:  # the DR4-only non-single-star mark (A1.11): labels it makes appear are counted apart, as "new", never as a loss
        rows[-1]["value"] += " | " + nss_note
    t_plain = timing.get("seconds_ratio_median", float("nan"))
    t_udf = timing.get("seconds_ratio_median_with_udf", float("nan"))
    t = t_udf if t_udf == t_udf else t_plain  # the judged number is the production cost: the DR4 answer plus the C* product the collector adds (the probe's seconds)
    rows.append({"criterion": "6 collection time", "status": "pass" if t <= LOCK["time_ratio"] else "fail",
                 "value": f"seconds ratio median {t} (DR4 + C* UDF product; DR4 base alone {t_plain}); requests ratio median {timing.get('requests_ratio_median')}; regions {timing.get('regions')} (skipped {timing.get('skipped')})",
                 "threshold": f"<= {LOCK['time_ratio']}"})
    for row in rows:  # a group whose control moved by more than half of the pair carries a reservation next to its number; the status is not changed by it
        groups = (caveats or {}).get(row["criterion"].split()[0], [])
        if groups:
            row["value"] += " | CAVEAT, the control (stored DR3 vs same-day DR3) exceeds half of the pair in: " + ", ".join(groups)
    out = pd.DataFrame(rows)
    gate = out.iloc[:3].status.tolist()
    out.attrs["gate_1_3"] = "DR3 stays the default" if "fail" in gate else ("pending (criterion 3 not measured)" if "pending" in gate else "criteria 1-3 pass: a default switch is result-changing and needs the user's approval")
    return out


# ---------------------------------------------------------------- readers
def _read_regions(path: Path, group: str | None = None) -> pd.DataFrame:
    t = pd.read_csv(path)
    return t[t.group == group].reset_index(drop=True) if group else t


def _truth_probs(ab_out: Path, variant: str) -> pd.DataFrame:
    return pd.read_csv(ab_out / f"truth_probs_{variant}.csv.gz", low_memory=False)


def _states(pair: Path) -> list[dict]:
    return [json.loads(p.read_text()) for p in sorted(pair.glob("**/collection_state.json"))]


def gaia_diagnostics(pair: Path, regions: pd.DataFrame) -> pd.DataFrame:
    """Item 7: per region the Gaia source counts of both releases and, for DR4, the null share and median of ``tentative_parallax_bias``, the ``astrometry_origin`` composition
    and the ``unreliable_astrometry`` share (columns that are absent are left empty, never filled)."""
    rows = []
    for r in regions.itertuples():
        d3, d4 = pd.read_csv(_gaia_file(pair / r.name / "dr3"), low_memory=False), pd.read_csv(_gaia_file(pair / r.name / "dr4"), low_memory=False)
        row = {"region": r.name, "n_dr3": len(d3), "n_dr4": len(d4), "ratio": round(len(d4) / len(d3), 3) if len(d3) else float("nan")}
        if "tentative_parallax_bias" in d4:
            b = pd.to_numeric(d4.tentative_parallax_bias, errors="coerce")
            row["bias_null_share"], row["bias_median_mas"] = round(float(b.isna().mean()), 4), round(float(b.median()), 4)
        if "astrometry_origin" in d4:
            row["astrometry_origin"] = json.dumps(d4.astrometry_origin.astype(str).value_counts().to_dict(), sort_keys=True)
        if "unreliable_astrometry" in d4:
            row["unreliable_share"] = round(float(d4.unreliable_astrometry.astype(str).str.lower().isin(["true", "1", "1.0"]).mean()), 4)
        rows.append(row)
    return pd.DataFrame(rows)


def axes_check(deep: Path, variant: str) -> None:
    cols = None
    for f in sorted((deep / f"run_{variant}").glob("*/classified_objects.csv")):
        cols = list(pd.read_csv(f, nrows=0).columns)
        break
    if cols is None:
        print("no classified_objects.csv yet")
        return
    for axis, col in AXES.items():
        print(f"{axis:16s} {col:22s} {'present' if col in cols else 'ABSENT'}")
    print("other columns that look like axes:", [c for c in cols if c.endswith("_class") or c.startswith("subclass")])


def measure(deep: Path, pair: Path, regions: pd.DataFrame, out: Path, variants: list[str], ab_tables: tuple[Path, Path] | None = None, inputs: tuple = ()) -> int:
    """Items 1-7 and the adoption table from classified variants (the ``deep`` folders ``prepare`` and ``classify`` wrote)."""
    import faint_qso_candidates as FQC
    import run_info as RI

    t0 = RI.start()
    out.mkdir(parents=True, exist_ok=True)
    deep26 = regions[regions.group == "deep26"]
    FQC.FIELDS = {r.name: (float(r.ra), float(r.dec)) for r in deep26.itertuples()}
    acc_tab = FQC.accuracy_tables(deep, variants, out)  # compare_ab_fields.py: the base row of accuracy_ece.csv is the same function
    ab_out = deep / "ab_out"
    tp = {v: _truth_probs(ab_out, v) for v in variants}
    res = {}
    for v in [x for x in variants if x != "base"]:
        res[v] = paired_accuracy(tp["base"], tp[v])
        res[v].to_csv(out / f"item1_accuracy_{v}_vs_base.csv", index=False)
    caveats: dict = {}
    if "dr3stored" in res:  # the control: what the archive day alone does, in every group
        for v in [x for x in res if x != "dr3stored"]:
            c = control_caveats(res[v], res["dr3stored"])
            c.to_csv(out / f"control_accuracy_caveats_{v}.csv", index=False)
            if v == "dr4a" and c.caveat.any():
                caveats["1"] = list(c.split[c.caveat])
    # item 2: high-confidence objects
    hc_rows = {}
    mb = FQC.matched(deep, "base")
    for v in [x for x in variants if x != "base"]:
        e = FQC.high_confidence_effect(mb, FQC.matched(deep, v))
        e.to_csv(out / f"item2_highconf_{v}_vs_base.csv", index=False)
        row = e[(e.split == "all") & (e.truth_reading == "cosmos2020")].iloc[0]
        hc_rows[v] = {"purity_lower84": float(row.purity_a_lower84), "hc_count_dr3": int(row.hc_b), "hc_count_dr4": int(row.hc_a)}
    # item 3: decisive motion
    flags = {}
    for v in variants:
        fr = []
        for r in deep26.itertuples():
            ev = pd.read_csv(deep / f"run_{v}" / r.name / "evidence.csv", usecols=["object_id", "evidence_json"], low_memory=False)
            fr.append(pd.DataFrame({"field": r.name, "object_id": ev.object_id, "fired": decisive_flags(ev.evidence_json)}))
        flags[v] = pd.concat(fr, ignore_index=True)
    trig_rows = []
    for v in variants:
        x = tp[v].merge(flags[v], on=["field", "object_id"], how="left")
        trig_rows.append({"variant": v, **false_triggers(x.t_truth, x.fired.fillna(False))})
    trig_df = pd.DataFrame(trig_rows)
    trig_df.to_csv(out / "item3_decisive_motion.csv", index=False)
    # item 4: axes (all objects of the regions, paired by identity)
    axes_all, nss_all, lc_rows, partner_rows = {}, {}, [], []
    for v in [x for x in variants if x != "base"]:
        parts = []
        for r in regions.itertuples():
            pa, pb = deep / "run_base" / r.name / "classified_objects.csv", deep / f"run_{v}" / r.name / "classified_objects.csv"
            if pa.exists() and pb.exists():
                a, b = read_classified(pa), read_classified(pb)
                p = pair_objects(a, b)
                partner_rows.append({"variant": v, "group": r.group, "region": r.name, **partner_counts(a, b, p)})
                A1, B1 = a.loc[p.ia].reset_index(drop=True), b.loc[p.ib].reset_index(drop=True)
                parts.append((A1, B1, len(a) - len(p), len(b) - len(p)))
                lc_rows.append({"variant": v, "group": r.group, "region": r.name, "paired": len(A1), "primary_changed": int((A1.primary_class != B1.primary_class).sum())})
        if parts:
            A, B = pd.concat([x[0] for x in parts], ignore_index=True), pd.concat([x[1] for x in parts], ignore_index=True)
            axes_all[v] = axis_changes(A, B)
            axes_all[v].to_csv(out / f"item4_axes_{v}_vs_base.csv", index=False)
            nss_all[v] = nss_mark_changes(A, B)  # A1.11: the labels the DR4 non-single-star mark makes appear, counted apart ("새로 생김")
            nss_all[v].to_csv(out / f"item4b_nss_mark_{v}_vs_base.csv", index=False)
            pd.DataFrame([{"variant": v, "paired": len(A), "only_base": sum(x[2] for x in parts), "only_variant": sum(x[3] for x in parts),
                           "primary_changed": int((A.primary_class != B.primary_class).sum())}]).to_csv(out / f"item1_label_changes_{v}.csv", index=False)
    if partner_rows:  # item 5: the Gaia partners per region, and summed per variant and group
        pr = pd.DataFrame(partner_rows)
        pr.to_csv(out / "item5_gaia_partners_by_region.csv", index=False)
        num = ["n_base", "n_variant", "base_partner", "variant_partner", "partner_lost", "partner_gained", "arm_b_partner"]
        # min_count=1: a column no region of a variant has (``arm_b_partner`` of arm A) stays empty instead of 0, and one variant's gap does not drop the column of the others
        pr.groupby(["variant", "group"], as_index=False)[num].sum(min_count=1).to_csv(out / "item5_gaia_partners.csv", index=False)
    if lc_rows:  # label changes by group, and the control next to them
        lc = pd.DataFrame(lc_rows).groupby(["variant", "group"], as_index=False)[["paired", "primary_changed"]].sum()
        lc.to_csv(out / "item1_label_changes_by_group.csv", index=False)
        if "dr3stored" in set(lc.variant):
            c = lc[lc.variant == "dr3stored"].set_index("group").primary_changed
            lc["control_changed"] = lc.group.map(c)
            lc["caveat"] = (lc.control_changed > 0) & (lc.control_changed > 0.5 * lc.primary_changed)
            lc[lc.variant != "dr3stored"].to_csv(out / "control_label_caveats.csv", index=False)
    # items 6 and 7
    timing = time_ratio(_states(pair))
    (out / "item6_time.json").write_text(json.dumps(timing, indent=1))
    gaia_diagnostics(pair, regions).to_csv(out / "item7_gaia_diagnostics.csv", index=False)
    ab = None
    if ab_tables:
        a, b = (pd.read_csv(p, low_memory=False) for p in ab_tables)
        ab = {"acc_diff_pp": float(paired_accuracy(a, b).set_index("split").loc["all", "diff_pp"]), "qso_recall_diff_pp": paired_recall(a, b)["diff_pp"]}
    if "dr4a" in res:
        t = trig_df.set_index("variant")
        table = adoption(res["dr4a"], hc_rows["dr4a"], {"false_dr3": int(t.loc["base", "false"]), "false_dr4": int(t.loc["dr4a", "false"])}, axes_all.get("dr4a", pd.DataFrame(columns=["axis", "label", "judged", "over_limit", "lost_share"])), timing, ab, caveats=caveats,
                         nss_note=nss_note(nss_all["dr4a"]) if "dr4a" in nss_all else "")
        table.to_csv(out / "adoption_table.csv", index=False)
        (out / "adoption_gate.txt").write_text(table.attrs["gate_1_3"] + "\n")
        print(table.to_string(index=False))
        print("gate (1)-(3):", table.attrs["gate_1_3"])
    RI.write(out, inputs=list(inputs), t0=t0, note="Gaia DR3 / DR4 paired comparison (PREREG_DR4_PAIRED_2026-12-03.md)", status="ok")
    print(acc_tab.to_string(index=False))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("prepare", "classify", "measure", "axes-check"):
        p = sub.add_parser(name)
        p.add_argument("--deep", type=Path, required=True)
        if name in ("prepare", "measure"):
            p.add_argument("--pair", type=Path, required=True)
        if name != "axes-check":
            p.add_argument("--regions", type=Path, required=True)
            p.add_argument("--variants", default="base,dr4a,dr4b,dr3stored")
        else:
            p.add_argument("--variant", default="base")
        if name == "classify":
            p.add_argument("--jobs", type=int, default=1)
        if name == "measure":
            p.add_argument("--out", type=Path, required=True)
            p.add_argument("--ab-tables", type=Path, nargs=2, metavar=("DR3_TRUTH_PROBS", "DR4_TRUTH_PROBS"))
    a = ap.parse_args()
    if a.cmd == "axes-check":
        axes_check(a.deep, a.variant)
        return 0
    regions = _read_regions(a.regions)
    variants = [v for v in a.variants.split(",") if v]
    unknown = [v for v in variants if v not in VARIANTS]
    if unknown:
        print(f"unknown variants {unknown}", file=sys.stderr)
        return 2
    if a.cmd == "prepare":
        for v in variants:
            for r in regions.itertuples():
                make_variant_raw(a.deep, a.pair, r.name, v)
        return 0
    if a.cmd == "classify":
        for v in variants:
            classify_variant(a.deep, regions, v, a.jobs)
        return 0
    return measure(a.deep, a.pair, regions, a.out, variants, tuple(a.ab_tables) if a.ab_tables else None, inputs=(a.regions, *(a.ab_tables or ())))


if __name__ == "__main__":
    raise SystemExit(main())
