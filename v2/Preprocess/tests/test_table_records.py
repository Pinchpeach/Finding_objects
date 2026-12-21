"""``table_io.records(df)`` (2.69.1) gives exactly ``df.to_dict("records")``: the same keys in the same order and, cell
by cell, values of the same type and the same value (a float's repr is unique to its bits; NaN is compared as NaN).

The Classifier (control.run, subclass.annotate) and host_groups.consolidate read their tables as these dicts, so a value
of another type (numpy float instead of float, NA instead of None) could change a rule.  Both routes are checked: the
compiled module (V2_NATIVE unset, the dicts built in Rust) and the Python one (V2_NATIVE=0).
"""

from __future__ import annotations

import datetime as dt
import importlib.util
import math
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

V2 = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("v2_table_io_records_test", V2 / "Preprocess" / "table_io.py")
TIO = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(TIO)


def _same(a: list[dict], b: list[dict]) -> list:
    """The first differences (row, key, pandas value, ours); [] when identical."""
    if len(a) != len(b):
        return [("len", len(a), len(b))]
    out = []
    for i, (ra, rb) in enumerate(zip(a, b)):
        if list(ra) != list(rb):
            return [(i, "keys")]
        for k, x in ra.items():
            y = rb[k]
            if type(x) is not type(y):
                out.append((i, k, x, y))
            elif isinstance(x, float):
                if not ((math.isnan(x) and math.isnan(y)) or repr(x) == repr(y)):
                    out.append((i, k, x, y))
            elif not (x is y or x == y):
                out.append((i, k, x, y))
        if len(out) > 5:
            break
    return out


def _frame(n=60, seed=0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    f = rng.normal(size=n) * 10.0 ** rng.integers(-12, 20, n)
    f[rng.random(n) < 0.3] = np.nan
    f[:5] = [np.inf, -np.inf, -0.0, 5e-324, 1.7976931348623157e308]
    cyc = lambda vals: (list(vals) * n)[:n]  # noqa: E731
    return pd.DataFrame(
        {
            "f": f,
            "f32": rng.normal(size=n).astype(np.float32),
            "i": rng.integers(-(2**62), 2**62, n),
            "u8": rng.integers(0, 255, n).astype(np.uint8),
            "b": rng.random(n) < 0.5,
            "s": pd.Series(cyc(["a", "", None, "ünï", "x,y"]), dtype="str"),
            "o": pd.Series(cyc([None, np.nan, pd.NA, 1.5, np.float64(2.25), np.int64(3), "x", True, np.bool_(False), np.float32(0.1), dt.date(2020, 1, 2)]), dtype=object),
            "o_plain": pd.Series(cyc(["a", None, 1.0, 2, True]), dtype=object),
            "I": pd.array(cyc([1, None, -4]), dtype="Int64"),
            "B": pd.array(cyc([True, None, False]), dtype="boolean"),
            "F": pd.array(cyc([1.5, None, np.nan]), dtype="Float64"),
            "cat": pd.Categorical(cyc(["x", "y", None])),
            "ts": pd.to_datetime(cyc(["2020-01-01", None, "2021-06-30T12:00:00"]), format="ISO8601"),
            "tz": pd.to_datetime(cyc(["2020-01-01", "2021-06-30"])).tz_localize("UTC"),
            "td": pd.to_timedelta(cyc(["1D", None, "3h"])),
            "z": rng.normal(size=n) + 1j,
        }
    )


@pytest.fixture(params=["native", "python"])
def route(request, monkeypatch):
    if request.param == "native":
        mod = pytest.importorskip("fo_native", reason="the compiled module (v2/native) is not built here; CI builds it")
        if not hasattr(mod, "records"):
            pytest.fail("fo_native has no records(): an old build of v2/native is installed")
        monkeypatch.delenv(TIO.NATIVE_ENV, raising=False)
    else:
        monkeypatch.setenv(TIO.NATIVE_ENV, "0")
    return request.param


@pytest.mark.parametrize("seed", [0, 1])
def test_mixed_dtypes_give_the_pandas_dicts(route, seed):
    df = _frame(seed=seed)
    assert _same(df.to_dict("records"), TIO.records(df)) == []


def test_single_columns_and_wide_frames(route):
    df = _frame()
    for c in df.columns:
        sub = df[[c]]
        assert _same(sub.to_dict("records"), TIO.records(sub)) == [], c
    wide = pd.concat([df] * 40, axis=1)
    wide.columns = [f"c{k}" for k in range(wide.shape[1])]
    assert _same(wide.to_dict("records"), TIO.records(wide)) == []


@pytest.mark.parametrize(
    "df",
    [
        pd.DataFrame(),
        pd.DataFrame(index=range(3)),  # rows without columns: pandas gives []
        pd.DataFrame({"a": pd.Series([], dtype=float), "b": pd.Series([], dtype="str")}),
        pd.DataFrame({"a": [1.0, 2.0]}, index=[10, 5]),  # the index is not part of a record
        pd.DataFrame({1: [1.0], (2, 3): ["x"]}),  # non-string labels
    ],
)
def test_edge_shapes(route, df):
    assert _same(df.to_dict("records"), TIO.records(df)) == []


def test_duplicate_labels_follow_pandas(route):
    df = pd.DataFrame([[1.0, 2.0, "x"]], columns=["a", "a", "b"])
    with warnings.catch_warnings(record=True) as w_pd:
        warnings.simplefilter("always")
        want = df.to_dict("records")
    with warnings.catch_warnings(record=True) as w_ours:
        warnings.simplefilter("always")
        got = TIO.records(df)
    assert _same(want, got) == [] and [str(x.message) for x in w_pd] == [str(x.message) for x in w_ours]


def test_the_tables_of_a_pipeline_run(route, tmp_path, monkeypatch):
    """The real wide tables (the NGC 4522 raw data through the pipeline): classifier_input.csv as control.run reads it and
    classified_objects.csv as host_groups / subclass read it."""
    spec = importlib.util.spec_from_file_location("v2_pipeline_records", V2 / "pipeline.py")
    pipe = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pipe)
    monkeypatch.setenv("V2_CACHE", "0")
    pipe.run(tmp_path, V2 / "rawdata", ra=188.4155, dec=9.1751, radius=12.0)
    for name in ("classifier_input.csv", "classified_objects.csv"):
        df = TIO.read_table(tmp_path / name)
        assert df.shape[1] > 1000, name
        assert _same(df.to_dict("records"), TIO.records(df)) == [], name
