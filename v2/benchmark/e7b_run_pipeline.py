#!/usr/bin/env python3
"""Run ``v2/pipeline.py`` for the E7b stage-4 collection so that the request counter ALWAYS leaves its summary line (lock ``PREREG_E7B_RLESS_STAGE4_2026-12-10.md``, section A3).

    python v2/benchmark/e7b_run_pipeline.py PIPELINE.py [pipeline arguments ...]

**The runner is a computing device; the lock's rules are unchanged.**  It does not change what the pipeline computes, what it collects, or any value a label depends on; it is outside the
code-identity path of C* (``v2/benchmark`` is not in ``e7b_code_identity.PATHSPEC``) for that reason.  What it changes is only *when the request counter is installed* and *when its line is written*.

Why it exists (evaluation session review of ``f23f6b08``, 2026-12-10, two facts read from the code):

1. ``pipeline.py`` ends with ``main(); exit_now(0)`` and ``exit_now`` is ``os._exit``: the ``atexit`` hook that ``throttle.install()`` registers to write the line of ``V2_HTTP_CAP_FILE``
   never runs after a successful run.  A successful call therefore had no summary line, and the driver counted it at its whole cap (the lock's rule for a call without a line: "never less than what
   went out") and made the field incomplete.
2. ``pipeline.py --raw-dir`` (the blind re-run of method A) never imports the controller, so ``throttle.install()`` never ran in it: no pacing, no cap, no line.

What it does, in this order:

* puts ``v2/Get_data`` on ``sys.path`` and calls ``throttle.install()`` first (idempotent: ``controller.py`` calls it again when the pipeline imports it, and finds the same module in ``sys.modules``);
* runs ``pipeline.py`` with ``runpy`` under a name other than ``__main__`` (so the file's own ``main(); exit_now(0)`` tail is not executed), with ``sys.argv`` and ``sys.path[0]`` as for
  ``python pipeline.py ARGS``;
* calls the pipeline's own ``main()``; on return writes the line (``throttle._cap_write_summary()``) and then calls the pipeline's own ``exit_now(0)``.

Exits other than success keep the throttle's own behaviour: an exception or ``SystemExit`` leaves the interpreter normally, so the ``atexit`` hook writes the one line; reaching the cap writes its
own line inside ``throttle._cap_stop`` and ``os._exit(87)`` (the hook does not run, no second line).  Every path leaves exactly one line of this process, or none only when the process was killed.
"""

from __future__ import annotations

import runpy
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
V2 = HERE.parent  # the checkout this runner lives in: its Get_data is the throttle the pipeline's controller imports too


def run(argv: list[str]) -> None:
    """Run ``argv[0]`` (a ``pipeline.py``) with ``argv[1:]``; return only after the summary line is written (the caller then exits)."""
    pipeline = Path(argv[0]).resolve()
    sys.path.insert(0, str(V2 / "Get_data"))
    import throttle  # noqa: E402

    throttle.install()
    sys.path.insert(0, str(pipeline.parent))  # as `python pipeline.py` has it
    sys.argv = [str(pipeline), *argv[1:]]
    ns = runpy.run_path(str(pipeline), run_name="e7b_pipeline")
    ns["main"]()
    throttle._cap_write_summary()  # the line the os._exit of exit_now would skip
    ns["exit_now"](0)


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__.split("\n")[0] + "\n\nusage: e7b_run_pipeline.py PIPELINE.py [pipeline arguments ...]", file=sys.stderr)
        return 2
    run(argv)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
