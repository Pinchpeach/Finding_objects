"""m2_order_check.py: does the scorer depend on the order of the rows of its input tables?  Synthetic data only (the world of ``test_score_m2``); the real check on the real inputs is a
result folder of its own.  The tests cover (a) the shuffling (rows kept byte for byte, header kept, gz and plain, reverse, seeded, a field with a line break is refused), (b) the command
parsing and rewriting, (c) the whole tool end to end on a synthetic scored folder: identical outputs after shuffling, the positional-join controls detected, a changed reference detected."""

from __future__ import annotations

import gzip
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

HERE = Path(__file__).resolve().parent
V2 = HERE.parents[0].parent
for sub in ("benchmark/lowlat_qso", "benchmark"):
    sys.path.insert(0, str(V2 / sub))
sys.path.insert(0, str(HERE))
import m2_order_check as OC  # noqa: E402
import score_m2 as S  # noqa: E402
import test_score_m2 as TS  # noqa: E402


# ---------------------------------------------------------------- shuffling
def _write(path: Path, text: str):
    if str(path).endswith(".gz"):
        path.write_bytes(gzip.compress(text.encode(), mtime=0))
    else:
        path.write_text(text)


def _read(path: Path) -> str:
    return gzip.decompress(path.read_bytes()).decode() if str(path).endswith(".gz") else path.read_text()


TABLE = "id,x,y\n" + "".join(f"r{i:02d},{i * 0.1:.3f},{'a' if i % 2 else 'b'}\n" for i in range(20))


@pytest.mark.parametrize("name", ["t.csv", "t.csv.gz"])
def test_a_shuffle_keeps_the_header_and_every_row_byte_for_byte(tmp_path, name):
    _write(tmp_path / name, TABLE)
    n = OC.shuffled_copy(tmp_path / name, tmp_path / "out" / name, "shuffle", 1)
    new = _read(tmp_path / "out" / name).split("\n")
    old = TABLE.split("\n")
    assert n == 20 and new[0] == old[0] and new[-1] == "" == old[-1]
    assert sorted(new[1:-1]) == sorted(old[1:-1]) and new[1:-1] != old[1:-1]


def test_a_gz_input_gives_a_gz_output_and_a_plain_one_a_plain_output(tmp_path):
    _write(tmp_path / "a.csv.gz", TABLE)
    _write(tmp_path / "b.csv", TABLE)
    OC.shuffled_copy(tmp_path / "a.csv.gz", tmp_path / "oa.csv.gz", "shuffle", 1)
    OC.shuffled_copy(tmp_path / "b.csv", tmp_path / "ob.csv", "shuffle", 1)
    assert (tmp_path / "oa.csv.gz").read_bytes()[:2] == b"\x1f\x8b" and (tmp_path / "ob.csv").read_bytes()[:2] != b"\x1f\x8b"


def test_the_reverse_order_is_the_exact_reverse(tmp_path):
    _write(tmp_path / "t.csv", TABLE)
    OC.shuffled_copy(tmp_path / "t.csv", tmp_path / "r.csv", "reverse")
    lines = TABLE.split("\n")
    assert (tmp_path / "r.csv").read_text() == "\n".join([lines[0], *lines[1:-1][::-1], ""])


def test_the_same_seed_gives_the_same_order_and_another_seed_another(tmp_path):
    _write(tmp_path / "t.csv", TABLE)
    for s, d in ((1, "a"), (1, "b"), (2, "c")):
        OC.shuffled_copy(tmp_path / "t.csv", tmp_path / f"{d}.csv", "shuffle", s)
    assert (tmp_path / "a.csv").read_text() == (tmp_path / "b.csv").read_text() != (tmp_path / "c.csv").read_text()


def test_a_file_without_a_final_newline_stays_without_one(tmp_path):
    _write(tmp_path / "t.csv", TABLE.rstrip("\n"))
    OC.shuffled_copy(tmp_path / "t.csv", tmp_path / "o.csv", "reverse")
    assert not (tmp_path / "o.csv").read_text().endswith("\n") and (tmp_path / "o.csv").read_text().split("\n")[0] == "id,x,y"


def test_a_field_with_a_line_break_is_refused_not_shuffled_wrongly(tmp_path):
    _write(tmp_path / "t.csv", 'id,x\nr1,"a\nb"\nr2,c\n')
    with pytest.raises(ValueError, match="line break"):
        OC.shuffled_copy(tmp_path / "t.csv", tmp_path / "o.csv", "shuffle", 1)


def test_an_unknown_mode_is_refused(tmp_path):
    _write(tmp_path / "t.csv", TABLE)
    with pytest.raises(ValueError, match="unknown mode"):
        OC.shuffled_copy(tmp_path / "t.csv", tmp_path / "o.csv", "sort")


# ---------------------------------------------------------------- the command
COMMAND = """python v2/benchmark/lowlat_qso/score_m2.py \\
  --manifest data/manifest.csv \\
  --truth data/truth.csv \\
  --gaia data/gaia.csv.gz \\
  --our-label data/our.csv \\
  --our-cols fusion=fusion_class gbm=gbm_class \\
  --coverage cov.json \\
  --tests tests.json \\
  --membership quaia=data/m_quaia.csv.gz \\
  --membership quaia@0.5=data/m_quaia@0.5.csv.gz \\
  --out results/old
"""


def test_parse_command_reads_the_arguments_across_continuation_lines():
    args = OC.parse_command(COMMAND)
    assert args[:2] == ["--manifest", "data/manifest.csv"] and args[-2:] == ["--out", "results/old"] and args.count("--membership") == 2
    assert args[args.index("--our-cols") + 1:args.index("--our-cols") + 3] == ["fusion=fusion_class", "gbm=gbm_class"]
    with pytest.raises(ValueError, match="not a score_m2"):
        OC.parse_command("python something_else.py --out x")


def test_rewrite_args_replaces_every_row_table_and_the_output_and_resolves_the_two_json_files(tmp_path):
    root = tmp_path / "root"
    (root / "data").mkdir(parents=True)
    for n in ("manifest.csv", "truth.csv", "our.csv"):
        _write(root / "data" / n, TABLE)
    for n in ("gaia.csv.gz", "m_quaia.csv.gz", "m_quaia@0.5.csv.gz"):
        _write(root / "data" / n, TABLE)
    new, counts = OC.rewrite_args(OC.parse_command(COMMAND), root, tmp_path / "w", tmp_path / "o", "shuffle", 3)
    assert len(counts) == 6 and set(counts.values()) == {20}
    for opt in ("--manifest", "--truth", "--gaia", "--our-label"):
        assert Path(new[new.index(opt) + 1]).parent == tmp_path / "w" and Path(new[new.index(opt) + 1]).exists()
    assert new[new.index("--coverage") + 1] == str(root / "cov.json") and new[new.index("--tests") + 1] == str(root / "tests.json")
    assert new[new.index("--out") + 1] == str(tmp_path / "o")
    assert new[new.index("--our-cols") + 1:new.index("--our-cols") + 3] == ["fusion=fusion_class", "gbm=gbm_class"]
    mem = [x for i, x in enumerate(new) if new[i - 1] == "--membership"]
    assert [m.split("=")[0] for m in mem] == ["quaia", "quaia@0.5"] and all(m.split("=")[1].endswith(".csv.gz") and Path(m.split("=")[1]).exists() for m in mem)


# ---------------------------------------------------------------- compare
def test_compare_separates_identical_different_and_missing_files(tmp_path):
    ref, new = tmp_path / "ref", tmp_path / "new"
    ref.mkdir()
    new.mkdir()
    for n in ("m2_a.csv", "m2_b.csv", "m2_c.csv", "README.md"):
        (ref / n).write_text("x")
    (new / "m2_a.csv").write_text("x")
    (new / "m2_b.csv").write_text("DIFFERENT")
    (new / "run_info.json").write_text("{}")
    assert OC.compare(new, ref) == (["m2_a.csv"], ["m2_b.csv"], ["m2_c.csv"])
    (new / "m2_extra.csv").write_text("x")  # an output the reference does not have is a difference
    assert OC.compare(new, ref)[1] == ["m2_b.csv", "m2_extra.csv"]


# ---------------------------------------------------------------- the tool end to end on a synthetic world
def _scored_world(tmp_path: Path):
    """The synthetic world of test_score_m2 (24 train objects), written with absolute paths, scored once: the 'committed' result folder and its command.sh."""
    manifest, truth, gaia, our = TS._world(30)
    f = S.build_frame(manifest, truth, gaia)
    rng = np.random.default_rng(5)
    tables = {"quaia": TS._membership(f["benchmark_id"], rng), "catnorth": TS._membership(f["benchmark_id"], rng)}
    d = tmp_path / "w"
    d.mkdir()
    (d / "tests.json").write_text(json.dumps([{"id": "T1", "a": "our_fusion", "b": "quaia", "g": "20-20.5", "b_stratum": "highb", "denominator": "a"}]))
    p = TS._run(d, manifest, truth, gaia, our, tables, {"quaia": {"g_max": 20.5, "dec_min": -30}}, extra=["--tests", str(d / "tests.json")])
    assert p.returncode == 0, p.stderr
    out = d / "out"
    cmd = (f"python {S.__file__} --manifest {d / 'manifest.csv'} --truth {d / 'truth.csv'} --gaia {d / 'gaia.csv.gz'} --our-label {d / 'our.csv'} "
           f"--our-cols fusion=fusion_class gbm=gbm_class --coverage {d / 'coverage.json'} --tests {d / 'tests.json'} "
           + " ".join(f"--membership {n}={d / f'm_{n}.csv.gz'}" for n in tables) + f" --out {out}\n")
    (d / "command.sh").write_text(cmd)
    return d, out


def test_the_scorer_gives_byte_identical_outputs_for_shuffled_and_reversed_inputs_and_the_controls_are_detected(tmp_path):
    d, ref = _scored_world(tmp_path)
    o = tmp_path / "check"
    rc = OC.main(["--command", str(d / "command.sh"), "--reference", str(ref), "--root", str(tmp_path), "--out", str(o), "--shuffles", "shuffle:1,reverse:0"])
    rec = json.loads((o / "order_check.json").read_text())
    assert rc == 0 and rec["verdict"] == {"order_independent_on_these_runs": True, "required_controls_detected": True}
    assert [r["run"] for r in rec["runs"]] == ["shuffle:1", "reverse:0"] and all(r["all_identical"] and r["tables_shuffled"] == 6 for r in rec["runs"])
    assert len(rec["runs"][0]["identical"]) == 8  # the eight m2_* files; run_info.json is left out
    ctl = {c["control"]: c for c in rec["controls"]}
    assert set(ctl) == {"pos_membership", "pos_label", "no_sort"}
    assert ctl["pos_membership"]["detected"] and ctl["pos_label"]["detected"] and ctl["pos_membership"]["required"] and not ctl["no_sort"]["required"]
    assert (o / "order_check.csv").exists() and (o / "run_info.json").exists()
    assert set(rec["reference_outputs_sha256"]) >= {"m2_rates.csv", "m2_tests.csv", "m2_info.json"}
    rows = pd.read_csv(o / "order_check.csv")  # one row per run x output file; the controls show which files changed
    assert rows[rows["run"].isin(["shuffle:1", "reverse:0"])]["identical"].all() and len(rows[rows["run"] == "shuffle:1"]) == 8
    assert set(rows[(rows["run"] == "control:pos_membership") & ~rows["identical"]]["file"]) == set(ctl["pos_membership"]["different"]) != set()
    assert rows[rows["run"] == "control:no_sort"]["identical"].all()
    assert set(rec["runs"][0]["rows_shuffled"]) == {"--manifest", "--truth", "--gaia", "--our-label", "membership:quaia", "membership:catnorth"}
    assert json.loads((o / "run_info.json").read_text())["extra"]["verdict"] == rec["verdict"]


def test_a_reference_that_differs_is_reported_and_the_exit_code_is_not_zero(tmp_path):
    d, ref = _scored_world(tmp_path)
    rates = pd.read_csv(ref / "m2_rates.csv")
    rates.loc[0, "k"] = int(rates.loc[0, "k"]) + 1
    rates.to_csv(ref / "m2_rates.csv", index=False)
    o = tmp_path / "check"
    rc = OC.main(["--command", str(d / "command.sh"), "--reference", str(ref), "--root", str(tmp_path), "--out", str(o), "--shuffles", "shuffle:1", "--no-controls"])
    rec = json.loads((o / "order_check.json").read_text())
    assert rc == 1 and rec["verdict"]["order_independent_on_these_runs"] is False and rec["runs"][0]["different"] == ["m2_rates.csv"]
    assert rec["verdict"]["required_controls_detected"] is None


def test_a_failing_scorer_is_a_failed_check_not_an_identical_one(tmp_path):
    d, ref = _scored_world(tmp_path)
    (d / "coverage.json").write_text(json.dumps({"nobody": {"g_max": 20.5}}))  # the scorer stops: no comparator of that name
    o = tmp_path / "check"
    rc = OC.main(["--command", str(d / "command.sh"), "--reference", str(ref), "--root", str(tmp_path), "--out", str(o), "--shuffles", "reverse:0", "--no-controls"])
    rec = json.loads((o / "order_check.json").read_text())
    assert rc == 1 and rec["runs"][0]["returncode"] != 0 and not rec["runs"][0]["all_identical"] and "names no comparator" in rec["runs"][0]["stderr_tail"]


def test_a_control_whose_anchor_has_left_the_scorer_is_an_error_not_a_pass(tmp_path, monkeypatch):
    monkeypatch.setattr(OC, "CONTROLS", (("pos_membership", "text that is not in score_m2.py", "x", 0, True),))
    with pytest.raises(ValueError, match="anchor text is not in score_m2.py"):
        OC.control_script("pos_membership", tmp_path)


def test_every_control_script_differs_from_the_scorer_and_compiles(tmp_path):
    for name, *_ in OC.CONTROLS:
        p = OC.control_script(name, tmp_path)
        text = p.read_text()
        assert text != OC.SCORER.read_text() and f"HERE = Path({str(OC.HERE)!r})" in text
        compile(text, str(p), "exec")


def test_an_output_of_the_reference_that_the_scorer_does_not_write_makes_the_run_not_identical(tmp_path):
    d, ref = _scored_world(tmp_path)
    (ref / "m2_extra.csv").write_text("x\n")
    o = tmp_path / "check"
    rc = OC.main(["--command", str(d / "command.sh"), "--reference", str(ref), "--root", str(tmp_path), "--out", str(o), "--shuffles", "reverse:0", "--no-controls"])
    rec = json.loads((o / "order_check.json").read_text())
    assert rc == 1 and rec["runs"][0]["missing"] == ["m2_extra.csv"] and rec["runs"][0]["different"] == [] and not rec["runs"][0]["all_identical"]


def test_a_required_control_that_is_not_detected_fails_the_check(tmp_path, monkeypatch):
    """If the scorer ever joined by position nowhere the controls would be the same as the scorer: the check could not have failed, and the exit code says so."""
    d, ref = _scored_world(tmp_path)
    monkeypatch.setattr(OC, "CONTROLS", (("no_sort", 'f = f.sort_values("benchmark_id").reset_index(drop=True)', "f = f.reset_index(drop=True)", 0, True),))
    o = tmp_path / "check"
    rc = OC.main(["--command", str(d / "command.sh"), "--reference", str(ref), "--root", str(tmp_path), "--out", str(o), "--shuffles", "reverse:0"])
    rec = json.loads((o / "order_check.json").read_text())
    assert rc == 1 and rec["verdict"] == {"order_independent_on_these_runs": True, "required_controls_detected": False}


# ---------------------------------------------------------------- what the mutation run of the tool found missing (survivors of the first 65 mutants)
def _filled_root(tmp_path: Path) -> Path:
    root = tmp_path / "root"
    (root / "data").mkdir(parents=True)
    for n in ("manifest.csv", "truth.csv", "our.csv"):
        _write(root / "data" / n, TABLE)
    for n in ("gaia.csv.gz", "m_quaia.csv.gz", "m_quaia@0.5.csv.gz"):
        _write(root / "data" / n, TABLE)
    return root


@pytest.mark.parametrize("mode,seed", [("shuffle", 3), ("shuffle", 4), ("reverse", 0)])
def test_every_table_is_reordered_with_the_mode_and_the_seed_of_the_run(tmp_path, mode, seed):
    """Not only 'something was reordered': each copy is the same bytes as ``shuffled_copy`` of that table with that mode and seed (a mode or seed lost on the way to one table is a different check)."""
    root = _filled_root(tmp_path)
    new, counts = OC.rewrite_args(OC.parse_command(COMMAND), root, tmp_path / "w", tmp_path / "o", mode, seed)
    other = "reverse" if mode == "shuffle" else "shuffle"
    for opt, name in (("--manifest", "manifest.csv"), ("--truth", "truth.csv"), ("--gaia", "gaia.csv.gz"), ("--our-label", "our.csv")):
        got = Path(new[new.index(opt) + 1])
        OC.shuffled_copy(root / "data" / name, tmp_path / "expect" / name, mode, seed)
        assert got.read_bytes() == (tmp_path / "expect" / name).read_bytes(), opt
        OC.shuffled_copy(root / "data" / name, tmp_path / "wrong" / name, other, seed + 1)
        assert got.read_bytes() != (tmp_path / "wrong" / name).read_bytes(), opt  # the check can tell the right order from another
    for k, (_, path) in enumerate(x.split("=", 1) for i, x in enumerate(new) if new[i - 1] == "--membership"):
        src = root / "data" / ("m_quaia.csv.gz" if k == 0 else "m_quaia@0.5.csv.gz")
        OC.shuffled_copy(src, tmp_path / "expect" / f"m{k}.csv.gz", mode, seed)
        assert Path(path).read_bytes() == (tmp_path / "expect" / f"m{k}.csv.gz").read_bytes(), k
        OC.shuffled_copy(src, tmp_path / "wrong" / f"m{k}.csv.gz", other, seed + 1)
        assert Path(path).read_bytes() != (tmp_path / "wrong" / f"m{k}.csv.gz").read_bytes(), k


def test_a_membership_name_cannot_make_its_copy_leave_the_work_folder_and_two_names_stay_two_files(tmp_path):
    root = _filled_root(tmp_path)
    cmd = ("python v2/benchmark/lowlat_qso/score_m2.py --manifest data/manifest.csv --membership ../../up/x@1=data/m_quaia.csv.gz --membership a@b=data/m_quaia.csv.gz "
           "--membership a_b=data/m_quaia@0.5.csv.gz --out o\n")
    work = tmp_path / "w"
    new, counts = OC.rewrite_args(OC.parse_command(cmd), root, work / "in", work / "out", "reverse", 0)
    dsts = [Path(x.split("=", 1)[1]) for i, x in enumerate(new) if new[i - 1] == "--membership"]
    assert len(dsts) == 3 and len(set(dsts)) == 3  # "a@b" and "a_b" both become a_b; the running number keeps them apart
    assert all(d.parent == work / "in" / "membership" and d.exists() for d in dsts)
    assert [x.split("=", 1)[0] for i, x in enumerate(new) if new[i - 1] == "--membership"] == ["../../up/x@1", "a@b", "a_b"]  # the NAME the scorer sees is not changed
    assert not (tmp_path / "up").exists()


# ---- a stand-in scorer: its outputs depend on the order in a way the test controls, so the verdict logic can be tested with runs and controls that differ
FAKE_SCORER = '''
import argparse, os
from pathlib import Path
HERE = Path(__file__).resolve().parent
MODE_A = "stable"
MODE_B = "stable"
MODE_C = "stable"
if MODE_C != "stable":
    raise SystemExit(3)
ap = argparse.ArgumentParser()
ap.add_argument("--manifest")
ap.add_argument("--out")
a, _ = ap.parse_known_args()
rows = Path(a.manifest).read_text().splitlines()[1:]
out = Path(a.out)
out.mkdir(parents=True, exist_ok=True)
(out / "m2_first.csv").write_text(rows[0] + "\\n")  # depends on the order
(out / "m2_sorted.csv").write_text("\\n".join(rows if MODE_A == "positional" else sorted(rows)) + "\\n")
(out / "m2_cwd.csv").write_text(os.getcwd() + "\\n")  # where the scorer was run from
'''


def _fake_world(tmp_path: Path, monkeypatch, controls=None, order_dependent=True, n_rows=2):
    """``order_dependent``: the scorer also writes ``m2_first.csv`` (the first row of the table), which a reordered table changes; without it the scorer is order independent, as the real one is,
    so only a control can make an output differ."""
    root = tmp_path / "root"
    root.mkdir()
    rows = [f"r{i},{i}" for i in range(1, n_rows + 1)]
    _write(root / "manifest.csv", "id,x\n" + "".join(r + "\n" for r in rows))
    scorer = tmp_path / "fake_score_m2.py"
    scorer.write_text(FAKE_SCORER if order_dependent else "".join(ln for ln in FAKE_SCORER.splitlines(True) if "m2_first.csv" not in ln))
    ref = tmp_path / "ref"
    ref.mkdir()
    if order_dependent:
        (ref / "m2_first.csv").write_text("r1,1\n")
    (ref / "m2_sorted.csv").write_text("".join(r + "\n" for r in sorted(rows)))
    (ref / "m2_cwd.csv").write_text(str(root) + "\n")  # the tool runs the scorer from --root, like the stored command
    cmd = tmp_path / "command.sh"
    cmd.write_text(f"python {scorer} --manifest manifest.csv --out results/old\n")
    monkeypatch.setattr(OC, "SCORER", scorer)
    monkeypatch.setattr(OC, "CONTROLS", controls or ())
    return root, ref, cmd


def _seed_that_keeps_two_rows_in_order() -> int:
    import random

    for s in range(100):
        body = [1, 2]
        random.Random(s).shuffle(body)
        if body == [1, 2]:
            return s
    raise AssertionError("no such seed")


def test_the_verdict_needs_every_run_identical_not_one_of_them(tmp_path, monkeypatch):
    root, ref, cmd = _fake_world(tmp_path, monkeypatch)
    keep = _seed_that_keeps_two_rows_in_order()
    o = tmp_path / "check"
    rc = OC.main(["--command", str(cmd), "--reference", str(ref), "--root", str(root), "--out", str(o), "--shuffles", f"reverse:0,shuffle:{keep}", "--no-controls"])
    rec = json.loads((o / "order_check.json").read_text())
    assert [r["all_identical"] for r in rec["runs"]] == [False, True]  # the reversed table changes m2_first.csv, the shuffle that keeps the order does not
    assert rec["runs"][0]["different"] == ["m2_first.csv"] and rec["runs"][1]["identical"] == ["m2_cwd.csv", "m2_first.csv", "m2_sorted.csv"]
    assert rc == 1 and rec["verdict"]["order_independent_on_these_runs"] is False
    assert rec["controls"] == []  # --no-controls runs none, and says nothing about their power
    assert rec["verdict"]["required_controls_detected"] is None
    rc = OC.main(["--command", str(cmd), "--reference", str(ref), "--root", str(root), "--out", str(tmp_path / "check2"), "--shuffles", f"shuffle:{keep}", "--no-controls"])
    assert rc == 0  # (and the scorer was run from the root: m2_cwd.csv is the root, as in the reference)


def test_no_controls_runs_none_even_when_some_are_defined(tmp_path, monkeypatch):
    controls = (("flip_a", 'MODE_A = "stable"', 'MODE_A = "positional"', 0, True),)  # would be detected if it ran
    root, ref, cmd = _fake_world(tmp_path, monkeypatch, controls, order_dependent=False, n_rows=6)
    o = tmp_path / "check"
    rc = OC.main(["--command", str(cmd), "--reference", str(ref), "--root", str(root), "--out", str(o), "--shuffles", "reverse:0", "--no-controls"])
    rec = json.loads((o / "order_check.json").read_text())
    assert rec["controls"] == [] and rec["verdict"]["required_controls_detected"] is None and rc == 0
    assert not list(o.glob("control*"))  # no control folder either
    o2 = tmp_path / "check2"
    OC.main(["--command", str(cmd), "--reference", str(ref), "--root", str(root), "--out", str(o2), "--shuffles", "reverse:0"])
    rec2 = json.loads((o2 / "order_check.json").read_text())
    assert [c["control"] for c in rec2["controls"]] == ["flip_a"] and rec2["verdict"]["required_controls_detected"] is True  # the same world with controls on does run it


def test_the_scorer_is_run_from_the_root_the_stored_command_was_read_from(tmp_path, monkeypatch):
    root, ref, cmd = _fake_world(tmp_path, monkeypatch)
    (ref / "m2_cwd.csv").write_text(str(tmp_path) + "\n")  # a reference made from another directory
    o = tmp_path / "check"
    keep = _seed_that_keeps_two_rows_in_order()
    assert OC.main(["--command", str(cmd), "--reference", str(ref), "--root", str(root), "--out", str(o), "--shuffles", f"shuffle:{keep}", "--no-controls"]) == 1
    assert json.loads((o / "order_check.json").read_text())["runs"][0]["different"] == ["m2_cwd.csv"]


def test_all_required_controls_must_be_detected_and_a_crashing_control_is_not_a_detection(tmp_path, monkeypatch):
    controls = (("flip_a", 'MODE_A = "stable"', 'MODE_A = "positional"', 0, True),   # order dependent: detected
                ("same_b", 'MODE_B = "stable"', 'MODE_B = "stable"', 0, True),        # changes nothing: not detected
                ("crash_c", 'MODE_C = "stable"', 'MODE_C = "boom"', 0, False))         # the scorer stops: not a detection either
    import random

    root, ref, cmd = _fake_world(tmp_path, monkeypatch, controls, order_dependent=False, n_rows=6)
    body = list(range(6))
    random.Random(1).shuffle(body)
    assert body != list(range(6))  # the controls run on the shuffle with seed 1: it must really change this table
    o = tmp_path / "check"
    rc = OC.main(["--command", str(cmd), "--reference", str(ref), "--root", str(root), "--out", str(o), "--shuffles", "reverse:0,shuffle:5"])
    rec = json.loads((o / "order_check.json").read_text())
    ctl = {c["control"]: c for c in rec["controls"]}
    assert rec["verdict"]["order_independent_on_these_runs"] is True  # the stand-in scorer sorts: both runs are identical
    assert ctl["flip_a"]["detected"] is True and ctl["flip_a"]["different"] == ["m2_sorted.csv"]
    assert ctl["same_b"]["detected"] is False and ctl["same_b"]["different"] == []
    assert ctl["crash_c"]["returncode"] != 0 and ctl["crash_c"]["detected"] is False and ctl["crash_c"]["different"] == []
    assert rc == 1 and rec["verdict"]["required_controls_detected"] is False  # one required control undetected is enough to fail
    # the controls run on the shuffle with seed 1 (the tool's choice), whatever the runs' own shuffles are
    assert all(c["mode"] == "shuffle" and c["seed"] == 1 for c in rec["controls"])


def test_a_scorer_that_does_not_define_here_the_expected_way_is_an_error_not_a_pass(tmp_path, monkeypatch):
    _fake_world(tmp_path, monkeypatch, (("flip_a", 'MODE_A = "stable"', 'MODE_A = "positional"', 0, True),))
    OC.SCORER.write_text(OC.SCORER.read_text().replace("HERE = Path(__file__).resolve().parent\n", "", 1))
    with pytest.raises(ValueError, match="no longer defines HERE"):
        OC.control_script("flip_a", tmp_path)


def test_the_run_info_record_names_the_command_and_the_reference_as_inputs(tmp_path, monkeypatch):
    root, ref, cmd = _fake_world(tmp_path, monkeypatch)
    o = tmp_path / "check"
    OC.main(["--command", str(cmd), "--reference", str(ref), "--root", str(root), "--out", str(o), "--shuffles", f"shuffle:{_seed_that_keeps_two_rows_in_order()}", "--no-controls"])
    info = json.loads((o / "run_info.json").read_text())
    assert {i["path"] for i in info["inputs"]} == {str(cmd), str(ref)}
