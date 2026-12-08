"""The cross-validation folds of the benchmark train split: ONE definition (A3, evaluation-session decision 2026-12-06/07).

Two users cut folds with the same recipe, so there is exactly one function: the out-of-fold labels of the published-quasar-list measurement (M2,
``lowlat_qso/PLAN_M2_PUBLISHED_QSO_LISTS_2026-12-06.md`` section 5, revision 2) and the 5-fold cross-validation of DR4 PREREG section 3.6.  Neither
reimplements it, so a difference between their folds cannot come from the recipe.

What is shared is the function, the seed and the rule.  The FOLDS are the same only when the train set they are cut on is the same set, and here it is not:
M2 cuts them on the train split of ``sdss_sky/manifest.csv`` (5,848 ids, ``folds_digest`` abc89ba4...), section 3.6 on the train split of the coarse benchmark
manifest that ``validate_catalog_truth.py`` rebuilds from ``truth_data/ground_truth.csv`` (5,951 ids, ``folds_digest`` 954eeb5d...).  The two manifests have no
``benchmark_id`` in common (checked at commit abcea77: 0 ids shared, in train and in all rows), so the two sets of folds are different folds made from one recipe and are
not matched object by object.  The full digests are in ``gaia_dr4/results_criteria_values_2026-12-07/README.md`` section 16.10 and in the M2 plan section 8.

    folds = assign_folds(ids, classes)            # K = 5, seed 20261206 (PREREG section 3.6: "K = 5, fixed seed 20261206")

Rules (fixed here, before any DR4 value or M2 list was looked at):
  * the objects are ordered by ``benchmark_id`` (string order), never by the order the caller happens to hold them: the same set of objects gives the same
    folds whatever the row order, and the order of the arrays handed in is not an input;
  * stratified by class: inside each class the members are ranked by ``sha256("<SEED>|<class>|<benchmark_id>")`` and the j-th member of that ranking goes to fold ``j % K``.
    Why a seeded hash and not ``numpy.random.default_rng(SEED).permutation``: the stream of a numpy ``Generator`` is not guaranteed to stay the same between numpy versions, and
    the folds are a record that two measurements (and CI on another machine) must reproduce exactly; a SHA-256 ranking has no state, no library dependence and no dependence on
    the order in which the objects are held.  A class is ranked on its own (its name is in the hash), so adding or removing ANOTHER class leaves its folds unchanged.  The folds
    of a class DO depend on which members of that class are in the set (the j-th place of the ranking moves when a member is added or removed): see ``train_folds``;
    fold sizes inside a class differ by at most one;
  * a class with fewer than K members is refused (a fold would miss the class), duplicate ids are refused, a missing class is refused.

The set the folds are cut on is the COMPLETE train split of the benchmark manifest, never a filtered subset ("has a DR4 match", "has a position in the list"): ``train_folds``
does that, and a user that needs a subset selects from its result.  Cutting the folds on a subset would give each user different folds as soon as the two subsets differ.

``reject_split_ids`` is the guard of the evaluation session's second condition: a tool that is allowed to read train (and calibration, for the choice of C) rows only must
fail when an id of the test split, or an id that no split table knows, is handed to it.
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterable, Sequence

import numpy as np
import pandas as pd

SEED = 20261206  # PREREG_DR4_CRITERIA section 3.6 ("fixed seed 20261206"), the same seed as every bootstrap of that PREREG
K = 5


def _missing(x) -> bool:
    return x is None or (isinstance(x, float) and np.isnan(x)) or str(x) == "" or str(x).lower() in {"nan", "none"}


def assign_folds(ids: Sequence, classes: Sequence, k: int = K, seed: int = SEED) -> pd.DataFrame:
    """Fold index (0 .. k-1) of every object: columns ``benchmark_id``, ``truth_class``, ``fold``, sorted by ``benchmark_id``."""
    if k < 2:
        raise ValueError(f"k must be at least 2, got {k}")
    ids = [str(i) for i in ids]
    classes = list(classes)
    if len(ids) != len(classes):
        raise ValueError(f"{len(ids)} ids but {len(classes)} classes")
    if len(set(ids)) != len(ids):
        dup = pd.Series(ids)[pd.Series(ids).duplicated()].unique()[:5].tolist()
        raise ValueError(f"duplicate benchmark_id (first: {dup})")
    if any(_missing(c) for c in classes):
        raise ValueError("an object has no class")
    frame = pd.DataFrame({"benchmark_id": ids, "truth_class": [str(c) for c in classes]}).sort_values("benchmark_id", kind="stable").reset_index(drop=True)
    fold = np.full(len(frame), -1, dtype=int)
    for cls in sorted(frame["truth_class"].unique()):
        rows = np.flatnonzero((frame["truth_class"] == cls).to_numpy())
        if len(rows) < k:
            raise ValueError(f"class {cls} has {len(rows)} objects, fewer than k = {k}")
        keys = [hashlib.sha256(f"{seed}|{cls}|{frame['benchmark_id'].iat[r]}".encode("utf-8")).digest() for r in rows]
        for j, p in enumerate(sorted(range(len(rows)), key=keys.__getitem__)):
            fold[rows[p]] = j % k
    frame["fold"] = fold
    return frame


def train_folds(manifest: pd.DataFrame, k: int = K, seed: int = SEED) -> pd.DataFrame:
    """Folds of every ``split == "train"`` row of a benchmark manifest (columns ``benchmark_id``, ``truth_class``, ``split``): the one call both users make.  Select the
    objects you need from the result AFTER this call (a subset passed to ``assign_folds`` directly would shift the ranking inside every class)."""
    need = {"benchmark_id", "truth_class", "split"}
    if not need <= set(manifest.columns):
        raise ValueError(f"manifest lacks {sorted(need - set(manifest.columns))}")
    tr = manifest[manifest["split"].astype(str) == "train"]
    if tr.empty:
        raise ValueError("manifest has no train rows")
    return assign_folds(tr["benchmark_id"], tr["truth_class"], k=k, seed=seed)


def folds_digest(folds: pd.DataFrame) -> str:
    """SHA-256 of the ``benchmark_id,fold`` lines in ``benchmark_id`` order: the two users (M2 and PREREG 3.6) record it so that identical folds are checkable."""
    f = folds.sort_values("benchmark_id", kind="stable")
    text = "".join(f"{i},{int(k)}\n" for i, k in zip(f["benchmark_id"], f["fold"]))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def reject_split_ids(ids: Iterable, split_table: pd.DataFrame, forbidden: Sequence[str] = ("test",), allowed: Sequence[str] | None = None) -> None:
    """Raise ``ValueError`` when an id belongs to a forbidden split (default ``test``) or to no split at all.

    ``split_table``: columns ``benchmark_id`` and ``split`` (the ``benchmark_manifest.csv`` / ``manifest.csv`` of a benchmark).  ``allowed`` (optional) is the complete list of
    splits the caller may read; any other split is refused as well.  An id the table does not list is refused too: it cannot be vouched for as non-test."""
    table = split_table.drop_duplicates("benchmark_id").set_index(split_table.drop_duplicates("benchmark_id")["benchmark_id"].astype(str))["split"].astype(str)
    got = pd.Series([str(i) for i in ids], dtype=object)
    where = got.map(table)
    unknown = got[where.isna()]
    if len(unknown):
        raise ValueError(f"{len(unknown)} id(s) are in no split table, e.g. {unknown.iloc[:5].tolist()}")
    bad = got[where.isin(list(forbidden))]
    if len(bad):
        raise ValueError(f"{len(bad)} id(s) belong to a forbidden split {tuple(forbidden)}, e.g. {bad.iloc[:5].tolist()}")
    if allowed is not None:
        off = got[~where.isin(list(allowed))]
        if len(off):
            raise ValueError(f"{len(off)} id(s) are outside the allowed splits {tuple(allowed)}, e.g. {off.iloc[:5].tolist()}")
