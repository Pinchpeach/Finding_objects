"""The resume of a cut D4 run (PREREG_DR4_CRITERIA_2026-12-06 ADDENDUM 4): ``restore_d4_slabs.py``, the workflow input that calls it, and the ``timeout`` that turns the time limit into a failed step (the store step's printer is tested in test_dr4_criteria_store.py).

Synthetic tarballs and states only; no archive is asked."""

from __future__ import annotations

import gzip
import hashlib
import importlib.util
import io
import json
import os
import re
import signal
import subprocess
import sys
import tarfile
import warnings
from pathlib import Path

import pytest
import yaml

V2 = Path(__file__).resolve().parents[2]
G4 = V2 / "benchmark" / "gaia_dr4"
WF = V2.parent / ".github" / "workflows" / "v2_gaia_dr4_criteria.yml"
spec = importlib.util.spec_from_file_location("restore_d4_slabs", G4 / "restore_d4_slabs.py")
R = importlib.util.module_from_spec(spec)
spec.loader.exec_module(R)


def _gz(text: bytes) -> bytes:
    return gzip.compress(text)


def _tar(path: Path, members: dict[str, bytes], links: dict[str, str] | None = None) -> Path:
    with tarfile.open(path, "w:gz") as tar:
        for name, data in members.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
        for name, target in (links or {}).items():
            info = tarfile.TarInfo(name)
            info.type = tarfile.SYMTYPE
            info.linkname = target
            tar.addfile(info)
    return path


def _sums(tarball: Path, dest: Path, sha: str | None = None) -> Path:
    dest.write_text(f"{sha or hashlib.sha256(tarball.read_bytes()).hexdigest()}  {tarball.name}\n")
    return dest


def _args(tb, out, sums=None):
    a = ["--tarball", str(tb), "--slabs-dir", str(out / "slabs"), "--list", str(out / "resume_inputs.sha256"), "--prev-state", str(out / "resume_prev_state.json")]
    return a + (["--sums", str(sums)] if sums else [])


def test_takes_over_only_complete_slab_files_with_the_collectors_names_keeps_the_previous_state_and_lists_everything(tmp_path):
    good = _gz(b"source_id\n1\n")
    state = json.dumps({"tool": "collect_dr4_crf4.py", "passes": {"pilot": {"0": {"ok": True, "rows": 3, "attempts": 2}}}}).encode()
    tb = _tar(tmp_path / "d4.tar.gz", {
        "./slabs/pilot_s00.csv.gz": good, "./slabs/main_s07.csv.gz": good, "./slabs/topup2_s63.csv.gz": good,
        "./slabs/main_s08.csv.gz": good[:-6],  # a run cut while the file was written
        "./collection_state.json": state, "./strata.csv": b"x", "./gaia_dr4_crf4.csv.gz": good,  # not slabs
        "./slabs/evil.csv.gz": good, "./slabs/main_s1.csv.gz": good, "./slabs/sub/main_s01.csv.gz": good, "./slabs/../escape_s00.csv.gz": good,
    }, links={"./slabs/main_s09.csv.gz": "/etc/passwd"})
    sums = _sums(tb, tmp_path / "SHA256SUMS")
    out = tmp_path / "d4"
    assert R.main(_args(tb, out, sums)) == 0
    assert sorted(p.name for p in (out / "slabs").iterdir()) == ["main_s07.csv.gz", "pilot_s00.csv.gz", "topup2_s63.csv.gz"]
    assert not (tmp_path / "escape_s00.csv.gz").exists() and not (out / "escape_s00.csv.gz").exists()
    assert (out / "resume_prev_state.json").read_bytes() == state  # the attempt records of the earlier slabs are not lost
    lines = (out / "resume_inputs.sha256").read_text().splitlines()
    sha = hashlib.sha256(good).hexdigest()
    assert lines[0] == f"# tarball {hashlib.sha256(tb.read_bytes()).hexdigest()}  d4.tar.gz (checked against SHA256SUMS)"
    assert lines[1] == f"# state {hashlib.sha256(state).hexdigest()}  resume_prev_state.json"
    assert lines[2:5] == [f"{sha}  main_s07.csv.gz", f"{sha}  pilot_s00.csv.gz", f"{sha}  topup2_s63.csv.gz"]
    assert len(lines) == 6 and lines[5].startswith("# dropped main_s08.csv.gz")  # the cut slab is listed and is asked again by the collector


def test_a_tarball_that_differs_from_the_stored_sums_or_is_not_listed_stops_before_anything_is_taken_over(tmp_path):
    tb = _tar(tmp_path / "d4.tar.gz", {"./slabs/pilot_s00.csv.gz": _gz(b"x")})
    wrong = _sums(tb, tmp_path / "wrong", sha="0" * 64)
    unlisted = tmp_path / "unlisted"
    unlisted.write_text(f"{hashlib.sha256(tb.read_bytes()).hexdigest()}  another.tar.gz\n")
    for i, sums in enumerate((wrong, unlisted)):
        out = tmp_path / f"o{i}"
        with pytest.raises(SystemExit):
            R.main(_args(tb, out, sums))
        assert not (out / "slabs").exists() and not (out / "resume_inputs.sha256").exists()


def test_the_artifact_path_has_no_sums_so_the_tarball_hash_is_recorded_and_the_list_says_it_was_not_checked(tmp_path):
    tb = _tar(tmp_path / "d4.tar.gz", {"./slabs/main_s00.csv.gz": _gz(b"x")})
    out = tmp_path / "d4"
    assert R.main(_args(tb, out)) == 0
    head = (out / "resume_inputs.sha256").read_text().splitlines()[0]
    assert head == f"# tarball {hashlib.sha256(tb.read_bytes()).hexdigest()}  d4.tar.gz (only recorded: no SHA256SUMS given)"
    assert [p.name for p in (out / "slabs").iterdir()] == ["main_s00.csv.gz"] and not (out / "resume_prev_state.json").exists()  # a tarball without a state file leaves none


def test_the_names_are_exactly_the_ones_the_collector_writes():
    """The pattern is tied to ``collect_dr4_crf4.run_pass`` (``slabs/<label>_s<kk>.csv.gz``; labels pilot, main, topup<r>), so a renamed file there breaks this test and not the resume."""
    src = (G4 / "collect_dr4_crf4.py").read_text()
    assert 'f"{label}_s{k:02d}.csv.gz"' in src and '"pilot"' in src and '"main"' in src and 'f"topup{r}"' in src
    for name in ("pilot_s00.csv.gz", "main_s63.csv.gz", "topup1_s05.csv.gz", "topup3_s63.csv.gz"):
        assert R.SLAB_NAME.match(name)
    for name in ("pilot_s0.csv.gz", "main_s100.csv.gz", "topup_s01.csv.gz", "main_s01.csv", "x_main_s01.csv.gz"):
        assert not R.SLAB_NAME.match(name)


def test_the_workflow_has_a_numeric_d4_only_resume_with_two_sources_and_restores_before_the_collector_runs():
    wf = WF.read_text()
    assert "resume_from:" in wf and "restore_d4_slabs.py" in wf
    assert wf.index("restore_d4_slabs.py") < wf.index("collect_dr4_crf4.py --out /tmp/d4")  # the slabs are in place before the collector looks for them
    assert "[!0-9]" in wf and 'PART" != "d4"' in wf  # the run number is checked and the input belongs to d4 only
    # source 1: the stored copy with its SHA256SUMS; source 2: the previous run's artifact, only when there is no stored copy
    assert "ref=validation-data" in wf and "steps.stored.outputs.found != 'true'" in wf
    assert "actions/download-artifact@v4" in wf and "run-id: ${{ github.event.inputs.resume_from }}" in wf and "github-token: ${{ github.token }}" in wf
    crf4 = wf[wf.index("  crf4:"):wf.index("  vari:")]
    assert "actions: read" in crf4 and "timeout-minutes: 360" in crf4  # the artifact of another run needs the permission; 360 is the most a hosted job may have
    assert "d4.resume_inputs.sha256" in crf4 and "d4.resume_prev_state.json" in crf4  # both records are packed and stored with the run
    assert "# no input" in crf4  # neither source: the run asks every slab, and says so
    # the collector itself is not touched by the resume: no resume flag in it
    assert "resume" not in (G4 / "collect_dr4_crf4.py").read_text().lower().replace("resumable", "")


def _collect_script(tmp: Path, command: str, limit: str) -> str:
    """The real ``run`` script of the crf4 collect step, with the collector, the 345 minutes and the output folder replaced so that it can run here (each replacement must have taken place)."""
    wf = yaml.safe_load(WF.read_text())
    step = [x for x in wf["jobs"]["crf4"]["steps"] if x.get("name", "").startswith("Collect the Gaia-CRF4")][0]
    sh = step["run"]
    real = "timeout --signal=INT --kill-after=3m 345m python -u v2/benchmark/gaia_dr4/collect_dr4_crf4.py"
    delay = 'd=$((RANDOM % 60)); echo "start delay $d s"; sleep $d\n'
    assert real in sh and delay in sh and "--out /tmp/d4 --tries 8 --wait 90" in sh
    sh = sh.replace(delay, "").replace(real, f"timeout --signal=INT --kill-after=3s {limit} {command}")  # the flags after the collector stay: --out /tmp/d4 --tries 8 --wait 90
    sh = sh.replace("/tmp/d4", str(tmp / "d4")).replace("${{ github.sha }}", "abc123")
    assert "${{" not in sh and "/tmp/d4" not in sh and "345m" not in sh
    return sh


@pytest.mark.parametrize("sigint,code", [("handled", 124), ("blocked", 137)])
def test_the_time_limit_is_a_failed_step_with_exit_code_124_or_137_and_a_note_not_a_cancelled_job(tmp_path, sigint, code):
    """A collector that does not finish in time gets SIGINT; the step fails and writes ``timeout_note.json``; slabs written so far stay.  (Shortened to 2 s + 3 s; the workflow says 345m + 3m.)

    The exit code depends on whether the collector can take the signal: 124 = it ended by SIGINT, 137 = ``--kill-after`` had to KILL it.  On the GitHub runner the fake collector (a plain ``time.sleep``) needed the KILL
    (Test Preprocess run 47648408332, commit 9dc6da3: 137 instead of 124, while the same test passed here).  Why is NOT established.  Checked here with GNU timeout 9.4: SIGINT *ignored* in a parent does not get
    through to the child (timeout installs its own handler, which an exec resets) so that is not the cause; a SIGINT *blocked* in the signal mask is inherited across exec and reproduces the 137.  Whether the runner
    blocks it (or something else) is unchecked: a handler alone did not help there (Test Preprocess run 47661954579, commit 3b62f3e: the handled case ended 137 too), which fits a blocked mask (a handler does not
    unblock) but is not a direct reading of SigBlk; this test records the mask it starts with and warns when SIGINT is in it.  So the fake collector sets its own state and both ends are tested whatever the environment hands down.  The workflow counts both as the time limit (PREREG ADDENDUM 5,
    rule 5), so the outcome of a real run does not depend on the cause.
    """
    (tmp_path / "d4" / "slabs").mkdir(parents=True)
    (tmp_path / "d4" / "slabs" / "pilot_s00.csv.gz").write_bytes(_gz(b"x"))
    fake = tmp_path / "slow.py"
    state = "signal.signal(signal.SIGINT, signal.default_int_handler); signal.pthread_sigmask(signal.SIG_UNBLOCK, {signal.SIGINT})" if sigint == "handled" else "signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGINT})"
    fake.write_text(
        "import pathlib, signal, sys, time\n"
        "out = pathlib.Path(sys.argv[sys.argv.index('--out') + 1])\n"
        "try:\n"  # the mask this process STARTS with (what a real collector inherits), before the test changes it
        "    (out / 'sigblk.txt').write_text([l.split()[1] for l in open('/proc/self/status') if l.startswith('SigBlk')][0])\n"
        "except OSError:\n"
        "    pass\n"
        f"{state}\n"
        "(out / 'slabs' / 'main_s01.csv.gz').write_bytes(b'x')\n"
        "time.sleep(60)\n")
    sh = _collect_script(tmp_path, f"{sys.executable} {fake}", "2s")
    done = subprocess.run(["bash", "-ec", sh], capture_output=True, text=True)
    note = json.loads((tmp_path / "d4" / "timeout_note.json").read_text())
    assert done.returncode == code and note["exit_code"] == code and note["ended_by_time_limit"] is True
    assert note["commit"] == "abc123" and note["slab_files_at_start"] == 1 and note["slab_files_at_end"] == 2 and note["run_info_json_present"] is False
    assert note["start"] <= note["end"] and re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", note["start"])
    seen = tmp_path / "d4" / "sigblk.txt"
    if sigint == "handled" and seen.exists() and int(seen.read_text(), 16) & (1 << (signal.SIGINT - 1)):
        warnings.warn(f"this test started with SIGINT blocked in its signal mask (SigBlk={seen.read_text()}): a process started from here inherits it, SIGINT does not reach it, and a time limit ends with 137, not 124")


def test_a_collector_that_finishes_in_time_leaves_exit_code_zero_and_a_note_saying_so(tmp_path):
    fake = tmp_path / "quick.py"
    fake.write_text("import pathlib, sys\nout = pathlib.Path(sys.argv[sys.argv.index('--out') + 1])\n(out / 'run_info.json').write_text('{}')\n")
    sh = _collect_script(tmp_path, f"{sys.executable} {fake}", "30s")
    done = subprocess.run(["bash", "-ec", sh], capture_output=True, text=True)
    note = json.loads((tmp_path / "d4" / "timeout_note.json").read_text())
    assert done.returncode == 0 and note["exit_code"] == 0 and note["ended_by_time_limit"] is False and note["run_info_json_present"] is True


def test_a_collector_that_fails_for_its_own_reasons_is_not_called_a_time_limit(tmp_path):
    fake = tmp_path / "bad.py"
    fake.write_text("import sys\nsys.exit(1)\n")
    sh = _collect_script(tmp_path, f"{sys.executable} {fake}", "30s")
    done = subprocess.run(["bash", "-ec", sh], capture_output=True, text=True)
    note = json.loads((tmp_path / "d4" / "timeout_note.json").read_text())
    assert done.returncode == 1 and note["exit_code"] == 1 and note["ended_by_time_limit"] is False


def test_the_workflow_wraps_the_real_collector_in_timeout_and_packs_the_note():
    wf = WF.read_text()
    assert "timeout --signal=INT --kill-after=3m 345m python -u v2/benchmark/gaia_dr4/collect_dr4_crf4.py --out /tmp/d4 --tries 8 --wait 90" in wf
    crf4 = wf[wf.index("  crf4:"):wf.index("  vari:")]
    assert "timeout-minutes: 360" in crf4 and "out/d4.timeout_note.json" in crf4  # 345 + 3 + the steps around it fit in 360
    assert "d4.timeout_note.json" in (G4 / "answers_summary.py").read_text()  # the summary prints it with the answers


@pytest.mark.parametrize("resume_from,store_from,part,ok", [("", "", "d4", True), ("47617306867", "", "d4", True), ("12a", "", "d4", False), ("47617306867", "", "d2", False), ("47617306867", "47617306867", "d4", False), ("", "47617306867", "d4", True)])
def test_the_plan_step_takes_a_run_number_for_d4_only_and_never_both_modes(resume_from, store_from, part, ok):
    wf = yaml.safe_load(WF.read_text())
    step = [x for x in wf["jobs"]["plan"]["steps"] if x.get("name", "").startswith("The resume input")][0]
    done = subprocess.run(["bash", "-ec", step["run"]], capture_output=True, text=True, env={"RESUME_FROM": resume_from, "STORE_FROM": store_from, "PART": part, "PATH": "/usr/bin:/bin"})
    assert (done.returncode == 0) is ok
