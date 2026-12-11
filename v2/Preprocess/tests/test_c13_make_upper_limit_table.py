"""``benchmark/lowlat_qso/c13_upper_limits/c13_make_upper_limit_table.py`` (DEFINITION_C13_UPPER_LIMITS_2026-12-10.md sections 2-3): the U arm's AllWISE table.

What is pinned: the U rule (the band's letter of ``qph`` is ``U``; only W1 and W2; ``W?mag`` and ``e_W?mag`` become empty, every other cell keeps its characters, the S/N stays), checked against a plain loop;
the identity case (no U row: byte-identical, and the gzip file carries no time stamp); H4 (the checker rejects a variant that changes one cell too many, misses one, reorders rows, drops a column, writes
"nan" instead of an empty cell); the refusals (a ``qph`` that is not four letters, a missing column, an output inside ``v2/`` or in a non-empty place, a sub folder, no AllWISE table, M2 list material in a path);
the five other tables copied byte for byte (SHA-256); the variant read the way the pipeline reads a stored table (NaN exactly at the U cells, equal elsewhere).  Nothing here reaches the network (socket guard).
"""

from __future__ import annotations

import ast
import errno
import gzip
import json
import socket
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

V2 = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(V2 / "benchmark" / "lowlat_qso" / "c13_upper_limits"))
sys.path.insert(0, str(V2 / "benchmark" / "lowlat_qso"))
sys.path.insert(0, str(V2 / "benchmark"))
import c13_make_upper_limit_table as T  # noqa: E402

TOOL = V2 / "benchmark" / "lowlat_qso" / "c13_upper_limits" / "c13_make_upper_limit_table.py"


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def refuse(*a, **k):
        raise ConnectionRefusedError(errno.ECONNREFUSED, "blocked by the test guard")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: (_ for _ in ()).throw(socket.gaierror("blocked by the test guard")))


COLUMNS = ["benchmark_id", "qph", "W1mag", "e_W1mag", "W2mag", "e_W2mag", "W3mag", "e_W3mag", "W4mag", "e_W4mag", "snr1", "snr2", "snr3", "snr4"]
# id, qph, W1mag, e_W1mag, W2mag, e_W2mag, W3mag, e_W3mag, W4mag, e_W4mag, snr1..snr4
ROWS = [
    ("A0", "AAAA", "13.671", "0.026", "13.701", "0.055", "11.7", "0.1", "8.5", "", "41.1", "19.8", "9.0", "1.0"),   # no upper limit
    ("A1", "UAAA", "15.777", "", "15.100", "0.200", "12.0", "0.2", "8.0", "", "1.2", "9.9", "5.0", "1.0"),          # U in W1 (the stored e_W1mag is empty, as in the real table)
    ("A2", "AUAA", "15.100", "0.120", "17.395", "", "12.0", "", "8.0", "", "9.0", "0.1", "5.0", "1.0"),             # U in W2 (e_W2mag empty)
    ("A3", "UUAA", "17.500", "0.7", "17.600", "0.8", "12.5", "", "8.1", "", "0.5", "-0.9", "4.0", "1.0"),           # U in both, with non-empty errors (not seen in the real table: the rule still empties them)
    ("A4", "AAUU", "14.000", "0.050", "13.900", "0.060", "17.0", "", "13.0", "", "20.0", "20.0", "0.3", "0.1"),     # U in W3 / W4 only: untouched
    ("A5", "AZXA", "14.500", "0.050", "14.600", "", "12.0", "0.3", "8.0", "", "20.0", "0.3", "5.0", "1.0"),         # Z / X letters are not U
    ("A6", "uAAA", "14.500", "0.050", "14.600", "0.060", "12.0", "0.3", "8.0", "", "20.0", "12.0", "5.0", "1.0"),   # a lower case letter is not an AllWISE flag letter: not U
    ("A7", "ABUA", "16.000", "0.150", "16.500", "", "12.0", "", "8.0", "", "7.0", "2.0", "1.0", "1.0"),             # snr2 stored as exactly 2.0 but the letter in W2 is B: not U
    ("A8", "AUAA", "15.000", "0.100", "16.900", "", "12.0", "", "8.0", "", "9.0", "2.0", "1.0", "1.0"),             # snr2 stored as 2.0 (the rounded S/N below 2) and the letter is U: U
]


def text_table(rows=ROWS, columns=COLUMNS) -> pd.DataFrame:
    return pd.DataFrame(rows, columns=columns, dtype=str)


def write_root(root: Path, df: pd.DataFrame | None = None, extra=True) -> Path:
    root.mkdir(parents=True)
    t = text_table() if df is None else df
    (root / T.TABLE).write_bytes(T.gzip_bytes(T.csv_bytes(t)))
    if extra:
        for i, name in enumerate(("desi_legacy_trd.csv.gz", "gaia_dr3_trd.csv.gz", "galex_trd.csv.gz", "panstarrs1_trd.csv.gz", "twomass_trd.csv.gz")):
            pd.DataFrame({"benchmark_id": ["A0", "A1"], "x": [i, i + 1]}).to_csv(root / name, index=False)
    return root


def oracle(df: pd.DataFrame) -> pd.DataFrame:
    """The U variant by a plain loop over rows and cells."""
    out = df.copy()
    for i in range(len(df)):
        q = df.loc[i, "qph"]
        for band, pos in (("W1", 0), ("W2", 1)):
            if q[pos] == "U":
                out.loc[i, f"{band}mag"] = ""
                out.loc[i, f"e_{band}mag"] = ""
    return out


# ---- the rule ---------------------------------------------------------------------------------------------------------------------------------------------------------------------
def test_the_variant_equals_the_plain_loop_and_every_other_cell_keeps_its_characters():
    df = text_table()
    variant, rows = T.apply_upper_limit(df)
    assert variant.equals(oracle(df))
    assert variant.loc[variant["benchmark_id"] == "A1", ["W1mag", "e_W1mag"]].iloc[0].tolist() == ["", ""] and variant.loc[1, "W2mag"] == "15.100"
    assert variant.loc[3, ["W1mag", "e_W1mag", "W2mag", "e_W2mag"]].tolist() == ["", "", "", ""] and variant.loc[3, "W3mag"] == "12.5"
    assert variant.loc[4, "W3mag"] == "17.0" and variant.loc[4, "W4mag"] == "13.0"  # a U in W3 / W4 is left alone
    for i in (0, 4, 5, 6, 7):  # no U in W1 / W2: the row is unchanged
        assert variant.loc[i].tolist() == df.loc[i].tolist(), i
    assert (variant["snr1"] == df["snr1"]).all() and (variant["snr2"] == df["snr2"]).all() and (variant["qph"] == df["qph"]).all()  # the S/N and the flag stay


def test_the_flag_letter_decides_not_the_stored_snr_and_only_upper_case_u_counts():
    df = text_table()
    variant, _ = T.apply_upper_limit(df)
    assert variant.loc[8, "W2mag"] == ""  # snr2 = 2.0 with U: changed (the S/N rounding case of the definition, section 1.2)
    assert variant.loc[7, "W2mag"] == df.loc[7, "W2mag"]  # snr2 = 2.0 with the letter B: not changed
    assert variant.loc[6, "W1mag"] == df.loc[6, "W1mag"]  # 'u' is not a flag letter
    assert variant.loc[5, "W2mag"] == df.loc[5, "W2mag"]  # snr2 = 0.3 but the letter is Z: not changed


def test_the_rows_listed_are_the_object_band_pairs_with_the_stored_text():
    df = text_table()
    _, rows = T.apply_upper_limit(df)
    got = sorted(map(tuple, rows[["benchmark_id", "band"]].to_numpy()))
    assert got == sorted([("A1", "W1"), ("A3", "W1"), ("A2", "W2"), ("A3", "W2"), ("A8", "W2")])
    r = rows[(rows["benchmark_id"] == "A3") & (rows["band"] == "W2")].iloc[0]
    assert r["qph"] == "UUAA" and r["stored_mag"] == "17.600" and r["stored_e_mag"] == "0.8" and r["stored_snr"] == "-0.9"  # the text as stored, before the change


def test_a_table_without_an_upper_limit_is_returned_unchanged():
    df = text_table().iloc[[0, 4, 5, 6, 7]].reset_index(drop=True)
    variant, rows = T.apply_upper_limit(df)
    assert variant.equals(df) and len(rows) == 0


# ---- H4 --------------------------------------------------------------------------------------------------------------------------------------------------------------------------
def test_h4_passes_for_the_variant_and_counts_the_changed_cells():
    df = text_table()
    variant, _ = T.apply_upper_limit(df)
    h4 = T.check_variant(df, variant)
    assert h4["ok"] is True and h4["n_rows"] == len(df)
    assert h4["n_rows_upper_limit"] == {"W1": 2, "W2": 3} and h4["n_rows_upper_limit_either"] == 4 and h4["n_rows_upper_limit_both"] == 1
    # cells that change: W1mag of A1, A3 (2); e_W1mag of A3 (1: A1's is already empty); W2mag of A2, A3, A8 (3); e_W2mag of A3 (1: the others are empty)
    assert h4["cells_changed_per_column"] == {"W1mag": 2, "e_W1mag": 1, "W2mag": 3, "e_W2mag": 1} and h4["n_cells_changed"] == 7


@pytest.mark.parametrize(
    "tamper",
    [
        lambda v: v.__setitem__("W3mag", v["W3mag"].where(v["benchmark_id"] != "A0", "")),  # one cell of another column emptied
        lambda v: v.__setitem__("W2mag", v["W2mag"].where(v["benchmark_id"] != "A0", "")),  # a non-U row's W2mag emptied
        lambda v: v.__setitem__("W2mag", v["W2mag"].where(v["benchmark_id"] != "A8", "17.0")),  # a U cell not emptied (the old value is changed, not removed)
        lambda v: v.__setitem__("W2mag", v["W2mag"].where(v["benchmark_id"] != "A8", "nan")),  # "nan" is text, not an empty cell
        lambda v: v.__setitem__("snr2", v["snr2"].where(v["benchmark_id"] != "A8", "")),  # the S/N must stay
        lambda v: v.__setitem__("qph", v["qph"].where(v["benchmark_id"] != "A8", "AAAA")),  # the flag must stay
        lambda v: v.__setitem__("W1mag", v["W1mag"].where(v["benchmark_id"] != "A6", "")),  # lower case u row emptied
    ],
)
def test_h4_rejects_a_variant_that_changes_one_cell_too_many_or_too_few(tamper):
    df = text_table()
    variant, _ = T.apply_upper_limit(df)
    tamper(variant)
    with pytest.raises(T.TableRefused, match="H4"):
        T.check_variant(df, variant)


def test_h4_rejects_a_missed_cell_the_new_value_of_an_untouched_upper_limit_row_and_a_changed_shape():
    df = text_table()
    variant, _ = T.apply_upper_limit(df)
    missed = variant.copy()
    missed.loc[1, "W1mag"] = df.loc[1, "W1mag"]  # A1's W1 not changed after all
    with pytest.raises(T.TableRefused, match="H4"):
        T.check_variant(df, missed)
    # the structure checks come first and say what is wrong (the cell checks would also stop these, with another message: the test pins the message)
    with pytest.raises(T.TableRefused, match="H4: the row order or the ids differ"):
        T.check_variant(df, variant.iloc[::-1].reset_index(drop=True))  # the rows reordered
    with pytest.raises(T.TableRefused, match="H4: the variant has other columns or another number of rows"):
        T.check_variant(df, variant.drop(columns=["snr4"]))  # a column dropped
    with pytest.raises(T.TableRefused, match="H4: the variant has other columns or another number of rows"):
        T.check_variant(df, variant.iloc[:-1])  # a row dropped
    swapped = variant.copy()
    swapped.loc[[0, 1], "benchmark_id"] = swapped.loc[[1, 0], "benchmark_id"].to_numpy()  # two ids exchanged, nothing else
    with pytest.raises(T.TableRefused, match="H4: the row order or the ids differ"):
        T.check_variant(df, swapped)


# ---- refusals on the input -----------------------------------------------------------------------------------------------------------------------------------------------------------
def test_a_qph_that_is_not_four_characters_or_empty_stops_the_run():
    df = text_table()
    df.loc[2, "qph"] = "AUA"
    with pytest.raises(T.TableRefused, match="not four characters"):
        T.upper_masks(df)
    df.loc[2, "qph"] = ""
    with pytest.raises(T.TableRefused, match="not four characters"):
        T.upper_masks(df)
    df.loc[2, "qph"] = "AUAAA"  # a fifth letter: the positions are not those of W1..W4 any more
    with pytest.raises(T.TableRefused, match="not four characters"):
        T.upper_masks(df)


def test_a_table_without_a_needed_column_stops_the_run():
    for col in ("qph", "W2mag", "e_W1mag", "snr2", "benchmark_id"):
        with pytest.raises(T.TableRefused, match="no column"):
            T.upper_masks(text_table().drop(columns=[col]))


# ---- the files ---------------------------------------------------------------------------------------------------------------------------------------------------------------------
def test_a_table_without_an_upper_limit_is_byte_identical_after_the_rewrite_and_the_gzip_is_reproducible():
    df = text_table().iloc[[0, 4, 5, 6, 7]].reset_index(drop=True)
    raw = T.csv_bytes(df)
    variant, _ = T.apply_upper_limit(df)
    assert T.csv_bytes(variant) == raw
    assert T.gzip_bytes(raw) == T.gzip_bytes(raw) and gzip.decompress(T.gzip_bytes(raw)) == raw
    assert T.gzip_bytes(raw)[4:8] == b"\x00\x00\x00\x00"  # the header's time stamp is zero
    assert T.gzip_bytes(raw)[3] == 0  # and no file name field (the flag byte)


def test_a_hand_written_csv_text_survives_the_read_and_write_byte_for_byte(tmp_path):
    raw = (
        b"benchmark_id,qph,W1mag,e_W1mag,W2mag,e_W2mag,snr1,snr2,note\n"
        b"A0,AAAA,13.671,0.026,13.701,0.055,41.1,19.8,plain\n"
        b"A1,UAAA,15.777,,15.100,0.200,1.2,9.9,\"with, comma\"\n"
        b"A2,AUAA,15.100,0.120,17.395,,9.0,0.1,\n"
        b"A3,AAAA,1e-05,00.50,15.0,0.1,NaN,nan,NA\n"  # numbers written in odd ways and the words NaN / NA stay what they are
    )
    f = tmp_path / "t.csv.gz"
    f.write_bytes(gzip.compress(raw))
    df = T.read_table_text(f)
    assert df.loc[3, "W1mag"] == "1e-05" and df.loc[3, "e_W1mag"] == "00.50" and df.loc[3, "snr1"] == "NaN" and df.loc[3, "note"] == "NA" and df.loc[2, "note"] == ""
    assert T.csv_bytes(df) == raw


def test_a_full_run_writes_the_variant_five_byte_identical_copies_the_hashes_the_rows_and_the_run_record(tmp_path):
    root = write_root(tmp_path / "src")
    out = tmp_path / "out"
    info = T.run(root, out)
    target = out / "catalog_features"
    assert sorted(p.name for p in target.iterdir()) == sorted(p.name for p in root.iterdir())
    hashes = json.loads((out / "table_hashes.json").read_text())["files"]
    for name, h in hashes.items():
        if name == T.TABLE:
            assert h["source_sha256"] != h["variant_sha256"] and h["copied_byte_for_byte"] is False
        else:
            assert h["source_sha256"] == h["variant_sha256"] and h["copied_byte_for_byte"] is True
            assert (target / name).read_bytes() == (root / name).read_bytes() and not (target / name).is_symlink()
    assert info["h4"]["ok"] is True and info["rows_written"] == 5 and info["n_files"] == 6
    h4 = json.loads((out / "h4_check.json").read_text())
    assert h4["variant_in_memory"] == h4["variant_on_disk"] and h4["variant_on_disk"]["n_cells_changed"] == 7
    rows = pd.read_csv(out / "upper_limit_rows.csv", dtype=str, keep_default_na=False)
    assert len(rows) == 5 and set(rows.columns) == {"benchmark_id", "band", "qph", "stored_mag", "stored_e_mag", "stored_snr"}
    rec = json.loads((out / "run_info.json").read_text())
    assert rec["status"] == "ok" and rec["inputs"]


def test_the_check_is_made_on_the_file_that_is_written_not_only_on_the_table_in_memory(tmp_path, monkeypatch):
    root = write_root(tmp_path / "src")
    real = T.csv_bytes
    monkeypatch.setattr(T, "csv_bytes", lambda df: real(df).replace(b"13.671", b"13.672", 1))  # a writer fault in one non-upper-limit cell
    with pytest.raises(T.TableRefused, match="H4"):
        T.run(root, tmp_path / "out")


def test_the_written_file_read_the_way_the_pipeline_reads_it_is_missing_exactly_at_the_upper_limit_cells(tmp_path):
    import evaluate_rule_baseline as E

    root = write_root(tmp_path / "src")
    T.run(root, tmp_path / "out")
    d = E.read_catalogs(root)["allwise"]
    u = E.read_catalogs(tmp_path / "out" / "catalog_features")["allwise"]
    assert list(d.columns) == list(u.columns) and d["benchmark_id"].tolist() == u["benchmark_id"].tolist()
    miss = {"W1mag": {"A1", "A3"}, "W2mag": {"A2", "A3", "A8"}, "e_W1mag": {"A1", "A3"}, "e_W2mag": {"A2", "A3", "A8"}}
    for col in d.columns:
        dv, uv = d[col], u[col]
        if col in miss:
            isn = uv.isna().to_numpy()
            ids = u["benchmark_id"].to_numpy()
            assert set(ids[isn & ~dv.isna().to_numpy()]) <= miss[col]
            # every U row's value is missing in the variant
            assert all(isn[u["benchmark_id"] == i].all() for i in miss[col])
            # and every other row is the same value (or missing on both sides)
            other = ~u["benchmark_id"].isin(miss[col]).to_numpy()
            assert ((dv.to_numpy()[other] == uv.to_numpy()[other]) | (dv.isna().to_numpy()[other] & uv.isna().to_numpy()[other])).all()
        else:
            assert ((dv == uv) | (dv.isna() & uv.isna())).all(), col


# ---- refusals on the places ----------------------------------------------------------------------------------------------------------------------------------------------------------
def test_an_output_inside_the_repository_is_refused_before_anything_is_written():
    out = V2 / "benchmark" / "zz_c13_table_test_output"
    assert not out.exists()
    with pytest.raises(T.TableRefused, match="inside v2"):
        T.ensure_out_outside_repo(out)
    with pytest.raises(T.TableRefused, match="inside v2"):
        T.ensure_out_outside_repo(V2)
    assert not out.exists()


def test_an_existing_non_empty_variant_folder_is_not_overwritten(tmp_path):
    root = write_root(tmp_path / "src")
    out = tmp_path / "out"
    T.run(root, out)
    before = (out / "catalog_features" / T.TABLE).read_bytes()
    with pytest.raises(T.TableRefused, match="not empty"):
        T.run(root, out)
    assert (out / "catalog_features" / T.TABLE).read_bytes() == before


def test_a_root_with_a_sub_folder_or_without_the_allwise_table_is_refused(tmp_path):
    root = write_root(tmp_path / "a")
    (root / "nested").mkdir()
    with pytest.raises(T.TableRefused, match="sub folders"):
        T.run(root, tmp_path / "out_a")
    root = write_root(tmp_path / "b", extra=True)
    (root / T.TABLE).unlink()
    with pytest.raises(T.TableRefused, match="no allwise"):
        T.run(root, tmp_path / "out_b")
    with pytest.raises(T.TableRefused, match="not a folder"):
        T.run(tmp_path / "missing", tmp_path / "out_c")
    assert not (tmp_path / "out_a").exists() and not (tmp_path / "out_b").exists()


def test_m2_list_material_in_a_path_is_refused(tmp_path):
    root = write_root(tmp_path / "src")
    with pytest.raises(ValueError, match="M2 list material"):
        T.run(root, tmp_path / "membership_out")


def test_the_command_line_runs_and_prints_the_summary(tmp_path, capsys):
    root = write_root(tmp_path / "src")
    assert T.main(["--catalog-root", str(root), "--out", str(tmp_path / "out")]) == 0
    printed = json.loads(capsys.readouterr().out)
    assert printed["h4"]["ok"] is True and printed["rows_written"] == 5


# ---- the tool is offline --------------------------------------------------------------------------------------------------------------------------------------------------------
NETWORK_MODULES = {"requests", "urllib", "urllib3", "http", "httpx", "aiohttp", "socket", "ftplib", "smtplib", "telnetlib", "xmlrpc", "astroquery", "pyvo", "websocket", "websockets", "grpc", "subprocess"}


def test_the_table_tool_imports_no_network_library_and_starts_no_process():
    tree = ast.parse(TOOL.read_text())
    mods = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            mods |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            mods.add(node.module.split(".")[0])
    assert not (mods & NETWORK_MODULES), mods & NETWORK_MODULES
    calls = {ast.unparse(n.func) for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)}
    assert not any(c.startswith(("os.system", "os.popen", "os.exec", "os.spawn")) for c in calls)
