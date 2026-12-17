"""Start ``<v2>/pipeline.py`` with the request counter of ``Get_data/throttle.py`` installed, so a run with ``V2_HTTP_CAP=1`` and ``V2_HTTP_CAP_FILE`` writes its own ``{cap, sent}`` line at exit.

    python _child_pipeline.py <v2 root> <pipeline.py arguments...>

``pipeline.py --raw-dir`` never imports the collectors, so nothing would install the counter and the cap file would stay empty: "sent = 0" would be the absence of a record, not a record.
Installing ``throttle`` here puts a counter on every ``requests.Session.send`` of the process (``requests`` is what the collectors use); the pipeline itself is run unchanged with ``runpy``.
"""

import runpy
import sys

v2 = sys.argv.pop(1)
sys.path.insert(0, f"{v2}/Get_data")
import throttle  # noqa: E402

throttle.install()
sys.argv[0] = f"{v2}/pipeline.py"
runpy.run_path(sys.argv[0], run_name="__main__")
