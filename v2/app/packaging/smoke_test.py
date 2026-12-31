#!/usr/bin/env python3
"""Smoke test of a frozen Finding Objects build (no network).

Runs the bundled executable in ``--pipeline`` worker mode on the committed
NGC 4522 raw catalogues, checks that progress lines reach stdout (the GUI
reads them; a windowed build starts without stdout) and that the result is
identical to the same pipeline run from source.  Then the display code
(``--display-check``) and the windows (``--window-check``, 2.73.1): the build
opens its main window and the Find objects window and saves what it finds.
``QT_QPA_PLATFORM`` chooses the display of that check (default offscreen).
Last the command for other programs (``find-objects``, 2.74.0) next to the app.

    python v2/app/packaging/smoke_test.py dist/FindingObjects/FindingObjects[.exe]
"""

from __future__ import annotations
import json
import os
import subprocess
import sys
import tempfile
import time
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


def command_check(command: Path, results: Path, work: Path) -> None:
    """The frozen command gives the bytes of the source command, runs as its own search process, and that process ends with the command it belongs to."""
    ask = ["GALAXY or STAR", "--results", str(results), "--galaxy-parts", "--sort", "G", "--dataset", "Gaia DR3"]
    for form in ("json", "csv"):
        run = [
            subprocess.run([*program, *ask, "--format", form], capture_output=True, timeout=300)
            for program in ([str(command)], [sys.executable, str(V2 / "find.py")])
        ]
        assert run[0].returncode == run[1].returncode == 0, run
        assert run[0].stdout == run[1].stdout, f"the {form} answer differs from the source run"
        assert run[0].stdout.count(b"Gaia DR3 ") > 1, f"the {form} answer holds no objects to compare: {run[0].stdout[:2000]}"
    bad = subprocess.run([str(command), "QSO, z < 2", "--results", str(results)], capture_output=True, timeout=300)
    assert bad.returncode == 2 and bad.stdout == b"" and b"redshift or zmag" in bad.stderr, bad

    search = [str(command), "--pipeline", "--raw-dir", str(V2 / "rawdata"), "--work"]
    p = subprocess.run([*search, str(work / "alive")], capture_output=True, timeout=900, env={**os.environ, "FIND_OBJECTS_PARENT": str(os.getpid())})
    assert p.returncode == 0, p
    assert (work / "alive" / "classified_objects.csv").read_bytes() == (results / "classified_objects.csv").read_bytes()
    with subprocess.Popen([sys.executable, "-c", "import time; time.sleep(1)"]) as owner:
        t = time.monotonic()
        p = subprocess.run([*search, str(work / "ended")], capture_output=True, timeout=900, env={**os.environ, "FIND_OBJECTS_PARENT": str(owner.pid)})
        seconds = time.monotonic() - t
    assert p.returncode == 1 and not (work / "ended" / "objects_summary.csv").exists(), f"the search went on without its command: {p}"
    print(f"OK: find-objects gives the answers of the source run; its search process ended {seconds:.1f} s after a start with a 1 s owner")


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
        command_check(exe.with_name("find-objects" + exe.suffix), frozen, Path(tmp) / "command")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
