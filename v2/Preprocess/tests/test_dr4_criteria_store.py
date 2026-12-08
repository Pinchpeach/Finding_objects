"""The storage of a DR4 criteria part (PREREG_DR4_CRITERIA_2026-12-06 ADDENDUM 4): the summary printer of the ``store`` step and the ``store_from`` mode that moves an earlier run's artifact to ``validation-data`` unchanged.

Found 2026-12-06: the ``store`` step of every D4 run died in its printer (a cut run: ``KeyError: 'batches'``; a finished one: ``'list' object has no attribute 'items'``) before the commit.  Synthetic states and zips only."""

from __future__ import annotations

import hashlib
import importlib.util
import io
import json
import re
import subprocess
import sys
import tarfile
import textwrap
import zipfile
from pathlib import Path

import pytest
import yaml

V2 = Path(__file__).resolve().parents[2]
G4 = V2 / "benchmark" / "gaia_dr4"
WF = V2.parent / ".github" / "workflows" / "v2_gaia_dr4_criteria.yml"


def _load(name):
    spec = importlib.util.spec_from_file_location(name, G4 / f"{name}.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


A = _load("answers_summary")
ST = _load("store_artifact_run")

# the shapes of the states, as the collectors write them -----------------------------------------------------------------------------------------------------
D1 = {"tool": "collect_dr4_truth_features.py", "second_pass_of": None, "batches": {"0": {"ok": True, "rows": 5, "attempts": 1}, "1": {"ok": False, "rows": 0, "attempts": 3, "reason": "busy"}}}
D1_VARI = {"tool": "collect_dr4_vari_supplement.py", "ids_sha256": "ab", "chunks": {"0": {"ok": True, "rows": 4}, "1": {"ok": False, "rows": 0}}}
D2 = {"regions": {"c1": {"DR3": {"rows": 5, "ok": True, "attempts": 1}, "DR4": {"rows": 6, "ok": True, "attempts": 2}, "extras": {"nss_two_body_orbit": {"ok": True, "rows": 1, "seconds": 3.0}, "cstar_udf": {"ok": False, "reason": "no udf"}}},
                    "c2": {"DR3": {"rows": 0, "ok": False, "attempts": 3}, "retried": True, "first_pass": {"DR3": {"attempts": 3, "ok": False, "reason": "x", "rows": 0}}}}}
D4_ROWS = [{"stratum": "G<17", "threshold": 10, "rows_below_threshold": 25000, "rows_kept": 20000, "cap_reached": True, "complete_below_threshold": True, "members_est_pilot": 1.0e5, "members_est_main": 9.9e4},
           {"stratum": "17-18", "threshold": 20, "rows_below_threshold": 100, "rows_kept": 100, "cap_reached": False, "complete_below_threshold": True, "members_est_pilot": 1.0e3, "members_est_main": 1.1e3}]
D4_PASSES = {"pilot": {"0": {"ok": True, "rows": 10, "attempts": 1}}, "main": {"0": {"ok": True, "rows": 5, "attempts": 1}, "1": {"ok": False, "rows": 0, "attempts": 8, "reason": "408"}}}
D4_FINISHED = {"tool": "collect_dr4_crf4.py", "cap": 20000, "n_slabs": 64, "passes": D4_PASSES, "pilot": {"rows": [1]}, "rows": 20100, "strata": D4_ROWS}  # state["strata"] is a LIST of rows
D4_CUT = {"tool": "collect_dr4_crf4.py", "cap": 20000, "n_slabs": 64, "passes": D4_PASSES}  # no strata, no batches
D4_PILOT_FAILED = {"tool": "collect_dr4_crf4.py", "passes": {"pilot": {"8": {"ok": False}}}, "failed_slabs": {"pilot": [8]}}


def _run(tmp_path, files: dict[str, object]) -> subprocess.CompletedProcess:
    for name, state in files.items():
        (tmp_path / name).write_text(state if isinstance(state, str) else json.dumps(state))
    return subprocess.run([sys.executable, "-I", str(G4 / "answers_summary.py"), "--dir", str(tmp_path)], capture_output=True, text=True)


@pytest.mark.parametrize("name,state", [("d1.collection_state.json", D1), ("d1v.supplement_state.json", D1_VARI), ("d2-00.collection_state.json", D2), ("d4.collection_state.json", D4_FINISHED),
                                       ("d4.collection_state.json", D4_CUT), ("d4.collection_state.json", D4_PILOT_FAILED), ("d4.resume_prev_state.json", D4_CUT), ("x.collection_state.json", {"something": "else"})])
def test_the_summary_survives_every_state_shape_so_the_raw_files_are_always_stored(tmp_path, name, state):
    done = _run(tmp_path, {name: state})
    assert done.returncode == 0, done.stderr
    assert f"== {name}" in done.stdout and "could not summarize" not in done.stdout


def test_a_d4_slab_recorded_ok_with_zero_rows_is_flagged_in_the_summary(tmp_path):
    """Main slab 36 of run 47648955661 was ok with 0 rows (the collector accepts an empty answer); PREREG ADDENDUM 5c does not, so the summary says so.  Nothing is added for a state without such a slab."""
    state = {**D4_CUT, "passes": {"main": {"35": {"ok": True, "rows": 2716, "attempts": 1}, "36": {"ok": True, "rows": 0, "attempts": 2, "reason": "truncated"}, "37": {"ok": False, "rows": 0, "attempts": 8}}}}
    out = _run(tmp_path, {"d4.collection_state.json": state}).stdout
    assert "pass main slabs 3 not ok ['37'] rows 2716 OK WITH 0 ROWS ['36']" in out
    assert "OK WITH 0 ROWS" not in _run(tmp_path, {"d4.collection_state.json": D4_CUT}).stdout


def test_a_finished_d4_prints_one_line_per_stratum_with_the_collectors_own_keys(tmp_path):
    out = _run(tmp_path, {"d4.collection_state.json": D4_FINISHED}).stdout
    assert "stratum G<17" in out and "'rows_kept': 20000" in out and "'cap_reached': True" in out and "stratum 17-18" in out and "'cap_reached': False" in out
    assert "pass main slabs 2 not ok ['1'] rows 5" in out  # the slabs asked and the ones not ok
    assert "the older dict form" not in out
    # the dict form of an earlier design is read as well
    old = {**D4_FINISHED, "strata": {"G<17": {"stratum": "G<17", "rows": 3, "ok": True, "attempts": 1}}}
    assert "stratum G<17" in _run(tmp_path, {"d4.collection_state.json": old}).stdout


def test_a_state_that_cannot_be_summarized_is_named_and_the_others_are_still_printed(tmp_path):
    done = _run(tmp_path, {"a.collection_state.json": "{not json", "b.collection_state.json": D2})
    assert done.returncode == 0 and "could not summarize a.collection_state.json" in done.stdout and "== b.collection_state.json" in done.stdout and "c1" in done.stdout


def test_the_timeout_note_and_the_resume_list_are_printed_when_they_exist(tmp_path):
    note = {"commit": "abc", "exit_code": 124, "ended_by_time_limit": True, "slab_files_at_start": 3, "slab_files_at_end": 9}
    done = _run(tmp_path, {"d4.timeout_note.json": note, "d4.resume_inputs.sha256": "# tarball aa  d4.tar.gz (only recorded: no SHA256SUMS given)\nbb  main_s00.csv.gz\ncc  main_s01.csv.gz\n"})
    assert "== d4.timeout_note.json" in done.stdout and '"exit_code": 124' in done.stdout and "slab files taken over: 2" in done.stdout


# the three shapes that worked: the lines are the old printer's lines --------------------------------------------------------------------------------------
OLD_PRINTER = textwrap.dedent('''
    import glob, json
    for f in sorted(glob.glob("DIR/*.collection_state.json") + glob.glob("DIR/*.supplement_state.json")):
        s = json.load(open(f))
        if "chunks" in s and s.get("tool", "").startswith("collect_dr4_vari"):
            print({k: v for k, v in s.items() if k != "chunks"})
            print("requests", len(s["chunks"]), "not ok", [k for k, v in s["chunks"].items() if not v["ok"]])
        elif "regions" in s:
            for name, r in s["regions"].items():
                print(name, {k: (r[k]["rows"], r[k]["ok"], r[k]["attempts"]) for k in ("DR3", "DR4") if k in r}, "RETRIED, first pass " + json.dumps(r["first_pass"]) if r.get("retried") else "")
                for x, v in r.get("extras", {}).items():
                    print("   extra", x, "ok" if v["ok"] else "FAILED " + str(v["reason"]), {k: v[k] for k in v if k not in ("ok", "reason", "attempts", "seconds")})
        else:
            print({k: v for k, v in s.items() if k != "batches"})
            print("batches", len(s["batches"]), "failed", [k for k, v in s["batches"].items() if not v["ok"]], "second pass of", s.get("second_pass_of"))
''')


@pytest.mark.parametrize("name,state", [("d1.collection_state.json", D1), ("d1v.supplement_state.json", D1_VARI), ("d2-00.collection_state.json", D2)])
def test_the_lines_for_the_shapes_that_worked_before_are_unchanged(tmp_path, name, state):
    (tmp_path / name).write_text(json.dumps(state))
    old = subprocess.run([sys.executable, "-I", "-c", OLD_PRINTER.replace("DIR", str(tmp_path))], capture_output=True, text=True)
    new = _run(tmp_path, {})
    assert old.returncode == 0 and new.returncode == 0
    assert [x for x in new.stdout.splitlines() if not x.startswith("== ")] == old.stdout.splitlines()


# the store_from mode ------------------------------------------------------------------------------------------------------------------------------------------
def _tarball(state: bytes | None = b'{"tool": "collect_dr4_crf4.py"}') -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for name, data in {"./slabs/pilot_s00.csv.gz": b"s", **({"./collection_state.json": state} if state is not None else {})}.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return buf.getvalue()


def _zip(path: Path, files: dict[str, bytes]) -> Path:
    with zipfile.ZipFile(path, "w") as z:
        for name, data in files.items():
            z.writestr(name, data)
    return path


def _art(tmp_path, state_in_tar=b'{"a": 1}', state_artifact=b'{"a": 1}', extra=None):
    files = {"d4.tar.gz": _tarball(state_in_tar), "d4.collection_state.json": state_artifact, "d4.run_info.json": b"{}", **(extra or {})}
    z = _zip(tmp_path / "crit-d4.zip", files)
    return z, "sha256:" + hashlib.sha256(z.read_bytes()).hexdigest(), files


META = {"run_id": "999", "from_run": "47617306867", "artifact_id": "123", "commit": "abc123", "conclusions": {"run_conclusion": "cancelled", "job_store_conclusion": "failure", "job_crf4_conclusion": "cancelled"}}


def test_the_files_arrive_unchanged_with_a_provenance_file_that_tells_the_collection_from_the_store(tmp_path):
    z, digest, files = _art(tmp_path)
    dest = tmp_path / "data" / "47617306867" / "d4"
    res = ST.store(z, digest, dest, tmp_path / "work", META)
    for name, data in files.items():
        assert (dest / name).read_bytes() == data  # unchanged, byte for byte
    note = (dest / "stored_by_run.txt").read_text()
    assert "stored_by_run: 999" in note and "original_run: 47617306867" in note and f"artifact_digest: {digest}" in note and "stored_by_commit: abc123" in note
    assert "original_run_conclusion: cancelled" in note and "original_job_store_conclusion: failure" in note and "original_job_crf4_conclusion: cancelled" in note  # told apart
    for name, data in files.items():
        assert f"  {hashlib.sha256(data).hexdigest()}  {name}" in note
    assert "byte for byte" in res["state_check"] and set(files) <= {p.name for p in dest.iterdir()}


@pytest.mark.parametrize("digest_of", ["wrong", None, "other-algorithm"])
def test_a_zip_that_differs_from_the_api_digest_or_has_no_digest_is_refused_before_anything_is_written(tmp_path, digest_of):
    z, digest, _ = _art(tmp_path)
    bad = {"wrong": "sha256:" + "0" * 64, None: None, "other-algorithm": "md5:" + digest.split(":")[1]}[digest_of]
    dest = tmp_path / "dest"
    with pytest.raises(SystemExit):
        ST.store(z, bad, dest, tmp_path / "work", META)
    assert not dest.exists()


def test_a_state_file_that_differs_from_the_one_inside_the_tarball_is_refused(tmp_path):
    z, digest, _ = _art(tmp_path, state_in_tar=b'{"a": 1}', state_artifact=b'{"a": 2}')
    with pytest.raises(SystemExit, match="differs"):
        ST.store(z, digest, tmp_path / "dest", tmp_path / "work", META)
    assert not (tmp_path / "dest").exists()


def test_an_earlier_store_is_never_overwritten_and_a_nested_file_in_the_zip_is_refused(tmp_path):
    z, digest, _ = _art(tmp_path)
    dest = tmp_path / "dest"
    dest.mkdir()
    (dest / "keep.txt").write_text("x")
    with pytest.raises(SystemExit, match="never overwritten"):
        ST.store(z, digest, dest, tmp_path / "w1", META)
    assert [p.name for p in dest.iterdir()] == ["keep.txt"]
    z2, digest2, _ = _art(tmp_path, extra={"sub/evil.txt": b"x"})
    with pytest.raises(SystemExit, match="top level"):
        ST.store(z2, digest2, tmp_path / "dest2", tmp_path / "w2", META)


def test_a_tarball_without_a_state_file_is_stored_and_the_record_says_it_was_not_compared(tmp_path):
    z, digest, _ = _art(tmp_path, state_in_tar=None)
    res = ST.store(z, digest, tmp_path / "dest", tmp_path / "work", META)
    assert res["state_check"].startswith("not compared")


# the workflow ----------------------------------------------------------------------------------------------------------------------------------------------------
def test_the_workflow_has_a_numeric_d4_only_store_from_that_skips_the_collection_and_moves_the_artifact_in_its_own_job():
    text = WF.read_text()
    wf = yaml.safe_load(text)
    assert "store_from" in wf[True]["workflow_dispatch"]["inputs"]
    assert wf["jobs"]["crf4"]["if"].endswith("github.event.inputs.store_from == '' }}")  # no collection in this mode
    mv = wf["jobs"]["move"]
    assert "store_from != ''" in mv["if"] and mv["permissions"] == {"contents": "write", "actions": "read"} and mv["needs"] == "plan"
    body = text[text.index("  move:"):]
    assert "actions/artifacts/$id/zip" in body and "uses: actions/download-artifact" not in body  # the zip itself, so the digest can be compared
    assert "store_artifact_run.py" in body and "--digest \"$ARTIFACT_DIGEST\"" in body and "raw_archive/gaia_dr4_criteria/${FROM_RUN}/d4" in body  # the original place
    assert "push_with_retry.sh validation-data" in body and "git push" not in body.replace("push_with_retry", "")
    assert "job_" in body and "run_conclusion" in body  # the conclusions of the run and of each job, as they are
    # the store job: no heredoc printer any more; the summary is a tested file and its failure never keeps the files from being stored
    store = text[text.index("  store:"):text.index("  move:")]
    assert "python3 - <<'PY'" not in store and 'answers_summary.py --dir /tmp/crit > $d/ANSWERS.txt || echo "ANSWERS summary failed: $?" >> $d/ANSWERS.txt' in store
    assert store.index("answers_summary.py") < store.index("git add $d")


@pytest.mark.parametrize("store_from,part,ok", [("", "d4", True), ("47617306867", "d4", True), ("12a", "d4", False), ("47617306867", "d2", False), ("", "d2", True)])
def test_the_plan_step_accepts_a_run_number_for_d4_only(store_from, part, ok):
    wf = yaml.safe_load(WF.read_text())
    step = [x for x in wf["jobs"]["plan"]["steps"] if x.get("name", "").startswith("The store input")][0]
    done = subprocess.run(["bash", "-ec", step["run"]], capture_output=True, text=True, env={"STORE_FROM": store_from, "PART": part, "PATH": "/usr/bin:/bin"})
    assert (done.returncode == 0) is ok
