"""``benchmark/run_info.py``: every result directory says what it was made with (2.62.6).

The decision table of 2.62.2 could not be shown to have run with ``V2_POSERR_UNITS=legacy`` from its result files.  ``run_info.json`` records the commit, the
V2_* environment, what the code READS in that environment (defaults included), the UTC times, the status and the SHA-256 of the inputs.
"""

import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

V2 = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(V2 / "benchmark"))
import run_info as RI  # noqa: E402


def read(out):
    return json.loads(RI.target(out).read_text())


def test_a_record_has_commit_environment_effective_values_times_and_input_hashes(tmp_path, monkeypatch):
    monkeypatch.setenv("V2_POSERR_UNITS", "fixed")
    monkeypatch.setenv("V2_ASSOC_AMBIG", "same,nearest")
    f = tmp_path / "list.csv"
    f.write_text("a,b\n1,2\n")
    d = tmp_path / "raw"
    d.mkdir()
    (d / "x.csv").write_text("12345")
    t0 = RI.start()
    RI.write(tmp_path / "out", inputs=[f, d], t0=t0, note="demo")
    r = read(tmp_path / "out")
    assert r["env"]["V2_POSERR_UNITS"] == "fixed" and r["env"]["V2_ASSOC_AMBIG"] == "same,nearest"
    assert r["effective"]["POSERR_UNITS"] == "fixed" and r["effective"]["AMBIG_FIX"] == ["nearest", "same"]
    assert r["status"] == "ok" and r["started_utc"] <= r["finished_utc"] and r["note"] == "demo"
    assert r["inputs"][0]["sha256"] == hashlib.sha256(f.read_bytes()).hexdigest()
    assert r["inputs"][1]["kind"] == "directory" and r["inputs"][1]["n_files"] == 1
    if r["commit"]:  # a checkout with git
        assert re.fullmatch(r"[0-9a-f]{40}", r["commit"]) and isinstance(r["dirty"], bool)


def test_the_effective_value_is_read_from_the_code_not_assumed(tmp_path, monkeypatch):
    """The default of V2_POSERR_UNITS is what association_model says it is; the record must say the same whichever way the default goes."""
    monkeypatch.delenv("V2_POSERR_UNITS", raising=False)
    got = subprocess.run([sys.executable, "-c", "import association_model as am; print(am.POSERR_UNITS)"], cwd=V2 / "Preprocess", capture_output=True, text=True).stdout.strip()
    RI.write(tmp_path, [])
    assert read(tmp_path)["effective"]["POSERR_UNITS"] == got and "V2_POSERR_UNITS" not in read(tmp_path)["env"]
    monkeypatch.setenv("V2_POSERR_UNITS", "legacy" if got == "fixed" else "fixed")
    RI.write(tmp_path / "other", [])
    assert read(tmp_path / "other")["effective"]["POSERR_UNITS"] != got


def test_the_environment_of_a_pipeline_a_tool_starts_can_replace_its_own(tmp_path, monkeypatch):
    monkeypatch.setenv("V2_LOWLAT_QSO", "surveys3")  # the shell of the tool
    RI.write(tmp_path / "a", [], env={"V2_POSERR_UNITS": "legacy", "PYTHONHASHSEED": "0"}, replace_env=True)
    r = read(tmp_path / "a")
    # the pipelines never saw surveys3: they read the default (2.64.0: surveys2,lit_keep)
    assert r["env"] == {"PYTHONHASHSEED": "0", "V2_POSERR_UNITS": "legacy"} and r["effective"]["LOWLAT_QSO"] == ["lit_keep", "surveys2"]
    RI.write(tmp_path / "b", [], env={"V2_POSERR_UNITS": "legacy"})
    assert read(tmp_path / "b")["env"]["V2_LOWLAT_QSO"] == "surveys3"  # added to the shell's


def test_a_directory_input_changes_its_hash_when_a_file_changes(tmp_path):
    d = tmp_path / "in"
    d.mkdir()
    (d / "a.csv").write_text("x")
    h1 = RI.describe_input(d)["sha256"]
    (d / "a.csv").write_text("xy")
    assert RI.describe_input(d)["sha256"] != h1
    (d / "a.csv").write_text("zz")  # same size, other content: only the content hash sees it
    assert RI.describe_input(d)["sha256"] == RI.describe_input(d)["sha256"]
    assert RI.describe_input(d, content=True)["sha256"] != RI.describe_input(d)["sha256"]
    assert RI.describe_input(tmp_path / "nothing")["kind"] == "missing"


def test_a_directory_of_links_to_the_runs_it_reuses_is_hashed_through_the_links(tmp_path):
    """Review of 2.62.6: ``regroup_new_order`` reused earlier runs through a folder of symlinks and was recorded with n_files 0 (the hash of nothing)."""
    real = tmp_path / "runs" / "field_1"
    real.mkdir(parents=True)
    (real / "classified_objects.csv").write_text("object_id\nOBJ1\n")
    links = tmp_path / "links"
    links.mkdir()
    (links / "field_1").symlink_to(real, target_is_directory=True)
    direct, linked = RI.describe_input(tmp_path / "runs"), RI.describe_input(links)
    assert linked["n_files"] == direct["n_files"] == 1
    assert linked["sha256"] == direct["sha256"] != hashlib.sha256(b"").hexdigest()
    (real / "classified_objects.csv").write_text("object_id\nOBJ2 changed\n")
    assert RI.describe_input(links)["sha256"] != linked["sha256"]
    (real / "loop").symlink_to(real, target_is_directory=True)  # a link loop ends
    assert RI.describe_input(links)["n_files"] == 1


def test_the_outputs_of_the_run_itself_do_not_make_it_dirty():
    """Review of 2.62.6: a tool writing into a committed results folder recorded dirty (1 file: its own output), so the flag no longer said the code differed."""
    out = V2 / "benchmark" / "_run_info_test_output"
    out.mkdir(exist_ok=True)
    try:
        (out / "table.csv").write_text("a\n1\n")
        before = RI.git_info()["dirty_files"]
        assert RI.git_info(exclude=[out])["dirty_files"] == before - 1
        assert RI.git_info(exclude=[out / "table.csv"])["dirty_files"] == before - 1
        assert RI.git_info(exclude=["/somewhere/outside"])["dirty_files"] == before
    finally:
        for f in out.iterdir():
            f.unlink()
        out.rmdir()


def test_a_resumed_run_says_what_it_computed_and_what_it_took_over(tmp_path):
    """Codex review of 2.62.6: faint_cost classify and run_stage1 skip outputs that exist, so a record must not credit them to this run."""
    out = tmp_path / "run_x"
    assert RI.reuse_info(out, ["f1", "f2"], [])["reused_provenance"] == "none reused"
    r = RI.reuse_info(out, ["f2"], ["f1"])
    assert (r["computed"], r["reused"], r["reused_items"], r["reused_provenance"]) == (1, 1, ["f1"], "unknown: no earlier record")
    RI.write(out, [], status="ok")
    assert RI.reuse_info(out, ["f2"], ["f1"])["reused_provenance"] == "the earlier record of this directory"


def test_run_stage1_records_the_environment_of_its_workers_not_the_callers_shell(tmp_path, monkeypatch):
    """Codex review of 2.62.6: the workers drop the caller's V2_* variables and apply --env; the record was the caller's shell."""
    import importlib.util

    spec = importlib.util.spec_from_file_location("run_stage1_t", V2 / "benchmark" / "association_ambiguity" / "run_stage1.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    monkeypatch.setenv("V2_ASSOC_AMBIG", "best")  # in the caller's shell, dropped by the workers
    env = mod.worker_env({"V2_POSERR_UNITS": "fixed"})
    assert env["V2_POSERR_UNITS"] == "fixed" and "V2_ASSOC_AMBIG" not in env and env["PYTHONHASHSEED"] == "0"
    rec = read(RI.write(tmp_path / "out", [], env=env, replace_env=True).parent)
    assert rec["env"].get("V2_POSERR_UNITS") == "fixed" and "V2_ASSOC_AMBIG" not in rec["env"]
    assert rec["effective"]["POSERR_UNITS"] == "fixed" and rec["effective"]["AMBIG_FIX"] == ["nearest", "same"]  # the default (2.64.0), not "best"


def test_a_file_result_gets_a_sibling_record_and_a_directory_its_own(tmp_path):
    assert RI.target(tmp_path / "table.csv") == tmp_path / "table.run_info.json"
    assert RI.target(tmp_path / "table.csv.gz") == tmp_path / "table.run_info.json"
    assert RI.target(tmp_path / "results_2026-11-27h") == tmp_path / "results_2026-11-27h" / "run_info.json"


def test_the_context_manager_records_running_then_ok_or_failed(tmp_path):
    with RI.RunInfo(tmp_path / "ok", note="n"):
        assert read(tmp_path / "ok")["status"] == "running" and read(tmp_path / "ok")["finished_utc"] is None
    assert read(tmp_path / "ok")["status"] == "ok"
    with pytest.raises(RuntimeError):
        with RI.RunInfo(tmp_path / "bad"):
            raise RuntimeError("x")
    assert read(tmp_path / "bad")["status"] == "failed"


def test_a_directory_written_again_with_another_setting_keeps_the_earlier_record(tmp_path, monkeypatch):
    monkeypatch.setenv("V2_POSERR_UNITS", "legacy")
    RI.write(tmp_path, [])
    monkeypatch.setenv("V2_POSERR_UNITS", "fixed")
    RI.write(tmp_path, [])
    r = read(tmp_path)
    assert r["mixed"] is True and r["previous"][0]["env"]["V2_POSERR_UNITS"] == "legacy" and r["env"]["V2_POSERR_UNITS"] == "fixed"
    RI.write(tmp_path, [])  # the same setting again: nothing more to record
    assert len(read(tmp_path)["previous"]) == 1


def test_the_command_line_keeps_what_begin_recorded_when_end_runs_elsewhere(tmp_path):
    base = [sys.executable, str(V2 / "benchmark" / "run_info.py")]
    subprocess.run([*base, "begin", "--out", str(tmp_path), "--input", str(V2 / "VERSION"), "--note", "shell"], env={**os.environ, "V2_POSERR_UNITS": "fixed"}, check=True)
    assert read(tmp_path)["status"] == "running"
    env = {k: v for k, v in os.environ.items() if k != "V2_POSERR_UNITS"}
    subprocess.run([*base, "end", "--out", str(tmp_path), "--status", "failed"], env=env, check=True)
    r = read(tmp_path)
    assert r["status"] == "failed" and r["env"]["V2_POSERR_UNITS"] == "fixed" and r["note"] == "shell" and r["finished_utc"]


def _tools_with_out():
    out = []
    for d in ("benchmark", "Classifier", "Preprocess", "Get_data"):
        for f in sorted((V2 / d).rglob("*.py")):
            if "tests" in f.parts or "__pycache__" in f.parts:
                continue
            s = f.read_text()
            if re.search(r'add_argument\(\s*["\']--out(-dir|dir|put)?["\']', s):
                out.append((f.relative_to(V2).as_posix(), "run_info" in s))
    return out


def test_a_tool_with_an_output_argument_writes_run_info_or_is_on_the_pending_list():
    """The rule from now on: a new measurement tool writes ``run_info.json``.  The tools that existed before are listed in benchmark/run_info_pending.txt."""
    pending = {x.strip() for x in (V2 / "benchmark" / "run_info_pending.txt").read_text().splitlines() if x.strip() and not x.startswith("#")}
    tools = dict(_tools_with_out())
    new = sorted(f for f, connected in tools.items() if not connected and f not in pending)
    assert not new, f"tools with --out that write no run_info.json (benchmark/run_info.py): {new}"
    stale = sorted(f for f in pending if f not in tools or tools[f])
    assert not stale, f"on the pending list although connected or gone, remove: {stale}"


@pytest.mark.parametrize("script", ["association_truth/run_full.sh", "association_truth/run_native_error_variants.sh"])
def test_the_shell_runners_record_their_runs(script):
    assert "run_info.py" in (V2 / "benchmark" / script).read_text()


def test_the_2_64_bundle_constants_match_what_the_code_reads():
    """run_info.BUNDLE_2_64 is what an unset environment reads in 2.64.0, and PRE_2_64 restores every default before it."""
    clean = {k: v for k, v in os.environ.items() if k not in RI.BUNDLE_2_64}
    unset = RI.effective_switches(clean)
    assert RI.effective_switches({**clean, **RI.BUNDLE_2_64}) == unset
    assert (unset["POSERR_UNITS"], unset["AMBIG_FIX"], unset["LOWLAT_QSO"], unset["SPEC_Z"]) == (
        "fixed", ["nearest", "same"], ["lit_keep", "surveys2"], ["ned", "warnings"])  # fmt: skip
    pre = RI.effective_switches({**clean, **RI.PRE_2_64})
    assert (pre["POSERR_UNITS"], pre["AMBIG_FIX"], pre["LOWLAT_QSO"], pre["SPEC_Z"]) == ("legacy", [], [], [])
    assert set(RI.PRE_2_64) == set(RI.BUNDLE_2_64)


def test_the_effective_values_include_the_c1b_switch_and_the_request_cap():
    """E7b stage-4 pre-registration: the diagnostic switch V2_C1B and the per-process request cap V2_HTTP_CAP are read by the code, defaults included, and written to run_info."""
    clean = {k: v for k, v in os.environ.items() if k not in ("V2_C1B", "V2_HTTP_CAP")}
    unset = RI.effective_switches(clean)
    clean.pop("V2_LS_BANDS", None)
    clean.pop("V2_GAIA_RELEASE", None)
    assert RI.effective_switches(clean)["GAIA_RELEASE"] == "DR3" and RI.effective_switches({**clean, "V2_GAIA_RELEASE": "dr4"})["GAIA_RELEASE"] == "DR4"
    assert RI.effective_switches({**clean, "V2_GAIA_RELEASE": "DR9"})["gaia_release"].startswith("not readable")
    assert unset["C1B"] is True and unset["HTTP_CAP"] is None
    assert RI.effective_switches(clean)["LS_BANDS"] == []
    got = RI.effective_switches({**clean, "V2_C1B": "off", "V2_HTTP_CAP": "105", "V2_LS_BANDS": "prior_zr,rchain_clean"})
    assert got["C1B"] is False and got["HTTP_CAP"] == 105 and got["LS_BANDS"] == ["prior_zr", "rchain_clean"]  # the parsed tokens, sorted: what the code will do, not the string
    bad = RI.effective_switches({**clean, "V2_C1B": "maybe", "V2_HTTP_CAP": "ten", "V2_LS_BANDS": "nonsense"})
    assert "C1B" not in bad and "HTTP_CAP" not in bad and "LS_BANDS" not in bad
    assert bad["c1b"].startswith("not readable") and bad["http_cap"].startswith("not readable") and bad["ls_bands"].startswith("not readable")  # a typo is visible, not a default


# ---------------------------------------------------------------------------------------------------------------------- 2.65.0: effective_scope and input_runs
OLD_KEYS = {"schema", "commit", "branch", "dirty", "dirty_files", "env", "effective", "started_utc", "finished_utc", "status", "inputs", "argv", "python", "note"}


def _make_run(folder, effective, env=None, commit="abc1234"):
    """A folder with the run_info.json of an earlier run, as an older tool wrote it (no effective_scope, no input_runs)."""
    folder.mkdir(parents=True, exist_ok=True)
    rec = dict(schema=1, commit=commit, branch="x", dirty=False, dirty_files=0, env=env or {}, effective=effective, started_utc="2026-11-28T00:00:00Z", finished_utc="2026-11-28T00:01:00Z",
               status="ok", inputs=[], argv=["old.py"], python="3.13.0", note="")
    (folder / "run_info.json").write_text(json.dumps(rec))
    return folder / "run_info.json"


def test_the_old_keys_keep_their_meaning_and_the_two_new_ones_are_added(tmp_path):
    RI.write(tmp_path / "out", inputs=[], t0=RI.start())
    r = read(tmp_path / "out")
    assert OLD_KEYS <= set(r) and r["schema"] == 1  # nothing renamed or removed, the schema number is the same
    assert r["effective_scope"] == "process" and r["input_runs"] == []  # a tool that reads nothing earlier


def test_effective_scope_says_what_effective_is_about(tmp_path, monkeypatch):
    monkeypatch.setenv("V2_POSERR_UNITS", "legacy")
    RI.write(tmp_path / "a", inputs=[])
    assert read(tmp_path / "a")["effective_scope"] == "process"  # the defaults of this process (a reader says nothing about its input with it)
    RI.write(tmp_path / "b", inputs=[], env={"V2_POSERR_UNITS": "fixed"})
    assert read(tmp_path / "b")["effective_scope"] == "pipelines"  # the environment the tool gave to the pipelines it started
    RI.write(tmp_path / "c", inputs=[], effective={"POSERR_UNITS": "fixed"})
    assert read(tmp_path / "c")["effective_scope"] == "given"  # the caller passed what the input run was made with (measure_rsn.stored_effective)


def test_a_reader_leaves_the_record_of_the_run_it_read_next_to_its_own_defaults(tmp_path, monkeypatch):
    """The 2.62.6 mistake: a tool that only reads the output of an earlier run recorded its OWN defaults as ``effective``.  It still does (backward compatible), but the settings of
    the input run are now in ``input_runs``, with the SHA-256 of that record."""
    monkeypatch.setenv("V2_POSERR_UNITS", "legacy")  # the process reads one setting ...
    old = {"POSERR_UNITS": "fixed", "AMBIG_FIX": ["nearest", "same"], "LOWLAT_QSO": ["surveys2"]}  # ... the input run was made with another
    rec = _make_run(tmp_path / "run_bundle", old, env={"V2_POSERR_UNITS": "fixed", "V2_ASSOC_AMBIG": "same,nearest", "PYTHONHASHSEED": "0"})
    RI.write(tmp_path / "out", inputs=[tmp_path / "run_bundle"])
    r = read(tmp_path / "out")
    assert r["effective"]["POSERR_UNITS"] == "legacy" and r["effective_scope"] == "process"  # this process's setting, as before: it is NOT what the input was made with
    (e,) = r["input_runs"]
    assert e["run_info"] == str(rec) and e["sha256"] == hashlib.sha256(rec.read_bytes()).hexdigest() and e["via"] == "directory"
    assert e["effective"] == old and e["commit"] == "abc1234" and e["dirty"] is False and e["status"] == "ok"
    assert e["env"] == {"V2_POSERR_UNITS": "fixed", "V2_ASSOC_AMBIG": "same,nearest"}  # only the V2_* variables


def test_an_input_folder_without_a_record_is_listed_as_unknown_and_a_plain_file_is_not_listed(tmp_path):
    (tmp_path / "plain").mkdir()
    (tmp_path / "plain" / "x.csv").write_text("a\n1\n")
    f = tmp_path / "truth.csv"
    f.write_text("a\n1\n")
    RI.write(tmp_path / "out", inputs=[tmp_path / "plain", f])
    r = read(tmp_path / "out")
    assert len(r["input_runs"]) == 1 and r["input_runs"][0]["path"] == str(tmp_path / "plain") and r["input_runs"][0]["run_info"] is None  # unknown, said so
    assert [i["path"] for i in r["inputs"]] == [str(tmp_path / "plain"), str(f)]  # `inputs` (the hashes) is unchanged


def test_a_file_result_and_a_file_in_a_run_folder_find_their_record(tmp_path):
    eff = {"POSERR_UNITS": "legacy"}
    _make_run(tmp_path / "runs" / "a", eff)
    (tmp_path / "runs" / "a" / "classified_objects.csv").write_text("x\n1\n")
    sib = tmp_path / "table.csv"
    sib.write_text("x\n1\n")
    (tmp_path / "table.run_info.json").write_text(json.dumps(dict(commit="def5678", effective={"POSERR_UNITS": "fixed"}, env={}, status="ok", dirty=True)))
    RI.write(tmp_path / "out", inputs=[tmp_path / "runs" / "a" / "classified_objects.csv", sib])
    a, b = read(tmp_path / "out")["input_runs"]
    assert a["via"] == "folder of the file" and a["effective"] == eff
    assert b["via"] == "file result" and b["effective"] == {"POSERR_UNITS": "fixed"} and b["commit"] == "def5678" and b["dirty"] is True


def test_a_mixed_or_unreadable_record_of_an_input_is_said_not_hidden(tmp_path):
    rec = _make_run(tmp_path / "m", {"POSERR_UNITS": "legacy"})
    j = json.loads(rec.read_text())
    j["mixed"] = True
    rec.write_text(json.dumps(j))
    (tmp_path / "bad").mkdir()
    (tmp_path / "bad" / "run_info.json").write_text("{not json")
    RI.write(tmp_path / "out", inputs=[tmp_path / "m", tmp_path / "bad"])
    m, bad = read(tmp_path / "out")["input_runs"]
    assert m["mixed"] is True and bad["unreadable"] is True


def test_a_tool_that_takes_run_folders_as_arguments_gets_them_recorded_without_any_change(tmp_path):
    """The 23 tools that read the output of earlier runs call ``write_args`` (inputs = every existing path argument) or ``write`` with their input list: the shared writer is
    the only place that had to change."""
    import argparse

    _make_run(tmp_path / "run_base", {"POSERR_UNITS": "legacy"})
    _make_run(tmp_path / "run_bundle", {"POSERR_UNITS": "fixed"})
    ns = argparse.Namespace(base=str(tmp_path / "run_base"), variants=[f"bundle={tmp_path / 'run_bundle'}", "surveys2"], out=str(tmp_path / "out"), radius=3.0)
    RI.write_args(ns, t0=RI.start())
    runs = {e["path"]: e["effective"]["POSERR_UNITS"] for e in read(tmp_path / "out")["input_runs"]}
    assert runs == {str(tmp_path / "run_base"): "legacy", str(tmp_path / "run_bundle"): "fixed"}  # both settings of the two input runs are in one record, each its own


def test_every_tool_that_reads_earlier_runs_passes_its_inputs_to_the_writer():
    """Static: the readers found by ``run_info_reader_audit`` (they pass neither ``effective=`` nor ``env=`` and start no pipeline) call ``write_args`` (inputs = the path
    arguments) or give ``write`` an input list; otherwise ``input_runs`` could never be filled.  ``measure_services``, ``paint_redraw`` and ``paint_cache`` read truth tables and synthetic frames,
    not earlier runs (``NOT_RUN_READERS``)."""
    import ast

    sys.path.insert(0, str(V2 / "benchmark"))
    import run_info_reader_audit as A

    kinds = A.tools()
    readers = sorted(k for k, v in kinds.items() if v == "reader" and k not in A.NOT_RUN_READERS)
    assert len(readers) >= 22
    files = {p.stem: p for p in (V2 / "benchmark").rglob("*.py") if "/tests/" not in p.as_posix() and "__pycache__" not in p.parts}
    for name in readers:
        tree = ast.parse(files[name].read_text())
        calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and isinstance(n.func.value, ast.Name) and n.func.value.id == "RI"
                 and n.func.attr in ("write", "write_args")]  # fmt: skip
        assert calls, f"{name} does not call RI.write / RI.write_args"
        for c in calls:
            if c.func.attr == "write_args":
                assert not any(k.arg == "input_names" and isinstance(k.value, (ast.List, ast.Tuple)) and not k.value.elts for k in c.keywords), f"{name}: write_args with no input names"
            else:
                has_inputs = len(c.args) >= 2 or any(k.arg == "inputs" for k in c.keywords)
                assert has_inputs, f"{name}: RI.write without an input list"


def test_a_file_this_run_made_in_its_own_folder_is_not_attributed_to_the_previous_record(tmp_path):
    """A tool re-run into an existing folder writes a new sample there and lists it as an input (``measure_real_spectra``): the old record in that folder,
    which this write replaces, is not the provenance of the new file (merge review of 2.65.0)."""
    out = tmp_path / "m1"
    _make_run(out, {"POSERR_UNITS": "legacy"}, commit="old0001")
    (out / "sample.csv").write_text("x\n1\n")
    RI.write(out, inputs=[out / "sample.csv"])
    (e,) = read(out)["input_runs"]
    assert e["run_info"] is None and "this run" in e["note"] and "commit" not in e
