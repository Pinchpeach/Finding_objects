"""CSV reading that keeps catalogue identifiers exact (2.23.0).

Gaia source_id, SDSS objID / specObjID, PS1 objID, Legacy Surveys ls_id and
DESI TARGETID are 64-bit integers.  Read as float64 they lose their last
digits (3902903753300361600 -> 3.9029037533003617e+18 -> ...728), so every
stage reads these columns as text.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

# Column (or the part after "<catalog>__") that holds a 64-bit identifier.
ID_NAMES = {
    "catalog_object_id",
    "source_id",
    "objid",
    "specobjid",
    "bestobjid",
    "targetid",
    "ls_id",
    "parent_object_id",
    "object_id",
    "designation",
}


def id_columns(columns) -> list[str]:
    return [c for c in columns if str(c).split("__")[-1].lower() in ID_NAMES]


def read_table(path, **kwargs) -> pd.DataFrame:
    """``pd.read_csv`` with identifier columns as text.  ``str`` (object), not
    pandas "string": missing values stay NaN, which the rules test as "nan"."""
    path = Path(path)
    head = pd.read_csv(path, nrows=0).columns
    dtype = {c: str for c in id_columns(head)}
    dtype.update(kwargs.pop("dtype", None) or {})
    kwargs.setdefault("low_memory", False)
    return pd.read_csv(path, dtype=dtype, **kwargs)


# ------------------------------------------------------------------------------------------------------ writing (2.69.1)
# The stage tables are ~2,300 columns wide; pandas' writer formats float columns through numpy (Dragon4) and walks the
# frame in chunks of 100000 / n_columns rows, which made writing ~65 % of the compute time of a dense cone (1,763
# objects: 9.4 of 14.4 s; WORK_REPORT_2026-12-21_native.md).  ``write_table`` writes the bytes of
# ``df.to_csv(path, index=False)`` through the optional compiled module ``fo_native`` (v2/native, Rust) and falls back
# to pandas whenever the module is missing, switched off (V2_NATIVE=0) or the table holds something it does not take.

NATIVE_ENV = "V2_NATIVE"
_NATIVE_TEXT_DTYPES = (
    pd.StringDtype,
    pd.BooleanDtype,
    pd.Int8Dtype, pd.Int16Dtype, pd.Int32Dtype, pd.Int64Dtype,
    pd.UInt8Dtype, pd.UInt16Dtype, pd.UInt32Dtype, pd.UInt64Dtype,
)  # fmt: skip


def native_module():
    """``fo_native`` when it is importable and not switched off (``V2_NATIVE=0``), else None."""
    import os

    if os.environ.get(NATIVE_ENV, "1").strip() == "0":
        return None
    try:
        import fo_native
    except ImportError:
        return None
    return fo_native


def _text(values, mask) -> list[str]:
    # pandas hands the csv module these objects with na_rep "" in the masked places; the csv module writes a str as it
    # is and str(value) for anything else (int, bool, numpy scalars).
    return ["" if m else (v if isinstance(v, str) else str(v)) for v, m in zip(values, mask)]


def _native_columns(df: pd.DataFrame):
    """Per column a float64 array or the list of texts pandas would write; None when a column is not covered."""
    import numpy as np

    if isinstance(df.columns, pd.MultiIndex) or not all(isinstance(c, str) for c in df.columns):
        return None
    cols = []
    for j in range(df.shape[1]):
        s = df.iloc[:, j]
        dt = s.dtype
        if isinstance(dt, np.dtype):
            if dt == np.float64:  # pandas: values.astype(str) with NaN -> ""
                cols.append(np.ascontiguousarray(s.to_numpy()))
            elif dt.kind in "iub":  # pandas: np.array(values, dtype=object); never missing
                cols.append([str(v) for v in s.tolist()])
            elif dt == object:  # pandas: np.array(values, dtype=object) with isna -> ""
                vals = s.to_numpy()
                cols.append(_text(vals.tolist(), pd.isna(vals).tolist()))
            else:
                return None
        elif isinstance(dt, _NATIVE_TEXT_DTYPES):  # pandas: values.astype(object) with isna -> ""
            arr = s.array
            cols.append(_text(np.asarray(arr.astype(object)).tolist(), pd.isna(arr).tolist()))
        else:
            return None
    return cols


def write_table(df: pd.DataFrame, path) -> str:
    """Write ``df`` as ``df.to_csv(path, index=False)`` would, byte for byte.  Returns "native" or "pandas" (the
    route taken).  Only plain ``.csv`` paths take the compiled route (pandas infers compression from other suffixes)."""
    import os

    mod = native_module()
    if mod is not None and str(path).lower().endswith(".csv") and df.shape[1] > 0:
        cols = _native_columns(df)
        if cols is not None:
            try:
                if mod.write_csv(str(path), list(df.columns), cols, os.linesep):
                    return "native"
            except (ValueError, TypeError, BufferError):
                pass
    df.to_csv(path, index=False)
    return "pandas"


_PLAIN_TYPES = frozenset({str, float, int, bool, type(None)})  # values pandas' maybe_box_native returns unchanged


def records(df: pd.DataFrame) -> list[dict]:
    """``df.to_dict("records")``: the same dicts (keys, their order, the values and the values' types), built column by
    column (2.69.1).  pandas makes a tuple per row (``itertuples``), a dict from it, and then boxes the object and
    extension columns cell by cell; on a 1,763 x 2,352 classifier table that took 0.9 s, and the Classifier and
    host_groups build it three times per run.  Here each column is converted once, the way ``itertuples`` reads it
    (``ndarray.item`` for numpy columns, iteration for extension arrays), and ``maybe_box_native`` runs only on an object or
    extension column holding something it would change; the compiled module (V2_NATIVE) builds the dicts, reading float64
    columns straight from their buffers.  Non-unique or no columns: pandas itself."""
    import numpy as np

    try:
        from pandas.api.extensions import ExtensionDtype
        from pandas.core.dtypes.cast import maybe_box_native
    except ImportError:  # a pandas without these names: its own method
        return df.to_dict("records")
    if df.shape[1] == 0 or not df.columns.is_unique:
        return df.to_dict("records")
    mod = native_module()
    native = mod is not None and hasattr(mod, "records")
    names = df.columns.tolist()
    cols = []
    for k, dtype in enumerate(df.dtypes.values):
        vals = df.iloc[:, k]._values  # what itertuples iterates
        if native and isinstance(vals, np.ndarray) and vals.dtype == np.float64:
            cols.append(np.ascontiguousarray(vals))
            continue
        lst = vals.tolist() if isinstance(vals, np.ndarray) else list(vals)
        if (dtype == np.dtype(object) or isinstance(dtype, ExtensionDtype)) and not set(map(type, lst)) <= _PLAIN_TYPES:
            lst = [maybe_box_native(v) for v in lst]
        cols.append(lst)
    if native:
        return mod.records(names, cols, len(df))
    return [dict(zip(names, row)) for row in zip(*cols)]
