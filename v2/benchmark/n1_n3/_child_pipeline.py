"""Start ``<v2>/pipeline.py`` with the request counter of ``Get_data/throttle.py`` installed, so a run with ``V2_HTTP_CAP=1`` and ``V2_HTTP_CAP_FILE`` leaves its own ``{cap, sent}`` line.

    python _child_pipeline.py <v2 root> <pipeline.py arguments...>

Two facts about ``pipeline.py`` this has to work around (the same two the E7b runner ``benchmark/e7b_run_pipeline.py`` met, read there and checked here on the first smoke run of this tool, where
the record was missing):

1. ``pipeline.py --raw-dir`` never imports the collectors, so nothing installs the counter: ``throttle`` is installed here (it counts every ``requests.Session.send`` of the process).
2. ``pipeline.py`` ends with ``main(); exit_now(0)`` and ``exit_now`` is ``os._exit``: the ``atexit`` hook of ``throttle.install()`` never runs after a successful run.  So the file is run with
   ``runpy`` under a name other than ``__main__`` (its own tail is not executed), its own ``main()`` is called, the line is written, and then its own ``exit_now(0)`` is called.

The pipeline is run unchanged; only when the counter is installed and when its line is written differ.
"""

import runpy
import sys

v2 = sys.argv.pop(1)
sys.path.insert(0, f"{v2}/Get_data")
import throttle  # noqa: E402

throttle.install()
pipeline = f"{v2}/pipeline.py"
sys.path.insert(0, v2)  # as `python pipeline.py ARGS` has it
sys.argv = [pipeline, *sys.argv[1:]]
ns = runpy.run_path(pipeline, run_name="n1n3_pipeline")
ns["main"]()
throttle._cap_write_summary()  # the line the os._exit of exit_now would skip
ns["exit_now"](0)
