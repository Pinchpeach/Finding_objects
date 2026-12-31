"""Reading a results table without Qt (2.74.0, moved out of qt_app.py): for the windows and for the command for other programs (v2/find.py)."""

from __future__ import annotations

import importlib.util

import pandas as pd

from app_paths import v2_root


def read_results(path) -> pd.DataFrame:
    """The results table with every identifier column as text (2.65.0).  ``pd.read_csv`` without a dtype turned a 64-bit identifier column with a missing value into float64, which
    loses the last digits (Gaia 3902903753300361600 -> 3.9029037533003617e+18); the table then showed them wrongly and the Export wrote them in that form.  The pipeline's own stages
    read them as text since 2.23.0 (``Preprocess/table_io.py``, the same identifier list); LAMOST ``ObsID`` is read as text here as well.
    """
    spec = importlib.util.spec_from_file_location("v2_table_io", v2_root() / "Preprocess" / "table_io.py")
    tio = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tio)
    head = pd.read_csv(path, nrows=0).columns
    extra = {c: str for c in head if str(c).split("__")[-1].lower() == "obsid"}
    return tio.read_table(path, dtype=extra)
