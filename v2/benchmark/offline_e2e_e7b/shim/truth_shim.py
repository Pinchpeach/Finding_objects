# TEST SHIM (offline check only; see ../README.md): `truth` stands in for the network call (installs the real throttle like the real tool, makes an empty folder, ends normally);
# `compact` is the REAL tool.
import runpy, sys
from pathlib import Path

V2 = Path(__file__).resolve().parents[3]
REAL = V2.parent / ".github" / "scripts" / "independent_truth_field.py"
if sys.argv[1:2] == ["compact"]:
    sys.argv = [str(REAL), *sys.argv[1:]]
    runpy.run_path(str(REAL), run_name="__main__")
else:
    sys.path.insert(0, str(V2 / "Get_data"))
    import throttle

    throttle.install()
    Path(sys.argv[5]).mkdir(parents=True, exist_ok=True)
