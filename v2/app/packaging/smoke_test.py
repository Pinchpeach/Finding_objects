#!/usr/bin/env python3
"""Smoke test of a frozen Finding Objects build (no network).

Runs the bundled executable in ``--pipeline`` worker mode on the committed
NGC 4522 raw catalogues, checks that progress lines reach stdout (the GUI
reads them; a windowed build starts without stdout) and that the result is
identical to the same pipeline run from source.  Then the display code
(``--display-check``) and the windows (``--window-check``, 2.73.1): the build
opens its main window and the Find objects window and saves what it finds.
``QT_QPA_PLATFORM`` chooses the display of that last check (default offscreen).

    python v2/app/packaging/smoke_test.py dist/FindingObjects/FindingObjects[.exe]
"""

from __future__ import annotations
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import pandas as pd

V2 = Path(__file__).resolve().parents[2]


def window_check(exe: Path, results: Path, out: Path) -> None:
    """The frozen build opens both windows, and its Find objects window saves the objects the same code finds from source."""
    env = {"QT_QPA_PLATFORM": "offscreen", **os.environ}
    p = subprocess.run([str(exe), "--window-check", str(results), str(out)], capture_output=True, text=True, timeout=300, env=env)
    print(p.stdout[-1000:], p.stderr[-2000:], sep="\n")
    assert p.returncode == 0 and (out / "window_check.json").is_file(), f"frozen window check failed (exit code {p.returncode})"
    chk = json.loads((out / "window_check.json").read_text(encoding="utf-8"))
    sys.path.insert(0, str(V2 / "app"))
    import find_objects as fo

    df = pd.read_csv(results, low_memory=False)
    want = df.iloc[fo.match(df, fo.parse(chk["conditions"], list(df.columns))).rows]
    got = pd.read_csv(out / chk["file"], low_memory=False)
    assert chk["windows"] == [True, True], chk
    assert len(want) > 0 and set(got["designation"]) == set(want["designation"]) and chk["n_shown"] == len(want), "the window found other objects than the source code"
    print(f"OK: window check on {chk['platform']}: {len(got)} objects found and saved, as from source")


def main() -> int:
    exe = Path(sys.argv[1]).resolve()
    with tempfile.TemporaryDirectory() as tmp:
        frozen, source = Path(tmp) / "frozen", Path(tmp) / "source"
        p = subprocess.run(
            [str(exe), "--pipeline", "--raw-dir", str(V2 / "rawdata"), "--work", str(frozen)],
            capture_output=True,
            text=True,
            timeout=900,
        )
        print(p.stdout[-2000:], p.stderr[-2000:], sep="\n")
        assert p.returncode == 0, f"frozen pipeline exit code {p.returncode}"
        assert "[pipeline]" in p.stdout, "no progress on stdout (GUI progress would stay empty)"
        subprocess.run(
            [sys.executable, str(V2 / "pipeline.py"), "--raw-dir", str(V2 / "rawdata"), "--work", str(source)],
            check=True,
            capture_output=True,
            timeout=900,
        )
        a = pd.read_csv(frozen / "classified_objects.csv", low_memory=False).fillna("").astype(str)
        b = pd.read_csv(source / "classified_objects.csv", low_memory=False).fillna("").astype(str)
        assert len(a) > 0, "no objects classified"
        assert a.equals(b), "frozen result differs from the source run"
        print(f"OK: {len(a)} objects, identical to the source run")
        # the display code (2.65.0): line list and apparent colours inside the frozen build, against the same function from source.  No network: the spectrum
        # panel itself needs one, so this checks what it reads from the bundle (a missing line_list.csv made every spectrum fail to show before 2.65.0 was merged)
        out = Path(tmp) / "display_check.json"
        p = subprocess.run([str(exe), "--display-check", str(out)], capture_output=True, text=True, timeout=300)
        print(p.stdout[-1000:], p.stderr[-2000:], sep="\n")
        assert p.returncode == 0 and out.is_file(), f"frozen display check failed (exit code {p.returncode})"
        frozen_chk = json.loads(out.read_text(encoding="utf-8"))
        sys.path.insert(0, str(V2 / "app"))
        import display_check

        source_chk = display_check.run()
        for k in ("n_lines", "lines_sha256", "n_marks_galaxy", "rgb", "ok", "system", "bands"):
            assert frozen_chk[k] == source_chk[k], f"display check: {k} differs (frozen {frozen_chk[k]!r}, source {source_chk[k]!r})"
        assert frozen_chk["n_lines"] > 0 and any(frozen_chk["ok"]), frozen_chk
        print(f"OK: display check identical to the source run ({frozen_chk['n_lines']} lines, {sum(frozen_chk['ok'])} colours)")
        window_check(exe, frozen / "classified_objects.csv", Path(tmp) / "window")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
