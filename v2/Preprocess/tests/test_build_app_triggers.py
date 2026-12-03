"""The desktop-app build runs only by hand or for a version tag (user decision, 2026-11-30).

``.github/workflows/build-app.yml`` builds and smoke-tests the frozen app on three operating systems.  It used to run on
every push to ``main`` and to the review branch that touched the app or ``v2/VERSION``.  The user decided that it runs
only when started by hand (``workflow_dispatch``, with the ``release`` input that publishes a GitHub Release) or when a
``v*`` tag is pushed.  The app's source tests keep running on every pull request through ``unit-tests.yml``.
"""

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
