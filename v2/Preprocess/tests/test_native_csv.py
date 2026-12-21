"""The compiled CSV writer (2.69.1, v2/native, ``fo_native.write_csv``) writes the bytes of ``df.to_csv(path, index=False)``.

``table_io.write_table`` takes the compiled route when ``fo_native`` is installed and ``V2_NATIVE`` is not "0", and pandas
otherwise; the two routes must give the same file in every case, because every later stage reads these files (a changed
digit would be a changed result).  The tests that need the module skip without it; the Unit tests workflow builds it and
fails on a skip (``assert_no_skips.py``), so on CI they always run.
"""

from __future__ import annotations

import importlib.util
import os
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

V2 = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("v2_table_io_native_test", V2 / "Preprocess" / "table_io.py")
TIO = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(TIO)


def _native():
    return pytest.importorskip("fo_native", reason="the compiled module (v2/native) is not built here; CI builds it")


def _both(df: pd.DataFrame, tmp_path: Path, monkeypatch, name="t.csv"):
    """(route, native bytes, pandas bytes)."""
    a, b = tmp_path / ("n_" + name), tmp_path / ("p_" + name)
    monkeypatch.setenv(TIO.NATIVE_ENV, "1")
    route = TIO.write_table(df, a)
    df.to_csv(b, index=False)
    return route, a.read_bytes(), b.read_bytes()


def _mixed(n=400, seed=0):
    rng = np.random.default_rng(seed)
    floats = rng.normal(size=n) * 10.0 ** rng.integers(-12, 20, n)
    floats[rng.random(n) < 0.3] = np.nan
    floats[:6] = [np.inf, -np.inf, -0.0, 0.0, 5e-324, 1.7976931348623157e308]
    return pd.DataFrame(
        {
            "f": floats,
            "mag": np.round(rng.uniform(12, 26, n), 3),
            "tie": np.full(n, 1743829569681555.25),  # an exact tie between two shortest texts (Rust's {:e} rounds it up)
            "i": rng.integers(-(2**62), 2**62, n),
            "u8": rng.integers(0, 255, n).astype(np.uint8),
            "b": rng.random(n) < 0.5,
            "s": pd.Series(rng.choice(["a", "b,c", 'q"x', "", None, "ünï", " lead", "trail "], n), dtype="str"),
            "o": pd.Series(([None, np.nan, pd.NA, 1.5, np.float64(2.25), np.int64(3), "x,y", True, 1e-7, "", np.float32(0.1)] * n)[:n], dtype=object),
            "I": pd.array(([1, None, 3, -4, None] * n)[:n], dtype="Int64"),
            "B": pd.array(([True, None, False] * n)[:n], dtype="boolean"),
            "id": pd.Series([str(3902903753300361600 + k) for k in range(n)], dtype=object),
            'needs,"quote"': np.arange(n, dtype=np.float64) / 7.0,
        }
    )


def test_float_text_equals_numpy_astype_str_on_random_doubles():
    fo = _native()
    rng = np.random.default_rng(20261221)
    x = rng.integers(0, 2**64, size=400_000, dtype=np.uint64).view(np.float64)
    x = x[~np.isnan(x)]
    extra = np.array([1e-4, np.nextafter(1e-4, 0), 1e16, np.nextafter(1e16, 0), 0.1 + 0.2, 1e15, 1e22, 1e23, 9007199254740993.0]
                     + [10.0**k for k in range(-320, 309)] + [2.0**k for k in range(-1074, 1024)])  # fmt: skip
    for v in (x, extra, np.round(rng.uniform(10, 30, 100_000), 4), rng.integers(-(2**53), 2**53, 100_000).astype(np.float64)):
        assert fo.format_floats(v) == v.astype(str).tolist()


def test_mixed_dtypes_give_the_pandas_bytes(tmp_path, monkeypatch):
    _native()
    route, a, b = _both(_mixed(), tmp_path, monkeypatch)
    assert route == "native" and a == b


@pytest.mark.filterwarnings("ignore::pandas.errors.PerformanceWarning")  # the fragmentation is the point
def test_wide_fragmented_frame_gives_the_pandas_bytes(tmp_path, monkeypatch):
    """The stage tables: ~2,300 columns built one by one (one block per column), mostly NaN floats."""
    _native()
    rng = np.random.default_rng(1)
    n = 300
    cols = {}
    for k in range(1200):
        v = rng.normal(size=n) * 10.0 ** rng.integers(-6, 9)
        v[rng.random(n) < 0.8] = np.nan
        cols[f"cat{k % 40}__field{k}"] = v
    df = pd.DataFrame(index=range(n))
    for k, (c, v) in enumerate(cols.items()):
        df[c] = v
        if k % 100 == 0:
            df[f"text{k}"] = pd.Series(rng.choice(["STAR", "QSO", None], n), dtype="str")
    route, a, b = _both(df, tmp_path, monkeypatch)
    assert route == "native" and a == b


@pytest.mark.parametrize(
    "df",
    [
        pd.DataFrame({"only": ["", "a", ""]}),  # a record of one empty field is written as ""
        pd.DataFrame({"only": [np.nan, 1.0]}),
        pd.DataFrame({"a": pd.Series([], dtype=float), "b": pd.Series([], dtype=object)}),  # header only
        pd.DataFrame(columns=["object_id", "ra", "dec"]),  # the empty result of pipeline.py
        pd.DataFrame({"": [1.0, 2.0]}),  # an empty label alone on the header line
    ],
)
def test_edge_shapes_give_the_pandas_bytes(df, tmp_path, monkeypatch):
    _native()
    route, a, b = _both(df, tmp_path, monkeypatch)
    assert route == "native" and a == b


@pytest.mark.parametrize(
    "df",
    [
        pd.DataFrame({"s": ["one\ntwo", "x"]}),  # line breaks: the csv module's handling of a bare "\r" differs between CPython releases
        pd.DataFrame({"s": ["one\rtwo", "x"]}),
        pd.DataFrame({"a\nb": [1.0]}),
        pd.DataFrame({"t": pd.to_datetime(["2026-12-21", None])}),
        pd.DataFrame({"c": pd.Categorical(["a", "b"])}),
        pd.DataFrame({"f32": np.array([0.1, 0.2], dtype=np.float32)}),
        pd.DataFrame({"F": pd.array([0.1, None], dtype="Float64")}),
        pd.DataFrame({1: [1.0, 2.0]}),  # a label that is not a str
        pd.DataFrame(np.ones((2, 2)), columns=pd.MultiIndex.from_tuples([("a", "x"), ("a", "y")])),
    ],
)
def test_what_the_writer_does_not_take_goes_to_pandas(df, tmp_path, monkeypatch):
    _native()
    route, a, b = _both(df, tmp_path, monkeypatch)
    assert route == "pandas" and a == b


def test_compressed_paths_go_to_pandas(tmp_path, monkeypatch):
    _native()
    monkeypatch.setenv(TIO.NATIVE_ENV, "1")
    assert TIO.write_table(_mixed(20), tmp_path / "t.csv.gz") == "pandas"


def test_the_switch_off_and_a_missing_module_take_pandas(tmp_path, monkeypatch):
    """Runs without the module too: the fallback route is the pandas writer itself."""
    df = _mixed(50)
    monkeypatch.setenv(TIO.NATIVE_ENV, "0")
    assert TIO.native_module() is None
    assert TIO.write_table(df, tmp_path / "a.csv") == "pandas"
    df.to_csv(tmp_path / "b.csv", index=False)
    assert (tmp_path / "a.csv").read_bytes() == (tmp_path / "b.csv").read_bytes()
    monkeypatch.setenv(TIO.NATIVE_ENV, "1")
    monkeypatch.setitem(__import__("sys").modules, "fo_native", None)  # import fails
    assert TIO.native_module() is None and TIO.write_table(df, tmp_path / "c.csv") == "pandas"


def test_the_line_terminator_is_the_platform_one(tmp_path, monkeypatch):
    _native()
    route, a, _ = _both(pd.DataFrame({"x": [1.0, 2.5]}), tmp_path, monkeypatch)
    assert route == "native" and a == ("x" + os.linesep + "1.0" + os.linesep + "2.5" + os.linesep).encode()


def test_the_pipeline_writes_the_same_files_on_both_routes(tmp_path, monkeypatch):
    """The committed NGC 4522 raw data through the whole pipeline, V2_NATIVE=0 against the compiled route: every output
    file is byte-identical (pipeline_summary.csv holds the stage times and is left out)."""
    _native()
    spec = importlib.util.spec_from_file_location("v2_pipeline_native", V2 / "pipeline.py")
    pipe = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pipe)
    kw = dict(ra=188.4155, dec=9.1751, radius=12.0)
    monkeypatch.setenv("V2_CACHE", "0")
    monkeypatch.setenv(TIO.NATIVE_ENV, "0")
    pipe.run(tmp_path / "pandas", V2 / "rawdata", **kw)
    monkeypatch.setenv(TIO.NATIVE_ENV, "1")
    pipe.run(tmp_path / "native", V2 / "rawdata", **kw)
    names = sorted(p.name for p in (tmp_path / "pandas").iterdir() if p.is_file() and p.name != "pipeline_summary.csv")
    assert "classified_objects.csv" in names and "features.csv" in names
    assert names == sorted(p.name for p in (tmp_path / "native").iterdir() if p.is_file() and p.name != "pipeline_summary.csv")
    for n in names:
        assert (tmp_path / "pandas" / n).read_bytes() == (tmp_path / "native" / n).read_bytes(), n
