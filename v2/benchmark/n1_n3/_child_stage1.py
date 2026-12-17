"""Run ONLY stage 1 (``Preprocess/01_source_association.py``) of ``<v2>/pipeline.py`` on a raw folder, with the request counter of ``Get_data/throttle.py`` installed.

    python _child_stage1.py <v2 root> <raw folder> <output csv>

The N1 chance-match definition (5th edition) stops the shifted runs at stage 1: S and A are both read from ``source_association.csv`` and stages 2-7 would only cost time.  The stage is loaded and
called exactly as ``pipeline.py`` does it (``_load(PRE / "01_source_association.py", ...)`` then ``run(raw_dir, out)``), so it is the code of the checkout, unchanged.

The request-0 record: like ``_child_pipeline.py`` the counter is installed first, the line is written explicitly and the process ends with ``os._exit`` (the ``atexit`` hook of ``throttle`` would
write a second line otherwise).  ``V2_HTTP_CAP=1`` and ``V2_HTTP_CAP_FILE`` are set by the caller.
"""

import importlib.util
import os
import sys
from pathlib import Path

v2, raw, out = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3])
sys.path.insert(0, f"{v2}/Get_data")
import throttle  # noqa: E402

throttle.install()
pre = Path(v2) / "Preprocess"
sys.path.insert(0, str(pre))  # as pipeline._load does for the stage file's folder
sys.path.insert(0, v2)
spec = importlib.util.spec_from_file_location("v2_stage1", pre / "01_source_association.py")
stage1 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(stage1)
stage1.run(raw, out)
sys.stdout.flush()
throttle._cap_write_summary()  # the line the os._exit below would skip
os._exit(0)
