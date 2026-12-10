"""One set of upper bounds for every pip install of CI (2.62.29; v2/DEPENDENCIES.md).

astroquery 0.4.12 (2026-11-30) moved NED to another interface and broke four tests on a release day; the pin then lived inline in 13 workflows and
one requirements file.  Since 2.62.29 the bounds live in ``v2/constraints.txt`` only: every workflow that installs with pip reads it through the
``PIP_CONSTRAINT`` environment variable, ``v2/app/requirements.txt`` through ``-c``, and the weekly ``dependency-canary.yml`` installs without it.
These tests keep it that way:

* every job that runs ``pip install`` sees ``PIP_CONSTRAINT: ${{ github.workspace }}/v2/constraints.txt`` (workflow or job ``env``) and checks the
  repository out at the workspace root before its first ``pip install`` (pip stops on a missing constraints file), unless the workflow is in
  ``EXEMPT`` with its reason.  The one other layout is a job that needs a second checkout beside the repository (the E7b stage-4 collection: ``code/`` and
  ``data/`` = validation-data): there the value is ``${{ github.workspace }}/code/v2/constraints.txt`` and the repository is checked out with ``path: code``
  before the first install.  The value says where the file is, and the checkout that provides it must be there;
* no workflow repeats a bound inline; an exact pin (a frozen environment) must lie inside the bound;
* every line of the constraints file is an upper bound, and the canary really installs without it.
"""

import re
from pathlib import Path

import pytest
import yaml
from packaging.requirements import Requirement

REPO = Path(__file__).resolve().parents[3]
WORKFLOWS = REPO / ".github" / "workflows"
CONSTRAINTS = REPO / "v2" / "constraints.txt"
REQUIREMENTS = REPO / "v2" / "app" / "requirements.txt"
VALUE = "${{ github.workspace }}/v2/constraints.txt"
CODE_VALUE = "${{ github.workspace }}/code/v2/constraints.txt"  # the repository checked out beside another checkout (v2_e7b_stage4.yml)
CHECKOUT_PATHS = {VALUE: (None, ".", "./"), CODE_VALUE: ("code",)}  # the `path` of the checkout that carries the file each value names

# Workflows that install without the constraints file, and why.
EXEMPT = {
    "dependency-canary.yml": "the weekly canary: installs the newest releases without the bounds on purpose",
    "v2_ned_api_probe.yml": "installs astroquery 0.4.12 on purpose (the NED N36.1 probe of 2.62.28)",
    "v2_ned_pin_compare.yml": "installs astroquery 0.4.11 and 0.4.12 side by side on purpose (the measurement before the pin is lifted)",
    "v2_desi_truth_probe.yml": "retired probe without a checkout of the repository (no constraints file to read); keeps its inline pin",
    "v2_fastspec_probe.yml": "probe without a checkout of the repository (no constraints file to read); keeps its inline pin",
}

SPEC = re.compile(r"""["']?([A-Za-z0-9_.\-\[\]]+)\s*((?:==|<=|>=|<|>|~=|!=)\s*[0-9][^"'\s,]*(?:\s*,\s*(?:==|<=|>=|<|>|~=|!=)\s*[0-9][^"'\s,]*)*)""")


def _constraints() -> dict[str, Requirement]:
    out = {}
    for line in CONSTRAINTS.read_text(encoding="utf-8").splitlines():
        spec = line.split("#", 1)[0].strip()
        if spec:
            r = Requirement(spec)
            out[r.name.lower()] = r
    return out


def _pip_lines(step: dict) -> list[str]:
    run = step.get("run") or ""
    return [ln for ln in run.splitlines() if "pip install" in ln and not ln.strip().startswith("#")]


def _workflows():
    for p in sorted(WORKFLOWS.glob("*.yml")):
        yield p, yaml.safe_load(p.read_text(encoding="utf-8"))


def _pip_jobs():
    for p, w in _workflows():
        for name, job in (w.get("jobs") or {}).items():
            steps = job.get("steps") or []
            first = next((i for i, s in enumerate(steps) if _pip_lines(s)), None)
            if first is not None:
                yield p, w, name, job, steps, first


def test_constraints_file_is_upper_bounds_only():
    cons = _constraints()
    assert cons, "v2/constraints.txt is empty"
    for name, r in cons.items():
        assert any(s.operator in ("<", "<=") for s in r.specifier), f"{name}: a constraint without an upper bound ({r})"
        assert not any(s.operator in (">", ">=", "==", "~=") for s in r.specifier), f"{name}: v2/constraints.txt holds upper bounds only ({r})"


def test_every_pip_install_reads_the_constraints():
    seen, bad = 0, []
    for p, w, name, job, steps, first in _pip_jobs():
        if p.name in EXEMPT:
            continue
        seen += 1
        value = (job.get("env") or {}).get("PIP_CONSTRAINT", (w.get("env") or {}).get("PIP_CONSTRAINT"))
        paths = CHECKOUT_PATHS.get(value)
        if paths is None:
            bad.append(f"{p.name} job {name}: PIP_CONSTRAINT is {value!r}, not {VALUE} (or {CODE_VALUE} with the repository checked out in code/)")
            paths = CHECKOUT_PATHS[VALUE]
        root = next((i for i, s in enumerate(steps) if str(s.get("uses", "")).startswith("actions/checkout")
                     and (s.get("with") or {}).get("path") in paths), None)
        if root is None or root > first:
            where = "the workspace root" if paths == CHECKOUT_PATHS[VALUE] else f"path {paths[0]!r}"
            bad.append(f"{p.name} job {name}: no checkout at {where} before the first pip install (pip stops on a missing constraints file)")
        elif str((steps[root].get("with") or {}).get("ref")) not in ("None", "${{ github.sha }}", "${{ github.ref_name }}", "${{ github.ref }}"):
            bad.append(f"{p.name} job {name}: the root checkout is another ref ({steps[root]['with']['ref']}), which may not carry v2/constraints.txt")
        elif (steps[root].get("with") or {}).get("sparse-checkout") and (steps[root].get("with") or {}).get("sparse-checkout-cone-mode") is False:
            bad.append(f"{p.name} job {name}: a non-cone sparse checkout may leave v2/constraints.txt out")
    assert seen > 50, f"only {seen} jobs with pip install found; the scan no longer reads the workflows"
    assert not bad, "\n".join(bad)


def test_no_inline_bounds_outside_the_exempt_workflows():
    cons, bad = _constraints(), []
    for p, w, name, job, steps, first in _pip_jobs():
        if p.name in EXEMPT:
            continue
        for s in steps:
            for line in _pip_lines(s):
                for m in SPEC.finditer(line):
                    pkg = re.sub(r"\[.*\]", "", m.group(1)).lower()
                    if pkg not in cons:
                        continue
                    r = Requirement(f"{pkg}{m.group(2).replace(' ', '')}")
                    pins = [x.version for x in r.specifier if x.operator == "=="]
                    if not pins:
                        bad.append(f"{p.name} job {name}: inline bound {m.group(0)!r} repeats v2/constraints.txt; drop it")
                    elif not all(cons[pkg].specifier.contains(v, prereleases=True) for v in pins):
                        bad.append(f"{p.name} job {name}: exact pin {m.group(0)!r} lies outside {cons[pkg]}")
    assert not bad, "\n".join(bad)


def test_exempt_list_is_current():
    names = {p.name for p, *_ in _pip_jobs()}
    stale = sorted(set(EXEMPT) - names)
    assert not stale, f"exempt workflows that no longer exist or install nothing: {stale}"


def test_requirements_file_reads_the_constraints():
    lines = [ln.strip() for ln in REQUIREMENTS.read_text(encoding="utf-8").splitlines()]
    assert "-c ../constraints.txt" in lines, "v2/app/requirements.txt must read the bounds with '-c ../constraints.txt'"
    for ln in lines:
        spec = ln.split("#", 1)[0].strip()
        if spec and not spec.startswith("-"):
            ops = {s.operator for s in Requirement(spec).specifier}
            assert not ops & {"<", "<=", "==", "~=", "==="}, f"v2/app/requirements.txt: {spec!r} sets an upper bound; it belongs in v2/constraints.txt"


def test_canary_installs_without_the_constraints():
    w = yaml.safe_load((WORKFLOWS / "dependency-canary.yml").read_text(encoding="utf-8"))
    triggers = w.get(True, w.get("on"))  # PyYAML reads the key `on` as True
    assert "schedule" in triggers and "workflow_dispatch" in triggers
    cron = triggers["schedule"][0]["cron"].split()
    assert cron[4] not in ("1", "MON", "*"), f"the canary must not run on Monday (cross-validation and smokes): {cron}"
    job = w["jobs"]["latest"]
    assert (w.get("env") or {}).get("PIP_CONSTRAINT") is None and (job.get("env") or {}).get("PIP_CONSTRAINT") == ""
    # the unit tests run as in unit-tests.yml: V2_CACHE=0 for the whole job switched the archive cache off and failed 13 cache tests
    # (first canary run, 46520802663); only the networked smoke step turns the cache off
    assert "V2_CACHE" not in (w.get("env") or {}) and "V2_CACHE" not in (job.get("env") or {})
    tests = next(s for s in job["steps"] if "pytest" in (s.get("run") or ""))
    assert "V2_CACHE" not in (tests.get("env") or {})
    install = "\n".join(_pip_lines(s) and s["run"] or "" for s in job["steps"])
    assert "sed '/^-c /d' v2/app/requirements.txt" in install and "--upgrade" in install


@pytest.mark.parametrize("name", sorted(EXEMPT))
def test_exempt_workflows_carry_no_constraints(name):
    w = yaml.safe_load((WORKFLOWS / name).read_text(encoding="utf-8"))
    assert (w.get("env") or {}).get("PIP_CONSTRAINT") in (None, ""), f"{name} is exempt but sets PIP_CONSTRAINT; take it off the exempt list"
