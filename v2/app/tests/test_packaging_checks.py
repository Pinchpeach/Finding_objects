"""The checks of a frozen build (2.73.1): the glibc it needs (packaging/check_glibc.py) and that its windows open and find objects (window_check.py)."""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

V2 = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def glibc():
    spec = importlib.util.spec_from_file_location("check_glibc", V2 / "app" / "packaging" / "check_glibc.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _elf(path: Path, *versions: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"\x7fELF" + b"\0".join(v.encode() for v in ("", *versions, "")))


def test_the_newest_glibc_of_all_libraries_decides(glibc, tmp_path, capsys):
    _elf(tmp_path / "a.so", "GLIBC_2.2.5", "GLIBC_2.34")
    _elf(
        tmp_path / "sub" / "libglib-2.0.so.0", "GLIBC_2.4", "GLIBC_2.43", "GLIBC_2.9"
    )  # numbers, not text: 2.9 is older than 2.43
    _elf(tmp_path / "none.so", "GLIBCXX_3.4.32", "GLIBC_PRIVATE")
    (tmp_path / "notes.txt").write_bytes(b"GLIBC_2.99\0")  # not a program or library
    assert glibc.main([str(tmp_path), "--max", "2.43"]) == 0
    assert glibc.main([str(tmp_path), "--max", "2.34"]) == 1
    out = capsys.readouterr()
    assert "2 ELF files; the build needs glibc 2.43" in out.out
    assert "libglib-2.0.so.0" in out.err and "a.so" not in out.err


def test_a_folder_without_libraries_is_not_a_pass(glibc, tmp_path):
    assert glibc.main([str(tmp_path), "--max", "2.34"]) == 2


def test_the_window_check_opens_both_windows_and_saves_what_the_conditions_find(tmp_path):
    pytest.importorskip("PySide6")
    results = tmp_path / "classified_objects.csv"
    pd.DataFrame(
        {
            "object_id": ["1", "2", "3"],
            "designation": ["A", "B", "C"],
            "ra": [1.0, 2.0, 3.0],
            "dec": [0.0, 0.0, 0.0],
            "primary_class": ["GALAXY", "STAR", "GALAXY"],
            "catalogs": ["Gaia DR3"] * 3,
        }
    ).to_csv(results, index=False)
    home = tmp_path / "home"
    env = {
        **os.environ,
        "QT_QPA_PLATFORM": "offscreen",
        "HOME": str(home),
        "XDG_CONFIG_HOME": str(home / "c"),
        "FINDING_OBJECTS_LOG": str(tmp_path / "l.log"),
    }
    cmd = [sys.executable, str(V2 / "app" / "qt_app.py"), "--window-check"]
    p = subprocess.run(
        [*cmd, str(results), str(tmp_path / "out")], capture_output=True, text=True, timeout=120, env=env
    )
    assert p.returncode == 0, p.stderr
    chk = json.loads((tmp_path / "out" / "window_check.json").read_text())
    assert chk["windows"] == [True, True] and chk["n_shown"] == 2 and chk["platform"] == "offscreen"
    assert set(pd.read_csv(tmp_path / "out" / chk["file"])["designation"]) == {"A", "C"}
    assert not list((home / "c").rglob("*.conf"))  # the person's settings are not written
    p = subprocess.run(
        [*cmd, str(tmp_path / "missing.csv"), str(tmp_path / "out2")],
        capture_output=True,
        text=True,
        timeout=120,
        env=env,
    )
    assert p.returncode not in (0, None) and not (tmp_path / "out2" / "window_check.json").exists()
