"""benchmark/e7b_wave_plan.py: which E7b wave may start, from the wave files, the lock and the reports of the earlier waves (lock section A3).

Pinned: the wave file's structure and the lock's membership of each wave; the cap formula of waves 2-3 in integer arithmetic; the cumulative count read from the reports (an earlier run without a report stops
the planning; a field with a report is not planned twice); ``sum of caps <= 1,400 - measured`` at its boundary; wave 1 needs G2, the early G1 and wave 0 complete; the expected-values file and ``field.json`` of every
entry exist; the table of pairs equals the lock's table; the real ``wave0.md`` and the real expected files fit together; no wave is started by another.
"""

from __future__ import annotations

import argparse
import ast
import inspect
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

V2 = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(V2 / "benchmark"))
import e7b_wave_plan as W  # noqa: E402

LOCK = V2 / "benchmark" / "independent_fields_b_scores" / "e7b_rless_stage4" / "PREREG_E7B_RLESS_STAGE4_2026-12-10.md"
PASS = {"g2": "pass", "g1_early": "pass"}


def entry(field, method="B", cap=105):
    return {"field": field, "method": method, "cap": cap}


WAVE0 = [entry("bsgp_354m25", "A", 158), entry("bsgp_354m25", "B", 105)]
WAVE1_FIELDS = W.wave_fields(1)
S2_PAIR1, S2_PAIR2 = list(W.PAIRS["S2"][0]), list(W.PAIRS["S2"][1])


class Env:
    def __init__(self, tmp):
        self.caps, self.out, self.fields, self.exp = tmp / "caps", tmp / "out", tmp / "fields", tmp / "expected"
        for d in (self.caps, self.out, self.fields, self.exp):
            d.mkdir()
        self.expected(None, "collect_A.json", 158)
        self.expected(None, "collect_B.json", 105)

    def expected(self, _, name, cap):
        (self.exp / name).write_text(json.dumps({"effective": {"C1B": True, "HTTP_CAP": cap}}))

    def wave(self, n, entries, gates="auto", sum_caps=None, text=None, **over):
        plan = {"wave": n, "budget_total": 1400, "entries": entries, "sum_caps": sum(e["cap"] for e in entries) if sum_caps is None else sum_caps}
        if gates == "auto":
            gates = PASS if n >= 1 else None
        if gates is not None:
            plan["gates"] = gates
        plan.update(over)
        body = text if text is not None else f"# wave {n}\n\nnotes\n\n```json wave_plan\n{json.dumps(plan, indent=1)}\n```\n\nmore notes\n"
        (self.caps / f"wave{n}.md").write_text(body)
        for e in entries:
            fj = self.fields / e["field"] / "field.json"
            fj.parent.mkdir(exist_ok=True)
            fj.write_text(json.dumps({"ra": 1.0, "dec": 2.0, "radius_arcmin": 12.0}))

    def report(self, wave, field, method, sent, kind="complete"):
        d = W.run_dir(self.out, wave, field, method)
        d.mkdir(parents=True, exist_ok=True)
        (d / ("collect_report.json" if kind == "complete" else "incomplete.json")).write_text(json.dumps({"sent_total": sent, "status": kind}))

    def plan(self, wave):
        return W.plan_wave(wave, self.caps, self.out, self.fields, self.exp)

    def fails(self, wave, match):
        with pytest.raises(W.PlanError, match=match):
            self.plan(wave)

    def after_wave0(self, a=70, b=40):
        self.wave(0, WAVE0)
        self.report(0, "bsgp_354m25", "A", a)
        self.report(0, "bsgp_354m25", "B", b)

    def after_wave1(self, sent=50):
        self.after_wave0()
        self.wave(1, [entry(f) for f in WAVE1_FIELDS])
        for f in WAVE1_FIELDS:
            self.report(1, f, "B", sent)


@pytest.fixture()
def env(tmp_path):
    return Env(tmp_path)


# ----------------------------------------------------------------------------------------------------------------------
# wave 0
# ----------------------------------------------------------------------------------------------------------------------
def test_wave_0_is_bsgp_354m25_by_method_a_and_b_with_the_lock_caps(env):
    env.wave(0, WAVE0)
    p = env.plan(0)
    assert p["sum_caps"] == 263 and p["measured"] == 0 and p["remaining"] == 1400
    assert [(e["field"], e["method"], e["cap"]) for e in p["entries"]] == [("bsgp_354m25", "A", 158), ("bsgp_354m25", "B", 105)]
    a, b = p["entries"]
    assert a["expected"].endswith("collect_A.json") and b["expected"].endswith("collect_B.json")
    assert a["out"].endswith("wave0/bsgp_354m25/method_A") and b["out"].endswith("wave0/bsgp_354m25/method_B")
    assert a["field_json"].endswith("bsgp_354m25/field.json")


@pytest.mark.parametrize("entries,why", [
    ([entry("bsgp_354m25", "A", 157), entry("bsgp_354m25", "B", 105)], "wave 0 must be"),
    ([entry("bsgp_354m25", "A", 158), entry("bsgp_354m25", "B", 104)], "wave 0 must be"),
    ([entry("bsgp_354m25", "A", 158)], "wave 0 must be"),
    ([entry("bsgp_354m25", "B", 105)], "wave 0 must be"),
    ([entry("bsgp_354m25", "A", 158), entry("bsgp_354m25", "B", 105), entry("bsgp_030m37", "B", 105)], "wave 0 must be"),
    ([entry("bsgp_030m37", "A", 158), entry("bsgp_354m25", "B", 105)], "wave 0 must be"),
])
def test_wave_0_membership_is_exact(env, entries, why):
    env.wave(0, entries)
    env.fails(0, why)


# ----------------------------------------------------------------------------------------------------------------------
# the structure of a wave file
# ----------------------------------------------------------------------------------------------------------------------
def test_a_missing_wave_file_stops_the_wave(env):
    env.fails(0, "does not exist")


@pytest.mark.parametrize("text,why", [
    ("# no block here\n", "found 0"),
    ("```json wave_plan\n{}\n```\n\n```json wave_plan\n{}\n```\n", "found 2"),
    ("```json\n{}\n```\n", "found 0"),
    ("```json wave_plan\n{not json}\n```\n", "not valid JSON"),
    ("```json wave_plan\n[1, 2]\n```\n", "not an object"),
])
def test_the_json_block_must_be_there_once_and_valid(env, text, why):
    env.wave(0, WAVE0, text=text)
    env.fails(0, why)


@pytest.mark.parametrize("over,why", [
    ({"wave": 1}, "says wave 1"),
    ({"wave": True}, "says wave True"),
    ({"budget_total": 1500}, "budget_total"),
    ({"surprise": 1}, "unknown keys"),
    ({"sum_caps": 262}, "not the sum"),
    ({"sum_caps": True}, "not the sum"),
])
def test_wave_file_keys_are_checked(env, over, why):
    env.wave(0, WAVE0, **over)
    env.fails(0, why)


@pytest.mark.parametrize("entries", [[], "x", None])
def test_entries_must_be_a_non_empty_list(env, entries):
    plan = {"wave": 0, "budget_total": 1400, "entries": entries, "sum_caps": 0}
    env.wave(0, WAVE0, text=f"```json wave_plan\n{json.dumps(plan)}\n```\n")
    env.fails(0, "no entries")


def test_a_missing_key_is_an_error(env):
    for key in ("wave", "budget_total", "entries", "sum_caps"):
        plan = {"wave": 0, "budget_total": 1400, "entries": WAVE0, "sum_caps": 263}
        del plan[key]
        env.wave(0, WAVE0, text=f"```json wave_plan\n{json.dumps(plan)}\n```\n")
        env.fails(0, f"key '{key}' is missing")


@pytest.mark.parametrize("bad,why", [
    ({"field": "bsgp_354m25", "method": "C", "cap": 5}, "is not A or B"),
    ({"field": "bsgp_354m25", "method": "B", "cap": 0}, "not an integer >= 1"),
    ({"field": "bsgp_354m25", "method": "B", "cap": True}, "not an integer >= 1"),
    ({"field": "bsgp_354m25", "method": "B", "cap": "105"}, "not an integer >= 1"),
    ({"field": "bsgp_354m25", "method": "B"}, "exactly"),
    ({"field": "bsgp_354m25", "method": "B", "cap": 5, "extra": 1}, "exactly"),
    ({"field": 5, "method": "B", "cap": 5}, "not a string"),
    ("bsgp_354m25", "exactly"),
])
def test_entries_are_checked(env, bad, why):
    plan = {"wave": 0, "budget_total": 1400, "entries": [bad], "sum_caps": 5}
    env.wave(0, WAVE0, text=f"```json wave_plan\n{json.dumps(plan)}\n```\n")
    env.fails(0, why)


def test_json_true_is_not_the_number_one_in_the_wave_or_the_sum(env):
    # `true == 1` in Python: a wave file that says `"wave": true` must not pass as wave 1, nor `"sum_caps": true` as a sum of 1
    env.wave(1, [entry(f) for f in WAVE1_FIELDS], wave=True)
    with pytest.raises(W.PlanError, match="says wave True"):
        W.load_plan(env.caps, 1)
    plan = {"wave": 1, "budget_total": 1400, "entries": [entry("bsgp_337m36", cap=1)], "sum_caps": True}
    env.wave(1, [entry(f) for f in WAVE1_FIELDS], text=f"```json wave_plan\n{json.dumps(plan)}\n```\n")
    with pytest.raises(W.PlanError, match="not the sum"):
        W.load_plan(env.caps, 1)


def test_the_same_field_and_method_twice_is_an_error(env):
    env.wave(0, [entry("bsgp_354m25", "A", 158), entry("bsgp_354m25", "A", 158)])
    env.fails(0, "appears twice")


# ----------------------------------------------------------------------------------------------------------------------
# membership of waves 1-3
# ----------------------------------------------------------------------------------------------------------------------
def test_the_pairs_table_has_ten_pairs_and_wave_1_is_the_other_nine_s1_fields():
    assert [len(W.PAIRS[s]) for s in ("S1", "S2", "S3")] == [5, 2, 3]
    assert len(WAVE1_FIELDS) == 9 and W.G2_FIELD not in WAVE1_FIELDS and "bsgp_030m37" in WAVE1_FIELDS
    assert W.wave_fields(2) == ["bsgp_332m28", "bsgp_333m36", "bsgp_333m24", "bsgp_329m33"] and len(W.wave_fields(3)) == 6


def test_the_pairs_table_equals_the_locks_table():
    rows = re.findall(r"^\| ((?:bsgp|blam|bsth)_\w+) \| (목표|대조) \| \(?(S[123])\)? \|", LOCK.read_text(), re.M)
    assert len(rows) == 20
    from_lock = {(f, role, s) for f, role, s in rows}
    from_code = {(t, "목표", s) for s, ps in W.PAIRS.items() for t, _ in ps} | {(c, "대조", s) for s, ps in W.PAIRS.items() for _, c in ps}
    assert from_lock == from_code


def test_wave_1_is_the_nine_s1_fields_by_method_b_and_never_reduced(env):
    env.after_wave0()
    env.wave(1, [entry(f) for f in WAVE1_FIELDS])
    p = env.plan(1)
    assert p["sum_caps"] == 945 and p["measured"] == 110 and p["remaining"] == 1290 and len(p["entries"]) == 9
    env.wave(1, [entry(f) for f in WAVE1_FIELDS[:-1]])
    env.fails(1, "S1 is never reduced")
    env.wave(1, [entry(f) for f in WAVE1_FIELDS] + [entry("bsgp_332m28")])
    env.fails(1, "do not belong")
    env.wave(1, [entry(f) for f in WAVE1_FIELDS[:-1]] + [entry(WAVE1_FIELDS[-1], "A", 158)])
    env.fails(1, "only method B")


def test_wave_1_may_not_include_the_g2_field_again(env):
    env.after_wave0()
    env.wave(1, [entry(f) for f in WAVE1_FIELDS] + [entry("bsgp_354m25")])
    env.fails(1, "do not belong")


def test_pairs_of_waves_2_and_3_are_whole_or_absent(env):
    env.after_wave1()
    cap = W.cap_from_measured(50)
    env.expected(None, "collect_B_wave2.json", cap)
    env.wave(2, [entry(f, cap=cap) for f in S2_PAIR1])  # the second pair dropped as a whole
    assert len(env.plan(2)["entries"]) == 2
    env.wave(2, [entry(S2_PAIR1[0], cap=cap)])
    env.fails(2, "must be whole or absent")
    env.wave(2, [entry(S2_PAIR1[1], cap=cap), entry(S2_PAIR2[0], cap=cap), entry(S2_PAIR2[1], cap=cap)])
    env.fails(2, "must be whole or absent")


def test_a_wave_after_3_is_not_planned_here(env):
    env.wave(4, WAVE0, text=None, wave=4)
    env.fails(4, "not one of 0-3")


# ----------------------------------------------------------------------------------------------------------------------
# the cap formula (waves 2 and 3)
# ----------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("measured,cap", [(1, 2), (5, 6), (10, 12), (50, 60), (60, 72), (61, 74), (62, 75), (87, 105), (88, 105), (100, 105), (105, 105), (0, 0)])
def test_cap_from_measured_is_ceil_of_1_2_times_in_integers_and_at_most_105(measured, cap):
    assert W.cap_from_measured(measured) == cap  # 1.2 * 60 would be 72.00000000000001 as a float and ceil to 73


def test_wave_2_cap_is_the_formula_of_the_largest_method_b_count_so_far(env):
    env.after_wave0(a=70, b=40)
    env.wave(1, [entry(f) for f in WAVE1_FIELDS])
    for i, f in enumerate(WAVE1_FIELDS):
        env.report(1, f, "B", 60 if i == 3 else 30)
    env.expected(None, "collect_B_wave2.json", 72)
    env.wave(2, [entry(f, cap=72) for f in W.wave_fields(2)])
    p = env.plan(2)
    assert p["max_b_measured"] == 60 and all(e["cap"] == 72 for e in p["entries"])
    assert p["measured"] == 70 + 40 + 8 * 30 + 60
    for wrong in (71, 73):
        env.wave(2, [entry(f, cap=wrong) for f in W.wave_fields(2)])
        env.fails(2, r"= 72 ")


def test_an_incomplete_method_b_run_counts_with_its_sent_count_in_the_maximum(env):
    env.after_wave0(a=70, b=40)
    env.wave(1, [entry(f) for f in WAVE1_FIELDS])
    for i, f in enumerate(WAVE1_FIELDS):
        if i == 0:
            env.report(1, f, "B", 105, kind="incomplete")
        else:
            env.report(1, f, "B", 30)
    env.expected(None, "collect_B_wave2.json", 105)
    env.wave(2, [entry(f, cap=105) for f in W.wave_fields(2)])
    assert env.plan(2)["max_b_measured"] == 105


def test_the_method_a_count_is_not_in_the_method_b_maximum(env):
    env.after_wave0(a=150, b=10)
    env.wave(1, [entry(f) for f in WAVE1_FIELDS])
    for f in WAVE1_FIELDS:
        env.report(1, f, "B", 10)
    env.expected(None, "collect_B_wave2.json", 12)
    env.wave(2, [entry(f, cap=12) for f in W.wave_fields(2)])
    assert env.plan(2)["max_b_measured"] == 10


def test_waves_0_and_1_use_the_fixed_method_b_cap_105(env):
    env.after_wave0()
    env.wave(1, [entry(f, cap=104) for f in WAVE1_FIELDS])
    env.fails(1, "method-B cap is 105")


# ----------------------------------------------------------------------------------------------------------------------
# the gates and wave 0 complete
# ----------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("gates", [None, {}, {"g2": "pass"}, {"g1_early": "pass"}, {"g2": "fail", "g1_early": "pass"}, {"g2": "pass", "g1_early": "fail"}, {"g2": True, "g1_early": True}, "pass"])
def test_wave_1_needs_g2_and_the_early_g1_to_say_pass(env, gates):
    env.after_wave0()
    env.wave(1, [entry(f) for f in WAVE1_FIELDS], gates=gates)
    env.fails(1, "must say g2 and g1_early")


def test_wave_0_needs_no_gates(env):
    env.wave(0, WAVE0, gates=None)
    env.plan(0)


@pytest.mark.parametrize("which", ["A", "B"])
def test_wave_1_needs_both_runs_of_wave_0_complete(env, which):
    env.wave(0, WAVE0)
    env.report(0, "bsgp_354m25", "A", 70, kind="incomplete" if which == "A" else "complete")
    env.report(0, "bsgp_354m25", "B", 40, kind="incomplete" if which == "B" else "complete")
    env.wave(1, [entry(f) for f in WAVE1_FIELDS])
    env.fails(1, "needs method A and B of wave 0 complete")


def test_an_earlier_run_without_a_report_stops_the_planning(env):
    env.wave(0, WAVE0)
    env.report(0, "bsgp_354m25", "A", 70)
    env.wave(1, [entry(f) for f in WAVE1_FIELDS])
    env.fails(1, "wave 0 bsgp_354m25 method B has no report")


def test_a_later_wave_needs_the_reports_of_the_earlier_ones_too(env):
    env.after_wave0()
    env.wave(1, [entry(f) for f in WAVE1_FIELDS])
    for f in WAVE1_FIELDS[:-1]:
        env.report(1, f, "B", 30)
    env.expected(None, "collect_B_wave2.json", 36)
    env.wave(2, [entry(f, cap=36) for f in W.wave_fields(2)])
    env.fails(2, f"wave 1 {WAVE1_FIELDS[-1]} method B has no report")


def test_the_tool_never_reads_a_later_wave_file(env):
    env.after_wave0()
    env.wave(1, [entry(f) for f in WAVE1_FIELDS])
    assert not (env.caps / "wave2.md").exists()
    assert env.plan(1)["wave"] == 1  # wave 2's file is not needed, and nothing in the output points at it


# ----------------------------------------------------------------------------------------------------------------------
# the budget
# ----------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("a,b,ok", [(250, 205, True), (251, 205, False), (250, 206, False), (0, 0, True)])
def test_a_wave_starts_only_if_its_caps_fit_into_1400_minus_the_measured_count(env, a, b, ok):
    env.after_wave0(a=a, b=b)
    env.wave(1, [entry(f) for f in WAVE1_FIELDS])  # 945 requests at most
    if ok:
        assert env.plan(1)["remaining"] == 1400 - a - b
    else:
        env.fails(1, r"add up to 945, more than the \d+ requests left")


def test_the_measured_count_is_summed_over_all_earlier_waves_and_methods(env):
    env.after_wave1(sent=20)  # wave 0: A 70, B 40; wave 1: nine fields of 20
    cap = W.cap_from_measured(40)  # the largest method-B count is the 40 of wave 0
    env.expected(None, "collect_B_wave2.json", cap)
    env.wave(2, [entry(f, cap=cap) for f in W.wave_fields(2)])
    p = env.plan(2)
    assert p["measured"] == 70 + 40 + 9 * 20 and len(p["runs_counted"]) == 11 and cap == 48
    assert {(r["wave"], r["method"]) for r in p["runs_counted"]} == {(0, "A"), (0, "B"), (1, "B")}


# ----------------------------------------------------------------------------------------------------------------------
# reports
# ----------------------------------------------------------------------------------------------------------------------
def test_a_field_with_a_report_in_this_wave_is_not_planned_again(env):
    env.wave(0, WAVE0)
    env.report(0, "bsgp_354m25", "B", 0, kind="incomplete")
    env.fails(0, "already has a report")


def test_both_report_files_in_one_run_folder_is_an_error(env):
    env.wave(0, WAVE0)
    env.report(0, "bsgp_354m25", "B", 10)
    env.report(0, "bsgp_354m25", "B", 10, kind="incomplete")
    env.fails(0, "both collect_report.json and incomplete.json")


@pytest.mark.parametrize("content,why", [("not json", "cannot be read"), ('{"status": "x"}', "cannot be read"), ('{"sent_total": "5"}', "not a count"), ('{"sent_total": -1}', "not a count"),
                                          ('{"sent_total": true}', "not a count"), ("[1]", "cannot be read")])
def test_a_report_that_is_not_a_count_stops_the_planning(env, content, why):
    env.after_wave0()
    (W.run_dir(env.out, 0, "bsgp_354m25", "B") / "collect_report.json").write_text(content)
    env.wave(1, [entry(f) for f in WAVE1_FIELDS])
    env.fails(1, why)


# ----------------------------------------------------------------------------------------------------------------------
# files the wave needs
# ----------------------------------------------------------------------------------------------------------------------
def test_the_expected_values_file_must_exist_and_name_the_entrys_cap(env):
    env.wave(0, WAVE0)
    (env.exp / "collect_A.json").unlink()
    env.fails(0, "collect_A.json does not exist")
    env.expected(None, "collect_A.json", 157)
    env.fails(0, "says HTTP_CAP 157, the wave file says 158")
    (env.exp / "collect_A.json").write_text(json.dumps({"effective": {}}))
    env.fails(0, "no effective.HTTP_CAP")
    (env.exp / "collect_A.json").write_text("nope")
    env.fails(0, "no effective.HTTP_CAP")


def test_waves_2_and_3_have_their_own_expected_files(env):
    assert W.expected_name(0, "A") == "collect_A.json" and W.expected_name(0, "B") == "collect_B.json" and W.expected_name(1, "B") == "collect_B.json"
    assert W.expected_name(2, "B") == "collect_B_wave2.json" and W.expected_name(3, "B") == "collect_B_wave3.json"
    env.after_wave1(sent=50)
    env.wave(2, [entry(f, cap=60) for f in W.wave_fields(2)])
    env.fails(2, "collect_B_wave2.json does not exist")


def test_the_stored_field_json_must_exist(env):
    env.wave(0, WAVE0)
    (env.fields / "bsgp_354m25" / "field.json").unlink()
    env.fails(0, "field.json does not exist")


# ----------------------------------------------------------------------------------------------------------------------
# the output and the command line
# ----------------------------------------------------------------------------------------------------------------------
def test_the_matrices_and_flags_for_a_workflow(env):
    env.wave(0, WAVE0)
    lines = dict(line.split("=", 1) for line in W.github_lines(env.plan(0)))
    assert lines["wave"] == "0" and lines["sum_caps"] == "263" and lines["measured"] == "0" and lines["remaining"] == "1400"
    assert lines["has_a"] == "true" and lines["has_b"] == "true"
    a, b = json.loads(lines["matrix_a"]), json.loads(lines["matrix_b"])
    assert [e["method"] for e in a["include"]] == ["A"] and [e["method"] for e in b["include"]] == ["B"]
    assert " " not in lines["matrix_a"] and " " not in lines["matrix_b"] and set(a["include"][0]) == {"field", "method", "cap", "expected", "field_json", "out"}
    env.after_wave0()
    env.wave(1, [entry(f) for f in WAVE1_FIELDS])
    lines = dict(line.split("=", 1) for line in W.github_lines(env.plan(1)))
    assert lines["has_a"] == "false" and lines["has_b"] == "true" and json.loads(lines["matrix_a"]) == {"include": []} and len(json.loads(lines["matrix_b"])["include"]) == 9


def test_main_writes_the_github_output_and_exits_0(env, tmp_path, capsys):
    env.wave(0, WAVE0)
    gh = tmp_path / "gh_out"
    args = ["--wave", "0", "--caps-dir", str(env.caps), "--out-root", str(env.out), "--fields-root", str(env.fields), "--expected-dir", str(env.exp), "--github-output", str(gh)]
    assert W.main(args) == 0
    assert json.loads(capsys.readouterr().out)["sum_caps"] == 263
    assert "has_a=true" in gh.read_text() and "matrix_b=" in gh.read_text()


def test_main_without_a_github_output_file_only_prints(env, capsys):
    env.wave(0, WAVE0)
    args = ["--wave", "0", "--caps-dir", str(env.caps), "--out-root", str(env.out), "--fields-root", str(env.fields), "--expected-dir", str(env.exp)]
    assert W.main(args) == 0
    assert json.loads(capsys.readouterr().out)["wave"] == 0


def test_main_exits_1_with_the_reason_on_stderr_and_writes_no_github_output(env, tmp_path, capsys):
    gh = tmp_path / "gh_out"
    args = ["--wave", "1", "--caps-dir", str(env.caps), "--out-root", str(env.out), "--fields-root", str(env.fields), "--expected-dir", str(env.exp), "--github-output", str(gh)]
    assert W.main(args) == 1
    cap = capsys.readouterr()
    assert "[wave 1] NOT STARTED" in cap.err and cap.out == "" and not gh.exists()


def test_the_path_helper_gives_repo_relative_paths_and_leaves_outside_paths_alone(tmp_path):
    assert W._rel(W.REPO / "v2" / "x.json") == "v2/x.json"
    assert W._rel(tmp_path / "x.json") == (tmp_path / "x.json").as_posix()


def test_the_planner_imports_only_the_standard_library():
    tree = ast.parse((V2 / "benchmark" / "e7b_wave_plan.py").read_text())
    mods = {a.name.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names} | {n.module.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    assert mods <= {"argparse", "json", "re", "sys", "pathlib", "__future__"}


def test_the_command_line_runs_as_a_script(tmp_path):
    r = subprocess.run([sys.executable, str(V2 / "benchmark" / "e7b_wave_plan.py"), "--wave", "1", "--caps-dir", str(tmp_path)], capture_output=True, text=True)
    assert r.returncode == 1 and "NOT STARTED" in r.stderr


# ----------------------------------------------------------------------------------------------------------------------
# the real files
# ----------------------------------------------------------------------------------------------------------------------
REAL_CAPS = V2 / "benchmark" / "independent_fields_b_scores" / "e7b_rless_stage4" / "wave_caps"
REAL_EXPECTED = V2 / "benchmark" / "independent_fields_b_scores" / "e7b_rless_stage4" / "expected_effective"


def test_the_real_wave_0_file_and_the_real_expected_files_fit_together(tmp_path):
    fields = tmp_path / "fields"
    (fields / "bsgp_354m25").mkdir(parents=True)
    (fields / "bsgp_354m25" / "field.json").write_text("{}")
    p = W.plan_wave(0, REAL_CAPS, tmp_path / "out", fields, REAL_EXPECTED)
    assert p["sum_caps"] == 263 and p["remaining"] == 1400
    assert [(e["method"], e["cap"]) for e in p["entries"]] == [("A", 158), ("B", 105)]


def test_code_and_data_are_two_checkouts_the_matrix_paths_follow_the_roots(tmp_path, capsys):
    # the code checkout holds the wave files and the expected files (the real ones here); the data checkout (validation-data) holds field.json, the reports and the outputs
    data = tmp_path / "data"
    fj = data / "v2" / "benchmark" / "independent_fields_b" / "bsgp_354m25" / "field.json"
    fj.parent.mkdir(parents=True)
    fj.write_text("{}")
    gh = tmp_path / "gh_out"
    args = ["--wave", "0", "--out-root", str(data / "v2" / "benchmark" / "e7b_stage4_collect"), "--fields-root", str(data / "v2" / "benchmark" / "independent_fields_b"),
            "--data-root", str(data), "--github-output", str(gh)]
    assert W.main(args) == 0
    plan = json.loads(capsys.readouterr().out)
    base = "v2/benchmark/independent_fields_b_scores/e7b_rless_stage4/expected_effective"
    by_method = {e["method"]: e for e in plan["entries"]}
    assert by_method["A"]["expected"] == f"{base}/collect_A.json" and by_method["B"]["expected"] == f"{base}/collect_B.json"  # relative to the CODE checkout
    for m in "AB":  # relative to the DATA checkout
        assert by_method[m]["field_json"] == "v2/benchmark/independent_fields_b/bsgp_354m25/field.json"
        assert by_method[m]["out"] == f"v2/benchmark/e7b_stage4_collect/wave0/bsgp_354m25/method_{m}"
    matrix_a = [ln for ln in gh.read_text().splitlines() if ln.startswith("matrix_a=")][0]
    assert '"out":"v2/benchmark/e7b_stage4_collect/wave0/bsgp_354m25/method_A"' in matrix_a


def test_the_reports_of_the_earlier_waves_are_read_from_the_data_checkout(env, tmp_path):
    env.after_wave0()
    env.wave(1, [entry(f) for f in WAVE1_FIELDS])
    # the same reports, looked for under another root: not found, so the planning stops (an earlier run without a report is never skipped)
    with pytest.raises(W.PlanError, match="has no report"):
        W.plan_wave(1, env.caps, tmp_path / "elsewhere", env.fields, env.exp, tmp_path)
    p = W.plan_wave(1, env.caps, env.out, env.fields, env.exp, tmp_path)
    assert p["measured"] == 110 and all(e["out"].startswith("out/wave1/") and e["field_json"].startswith("fields/") for e in p["entries"])


def test_the_real_wave_0_file_states_the_worst_case_and_the_budget():
    text = (REAL_CAPS / "wave0.md").read_text()
    assert "263" in text and "1,400" in text and "158" in text and "105" in text
    assert "자동으로" in text  # says that no wave starts another


def test_the_default_data_root_is_the_top_of_the_code_checkout_in_the_function_and_on_the_command_line(monkeypatch):
    # the workflow always passes --data-root; these defaults are what a caller without it gets: the paths are then relative to the repo top, as before the two-checkout change
    assert inspect.signature(W.plan_wave).parameters["data_root"].default == W.REPO
    assert inspect.signature(W._rel).parameters["root"].default == W.REPO
    seen = {}

    def capture(self, args=None, namespace=None):
        seen["data_root"] = self.get_default("data_root")
        raise SystemExit(0)

    monkeypatch.setattr(argparse.ArgumentParser, "parse_args", capture)
    with pytest.raises(SystemExit):
        W.main(["--wave", "0"])
    assert seen["data_root"] == W.REPO


# ----------------------------------------------------------------------------------------------------------------------
# requests outside the waves and the VizieR diagnostic count in the 1,400 (evaluation session, 2026-12-10 18:30Z)
# ----------------------------------------------------------------------------------------------------------------------
def outside_text(entries=None, total=None, extra_top=None, prose="notes"):
    entries = entries if entries is not None else [
        {"id": "X1", "when": "t", "session": "s", "requests": 3, "by_host": {"a.example": 2, "b.example": 1}, "summary": "x"},
        {"id": "X2", "when": "t", "session": "s", "requests": 4, "by_host": {"a.example": 4}, "summary": "y"}]
    data = {"entries": entries, "total": sum(e["requests"] for e in entries if isinstance(e, dict) and isinstance(e.get("requests"), int)) if total is None else total}
    data.update(extra_top or {})
    return f"# ledger\n\n{prose}\n\n```json outside_requests\n{json.dumps(data, indent=1)}\n```\n"


def write_outside(tmp_path, text=None, name="outside.md"):
    p = tmp_path / name
    p.write_text(outside_text() if text is None else text)
    return p


def write_diag(root, run, sent, report=True):
    d = root / run
    d.mkdir(parents=True)
    if report:
        (d / W.DIAG_REPORT).write_text(json.dumps({"sent_total": sent, "status": "complete"}))
    return d


def test_the_real_outside_ledger_counts_the_eighteen_requests_of_2026_12_10():
    got = W.load_outside(W.OUTSIDE_FILE)
    assert got["total"] == 18 and got["entries"] == [{"id": "O1", "requests": 2}, {"id": "O2", "requests": 6}, {"id": "O3", "requests": 10}]
    # 240 (wave 0) + 18 = 258, and with the 37 requests of the VizieR diagnostic 295: the figure the evaluation session and the research-direction session agreed on (report 7.13, 21:37Z)
    assert 240 + got["total"] == 258 and 240 + got["total"] + 37 == 295


def test_the_real_outside_ledger_holds_no_response_values():
    # the six accidental responses are not to be passed on before the diagnostic is done; the ledger names requests, never answers
    text = W.OUTSIDE_FILE.read_text()
    for token in ("404", "ReadTimeout", "ConnectionError", "Timeout", "HTML"):
        assert token not in text, token
    assert not re.search(r"\b200\b", text)
    assert "I/239/hip_main" in text and "18:27Z" in text and "15:40:35Z" in text


def test_the_real_outside_ledger_names_every_mirror_it_counts():
    block = json.loads(W.OUTSIDE_BLOCK.findall(W.OUTSIDE_FILE.read_text())[0])
    o2 = [e for e in block["entries"] if e["id"] == "O2"][0]
    assert sorted(o2["by_host"]) == sorted(["vizier.cds.unistra.fr", "vizier.cfa.harvard.edu", "vizier.nao.ac.jp", "vizier.iucaa.in", "vizier.china-vo.org", "vizier.idia.ac.za"])
    assert set(o2["by_host"].values()) == {1}


def test_the_real_outside_ledger_names_every_host_of_o3():
    # O3 (investigation session, 21:32Z): ten requests on seven VizieR hosts, among them the legacy name vizier.u-strasbg.fr that the collectors' VIZIER_HOSTS does not list but that is a VizieR host all the same
    block = json.loads(W.OUTSIDE_BLOCK.findall(W.OUTSIDE_FILE.read_text())[0])
    o3 = [e for e in block["entries"] if e["id"] == "O3"][0]
    assert o3["requests"] == 10 and o3["session"] == "investigation" and o3["when"] == "2026-12-10T21:32Z"
    assert o3["by_host"] == {"vizier.cds.unistra.fr": 3, "vizier.cfa.harvard.edu": 2, "vizier.u-strasbg.fr": 1, "vizier.idia.ac.za": 1, "vizier.iucaa.in": 1, "vizier.nao.ac.jp": 1, "vizier.china-vo.org": 1}
    assert all(h.startswith("vizier.") for h in o3["by_host"])


def test_the_ledger_text_agrees_with_its_machine_block_on_the_entries():
    # a person reads the headings, the planner reads the block: an entry that is in only one of them is a half-edited ledger
    text = W.OUTSIDE_FILE.read_text()
    block = json.loads(W.OUTSIDE_BLOCK.findall(text)[0])
    headings = re.findall(r"^### (O\d+) ", text, re.M)
    assert headings == [e["id"] for e in block["entries"]] == ["O1", "O2", "O3"]


def test_outside_requests_are_added_to_the_measured_count(env, tmp_path):
    env.after_wave0()  # 70 + 40
    env.wave(1, [entry(f) for f in WAVE1_FIELDS])
    p = W.plan_wave(1, env.caps, env.out, env.fields, env.exp, outside_file=write_outside(tmp_path))
    assert p["measured"] == 110 + 7 and p["measured_waves"] == 110 and p["measured_outside"] == 7 and p["measured_diag"] == 0
    assert p["remaining"] == 1400 - 117 and p["outside_counted"] == [{"id": "X1", "requests": 3}, {"id": "X2", "requests": 4}]


def test_without_an_outside_file_the_function_counts_only_the_waves(env):
    env.after_wave0()
    env.wave(1, [entry(f) for f in WAVE1_FIELDS])
    p = env.plan(1)
    assert p["measured"] == 110 and p["measured_outside"] == 0 and p["outside_counted"] == []


def test_the_outside_count_applies_to_wave_0_as_well(env, tmp_path):
    env.wave(0, WAVE0)
    p = W.plan_wave(0, env.caps, env.out, env.fields, env.exp, outside_file=write_outside(tmp_path))
    assert p["measured"] == 7 and p["remaining"] == 1393


def test_the_outside_count_can_stop_a_wave_that_would_have_fitted(env, tmp_path):
    env.after_wave0(a=100, b=100)  # 200
    env.wave(1, [entry(f) for f in WAVE1_FIELDS])  # 945: fits 1400 - 200 = 1200, not 1200 - 300
    W.plan_wave(1, env.caps, env.out, env.fields, env.exp, outside_file=write_outside(tmp_path))
    big = [{"id": "X", "when": "t", "session": "s", "requests": 300, "by_host": {"h": 300}, "summary": "s"}]
    with pytest.raises(W.PlanError, match="more than the"):
        W.plan_wave(1, env.caps, env.out, env.fields, env.exp, outside_file=write_outside(tmp_path, outside_text(big)))


def test_a_missing_outside_file_stops_the_planning(env, tmp_path):
    env.wave(0, WAVE0)
    with pytest.raises(W.PlanError, match="cannot be counted without it"):
        W.plan_wave(0, env.caps, env.out, env.fields, env.exp, outside_file=tmp_path / "nope.md")


def _entry(**over):
    e = {"id": "X1", "when": "t", "session": "s", "requests": 3, "by_host": {"a": 3}, "summary": "x"}
    e.update(over)
    return e


@pytest.mark.parametrize("text, why", [
    ("# no block\n", "found 0"),
    (outside_text() + outside_text(), "found 2"),
    ("```json outside_requests\n{not json}\n```\n", "not valid JSON"),
    ("```json outside_requests\n[]\n```\n", "exactly the keys"),
    (outside_text(extra_top={"note": "x"}), "exactly the keys"),
    (outside_text([_entry(extra=1)]), "an entry must have exactly"),
    (outside_text(["x"]), "an entry must have exactly"),
    (outside_text([_entry(), _entry()]), "appears twice"),
    (outside_text([_entry(id=1)]), "not a string"),
    (outside_text([_entry(by_host={"a": 2})]), "do not add up"),
    (outside_text([_entry(by_host={})]), "non-empty object"),
    (outside_text([_entry(by_host="a")]), "non-empty object"),
    (outside_text([_entry(requests=True, by_host={"a": 1})]), "not a count"),
    (outside_text([_entry(requests=-1, by_host={"a": -1})]), "not a count"),
    (outside_text([_entry(requests="3")]), "not a count"),
    (outside_text([_entry()], total=4), "not the sum"),
    (outside_text([_entry()], total=True), "not a count"),
    (outside_text("x"), "is not a list"),
])
def test_the_outside_ledger_is_checked_strictly(tmp_path, text, why):
    with pytest.raises(W.PlanError, match=why):
        W.load_outside(write_outside(tmp_path, text))


@pytest.mark.parametrize("drop", ["entries", "total"])
def test_an_outside_ledger_missing_a_top_level_key_is_a_plan_error_not_a_crash(tmp_path, drop):
    data = {"entries": [], "total": 0}
    del data[drop]
    with pytest.raises(W.PlanError, match="exactly the keys"):
        W.load_outside(write_outside(tmp_path, f"```json outside_requests\n{json.dumps(data)}\n```\n"))


@pytest.mark.parametrize("drop", sorted(W.OUTSIDE_ENTRY_KEYS))
def test_an_outside_entry_missing_a_key_is_a_plan_error_not_a_crash(tmp_path, drop):
    e = _entry()
    del e[drop]
    with pytest.raises(W.PlanError, match="an entry must have exactly"):
        W.load_outside(write_outside(tmp_path, outside_text([e], total=3)))


def test_an_empty_outside_ledger_counts_zero(tmp_path):
    assert W.load_outside(write_outside(tmp_path, outside_text([], total=0))) == {"total": 0, "entries": []}


def test_diagnostic_runs_are_added_to_the_measured_count(env, tmp_path):
    env.after_wave0()
    env.wave(1, [entry(f) for f in WAVE1_FIELDS])
    diag = tmp_path / "diag"
    write_diag(diag, "vizier_bsgp_354m25", 44)
    p = W.plan_wave(1, env.caps, env.out, env.fields, env.exp, outside_file=write_outside(tmp_path), diag_root=diag)
    assert p["measured"] == 110 + 7 + 44 and p["measured_diag"] == 44 and p["diag_counted"] == [{"run": "vizier_bsgp_354m25", "sent": 44}]


def test_every_diagnostic_run_is_summed(tmp_path):
    diag = tmp_path / "diag"
    write_diag(diag, "run_a", 50)
    write_diag(diag, "run_b", 31)
    assert W.load_diag(diag) == {"total": 81, "runs": [{"run": "run_a", "sent": 50}, {"run": "run_b", "sent": 31}]}


def test_no_diagnostic_folder_means_no_diagnostic_ran(tmp_path):
    assert W.load_diag(tmp_path / "missing") == {"total": 0, "runs": []}
    (tmp_path / "diag").mkdir()
    (tmp_path / "diag" / "README.md").write_text("a file, not a run")
    assert W.load_diag(tmp_path / "diag") == {"total": 0, "runs": []}


def test_a_diagnostic_run_without_a_report_stops_the_planning(tmp_path):
    diag = tmp_path / "diag"
    write_diag(diag, "run_a", 10)
    write_diag(diag, "run_b", 0, report=False)
    with pytest.raises(W.PlanError, match="cannot be counted"):
        W.load_diag(diag)


@pytest.mark.parametrize("content", ["{not json", json.dumps({"status": "complete"}), json.dumps({"sent_total": "50"}), json.dumps({"sent_total": True}), json.dumps({"sent_total": -1}), json.dumps([1])])
def test_an_unreadable_diagnostic_report_stops_the_planning(tmp_path, content):
    d = write_diag(tmp_path / "diag", "run_a", 1)
    (d / W.DIAG_REPORT).write_text(content)
    with pytest.raises(W.PlanError):
        W.load_diag(tmp_path / "diag")


def test_main_reads_the_real_outside_ledger_and_the_diagnostic_folder_next_to_the_out_root(tmp_path, capsys):
    data = tmp_path / "data"
    fj = data / "v2" / "benchmark" / "independent_fields_b" / "bsgp_354m25" / "field.json"
    fj.parent.mkdir(parents=True)
    fj.write_text("{}")
    write_diag(data / "v2" / "benchmark" / "e7b_diag", "vizier_bsgp_354m25", 50)
    args = ["--wave", "0", "--out-root", str(data / "v2" / "benchmark" / "e7b_stage4_collect"), "--fields-root", str(data / "v2" / "benchmark" / "independent_fields_b"), "--data-root", str(data)]
    assert W.main(args) == 0
    plan = json.loads(capsys.readouterr().out)
    assert plan["measured_outside"] == 18 and plan["measured_diag"] == 50 and plan["measured"] == 68 and plan["remaining"] == 1332


def test_main_passes_the_lock_folders_ledger_and_the_sibling_diag_folder_to_the_planner(monkeypatch):
    seen = {}

    def fake(wave, caps, out, fields, expected, data_root, outside_file, diag_root):
        seen.update(outside_file=outside_file, diag_root=diag_root)
        raise W.PlanError("stop")

    monkeypatch.setattr(W, "plan_wave", fake)
    assert W.main(["--wave", "0", "--out-root", "/x/data/v2/benchmark/e7b_stage4_collect"]) == 1
    assert seen["outside_file"] == W.OUTSIDE_FILE == W.STAGE4 / "outside_workflow_requests.md"
    assert seen["diag_root"] == Path("/x/data/v2/benchmark/e7b_diag")
    assert W.main(["--wave", "0", "--out-root", "/x/o", "--diag-root", "/y/d", "--outside-file", "/z/o.md"]) == 1
    assert seen["outside_file"] == Path("/z/o.md") and seen["diag_root"] == Path("/y/d")


def test_the_workflow_needs_no_new_flag_because_the_diag_folder_sits_next_to_the_out_root():
    wf = (V2.parent / ".github" / "workflows" / "v2_e7b_stage4.yml").read_text()
    assert "--out-root data/v2/benchmark/e7b_stage4_collect" in wf and "--diag-root" not in wf
