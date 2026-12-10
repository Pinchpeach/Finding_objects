# TEST SHIM (offline check only; see ../README.md): stands in for the COLLECTION call.  It puts a copy of v2/rawdata where a collection would have written its raw files and runs the real
# pipeline.py on it (the real classification, the real exit path through the real runner).  The blind re-run (--raw-dir) is NOT shimmed: it goes to the real pipeline.py directly.
import runpy, shutil, sys
from pathlib import Path

V2 = Path(__file__).resolve().parents[3]
_ns = runpy.run_path(str(V2 / "pipeline.py"), run_name="shimmed_pipeline")
exit_now = _ns["exit_now"]


def main():
    argv = sys.argv
    if "--raw-dir" in argv:
        return _ns["main"]()
    work = Path(argv[argv.index("--work") + 1])
    raw = work / "raw" / "offline_copy"
    shutil.copytree(V2 / "rawdata", raw)
    sys.argv = [argv[0], "--raw-dir", str(raw), *argv[1:]]
    return _ns["main"]()
