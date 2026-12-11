"""Tests of ``facts_probe.py`` (structural facts of the offline reconstruction test): the pure parts, on synthetic code and a synthetic local git repository.
Nothing here reads a stored value or reaches a network (sockets refuse, git may only use the file transport)."""
from __future__ import annotations

import ast
import os
import socket
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

HERE = Path(__file__).resolve()
RECON = Path(os.environ.get("RECON_LIB_DIR") or HERE.parents[2] / "benchmark" / "lowlat_qso" / "posthoc_gates" / "replay_reconstruct")
sys.path.insert(0, str(RECON))
import facts_probe as FP  # noqa: E402


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def refuse(*a, **k):
        raise OSError("blocked by the test guard")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: (_ for _ in ()).throw(socket.gaierror("blocked by the test guard")))
    monkeypatch.setenv("GIT_ALLOW_PROTOCOL", "file")
    for k in [k for k in os.environ if k.startswith("V2_")]:
        monkeypatch.delenv(k, raising=False)


def write_module(dirpath: Path, name: str, src: str) -> None:
    (dirpath / name).write_text(textwrap.dedent(src), encoding="utf-8")


# -------------------------------------------------------------------------------------------------------- static_columns
def test_static_columns_finds_column_literals_and_f_strings_but_not_docstrings(tmp_path):
    write_module(tmp_path, "mod.py", '''
        """fake__column_in_doc"""
        NAME = "ra"
        GAIA = "gaia_dr3__phot_g_mean_mag"

        def f(df, prefix):
            """doc__only"""
            a = df["ls_r_mag"]
            b = df[f"{prefix}__r"]
            c = "not a column"
            d = df["std_mag__ls_r"]
            return a, b, c, d
    ''')
    write_module(tmp_path, "other.py", 'X = "gaia_dr3__phot_g_mean_mag"\n')
    (tmp_path / "data.json").write_text('{"a__b": 1}')
    got = FP.static_columns(tmp_path, ["mod.py", "other.py", "data.json", "missing.py"])
    assert "fake__column_in_doc" not in got and "doc__only" not in got  # docstrings that look like a column name are still docstrings
    assert set(got) == {"ra", "gaia_dr3__phot_g_mean_mag", "ls_r_mag", "std_mag__ls_r", "f:{}__r"}
    assert got["gaia_dr3__phot_g_mean_mag"] == {"mod.py", "other.py"}
    assert got["ls_r_mag"] == {"mod.py"}


# ----------------------------------------------------------------------------------------------------- unrecorded_paths
def test_unrecorded_paths_flags_the_sites_a_name_recorder_cannot_see(tmp_path):
    write_module(tmp_path, "mod.py", '''
        def g(df, other):
            a = df.columns
            b = df.filter(like="x")
            c = df.loc[:, "a"]
            d = df.iloc[0]
            e = df.some_column
            f = df.values
            h = other.itertuples()
            ok1 = df["a"]
            ok2 = "a" in df
            ok3 = df.get("a")
            ok4 = df.copy()
            return a, b, c, d, e, f, h, ok1, ok2, ok3, ok4
    ''')
    rows = FP.unrecorded_paths(tmp_path, ["mod.py"])
    by_line = {r[1]: r[2] for r in rows}
    src = (tmp_path / "mod.py").read_text().splitlines()
    line_of = {text.strip().split(" = ")[0]: i + 1 for i, text in enumerate(src) if " = " in text}
    assert by_line[line_of["a"]] == "columns"
    assert by_line[line_of["b"]] == "filter"
    assert by_line[line_of["c"]] == "indexer_loc"
    assert by_line[line_of["d"]] == "indexer_iloc"
    assert by_line[line_of["e"]] == "attribute_column"
    assert by_line[line_of["f"]] == "whole_table"
    assert by_line[line_of["h"]] == "whole_table"
    for ok in ("ok1", "ok2", "ok3", "ok4"):
        assert line_of[ok] not in by_line
    assert rows == sorted(rows)


# ------------------------------------------------------------------------------------------------------ last_data_commits
def git(*a, cwd):
    env = {**os.environ, "GIT_ALLOW_PROTOCOL": "file", "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@example.invalid", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull}
    return subprocess.run(["git", *a], cwd=cwd, env=env, check=True, capture_output=True, text=True).stdout.strip()


def commit(repo: Path, message: str, files: dict | None = None, remove=()) -> str:
    for rel, data in (files or {}).items():
        p = repo / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
    for rel in remove:
        (repo / rel).unlink()
    git("add", "-A", cwd=repo)
    git("commit", "-q", "-m", message, cwd=repo)
    return git("rev-parse", "HEAD", cwd=repo)


def test_last_data_commits_takes_the_newest_add_or_modify_and_its_first_parent(tmp_path):
    repo = tmp_path / "r"
    repo.mkdir()
    git("init", "-q", "-b", "validation-data", cwd=repo)
    git("config", "commit.gpgsign", "false", cwd=repo)
    A, B = "v2/benchmark/independent_fields", "v2/benchmark/independent_fields_b"
    c1 = commit(repo, "c1", {f"{A}/f1/objects_blind.csv.gz": b"1", f"{A}/f1/objects_blind_evidence.csv.gz": b"1", f"{A}/f1/notes.txt": b"x", "README.md": b"r"})
    c2 = commit(repo, "c2", {f"{A}/f1/objects_blind.csv.gz": b"2"})  # modified: the newest for this file
    c3 = commit(repo, "c3", {f"{A}/f2/objects_blind.csv.gz": b"1", f"{B}/g1/qso_options_blind.csv.gz": b"1"})
    c4 = commit(repo, "c4", remove=[f"{A}/f2/objects_blind.csv.gz"])  # deleted: not a data commit, the add of c3 stays the last one
    last = FP.last_data_commits(repo / ".git")
    assert last[("independent_fields", "f1", "objects_blind.csv.gz")][0] == c2
    assert last[("independent_fields", "f1", "objects_blind.csv.gz")][2] == c1  # first parent
    assert last[("independent_fields", "f1", "objects_blind_evidence.csv.gz")][0] == c1
    assert last[("independent_fields", "f2", "objects_blind.csv.gz")][0] == c3
    assert last[("independent_fields", "f2", "objects_blind.csv.gz")][2] == c2
    assert last[("independent_fields_b", "g1", "qso_options_blind.csv.gz")][0] == c3
    assert all(k[2] in FP.KINDS for k in last)  # notes.txt and README.md are not data files
    assert c4 not in {v[0] for v in last.values()}
    assert len(last) == 4


def test_a_root_commit_has_an_empty_first_parent(tmp_path):
    repo = tmp_path / "r"
    repo.mkdir()
    git("init", "-q", "-b", "validation-data", cwd=repo)
    git("config", "commit.gpgsign", "false", cwd=repo)
    c1 = commit(repo, "root", {"v2/benchmark/independent_fields/f1/objects.csv.gz": b"1"})
    last = FP.last_data_commits(repo / ".git")
    assert last[("independent_fields", "f1", "objects.csv.gz")][0] == c1
    assert last[("independent_fields", "f1", "objects.csv.gz")][2] == ""


# ------------------------------------------------------------------------------------------------------------------ small
def test_write_uses_unix_newlines_and_stored_counts_reads_objects_blind_only(tmp_path):
    p = tmp_path / "t.csv"
    FP.write(p, ["a", "b"], [(1, "x"), (2, "y")])
    assert p.read_bytes() == b"a,b\n1,x\n2,y\n"
    for s in FP.SETS:
        d = tmp_path / "rf" / s
        d.mkdir(parents=True)
        (d / "columns_by_kind.csv").write_text("kind,column,n_fields_with_column\nobjects_blind,ra,200\nobjects,ra,7\nobjects_blind,r,3\n")
    got = FP.stored_counts(tmp_path / "rf")
    assert got == {(s, c): n for s in FP.SETS for c, n in (("ra", 200), ("r", 3))}


def test_the_facts_tool_imports_no_network_module_or_astronomy_collector():
    tree = ast.parse((RECON / "facts_probe.py").read_text(encoding="utf-8"))
    mods = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            mods |= {a.name.split(".")[0] for a in n.names}
        elif isinstance(n, ast.ImportFrom) and n.module:
            mods.add(n.module.split(".")[0])
    assert not (mods & {"requests", "urllib", "urllib3", "http", "socket", "astroquery", "pyvo", "astropy", "Get_data"}), mods
