"""The train / calibration / test split of the benchmarks, frozen on a stable object key (2.62.15, task "서"; design ``SPLIT_KEY_DESIGN_2026-11-28.md``, option B).

Before: the split of an object was ``SHA-256(salt + benchmark_id)`` (first 8 hex digits mod 10: 0-5 train, 6-7 calibration, 8-9 test), and ``benchmark_id`` is the ROW NUMBER of the
list its builder wrote (``TRD000001`` ...).  Deleting or adding one object of a rebuilt list renumbers everything behind it and moves about half of the objects behind it to another split
(measured: 5,563 of 9,999 SDSS objects when row 100 is deleted; ``results_2026-11-28/delete_one_row.csv``).  Keying the hash on the object's own identifier instead (option A) would move 55-59 %
of the objects, so every benchmark number and the fusion weights fitted on the old train split would have to be redone.

Now (option B): ``split_frozen.csv`` (committed) lists, per table, the STABLE key of every object that was in the table when the split was frozen (``specobjid``, ``desi_targetid``,
``external_id``: the survey's own identifier) and the split it had under the old rule.  A lookup finds the split by the stable key, whatever ``benchmark_id`` the row has now.  An object
that is not in the file (a new object) gets the hash rule applied to its stable key (``SHA-256(salt + key)``, same function and same salt as before), which does not depend on the order
or the number of rows.  So

* the split of every object that existed at the freeze is the old split, **0 objects move** (``freeze_splits.py --verify`` proves it on the committed tables; ``test_frozen_split.py`` pins it),
  and every benchmark number, the fusion weights and the colour reference set stay as they are;
* shuffling the rows, renumbering ``benchmark_id`` or adding / deleting rows leaves the split of every other object unchanged (``test_frozen_split.py``);
* a table that is rebuilt with other rows is protected twice: the SHA-256 manifest of the tables (2.62.7) and this lookup.

``assign(frame, table)`` is for a frame that has the stable key column (``validate_catalog_truth.py``); ``splitter(table)`` returns ``f(benchmark_id) -> split`` for scripts whose input only has
``benchmark_id`` (the Gaia feature files of ``Classifier``): it reads the committed truth table of that benchmark to find the stable key, and stops on an id the table does not have (no
silent fallback to the row-number hash: that is the failure this module exists to remove).

Stable ids that never were row numbers (``cell:<n>`` of the sky benchmark, ``DIVERSE_<hash>`` of the star diversity set) are not in ``TABLES``: they keep the plain hash function ``hash_split``.
"""

from __future__ import annotations

import hashlib
from functools import lru_cache
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
V2 = HERE.parents[1]
import sys  # noqa: E402

sys.path.insert(0, str(V2 / "benchmark"))
import int_keys  # noqa: E402  (2.62.21)

FROZEN = HERE / "split_frozen.csv"
NAMES = ("train", "calibration", "test")

# table -> (truth file relative to v2/, salt of the old rule, stable key column).  Only the tables whose consumer splits them by a row-number benchmark_id.  (``lamost_star_external`` is not
# split by its consumer, every row is predicted; ``desi_fusion`` is all train; ``sdss_sky`` splits by sky cell; ``star_diverse`` ids are hashes of source:id already.)
TABLES = {
    "sdss_ground_truth": ("benchmark/truth_data/ground_truth.csv", "", "specobjid"),
    "desi_external_truth": ("benchmark/desi_external/truth.csv", "", "desi_targetid"),
    "radio_xray_truth": ("benchmark/radio_xray_truth/ground_truth.csv", "", "specobjid"),
    "star_truth": ("Classifier/star_truth.csv", "star-wd:", "specobjid"),
    "wd_subtype_truth": ("Classifier/wd_subtype_truth.csv", "wd-subtype:", "external_id"),
}


def hash_split(text: str) -> str:
    """The split of one string: ``SHA-256`` first 8 hex digits mod 10 (< 6 train, < 8 calibration, else test) -- the rule of ``validate_catalog_truth.split_for``."""
    x = int(hashlib.sha256(text.encode()).hexdigest()[:8], 16) % 10
    return "train" if x < 6 else ("calibration" if x < 8 else "test")


def key_strings(column: pd.Series) -> pd.Series:
    """The stable key as text: integers without a decimal point (a column with a missing value is read as float), text unchanged.  A missing key is an error: no split for it."""
    if column.isna().any():
        raise ValueError(f"{int(column.isna().sum())} objects have no stable key ({column.name}); they cannot be frozen")
    # an integer key read as float loses digits above 2**53: 4,199 of the 4,795 DESI targetids change through float (2.62.15 review), and the changed key would silently miss the
    # frozen file and get the hash rule of another key.  The tables are read as integers today; a frame that arrives as float is refused instead of being rounded.
    # 2.62.21: the rule is the shared one of benchmark/int_keys.py.  A float column is held to it whatever its name; text only for the 64-bit keys
    # (specobjid, desi_targetid): the wd_subtype key external_id is a name (J000416.52+153146.9), text by design.
    numeric = pd.api.types.is_float_dtype(column) or pd.api.types.is_integer_dtype(column)
    bad = int_keys.problems(column.to_frame(), keys=(str(column.name),)) if numeric or int_keys.key_columns(column.to_frame()) else []
    if bad:
        raise ValueError(f"{column.name} was read as float or holds numbers that went through float: {'; '.join(bad)}")

    def one(v):
        if isinstance(v, float) and v.is_integer():
            return str(int(v))
        return str(v)

    return column.map(one)


@lru_cache(maxsize=None)
def _frozen(path: str) -> dict:
    t = pd.read_csv(path, dtype=str, keep_default_na=False)
    out: dict[str, dict[str, str]] = {}
    for table, key, split in zip(t.table, t.key, t.split):
        out.setdefault(table, {})[key] = split
    return out


def frozen(path: Path | str | None = None) -> dict:
    """``{table: {stable key: split}}`` of the committed ``split_frozen.csv`` (or of ``path``)."""
    return _frozen(str(path or FROZEN))


def assign(frame: pd.DataFrame, table: str, path: Path | str | None = None) -> pd.Series:
    """The split of every row of ``frame`` (same index): the frozen split of its stable key, or ``hash_split(salt + key)`` for an object the freeze has not seen."""
    _, salt, key_col = TABLES[table]
    if key_col not in frame:
        raise KeyError(f"{table}: the frame has no stable key column {key_col!r}")
    keys = key_strings(frame[key_col])
    if keys.duplicated().any():
        raise ValueError(f"{table}: the stable key {key_col} is not unique ({int(keys.duplicated().sum())} duplicates)")
    known = frozen(path).get(table, {})
    return pd.Series([known.get(k) or hash_split(salt + k) for k in keys], index=frame.index, name="split")


def table_for_path(path: Path | str) -> str | None:
    """The registered table whose truth file is ``path`` (resolved), else ``None`` (a truth file the registry does not know)."""
    p = Path(path).resolve()
    for name, (rel, _, _) in TABLES.items():
        if p == (V2 / rel).resolve():
            return name
    return None


def splitter(table: str, truth_csv: Path | str | None = None, path: Path | str | None = None):
    """``f(benchmark_id) -> split`` for the table, from the committed truth file (``truth_csv`` overrides the path; for tests).  An id the file does not have is an error."""
    rel, _, _ = TABLES[table]
    truth = pd.read_csv(truth_csv or V2 / rel, low_memory=False)
    split = assign(truth, table, path)
    by_id = dict(zip(truth.benchmark_id.astype(str), split))

    def f(bid):
        try:
            return by_id[str(bid)]
        except KeyError:
            raise KeyError(f"benchmark_id {bid!r} is not in {truth_csv or rel}: the features and the truth table disagree (the split is looked up by the stable key of the truth row)") from None

    return f


def lazy_splitter(table: str):
    """``splitter(table)`` that reads the truth file at the first call, not at import (a script can be imported where the file is not needed)."""
    cache: list = []

    def f(bid):
        if not cache:
            cache.append(splitter(table))
        return cache[0](bid)

    return f
