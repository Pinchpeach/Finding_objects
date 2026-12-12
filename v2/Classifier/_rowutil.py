"""Row-access helpers shared by the sub-class classifier and the axes.

The Classifier modules are loaded by file path (``importlib``) from the
controllers, the pipeline, the benchmarks and the tests, not imported as a
package, so each consumer executes this small file itself (three lines, as
it did for ``simbad_otypes.py`` before).  The part worth sharing, the SIMBAD
otype hierarchy with its cached table, is loaded once per process by
``load`` and kept in ``sys.modules``.
"""

from __future__ import annotations
import importlib.util
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def load(name: str, path: Path):
    """The module at ``path`` (absolute), executed once per process (cached as ``name``)."""
    m = sys.modules.get(name)
    if m is not None and getattr(m, "__file__", None) == str(path):
        return m
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    sys.modules[name] = m
    return m


OTYPES = load("v2_simbad_otypes", ROOT / "simbad_otypes.py")


def num(row, *keys):
    """First finite float among ``keys``, else None (missing / NaN / text)."""
    for k in keys:
        try:
            x = float(row.get(k))
        except Exception:
            continue
        if math.isfinite(x):
            return x
    return None


def text(row, key):
    """Stripped string, or None for a missing / empty / "nan" value.  Unlike
    ``clean_text`` it keeps "None" and "<NA>" (the axes' historical rule)."""
    v = row.get(key)
    if v is None:
        return None
    v = str(v).strip()
    return None if not v or v.lower() == "nan" else v


def clean_text(row, *keys):
    """First non-empty string among ``keys``; NaN, "nan", "none" and "<NA>" count as missing."""
    for k in keys:
        v = row.get(k)
        if v is None or (isinstance(v, float) and v != v):
            continue
        s = str(v).strip()
        if s and s.lower() not in {"nan", "none", "<na>"}:
            return s
    return None


def flag(row, key):
    """Boolean catalogue flag: True / "1" / "1.0" / "true" / "t" / "yes"."""
    v = row.get(key)
    if v is None:
        return False
    if isinstance(v, bool):
        return v
    return str(v).strip().lower() in {"1", "1.0", "true", "t", "yes"}


_ABSENT = object()

# The C10 fill (``Preprocess/wise_fill.py``, opt-in ``V2_WISE_FILL``) runs at the top of stage 3, after stage 2 made the harmonised ``std_mag__wise_*`` from the AllWISE columns.
# For an object with no AllWISE row it writes W1 / W2 (Vega) into ``allwise__W1mag`` / ``allwise__W2mag`` and marks the row ``wise_photometry_source = LS_FORCED_UNWISE_FILL``;
# the harmonised column of that row stays empty.  The Classifier readers of W1 / W2 read the harmonised column and, when it is present but empty, stop ("a missing value stays
# missing", as ``subclass._mag``), so they never saw the fill.  ``filled_wise_vega`` is the one place that reads it, and only for a row the fill marked: every other row, and the
# default run (no marker column at all), gets exactly what it got before.  The two constants are the ones ``wise_fill.SOURCE_COLUMN`` / ``SOURCE_VALUE`` write (a test pins them;
# this module cannot import Preprocess/, the Classifier files are loaded by path on their own).
WISE_FILL_SOURCE_COLUMN = "wise_photometry_source"
WISE_FILL_SOURCE = "LS_FORCED_UNWISE_FILL"
WISE_FILL_BANDS = (1, 2)  # the bands the fill writes; it never writes W3 / W4


def filled_wise_vega(row, band):
    """The Vega magnitude the C10 fill wrote for ``band`` (1 / 2, or "w1" / "w2"), or None.

    None unless the row is marked as filled and the AllWISE column holds a magnitude in the range the harmonised column accepts (0 < m < 40, ``units._magcol``)."""
    b = str(band).strip().lower().lstrip("w")
    if not b.isdigit() or int(b) not in WISE_FILL_BANDS or text(row, WISE_FILL_SOURCE_COLUMN) != WISE_FILL_SOURCE:
        return None
    v = num(row, f"allwise__W{int(b)}mag")
    return v if v is not None and 0 < v < 40 else None


def axis_result(axis, label, confidence, status, evidence, subtype=_ABSENT):
    """One axis result with the keys axis, label, [subtype,] confidence,
    status, evidence in this order; ``subtype`` only when given (the axes
    without a leaf never had the key)."""
    out = {"axis": axis, "label": label}
    if subtype is not _ABSENT:
        out["subtype"] = subtype
    out["confidence"] = confidence
    out["status"] = status
    out["evidence"] = evidence
    return out
