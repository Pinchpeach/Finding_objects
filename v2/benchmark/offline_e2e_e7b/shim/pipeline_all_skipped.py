# TEST SHIM (offline check only; see ../README.md): the real pipeline.py with every collector skipped, so the collection call makes 0 requests and ends on the real pipeline's own exit path
# (the empty raw folder makes the real classification stop with an exception: exit 1).
import os, runpy, sys
from pathlib import Path

V2 = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(V2 / "Get_data"))
import controller

os.environ["V2_SKIP_COLLECTORS"] = ",".join(controller.COLLECTORS)
_ns = runpy.run_path(str(V2 / "pipeline.py"), run_name="shimmed_pipeline")
main = _ns["main"]
exit_now = _ns["exit_now"]
