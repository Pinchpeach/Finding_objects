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
import time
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


def test_skip_leaves_a_named_slab_file_out_lists_it_with_its_hash_and_does_not_touch_the_tarball(tmp_path):
    """PREREG ADDENDUM 5c: main slab 36 was recorded ok with 0 rows; the third run does not take that file over, so that the collector asks it again."""
    good, empty = _gz(b"source_id\n1\n"), _gz(b"source_id\n")
    tb = _tar(tmp_path / "d4.tar.gz", {"./slabs/pilot_s00.csv.gz": good, "./slabs/main_s35.csv.gz": good, "./slabs/main_s36.csv.gz": empty, "./slabs/main_s37.csv.gz": good})
    before = tb.read_bytes()
    out = tmp_path / "d4"
    assert R.main(_args(tb, out, _sums(tb, tmp_path / "SHA256SUMS")) + ["--skip", "main_s36.csv.gz"]) == 0
    assert sorted(p.name for p in (out / "slabs").iterdir()) == ["main_s35.csv.gz", "main_s37.csv.gz", "pilot_s00.csv.gz"]  # 36 is not there: the collector asks it
    lines = (out / "resume_inputs.sha256").read_text().splitlines()
    assert f"# skipped main_s36.csv.gz {hashlib.sha256(empty).hexdigest()} (not taken over: asked again)" in lines  # the record of what was left out
    assert not any(l.endswith("main_s36.csv.gz") and not l.startswith("#") for l in lines)  # and it is not in the list of what was taken over
    assert tb.read_bytes() == before  # the stored copy of the earlier run is untouched


def test_skipped_dir_keeps_the_left_out_file_byte_for_byte_outside_the_slab_folder_and_its_hash_is_the_listed_one(tmp_path):
    """ADDENDUM 5c rule 4: the original empty answer stays in the evidence (``skipped_inputs/`` of the new run's d4.tar.gz), and a later resume must not read it as a slab."""
    good, empty = _gz(b"source_id\n1\n"), _gz(b"source_id\n")
    tb = _tar(tmp_path / "d4.tar.gz", {"./slabs/main_s35.csv.gz": good, "./slabs/main_s36.csv.gz": empty})
    out = tmp_path / "d4"
    assert R.main(_args(tb, out) + ["--skip", "main_s36.csv.gz", "--skipped-dir", str(out / "skipped_inputs")]) == 0
    kept = out / "skipped_inputs" / "main_s36.csv.gz"
    assert kept.read_bytes() == empty and hashlib.sha256(kept.read_bytes()).hexdigest() in (out / "resume_inputs.sha256").read_text()
    assert [p.name for p in (out / "slabs").iterdir()] == ["main_s35.csv.gz"]  # not among the slabs the collector would skip as done
    again = _tar(tmp_path / "again.tar.gz", {f"./{p.relative_to(out).as_posix()}": p.read_bytes() for p in sorted(out.rglob("*.gz"))})  # the packed folder of that run
    out2 = tmp_path / "d4b"
    assert R.main(_args(again, out2)) == 0 and [p.name for p in (out2 / "slabs").iterdir()] == ["main_s35.csv.gz"]  # a resume of the resume does not take the skipped file as a slab


@pytest.mark.parametrize("bad", [["main_s36.csv"], ["main_s99.csv.gz"], ["../main_s36.csv.gz"], ["main_s36.csv.gz", "main_s40.csv.gz"]])
def test_skip_stops_before_anything_is_taken_over_for_a_name_that_is_not_a_slab_file_of_the_tarball(tmp_path, bad):
    tb = _tar(tmp_path / "d4.tar.gz", {"./slabs/pilot_s00.csv.gz": _gz(b"x"), "./slabs/main_s36.csv.gz": _gz(b"x")})
    out = tmp_path / "d4"
    with pytest.raises(SystemExit):
        R.main(_args(tb, out) + [a for n in bad for a in ("--skip", n)])
    assert not list((out / "slabs").glob("*")) if (out / "slabs").exists() else True  # nothing was copied


def test_the_workflow_passes_the_skip_names_to_the_restore_tool_and_checks_them_in_the_plan_step():
    wf = yaml.safe_load(WF.read_text())
    assert "resume_skip" in (wf.get("on") or wf.get(True))["workflow_dispatch"]["inputs"]  # PyYAML reads the key "on" as True
    text = WF.read_text()
    assert text.count("--prev-state /tmp/d4/resume_prev_state.json --skipped-dir /tmp/d4/skipped_inputs $skip_args") == 2 and "RESUME_SKIP" in text  # both sources pass the skip names and keep the skipped files
    assert 'elif [ -n "$RESUME_SKIP" ]; then' in text  # a skip without any input is refused, not silently ignored
    # the collector is still the same file and the command still the real one
    assert "timeout --signal=INT --kill-after=3m 345m python -u v2/benchmark/gaia_dr4/collect_dr4_crf4.py --out /tmp/d4 --tries 8 --wait 90" in text


@pytest.mark.parametrize("skip,resume_from,part,ok", [("", "", "d4", True), ("main_s36.csv.gz", "47648955661", "d4", True), ("main_s36.csv.gz main_s40.csv.gz", "47648955661", "d4", True), ("main_s36.csv.gz", "", "d4", False),
                                                      ("main_s36.csv.gz", "47648955661", "d2", False), ("main_s36.csv", "47648955661", "d4", False), ("main_s36.csv.gz; rm -rf /", "47648955661", "d4", False), ("$(id)_s36.csv.gz", "47648955661", "d4", False)])
def test_the_plan_step_takes_skip_names_for_a_d4_resume_only(skip, resume_from, part, ok):
    wf = yaml.safe_load(WF.read_text())
    step = [x for x in wf["jobs"]["plan"]["steps"] if x.get("name", "").startswith("The skip input")][0]
    done = subprocess.run(["bash", "-ec", step["run"]], capture_output=True, text=True, env={"RESUME_SKIP": skip, "RESUME_FROM": resume_from, "PART": part, "PATH": "/usr/bin:/bin"})
    assert (done.returncode == 0) is ok, done.stdout + done.stderr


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


# The fake collector of the time-limit test.  It records the signal state it STARTS with (what a real collector inherits through bash and timeout), sets its own state, and, when it gets SIGINT, leaves a marker
# before it re-raises: so a failure says whether the signal ARRIVED, which "exit code 137" alone does not.
_FAKE_SLOW_COLLECTOR = """
import pathlib, signal, sys, time
out = pathlib.Path(sys.argv[sys.argv.index('--out') + 1])
(out / 'slabs').mkdir(parents=True, exist_ok=True)
def sig():
    try:
        return ' '.join(' '.join(l.split()) for l in pathlib.Path('/proc/self/status').read_text().splitlines() if l.startswith(('SigBlk', 'SigIgn', 'SigCgt')))
    except OSError:
        return 'no /proc/self/status'
(out / 'sig_at_start.txt').write_text(sig())
@STATE@
(out / 'sig_after_setup.txt').write_text(sig())
(out / 'slabs' / 'main_s01.csv.gz').write_bytes(b'x')
t0 = time.monotonic()
try:
    time.sleep(60)
except KeyboardInterrupt:
    (out / 'got_sigint.txt').write_text('%.2f s after the start' % (time.monotonic() - t0))
    raise
"""
_STATE = {
    "handled": "signal.signal(signal.SIGINT, signal.default_int_handler); signal.pthread_sigmask(signal.SIG_UNBLOCK, {signal.SIGINT})",
    "blocked": "signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGINT})",
}


def _read(path: Path) -> str:
    return path.read_text().strip() if path.exists() else "(not written)"


def _own_signal_state() -> str:
    try:
        return " ".join(" ".join(l.split()) for l in Path("/proc/self/status").read_text().splitlines() if l.startswith(("SigBlk", "SigIgn", "SigCgt")))
    except OSError:
        return "no /proc/self/status"


def _probe_timeout(tmp: Path, fake: Path) -> str:
    """Only run when the time-limit test did not end as expected (about 14 s): the same fake collector straight under ``timeout`` (no bash script around it) and a plain ``sleep`` (no Python at all), with and without
    ``--kill-after``, so that "the script", "Python" and "timeout itself" can be told apart from one log."""
    out = tmp / "probe"
    (out / "slabs").mkdir(parents=True)
    rows = []
    for label, flags, cmd in (
        ("fake collector, INT + kill-after 3s", ["--signal=INT", "--kill-after=3s"], [sys.executable, str(fake), "--out", str(out)]),
        ("sleep 30, INT + kill-after 3s", ["--signal=INT", "--kill-after=3s"], ["sleep", "30"]),
        ("sleep 30, INT, no kill-after", ["--signal=INT"], ["sleep", "30"]),
        ("sleep 30, TERM (default), no kill-after", [], ["sleep", "30"]),
    ):
        t = time.monotonic()
        p = subprocess.run(["timeout", *flags, "2s", *cmd], capture_output=True, text=True)
        rows.append(f"  {label}: exit {p.returncode} after {time.monotonic() - t:.1f} s")
    rows.append(f"  (fake collector probe) SIGINT reached it: {_read(out / 'got_sigint.txt')}")
    return "\n".join(rows)


def _expected_codes(sigint: str, version_line: str) -> tuple[set[int], bool]:
    """The exit codes a time limit may end with, for this ``timeout`` and this collector; second value: whether the ``timeout`` is GNU.

    GNU: a collector that takes SIGINT ends 124, one that cannot (SIGINT blocked) needs the KILL after ``--kill-after``: 137.
    Any other ``timeout`` (the runner has the Rust one, uutils): 137 for the collector that cannot take SIGINT as well, and 124 or 137 for the one that can, because uutils 0.10.0 was MEASURED to KILL at once
    when ``--kill-after`` is given (see the test's docstring), whereas 124 is what a fixed uutils would give.  Both are the time limit for the workflow."""
    gnu = "GNU" in version_line
    if sigint == "blocked":
        return {137}, gnu
    return ({124} if gnu else {124, 137}), gnu


@pytest.mark.parametrize("sigint", ["handled", "blocked"])
def test_the_time_limit_is_a_failed_step_with_exit_code_124_or_137_and_a_note_not_a_cancelled_job(tmp_path, sigint):
    """A collector that does not finish in time gets SIGINT; the step fails and writes ``timeout_note.json``; slabs written so far stay.  (Shortened to 2 s + 3 s; the workflow says 345m + 3m.)

    The exit code depends on the ``timeout`` in use and on whether the collector ends on the signal (124 = it ended by SIGINT, 137 = it was KILLed).  MEASURED on the GitHub runner (ubuntu-26.04, Image Version
    20261129.15.1; Test Preprocess run 47663529654, commit 52903bb, diagnostics of this test): its ``timeout`` is **uutils coreutils 0.10.0** (``/usr/bin/timeout -> /usr/lib/cargo/bin/coreutils/timeout``), the signal
    state of the pytest process and of the collector is normal (SigBlk 0, SIGINT not ignored, handler installed), and yet SIGINT never reached the collector.  Direct probes there: ``timeout --signal=INT --kill-after=3s 2s``
    on this fake collector and on a plain ``sleep 30`` both ended **137 after 2.0 s** (no 3 s grace), ``--signal=INT`` alone ended 124 after 2.0 s, and the default TERM ended 124.  So with ``--kill-after`` that
    ``timeout`` KILLs at the deadline.  Whether this is a known uutils bug was not checked; the statement is "the behaviour measured on that runner".  Earlier explanations here were wrong: a blocked signal mask on the
    runner (commits 3b62f3e, 1db993c) and an ignored SIGINT were both refuted by that log.  Locally (GNU timeout 9.4) the handled collector ends 124 and a SIGINT *blocked* in the collector ends 137.
    For the real run this means: at 345 minutes the collector is KILLed at once (137), which the workflow counts as the time limit like 124 (PREREG ADDENDUM 5, rule 5); it loses nothing, because ``finish()`` does not run on
    SIGINT either.  A slab being written at that moment can be truncated: the restore step drops a file that is not a complete gzip.  So the test expects what the ``timeout`` in use does (``_expected_codes``), keeps its
    diagnostics (they are in the assertion message) and is not skipped.
    """
    (tmp_path / "d4" / "slabs").mkdir(parents=True)
    (tmp_path / "d4" / "slabs" / "pilot_s00.csv.gz").write_bytes(_gz(b"x"))
    fake = tmp_path / "slow.py"
    fake.write_text(_FAKE_SLOW_COLLECTOR.replace("@STATE@", _STATE[sigint]))
    sh = _collect_script(tmp_path, f"{sys.executable} {fake}", "2s")
    version = subprocess.run(["bash", "-c", 'timeout --version 2>&1 | head -1; echo "path: $(command -v timeout) -> $(readlink -f "$(command -v timeout)")"; grep PRETTY_NAME /etc/os-release; uname -sr'], capture_output=True, text=True).stdout.strip().replace("\n", "; ")
    codes, gnu = _expected_codes(sigint, version.split("; ")[0])
    t_start = time.monotonic()
    done = subprocess.run(["bash", "-ec", sh], capture_output=True, text=True)
    wall = time.monotonic() - t_start
    # everything below up to the assertions only gathers; nothing here can fail the test
    d4 = tmp_path / "d4"
    diag = "\n".join([
        f"time-limit diagnostics ({sigint}, expected exit {sorted(codes)}, got {done.returncode}, wall {wall:.1f} s):",
        f"  timeout: {version}",
        f"  pytest process: {_own_signal_state()}",
        f"  collector at start: {_read(d4 / 'sig_at_start.txt')}",
        f"  collector after its own setup: {_read(d4 / 'sig_after_setup.txt')}",
        f"  SIGINT reached the collector: {_read(d4 / 'got_sigint.txt')}",
        f"  timeout_note.json: {_read(d4 / 'timeout_note.json')}",
        f"  script stdout tail: {done.stdout.strip()[-400:]!r}",
        f"  script stderr tail: {done.stderr.strip()[-400:]!r}",
    ])
    if done.returncode not in codes:
        diag += "\n  probes:\n" + _probe_timeout(tmp_path, fake)
    started = _read(d4 / "sig_at_start.txt")
    m = re.search(r"SigBlk: ([0-9a-f]+)", started)
    if sigint == "handled" and m and int(m.group(1), 16) & (1 << (signal.SIGINT - 1)):
        warnings.warn(f"this test started with SIGINT blocked in its signal mask ({started}): a process started from here inherits it, SIGINT does not reach it, and a time limit ends with 137, not 124")
    assert (d4 / "timeout_note.json").exists(), diag
    note = json.loads((d4 / "timeout_note.json").read_text())
    if sigint == "handled" and not gnu and done.returncode == 137:
        warnings.warn(f"this timeout is not GNU ({version}): with --kill-after it KILLed the collector at once (137) and SIGINT did not reach it; measured on the GitHub runner, uutils 0.10.0, Test Preprocess run 47663529654")
    assert done.returncode in codes, diag
    assert note["exit_code"] == done.returncode and note["ended_by_time_limit"] is True, diag
    assert note["commit"] == "abc123" and note["slab_files_at_start"] == 1 and note["slab_files_at_end"] == 2 and note["run_info_json_present"] is False, diag
    assert note["start"] <= note["end"] and re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", note["start"]), diag


def test_a_collector_that_finishes_in_time_leaves_exit_code_zero_and_a_note_saying_so(tmp_path):
    fake = tmp_path / "quick.py"
    fake.write_text("import pathlib, sys\nout = pathlib.Path(sys.argv[sys.argv.index('--out') + 1])\n(out / 'run_info.json').write_text('{}')\n")
    sh = _collect_script(tmp_path, f"{sys.executable} {fake}", "30s")
    done = subprocess.run(["bash", "-ec", sh], capture_output=True, text=True)
    note = json.loads((tmp_path / "d4" / "timeout_note.json").read_text())
    assert done.returncode == 0 and note["exit_code"] == 0 and note["ended_by_time_limit"] is False and note["run_info_json_present"] is True


@pytest.mark.parametrize("skip", ["", "main_s36.csv.gz"])
def test_the_note_records_which_slab_files_were_left_out_of_the_resume(tmp_path, skip):
    """ADDENDUM 5c: the skip list is part of what the run was told, so it is in ``timeout_note.json`` (empty when nothing was skipped)."""
    fake = tmp_path / "quick.py"
    fake.write_text("import pathlib, sys\nout = pathlib.Path(sys.argv[sys.argv.index('--out') + 1])\n(out / 'run_info.json').write_text('{}')\n")
    sh = _collect_script(tmp_path, f"{sys.executable} {fake}", "30s")
    done = subprocess.run(["bash", "-ec", sh], capture_output=True, text=True, env={**os.environ, "RESUME_SKIP": skip})
    assert done.returncode == 0 and json.loads((tmp_path / "d4" / "timeout_note.json").read_text())["resume_skip"] == skip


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
