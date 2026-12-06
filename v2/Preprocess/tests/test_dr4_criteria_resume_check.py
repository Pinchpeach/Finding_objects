"""The check between the restore and the collector of a D4 resume with ``resume_skip`` (PREREG_DR4_CRITERIA_2026-12-06 ADDENDUM 5c; evaluation-session request 16:53Z).

``check_resume_skip.py`` and the workflow step that runs it.  The job must stop BEFORE the first request to the archive when the restore did not do what the skip asked (the review session cannot cancel a run).  Synthetic tarballs only; nothing is asked from any archive."""

from __future__ import annotations

import gzip
import hashlib
import importlib.util
import io
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest
import yaml

V2 = Path(__file__).resolve().parents[2]
G4 = V2 / "benchmark" / "gaia_dr4"
WF = V2.parent / ".github" / "workflows" / "v2_gaia_dr4_criteria.yml"


def _load(name: str, file: str):
    spec = importlib.util.spec_from_file_location(name, G4 / file)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


C = _load("check_resume_skip", "check_resume_skip.py")
R = sys.modules["restore_d4_slabs"]  # the check imports the restore tool next to it; the same module object is used here

EMPTY = gzip.compress(b"source_id\n")  # the header-only answer of main slab 36 (no data line)


def _members(bad_gzip: tuple[str, ...] = ()) -> dict[str, bytes]:
    """72 slab files as in run 47648955661 (8 pilot + 64 main), a state file, and entries the restore must ignore."""
    m = {f"./slabs/pilot_s{k:02d}.csv.gz": gzip.compress(f"source_id\n{k}\n".encode()) for k in range(0, 64, 8)}
    m.update({f"./slabs/main_s{k:02d}.csv.gz": gzip.compress(f"source_id\n{k}\n".encode()) for k in range(64)})
    m["./slabs/main_s36.csv.gz"] = EMPTY
    for name in bad_gzip:
        m[f"./slabs/{name}"] = gzip.compress(b"source_id\n1\n")[:-6]  # a run cut while the file was written
    m["./collection_state.json"] = b"{}"
    m["./slabs/notes.txt"] = b"not a slab"
    m["./slabs/nested/main_s01.csv.gz"] = EMPTY  # not a plain slabs/<name>
    return m


def _tar(path: Path, members: dict[str, bytes]) -> Path:
    with tarfile.open(path, "w:gz") as tar:
        for name, data in members.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
        link = tarfile.TarInfo("./slabs/main_s02.link.csv.gz")
        link.type, link.linkname = tarfile.SYMTYPE, "../../etc/passwd"
        tar.addfile(link)
    return path


class Restored:
    """A restore of a synthetic stored run, done the way the workflow does it, with the paths of the check."""

    def __init__(self, tmp: Path, skip=("main_s36.csv.gz",), members=None, with_sums=True):
        self.tb = _tar(tmp / "d4.tar.gz", members or _members())
        self.sums = tmp / "SHA256SUMS"
        self.sums.write_text(f"{hashlib.sha256(self.tb.read_bytes()).hexdigest()}  {self.tb.name}\n")
        self.out = tmp / "d4"
        self.skip = list(skip)
        args = ["--tarball", str(self.tb), "--slabs-dir", str(self.slabs), "--list", str(self.list), "--prev-state", str(self.out / "resume_prev_state.json"), "--skipped-dir", str(self.skipped)]
        args += ["--sums", str(self.sums)] if with_sums else []
        assert R.main(args + [a for n in self.skip for a in ("--skip", n)]) == 0

    slabs = property(lambda s: s.out / "slabs")
    list = property(lambda s: s.out / "resume_inputs.sha256")
    skipped = property(lambda s: s.out / "skipped_inputs")

    def argv(self, skip=None, sums=True):
        a = ["--tarball", str(self.tb), "--slabs-dir", str(self.slabs), "--list", str(self.list), "--skipped-dir", str(self.skipped)]
        a += ["--sums", str(self.sums)] if sums else []
        return a + [x for n in (self.skip if skip is None else skip) for x in ("--skip", n)]


def test_the_normal_third_run_passes_with_71_taken_1_skipped_0_dropped_of_72(tmp_path, capsys):
    r = Restored(tmp_path)
    assert C.main(r.argv()) == 0
    out = capsys.readouterr().out
    assert "slab files 72 = taken 71 + skipped 1 + dropped 0" in out and "main_s36.csv.gz" in out and "all five checks passed" in out
    assert not (r.slabs / "main_s36.csv.gz").exists() and (r.skipped / "main_s36.csv.gz").read_bytes() == EMPTY  # the original empty answer is kept byte for byte


def test_an_incomplete_gzip_that_the_restore_dropped_counts_as_dropped_and_still_adds_up(tmp_path, capsys):
    r = Restored(tmp_path, members=_members(bad_gzip=("main_s10.csv.gz",)))
    assert C.main(r.argv()) == 0
    assert "slab files 72 = taken 70 + skipped 1 + dropped 1" in capsys.readouterr().out  # the collector asks that slab again, as before


def test_the_check_and_the_restore_agree_on_which_tar_members_are_slab_files(tmp_path):
    """Links, other names and nested paths are slab files for neither; if the two rules ever drift apart this fails."""
    r = Restored(tmp_path, members=_members(bad_gzip=("main_s10.csv.gz",)))
    head, taken, skipped, dropped = C.parse_list(r.list)
    assert set(C.slab_members(r.tb)) == set(taken) | set(skipped) | set(dropped) and len(C.slab_members(r.tb)) == 72


def _tamper_sums(r):
    r.sums.write_text(f"{'0' * 64}  {r.tb.name}\n")


def _unlisted_sums(r):
    r.sums.write_text(f"{hashlib.sha256(b'x').hexdigest()}  other.tar.gz\n")


def _drop_skipped_line(r):
    r.list.write_text("".join(l for l in r.list.read_text().splitlines(True) if not l.startswith("# skipped ")))


def _extra_skipped_line(r):
    r.list.write_text(r.list.read_text() + f"# skipped main_s40.csv.gz {'0' * 64} (not taken over: asked again)\n")


def _wrong_skipped_hash(r):
    r.list.write_text(r.list.read_text().replace("# skipped main_s36.csv.gz ", f"# skipped main_s36.csv.gz {'f' * 64} X ", 1))


def _skipped_file_left_in_slabs(r):
    (r.slabs / "main_s36.csv.gz").write_bytes(EMPTY)


def _taken_file_missing(r):
    (r.slabs / "main_s10.csv.gz").unlink()


def _taken_file_altered(r):
    (r.slabs / "main_s10.csv.gz").write_bytes(gzip.compress(b"source_id\n999\n"))


def _extra_file_in_slabs(r):
    (r.slabs / "main_s11.csv.gz.part").write_bytes(b"x")


def _count_does_not_add_up(r):
    (r.slabs / "main_s10.csv.gz").unlink()  # keeps the folder equal to the list ...
    r.list.write_text("".join(l for l in r.list.read_text().splitlines(True) if not l.endswith("  main_s10.csv.gz\n")))  # ... but one slab file of the tarball is now nowhere


def _skipped_not_kept(r):
    (r.skipped / "main_s36.csv.gz").unlink()


def _skipped_changed(r):
    (r.skipped / "main_s36.csv.gz").write_bytes(b"changed")


def _stray_file_in_skipped_dir(r):
    (r.skipped / "other.csv.gz").write_bytes(EMPTY)


@pytest.mark.parametrize("tamper,needle", [
    (_tamper_sums, "tarball: d4.tar.gz differs"),
    (_unlisted_sums, "is not listed"),
    (_drop_skipped_line, "has no '# skipped' line"),
    (_extra_skipped_line, "not asked to be skipped"),
    (_wrong_skipped_hash, "differs from the tarball member"),
    (_skipped_file_left_in_slabs, "is in the slab folder"),
    (_taken_file_missing, "the slab folder holds 70 files"),
    (_taken_file_altered, "differs from the list or from the tarball member"),
    (_extra_file_in_slabs, "the slab folder holds 72 files"),
    (_count_does_not_add_up, "do not make exactly the 72 slab files"),
    (_skipped_not_kept, "not kept byte for byte"),
    (_skipped_changed, "not kept byte for byte"),
    (_stray_file_in_skipped_dir, "not kept byte for byte"),
])
def test_each_condition_that_does_not_hold_stops_the_job(tmp_path, capsys, tamper, needle):
    r = Restored(tmp_path)
    tamper(r)
    assert C.main(r.argv()) == 1
    err = capsys.readouterr().err
    assert needle in err and "before any request to the archive" in err, err


def test_a_skip_name_that_was_not_in_the_tarball_stops_the_job(tmp_path, capsys):
    r = Restored(tmp_path)
    assert C.main(r.argv(skip=["main_s36.csv.gz", "main_s99.csv.gz"])) == 1
    assert "main_s99.csv.gz is not a slab file of the tarball" in capsys.readouterr().err


def test_a_restore_without_sums_is_refused_even_when_the_tarball_is_fine(tmp_path, capsys):
    """The artifact path has no SHA256SUMS: the restore only records the hash ('only recorded'), and a skip run takes the stored copy only."""
    r = Restored(tmp_path, with_sums=False)
    assert C.main(r.argv(sums=False)) == 1
    assert "no SHA256SUMS" in capsys.readouterr().err
    assert C.main(r.argv(sums=True)) == 1  # the list says "only recorded", not "checked against SHA256SUMS"
    assert "does not record this tarball" in capsys.readouterr().err


def test_a_missing_list_is_a_problem_not_a_traceback(tmp_path, capsys):
    r = Restored(tmp_path)
    r.list.unlink()
    assert C.main(r.argv()) == 1 and "does not exist" in capsys.readouterr().err


# --- the workflow step that runs the check -------------------------------------------------

def _steps():
    return yaml.safe_load(WF.read_text())["jobs"]["crf4"]["steps"]


def test_the_check_step_sits_between_the_restore_and_the_collector_and_runs_only_for_a_skip():
    names = [s.get("name", "") for s in _steps()]
    i_restore = [i for i, n in enumerate(names) if n.startswith("Resume - take over the slab files")][0]
    i_check = [i for i, n in enumerate(names) if n.startswith("Resume - check the skip BEFORE any request")][0]
    i_collect = [i for i, n in enumerate(names) if n.startswith("Collect the Gaia-CRF4")][0]
    assert i_restore < i_check < i_collect  # the collector is the first step that asks the archive, and it only runs when the step before it passed
    step = _steps()[i_check]
    cond = step["if"]
    assert "resume_skip != ''" in cond and "resume_from != ''" in cond
    assert "check_resume_skip.py" in step["run"] and "--sums /tmp/d4resume_stored/SHA256SUMS" in step["run"] and "$skip_args" in step["run"]
    assert "continue-on-error" not in step and "always()" not in cond  # a failure here must fail the job


def _check_script(tmp: Path, found: str) -> str:
    step = [s for s in _steps() if s.get("name", "").startswith("Resume - check the skip BEFORE any request")][0]
    sh = step["run"].replace("${{ steps.stored.outputs.found }}", found).replace("${{ github.event.inputs.resume_from }}", "47648955661")
    sh = sh.replace("/tmp/d4resume_stored", str(tmp / "stored")).replace("/tmp/d4", str(tmp / "d4"))
    assert "${{" not in sh and "/tmp/d4" not in sh  # every replacement took place (the pytest folder itself is under /tmp)
    return sh


def _stage(tmp: Path) -> Restored:
    (tmp / "stored").mkdir()
    r = Restored(tmp / "stored", skip=("main_s36.csv.gz",))
    (tmp / "d4").mkdir(exist_ok=True)
    for src, dst in ((r.slabs, tmp / "d4" / "slabs"), (r.skipped, tmp / "d4" / "skipped_inputs")):
        dst.mkdir(parents=True)
        for p in src.iterdir():
            (dst / p.name).write_bytes(p.read_bytes())
    (tmp / "d4" / "resume_inputs.sha256").write_text(r.list.read_text())
    return r


def _run_step(tmp: Path, found: str, skip: str = "main_s36.csv.gz"):
    return subprocess.run(["bash", "-ec", _check_script(tmp, found)], capture_output=True, text=True, cwd=V2.parent, env={"RESUME_SKIP": skip, "PATH": "/usr/bin:/bin:" + str(Path(sys.executable).parent)})


def test_the_step_passes_for_a_clean_restore_and_fails_before_the_collector_otherwise(tmp_path):
    _stage(tmp_path)
    ok = _run_step(tmp_path, "true")
    assert ok.returncode == 0, ok.stdout + ok.stderr
    assert "taken 71 + skipped 1 + dropped 0" in ok.stdout
    # the artifact path (no stored copy): refused with a message, not a traceback
    art = _run_step(tmp_path, "false")
    assert art.returncode == 1 and "needs the stored copy" in art.stdout
    # a skipped file that is still in the slab folder
    (tmp_path / "d4" / "slabs" / "main_s36.csv.gz").write_bytes(EMPTY)
    bad = _run_step(tmp_path, "true")
    assert bad.returncode == 1 and "is in the slab folder" in bad.stderr
