"""``benchmark/lowlat_qso/c10_forced_wise/c10_run_arms.py`` (PREREG_C10_LOCK_2026-12-10.md sections 4.1 / 4.8): the arm runner, with a fake that stands in for ``make_our_label.py``.

What is pinned: the order (D, H2, F1, F0, D again) and the stop when H2 fails (F1 and F0 are never started), the environment of every child (inherited ``V2_*`` dropped, ``V2_WISE_FILL`` set, the arm
recorded as the code read it), the command (``--models fusion gbm --prereg-commit``, no switch that changes the label), the H2 comparison (file SHA-256 and row by row), the two pinned blobs,
the refusals (``--out`` inside ``v2/``, an existing arm folder, a non-zero exit, no label, a wrong number of ``[wise_fill]`` lines, a log that names another arm), the run_info fields the evaluation
session asked for (``wise_fill_arm``, ``wise_fill_report``, ``prereg_commit``, ``label_sha256``), the real stage-3 log line as the parser reads it, ``make_our_label.py`` unmodified, and that the tool has
no way to open a connection.  No test runs the pipeline; the real child runner is exercised on a stand-in script whose sockets are blocked at the interpreter level.
"""

from __future__ import annotations

import ast
import errno
import hashlib
import json
import os
import socket
import subprocess
import sys
import textwrap
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

V2 = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(V2 / "benchmark" / "lowlat_qso" / "c10_forced_wise"))
sys.path.insert(0, str(V2 / "benchmark" / "lowlat_qso"))
sys.path.insert(0, str(V2 / "benchmark"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import c10_run_arms as R  # noqa: E402
import test_wise_fill as TW  # noqa: E402  (its synthetic frame and the stage-3 loader: the real log line)

RUN_ARMS_FILE = V2 / "benchmark" / "lowlat_qso" / "c10_forced_wise" / "c10_run_arms.py"
SCORE_FILE = V2 / "benchmark" / "lowlat_qso" / "c10_forced_wise" / "c10_score_arms.py"
REPO = V2.parent
NROW = 12


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def refuse(*a, **k):
        raise ConnectionRefusedError(errno.ECONNREFUSED, "blocked by the test guard")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: (_ for _ in ()).throw(socket.gaierror("blocked by the test guard")))


# ---- a fake make_our_label.py ------------------------------------------------------------------------------------------------------------------------------------------------------
def label_csv(rows: int = NROW, flip: int | None = None) -> str:
    """A label table; ``flip`` changes the class of one row (an arm that differs from L)."""
    ids = [f"SKY{i:06d}" for i in range(rows)]
    cls = ["QSO" if i % 3 == 0 else "STAR" for i in range(rows)]
    if flip is not None:
        cls[flip] = "GALAXY"
    df = pd.DataFrame(dict(benchmark_id=ids, fusion_class=cls, fusion_status="CLASSIFIED", fusion_confidence=0.9, fusion_margin=0.5, prior_gaia_density=np.nan, fusion_argmax_class=cls,
                           gbm_class=cls, gbm_status="CLASSIFIED", gbm_confidence=0.9, gbm_margin=0.5))
    return df.to_csv(index=False)


def fill_line(arm: str, filled: int = 8) -> str:
    return (f"[wise_fill] arm={arm} rows=15 no_allwise_row=11 filled={filled} reasons={{'filled': {filled}, 'snr_below_listing_threshold': 3}} artifact_masked=2 band_withheld={{'W1': 1, 'W2': 2}}")


class FakeRunner:
    """Stands in for the child process: writes what ``make_our_label.py`` writes into the ``--out`` folder and records the command and the environment it was given."""

    def __init__(self, labels=None, exit_code=0, drop_label=(), line_counts=None, line_arm=None, drop_log=()):
        self.calls = []
        self.labels = labels or {}  # run index -> label text (default: the same table every time)
        self.exit_code = exit_code if isinstance(exit_code, dict) else {None: exit_code}
        self.drop_label = set(drop_label)
        self.drop_log = set(drop_log)  # run index -> the gbm run log is not written
        self.line_counts = line_counts or {}  # run index -> number of [wise_fill] lines in each model log (default: 0 for D, 1 otherwise)
        self.line_arm = line_arm or {}

    def __call__(self, cmd, env):
        k = len(self.calls)
        self.calls.append(dict(cmd=list(cmd), env=dict(env)))
        out = Path(cmd[cmd.index("--out") + 1])
        out.mkdir(parents=True)
        arm = env["V2_WISE_FILL"].strip().upper() or "D"
        if k not in self.drop_label:
            (out / "our_label.csv").write_text(self.labels.get(k, label_csv()))
        n = self.line_counts.get(k, 0 if arm == "D" else 1)
        for model in R.MODELS:
            if k in self.drop_log and model == "gbm":
                continue
            text = "evaluate_rule_baseline: ok\n" + "".join(fill_line(self.line_arm.get(k, arm)) + "\n" for _ in range(n)) + "done\n"
            (out / f"evaluate_rule_baseline_{model}.log").write_text(text)
        return self.exit_code.get(k, self.exit_code.get(None, 0)), "stdout of the child\n", "stderr of the child\n"


@pytest.fixture
def stored(tmp_path, monkeypatch):
    """A stored 'L': the label table every fake arm writes, with its SHA-256 as the lock's expected one (the real L is not reproduced by a fake)."""
    p = tmp_path / "stored_L.csv"
    p.write_text(label_csv())
    monkeypatch.setattr(R, "L_SHA256", hashlib.sha256(p.read_bytes()).hexdigest())
    return p


def go(tmp_path, stored, runner, **kw):
    return R.run_arms(tmp_path / "t.csv", tmp_path / "m.csv", tmp_path / "root", tmp_path / "out", "c" * 40, stored_label=stored, runner=runner, clock=kw.pop("clock", None) or ticker(), **kw)


def ticker(step: float = 2.0):
    state = {"t": 0.0}

    def clock():
        state["t"] += step
        return state["t"]

    return clock


# ---- order, H2, stop ----------------------------------------------------------------------------------------------------------------------------------------------------------------
def test_the_arms_run_in_the_order_of_the_lock_and_the_summary_is_complete(tmp_path, stored):
    fake = FakeRunner(labels={1: label_csv(flip=5), 2: label_csv(flip=7)})  # F1 and F0 differ from L (that is the point of an arm); only D has to reproduce it
    s = go(tmp_path, stored, fake)
    assert s["prereg_commit"] == "c" * 40 and s["make_our_label_sha256"] == R.file_sha256(R.MAKE_LABEL) and s["stored_label"] == str(stored)
    for name, v in s["arms"].items():  # the sidecar the scorer's reader checks: the SHA-256 of the label file, written by the runner
        assert (tmp_path / "out" / v["folder"] / "our_label.sha256").read_text() == f"{v['label_sha256']}  our_label.csv\n"
        assert v["label_sha256"] == R.file_sha256(tmp_path / "out" / v["folder"] / "our_label.csv")
    assert s["arms"]["F1"]["label_sha256"] != s["arms"]["D"]["label_sha256"] != s["arms"]["F0"]["label_sha256"] != s["arms"]["F1"]["label_sha256"]
    assert [c["env"]["V2_WISE_FILL"] for c in fake.calls] == ["D", "F1", "F0", "D"]
    assert [Path(c["cmd"][c["cmd"].index("--out") + 1]).name for c in fake.calls] == ["arm_D", "arm_F1", "arm_F0", "arm_D2"]
    assert s["status"] == "complete" and s["h2"]["passed"] and s["d2_same_as_d"] is True and s["order"] == ["D", "F1", "F0", "D2"]
    assert {k: v["wise_fill_arm"] for k, v in s["arms"].items()} == {"D": "D", "F1": "F1", "F0": "F0", "D2": "D"}
    assert all(v["wall_s"] == 2.0 and v["label_rows"] == NROW for v in s["arms"].values())  # the clock is read twice per run: 2.0 s with the stub clock
    assert json.loads((tmp_path / "out" / "c10_arms_run.json").read_text()) == s
    assert s["arms"]["D"]["log_fill"] == {"fusion": None, "gbm": None} and s["arms"]["F1"]["log_fill"]["fusion"]["filled"] == 8


def test_h2_failure_stops_before_f1_and_f0_are_started(tmp_path, stored):
    fake = FakeRunner(labels={0: label_csv(flip=4)})  # D differs from L in one row
    s = go(tmp_path, stored, fake)
    assert s["status"] == "stopped_h2" and not s["h2"]["passed"] and s["h2"]["rows_equal"] == NROW - 1
    assert len(fake.calls) == 1  # F1, F0 and the second D were never started
    assert not (tmp_path / "out" / "arm_F1").exists() and not (tmp_path / "out" / "arm_F0").exists()
    assert json.loads((tmp_path / "out" / "c10_arms_run.json").read_text())["status"] == "stopped_h2"


def test_a_second_d_that_differs_is_recorded_not_hidden(tmp_path, stored):
    fake = FakeRunner(labels={3: label_csv(flip=2)})
    s = go(tmp_path, stored, fake)
    assert s["status"] == "complete" and s["d2_same_as_d"] is False  # the spread is a finding of the run, not an error of the runner


def test_the_summary_on_disk_follows_every_finished_run_even_if_the_process_dies(tmp_path, stored):
    class Killed(BaseException):  # not an Exception: nothing in run_arms may catch it (a kill, an interrupt)
        pass

    fake = FakeRunner()

    def runner(cmd, env):
        if len(fake.calls) == 2:
            raise Killed()
        return fake(cmd, env)

    with pytest.raises(Killed):
        go(tmp_path, stored, runner)
    s = json.loads((tmp_path / "out" / "c10_arms_run.json").read_text())
    assert s["status"] == "running" and list(s["arms"]) == ["D", "F1"] and s["h2"]["passed"]  # what finished is on disk, the status says it did not end


def test_the_runner_never_writes_an_arm_into_an_existing_folder(tmp_path, stored):
    (tmp_path / "out" / "arm_F1").mkdir(parents=True)
    fake = FakeRunner()
    with pytest.raises(R.RunStopped, match="exists"):
        go(tmp_path, stored, fake)
    assert len(fake.calls) == 1  # D ran, F1 was refused before the child started
    s = json.loads((tmp_path / "out" / "c10_arms_run.json").read_text())
    assert s["status"] == "failed" and "F1" in s["error"]


# ---- what stops a run ---------------------------------------------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize(
    "kw,match",
    [
        (dict(exit_code={1: 2}), "exited with 2"),
        (dict(drop_label=[1]), "wrote no our_label.csv"),
        (dict(line_counts={1: 0}), "0 \\[wise_fill\\] line"),  # F1 with no fill line in the log: the arm did not do what it says
        (dict(line_counts={1: 2}), "2 \\[wise_fill\\] line"),
        (dict(line_counts={0: 1}), "1 \\[wise_fill\\] line"),  # D must print nothing
        (dict(line_arm={1: "F0"}), "the log says arm 'F0'"),
        (dict(drop_log=[0]), "no evaluate_rule_baseline_gbm.log"),  # D: "no line" means nothing if the log is not there
        (dict(drop_log=[1]), "no evaluate_rule_baseline_gbm.log"),
    ],
)
def test_a_condition_of_the_lock_stops_the_run_and_is_recorded(tmp_path, stored, kw, match):
    fake = FakeRunner(**kw)
    with pytest.raises(R.RunStopped, match=match):
        go(tmp_path, stored, fake)
    s = json.loads((tmp_path / "out" / "c10_arms_run.json").read_text())
    assert s["status"] == "failed" and s["error"]  # the scorer refuses anything but "complete"


def test_the_child_log_is_kept_even_when_the_run_fails(tmp_path, stored):
    fake = FakeRunner(exit_code={1: 7})
    with pytest.raises(R.RunStopped):
        go(tmp_path, stored, fake)
    text = (tmp_path / "out" / "logs" / "make_our_label_F1.log").read_text()
    assert "stdout of the child" in text and "stderr of the child" in text


# ---- environment and command --------------------------------------------------------------------------------------------------------------------------------------------------------
def test_inherited_v2_variables_are_dropped_and_only_the_arm_is_set(monkeypatch):
    monkeypatch.setenv("V2_WISE_FROM_LS", "1")
    monkeypatch.setenv("V2_CACHE", "0")
    monkeypatch.setenv("V2_WISE_FILL", "F0")  # the caller's own arm must not leak into another arm
    monkeypatch.setenv("PATH_KEEP", "yes")
    env, dropped = R.child_env("F1")
    assert env["V2_WISE_FILL"] == "F1" and env["PATH_KEEP"] == "yes"
    assert sorted(k for k in env if k.startswith("V2_")) == ["V2_WISE_FILL"]
    assert dropped == ["V2_CACHE", "V2_WISE_FILL", "V2_WISE_FROM_LS"]  # sorted names, all recorded


def test_child_env_works_on_a_given_environment_and_does_not_touch_the_callers():
    src = {"HOME": "/h", "V2_X": "1"}
    env, dropped = R.child_env("D", src)
    assert env == {"HOME": "/h", "V2_WISE_FILL": "D"} and dropped == ["V2_X"] and src == {"HOME": "/h", "V2_X": "1"}


def test_the_arm_is_recorded_as_the_code_read_it(tmp_path, stored):
    fake = FakeRunner()
    s = go(tmp_path, stored, fake)
    assert all(v["v2_vars_dropped"] == sorted(v["v2_vars_dropped"]) for v in s["arms"].values())
    assert s["arms"]["F1"]["wise_fill_arm"] == R.WF.arm({"V2_WISE_FILL": fake.calls[1]["env"]["V2_WISE_FILL"]})


def test_the_command_is_the_m2_command_with_the_lock_commit_and_no_switch_that_changes_the_label(tmp_path, stored):
    fake = FakeRunner()
    go(tmp_path, stored, fake)
    cmd = fake.calls[1]["cmd"]
    assert cmd[0] == sys.executable and cmd[1] == "-B" and Path(cmd[2]).name == "make_our_label.py"
    assert cmd[cmd.index("--models") + 1: cmd.index("--models") + 3] == ["fusion", "gbm"] and cmd[cmd.index("--prereg-commit") + 1] == "c" * 40
    assert "--density-only" not in cmd and "--split" not in cmd
    assert cmd[cmd.index("--truth") + 1] == str(tmp_path / "t.csv") and cmd[cmd.index("--catalog-root") + 1] == str(tmp_path / "root")
    assert Path(cmd[2]) == R.MAKE_LABEL and R.MAKE_LABEL.name == "make_our_label.py"


def test_a_stray_shell_variable_does_not_reach_any_child(tmp_path, stored, monkeypatch):
    monkeypatch.setenv("V2_WISE_FROM_LS", "1")
    fake = FakeRunner()
    s = go(tmp_path, stored, fake)
    assert all("V2_WISE_FROM_LS" not in c["env"] for c in fake.calls)
    assert all("V2_WISE_FROM_LS" in v["v2_vars_dropped"] for v in s["arms"].values())


# ---- H2 ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
def test_h2_needs_the_file_sha_and_every_row(tmp_path, stored):
    same = tmp_path / "same.csv"
    same.write_text(label_csv())
    h = R.h2_check(same, stored)
    assert h["passed"] and h["sha256_equal"] and h["rows_equal"] == h["rows_total"] == NROW and h["d_sha256"] == h["stored_sha256"] == h["expected_sha256"]
    one = tmp_path / "one.csv"
    one.write_text(label_csv(flip=3))
    h = R.h2_check(one, stored)
    assert not h["passed"] and h["rows_equal"] == NROW - 1 and not h["sha256_equal"]


def test_h2_fails_when_only_the_bytes_differ(tmp_path, stored):
    """Same table, different bytes (a CRLF file): the rows read equal but the SHA-256 of L is the lock's criterion."""
    crlf = tmp_path / "crlf.csv"
    crlf.write_bytes(label_csv().replace("\n", "\r\n").encode())
    h = R.h2_check(crlf, stored)
    assert h["rows_equal"] == NROW and not h["sha256_equal"] and not h["passed"]


def test_h2_fails_when_the_stored_file_is_not_l(tmp_path, stored):
    other = tmp_path / "other_stored.csv"
    other.write_text(label_csv(flip=1))
    same = tmp_path / "d.csv"
    same.write_text(label_csv(flip=1))  # D equals this 'stored' file, but this file is not L
    h = R.h2_check(same, other)
    assert h["rows_equal"] == NROW and not h["passed"] and not h["sha256_equal"]  # the SHA of L, not equality with whatever is stored, decides (and the report says "!= L")
    crlf = tmp_path / "crlf_stored.csv"
    crlf.write_bytes(label_csv().replace("\n", "\r\n").encode())
    d = tmp_path / "d_is_l.csv"
    d.write_bytes(stored.read_bytes())  # D has the bytes of L, the stored file has the same rows in other bytes
    h = R.h2_check(d, crlf)
    assert h["rows_equal"] == NROW and not h["sha256_equal"] and not h["passed"] and h["d_sha256"] == h["expected_sha256"] != h["stored_sha256"]


def test_h2_is_not_passed_by_an_empty_label_table(tmp_path, monkeypatch):
    header_only = tmp_path / "header_only.csv"
    header_only.write_text("benchmark_id,fusion_class\n")
    monkeypatch.setattr(R, "L_SHA256", R.file_sha256(header_only))  # the lock's SHA is that of the empty table: SHA and shape agree, there is nothing to reproduce
    h = R.h2_check(header_only, header_only)
    assert h["sha256_equal"] and h["rows_total"] == 0 and not h["passed"]


def test_h2_fails_on_other_ids_or_columns_or_no_rows(tmp_path, stored):
    d = tmp_path / "d.csv"
    d.write_text(label_csv(rows=NROW - 1))
    h = R.h2_check(d, stored)
    assert not h["passed"] and h["rows_equal"] == 0
    d.write_text(label_csv().replace("SKY000004", "SKY000104"))  # same shape, another id: the tables are not comparable row by row
    h = R.h2_check(d, stored)
    assert not h["passed"] and h["rows_equal"] == 0
    d.write_text(label_csv().replace("gbm_margin", "gbm_margin2"))
    assert not R.h2_check(d, stored)["passed"]
    e = tmp_path / "e.csv"
    e.write_text(",".join(pd.read_csv(stored).columns) + "\n")
    assert not R.h2_check(e, stored)["passed"]


def test_the_stored_label_of_the_repository_is_the_l_of_the_lock():
    """The real stored file (no fake): its SHA-256 is the lock's ``e9ede0e2...`` and it has the 5,848 rows."""
    assert R.file_sha256(R.STORED_LABEL) == R.L_SHA256 == "e9ede0e215386833ff8afcedc385dce4919a71815d59e29f36a40ba51a44b32c"
    assert (R.STORED_LABEL.parent / "our_label.sha256").read_text().split()[0] == R.L_SHA256
    assert len(pd.read_csv(R.STORED_LABEL)) == 5848
    assert R.h2_check(R.STORED_LABEL, R.STORED_LABEL)["passed"]


# ---- the pinned blobs, the output folder -----------------------------------------------------------------------------------------------------------------------------------------
def test_the_two_pinned_files_of_the_lock_are_the_ones_in_this_checkout():
    got = R.check_pinned_blobs()
    assert set(got) == set(R.PINNED_BLOBS) and all(got[k].startswith(v) for k, v in R.PINNED_BLOBS.items())


def test_a_changed_pinned_file_stops_the_run_with_the_two_blobs_named():
    pinned = {rel: want + "0" * 30 for rel, want in R.PINNED_BLOBS.items()}
    assert R.check_pinned_blobs(blob_of=lambda rel: pinned[rel]) == pinned
    changed = dict(pinned)
    changed["v2/Preprocess/wise_fill.py"] = "0123456789abcdef"
    with pytest.raises(R.RunStopped, match="wise_fill.py"):
        R.check_pinned_blobs(blob_of=lambda rel: changed[rel])
    changed = dict(pinned)
    changed["v2/Preprocess/03_extract_features.py"] = "ffffffff"
    with pytest.raises(R.RunStopped, match="03_extract_features.py"):
        R.check_pinned_blobs(blob_of=lambda rel: changed[rel])


def test_the_pinned_blobs_are_those_of_the_lock_document():
    text = (RUN_ARMS_FILE.parent / "PREREG_C10_LOCK_2026-12-10.md").read_text()
    for rel, blob in R.PINNED_BLOBS.items():
        assert blob in text, (rel, blob)


def test_the_out_folder_must_be_outside_v2(tmp_path):
    R.ensure_out_outside_repo(tmp_path / "arms")
    for bad in (V2, V2 / "benchmark" / "x", V2 / "benchmark" / ".." / "benchmark" / "y"):
        with pytest.raises(R.RunStopped, match="inside v2/"):
            R.ensure_out_outside_repo(bad)
    R.ensure_out_outside_repo(REPO / "elsewhere")  # a sibling of v2/ is fine: only v2/ has to stay clean


def test_the_out_folder_check_looks_at_the_real_location(tmp_path, monkeypatch):
    link = tmp_path / "link"
    link.symlink_to(V2 / "benchmark")  # a path that looks like it is outside, but is inside v2/
    with pytest.raises(R.RunStopped, match="inside v2/"):
        R.ensure_out_outside_repo(link / "scratch")
    monkeypatch.chdir(V2)
    with pytest.raises(R.RunStopped, match="inside v2/"):
        R.ensure_out_outside_repo(Path("scratch_out"))  # relative to the checkout
    with pytest.raises(R.RunStopped, match="inside v2/"):
        R.ensure_out_outside_repo(Path("."))


# ---- the real stage-3 line -----------------------------------------------------------------------------------------------------------------------------------------------------
def test_the_parser_reads_the_line_stage_3_really_prints(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("V2_WISE_FILL", "F1")
    TW.stage3(tmp_path, TW.synthetic_frame(), name="on")
    text = capsys.readouterr().out
    got = R.parse_fill_lines(text)
    assert len(got) == 1 and got[0]["arm"] == "F1" and got[0]["rows"] == 15 and got[0]["no_allwise_row"] == 11 and got[0]["filled"] == 8
    out, report = TW.WF.apply(TW.synthetic_frame(), "F1")
    for k in ("arm", "rows", "no_allwise_row", "filled", "reasons", "artifact_masked", "band_withheld"):
        assert got[0][k] == report[k], k  # the line carries exactly the report the scorer recomputes


def test_the_default_arm_prints_no_line_for_the_parser(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("V2_WISE_FILL", raising=False)
    TW.stage3(tmp_path, TW.synthetic_frame())
    assert R.parse_fill_lines(capsys.readouterr().out) == []


def test_the_parser_reads_a_line_with_a_note_and_ignores_other_text():
    text = "noise\n" + fill_line("F0", filled=5) + " note=something\nmore\n"
    got = R.parse_fill_lines(text)
    assert len(got) == 1 and got[0]["arm"] == "F0" and got[0]["filled"] == 5 and got[0]["reasons"]["filled"] == 5 and got[0]["band_withheld"] == {"W1": 1, "W2": 2}
    assert R.parse_fill_lines("a [wise_fill] arm=F1 in the middle of a line\n") == []  # a line must start with it


# ---- main: run_info and exit code ----------------------------------------------------------------------------------------------------------------------------------------------
def patched_main(tmp_path, stored, monkeypatch, fake, argv_extra=()):
    monkeypatch.setattr(R.M, "require_lock", lambda commit: "a" * 40)
    monkeypatch.setattr(R, "subprocess_runner", fake)
    out = tmp_path / "work"
    argv = ["--truth", str(tmp_path / "t.csv"), "--manifest", str(tmp_path / "m.csv"), "--catalog-root", str(tmp_path / "root"), "--prereg-commit", "a" * 7, "--stored-label", str(stored),
            "--out", str(out), *argv_extra]
    (tmp_path / "t.csv").write_text("x\n")
    (tmp_path / "m.csv").write_text("x\n")
    (tmp_path / "root").mkdir(exist_ok=True)
    return R.main(argv), out


def test_main_writes_run_info_with_the_fields_the_evaluation_session_checks(tmp_path, stored, monkeypatch, capsys):
    fake = FakeRunner()
    rc, out = patched_main(tmp_path, stored, monkeypatch, fake)
    assert rc == 0
    info = json.loads((out / "run_info.json").read_text())
    ex = info["extra"]
    assert info["status"] == "ok" and ex["prereg_commit"] == "a" * 40 and ex["status"] == "complete"
    assert all(c["cmd"][c["cmd"].index("--prereg-commit") + 1] == "a" * 40 for c in fake.calls)  # the full commit that M.require_lock resolved, not the abbreviation typed
    assert json.loads((out / "c10_arms_run.json").read_text())["prereg_commit"] == "a" * 40
    assert ex["wise_fill_arm"] == {"D": "D", "F1": "F1", "F0": "F0", "D2": "D"}  # the value the code read
    assert set(ex["wise_fill_report"]) == {"D", "F1", "F0", "D2"} and ex["wise_fill_report"]["F1"]["fusion"]["filled"] == 8 and ex["wise_fill_report"]["D"] == {"fusion": None, "gbm": None}
    assert set(ex["label_sha256"]) == {"D", "F1", "F0", "D2"} and ex["label_sha256"]["D"] == ex["label_sha256"]["D2"] == R.file_sha256(out / "arm_D" / "our_label.csv")
    assert ex["h2"]["passed"] and ex["make_our_label_sha256"] == R.file_sha256(R.MAKE_LABEL) and set(ex["pinned_blobs"]) == set(R.PINNED_BLOBS)
    assert json.loads(capsys.readouterr().out)["status"] == "complete"


def test_main_exit_code_and_run_info_when_h2_fails(tmp_path, stored, monkeypatch, capsys):
    fake = FakeRunner(labels={0: label_csv(flip=1)})
    rc, out = patched_main(tmp_path, stored, monkeypatch, fake)
    info = json.loads((out / "run_info.json").read_text())
    assert rc == 3 and info["status"] == "failed" and info["extra"]["status"] == "stopped_h2" and len(fake.calls) == 1
    assert set(info["extra"]["wise_fill_arm"]) == {"D"}


def test_main_records_run_info_when_a_run_fails(tmp_path, stored, monkeypatch):
    fake = FakeRunner(exit_code={1: 5})
    with pytest.raises(R.RunStopped):
        patched_main(tmp_path, stored, monkeypatch, fake)
    info = json.loads((tmp_path / "work" / "run_info.json").read_text())
    assert info["status"] == "failed" and info["extra"]["prereg_commit"] == "a" * 40


def test_main_refuses_an_out_folder_inside_v2_before_anything_starts(tmp_path, stored, monkeypatch):
    monkeypatch.setattr(R.M, "require_lock", lambda commit: pytest.fail("the lock check must come after the folder check"))
    fake = FakeRunner()
    monkeypatch.setattr(R, "subprocess_runner", fake)
    with pytest.raises(R.RunStopped, match="inside v2/"):
        R.main(["--truth", "t", "--manifest", "m", "--catalog-root", "r", "--prereg-commit", "abc", "--out", str(V2 / "benchmark" / "scratch_c10")])
    assert fake.calls == [] and not (V2 / "benchmark" / "scratch_c10").exists()


# ---- unmodified make_our_label.py, no network path ---------------------------------------------------------------------------------------------------------------------------
def test_make_our_label_is_unmodified_against_the_lock_commit():
    """M2-locked tool: no difference between the working file and the file of the M2 lock's commits (any commit that touched it must not exist after the M2 label)."""
    log = subprocess.run(["git", "-C", str(REPO), "log", "--format=%H", "--", "v2/benchmark/lowlat_qso/make_our_label.py"], capture_output=True, text=True)
    if log.returncode or not log.stdout.strip():
        pytest.skip("git history not available")
    status = subprocess.run(["git", "-C", str(REPO), "status", "--porcelain", "--", "v2/benchmark/lowlat_qso/make_our_label.py"], capture_output=True, text=True).stdout
    assert status.strip() == ""  # no uncommitted change
    last = log.stdout.split()[0]
    blob_head = subprocess.run(["git", "-C", str(REPO), "rev-parse", f"{last}:v2/benchmark/lowlat_qso/make_our_label.py"], capture_output=True, text=True).stdout.strip()
    blob_work = subprocess.run(["git", "-C", str(REPO), "hash-object", "v2/benchmark/lowlat_qso/make_our_label.py"], capture_output=True, text=True).stdout.strip()
    assert blob_head == blob_work


NETWORK_MODULES = {"requests", "urllib", "urllib3", "http", "httpx", "aiohttp", "socket", "ftplib", "smtplib", "telnetlib", "xmlrpc", "astroquery", "pyvo", "websocket", "websockets", "grpc"}


@pytest.mark.parametrize("path", [RUN_ARMS_FILE, SCORE_FILE])
def test_neither_c10_value_tool_imports_a_network_library(path):
    tree = ast.parse(path.read_text())
    mods = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            mods |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            mods.add(node.module.split(".")[0])
    assert not (mods & NETWORK_MODULES), mods & NETWORK_MODULES


def test_the_only_process_the_runner_starts_is_make_our_label_and_git_hash_object():
    tree = ast.parse(RUN_ARMS_FILE.read_text())
    calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in ("run", "Popen", "call", "check_call", "check_output", "system")]
    assert {ast.unparse(c.func) for c in calls} == {"subprocess.run"} and len(calls) == 2  # the pinned-blob check and the child runner


# ---- the real child runner, with the sockets of the child blocked -----------------------------------------------------------------------------------------------------------------
GUARD_SITECUSTOMIZE = r'''
import errno, socket


class Blocked(ConnectionRefusedError):
    pass


def _refuse(*args, **kwargs):
    raise Blocked(errno.ECONNREFUSED, "blocked by the test guard")


socket.socket.connect = _refuse
socket.socket.connect_ex = lambda self, address: errno.ECONNREFUSED
socket.create_connection = _refuse
socket.getaddrinfo = lambda *a, **k: (_ for _ in ()).throw(socket.gaierror(socket.EAI_NONAME, "blocked by the test guard"))
'''

STAND_IN = textwrap.dedent(r'''
    import json, os, socket, sys
    from pathlib import Path
    out = Path(sys.argv[sys.argv.index("--out") + 1])
    out.mkdir(parents=True)
    refused = False
    try:
        socket.create_connection(("192.0.2.1", 80), timeout=1)  # RFC 5737 documentation range: nothing real is addressed if the guard failed
    except ConnectionRefusedError:
        refused = True
    (out / "seen.json").write_text(json.dumps({"arm": os.environ.get("V2_WISE_FILL"), "v2": sorted(k for k in os.environ if k.startswith("V2_")), "refused": refused, "argv": sys.argv[1:]}))
    sys.stdout.write("child stdout\n")
    sys.stderr.write("child stderr\n")
    sys.exit(int(os.environ.get("STAND_IN_EXIT", "0")))
''')


def test_the_real_child_runner_passes_the_environment_and_a_child_cannot_open_a_connection(tmp_path, monkeypatch):
    guard = tmp_path / "guard"
    guard.mkdir()
    (guard / "sitecustomize.py").write_text(GUARD_SITECUSTOMIZE)
    script = tmp_path / "stand_in.py"
    script.write_text(STAND_IN)
    env, _ = R.child_env("F1", {"PATH": os.environ.get("PATH", ""), "PYTHONPATH": str(guard), "V2_WISE_FROM_LS": "1"})
    rc, so, se = R.subprocess_runner([sys.executable, str(script), "--out", str(tmp_path / "arm")], env)
    seen = json.loads((tmp_path / "arm" / "seen.json").read_text())
    assert rc == 0 and so == "child stdout\n" and se == "child stderr\n"
    assert seen["arm"] == "F1" and seen["v2"] == ["V2_WISE_FILL"] and seen["refused"] is True


def guarded_runner(tmp_path, script):
    """The real ``subprocess_runner`` with the stand-in script instead of make_our_label.py and the socket guard of ``GUARD_SITECUSTOMIZE`` on the child's ``PYTHONPATH``: a test that starts a
    child process must start it under the guard (the stand-in itself tries one connection to a documentation address, which the guard refuses)."""
    guard = tmp_path / "guard"
    guard.mkdir(exist_ok=True)
    (guard / "sitecustomize.py").write_text(GUARD_SITECUSTOMIZE)

    def runner(cmd, env):
        return R.subprocess_runner([cmd[0], str(script), *cmd[3:]], {**env, "PYTHONPATH": str(guard)})

    return runner


def test_the_real_child_runner_returns_a_non_zero_exit_code_and_run_arms_stops_on_it(tmp_path, stored, monkeypatch):
    script = tmp_path / "stand_in.py"
    script.write_text(STAND_IN)
    monkeypatch.setenv("STAND_IN_EXIT", "4")
    with pytest.raises(R.RunStopped, match="exited with 4"):
        go(tmp_path, stored, guarded_runner(tmp_path, script))
    seen = json.loads((tmp_path / "out" / "arm_D" / "seen.json").read_text())  # the first arm started, nothing after it
    assert seen["refused"] is True  # its one attempted connection was refused by the guard, not by a network
    assert not (tmp_path / "out" / "arm_F1").exists()


def test_every_test_that_starts_a_real_child_process_puts_the_socket_guard_on_its_path():
    """A mechanical form of the rule "a test that starts a child process runs it under the socket guard": every test function of this file that calls the real ``subprocess_runner`` mentions the guard."""
    src = Path(__file__).read_text()
    tree = ast.parse(src)
    users = []
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name.startswith("test_") and node.name != "test_every_test_that_starts_a_real_child_process_puts_the_socket_guard_on_its_path":
            body = ast.get_source_segment(src, node) or ""
            if "R.subprocess_runner(" in body or "guarded_runner(" in body:
                users.append((node.name, "guard" in body and ("PYTHONPATH" in body or "guarded_runner(" in body)))
    assert users and all(ok for _, ok in users), users
    names = {n for n, _ in users}
    assert {"test_the_real_child_runner_passes_the_environment_and_a_child_cannot_open_a_connection", "test_the_real_child_runner_returns_a_non_zero_exit_code_and_run_arms_stops_on_it"} <= names
