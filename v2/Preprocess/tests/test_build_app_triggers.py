"""The desktop-app build runs only by hand or for a version tag (user decision, 2026-11-30).

``.github/workflows/build-app.yml`` builds and smoke-tests the frozen app on three operating systems.  It used to run on
every push to ``main`` and to the review branch that touched the app or ``v2/VERSION``.  The user decided that it runs
only when started by hand (``workflow_dispatch``, with the ``release`` input that publishes a GitHub Release) or when a
``v*`` tag is pushed.  The app's source tests keep running on every pull request through ``unit-tests.yml``.

Because it runs that rarely, a change that breaks the build stays unseen: 2.69.1 installed pytest before PyInstaller, and
the next build, by hand at 2.73.0, stopped on it.  So the order of the steps is checked here too.
"""

import json
import re
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[3]
WORKFLOW = REPO / ".github" / "workflows" / "build-app.yml"


def _triggers() -> dict:
    data = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    # PyYAML reads the bare key ``on`` as the boolean True.
    on = data.get("on", data.get(True))
    assert isinstance(on, dict), f"build-app.yml has no mapping of triggers: {on!r}"
    return on


def test_only_manual_runs_and_version_tags_start_the_build():
    on = _triggers()
    assert set(on) == {"workflow_dispatch", "push"}, f"unexpected triggers of build-app.yml: {sorted(on)}"
    push = on["push"]
    assert isinstance(push, dict) and set(push) == {"tags"}, f"push must filter on tags only, got {push!r}"
    assert push["tags"] == ["v*"], f"push must start the build for v* tags only, got {push['tags']!r}"


def test_the_manual_run_keeps_the_release_input():
    release = (_triggers()["workflow_dispatch"] or {}).get("inputs", {}).get("release")
    assert release is not None, "workflow_dispatch lost the release input"
    assert release.get("type") == "boolean" and release.get("default") is False


def test_macos_is_left_out_only_when_asked_for():
    """2.74.2.  ``inputs`` is empty for a pushed tag, so the condition must be true only for the ticked box (``skip_macos == false`` is also true for a tag)."""
    skip = _triggers()["workflow_dispatch"]["inputs"]["skip_macos"]
    assert skip["type"] == "boolean" and skip["default"] is False
    matrix = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))["jobs"]["build"]["strategy"]["matrix"]
    m = re.fullmatch(r"\$\{\{ fromJSON\(inputs\.skip_macos && '(\[.*?\])' \|\| '(\[.*?\])'\) \}\}", matrix["os"])
    assert m, matrix["os"]
    asked, usual = (json.loads(g) for g in m.groups())
    assert usual == ["windows-latest", "macos-latest", "ubuntu-latest"]
    assert asked == ["windows-latest", "ubuntu-latest"]


def _steps() -> list[str]:
    """The text of every step of the build job, comments left out (YAML drops them)."""
    data = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    return [yaml.safe_dump(step, width=10_000) for step in data["jobs"]["build"]["steps"]]


def _only(steps: list[str], text: str) -> int:
    found = [i for i, step in enumerate(steps) if text in step]
    assert len(found) == 1, f"{len(found)} steps of build-app.yml contain {text!r}"
    return found[0]


def test_pytest_is_not_installed_before_the_app_is_built():
    """astropy.visualization.wcsaxes raises pytest's Skipped (a BaseException) when pytest is there and matplotlib is not, and PyInstaller stops on it."""
    steps = _steps()
    build = _only(steps, "pyinstaller v2/app")
    assert not [s for s in steps[:build] if "pytest" in s]
    for name in ("requirements.txt", "packaging/requirements-build.txt"):
        assert "pytest" not in (REPO / "v2" / "app" / name).read_text(encoding="utf-8")


def test_a_build_is_uploaded_only_after_the_smoke_test_and_the_native_module_tests():
    steps = _steps()
    upload = _only(steps, "actions/upload-artifact")
    assert _only(steps, "pyinstaller v2/app") < _only(steps, "smoke_test.py") < upload
    assert _only(steps, "test_native_pair.py") < upload


def test_linux_is_built_in_an_older_system_and_checked_on_others():
    """2.73.1: built on ubuntu-latest (26.04) the app needed glibc 2.43 and opened no window on Ubuntu 24.04."""
    jobs = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))["jobs"]
    linux = [m for m in jobs["build"]["strategy"]["matrix"]["include"] if m["os"] == "ubuntu-latest"]
    assert linux == [{"os": "ubuntu-latest", "container": "almalinux:9"}]
    steps = _steps()
    assert _only(steps, "check_glibc.py dist/FindingObjects --max 2.35") < _only(steps, "actions/upload-artifact")
    check = yaml.safe_dump(jobs["linux-check"])
    assert "app_check_on_linux.sh" in check and "ubuntu:22.04" in check
    # with pipefail, a reader that stops early (head, grep -q) fails the check now and then through the writer's SIGPIPE (2.74.0)
    script = (REPO / ".github/scripts/app_check_on_linux.sh").read_text(encoding="utf-8")
    assert "pipefail" in script and not re.search(r"\|\s*(head|grep -q)", script)
    assert set(jobs["release"]["needs"]) == {"build", "linux-check"}
