#!/usr/bin/env python3
"""E7b waves: check ``wave_caps/wave<N>.md`` against the lock and print what the workflow may start (lock ``PREREG_E7B_RLESS_STAGE4_2026-12-10.md``, section A3).

    python v2/benchmark/e7b_wave_plan.py --wave 1 [--github-output FILE]

What it enforces (all of it from the lock, nothing new):

* **The wave file is machine-readable.**  ``wave_caps/wave<N>.md`` holds exactly one fenced block ``json wave_plan`` with ``wave``, ``budget_total`` (1,400), ``entries`` (``field``, ``method``, ``cap``) and
  ``sum_caps``; for waves 1-3 also ``gates`` (``g2`` and ``g1_early`` both ``"pass"``).  Unknown keys are an error (a typo must not pass silently); ``sum_caps`` must be the sum of the caps.
* **Who runs in which wave.**  Wave 0 = ``bsgp_354m25`` by method A (cap 158) and method B (cap 105).  Wave 1 = the other nine S1 fields, method B, cap 105 each.  Waves 2 and 3 = S2 and S3 pairs, method B; a pair is
  whole or absent (the lock drops pairs, never single fields), and the cap is ``min(105, ceil(1.2 x the largest method-B count measured so far))`` (integer arithmetic).
* **The cumulative count.**  What the earlier waves sent is read from the reports in ``--out-root`` (``collect_report.json`` / ``incomplete.json``, field ``sent_total``), never typed by hand.  A wave starts only if
  ``sum of its caps <= 1,400 - measured``.  An earlier run without a report stops the planning (the requests it may have sent cannot be counted); a field that has a report in this wave already is not planned again.
* **Requests outside the waves count too** (evaluation session, 2026-12-10 18:30Z).  ``measured`` is the sum of three things: the wave reports; the requests that went out outside a workflow, from the machine-readable block
  of ``outside_workflow_requests.md`` in the lock folder (``--outside-file``; a missing or unreadable file stops the planning); and the VizieR diagnostic runs, one folder per run under ``--diag-root`` (default: ``e7b_diag``
  next to ``--out-root``), each with a ``diag_report.json`` whose ``sent_total`` is added.  A diagnostic folder without a readable report stops the planning, as an earlier wave without a report does.
* **Wave 1 needs wave 0 complete** (method A and B both ``complete``); every later wave needs the earlier wave's runs to have reports.  The tool starts one wave per call and never chains.
* The expected-values file of every entry exists and names the entry's cap, and the stored ``field.json`` of the field exists.
* **Code and data are two checkouts** (evaluation session review of f23f6b08): the code (this tool, the wave files, the expected-values files, the driver) is the working commit; the stored ``field.json`` files, the
  reports of the earlier waves and the new outputs are on the ``validation-data`` branch.  ``--fields-root`` and ``--out-root`` point into the data checkout, ``--data-root`` is that checkout's top folder:
  the ``field_json`` and ``out`` paths of the matrix are relative to it, the ``expected`` path is relative to the code checkout (the folder above ``v2/``).

The output is JSON on stdout and, with ``--github-output``, ``name=value`` lines for a workflow (``has_a``, ``has_b``, ``matrix_a``, ``matrix_b`` ...).  Exit 0 the wave may start, 1 it may not (the reasons are on stderr).
Only the standard library is used, so the planning job needs no ``pip install``.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
STAGE4 = HERE / "independent_fields_b_scores" / "e7b_rless_stage4"

BUDGET = 1400
CAP_A = 158
CAP_B_MAX = 105
G2_FIELD = "bsgp_354m25"
# (target, control) of the ten pairs, by stratum (lock section A7 table)
PAIRS = {
    "S1": [("bsgp_337m36", "bsgp_336m32"), ("bsgp_342m34", "bsgp_045m32"), ("bsgp_343m25", "bsgp_041m23"), ("bsgp_345m29", "bsgp_040m33"), ("bsgp_354m25", "bsgp_030m37")],
    "S2": [("bsgp_332m28", "bsgp_333m36"), ("bsgp_333m24", "bsgp_329m33")],
    "S3": [("blam_263p09", "blam_266p15"), ("bsth_300m27", "bsth_189m36"), ("bsth_302m32", "bsth_095m80")],
}
WAVE_STRATUM = {1: "S1", 2: "S2", 3: "S3"}
PLAN_KEYS = {"wave", "budget_total", "entries", "sum_caps", "gates", "note"}
ENTRY_KEYS = {"field", "method", "cap"}
BLOCK = re.compile(r"^```json wave_plan[ \t]*\n(.*?)\n```[ \t]*$", re.S | re.M)
OUTSIDE_FILE = STAGE4 / "outside_workflow_requests.md"
OUTSIDE_BLOCK = re.compile(r"^```json outside_requests[ \t]*\n(.*?)\n```[ \t]*$", re.S | re.M)
OUTSIDE_KEYS = {"entries", "total"}
OUTSIDE_ENTRY_KEYS = {"id", "when", "session", "requests", "by_host", "summary"}
DIAG_REPORT = "diag_report.json"
DIAG_DIRNAME = "e7b_diag"


class PlanError(Exception):
    pass


def wave_fields(wave: int) -> list[str]:
    """The fields a wave may hold (method B), in lock order."""
    if wave == 1:
        return [f for pair in PAIRS["S1"] for f in pair if f != G2_FIELD]
    return [f for pair in PAIRS[WAVE_STRATUM[wave]] for f in pair]


def cap_from_measured(max_sent: int) -> int:
    """``min(105, ceil(1.2 x max_sent))`` in integer arithmetic (1.2 * 60 is 72.00000000000001 as a float)."""
    return min(CAP_B_MAX, (max_sent * 12 + 9) // 10)


def expected_name(wave: int, method: str) -> str:
    if method == "A":
        return "collect_A.json"
    return "collect_B.json" if wave < 2 else f"collect_B_wave{wave}.json"


def run_dir(out_root: Path, wave: int, field: str, method: str) -> Path:
    return out_root / f"wave{wave}" / field / f"method_{method}"


def load_plan(caps_dir: Path, wave: int) -> dict:
    """Parse and check the structure of ``wave<wave>.md`` (not yet against the other waves)."""
    path = caps_dir / f"wave{wave}.md"
    if not path.is_file():
        raise PlanError(f"{path} does not exist: write the wave file (caps, sum, measured values) and commit it before the wave is started")
    blocks = BLOCK.findall(path.read_text())
    if len(blocks) != 1:
        raise PlanError(f"{path.name}: expected exactly one ```json wave_plan block, found {len(blocks)}")
    try:
        plan = json.loads(blocks[0])
    except ValueError as exc:
        raise PlanError(f"{path.name}: the wave_plan block is not valid JSON ({exc})") from exc
    if not isinstance(plan, dict):
        raise PlanError(f"{path.name}: the wave_plan block is not an object")
    extra = sorted(set(plan) - PLAN_KEYS)
    if extra:
        raise PlanError(f"{path.name}: unknown keys {extra}")
    for key in ("wave", "budget_total", "entries", "sum_caps"):
        if key not in plan:
            raise PlanError(f"{path.name}: key '{key}' is missing")
    if plan["wave"] != wave or isinstance(plan["wave"], bool):
        raise PlanError(f"{path.name}: says wave {plan['wave']!r}")
    if plan["budget_total"] != BUDGET:
        raise PlanError(f"{path.name}: budget_total {plan['budget_total']!r}, the lock says {BUDGET}")
    entries = plan["entries"]
    if not isinstance(entries, list) or not entries:
        raise PlanError(f"{path.name}: no entries")
    seen = set()
    for e in entries:
        if not isinstance(e, dict) or set(e) != ENTRY_KEYS:
            raise PlanError(f"{path.name}: an entry must have exactly {sorted(ENTRY_KEYS)}: {e!r}")
        if e["method"] not in ("A", "B"):
            raise PlanError(f"{path.name}: method {e['method']!r} is not A or B")
        if not isinstance(e["cap"], int) or isinstance(e["cap"], bool) or e["cap"] < 1:
            raise PlanError(f"{path.name}: cap {e['cap']!r} of {e['field']} is not an integer >= 1")
        if not isinstance(e["field"], str):
            raise PlanError(f"{path.name}: field {e['field']!r} is not a string")
        key = (e["field"], e["method"])
        if key in seen:
            raise PlanError(f"{path.name}: {key} appears twice")
        seen.add(key)
    total = sum(e["cap"] for e in entries)
    if plan["sum_caps"] != total or isinstance(plan["sum_caps"], bool):
        raise PlanError(f"{path.name}: sum_caps {plan['sum_caps']!r} is not the sum of the caps ({total})")
    return plan


def check_membership(plan: dict, wave: int) -> None:
    """Who runs in this wave, by which method."""
    entries = plan["entries"]
    if wave == 0:
        want = {(G2_FIELD, "A", CAP_A), (G2_FIELD, "B", CAP_B_MAX)}
        got = {(e["field"], e["method"], e["cap"]) for e in entries}
        if got != want or len(entries) != 2:
            raise PlanError(f"wave 0 must be {sorted(want)}, not {sorted(got)}")
        return
    if wave not in WAVE_STRATUM:
        raise PlanError(f"wave {wave} is not one of 0-3 (a re-run of incomplete fields is planned by hand)")
    if any(e["method"] != "B" for e in entries):
        raise PlanError(f"wave {wave}: only method B runs after wave 0")
    fields = [e["field"] for e in entries]
    allowed = wave_fields(wave)
    outside = [f for f in fields if f not in allowed]
    if outside:
        raise PlanError(f"wave {wave}: {outside} do not belong to this wave (allowed: {allowed})")
    if wave == 1:
        missing = [f for f in allowed if f not in fields]
        if missing:
            raise PlanError(f"wave 1 is the nine S1 fields and S1 is never reduced; missing {missing}")
        return
    for target, control in PAIRS[WAVE_STRATUM[wave]]:
        if (target in fields) != (control in fields):
            raise PlanError(f"wave {wave}: the pair {target}/{control} must be whole or absent")


def report_of(directory: Path) -> tuple[str | None, dict | None]:
    """(kind, content) of the report in a run folder: kind is ``complete`` or ``incomplete`` (any non-complete status), None without a report."""
    complete, incomplete = directory / "collect_report.json", directory / "incomplete.json"
    if complete.exists() and incomplete.exists():
        raise PlanError(f"{directory} has both collect_report.json and incomplete.json")
    for p, kind in ((complete, "complete"), (incomplete, "incomplete")):
        if p.exists():
            try:
                content = json.loads(p.read_text())
                sent = content["sent_total"]
            except (ValueError, KeyError, TypeError) as exc:
                raise PlanError(f"{p} cannot be read as a report ({exc!r})") from exc
            if not isinstance(sent, int) or isinstance(sent, bool) or sent < 0:
                raise PlanError(f"{p}: sent_total {sent!r} is not a count")
            return kind, content
    return None, None


def _count(value, where: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise PlanError(f"{where}: {value!r} is not a count")
    return value


def load_outside(path: Path) -> dict:
    """The requests that went out outside a workflow (``outside_workflow_requests.md``): ``{"total": n, "entries": [{id, requests}]}``.  Every key is checked; the per-host counts must add up to ``requests`` and the
    entries to ``total`` (a typo or a half-edited entry must not shrink the count silently)."""
    if not path.is_file():
        raise PlanError(f"{path} does not exist: the requests sent outside the workflows cannot be counted without it")
    blocks = OUTSIDE_BLOCK.findall(path.read_text())
    if len(blocks) != 1:
        raise PlanError(f"{path.name}: expected exactly one ```json outside_requests block, found {len(blocks)}")
    try:
        data = json.loads(blocks[0])
    except ValueError as exc:
        raise PlanError(f"{path.name}: the outside_requests block is not valid JSON ({exc})") from exc
    if not isinstance(data, dict) or set(data) != OUTSIDE_KEYS:
        raise PlanError(f"{path.name}: the block must be an object with exactly the keys {sorted(OUTSIDE_KEYS)}")
    entries = data["entries"]
    if not isinstance(entries, list):
        raise PlanError(f"{path.name}: entries is not a list")
    seen, out, total = set(), [], 0
    for e in entries:
        if not isinstance(e, dict) or set(e) != OUTSIDE_ENTRY_KEYS:
            raise PlanError(f"{path.name}: an entry must have exactly {sorted(OUTSIDE_ENTRY_KEYS)}: {e!r}")
        if not isinstance(e["id"], str) or e["id"] in seen:
            raise PlanError(f"{path.name}: entry id {e['id']!r} is not a string or appears twice")
        seen.add(e["id"])
        n = _count(e["requests"], f"{path.name} {e['id']} requests")
        hosts = e["by_host"]
        if not isinstance(hosts, dict) or not hosts:
            raise PlanError(f"{path.name} {e['id']}: by_host must be a non-empty object")
        if sum(_count(v, f"{path.name} {e['id']} by_host {h!r}") for h, v in hosts.items()) != n:
            raise PlanError(f"{path.name} {e['id']}: the per-host counts do not add up to requests {n}")
        total += n
        out.append({"id": e["id"], "requests": n})
    if _count(data["total"], f"{path.name} total") != total:
        raise PlanError(f"{path.name}: total {data['total']!r} is not the sum of the entries ({total})")
    return {"total": total, "entries": out}


def load_diag(diag_root: Path) -> dict:
    """What the diagnostic runs sent: one folder per run under ``diag_root``, each with ``diag_report.json`` and its ``sent_total``.  A folder without a readable report stops the planning (its requests cannot be
    counted).  A ``diag_root`` that does not exist means no diagnostic ran."""
    runs, total = [], 0
    if diag_root.is_dir():
        for d in sorted(p for p in diag_root.iterdir() if p.is_dir()):
            report = d / DIAG_REPORT
            if not report.is_file():
                raise PlanError(f"{d} has no {DIAG_REPORT}: the requests that diagnostic run sent cannot be counted; settle it by hand before a wave is planned")
            try:
                sent = json.loads(report.read_text())["sent_total"]
            except (ValueError, KeyError, TypeError) as exc:
                raise PlanError(f"{report} cannot be read as a report ({exc!r})") from exc
            sent = _count(sent, f"{report} sent_total")
            total += sent
            runs.append({"run": d.name, "sent": sent})
    return {"total": total, "runs": runs}


def measure(caps_dir: Path, out_root: Path, upto: int, outside_file: Path | None = None, diag_root: Path | None = None) -> dict:
    """What the waves before ``upto`` sent, from their reports.  An entry without a report stops the planning."""
    total, per_run, max_b = 0, [], 0
    for w in range(upto):
        plan = load_plan(caps_dir, w)
        for e in plan["entries"]:
            kind, content = report_of(run_dir(out_root, w, e["field"], e["method"]))
            if kind is None:
                raise PlanError(f"wave {w} {e['field']} method {e['method']} has no report in {run_dir(out_root, w, e['field'], e['method'])}: the requests it sent cannot be counted; "
                                "settle it by hand before a later wave is planned")
            sent = content["sent_total"]
            total += sent
            if e["method"] == "B":
                max_b = max(max_b, sent)
            per_run.append({"wave": w, "field": e["field"], "method": e["method"], "kind": kind, "sent": sent, "cap": e["cap"]})
    outside = load_outside(outside_file) if outside_file is not None else {"total": 0, "entries": []}
    diag = load_diag(diag_root) if diag_root is not None else {"total": 0, "runs": []}
    return {"measured": total + outside["total"] + diag["total"], "measured_waves": total, "measured_outside": outside["total"], "measured_diag": diag["total"],
            "max_b": max_b, "runs": per_run, "outside": outside["entries"], "diag": diag["runs"]}


def plan_wave(wave: int, caps_dir: Path, out_root: Path, fields_root: Path, expected_dir: Path, data_root: Path = REPO, outside_file: Path | None = None, diag_root: Path | None = None) -> dict:
    plan = load_plan(caps_dir, wave)
    check_membership(plan, wave)
    seen = measure(caps_dir, out_root, wave, outside_file, diag_root)
    if wave >= 1:
        gates = plan.get("gates")
        if not isinstance(gates, dict) or gates.get("g2") != "pass" or gates.get("g1_early") != "pass":
            raise PlanError(f"wave {wave}: 'gates' must say g2 and g1_early are \"pass\" (the lock: no wave after 0 without them); found {gates!r}")
    if wave == 1:
        not_complete = [r for r in seen["runs"] if r["wave"] == 0 and r["kind"] != "complete"]
        if not_complete:
            raise PlanError(f"wave 1 needs method A and B of wave 0 complete; not complete: {not_complete}")
    if wave >= 2:
        want = cap_from_measured(seen["max_b"])
        wrong = [e for e in plan["entries"] if e["cap"] != want]
        if wrong:
            raise PlanError(f"wave {wave}: the method-B cap is min(105, ceil(1.2 x {seen['max_b']})) = {want} (largest method-B count measured so far); entries with another cap: {wrong}")
    else:
        wrong = [e for e in plan["entries"] if e["method"] == "B" and e["cap"] != CAP_B_MAX]
        if wrong:
            raise PlanError(f"wave {wave}: method-B cap is {CAP_B_MAX} here; {wrong}")
    remaining = BUDGET - seen["measured"]
    if plan["sum_caps"] > remaining:
        raise PlanError(f"wave {wave}: the caps add up to {plan['sum_caps']}, more than the {remaining} requests left ({BUDGET} - {seen['measured']} measured)")
    out = {"wave": wave, "sum_caps": plan["sum_caps"], "measured": seen["measured"], "measured_waves": seen["measured_waves"], "measured_outside": seen["measured_outside"],
           "measured_diag": seen["measured_diag"], "remaining": remaining, "max_b_measured": seen["max_b"], "runs_counted": seen["runs"], "outside_counted": seen["outside"],
           "diag_counted": seen["diag"], "entries": []}
    for e in plan["entries"]:
        d = run_dir(out_root, wave, e["field"], e["method"])
        if report_of(d)[0] is not None:
            raise PlanError(f"{d} already has a report: running it again would spend the requests twice")
        expected = expected_dir / expected_name(wave, e["method"])
        if not expected.is_file():
            raise PlanError(f"{expected} does not exist (commit it before the wave)")
        try:
            got = json.loads(expected.read_text())["effective"]["HTTP_CAP"]
        except (ValueError, KeyError, TypeError) as exc:
            raise PlanError(f"{expected} has no effective.HTTP_CAP ({exc!r})") from exc
        if got != e["cap"]:
            raise PlanError(f"{expected.name} says HTTP_CAP {got!r}, the wave file says {e['cap']}")
        field_json = fields_root / e["field"] / "field.json"
        if not field_json.is_file():
            raise PlanError(f"{field_json} does not exist (run from the validation-data branch)")
        out["entries"].append({"field": e["field"], "method": e["method"], "cap": e["cap"], "expected": _rel(expected), "field_json": _rel(field_json, data_root), "out": _rel(d, data_root)})
    return out


def _rel(p: Path, root: Path = REPO) -> str:
    """``p`` relative to ``root`` (the code checkout by default, the data checkout for the files that live on ``validation-data``); the absolute path when it is not below it."""
    try:
        return p.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return p.as_posix()


def github_lines(plan: dict) -> list[str]:
    a = [e for e in plan["entries"] if e["method"] == "A"]
    b = [e for e in plan["entries"] if e["method"] == "B"]
    return [f"wave={plan['wave']}", f"sum_caps={plan['sum_caps']}", f"measured={plan['measured']}", f"remaining={plan['remaining']}",
            f"has_a={'true' if a else 'false'}", f"has_b={'true' if b else 'false'}",
            f"matrix_a={json.dumps({'include': a}, separators=(',', ':'))}", f"matrix_b={json.dumps({'include': b}, separators=(',', ':'))}"]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--wave", type=int, required=True)
    ap.add_argument("--caps-dir", type=Path, default=STAGE4 / "wave_caps")
    ap.add_argument("--out-root", type=Path, default=HERE / "e7b_stage4_collect", help="where the outputs of every wave are (validation-data)")
    ap.add_argument("--fields-root", type=Path, default=HERE / "independent_fields_b", help="the stored field.json files (validation-data)")
    ap.add_argument("--data-root", type=Path, default=REPO, help="top folder of the data checkout (validation-data): the matrix paths of field.json and of the output folder are relative to it")
    ap.add_argument("--expected-dir", type=Path, default=STAGE4 / "expected_effective")
    ap.add_argument("--outside-file", type=Path, default=OUTSIDE_FILE, help="requests that went out outside a workflow (lock folder, code checkout); counted in the 1,400")
    ap.add_argument("--diag-root", type=Path, default=None, help=f"folder with one subfolder per VizieR diagnostic run (validation-data); default: {DIAG_DIRNAME} next to --out-root")
    ap.add_argument("--github-output", type=Path, default=None)
    a = ap.parse_args(argv)
    try:
        diag_root = a.diag_root if a.diag_root is not None else a.out_root.parent / DIAG_DIRNAME
        plan = plan_wave(a.wave, a.caps_dir, a.out_root, a.fields_root, a.expected_dir, a.data_root, a.outside_file, diag_root)
    except PlanError as exc:
        print(f"[wave {a.wave}] NOT STARTED: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(plan, indent=1))
    if a.github_output:
        with open(a.github_output, "a") as fh:
            fh.write("\n".join(github_lines(plan)) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
