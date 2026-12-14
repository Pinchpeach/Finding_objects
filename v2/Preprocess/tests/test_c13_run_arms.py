"""``benchmark/lowlat_qso/c13_upper_limits/c13_run_arms.py`` (PREREG_C13_LOCK_2026-12-11.md sections 4.1 / 4.4 / 4.8): the arm runner, with a fake that stands in for ``make_our_label.py``.

What is pinned: the order (tables checked, variant tables made and checked, D, H2, U) and the stop when H2 fails (U is never started), that D and U get the same command and the same environment and
differ in ``--catalog-root`` only, the six SHA-256 of both table folders and of ``upper_limit_rows.csv`` (the constants equal the lock document and the real stored tables), the seventeen blobs of the lock's
section 1, the diff-against-the-lock rule (only value-stage tools, documents and result folders may differ), the refusal to run outside a network namespace without interfaces, the refusal of any lock commit
but the one the evaluation session fixed, the H2 comparison, ``make_our_label.py`` unmodified, and that the tool has no way to open a connection.  No test runs the pipeline; the real child runner is exercised
on a stand-in script whose sockets are blocked at the interpreter level.
"""

from __future__ import annotations

import ast
import errno
import hashlib
import json
import os
import re
import socket
import subprocess
import sys
import textwrap
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

V2 = Path(__file__).resolve().parents[2]
C13 = V2 / "benchmark" / "lowlat_qso" / "c13_upper_limits"
sys.path.insert(0, str(C13))
sys.path.insert(0, str(V2 / "benchmark" / "lowlat_qso"))
sys.path.insert(0, str(V2 / "benchmark"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import c13_run_arms as R  # noqa: E402

RUN_ARMS_FILE = C13 / "c13_run_arms.py"
SCORE_FILE = C13 / "c13_score_arms.py"
LOCK_FILE = C13 / "PREREG_C13_LOCK_2026-12-11.md"
REPO = V2.parent
STORED_TABLES = V2 / "benchmark" / "sdss_sky" / "catalog_features"
NROW = 12


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def refuse(*a, **k):
        raise ConnectionRefusedError(errno.ECONNREFUSED, "blocked by the test guard")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: (_ for _ in ()).throw(socket.gaierror("blocked by the test guard")))


# ---- a fake make_our_label.py and a fake table tool -------------------------------------------------------------------------------------------------------------------------------
def label_csv(rows: int = NROW, flip: int | None = None) -> str:
    """A label table; ``flip`` changes the class of one row (an arm that differs from L)."""
    ids = [f"SKY{i:06d}" for i in range(rows)]
    cls = ["QSO" if i % 3 == 0 else "STAR" for i in range(rows)]
    if flip is not None:
        cls[flip] = "GALAXY"
    df = pd.DataFrame(dict(benchmark_id=ids, fusion_class=cls, fusion_status="CLASSIFIED", fusion_confidence=0.9, fusion_margin=0.5, prior_gaia_density=np.nan, fusion_argmax_class=cls,
                           gbm_class=cls, gbm_status="CLASSIFIED", gbm_confidence=0.9, gbm_margin=0.5))
    return df.to_csv(index=False)


class Events(list):
    """The order in which the table tool and the two children were started."""


class FakeRunner:
    """Stands in for the child process: writes what ``make_our_label.py`` writes into the ``--out`` folder and records the command and the environment it was given."""

    def __init__(self, events=None, labels=None, exit_code=0, drop_label=()):
        self.calls = []
        self.events = events if events is not None else Events()
        self.labels = labels or {}  # run index -> label text (default: the same table every time)
        self.exit_code = exit_code if isinstance(exit_code, dict) else {None: exit_code}
        self.drop_label = set(drop_label)

    def __call__(self, cmd, env):
        k = len(self.calls)
        self.calls.append(dict(cmd=list(cmd), env=dict(env)))
        out = Path(cmd[cmd.index("--out") + 1])
        self.events.append(out.name)
        out.mkdir(parents=True)
        if k not in self.drop_label:
            (out / "our_label.csv").write_text(self.labels.get(k, label_csv()))
        return self.exit_code.get(k, self.exit_code.get(None, 0)), "stdout of the child\n", "stderr of the child\n"


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


class Tables:
    """Six tiny stand-in tables, the SHA-256 table the lock would carry for them, and a stand-in for the table tool that writes the variant folder."""

    NAMES = list(R.TABLE_HASHES)

    def __init__(self, tmp_path: Path, events: Events):
        self.root = tmp_path / "root"
        self.root.mkdir()
        self.events = events
        for n in self.NAMES:
            (self.root / n).write_bytes(f"table {n}\n".encode())
        self.variant_bytes = b"variant allwise\n"
        self.rows_bytes = b"benchmark_id,band\nSKY000001,W2\n"
        self.tamper = None
        self.expected = {n: (sha((self.root / n).read_bytes()), sha(self.variant_bytes) if n == "allwise_trd.csv.gz" else sha((self.root / n).read_bytes())) for n in self.NAMES}
        self.rows_sha = sha(self.rows_bytes)

    def build(self, root, out):
        self.events.append("variant")
        cat = out / "catalog_features"
        cat.mkdir(parents=True)
        for n in self.NAMES:
            (cat / n).write_bytes(self.variant_bytes if n == "allwise_trd.csv.gz" else (root / n).read_bytes())
        if self.tamper == "variant":
            (cat / "galex_trd.csv.gz").write_bytes(b"other")
        (out / "upper_limit_rows.csv").write_bytes(self.rows_bytes + (b"x" if self.tamper == "rows" else b""))
        return dict(rows_written=1)


@pytest.fixture
def stored(tmp_path, monkeypatch):
    """A stored 'L': the label table every fake arm writes, with its SHA-256 as the lock's expected one (the real L is not reproduced by a fake)."""
    p = tmp_path / "stored_L.csv"
    p.write_text(label_csv())
    monkeypatch.setattr(R, "L_SHA256", hashlib.sha256(p.read_bytes()).hexdigest())
    return p


def ticker(step: float = 2.0):
    state = {"t": 0.0}

    def clock():
        state["t"] += step
        return state["t"]

    return clock


def setup(tmp_path, runner_kw=None):
    events = Events()
    fake = FakeRunner(events=events, **(runner_kw or {}))
    tables = Tables(tmp_path, events)
    return fake, tables, events


def go(tmp_path, stored, fake, tables, **kw):
    return R.run_arms(tmp_path / "t.csv", tmp_path / "m.csv", tables.root, tmp_path / "out", "c" * 40, stored_label=stored, runner=fake, clock=ticker(), expected=tables.expected,
                      expected_rows_sha256=tables.rows_sha, build_variant=tables.build, **kw)


# ---- order, H2, stop ----------------------------------------------------------------------------------------------------------------------------------------------------------------
def test_the_variant_is_made_first_then_d_then_h2_then_u_and_the_summary_is_complete(tmp_path, stored):
    fake, tables, events = setup(tmp_path, dict(labels={1: label_csv(flip=5)}))  # U differs from L (that is the point of the arm); only D has to reproduce it
    s = go(tmp_path, stored, fake, tables)
    assert list(events) == ["variant", "arm_D", "arm_U"] and s["order"] == ["D", "U"]
    assert s["status"] == "complete" and s["h2"]["passed"] and s["prereg_commit"] == "c" * 40
    assert s["make_our_label_sha256"] == R.file_sha256(R.MAKE_LABEL) and s["stored_label"] == str(stored)
    assert s["tables"]["source_sha256"] == {n: v[0] for n, v in tables.expected.items()} and s["tables"]["variant_sha256"] == {n: v[1] for n, v in tables.expected.items()}
    assert s["tables"]["upper_limit_rows_sha256"] == tables.rows_sha
    for name, v in s["arms"].items():  # the sidecar the scorer's label reader checks: the SHA-256 of the label file, written by the runner
        assert (tmp_path / "out" / v["folder"] / "our_label.sha256").read_text() == f"{v['label_sha256']}  our_label.csv\n"
        assert v["label_sha256"] == R.file_sha256(tmp_path / "out" / v["folder"] / "our_label.csv")
    assert s["arms"]["U"]["label_sha256"] != s["arms"]["D"]["label_sha256"]
    assert all(v["wall_s"] == 2.0 and v["label_rows"] == NROW for v in s["arms"].values())  # the clock is read twice per run: 2.0 s with the stub clock
    assert json.loads((tmp_path / "out" / "c13_arms_run.json").read_text()) == s


def test_d_and_u_get_the_same_command_and_the_same_environment_and_differ_in_the_table_folder_only(tmp_path, stored, monkeypatch):
    monkeypatch.setenv("V2_WISE_FILL", "F1")  # inherited V2_* variables must not reach the children
    monkeypatch.setenv("V2_SOMETHING_ELSE", "1")
    monkeypatch.setenv("KEEP_ME", "yes")
    fake, tables, _ = setup(tmp_path)
    s = go(tmp_path, stored, fake, tables)
    d, u = fake.calls
    assert d["env"] == u["env"] and not [k for k in d["env"] if k.startswith("V2_")] and d["env"]["KEEP_ME"] == "yes"
    assert s["arms"]["D"]["v2_vars_dropped"] == s["arms"]["U"]["v2_vars_dropped"] == ["V2_SOMETHING_ELSE", "V2_WISE_FILL"]

    def strip(c, root, out):
        cmd = list(c["cmd"])
        cmd[cmd.index("--catalog-root") + 1] = "ROOT"
        cmd[cmd.index("--out") + 1] = "OUT"
        return cmd

    assert strip(d, None, None) == strip(u, None, None)
    cmd = d["cmd"]
    assert cmd[1] == "-B" and cmd[2] == str(R.MAKE_LABEL) and cmd[cmd.index("--models") + 1:cmd.index("--models") + 3] == ["fusion", "gbm"] and cmd[cmd.index("--prereg-commit") + 1] == "c" * 40
    assert cmd[cmd.index("--catalog-root") + 1] == str(tables.root)  # D reads the stored tables
    assert cmd[cmd.index("--out") + 1].endswith("arm_D") and u["cmd"][u["cmd"].index("--out") + 1].endswith("arm_U")
    assert u["cmd"][u["cmd"].index("--catalog-root") + 1] == str(tmp_path / "out" / "variant" / "catalog_features")  # U reads the variant the run made
    assert not any(a.startswith("--") and a not in ("--truth", "--catalog-root", "--manifest", "--models", "--prereg-commit", "--out") for a in cmd)  # no switch that changes the label


def test_h2_failure_stops_before_u_is_started(tmp_path, stored):
    fake, tables, events = setup(tmp_path, dict(labels={0: label_csv(flip=4)}))  # D differs from L in one row
    s = go(tmp_path, stored, fake, tables)
    assert s["status"] == "stopped_h2" and not s["h2"]["passed"] and s["h2"]["rows_equal"] == NROW - 1
    assert len(fake.calls) == 1 and list(events) == ["variant", "arm_D"]  # U was never started
    assert not (tmp_path / "out" / "arm_U").exists()
    assert json.loads((tmp_path / "out" / "c13_arms_run.json").read_text())["status"] == "stopped_h2"


def test_h2_compares_the_file_hash_and_every_row_as_text(tmp_path, monkeypatch):
    a, b = tmp_path / "a.csv", tmp_path / "b.csv"
    a.write_text(label_csv())
    b.write_text(label_csv())
    monkeypatch.setattr(R, "L_SHA256", R.file_sha256(a))
    ok = R.h2_check(a, b)
    assert ok["passed"] and ok["rows_equal"] == NROW == ok["rows_total"] and ok["sha256_equal"]
    b.write_text(label_csv(flip=3))
    bad = R.h2_check(a, b)  # the stored file is not L any more: not passed even though the shapes agree
    assert not bad["passed"] and not bad["sha256_equal"] and bad["rows_equal"] == NROW - 1
    b.write_text(label_csv(rows=NROW - 1))
    short = R.h2_check(a, b)
    assert not short["passed"] and short["rows_equal"] == 0  # a different number of rows is not "equal in the rows that exist"
    a.write_text(label_csv(flip=2))  # D differs from L: the hash differs although the stored file is L
    b.write_text(label_csv())
    monkeypatch.setattr(R, "L_SHA256", R.file_sha256(b))
    assert not R.h2_check(a, b)["passed"]


def test_the_summary_on_disk_follows_every_finished_step_even_if_the_process_dies(tmp_path, stored):
    class Killed(BaseException):  # not an Exception: nothing in run_arms may catch it (a kill, an interrupt)
        pass

    fake, tables, _ = setup(tmp_path)

    def runner(cmd, env):
        if len(fake.calls) == 1:
            raise Killed()
        return fake(cmd, env)

    with pytest.raises(Killed):
        R.run_arms(tmp_path / "t.csv", tmp_path / "m.csv", tables.root, tmp_path / "out", "c" * 40, stored_label=stored, runner=runner, clock=ticker(), expected=tables.expected,
                   expected_rows_sha256=tables.rows_sha, build_variant=tables.build)
    s = json.loads((tmp_path / "out" / "c13_arms_run.json").read_text())
    assert s["status"] == "running" and list(s["arms"]) == ["D"] and s["h2"]["passed"] and s["tables"]  # what finished is on disk, the status says it did not end


def test_the_runner_never_writes_an_arm_into_an_existing_folder(tmp_path, stored):
    (tmp_path / "out" / "arm_U").mkdir(parents=True)
    fake, tables, _ = setup(tmp_path)
    with pytest.raises(R.RunStopped, match="exists"):
        go(tmp_path, stored, fake, tables)
    assert len(fake.calls) == 1  # D ran, U was refused before the child started
    s = json.loads((tmp_path / "out" / "c13_arms_run.json").read_text())
    assert s["status"] == "failed" and "arm_U" in s["error"]


@pytest.mark.parametrize("kw,match", [(dict(exit_code={1: 2}), "exited with 2"), (dict(exit_code={0: 5}), "exited with 5"), (dict(drop_label=[1]), "wrote no our_label.csv"), (dict(drop_label=[0]), "wrote no our_label.csv")])
def test_a_condition_of_the_lock_stops_the_run_and_is_recorded(tmp_path, stored, kw, match):
    fake, tables, _ = setup(tmp_path, kw)
    with pytest.raises(R.RunStopped, match=match):
        go(tmp_path, stored, fake, tables)
    s = json.loads((tmp_path / "out" / "c13_arms_run.json").read_text())
    assert s["status"] == "failed" and s["error"]  # the scorer refuses anything but "complete"
    assert (tmp_path / "out" / "logs").is_dir()  # the child's output of the failed run is kept


# ---- the six tables, both folders -----------------------------------------------------------------------------------------------------------------------------------------------
def test_a_stored_table_that_differs_stops_the_run_before_the_table_tool_and_before_any_label(tmp_path, stored):
    fake, tables, events = setup(tmp_path)
    (tables.root / "gaia_dr3_trd.csv.gz").write_bytes(b"changed")
    with pytest.raises(R.RunStopped, match="gaia_dr3_trd.csv.gz"):
        go(tmp_path, stored, fake, tables)
    assert list(events) == [] and not (tmp_path / "out" / "variant").exists() and fake.calls == []


@pytest.mark.parametrize("tamper,match", [("variant", "galex_trd.csv.gz"), ("rows", "upper_limit_rows.csv")])
def test_a_variant_that_differs_stops_the_run_before_any_label(tmp_path, stored, tamper, match):
    fake, tables, events = setup(tmp_path)
    tables.tamper = tamper
    with pytest.raises(R.RunStopped, match=match):
        go(tmp_path, stored, fake, tables)
    assert list(events) == ["variant"] and fake.calls == []
    assert json.loads((tmp_path / "out" / "c13_arms_run.json").read_text())["status"] == "failed"


def test_the_table_folder_holds_exactly_the_six_tables(tmp_path):
    fake, tables, _ = setup(tmp_path)
    (tables.root / "extra.csv").write_text("x")
    with pytest.raises(R.RunStopped, match="six tables"):
        R.check_tables(tables.root, 0, tables.expected)
    (tables.root / "extra.csv").unlink()
    (tables.root / "twomass_trd.csv.gz").unlink()
    with pytest.raises(R.RunStopped, match="six tables"):
        R.check_tables(tables.root, 0, tables.expected)


def test_check_tables_uses_the_stored_column_for_d_and_the_variant_column_for_u(tmp_path):
    fake, tables, _ = setup(tmp_path)
    assert R.check_tables(tables.root, 0, tables.expected) == {n: v[0] for n, v in tables.expected.items()}
    with pytest.raises(R.RunStopped, match="allwise_trd.csv.gz"):
        R.check_tables(tables.root, 1, tables.expected)  # the stored AllWISE table is not the variant


# ---- the constants are the lock's ----------------------------------------------------------------------------------------------------------------------------------------------------
def lock_text() -> str:
    return LOCK_FILE.read_text()


def test_the_blob_table_equals_the_one_of_the_lock_document():
    text = lock_text()
    section = text[text.index("## 1. 코드 고정"):text.index("## 2. 값 전에 센 것")]
    rows = re.findall(r"^\| `([^`]+)`[^|]*\|\s*`([0-9a-f]{8})[0-9a-f]*`\s*\|", section, flags=re.M)
    by_name = {Path(p.replace("…", "")).name: b for p, b in rows}
    assert len(rows) == 17 == len(R.PINNED_BLOBS) == len(by_name)
    assert {Path(p).name: b for p, b in R.PINNED_BLOBS.items()} == by_name
    assert all(p.startswith("v2/") for p in R.PINNED_BLOBS)


def test_the_table_hashes_equal_the_ones_of_the_lock_document():
    text = lock_text()
    section = text[text.index("* **여섯 표의 SHA-256**"):text.index("* 변형 행 목록")]
    got = {}
    for name, a, rest in re.findall(r"^\| `([^`]+)` \| `([0-9a-f]{64})` \| ([^|]+) \|$", section, flags=re.M):
        m = re.search(r"[0-9a-f]{64}", rest)  # "같음(복사)" has no hash: the variant table is the stored one
        got[name] = (a, m.group(0) if m else a)
    assert got == R.TABLE_HASHES and len(got) == 6


def test_the_rows_file_hash_the_label_hash_and_the_lock_commit_are_the_lock_documents():
    text = lock_text()
    assert R.UPPER_LIMIT_ROWS_SHA256 in text  # section 4.7
    assert R.L_SHA256 in text and R.L_SHA256 == "e9ede0e215386833ff8afcedc385dce4919a71815d59e29f36a40ba51a44b32c"
    record = json.loads((C13 / "variant_table_record" / "table_hashes.json").read_text())["files"]
    assert {n: (v["source_sha256"], v["variant_sha256"]) for n, v in record.items()} == R.TABLE_HASHES  # the committed record of the table tool
    assert R.file_sha256(C13 / "variant_table_record" / "upper_limit_rows.csv") == R.UPPER_LIMIT_ROWS_SHA256


LOCK_COMMIT_LITERAL = "047ab7519bcbd863135b0d055198d4700b0562d2"  # the value the evaluation session confirmed as ``--prereg-commit`` (2026-12-11 03:17Z); written a second time here on purpose


def test_the_lock_commit_is_a_commit_of_this_history_and_the_lock_document_names_the_hash_of_the_edition():
    assert R.LOCK_COMMIT == LOCK_COMMIT_LITERAL and len(R.LOCK_COMMIT) == 40  # before anything can be skipped: a wrong constant must not hide behind "no history"
    r = subprocess.run(["git", "-C", str(REPO), "cat-file", "-t", LOCK_COMMIT_LITERAL], capture_output=True, text=True)
    if r.returncode:
        pytest.skip("git history not available")
    assert r.stdout.strip() == "commit"
    anc = subprocess.run(["git", "-C", str(REPO), "merge-base", "--is-ancestor", LOCK_COMMIT_LITERAL, "HEAD"])
    assert anc.returncode == 0
    doc = subprocess.run(["git", "-C", str(REPO), "show", f"{LOCK_COMMIT_LITERAL}:v2/benchmark/lowlat_qso/c13_upper_limits/PREREG_C13_LOCK_2026-12-11.md"], capture_output=True, text=True).stdout
    assert "잠금 2판" in doc.splitlines()[2]  # the commit that was fixed is the 2nd edition


def test_the_constants_equal_the_real_stored_tables_and_the_variant_the_table_tool_makes_from_them(tmp_path):
    """The check the transcription of the lock's hashes into code needs: the real stored folder has the lock's six SHA-256, and the real table tool turns it into the lock's variant (six SHA-256 and the rows file)."""
    if not STORED_TABLES.is_dir():
        pytest.skip("stored benchmark tables not present")
    assert R.check_tables(STORED_TABLES, 0) == {n: v[0] for n, v in R.TABLE_HASHES.items()}
    info = R.T.run(STORED_TABLES, tmp_path / "variant")
    assert R.check_tables(tmp_path / "variant" / "catalog_features", 1) == {n: v[1] for n, v in R.TABLE_HASHES.items()}
    assert R.file_sha256(tmp_path / "variant" / "upper_limit_rows.csv") == R.UPPER_LIMIT_ROWS_SHA256 and info["rows_written"] == 293


# ---- the code state before the first label ----------------------------------------------------------------------------------------------------------------------------------------------
def test_h2_each_part_of_the_comparison_counts_on_its_own(tmp_path, monkeypatch):
    """The file hash and the row comparison are two defences.  Each is exercised with the other one satisfied or fooled, so that neither can be dropped without a test noticing."""
    a, b = tmp_path / "a.csv", tmp_path / "b.csv"
    # (1) the hash is fooled (both files "are" L), the rows differ: not passed, and the number of equal rows says why
    a.write_text(label_csv())
    b.write_text(label_csv(flip=3))
    monkeypatch.setattr(R, "file_sha256", lambda p: R.L_SHA256)
    r = R.h2_check(a, b)
    assert r["sha256_equal"] and not r["passed"] and r["rows_equal"] == NROW - 1 and r["rows_total"] == NROW
    # (2) the hash is fooled, there are no rows at all: a table without rows is not L
    header = label_csv(rows=0)
    a.write_text(header)
    b.write_text(header)
    r = R.h2_check(a, b)
    assert not r["passed"] and r["rows_total"] == 0 and r["rows_equal"] == 0
    # (3) the hash is fooled, a column has another name: no exception, not passed, nothing counted as equal
    a.write_text(label_csv())
    b.write_text(label_csv().replace("fusion_class", "other_class", 1))
    r = R.h2_check(a, b)
    assert not r["passed"] and r["rows_equal"] == 0
    # (4) the hash is fooled, one id is another: not passed
    b.write_text(label_csv().replace("SKY000005", "SKY999999"))
    r = R.h2_check(a, b)
    assert not r["passed"] and r["rows_equal"] == 0  # another id set is not "equal in the rows that agree": the shape check stops the count
    # (4b) the same rows in another order are the same rows (both files are sorted by id before they are compared); the longer file does not set the row count
    lines = label_csv().splitlines()
    a.write_text("\n".join([lines[0], *reversed(lines[1:])]) + "\n")
    b.write_text(label_csv())
    r = R.h2_check(a, b)
    assert r["rows_equal"] == NROW == r["rows_total"] and r["passed"]
    a.write_text(label_csv(rows=NROW + 3))
    r = R.h2_check(a, b)
    assert not r["passed"] and r["rows_total"] == NROW
    monkeypatch.undo()
    # (5) the rows are identical as text but the bytes are not (CRLF): the stored file is not L's file, D is: not passed (the hash decides here)
    a.write_text(label_csv())
    b.write_bytes(label_csv().replace("\n", "\r\n").encode())
    monkeypatch.setattr(R, "L_SHA256", R.file_sha256(a))
    r = R.h2_check(a, b)
    assert r["rows_equal"] == NROW and not r["passed"] and not r["sha256_equal"] and r["stored_sha256"] != r["d_sha256"]
    # (6) D and the stored file are byte-equal but they are not L: the hash of the lock is what counts, not that the two agree
    monkeypatch.setattr(R, "L_SHA256", "0" * 64)
    b.write_text(label_csv())
    r = R.h2_check(a, b)
    assert r["d_sha256"] == r["stored_sha256"] and not r["sha256_equal"] and not r["passed"] and r["rows_equal"] == NROW


def test_check_changes_since_lock_anchors_every_pattern_at_both_ends_and_does_not_widen_the_result_folders():
    for path in (
        "other/v2/benchmark/lowlat_qso/c13_upper_limits/c13_run_arms.py",  # a prefix in front of an allowed path
        "v2/benchmark/lowlat_qso/c13_upper_limits/c13_run_arms.py.bak",  # a suffix behind it
        "v2/benchmark/lowlat_qso/results_2026-12-08_m2_label/our_label.csv",  # the stored label L is a results folder of another task: a change of it would be a change of the input
        "v2/Preprocess/results_x/a.py",
        "v2/benchmark/lowlat_qso/c13_upper_limits/other/results_2026-12-12/x.csv",
        "v2/benchmark/lowlat_qso/c10_forced_wise/other/results_2026-12-11/x.csv",
        "v2/WORK_REPORT_2026-12-11_x.md.bak",
        "v2/sub/WORK_REPORT_2026-12-11_x.md",
    ):
        with pytest.raises(R.RunStopped, match="may not"):
            R.check_changes_since_lock([path])


NET_DEV_HEADER = (
    "Inter-|   Receive                                                |  Transmit\n"
    " face |bytes    packets errs drop fifo frame compressed multicast|bytes    packets errs drop fifo colls carrier compressed\n"
)
COUNTERS = "  141363     181    0    0    0     0          0         0   141363     181    0    0    0     0       0          0"


def net_dev(names) -> str:
    """A ``/proc/net/dev`` text in the kernel's layout (the right-aligned name, a colon, the counters)."""
    return NET_DEV_HEADER + "".join(f"{n:>6}:{COUNTERS}\n" for n in names)


def test_the_parser_reads_the_names_of_a_proc_net_dev_text_sorted():
    assert R.parse_net_dev(net_dev(["lo"])) == ["lo"]
    assert R.parse_net_dev(net_dev(["lo", "ifb0", "ifb1", "eth0"])) == ["eth0", "ifb0", "ifb1", "lo"]  # the kernel lists them in the order of creation, and the tool returns them sorted
    assert R.network_interfaces(lambda: net_dev(["b", "a", "lo"])) == ["a", "b", "lo"]
    assert R.parse_net_dev(NET_DEV_HEADER) == []  # a namespace without any interface
    # the layout varies a little: no space after the colon, a tab, a blank last line, Windows line ends
    text = NET_DEV_HEADER + "  eth0:1234 5 6\n\tlo: 1 2 3\n\n"
    assert R.parse_net_dev(text) == ["eth0", "lo"]
    assert R.parse_net_dev(net_dev(["lo", "eth0"]).replace("\n", "\r\n")) == ["eth0", "lo"]


def test_only_the_exact_name_lo_passes_and_the_other_names_are_listed_in_the_refusal():
    assert R.require_isolated_network(lambda: net_dev(["lo"])) == ["lo"]
    assert R.require_isolated_network(lambda: NET_DEV_HEADER) == []
    for names in (["lo", "lo1"], ["local"], ["lo0"], ["lo", "lo.1"], ["eth0"], ["lo", "eth0"], ["docker0", "lo", "wlan0"]):
        with pytest.raises(R.RunStopped, match="unshare -n") as err:
            R.require_isolated_network(lambda names=names: net_dev(names))
        assert f"network interfaces {sorted(n for n in names if n != 'lo')} exist" in str(err.value)  # the refusal lists every interface that is not the loop-back, and only those
    with pytest.raises(R.RunStopped, match="unshare -n"):  # a line without a name is not the loop-back
        R.require_isolated_network(lambda: NET_DEV_HEADER + ":" + COUNTERS + "\n")


@pytest.mark.parametrize("text", [
    "",
    "Inter-|   Receive |  Transmit\n",
    "Receive and Transmit without the first line\n face |bytes\n    lo:" + COUNTERS + "\n",
    "Inter-|   Receive |  Transmit\nbytes packets\n    lo:" + COUNTERS + "\n",
    NET_DEV_HEADER + "    lo " + COUNTERS + "\n",
    NET_DEV_HEADER + "    lo:" + COUNTERS + "\nsomething that is not a counter line\n",
])
def test_a_text_that_is_not_the_layout_of_proc_net_dev_is_not_read_as_no_interface(text):
    with pytest.raises(R.RunStopped, match="cannot be checked"):
        R.parse_net_dev(text)
    with pytest.raises(R.RunStopped, match="cannot be checked"):
        R.require_isolated_network(lambda: text)


def test_an_unreadable_proc_net_dev_stops_the_run():
    for exc in (FileNotFoundError("gone"), PermissionError("no"), UnicodeDecodeError("utf-8", b"\xff", 0, 1, "bad")):
        def broken(exc=exc):
            raise exc

        with pytest.raises(R.RunStopped, match="cannot be checked"):
            R.require_isolated_network(broken)


def test_the_default_reader_opens_the_file_of_this_process_and_follows_it(tmp_path, monkeypatch):
    assert R.PROC_NET_DEV == "/proc/self/net/dev"  # not /sys/class/net: sysfs shows the namespace of its mount, which `unshare -n` does not change
    fake = tmp_path / "dev"
    fake.write_text(net_dev(["lo", "eth9"]))
    monkeypatch.setattr(R, "PROC_NET_DEV", str(fake))
    assert R.network_interfaces() == ["eth9", "lo"]
    with pytest.raises(R.RunStopped, match="eth9"):
        R.require_isolated_network()
    monkeypatch.setattr(R, "PROC_NET_DEV", str(tmp_path / "missing"))
    with pytest.raises(R.RunStopped, match="cannot be checked"):
        R.require_isolated_network()


# 2.69.0: `unshare -n` needs CAP_SYS_ADMIN, which a CI runner user does not have (the GitHub runner is not root).  `unshare -rn` first creates a user namespace (the user is root inside it) and then the
# network namespace, which an ordinary user may do where the kernel allows unprivileged user namespaces.  Both give the child the same thing, a network namespace that has only the loop-back
# interface, so the test below asserts the same answer with either.  The order is the strict one first: as root `-n` works and `-rn` is never tried.
UNSHARE_NET_PREFIXES = (["unshare", "-n"], ["unshare", "-rn"])


def unshare_net_prefix() -> tuple[list[str] | None, str]:
    """(the first of ``unshare -n`` and ``unshare -rn`` that can start a child here, "") or (None, why neither can)."""
    reasons = []
    for prefix in UNSHARE_NET_PREFIXES:
        name = " ".join(prefix)
        try:
            r = subprocess.run([*prefix, "true"], capture_output=True, text=True, timeout=30)
        except (OSError, subprocess.TimeoutExpired) as exc:
            reasons.append(f"`{name} true` could not be started: {exc}")
            continue
        if r.returncode == 0:
            return list(prefix), ""
        reasons.append(f"`{name} true` exited {r.returncode}: {r.stderr.strip()[:100]}")
    return None, "; ".join(reasons)


def unshare_unavailable() -> str | None:
    """None when a child can be started in a new network namespace here (``unshare -n``, else ``unshare -rn``), else the reason (the tests that need it skip and say why)."""
    prefix, why = unshare_net_prefix()
    return None if prefix else why


def test_the_real_read_path_sees_only_the_loop_back_inside_unshare_n():
    """The path the run takes, not a fake: a child process in a fresh network namespace calls the real ``require_isolated_network``.  (A first version read ``/sys/class/net`` and refused every real
    run, because sysfs lists the interfaces of the namespace it was mounted in: this test is what that version lacked.)  The kernel's own answer (``socket.if_nameindex``, in the test, not in the tool) is
    recorded next to it, so that "the child was not isolated" and "the tool read the wrong file" fail with different outputs."""
    prefix, why = unshare_net_prefix()
    if prefix is None:
        pytest.skip(why)
    code = ("import json, socket, sys\n"
            "sys.path[:0] = sys.argv[1:4]\n"
            "import c13_run_arms as R\n"
            "print(json.dumps({'kernel': sorted(n for _, n in socket.if_nameindex()), 'tool': R.require_isolated_network()}))\n")
    r = subprocess.run([*prefix, sys.executable, "-B", "-c", code, str(C13), str(V2 / "benchmark" / "lowlat_qso"), str(V2 / "benchmark")], capture_output=True, text=True, timeout=180)
    assert r.returncode == 0, r.stderr[-600:]
    assert json.loads(r.stdout.strip().splitlines()[-1]) == {"kernel": ["lo"], "tool": ["lo"]}


def _fake_unshare_run(monkeypatch, outcomes: dict[str, object]):
    """Replace ``subprocess.run`` for the ``unshare`` probes only: ``outcomes`` maps "unshare -n" / "unshare -rn" to a return code or an exception to raise; the calls are returned in order."""
    calls: list[str] = []

    def fake(cmd, *a, **kw):
        name = " ".join(cmd[:-1])  # the probe is [*prefix, "true"]
        calls.append(name)
        out = outcomes[name]
        if isinstance(out, BaseException):
            raise out
        return subprocess.CompletedProcess(cmd, out, "", "Operation not permitted" if out else "")

    monkeypatch.setattr(subprocess, "run", fake)
    return calls


def test_unshare_n_is_used_when_it_works_and_unshare_rn_is_not_tried(monkeypatch):
    calls = _fake_unshare_run(monkeypatch, {"unshare -n": 0, "unshare -rn": 0})
    assert unshare_net_prefix() == (["unshare", "-n"], "")
    assert calls == ["unshare -n"]
    assert unshare_unavailable() is None


def test_unshare_rn_is_tried_when_unshare_n_is_refused_as_on_a_runner_without_root(monkeypatch):
    calls = _fake_unshare_run(monkeypatch, {"unshare -n": 1, "unshare -rn": 0})
    assert unshare_net_prefix() == (["unshare", "-rn"], "")
    assert calls == ["unshare -n", "unshare -rn"]
    assert unshare_unavailable() is None  # the test is not skipped: that is the point of the fallback


def test_unshare_rn_is_tried_when_unshare_n_cannot_be_started_at_all(monkeypatch):
    _fake_unshare_run(monkeypatch, {"unshare -n": OSError("no such file"), "unshare -rn": 0})
    assert unshare_net_prefix() == (["unshare", "-rn"], "")


def test_the_skip_reason_names_both_attempts_when_neither_unshare_works(monkeypatch):
    calls = _fake_unshare_run(monkeypatch, {"unshare -n": 1, "unshare -rn": 1})
    prefix, why = unshare_net_prefix()
    assert prefix is None and calls == ["unshare -n", "unshare -rn"]
    assert "`unshare -n true` exited 1" in why and "`unshare -rn true` exited 1" in why
    assert unshare_unavailable() == why


def test_a_timeout_of_the_probe_is_a_reason_not_a_crash(monkeypatch):
    _fake_unshare_run(monkeypatch, {"unshare -n": subprocess.TimeoutExpired(["unshare"], 30), "unshare -rn": 1})
    prefix, why = unshare_net_prefix()
    assert prefix is None and "`unshare -n true` could not be started" in why and "`unshare -rn true` exited 1" in why


def test_the_two_prefixes_are_the_strict_one_first_and_both_make_a_new_network_namespace():
    assert UNSHARE_NET_PREFIXES == (["unshare", "-n"], ["unshare", "-rn"])


def test_the_read_path_test_starts_its_child_with_the_prefix_that_worked(monkeypatch):
    """Without this the fallback is only half there: the probe could pick ``unshare -rn`` and the test still start its child with a hard-coded ``unshare -n``, which a runner user is refused."""
    issued = []

    def fake(cmd, *a, **kw):
        issued.append(list(cmd))
        return subprocess.CompletedProcess(cmd, 0, json.dumps({"kernel": ["lo"], "tool": ["lo"]}) + "\n", "")

    monkeypatch.setattr(sys.modules[__name__], "unshare_net_prefix", lambda: (["unshare", "-rn"], ""))
    monkeypatch.setattr(subprocess, "run", fake)
    test_the_real_read_path_sees_only_the_loop_back_inside_unshare_n()
    assert len(issued) == 1 and issued[0][:5] == ["unshare", "-rn", sys.executable, "-B", "-c"], issued


def test_the_real_read_path_refuses_where_this_process_has_other_interfaces():
    names = R.network_interfaces()  # the real file of this process
    assert names == sorted(names) and all(isinstance(n, str) for n in names)
    extra = [n for n in names if n != "lo"]
    if not extra:
        pytest.skip(f"this process is already in a namespace with only the loop-back ({names})")
    with pytest.raises(R.RunStopped, match="unshare -n") as err:
        R.require_isolated_network()
    for n in extra:
        assert n in str(err.value)


def test_a_failing_hash_object_stops_the_run_and_names_the_file(monkeypatch):
    monkeypatch.setattr(R.subprocess, "run", lambda cmd, **kw: subprocess.CompletedProcess(cmd, 128, stdout="", stderr="fatal: could not open"))
    with pytest.raises(R.RunStopped, match="hash-object .*could not open"):
        R.check_pinned_blobs()


def test_out_is_resolved_before_it_is_compared_with_the_repository(tmp_path):
    with pytest.raises(R.RunStopped, match="inside v2/"):
        R.ensure_out_outside_repo(V2.parent / "elsewhere" / ".." / "v2" / "scratch_c13")  # looks outside, is inside
    with pytest.raises(R.RunStopped, match="inside v2/"):
        R.ensure_out_outside_repo(V2 / "benchmark" / "lowlat_qso" / "deep" / "er")  # any depth
    with pytest.raises(R.RunStopped, match="inside v2/"):
        R.ensure_out_outside_repo(V2)  # v2 itself
    link = tmp_path / "link"
    link.symlink_to(V2)
    with pytest.raises(R.RunStopped, match="inside v2/"):
        R.ensure_out_outside_repo(link / "scratch_c13")  # a link into v2/
    R.ensure_out_outside_repo(tmp_path / "ok" / "deeper")



def test_the_blob_check_accepts_the_lock_blobs_and_names_a_file_that_differs():
    ok = R.check_pinned_blobs(lambda rel: R.PINNED_BLOBS[rel] + "0" * 32)
    assert set(ok) == set(R.PINNED_BLOBS)
    bad_path = "v2/Preprocess/wise_fill.py"
    with pytest.raises(R.RunStopped, match="wise_fill.py") as e:
        R.check_pinned_blobs(lambda rel: ("f" * 40) if rel == bad_path else R.PINNED_BLOBS[rel] + "0" * 32)
    assert "not the one of the lock" in str(e.value)
    assert len(R.PINNED_BLOBS) == 17


def test_the_working_tree_files_of_the_lock_are_the_pinned_ones_now():
    """A tripwire for this branch: nobody has touched a pinned file since the lock (the run itself checks again)."""
    r = subprocess.run(["git", "-C", str(REPO), "hash-object", "v2/benchmark/lowlat_qso/make_our_label.py"], capture_output=True, text=True)
    if r.returncode:
        pytest.skip("git not available")
    assert r.stdout.strip().startswith(R.PINNED_BLOBS["v2/benchmark/lowlat_qso/make_our_label.py"])


ALLOWED = [
    "v2/benchmark/lowlat_qso/c13_upper_limits/c13_run_arms.py", "v2/benchmark/lowlat_qso/c13_upper_limits/c13_score_arms.py", "v2/benchmark/lowlat_qso/c13_upper_limits/PREREG_C13_LOCK_ADDENDUM_1_2026-12-11.md",
    "v2/benchmark/lowlat_qso/c13_upper_limits/results_2026-12-12/report.txt", "v2/benchmark/lowlat_qso/c13_upper_limits/results_2026-12-12/arms/arm_D/our_label.csv", "v2/WORK_REPORT_2026-12-11_c13_upper_limit_tools.md",
    "v2/WORK_REPORT_2026-12-10_c10_wise_fill.md", "v2/benchmark/lowlat_qso/c10_forced_wise/results_2026-12-11_c10_arms/report.txt", "v2/benchmark/lowlat_qso/c10_forced_wise/PREREG_C10_LOCK_ADDENDUM_3.md",
]
REFUSED = [
    "v2/Preprocess/04_build_evidence.py", "v2/Preprocess/wise_fill.py", "v2/Preprocess/subclass.py", "v2/benchmark/lowlat_qso/make_our_label.py", "pyproject.toml", "v2/benchmark/run_info.py",
    "v2/benchmark/lowlat_qso/c13_upper_limits/PREREG_C13_LOCK_2026-12-11.md",  # the lock itself: a changed lock is a new lock
    "v2/benchmark/lowlat_qso/c13_upper_limits/c13_count_upper_limits.py", "v2/benchmark/lowlat_qso/c13_upper_limits/c13_make_upper_limit_table.py", "v2/benchmark/lowlat_qso/c13_upper_limits/other_tool.py",
    "v2/benchmark/lowlat_qso/c13_upper_limits/counts_before_values/u_counts.csv", "v2/benchmark/lowlat_qso/c10_forced_wise/c10_score_arms.py", "v2/benchmark/lowlat_qso/our_side_experiments.py",
    "v2/VERSION", "v2/CHANGELOG.md", ".github/workflows/x.yml",
]


def test_the_diff_against_the_lock_may_list_only_value_stage_tools_documents_and_result_folders():
    assert R.check_changes_since_lock([]) == []
    assert R.check_changes_since_lock(ALLOWED) == ALLOWED
    for path in REFUSED:
        with pytest.raises(R.RunStopped, match="may not"):
            R.check_changes_since_lock([ALLOWED[0], path])


def test_the_diff_uses_the_pathspec_of_the_lock_and_returns_a_sorted_list(monkeypatch):
    seen = {}

    def fake_run(cmd, **kw):
        seen["cmd"] = cmd
        return subprocess.CompletedProcess(cmd, 0, stdout="v2/b.py\nv2/a.py\n\n", stderr="")

    monkeypatch.setattr(R.subprocess, "run", fake_run)
    assert R.changes_since_lock("abc") == ["v2/a.py", "v2/b.py"]
    cmd = seen["cmd"]
    assert cmd[cmd.index("diff"):] == ["diff", "--name-only", "abc", "HEAD", "--", "v2", "pyproject.toml", ":!v2/Preprocess/tests"]
    assert R.changes_since_lock("abc", git_diff=lambda c: ["x", "", "a"]) == ["a", "x"]


def test_a_failing_git_diff_stops_the_run(monkeypatch):
    monkeypatch.setattr(R.subprocess, "run", lambda cmd, **kw: subprocess.CompletedProcess(cmd, 128, stdout="", stderr="fatal: bad revision"))
    with pytest.raises(R.RunStopped, match="bad revision"):
        R.changes_since_lock("abc")


def test_out_inside_the_repository_is_refused(tmp_path):
    with pytest.raises(R.RunStopped, match="inside v2/"):
        R.ensure_out_outside_repo(V2 / "benchmark" / "scratch_c13")
    R.ensure_out_outside_repo(tmp_path / "ok")


def test_child_env_drops_every_v2_variable_and_keeps_the_rest():
    env, dropped = R.child_env({"PATH": "/bin", "V2_A": "1", "V2_B": "2", "V2": "x", "XV2_C": "3"})
    assert env == {"PATH": "/bin", "V2": "x", "XV2_C": "3"} and dropped == ["V2_A", "V2_B"]


def test_the_run_records_what_each_arm_read_keeps_the_logs_and_saves_the_table_record_before_the_first_arm(tmp_path, stored):
    fake, tables, _ = setup(tmp_path)
    seen = {}

    def runner(cmd, env):
        if not seen:  # the first child: what is on disk at this moment
            seen["disk"] = json.loads((tmp_path / "out" / "c13_arms_run.json").read_text())
        return fake(cmd, env)

    s = R.run_arms(tmp_path / "t.csv", tmp_path / "m.csv", tables.root, tmp_path / "out", "c" * 40, stored_label=stored, runner=runner, clock=ticker(), expected=tables.expected,
                   expected_rows_sha256=tables.rows_sha, build_variant=tables.build)
    assert seen["disk"]["tables"]["upper_limit_rows_sha256"] == tables.rows_sha and seen["disk"]["status"] == "running"  # the table record is on disk before D starts
    assert s["tables"]["rows_written"] == 1  # what the table tool reported
    assert s["arms"]["D"]["catalog_root"] == str(tables.root) and s["arms"]["U"]["catalog_root"] == str(tmp_path / "out" / "variant" / "catalog_features")
    for name in ("D", "U"):
        assert (tmp_path / "out" / "logs" / f"make_our_label_{name}.log").read_text() == "stdout of the child\n\n--- stderr ---\nstderr of the child\n"  # both streams are kept
    for call in fake.calls:
        cmd = call["cmd"]
        assert cmd[cmd.index("--truth") + 1] == str(tmp_path / "t.csv") and cmd[cmd.index("--manifest") + 1] == str(tmp_path / "m.csv")  # not swapped


# ---- main: what it refuses before the first run, what it records -----------------------------------------------------------------------------------------------------------------------
@pytest.fixture
def mainenv(tmp_path, monkeypatch):
    monkeypatch.setattr(R.M, "require_lock", lambda c: R.LOCK_COMMIT)
    monkeypatch.setattr(R, "network_interfaces", lambda read=None: ["lo"])
    monkeypatch.setattr(R, "check_pinned_blobs", lambda blob_of=None: {"v2/x": "abc"})
    monkeypatch.setattr(R, "changes_since_lock", lambda lock, git_diff=None: ["v2/benchmark/lowlat_qso/c13_upper_limits/c13_run_arms.py"])
    for n in ("truth.csv", "manifest.csv"):
        (tmp_path / n).write_text("benchmark_id\nSKY000001\n")
    (tmp_path / "root").mkdir()
    return tmp_path


def args(tmp_path, commit=None):
    return ["--truth", str(tmp_path / "truth.csv"), "--manifest", str(tmp_path / "manifest.csv"), "--catalog-root", str(tmp_path / "root"), "--prereg-commit", commit or R.LOCK_COMMIT,
            "--stored-label", str(tmp_path / "L.csv"), "--out", str(tmp_path / "out")]


def test_main_refuses_a_lock_commit_that_is_not_the_one_the_evaluation_session_fixed(mainenv, monkeypatch):
    monkeypatch.setattr(R.M, "require_lock", lambda c: "1" * 40)
    called = []
    monkeypatch.setattr(R, "run_arms", lambda *a, **k: called.append(1))
    with pytest.raises(R.RunStopped, match="fixed"):
        R.main(args(mainenv))
    assert called == [] and not (mainenv / "out").exists()


def test_main_refuses_to_start_with_a_network_interface_and_runs_nothing(mainenv, monkeypatch):
    monkeypatch.setattr(R, "network_interfaces", lambda read=None: ["eth0", "lo"])
    called = []
    monkeypatch.setattr(R, "run_arms", lambda *a, **k: called.append(1))
    with pytest.raises(R.RunStopped, match="unshare -n"):
        R.main(args(mainenv))
    assert called == [] and not (mainenv / "out").exists()


def test_main_stops_on_a_file_that_may_not_differ_from_the_lock_and_on_a_pinned_blob(mainenv, monkeypatch):
    monkeypatch.setattr(R, "changes_since_lock", lambda lock, git_diff=None: ["v2/Preprocess/wise_fill.py"])
    called = []
    monkeypatch.setattr(R, "run_arms", lambda *a, **k: called.append(1))
    with pytest.raises(R.RunStopped, match="may not"):
        R.main(args(mainenv))

    def bad(blob_of=None):
        raise R.RunStopped("a pinned file is not the one of the lock")

    monkeypatch.setattr(R, "changes_since_lock", lambda lock, git_diff=None: [])
    monkeypatch.setattr(R, "check_pinned_blobs", bad)
    with pytest.raises(R.RunStopped, match="pinned"):
        R.main(args(mainenv))
    assert called == []


def test_main_writes_the_run_record_with_the_facts_the_lock_asks_for(mainenv, monkeypatch):
    summary = dict(status="complete", h2=dict(passed=True), tables=dict(source_sha256={"a": "1"}, variant_sha256={"a": "2"}), arms={"D": dict(label_sha256="d" * 64, wall_s=1.0, v2_vars_dropped=[]), "U": dict(label_sha256="u" * 64, wall_s=2.0, v2_vars_dropped=[])})
    monkeypatch.setattr(R, "run_arms", lambda *a, **k: summary)
    monkeypatch.setattr(R, "file_sha256", lambda p: "f" * 64)
    assert R.main(args(mainenv)) == 0
    info = json.loads((mainenv / "out" / "run_info.json").read_text())
    ex = info["extra"]
    assert info["status"] == "ok" and ex["prereg_commit"] == R.LOCK_COMMIT and ex["network_interfaces"] == ["lo"] and ex["files_differing_from_lock"] == ["v2/benchmark/lowlat_qso/c13_upper_limits/c13_run_arms.py"]
    assert ex["label_sha256"] == {"D": "d" * 64, "U": "u" * 64} and ex["pinned_blobs"] == {"v2/x": "abc"} and ex["h2"] == {"passed": True} and ex["tables"]["variant_sha256"] == {"a": "2"}
    assert ex["status"] == "complete" and ex["v2_vars_dropped"] == {"D": [], "U": []}


def test_main_returns_non_zero_and_records_a_failed_run_when_h2_stopped_it(mainenv, monkeypatch):
    summary = dict(status="stopped_h2", h2=dict(passed=False), tables=None, arms={"D": dict(label_sha256="d" * 64, wall_s=1.0, v2_vars_dropped=[])})
    monkeypatch.setattr(R, "run_arms", lambda *a, **k: summary)
    monkeypatch.setattr(R, "file_sha256", lambda p: "f" * 64)
    assert R.main(args(mainenv)) == 3
    assert json.loads((mainenv / "out" / "run_info.json").read_text())["status"] == "failed"


@pytest.mark.parametrize("returned", ["1" * 40, "047ab75" + "0" * 33, "047ab7519bcb"])
def test_main_refuses_every_commit_but_the_fixed_one_whatever_its_first_characters(mainenv, monkeypatch, returned):
    monkeypatch.setattr(R.M, "require_lock", lambda c: returned)
    monkeypatch.setattr(R, "run_arms", lambda *a, **k: pytest.fail("no run may start"))
    with pytest.raises(R.RunStopped, match="fixed"):
        R.main(args(mainenv))


def test_main_refuses_an_out_folder_inside_v2_before_anything_else_happens(mainenv, monkeypatch):
    monkeypatch.setattr(R.M, "require_lock", lambda c: pytest.fail("the lock is not even looked at"))
    a = args(mainenv)
    a[a.index("--out") + 1] = str(V2 / "benchmark" / "scratch_c13_out")
    with pytest.raises(R.RunStopped, match="inside v2/"):
        R.main(a)
    assert not (V2 / "benchmark" / "scratch_c13_out").exists()


def test_main_compares_the_working_tree_with_the_lock_commit_and_hands_the_stored_label_to_the_run(mainenv, monkeypatch):
    seen = {}

    def diff(lock, git_diff=None):
        seen["lock"] = lock
        return []

    monkeypatch.setattr(R, "changes_since_lock", diff)
    monkeypatch.setattr(R, "run_arms", lambda *a, **k: seen.update(call=a) or dict(status="complete", h2=dict(passed=True), tables={}, arms={}))
    monkeypatch.setattr(R, "file_sha256", lambda p: "f" * 64)
    R.main(args(mainenv))
    assert seen["lock"] == R.LOCK_COMMIT  # the diff is taken against the lock, not against HEAD
    truth, manifest, root, out, lock, stored_label = seen["call"]
    assert (truth, manifest, root, out, lock, stored_label) == (mainenv / "truth.csv", mainenv / "manifest.csv", mainenv / "root", mainenv / "out", R.LOCK_COMMIT, mainenv / "L.csv")
    info = json.loads((mainenv / "out" / "run_info.json").read_text())
    assert info["extra"]["make_our_label_sha256"] == "f" * 64
    listed = json.dumps(info["inputs"])
    assert all(name in listed for name in ("truth.csv", "manifest.csv", "root", "L.csv"))  # the stored label is one of the recorded inputs


# ---- unmodified make_our_label.py, no network path ---------------------------------------------------------------------------------------------------------------------------
def test_make_our_label_is_unmodified_against_the_lock_commit():
    """M2-locked tool: no difference between the working file and the file of the last commit that touched it (nothing touched it after the M2 label)."""
    log = subprocess.run(["git", "-C", str(REPO), "log", "--format=%H", "--", "v2/benchmark/lowlat_qso/make_our_label.py"], capture_output=True, text=True)
    if log.returncode or not log.stdout.strip():
        pytest.skip("git history not available")
    status = subprocess.run(["git", "-C", str(REPO), "status", "--porcelain", "--", "v2/benchmark/lowlat_qso/make_our_label.py"], capture_output=True, text=True).stdout
    assert status.strip() == ""
    last = log.stdout.split()[0]
    blob_head = subprocess.run(["git", "-C", str(REPO), "rev-parse", f"{last}:v2/benchmark/lowlat_qso/make_our_label.py"], capture_output=True, text=True).stdout.strip()
    blob_work = subprocess.run(["git", "-C", str(REPO), "hash-object", "v2/benchmark/lowlat_qso/make_our_label.py"], capture_output=True, text=True).stdout.strip()
    assert blob_head == blob_work


NETWORK_MODULES = {"requests", "urllib", "urllib3", "http", "httpx", "aiohttp", "socket", "ftplib", "smtplib", "telnetlib", "xmlrpc", "astroquery", "pyvo", "websocket", "websockets", "grpc"}


@pytest.mark.parametrize("path", [RUN_ARMS_FILE, SCORE_FILE])
def test_neither_c13_value_tool_imports_a_network_library(path):
    tree = ast.parse(path.read_text())
    mods = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            mods |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            mods.add(node.module.split(".")[0])
    assert not (mods & NETWORK_MODULES), mods & NETWORK_MODULES


def test_the_only_processes_the_runner_starts_are_git_and_make_our_label():
    tree = ast.parse(RUN_ARMS_FILE.read_text())
    calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in ("run", "Popen", "call", "check_call", "check_output", "system")]
    assert {ast.unparse(c.func) for c in calls} == {"subprocess.run"} and len(calls) == 3  # git hash-object, git diff, the child runner


def test_the_runner_does_not_import_the_c10_tools():
    """The C10 files are not in the C13 lock's blob table: an import would be a dependency the lock does not pin."""
    tree = ast.parse(RUN_ARMS_FILE.read_text())
    mods = {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names} | {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module}
    assert not [m for m in mods if m.startswith("c10_")], mods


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
    (out / "seen.json").write_text(json.dumps({"v2": sorted(k for k in os.environ if k.startswith("V2_")), "refused": refused, "root": sys.argv[sys.argv.index("--catalog-root") + 1]}))
    sys.stdout.write("child stdout\n")
    sys.stderr.write("child stderr\n")
    sys.exit(int(os.environ.get("STAND_IN_EXIT", "0")))
''')


def guarded_runner(tmp_path, script):
    """The real ``subprocess_runner`` with the stand-in script instead of make_our_label.py and the socket guard of ``GUARD_SITECUSTOMIZE`` on the child's ``PYTHONPATH``: a test that starts a
    child process must start it under the guard (the stand-in itself tries one connection to a documentation address, which the guard refuses)."""
    guard = tmp_path / "guard"
    guard.mkdir(exist_ok=True)
    (guard / "sitecustomize.py").write_text(GUARD_SITECUSTOMIZE)

    def runner(cmd, env):
        return R.subprocess_runner([cmd[0], str(script), *cmd[3:]], {**env, "PYTHONPATH": str(guard)})

    return runner


def test_the_real_child_runner_passes_the_environment_without_v2_variables_and_a_child_cannot_open_a_connection(tmp_path, monkeypatch):
    script = tmp_path / "stand_in.py"
    script.write_text(STAND_IN)
    env, _ = R.child_env({"PATH": os.environ.get("PATH", ""), "PYTHONPATH": str(tmp_path / "guard"), "V2_WISE_FROM_LS": "1"})
    (tmp_path / "guard").mkdir()
    (tmp_path / "guard" / "sitecustomize.py").write_text(GUARD_SITECUSTOMIZE)  # the guard on the child's path
    rc, so, se = R.subprocess_runner([sys.executable, str(script), "--catalog-root", "ROOT", "--out", str(tmp_path / "arm")], env)
    seen = json.loads((tmp_path / "arm" / "seen.json").read_text())
    assert rc == 0 and so == "child stdout\n" and se == "child stderr\n"
    assert seen["v2"] == [] and seen["refused"] is True and seen["root"] == "ROOT"


def test_the_real_child_runner_returns_a_non_zero_exit_code_and_run_arms_stops_on_it(tmp_path, stored, monkeypatch):
    script = tmp_path / "stand_in.py"
    script.write_text(STAND_IN)
    monkeypatch.setenv("STAND_IN_EXIT", "4")
    fake, tables, _ = setup(tmp_path)
    with pytest.raises(R.RunStopped, match="exited with 4"):
        go(tmp_path, stored, guarded_runner(tmp_path, script), tables)
    seen = json.loads((tmp_path / "out" / "arm_D" / "seen.json").read_text())  # the first arm started, nothing after it
    assert seen["refused"] is True and seen["root"] == str(tables.root)  # its one attempted connection was refused by the guard, not by a network
    assert not (tmp_path / "out" / "arm_U").exists()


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
    assert len(users) == 2
