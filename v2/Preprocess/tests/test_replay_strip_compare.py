"""Tests of ``strip_compare.py`` (evidence script of the ES condition 2, next to the reconstruction tool): two caches, the new one carries the keys ``ref.absent.*`` that the
fix added; after those keys are taken out of the new files the bytes must be the old ones.  Synthetic field files only; nothing stored in ``validation-data`` is opened,
no network (sockets refuse), no child process.
"""
from __future__ import annotations

import csv
import json
import os
import socket
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve()
RECON = Path(os.environ.get("RECON_LIB_DIR") or HERE.parents[2] / "benchmark" / "lowlat_qso" / "posthoc_gates" / "replay_reconstruct")
sys.path.insert(0, str(RECON))
import strip_compare as S  # noqa: E402

BLOBS = RECON / "facts" / "input_blobs.csv"
TAGS = ("A__gc_m13", "B__blam_002p44")
NEW_KEYS = {"ref.absent.ra": 0, "ref.absent.dec": 0, "ref.absent.gaia_dr3__phot_g_mean_mag": 0}


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def refuse(*a, **k):
        raise OSError("blocked by the test guard")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: (_ for _ in ()).throw(socket.gaierror("blocked by the test guard")))
    for k in [k for k in os.environ if k.startswith("V2_")]:
        monkeypatch.delenv(k, raising=False)


def field_obj(tag: str, n=5):
    s, f = tag.split("__")
    return {"set": s, "field": f, "version": "era", "blind": {"c": {"n.rows": n, "x.y": 1.5}, "m": {"max.dp": 0.0}}, "full": {"c": {"n.rows": n}}, "info": {"note": "é"}}


def write(cache: Path, tag: str, obj, *, pretty=False, version="era"):
    p = cache / version / f"{tag}.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, indent=1) if pretty else json.dumps(obj))
    return p


def with_new_keys(obj, values=None):
    o = json.loads(json.dumps(obj))
    o["blind"]["c"].update(values or NEW_KEYS)
    return o


def run(tmp_path, old, new, only=",".join(TAGS), extra=()):
    out = tmp_path / "out"
    code = S.main(["--version", "era", "--old-cache", str(old), "--new-cache", str(new), "--input-blobs", str(BLOBS), "--only", only, "--out", str(out), *extra])
    rows = list(csv.DictReader(open(out / "strip_compare_era.csv")))
    return code, rows, out


def caches(tmp_path, *, new_values=None, tags=TAGS):
    old, new = tmp_path / "old", tmp_path / "new"
    for t in tags:
        write(old, t, field_obj(t))
        write(new, t, with_new_keys(field_obj(t), new_values))
    return old, new


def test_the_new_files_are_the_old_bytes_once_the_added_keys_are_taken_out(tmp_path):
    old, new = caches(tmp_path)
    code, rows, out = run(tmp_path, old, new)
    assert code == 0 and [r["file"] for r in rows] == sorted(TAGS)
    for r in rows:
        assert r["same_before_strip"] == "False" and r["same_after_strip"] == "True" and r["values_equal_after_strip"] == "True"
        assert r["n_taken_out"] == "3" and r["taken_out_values"] == "0" and r["old_had_such_keys"] == "0"
        assert r["sha256_old"] == r["sha256_new_stripped"] != r["sha256_new"]
    info = json.load(open(out / "run_info.json"))["extra"]
    assert info["n_compared"] == 2 and info["n_same_after_strip"] == 2 and info["n_same_before_strip"] == 0 and info["prefix"] == "ref.absent."


def test_files_that_were_already_the_same_are_the_same_before_and_after(tmp_path):
    old, new = tmp_path / "old", tmp_path / "new"
    for t in TAGS:
        write(old, t, field_obj(t))
        write(new, t, field_obj(t))
    code, rows, out = run(tmp_path, old, new)
    assert code == 0 and {(r["same_before_strip"], r["same_after_strip"], r["n_taken_out"]) for r in rows} == {("True", "True", "0")}


def test_the_values_of_the_taken_out_keys_are_listed_whatever_they_are(tmp_path):
    old, new = caches(tmp_path, new_values={**NEW_KEYS, "ref.absent.gaia_dr3__phot_g_mean_mag": 1})
    code, rows, _ = run(tmp_path, old, new)
    assert code == 0 and {r["taken_out_values"] for r in rows} == {"0;1"}  # the table says that one of the three was 1; it is not hidden by the strip


def test_another_difference_besides_the_added_keys_is_not_hidden(tmp_path):
    old, new = caches(tmp_path)
    obj = with_new_keys(field_obj(TAGS[1], n=6))  # one counter of the other kind is different
    write(new, TAGS[1], obj)
    code, rows, _ = run(tmp_path, old, new)
    by = {r["file"]: r for r in rows}
    assert code == 2 and by[TAGS[0]]["same_after_strip"] == "True" and by[TAGS[1]]["same_after_strip"] == "False" and by[TAGS[1]]["values_equal_after_strip"] == "False"


def test_an_old_file_that_has_such_keys_is_not_the_same_as_a_new_file_without_them(tmp_path):
    old, new = caches(tmp_path)
    write(old, TAGS[0], with_new_keys(field_obj(TAGS[0])))  # the keys did not exist when the old files were written: this would be a mix-up of caches
    code, rows, _ = run(tmp_path, old, new)
    by = {r["file"]: r for r in rows}
    assert code == 2 and by[TAGS[0]]["old_had_such_keys"] == "3" and by[TAGS[1]]["old_had_such_keys"] == "0"
    assert by[TAGS[0]]["same_after_strip"] == "False" and by[TAGS[1]]["same_after_strip"] == "True"


def test_a_different_way_of_writing_the_same_values_is_a_different_file(tmp_path):
    old, new = caches(tmp_path)
    write(old, TAGS[0], field_obj(TAGS[0]), pretty=True)  # same values, other bytes: "same bytes" is about bytes
    code, rows, _ = run(tmp_path, old, new)
    by = {r["file"]: r for r in rows}
    assert code == 2 and by[TAGS[0]]["same_after_strip"] == "False" and by[TAGS[0]]["values_equal_after_strip"] == "True"


def test_a_missing_file_is_a_difference_and_the_run_still_writes_its_table(tmp_path):
    old, new = caches(tmp_path)
    (new / "era" / f"{TAGS[1]}.json").unlink()
    code, rows, _ = run(tmp_path, old, new)
    by = {r["file"]: r for r in rows}
    assert code == 2 and by[TAGS[1]]["new_exists"] == "False" and by[TAGS[1]]["same_after_strip"] == "False" and by[TAGS[0]]["same_after_strip"] == "True"


def test_the_prefix_can_be_chosen_and_keys_at_any_depth_are_taken_out(tmp_path):
    old, new = tmp_path / "old", tmp_path / "new"
    t = TAGS[0]
    write(old, t, field_obj(t))
    obj = field_obj(t)
    obj["info"]["deep"] = {"extra.one": 1, "list": [{"extra.two": 2, "keep": 3}]}
    obj["blind"]["extra.top"] = 7
    o_old = field_obj(t)
    o_old["info"]["deep"] = {"list": [{"keep": 3}]}
    write(old, t, o_old)
    write(new, t, obj)
    code, rows, _ = run(tmp_path, old, new, only=t, extra=("--prefix", "extra."))
    assert code == 0 and rows[0]["n_taken_out"] == "3" and rows[0]["same_after_strip"] == "True"
